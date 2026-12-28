"""Install files made by the station itself (13 Dec 2026): the Install sticks card with the upkeep helper,
Get it now and Stop, the Pi warning, the Updates card's self-updating helpers, and the two cards that refresh.

    python3 tests/test_install_files_auto_20261213.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')
import json
import os
import re
import tempfile
import time

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import upkeep_view  # noqa: E402

MGR = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager')
UP = os.path.join(MGR, 'upkeep')
NOW = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def login(user, pw):
    with client.session_transaction() as s:
        s.clear()
    return client.post('/login', data={'username': user, 'password': pw, 'shared': 'no'}).status_code == 302


def card():
    p = client.get('/manager?tab=system').get_data(as_text=True)
    i = p.find('id="installStickCard"')
    return p[i:i + 9000] if i >= 0 else ''


def upkeep(files=None, helpers=None, installed=True):
    os.makedirs(os.path.join(UP, 'requests'), exist_ok=True)
    for f in os.listdir(os.path.join(UP, 'requests')):
        os.remove(os.path.join(UP, 'requests', f))
    h = os.path.join(UP, 'helper.txt')
    if installed:
        open(h, 'w').write('installed by setup.sh host')
    elif os.path.exists(h):
        os.remove(h)
    json.dump({'installed': True, 'installfiles': files or {}, 'helpers': helpers or {}}, open(os.path.join(UP, 'status.json'), 'w'))


def reqs():
    d = os.path.join(UP, 'requests')
    return [json.load(open(os.path.join(d, f))) for f in sorted(os.listdir(d)) if f.endswith('.json')]


print('\n--- Install sticks card, with the upkeep helper ---')
check('admin signs in', login('admin', 'admin-test-pw'))
upkeep({})
c = card()
check('no typed line any more', 'make-device-folders.sh' not in c, c[:400])
check('says it makes them by itself, and how long', 'makes the install files by itself' in c and 'to about 3 hours' in c, c[:1500])
check('Get it now button', 'Get it now' in c and '/manager/usb/install-files' in c)
check('Copy from another station still named for no internet', 'Copy from another station' in c)
check('files not made for this version: looks again every minute (14 Dec)', 'data-refresh-every="60"' in c, re.findall(r'data-refresh-every="\d+"', c))

r = client.post('/manager/usb/install-files', data={'do': 'now'})
check('Get it now: a request for the helper', r.status_code == 302 and [x['action'] for x in reqs()] == ['installfiles'], reqs())
c = card()
check('then: "it starts within a minute", and the card refreshes itself', 'starts within a minute' in c and 'data-refresh-every="20"' in c)

upkeep({'state': 'running', 'version': '2026.12.14-test', 'step_no': 2, 'steps': 4, 'step_name': 'Raspberry Pi set of programs',
        'step_started_at': NOW, 'heartbeat': NOW, 'detail': '  7 of 21: building forms ...', 'arch': 'amd64'})
c = card()
check('working: step, name and the last line', 'step 2 of 4' in c and 'Raspberry Pi set of programs' in c and '7 of 21' in c, c[:1500])
check('working: refreshes every 20 s', 'data-refresh-every="20"' in c)
check('working: not shown as quiet', 'No news from it' not in c)
r = client.post('/manager/usb/install-files', data={'do': 'stop'})
check('Stop: a request', [x['action'] for x in reqs()] == ['stop'], reqs())

upkeep({'state': 'running', 'version': 'v', 'step_no': 1, 'steps': 4, 'step_name': 'PC set of programs',
        'step_started_at': NOW, 'heartbeat': '2026-12-13T01:00:00Z', 'arch': 'amd64'})
check('no heartbeat for minutes: says so', 'No news from it' in card())

upkeep({'state': 'failed', 'version': 'v', 'detail': 'STOPPED: less than 40 GB free here; nothing made', 'arch': 'amd64'})
c = card()
check('failed: the reason, and that it tries again', 'less than 40 GB free' in c and 'tries again by itself' in c, c[:1500])

upkeep({'state': 'waiting', 'why': 'waiting for internet (the program sets download their parts)', 'arch': 'amd64'})
check('waiting: says what for', 'waiting for internet' in card())

print('\n--- files from an older version (or by hand), 14 Dec ---')
import shutil  # noqa: E402
ins = os.path.join(app.config.get('RECOVERY_KIT_DIR', ''), '') if app.config.get('RECOVERY_KIT_DIR') else ''
ver = open(os.path.join(os.path.dirname(HERE), 'VERSION')).read().strip()
import upkeep_view as _uv  # noqa: E402
_orig_status = _uv.status
upkeep({'state': 'ok', 'version': '2026.11.06-test', 'done_at': NOW, 'arch': 'amd64'})
with app.app_context():
    st = _uv.status()
check('an older version is not current', st['current'] is False and st['version'] == ver, st)
upkeep({'state': 'ok', 'version': ver, 'done_at': NOW, 'arch': 'amd64'})
with app.app_context():
    st = _uv.status()
check('this version, made: current', st['current'] is True)
c = card()
check('current: the card stays still', 'data-refresh-every="0"' in c, re.findall(r'data-refresh-every="\d+"', c))
upkeep({})
with app.app_context():
    st = _uv.status()
check('never made by the station (by hand): not current', st['current'] is False)
HO = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'handoff')
os.makedirs(HO, exist_ok=True)
GB = 10 ** 9
json.dump({'at': NOW, 'waiting': 0, 'sticks': [], 'errors': [], 'install': {'sources': {
    'pc': {'ok': True, 'bytes': 6 * GB, 'files': 187, 'made': '2026-11-06T16:16:18Z', 'kind': 'PC'},
    'pi': {'ok': True, 'bytes': 5 * GB, 'files': 172, 'made': '2026-11-06T16:09:37Z', 'kind': 'Pi'}}, 'last': {}}},
    open(os.path.join(HO, 'status.json'), 'w'))
c = card()
check('files there but made by hand / older: says so, with Get it now', 'not for this station' in c and 'Get it now' in c
      and 'id="installFilesOlder"' in c, c[:1500])
os.remove(os.path.join(HO, 'status.json'))

print('\n--- the Pi warning, before anyone clicks ---')
upkeep({'arch': 'arm64'})
c = card()
check('a Pi: several hours, said on the card', 'On a Raspberry Pi this takes several hours' in c, c[:1500])
check('a Pi: the button\'s own hover text says so too', re.search(r'title="Make the install files now\. It takes up to several hours on a Raspberry Pi', c))
import upkeep_view  # noqa: E402
P = upkeep_view.percent
check('the bar: start of step 1 of 4', P({'step_no': 1, 'steps': 4}) == 1)
check('the bar: step 2 of 4, stage 3/5, program 5 of 9', P({'step_no': 2, 'steps': 4, 'stage': '3/5', 'detail': '5 of 9: x'}) == int(25 + 25 * (2 + 4 / 9) / 5))
check('the bar never says 100 before it is done, and odd text does no harm', P({'step_no': 4, 'steps': 4, 'stage': '5/5', 'detail': '9 of 9'}) <= 99
      and P({'step_no': 'x', 'steps': None}) == 1 and P({'step_no': 1, 'steps': 4, 'detail': '9 of 3'}) == 1)
upkeep({'state': 'running', 'version': '2026.12.14-test', 'step_no': 2, 'steps': 4, 'step_name': 'Raspberry Pi set of programs', 'heartbeat': NOW, 'detail': 'x'})
check('the bar is on the card', 'id="installFilesBar"' in card() and 'width: 25%' in card(), card()[:2500])
upkeep({'arch': 'amd64'})
check('a PC: no Pi warning', 'On a Raspberry Pi this takes several hours' not in card())

print('\n--- an older station (no upkeep helper yet) ---')
upkeep({}, installed=False)
c = card()
check('says the helpers must be up to date first, no button', 'once its' in c and 'helpers are up to date' in c and 'Get it now' not in c, c[:1500])
r = client.post('/manager/usb/install-files', data={'do': 'now'})
check('a forced post is refused, nothing asked', r.status_code == 302 and not reqs())

print('\n--- operators ---')
check('operator signs in', login('operator', 'operator-test-pw'))
upkeep({})
client.post('/manager/usb/install-files', data={'do': 'now'})
check('an operator can\'t start it', not reqs(), reqs())
check('admin signs in again', login('admin', 'admin-test-pw'))

print('\n--- the Updates card: helpers that bring themselves up to date ---')
json.dump({'installed': 'aaa', 'wanted': 'bbb'}, open(os.path.join(MGR, 'helpers.json'), 'w'))
upkeep({})
p = client.get('/manager?tab=system').get_data(as_text=True)
check('old helpers + upkeep: "bringing themselves up to date", no typed line', 'id="helpersSelf"' in p and 'id="helpersOld"' not in p, p.count('helpers'))
upkeep({}, helpers={'state': 'failed', 'detail': 'the program files did not match the signed release list: a file was changed after signing: x'})
p = client.get('/manager?tab=system').get_data(as_text=True)
check('it failed: the reason, and the line to type as a fallback', 'id="helpersOld"' in p and 'could not update themselves' in p
      and 'did not match the signed release list' in p and 'setup.sh host' in p)
upkeep({}, installed=False)
p = client.get('/manager?tab=system').get_data(as_text=True)
check('no upkeep helper yet: the line to type once', 'id="helpersOld"' in p and 'setup.sh host' in p and 'id="helpersSelf"' not in p)
json.dump({'installed': 'bbb', 'wanted': 'bbb'}, open(os.path.join(MGR, 'helpers.json'), 'w'))

print('\n--- cards that refresh themselves ---')
upkeep({})
r = client.get('/manager/card/installstick')
check('Install sticks card refresh', r.status_code == 200 and 'id="installStickCard"' in r.get_data(as_text=True), r.status_code)
r = client.get('/manager/card/recovery')
check('Recovery Kit card refresh', r.status_code == 200 and 'id="recoveryCard"' in r.get_data(as_text=True), r.status_code)
check('Recovery Kit card idle: no refresh', 'data-refresh-every="0"' in r.get_data(as_text=True))

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILURE(S):\n  - ' % len(fails) + '\n  - '.join(fails)))
import sys  # noqa: E402
sys.exit(1 if fails else 0)
