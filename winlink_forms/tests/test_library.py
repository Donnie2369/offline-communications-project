"""The offline library updater: the download helper and the manager's pages.

Runs the real helper against a stand-in for Kiwix's download site and a
temporary library folder, then the real manager pages against the helper.
It needs no network, downloads nothing real and touches no real ZIM file.

    python3 tests/test_library.py

Exit status is 0 if everything passed.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import hashlib
import json
import time
import os
import re
import shutil
import socket
import socketserver
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape

# The space kept for messages (50 GB or 5%, added later) would stop the downloads below on a
# small test disk; it has its own tests (test_pause_20261016.py and others).
os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)

import library_helper                       # noqa: E402
import library_shared as shared             # noqa: E402

library_helper.CHUNK = 32 * 1024            # small files, so several blocks each

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


def content_for(name, size):
    """The bytes of a pretend ZIM file: different for every name, repeatable."""
    seed = hashlib.sha256(name.encode()).digest()
    return (seed * (size // len(seed) + 1))[:size]


# --- a stand-in for Kiwix's download site ------------------------------------

class FakeKiwix:
    def __init__(self):
        self.entries = []         # what the catalog lists
        self.files = {}           # url path -> bytes
        self.seen = []            # (path, Range header) of every file request
        self.drop_once = {}       # path -> cut the connection after this many bytes, once
        self.corrupt = set()      # paths served with a wrong byte in them
        self.redirect = set()     # paths that send the caller to a mirror
        self.gone = set()         # paths that answer 404
        self.no_sha_file = set()  # paths with no .sha256 beside them
        self.down = False         # nothing answers
        self.on_block = None      # called as each block of a file goes out
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, status, body=b'', ctype='text/plain', extra=None):
                self.send_response(status)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                for key, value in (extra or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = self.path.split('?')[0]
                if fake.down:
                    return self._send(503, b'down')
                if path == '/catalog':
                    return self._send(200, fake.feed().encode(), 'application/atom+xml')
                if path.endswith('.sha256'):
                    zim = path[:-len('.sha256')]
                    if zim not in fake.files or zim in fake.no_sha_file:
                        return self._send(404, b'no')
                    digest = hashlib.sha256(fake.files[zim]).hexdigest()
                    return self._send(200, ('%s  %s\n' % (digest, os.path.basename(zim))).encode())
                if path.endswith('.meta4'):
                    zim = path[:-len('.meta4')]
                    if zim not in fake.files:
                        return self._send(404, b'no')
                    digest = hashlib.sha256(fake.files[zim]).hexdigest()
                    body = ('<metalink><file name="%s"><hash type="sha-256">%s</hash></file></metalink>'
                            % (os.path.basename(zim), digest))
                    return self._send(200, body.encode(), 'application/metalink4+xml')

                mirror = path.startswith('/mirror')
                zim = path[len('/mirror'):] if mirror else path
                fake.seen.append((path, self.headers.get('Range', '')))
                if zim in fake.gone or zim not in fake.files:
                    return self._send(404, b'no such file')
                if zim in fake.redirect and not mirror:
                    return self._send(302, b'', extra={'Location': '/mirror' + zim})

                data = fake.files[zim]
                if zim in fake.corrupt:
                    data = b'X' + data[1:]
                start = 0
                rng = re.match(r'bytes=(\d+)-', self.headers.get('Range', ''))
                if rng:
                    start = int(rng.group(1))
                    if start >= len(data):
                        return self._send(416, b'')
                body = data[start:]
                self.send_response(206 if rng else 200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Length', str(len(body)))
                if rng:
                    self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, len(data) - 1, len(data)))
                self.end_headers()

                cut = fake.drop_once.pop(zim, None)
                sent = 0
                for i in range(0, len(body), 16 * 1024):
                    block = body[i:i + 16 * 1024]
                    if cut is not None and sent + len(block) > cut:
                        self.wfile.write(block[:max(0, cut - sent)])
                        self.wfile.flush()
                        try:
                            self.connection.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        self.connection.close()
                        return
                    try:
                        self.wfile.write(block)
                        self.wfile.flush()
                    except OSError:
                        return
                    sent += len(block)
                    if fake.on_block:
                        fake.on_block(zim, start + sent)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        self.base = 'http://127.0.0.1:%d' % self.port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def publish(self, project, stem, date, size, title='', summary=''):
        """Put a release on the site and in the catalog. Returns its url path."""
        name = '%s_%s.zim' % (stem, date)
        path = '/zim/%s/%s' % (project, name)
        self.files[path] = content_for(name, size)
        self.entries = [e for e in self.entries if e['stem'] != stem]
        self.entries.append({'stem': stem, 'title': title, 'summary': summary, 'path': path, 'size': size})
        return path

    def feed(self):
        """The catalog, in the shape Kiwix's own is in."""
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opds="https://specs.opds.io/opds-1.2">',
               '<title>Filtered Entries</title>']
        for e in self.entries:
            out.append('<entry>')
            if e['title']:
                out.append('<title>%s</title>' % escape(e['title']))
            if e['summary']:
                out.append('<summary>%s</summary>' % escape(e['summary']))
            out.append('<link rel="http://opds-spec.org/acquisition/open-access" type="application/x-zim" '
                       'href="%s%s.meta4" length="%d" />' % (self.base, e['path'], e['size']))
            out.append('</entry>')
        out.append('</feed>')
        return '\n'.join(out)


