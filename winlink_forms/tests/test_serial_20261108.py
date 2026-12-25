"""Station serial and the family tree (8 Nov 2026): the serial on the System tab, how the station was installed and the
station it was made from (origin.json from the installer), sent once with a check-in or report, the parent's
affiliation as the starting choice, and a copied card getting its own serial.

    python3 tests/test_serial_20261108.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

GOT = []
EXTRA = {}          # what the pretend hub adds to its next answers


class FakeHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0)) or b'{}')
        GOT.append((self.path, body, self.headers.get('Authorization', '')))
        ans = {'ok': True, 'next_checkin_hours': 24, 'errors_received': 0, 'notices': []}
        if 'origin' in body:
            ans['origin'] = 'saved'
        ans.update(EXTRA)
        raw = json.dumps(ans).encode()
        self.send_response(200)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


hub = ThreadingHTTPServer(('127.0.0.1', 0), FakeHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
os.environ['HUB_URLS'] = 'http://127.0.0.1:%d' % hub.server_port
MID = tempfile.mkdtemp(prefix='machine-id-')
open(os.path.join(MID, 'serial-number'), 'w').write('10000000a1b2c3d4\n')
os.environ['MACHINE_ID_FILES'] = os.path.join(MID, 'serial-number')
import hub_client  # noqa: E402

PARENT = 'in_00112233aabbccdd'


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


def sent(path):
    return [b for p, b, _ in GOT if p == path]


with app.app_context():
    hf = hub_client.folder()
for n in os.listdir(hf):
    p = os.path.join(hf, n)
    __import__("shutil").rmtree(p) if os.path.isdir(p) else os.remove(p)

print('\n--- the installer wrote origin.json: a station made from another with a USB stick ---')
json.dump({'method': 'usb-stick', 'parent': PARENT, 'at': '2026-11-08T09:00:00Z'}, open(os.path.join(hf, 'origin.json'), 'w'))
login()
html = page()
with app.app_context():
    info = hub_client.install_info()
serial = info['install_id']
check('the System tab shows the station serial', 'id="stationSerial"' in html and 'Station serial' in html and serial in html)
check('... with a Copy button', 'id="stationSerialCopy"' in html and 'navigator.clipboard' in html)
check('the serial is the installation ID', re.match(r'^in_[0-9a-f]{16}$', serial) is not None)
check('origin read: method and parent', info.get('method') == 'usb-stick' and info.get('parent') == PARENT)
check('... installed on the day the installer says', info.get('installed_at') == '2026-11-08')
check('the Hub card says how and from which station', 'from a USB install stick' in html and 'made from the station with serial <code>%s</code>' % PARENT in html)
login('operator')
check('an operator sees the serial too (to read it out when asking for help)', serial in page())
login()

print('\n--- not joined: the report says how it was installed, once ---')
with app.app_context():
    hub_client.report(app)
rep = sent('/api/v1/report')[-1]
check('the report carries the origin', rep.get('origin') == {'method': 'usb-stick', 'parent': PARENT, 'at': '2026-11-08T09:00:00Z'})
check('... and a machine fingerprint (a hash, not the serial number)', re.match(r'^mf_[0-9a-f]{24}$', rep['install'].get('machine', '')) is not None
      and '10000000a1b2c3d4' not in json.dumps(rep))
with app.app_context():
    st = hub_client.state()
    st['next_due'] = 0
    hub_client._save(st)
    hub_client.report(app)
check('the next report does not send the origin again', 'origin' not in sent('/api/v1/report')[-1])
with app.app_context():
    fp1 = hub_client.machine_fingerprint()
open(os.path.join(MID, 'serial-number'), 'w').write('0000000000000000\n')
with app.app_context():
    check('a blank or all-zero serial number gives no fingerprint', hub_client.machine_fingerprint() == '')
open(os.path.join(MID, 'serial-number'), 'w').write('10000000a1b2c3d4\n')
with app.app_context():
    check('the same machine gives the same fingerprint', hub_client.machine_fingerprint() == fp1)

print('\n--- the parent\'s affiliation is offered: the sign-up link ---')
EXTRA['parent_contact'] = {'affiliation': 'ARES', 'group': 'Simi ARES'}
with app.app_context():
    hub_client.report(app)
html = page()
check('the card links to the sign-up page with the parent\'s affiliation and group',
      'id="hubSignup"' in html and '/signup?affiliation=ARES&amp;group=Simi+ARES' in html)
check('... and says why', 'affiliation and group of the station this one was made from' in html)
EXTRA.clear()

print('\n--- a copied card: the hub saw this serial on another machine first ---')
EXTRA['install_renew'] = {'old': serial, 'reason': 'copied card'}
with app.app_context():
    hub_client.report(app)
EXTRA.clear()
with app.app_context():
    info2 = hub_client.install_info()
check('a new serial', info2['install_id'] != serial and re.match(r'^in_[0-9a-f]{16}$', info2['install_id']))
check('the old serial is its parent, method copied card', info2.get('parent') == serial and info2.get('method') == 'copied-card')
check('origin.json says so too', json.load(open(os.path.join(hf, 'origin.json'))) ['method'] == 'copied-card')
check('the old files are kept beside the new ones', any(n.startswith('install.json.copied-') for n in os.listdir(hf))
      and any(n.startswith('install.key.copied-') for n in os.listdir(hf)))
check('a new key', open(os.path.join(hf, 'install.key')).read().strip() != '')
html = page()
check('the Hub card says it was a copy and has its own serial', 'id="hubCopied"' in html and serial in html and info2['install_id'] in html)
check('the System tab shows the new serial', 'id="stationSerialText">%s<' % info2['install_id'] in html)
with app.app_context():
    st = hub_client.state()
check('the next report goes soon (not in a day)', float(st.get('next_due', 0)) - __import__('time').time() < 600)
with app.app_context():
    st['next_due'] = 0
    hub_client._save(st)
    hub_client.report(app)
last_path, last, last_auth = GOT[-1]
check('the next report uses the new serial and its new key', info2['install_id'] in last_auth)
check('... and sends the new origin', last.get('origin', {}).get('method') == 'copied-card' and last['origin']['parent'] == serial)
EXTRA['install_renew'] = {'old': serial, 'reason': 'copied card'}
with app.app_context():
    hub_client.report(app)
    check('an old renew for the old serial changes nothing more', hub_client.install_info()['install_id'] == info2['install_id'])
EXTRA.clear()

print('\n--- joined: the contact form starts with the parent\'s affiliation and group ---')
open(os.path.join(hf, 'station.key'), 'w').write('k' * 64)
json.dump({'station_id': 'st_0123456789abcdef', 'name': 'Pi', 'kind': 'pi', 'channel': 'test',
           'joined_at': '2026-11-01T00:00:00Z', 'next_due': 0}, open(os.path.join(hf, 'state.json'), 'w'))
EXTRA['parent_contact'] = {'affiliation': 'Other: Church shelter team', 'group': 'St Rose'}
with app.app_context():
    hub_client.checkin(app)
ci = sent('/api/v1/checkin')[-1]
check('a check-in carries the serial and the fingerprint', ci['install']['id'] == info2['install_id'] and ci['install'].get('machine') == fp1)
html = page()
check('the contact form is open with a note', 'id="hubFromParent"' in html and 'id="hubContact" open' in html)
check('Other is chosen and its text filled in', '<option selected>Other</option>' in html and 'value="Church shelter team"' in html)
check('the group is filled in', 'value="St Rose"' in html)
check('no name or email is filled in from the parent', 'id="ctName" name="name" maxlength="80" class="form-control form-control-sm" value=""' in html)
EXTRA.clear()
with app.app_context():
    st = hub_client.state()
    st['next_due'] = 0
    hub_client._save(st)
    hub_client.checkin(app)
check('the offer goes when the hub stops sending it', 'hubFromParent' not in page())

for n in os.listdir(hf):
    p = os.path.join(hf, n)
    __import__("shutil").rmtree(p) if os.path.isdir(p) else os.remove(p)
if fails:
    print('\n%d FAILED' % len(fails))
    sys.exit(1)
print('\nALL PASSED')
