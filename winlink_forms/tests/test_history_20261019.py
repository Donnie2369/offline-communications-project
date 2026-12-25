"""Manager update manager-20261019: one Message history, Download again logged with who,
the Waiting to Send count coloured by age (served-agency forms counted too), problem
lists on Waiting to Send and System instead of banners, Delete on Users, the served
agency list on Users, and the false orphan box.

    python3 tests/test_history_20261019.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import outbox_view  # noqa: E402
import history_view  # noqa: E402


def flashes():
    with client.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


def pane(html, key):
    start = html.index('id="tab-%s"' % key)
    nxt = html.find('class="tab-pane', start + 10)
    return html[start:nxt if nxt != -1 else len(html)]


def users_after():
    return pane(client.get('/manager?tab=users').get_data(as_text=True), 'users')


def login(user='admin', pw='admin-test-pw'):
    with client.session_transaction() as s:
        s.clear()
    client.post('/login', data={'username': user, 'password': pw})
    flashes()


def rows_by_title():
    with app.test_request_context():
        return {r['title']: r for r in history_view.history()['rows']}


SAVED = app.config['SUBMISSIONS_FOLDER']
login()

print('\n--- one Message history on Sent Messages ---')
set_mode('single')
file_message(name='Ann Brown')
first = last_record()['seq']
file_message(name='Bob Gray', message_text='Second message, all fine here.')
second = last_record()['seq']
page = client.get('/manager?tab=sent').get_data(as_text=True)
sent = pane(page, 'sent')
check('one card, Message history; the old two cards are gone', 'id="historyCard"' in sent
      and '> Message log<' not in sent and '> Sent messages<' not in sent and 'Message history' in sent)
check('ICS-309 is still there', 'ICS-309' in sent)
check('filters All / Sent / Waiting / Deleted / Problems and a find box',
      all(('data-state="%s"' % s) in sent for s in ('', 'sent', 'waiting', 'deleted', 'problem')) and 'id="histFind"' in sent)
check('sortable columns', sent.count('class="out-sort"') == 4)
r = rows_by_title()
check('each message once, with where it is now (in the Winlink outbox)',
      r['Message %d' % first]['where'] == 'In the Winlink outbox' and r['Message %d' % first]['state'] == 'waiting', r.get('Message %d' % first))
check('the steps are inside the row, oldest first', [s['event'] for s in r['Message %d' % first]['trail']][:2] == ['filed', 'pat_posted'],
      [s['event'] for s in r['Message %d' % first]['trail']])
check('View and Download again on the row', ('/manager/view/public/public-message-%d.json' % first) in sent
      or 'view/public/' in sent and 'For Winlink Express' in sent)

pat.pickup('W6HIS')
run_pass()
r = rows_by_title()
check('collected: Sent to the station over Winlink, with who', r['Message %d' % first]['where'] == 'Sent to W6HIS over Winlink'
      and r['Message %d' % first]['state'] == 'sent' and r['Message %d' % first]['who'] == 'W6HIS', r['Message %d' % first])
check('a message is never listed twice', list(rows_by_title()).count('Message %d' % first) == 1)
page = client.get('/manager?tab=sent').get_data(as_text=True)
sent = pane(page, 'sent')
check('the row says it on the page', 'Sent to W6HIS over Winlink' in sent and 'data-state="sent"' in sent)

print('\n--- Download again is written down with who did it ---')
name = [n for n in records() if n.endswith('-%05d.json' % first)][0]
resp = client.get('/manager/download/public/%s' % name)
check('the file downloads', resp.status_code == 200)
lines = log_lines('copy_downloaded')
check('a log line with the message number and the login', lines and lines[-1].get('seq') == first and lines[-1].get('by') == 'admin', lines)
r = rows_by_title()
check('the row counts the copy and its steps say who', r['Message %d' % first]['copies'] == 1
      and any('downloaded again by admin' in s['text'] for s in r['Message %d' % first]['trail']))
check('the copy does not change where it is', r['Message %d' % first]['state'] == 'sent')
check('a copy is not an ICS-309 hand-off line', 'copy_downloaded' not in message_log.HANDOFF_EVENTS)

with open(os.path.join(SAVED, 'ICS213_hist.txt'), 'w') as f:
    f.write('To: FORMSERVER\nSubject: ICS-213 History test\n\nBody\n')
client.post('/download/ICS213_hist.txt')
r = rows_by_title()
agency_row = [x for x in r.values() if x['agency_file'] == 'ICS213_hist.txt']
check('a served-agency form downloaded by hand is one row, sent, with the login', len(agency_row) == 1
      and agency_row[0]['state'] == 'sent' and 'admin' in agency_row[0]['where'], agency_row)
rec = agency_row[0]['record_name']
resp = client.get('/manager/download/agency/%s' % rec)
check('Download again on it works and is logged with the login', resp.status_code == 200
      and log_lines('copy_downloaded')[-1].get('file') == 'ICS213_hist.txt' and log_lines('copy_downloaded')[-1].get('by') == 'admin')
r = rows_by_title()
check('and lands in the same row', [x for x in r.values() if x['agency_file'] == 'ICS213_hist.txt'][0]['copies'] == 1)

print('\n--- deleted and problems ---')
with app.app_context():
    message_log.append('deleted', seq=second, by='admin', reason='test')
r = rows_by_title()
check('a deleted message says who deleted it', r['Message %d' % second]['state'] == 'deleted'
      and r['Message %d' % second]['where'] == 'Deleted by admin')
with app.app_context():
    message_log.append('filed', seq=9901, from_name='X', to_name='Y')
    message_log.append('pat_failed', seq=9901, detail='simulated')
r = rows_by_title()
check('Pat refusing it is a problem', r['Message 9901']['state'] == 'problem')
with app.test_request_context():
    h = history_view.history()
check('the counts add up', sum(h['counts'].values()) == h['total'], h['counts'])

print('\n--- Waiting to Send count: by age, served agency included ---')
with app.test_request_context():
    b = outbox_view.badge()
check('the count includes served-agency forms', 'agency' in b and b['count'] == b['public'] + b['agency'], b)
with open(os.path.join(SAVED, 'ICS213_wait.txt'), 'w') as f:
    f.write('To: FORMSERVER\nSubject: ICS-213 Waiting\n\nBody\n')
old = (datetime.now() - timedelta(minutes=40)).timestamp()
os.utime(os.path.join(SAVED, 'ICS213_wait.txt'), (old, old))
with app.test_request_context():
    b2 = outbox_view.badge()
check('an agency form waiting 40 minutes counts and turns it red', b2['agency'] >= 1 and b2['level'] == 'red'
      and b2['minutes'] >= 39, b2)
tabs = client.get('/manager?tab=general').get_data(as_text=True)
check('green under 15 minutes, in the page script', 'bg-success' in tabs and 'Green under 15 minutes, yellow 15 to 30, red after 30' in tabs)
check('no banners on the Manager any more', 'id="guardBanner"' not in tabs and 'id="timeBanner"' not in tabs)
os.remove(os.path.join(SAVED, 'ICS213_wait.txt'))

print('\n--- problem lists ---')
waiting = pane(client.get('/manager?tab=waiting').get_data(as_text=True), 'waiting')
check('message problems are at the top of Waiting to Send', 'id="waitingProblems"' in waiting[:400]
      and 'unaccounted for' in waiting[:2000], waiting[:800])
check('and not on the other tabs', 'id="waitingProblems"' not in pane(client.get('/manager?tab=general').get_data(as_text=True), 'general'))
check('no false orphan box: ready messages carry their Winlink id',
      'not from a waiting form' not in waiting or 'ICS213' in waiting)

print('\n--- Users: Delete, Disable Account, the served-agency list ---')
client.post('/manager/users/add', data={'username': 'kj6del', 'name': 'Del Me', 'call': 'kj6del', 'role': 'operator',
                                        'password': 'longenough1', 'password2': 'longenough1'})
flashes()
users = pane(client.get('/manager?tab=users').get_data(as_text=True), 'users')
check('hover text Disable Account', 'title="Disable Account"' in users)
check('a Delete button for a person, not for the built-in accounts', 'title="Delete Account"' in users
      and 'Built-in account: can be disabled, not deleted' in users)
check('the served-agency list is on Users, folded', 'id="agencyListBox"' in users)
agency = pane(client.get('/manager?tab=agency').get_data(as_text=True), 'agency')
check('and no longer on Served Agency', 'id="agencyListBox"' not in agency)
client.post('/manager/users/kj6del/remove')
_f = flashes()
check('Delete removes the account', any('deleted' in m for m in _f) and 'kj6del' not in
      pane(client.get('/manager?tab=users').get_data(as_text=True), 'users').split('Recent changes to accounts')[0], _f)
check('and the change list says who deleted it', 'admin deleted kj6del' in users_after())

print('\n--- the logged-out public never sees any of it ---')
with client.session_transaction() as s:
    s.clear()
r = client.get('/manager?tab=sent')
check('Sent Messages needs the login', r.status_code == 302 and '/login' in r.headers.get('Location', ''))
r = client.get('/manager/download/public/%s' % name)
check('so does Download again', r.status_code in (302, 401, 403))

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
