"""Wi-Fi signs: read the Wi-Fi names from UniFi (24 Nov 2026), against a fake controller on https.

    python3 tests/test_unifi_read_20261124.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # posts bare forms (csrf_guard.py is tested on its own)
import http.server
import json
import os
import ssl
import stat
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import wifi_signs  # noqa: E402
import unifi_read  # noqa: E402

WIFI_PASSWORD = 'very-secret-wifi-pass'
ACCOUNT_PASSWORD = 'view-only-pw-123'
API_KEY = 'fake-api-key-abc'

calls = []
state = {'mode': 'unifios', 'names': ['KJ6TTN Info', 'KJ6TTN Ops', 'Hidden One', 'Off One']}


def _wlan():
    rows = []
    for n in state['names']:
        rows.append({'name': n, 'enabled': n != 'Off One', 'hide_ssid': n == 'Hidden One',
                     'security': 'wpapsk' if 'Ops' in n else 'open', 'x_passphrase': WIFI_PASSWORD})
    return {'meta': {'rc': 'ok'}, 'data': rows}


class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body=None, headers=None):
        raw = json.dumps(body if body is not None else {}).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _signed_in(self):
        return 'TOKEN=abc' in (self.headers.get('Cookie') or '')

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n) or b'{}')
        calls.append(('POST', self.path))
        ok = body.get('username') == 'viewer' and body.get('password') == ACCOUNT_PASSWORD
        if self.path == '/api/auth/login':
            if state['mode'] != 'unifios':
                return self._send(404)
            return self._send(200 if ok else 401, {}, {'Set-Cookie': 'TOKEN=abc; Path=/; Secure; HttpOnly',
                                                       'X-CSRF-Token': 'csrf1'} if ok else {})
        if self.path == '/api/login':
            if state['mode'] != 'classic':
                return self._send(404)
            return self._send(200 if ok else 400, {}, {'Set-Cookie': 'TOKEN=abc; Path=/'} if ok else {})
        if self.path in ('/api/auth/logout', '/api/logout'):
            return self._send(200)
        if self.path == '/redirect':
            return self._send(302, {}, {'Location': 'https://example.com/'})
        self._send(404)

    def do_GET(self):
        calls.append(('GET', self.path))
        p = self.path
        if state['mode'] == 'key':
            if self.headers.get('X-API-KEY') != API_KEY:
                return self._send(401)
            if p == '/proxy/network/integration/v1/sites':
                return self._send(200, {'data': [{'id': 'site-1', 'internalReference': 'default', 'name': 'Default'}]})
            if p == '/proxy/network/integration/v1/sites/site-1/wifi/broadcasts':
                return self._send(200, {'data': [
                    {'name': n, 'enabled': n != 'Off One', 'hideName': n == 'Hidden One',
                     'securityConfiguration': {'type': 'WPA2_PERSONAL' if 'Ops' in n else 'OPEN',
                                               'passphrase': WIFI_PASSWORD}} for n in state['names']]})
            return self._send(404)
        prefix = '/proxy/network' if state['mode'] == 'unifios' else ''
        if not self._signed_in():
            return self._send(401)
        if p == prefix + '/api/self/sites':
            return self._send(200, {'data': [{'name': 'default', 'desc': 'Default'}]})
        if p == prefix + '/api/s/default/rest/wlanconf':
            return self._send(200, _wlan())
        self._send(404)


tmp = tempfile.mkdtemp()


def make_cert(tag):
    key, crt = os.path.join(tmp, tag + '.key'), os.path.join(tmp, tag + '.crt')
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', crt,
                    '-days', '2', '-subj', '/CN=unifi.test'], check=True, capture_output=True)
    return crt, key


def serve(tag):
    crt, key = make_cert(tag)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fake)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.handle_error = lambda *a: None   # the fingerprint look hangs up at once
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


def cfg_path():
    with app.app_context():
        return unifi_read._path()


def cfg():
    with app.app_context():
        return unifi_read.load()


os.environ.pop('KIT_WIFI_NAME', None)
with app.app_context():
    for f in (wifi_signs._path(), unifi_read._path()):
        if os.path.exists(f):
            os.remove(f)

print('\n--- only an address on this network ---')
for bad, why in [('http://192.168.1.1', 'https only'), ('https://8.8.8.8', 'a public address'),
                 ('https://127.0.0.1', 'this server itself'), ('https://192.168.1.1/x', 'a path'),
                 ('https://u:p@192.168.1.1', 'a user name in the address'), ('https://example.com', 'an internet name')]:
    try:
        unifi_read.check_address(bad)
        check('refused: ' + why, False)
    except unifi_read.Problem:
        check('refused: ' + why, True)
check('a local address is taken', unifi_read.check_address('192.168.1.1')[2] == 'https://192.168.1.1')
check('a port is kept', unifi_read.check_address('https://10.0.0.2:8443')[2] == 'https://10.0.0.2:8443')

unifi_read._allow_loopback = True
srv = serve('a')
addr = 'https://127.0.0.1:%d' % srv.server_address[1]

print('\n--- the card ---')
login('operator')
check('an operator does not see the UniFi set-up', 'Read the Wi-Fi names from UniFi' not in page())
check('an operator cannot post to it', client.post('/manager/wifi-signs/unifi', data={'address': addr}).status_code == 302
      and not os.path.exists(cfg_path()))
login('admin')
html = page()
check('an admin sees it', 'Read the Wi-Fi names from UniFi' in html)
check('it says it only reads the names', 'This only reads the names.' in html and 'then press Look again' in html)
check('it says to make a new View Only account', 'new View Only' in html)
os.environ['KIT_WIFI_NAME'] = 'PiOwn'
check('a Pi with its own Wi-Fi: not shown', 'Read the Wi-Fi names from UniFi' not in page())
os.environ.pop('KIT_WIFI_NAME', None)

print('\n--- set up, then trust the certificate once ---')
r = client.post('/manager/wifi-signs/unifi', data={'address': addr, 'how': 'account', 'username': 'viewer',
                                                    'password': ACCOUNT_PASSWORD})
c = cfg()
check('saved, not trusted yet', r.status_code == 302 and c.get('address') == addr and not c.get('trusted'))
check('nothing read before trusting', not c.get('found') and not any(x[1].startswith('/api') for x in calls))
fp = c.get('new_fingerprint', '')
check('a SHA-256 fingerprint to compare', len(fp) == 95 and fp.count(':') == 31)
html = page()
check('the card shows the fingerprint and Trust', fp in html and 'Trust this controller' in html)
check('the password is never on the page', ACCOUNT_PASSWORD not in html)
mode = stat.S_IMODE(os.stat(cfg_path()).st_mode)
check('the settings file is private (0600)', mode == 0o600)
check('a wrong fingerprint is not trusted',
      client.post('/manager/wifi-signs/unifi/trust', data={'fingerprint': 'AA:BB'}).status_code == 302
      and not cfg().get('trusted'))
calls.clear()
client.post('/manager/wifi-signs/unifi/trust', data={'fingerprint': fp})
c = cfg()
check('trusted and read', c.get('trusted') and [f['name'] for f in c.get('found')] == state['names'])
check('only GETs besides signing in and out', all(m == 'GET' or p in ('/api/auth/login', '/api/auth/logout')
                                                  for m, p in calls))
check('signed out after reading', calls and calls[-1] == ('POST', '/api/auth/logout'))
raw = open(cfg_path()).read()
check('the Wi-Fi password from UniFi is never kept', WIFI_PASSWORD not in raw)
html = page()
check('the Wi-Fi password is never shown', WIFI_PASSWORD not in html and ACCOUNT_PASSWORD not in html)
check('offers the broadcast names', 'Found on UniFi and not in your list yet' in html and 'value="KJ6TTN Info"' in html)
check('hidden and turned-off ones listed, not offered', 'Hidden One (hidden)' in html and 'Off One (off)' in html
      and 'value="Hidden One"' not in html)
check('a password Wi-Fi is guessed as the operators\' one',
      '<option value="ops" selected>' in html.split('value="KJ6TTN Ops"')[1].split('</select>')[0])

print('\n--- add them to the list ---')
client.post('/manager/wifi-signs/unifi/add', data={'add0': 'KJ6TTN Info', 'kind0': 'info',
                                                  'add1': 'KJ6TTN Ops', 'kind1': 'ops', 'add2': 'Hidden One',
                                                  'kind2': 'info'})
with app.app_context():
    names = [n['name'] for n in wifi_signs.networks()]
check('the two broadcast names are in the list', names == ['KJ6TTN Info', 'KJ6TTN Ops'])
check('a hidden name sent by hand is not added', 'Hidden One' not in names)
check('nothing left to offer', 'already in your list' in page())

print('\n--- renamed in UniFi: yellow warning on the card and in System problems ---')
state['names'] = ['KJ6TTN Shelter Info', 'KJ6TTN Ops']
client.post('/manager/wifi-signs/unifi/look')
html = page()
check('the card says what changed', 'UniFi now calls it KJ6TTN Shelter Info; your signs say KJ6TTN Info' in html)
with app.test_request_context():
    import system_status
    probs = [p for p in system_status.problems() if p['short'] == 'Wi-Fi signs']
check('System problems has it (yellow)', probs and probs[0]['level'] == 'yellow')
check('one press puts the new name in the list', 'Use KJ6TTN Shelter Info in the list' in html)
client.post('/manager/wifi-signs/unifi/add', data={'old0': 'KJ6TTN Info', 'new0': 'KJ6TTN Shelter Info'})
with app.app_context():
    nets = wifi_signs.networks()
check('renamed in place, kind kept', nets[0] == {'name': 'KJ6TTN Shelter Info', 'kind': 'info', 'from': 'saved'})
check('the warning is gone', 'UniFi now calls it' not in page())

print('\n--- the daily check ---')
calls.clear()
unifi_read.daily(app)
check('not again within a day', not calls)
c = cfg()
c['checked_at'] = '2026-01-01T00:00:00Z'
with app.app_context():
    unifi_read.save(c)
unifi_read.daily(app)
check('after a day it reads again', any(p.endswith('/rest/wlanconf') for _, p in calls))

print('\n--- the password stays when the form is saved without one ---')
client.post('/manager/wifi-signs/unifi', data={'address': addr, 'how': 'account', 'username': 'viewer'})
check('kept, still trusted (same address)', cfg().get('password') == ACCOUNT_PASSWORD and cfg().get('trusted'))
client.post('/manager/wifi-signs/unifi', data={'address': addr, 'how': 'account', 'username': 'viewer',
                                               'password': 'wrong'})
check('a refused account says so plainly', 'refused' in cfg().get('error', ''))
client.post('/manager/wifi-signs/unifi', data={'address': addr, 'how': 'account', 'username': 'viewer',
                                               'password': ACCOUNT_PASSWORD})
check('and works again with the right one', not cfg().get('error'))

print('\n--- an older stand-alone controller ---')
state['mode'] = 'classic'
calls.clear()
client.post('/manager/wifi-signs/unifi/look')
check('read through /api/login', ('POST', '/api/login') in calls and cfg().get('found') and not cfg().get('error'))
check('signed out with /api/logout', calls[-1] == ('POST', '/api/logout'))

print('\n--- an API key ---')
state['mode'] = 'key'
client.post('/manager/wifi-signs/unifi', data={'address': addr, 'how': 'key', 'api_key': API_KEY})
c = cfg()
check('read with the key', c.get('found') and not c.get('error') and 'password' not in c)
check('its Wi-Fi password dropped too', WIFI_PASSWORD not in open(cfg_path()).read())
check('the key is never on the page', API_KEY not in page())

print('\n--- a changed certificate stops the reads ---')
srv.shutdown()
srv.server_close()
port = int(addr.rsplit(':', 1)[1])
crt, key = make_cert('b')
srv2 = http.server.ThreadingHTTPServer(('127.0.0.1', port), Fake)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(crt, key)
srv2.socket = ctx.wrap_socket(srv2.socket, server_side=True)
srv2.handle_error = lambda *a: None     # we hang up on it at once: that is the point
threading.Thread(target=srv2.serve_forever, daemon=True).start()
calls.clear()
client.post('/manager/wifi-signs/unifi/look')
c = cfg()
check('Certificate changed, and the key was not sent', c.get('error', '').startswith('Certificate changed')
      and not calls)
check('the old names are kept until trusted again', c.get('found'))
with app.test_request_context():
    probs = [p for p in system_status.problems() if p['short'] == 'Wi-Fi signs']
check('System problems says so', probs and 'different certificate' in probs[0]['text'])

print('\n--- remove ---')
client.post('/manager/wifi-signs/unifi/remove')
check('the settings and the secret are gone', not os.path.exists(cfg_path()))
with app.app_context():
    check('the Wi-Fi list is unchanged', [n['name'] for n in wifi_signs.networks()] == ['KJ6TTN Shelter Info', 'KJ6TTN Ops'])

print('\n--- no redirects followed ---')
check('the reader never follows a redirect', 'HTTPSConnection' in open(unifi_read.__file__).read()
      and 'urlopen' not in open(unifi_read.__file__).read())

srv2.shutdown()
unifi_read._allow_loopback = False
print('\nFAILED: %d' % len(fails) if fails else '\nALL PASSED')
sys.exit(1 if fails else 0)
