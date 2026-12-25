"""Single welfare radiograms match Winlink's own RRI Welfare Radiogram form exactly (17 Nov 2026).

The project team (17 Nov): the server must do exactly what the form does.
The form's own page (from the installed Winlink forms library) is run in node by
tests/form_welfare_harness.js: every answer is typed into its box one key at a time with the form's
own handlers, then the form's puttogether() builds the message. The server builds the same message
from the same answers (rri_welfare_form.boxes). Every line must match.

Allowed differences (on purpose, in rri_welfare_form's notes): the form leaves a space at the end of
some lines (the city line, the phone line); the server trims line ends.  The phone is typed as an
operator keys it (NNN NNN NNNN), and an email, street or op note longer than the form's box is kept
whole (the test types those boxes without the limit): a cut-off address could not be delivered.  The state is typed as the
server writes it (Quebec as PQ, the NTS way), as an operator copying the message would.

The form's page is not kept in this project (it is Winlink's). The test looks for it in
WINLINK_FORMS_DIR, then ~/winlink-forms-ref/<version>, then the station's own forms library, and
says plainly when it can't find it.

    cd winlink_forms && python3 tests/test_welfare_matches_form_20261117.py
"""
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import rri_radiogram as rg  # noqa: E402
import rri_welfare_form as wf  # noqa: E402

FAILS = []


def check(cond, label):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        FAILS.append(label)


def find_form():
    tries = []
    if os.environ.get('WINLINK_FORMS_DIR'):
        tries.append(os.environ['WINLINK_FORMS_DIR'])
    tries += sorted(glob.glob(os.path.expanduser('~/winlink-forms-ref/*')), reverse=True)
    tries += [os.path.join(os.path.dirname(HERE), '..', 'data', 'forms', 'Standard_Templates')]
    for root in tries:
        rel = wf.find(root, wf.FORM_NAME)
        if rel:
            return os.path.join(root, rel)
    return ''


# Each case: what was typed. The server's record is made from the same answers.
CASES = [
    dict(name='Chas Maslin', address='242 Henry Dr.', city='Newbury Park', state='CA', zip='91320',
         phone='805-555-1242', email='sender@example.org', op_note='call 8 am to 8 pm only. from EOC test',
         text='I am safe and well.', sig='Mr. Joon baloon'),
    dict(name="Mary-Jo O'Neil", address='1200 W. 5th St, Apt #4', city='St. George', state='UT', zip='84770',
         phone='1 (435) 555-0199', ext='12', email='mary_jo.oneil@example-mail.com', op_note='',
         text="We're OK - staying at the shelter; call me?", sig='Bob O\'Neil Jr.'),
    dict(name='Ana Lopez', address='', city='Oxnard', state='ca', zip='', phone='805 555 0100', email='',
         op_note='text ok', text='Arrived safe. 3.5 hours drive. Temp -5 at night', sig='ana'),
    dict(name='Pierre Roy', address='12 rue Saint-Paul', city='Montreal', state='QC', zip='H2Y 1H2',
         phone='', email='p.roy@exemple.ca', op_note='', text='ARL ONE', sig='Luc Roy'),
    dict(name='Sam Lee', address='9 Oak Ln', city='Simi Valley', state='CA', zip='93065', phone='555-0100',
         email='sam@lee.org', op_note='', text='All well\nhome soon\nlove', sig='Kim'),
    dict(name='Dr. Jane Smith (Ret.)', address='PO Box 77', city='Thousand Oaks', state='CA', zip='91360-1234',
         phone='8055550123', email='jane+news@smith.net', op_note='after 6 pm',
         text='Safe @ Red Cross shelter: 100% OK & fed / warm', sig='Tom & Liz Smith'),
    dict(name='Lee Wong', address='77 Elm St.', city='Camarillo', state='CA', zip='93010', phone='805.555.7777',
         email='lee@wong.com', op_note='', text='Home by 5:30 p.m. Thursday.', sig='Lee W.'),
    # message 24 from the park test: the email typed without an @
    dict(name='Chas Maslin', address='242 Henry Dr', city='Newbury Park', state='CA', zip='91320',
         phone='805 555 1242', email='sender.example.org', op_note='', text='I am safe and well', sig='Joon'),
    # answers longer than the form's boxes take (the browser stops typing at the box's limit)
    dict(name='Maximiliano Bartholomew Fitzgerald-Worthington III', address='12345 Extraordinarily Long '
         'Boulevard Name Northwest, Building 7, Suite 1200, Attention Front Desk', city='Rancho Santa Margarita',
         state='CA', zip='92688', phone='949-555-0000', ext='123456', email='a.very.long.email.address.for.'
         'testing.purposes@an-extremely-long-domain-name.example.com', op_note='Leave a message if no answer. '
         'Works nights at the hospital, best between 9 and 11 in the morning.',
         text='We are all safe at the high school shelter. Grandma is with us. The house is OK but no power. '
         'Phones are down. We will call when we can. Love to everyone back home.',
         sig='Elizabeth Alexandra Montgomery-Richardson and family'),
    # a short phone, letters in the phone, a lower-case state, an accent, a new line in the text
    dict(name='José Núñez', address='5 Main', city='Ventura', state='ca', zip='93001', phone='555-0101 x9',
         email='', op_note='', text='Line one\nline two. ok', sig='Rosé'),
    # review, 17 Nov: valid numbers written with a 1 and dashes; an email longer than the box after DOT
    dict(name='Maria Gonzalez', address='1 A St', city='Moorpark', state='CA', zip='93021', phone='1-555-123-4567',
         email='maria.gonzalez-rodriguez@community.example.org', op_note='', text='Safe', sig='Ana'),
    dict(name='Bo Li', address='2 B St', city='Ojai', state='CA', zip='93023', phone='+1 (805) 555-1212', email='none',
         op_note='', text='!!! all ok', sig='Li'),
    dict(name='Kai', address='', city='Fillmore', state='CA', zip='93015', phone='(805) 555-1234',
         email='KAI_99@MAIL.COM', op_note='SMS ok', text='ARL FIFTY ONE', sig='K'),
]


