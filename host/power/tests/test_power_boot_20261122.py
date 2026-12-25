"""The power helper never acts on a request written before this start of the computer (22 Nov 2026).

    python3 host/power/tests/test_power_boot_20261122.py
"""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
data = tempfile.mkdtemp(prefix='power-')
os.environ['KJ6TTN_DATA'] = data
loader = importlib.machinery.SourceFileLoader('kj6ttn_power', os.path.join(HERE, '..', 'kj6ttn-power'))
spec = importlib.util.spec_from_loader('kj6ttn_power', loader)
p = importlib.util.module_from_spec(spec)
loader.exec_module(p)
ran = []
p.subprocess.run = lambda *a, **k: ran.append(a)          # never really restart in a test
p.subprocess.call = lambda *a, **k: ran.append(a)
fails = []


def check(name, ok, extra=''):
    print('  %-4s %s%s' % ('ok' if ok else 'FAIL', name, '' if ok else '  %r' % (extra,)))
    if not ok:
        fails.append(name)


os.makedirs(p.REQ)
req = os.path.join(p.REQ, '1-shutdown.json')
json.dump({'action': 'shutdown', 'by': 'tester'}, open(req, 'w'))
old = time.time() - 120
os.utime(req, (old, old))
p.boot_time = lambda: time.time() - 60                    # the computer started 60 s ago; the request is 2 min old
p.main()
log = [json.loads(l) for l in open(os.path.join(p.FOLDER, 'log.jsonl'))]
check('a request from before this start is not acted on', not ran and log[-1].get('done') == 'nothing'
      and 'before this start' in log[-1].get('why', ''), (ran, log))
check('... and it is cleared', not os.listdir(p.REQ))
check('the timer that backs up the folder watch exists',
      os.path.exists(os.path.join(HERE, '..', 'systemd', 'kj6ttn-power.timer')))
print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
