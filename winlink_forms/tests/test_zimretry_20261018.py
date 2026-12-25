"""Manager update 2026-10-18 (15:52): ZIM copies can be started again (Retry) and cleared off the list;
only the last 5 finished copies are kept; a copy cut off by a server/Docker restart says so.

    python3 tests/test_zimretry_20261018.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- part 1: the worker (zim_maker.py), with the pretend Docker from test_zim_maker.py --------------------------
_w = open(os.path.join(HERE, 'test_zim_maker.py'), encoding='utf-8').read()
wns = {'__file__': os.path.join(HERE, 'test_zim_maker.py'), '__name__': 'zimsetup'}
exec(compile(_w.split("print('--- checking addresses ---')")[0], 'test_zim_maker.py (set-up)', 'exec'), wns)
zm, m, docker, ask, state = wns['zim_maker'], wns['m'], wns['docker'], wns['ask'], wns['state']
wfails = []


def wcheck(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        wfails.append(what)


def control(name, action):
    with open(os.path.join(state, 'control', name), 'w') as f:
        f.write('%s admin' % action)


print('--- worker: a copy cut off by a restart ---')
wcheck('finished copies kept on the list: 5 by default', m.cfg.keep_jobs == 5, m.cfg.keep_jobs)
ask(id='rs0001', title='Gunsmith')
m.tick()
j = next(x for x in m.jobs if x['id'] == 'rs0001')
docker.running[j['container']] = False
docker.exit[j['container']] = 137
m.tick()
wcheck('code 137 reads "Stopped by a restart ... press Retry"', j['state'] == 'failed'
       and 'Stopped by a restart of the server or of Docker' in j['error'] and 'Retry' in j['error'], j.get('error'))

print('\n--- worker: clearing lines ---')
ask(id='rs0002', title='Still going')
m.tick()
run = next(x for x in m.jobs if x['id'] == 'rs0002')
control('rs0002', 'forget')
m.tick()
wcheck('a running copy is never cleared', any(x['id'] == 'rs0002' for x in m.jobs) and run['state'] == 'running')
control('rs0001', 'forget')
m.tick()
wcheck('a finished copy is cleared', not any(x['id'] == 'rs0001' for x in m.jobs))
for i in range(7):                                       # seven finished copies: only the last 5 stay
    m.jobs.append({'id': 'old%03d' % i, 'state': 'failed', 'title': 'Old %d' % i, 'finished_at': '2026-10-1%dT00:00:00Z' % i})
m.save()
wcheck('only the last 5 finished copies are kept', [x['id'] for x in m.jobs if x['state'] == 'failed']
       == ['old%03d' % i for i in range(2, 7)], [x['id'] for x in m.jobs])
control('_all', 'forget_finished')
m.tick()
wcheck('"Clear all" clears every finished copy and nothing running',
       [x['id'] for x in m.jobs] == ['rs0002'], [x['id'] for x in m.jobs])

# ---- part 2: the Manager ------------------------------------------------------------------------------------------
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import library_manager  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
with app.app_context():
    ZD = library_manager.zim_dir()
for sub in ('requests', 'control'):
    os.makedirs(os.path.join(ZD, sub), exist_ok=True)
with app.app_context():
    shelf = next(iter(library_manager._shelves()))

failed = {'id': 'abc123def456', 'kind': 'youtube', 'url': 'https://www.youtube.com/@AmericanGunsmith',
          'title': 'American Gunsmith Institute', 'folder': shelf, 'since': 'all', 'small': True, 'state': 'failed',
          'error': 'Stopped by a restart of the server or of Docker (code 137). A copy cannot carry on after that: press Retry to start it again',
          'finished_at': '2026-10-18T22:11:00Z', 'by': 'admin'}
web = {'id': 'web000000001', 'kind': 'website', 'url': 'https://fpvboys.com/', 'title': 'FPV Drone Build Guide',
       'folder': shelf, 'scope': 'host', 'depth': 3, 'pages': 2000, 'state': 'cancelled', 'finished_at': '2026-10-18T20:56:00Z'}
done = [{'id': 'don%09d' % i, 'kind': 'website', 'url': 'https://a%d.org/' % i, 'title': 'Done %d' % i, 'folder': shelf,
         'state': 'done', 'file': 'x.zim', 'size': 10, 'finished_at': '2026-10-17T0%d:00:00Z' % i} for i in range(5)]
with open(os.path.join(ZD, 'jobs.json'), 'w') as f:
    json.dump({'jobs': done + [web, failed]}, f)

print('\n--- the card ---')
wiki = client.get('/manager?tab=wiki').get_data(as_text=True)
check('Recent copies shows only the last 5, says so, and has Clear all', '(the last 5)' in wiki
      and 'Clear all' in wiki and wiki.count('title="Clear this line') == 5, wiki.count('title="Clear this line'))
check('Retry on the stopped and the cancelled copy, not on finished ones',
      wiki.count('> Retry</button>') == 2 and '/abc123def456/retry' in wiki and '/web000000001/retry' in wiki)
check('the restart reason is shown', 'Stopped by a restart of the server or of Docker' in wiki)

print('\n--- Retry ---')
r = client.post('/manager/library/zim/abc123def456/retry')
reqs = [json.load(open(os.path.join(ZD, 'requests', n))) for n in os.listdir(os.path.join(ZD, 'requests'))]
check('a new request with the same settings and a new id', len(reqs) == 1 and reqs[0]['id'] != 'abc123def456'
      and all(reqs[0].get(k) == failed[k] for k in ('kind', 'url', 'title', 'folder', 'since', 'small'))
      and reqs[0].get('retry_of') == 'abc123def456' and reqs[0].get('by') == 'tester', reqs)
check('the old line is asked to be cleared', open(os.path.join(ZD, 'control', 'abc123def456')).read().startswith('forget'))
import zim_maker  # noqa: E402
check('the worker accepts the new request', zim_maker.check_request(reqs[0], library_manager._shelves()) == '')
with client.session_transaction() as s:
    s.pop('_flashes', None)
r = client.post('/manager/library/zim/abc123def456/retry')
check('Retry twice does not queue it twice', len(os.listdir(os.path.join(ZD, 'requests'))) == 1)
with client.session_transaction() as s:
    msgs = [m for _, m in s.get('_flashes', [])]
check('23 Nov: a request not picked up yet says "about to be added"',
      any('American Gunsmith Institute" is waiting, about to be added' in m for m in msgs), msgs)
check('23 Nov: ... and goes to that copy\'s card', '#zimJob-' + reqs[0]['id'] in r.headers.get('Location', ''), r.headers.get('Location'))
# The worker has taken it, behind two others: the message gives its number in the queue.
pending = os.path.join(ZD, 'requests', reqs[0]['id'] + '.json')
saved_req = json.load(open(pending))
os.remove(pending)
ahead = [{'id': 'q%011d' % i, 'kind': 'website', 'url': 'https://q%d.org/' % i, 'title': 'Q%d' % i, 'folder': shelf,
          'state': 'queued'} for i in range(2)]
running = {'id': 'runrunrun001', 'kind': 'website', 'url': 'https://busy.org/', 'title': 'Busy', 'folder': shelf, 'state': 'running'}
with open(os.path.join(ZD, 'jobs.json'), 'w') as f:
    json.dump({'jobs': done + [web, failed, running] + ahead + [dict(saved_req, state='queued')]}, f)
with client.session_transaction() as s:
    s.pop('_flashes', None)
r = client.post('/manager/library/zim/abc123def456/retry')
with client.session_transaction() as s:
    msgs = [m for _, m in s.get('_flashes', [])]
check('23 Nov: a waiting copy gives its number ("number 3")', any('is already waiting, number 3' in m for m in msgs), msgs)
wiki = client.get('/manager?tab=wiki').get_data(as_text=True)
check('23 Nov: each copy\'s card has an id to jump to', 'id="zimJob-%s"' % saved_req['id'] in wiki)
with open(os.path.join(ZD, 'jobs.json'), 'w') as f:
    json.dump({'jobs': done + [web, failed, dict(saved_req, state='running')]}, f)
with client.session_transaction() as s:
    s.pop('_flashes', None)
client.post('/manager/library/zim/abc123def456/retry')
with client.session_transaction() as s:
    msgs = [m for _, m in s.get('_flashes', [])]
check('23 Nov: a running copy says "is copying now"', any('is copying now' in m for m in msgs), msgs)
with open(os.path.join(ZD, 'jobs.json'), 'w') as f:
    json.dump({'jobs': done + [web, failed]}, f)
with open(pending, 'w') as f:
    json.dump(saved_req, f)
client.post('/manager/library/zim/web000000001/retry')
reqs = [json.load(open(os.path.join(ZD, 'requests', n))) for n in os.listdir(os.path.join(ZD, 'requests'))]
w2 = [q for q in reqs if q.get('kind') == 'website']
check('a website copy keeps its scope, depth and pages', len(w2) == 1 and (w2[0]['scope'], w2[0]['depth'], w2[0]['pages']) == ('host', 3, 2000), w2)
client.post('/manager/library/zim/doesnotexist1/retry')
check('Retry of an unknown copy does nothing', len(os.listdir(os.path.join(ZD, 'requests'))) == 2)

print('\n--- Clear ---')
client.post('/manager/library/zim/don000000000/forget')
check('× writes a forget for that line', open(os.path.join(ZD, 'control', 'don000000000')).read().startswith('forget'))
client.post('/manager/library/zim/clear-finished')
check('Clear all writes one forget_finished', open(os.path.join(ZD, 'control', '_all')).read().startswith('forget_finished'))
with client.session_transaction() as s:
    s['role'] = 'operator'
before = len(os.listdir(os.path.join(ZD, 'requests')))
client.post('/manager/library/zim/abc123def456/retry')
check('an operator cannot Retry (it starts a download)', len(os.listdir(os.path.join(ZD, 'requests'))) == before)

print()
allf = wfails + fails
if allf:
    print('FAILED: %d' % len(allf))
    for f in allf:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
