"""Recovery Kit card on a station with no internet (23 Dec 2026, the Trailer: 111 items showed
"A problem in the Recovery Kit program itself" when the only trouble was "[Errno -3] Temporary failure in name
resolution").  A check that failed only because the maker's site couldn't be reached is grey "Can't check now",
not a red problem; real problems stay red."""
import os
import sys

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)
os.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')
import recovery_view  # noqa: E402

fails = 0


def check(name, ok):
    global fails
    print(('ok   ' if ok else 'FAIL ') + name)
    fails += 0 if ok else 1


dns = 'URLError: <urlopen error [Errno -3] Temporary failure in name resolution>'
dl = "download failed: https://example.org/x.pdf (<urlopen error [Errno -3] Temporary failure in name resolution>)"
check('a name-resolution error is explained as the site not reachable',
      'could not be reached' in recovery_view.explain(dns))
check('not as a fault in the program', 'program itself' not in recovery_view.explain(dns))
check('a real program fault still says so',
      'program itself' in recovery_view.explain('OSError: [Errno 39] Directory not empty'))

status = {'updated': '2026-12-24T04:00:00Z', 'items': {
    'a': {'name': 'Alpine', 'category': '1-operating-systems', 'state': 'failed', 'error': dns},
    'b': {'name': 'Direwolf guide', 'category': '7-manuals', 'state': 'failed', 'error': dl},
    'c': {'name': 'Broken', 'category': '7-manuals', 'state': 'failed', 'error': 'OSError: [Errno 39] Directory not empty'},
    'd': {'name': 'Rufus', 'category': '2-rescue', 'state': 'ok', 'bytes': 3000000},
}}
recovery_view._read_status = lambda: status
recovery_view.control = lambda: {}
import tempfile  # noqa: E402
_tmp = tempfile.mkdtemp()
recovery_view.folder = lambda: _tmp
s = recovery_view.summary()
check('offline failures are not counted as problems', s['counts']['failed'] == 1)
check('they are counted as offline', s['counts']['offline'] == 2)
items = {i['name']: i for g in s['groups'] for i in g['items']}
check("offline item badge says Can't check now", items['Alpine']['label'] == "Can't check now")
check('offline item says the copy here is kept', 'kept' in items['Alpine']['plain'])
check('a real fault is still a Problem', items['Broken']['label'] == 'Problem')
check('the raw message is still there under more', items['Alpine']['error'] == dns)
print('all passed' if not fails else '%d failed' % fails)
sys.exit(1 if fails else 0)
