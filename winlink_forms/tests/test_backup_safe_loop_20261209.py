"""The USB card's "is the backup stick complete?" check no longer loops (9 Dec 2026).

    python3 tests/test_backup_safe_loop_20261209.py          (from winlink_forms/)

Found on the QTH: handoff_view.status() asked usb_copy.status(), which asks handoff_view.status() again, round and
round to Python's depth limit (about 7 s each time) before the error was caught quietly.  Every Manager page builds the
USB cards several times, so pages took over a minute and timed out.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_usbhandoff_20261017.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the card, and switching it on ---')")[0],
             'test_usbhandoff_20261017.py (set-up)', 'exec'))

import handoff_view  # noqa: E402
import usb_copy      # noqa: E402


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f)


def stick(role, on_stick, pending=0, uuid='KEEP-0001'):
    return {'uuid': uuid, 'approved': True, 'role': role, 'writable': True,
            'copy': {'on_stick': on_stick, 'pending': pending}}


now = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
with app.app_context():
    status_path = handoff_view.folder('status.json')
    summary_path = usb_copy.folder('summary.json')

print('\n--- no loop: the USB status never asks the copy status back ---')
real = usb_copy.status
calls = {'n': 0}


def counting():
    calls['n'] += 1
    return real()


usb_copy.status = counting
put(summary_path, {'total': 12})
put(status_path, {'at': now, 'sticks': [stick('keep', 12)]})
with app.test_request_context('/manager'):
    t = time.time()
    st = handoff_view.status()
    took = time.time() - t
check('handoff_view.status() does not call usb_copy.status()', calls['n'] == 0, calls)
check('it takes well under a second', took < 1.0, took)
usb_copy.status = real

print('\n--- the answer is still right ---')
check('a Server Message Backup USB holding all 12 messages: backup is safe', st['backup_safe'] is True, st['backup_safe'])
put(status_path, {'at': now, 'sticks': [stick('keep', 11)]})
with app.test_request_context('/manager'):
    check('one message short: not safe', handoff_view.status()['backup_safe'] is False)
put(status_path, {'at': now, 'sticks': [stick('keep', 12, pending=1)]})
with app.test_request_context('/manager'):
    check('still writing one: not safe', handoff_view.status()['backup_safe'] is False)
put(status_path, {'at': now, 'sticks': [stick('carry', 12, uuid='CARRY-0001')]})
with app.test_request_context('/manager'):
    check('only a Message Transfer USB: not the backup, not safe', handoff_view.status()['backup_safe'] is False)
put(status_path, {'at': now, 'sticks': []})
with app.test_request_context('/manager'):
    check('no stick at all: not safe', handoff_view.status()['backup_safe'] is False)

print('\n--- the copy card still agrees with it ---')
put(status_path, {'at': now, 'sticks': [stick('keep', 12)]})
with app.test_request_context('/manager'):
    t = time.time()
    c = usb_copy.status()
    took = time.time() - t
check('usb_copy.status() is quick too', took < 1.0, took)
check('and calls the backup stick complete', any(k.get('role') == 'keep' and k.get('complete') for k in c['sticks']), c['sticks'])

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
