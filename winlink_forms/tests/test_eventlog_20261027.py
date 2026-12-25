"""Event recorder card (2026-10-27): start / stop / note write request.json for the recorder; the card shows its
status.json and the reports; downloads are checked by name; agency sign-ins see nothing.

    python3 tests/test_eventlog_20261027.py        (from winlink_forms/)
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
import eventlog_view  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'operator'
    s['username'] = 'op1'
with app.app_context():
    E = eventlog_view.folder()
os.makedirs(os.path.join(E, 'reports'), exist_ok=True)
REQ = os.path.join(E, 'request.json')


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


def put(**kw):
    st = {'updated': '2026-10-27T10:30:00', 'updated_epoch': int(time.time()), 'recording': False, 'reports': [],
          'keep': 2}
    st.update(kw)
    json.dump(st, open(os.path.join(E, 'status.json'), 'w'))


def card(h):
    return h.split('id="eventlogCard"')[1].split('id="purgeCard"')[0] if 'id="eventlogCard"' in h else ''


print('--- before the recorder is installed ---')
c = card(page())
check('card shows "Not installed"', 'Not installed' in c)

print('--- off ---')
put()
c = card(page())
check('Off badge and Start with a default end 8 hours on (server clock)', '>Off<' in c and 'Start recording' in c
      and 'value="18:30"' in c, c[:400])

print('--- start ---')
r = client.post('/manager/eventlog/start', data={'until': '19:00'})
q = json.load(open(REQ))
check('start writes the request with who and the end time', r.status_code == 302 and q['action'] == 'start'
      and q['until'] == '19:00' and q['by'] == 'op1', q)
check('card shows it is working, buttons off', 'Working' in card(page()) and 'disabled' in card(page()))
client.post('/manager/eventlog/stop')
check('a second request waits for the first', json.load(open(REQ))['action'] == 'start')
os.remove(REQ)
check('a bad end time is refused', client.post('/manager/eventlog/start', data={'until': '7pm; rm'}) and
      not os.path.exists(REQ))

print('--- recording ---')
put(recording=True, started='2026-10-27 10:31', until='2026-10-27 19:00', by='op1',
    last={'at': '2026-10-27T10:35:05', 'devices': 14, 'requests': 220, 'temp_c': 58.0, 'internet_up': True},
    today={'requests': 900, 'devices_peak': 17, 'devices_peak_at': '10:33'},
    notes=[{'at': '2026-10-27T10:34:00', 'note': 'Generator <b>on</b>', 'by': 'op1'}])
c = card(page())
check('Recording badge, since, end, last minute', 'Recording' in c and '2026-10-27 10:31' in c and '14 devices' in c
      and 'internet up' in c and 'most devices 17' in c, c[:600])
check('notes shown, escaped', 'Generator &lt;b&gt;on&lt;/b&gt;' in c and '<b>on</b>' not in c)
client.post('/manager/eventlog/note', data={'text': '  13.1 V   4 A  '})
q = json.load(open(REQ))
check('note request, spaces tidied', q == dict(q, action='note', text='13.1 V 4 A', by='op1'), q)
os.remove(REQ)
client.post('/manager/eventlog/stop')
check('stop request', json.load(open(REQ))['action'] == 'stop')
os.remove(REQ)

print('--- reports ---')
open(os.path.join(E, 'reports', 'event-20261027-1031.html'), 'w').write('<h1>Event report</h1>')
put(reports=[{'name': 'event-20261027-1031.html', 'bytes': 40960, 'made': '2026-10-27 19:00'},
             {'name': '../../app.py', 'bytes': 1, 'made': 'x'}], stopped='2026-10-27 19:00', stop_reason='reached 19:00')
c = card(page())
check('report listed with open and download; odd names left out', 'event-20261027-1031.html' in c and '40 KB' in c
      and 'download' in c and 'app.py' not in c, c[-900:])
r = client.get('/manager/eventlog/report/event-20261027-1031.html')
check('download works, as a file', r.status_code == 200 and 'attachment' in r.headers.get('Content-Disposition', '')
      and b'Event report' in r.data)
check('open in the browser', 'attachment' not in client.get('/manager/eventlog/report/event-20261027-1031.html?view=1')
      .headers.get('Content-Disposition', ''))
check('other names refused', client.get('/manager/eventlog/report/status.json').status_code == 404
      and client.get('/manager/eventlog/report/event-20261027-9999.html').status_code == 404)

print('--- the recorder stopped reporting ---')
put(updated_epoch=int(time.time()) - 3600)
check('Not reporting', 'Not reporting' in card(page()))

print('--- agency sign-in ---')
with client.session_transaction() as s:
    s['role'] = 'agency'
check('no card for agency sign-ins', 'id="eventlogCard"' not in client.get('/manager?tab=system').get_data(as_text=True))
client.post('/manager/eventlog/start', data={'until': '19:00'})
check('agency cannot start it', not os.path.exists(REQ))
check('agency cannot download', client.get('/manager/eventlog/report/event-20261027-1031.html').status_code == 404)

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
