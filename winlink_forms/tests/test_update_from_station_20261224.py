"""Update from another station (24 Dec 2026, one-pass offline build): no hub, no internet.  The Copy card looks at a
station that runs a newer version; the Updates card offers Update from <station>; the copy helper fetches that
station's signed release file and its programs for this processor and leaves the request the update helper takes.

Against a pretend station on https, with a real copy helper in this process.

    python3 tests/test_update_from_station_20261224.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # posts bare forms (csrf_guard.py is tested on its own)
import http.server
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import copy_view  # noqa: E402
import station_copy as sc  # noqa: E402
import copy_helper  # noqa: E402

CODE = 'ABCDEFGHJKMN'
THEIRS = ['2099.1.1-test']
tmp = tempfile.mkdtemp()
SRC = os.path.join(tmp, 'src')
MB = 1000 * 1000


def put(part, rel, size):
    p = os.path.join(SRC, part, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(os.urandom(min(size, 4096)) * (size // 4096) + os.urandom(size % 4096))


put('recovery-kit', '9-rebuild-this-server/Install_a_new_server/server-files.tar.gz', 300 * 1000)
put('docker-images', 'BUILT.txt', 200)
SCOPE = ['all']
put('library', 'medical/wikipedia_en_medicine_maxi_2026-01.zim', 3 * MB)
put('library', 'medical/mdwiki_en_all_2026-02.zim', 1 * MB)
put('library', 'medical/.shelter-section', 200)
put('library', 'reference/wikipedia_en_all_maxi_2026-01.zim', 9 * MB)
put('library', 'entertainment/gutenberg_en_all_2026-01.zim', 5 * MB)
put('filebrowser', 'Music/song.mp3', 2 * MB)
put('filebrowser', 'Maps/county.pdf', 500 * 1000)
put('recovery-kit', '1-operating-systems/ubuntu.iso', 1 * MB)
put('docker-images', 'forms.tar', 1 * MB)
put('docker-images', 'Raspberry_Pi_arm64/forms.tar', 1 * MB)
put('speech', 'voices/en_US-amy.onnx', 400 * 1000)

hits = []


class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def ok_code(self):
        return self.headers.get('X-Share-Code') == CODE

    def do_GET(self):
        hits.append(self.path)
        if not self.ok_code():
            self.send_response(401)
            self.end_headers()
            return
        from urllib.parse import unquote
        path = unquote(self.path)
        if path == '/forms/share/hello':
            body = json.dumps({'station': 'QTH', 'place': 'Simi Valley', 'expires': '2026-11-27T00:00:00Z',
                               'serial': 'in_test', 'parts': {p: {'present': True} for p in sc.PARTS},
                               'version': THEIRS[0], 'now': '2026-12-24T04:13:00Z',
                               'install_sets': {'pc': True, 'pi': True}, 'scope': SCOPE[0]}).encode()
        elif path.startswith('/forms/share/list/'):
            part = path.rsplit('/', 1)[1]
            lines = ['# kj6ttn share list 1\t%s\n' % part]
            root = os.path.join(SRC, part)
            n = 0
            for cur, _, names in os.walk(root):
                for name in sorted(names):
                    full = os.path.join(cur, name)
                    lines.append('%d\t%d\t%s\n' % (os.path.getsize(full), int(os.path.getmtime(full)),
                                                     os.path.relpath(full, root)))
                    n += 1
            lines.append('# end\t%d\n' % n)
            body = ''.join(lines).encode()
        elif path.startswith('/share/'):
            part, rel = path[len('/share/'):].split('/', 1)
            full = os.path.join(SRC, part, rel)
            data = open(full, 'rb').read()
            rng = self.headers.get('Range')
            if rng:
                start = int(rng.split('=')[1].rstrip('-'))
                self.send_response(206)
                data = data[start:]
            else:
                self.send_response(200)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


key, crt = os.path.join(tmp, 'k.pem'), os.path.join(tmp, 'c.pem')
subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', crt, '-days', '2',
                '-subj', '/CN=station.test'], check=True, capture_output=True)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fake)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(crt, key)
srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
srv.handle_error = lambda *a: None
threading.Thread(target=srv.serve_forever, daemon=True).start()
ADDR = '127.0.0.1:%d' % srv.server_address[1]
sc._allow_loopback = True

DST = os.path.join(tmp, 'dst')
for d in ('library', 'filebrowser', 'recovery-kit', 'models'):
    os.makedirs(os.path.join(DST, d), exist_ok=True)
# already here: the small medical book
os.makedirs(os.path.join(DST, 'library', 'medical'))
shutil.copy(os.path.join(SRC, 'library', 'medical/mdwiki_en_all_2026-02.zim'),
            os.path.join(DST, 'library', 'medical/mdwiki_en_all_2026-02.zim'))

with app.app_context():
    STATE = copy_view.paths().dir
os.environ.update(COPY_STATE_DIR=STATE, COPY_DST_LIBRARY=os.path.join(DST, 'library'),
                  COPY_DST_FILEBROWSER=os.path.join(DST, 'filebrowser'),
                  COPY_DST_RECOVERY=os.path.join(DST, 'recovery-kit'),
                  COPY_DST_SPEECH=os.path.join(DST, 'models'), COPY_MACHINE='x86_64',
                  LIBRARY_STATE_DIR=os.path.join(tmp, 'libstate'))
shutil.rmtree(STATE, ignore_errors=True)
helper = copy_helper.Helper()
helper.room = lambda: {'free': ROOM[0] + 1000, 'reserve': 1000, 'room': ROOM[0]}
ROOM = [100 * MB]


def pump(seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        for req in helper.take_requests():
            helper.handle(req)
        if not helper.busy() and not os.listdir(helper.p.requests):
            return
        time.sleep(0.1)


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def page():
    return client.get('/manager?tab=wiki').get_data(as_text=True)


def card():
    return client.get('/manager/card/copyfrom').get_data(as_text=True)



import update_view  # noqa: E402
import hashlib  # noqa: E402
with open(os.path.join(SRC, 'docker-images', 'SHA256SUMS'), 'w') as f:
    for n in ('forms.tar',):
        f.write('%s  %s\n' % (hashlib.sha256(open(os.path.join(SRC, 'docker-images', n), 'rb').read()).hexdigest(), n))

print('--- look at the other station (it runs a newer version) ---')
login('admin')
client.post('/manager/copy-from/look', data={'address': ADDR, 'code': CODE})
pump()
cat = json.load(open(os.path.join(STATE, 'catalog.json')))
check('the Look kept the other station\'s version and its clock', cat.get('version') == '2099.1.1-test' and cat.get('clock'), cat.get('version'))
html = client.get('/manager?tab=system').get_data(as_text=True)
check('the Updates card offers Update from QTH', 'id="updFromStation"' in html and 'Update from QTH</button>' in html)
check('... saying it is checked against the owner\'s signature with this station\'s own keys', "with this station's own keys" in html)

print('\n--- update from it ---')
client.post('/manager/software-update/from-station')
pump(30)
with app.app_context():
    up = update_view.folder()
fs = os.path.join(up, 'from-station')
check('the signed release file arrived', os.path.getsize(os.path.join(fs, 'server-files.tar.gz')) == 300 * 1000)
check('the programs for this processor arrived (not the Pi\'s)', os.path.isfile(os.path.join(fs, 'images', 'forms.tar'))
      and os.path.isfile(os.path.join(fs, 'images', 'BUILT.txt')) and not os.path.exists(os.path.join(fs, 'images', 'Raspberry_Pi_arm64')))
reqs = [json.load(open(os.path.join(up, 'requests', n))) for n in os.listdir(os.path.join(up, 'requests'))]
check('one request for the update helper, from the station', len(reqs) == 1 and reqs[0].get('source') == 'station'
      and reqs[0].get('version') == '2099.1.1-test', reqs)
state = json.load(open(os.path.join(up, 'from-station.json')))
check('the card says it is being installed', state.get('state') == 'installing', state)
check('the update helper takes a station request and checks its programs were made from those files',
      '"source": *"station"' in open(os.path.join(HERE, '..', '..', 'setup', 'hub-update-steps.sh')).read()
      and 'pi-images-fresh.py check "$IMAGES_DIR"' in open(os.path.join(HERE, '..', '..', 'setup', 'hub-update-steps.sh')).read())

print('\n--- a shelter code (not "Everything"): the programs are not taken ---')
os.remove(os.path.join(up, 'from-station.json'))
for n in os.listdir(os.path.join(up, 'requests')):
    os.remove(os.path.join(up, 'requests', n))
SCOPE[0] = 'shelter'
client.post('/manager/copy-from/look', data={'address': ADDR, 'code': CODE})
pump()
client.post('/manager/software-update/from-station')
pump(30)
st2 = json.load(open(os.path.join(up, 'from-station.json')))
check('refused, saying an Everything code is needed', st2.get('state') == 'error' and 'Everything' in st2.get('error', ''), st2)
check('and nothing asked of the update helper', not os.listdir(os.path.join(up, 'requests')))
SCOPE[0] = 'all'
print('\n--- a program changed on the way (fingerprint differs) ---')
os.remove(os.path.join(up, 'from-station.json'))
with open(os.path.join(SRC, 'docker-images', 'forms.tar'), 'ab') as f:
    f.write(b'x')
client.post('/manager/copy-from/look', data={'address': ADDR, 'code': CODE})
pump()
client.post('/manager/software-update/from-station')
pump(30)
st3 = json.load(open(os.path.join(up, 'from-station.json')))
check('refused: it does not match the other station\'s fingerprint', st3.get('state') == 'error' and 'fingerprint' in st3.get('error', ''), st3)
check('and nothing asked of the update helper', not os.listdir(os.path.join(up, 'requests')))

print('\n--- an older or the same version is never offered ---')
THEIRS[0] = '2026.1.1-test'
os.remove(os.path.join(up, 'from-station.json'))
for n in os.listdir(os.path.join(up, 'requests')):
    os.remove(os.path.join(up, 'requests', n))
client.post('/manager/copy-from/look', data={'address': ADDR, 'code': CODE})
pump()
html = client.get('/manager?tab=system').get_data(as_text=True)
check('an older station: no offer', 'id="updFromStation"' not in html)
r = client.post('/manager/software-update/from-station', follow_redirects=True)
check('and pressing it anyway does nothing', not os.listdir(os.path.join(up, 'requests')) and 'No newer version' in r.get_data(as_text=True))
check('newer() compares the numbers', copy_helper.newer('2026.12.24-test', '2026.12.23.1-test') and not copy_helper.newer('2026.12.23-test', '2026.12.23-test'))

shutil.rmtree(tmp, ignore_errors=True)
print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED' % len(fails)))
sys.exit(1 if fails else 0)
