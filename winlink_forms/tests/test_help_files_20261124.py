"""Get help with pictures and logs (24 Nov 2026): help_files.py makes each file safe; the card sends them after the
request, one by one; with no internet they wait with it; Download gives a zip.  Also reply-to, kind, urgent.

    python3 tests/test_help_files_20261124.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # this test posts bare forms (csrf_guard.py)
_os_csrf.environ.setdefault('MESSAGE_RESERVE_GB', '0.01')   # this workspace is short of disk; the space guard is tested elsewhere
_os_csrf.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
import base64
import hashlib
import io
import json
import os
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
from PIL import Image  # noqa: E402

GOT = []
HUB = {'up': True}


class FakeHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200 if HUB['up'] else 503)
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0)) or b'{}')
        if not HUB['up']:
            self.send_response(503)
            self.end_headers()
            return
        GOT.append((self.path, body))
        ans = {'ok': True, 'next_checkin_hours': 24, 'errors_received': 0, 'notices': []}
        if self.path == '/api/v1/help':
            ans = {'ok': True, 'id': 9, 'state': 'new'}
        raw = json.dumps(ans).encode()
        self.send_response(200)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


hub = ThreadingHTTPServer(('127.0.0.1', 0), FakeHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
os.environ['HUB_URLS'] = 'http://127.0.0.1:%d' % hub.server_port
import help_files  # noqa: E402
import help_request  # noqa: E402
import hub_client  # noqa: E402

fails = []


def check(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        fails.append(what)


def jpeg_with_gps(w=4000, h=3000):
    img = Image.new('RGB', (w, h), (30, 120, 200))
    for x in range(0, w, 50):                       # some detail so it doesn't compress to nothing
        img.paste((x % 255, 80, 160), (x, 0, x + 25, h))
    exif = Image.Exif()
    exif[0x010F] = 'PhoneMaker'                     # camera maker
    exif[0x8825] = {1: 'N', 2: (34.0, 16.0, 30.0), 3: 'W', 4: (118.0, 47.0, 10.0)}   # GPS: where the shelter is
    out = io.BytesIO()
    img.save(out, 'JPEG', quality=95, exif=exif)
    return out.getvalue()


print('--- making each file safe ---')
raw = jpeg_with_gps()
check('the test photo really carries GPS and camera details', b'PhoneMaker' in raw and Image.open(io.BytesIO(raw)).getexif().get(0x8825))
with app.app_context():
    c = help_files.clean(raw, 'IMG_0042.JPG', 0)
check('a photo is re-saved as a JPEG at most 2000 px and 1.5 MB', c['type'] == 'image/jpeg' and c['size'] <= help_files.MAX_BYTES
      and max(Image.open(io.BytesIO(c['data'])).size) <= 2000, (c['type'], c['size']))
check('... with no location or camera details left', b'PhoneMaker' not in c['data']
      and not Image.open(io.BytesIO(c['data'])).getexif(), dict(Image.open(io.BytesIO(c['data'])).getexif()))
check('... a fingerprint of what is sent', c['sha256'] == hashlib.sha256(c['data']).hexdigest() and c['name'] == 'IMG_0042.jpg')
shot = io.BytesIO()
Image.new('RGB', (800, 600), 'white').save(shot, 'PNG')
with app.app_context():
    c = help_files.clean(shot.getvalue(), 'screen shot.png', 1)
check('a screenshot stays a sharp PNG', c['type'] == 'image/png' and c['name'] == 'screen-shot.png')
gif = io.BytesIO()
frames = [Image.new('P', (40, 40), i) for i in (1, 2, 3)]
frames[0].save(gif, 'GIF', save_all=True, append_images=frames[1:])
with app.app_context():
    c = help_files.clean(gif.getvalue(), 'moving.gif', 2)
check('a moving GIF: its first frame, as a picture', c['type'] in ('image/png', 'image/jpeg'))
svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
for data, name, want in [(svg, 'nice.png', "isn't really a picture"), (b'<!DOCTYPE html><html><script>x</script>', 'log.txt', 'web page'),
                         (b'%PDF-1.7', 'manual.pdf', 'drawing files'), (b'PK\x03\x04', 'logs.zip', 'archives'),
                         (b'MZ', 'fix.exe', 'programs'), (b'xx', 'notes.docx', 'Office'), (b'\xff\xfe\x00a', 'utf16.txt', 'binary'),
                         (b'', 'empty.png', 'empty'), (b'\xc3\x28 bad', 'bad.log', 'UTF-8')]:
    try:
        with app.app_context():
            help_files.clean(data, name, 0)
        got = 'taken'
    except help_files.Refused as e:
        got = str(e)
    check('refused: %s (%s)' % (name, want), want in got, got)
with app.app_context():
    c = help_files.clean(b'usb: call 805-555-1234, mail pat@example.org, password=hunter2\nline two\n', 'usb.log', 0)
t = c['data'].decode()
check('a text log is blanked like the report', '805-555-1234' not in t and 'pat@example.org' not in t and 'hunter2' not in t
      and 'line two' in t and c['name'] == 'usb.txt' and c['type'] == 'text/plain', t)
check('limits said in words for the card', help_files.LIMIT_TEXT == 'Up to 3 files, 1.5 MB each after we shrink them.')

print('\n--- the card ---')
with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
html = client.get('/manager?tab=system').get_data(as_text=True)
card = html.split('id="helpCard"')[1].split('<div class="card mb-4"')[0]
check('drag and drop box, choose, paste; the limits shown before choosing', 'id="helpDrop"' in card and 'Ctrl+V' in card
      and 'Up to 3 files, 1.5 MB each after we shrink them.' in card and 'multiple' in card)
check('says sending needs internet, and shows the connection live', 'Sending needs an internet connection' in card
      and 'id="helpOnline"' in card and '/manager/help/online' in card)
check('reply-to, kind of problem, urgent, a character counter', 'name="reply_to"' in card and 'name="kind"' in card
      and 'name="urgent"' in card and 'id="helpCount"' in card and 'Something broke' in card)
check('the form can carry files (multipart)', 'enctype="multipart/form-data"' in card)
check('how to take a screenshot, in the guide', '#taking-a-screenshot' in card
      and '#### Taking a screenshot' in open(os.path.join(HERE, '..', '..', 'docs', 'GUIDE.md'), encoding='utf-8').read())
check('the privacy line about pictures', "Check your pictures don't show people's names, messages or passwords." in card)

print('\n--- sending, not joined, then joined and offline, then online ---')


def send(data):
    """Post the form the way a browser does, then open the page it goes back to (flash messages and all)."""
    client.post('/manager/help/send', data=data, content_type='multipart/form-data')
    return client.get('/manager?tab=system').get_data(as_text=True)


r = send({'message': 'The USB stick did not open.', 'reply_to': 'not an email',
                                            'files': [(io.BytesIO(raw), 'IMG_0042.JPG')]})
check('a wrong reply-to email is refused', "look right" in r)
r = send({'message': 'The USB stick did not open.',
                                            'files': [(io.BytesIO(svg), 'nice.png')]})
check('a refused file stops the send and names the file', 'Not sent: &#34;nice.png&#34;' in r or 'Not sent: "nice.png"' in r, r[:300])
with app.app_context():
    check('... nothing saved', help_request.all_requests() == [])
four = [(io.BytesIO(shot.getvalue()), 's%d.png' % i) for i in range(4)]
r = send({'message': 'Four pictures', 'files': four})
check('more than 3 files refused', 'At most 3 files' in r)
# joined, but the hub is away
with app.app_context():
    st = hub_client.state()
    st.update(station_id='st_test', hub_url='http://127.0.0.1:%d' % hub.server_port)
    hub_client._save(st)
    kf = os.path.join(hub_client.folder(), 'station.key')
    open(kf, 'w').write('k' * 64)
    os.chmod(kf, 0o600)
HUB['up'] = False
with app.app_context():
    joined = hub_client.joined()
r = send({'message': 'The USB stick did not open.', 'kind': 'broke', 'urgent': 'yes',
                                            'reply_to': 'jo@example.org',
                                            'files': [(io.BytesIO(raw), 'IMG_0042.JPG'),
                                                      (io.BytesIO(b'kj6ttn-usb: not opening /dev/sdc1\n'), 'usb.log')]})
with app.app_context():
    saved = help_request.all_requests()
check('offline: saved with its 2 files, waiting', len(saved) == 1 and saved[0]['state'] == 'waiting'
      and len(saved[0]['files']) == 2 and saved[0]['kind'] == 'broke' and saved[0]['urgent'] is True
      and saved[0]['reply_to'] == 'jo@example.org', (joined, saved and saved[0].get('state')))
with app.app_context():
    files_dir = os.path.join(help_request.folder(), saved[0]['ref'])
check('the files are kept beside it, readable only here', all((os.stat(os.path.join(files_dir, n)).st_mode & 0o077) == 0
                                                             for n in os.listdir(files_dir)) and len(os.listdir(files_dir)) == 2)
html = client.get('/manager?tab=system').get_data(as_text=True)
check('the list says "1 picture and 1 log" and urgent', '1 picture and 1 log' in html and '>urgent<' in html)
dl = client.get('/manager/help/%s/download' % saved[0]['ref'])
z = zipfile.ZipFile(io.BytesIO(dl.data))
check('Download gives a zip: the request and the cleaned files', dl.headers.get('Content-Type') == 'application/zip'
      and sorted(z.namelist()) == sorted(['help-request-%s.txt' % saved[0]['ref'], 'IMG_0042.jpg', 'usb.txt']), z.namelist())
check('... the zip\'s picture has no location either', b'PhoneMaker' not in z.read('IMG_0042.jpg'))
check('... and the request text names the details', 'Kind of problem: Something broke' in z.read('help-request-%s.txt' % saved[0]['ref']).decode()
      and 'Stopping you right now: yes, urgent' in z.read('help-request-%s.txt' % saved[0]['ref']).decode())
j = client.get('/manager/help/online').get_json()
check('the connection check says offline', j['ok'] is False)
HUB['up'] = True
help_request._online_cache['at'] = 0
check('... and online once the hub answers', client.get('/manager/help/online').get_json()['ok'] is True)
with app.app_context():
    n = help_request.send_waiting()
    saved = help_request.all_requests()
paths = [p for p, b in GOT]
check('back online: the request goes, then each file', paths == ['/api/v1/help', '/api/v1/help-file', '/api/v1/help-file'], paths)
hb = [b for p, b in GOT if p == '/api/v1/help'][0]
check('the request says reply-to, kind, urgent and how many files', hb['reply_to'] == 'jo@example.org' and hb['kind'] == 'broke'
      and hb['urgent'] is True and hb['files'] == 2)
fb = [b for p, b in GOT if p == '/api/v1/help-file']
data0 = base64.b64decode(fb[0]['data'])
check('each file goes with its fingerprint, and it matches', fb[0]['sha256'] == hashlib.sha256(data0).hexdigest()
      and fb[0]['type'] == 'image/jpeg' and fb[1]['type'] == 'text/plain')
check('marked sent, nothing waiting', saved[0]['state'] == 'sent' and not saved[0].get('files_waiting')
      and all(f.get('sent') for f in saved[0]['files']))

print()
if fails:
    print('FAILED: %d' % len(fails))
    sys.exit(1)
print('ALL PASSED')
