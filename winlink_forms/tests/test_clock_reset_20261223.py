"""The red "clock went back" banner after an admin sets a clock that ran ahead (23 Dec 2026, the Trailer: 7 hours
fast, set right with "Set the server clock to this device's time", and the banner stayed for hours)."""
import json
import os
import sys
import tempfile

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)
os.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')
import time_view  # noqa: E402

tmp = tempfile.mkdtemp()
time_view.folder = lambda: tmp
fails = 0


def check(name, ok):
    global fails
    print(('ok   ' if ok else 'FAIL ') + name)
    fails += 0 if ok else 1


real = 1_798_000_000.0          # "now", for real
fast = real + 7 * 3600          # the clock 7 hours ahead
time_view._code_time = lambda: fast - 600   # program files stamped while the clock was fast

check('while fast: no alarm, the fast time is remembered', time_view._went_back(fast) is None)
check('clock set right without an admin check: red alarm', (time_view._went_back(real) or {}).get('code') == 'went_back')

# The admin presses Set (server still fast at that moment; the helper moves it back moments later).
time_view.time.time = lambda: fast
time_view._admin_clock_ok(real)
ok = json.load(open(os.path.join(tmp, 'clock-ok.json')))
check('clock-ok remembers the corrected time and when it was pressed', ok['target'] == real and ok['made'] == fast)
check('before the helper applies it: still no alarm', time_view._went_back(fast + 5) is None)
check('and the fast time is not remembered again', float(open(os.path.join(tmp, 'latest-seen.txt')).read()) == real)
check('after the helper applies it: no alarm', time_view._went_back(real + 30) is None)
check('the clock going back again later still alarms',
      (time_view._went_back(real - 3600) or {}).get('code') == 'went_back')
time_view._code_time = lambda: real + 86400   # an update installed later
check('program files newer than the check still count', (time_view._went_back(real + 3600) or {}).get('code') == 'went_back')

# Accept (the time service restarts) with no target: the old marks are forgotten.
time_view._code_time = lambda: fast - 600
time_view.time.time = lambda: fast
time_view._admin_clock_ok(0)
check('after Accept: latest-seen is gone', not os.path.exists(os.path.join(tmp, 'latest-seen.txt')))
check('after Accept and the clock corrected: no alarm', time_view._went_back(real + 400) is None)
print('all passed' if not fails else '%d failed' % fails)
sys.exit(1 if fails else 0)
