"""Install sticks card (PC and Pi) on the System tab (7 Dec 2026): handoff_view.install_stick_*.

    python3 tests/test_install_stick_card_20261207.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile
import time

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

HO = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'handoff')
os.makedirs(os.path.join(HO, 'requests'), exist_ok=True)
for f in os.listdir(os.path.join(HO, 'requests')):
    os.remove(os.path.join(HO, 'requests', f))


def login(user, pw):
    with client.session_transaction() as s:
        s.clear()
    return client.post('/login', data={'username': user, 'password': pw, 'shared': 'no'}).status_code == 302


def helper_status(install, sticks=()):
    json.dump({'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'waiting': 0, 'sticks': list(sticks),
               'errors': [], 'install': install}, open(os.path.join(HO, 'status.json'), 'w'))


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


def card():
    p = page()
    i = p.find('id="installStickCard"')
    return p[i:p.find('id="', p.find('</table>', i) if '</table>' in p[i:] else i + 20)] if i >= 0 else ''


def reqs():
    return [json.load(open(os.path.join(HO, 'requests', f))) for f in sorted(os.listdir(os.path.join(HO, 'requests')))
            if f.endswith('.json')]


print('\n--- PC install stick card ---')
check('admin signs in', login('admin', 'admin-test-pw'))
helper_status({'sources': {'pc': {'ok': False}, 'pi': {'ok': False}}, 'last': {}})
p = page()
check('the System tab has the card for an admin', 'id="installStickCard"' in p)
check('no files yet: it says how they come (13 Dec: by themselves, or Copy from another station)',
      'makes the install files by itself' in p and 'Copy from another station' in p and 'make-device-folders.sh' not in p)

GB = 1000 ** 3
sticks = [{'uuid': 'AAAA-1111', 'total': 64 * GB, 'free': 60 * GB, 'approved': False, 'backup': False, 'writable': True},
          {'uuid': 'BBBB-2222', 'total': 64 * GB, 'free': 60 * GB, 'approved': True, 'role': 'carry', 'backup': False, 'writable': True},
          {'uuid': 'CCCC-3333', 'total': 8 * GB, 'free': 7 * GB, 'approved': False, 'backup': False, 'writable': True}]
helper_status({'sources': {'pc': {'ok': True, 'bytes': 12 * GB, 'files': 40, 'made': '2026-12-06T20:00:00Z', 'kind': 'PC',
                                  'windows': True},
                           'pi': {'ok': True, 'bytes': 9 * GB, 'files': 30, 'made': '2026-12-06T20:00:00Z'}}, 'last': {}}, sticks)
p = card()
check('files ready: size shown', '12.0 GB' in p)
check('a spare stick has both buttons', 'value="AAAA-1111"' in p and 'Make the PC install stick' in p
      and 'Make the Pi install stick' in p and 'value="pi"' in p)
check('both kinds listed with sizes', '12.0 GB' in p and '9.0 GB' in p)
check('a message stick is not offered', 'value="BBBB-2222"' not in p and 'used for messages' in p)
check('a small stick says too small', 'value="CCCC-3333"' not in p and 'Too small' in p)

r = client.post('/manager/usb/install-stick', data={'uuid': 'AAAA-1111'})
check('Start writes the request for the helper', r.status_code == 302 and
      any(q.get('action') == 'install-stick' and q.get('uuid') == 'AAAA-1111' and q.get('kind') == 'pc'
          and q.get('by') == 'admin' for q in reqs()), reqs())
client.post('/manager/usb/install-stick', data={'uuid': 'AAAA-1111', 'kind': 'pi'})
check('the Pi button asks for a Pi stick', any(q.get('kind') == 'pi' for q in reqs()), reqs())
client.post('/manager/usb/install-stick', data={'uuid': '../etc'})
check('a bad stick id is refused', not any(q.get('uuid') == '../etc' for q in reqs()))

helper_status({'sources': {'pc': {'ok': True, 'bytes': 12 * GB, 'files': 40, 'made': ''}, 'pi': {'ok': False}},
               'job': {'uuid': 'AAAA-1111', 'by': 'admin', 'kind': 'pc', 'started': '', 'phase': 'copy', 'copied': 3 * GB,
                       'need': 12 * GB, 'total': 12 * GB, 'checked': 0, 'file': 'programs/forms.tar', 'check_total': 0},
               'last': {}}, sticks)
p = page()
check('working: progress shown', 'copying 3.0 of 12.0 GB' in p and '25%' in p)
check('one kind missing: says how it comes', 'makes the install files by itself' in p and 'make-device-folders.sh' not in p)
client.post('/manager/usb/install-stick/stop')
check('Stop writes the request', any(q.get('action') == 'install-stop' for q in reqs()))

helper_status({'sources': {'pc': {'ok': True, 'bytes': 12 * GB, 'files': 40, 'made': ''}, 'pi': {'ok': True, 'bytes': GB, 'files': 3}},
               'last': {'uuid': 'AAAA-1111', 'kind': 'pi', 'ok': True, 'detail': 'every file was read back from the stick and matches'}},
              sticks)
check('done: says it was checked', 'Pi install stick, stick AAAA-1111: every file was read back' in page())

print('\n--- operators ---')
client.post('/manager/users/add', data={'username': 'op1', 'role': 'operator', 'password': 'oppass1234', 'password2': 'oppass1234'})
check('an operator signs in', login('op1', 'oppass1234'))
check('an operator does not see the card', 'id="installStickCard"' not in page())
n = len(reqs())
client.post('/manager/usb/install-stick', data={'uuid': 'AAAA-1111'})
check('an operator cannot start one', len(reqs()) == n)

print('\n--- 23 Dec 2026: the card refreshes itself while a Make request waits for the USB helper ---')
check('admin signs in again', login('admin', 'admin-test-pw'))
for f in os.listdir(os.path.join(HO, 'requests')):
    os.remove(os.path.join(HO, 'requests', f))
helper_status({'sources': {'pc': {'ok': False}, 'pi': {'ok': False}}, 'last': {}})
c = card()
check('idle with nothing waiting: no Starting badge', 'Starting…' not in c)
json.dump({'action': 'install-stick', 'uuid': 'AAAA-1111', 'kind': 'pc'},
          open(os.path.join(HO, 'requests', '%d-install-stick.json' % int(time.time() * 1000)), 'w'))
c = card()
check('a waiting request shows Starting…', 'Starting…' in c)
check('and refreshes every 5 seconds', 'data-refresh-every="5"' in c)
old = os.path.join(HO, 'requests', '1-install-stick.json')
for f in os.listdir(os.path.join(HO, 'requests')):
    os.replace(os.path.join(HO, 'requests', f), old)
os.utime(old, (time.time() - 600, time.time() - 600))
check('a request left for over 2 minutes (no helper) stops the fast refresh', 'data-refresh-every="5"' not in card())
os.remove(old)

print('\n%d check(s) failed' % len(fails) if fails else '\nAll PC install stick card checks passed')
sys.exit(1 if fails else 0)
