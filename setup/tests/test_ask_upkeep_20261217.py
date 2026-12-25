"""Straight after an update, the station asks upkeep to bring new helpers now (17 Dec 2026).

13 Dec: the go box got the station link only at the next hourly upkeep, an hour after its update, so the first copy
from the QTH timed out.  helpers_stamp.py ask-upkeep leaves a request that kj6ttn-upkeep.path acts on at once.

    python3 setup/tests/test_ask_upkeep_20261217.py
"""
import json
import os
import subprocess
import sys
import tempfile

TOP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STAMP = os.path.join(TOP, 'setup', 'helpers_stamp.py')
ok = fail = 0


def check(name, cond, extra=''):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(('  ok   ' if cond else '  FAIL ') + name + ('' if cond else '  [%s]' % str(extra)[-300:]))


def run(*args):
    return subprocess.run([sys.executable, STAMP] + list(args), capture_output=True, text=True)


def requests(sub):
    d = os.path.join(sub, 'manager', 'upkeep', 'requests')
    return sorted(n for n in os.listdir(d) if n.endswith('.json')) if os.path.isdir(d) else []


sub = tempfile.mkdtemp(prefix='sub-')
os.makedirs(os.path.join(sub, 'manager'))
json.dump({'installed': 'aaaa', 'wanted': 'aaaa'}, open(os.path.join(sub, 'manager', 'helpers.json'), 'w'))
r = run('ask-upkeep', sub)
reqs = requests(sub)
body = json.load(open(os.path.join(sub, 'manager', 'upkeep', 'requests', reqs[0]))) if len(reqs) == 1 else {}
check('helpers already current: says only that an update ended (25 Dec 2026), and prints nothing',
      r.returncode == 0 and not r.stdout and body == {'action': 'updated', 'by': 'update'}, (r.stdout, reqs, body))
for n in reqs:
    os.remove(os.path.join(sub, 'manager', 'upkeep', 'requests', n))

json.dump({'installed': 'aaaa', 'wanted': 'bbbb'}, open(os.path.join(sub, 'manager', 'helpers.json'), 'w'))
r = run('ask-upkeep', sub)
reqs = requests(sub)
check('helpers older than the update: one request for upkeep', r.returncode == 0 and len(reqs) == 1, reqs)
body = json.load(open(os.path.join(sub, 'manager', 'upkeep', 'requests', reqs[0]))) if reqs else {}
check('...the request upkeep acts on ({"action": "helpers"})', body.get('action') == 'helpers', body)
check('...and the update says so, with the line to type only as a fallback',
      'bringing them now' in r.stdout and 'setup.sh host' in r.stdout, r.stdout)
check('no half-written request left behind', not any(n.endswith('.tmp') for n in os.listdir(
      os.path.join(sub, 'manager', 'upkeep', 'requests'))))

json.dump({'wanted': 'bbbb'}, open(os.path.join(sub, 'manager', 'helpers.json'), 'w'))
r = run('ask-upkeep', sub)
check('never installed yet: asked too', len(requests(sub)) == 2, requests(sub))

src = open(os.path.join(TOP, 'host', 'upkeep', 'kj6ttn-upkeep'), encoding='utf-8').read()
check("upkeep accepts that request", "'helpers'" in src and "d.get('action') in ('installfiles', 'stop', 'helpers', 'kitnet', 'updated')" in src)
path_unit = open(os.path.join(TOP, 'host', 'upkeep', 'systemd', 'kj6ttn-upkeep.path'), encoding='utf-8').read()
check('and starts at once for a request file', 'manager/upkeep/requests/*.json' in path_unit)
for script in ('hub-update-steps.sh', 'pi-update.sh'):
    s = open(os.path.join(TOP, 'setup', script), encoding='utf-8').read()
    check('%s asks upkeep after an update' % script, 'helpers_stamp.py" ask-upkeep' in s or 'helpers_stamp.py ask-upkeep' in s)

print('\n== %d ok, %d FAIL' % (ok, fail))
sys.exit(1 if fail else 0)
