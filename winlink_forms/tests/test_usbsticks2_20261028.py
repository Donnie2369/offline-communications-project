"""usbsticks2 (2026-10-28, plan usbsticks2-plan-20261027.md): one kind of stick, the full copy on the
server (zip), the ICS-309 as the real Winlink form, the fixes from the 27 Oct test, "This site", and cards that
refresh themselves and say how long things take.

    python3 tests/test_usbsticks2_20261028.py          (from winlink_forms/)
    REAL_309=/path/to/"ICS USA Forms" python3 tests/...   (optional: Winlink's own Form-309 files)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import json
import os
import re
import shutil
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_usbhandoff_20261017.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the card, and switching it on ---')")[0],
             'test_usbhandoff_20261017.py (set-up)', 'exec'))

import delivery_note   # noqa: E402
import eventlog_view   # noqa: E402
import manager_settings  # noqa: E402
import rri_batch       # noqa: E402
import stick_files     # noqa: E402
import tamper_view     # noqa: E402
tamper_view.SHOWN = True   # off in the Manager since 2026-10-29; its card is still tested here
import usb_copy        # noqa: E402
import usb_sticks      # noqa: E402

assert helper is not None, 'the helper (../usb_handoff) is needed for this test'
PORTS = os.path.join(STICKS, '.ports')
os.makedirs(PORTS)

# The Winlink ICS-309 form: Winlink's own files if given, else a stand-in with the same box names.
D309 = os.path.join(FORMS, 'ICS USA Forms')
os.makedirs(D309, exist_ok=True)
if os.environ.get('REAL_309'):
    for n in ('Form-309_Initial.html', 'Form-309_Viewer.html', 'Form-309 Communications Log.txt'):
        shutil.copy(os.path.join(os.environ['REAL_309'], n), D309)
else:
    with open(os.path.join(D309, 'Form-309 Communications Log.txt'), 'w') as f:
        f.write('Form:Form-309_Initial.html,Form-309_Viewer.html\n')
    with open(os.path.join(D309, 'Form-309_Initial.html'), 'w') as f:
        f.write('<html><body><form>' + ''.join('<input id="Time%d"><input id="From%d"><input id="To%d"><input id="Sub%d">'
                                               % (n, n, n, n) for n in range(1, 31)) + '</form></body></html>')
    with open(os.path.join(D309, 'Form-309_Viewer.html'), 'w') as f:
        f.write('<html><head></head><body><h1>{var Title}</h1><p>PAGE {var Page}</p><p>Task name {var TaskName}</p>'
                '<p>Prepared {var ActivityDateTime1}</p>' + ''.join('<tr><td>{var Time%d}</td><td>{var From%d}</td>'
                                                                   '<td>{var To%d}</td><td>{var Sub%d}</td></tr>'
                                                                   % (n, n, n, n) for n in range(1, 31)) + '</body></html>')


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


def tag(uuid):
    return json.load(open(os.path.join(STICKS, uuid, '.kj6ttn-handoff')))


def label_req():
    with app.app_context():
        p = os.path.join(manager_settings.data_folder(), 'usb', 'label.json')
    return json.load(open(p)) if os.path.exists(p) else {}


def agency_form(content):
    return client.post('/save_text', json={'content': json.dumps(content), 'filename': 'x.txt',
                                           'form_name': '/form/General%20Forms/ICS213_Initial.html'}).get_json()


put(os.path.join(PORTS, 'machine.json'), {'kind': 'pi4', 'model': 'Raspberry Pi 4 Model B Rev 1.4', 'name': 'kj6ttn-qth', 'light': 'ACT'})
with app.app_context():
    manager_settings.save({'origin_place': 'Simi Valley CA', 'site_name': 'Rancho Simi Park Shelter'})
helper.once()

print('\n--- the stick files: no number, the version cut, the To from inside the form ---')
check('"ICS 206 vers 14.1" -> "ICS 206", "ICS 213 v.43.8" -> "ICS 213"',
      stick_files.kind_word({'form': 'ICS 206 vers 14.1'}) == 'ICS 206' and stick_files.kind_word({'form': 'ICS 213  v.43.8'}) == 'ICS 213')
check('a form with no number says "no number"', stick_files.number_shown({'number': None}) == 'no number'
      and stick_files.subject({'kind': 'agency', 'form': 'ICS 213'}, False).startswith('no number ICS 213'))
check('the To: an address box first, else who it is addressed to; Express placeholders ignored',
      stick_files.form_to(json.dumps({'MsgTo': '{MsgTo}', 'To': 'Incident Commander'})) == 'Incident Commander'
      and stick_files.form_to(json.dumps({'Mailthisto': 'W6ABC'})) == 'W6ABC' and stick_files.form_to('not json') == ''
      and stick_files.form_to(json.dumps({'MsgTo': 'FORMSERVER', 'To': 'EOC Planning'})) == 'EOC Planning')
f309 = stick_files.form309_fields([{'time': '', 'from': 'KJ6TTN', 'to': 'W6ABC', 'subject': 'x'}], {'task_name': 'T'}, 1, 2)
check('one 309 page as the real form\'s boxes (30 rows)', f309['To1'] == 'W6ABC' and f309['Sub30'] == '' and f309['Page'] == '1 of 2'
      and f309['TaskName'] == 'T' and len([k for k in f309 if k.startswith('Sub')]) == 30)

print('\n--- one kind of stick: approved, named KJ6TTN-1 ---')
os.makedirs(os.path.join(STICKS, 'AAAA-1111'))
put(os.path.join(PORTS, 'AAAA-1111.json'), {'uuid': 'AAAA-1111', 'key': '0000:01:00.0|usb3|2', 'devpath': '2', 'hub': None})
helper.once()
html = general()
check('a new stick: two plainly named choices (2026-10-29), no CARRY/KEEP words', 'Message Transfer USB: goes to the radio operator' in html
      and 'Server Message Backup USB: stays in this server' in html and 'CARRY stick' not in html and 'KEEP stick' not in html)
r = client.post('/manager/handoff/approve', data={'uuid': 'AAAA-1111'})
check('approving says naming takes under 30 seconds, and goes back to the sticks', '#usbsticks' in r.headers['Location']
      and any('under 30 seconds' in m for m in flashes()))
with app.app_context():
    pend = handoff_view.pending(0, [])
check('while the helper has not picked it up, the card says "Setting up the stick, usually a few seconds"',
      any(p['text'] == 'Setting up the stick' for p in pend), pend)
helper.once()
check('named QTH-1 (the last part of the server name kj6ttn-qth, just numbered)', tag('AAAA-1111')['label'] == 'QTH-1' and tag('AAAA-1111')['role'] == 'carry', tag('AAAA-1111'))
check('the host is asked for the name', {'uuid': 'AAAA-1111', 'label': 'QTH-1'} in label_req().get('items', []), label_req())
with app.app_context():
    pend = handoff_view.pending(0, [])
check('naming shows its own wait: "Naming the stick ... under 30 seconds"', any('Naming the stick' in p['text'] and '30 seconds' in p['usual'] for p in pend), pend)
html = general()
check('and the stick itself says "being named: don\'t pull", never "OK to pull" meanwhile', "being named: don't pull" in html
      and 'OK to pull' not in html)
with app.app_context():                      # the host names it (no host in the test): its request is picked up
    os.remove(os.path.join(manager_settings.data_folder(), 'usb', 'label.json'))
client.post('/manager/usb/port', data={'key': '0000:01:00.0|usb3|2', 'spot': 'g1-top'})

print('\n--- a stick named before 28 Oct (KJ6TTN-C7) gets its new name when plugged in ---')
with app.app_context():
    ours = usb_sticks.identity()['server_id']
os.makedirs(os.path.join(STICKS, 'CCCC-0007'))
put(os.path.join(STICKS, 'CCCC-0007', '.kj6ttn-handoff'), {'number': 7, 'role': 'carry', 'role_number': 7, 'label': 'KJ6TTN-C7',
                                                           'server_id': ours, 'server': 'KJ6TTN'})
helper.once()
check('renamed QTH-7 on the stick (old C name and old short name), the old name kept in the tag', tag('CCCC-0007')['label'] == 'QTH-7'
      and tag('CCCC-0007')['renamed_from'] == 'KJ6TTN-C7', tag('CCCC-0007'))
check('and the host is asked to put the new name on it', {'uuid': 'CCCC-0007', 'label': 'QTH-7'} in label_req().get('items', []))
shutil.rmtree(os.path.join(STICKS, 'CCCC-0007'))
helper.once()

print('\n--- sending by Pat: nothing on the stick unless its safety copy is on ---')
file_message(name='Maria Gonzalez', message_text='Safe at the shelter.', signature='Jose Gonzalez')
s1 = last_record()['seq']
rec = last_record().get('record') or last_record()
check('This site: the radiogram\'s OP NOTE says FROM RANCHO SIMI PARK SHELTER', rec['addressee']['op_note'] == 'FROM RANCHO SIMI PARK SHELTER', rec['addressee'])
check('and its place is the 25-letter location', rec['origin']['place'] == 'SIMI VALLEY CA', rec['origin'])
d = agency_form({'Templateversion': 'ICS 213 vers 43.8', 'To': 'Incident Commander', 'Subjectline': 'Need cots'})
s2 = d.get('seq')
passes(3)
copy_top = os.path.join(STICKS, 'AAAA-1111', 'KJ6TTN-messages')
check('review 2026-10-28: without the safety copy, a stick for the radio operator gets no copy (no "Waiting to send" to send twice)',
      not os.path.exists(copy_top))
client.post('/manager/usb/safety', data={'uuid': 'AAAA-1111', 'safety': 'on'})
passes(3)
files = [n for r_, _d, ns in os.walk(copy_top) for n in ns if n.endswith('.txt') and n[:5].isdigit()]
check('with its safety copy on, KJ6TTN-1 holds the copy of both messages', len(files) == 2, files)
with app.app_context():
    c = usb_copy.status()
check('the copy card lists the stick', [k['uuid'] for k in c['sticks']] == ['AAAA-1111'], c['sticks'])
check('its copy README says not to send from it', 'SAFETY COPY ONLY: do NOT send' in open(os.path.join(copy_top, 'README.txt'), encoding='utf-8').read())
client.post('/manager/usb/safety', data={'uuid': 'AAAA-1111'})
flashes()
html = general()
check('the card shows the full copy on this server, with the zip and the whole event ICS-309 icons',
      'Full copy on this server' in html and '/manager/usb/full-copy.zip' in html and '/manager/usb/event309/1/form' in html
      and '/manager/usb/event309-1.txt' in html and 'bi-printer' in html)

print('\n--- switching to USB stick warns first, with the count ---')
r = client.post('/manager/handoff/settings', data={'enabled': 'on'})
with app.app_context():
    on = handoff_view.enabled()
fl = flashes()
check('not switched: "1 message waiting would also be written to the USB stick", and says if it is already in Pat\'s outbox', not on
      and any('1 message waiting would also be written to the USB stick' in m for m in fl), fl)
check('the card offers the tick box with the count', 'Yes, these 1 go to the stick' in general() or 'name="ok_waiting" value="1"' in general())
client.post('/manager/handoff/settings', data={'enabled': 'on', 'ok_waiting': '1'})
with app.app_context():
    check('with the box ticked it switches', handoff_view.enabled())

print('\n--- sending by stick: the To from inside the form, live "writing", then OK to pull ---')
process()
ag = [x for x in spool().values() if x.get('kind') == 'agency']
check('the served-agency form goes with its To read from inside the form', ag and ag[0]['send_to'] == 'Incident Commander', ag)
with app.app_context():
    n = usb_sticks.writing_now()
check('before the helper has written it, the card counts it as being written (live, not the helper\'s last count)', n >= 1, n)
html = general()
check('so the stick says "writing: don\'t pull", not "OK to pull"', "writing 1: don't pull" in html or "writing: don't pull" in html)
passes(3)
html = general()
check('once written: OK to pull', '</i> OK to pull</span>' in html, '')
with app.app_context():
    trips = usb_sticks.trips()
tid = trips[0]['id']
check('the trip is on QTH-1', trips[0]['label'] == 'QTH-1', trips)
check('the helper leaves the copy off the stick while sending by stick (safety copy off)',
      'AAAA-1111' not in [s['uuid'] for s in helper.copy_sticks()])
with app.app_context():
    c = usb_copy.status()
check('the copy card warns (amber) that no Server Message Backup USB is in (2026-10-29), and a transfer stick is not a copy stick',
      c['level'] == 'yellow' and 'No Server Message Backup USB' in c['text'] and c['sticks'] == [], c)

print('\n--- the ICS-309 as the real Winlink form, with view / download / print ---')
html = general()
check('the trip has the three icons, View opening the real form', '/manager/usb/trip/%s/309/1/form' % tid in html
      and '/manager/usb/trip/%s/309-1.txt' % tid in html and 'print=1' in html)
v = client.get('/manager/usb/trip/%s/309/1/form' % tid)
vt = v.get_data(as_text=True)
check('it opens the Winlink ICS-309 form filled in: task name, the To from the form (13 letters, the form\'s box)',
      v.status_code == 200 and 'RANCHO SIMI PARK SHELTER' in vt and 'Incident Comm' in vt and ('%05d ICS 213' % s2) in vt
      and 'view only' in vt and 'Download for Winlink Express' in vt, vt[:300])
p = client.get('/manager/usb/trip/%s/309/1/form?print=1' % tid).get_data(as_text=True)
check('Print opens it ready to print', 'window.print()' in p)
check('a page that is not there: 404', client.get('/manager/usb/trip/%s/309/2/form' % tid).status_code == 404)
ev = client.get('/manager/usb/event309/1/form').get_data(as_text=True)
check('the whole event\'s ICS-309 opens the same way, with both messages', ('%05d Welfare radiogram' % s1) in ev and ('%05d ICS 213' % s2) in ev)
f = client.get('/manager/usb/event309-1.txt')
lines = f.get_data(as_text=True).split('\n')
check('and downloads as the form\'s Load data (30 rows, then the task line)', f.status_code == 200 and len(lines) == 32
      and 'RANCHO SIMI PARK SHELTER' in lines[30], lines[30:31])

print('\n--- the full copy on this server, as one zip ---')
z = client.get('/manager/usb/full-copy.zip')
zf = zipfile.ZipFile(io.BytesIO(z.get_data()))
names = zf.namelist()
msgs = [n for n in names if re.search(r'/(Waiting to send|Collected|Not sent \(deleted\))/[^/]+/\d{5} - ', n)]
check('it holds every message as its Load-ready file, in its place and day', z.status_code == 200 and len(msgs) == 2, names)
check('the whole event ICS-309, the times list and a README', any(n.endswith('ICS-309/ICS-309 page 1 of 1.txt') for n in names)
      and any(n.endswith('Message times.csv') for n in names) and any(n.endswith('README.txt') for n in names), names)
pub = [n for n in msgs if 'Welfare' in n or 'RRI' in n]
check('a message file is the form\'s own Save data', pub and '"Sig"' in zf.read(pub[0]).decode('utf-8'))
with client.session_transaction() as s:
    s['role'] = 'guest'
check('only an admin or operator may download it', client.get('/manager/usb/full-copy.zip').status_code == 403)
with client.session_transaction() as s:
    s['role'] = 'admin'

print('\n--- also keep a safety copy on this stick ---')
r = client.post('/manager/usb/safety', data={'uuid': 'AAAA-1111', 'safety': 'on'})
check('an admin switches it on for the stick', any('Safety copy on this stick: on' in m for m in flashes()))
check('the helper now copies to it while sending by stick', 'AAAA-1111' in [s['uuid'] for s in helper.copy_sticks()])
with app.app_context():
    c = usb_copy.status()
check('and the copy card lists it again', [k['uuid'] for k in c['sticks']] == ['AAAA-1111'], c['sticks'])
client.post('/manager/usb/safety', data={'uuid': 'AAAA-1111'})
check('switched off again', 'AAAA-1111' not in [s['uuid'] for s in helper.copy_sticks()])
client.post('/manager/handoff/approve', data={'uuid': 'AAAA-1111'})
with app.app_context():
    check('approving again (or a double click) does not touch the safety choice', usb_sticks.safety_map().get('AAAA-1111') is False)
with client.session_transaction() as s:
    s['role'] = 'operator'
client.post('/manager/handoff/approve', data={'uuid': 'AAAA-1111', 'safety_choice': '1', 'safety': 'on'})
with app.app_context():
    check('an operator cannot set the safety copy (admin only)', usb_sticks.safety_map().get('AAAA-1111') is False)
with client.session_transaction() as s:
    s['role'] = 'admin'
flashes()

print('\n--- This site: location 25 letters and spaces, site name, not asked at install ---')
with app.app_context():
    v, prob = manager_settings.clean_place('Simi Valley, CA 93063')
    check('punctuation and digits are taken out (the radiogram\'s place box)', v == 'SIMI VALLEY CA' and not prob, v)
    v, prob = manager_settings.clean_place('Rancho Santa Margarita California')
    check('more than 25 is refused, saying why', not v and '25' in prob, prob)
    v, prob = manager_settings.clean_site_name('Rancho Simi Park Shelter, Building 2 (gym)')
    check('a site name over 30 is refused', not v and '30' in prob)
check('the OP NOTE: the sender\'s delivery note first, then the site', delivery_note.with_site('TEXT PREFERRED', 'RSP SHELTER')
      == 'TEXT PREFERRED X FROM RSP SHELTER')
long_note = 'HEARING IMPAIRED TEXT OR EMAIL ONLY'
check('if both do not fit in 70, the delivery note wins', delivery_note.with_site(long_note, 'RANCHO SIMI PARK SHELTER BLDG 2') == long_note)
html = general()
pc = html[html.index('id="patCard"'):html.index('id="handoff"')]
check('General: This site (location, site name), then Send messages by, then Winlink (Pat) with the call sign and tactical call (2026-10-29)',
      html.index('id="stationCard"') < html.index('id="sendBy"') < html.index('id="patCard"') < html.index('id="handoff"')
      and 'name="site_name"' in html and 'maxlength="25"' in html and 'name="station_call"' in pc and 'name="tactical_call"' in pc
      and 'name="station_call"' not in html[html.index('id="stationCard"'):html.index('id="sendBy"')])
r = client.post('/manager', data={'section': 'station', 'station_call': '', 'origin_place': 'Ventura, CA', 'site_name': 'Fairgrounds'})
with app.app_context():
    st = manager_settings.load()
check('saving from the block keeps location and site name', st['origin_place'] == 'VENTURA CA' and st['site_name'] == 'FAIRGROUNDS', st)
setup = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'setup', 'setup.sh'), encoding='utf-8').read()
check('the installer no longer asks for the location', 'Place of origin, city and state' not in setup and 'set_env STATION_PLACE' not in setup)

print('\n--- no location yet: a red banner, and the public form says "Not open yet" ---')
app.config['RRI_ORIGIN_PLACE'] = ''
with app.app_context():
    manager_settings.save({'origin_place': ''})
html = client.get('/manager').get_data(as_text=True)
gen = pane(html, 'general')
check('General starts with "This site" in red: "Location not set"', gen.index('id="stationCard"') < gen.index('id="handoff"')
      and 'border-danger" id="stationCard"' in gen and 'Location not set' in gen)
wt = pane(client.get('/manager?tab=waiting').get_data(as_text=True), 'waiting')
check('and the red problems box on Waiting to Send links to it', 'location before the public can send messages' in wt
      and '#stationCard' in wt)
pg = client.get('/send')
check('the public form says "Not open yet: this station hasn\'t set its location"', 'Not open yet' in pg.get_data(as_text=True)
      and "hasn't set its location" in pg.get_data(as_text=True))
check('and a Send is refused plainly (503), not failed', client.post('/send', data={'name': 'x'}).status_code == 503)
with app.app_context():
    manager_settings.save({'origin_place': 'Simi Valley CA'})
check('once set, the form is open again', 'Not open yet' not in client.get('/send').get_data(as_text=True))

print('\n--- cards that refresh themselves and say how long ---')
html = general()
check('the USB card refreshes itself (data-refresh) and says so', 'data-refresh="handoff"' in html and 'Updates itself every' in html)
check('the Manager page has the refresh script', "/manager/card/CARDNAME" in client.get('/manager').get_data(as_text=True))
c1 = client.get('/manager/card/handoff')
check('one card at a time: /manager/card/handoff is just that card', c1.status_code == 200 and c1.get_data(as_text=True).lstrip().startswith(('{#', '<div'))
      and 'id="handoff"' in c1.get_data(as_text=True) and '<html' not in c1.get_data(as_text=True) and c1.headers['Cache-Control'] == 'no-store')
check('no other card names', client.get('/manager/card/../app').status_code == 404 and client.get('/manager/card/nope').status_code == 404)
with app.app_context():
    tf = tamper_view.folder()
    os.makedirs(tf, exist_ok=True)
    put(os.path.join(tf, 'status.json'), {'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'count': 1,
                                          'changed': ['app.py'], 'added': [], 'removed': []})
    put(os.path.join(tf, 'accept.json'), {'why': 'x'})
t = client.get('/manager/card/tamper').get_data(as_text=True)
check('tamper: while an Accept waits, every 10 s with "within 5 minutes"', 'data-refresh-every="10"' in t and 'within 5 minutes' in t
      and 'kj-working' in t)
with app.app_context():
    ef = eventlog_view.folder()
    os.makedirs(ef, exist_ok=True)
    put(os.path.join(ef, 'status.json'), {'updated_epoch': time.time(), 'updated': '2026-10-28T10:00:00', 'recording': True,
                                          'started': '2026-10-28 09:00', 'until': '2026-10-28 17:00'})
    put(os.path.join(ef, 'request.json'), {'action': 'stop'})
e = client.get('/manager/card/eventlog').get_data(as_text=True)
check('event recorder: stopping shows the moving line with how long, and why the buttons are grey', 'data-refresh-every="10"' in e
      and 'Stopping and making the report' in e and 'within a minute' in e and 'The buttons come back' in e)
os.remove(os.path.join(ef, 'request.json'))
e = client.get('/manager/card/eventlog').get_data(as_text=True)
check('while recording, every 30 s', 'data-refresh-every="30"' in e and 'kj-working' not in e)
n = client.get('/manager/card/noaa').get_data(as_text=True)
check('NOAA: the dimmed section says why ("Not in use now: the sound comes from ...")', 'data-refresh="noaa"' in n
      and 'Not in use now: the sound comes from the internet stream' in n and "form.querySelector('input[name=\"source\"]:checked')" in n)
# 28 Oct evening : the whole-event ICS-309 carries this station's call sign as Operator Name and Station ID;
# a trip's stays empty for the radio operator to fill in.
import stick_files as _sf
with app.test_request_context():
    _items, _rows, _hdr = usb_sticks.event_rows()
    _call = rri_batch.station_call()
_f = _sf.form309_fields(_sf.pages(_rows)[0] if _sf.pages(_rows) else [], _hdr)
print('     (station call in this test: %r)' % _call)
check('whole-event ICS-309: Operator Name and Station ID = the station call sign (empty if NOCALL)',
      (_f['OpName'] == _f['OperId'] == _call) if _call != rri_batch.NO_CALL else (_f['OpName'] == _f['OperId'] == ''))
_tail = _sf.ics309_save([], _hdr).strip('\n').split('\n')[-1].split('\t')
check('...and in the Save data (Load in Winlink Express)', _tail[4] == _f['OpName'] and _tail[5] == _f['OperId'])
check('a trip ICS-309 still leaves them for the radio operator', _sf.form309_fields([], {'task_name': 'x'})['OpName'] == '')
# 28 Oct evening : 7 pages x 3 icons was a confusing row; now one page picker and three worded buttons.
_pages = app.jinja_env.globals['usb_event309_pages']
app.jinja_env.globals['usb_event309_pages'] = lambda: 7
h7 = client.get('/manager/card/usbcopy').get_data(as_text=True)   # own card since 2026-10-29
app.jinja_env.globals['usb_event309_pages'] = _pages
blk = h7[h7.find('id="ev309"'):][:3000]
check('whole-event ICS-309: one page picker (Page 1 of 7 ... Page 7 of 7) and View / Download / Print once each',
      blk.count('<option') == 7 and 'Page 7 of 7' in blk and blk.count('> View</a>') == 1 and blk.count('> Download</a>') == 1
      and blk.count('> Print</a>') == 1 and 'p2</span>' not in h7)
check('the picker points the buttons at the chosen page, and keeps it when the card updates itself', "replace('/1/', '/' + n + '/')" in blk
      and "replace('-1.txt', '-' + n + '.txt')" in blk and 'data-no-dirty' in blk and 'window.kjEv309Apply();' in blk
      and 'data-u="/manager/usb/event309/1/form"' in blk.replace('/forms', ''))
h1 = client.get('/manager/card/usbcopy').get_data(as_text=True)
check('one page only: no picker', 'id="ev309Page"' not in h1 and '> View</a>' in h1)
with client.session_transaction() as s:
    s.clear()
check('a card needs a sign-in', client.get('/manager/card/handoff').status_code == 401)

print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
