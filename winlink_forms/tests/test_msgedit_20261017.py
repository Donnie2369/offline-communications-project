"""Edit a waiting public message in the real radiogram form (2026-10-17).

Runs the real app against a temporary data folder and the stand-in for Pat
from test_public_intake.py, so it touches no real data.

    python3 tests/test_msgedit_20261017.py          (from winlink_forms/)
    REAL_FORM=/path/to/"RRI Welfare Radiogram.html" python3 tests/...   (optional)

Exit status is 0 if everything passed.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# The stand-in for Pat and the app set-up, from the public form's own test.
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

# The radiogram form: the real one if given, else one with the same boxes and
# the same <form> line as the real one.
FORM_DIR = os.path.join(FORMS, 'Radiogram & RRI Forms')
os.makedirs(FORM_DIR, exist_ok=True)
if os.environ.get('REAL_FORM'):
    shutil.copy(os.environ['REAL_FORM'], os.path.join(FORM_DIR, 'RRI Welfare Radiogram.html'))
else:
    boxes = ''.join('<input name="%s" id="%s">' % (n, n) for n in (
        'To1 Address City State ZIP HPhone PhoneExtention Email Opnote1 Sig SeqNum Callsign place '
        'check Date Time1 SVC testCall Subjectline Mailthisto MsgToSend').split())
    with open(os.path.join(FORM_DIR, 'RRI Welfare Radiogram.html'), 'w') as f:
        f.write('<html><head></head><body><form action="http://{FormServer}:{FormPort}" '
                'enctype="multipart/form-data" method="post"id="myform"  onsubmit="return confirm(\'x\');">'
                + boxes + '<select name="Priority" id="Priority"><option>W</option><option>TEST W</option></select>'
                '<textarea name="MessageTXT" id="MessageTXT"></textarea>'
                '<input type="submit" name=" Submit " id="Submit" value="Submit"></form></body></html>')

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'operator'
    s['username'] = 'tester'


def newest_file():
    return records()[-1]


def saved(name):
    with open(os.path.join(RECORDS, name), encoding='utf-8') as f:
        return json.load(f)


def token(html):
    m = re.search(r'token = "([^"]+)"', html) or re.search(r', "([A-Za-z0-9_-]{20,})"\);', html)
    with client.session_transaction() as s:
        return s.get('edit_token', '')


def edit(name, **boxes):
    page = client.get('/manager/edit/public/' + name).get_data(as_text=True)
    data = {'_edit_token': token(page)}
    rec = saved(name)['record']
    a, r = rec['addressee'], rec['route']
    data.update({'To1': a['name'], 'Address': a['address'], 'City': a['city'], 'State': r['state'],
                 'ZIP': '' if r.get('zip_assumed') else r['zip'], 'HPhone': a['phone'], 'Email': a['email'],
                 'Opnote1': a['op_note'], 'MessageTXT': rec['message_text'], 'Sig': rec['signature'],
                 'SeqNum': '999', 'Priority': 'EMERGENCY'})
    data.update(boxes)
    return client.post('/manager/edit/public/' + name, data=data)


def flashes():
    with client.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


with app.app_context():
    manager_settings.save({'precedence': 'W'})

print('\n--- single mode: a message waiting in the Winlink outbox ---')
set_mode('single')
file_message()
name = newest_file()
seq = saved(name)['seq']
check('message is in the Winlink outbox', len(pat.waiting()) == 1, pat.waiting())
old_mid = pat.waiting()[0]
resp = client.get('/manager/edit/public/' + name)
page = resp.get_data(as_text=True)
check('Edit page opens the radiogram form', resp.status_code == 200 and 'name="To1"' in page, resp.status_code)
check('form now saves to our edit address',
      'action="/manager/edit/public/%s"' % name in page and '{FormServer}' not in page,
      re.findall(r'<form[^>]*>', page))
check('banner says it is in the Winlink outbox', 'In the Winlink outbox' in page)
check('filled with the message', 'ANN BROWN' in page.upper() and 'SAM BROWN' in page)
check('preamble boxes are locked', '"SeqNum"' in page and 'readOnly' in page)
check('the edit page sends nothing to Pat by itself', len(pat.outbox) == 1, len(pat.outbox))

resp = edit(name, To1='Ann Green', MessageTXT='I AM SAFE AT THE SHELTER X CALL ME')
check('save goes back to Waiting to Send', resp.status_code == 302 and 'tab=waiting' in resp.location, resp.status_code)
msg = flashes()
check('operator is told what changed', any('changed: Addressee, Message' in m for m in msg), msg)
check('old copy moved to Pat\'s Archive, not deleted', old_mid in [m for m, _ in pat.messages('archive')])
check('one corrected copy waiting in the outbox', len(pat.waiting()) == 1 and pat.waiting()[0] != old_mid,
      pat.waiting())
body = re.search(r'name="body"\r\n\r\n(.*?)\r\n--', pat.outbox[-1], re.S).group(1)
check('same message number and precedence', re.match(r'^%d W KJ6TTN ' % seq, body) is not None, body.splitlines()[0])
check('corrected addressee and text in the radiogram',
      'ANN GREEN' in body and 'SAFE AT THE SHELTER' in ' '.join(body.split()), body)
check('check is worked out again', int(body.split()[3]) == len(body.split('BT')[1].split()), body.splitlines()[0])
check('typed-in number and precedence ignored', 'EMERGENCY' not in body and '999' not in body.splitlines()[0])
s = saved(name)
check('original as filed is kept', s['original']['record']['addressee']['name'] == 'Ann Brown')
check('edit recorded with who and each box old and new',
      s['edits'][0]['by'] == 'tester' and {'box': 'Addressee', 'old': 'Ann Brown', 'new': 'Ann Green'}
      in s['edits'][0]['changes'], s.get('edits'))
check('saved message now holds the corrected version', s['record']['addressee']['name'] == 'Ann Green')
ed = log_lines('edited')
check('message log has an edited line', len(ed) == 1 and ed[0]['seq'] == seq, ed)
with app.app_context():
    check('log says it plainly', 'Ann Brown" to "Ann Green' in message_log.describe(ed[0]), message_log.describe(ed[0]))
    import outbox_view
    w = outbox_view.waiting()
    pub = [m for m in w['in_pat'] if m['kind'] == outbox_view.KIND_PUBLIC]
    check('Waiting to Send still knows it as this message', len(pub) == 1 and pub[0]['seq'] == seq, w['in_pat'])
    check('Waiting to Send shows the new addressee', 'Ann Green' in pub[0]['text'], pub[0]['text'])
    import ics309
    rows = [ics309.row_for(e, 'KJ6TTN') for e in message_log.read() if e.get('event') == 'edited']
    check('ICS-309 lists the change', rows and 'Ann Green' in rows[0]['message'], rows)

resp = edit(name, To1='ANN GREEN', Address='12  ELM ST', MessageTXT='I AM SAFE AT THE\nSHELTER X CALL ME')
check('saving with nothing changed changes nothing (the form capitalises and wraps on Submit)',
      any('nothing was changed' in m for m in flashes()) and len(pat.waiting()) == 1 and len(saved(name)['edits']) == 1)

resp = edit(name, City='', MessageTXT='')
check('a bad edit is refused with reasons, on the form', resp.status_code == 400
      and 'Not saved yet' in resp.get_data(as_text=True), resp.status_code)
check('a refused edit leaves the waiting copy alone', len(pat.waiting()) == 1 and len(saved(name)['edits']) == 1)

bad = client.post('/manager/edit/public/' + name, data={'To1': 'X', '_edit_token': 'wrong'})
check('a save without the page\'s token is refused', bad.status_code == 302 and len(saved(name)['edits']) == 1)

print('\n--- single mode: Pat will not let go of the old copy ---')
pat.no_archive = True
before = list(pat.waiting())
edit(name, Sig='Sam B Brown')
msg = flashes()
check('nothing changed, and the operator is told', before == pat.waiting() and len(saved(name)['edits']) == 1
      and any('NOT changed' in m for m in msg), msg)
pat.no_archive = False

print('\n--- single mode: collected, then too late ---')
pat.pickup('W6XYZ')
run_pass()
page = client.get('/manager/edit/public/' + name).get_data(as_text=True)
check('a collected message opens read only, with the reason', 'cannot be edited' in page and 'collected' in page)
edit(name, Sig='Too Late')
check('and cannot be saved', saved(name)['record']['signature'] != 'Too Late' and len(pat.waiting()) == 0)

print('\n--- single mode: Pat refused it when filed ---')
pat.fail = True
file_message(name='Bob Fail', message_text='Evacuated and fine.')
pat.fail = False
name2 = newest_file()
check('saved as not sent', saved(name2)['delivery']['status'] == 'failed', saved(name2)['delivery'])
edit(name2, MessageTXT='Evacuated and fine X at the shelter')
check('Save corrects it and sends it', saved(name2)['delivery']['status'] == 'sent' and len(pat.waiting()) == 1,
      saved(name2)['delivery'])

print('\n--- batch mode: queued, then held ---')
set_mode('batch')
file_message(name='Carol Queue')
name3 = newest_file()
st = store()
check('message is waiting in the queue', len(st.list(PENDING)) == 1, len(st.list(PENDING)))
page = client.get('/manager/edit/public/' + name3).get_data(as_text=True)
check('Edit page says it is in the queue', 'batch queue' in page)
edit(name3, To1='Carol Queued')
check('changed in place in the queue', st.list(PENDING)[0]['addressee']['name'] == 'Carol Queued'
      and st.list(PENDING)[0]['seq'] == saved(name3)['seq'])

file_message(name='Dan Held')
name4 = newest_file()
# As the public form's own test does: a message whose address could not be
# routed sits in the review queue.
for r in st.list(PENDING):
    if r['addressee']['name'] == 'Dan Held':
        r['route'] = dict(r['route'], routable=False, reason='No route for this address.')
        st.move(r, REVIEW)
check('message is held', len(st.list(REVIEW)) == 1, len(st.list(REVIEW)))
page = client.get('/manager/edit/public/' + name4).get_data(as_text=True)
check('Edit page says it is held', 'Held for an address check' in page)
resp = edit(name4, State='WA', ZIP='98101')
check('fixing the address through Edit releases it to the queue',
      len(st.list(REVIEW)) == 0 and any(r['addressee']['name'] == 'Dan Held' for r in st.list(PENDING)),
      flashes())
check('and the log says so', any(e.get('seq') == saved(name4)['seq'] for e in log_lines('queued')))

print('\n--- batch mode: packed into a batch file ---')
with app.app_context():
    manager_settings.save({'batch_size': 5})
for i in range(5):
    file_message(name='Filler %d' % i)
with app.app_context():
    import rri_batch
    rri_batch.tick()
batched = [r for r in st.list(BATCHED) if r.get('batch_id')]
if batched:
    nm = [n for n in records() if saved(n)['seq'] == batched[0]['seq']][0]
    page = client.get('/manager/edit/public/' + nm).get_data(as_text=True)
    check('a message in a batch file opens for editing now (2026-10-17, item 12)',
          'batch file' in page and ('Save writes the file again' in page or 'Save takes the file back from Pat' in page),
          re.findall(r'<strong>(Editing[^<]*)</strong>', page) or re.findall(r'<strong>([^<]*cannot be edited[^<]*)</strong>', page))
else:
    print('  (skipped: no batch built in this set-up)')

print('\n--- the Manager page ---')
with client.session_transaction() as s:
    s['role'] = 'admin'
html = client.get('/manager?tab=waiting').get_data(as_text=True)
check('Waiting to Send offers Edit', '/manager/edit/public/' in html)
view = client.get('/manager/view/public/' + name).get_data(as_text=True)
check('View says it was changed and keeps an Edit link', 'changed 1 time' in view and '/manager/edit/public/' in view)

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
