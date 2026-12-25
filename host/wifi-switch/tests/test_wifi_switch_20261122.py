"""Wi-Fi for phones on or off: the host helper (22 Nov 2026).

    python3 host/wifi-switch/tests/test_wifi_switch_20261122.py
"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
data = tempfile.mkdtemp(prefix='wifi-')
os.environ['KJ6TTN_DATA'] = data
loader = importlib.machinery.SourceFileLoader('kj6ttn_wifi_switch', os.path.join(HERE, '..', 'kj6ttn-wifi-switch'))
w = importlib.util.module_from_spec(importlib.util.spec_from_loader('kj6ttn_wifi_switch', loader))
loader.exec_module(w)
fails = []
calls = []
unit = {'present': True, 'active': 'active', 'enabled': 'enabled'}


def fake_run(args):
    calls.append(args)
    if args[1] == 'cat':
        return subprocess.CompletedProcess(args, 0 if unit['present'] else 1, '', '')
    if args[1] == 'is-active':
        return subprocess.CompletedProcess(args, 0, unit['active'] + '\n', '')
    if args[1] == 'is-enabled':
        return subprocess.CompletedProcess(args, 0, unit['enabled'] + '\n', '')
    if args[1] in ('enable', 'disable'):
        unit['active'] = 'active' if args[1] == 'enable' else 'inactive'
        unit['enabled'] = 'enabled' if args[1] == 'enable' else 'disabled'
        return subprocess.CompletedProcess(args, 0, '', '')
    return subprocess.CompletedProcess(args, 1, '', 'unexpected')


w.run = fake_run
w.boot_time = lambda: time.time() - 3600


def check(name, ok, extra=''):
    print('  %-4s %s%s' % ('ok' if ok else 'FAIL', name, '' if ok else '  %r' % (extra,)))
    if not ok:
        fails.append(name)


def ask(action, age=0):
    os.makedirs(w.REQ, exist_ok=True)
    p = os.path.join(w.REQ, '%d-%s.json' % (time.time() * 1000, action))
    json.dump({'action': action, 'by': 'tester'}, open(p, 'w'))
    if age:
        os.utime(p, (time.time() - age, time.time() - age))


def st():
    return json.load(open(os.path.join(w.FOLDER, 'state.json')))


os.makedirs(w.FOLDER, exist_ok=True)
w.main()
check('it notes the Wi-Fi is on', st().get('present') and st().get('on'))
ask('off')
w.main()
check('off: disabled and stopped (stays off after a restart)', ['systemctl', 'disable', '--now', w.UNIT] in calls and not st()['on'])
ask('on')
w.main()
check('on: enabled and started', ['systemctl', 'enable', '--now', w.UNIT] in calls and st()['on'])
calls.clear()
ask('reboot')
ask('off', age=900)
w.main()
check('an unknown action or an old request does nothing', not [c for c in calls if c[1] in ('enable', 'disable')] and st()['on'])
unit['present'] = False
ask('off')
w.main()
check('no Wi-Fi for phones on this station: nothing done, card hidden', st() .get('present') is False)
print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
