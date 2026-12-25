"""25 Dec 2026: no event set shows a welcome; End this event; empty library shelves are one line; Add a document works on
a station with no sections yet.

    python3 tests/test_fieldtest_20261225.py        (from winlink_forms/)
"""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_look_20261106.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the menu, by")[0].replace("HERE = os.path.dirname(os.path.abspath(__file__))", ''),
             'test_look_20261106.py (set-up)', 'exec'))
import current_event as ce  # noqa: E402
import system_status  # noqa: E402

env(KIT_KIND='full', WELFARE_FORMS='yes', AGENCY_FORMS='yes')


def login(role='admin'):
    with client.session_transaction() as s:
        s.update(logged_in=True, role=role, username='tester')


print('\n--- End this event ---')
login('operator')
client.post('/manager/updates/post', data={'text': 'Lunch at noon'})
check('(a post made from the Manager shows)', 'Lunch at noon' in client.get('/site/').get_data(as_text=True))
with app.test_request_context('/'):
    ce.set_info('Showers 7 to 9')
r = client.post('/manager/updates/end-event', data={})
check('without the confirmation: nothing changes', 'Sample Storm' in client.get('/site/').get_data(as_text=True))
h = client.get('/manager?tab=updates').get_data(as_text=True)
check('the button is on the Shelter Feed tab, saying what it takes off', 'id="endEvent"' in h and 'Messages people sent are not touched' in h)
r = client.post('/manager/updates/end-event', data={'confirm': 'yes'})
h = client.get('/site/').get_data(as_text=True)
check('the event is gone from the front page', 'Sample Storm' not in h, h[-900:])
check('and its shelter info box', 'kj-shelter-info' not in h and 'Showers' not in h)
with app.app_context():
    import updates_feed
    mine = updates_feed.list_posts()
    kept = os.listdir(updates_feed.removed_dir())
check('posts made from the Manager are off the website', mine == [] and 'Lunch at noon' not in h, mine)
check('a copy of it is kept', any(k.startswith('upd-') for k in kept), kept)
check('with nothing set: a welcome, never "None" and never "all is well"', 'Welcome to ' in h and 'Current Event - None' not in h
      and 'Nothing' not in h.split('<main')[-1][:3000].replace('Nothing has been', 'Nothing'), h[-900:])
client.get('/logout')
with client.session_transaction() as s:
    s.clear()
r = client.post('/manager/updates/end-event', data={'confirm': 'yes'})
check('signed out: refused', r.status_code in (302, 401, 403) and 'login' in (r.headers.get('Location') or 'login'))

print('\n--- empty library shelves: one line ---')
lib = tempfile.mkdtemp(prefix='lib-')
os.environ['SHARE_LIBRARY_DIR'] = lib
shelves = system_status.library_folders()
for f in shelves:
    os.makedirs(os.path.join(lib, f))
probs = [{'key': 'page:/resources/%s/' % f, 'what': 'Page fails'} for f in shelves] + \
        [{'key': 'restarting:kiwix_shelf_%s' % f.replace('-', '_'), 'what': 'keeps restarting'} for f in shelves] + \
        [{'key': 'page:/pat/', 'what': 'Page /pat/ fails'}]
rest, empty = system_status.fold_empty_shelves(probs)
check('21 problems on a station with no books become one real one', [p['key'] for p in rest] == ['page:/pat/'] and empty == len(shelves), (rest, empty))
open(os.path.join(lib, shelves[0], 'a.zim'), 'w').write('x')
rest, empty = system_status.fold_empty_shelves(probs)
check('a shelf that has a book and fails is still a problem', len(rest) == 3 and empty == len(shelves) - 1, rest)
os.environ['SHARE_LIBRARY_DIR'] = '/nowhere-at-all'
check('library folder not visible: nothing is hidden', system_status.fold_empty_shelves(probs) == (probs, 0))

print('\n--- Add a document on a new station ---')
import documents_view  # noqa: E402
docs = tempfile.mkdtemp(prefix='docs-')
real = documents_view.docs_root
documents_view.docs_root = lambda: docs
login()
with app.test_request_context('/'):
    from flask import session
    session.update(logged_in=True, role='admin', username='tester')
    c = str(documents_view.render_card())
check('no sections yet: not red, and it says how to make the first', 'Can\'t add documents' not in c and 'none yet' in c, c[:600])
documents_view.docs_root = lambda: docs + '/gone'
with app.test_request_context('/'):
    session.update(logged_in=True, role='admin', username='tester')
    c = str(documents_view.render_card())
check('the folder itself missing: still red', 'Can\'t add documents right now' in c)
documents_view.docs_root = real

print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
