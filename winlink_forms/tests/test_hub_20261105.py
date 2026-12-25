"""The station side of the hub (5 Nov 2026): System > Hub card, join, check-in with who the station is,
the TEST bar, the test log (cleaned), changing channel, leaving, and the backup hub address.

    python3 tests/test_hub_20261105.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

# --- a stand-in hub ---
GOT = []


class FakeHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0)) or b'{}')
        GOT.append((self.path, self.headers.get('authorization'), body))
        if self.path == '/api/v1/register':
            if body.get('code') != 'ABCD-EFGH-JKMN':
                return self._send(403, {'ok': False, 'error': 'code not valid (used, expired or mistyped)'})
            return self._send(200, {'ok': True, 'station_id': 'st_0123456789abcdef', 'key': 'k' * 64})
        if self.path == '/api/v1/checkin':
            return self._send(200, {'ok': True, 'next_checkin_hours': 24, 'errors_received': len(body.get('errors', [])),
                                    'notices': ['Hello from the hub']})
        if self.path == '/api/v1/log':
            return self._send(200, {'ok': True})
        self._send(404, {'ok': False})

    def _send(self, code, data):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


hub = ThreadingHTTPServer(('127.0.0.1', 0), FakeHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
# The first address does not answer (nothing listens on port 9): the backup is used.
os.environ['HUB_URLS'] = 'http://127.0.0.1:9,http://127.0.0.1:%d' % hub.server_port
import hub_client  # noqa: E402
import manager_settings  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
with app.app_context():
    manager_settings.save({'site_name': 'Simi Valley Shelter', 'station_call': 'KJ6TTN', 'tactical_call': 'SIMISH',
                           'origin_place': 'Simi Valley'})


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


print('\n--- before joining ---')
h = page()
check('Hub card is on the System tab, "not joined", with the join form', 'id="hubCard"' in h and 'not joined' in h and 'Join code' in h)
check('no TEST bar before joining', 'testStationBar' not in h)

print('\n--- a wrong code ---')
r = client.post('/manager/hub/join', data={'code': 'NOPE-NOPE-NOPE', 'name': 'QTH', 'kind': 'qth', 'channel': 'test'},
                follow_redirects=True)
check('the hub\'s refusal is shown in plain words', 'Could not join the hub' in r.get_data(as_text=True)
      and 'code not valid' in r.get_data(as_text=True))
with app.app_context():
    check('nothing saved', not hub_client.joined())

print('\n--- joining as a TEST station ---')
GOT.clear()
r = client.post('/manager/hub/join', data={'code': 'abcd-efgh-jkmn', 'name': 'Simi QTH', 'kind': 'qth', 'channel': 'test'},
                follow_redirects=True)
t = r.get_data(as_text=True)
check('joined, and the first check-in went through', 'Joined the hub' in t and 'OK,' in t, t[:300])
with app.app_context():
    st, key_path = hub_client.state(), os.path.join(hub_client.folder(), 'station.key')
check('station ID kept, the hub that answered recorded (the backup)', st.get('station_id') == 'st_0123456789abcdef'
      and st.get('hub_url', '').endswith(str(hub.server_port)), st)
check('the key file is readable only by the server', oct(os.stat(key_path).st_mode & 0o777) == '0o600')
paths = [g[0] for g in GOT]
check('register, then check-in, then the test log', paths == ['/api/v1/register', '/api/v1/checkin', '/api/v1/log'], paths)
ci = GOT[1][2]
check('check-in sends who the station is: site, place, call sign, tactical call',
      (ci.get('station', {}).get('site') or '').upper() == 'SIMI VALLEY SHELTER' and ci['station'].get('call') == 'KJ6TTN'
      and ci['station'].get('tactical') == 'SIMISH' and ci['station'].get('place', '').upper() == 'SIMI VALLEY', ci.get('station'))
check('check-in says TEST, and has version, health and tamper', ci.get('channel') == 'test' and 'version' in ci
      and set(ci.get('health', {})) == {'ok', 'warn', 'fail'} and ci.get('tamper') in ('ok', 'changed', 'unknown', 'off'), ci)
check('check-in carries the station key', GOT[1][1] == 'Station st_0123456789abcdef:' + 'k' * 64)
log = GOT[2][2].get('text', '')
check('the test log names the shelter and call signs', 'SIMI VALLEY SHELTER' in log.upper() and 'KJ6TTN' in log and 'SIMISH' in log, log[:400])

print('\n--- the TEST bar and the card ---')
h = page()
check('TEST bar on Manager pages', 'testStationBar' in h and 'TEST VERSION' in h)
check('card shows Field Test station, the last check-in and the hub\'s notice', 'Field Test station' in h and 'Hello from the hub' in h)
pub = client.get('/').get_data(as_text=True)
with client.session_transaction() as s:
    s.clear()
check('no TEST bar for the public (not signed in)', 'testStationBar' not in client.get('/').get_data(as_text=True))
with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'

print('\n--- the cleaner ---')
c = hub_client.clean('Call 805-555-1234 or +1 (805) 555 1234, mail a.b@example.org; at 2026-11-05 14:03 and 2026-11-05')
check('phone numbers and emails blanked; dates and times kept', '555' not in c and '@' not in c
      and '2026-11-05 14:03' in c and c.count('[number]') == 2 and '[email]' in c, c)

print('\n--- checking in again, changing channel ---')
GOT.clear()
client.post('/manager/hub/checkin')
check('Check in now sends a check-in', [g[0] for g in GOT][:1] == ['/api/v1/checkin'])
client.post('/manager/hub/channel', data={'channel': 'stable'})
with app.app_context():
    check('now a stable station, due at once', hub_client.channel() == 'stable' and hub_client.state().get('next_due') == 0)
check('TEST bar gone', 'testStationBar' not in page())
GOT.clear()
with app.app_context():
    hub_client.checkin(app)
check('a stable station sends no test log', [g[0] for g in GOT] == ['/api/v1/checkin'] and GOT[0][2]['channel'] == 'stable')

print('\n--- the hub cannot be reached ---')
os.environ['HUB_URLS'] = 'http://127.0.0.1:9'
with app.app_context():
    st = hub_client.state()
    st['hub_url'] = 'http://127.0.0.1:9'
    hub_client._save(st)
    st = hub_client.checkin(app)
check('a failed check-in is recorded, tried again in an hour', st.get('last_error') and 'did not answer' in st['last_error']
      and st['next_due'] > __import__('time').time() + 3000, st)

print('\n--- operators cannot change it; leaving needs LEAVE ---')
with client.session_transaction() as s:
    s['role'] = 'operator'
client.post('/manager/hub/channel', data={'channel': 'test'})
with app.app_context():
    check('operator cannot change the channel', hub_client.channel() == 'stable')
with client.session_transaction() as s:
    s['role'] = 'admin'
client.post('/manager/hub/leave', data={'confirm': 'no'})
with app.app_context():
    check('not left without LEAVE', hub_client.joined())
client.post('/manager/hub/leave', data={'confirm': 'leave'})
with app.app_context():
    left = os.listdir(hub_client.folder())
    check('left: no longer joined, old key kept under another name', not hub_client.joined()
          and any(n.startswith('station.key.left-') for n in left), left)

hub.shutdown()
print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
