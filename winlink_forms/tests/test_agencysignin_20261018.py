"""Served-agency sign-in, no password (2026-10-18).

Runs the real app against a temporary data folder and the stand-in for Pat
from test_public_intake.py.

    python3 tests/test_agencysignin_20261018.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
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

GEN = os.path.join(FORMS, 'General Forms')
os.makedirs(GEN, exist_ok=True)
open(os.path.join(GEN, 'ICS213_Initial.html'), 'w').write(
    '<html><body><form id="myform" action="http://{FormServer}:{FormPort}"><input name="Subjectline"></form></body></html>')
open(os.path.join(GEN, 'ICS213.txt'), 'w').write('Form: ICS213_Initial.html\nSubject: <var Subjectline>\n')
SAVED = app.config['SUBMISSIONS_FOLDER']


def save(subject):
    return client.post('/save_text', json={'content': json.dumps({'Templateversion': 'ICS 213 v1', 'Subjectline': subject}),
                                           'filename': 'x.txt', 'form_name': '/form/General%20Forms/ICS213_Initial.html'})


def flashes():
    with client.session_transaction() as s:
        s.pop('_flashes', None)


print('\n--- not signed in ---')
r = client.get('/')
check('the forms list asks for the sign-in', r.status_code == 302 and '/agency/signin' in r.headers['Location'], r.headers.get('Location'))
r = client.get('/form/General%20Forms/ICS213_Initial.html')
check('so does a form', r.status_code == 302 and '/agency/signin' in r.headers['Location'])
r = save('Water')
check('a save without a sign-in is refused plainly, nothing saved', r.status_code == 401
      and 'NOT SAVED' in r.get_json()['error'] and 'sign' in r.get_json()['error']
      and not [n for n in os.listdir(SAVED) if n.endswith('.txt')])
check('the public welfare form needs no sign-in', client.get('/send').status_code == 200)

print('\n--- the sign-in page ---')
page = client.get('/agency/signin?next=/form/General%20Forms/ICS213_Initial.html').get_data(as_text=True)
check('asks first name, last name, agency (a list, with Other) and ID, no password',
      'name="first"' in page and 'name="last"' in page and '<select' in page and 'American Red Cross' in page
      and '>Other<' in page and 'name="id"' in page and 'type="password"' not in page)
r = client.post('/agency/signin', data={'first': 'Pat', 'last': 'Lee', 'agency': 'American Red Cross', 'id': ''})
check('every box is needed', r.status_code == 400 and 'ID number' in r.get_data(as_text=True))
r = client.post('/agency/signin', data={'first': 'Pat', 'last': 'Lee', 'agency': 'Made Up Agency', 'id': '77'})
check('an agency not in the list is refused (Other is the way)', r.status_code == 400)
r = client.post('/agency/signin', data={'first': 'Pat', 'last': 'Lee', 'agency': 'American Red Cross', 'id': 'ARC-1234',
                                        'next': '/form/General%20Forms/ICS213_Initial.html'})
check('signed in, back to the form asked for', r.status_code == 302 and r.headers['Location'].endswith('ICS213_Initial.html'),
      r.headers.get('Location'))
check('the form opens', client.get('/form/General%20Forms/ICS213_Initial.html').status_code == 200)
page = client.get('/').get_data(as_text=True)
check('the forms list says who is signed in, with Sign out', 'Signed in as <strong>Pat Lee</strong>' in page
      and 'American Red Cross' in page and 'ARC-1234' in page and '/agency/signout' in page)
r = client.get('/manager')
check('the Manager is still shut to an agency sign-in', r.status_code == 302 and '/login' in r.headers['Location'])

print('\n--- filing a form ---')
d = save('Water needed').get_json()
check('saved', d['success'], d)
with app.app_context():
    log = [json.load(open(os.path.join(RECORDS, n))) for n in os.listdir(RECORDS) if n.startswith('submission_log_')]
check('who filed it is kept with the file', log and log[-1]['sender'] == {'first': 'Pat', 'last': 'Lee',
                                                                        'agency': 'American Red Cross', 'id': 'ARC-1234'}, log)
ag = log_lines('agency_saved')
check('the message log has it, with who filed it', ag and 'Pat Lee (American Red Cross, ID ARC-1234)' in ag[-1]['sender']
      and ag[-1]['file'] == d['filename'], ag)
with app.app_context():
    import ics309
    import message_log
    row = ics309.row_for(ag[-1], 'KJ6TTN')
    check('the ICS-309 lists it, from the agency', row['from_id'] == 'American Red Cross' and 'Pat Lee' in row['message'], row)
    check('and the Manager log says it plainly', 'filed by Pat Lee' in message_log.describe(ag[-1]))

print('\n--- under /forms, the way a station runs it (27 Dec 2026) ---')
under = {'base_url': 'http://localhost/forms'}
import agency_login
for asked, want in (('/', '/forms/'), ('/form/a.html', '/forms/form/a.html'), ('/forms/form/a.html', '/forms/form/a.html'),
                    ('//elsewhere.example/', '/forms/'), ('', '/forms/')):
    with app.test_request_context('/agency/signin', **under):
        check('after the sign-in, %r goes to %s' % (asked, want), agency_login._safe_next(asked) == want,
              agency_login._safe_next(asked))

print('\n--- Other agency, expiry, sign-out ---')
client.get('/agency/signout')
r = client.post('/agency/signin', data={'first': 'Sam', 'last': 'Ng', 'agency': 'Other', 'other': 'Moorpark Fire Auxiliary', 'id': 'M9'})
check('Other with its own name', r.status_code == 302)
with client.session_transaction() as s:
    who = s['agency_user']
    check('kept as typed', who['agency'] == 'Moorpark Fire Auxiliary')
    s['agency_user'] = dict(who, at=(datetime.now(timezone.utc) - timedelta(hours=13)).isoformat())
r = client.get('/')
check('a sign-in older than 12 hours has run out', r.status_code == 302 and '/agency/signin' in r.headers['Location'])
r = client.post('/agency/signin', data={'first': 'Sam', 'last': 'Ng', 'agency': 'Other', 'other': 'Moorpark Fire Auxiliary', 'id': 'M9'})
client.get('/agency/signout')
check('Sign out closes it', client.get('/').status_code == 302)
signins = open(os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'agency', 'signins.jsonl')).read()
check('every sign-in and sign-out is written down', signins.count('"signin"') == 3 and signins.count('"signout"') == 2)

print('\n--- operators, and the Manager card ---')
with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'operator'
    s['username'] = 'tester'
check('an operator signed in to the Manager opens the forms as before', client.get('/').status_code == 200)
d = save('From the operator').get_json()
check('and files them as the operator', d['success'] and 'operator tester' in log_lines('agency_saved')[-1]['sender'])
page = client.get('/manager?tab=agency').get_data(as_text=True)
check('the Served Agency tab shows the sign-in card with the latest sign-ins', 'Served agency sign-in' in page
      and 'Pat Lee' in page and 'Moorpark Fire Auxiliary' in page)
r = client.post('/manager/agency/list', data={'agencies': 'X'})
check('an operator cannot change the agency list', '<option>X</option>' not in client.get('/agency/signin').get_data(as_text=True)
      and 'American Red Cross' in client.get('/agency/signin').get_data(as_text=True))
with client.session_transaction() as s:
    s['role'] = 'admin'
client.post('/manager/agency/list', data={'agencies': 'Simi Valley Unified\nAmerican Red Cross\nOther\n'})
page = client.get('/agency/signin').get_data(as_text=True)
check('an admin sets the list', 'Simi Valley Unified' in page and 'Ventura County Fire' not in page and page.count('>Other<') == 1)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
