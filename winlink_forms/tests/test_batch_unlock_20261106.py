"""Batch locked unless unlocked for testing with a code for this station (6 Nov 2026).

    python3 tests/test_batch_unlock_20261106.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ['BATCHING_TEST'] = 'no'        # a station like Steve's: no server setting
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0], 'test_public_intake.py (set-up)', 'exec'))

HUB = {'code': 'GOOD-CODE-2345', 'state': 'none', 'calls': []}


class FakeHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0)) or b'{}')
        HUB['calls'].append((self.path, self.headers.get('authorization')))
        if self.path == '/api/v1/register':
            return self._send(200, {'ok': True, 'station_id': 'st_0123456789abcdef', 'key': 'k' * 64})
        if self.path == '/api/v1/batch-unlock':
            norm = lambda c: ''.join(ch for ch in (c or '').upper() if ch.isalnum())   # as the real hub does
            if norm(body.get('code')) == norm(HUB['code']):
                HUB['state'] = 'unlocked'
                return self._send(200, {'ok': True, 'batch': 'unlocked'})
            return self._send(403, {'ok': False, 'error': 'code not valid for this station'})
        if self.path == '/api/v1/checkin':
            return self._send(200, {'ok': True, 'next_checkin_hours': 24, 'errors_received': 0, 'batch': HUB['state']})
        return self._send(200, {'ok': True, 'next_checkin_hours': 24})

    def _send(self, code, data):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


hub = ThreadingHTTPServer(('127.0.0.1', 0), FakeHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
os.environ['HUB_URLS'] = 'http://127.0.0.1:%d' % hub.server_port
import batch_unlock  # noqa: E402
import hub_client  # noqa: E402
import kit_kind  # noqa: E402
import manager_settings  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
with app.app_context():
    manager_settings.save({'public_mode': 'single'})


def card():
    h = client.get('/manager?tab=public').get_data(as_text=True)
    i = h.index('id="batchChoice"')
    return h[i:h.index('</div>', h.index('formaction', i) if 'formaction' in h[i:i + 6000] else i)]


print('\n--- locked by default ---')
with app.app_context():
    check('a station with no setting and no code: Batch locked', not kit_kind.batching())
c = client.get('/manager?tab=public').get_data(as_text=True)
check('the card says "For testing only. Not an approved method." up front', 'For testing only. Not an approved method.' in c
      and 'Locked' in c)
check('the Batch choice is greyed out and cannot be chosen', 'id="modeBatch"' in c and 'disabled style="opacity:.6"' in c)
check('the only thing that works: "I have an unlock code"', 'I have an unlock code' in c and 'batch_unlock' not in c.split('I have an unlock code')[0][-200:])
check('no National Traffic System or RRI named on the card', 'NTS hubs' not in c)
r = client.post('/manager', data={'public_mode': 'batch'}, follow_redirects=True)
with app.app_context():
    check('choosing Batch anyway is refused', manager_settings.load().get('public_mode') == 'single')
check('with a plain message', 'Batch is for testing only and is locked on this station.' in r.get_data(as_text=True))

print('\n--- unlocking needs the hub ---')
r = client.post('/manager/batch/unlock', data={'code': 'GOOD-CODE-2345'}, follow_redirects=True)
check('not joined to the hub: told to join first', "isn&#39;t joined to the project&#39;s hub yet" in r.get_data(as_text=True))
client.post('/manager/hub/join', data={'code': 'ABCD-EFGH-JKMN', 'name': 'Steve station', 'channel': 'test'})
with app.app_context():
    check('joined', hub_client.joined())
r = client.post('/manager/batch/unlock', data={'code': 'WRONG-CODE-0000'}, follow_redirects=True)
check('a wrong code: "That code doesn\'t unlock Batch on this station."', "That code doesn&#39;t unlock Batch on this station." in r.get_data(as_text=True)
      or "That code doesn't unlock Batch on this station." in r.get_data(as_text=True))
with app.app_context():
    check('still locked', not kit_kind.batching())
with client.session_transaction() as s:
    s['role'] = 'operator'
client.post('/manager/batch/unlock', data={'code': 'GOOD-CODE-2345'})
with app.app_context():
    check('an operator cannot unlock it', not kit_kind.batching())
with client.session_transaction() as s:
    s['role'] = 'admin'
r = client.post('/manager/batch/unlock', data={'code': 'good code 2345'}, follow_redirects=True)
with app.app_context():
    check('the right code (any case): unlocked', kit_kind.batching())
check('the hub was asked with this station\'s key', any(p == '/api/v1/batch-unlock' and (a or '').startswith('Station st_') for p, a in HUB['calls']))
c = client.get('/manager?tab=public').get_data(as_text=True)
check('card: "Unlocked for testing on this station." and Lock again', 'Unlocked for testing on this station.' in c and 'Lock again' in c)
client.post('/manager', data={'public_mode': 'batch'})
with app.app_context():
    check('Batch can be chosen now', manager_settings.load().get('public_mode') == 'batch')

print('\n--- locking again ---')
r = client.post('/manager/batch/lock', follow_redirects=True)
with app.app_context():
    check('not while Batch is in use', kit_kind.batching())
client.post('/manager', data={'public_mode': 'single'})
client.post('/manager/batch/lock')
with app.app_context():
    check('Lock again locks it', not kit_kind.batching())
client.post('/manager/batch/unlock', data={'code': 'GOOD-CODE-2345'})
HUB['state'] = 'locked'
with app.app_context():
    check('unlocked again', kit_kind.batching())
    hub_client.checkin(app)
    check('the hub said "locked" at the check-in: locked again here', not kit_kind.batching())

print('\n--- the home station and the go box (server setting) ---')
os.environ['BATCHING_TEST'] = 'yes'
with app.app_context():
    check('BATCHING_TEST=yes: unlocked, no code needed', kit_kind.batching() and batch_unlock.by_settings())
c = client.get('/manager?tab=public').get_data(as_text=True)
check('card says it is unlocked in the server\'s settings, no Lock again', "unlocked in this server&#39;s settings" in c
      or "unlocked in this server's settings" in c)

hub.shutdown()
print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
