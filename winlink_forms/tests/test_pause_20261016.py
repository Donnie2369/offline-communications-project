"""Checks for the update of 2026-10-16:

  * Pause / Carry on / Cancel on Make a ZIM (zim_maker.py) and moving waiting copies;
  * "Pause all downloads" holding the ZIM copier, the library helper and the Recovery Kit;
  * the Recovery Kit helper pausing and cancelling (recovery_helper.py);
  * the library helper's stuck "No server is set up for this folder" (Stack Overflow);
  * the Manager pages: the new Offline Resources layout, operators' controls,
    degrees C / F.

Run: python3 tests/test_pause_20261016.py   (exit status 0 if all passed)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error

# The space kept for messages (50 GB or 5%, added later) would hold every copy below on a small
# test disk; it has its own checks.
os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
HERE = os.path.dirname(os.path.abspath(__file__))
APP_ROOT = os.path.dirname(HERE)
sys.path.insert(0, APP_ROOT)
sys.path.insert(0, os.path.join(os.path.dirname(APP_ROOT), 'recovery_kit'))

import zim_maker  # noqa: E402
import library_shared as shared  # noqa: E402

FAILS = []


def check(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        FAILS.append(what)


# --------------------------------------------------------------------------
print('--- Make a ZIM: pause, carry on, cancel, move, hold ---')


class FakeDocker:
    def __init__(self):
        self.running, self.paused, self.exit = {}, {}, {}
        self.calls = []
        self.n = 0

    def available(self):
        return True

    def image_present(self, image):
        return True

    def create(self, name, config):
        self.n += 1
        cid = 'c%d' % self.n
        self.calls.append(('create', cid))
        return cid

    def start(self, cid):
        self.running[cid] = True
        self.calls.append(('start', cid))

    def inspect(self, cid):
        if ('remove', cid) in self.calls:
            return None
        return {'State': {'Running': self.running.get(cid, False), 'Paused': self.paused.get(cid, False),
                          'ExitCode': self.exit.get(cid, 0)}}

    def logs(self, cid, tail=40):
        return ''

    def stop(self, cid):
        if self.paused.get(cid):
            raise zim_maker.DockerError('cannot stop a paused container')
        self.running[cid] = False
        self.calls.append(('stop', cid))

    def remove(self, cid):
        self.calls.append(('remove', cid))

    def pause(self, cid):
        self.paused[cid] = True
        self.calls.append(('pause', cid))

    def unpause(self, cid):
        self.paused[cid] = False
        self.calls.append(('unpause', cid))

    def restart(self, name):
        return True, ''


tmp = tempfile.mkdtemp()
lib = os.path.join(tmp, 'library')
os.makedirs(os.path.join(lib, 'government'))
shelves = os.path.join(tmp, 'shelves.json')
json.dump([{'folder': 'government', 'container': 'kiwix_shelf_government', 'label': 'Government'},
           {'folder': 'stackoverflow', 'container': 'kiwix_shelf_stackoverflow', 'label': 'Stack Overflow'}],
          open(shelves, 'w'))
state = os.path.join(tmp, 'manager', 'library', 'zim')
env = {'ZIM_STATE_DIR': state, 'ZIM_LIBRARY': lib, 'ZIM_WORK': os.path.join(lib, '.zim-maker'),
       'ZIM_WORK_HOST': '/host/.zim-maker', 'LIBRARY_SHELVES_FILE': shelves, 'ZIM_MIN_FREE_GB': '0.000001'}
docker = FakeDocker()
m = zim_maker.Maker(zim_maker.Config(env), docker=docker)


def ask(jid, title):
    shared.write_json(os.path.join(state, 'requests', jid + '.json'),
                      {'id': jid, 'url': 'https://www.ready.gov/%s' % jid, 'title': title, 'folder': 'government',
                       'scope': 'prefix', 'depth': 2, 'pages': 100, 'by': 'admin'})


def control(name, words):
    with open(os.path.join(state, 'control', name), 'w') as f:
        f.write(words)


def job(jid):
    return next(j for j in m.jobs if j['id'] == jid)


ask('aaa111', 'First')
ask('bbb222', 'Second')
ask('ccc333', 'Third')
m.tick()
check('the first copy runs, the others wait', job('aaa111')['state'] == 'running'
      and job('bbb222')['state'] == 'queued' and job('ccc333')['state'] == 'queued')
cid = job('aaa111')['container']

control('aaa111', 'pause operator1')
m.tick()
check('Pause freezes the copier in Docker', ('pause', cid) in docker.calls and job('aaa111').get('paused')
      and job('aaa111').get('paused_by') == 'operator1')
check('a paused copy still counts as the one running: nothing else starts',
      job('bbb222')['state'] == 'queued' and len([c for c in docker.calls if c[0] == 'create']) == 1)
m.tick()
check('it stays paused from tick to tick', job('aaa111').get('paused') and job('aaa111')['state'] == 'running')

control('aaa111', 'resume operator1')
m.tick()
check('Carry on unfreezes it', ('unpause', cid) in docker.calls and not job('aaa111').get('paused'))

control('ccc333', 'up admin')
m.tick()
order = [j['id'] for j in m.jobs if j['state'] == 'queued']
check('a waiting copy can be moved up', order == ['ccc333', 'bbb222'], order)
control('ccc333', 'down admin')
m.tick()
order = [j['id'] for j in m.jobs if j['state'] == 'queued']
check('and down again', order == ['bbb222', 'ccc333'], order)
control('bbb222', 'up admin')
m.tick()
check('moving the first one up does nothing', [j['id'] for j in m.jobs if j['state'] == 'queued'] == ['bbb222', 'ccc333'])
control('../etc', 'pause x')
control('aaa111', 'explode x')
m.tick()
check('unknown names and actions are ignored', not job('aaa111').get('paused'))

control('_all', 'hold admin')
m.tick()
check('"Pause all" pauses the running copy', job('aaa111').get('paused') and job('aaa111').get('paused_by_all'))
check('and is remembered in jobs.json and status.json',
      (shared.read_json(os.path.join(state, 'jobs.json'), {}) or {}).get('hold', {}).get('by') == 'admin'
      and (shared.read_json(os.path.join(state, 'status.json'), {}) or {}).get('hold'))
m2 = zim_maker.Maker(zim_maker.Config(env), docker=docker)
check('a restart of the copier stays held', m2.hold and m2.hold.get('by') == 'admin')

# The running copy is cancelled while held and paused: Docker needs it unpaused to stop it.
with open(os.path.join(state, 'cancel', 'aaa111'), 'w') as f:
    f.write('admin')
m.tick()
check('Cancel works on a paused copy (unpaused first, then stopped and removed)',
      job('aaa111')['state'] == 'cancelled' and ('stop', cid) in docker.calls and ('remove', cid) in docker.calls)
check('while held, the next copy does not start', job('bbb222')['state'] == 'queued')
control('_all', 'release admin')
m.tick()
check('"Resume all" lets the next copy start', job('bbb222')['state'] == 'running' and m.hold is None)

# A copy paused when the server or Docker restarts cannot carry on.
cid2 = job('bbb222')['container']
control('bbb222', 'pause admin')
m.tick()
docker.running[cid2] = False
docker.paused[cid2] = False
docker.exit[cid2] = 137
m.tick()
check('a paused copy stopped by a restart fails with a plain reason',
      job('bbb222')['state'] == 'failed' and 'stopped while paused' in job('bbb222')['error'], job('bbb222').get('error'))
check('and the flags are cleared', not job('bbb222').get('paused'))

# docker pause done by hand is noticed
cid3 = job('ccc333')['container'] if job('ccc333').get('container') else None
m.tick()
cid3 = job('ccc333')['container']
docker.paused[cid3] = True
m.tick()
check('a pause done outside the Manager shows as paused', job('ccc333').get('paused'))
docker.paused[cid3] = False
m.tick()
check('and its end too', not job('ccc333').get('paused'))

# --------------------------------------------------------------------------
print('\n--- library helper: hold, release and the stuck restart ---')
import library_helper  # noqa: E402

ltmp = tempfile.mkdtemp()
root = os.path.join(ltmp, 'kiwix')
os.makedirs(os.path.join(root, 'stackoverflow'))
lstate = os.path.join(ltmp, 'state')
lenv = {'LIBRARY_ROOT': root, 'LIBRARY_STATE_DIR': lstate, 'LIBRARY_SHELVES_FILE': shelves,
        'LIBRARY_DOCKER_SOCKET': os.path.join(ltmp, 'no-docker.sock')}
try:
    cfg = library_helper.Config(lenv)
    h = library_helper.Helper(cfg)
    lfiles = h.files
    # The note written before the shelf had a server (2026-10-15) had container ''.
    h.q['restart_needed'] = [{'folder': 'stackoverflow', 'container': '', 'since': 0}]
    h.q['settings']['auto_restart'] = True
    called = []
    h.docker_available = lambda: True
    h.restart_container = lambda name: (called.append(name) or (True, ''))
    h._flush_restarts()
    check('a restart noted with no server now finds the shelf\'s server and restarts it',
          called == ['kiwix_shelf_stackoverflow'] and h.q['restart_needed'] == [], (called, h.q['restart_needed']))

    shared.write_request(lfiles, 'hold', by='operator1')
    h.handle_requests()
    check('"Pause all" holds the library even with nothing to download', h.q['held'] and not h.q['paused'])
    h.q['items'] = [{'id': 'x', 'filename': 'a.zim', 'folder': 'stackoverflow', 'size': 1, 'url': 'http://x/a.zim'}]
    shared.write_request(lfiles, 'hold', by='operator1')
    h.handle_requests()
    check('and pauses a download list', h.q['paused'] and h.q['pause_reason'] == library_helper.HELD_REASON)
    shared.write_request(lfiles, 'release', by='operator1')
    h.handle_requests()
    check('"Resume all" carries on', not h.q['held'] and not h.q['paused'])
    h.q['paused'], h.q['pause_reason'] = True, 'Paused by admin'
    shared.write_request(lfiles, 'hold', by='operator1')
    shared.write_request(lfiles, 'release', by='operator1')
    h.handle_requests()
    check('a pause someone made by hand is not lifted by "Resume all"', h.q['paused'] and h.q['pause_reason'] == 'Paused by admin')
    h.write_status(force=True)
    check('the helper reports being held', 'held' in (shared.read_json(lfiles.status, {}) or {}))
except TypeError as e:
    check('library helper could be set up for the test', False, str(e))

# --------------------------------------------------------------------------
print('\n--- Recovery Kit helper: pause and cancel ---')
import recovery_helper as rh  # noqa: E402

rtmp = tempfile.mkdtemp()
kit, rstate = os.path.join(rtmp, 'kit'), os.path.join(rtmp, 'state')
manifest = os.path.join(rtmp, 'manifest.json')
json.dump({'items': [{'id': 'tool', 'name': 'A tool', 'category': '1-tools', 'method': 'fixed',
                      'url': 'https://example.org/tool.iso', 'version': '1.0'}]}, open(manifest, 'w'))


class Resp:
    def __init__(self, data, status=200):
        self.buf, self.status = io.BytesIO(data), status

    def read(self, n=-1):
        return self.buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Web:
    def __init__(self, data):
        self.data = data

    def size(self, url):
        return len(self.data)

    def open(self, url, headers=None, method='GET'):
        start = int(headers['Range'].split('=')[1].rstrip('-')) if headers and headers.get('Range') else 0
        return Resp(self.data[start:], 206 if start else 200)

    def text(self, url, limit=0):
        raise urllib.error.URLError('no')


class Disk:
    def __init__(self):
        self.total, self.free = 10 ** 13, 10 ** 13
        self.used = 0


data = b'x' * (5 * (1 << 20))
renv = {'KIT_ROOT': kit, 'RECOVERY_STATE_DIR': rstate, 'RECOVERY_MANIFEST': manifest, 'RECOVERY_RESERVE_GB': '0',
        'RECOVERY_RESERVE_PCT': '0'}
helper = rh.Helper(rh.Config(renv), web=Web(data), sleep=lambda s: None, disk=lambda p: Disk())
item = helper.manifest()['items'][0]
dest = os.path.join(rtmp, 'dl')

# Pause after the second piece of the file.
pieces = {'n': 0}
real_checkpoint = helper.checkpoint


def pause_after_two(item_id=None):
    pieces['n'] += 1
    if pieces['n'] == 3:
        with open(os.path.join(rstate, 'control.json'), 'w') as f:
            json.dump({'paused': True, 'by': 'operator1'}, f)
        helper._control_cache = (0.0, {})
    real_checkpoint(item_id)


helper.checkpoint = pause_after_two
helper.status['running'] = 'tool'
try:
    helper.fetch({'url': 'https://example.org/tool.iso', 'name': 'tool.iso'}, dest)
    check('a pause stops the download between pieces', False)
except rh.Paused:
    part = os.path.join(dest, 'tool.iso.part')
    check('a pause stops the download between pieces, keeping what arrived',
          os.path.exists(part) and 0 < os.path.getsize(part) < len(data), os.path.getsize(part) if os.path.exists(part) else None)
helper.checkpoint = real_checkpoint
with open(os.path.join(rstate, 'control.json'), 'w') as f:
    json.dump({'paused': False}, f)
helper._control_cache = (0.0, {})
rec = helper.fetch({'url': 'https://example.org/tool.iso', 'name': 'tool.iso'}, dest)
check('carrying on finishes the same file from where it stopped', rec['size'] == len(data)
      and os.path.getsize(os.path.join(dest, 'tool.iso')) == len(data))

# Cancel: the part-file goes, the item waits for its next check.
dest2 = os.path.join(rtmp, 'dl2')
with open(os.path.join(rstate, 'cancel.json'), 'w') as f:
    json.dump({'item': 'tool', 'by': 'admin'}, f)


def finder(spec):
    os.makedirs(dest2, exist_ok=True)
    helper._current_part = os.path.join(dest2, 'tool.iso.part')
    with open(helper._current_part, 'wb') as f:
        f.write(b'half')
    helper.checkpoint('tool')
    return '1.0', []


helper.find.fixed = finder
helper.run_item(item)
st = helper.status['items']['tool']
check('Cancel marks the item cancelled and throws away its part-file',
      st['state'] == 'cancelled' and not os.path.exists(os.path.join(dest2, 'tool.iso.part')) and st.get('checked_at'), st)
check('the cancel request is used up', not os.path.exists(os.path.join(rstate, 'cancel.json')))

with open(os.path.join(rstate, 'control.json'), 'w') as f:
    json.dump({'paused': True}, f)
helper._control_cache = (0.0, {})


def paused_finder(spec):
    helper.checkpoint('tool')
    return '1.0', []


helper.find.fixed = paused_finder
try:
    helper.run_item(item)
    check('a paused item stops', False)
except rh.Paused:
    st = helper.status['items']['tool']
    check('a paused item is marked paused, not checked, so it runs again first on Carry on',
          st['state'] == 'paused' and st.get('checked_at') == helper.status['items']['tool'].get('checked_at'))
before = dict(helper.status['items']['tool'])
ran = []
helper.run_item = lambda it: ran.append(it['id'])
helper.pass_once()
check('while paused, a pass starts nothing', ran == [])

# --------------------------------------------------------------------------
print('\n--- the Manager pages ---')
wtmp = tempfile.mkdtemp()
data_dir = os.path.join(wtmp, 'submissions')
os.makedirs(data_dir)
os.environ.update({
    'SUBMISSIONS_FOLDER': os.path.join(wtmp, 'out'), 'SUBMISSION_RECORDS_FOLDER': data_dir,
    'ADMIN_PASSWORD': 'admin-test-pw', 'OPERATOR_PASSWORD': 'operator-test-pw', 'SECRET_KEY': 'test',
    'LIBRARY_SHELVES_FILE': shelves, 'STANDARD_FORMS_PATH': os.path.join(wtmp, 'std'),
})
for k in ('ADMIN_PASSWORD_HASH', 'OPERATOR_PASSWORD_HASH'):
    os.environ.pop(k, None)
import app as appmod  # noqa: E402
import manager_settings  # noqa: E402
import library_manager  # noqa: E402

appmod.app.config['TESTING'] = True
appmod.app.config['MANAGER_DATA_FOLDER'] = os.path.join(wtmp, 'manager')
appmod.app.config['WTF_CSRF_ENABLED'] = False
client = appmod.app.test_client()
with appmod.app.app_context():
    MGR = manager_settings.data_folder()
LIB = os.path.join(MGR, 'library')
ZIM = os.path.join(LIB, 'zim')
REC = os.path.join(MGR, 'recovery')
os.makedirs(ZIM, exist_ok=True)
os.makedirs(REC, exist_ok=True)

# A library with two shelves and a few books, and a ZIM copy running.
shared.write_json(os.path.join(LIB, 'installed.json'), {
    'total_bytes': 3000, 'folders': ['government', 'stackoverflow'],
    'items': [
        {'folder': 'government', 'filename': 'ready_en_all_2026-08.zim', 'stem': 'ready_en_all', 'date': '2026-08',
         'title': 'Ready.gov', 'size': 1000, 'status': 'current'},
        {'folder': 'government', 'filename': 'water_en_all_2026-01.zim', 'stem': 'water_en_all', 'date': '2026-01',
         'title': 'Water advice', 'size': 1000, 'status': 'update', 'latest_date': '2026-09', 'latest_size': 1200,
         'latest_filename': 'water_en_all_2026-09.zim'},
        {'folder': 'stackoverflow', 'filename': 'stackoverflow.com_en_all_2026-07.zim', 'stem': 'stackoverflow.com_en_all',
         'date': '2026-07', 'title': 'Stack Overflow', 'size': 1000, 'status': 'current'},
    ]})
shared.write_json(os.path.join(LIB, 'status.json'), {'helper_at': shared.utc_now(), 'state': 'idle', 'queue': []})
shared.write_json(os.path.join(ZIM, 'status.json'), {'at': shared.utc_now(), 'docker': True, 'image_ready': True,
                                                     'youtube_ready': True, 'youtube_key_set': True})
shared.write_json(os.path.join(ZIM, 'jobs.json'), {'jobs': [
    {'id': 'run111', 'kind': 'youtube', 'url': 'https://www.youtube.com/@x', 'title': 'Gunsmithing', 'folder': 'government',
     'state': 'running', 'container': 'c1', 'progress': {'done': 6, 'total': 557}, 'started_at': '2026-10-16T08:03:00Z'},
    {'id': 'wait22', 'kind': 'website', 'url': 'https://fpvboys.com/', 'title': 'FPVBoys', 'folder': 'government',
     'scope': 'host', 'depth': 2, 'pages': 500, 'state': 'queued'},
    {'id': 'wait33', 'kind': 'website', 'url': 'https://a.org/', 'title': 'Third', 'folder': 'government',
     'scope': 'host', 'depth': 2, 'pages': 500, 'state': 'queued'}]})
shared.write_json(os.path.join(REC, 'status.json'), {'updated': '2099-01-01T00:00:00Z', 'running': 'ubuntu',
                                                     'items': {'ubuntu': {'name': 'Ubuntu Desktop', 'category': '1-os',
                                                                          'state': 'running'}}})

client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
page = client.get('/manager?tab=wiki').get_data(as_text=True)
wiki = page.split('id="tab-wiki"')[1]
pos = {k: wiki.find(v) for k, v in (('bar', 'id="downloadsBar"'), ('zim', 'id="zimCard"'), ('docs', 'id="documentsCard"'),
                                    ('kit', 'id="recoveryCard"'), ('installed', 'id="installedCard"'))}
check('Offline Resources: downloads bar, Make a ZIM, documents, Recovery Kit, then what is installed',
      -1 not in pos.values() and pos['bar'] < pos['zim'] < pos['docs'] < pos['kit'] < pos['installed'], pos)
check('every shelf is one line, closed at first', wiki.count('class="collapse" id="shelfBooks') == 2
      and 'collapse show" id="shelfBooks' not in wiki)
check('a shelf line shows its count, size and updates', '1 update' in wiki and '2 books' in wiki)
check('there is a box to find a book', 'id="bookSearch"' in wiki and 'data-text="ready.gov ready_en_all_2026-08.zim"' in wiki)
check('cards can fold', wiki.count('data-fold=') >= 5 and "fold:" in page)
check('an operator sees Pause and Cancel on the running copy',
      '/manager/library/zim/run111/pause' in wiki and '/manager/library/zim/run111/cancel' in wiki)
check('and up / down on the waiting ones, in the order they will run',
      wiki.find('FPVBoys') < wiki.find('Third') and '/manager/library/zim/wait33/up' in wiki
      and 'Waiting, number 1' in wiki and 'Waiting, number 2' in wiki)
check('the first waiting copy cannot move up', re.search(r'wait22/up"[^>]*>\s*(?:<input[^>]*>\s*)?<button[^>]*disabled', wiki) is not None)
check('and the Recovery Kit card has Pause and Cancel', '/manager/recovery/pause' in wiki and '/manager/recovery/cancel' in wiki)
check('but an operator does not see the admin-only Check for updates', '/manager/library/check' not in wiki)

client.post('/manager/library/zim/run111/pause')
check('Pause leaves an instruction for the copier', open(os.path.join(ZIM, 'control', 'run111')).read() == 'pause operator')
client.post('/manager/library/zim/run111/explode')
client.post('/manager/library/zim/..%2Fx/pause')
check('nothing else is accepted', sorted(os.listdir(os.path.join(ZIM, 'control'))) == ['run111'])

client.post('/manager/recovery/pause')
check('Recovery Kit Pause writes control.json', shared.read_json(os.path.join(REC, 'control.json'), {}).get('paused') is True)
client.post('/manager/recovery/cancel', data={'item': 'ubuntu'})
check('Recovery Kit Cancel names the item', shared.read_json(os.path.join(REC, 'cancel.json'), {}).get('item') == 'ubuntu')
page = client.get('/manager?tab=wiki').get_data(as_text=True)
check('the card says it is paused', 'Paused</strong> since' in page and 'Cancelling' in page)
client.post('/manager/recovery/resume')
check('Carry on lifts it', shared.read_json(os.path.join(REC, 'control.json'), {}).get('paused') is False)

client.post('/manager/downloads/pause-all')
lib_reqs = [shared.read_json(os.path.join(LIB, 'requests', n), {}) for n in os.listdir(os.path.join(LIB, 'requests'))]
check('"Pause all downloads" holds the library, the copier and the Recovery Kit',
      [r.get('action') for r in lib_reqs] == ['hold'] and open(os.path.join(ZIM, 'control', '_all')).read().startswith('hold')
      and shared.read_json(os.path.join(REC, 'control.json'), {}).get('all') is True)
page = client.get('/manager').get_data(as_text=True)
check('the tab and the System health card both say so',
      'All downloads are paused' in page.split('id="tab-wiki"')[1] and 'Resume them on Offline Resources' in page)
client.post('/manager/downloads/resume-all')
check('"Resume all" undoes it', open(os.path.join(ZIM, 'control', '_all')).read().startswith('release')
      and shared.read_json(os.path.join(REC, 'control.json'), {}).get('paused') is False
      and 'Resume all downloads' not in client.get('/manager').get_data(as_text=True))

# Degrees C / F
os.makedirs(os.path.join(MGR, 'netwatch'), exist_ok=True)
shared.write_json(os.path.join(MGR, 'netwatch', 'status.json'), {
    'at': '2099-01-01T00:00:00Z', 'temps': {'cpu': 74.8}, 'containers': [], 'pages': [],
    'open_incidents': [{'what': 'Running hot: cpu (thermal_zone0) 88 C', 'opened': '2026-10-16T14:00:00Z'}]})
page = client.get('/manager').get_data(as_text=True)
check('the health card shows degrees C at first', '75 &deg;C' in page and '88 °C' in page)
client.post('/manager', data={'section': 'units', 'units': 'imperial'})
page = client.get('/manager').get_data(as_text=True)
check('an operator can switch to degrees F; the hottest part and the problem text change',
      '167 &deg;F' in page and '190 °F' in page and '88 C' not in page)
client.post('/manager', data={'section': 'units', 'units': 'kelvin'})
with appmod.app.app_context():
    check('nonsense is refused', manager_settings.load()['units'] == 'imperial')
client.get('/logout')

client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
page = client.get('/manager?tab=wiki').get_data(as_text=True)
check('an admin also sees Check for updates and the update tick boxes', '/manager/library/check' in page and 'tickAllUpdates' in page)
html = client.get('/manager/library').get_data(as_text=True)
check('the separate library page still shows everything, foldable',
      'id="zimCard"' in html and 'id="installedCard"' in html and 'fold:' in html)

shutil.rmtree(tmp, ignore_errors=True)
shutil.rmtree(ltmp, ignore_errors=True)
shutil.rmtree(rtmp, ignore_errors=True)
shutil.rmtree(wtmp, ignore_errors=True)
print()
if FAILS:
    print('%d FAILURE(S):' % len(FAILS))
    for f in FAILS:
        print('  - ' + f)
    sys.exit(1)
print('all checks passed')
