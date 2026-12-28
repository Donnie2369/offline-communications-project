"""Copy from another station (24 Nov 2026): choose by section or one at a time, sorted by section or size, to fit.

Against a pretend station on https (its own share pages), with a real copy helper in this process.

    python3 tests/test_copy_from_20261124.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # posts bare forms (csrf_guard.py is tested on its own)
import http.server
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import copy_view  # noqa: E402
import station_copy as sc  # noqa: E402
import copy_helper  # noqa: E402

CODE = 'ABCDEFGHJKMN'
tmp = tempfile.mkdtemp()
SRC = os.path.join(tmp, 'src')
MB = 1000 * 1000


def put(part, rel, size):
    p = os.path.join(SRC, part, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(os.urandom(min(size, 4096)) * (size // 4096) + os.urandom(size % 4096))


put('library', 'medical/wikipedia_en_medicine_maxi_2026-01.zim', 3 * MB)
put('library', 'medical/mdwiki_en_all_2026-02.zim', 1 * MB)
put('library', 'medical/.shelter-section', 200)
put('library', 'reference/wikipedia_en_all_maxi_2026-01.zim', 9 * MB)
put('library', 'entertainment/gutenberg_en_all_2026-01.zim', 5 * MB)
put('filebrowser', 'Music/song.mp3', 2 * MB)
put('filebrowser', 'Maps/county.pdf', 500 * 1000)
put('recovery-kit', '1-operating-systems/ubuntu.iso', 1 * MB)
put('docker-images', 'forms.tar', 1 * MB)
put('docker-images', 'Raspberry_Pi_arm64/forms.tar', 1 * MB)
put('speech', 'voices/en_US-amy.onnx', 400 * 1000)

hits = []


class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def ok_code(self):
        return self.headers.get('X-Share-Code') == CODE

    def do_GET(self):
        hits.append(self.path)
        if not self.ok_code():
            self.send_response(401)
            self.end_headers()
            return
        from urllib.parse import unquote
        path = unquote(self.path)
        if path == '/forms/share/hello':
            body = json.dumps({'station': 'QTH', 'place': 'Simi Valley', 'expires': '2026-11-27T00:00:00Z',
                               'serial': 'in_test', 'parts': {p: {'present': True} for p in sc.PARTS}}).encode()
        elif path.startswith('/forms/share/list/'):
            part = path.rsplit('/', 1)[1]
            lines = ['# kj6ttn share list 1\t%s\n' % part]
            root = os.path.join(SRC, part)
            n = 0
            for cur, _, names in os.walk(root):
                for name in sorted(names):
                    full = os.path.join(cur, name)
                    lines.append('%d\t%d\t%s\n' % (os.path.getsize(full), int(os.path.getmtime(full)),
                                                     os.path.relpath(full, root)))
                    n += 1
            lines.append('# end\t%d\n' % n)
            body = ''.join(lines).encode()
        elif path.startswith('/share/'):
            part, rel = path[len('/share/'):].split('/', 1)
            full = os.path.join(SRC, part, rel)
            data = open(full, 'rb').read()
            rng = self.headers.get('Range')
            if rng:
                start = int(rng.split('=')[1].rstrip('-'))
                self.send_response(206)
                self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, len(data) - 1, len(data)))   # as nginx does
                data = data[start:]
            else:
                self.send_response(200)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


key, crt = os.path.join(tmp, 'k.pem'), os.path.join(tmp, 'c.pem')
subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', crt, '-days', '2',
                '-subj', '/CN=station.test'], check=True, capture_output=True)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fake)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(crt, key)
srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
srv.handle_error = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
ADDR = '127.0.0.1:%d' % srv.server_address[1]
sc._allow_loopback = True

DST = os.path.join(tmp, 'dst')
for d in ('library', 'filebrowser', 'recovery-kit', 'models'):
    os.makedirs(os.path.join(DST, d), exist_ok=True)
# already here: the small medical book
os.makedirs(os.path.join(DST, 'library', 'medical'))
shutil.copy(os.path.join(SRC, 'library', 'medical/mdwiki_en_all_2026-02.zim'),
            os.path.join(DST, 'library', 'medical/mdwiki_en_all_2026-02.zim'))

with app.app_context():
    STATE = copy_view.paths().dir
os.environ.update(COPY_STATE_DIR=STATE, COPY_DST_LIBRARY=os.path.join(DST, 'library'),
                  COPY_DST_FILEBROWSER=os.path.join(DST, 'filebrowser'),
                  COPY_DST_RECOVERY=os.path.join(DST, 'recovery-kit'),
                  COPY_DST_SPEECH=os.path.join(DST, 'models'), COPY_MACHINE='x86_64',
                  LIBRARY_STATE_DIR=os.path.join(tmp, 'libstate'))
shutil.rmtree(STATE, ignore_errors=True)
helper = copy_helper.Helper()
helper.room = lambda: {'free': ROOM[0] + 1000, 'reserve': 1000, 'room': ROOM[0]}
ROOM = [100 * MB]


def pump(seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        for req in helper.take_requests():
            helper.handle(req)
        if not helper.busy() and not os.listdir(helper.p.requests):
            return
        time.sleep(0.1)


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def page():
    return client.get('/manager?tab=wiki').get_data(as_text=True)


def card():
    return client.get('/manager/card/copyfrom').get_data(as_text=True)


print('\n--- the card ---')
login('operator')
check('an operator does not see it', 'id="copyFromCard"' not in page())
check('an operator cannot start a look', client.post('/manager/copy-from/look', data={'address': ADDR, 'code': CODE})
      .status_code == 302 and not os.path.exists(os.path.join(STATE, 'secret.json')))
login('admin')
helper.say(force=True)
html = page()
check('an admin sees it', 'id="copyFromCard"' in html and 'Copy from another station' in html)
check('it says how to get a code', 'Share with a new server' in html and 'Make a code' in html)
check('it says how to connect (14 Dec: the two LAN 1 ports, not Wi-Fi)', 'LAN 1 (internet) ports' in html and 'Not Wi-Fi' in html)

print('\n--- the address ---')
for bad in ('8.8.8.8', 'example.com', 'http://192.168.1.2/x'):
    try:
        sc._allow_loopback = False
        sc.check_address(bad)
        ok = False
    except sc.Problem:
        ok = True
    check('refused: %s' % bad, ok)
sc._allow_loopback = True
check('a local address is taken', sc.check_address('192.168.208.83') == 'https://192.168.208.83')

print('\n--- look ---')
r = client.post('/manager/copy-from/look', data={'address': ADDR, 'code': 'abcd-efgh-jkmn'})
check('code typed with dashes and small letters is taken', r.status_code == 302 and
      json.load(open(os.path.join(STATE, 'secret.json')))['code'] == CODE)
check('the code file is private', oct(os.stat(os.path.join(STATE, 'secret.json')).st_mode & 0o777) == '0o600')
pump()
html = card()
check('the code is never on the page', CODE not in html)
check('the station is named', 'QTH' in html and 'Simi Valley' in html)
check('sections: shelves, File Browser, Recovery Kit, programs, translator',
      all(x in html for x in ('Library: Health &amp; Medicine', 'Library: Reference', 'File Browser', 'Recovery Kit',
                                "This server&#39;s programs", 'Translator voices and models')))
check('a parent tick per section', html.count('class="form-check-input cf-group"') == 7)
check('books have readable names', 'Wikipedia medicine (maxi, 2026-01)' in html)
check('a book already here is shown, not tickable', 'already here' in html and 'value="library:medical/mdwiki_en_all_2026-02.zim"' not in html)
check('the Show list: by section, or largest first', 'value="section"' in html and 'value="size"' in html)
check('index files are not their own row', 'Index and cover files' not in html)
check('only this processor\'s programs', '1.0 MB' in html)
cat = json.load(open(os.path.join(STATE, 'catalog.json')))
prog = [i for i in cat['items'] if i['part'] == 'docker-images'][0]
check('the Pi set is left out on a PC', len(prog['files']) == 1)
check('nothing ticked to start (6 Dec 2026)', cat['picks'] == [])

print('\n--- a smaller drive ---')
ROOM[0] = 8 * MB
client.post('/manager/copy-from/look', data={'address': ADDR, 'code': ''})
pump()
cat = json.load(open(os.path.join(STATE, 'catalog.json')))
check('a smaller drive: still nothing ticked to start', cat['picks'] == [])
check('Wikipedia (9 MB) is not ticked', 'library:reference/wikipedia_en_all_maxi_2026-01.zim' not in cat['picks'])
r = client.post('/manager/copy-from/copy', data={'pick': ['library:reference/wikipedia_en_all_maxi_2026-01.zim']})
pump()
check('too much is refused before anything is copied', not os.path.exists(os.path.join(DST, 'library', 'reference')))
st = json.load(open(os.path.join(STATE, 'status.json')))
check('it says why, plainly', st.get('state') == 'error' and 'not enough room' in st.get('error', '')
      and 'Untick some' in card())

print('\n--- copy what was chosen ---')
hits.clear()
ids = ['library:medical/wikipedia_en_medicine_maxi_2026-01.zim', 'filebrowser:Maps']
client.post('/manager/copy-from/copy', data={'pick': ids})
pump(30)
st = json.load(open(os.path.join(STATE, 'status.json')))
check('done', st.get('state') == 'done' and st.get('missing') == 0)
check('the book arrived, same size', os.path.getsize(os.path.join(DST, 'library/medical/wikipedia_en_medicine_maxi_2026-01.zim')) == 3 * MB)
check('its shelf\'s own small files came along', os.path.exists(os.path.join(DST, 'library/medical/.shelter-section')))
check('the Maps folder arrived', os.path.exists(os.path.join(DST, 'filebrowser/Maps/county.pdf')))
check('nothing unticked was copied', not os.path.exists(os.path.join(DST, 'filebrowser/Music'))
      and not os.path.exists(os.path.join(DST, 'library/entertainment')))
check('the book already here was not fetched again', not any('mdwiki' in h for h in hits))
reqs = os.listdir(os.path.join(tmp, 'libstate', 'requests'))
check('the Health shelf is restarted so the book shows', any('kiwix_shelf_medical' in open(os.path.join(tmp, 'libstate', 'requests', n)).read() for n in reqs))
check('the code is forgotten once all arrived', not os.path.exists(os.path.join(STATE, 'secret.json')))
html = card()
check('the card says it is done', 'Copied' in html and 'QTH' in html)
check('copied items now say already here', html.count('already here') >= 3)
check('earlier copies are listed', 'copy done' in html)

print('\n--- stopped and carried on ---')
ROOM[0] = 100 * MB
client.post('/manager/copy-from/look', data={'address': ADDR, 'code': CODE})
pump()
part_path = os.path.join(DST, 'library/reference/wikipedia_en_all_maxi_2026-01.zim.part')
os.makedirs(os.path.dirname(part_path), exist_ok=True)
open(part_path, 'wb').write(open(os.path.join(SRC, 'library/reference/wikipedia_en_all_maxi_2026-01.zim'), 'rb').read()[:4 * MB])
hits.clear()
client.post('/manager/copy-from/copy', data={'pick': ['library:reference/wikipedia_en_all_maxi_2026-01.zim']})
pump(30)
check('carried on from the part that had arrived', os.path.getsize(os.path.join(DST, 'library/reference/wikipedia_en_all_maxi_2026-01.zim')) == 9 * MB
      and open(os.path.join(DST, 'library/reference/wikipedia_en_all_maxi_2026-01.zim'), 'rb').read() ==
      open(os.path.join(SRC, 'library/reference/wikipedia_en_all_maxi_2026-01.zim'), 'rb').read())

print('\n--- a wrong code ---')
client.post('/manager/copy-from/look', data={'address': ADDR, 'code': 'ZZZZZZZZZZZZ'})
pump()
html = card()
check('said plainly, with where to get a new one', 'refused the code' in html and 'Make a code' in html)

print('\n--- never outside its folder ---')
st2 = sc.Station('https://' + ADDR, CODE)
helper.dst['library'] = os.path.join(DST, 'library')
check('fetch refuses a path outside', helper.fetch(st2, 'library', '../outside.zim', 1, 1) is False
      and not os.path.exists(os.path.join(DST, 'outside.zim')))

print('\n--- forget ---')
client.post('/manager/copy-from/forget')
pump()
check('code and list gone; nothing copied removed', not os.path.exists(os.path.join(STATE, 'secret.json'))
      and not os.path.exists(os.path.join(STATE, 'catalog.json'))
      and os.path.exists(os.path.join(DST, 'library/medical/wikipedia_en_medicine_maxi_2026-01.zim')))

print('\n--- a copy that ended "partly": the card names what did not arrive (17 Dec 2026) ---')
login('admin')
shared_mod = __import__('library_shared')
shared_mod.write_json(os.path.join(STATE, 'status.json'), {
    'state': 'partly', 'station': 'QTH', 'done': 5 * MB, 'total': 6 * MB, 'missing': 2, 'files_done': 3,
    'missing_files': ['recovery-kit/10-ai-models/metadata/a.json', 'recovery-kit/10-ai-models/metadata/b.json'],
    'held': ['entertainment/gutenberg_mul_all_2026-11c.zim'], 'beat': time.time()})
sc.log_line(helper.p, event='copy partly', station='QTH', by='tester', total=6 * MB, missing=2,
            not_arrived=['10-ai-models/metadata/a.json'], held=['entertainment/gutenberg_mul_all_2026-11c.zim'])
html = card()
check('the result names the files that did not arrive', 'id="copyFromMissing"' in html and 'metadata/a.json' in html
      and 'metadata/b.json' in html, html[:300])
check('it says pressing Copy again copies only what is missing', 'only what is missing is copied' in html)
check('the book left alone is named with what to do', 'id="copyFromHeld"' in html and 'gutenberg_mul_all_2026-11c.zim' in html
      and 'cancel the download first' in html)
check('the history line says what did not arrive', "didn't arrive: 10-ai-models/metadata/a.json and 1 more" in html, html[-900:])

print('\n--- 25 Dec 2026: a file that changed on the other station after Look; temperatures during a copy ---')
copy_helper.sensors.read = lambda: {'drive nvme0': {'c': 51.0, 'warn': 82.0, 'limit': 85.0}, 'processor': {'c': 70.0, 'warn': None, 'limit': 105.0}}
_st = sc.Station(sc.check_address(ADDR), CODE)
helper.status = {'state': 'copying', 'done': 0, 'total': 3000}
helper.sizes = {}
helper.stop.clear()
put('filebrowser', 'Logs/grew.txt', 5000)
check('longer now: taken at its size now', helper.fetch(_st, 'filebrowser', 'Logs/grew.txt', 3000, 1)
      and os.path.getsize(os.path.join(DST, 'filebrowser', 'Logs/grew.txt')) == 5000 and helper.sizes[('filebrowser', 'Logs/grew.txt')] == 5000, helper.status)
check('the total on the card follows', helper.status['total'] == 5000 and helper.status['done'] == 5000, helper.status)
put('filebrowser', 'Logs/shrank.txt', 1000)
helper.status = {'state': 'copying', 'done': 0, 'total': 3000}
check('shorter now: taken too', helper.fetch(_st, 'filebrowser', 'Logs/shrank.txt', 3000, 1)
      and os.path.getsize(os.path.join(DST, 'filebrowser', 'Logs/shrank.txt')) == 1000, helper.status)
open(os.path.join(DST, 'filebrowser', 'Logs/half.txt') + copy_helper.COPY_PART, 'wb').write(b'x' * 500)
put('filebrowser', 'Logs/half.txt', 4000)
helper.status = {'state': 'copying', 'done': 0, 'total': 3000}
_wait, helper.stop.wait = helper.stop.wait, lambda s: False
_ok = helper.fetch(_st, 'filebrowser', 'Logs/half.txt', 3000, 1)
helper.stop.wait = _wait
check('half of the old one had arrived: started again, never a mix', _ok
      and open(os.path.join(DST, 'filebrowser', 'Logs/half.txt'), 'rb').read() == open(os.path.join(SRC, 'filebrowser', 'Logs/half.txt'), 'rb').read(), helper.status)
helper.status = {'state': 'copying', 'done': 0, 'total': 3000}
_room, helper.room = helper.room, lambda: {'free': 100, 'reserve': 0, 'room': 100}
put('filebrowser', 'Logs/huge.txt', 90000)
check('grown past the room here: left out, not started', helper.fetch(_st, 'filebrowser', 'Logs/huge.txt', 3000, 1) is False
      and not os.path.exists(os.path.join(DST, 'filebrowser', 'Logs/huge.txt')))
helper.room = _room
helper.status = {}
helper.temps(start=True)
copy_helper.sensors.read = lambda: {'drive nvme0': {'c': 63.0, 'warn': 82.0, 'limit': 85.0}}
helper._last_temps = 0
helper.temps()
copy_helper.sensors.read = lambda: {'drive nvme0': {'c': 55.0, 'warn': 82.0, 'limit': 85.0}}
helper._last_temps = 0
helper.temps()
check('start, highest and end are kept', helper.status['temps_start']['drive nvme0'] == 51.0 and helper.status['temps_peak'] ==
      {'drive nvme0': 63.0, 'processor': 70.0} and helper.status['temps_now']['drive nvme0'] == 55.0, helper.status)

print('\n--- a book with a newer edition here shows "newer here" and cannot be ticked (17 Dec 2026) ---')
_cat = json.load(open(os.path.join(STATE, 'catalog.json'))) if os.path.exists(os.path.join(STATE, 'catalog.json')) else {
    'station': 'QTH', 'address': 'https://192.168.208.83', 'looked_at': sc.now_iso(), 'items': [], 'picks': [],
    'room': 100 * MB, 'free': 100 * MB, 'reserve': 0}
_cat['items'] = [{'id': 'library:videos/crashcourse_en_all_2026-05.zim', 'part': 'library', 'section': 'library:videos',
                  'section_label': 'Library: Videos', 'title': 'Crash Course (2026-05)', 'kind': 'book', 'size': 5 * MB,
                  'to_copy': 0, 'files': [['videos/crashcourse_en_all_2026-05.zim', 5 * MB, 1]], 'files_to_copy': 0,
                  'auto': False, 'newer_here': '2026-11'}]
shared_mod.write_json(os.path.join(STATE, 'catalog.json'), _cat)
shared_mod.write_json(os.path.join(STATE, 'status.json'), {'state': 'ready', 'beat': time.time(), 'temps_peak': {'drive nvme0': 63.0}})
html = card()
check('the card gives the highest temperature', 'drive nvme0 63 °C' in html or 'drive nvme0 145 °F' in html, html[:3000])
check('and says which card sends and which receives', 'This card receives.' in html and '#shareCard' in html)
check('it says "newer here" with the date', 'newer here (2026-11)' in html, html[-800:])
check('it has no tick box', 'value="library:videos/crashcourse_en_all_2026-05.zim"' not in html)

srv.shutdown()
sc._allow_loopback = False
shutil.rmtree(tmp, ignore_errors=True)
print('\nFAILED: %d' % len(fails) if fails else '\nALL PASSED')
sys.exit(1 if fails else 0)
