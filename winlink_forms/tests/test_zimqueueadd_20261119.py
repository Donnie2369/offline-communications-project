"""zim_queue_add.py (19 Nov 2026): every wanted copy passes the ZIM maker's own checks, a second run adds nothing,
saved 30 Oct settings are kept, the dry run changes nothing.   python3 tests/test_zimqueueadd_20261119.py"""
import glob, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
os.environ['LIBRARY_SHELVES_FILE'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'library_shelves.json')
import zim_maker, zim_queue_add as q
fails = []
def check(label, cond):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond: fails.append(label)
T = tempfile.mkdtemp()
json.dump({'jobs': [{'url': 'https://en.hesperian.org/', 'folder': 'medical', 'state': 'done'}]}, open(os.path.join(T, 'jobs.json'), 'w'))
json.dump({'jobs': [{'url': 'https://www.usa.gov/', 'folder': 'government', 'state': 'queued', 'scope': 'prefix', 'depth': 2, 'pages': 800}]},
          open(os.path.join(T, 'saved-queue-20261030-0829.json'), 'w'))
L = tempfile.mkdtemp()
os.makedirs(os.path.join(L, 'government')); open(os.path.join(L, 'government', 'local_usa-gov_2026-10.zim'), 'w').write('z')
check('a copy already on its shelf is skipped', len(q.main([], T, L)) == 89)
check('dry run: 90 to add, nothing written', len(q.main([], T)) == 90 and not os.path.isdir(os.path.join(T, 'requests')))
q.main(['--go'], T)
files = sorted(glob.glob(os.path.join(T, 'requests', '*.json')))
shelves = {s['folder']: s for s in json.load(open(os.environ['LIBRARY_SHELVES_FILE']))}
reqs = [json.load(open(f)) for f in files]
check('90 requests, every one passes the ZIM maker\'s checks', len(reqs) == 90 and not any(zim_maker.check_request(r, shelves) for r in reqs))
usa = [r for r in reqs if 'usa.gov' in r['url']][0]
check('a saved website keeps its 30 Oct settings', (usa['scope'], usa['depth'], usa['pages']) == ('prefix', 2, 800))
check('new ones first, the six very large channels last', reqs[0]['title'] == 'US National Grid training' and reqs[-1]['title'] == 'Video: Gresham College')
check('a second run adds nothing', q.main(['--go'], T) == [] and len(glob.glob(os.path.join(T, 'requests', '*.json'))) == 90)
print('\n%d problem(s)' % len(fails)); sys.exit(1 if fails else 0)
