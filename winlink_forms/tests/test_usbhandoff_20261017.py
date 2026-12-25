"""USB hand-off, the forms program's side (2026-10-17, to-do item 13).

Runs the real app against a temporary data folder and the stand-in for Pat
from test_public_intake.py.  The helper that writes to the stick is played by
this test (it writes what the helper writes), unless the helper's code is next
to this folder (../usb_handoff), when the real helper is used on a fake stick.

    python3 tests/test_usbhandoff_20261017.py          (from winlink_forms/)
    REAL_FORM=/path/to/"RRI Welfare Radiogram.html" python3 tests/...   (optional)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('HANDOFF_NAMING_WAIT', '0')   # 2026-10-28: no host namer in tests
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import handoff_view       # noqa: E402
import message_numbers    # noqa: E402

FORM_DIR = os.path.join(FORMS, 'Radiogram & RRI Forms')
os.makedirs(FORM_DIR, exist_ok=True)
FORM = os.path.join(FORM_DIR, 'RRI Welfare Radiogram.html')
if os.environ.get('REAL_FORM'):
    shutil.copy(os.environ['REAL_FORM'], FORM)
else:
    boxes = ''.join('<input name="%s" id="%s">' % (n, n) for n in (
        'To1 Address City State ZIP HPhone PhoneExtention Email Opnote1 Sig SeqNum Callsign place '
        'check Date Time1 SVC testCall Subjectline Mailthisto MsgToSend').split())
    boxes = boxes.replace('<input name="testCall" id="testCall">', '<input name="testCall" id="testCall" value="{MsgSender}">')
    with open(FORM, 'w') as f:
        f.write('<html><head></head><body><form action="http://{FormServer}:{FormPort}" method="post" id="myform">'
                + boxes + '<select name="Priority" id="Priority"><option>W</option><option selected>TEST W</option></select>'
                '<input type="checkbox" id="ArchiveThis"><textarea name="MessageTXT" id="MessageTXT"></textarea>'
                '<input name="Templateversion" type="hidden" id="Templateversion" value="RRI Welfare Radiogram v. 2.7" />'
                '<textarea id="parseme" name="parseme"></textarea>'
                '<input type="button" id="savebtn" value="Save"><input type="submit" id="Submit" value="Submit">'
                '</form></body></html>')

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'


def flashes():
    with client.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


def pane(html, key):
    start = html.index('id="tab-%s"' % key)
    nxt = html.find('class="tab-pane', start + 10)
    return html[start:nxt if nxt != -1 else len(html)]


def hf(*p):
    with app.app_context():
        return handoff_view.folder(*p)


def spool():
    out = {}
    for n in sorted(os.listdir(hf('spool'))):
        with open(hf('spool', n)) as f:
            out[n[:-5]] = json.load(f)
    return out


def numbers_row(seq):
    with app.app_context():
        return next(r for r in message_numbers.check()['rows'] if r['seq'] == seq)


def process():
    with app.app_context():
        handoff_view.process()


# The helper: the real one on a fake stick if it is here, else what it writes.
HELPER_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'usb_handoff')
STICKS = tempfile.mkdtemp(prefix='sticks-')
if os.path.exists(os.path.join(HELPER_DIR, 'handoff_helper.py')):
    sys.path.insert(0, HELPER_DIR)
    import handoff_helper    # noqa: E402
    helper = handoff_helper.Helper(hf(), STICKS, need_mount=False)
else:
    helper = None


def stick_in(uuid, approve=True):
    os.makedirs(os.path.join(STICKS, uuid), exist_ok=True)
    if helper:
        if approve:
            helper.approve(uuid)
        helper.once()
    else:
        status = {'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'waiting': 0, 'errors': [],
                  'sticks': [{'uuid': uuid, 'total': 16e9, 'free': 15e9, 'approved': approve, 'number': 1,
                              'backup': False, 'writable': True, 'on_stick': 0}]}
        json.dump(status, open(hf('status.json'), 'w'))


def helper_pass():
    """What the helper does every 3 seconds."""
    if helper:
        helper.once()
        return
    for item_id, item in spool().items():
        if not os.path.exists(hf('done', item_id + '.json')):
            json.dump({'id': item_id, 'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'stick': 1,
                       'uuid': 'AAAA-1111', 'file': '2026-10-17 15_00/%s.txt' % item['name'], 'seq': item.get('seq'),
                       'kind': item.get('kind'), 'source': item.get('source'), 'send_to': item.get('send_to'),
                       'form': item.get('form'), 'what': item.get('what')}, open(hf('done', item_id + '.json'), 'w'))
    s = json.load(open(hf('status.json')))
    s['at'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    json.dump(s, open(hf('status.json'), 'w'))


with app.app_context():
    manager_settings.save({'precedence': 'W', 'public_mode': 'single'})

# ------------------------------------------------------------------------------------
print('\n--- the card, and switching it on ---')
html = client.get('/manager?tab=general').get_data(as_text=True)
check('General has the "Send messages by" card, set to Pat (own card since 2026-10-29)',
      'id="sendBy"' in html and 'Messages leave by: Pat (radio)' in html)
check('no Send to / contact / per-form address boxes any more (usbfields-20261018)',
      'name="send_to"' not in html and 'name="contact"' not in html and 'name="form_send_to"' not in html
      and 'the address the sender put on the form' not in html)   # that line removed 2026-10-29 
resp = client.post('/manager/handoff/settings', data={'enabled': 'on', 'send_to': 'w6eoc',
                                                      'form_send_to': 'ICS 213 = simieoc',
                                                      'contact': 'Shelter manager, 805 555 1234'})
with app.app_context():
    s = handoff_view.settings()
check('admin switches it on; old address fields sent anyway are ignored', s == {'enabled': True}, s)
check('nothing but the switch is stored', set(json.load(open(hf('settings.json')))) == {'enabled'},
      json.load(open(hf('settings.json'))))
flashes()
with client.session_transaction() as ss:
    ss['role'] = 'operator'
client.post('/manager/handoff/settings', data={})
check('an operator cannot switch it off', handoff_view.settings.__call__ and json.load(open(hf('settings.json')))['enabled']
      and any('Only an admin' in m for m in flashes()))
with client.session_transaction() as ss:
    ss['role'] = 'admin'

# ------------------------------------------------------------------------------------
print('\n--- a public message while it is on ---')
before = len(pat.outbox)
resp = file_message(name='Usb Person', message_text='Safe at the shelter. Call when you can.')
html = resp.get_data(as_text=True)
seq = last_record()['seq']
check('the sender gets the usual confirmation with a number', resp.status_code == 200 and 'has been accepted' in html
      and str(seq) in html)
check('nothing went to Pat', len(pat.outbox) == before)
rec = last_record()
check('the message is kept, waiting for a stick', rec['delivery']['status'] == 'usb_waiting' and rec['record']['seq'] == seq)
check('the log says it is kept for the hand-off', any(e.get('seq') == seq for e in log_lines('handoff_queued')))
check('the numbers check counts it as waiting, not missing', numbers_row(seq)['level'] == 'waiting'
      and 'USB' in numbers_row(seq)['where'], numbers_row(seq))
sp = [i for i in spool().values() if i.get('seq') == seq]
check('it is spooled for the stick at once', len(sp) == 1, spool())
# 22 Nov 2026 (first Mac boot-stick test): the Waiting to Send tab's badge counts it, and so does the list's heading
_b = client.get('/manager/waiting.json').get_json() or {}
check('the Waiting to Send badge counts the message waiting for a stick', _b.get('count', 0) >= 1 and _b.get('public', 0) >= 1, _b)
_h = client.get('/manager?tab=waiting').get_data(as_text=True)
check('... and the public list heading counts it too', 'Messages from Public Health and Welfare Link (0)' not in _h)
item = sp[0]
data = json.loads(item['content'])
with app.app_context():
    form_keys = [b['key'] for b in handoff_view.form_boxes(open(FORM, encoding='utf-8', errors='ignore').read())]
check('the Save data holds only boxes the form has (its Load stops at an unknown name)',
      set(data) <= set(form_keys) and 'parseme' not in data, set(data) - set(form_keys))
# 13 Nov 2026 (field test): boxes inside HTML comments are not on the page; writing them stopped the form's Load
_snippet = ('<input name="Priority" value="W"/><!-- <input name="H_Info" id="H_Info" value=""/> -->'
            '<!--<input name="tformat" type="radio" value="local"/>\n<input name="tformat" id="tformat" type="radio" value="empty" checked="checked"/> -->'
            '<input name="Callsign" value=""/>')
check('a box inside an HTML comment is left out (the form\'s Load stops at it)',
      [b['key'] for b in handoff_view.form_boxes(_snippet)] == ['Priority', 'Callsign'],
      [b['key'] for b in handoff_view.form_boxes(_snippet)])
# 13 Nov 2026: the boxes that carry the message first, then the rest in the form's order
_first = [k for k in handoff_view.FIRST_BOXES if k in data]
check('the boxes that carry the message come first (a different forms version still fills them)',
      list(data)[:len(_first)] == _first and 'MessageTXT' in _first and 'To1' in _first, list(data)[:12])
check('then every other box the form has, in the form\'s order',
      list(data)[len(_first):] == [k for k in dict.fromkeys(form_keys) if k in data and k not in _first] and len(data) > 20,
      (list(data)[:8], form_keys[:8]))
with app.app_context():
    _zip = handoff_view.forms_zip('1.1.22.0')
    import zipfile as _zf
    _zp = handoff_view.folder('forms', _zip)
    check('a zip of the whole forms library is kept for the sticks, named with its version',
          _zip == 'Winlink Standard Forms 1.1.22.0.zip' and os.path.isfile(_zp)
          and any(n.endswith('RRI Welfare Radiogram.html') for n in _zf.ZipFile(_zp).namelist()), _zip)
    _zip2 = handoff_view.forms_zip('1.1.23.0')
    check('a new forms version replaces the old zip', not os.path.exists(_zp)
          and os.path.isfile(handoff_view.folder('forms', _zip2)))
check('with the message in it', data.get('To1') == 'USB PERSON' and data.get('SeqNum') == str(seq)
      and 'SAFE AT THE SHELTER' in data.get('MessageTXT', '').upper() and data.get('Sig') == 'SAM BROWN', data)
check('Templateversion is the installed form\'s own', data['Templateversion'].startswith('RRI Welfare Radiogram v.'))
check('file name: form and version, number, sender, date, no ":"',
      re.match(r'^RRI Welfare Radiogram v\. [\d.]+ - No %04d Sam Brown - \d{4}-\d\d-\d\d \d\d_\d\dZ$' % seq, item['name'])
      is not None and ':' not in item['name'], item['name'])
check('Send to is the radiogram\'s own address', item['send_to'] == data.get('Mailthisto') == 'FORMSERVER', item)
w = pane(client.get('/manager?tab=waiting').get_data(as_text=True), 'waiting')
check('Waiting to Send lists it under "Waiting for a USB stick", with Edit',
      'Waiting for a USB stick (1)' in w and 'Usb Person' in w and '/manager/edit/public/' in w)
check('Express placeholders ({MsgSender}, {FormFolder}) are left out, so Load keeps Express\'s own values',
      not any('{' in str(v) for v in data.values()) and 'testCall' not in data, [k for k, v in data.items() if '{' in str(v)])

print('\n--- the banner: no helper, no stick ---')
html = client.get('/manager?tab=general').get_data(as_text=True)
check('with no helper running, a red banner says nothing is being written',
      'alert-danger' in html and 'USB hand-off is on but its helper is not running' in html)
stick_in('AAAA-1111', approve=False)
html = client.get('/manager?tab=general').get_data(as_text=True)
check('a stick nobody approved: the card offers Message Transfer USB or Server Message Backup USB (2026-10-29), the banner says NOT on any stick',
      'Message Transfer USB: goes to the radio operator' in html and 'NOT on any USB stick' in html)
resp = client.post('/manager/handoff/approve', data={'uuid': 'AAAA-1111'})
check('Use this stick asks the helper', len(os.listdir(hf('requests'))) == 1)
if not helper:
    os.remove(os.path.join(hf('requests'), os.listdir(hf('requests'))[0]))

print('\n--- an edit before it is written ---')
name = records()[-1]
client.get('/manager/edit/public/' + name)
with client.session_transaction() as ss:
    tok = ss.get('edit_token')
r = rec['record']
client.post('/manager/edit/public/' + name, data={
    '_edit_token': tok, 'To1': 'Ann Green', 'Address': r['addressee']['address'], 'City': 'Boston', 'State': 'MA',
    'ZIP': '02108', 'HPhone': r['addressee']['phone'], 'Email': '', 'Opnote1': '',
    'MessageTXT': r['message_text'], 'Sig': 'Sam Brown'})
check('Edit works while it waits for a stick', any('Still waiting for the USB stick' in m for m in flashes()))
process()
sp = [i for i in spool().values() if i.get('seq') == seq]
check('the old version is withdrawn and the new one spooled', len(sp) == 1 and json.loads(sp[0]['content'])['To1']
      == 'ANN GREEN', [json.loads(i['content'])['To1'] for i in sp])

print('\n--- a served-agency form while it is on ---')
GEN = os.path.join(FORMS, 'General Forms')
os.makedirs(GEN, exist_ok=True)
open(os.path.join(GEN, 'ICS213_Initial.html'), 'w').write('<html><body><form id="myform"><input name="Subjectline"></form></body></html>')
open(os.path.join(GEN, 'ICS213.txt'), 'w').write('Form: ICS213_Initial.html\nSubject: <var Subjectline>\n')
app.config['PAT_SEND_ON_SAVE'] = True
before = len(pat.outbox)
r1 = client.post('/save_text', json={'content': json.dumps({'Templateversion': 'ICS 213  v.43.8', 'Subjectline': 'Water',
                                                            'MsgToSend': 'x'}),
                                     'filename': 'x.txt', 'form_name': '/form/General%20Forms/ICS213_Initial.html'}).get_json()
app.config['PAT_SEND_ON_SAVE'] = False
check('saved, and not posted to Pat (no double send)', r1['success'] and r1['pat'] is None and len(pat.outbox) == before, r1)
process()
ag = [i for i in spool().values() if i['kind'] == 'agency']
check('spooled as it is, with no station Send to (the address is on the form)', len(ag) == 1 and ag[0]['send_to'] == ''
      and json.loads(ag[0]['content'])['Subjectline'] == 'Water' and ag[0]['name'].startswith('ICS 213 v.43.8 - ')
      and ':' not in ag[0]['name'], ag)

print('\n--- the stick is approved and written ---')
if helper:
    helper.approve('AAAA-1111')
else:
    stick_in('AAAA-1111', approve=True)
helper_pass()
process()
rec = [json.load(open(os.path.join(RECORDS, n))) for n in records() if n == name][0]
check('the message is marked copied to USB stick 1 only now', rec['delivery']['status'] == 'usb'
      and rec['delivery']['stick'] == 1, rec['delivery'])
cp = [e for e in log_lines('usb_copied')]
check('the log has a usb_copied line for the message and the form', any(e.get('seq') == seq for e in cp)
      and any(e.get('file', '').endswith('.txt') and e.get('seq') is None for e in cp), cp)
check('the numbers check shows it gone, on stick 1 (named KJ6TTN-1 since 2026-10-28)', numbers_row(seq)['level'] == 'gone'
      and 'USB stick KJ6TTN-1' in numbers_row(seq)['where'], numbers_row(seq))
w = pane(client.get('/manager?tab=waiting').get_data(as_text=True), 'waiting')
check('it leaves Waiting to Send, and so does the form', 'Waiting for a USB stick' not in w
      and 'No served-agency forms waiting' in w)
st = pane(client.get('/manager?tab=sent').get_data(as_text=True), 'sent')
check('Sent Messages shows both as copied to USB stick 1; the radiogram with its own address, the form with none',
      st.lower().count('copied to usb stick kj6ttn-1') >= 2 and 'send to FORMSERVER' in st and 'send to ?' not in st
      and 'SIMIEOC' not in st, [st[max(0, i - 200):i + 200] for i in [st.find('Copied to USB'), st.find('send to ?'), st.find('SIMIEOC')] if i >= 0])
page = client.get('/manager/edit/public/' + name).get_data(as_text=True)
check('once on a stick it can no longer be edited', 'cannot be edited' in page and 'USB stick 1' in page)
html = client.get('/manager?tab=general').get_data(as_text=True)
_b = html[html.find('id="waitingProblems"'):html.find('id="waitingProblems"') + 1500]
check('no banner once everything is on a stick', 'NOT on any USB stick' not in html and 'hand-off is on but its helper' not in html,
      [html[max(0, i - 300):i + 100] for i in [html.find('NOT on any USB stick'), html.find('helper is not running')] if i >= 0])
if helper:
    on = os.path.join(STICKS, 'AAAA-1111', 'KJ6TTN-handoff')
    files = [os.path.join(r_, n) for r_, _, ns in os.walk(on) for n in ns]
    msg = [f for f in files if 'No %04d' % seq in f]
    check('the real helper: the radiogram file on the stick is the Save data, Ann Green',
          len(msg) == 1 and json.load(open(msg[0]))['To1'] == 'ANN GREEN', files)
    readme = open(os.path.join(on, 'README.txt')).read()
    check('README: station, radiogram address, forms "on the form", no contact line', 'KJ6TTN' in readme
          and 'FORMSERVER' in readme and '(on the form)' in readme and 'address the sender wrote on the form' in readme
          and 'Questions:' not in readme and 'Shelter manager' not in readme and 'SIMIEOC' not in readme, readme)
    _csv = open(os.path.join(on, 'handed-off.csv'), newline='').read()
    check('handed-off.csv lists both', _csv.count('\r\n') == 3, repr(_csv))

print('\n--- Safely remove, and switching it off ---')
client.post('/manager/handoff/eject', data={'uuid': 'AAAA-1111'})
with app.app_context():
    ej = json.load(open(os.path.join(manager_settings.data_folder(), 'usb', 'eject.json')))
check('Safely remove asks the same host service as the backup drives', ej['target'] == 'AAAA-1111')
client.post('/manager/handoff/settings', data={'send_to': 'W6EOC'})
before = len(pat.outbox)
file_message(name='Back To Radio')
check('switched off, public messages go to Pat again', len(pat.outbox) == before + 1
      and last_record()['delivery']['status'] == 'sent')

print('\n--- a message that cannot be kept is NOT accepted ---')
client.post('/manager/handoff/settings', data={'enabled': 'on', 'send_to': 'W6EOC'})
real = handoff_view.os.replace
def bad_replace(a, b):
    if 'public-message-' in b:
        raise OSError(28, 'No space left on device')
    return real(a, b)
handoff_view.os.replace = bad_replace
resp = file_message(name='Disk Full')
handoff_view.os.replace = real
check('the sender is told calmly it was not saved and to see the radio operator', resp.status_code == 507
      and 'not saved yet' in resp.get_data(as_text=True))

# 15 Nov 2026 (boot stick test): no Winlink forms -> the public form is not offered and nothing is filed.
print('\n--- no Winlink forms: the public form stops before anyone types ---')
client.post('/manager/handoff/settings', data={'enabled': 'on'})
aside = FORM + '.aside'
os.replace(FORM, aside)
try:
    page = client.get('/send')
    body = page.get_data(as_text=True)
    check('with no forms the public page says it cannot take messages', page.status_code == 200
          and 'Unable to take messages' in body and 'Winlink forms are missing' in body)
    check('and has no message boxes to fill in', 'name="message_text"' not in body)
    resp = file_message(name='No Forms')
    check('a message sent anyway is refused (503) and not filed', resp.status_code == 503
          and 'Unable to take messages' in resp.get_data(as_text=True))
finally:
    os.replace(aside, FORM)
check('with the forms back the form is offered again', 'name="message_text"' in client.get('/send').get_data(as_text=True))

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
