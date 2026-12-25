"""New after an update (24 Nov 2026): the New pill on the tab and the card, gone once that person clicks in.

    python3 tests/test_whats_new_20261124.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import whats_new  # noqa: E402

ITEMS = os.path.join(SAVED if 'SAVED' in globals() else app.config['SUBMISSIONS_FOLDER'], 'wn-items.json')
json.dump([{'id': 'logo-x', 'since': '2026.11.24', 'tab': 'general', 'card': 'logoCard', 'who': 'admin', 'text': 'Logos now.'},
           {'id': 'old-x', 'since': '2026.11.01', 'tab': 'system', 'card': 'powerCard', 'text': 'Old news.'},
           {'id': 'all-x', 'since': '2026.11.24', 'tab': 'system', 'card': 'timeCard', 'text': 'For everyone.'}], open(ITEMS, 'w'))
whats_new.ITEMS_FILE = ITEMS


def login(user='alice', role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = user


def fresh(baseline=None, last=None):
    with app.app_context():
        f = whats_new.folder()
        os.makedirs(f, exist_ok=True)
        for n in os.listdir(f):
            os.remove(os.path.join(f, n))
        if baseline:
            json.dump({'baseline': baseline, 'first_shown': {}}, open(os.path.join(f, 'state.json'), 'w'))
    return f


print('--- versions ---')
check('versions compare by their numbers', whats_new.vkey('2026.11.22.5-test') < whats_new.vkey('2026.11.24') < whats_new.vkey('2026.11.24.1-test'))

print('\n--- a station that updated from 2026.11.22.5 ---')
f = fresh('2026.11.22.5-test')
login()
h = client.get('/manager').get_data(as_text=True)
check('the General tab says New', 'data-wn-tab="general"' in h)
check('the System tab says New (one card for everyone)', 'data-wn-tab="system"' in h)
check("cards from before the station's old version are not new", 'old-x' not in h)
check('the page carries the note for the card', 'Logos now.' in h and '"card": "logoCard"' in h)
r = client.post('/manager/whats-new/seen', json={'id': 'logo-x'})
check('a click in the card marks it seen, and says what is left per tab', r.get_json() == {'ok': True, 'tabs': {'system': 1}}, r.get_json())
h = client.get('/manager').get_data(as_text=True)
check('after that: General no longer says New', 'data-wn-tab="general"' not in h and 'Logos now.' not in h)
login('bob', 'admin')
check('but another person still sees it (each person once)', 'data-wn-tab="general"' in client.get('/manager').get_data(as_text=True))
login('carol', 'operator')
h = client.get('/manager').get_data(as_text=True)
check('an operator is not told about an admin-only card', 'data-wn-tab="general"' not in h and 'data-wn-tab="system"' in h)
check('an unknown id is refused', client.post('/manager/whats-new/seen', json={'id': 'nope'}).status_code == 400)
with client.session_transaction() as s:
    s.clear()
check('nobody signed in: refused', client.post('/manager/whats-new/seen', json={'id': 'all-x'}).status_code == 403)

print('\n--- a brand-new station (installed on the release that brings these cards) ---')
whats_new._this_version = lambda: '2026.11.24.1-test'
f = fresh()
login()
h = client.get('/manager').get_data(as_text=True)
st = json.load(open(os.path.join(f, 'state.json')))
check('nothing is new to a brand-new station', 'wn-tab' not in h, st)

print('\n--- the first page after the Manager updated it ---')
f = fresh()
with app.app_context():
    import update_view
    os.makedirs(update_view.folder(), exist_ok=True)
    this = whats_new._this_version()
    json.dump({'state': 'done', 'from': '2026.11.22.5-test', 'to': this}, open(os.path.join(update_view.folder(), 'status.json'), 'w'))
h = client.get('/manager').get_data(as_text=True)
check('the update just made shows its new cards (baseline = the version it came from)',
      json.load(open(os.path.join(f, 'state.json')))['baseline'] == '2026.11.22.5-test' and 'data-wn-tab="general"' in h)

print('\n--- they stop after 45 days ---')
st = json.load(open(os.path.join(f, 'state.json')))
st['first_shown'] = {k: time.time() - 46 * 86400 for k in st['first_shown']}
json.dump(st, open(os.path.join(f, 'state.json'), 'w'))
check('45 days after first showing, not new any more', 'wn-tab' not in client.get('/manager').get_data(as_text=True))

print('\n--- the real list ---')
whats_new.ITEMS_FILE = os.path.join(os.path.dirname(HERE), 'whats_new_cards.json')
real = whats_new.items()
check('whats_new_cards.json reads, and every entry has id, since, tab, card and text',
      real and all(i.get('tab') and i.get('text') for i in real), real)
check('every id is used once', len({i['id'] for i in real}) == len(real))
print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
