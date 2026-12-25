"""USB sticks (CARRY and KEEP until 28 Oct; one kind of stick since, usbsticks2), names, ports, trips, the hand-off slip, the ICS-309 and Mark sent / confirmed
(2026-10-27, usbsticks-20261027): the forms program with the real USB helper on fake sticks.

    python3 tests/test_usbsticks_20261027.py          (from winlink_forms/)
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

import history_view  # noqa: E402
import usb_copy      # noqa: E402
import usb_sticks    # noqa: E402

assert helper is not None, 'the helper (../usb_handoff) is needed for this test'
PORTS = os.path.join(STICKS, '.ports')
os.makedirs(PORTS)


def put(path, data):
    with open(path, 'w') as f:
        json.dump(data, f)


def general():
    return client.get('/manager?tab=general').get_data(as_text=True)


def passes(n=3):
    for _ in range(n):
        process()
        with app.app_context():
            usb_copy.run_pass()
        helper.once()


def as_role(role):
    with client.session_transaction() as s:
        s['role'] = role


def tag(uuid):
    return json.load(open(os.path.join(STICKS, uuid, '.kj6ttn-handoff')))


put(os.path.join(PORTS, 'machine.json'), {'kind': 'pi4', 'model': 'Raspberry Pi 4 Model B Rev 1.4', 'name': 'kj6ttn-qth', 'light': 'ACT'})
helper.once()

print('\n--- this server: an id, and a short name from its own name ---')
with app.app_context():
    ident = usb_sticks.identity()
check('a short name from the LAST part of the computer\'s name, kj6ttn-qth gives QTH (2026-10-29)', ident['short'] == 'QTH', ident)
check('a server id', re.match(r'^[a-f0-9]{16}$', ident['server_id']), ident)
process()
info = json.load(open(hf('info.json')))
check('the helper is told the id, short name and task name', info['server_id'] == ident['server_id'] and info['short'] == 'QTH'
      and info['task_name'] and info['from_id'] == 'QTH', info)

print('\n--- the card: the Pi\'s picture, and a new stick asks CARRY or KEEP ---')
os.makedirs(os.path.join(STICKS, 'AAAA-1111'))
put(os.path.join(PORTS, 'AAAA-1111.json'), {'uuid': 'AAAA-1111', 'key': '0000:01:00.0|usb3|2', 'devpath': '2', 'hub': None})
helper.once()
html = general()
check('a new stick, not approved yet: no picture yet (2026-10-29: the picture only shows while an approved stick is in); Flip is in Stick settings',
      'Raspberry Pi 4, USB end' not in html and 'Flip the picture' in html.split('id="stickSettings"')[1][:3000])
check('a new stick: two choices, Message Transfer USB or Server Message Backup USB (2026-10-29)',
      'Message Transfer USB: goes to the radio operator' in html and 'Server Message Backup USB: stays in this server' in html
      and 'name="role" value="keep"' in html)
r = client.post('/manager/handoff/approve', data={'uuid': 'AAAA-1111', 'role': 'carry'})
req = [json.load(open(hf('requests', n))) for n in os.listdir(hf('requests'))]
check('approving asks the helper (kept as carry inside)', r.status_code == 302 and req and req[0]['role'] == 'carry', req)
helper.once()
check('the stick is named QTH-1', tag('AAAA-1111')['label'] == 'QTH-1')
with app.app_context():
    lab = json.load(open(os.path.join(manager_settings.data_folder(), 'usb', 'label.json')))
check('the host is asked to put the name on the stick', lab['items'][0] == {'uuid': 'AAAA-1111', 'label': 'QTH-1'}, lab)
with app.app_context():   # the host names it (no host namer in this test): its request is picked up, so the
    # card stops saying "being named: don't pull" (since 28 Oct, see test_usbsticks2_20261028.py)
    os.remove(os.path.join(manager_settings.data_folder(), 'usb', 'label.json'))

print('\n--- which port: asked once, then lit on the picture ---')
html = general()
check('a stick in a port not set up yet is asked about, with the picture to tap', 'QTH-1</strong> is in a port not set up yet' in html
      and 'name="spot" value="g1-top"' in html, '')
r = client.post('/manager/usb/port', data={'key': '0000:01:00.0|usb3|2', 'spot': 'g1-top'})
html = general()
check('then the card says where it is, in words', 'top Blue USB 3 port' in html and 'not set up yet' not in html)
check('and the small picture lights it, with only the stick name in it (2026-10-29)', 'usbport usbport-carry"><strong>QTH-1</strong></div>' in html
      and 'Raspberry Pi 4, USB end' in html)
check('a bad spot is refused', 'No such port' in ' '.join([] if client.post('/manager/usb/port', data={'key': 'a|b|c', 'spot': 'zz'}).status_code != 302 else flashes()))
r = client.post('/manager/usb/flip')
with app.app_context():
    check('Flip turns the picture round (remembered)', json.load(open(handoff_view.folder('ports.json')))['flip'] is True)
    check('the drawing is mirrored', [g['kind'] for g in usb_sticks.drawing({'kind': 'pi4'}, True)['groups']] == ['eth', 'usb3', 'usb2'])
client.post('/manager/usb/flip')

print('\n--- a stick in a USB hub ---')
os.makedirs(os.path.join(STICKS, 'HHHH-0001'))
put(os.path.join(PORTS, 'HHHH-0001.json'), {'uuid': 'HHHH-0001', 'key': '0000:01:00.0|usb3|1.3', 'devpath': '1.3',
                                            'hub': {'key': '0000:01:00.0|usb3|1', 'ports': 4, 'product': 'USB3.0 Hub'}})
helper.approve('HHHH-0001', 'tester', 'keep')
helper.once()
html = general()
check('a stick in a hub asks which hub port, counting from the left, and which port the hub is in',
      'It is in a USB hub (USB3.0 Hub). Which hub port, counting from the left?' in html and 'which port on the computer is the hub plugged into' in html)
client.post('/manager/usb/port', data={'key': '0000:01:00.0|usb3|1', 'spot': 'g0-bottom', 'hub_key': '0000:01:00.0|usb3|1',
                                        'hub_raw': '3', 'hub_pos': '2'})
html = general()
check('then: "in a USB hub ..., hub port 2 from the left; the hub is in the bottom Black USB 2 port"',
      'hub port 2 from the left; the hub is in the bottom Black USB 2 port' in html, '')
check('and the hub is drawn as a row with port 2 lit', 'title="The USB hub, ports from the left"' in html)
os.rename(os.path.join(STICKS, 'HHHH-0001'), os.path.join(STICKS, '..', 'away-hub-%d' % os.getpid()))

print('\n--- sending by stick: numbers and senders in the spool, a trip with slip and ICS-309 ---')
client.post('/manager/handoff/settings', data={'enabled': 'on'})
file_message(name='Maria Gonzalez', message_text='Safe at the shelter.', signature='Jose Gonzalez')
s1 = last_record()['seq']
d = client.post('/save_text', json={'content': json.dumps({'Templateversion': 'ICS 213  v.43.8', 'Subjectline': 'Need cots'}),
                                     'filename': 'x.txt', 'form_name': '/form/General%20Forms/ICS213_Initial.html'}).get_json()
s2 = d.get('seq')
process()
sp = list(spool().values())
pub = [x for x in sp if x.get('kind') == 'public'][0]
ag = [x for x in sp if x.get('kind') == 'agency'][0]
check('the public message is spooled with its number and sender', pub['number'] == s1 and pub['sender'] == 'Jose Gonzalez', pub)
check('the served-agency form with its number (seq stays empty)', ag['number'] == s2 and ag['seq'] is None and ag['sender'], ag)
passes()
with app.app_context():
    trips = usb_sticks.trips()
check('one trip, on QTH-1, with both messages', len(trips) == 1 and trips[0]['label'] == 'QTH-1' and trips[0]['count'] == 2, trips)
tid = trips[0]['id']
html = general()
sent_tab = client.get('/manager?tab=sent').get_data(as_text=True)
sent_tab = sent_tab[sent_tab.index('id="tab-sent"'):]
check('the trip is on Sent Messages (moved 2026-10-29) with the slip, the ICS-309 and Mark sent', 'id="tripsCard"' in sent_tab
      and '/manager/usb/trip/%s/slip' % tid in sent_tab and '/manager/usb/trip/%s/309' % tid in sent_tab and 'Mark sent' in sent_tab
      and 'Trips to the radio operator' not in html)
check('the stick says OK to pull', 'OK to pull' in html)
slip = client.get('/manager/usb/trip/%s/slip' % tid)
st = slip.get_data(as_text=True)
check('the slip opens here too: stick, numbers, lines to sign', slip.status_code == 200 and 'QTH-1' in st
      and ('Messages %05d to %05d (2 messages)' % (s1, s2)) in st and 'Carried by' in st, '')
v = client.get('/manager/usb/trip/%s/309' % tid).get_data(as_text=True)
check('the ICS-309 opens on screen, ready to print', 'ICS-309 for USB stick QTH-1' in v and 'Print' in v and '%05d Welfare radiogram - Jose Gonzalez' % s1 in v)
f = client.get('/manager/usb/trip/%s/309-1.txt' % tid)
lines = f.get_data(as_text=True).split('\n')
check('the 309 file downloads as the Winlink form\'s Save data (31 lines + end)', f.status_code == 200 and 'attachment' in f.headers['Content-Disposition']
      and len(lines) == 32 and lines[0].split('\t')[3].startswith('%05d Welfare radiogram' % s1), lines[:2])
check('a page that is not there: 404', client.get('/manager/usb/trip/%s/309-2.txt' % tid).status_code == 404)
check('a bad trip id: 404', client.get('/manager/usb/trip/..%2Fx/slip').status_code == 404 and client.get('/manager/usb/trip/nope/slip').status_code == 404)

print('\n--- Mark sent and Mark confirmed: the four times ---')
client.post('/manager/usb/trip/%s/sent' % tid, data={'call': 'not a call!'})
check('a call sign is needed', any('call sign' in m for m in flashes()))
client.post('/manager/usb/trip/%s/sent' % tid, data={'call': 'w6abc', 'name': 'Al Brown', 'sent': '1940'})
sent = log_lines('usb_sent')
check('Mark sent logs the public numbers and the served-agency form', len(sent) == 2 and sent[0]['seqs'] == [s1]
      and sent[0]['call'] == 'W6ABC' and sent[0]['sent'].endswith('T19:40:00Z') and sent[1].get('file'), sent)
check('a time typed without a date is never in the future (yesterday if need be)',
      sent[0]['sent'] <= datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), sent[0]['sent'])
with app.app_context():
    m = usb_sticks.marks(tid)
check('the trip is marked sent', m['call'] == 'W6ABC' and m['name'] == 'Al Brown', m)
client.post('/manager/usb/trip/%s/sent' % tid, data={'call': 'K6XYZ'})
check('a second Mark sent is refused', any('already marked sent' in x for x in flashes()) and len(log_lines('usb_sent')) == 2)
html = general()
check('the card shows Sent by W6ABC and now offers Mark confirmed', 'Sent by W6ABC' in html and 'Mark confirmed' in html)
client.post('/manager/usb/trip/%s/confirmed' % tid, data={'numbers': '99999'})
check('numbers not on the stick are refused', any('None of those numbers' in x for x in flashes()))
client.post('/manager/usb/trip/%s/confirmed' % tid, data={'numbers': str(s1), 'confirmed': '2026-10-27 21:15', 'note': 'reply from family'})
conf = log_lines('usb_confirmed')
check('Mark confirmed logs that number with its time and note', len(conf) == 1 and conf[0]['seqs'] == [s1]
      and conf[0]['confirmed'] == '2026-10-27T21:15:00Z' and conf[0]['detail'] == 'reply from family', conf)
with app.app_context():
    text = message_log.describe(sent[0])
    rows = [r for r in __import__('ics309').rows(datetime(2020, 1, 1, tzinfo=timezone.utc), datetime(2100, 1, 1, tzinfo=timezone.utc), 'handoff', 'KJ6TTN')]
    hist = history_view.history()
check('the log line reads plainly', 'sent by radio by W6ABC from USB stick QTH-1' in text, text)
check('our ICS-309 has the sent and the confirmed rows', any('Sent by radio by W6ABC' in r['message'] for r in rows)
      and any('Delivery confirmed' in r['message'] for r in rows))
hrow = next((r for r in hist['rows'] if r.get('key') == ('p', s1)), None)
check('the history shows it sent by radio, delivery confirmed', hrow is not None and 'Sent by radio by W6ABC' in hrow['where']
      and 'delivery confirmed' in hrow['where'], hrow)

print('\n--- an older KEEP stick keeps the copy while sending by stick, with all the times ---')
os.makedirs(os.path.join(STICKS, 'BBBB-2222'))
helper.approve('BBBB-2222', 'tester', 'keep')      # an older KEEP stick (approved before 28 Oct) keeps working
passes(4)
check('it is named QTH-BAK2, a Server Message Backup USB (the hub stick was the first, QTH-BAK)', tag('BBBB-2222')['label'] == 'QTH-BAK2', tag('BBBB-2222'))
ktop = os.path.join(STICKS, 'BBBB-2222', 'KJ6TTN-messages')
check('it has both messages', sum(1 for r, _, n in os.walk(os.path.join(ktop, 'Waiting to send')) for x in n) == 2
      or sum(1 for r, _, n in os.walk(ktop) for x in n if x.startswith('%05d' % s1)) == 1)
times = open(os.path.join(ktop, 'Message times.csv'), encoding='utf-8').read()
check('its list has left us, sent by W6ABC and confirmed', 'W6ABC' in times and '19:40Z' in times and '2026-10-27 21:15Z' in times, times)

# 28 Oct evening (the owner's QTH test): blank Numbers confirms EVERY message on the trip, forms without a number too.
client.post('/manager/usb/trip/%s/confirmed' % tid, data={'numbers': '', 'note': 'test'})
conf = log_lines('usb_confirmed')
with app.app_context():
    m = usb_sticks.marks(tid)
    n_items = len(usb_sticks.trip_items(tid))
check('blank Numbers confirms every message on the trip (the served-agency form too)',
      any(c.get('file') and c.get('detail') == 'test' for c in conf) and len(m.get('confirmed', {})) == n_items, (conf, m))
check('the message says what was confirmed', any('Delivery confirmed for' in x for x in flashes()))
html = general()
check('the card shows "%d confirmed"' % n_items, '%d confirmed' % n_items in html)
# A form without a number (as on the QTH: served-agency forms filed before numbering) is kept by its file name.
with app.test_request_context():
    _orig = usb_sticks.trip_items
    usb_sticks.trip_items = lambda _t: [dict(d, number='') for d in _orig(_t)]
    try:
        with app.test_client() as c2:
            with c2.session_transaction() as s2:
                s2['logged_in'] = True; s2['role'] = 'admin'; s2['username'] = 'tester'
            c2.post('/manager/usb/trip/%s/confirmed' % tid, data={'note': 'no numbers'})
    finally:
        usb_sticks.trip_items = _orig
    m = usb_sticks.marks(tid)
check('a trip of forms WITHOUT numbers can be confirmed too (blank Numbers)', any(k.startswith('file:') for k in m['confirmed']), m)

k309 = open(os.path.join(ktop, 'ICS-309', 'ICS-309 page 1 of 1.txt'), encoding='utf-8').read().split('\n')
check('its running ICS-309 has the sent time', any(l.split('\t')[0].endswith('19:40Z') for l in k309[:30]), k309[:3])
check('the stick going to the radio operator has no copy folder (safety copy off)', not os.path.exists(os.path.join(STICKS, 'AAAA-1111', 'KJ6TTN-messages')))

print('\n--- a stick from another server ---')
os.makedirs(os.path.join(STICKS, 'FFFF-9999'))
put(os.path.join(STICKS, 'FFFF-9999', '.kj6ttn-handoff'), {'number': 1, 'role': 'carry', 'label': 'RSP-C1', 'server_id': 'ffff0000ffff0000',
                                                            'server': 'RSP', 'site': 'Rancho Simi Park'})
helper.once()
html = general()
check('the card says it belongs to server RSP (Rancho Simi Park), and offers an admin "Take it over"',
      'belongs to another server: <strong>RSP</strong> (Rancho Simi Park)' in html and 'Take it over for this server' in html, '')
# 22 Nov 2026 (taking messages off a stick, step 4: look only)
_trip = os.path.join(STICKS, 'FFFF-9999', 'KJ6TTN-handoff', 'RSP 2026-11-19 1800')
os.makedirs(_trip)
for _n in ('00041 - RRI Welfare Radiogram.txt', '00042 - RRI Welfare Radiogram.txt', 'README.txt'):
    open(os.path.join(_trip, _n), 'w').write('x')
import handoff_helper as _hh  # noqa: E402
_hh._HOLDS_CACHE.clear()
helper.once()
html = general()
check('the card says what the other server\'s stick holds, and where to take it (22 Nov 2026)',
      'It holds 2 message files' in html and '00041' in html and '00042' in html and 'radio operator' in html, '')
as_role('operator')
client.post('/manager/handoff/approve', data={'uuid': 'FFFF-9999', 'role': 'carry', 'take': 'yes'})
check('an operator cannot take it over', any('Only an admin' in x for x in flashes()))
check('an operator sees no take-over button', 'Take it over for this server' not in general())

print('\n--- names and the short name ---')
client.post('/manager/usb/short', data={'short': 'RSP'})
check('only an admin can change the short name', any('Only an admin' in x for x in flashes()))
as_role('admin')
client.post('/manager/usb/short', data={'short': 'r$p 12345'})
with app.app_context():
    check('an admin can (cleaned: letters and numbers, 6 at most)', usb_sticks.identity()['short'] == 'RP1234')
client.post('/manager/usb/short', data={'short': '!!!'})
check('nothing usable is refused', any('1 to 6 letters' in x for x in flashes()))

print('\n--- a computer with no picture: words ---')
put(os.path.join(PORTS, 'machine.json'), {'kind': 'pc', 'model': 'AZW SER', 'name': 'kj6ttn-qth'})
put(os.path.join(PORTS, 'AAAA-1111.json'), {'uuid': 'AAAA-1111', 'key': '0000:00:14.0|usb3|4', 'devpath': '4', 'hub': None})
helper.once()
html = general()
check('no picture: the ports are described in words, asked once', 'has no picture yet' in html and 'Side of the computer' in html)
client.post('/manager/usb/port', data={'key': '0000:00:14.0|usb3|4', 'side': 'Back', 'position': 'Top left'})
check('then the card says "Back, top left"', 'Back, top left' in general())
client.post('/manager/usb/forget-ports')
check('Forget asks again', 'Side of the computer' in general())

print('\n--- not signed in ---')
with client.session_transaction() as s:
    s.clear()
check('the slip needs a sign-in', client.get('/manager/usb/trip/%s/slip' % tid).status_code in (302, 403))
check('Mark sent needs a sign-in', client.post('/manager/usb/trip/%s/sent' % tid, data={'call': 'W6ABC'}).status_code in (302, 403))

print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