def record(c, n):
    return {
        'seq': 100 + n, 'precedence': 'W', 'filed_utc': '2026-11-03T03:12:00Z',
        'origin': {'callsign': 'KJ6TTN', 'place': 'Camarillo CA'},
        'addressee': {'name': c['name'], 'address': c['address'], 'city': c['city'], 'phone': c['phone'],
                      'phone_ext': c.get('ext', ''), 'email': c['email'], 'op_note': c['op_note']},
        'route': {'state': c['state'], 'zip': c['zip']},
        'message_text': c['text'], 'signature': c['sig'],
    }


def typed(c, n, b):
    """What the operator types into the form: the same answers, with the server's preamble values."""
    return {'SeqNum': str(100 + n), 'Priority': 'W', 'Callsign': 'KJ6TTN', 'place': 'Camarillo CA',
            'Time1': b['Time1'], 'Date': b['Date'], 'To1': c['name'], 'Address': c['address'], 'City': c['city'],
            'State': b['State'], 'ZIP': b['ZIP'], 'HPhone': rg.format_phone(c['phone']), 'PhoneExtention': c.get('ext', ''),
            'Email': c['email'], 'Opnote1': c['op_note'], 'MessageTXT': c['text'], 'Sig': c['sig'],
            'Mailthisto': 'FORMSERVER', '_nomax': list(wf.NEVER_CUT)}


def lines(text):
    return [ln.rstrip() for ln in text.replace('\r\n', '\n').split('\n')]


def main():
    print('--- single welfare radiograms match the RRI Welfare Radiogram form (typed key by key) ---')
    form = find_form()
    if not form:
        print('  FAIL the RRI Welfare Radiogram form was not found: put the Winlink forms library in '
              '~/winlink-forms-ref/<version>/ (or set WINLINK_FORMS_DIR), then run this again')
        sys.exit(1)
    if not shutil.which('node'):
        print('  FAIL node is not installed here (needed to run the form\'s own code)')
        sys.exit(1)
    print('  form: %s' % form)
    servers = [wf.boxes(record(c, n), 'FORMSERVER', 'KJ6TTN', 'RRI Welfare Radiogram v. 2.7')
               for n, c in enumerate(CASES)]
    payload = json.dumps([typed(c, n, servers[n]) for n, c in enumerate(CASES)])
    res = subprocess.run(['node', os.path.join(HERE, 'form_welfare_harness.js'), form], input=payload,
                         capture_output=True, text=True, timeout=120)
    check(res.returncode == 0, 'the form ran (%s)' % (res.stderr.strip()[:200] or 'no errors'))
    if res.returncode != 0:
        sys.exit(1)
    forms = json.loads(res.stdout)
    for n, (c, s, f) in enumerate(zip(CASES, servers, forms)):
        label = 'case %d (%s)' % (n + 1, c['name'])
        if 'error' in f:
            check(False, '%s: the form refused: %s' % (label, f['error']))
            continue
        a, b = lines(s['MsgToSend']), lines(f['MsgToSend'])
        same = a == b
        check(same, '%s: the radiogram matches the form line for line' % label)
        if not same:
            for i in range(max(len(a), len(b))):
                x = a[i] if i < len(a) else '(none)'
                y = b[i] if i < len(b) else '(none)'
                if x != y:
                    print('         line %d  server: %r' % (i + 1, x))
                    print('                  form:   %r' % y)
        boxes_differ = [k for k in ('To1', 'Address', 'City', 'State', 'ZIP', 'HPhone', 'PhoneExtention', 'Email',
                                    'Opnote1', 'Sig', 'place')
                        if (s.get(k) or '').strip() != (f['boxes'].get(k) or '').strip()]
        check(not boxes_differ, '%s: every box of the loadable file holds what the form holds%s' % (
            label, (': ' + ', '.join('%s server %r form %r' % (k, s.get(k), f['boxes'].get(k)) for k in boxes_differ))
            if boxes_differ else ''))
        mt_s = ' '.join((s.get('MessageTXT') or '').split())
        mt_f = ' '.join((f['boxes'].get('MessageTXT') or '').split())
        check(mt_s == mt_f and (s.get('MessageTXT') or '').strip().split('\n') ==
              (f['boxes'].get('MessageTXT') or '').strip().split('\n'),
              '%s: the message box is set out the same (five groups a line)' % label)
        check(s['Subjectline'].strip() == f['Subjectline'].strip(),
              '%s: the subject matches (%s)' % (label, f['Subjectline'].strip()))
    print()
    if FAILS:
        print('%d FAILURE(S):' % len(FAILS))
        for x in FAILS:
            print('  - ' + x)
        sys.exit(1)
    print('ALL PASS')


if __name__ == '__main__':
    main()
