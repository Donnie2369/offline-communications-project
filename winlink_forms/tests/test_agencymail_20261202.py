"""Mail for served agencies, read from Pat's inbox (R&D, 2 Dec 2026).

Runs the real app against a temporary data folder and the stand-in for Pat
from test_public_intake.py.

    python3 tests/test_agencymail_20261202.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # posts bare forms, like the other agency tests
import json
import os
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import agency_mail  # noqa: E402

GEN = os.path.join(FORMS, 'General Forms')
os.makedirs(GEN, exist_ok=True)
open(os.path.join(GEN, 'ICS213_Initial.html'), 'w').write(
    '<html><body><form id="myform" action="http://{FormServer}:{FormPort}"><input name="Subjectline"></form></body></html>')
open(os.path.join(GEN, 'ICS213.txt'), 'w').write('Form: ICS213_Initial.html\nSubject: <var Subjectline>\n')
INBOX = os.path.join(pat.data_dir, 'mailbox', pat.MYCALL, 'in')
os.makedirs(INBOX, exist_ok=True)


def save(subject):
    return client.post('/save_text', json={'content': json.dumps({'Templateversion': 'ICS 213 v1', 'Subjectline': subject}),
                                           'filename': 'x.txt', 'form_name': '/form/General%20Forms/ICS213_Initial.html'})


def signin(first, last, agency, id_='1'):
    with client.session_transaction() as s:
        s.clear()
    return client.post('/agency/signin', data={'first': first, 'last': last, 'agency': agency, 'id': id_})


def operator(role='operator'):
    with client.session_transaction() as s:
        s.clear()
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def deliver(mid, subject, body, sender='W6ABC', files=()):
    """A message the way Pat keeps one in its inbox."""
    body_b = body.replace('\n', '\r\n').encode('utf-8')
    head = ['Mid: ' + mid, 'Date: 2026/12/02 18:04', 'Type: Private', 'From: ' + sender,
            'To: ' + pat.MYCALL, 'Subject: ' + subject, 'Mbo: ' + sender, 'Body: %d' % len(body_b)]
    for name, data in files:
        head.append('File: %d %s' % (len(data), name))
    raw = ('\r\n'.join(head) + '\r\n\r\n').encode('latin-1') + body_b
    for name, data in files:
        raw += b'\r\n' + data
    open(os.path.join(INBOX, mid + '.b2f'), 'wb').write(raw)


def page(path):
    return client.get(path).get_data(as_text=True)


print('\n--- forms sent from here ---')
signin('Pat', 'Lee', 'American Red Cross', 'R1')
d = save('Cots needed at Simi shelter').get_json()
check('Pat Lee (Red Cross) files a form', d and d.get('success'), d)
signin('Ana', 'Ruiz', 'County Office of Emergency Services', 'C7')
d = save('Generator fuel').get_json()
check('Ana Ruiz (County OES) files one', d and d.get('success'), d)
signin('Bo', 'Kim', 'Public Health', 'P2')       # signs in, files nothing
with app.app_context():
    forms = agency_mail.sent_forms()
check('both forms are known, with their message numbers and subjects',
      len(forms) == 2 and all(f['seq'] is not None for f in forms) and sorted(x for f in forms for x in f['subjects']) == ['Cots needed at Simi shelter', 'Generator fuel'], forms)
seq_ana = [f['seq'] for f in forms if f['last'] == 'Ruiz'][0]

print('\n--- mail arrives in Pat\'s inbox ---')
deliver('AAAA00000001', 'RE: Cots needed at Simi shelter', 'Forty cots on the way.\n73')
deliver('AAAA00000002', 'Fuel', 'Re your msg #%s: tanker at 1600.' % seq_ana)
deliver('AAAA00000003', 'Meeting', 'To: Bo Kim\nPlease call the lab.')
deliver('AAAA00000004', 'Volunteers', 'For the Red Cross desk: six volunteers arrive tomorrow.')
deliver('AAAA00000005', 'Hello', 'Just checking in from the next county.',
        files=[('notes.txt', b'line one\r\nline two')])
with app.app_context():
    got = {m['mid']: m for m in agency_mail.messages()}
check('all five are read', len(got) == 5, list(got))
m = got['AAAA00000001']
check('a reply to a sent form goes to the person who sent it', m['agency'] == 'American Red Cross'
      and m['person'] == 'Pat Lee' and 'reply to form' in m['how'], m)
m = got['AAAA00000002']
check('a message number finds its form', m['agency'] == 'County Office of Emergency Services'
      and m['person'] == 'Ana Ruiz' and 'message number' in m['how'], m)
m = got['AAAA00000003']
check('the name of someone who signed in finds them', m['agency'] == 'Public Health' and m['person'] == 'Bo Kim', m)
m = got['AAAA00000004']
check('"Red Cross" finds American Red Cross', m['agency'] == 'American Red Cross' and m['person'] == '', m)
m = got['AAAA00000005']
check('anything else is not matched', m['agency'] == '' and m['files'][0]['name'] == 'notes.txt', m)

print('\n--- agency staff, before an admin turns it on ---')
signin('Sue', 'Park', 'American Red Cross', 'R2')
check('no Mail button yet', 'Mail' not in page('/') or 'agency_mail' not in page('/'))
check('the mail page says it is not turned on', 'not turned on' in page('/agency/mail'))
check('a message can\'t be opened', client.get('/agency/mail/AAAA00000001').status_code == 404)

print('\n--- the Manager card ---')
operator()
p = page('/manager?tab=agency')
i = p.find('agencyMailCard')
check('the card lists the mail and says what is not matched', i > 0 and '4 for agencies, 1 not matched' in p, p[i:i + 3000] if i > 0 else 'no card')
check('an operator can\'t switch agency reading on', 'Let agency staff read their mail' not in p)
client.post('/manager/agency-mail/switch', data={'on': '1'})
with app.app_context():
    check('nor by posting', not agency_mail.agency_reading_on())
r = client.post('/manager/agency-mail/AAAA00000005/assign', data={'agency': 'Public Health', 'person': 'Bo Kim'})
with app.app_context():
    m = {x['mid']: x for x in agency_mail.messages()}['AAAA00000005']
check('an operator gives the unmatched one to an agency', r.status_code == 302 and m['agency'] == 'Public Health'
      and m['by_hand'] and 'tester' in m['how'], m)
r = client.post('/manager/agency-mail/AAAA00000004/assign', data={'agency': 'Made Up'})
with app.app_context():
    m = {x['mid']: x for x in agency_mail.messages()}['AAAA00000004']
check('only an agency on the list', m['agency'] == 'American Red Cross' and not m['by_hand'])
check('the operator can read any message', 'Forty cots' in page('/agency/mail/AAAA00000001'))
operator('admin')
client.post('/manager/agency-mail/switch', data={'on': '1'})
with app.app_context():
    check('an admin turns agency reading on', agency_mail.agency_reading_on())
import message_log  # noqa: E402
with app.app_context():
    check('the operator\'s choice is in the message log', any(e.get('event') == 'agency_mail_assigned' and e.get('mid') == 'AAAA00000005'
                                                              for e in message_log.read()))

print('\n--- agency staff read their mail ---')
signin('Sue', 'Park', 'American Red Cross', 'R2')
home = page('/')
check('the forms list has Mail with 2 new', 'Mail' in home and '2 new' in home, home[:2000])
box = page('/agency/mail')
check('Red Cross sees its two messages and no one else\'s', 'Cots needed' in box and 'Volunteers' in box
      and 'Fuel' not in box and 'Meeting' not in box and 'Hello' not in box)
check('a message for a named colleague says who it is for', 'for Pat Lee' in box)
check('Red Cross opens its message', 'Forty cots' in page('/agency/mail/AAAA00000001'))
check('one read, 1 new left', '1 new' in page('/'))
check('another agency\'s message is "not found"', client.get('/agency/mail/AAAA00000002').status_code == 404)
check('and so is its attachment', client.get('/agency/mail/AAAA00000005/file/0').status_code == 404)
signin('Pat', 'Lee', 'American Red Cross', 'R1')
box = page('/agency/mail')
check('the next shift sees the same list, already read by the agency', 'Cots needed' in box and '1 new' in page('/'))
check('and their own message is marked You', 'You</span>' in box)
signin('Bo', 'Kim', 'Public Health', 'P2')
r = client.get('/agency/mail/AAAA00000005/file/0')
check('Public Health downloads the attachment, as a download', r.status_code == 200 and r.data == b'line one\r\nline two'
      and 'attachment' in r.headers.get('Content-Disposition', ''))
check('bad message ids are refused', client.get('/agency/mail/..%2Fx').status_code == 404)

print('\n--- not agency mail, and back to automatic ---')
operator()
client.post('/manager/agency-mail/AAAA00000004/assign', data={'agency': '-'})
signin('Sue', 'Park', 'American Red Cross', 'R2')
check('"not agency mail" hides it from the agency', 'Volunteers' not in page('/agency/mail'))
operator()
client.post('/manager/agency-mail/AAAA00000004/assign', data={'agency': ''})
signin('Sue', 'Park', 'American Red Cross', 'R2')
check('automatic again brings it back', 'Volunteers' in page('/agency/mail'))

print('\n--- the station\'s own record ---')
with app.app_context():
    state = agency_mail.load_state()
check('who read what is kept', any(r['who'].startswith('Sue Park') for r in state['messages']['AAAA00000001']['read']))
check('Pat\'s inbox is not changed', sorted(os.listdir(INBOX)) == ['AAAA0000000%d.b2f' % i for i in range(1, 6)])

print('\n--- matching on its own ---')
forms = [{'seq': 12, 'subject': 'Water', 'subjects': ['Water'], 'first': 'A', 'last': 'B', 'agency': 'X'},
         {'seq': 13, 'subject': 'Water', 'subjects': ['ICS213: Water', 'Water'], 'first': 'C', 'last': 'D', 'agency': 'Y'}]
r = agency_mail.match({'subject': 'FW: RE: Water', 'body': ''}, forms, [], ['X', 'Y'])
check('two forms with the same subject: no guess', r['agency'] == '', r)
r = agency_mail.match({'subject': 'x', 'body': 'Message No. 0013 answered'}, forms, [], [])
check('"Message No. 0013" finds 13', r['agency'] == 'Y', r)
people = [{'first': 'Jo', 'last': 'Smith', 'agency': 'X'}, {'first': 'Al', 'last': 'Jones', 'agency': 'Y'}]
r = agency_mail.match({'subject': 'x', 'body': 'SMITH, JO and AL JONES'}, [], people, [])
check('two people from two agencies: no guess', r['agency'] == '', r)
r = agency_mail.match({'subject': 'x', 'body': 'County Office of Emergency Services and the Red Cross'}, [], [],
                      ['American Red Cross', 'County Office of Emergency Services'])
check('two agencies named: no guess', r['agency'] == '' and 'more than one' in r['how'], r)
r = agency_mail.match({'subject': 'x', 'body': 'to the EOC'}, [], [], ['City Emergency Operations Center (EOC)'])
check('the short name in brackets counts', r['agency'] == 'City Emergency Operations Center (EOC)', r)
r = agency_mail.match({'subject': 'x', 'body': 'Nobody in particular'}, [], [], ['CERT'])
check('a short name only matches as a whole word', r['agency'] == '', r)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if _.lstrip().startswith('check(')))