class FakeDocker:
    """Listens on a unix socket the way Docker does, and notes what it is told."""

    def __init__(self, path):
        self.path = path
        self.calls = []
        self.answer = 204       # what Docker says when a restart has been done
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def address_string(self):
                return 'docker'

            def do_POST(self):
                fake.calls.append(self.path)
                self.send_response(fake.answer)
                self.send_header('Content-Length', '0')
                self.end_headers()

        self.server = socketserver.UnixStreamServer(path, Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


# --- a temporary library ------------------------------------------------------

WORK = tempfile.mkdtemp(prefix='library-test-')
LIBRARY = os.path.join(WORK, 'library')
STATE = os.path.join(WORK, 'submissions', 'manager', 'library')
SHELVES = os.path.join(WORK, 'shelves.json')
DOCKER_SOCK = os.path.join(WORK, 'docker.sock')

kiwix = FakeKiwix()


def install(folder, name, size=20000):
    os.makedirs(os.path.join(LIBRARY, folder), exist_ok=True)
    with open(os.path.join(LIBRARY, folder, name), 'wb') as f:
        f.write(content_for(name, size))


def on_disk(folder):
    return sorted(os.listdir(os.path.join(LIBRARY, folder)))


def matches(folder, name):
    with open(os.path.join(LIBRARY, folder, name), 'rb') as f:
        data = f.read()
    return data == content_for(name, len(data))


install('Education', 'cheatography.com_en_all_2024-06.zim')
install('Education', 'edutechwiki_en_all_maxi_2025-10.zim')
install('Education', 'khan_en_all_2026-01.zim')
install('Wiki', 'wikipedia_en_all_maxi_2026-02.zim')
install('Wiki', 'wikipedia_en_medicine_maxi_2025-01.zim')
install('Leisure/Reading', 'gutenberg_en_lcc-pk_2025-03.zim')
install('Leisure/Reading', 'my notes.zim')
install('Leisure/Reading', 'oldproject_en_all_2020-01.zim')
os.makedirs(os.path.join(LIBRARY, 'Religion'))

with open(SHELVES, 'w') as f:
    json.dump([
        {'folder': 'Education', 'container': 'kiwix_server_education', 'label': 'Education'},
        {'folder': 'Wiki', 'container': 'kiwix_server_wiki', 'label': 'Wikipedia'},
        {'folder': 'Leisure/Reading', 'container': 'kiwix_server_leisure_reading', 'label': 'Leisure: reading'},
        {'folder': 'Religion', 'container': 'kiwix_server_religion', 'label': 'Religion'},
    ], f)

P_CHEAT = kiwix.publish('zimit', 'cheatography.com_en_all', '2025-07', 300000, 'Cheatography')
P_EDU = kiwix.publish('other', 'edutechwiki_en_all_maxi', '2026-07', 400000, 'EduTech Wiki')
kiwix.publish('other', 'edutechwiki_en_all_nopic', '2026-07', 90000, 'EduTech Wiki')
kiwix.publish('videos', 'khan_en_all', '2026-01', 20000, 'Khan Academy')
kiwix.publish('wikipedia', 'wikipedia_en_all_maxi', '2026-02', 20000, 'Wikipedia')
kiwix.publish('wikipedia', 'wikipedia_en_all_nopic', '2026-06', 9000, 'Wikipedia')
kiwix.publish('wikipedia', 'wikipedia_en_all_mini', '2026-06', 3000, 'Wikipedia')
P_MED = kiwix.publish('wikipedia', 'wikipedia_en_medicine_maxi', '2026-06', 350000, 'WikiMed Medical Encyclopedia')
P_GUT = kiwix.publish('gutenberg', 'gutenberg_en_lcc-pk', '2026-03', 250000, 'Project Gutenberg: Indo-Iranian literature')
P_IFIXIT = kiwix.publish('ifixit', 'ifixit_en_all', '2026-05', 200000, 'iFixit', 'Repair guides for everything & more')
kiwix.publish('wikivoyage', 'wikivoyage_en_all_maxi', '2026-04', 180000, 'Wikivoyage', 'Travel guide')
kiwix.publish('wikivoyage', 'wikivoyage_en_all_nopic', '2026-04', 60000, 'Wikivoyage', 'Travel guide')
kiwix.publish('phet', 'phet_en_all', '2026-07a', 50000, 'PhET Interactive Simulations')
kiwix.publish('ted', 'ted_mul_all', '2026-05', 70000, 'TED')
kiwix.publish('wikipedia', 'wikipedia_fr_all_maxi', '2026-06', 80000, 'Wikipedia (French)')


def make_helper(**overrides):
    env = {
        'LIBRARY_ROOT': LIBRARY, 'LIBRARY_STATE_DIR': STATE, 'LIBRARY_SHELVES_FILE': SHELVES,
        'LIBRARY_CATALOG_URL': kiwix.base + '/catalog', 'LIBRARY_ALLOWED_HOSTS': '127.0.0.1',
        'LIBRARY_ALLOW_HTTP': '1', 'LIBRARY_RETRY_SECONDS': '0', 'LIBRARY_MAX_RETRIES': '4',
        'LIBRARY_FREE_MARGIN_MB': '0', 'LIBRARY_TICK_SECONDS': '0', 'LIBRARY_STATUS_SECONDS': '0',
        'LIBRARY_DOCKER_SOCKET': DOCKER_SOCK, 'LIBRARY_TIMEOUT_SECONDS': '10',
    }
    env.update(overrides)
    return library_helper.Helper(library_helper.Config(env), sleep=lambda s: None)


files = shared.Files(STATE)
helper = make_helper()


def ask(action, **fields):
    shared.write_request(files, action, by='tester', **fields)


def status():
    return shared.read_json(files.status, {})


def installed():
    return {i['filename']: i for i in shared.read_json(files.installed, {}).get('items', [])}


def log(event=None):
    lines = shared.read_log(files, 500)
    return [e for e in lines if event is None or e['event'] == event]


def want(stem, date, folder):
    return {'stem': stem, 'date': date, 'folder': folder}


def download(*items, **extra):
    extra.setdefault('confirm_unmetered', True)
    ask('download', items=list(items), **extra)
    helper.run_once()


print('\n--- file names ---')
info = shared.parse_zim_name('wikipedia_en_all_maxi_2026-02.zim')
check('a name splits into title, size and release',
      info == {'stem': 'wikipedia_en_all_maxi', 'date': '2026-02', 'flavour': 'maxi',
               'family': 'wikipedia_en_all', 'lang': 'en'}, info)
info = shared.parse_zim_name('3dprinting.stackexchange.com_en_all_2026-07a.zim')
check('a second release in a month (2026-07a) is understood, and is newer than 2026-07',
      info['date'] == '2026-07a' and info['flavour'] == '' and info['date'] > '2026-07', info)
check('a title with underscores in its own name still gives the language',
      shared.parse_zim_name('voa_learning_en_all_2025-01.zim')['lang'] == 'en')
check('a file that is not Kiwix-shaped is recognised as such',
      shared.parse_zim_name('my notes.zim') is None and shared.parse_zim_name('readme.txt') is None)
check('unsafe names are refused',
      not shared.safe_zim_filename('../evil_en_all_2026-01.zim')
      and not shared.safe_zim_filename('a/b_en_all_2026-01.zim')
      and shared.safe_zim_filename('wikipedia_en_all_maxi_2026-02.zim'))

print('\n--- reading the catalog ---')
entries = shared.parse_catalog(kiwix.feed())
by_stem = {e['stem']: e for e in entries}
check('every release in the catalog is read', len(entries) == len(kiwix.entries), (len(entries), len(kiwix.entries)))
check('with its address, size and title',
      by_stem['ifixit_en_all']['url'] == kiwix.base + P_IFIXIT and by_stem['ifixit_en_all']['size'] == 200000
      and by_stem['ifixit_en_all']['title'] == 'iFixit' and by_stem['ifixit_en_all']['summary'].startswith('Repair'),
      by_stem['ifixit_en_all'])
links_only = '2026-08-28T13:20:03\n' + '\n'.join(
    l for l in kiwix.feed().splitlines() if l.startswith('<link'))
check('a list of bare download links, as the old updater script saved, reads the same',
      {e['stem'] for e in shared.parse_catalog(links_only)} == set(by_stem))
fallback = {e['stem']: e['title'] for e in shared.parse_catalog(links_only)}
check('a title falls back to a readable form of its file name when the catalog gives none',
      fallback['wikipedia_en_medicine_maxi'] == 'Wikipedia medicine' and fallback['ifixit_en_all'] == 'Ifixit'
      and fallback['cheatography.com_en_all'] == 'Cheatography.com', fallback)
check('a cut-off catalog still yields the entries that arrived',
      len(shared.parse_catalog(kiwix.feed()[:len(kiwix.feed()) // 2])) >= 3)
check('rubbish yields nothing rather than an error', shared.parse_catalog('<html>not a catalog</html>') == [])

largest = {e['family']: e for e in shared.largest_per_family(entries, 'en')}
check('the complete version is chosen where a title comes in sizes',
      largest['wikivoyage_en_all']['flavour'] == 'maxi' and largest['wikipedia_en_all']['flavour'] == 'maxi')
check('a title that comes in one size is offered as it is', largest['ifixit_en_all']['flavour'] == '')
check('other languages are left out', 'wikipedia_fr_all' not in largest and 'ted_mul_all' not in largest)
both = {e['family'] for e in shared.largest_per_family(entries, ('en', 'mul'))}
check('books in many languages at once can be offered alongside English (2026-10-15)',
      'ted_mul_all' in both and 'wikipedia_fr_all' not in both and 'wikipedia_en_all' in both, both)

print('\n--- the helper starts, before any check ---')
helper.rescan()
helper.run_once()
st = status()
check('it reports in', shared.helper_online(st) and st['state'] == 'idle', st.get('state'))
check('it lists what is installed without needing the internet',
      len(installed()) == 8 and installed()['my notes.zim']['status'] == 'unmanaged', installed().keys())
check('and says the rest have not been checked yet, not that Kiwix has dropped them',
      installed()['khan_en_all_2026-01.zim']['status'] == 'unchecked', installed()['khan_en_all_2026-01.zim'])
check('with no control of Docker unless it has been given it', st['docker'] is False)
check('it has not talked to Kiwix', kiwix.seen == [] and not os.path.exists(files.catalog))

print('\n--- check for updates ---')
ask('check')
helper.run_once()
inst = installed()
check('newer releases are found',
      inst['cheatography.com_en_all_2024-06.zim']['status'] == 'update'
      and inst['cheatography.com_en_all_2024-06.zim']['latest_date'] == '2025-07'
      and inst['cheatography.com_en_all_2024-06.zim']['latest_size'] == 300000,
      inst['cheatography.com_en_all_2024-06.zim'])
check('each in the size already installed', inst['edutechwiki_en_all_maxi_2025-10.zim']['latest_filename']
      == 'edutechwiki_en_all_maxi_2026-07.zim')
check('files already current are marked current',
      inst['khan_en_all_2026-01.zim']['status'] == 'current'
      and inst['wikipedia_en_all_maxi_2026-02.zim']['status'] == 'current')
check('a title Kiwix has dropped, and a file of your own, are left alone',
      inst['oldproject_en_all_2020-01.zim']['status'] == 'unknown' and inst['my notes.zim']['status'] == 'unmanaged')
check('checking downloads no ZIM file', kiwix.seen == [], kiwix.seen)
check('and records how much data the check itself used', status()['catalog_bytes'] > 0 and status()['last_check_at'] != '')
new = {e['family'] for e in shared.new_titles(inst.values(), shared.read_json(files.catalog)['entries'])}
check('new titles are the ones not in the library in any size',
      new == {'ifixit_en_all', 'wikivoyage_en_all', 'phet_en_all'}, new)

kiwix.down = True
ask('check')
helper.run_once()
check('a check with no connection says so and keeps the last result',
      'answered 503' in status()['last_check_error'] and len(installed()) == 8, status()['last_check_error'])
kiwix.down = False
ask('check')
helper.run_once()
check('and clears once it works again', status()['last_check_error'] == '')

print('\n--- a download needs the confirmation ---')
download(want('cheatography.com_en_all', '2025-07', 'Education'), confirm_unmetered=False)
check('without "not on a metered connection" nothing is downloaded',
      kiwix.seen == [] and status()['queue'] == [] and log('refused') != [], kiwix.seen)

print('\n--- one update, start to finish ---')
before = on_disk('Education')
blocks = []
kiwix.on_block = lambda zim, sent: blocks.append(
    (os.path.exists(os.path.join(LIBRARY, 'Education', 'cheatography.com_en_all_2024-06.zim')),
     os.path.exists(os.path.join(LIBRARY, 'Education', 'cheatography.com_en_all_2025-07.zim'))))
download(want('cheatography.com_en_all', '2025-07', 'Education'))
kiwix.on_block = None
check('while it downloads, the old file is in service and the new one is not yet',
      len(blocks) > 5 and all(old and not new for old, new in blocks), blocks[:3])
check('the new release is in place and complete',
      'cheatography.com_en_all_2025-07.zim' in on_disk('Education')
      and matches('Education', 'cheatography.com_en_all_2025-07.zim'), on_disk('Education'))
check('the old release has been removed, and nothing else touched',
      sorted(set(before) - set(on_disk('Education'))) == ['cheatography.com_en_all_2024-06.zim']
      and 'khan_en_all_2026-01.zim' in on_disk('Education'), on_disk('Education'))
check('no part-finished file is left behind', not any(n.endswith('.part') for n in on_disk('Education')))
check('the list is empty and the helper is idle', status()['queue'] == [] and status()['state'] == 'idle')
check('the library now shows it as current', installed()['cheatography.com_en_all_2025-07.zim']['status'] == 'current')
done = log('installed')
check('the log says what was installed and what it replaced',
      len(done) == 1 and done[0]['file'] == 'cheatography.com_en_all_2025-07.zim'
      and done[0]['replaced'] == ['cheatography.com_en_all_2024-06.zim'] and done[0]['by'] == 'tester', done)
check('22 Nov 2026: the log says how long it took and how fast it came',
      all(k in done[0] for k in ('seconds', 'active_seconds', 'avg_bps', 'tries', 'started_at'))
      and done[0]['avg_bps'] > 0, done)
check('and so does the history the Manager and the hub read',
      'avg_bps' in status()['history'][-1] and 'seconds' in status()['history'][-1], status()['history'][-1:])
need = status()['restart_needed']
check('the shelf is listed as needing a restart',
      [(n['folder'], n['container']) for n in need] == [('Education', 'kiwix_server_education')], need)
check('automatic restart is on unless it is switched off', status()['settings']['auto_restart'] is True,
      status()['settings'])
check('and, with no control of Docker here, the list says why the restart has not happened',
      'control of Docker' in need[0].get('error', '') and status()['docker'] is False, need)

print('\n--- the connection drops part-way ---')
kiwix.seen.clear()
kiwix.drop_once[P_EDU] = 150000
download(want('edutechwiki_en_all_maxi', '2026-07', 'Education'))
ranges = [r for p, r in kiwix.seen if p == P_EDU]
check('the helper asks for the rest, not the whole file again',
      len(ranges) == 2 and ranges[0] == '' and re.match(r'bytes=1[0-9]{5}-$', ranges[1]) is not None, ranges)
check('and the file that results is complete and correct',
      matches('Education', 'edutechwiki_en_all_maxi_2026-07.zim')
      and os.path.getsize(os.path.join(LIBRARY, 'Education', 'edutechwiki_en_all_maxi_2026-07.zim')) == 400000)
check('the old release went only after that', 'edutechwiki_en_all_maxi_2025-10.zim' not in on_disk('Education'))

print('\n--- the download is damaged ---')
kiwix.corrupt.add(P_MED)
download(want('wikipedia_en_medicine_maxi', '2026-06', 'Wiki'))
check('a download that fails its checksum is thrown away',
      'wikipedia_en_medicine_maxi_2026-06.zim' not in on_disk('Wiki')
      and not any(n.endswith('.part') for n in on_disk('Wiki')), on_disk('Wiki'))
check('and the file in service is untouched',
      'wikipedia_en_medicine_maxi_2025-01.zim' in on_disk('Wiki')
      and matches('Wiki', 'wikipedia_en_medicine_maxi_2025-01.zim'))
check('the failure is logged, and the list moves on',
      len(log('failed')) == 1 and 'checksum' in log('failed')[0]['detail'] and status()['queue'] == [], log('failed'))
kiwix.corrupt.clear()
kiwix.no_sha_file.add(P_MED)
download(want('wikipedia_en_medicine_maxi', '2026-06', 'Wiki'))
check('a good download verifies even where Kiwix publishes the checksum only in its metalink',
      matches('Wiki', 'wikipedia_en_medicine_maxi_2026-06.zim')
      and 'wikipedia_en_medicine_maxi_2025-01.zim' not in on_disk('Wiki'), on_disk('Wiki'))
kiwix.no_sha_file.clear()

print('\n--- pause, and carrying on after a restart of the helper ---')
kiwix.seen.clear()
paused_at = []


def pause_midway(zim, sent):
    if zim == P_GUT and sent >= 100000 and not paused_at:
        paused_at.append(sent)
        ask('pause')


kiwix.on_block = pause_midway
download(want('gutenberg_en_lcc-pk', '2026-03', 'Leisure/Reading'))
kiwix.on_block = None
part = os.path.join(LIBRARY, 'Leisure/Reading', 'gutenberg_en_lcc-pk_2026-03.zim.part')
st = status()
check('Pause stops the download part-way',
      st['paused'] and st['state'] == 'paused' and os.path.exists(part)
      and 0 < os.path.getsize(part) < 250000, (st['state'], os.path.exists(part)))
check('what has arrived is kept, and the old file is still in service',
      'gutenberg_en_lcc-pk_2025-03.zim' in on_disk('Leisure/Reading') and len(st['queue']) == 1)
kept = os.path.getsize(part)
helper.run_once()
check('nothing more is fetched while it is paused', os.path.getsize(part) == kept)

helper = make_helper()          # the helper, or the whole server, restarted
helper.run_once()
check('after a restart it is still paused, with its list', status()['paused'] and len(status()['queue']) == 1)
ask('resume')
helper.run_once()
ranges = [r for p, r in kiwix.seen if p == P_GUT]
check('Resume continues from what was kept',
      ranges[-1] == 'bytes=%d-' % kept and matches('Leisure/Reading', 'gutenberg_en_lcc-pk_2026-03.zim'), ranges)
check('files of your own on the same shelf were never touched',
      'my notes.zim' in on_disk('Leisure/Reading') and 'oldproject_en_all_2020-01.zim' in on_disk('Leisure/Reading'))

print('\n--- new titles ---')
download(want('ifixit_en_all', '2026-05', 'Religion'), want('phet_en_all', '2026-07a', 'Education'))
check('a new title goes on the shelf chosen for it',
      on_disk('Religion') == ['ifixit_en_all_2026-05.zim'] and matches('Religion', 'ifixit_en_all_2026-05.zim'),
      on_disk('Religion'))
check('several files are taken one after another', 'phet_en_all_2026-07a.zim' in on_disk('Education'))
check('a new title replaces nothing', log('installed')[0]['file'] == 'phet_en_all_2026-07a.zim'
      and 'replaced' not in log('installed')[0], log('installed')[0])

print('\n--- a data limit ---')
P_BIG = kiwix.publish('wikivoyage', 'wikivoyage_en_all_maxi', '2026-04', 180000, 'Wikivoyage')
ask('check')
helper.run_once()
download(want('wikivoyage_en_all_maxi', '2026-04', 'Wiki'), cap_gb=0.0001)      # 100 kB
part = os.path.join(LIBRARY, 'Wiki', 'wikivoyage_en_all_maxi_2026-04.zim.part')
st = status()
check('the download pauses when the limit is reached',
      st['paused'] and 'data limit' in st['pause_reason'] and os.path.exists(part)
      and 100000 <= os.path.getsize(part) < 180000, (st['pause_reason'], os.path.exists(part)))
ask('resume', cap_gb=0)
helper.run_once()
check('and finishes once Resume is pressed', matches('Wiki', 'wikivoyage_en_all_maxi_2026-04.zim')
      and status()['queue'] == [] and not status()['paused'], on_disk('Wiki'))

print('\n--- not enough room ---')
P_ROOM = kiwix.publish('other', 'bigthing_en_all', '2026-08', 120000, 'Big Thing')
ask('check')
helper.run_once()
helper = make_helper(LIBRARY_FREE_MARGIN_MB=str(10 ** 12))      # as if the disk were full
kiwix.seen.clear()
download(want('bigthing_en_all', '2026-08', 'Education'))
st = status()
check('a file there is no room for is not started',
      st['paused'] and 'Not enough room' in st['pause_reason'] and kiwix.seen == []
      and 'bigthing_en_all_2026-08.zim.part' not in on_disk('Education'), st['pause_reason'])
ask('stop')
helper.run_once()
check('Stop clears the list', status()['queue'] == [] and not status()['paused'] and status()['state'] == 'idle')
helper = make_helper()

print('\n--- the connection never comes back ---')
kiwix.down = True
download(want('bigthing_en_all', '2026-08', 'Education'))
st = status()
check('after its tries, the helper pauses and says why rather than failing the file',
      st['paused'] and 'Gave up after 4 tries' in st['pause_reason'] and len(st['queue']) == 1, st['pause_reason'])
kiwix.down = False
ask('resume')
helper.run_once()
check('and the same file goes through when the connection is back',
      matches('Education', 'bigthing_en_all_2026-08.zim'), on_disk('Education'))

print('\n--- a mirror, and a file Kiwix has withdrawn ---')
P_MIRROR = kiwix.publish('other', 'mirrored_en_all', '2026-08', 90000, 'Mirrored')
P_GONE = kiwix.publish('other', 'withdrawn_en_all', '2026-08', 90000, 'Withdrawn')
kiwix.redirect.add(P_MIRROR)
kiwix.gone.add(P_GONE)
ask('check')
helper.run_once()
kiwix.seen.clear()
download(want('withdrawn_en_all', '2026-08', 'Education'), want('mirrored_en_all', '2026-08', 'Education'))
check('a withdrawn file is logged as failed and the next one still goes',
      'withdrawn_en_all_2026-08.zim' not in on_disk('Education')
      and any('no longer has this file' in e['detail'] for e in log('failed')), log('failed')[:1])
check('a download sent on to a mirror is followed, and still verified',
      matches('Education', 'mirrored_en_all_2026-08.zim')
      and any(p.startswith('/mirror') for p, _ in kiwix.seen), kiwix.seen)

print('\n--- instructions are not trusted ---')
before_all = {folder: on_disk(folder) for folder in ('Education', 'Wiki', 'Religion', 'Leisure/Reading')}
kiwix.seen.clear()
outside = os.path.join(WORK, 'outside')
os.makedirs(outside)
download(want('wikivoyage_en_all_nopic', '2026-04', '../outside'),
         want('wikivoyage_en_all_nopic', '2026-04', '/etc'),
         want('wikivoyage_en_all_nopic', '2026-04', 'No Such Shelf'),
         want('nothing_en_all', '2026-01', 'Education'),
         want('wikivoyage_en_all_nopic', '2099-01', 'Education'),
         'not even a dict')
check('a folder outside the library, a made-up title and a wrong release are all refused',
      kiwix.seen == [] and os.listdir(outside) == [] and status()['queue'] == []
      and {folder: on_disk(folder) for folder in before_all} == before_all, (kiwix.seen, os.listdir(outside)))
check('each refusal is logged', len(log('refused')) >= 6, len(log('refused')))

catalog = shared.read_json(files.catalog)
for entry in catalog['entries']:
    if entry['stem'] == 'wikivoyage_en_all_nopic':
        entry['url'] = 'http://evil.example.com/zim/wikivoyage/wikivoyage_en_all_nopic_2026-04.zim'
shared.write_json(files.catalog, catalog)
download(want('wikivoyage_en_all_nopic', '2026-04', 'Education'))
check('an address that is not one of Kiwix\'s is refused even if it is in the catalog file',
      status()['queue'] == [] and 'wikivoyage_en_all_nopic_2026-04.zim' not in on_disk('Education')
      and any("not one of Kiwix's" in e['detail'] for e in log('refused')))
strict = make_helper(LIBRARY_ALLOW_HTTP='0')
check('outside testing, only https addresses are accepted',
      not strict._url_allowed('http://download.kiwix.org/zim/x.zim')
      and make_helper(LIBRARY_ALLOWED_HOSTS='kiwix.org')._url_allowed('http://lb.download.kiwix.org/zim/x.zim')
      and not make_helper(LIBRARY_ALLOWED_HOSTS='kiwix.org')._url_allowed('http://notkiwix.org/zim/x.zim')
      and not make_helper(LIBRARY_ALLOWED_HOSTS='kiwix.org')._url_allowed('http://kiwix.org.evil.com/x.zim'))
ask('check')
helper.run_once()

print('\n--- restarting the library servers ---')
check('with no control of Docker, shelves wait for a restart by hand',
      {n['folder'] for n in status()['restart_needed']} >= {'Education', 'Wiki', 'Religion', 'Leisure/Reading'},
      status()['restart_needed'])
ok, why = helper.restart_container('kiwix_server_education')
check('and a restart request is declined with the reason', not ok and 'control of Docker' in why, why)
said = [e for e in log('error') if 'could not restart kiwix_server_education' in e.get('detail', '')]
check('the log says so once per shelf, not on every pass', len(said) == 1, said)

waiting = sorted('/containers/%s/restart?t=10' % n['container'] for n in status()['restart_needed'])
docker = FakeDocker(DOCKER_SOCK)
helper = make_helper()
check('once the Docker socket is there the helper sees it', helper.docker_available() and status() is not None)
helper.run_once()
check('and the shelves that were waiting are restarted without being asked',
      status()['restart_needed'] == [] and len(waiting) >= 4 and sorted(docker.calls) == waiting, docker.calls)
check('each restart is in the log', len(log('restarted')) == len(waiting), log('restarted'))

docker.calls.clear()
kiwix.publish('other', 'pairone_en_all', '2026-08', 60000, 'Pair One')
kiwix.publish('other', 'pairtwo_en_all', '2026-08', 60000, 'Pair Two')
ask('check')
helper.run_once()
seen_during = {}
kiwix.on_block = lambda zim, sent: seen_during.setdefault(zim, list(docker.calls))
download(want('pairone_en_all', '2026-08', 'Religion'), want('pairtwo_en_all', '2026-08', 'Religion'))
kiwix.on_block = None
check('two new files for one shelf: it is restarted once, after the second (2026-10-15)',
      docker.calls == ['/containers/kiwix_server_religion/restart?t=10'], docker.calls)
during = [calls for zim, calls in seen_during.items() if 'pairtwo' in str(zim)]
check('no restart while the second file for that shelf was still coming', during == [[]], seen_during)
check('nothing is left waiting', status()['restart_needed'] == [], status()['restart_needed'])

print('\n--- when Docker turns a restart down ---')
docker.calls.clear()
docker.answer = 500
kiwix.publish('other', 'pairone_en_all', '2026-08a', 60000, 'Pair One')
ask('check')
helper.run_once()
download(want('pairone_en_all', '2026-08a', 'Religion'))
need = status()['restart_needed']
check('the file is still installed and the shelf is listed with what Docker said',
      matches('Religion', 'pairone_en_all_2026-08a.zim') and len(need) == 1 and '500' in need[0].get('error', ''), need)
for _ in range(5):
    helper.run_once()
check('Docker is not asked again on every pass', len(docker.calls) == 1, docker.calls)
docker.answer = 204
quick = make_helper(LIBRARY_RESTART_RETRY_SECONDS='0')
quick.run_once()
check('it is tried again after a wait, and goes through',
      len(docker.calls) == 2 and status()['restart_needed'] == [], docker.calls)
helper = make_helper()

print('\n--- with automatic restart switched off ---')
docker.calls.clear()
ask('settings', auto_restart=False)
kiwix.publish('other', 'pairtwo_en_all', '2026-09', 60000, 'Pair Two')
ask('check')
helper.run_once()
download(want('pairtwo_en_all', '2026-09', 'Religion'))
check('a shelf waits, and Docker is left alone',
      docker.calls == [] and [n['folder'] for n in status()['restart_needed']] == ['Religion']
      and status()['settings']['auto_restart'] is False, (docker.calls, status()['restart_needed']))
ask('restart', container='kiwix_server_religion')
helper.run_once()
check('a restart asked for from the manager is carried out',
      docker.calls == ['/containers/kiwix_server_religion/restart?t=10'] and status()['restart_needed'] == [],
      docker.calls)
ask('restart', container='nginx')
ask('restart', container='kiwix_server_wiki; rm -rf /')
helper.run_once()
check('only the library servers can be restarted, never anything else', len(docker.calls) == 1, docker.calls)
ask('settings', auto_restart=True)
helper.run_once()
docker.calls.clear()

print('\n--- old copies are never kept ---')
ask('settings', auto_restart=True, keep_old=True)
kiwix.publish('other', 'pairone_en_all', '2026-09', 60000, 'Pair One')
ask('check')
helper.run_once()
check('a "keep the old file" left from before is ignored and dropped', 'keep_old' not in status()['settings'],
      status()['settings'])
download(want('pairone_en_all', '2026-09', 'Religion'))
check('the release it replaces is removed',
      'pairone_en_all_2026-08a.zim' not in on_disk('Religion') and 'pairone_en_all_2026-09.zim' in on_disk('Religion'),
      on_disk('Religion'))
# An older copy left behind from before, and one stray older release besides the one replaced.
install('Religion', 'pairone_en_all_2026-01.zim')
install('Religion', 'pairone_en_all_2026-05.zim')
install('Religion', 'solo_en_all_2025-01.zim')
install('Religion', 'notes for pairone.zim')
helper.rescan()
older = [i['filename'] for i in shared.older_copies(shared.scan_library(LIBRARY))]
check('older copies are found: same shelf, same title, an earlier date', sorted(older) == [
    'pairone_en_all_2026-01.zim', 'pairone_en_all_2026-05.zim'], older)
docker.calls.clear()
ask('remove_older')
helper.run_once()
check('"remove older copies" removes exactly those',
      on_disk('Religion') == sorted(['ifixit_en_all_2026-05.zim', 'notes for pairone.zim', 'pairone_en_all_2026-09.zim', 'pairtwo_en_all_2026-09.zim',
                                     'solo_en_all_2025-01.zim']), on_disk('Religion'))
check('the newest copy of each title, single titles and your own files are untouched',
      matches('Religion', 'pairone_en_all_2026-09.zim') and matches('Religion', 'solo_en_all_2025-01.zim'))
check('it is logged with what was freed', log('removed_older') and '2 older file(s)' in log('removed_older')[-1]['detail'],
      log('removed_older'))
check('and the shelf is restarted so its server lets go of the old file',
      '/containers/kiwix_server_religion/restart?t=10' in docker.calls, docker.calls)
install('Religion', 'pairone_en_all_2026-02.zim')
helper.rescan()
ask('settings', auto_restart=False)
helper.run_once()


# --- the manager's pages ----------------------------------------------------------

print('\n--- the manager pages ---')
os.makedirs(os.path.join(WORK, 'Standard_Forms'))
os.chdir(WORK)
os.environ.update({
    'FLASK_ENV': 'production', 'SECRET_KEY': 'test-secret', 'STANDARD_FORMS_PATH': os.path.join(WORK, 'Standard_Forms'),
    'ADMIN_PASSWORD': 'admin-test-pw', 'OPERATOR_PASSWORD': 'operator-test-pw',
    'PAT_BASE_URL': 'http://127.0.0.1:9', 'RRI_STATION_CALL': 'KJ6TTN', 'RRI_ORIGIN_PLACE': 'LA CA',
    'RRI_TICK_SECONDS': '0',
})
for stale in ('BASE_PATH', 'APPLICATION_ROOT', 'RRI_DATA_ROOT', 'PAT_DATA_DIR', 'FORMS_CONFIG_PATH'):
    os.environ.pop(stale, None)

os.environ["LIBRARY_SHELVES_FILE"] = SHELVES  # the test shelves, not the server's
import app as app_module            # noqa: E402
import library_manager              # noqa: E402

app = app_module.app
client = app.test_client()
with app.app_context():
    check('the pages and the helper share one folder',
          os.path.realpath(library_manager.files().dir) == os.path.realpath(STATE), library_manager.files().dir)

resp = client.get('/manager/library')
check('the library page needs a login', resp.status_code == 302 and '/login' in resp.headers['Location'])
resp = client.post('/manager/library/check')
check('and so does asking for a check', resp.status_code == 302 and os.listdir(files.requests) == [])

client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
html = client.get('/manager/library').get_data(as_text=True)
check('an operator can see the library', 'Offline library' in html and 'Kiwix ZIMs installed' in html)
check('and is still shown as logged in on it', 'Logout' in html and 'Admin Login' not in html)
client.post('/manager/library/check')
client.post('/manager/library/start', data={'item': 'bigthing_en_all|2026-08|Education', 'unmetered': '1', 'understand': '1'})
client.post('/manager/library/control', data={'action': 'restart', 'container': 'kiwix_server'})
client.post('/manager/library/control', data={'action': 'settings', 'auto_restart': '1'})
check('but cannot check, start, restart or change settings', os.listdir(files.requests) == [], os.listdir(files.requests))
# 2026-10-16: operators may pause, carry on and cancel downloads.
client.post('/manager/library/control', data={'action': 'stop'})
reqs = [shared.read_json(os.path.join(files.requests, n), {}) for n in os.listdir(files.requests)]
check('an operator can cancel (stop) the downloads', [r.get('action') for r in reqs] == ['stop'], reqs)
for n in os.listdir(files.requests):
    os.remove(os.path.join(files.requests, n))
client.get('/logout')

client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
kiwix.publish('wikipedia', 'wikipedia_en_all_maxi', '2026-09', 500000, 'Wikipedia')
kiwix.publish('videos', 'khan_en_all', '2026-09', 80000, 'Khan Academy')
resp = client.post('/manager/library/check', follow_redirects=True)
check('"Check for updates" leaves an instruction for the helper',
      resp.status_code == 200 and len(os.listdir(files.requests)) == 1)
helper.run_once()
html = client.get('/manager/library').get_data(as_text=True)
check('the page shows the shelves by their names', 'Wikipedia' in html and 'Leisure: reading' in html
      and 'folder: Leisure/Reading' in html)
check('and which files have a newer release, with the size to download',
      'value="wikipedia_en_all_maxi|2026-09|Wiki"' in html and '500 KB' in html
      and 'value="khan_en_all|2026-09|Education"' in html)
check('files that are current have no tick box', 'value="ifixit_en_all|' not in html and 'up to date' in html)
check('a tick box for all updates, and one in the header of each shelf with updates',
      'id="tickAllUpdates"' in html and 'aria-label="Tick every update on Wikipedia"' in html
      and 'aria-label="Tick every update on Education"' in html
      and 'aria-label="Tick every update on Leisure: reading"' not in html)
wiki_box = re.search(r'id="tickShelf(\d+)" aria-label="Tick every update on Wikipedia"', html)
check('the shelf box goes with that shelf\'s own updates only',
      wiki_box is not None and re.search(r'value="wikipedia_en_all_maxi\|2026-09\|Wiki"\s+data-shelf="%s"' % wiki_box.group(1), html)
      is not None)
check('the older copy left on Religion is listed with a button to remove it',
      'Older copies taking up space' in html and 'pairone_en_all_2026-02.zim' in html and 'value="remove_older"' in html)
check('your own files are shown as not managed', 'not a Kiwix file name' in html and 'no longer in Kiwix' in html)
check('it says checking is safe on a metered link and downloading is not',
      'safe on a metered connection' in html and 'Downloading is not' in html)

resp = client.post('/manager/library/review', data={})
check('choosing nothing goes nowhere', resp.status_code == 302 and os.listdir(files.requests) == [])
st = status()
st['avg_speed_bps'] = 1250000          # as if the last download had run at 10 Mbps
shared.write_json(files.status, st)
resp = client.post('/manager/library/review', data={'item': ['wikipedia_en_all_maxi|2026-09|Wiki',
                                                             'khan_en_all|2026-09|Education']})
html = resp.get_data(as_text=True)
check('ticking files leads to a confirmation page, not a download',
      resp.status_code == 200 and 'Before this download starts' in html and os.listdir(files.requests) == [])
check('which states the total size', '580 KB' in html and '2 file(s)' in html)
check('how long it is likely to take at several speeds, and at the speed last measured',
      '5 Mbps' in html and '25 Mbps' in html and '100 Mbps' in html
      and '10.0 Mbps' in html and 'measured last time' in html)
check('the room on the disk and the largest file', 'Room on the disk' in html and 'largest single file' in html)
check('what each file replaces', 'wikipedia_en_all_maxi_2026-02.zim' in html)
check('and asks about a metered connection', 'not on a metered connection' in html and 'name="unmetered"' in html)

picks = {'item': ['wikipedia_en_all_maxi|2026-09|Wiki', 'khan_en_all|2026-09|Education']}
resp = client.post('/manager/library/start', data=dict(picks, understand='1'))
check('without the metered-connection tick it will not start',
      resp.status_code == 400 and b'not on a metered connection' in resp.data and os.listdir(files.requests) == [])
resp = client.post('/manager/library/start', data=dict(picks, unmetered='1'))
check('nor without the tick that the size and time have been read',
      resp.status_code == 400 and os.listdir(files.requests) == [])
resp = client.post('/manager/library/start', data=dict(picks, unmetered='1', understand='1', cap_gb='lots'))
check('a data limit has to be a number', resp.status_code == 400 and os.listdir(files.requests) == [])
resp = client.post('/manager/library/start', data={'item': ['wikipedia_en_all_maxi|2026-09|../outside'],
                                                   'unmetered': '1', 'understand': '1'})
check('a folder that is not in the library is refused by the page too',
      resp.status_code == 302 and os.listdir(files.requests) == [])
resp = client.post('/manager/library/start', data=dict(picks, unmetered='1', understand='1'), follow_redirects=True)
requests = [shared.read_json(os.path.join(files.requests, n)) for n in os.listdir(files.requests)]
check('with both ticks the download is handed to the helper',
      len(requests) == 1 and requests[0]['action'] == 'download' and requests[0]['confirm_unmetered'] is True
      and requests[0]['by'] == 'admin' and len(requests[0]['items']) == 2 and b'Download started' in resp.data,
      requests)
check('the instruction names titles and shelves only, never an address or a path',
      all(set(i) == {'stem', 'date', 'folder'} for i in requests[0]['items']), requests[0]['items'])

seen_progress = []
real_tick = helper._tick


def tick_and_look():
    """Look at the page from inside the download, as someone watching would."""
    real_tick()
    if not seen_progress and helper.current and helper.current.get('done', 0) > 200000:
        helper.write_status(force=True)
        page = client.get('/manager/library').get_data(as_text=True)
        seen_progress.append((client.get('/manager/library/status.json').get_json(), page))


helper._tick = tick_and_look
helper.run_once()
helper._tick = real_tick
live, page = seen_progress[0]
check('while it runs, the page shows progress',
      live['state'] == 'downloading' and live['progress']['filename'] == 'wikipedia_en_all_maxi_2026-09.zim'
      and 0 < live['progress']['percent'] < 100 and live['queued'] == 2, live)
check('with the list, and Pause and Stop', 'Downloading' in page and 'value="pause"' in page and 'value="stop"' in page
      and 'on the list' in page)
html = client.get('/manager/library').get_data(as_text=True)
check('afterwards both files are in place and shown as current',
      matches('Wiki', 'wikipedia_en_all_maxi_2026-09.zim') and matches('Education', 'khan_en_all_2026-09.zim')
      and 'wikipedia_en_all_maxi_2026-02.zim' not in on_disk('Wiki')
      and 'value="wikipedia_en_all_maxi|' not in html)
check('the shelves that changed are listed as needing a restart, with the command and a button',
      'Restart needed' in html and 'docker restart kiwix_server_wiki' in html
      and 'docker restart kiwix_server_education' in html and 'Restart now' in html)
check('and the log on the page says what happened',
      'Installed wikipedia_en_all_maxi_2026-09.zim in Wiki, replacing wikipedia_en_all_maxi_2026-02.zim' in html
      and 'Download started by admin' in html)

print('\n--- adding new titles from the page ---')
html = client.get('/manager/library/new').get_data(as_text=True)
check('the new titles page lists what is not in the library',
      'Wikivoyage' in html and 'wikivoyage_en_all_maxi_2026-04.zim' not in html.split('Put it on shelf')[1]
      or 'Withdrawn' in html, html[:0])
html = client.get('/manager/library/new?q=withdrawn').get_data(as_text=True)
check('it can be searched', 'withdrawn_en_all_2026-08.zim' in html and 'Mirrored' not in html)
check('each title has a shelf to choose', 'name="folder:withdrawn_en_all"' in html and '>Religion<' in html)
check('nothing in another language, and only the largest size, is offered',
      'wikipedia_fr_all' not in client.get('/manager/library/new').get_data(as_text=True)
      and 'wikipedia_en_all_nopic' not in client.get('/manager/library/new').get_data(as_text=True))
html = client.get('/manager/library/new?q=ted').get_data(as_text=True)
check('a book in many languages (like African Storybooks) is offered, marked as such',
      'name="folder:ted_mul_all"' in html and 'many languages' in html, html[-600:])
kiwix.publish('gutenberg', 'gutenberg_en_lcc-a', '2026-11', 90000, 'Project Gutenberg Library', 'General works')
kiwix.publish('gutenberg', 'gutenberg_en_lcc-b', '2026-11', 80000, 'Project Gutenberg Library', 'Philosophy')
client.post('/manager/library/check')
helper.run_once()
html = client.get('/manager/library/new?q=gutenberg').get_data(as_text=True)
check('sections of one collection fold under one line, each labelled as a section (2026-11-20)',
      'Project Gutenberg Library' in html and '2 titles in this collection' in html and 'Section: lcc-a' in html
      and 'not a smaller copy' in html and 'data-bs-toggle="collapse"' in html
      and 'Tick all 2' in html and 'shelf for all of them' in html, html[-1500:])

print('\n--- complete editions and sections (2026-11-20) ---')
z = lambda n, size=1000, folder='Books': dict(shared.parse_zim_name(n), filename=n, size=size, folder=folder, title='Project Gutenberg Library')
have = [z('gutenberg_mul_all_2025-11.zim', 200)]
parts = [dict(z('gutenberg_en_lcc-a_2026-11a.zim'), project='gutenberg'), dict(z('gutenberg_en_lcc-b_2026-11a.zim'), project='gutenberg')]
g = shared.group_new_titles(have, parts)
check('a complete copy in many languages holds the English sections: one group, marked covered, newer noted',
      len(g) == 1 and g[0]['covered_by']['filename'] == 'gutenberg_mul_all_2025-11.zim'
      and all(m['covered'] for m in g[0]['members']), g)
g = shared.group_new_titles([z('gutenberg_en_lcc-a_2025-01.zim')], [dict(z('gutenberg_en_all_2026-11.zim'), project='gutenberg')])
check('the complete edition offered says which sections you already have', len(g[0]['parts_have']) == 1 and g[0]['has_complete'], g)
check('a mini copy does not count as holding the sections',
      not shared.group_new_titles([z('wikipedia_en_all_mini_2026-01.zim')], [z('wikipedia_en_medicine_maxi_2026-01.zim')])[0]['covered_by'])
check('separate sites are separate collections, not sections of each other',
      len(shared.group_new_titles([], [z('chess.stackexchange.com_en_all_2026-07.zim'), z('poker.stackexchange.com_en_all_2026-08.zim')])) == 2)
check('plain words for what a file is',
      shared.edition_text(z('wikipedia_en_all_maxi_2026-08.zim')) == 'Complete · English · with pictures'
      and shared.edition_text(z('gutenberg_mul_all_2025-11.zim')) == 'Complete · many languages'
      and shared.edition_text(z('gutenberg_en_lcc-b_2026-11a.zim')) == 'Section: lcc-b · English')
cat = [dict(z('wikivoyage_en_all_maxi_2026-09.zim', 900)), dict(z('wikivoyage_en_all_mini_2026-09.zim', 90))]
nt = shared.new_titles([z('wikivoyage_en_all_mini_2026-01.zim', 80)], cat)
check('with only a small copy installed, the complete one is offered as its bigger version',
      len(nt) == 1 and nt[0]['flavour'] == 'maxi' and nt[0]['bigger_than'] == 'wikivoyage_en_all_mini_2026-01.zim', nt)
check('and the library list says a complete version exists',
      shared.compare([z('wikivoyage_en_all_mini_2026-01.zim')], cat)[0].get('bigger', {}).get('flavour') == 'maxi')
fl = ['entertainment', 'reference', 'tech']
check('a programming manual goes to Computers & Tech by default, not the first shelf in the alphabet',
      shared.suggest_shelf(dict(shared.parse_zim_name('devdocs_en_odin_2026-10.zim'), project='devdocs'), [], {}, fl) == 'tech')
check('a collection already on a shelf goes to that shelf',
      shared.suggest_shelf(dict(shared.parse_zim_name('devdocs_en_odin_2026-10.zim'), project='devdocs'),
                           [dict(shared.parse_zim_name('devdocs_en_python_2026-01.zim'), folder='reference')], {}, fl) == 'reference')
check('with nothing to go on, the first shelf',
      shared.suggest_shelf(dict(shared.parse_zim_name('odd_en_all_2026-10.zim'), project='other'), [], {}, fl) == 'entertainment')
check('with the complete one installed, nothing more is offered', shared.new_titles([z('wikivoyage_en_all_maxi_2026-01.zim')], cat) == [])

kiwix.publish('other', 'fresh_en_all', '2026-09', 70000, 'Fresh Title', 'Something new')
client.post('/manager/library/check')
helper.run_once()
resp = client.post('/manager/library/review', data={'new': ['fresh_en_all|2026-09'], 'folder:fresh_en_all': 'Religion'})
html = resp.get_data(as_text=True)
check('a ticked new title goes to the same confirmation page, as a new title on its shelf',
      resp.status_code == 200 and 'Fresh Title' in html and 'new title' in html
      and 'value="fresh_en_all|2026-09|Religion"' in html)
client.post('/manager/library/start', data={'item': ['fresh_en_all|2026-09|Religion'], 'unmetered': '1', 'understand': '1'})
helper.run_once()
check('and is installed there', matches('Religion', 'fresh_en_all_2026-09.zim'), on_disk('Religion'))

print('\n--- controls and settings from the page ---')
html_before_settings = client.get('/manager/library').get_data(as_text=True)
client.post('/manager/library/control', data={'action': 'settings', 'auto_restart': '1'})
helper.run_once()
check('ticking automatic restart reaches the helper', status()['settings'] == {'auto_restart': True},
      status()['settings'])
check('there is no "keep the old file" setting on the page any more', 'keep_old' not in html_before_settings
      and 'always removed' in html_before_settings)
html = client.get('/manager/library').get_data(as_text=True)
box = html[html.index('id="autoRestart"'):html.index('id="autoRestart"') + 60]
check('and the page shows it ticked, worded as one restart after the last new file',
      'checked' in box and 'once, after the last new file' in html, box)
client.post('/manager/library/control', data={'action': 'restart', 'container': 'nginx'})
check('the page will not pass on a restart of anything but a library server', os.listdir(files.requests) == [])
client.post('/manager/library/control', data={'action': 'settings'})
helper.run_once()

html = client.get('/manager').get_data(as_text=True)
check('the main manager page has the whole library on its Offline Resources tab',
      'Offline Resources' in html and 'Kiwix ZIMs installed' in html and 'id="tab-wiki"' in html)
resp = client.post('/manager/library/check')
check('a library action comes back to the Wiki tab', resp.status_code == 302
      and resp.headers['Location'].endswith('/manager?tab=wiki'), resp.headers.get('Location'))

print('\n--- the helper is not running ---')
st = status()
st['helper_at'] = '2020-01-01T00:00:00Z'
shared.write_json(files.status, st)
html = client.get('/manager/library').get_data(as_text=True)
check('the page says so plainly', 'The download helper is not running' in html and 'It last reported at' in html)
check('and the check button is switched off', re.search(r'<button (title="[^"]*" )?type="submit" class="btn btn-primary" disabled>', html) is not None)
html = client.get('/manager').get_data(as_text=True)
check('as does the main manager page', 'The download helper is not running' in html)

print('\n--- make a ZIM from a website (2026-10-16) ---')
ZIM = os.path.join(STATE, 'zim')
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
html = client.get('/manager').get_data(as_text=True)
check('the card is live: a form with the shelves, no longer marked Planned',
      'id="zimCard"' in html and 'name="url"' in html and 'value="Education"' in html
      and 'Not working yet' not in html.split('id="zimCard"')[1].split('Library log')[0])
check('and says the copier has not started yet', 'has not started yet' in html)
resp = client.post('/manager/library/zim', data={'url': 'https://www.ready.gov/hurricanes', 'title': 'Ready.gov hurricanes',
                                                 'folder': 'Education', 'scope': 'prefix', 'depth': '2', 'pages': '300'})
reqs = os.listdir(os.path.join(ZIM, 'requests'))
req = shared.read_json(os.path.join(ZIM, 'requests', reqs[0])) if reqs else {}
check('Start leaves a request for the copier', resp.status_code == 302 and len(reqs) == 1
      and req.get('url') == 'https://www.ready.gov/hurricanes' and req.get('pages') == 300 and req.get('by') == 'admin', req)
html = client.get('/manager').get_data(as_text=True)
check('and shows it as waiting, with a Stop button', 'Ready.gov hurricanes' in html and 'Waiting' in html
      and '/manager/library/zim/%s/cancel' % req.get('id') in html)
client.post('/manager/library/zim/%s/cancel' % req['id'])
check('Stop before it starts just withdraws it', os.listdir(os.path.join(ZIM, 'requests')) == [])
for bad in ({'url': 'http://192.168.10.1/'}, {'url': 'not a url'}, {'folder': 'Nowhere'}, {'depth': '9'}, {'title': ''}):
    form = {'url': 'https://www.ready.gov/', 'title': 'x', 'folder': 'Education', 'scope': 'prefix', 'depth': '2', 'pages': '100'}
    form.update(bad)
    client.post('/manager/library/zim', data=form)
check('bad requests are refused at once', os.listdir(os.path.join(ZIM, 'requests')) == [])
shared.write_json(os.path.join(ZIM, 'status.json'), {'at': shared.utc_now(), 'docker': True, 'image_ready': True,
                                                     'image': 'ghcr.io/openzim/zimit:3.1.3', 'free_bytes': 10 ** 12})
shared.write_json(os.path.join(ZIM, 'jobs.json'), {'jobs': [
    {'id': 'aaa111', 'url': 'https://www.cdc.gov/x', 'title': 'CDC guide', 'folder': 'Education', 'scope': 'host', 'depth': 3,
     'pages': 500, 'state': 'done', 'file': 'local_cdc-guide_2026-10.zim', 'size': 52000000, 'finished_at': '2026-10-16T08:00:00Z'},
    {'id': 'bbb222', 'url': 'https://bad.example.org/', 'title': 'Broken site', 'folder': 'Wiki', 'scope': 'prefix', 'depth': 2,
     'pages': 100, 'state': 'failed', 'error': 'Zimit stopped with code 2', 'log_tail': 'page load timeout'},
    {'id': 'ccc333', 'url': 'https://www.ready.gov/', 'title': 'Ready running', 'folder': 'Education', 'scope': 'prefix', 'depth': 2,
     'pages': 500, 'state': 'running', 'progress': {'done': 40, 'total': 160}, 'started_at': '2026-10-16T08:10:00Z'}]})
html = client.get('/manager').get_data(as_text=True)
card = html.split('id="zimCard"')[1].split('Library log')[0]
check('a running copy shows its progress', '40 of 160 pages' in card and 'width: 25%' in card and 'Ready</span>' in card)
check('a finished one shows its file and shelf', 'local_cdc-guide_2026-10.zim' in card and '52.0 MB' in card)
check('a failed one shows why, with what Zimit said', 'Zimit stopped with code 2' in card and 'page load timeout' in card)
check('the card offers a website or a YouTube channel', 'name="kind"' in card and 'value="youtube"' in card and 'name="channel"' in card)
check('and says how to set the YouTube key while none is set', 'set-youtube-key' in card)
client.post('/manager/library/zim', data={'kind': 'youtube', 'channel': 'https://www.youtube.com/@ReadyGov', 'title': 'Ready.gov videos',
                                          'folder': 'Education', 'since': '1y', 'small': '1'})
reqs = os.listdir(os.path.join(ZIM, 'requests'))
req = shared.read_json(os.path.join(ZIM, 'requests', reqs[0])) if reqs else {}
check('a YouTube channel can be asked for', len(reqs) == 1 and req.get('kind') == 'youtube'
      and req.get('url') == 'https://www.youtube.com/@ReadyGov' and req.get('since') == '1y' and req.get('small') is True
      and 'depth' not in req, req)
html = client.get('/manager').get_data(as_text=True)
check('and shows as waiting, marked YouTube', 'Ready.gov videos' in html and 'videos from the last year' in html)
os.remove(os.path.join(ZIM, 'requests', reqs[0]))
client.post('/manager/library/zim', data={'kind': 'youtube', 'channel': 'https://evil.example.com/@x', 'title': 'x',
                                          'folder': 'Education', 'since': '1y'})
check('an address that is not YouTube is refused', os.listdir(os.path.join(ZIM, 'requests')) == [])
shared.write_json(os.path.join(ZIM, 'status.json'), {'at': shared.utc_now(), 'docker': True, 'image_ready': True,
                                                     'youtube_ready': True, 'youtube_key_set': True, 'free_bytes': 10 ** 12})
card = client.get('/manager').get_data(as_text=True).split('id="zimCard"')[1].split('Library log')[0]
check('once the key is set, the key note is gone', 'set-youtube-key' not in card)
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
html = client.get('/manager').get_data(as_text=True)
client.post('/manager/library/zim', data={'url': 'https://www.ready.gov/', 'title': 'x', 'folder': 'Education',
                                          'scope': 'prefix', 'depth': '2', 'pages': '100'})
client.post('/manager/library/zim/ccc333/cancel')
check('an operator sees the card but cannot start a copy',
      'Only an admin can start' in html and os.listdir(os.path.join(ZIM, 'requests')) == [])
check('an operator can cancel a copy (2026-10-16)', os.path.exists(os.path.join(ZIM, 'cancel', 'ccc333')))
client.get('/logout')

print('\n--- 22 Nov 2026: a book that keeps failing goes to the end of the list ---')
hm = make_helper(LIBRARY_MAX_RETRIES='0')
hm.q['paused'] = False
hm.q['items'] = [{'id': 'stuck1', 'filename': 'gutenberg_en_all_2026-01.zim', 'folder': 'education', 'url': 'x', 'status': 'queued'},
                 {'id': 'next02', 'filename': 'other_en_all_2026-01.zim', 'folder': 'education', 'url': 'y', 'status': 'queued'}]
_tries = []


def _dl(item):
    _tries.append(item['id'])
    if item['id'] == 'stuck1' and 'next02' not in _tries:      # works again later (the test must end)
        raise library_helper.Retry('connection lost: The read operation timed out')


hm.download = _dl
hm.rescan = lambda: None
hm.work()
check('after %d tries in a row the stuck book goes to the end and the next one is done' % library_helper.MOVE_TO_END_AFTER,
      _tries[:library_helper.MOVE_TO_END_AFTER + 1] == ['stuck1'] * library_helper.MOVE_TO_END_AFTER + ['next02'], _tries)
check('then it is tried again from the end of the list', _tries[-1] == 'stuck1' and not hm.q['items'], (_tries, hm.q['items']))
check('the move is in the library log', any('moved_to_end' in line for line in open(files.log, encoding='utf-8')))

print('\n--- 22 Nov 2026: the watchdog restarts a helper that has done nothing for too long ---')
hw = make_helper(LIBRARY_WATCHDOG_MINUTES='10')
check('a busy helper is left alone', hw.watchdog_check() is False)
hw.current = {'filename': 'gutenberg_en_all_2026-01.zim'}
check('10 minutes with nothing done: it restarts itself, and says why in the log',
      hw.watchdog_check(now=hw.alive + 601) is True
      and any('restarted_itself' in line and 'gutenberg_en_all' in line for line in open(files.log, encoding='utf-8')))
hw.current = None
hw._tick()
check('any work at all resets the clock', hw.watchdog_check(now=time.time() + 60) is False)
check('a watchdog of 0 minutes is off', make_helper(LIBRARY_WATCHDOG_MINUTES='0').cfg.watchdog_seconds == 0)

shutil.rmtree(WORK, ignore_errors=True)
print()
if fails:
    print(f'{len(fails)} FAILURE(S):')
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('all checks passed')
