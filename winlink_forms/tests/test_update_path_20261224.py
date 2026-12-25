"""24 Dec 2026: the update helper (Install now) runs as the station's user.  The forms program (root) must keep its
path open (o+x on submissions, manager, manager/hub) and leave the hub key readable by that user (still 600)."""
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import records_perms  # noqa: E402

fails = []


def check(label, cond, extra=''):
    print('  %s %s%s' % ('ok  ' if cond else 'FAIL', label, '' if cond else '  [%s]' % extra))
    if not cond:
        fails.append(label)


if os.geteuid() != 0:
    print('  skip (needs root to make root-owned files): ok')
    sys.exit(0)
w = tempfile.mkdtemp()
sub = os.path.join(w, 'submissions')
hub = os.path.join(sub, 'manager', 'hub')
os.makedirs(hub)
recs = os.path.join(sub, 'records')
os.makedirs(recs)
for d in (sub, os.path.join(sub, 'manager'), hub):
    os.chown(d, 1000, 1000)
    os.chmod(d, 0o700)                          # the 18 Dec hand lock-down on the QTH
os.chown(sub, 1000, 1000)
key = os.path.join(hub, 'station.key')
with open(key, 'w') as f:
    f.write('x')
os.chmod(key, 0o600)                            # saved by the forms program: root's
records_perms.harden(sub, recs)
for d in (sub, os.path.join(sub, 'manager'), hub):
    m = stat.S_IMODE(os.stat(d).st_mode)
    check('%s: pass-through for the update helper, nothing more' % os.path.relpath(d, w), m == 0o701, oct(m))
st = os.stat(key)
check('hub key now the station user\'s, still owner-only', st.st_uid == 1000 and stat.S_IMODE(st.st_mode) == 0o600, (st.st_uid, oct(st.st_mode)))
check('records still owner-only', stat.S_IMODE(os.stat(recs).st_mode) == 0o700)
os.chown(sub, 0, 0)
os.chown(key, 0, 0)
records_perms.harden(sub, recs)
check('a station whose submissions folder is root\'s: the key is left as it is', os.stat(key).st_uid == 0)
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hub_client.py')).read()
check('joining from the Manager saves the key for the station user', 'give_to_station_user(path + \'.tmp\'' in src)
print('\n%s' % ('ALL PASSED' if not fails else '%d FAILURE(S)' % len(fails)))
sys.exit(1 if fails else 0)
