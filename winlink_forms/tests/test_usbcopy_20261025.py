"""Copy of every message on a USB stick (2026-10-25), the forms program with the real helper on a fake stick.

    python3 tests/test_usbcopy_20261025.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_usbhandoff_20261017.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the card, and switching it on ---')")[0],
             'test_usbhandoff_20261017.py (set-up)', 'exec'))

import message_numbers  # noqa: E402
import usb_copy         # noqa: E402

assert helper is not None, 'the helper (../usb_handoff) is needed for this test'


def copy_pass():
    with app.app_context():
        usb_copy.run_pass()
    for _ in range(3):
        helper.once()


def on_stick(uuid='AAAA-1111'):
    top = os.path.join(STICKS, uuid, 'KJ6TTN-messages')
    out = []
    for r, _, names in os.walk(top):
        out += [os.path.relpath(os.path.join(r, n), top) for n in names]
    return sorted(out)


def general():
    return client.get('/manager?tab=general').get_data(as_text=True)


def save_agency(subject):
    return client.post('/save_text', json={'content': json.dumps({'Templateversion': 'ICS 213  v.43.8', 'Subjectline': subject}),
                                           'filename': 'x.txt', 'form_name': '/form/General%20Forms/ICS213_Initial.html'})


def row(seq):
    with app.app_context():
        return message_numbers.states([seq])[seq]


print('\n--- on by default, nothing to copy yet ---')
with app.app_context():
    check('the copy is on without anyone switching it on', usb_copy.settings()['on'] and usb_copy.copy_on())
helper.once()
html = general()
check('one card: the copy of every message is at the top of the USB sticks card (2026-10-30)',
      'id="copyCard"' not in html and html.index('id="handoff"') < html.index('id="copyPart"') < html.index('id="usbsticks"'), '')
check('it says which stick to use', 'Which USB stick to use' in html and '16 GB or larger; 32 GB suggested' in html
      and 'exFAT' in html)

print('\n--- a public message and a served-agency form ---')
resp = file_message(name='Maria Gonzalez', message_text='Safe at the shelter. Call when you can.', signature='Jose Gonzalez')
pseq = last_record()['seq']
check('the public message is accepted as usual', resp.status_code == 200 and 'has been accepted' in resp.get_data(as_text=True))
d = save_agency('Need 40 cots').get_json()
check('the served-agency form is saved, with the next message number from the same counter',
      d['success'] and d.get('seq') == pseq + 1, d)
aseq = d['seq']
aname = d['filename']
ag = log_lines('agency_saved')[-1]
check('the message log has its number', ag.get('seq') == aseq and ag.get('file') == aname, ag)
with app.app_context():
    import agency_queue
    check('and so does the record kept beside the form', agency_queue.sub_log(aname).get('seq') == aseq)
    line = message_log.describe(ag)
check('the log line shows the number', '(message %d)' % aseq in line, line)
r = row(aseq)
check('the numbers check counts it: waiting to send, not missing', r['level'] == 'waiting'
      and 'Served-agency form waiting to send' in r['where'], r)

print('\n--- no copy stick in: a warning, nothing held up ---')
copy_pass()
with app.app_context():
    c = usb_copy.status()
check('two messages to copy, none on a stick', c['total'] == 2 and not c['sticks'], c)
check('a yellow warning, not red: no Server Message Backup USB (2026-10-29 wording)', c['level'] == 'yellow' and 'No Server Message Backup USB in' in c['text'], c)
html = general()
check('the card says "No stick in" (2026-10-28 wording)', 'No stick in' in html)
sysp = client.get('/manager?tab=system').get_data(as_text=True)
check('the System tab lists it as a (yellow) problem', 'USB copy' in sysp and 'No Server Message Backup USB in' in sysp)

print('\n--- 13 Nov 2026: Save data built by an older version is worked out again after an update ---')
with app.app_context():
    _iid = 'n%06d' % pseq
    _ipath = usb_copy.folder('items', _iid + '.json')
    _item = json.load(open(_ipath))
    _bad = json.loads(_item['content']); _bad = dict([('H_Info', '')] + list(_bad.items()))
    _item['content'] = json.dumps(_bad, indent=2); _item['digest'] = 'old'
    json.dump(_item, open(_ipath, 'w'))
    _man = json.load(open(usb_copy.folder('manifest.json')))
    for _i in _man['items']:
        if _i['id'] == _iid:
            _i['digest'] = 'old'
    json.dump(_man, open(usb_copy.folder('manifest.json'), 'w'))
    _seen = json.load(open(usb_copy.folder('seen.json'))); _seen.pop('_format', None)
    json.dump(_seen, open(usb_copy.folder('seen.json'), 'w'))
copy_pass()
with app.app_context():
    _item2 = json.load(open(usb_copy.folder('items', _iid + '.json')))
    check('a message saved by an older version gets its Save data built again (sticks get the corrected file)',
          'H_Info' not in json.loads(_item2['content']) and _item2['digest'] != 'old', _item2.get('digest'))
    check('and the pass remembers the new format, so it is done once',
          json.load(open(usb_copy.folder('seen.json'))).get('_format') == usb_copy.SAVE_FORMAT)

print('\n--- a stick goes in: approve once, then everything is copied and checked ---')
stick_in('AAAA-1111', approve=False)
html = general()
check('a new stick: Message Transfer USB or Server Message Backup USB (2026-10-29)', 'Message Transfer USB: goes to the radio operator' in html
      and 'Server Message Backup USB: stays in this server' in html and 'KEEP stick' not in html.split('Stick found')[1][:600])
# The copy goes to the Server Message Backup USB ('keep' inside), always (2026-10-29).
if helper:
    helper.approve('AAAA-1111', role='keep')
stick_in('AAAA-1111', approve=not helper)
copy_pass()
files = on_stick()
pub = [f for f in files if f.startswith('Waiting to send/') and '%05d - RRI Welfare Radiogram' % pseq in f]
agy = [f for f in files if f.startswith('Waiting to send/') and f.split('/')[-1].startswith('%05d - ICS 213 v.43.8 - ' % aseq)]
check('the public message is on the stick: number - form - time - sender', len(pub) == 1 and pub[0].endswith('Z - Jose Gonzalez.txt'), files)
check('the served-agency form is on the stick: number - form - time - sender', len(agy) == 1
      and re.search(r'\d{4}-\d\d-\d\d \d\d_\d\dZ - tester \(operator\)\.txt$', agy[0]), files)
with app.app_context():
    check('an agency person is named with their agency, no ID', usb_copy.sender_label(
        {'first': 'Pat', 'last': 'Lee', 'agency': 'American Red Cross', 'id': 'ARC-1234'}) == 'Pat Lee (American Red Cross)')
    check('a form with no sender still gets a name', usb_copy.sender_label({}) == 'unknown sender')
top = os.path.join(STICKS, 'AAAA-1111', 'KJ6TTN-messages')
with app.app_context():
    want = handoff_view.radiogram_save_data(last_record())['content']
check('the public file is the radiogram form Save data (what Load reads)', open(os.path.join(top, pub[0]), encoding='utf-8').read() == want)
check('the served-agency file is exactly what the form saved',
      open(os.path.join(top, agy[0]), encoding='utf-8').read() == json.dumps({'Templateversion': 'ICS 213  v.43.8', 'Subjectline': 'Need 40 cots'}))
with app.app_context():
    c = usb_copy.status()
k = c['sticks'][0] if c['sticks'] else {}
check('the card status: 2 of 2 on the backup stick, checked OK, no warning', k.get('on_stick') == 2 and k.get('complete')
      and k.get('check', {}).get('done') and k['check'].get('ok') == 2 and not c['level'], c)
html = general()
check('the backup panel shows 2 of 2, when it was checked, and Check now (2026-10-29)', 'id="backupPanel"' in html and '2 of 2 messages' in html
      and 'checked' in html.split('id="backupPanel"')[1][:3000] and 'Check now' in html
      and 'id="copyPart"' in html)

print('\n--- collected, downloaded by hand, deleted: into their folders ---')
with app.app_context():
    message_log.append('picked_up', seq=pseq, who='KJ6ABC', mid='TESTMID1')
copy_pass()
files = on_stick()
check('the collected public message moved to Collected', any(f.startswith('Collected/') and '%05d - ' % pseq in f for f in files)
      and not any(f.startswith('Waiting to send/') and '%05d - ' % pseq in f for f in files), files)
r = client.post('/download/' + aname)
check('a served-agency form downloaded by hand (logged now)', r.status_code == 200 and log_lines('agency_downloaded'))
r2 = row(aseq)
check('the numbers check: gone, downloaded by hand', r2['level'] == 'gone' and 'Downloaded by hand' in r2['where'], r2)
copy_pass()
files = on_stick()
check('and it moved to Collected on the stick', any(f.startswith('Collected/') and f.split('/')[-1].startswith('%05d' % aseq) for f in files), files)
d2 = save_agency('Wrong form').get_json()
copy_pass()
client.post('/manager/delete/agency/' + d2['filename'], data={'reason': 'filed twice', 'confirm': 'yes'})
r3 = row(d2['seq'])
check('a deleted served-agency form: dropped on purpose in the numbers check', r3['level'] == 'dropped', r3)
copy_pass()
files = on_stick()
check('and in "Not sent (deleted)" on the stick', any(f.startswith('Not sent (deleted)/') and f.split('/')[-1].startswith('%05d' % d2['seq'])
                                                     for f in files), files)
csv_text = open(os.path.join(top, 'messages.csv'), encoding='utf-8').read()
check('messages.csv says what became of each', 'Collected over Winlink by KJ6ABC' in csv_text and 'Downloaded by hand' in csv_text
      and 'filed twice' in csv_text, csv_text)

print('\n--- Check now ---')
resp = client.post('/manager/usbcopy/check', data={'uuid': 'AAAA-1111'})
check('Check now asks the helper', resp.status_code == 302 and any(n.endswith('-check.json') for n in os.listdir(hf('requests'))))
os.remove(os.path.join(top, next(f for f in on_stick() if f.startswith('Collected/'))))
copy_pass()
with app.app_context():
    k = usb_copy.status()['sticks'][0]
check('every file read back; the one deleted on the stick was written again', k['check'].get('done') and k['check'].get('fixed') == 1
      and k['check'].get('ok') == 2, k['check'])

print('\n--- a copy problem never holds up a message ---')
real = usb_copy.public_item
usb_copy.public_item = lambda name: 1 / 0
resp = file_message(name='Ann Lee', message_text='All fine here.')
usb_copy.public_item = real
check('the sender is told it was accepted, as usual', resp.status_code == 200 and 'has been accepted' in resp.get_data(as_text=True))
copy_pass()
check('and the next pass copies it', any('%05d - ' % last_record()['seq'] in f for f in on_stick()), on_stick())

print('\n--- switching ---')
with client.session_transaction() as ss:
    ss['role'] = 'operator'
client.post('/manager/usbcopy/settings', data={})
with app.app_context():
    check('an operator cannot switch it off', usb_copy.settings()['on'])
with client.session_transaction() as ss:
    ss['role'] = 'admin'
client.post('/manager/usbcopy/settings', data={})
with app.app_context():
    check('the copy cannot be switched off any more (2026-10-29, note 21); an old page posting "off" changes nothing',
          usb_copy.settings()['on'] and json.load(open(usb_copy.folder('manifest.json')))['on'] is True)
check('and the card has no on/off switch', 'id="usbCopyOn"' not in general())
client.post('/manager/handoff/settings', data={'enabled': 'on'})
with app.app_context():
    # 2026-10-27 (usbsticks): the copy keeps going onto KEEP sticks; only sticks from before carry/keep rest (helper)
    man = json.load(open(usb_copy.folder('manifest.json')))
    check('with sending by USB stick on, the copy keeps going (to KEEP sticks) and the helper is told sending is by stick',
          usb_copy.copy_on() and man['on'] is True and man['handoff'] is True, man.get('handoff'))
check('the copy card says it is always on and names the Server Message Backup USB (2026-10-29)', 'Always on.' in general()
      and 'Server Message Backup USB</strong> (below) keeps it off the server' in general())
client.post('/manager/handoff/settings', data={'enabled': 'off'})
with app.app_context():
    check('and it starts again when sending goes back to Pat', usb_copy.copy_on()
          and json.load(open(usb_copy.folder('manifest.json')))['on'] is True)

print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
