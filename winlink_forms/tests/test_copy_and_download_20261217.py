"""Copy from another station and the library download never write the same book (17 Dec 2026).

What happened on the go box, 13-14 Dec: its own library download had been writing Gutenberg to
"<book>.zim.part" since 9 Dec.  The copy from the QTH used the same name, took the download's half-finished file as
its own, finished it and moved it onto the shelf; the download still had the file open and wrote 22.9 GB more into
the book on the shelf, then called the book "installed" without checking it.  The shelf crashed over and over.

    python3 tests/test_copy_and_download_20261217.py        (from winlink_forms/)
"""
import hashlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import library_helper  # noqa: E402
import library_shared as shared  # noqa: E402
import station_copy as sc  # noqa: E402
import copy_helper  # noqa: E402
COPY_PART = getattr(copy_helper, 'COPY_PART', '.part')

ok = fail = 0


def check(name, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  ok   ' + name)
    else:
        fail += 1
        print('  FAIL ' + name + ('  [%s]' % str(extra)[-400:] if extra else ''))


tmp = tempfile.mkdtemp(prefix='copy-dl-')
LIB = os.path.join(tmp, 'kiwix')
LIBSTATE = os.path.join(tmp, 'libstate')
os.makedirs(os.path.join(LIB, 'entertainment'))
os.makedirs(LIBSTATE)
BOOK = os.path.join(LIB, 'entertainment', 'gutenberg_mul_all_2026-11c.zim')
GOOD = b'G' * 300000                     # the real book, as the other station has it
PART_BY_DOWNLOAD = b'G' * 120000         # what the library download had got so far

# ---------------------------------------------------------------------------------------------------- the copy side
print('--- the copy uses its own temporary name and never takes the download\'s ---')
os.environ.update(COPY_STATE_DIR=os.path.join(tmp, 'copystate'), COPY_DST_LIBRARY=LIB,
                  COPY_DST_FILEBROWSER=os.path.join(tmp, 'fb'), COPY_DST_RECOVERY=os.path.join(tmp, 'rk'),
                  COPY_DST_SPEECH=os.path.join(tmp, 'sp'), LIBRARY_STATE_DIR=LIBSTATE)
for d in ('fb', 'rk', 'sp'):
    os.makedirs(os.path.join(tmp, d))
check('the copy\'s temporary name is not the library download\'s', COPY_PART != '.part'
      and COPY_PART.endswith('.part'))


class Resp(io.BytesIO):
    def __init__(self, data, status):
        super().__init__(data)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class FakeStation:
    """The other station: serves the good book, from where it is asked to start."""
    asked = []

    def __init__(self, *a, **k):
        pass

    def open(self, path, start=0, timeout=60):
        FakeStation.asked.append((path, start))
        return Resp(GOOD[start:], 206 if start else 200)


helper = copy_helper.Helper()
helper.status = {'state': 'copying', 'done': 0, 'changed_at': 0}
open(BOOK + '.part', 'wb').write(PART_BY_DOWNLOAD)     # the download's half-finished file
ok_fetch = helper.fetch(FakeStation(), 'library', 'entertainment/gutenberg_mul_all_2026-11c.zim', len(GOOD), 1700000000)
check('the book arrives whole', ok_fetch and open(BOOK, 'rb').read() == GOOD, os.path.getsize(BOOK) if os.path.exists(BOOK) else 'none')
check('it was fetched from the start, not from the download\'s half-finished file',
      FakeStation.asked and FakeStation.asked[0][1] == 0, FakeStation.asked)
check('the download\'s half-finished file was not touched', open(BOOK + '.part', 'rb').read() == PART_BY_DOWNLOAD)
check('no temporary file of the copy is left', not os.path.exists(BOOK + COPY_PART))
os.remove(BOOK)
os.remove(BOOK + '.part')

print('\n--- a book on this station\'s download list is left alone, and the card says why ---')
shared.write_json(os.path.join(LIBSTATE, 'queue.json'), {'items': [
    {'id': 'x1', 'folder': 'entertainment', 'filename': 'gutenberg_mul_all_2026-11c.zim', 'status': 'downloading'}]})
lds = helper.library_downloads() if hasattr(helper, 'library_downloads') else set()
check('the helper reads the download list', lds == {'entertainment/gutenberg_mul_all_2026-11c.zim'}, lds)
OTHER = 'entertainment/xkcd.com_en_all_2026-11.zim'
os.makedirs(helper.p.dir, exist_ok=True)
shared.write_json(helper.p.catalog, {'station': 'KJ6TTN', 'address': 'https://169.254.100.193', 'items': [{'id': 'a'}]})
real = (sc.chosen_files, sc.read_secret, sc.Station, helper.restart_shelves)
sc.chosen_files = lambda items, ids: [('library', 'entertainment/gutenberg_mul_all_2026-11c.zim', len(GOOD), 1700000000),
                                      ('library', OTHER, len(GOOD), 1700000000)]
sc.read_secret = lambda p: {'code': 'ABCDEFGHJKMN', 'address': 'https://169.254.100.193'}
sc.Station = FakeStation
helper.restart_shelves = lambda folders, by: None
helper.room = lambda: {'free': 10 ** 9, 'reserve': 0, 'room': 10 ** 9}
helper.copy({'ids': ['a'], 'by': 'tester'})
st = helper.status
check('the book being downloaded is not copied', not os.path.exists(BOOK) and not os.path.exists(BOOK + COPY_PART))
check('the other book is copied', open(os.path.join(LIB, OTHER), 'rb').read() == GOOD)
check('the result is "partly", naming the book left alone',
      st.get('state') == 'partly' and st.get('held') == ['entertainment/gutenberg_mul_all_2026-11c.zim'], st)
check('nothing else counts as missing', st.get('missing') == 0, st)
log = open(helper.p.log).read() if os.path.exists(helper.p.log) else ''
check('the copy log says so', 'copy left alone' in log, log[-300:])
sc.chosen_files, sc.read_secret, sc.Station, helper.restart_shelves = real
os.remove(os.path.join(LIB, OTHER))

# ------------------------------------------------------------------------------------------------- the download side
print('\n--- the library download never calls a book "installed" without checking it ---')
SHELVES = os.path.join(tmp, 'shelves.json')
json.dump([{'folder': 'entertainment', 'container': 'kiwix_shelf_entertainment', 'label': 'Books'}], open(SHELVES, 'w'))
lib = library_helper.Helper(library_helper.Config({
    'LIBRARY_ROOT': LIB, 'LIBRARY_STATE_DIR': LIBSTATE, 'LIBRARY_SHELVES_FILE': SHELVES,
    'LIBRARY_ALLOWED_HOSTS': '127.0.0.1', 'LIBRARY_ALLOW_HTTP': '1', 'LIBRARY_RETRY_SECONDS': '0',
    'LIBRARY_TICK_SECONDS': '0', 'LIBRARY_STATUS_SECONDS': '0', 'LIBRARY_DOCKER_SOCKET': os.path.join(tmp, 'no.sock')}),
    sleep=lambda s: None)
lib.expected_sha256 = lambda url: hashlib.sha256(GOOD).hexdigest()
lib._need_restart = lambda folder: None


def item():
    return {'id': 'x1', 'folder': 'entertainment', 'filename': 'gutenberg_mul_all_2026-11c.zim',
            'url': 'http://127.0.0.1/zim/gutenberg_mul_all_2026-11c.zim', 'size': len(GOOD), 'stem': 'gutenberg_mul_all',
            'date': '2026-11c', 'title': 'Gutenberg'}


open(BOOK, 'wb').write(GOOD)
open(BOOK + '.part', 'wb').write(PART_BY_DOWNLOAD)
lib.download(item())
check('a good copy already on the shelf (copied from another station) is checked and counted as installed',
      lib.q['history'] and lib.q['history'][-1]['ok'] and open(BOOK, 'rb').read() == GOOD, lib.q['history'][-1:])
check('the download\'s own half-finished file is cleared away', not os.path.exists(BOOK + '.part'))

DAMAGED = GOOD + b'X' * 50000          # 14 Dec: the book came out too big
open(BOOK, 'wb').write(DAMAGED)
before = os.stat(BOOK)
try:
    lib.download(item())
    raised = ''
except library_helper.Fail as e:
    raised = str(e)
check('a damaged copy already on the shelf is NOT called installed', 'does not match' in raised, raised)
after = os.stat(BOOK)
check('and is left exactly as it was', open(BOOK, 'rb').read() == DAMAGED and after.st_mtime == before.st_mtime)
os.remove(BOOK)

print('\n--- the half-finished download moved away by something else ---')
real_fetch = lib._fetch_file


def fetch_then_moved(it, part):
    open(part, 'wb').write(GOOD)
    os.replace(part, BOOK)              # what the copy did on 14 Dec

lib._fetch_file = fetch_then_moved
try:
    lib.download(item())
    raised = ''
except library_helper.Fail as e:
    raised = str(e)
check('the download stops and says so instead of carrying on', 'moved away' in raised, raised)
lib._fetch_file = real_fetch

print('\n--- a copy that ends "partly" names what did not arrive, in the status, the log and the helper\'s own log ---')
import contextlib
shared.write_json(os.path.join(LIBSTATE, 'queue.json'), {'items': []})
GONE = 'entertainment/gone_en_all_2026-11.zim'


class HalfStation(FakeStation):
    def open(self, path, start=0, timeout=60):
        if path.endswith('gone_en_all_2026-11.zim'):
            import urllib.error
            raise urllib.error.HTTPError(path, 403, 'Forbidden', {}, None)
        return Resp(GOOD[start:], 206 if start else 200)


real = (sc.chosen_files, sc.read_secret, sc.Station)
sc.chosen_files = lambda items, ids: [('library', GONE, len(GOOD), 1700000000), ('library', OTHER, len(GOOD), 1700000000)]
sc.read_secret = lambda p: {'code': 'ABCDEFGHJKMN', 'address': 'https://169.254.100.193'}
sc.Station = HalfStation
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    helper.copy({'ids': ['a'], 'by': 'tester'})
st = helper.status
check('status: partly, 1 missing, named', st.get('state') == 'partly' and st.get('missing') == 1
      and st.get('missing_files') == [GONE], st)
last = sc.read_log(helper.p, 1)[0]
check('the history line names it', last.get('not_arrived') == [GONE], last)
said = buf.getvalue()
check('the helper\'s own log says when it started, what arrived and what did not',
      'copy started from KJ6TTN' in said and 'arrived library/' + OTHER in said and 'did NOT arrive library/' + GONE in said
      and 'copy partly' in said, said[-600:])
sc.chosen_files, sc.read_secret, sc.Station = real
os.remove(os.path.join(LIB, OTHER))

print('\n--- a book this station already has in a newer edition is not copied ---')
os.makedirs(os.path.join(LIB, 'videos'), exist_ok=True)
open(os.path.join(LIB, 'videos', 'crashcourse_en_all_2026-11.zim'), 'wb').write(b'new')
newest = helper.newer_editions()
check('this station\'s newest editions are known', newest.get('crashcourse_en_all') == '2026-11', newest)
check('an older edition is recognised as older', helper.newer_here('videos/crashcourse_en_all_2026-05.zim', newest) == '2026-11')
check('the same edition is not "newer here"', helper.newer_here('videos/crashcourse_en_all_2026-11.zim', newest) == '')
check('a newer edition from the other station is still offered',
      helper.newer_here('videos/crashcourse_en_all_2027-01.zim', newest) == '')
OLDER = 'videos/crashcourse_en_all_2026-05.zim'
real = (sc.chosen_files, sc.read_secret, sc.Station)
sc.chosen_files = lambda items, ids: [('library', OLDER, len(GOOD), 1700000000), ('library', OTHER, len(GOOD), 1700000000)]
sc.read_secret = lambda p: {'code': 'ABCDEFGHJKMN', 'address': 'https://169.254.100.193'}
sc.Station = FakeStation
with contextlib.redirect_stdout(io.StringIO()):
    helper.copy({'ids': ['a'], 'by': 'tester'})
check('ticked anyway (an old list): the older edition is still not copied', not os.path.exists(os.path.join(LIB, OLDER))
      and os.path.exists(os.path.join(LIB, OTHER)) and helper.status.get('state') == 'done', helper.status)
sc.chosen_files, sc.read_secret, sc.Station = real
os.remove(os.path.join(LIB, OTHER))

print('\n--- what the other station keeps back is read from its list, for the card ---')
LIST = ('# kj6ttn share list 1\trecovery-kit\tsize\tmtime\tpath\n'
        '10\t1700000000\t1-operating-systems/u.iso\n'
        '# left out 9-rebuild-this-server/x/kit-settings.tar.gz: kept on the station that made it (only its owner may read it)\n'
        '# end\t1\n').encode()


class ListStation(sc.Station):
    def open(self, path, start=0, timeout=60):
        return Resp(LIST, 200)


ls = ListStation('https://169.254.100.193', 'ABCDEFGHJKMN')
got = ls.listing('recovery-kit')
check('the offered file is listed', got == {'1-operating-systems/u.iso': (10, 1700000000)}, got)
check('the kept-back file is noted with its reason', ls.left_out == [{'part': 'recovery-kit',
      'path': '9-rebuild-this-server/x/kit-settings.tar.gz',
      'why': 'kept on the station that made it (only its owner may read it)'}], ls.left_out)

print('\n== %d ok, %d FAIL' % (ok, fail))
sys.exit(1 if fail else 0)
