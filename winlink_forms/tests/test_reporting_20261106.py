"""Every install reports (6 Nov 2026): the installation ID, the three tiers, message stages by message number,
the off switch (stable only) with its donate note, and "Show what's sent".

    python3 tests/test_reporting_20261106.py        (from winlink_forms/)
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

GOT = []


class FakeHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0)) or b'{}')
        GOT.append((self.path, self.headers.get('authorization'), body))
        if self.path == '/api/v1/report':
            return self._send(200, {'ok': True, 'tier': body.get('tier'), 'next_checkin_hours': 24})
        if self.path == '/api/v1/register':
            return self._send(200, {'ok': True, 'station_id': 'st_0123456789abcdef', 'key': 'k' * 64})
        if self.path in ('/api/v1/checkin', '/api/v1/log'):
            return self._send(200, {'ok': True, 'next_checkin_hours': 24, 'errors_received': 0})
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
os.environ['HUB_URLS'] = 'http://127.0.0.1:%d' % hub.server_port
import app as app_module  # noqa: E402
import hub_client  # noqa: E402
import manager_settings  # noqa: E402
import message_log  # noqa: E402

REAL_VERSION = app_module.software_version
VERSION = {'v': '2026.11.1-test'}
app_module.software_version = lambda: VERSION['v']

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
with app.app_context():
    manager_settings.save({'site_name': 'Simi Valley Shelter', 'station_call': 'KJ6TTN', 'tactical_call': 'SIMISH',
                           'origin_place': 'Simi Valley'})
    # Two messages: 445 filed and failed at Pat; 446 filed and collected.  Names and places must never leave.
    message_log.append('filed', seq=445, station='KJ6TTN', place='Simi Valley', precedence='W', from_name='Jane Private',
                       to_name='John Private', to_place='Reno NV')
    message_log.append('pat_failed', seq=445, station='KJ6TTN', detail='Pat said no; call 805-555-1234')
    message_log.append('filed', seq=446, station='KJ6TTN', place='Simi Valley', precedence='R', from_name='Ann Private',
                       to_name='Bob Private', to_place='Fresno CA')
    message_log.append('picked_up', seq=446, who='W6ABC', mid='ABC123DEF456')
    # 447: filed 5 days ago and still waiting: must still reach the hub's messages page
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    message_log.append('filed', at=(_dt.now(_tz.utc) - _td(days=5)).strftime('%Y-%m-%dT%H:%M:%SZ'), seq=447, station='KJ6TTN',
                       place='Simi Valley', precedence='W', from_name='Old Private', to_name='Old Private', to_place='Reno NV')


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


print('\n--- the installation ID ---')
with app.app_context():
    info = hub_client.install_info()
    again = hub_client.install_info()
check('an installation ID is made once and kept', info['install_id'].startswith('in_') and len(info['install_id']) == 19
      and again['install_id'] == info['install_id'], info)
with app.app_context():
    key_path = os.path.join(hub_client.folder(), 'install.key')
check('its key is readable only by the server', oct(os.stat(key_path).st_mode & 0o777) == '0o600')

print('\n--- a TEST release, not joined: full report ---')
GOT.clear()
with app.app_context():
    check('tier is test', hub_client.tier() == 'test')
    hub_client.report(app)
paths = [g[0] for g in GOT]
check('one report sent, no code needed', paths == ['/api/v1/report'], paths)
auth, body = GOT[0][1], GOT[0][2]
check('signed with the installation ID and key', auth.startswith('Install %s:' % info['install_id']), auth)
check('says test, the version, and who the station is', body.get('tier') == 'test' and body.get('version') == '2026.11.1-test'
      and body.get('station', {}).get('call') == 'KJ6TTN', body.get('station'))
check('carries the daily test log', '# Test station log' in body.get('log', ''))
ev = body.get('messages', {}).get('events', [])
stages = sorted((e['msg'], e['stage']) for e in ev)
check('message stages by the station\'s own message number', ('445', 'filed') in stages and ('445', 'post_failed') in stages
      and ('446', 'collected') in stages, stages)
check('a message waiting 5 days is still sent (stuck messages always show)', ('447', 'filed') in stages, stages)
check('the Winlink message ID rides with the collection', any(e.get('winlink_id') == 'ABC123DEF456' for e in ev), ev)
check('form type and precedence on the filed step', any(e['msg'] == '445' and e['stage'] == 'filed' and e.get('precedence') == 'W'
      and e.get('form') == 'Welfare' for e in ev), ev)
raw = json.dumps(body)
check('never names, places in messages, or phone numbers', not any(x in raw for x in ('Jane Private', 'John Private', 'Reno NV',
      'Ann Private', 'Fresno', '805-555-1234', 'W6ABC')), [x for x in ('Jane', 'Reno', '555', 'W6ABC') if x in raw])
t = body.get('messages', {}).get('totals', {})
check('today\'s totals: 2 filed, 1 sent, 1 failed, 2 waiting, 1 stuck over a day', (t.get('filed'), t.get('sent'), t.get('failed'), t.get('waiting'), t.get('stuck'))
      == (2, 1, 1, 2, 1), t)
check('hardware and features included', 'arch' in body.get('hardware', {}) and 'agency_forms' in body.get('features', {}), body.get('features'))

print('\n--- Show what\'s sent ---')
h = client.get('/manager/hub/sent').get_data(as_text=True)
check('shows exactly what went out', 'What this station sends' in h and info['install_id'] not in '' and '2026.11.1-test' in h)
h = page()
check('card shows TEST: reporting, not joined, and no off switch for a test release', 'TEST: reporting, not joined' in h
      and 'Turn reporting off' not in h and 'Test releases always report' in h)
r = client.post('/manager/hub/reporting', data={'reporting': 'off'}, follow_redirects=True)
with app.app_context():
    check('a test release cannot switch reporting off', not hub_client.reporting_off())

print('\n--- a STABLE release: basic report ---')
VERSION['v'] = '2026.11.1'
GOT.clear()
with app.app_context():
    st = hub_client.state()
    st['last_report'] = ''
    hub_client._save(st)
    hub_client.report(app)
body = GOT[0][2]
check('tier stable: no site, call signs, log or message stages', body.get('tier') == 'stable' and 'station' not in body
      and 'log' not in body and 'events' not in body.get('messages', {}), list(body))
check('stable still sends the totals and the problems', 'totals' in body.get('messages', {}) and 'errors' in body)

print('\n--- the off switch (stable only) and the donate note ---')
h = page()
check('stable card has "Turn reporting off"', 'Turn reporting off' in h)
with client.session_transaction() as s:
    s['role'] = 'operator'
client.post('/manager/hub/reporting', data={'reporting': 'off'})
with app.app_context():
    check('an operator cannot switch it off', not hub_client.reporting_off())
with client.session_transaction() as s:
    s['role'] = 'admin'
r = client.post('/manager/hub/reporting', data={'reporting': 'off'}, follow_redirects=True)
t = r.get_data(as_text=True)
check('turning it off shows the friendly donate note (Ko-fi and GitHub Sponsors)', 'No problem: reporting is off' in t and 'ko-fi.com/kj6ttn' in t and 'github.com/sponsors' in t)
GOT.clear()
with app.app_context():
    check('reporting off', hub_client.reporting_off())
    st = hub_client.state()
    st['next_due'] = 0
    hub_client._save(st)
    hub_client.report(app)
check('nothing is sent while off', GOT == [], GOT)
check('the note shows once, not on the next visit', 'No problem: reporting is off' not in page())
client.post('/manager/hub/reporting', data={'reporting': 'on'})
with app.app_context():
    check('back on', not hub_client.reporting_off())

print('\n--- joining: the check-in carries the install and the messages ---')
VERSION['v'] = '2026.11.1-test'
GOT.clear()
client.post('/manager/hub/join', data={'code': 'ABCD-EFGH-JKMN', 'name': 'Simi QTH', 'kind': 'qth', 'channel': 'test'})
ci = [g for g in GOT if g[0] == '/api/v1/checkin']
check('a check-in went out', len(ci) == 1, [g[0] for g in GOT])
b = ci[0][2] if ci else {}
check('it names the installation ID and carries message stages and hardware', b.get('install', {}).get('id') == info['install_id']
      and b.get('messages', {}).get('events') and 'hardware' in b, list(b))
with app.app_context():
    check('tier is now code', hub_client.tier() == 'code')
    st = hub_client.state()
    st['channel'] = 'stable'
    hub_client._save(st)
    check('a joined station can never switch reporting off, even on stable', not hub_client.reporting_off())

# 11 Nov 2026: the station's own system name (passed in read-only), never the container's
import tempfile
_rel = tempfile.NamedTemporaryFile('w', suffix='-os-release', delete=False)
_rel.write('PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\nID=debian\n'); _rel.close()
os.environ['HOST_OS_RELEASE'] = _rel.name
check('the system name goes in the hardware section', hub_client.hardware().get('os') == 'Debian GNU/Linux 13 (trixie)')
os.environ['HOST_OS_RELEASE'] = _rel.name + '.missing'
check('no system file passed in: no system name (not the container\'s own)', 'os' not in hub_client.hardware())
os.environ.pop('HOST_OS_RELEASE', None)

app_module.software_version = REAL_VERSION
hub.shutdown()
print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
