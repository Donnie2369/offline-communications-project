"""Share with a new server (2026-10-20): codes on the Manager, the nginx check, the file list, and a full
copy with setup/pull-data.py against a stand-in for nginx (resume after a cut, check at the end).

    python3 tests/test_share_20261020.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import share_view  # noqa: E402

# what the station holds
SRC = tempfile.mkdtemp(prefix='share-src-')
LIB, DOCS, KIT = (os.path.join(SRC, n) for n in ('library', 'docs', 'kit'))
def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)
put(os.path.join(LIB, 'medical', 'big.zim'), os.urandom(3 * 1024 * 1024 + 17))
put(os.path.join(LIB, 'reference', 'small.zim'), b'zim' * 100)
put(os.path.join(LIB, 'reference', 'half.zim.part'), b'not finished')
put(os.path.join(DOCS, 'Manuals & Repair', '.shelter-section'), b'')
put(os.path.join(DOCS, 'Manuals & Repair', 'Radio #1 (2026).pdf'), b'%PDF' + os.urandom(5000))
put(os.path.join(DOCS, 'empty.txt'), b'')
put(os.path.join(KIT, '1-operating-systems', 'Ubuntu', 'u.iso'), os.urandom(200000))
put(os.path.join(KIT, '9-rebuild-this-server', 'This_server_s_Docker_images', 'forms.tar'), b'secret settings')
IMG = os.path.join(KIT, '9-rebuild-this-server', 'This_server_s_Docker_images')
import io as _io, tarfile as _tf
def _image(path, files):
    lb = _io.BytesIO()
    with _tf.open(fileobj=lb, mode='w') as t:
        for n, d in files.items():
            ti = _tf.TarInfo(n); ti.size = len(d); t.addfile(ti, _io.BytesIO(d))
    with _tf.open(path, 'w') as t:
        for n, d in (('blobs/sha256/cfg', b'{"config": {"Env": ["PATH=/usr/bin"]}}'), ('blobs/sha256/l0', lb.getvalue()),
                     ('manifest.json', b'[]')):
            ti = _tf.TarInfo(n); ti.size = len(d); t.addfile(ti, _io.BytesIO(d))
os.makedirs(IMG, exist_ok=True)
_image(os.path.join(IMG, 'auxcomm-forms.tar'), {'app/app.py': b'code' * 1000})
_image(os.path.join(IMG, 'old-forms.tar'), {'app/app.py': b'code', 'app/.env': b'SECRET_KEY=x'})
put(os.path.join(IMG, 'HOW-TO-USE.txt'), b'docker load -i FILE.tar')
# the translator's voices and models (6 Nov 2026): set-aside voices and the "please download" notes stay behind
SPEECH = os.path.join(SRC, 'speech')
put(os.path.join(SPEECH, 'ggml-base.bin'), os.urandom(70000))
put(os.path.join(SPEECH, 'voices', 'index.json'), b'{"en": {}}')
put(os.path.join(SPEECH, 'voices', 'en_US-norman-medium.onnx'), os.urandom(9000))
put(os.path.join(SPEECH, 'voices', 'retired', 'en_US-old-medium.onnx'), b'non-commercial voice')
put(os.path.join(SPEECH, 'download-voices.json'), b'{}')
put(os.path.join(IMG, 'SHA256SUMS'), b'x  auxcomm-forms.tar')
os.environ.update(SHARE_LIBRARY_DIR=LIB, SHARE_FILEBROWSER_DIR=DOCS, SHARE_RECOVERY_DIR=KIT, SHARE_IMAGES_DIR=IMG, SHARE_SPEECH_DIR=SPEECH)

def login(role):
    with client.session_transaction() as s:
        s.clear()
        if role:
            s['logged_in'] = True; s['role'] = role; s['username'] = 'tester' if role == 'admin' else 'op'

print('\n--- codes on the Manager ---')
login('operator')
client.post('/manager/share/make', data={'days': '1'})
with app.app_context():
    check('an operator cannot make a code', share_view.load() == [])
login('admin')
r = client.post('/manager/share/make', data={'days': '3', 'note': 'gobox', 'scope': 'all'})
page = client.get('/manager?tab=system').get_data(as_text=True)
import re
m = re.search(r'id="shareNewCode">([A-Z0-9-]+)<', page)
check('admin makes a code; the card shows it once', bool(m) and len(m.group(1)) == 14)
CODE = m.group(1) if m else ''
page2 = client.get('/manager?tab=system').get_data(as_text=True)
check('...and never again', CODE not in page2 and 'shareNewCode' not in page2)
with app.app_context():
    codes = share_view.load()
check('only a fingerprint is kept, not the code', CODE.replace('-', '') not in json.dumps(codes) and codes[0]['note'] == 'gobox')
check('card lists it with its last 4 and the Stop button', CODE[-4:] in page2 and 'Stop' in page2)
check('the card is admin only', 'shareCard' in page2)

print('\n--- nginx asks before every file ---')
login(None)
H = lambda c: {'X-Share-Code': c, 'X-Real-IP': '10.9.9.9'}
check('right code: 204', client.get('/auth/share', headers=H(CODE)).status_code == 204)
check('lower case and spaces still work', client.get('/auth/share', headers=H(CODE.lower().replace('-', ' '))).status_code == 204)
check('no code: 401', client.get('/auth/share', headers={'X-Real-IP': '10.9.9.9'}).status_code == 401)
check('wrong code: 401', client.get('/auth/share', headers=H('AAAA-BBBB-CCCC')).status_code == 401)
for _ in range(10):
    client.get('/auth/share', headers={'X-Share-Code': 'WRONG', 'X-Real-IP': '10.7.7.7'})
check('10 wrong codes from one address: refused even with the right one (429)',
      client.get('/auth/share', headers={'X-Share-Code': CODE, 'X-Real-IP': '10.7.7.7'}).status_code == 429)
check('...other addresses are not affected', client.get('/auth/share', headers=H(CODE)).status_code == 204)
with app.app_context():
    c0 = share_view.load()[0]
check('last use is recorded (time and address)', c0['used'] and c0['used_from'] == '10.9.9.9')

print('\n--- hello and the file list ---')
j = client.get('/share/hello', headers=H(CODE)).get_json()
check('hello names the station and the parts', set(j['parts']) == {'library', 'filebrowser', 'recovery-kit', 'docker-images', 'speech'} and 'expires' in j)
check('hello refuses without a code', client.get('/share/hello').status_code == 401)
import re as _re  # noqa: E402
check('hello gives this station\'s serial, so the new server can list it as its parent (8 Nov 2026)',
      bool(_re.match(r'^in_[0-9a-f]{16}$', j.get('serial') or '')))
lst = client.get('/share/list/filebrowser', headers=H(CODE)).get_data(as_text=True)
check('the list includes hidden tag files', 'Manuals & Repair/.shelter-section' in lst)
check('the list ends with its count (a cut-off list is noticed)', lst.rstrip().endswith('# end\t3'))
kl = client.get('/share/list/recovery-kit', headers=H(CODE)).get_data(as_text=True)
check("this server's Docker images are left out", 'Docker_images' not in kl and 'u.iso' in kl)
ll = client.get('/share/list/library', headers=H(CODE)).get_data(as_text=True)
check('half-written files are left out', '.part' not in ll and 'big.zim' in ll)
check('unknown part: 404', client.get('/share/list/etc', headers=H(CODE)).status_code == 404)
# 17 Dec 2026: a file only its owner may read (the station's own images and settings in 9-rebuild-this-server)
_locked = os.path.join(KIT, '9-rebuild-this-server', 'Install_on_each_device', 'kit-settings', 'kit-settings-1.tar.gz')
os.makedirs(os.path.dirname(_locked), exist_ok=True)
open(_locked, 'wb').write(b'settings')
os.chmod(_locked, 0o600)
kl2 = client.get('/share/list/recovery-kit', headers=H(CODE)).get_data(as_text=True)
check('a file only its owner may read is not offered',
      not any(ln.endswith('kit-settings-1.tar.gz') and not ln.startswith('#') for ln in kl2.splitlines()), kl2[-300:])
check('...and the list says why', '# left out 9-rebuild-this-server/Install_on_each_device/kit-settings/kit-settings-1.tar.gz: '
      'kept on the station that made it' in kl2, kl2[-300:])
os.remove(_locked)
il = client.get('/share/list/docker-images', headers=H(CODE)).get_data(as_text=True)
check('images: a clean image is listed', '\tauxcomm-forms.tar' in il and 'HOW-TO-USE.txt' in il)
check('images: one holding a .env is left out, with the reason', '\told-forms.tar' not in il and '# left out old-forms.tar: holds app/.env' in il)
check('images: the checksum list (which names left-out files) is not handed out', '\tSHA256SUMS' not in il)
HI = lambda f: dict(H(CODE), **{'X-Original-URI': '/share/docker-images/' + f})
check('images: nginx may serve the clean one', client.get('/auth/share', headers=HI('auxcomm-forms.tar')).status_code == 204)
check('images: never the refused one (403)', client.get('/auth/share', headers=HI('old-forms.tar')).status_code == 403)
check('images: never one not checked yet (403)', (put(os.path.join(IMG, 'new.tar'), b'x') or True)
      and client.get('/auth/share', headers=HI('new.tar')).status_code == 403)
os.remove(os.path.join(IMG, 'new.tar'))
check("images: the recovery-kit part still leaves the images folder out", 'This_server_s_Docker_images' not in kl)

print('\n--- a shelter-friendly code (6 Dec 2026, the default) ---')
for shelf, name in (('reference', 'wiki.zim'), ('tech', 'linux.zim'), ('military', 'tactics.zim')):
    put(os.path.join(LIB, shelf, name), b'z' * 10)
login('admin')
client.post('/manager/share/make', data={'days': '1', 'note': 'tester'})
page = client.get('/manager?tab=system').get_data(as_text=True)
m2 = re.search(r'id="shareNewCode">([A-Z0-9-]+)<', page)
SCODE = m2.group(1) if m2 else ''
with app.app_context():
    check('a code made without a choice is shelter-friendly', share_view.load()[0].get('scope') == 'shelter')
_sel = page[page.find('id="shareScope"'):]
check('the card offers the choice, shelter-friendly first', 'Shelter-friendly only</option>' in _sel
      and _sel.index('value="shelter" selected') < _sel.index('value="all"'))
check('the card shows what each code shares', 'bg-success">Shelter-friendly' in page and 'Everything</span>' in page)
hs = client.get('/share/hello', headers=H(SCODE)).get_json()
check('hello says shelter, and File Browser and the Recovery Kit are not offered',
      hs.get('scope') == 'shelter' and not hs['parts']['filebrowser']['present']
      and not hs['parts']['recovery-kit']['present'] and hs['parts']['library']['present'])
sl = client.get('/share/list/library', headers=H(SCODE)).get_data(as_text=True)
check('library list: shelter shelves only', 'reference/wiki.zim' in sl and 'medical/' in sl
      and 'tech/linux.zim' not in sl and 'military/tactics.zim' not in sl)
fl = client.get('/share/list/filebrowser', headers=H(SCODE)).get_data(as_text=True)
check('File Browser list is empty', fl.rstrip().endswith('# end\t0') and 'Manuals' not in fl)
SU = lambda path: dict(H(SCODE), **{'X-Original-URI': path})
check('nginx may serve a shelter book', client.get('/auth/share', headers=SU('/share/library/reference/wiki.zim')).status_code == 204)
check('...but never another shelf (403)', client.get('/auth/share', headers=SU('/share/library/military/tactics.zim')).status_code == 403)
check('...nor File Browser or the Recovery Kit (403)',
      client.get('/auth/share', headers=SU('/share/filebrowser/empty.txt')).status_code == 403
      and client.get('/auth/share', headers=SU('/share/recovery-kit/1-operating-systems/u.iso')).status_code == 403)
check('...but it may fetch the new-server files, for a build over a cable (204)',
      client.get('/auth/share', headers=SU('/share/recovery-kit/9-rebuild-this-server/Install_a_new_server/server-files.tar.gz')).status_code == 204)
check('...and nothing else in that part of the kit (403)',
      client.get('/auth/share', headers=SU('/share/recovery-kit/9-rebuild-this-server/Install_on_each_device/x.tar')).status_code == 403
      and client.get('/auth/share', headers=SU('/share/recovery-kit/9-rebuild-this-server/Install_a_new_server/../Install_on_each_device/x.tar')).status_code == 403
      and client.get('/auth/share', headers=SU('/share/recovery-kit/9-rebuild-this-server/Install_a_new_server_extra/x')).status_code == 403)
check('...nor a path that climbs out (403)', client.get('/auth/share', headers=SU('/share/library/reference/../military/tactics.zim')).status_code == 403)
check('the programs and voices are still shared', client.get('/share/list/speech', headers=H(SCODE)).get_data(as_text=True).count('\t') > 2)
check('the Everything code still reaches File Browser', client.get('/auth/share', headers=dict(H(CODE), **{'X-Original-URI': '/share/filebrowser/empty.txt'})).status_code == 204)
for shelf, name in (('reference', 'wiki.zim'), ('tech', 'linux.zim'), ('military', 'tactics.zim')):
    os.remove(os.path.join(LIB, shelf, name))
    try:
        os.rmdir(os.path.join(LIB, shelf))
    except OSError:
        pass

print('\n--- a full copy with pull-data.py (stand-in for nginx: code check, ranges, a cut mid-file) ---')
from werkzeug.serving import make_server
from werkzeug.wrappers import Request, Response
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from urllib.parse import unquote
ROOTS = {'library': LIB, 'filebrowser': DOCS, 'recovery-kit': KIT, 'docker-images': IMG, 'speech': SPEECH}
CUT = {'done': False}
def files_app(environ, start_response):
    req = Request(environ)
    a = client.get('/auth/share', headers={'X-Share-Code': req.headers.get('X-Share-Code', ''), 'X-Real-IP': '10.9.9.9',
                                          'X-Original-URI': '/share' + req.path})   # as nginx asks before every file
    if a.status_code != 204:
        return Response('', a.status_code)(environ, start_response)
    part, _, rel = unquote(req.path).lstrip('/').partition('/')
    if 'Docker_images' in rel:
        return Response('', 404)(environ, start_response)
    path = os.path.join(ROOTS.get(part, '/nonexistent'), rel)
    if not os.path.isfile(path):
        return Response('', 404)(environ, start_response)
    data = open(path, 'rb').read()
    rng = req.headers.get('Range')
    if rng:
        start = int(rng.split('=')[1].split('-')[0])
        resp = Response(data[start:], 206, headers={'Content-Range': 'bytes %d-%d/%d' % (start, len(data) - 1, len(data))})
    elif rel.endswith('big.zim') and not CUT['done']:
        CUT['done'] = True                       # first try of the big file: the line drops after 1 MB
        def gen():
            yield data[:1024 * 1024]
            raise ConnectionError('cut')
        return Response(gen(), 200, headers={'Content-Length': str(len(data))})(environ, start_response)
    else:
        resp = Response(data, 200)
    return resp(environ, start_response)
wsgi = DispatcherMiddleware(lambda e, s: Response('', 404)(e, s), {'/forms': app.wsgi_app, '/share': files_app})
srv = make_server('127.0.0.1', 0, wsgi, threaded=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_port
DEST = tempfile.mkdtemp(prefix='share-dst-')
open(os.path.join(DEST, 'docker-compose.yml'), 'w').close()
PULL = os.path.join(HERE, '..', '..', 'setup', 'pull-data.py')
env = dict(os.environ, SHARE_CODE=CODE)
if not os.path.exists(PULL):          # inside the server's container setup/ is not there: skip the copy part
    print('  (setup/pull-data.py not here: copy checks skipped)')
    srv.shutdown()
    print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
    sys.exit(1 if fails else 0)
p = subprocess.run([sys.executable, PULL, '--from', 'http://127.0.0.1:%d' % PORT, '--yes',
                    '--parts', 'library,filebrowser,recovery-kit,docker-images,speech'], cwd=DEST, env=env,
                   capture_output=True, text=True, timeout=300)
out = p.stdout + p.stderr
check('the copy finished and the check says all present', p.returncode == 0 and 'All files present.' in out, out[-800:])
def same(a, b):
    return open(a, 'rb').read() == open(b, 'rb').read()
check('the big file survived the cut (carried on) and is identical',
      same(os.path.join(LIB, 'medical', 'big.zim'), os.path.join(DEST, 'data', 'kiwix', 'medical', 'big.zim')))
check('hidden tag file and odd names copied',
      os.path.exists(os.path.join(DEST, 'data', 'filebrowser', 'data', 'Manuals & Repair', '.shelter-section'))
      and same(os.path.join(DOCS, 'Manuals & Repair', 'Radio #1 (2026).pdf'),
               os.path.join(DEST, 'data', 'filebrowser', 'data', 'Manuals & Repair', 'Radio #1 (2026).pdf')))
check('empty files copied', os.path.exists(os.path.join(DEST, 'data', 'filebrowser', 'data', 'empty.txt')))
DSP = os.path.join(DEST, 'data', 'forms', 'submissions', 'manager', 'media', 'models')
check('speech: voices and models copied (6 Nov 2026)', same(os.path.join(SPEECH, 'ggml-base.bin'), os.path.join(DSP, 'ggml-base.bin'))
      and os.path.exists(os.path.join(DSP, 'voices', 'en_US-norman-medium.onnx')))
check('speech: set-aside voices and download notes are not handed on', not os.path.exists(os.path.join(DSP, 'voices', 'retired'))
      and not os.path.exists(os.path.join(DSP, 'download-voices.json')))
DIMG = os.path.join(DEST, 'data', 'recovery-kit', '9-rebuild-this-server', 'This_server_s_Docker_images')
check('the clean Docker image copied (where setup.sh start loads from)', same(os.path.join(IMG, 'auxcomm-forms.tar'), os.path.join(DIMG, 'auxcomm-forms.tar')))
check('the refused image not copied', not os.path.exists(os.path.join(DIMG, 'old-forms.tar')))
check('pull-data said which image was left out and why', 'left out old-forms.tar: holds app/.env' in out)
check('no .part files left behind', not any(n.endswith('.part') for _, _, ns in os.walk(DEST) for n in ns))
check('times kept', int(os.path.getmtime(os.path.join(DEST, 'data', 'kiwix', 'reference', 'small.zim'))) ==
      int(os.path.getmtime(os.path.join(LIB, 'reference', 'small.zim'))))
p2 = subprocess.run([sys.executable, PULL, '--from', 'http://127.0.0.1:%d' % PORT, '--yes'], cwd=DEST, env=env,
                    capture_output=True, text=True, timeout=120)
check('running again copies nothing (0 B to copy) and checks OK', 'to copy:      0 B' in p2.stdout and p2.returncode == 0, p2.stdout[-400:])
os.remove(os.path.join(DEST, 'data', 'recovery-kit', '1-operating-systems', 'Ubuntu', 'u.iso'))
p3 = subprocess.run([sys.executable, PULL, '--from', 'http://127.0.0.1:%d' % PORT, '--check'], cwd=DEST, env=env,
                    capture_output=True, text=True, timeout=120)
check('--check finds a missing file and copies nothing', p3.returncode == 1 and 'MISSING recovery-kit' in p3.stdout
      and not os.path.exists(os.path.join(DEST, 'data', 'recovery-kit', '1-operating-systems', 'Ubuntu', 'u.iso')))

print('\n--- a smaller drive: everything but the library, then the Manager card (24 Nov 2026) ---')
def tree_size(root):
    return sum(os.path.getsize(os.path.join(c, n)) for c, _, ns in os.walk(root) for n in ns)
DEST2 = tempfile.mkdtemp(prefix='share-small-')
open(os.path.join(DEST2, 'docker-compose.yml'), 'w').close()
DEST3 = tempfile.mkdtemp(prefix='share-tiny-')
open(os.path.join(DEST3, 'docker-compose.yml'), 'w').close()
room = sum(tree_size(r) for k, r in ROOTS.items() if k != 'library')
ALLP = ['--parts', 'library,filebrowser,recovery-kit,docker-images,speech']
p5 = subprocess.run([sys.executable, PULL, '--from', 'http://127.0.0.1:%d' % PORT, '--yes'] + ALLP, cwd=DEST2,
                    env=dict(env, PULL_DATA_TEST_ROOM=str(room)), capture_output=True, text=True, timeout=120)
out5 = p5.stdout + p5.stderr
check('not everything fits: the rest is copied, the library left for the Manager card',
      p5.returncode == 0 and 'Copying everything except the library' in out5 and 'Copy from another station' in out5
      and not os.path.exists(os.path.join(DEST2, 'data', 'kiwix', 'medical', 'big.zim'))
      and os.path.exists(os.path.join(DEST2, 'data', 'filebrowser', 'data', 'empty.txt')), out5[-600:])
p6 = subprocess.run([sys.executable, PULL, '--from', 'http://127.0.0.1:%d' % PORT, '--yes'] + ALLP, cwd=DEST3,
                    env=dict(env, PULL_DATA_TEST_ROOM='10'), capture_output=True, text=True, timeout=120)
DEST4 = tempfile.mkdtemp(prefix='share-default-')
open(os.path.join(DEST4, 'docker-compose.yml'), 'w').close()
p7 = subprocess.run([sys.executable, PULL, '--from', 'http://127.0.0.1:%d' % PORT, '--yes'], cwd=DEST4, env=env,
                    capture_output=True, text=True, timeout=120)
out7 = p7.stdout + p7.stderr
check('setup copies no library books by default (6 Dec 2026), and says where to choose them',
      p7.returncode == 0 and not os.path.exists(os.path.join(DEST4, 'data', 'kiwix'))
      and 'chosen later, book by book' in out7, out7[-500:])
check('nothing fits: nothing copied, and it says where to choose', p6.returncode != 0 and 'Copy from another station' in
      (p6.stdout + p6.stderr))

print('\n--- Stop ---')
login('admin')
with app.app_context():
    cid = [c for c in share_view.load() if c.get('note') == 'gobox'][0]['id']
client.post('/manager/share/stop/%s' % cid)
check('a stopped code is refused at once', client.get('/auth/share', headers=H(CODE)).status_code == 401)
p4 = subprocess.run([sys.executable, PULL, '--from', 'http://127.0.0.1:%d' % PORT, '--yes'], cwd=DEST, env=env,
                    capture_output=True, text=True, timeout=60)
check('pull-data says the station refused', p4.returncode != 0 and 'refused' in (p4.stdout + p4.stderr))
login('admin')
for _ in range(5):
    client.post('/manager/share/make', data={'days': '1'})
client.post('/manager/share/make', data={'days': '1'})
with app.app_context():
    n_active = sum(1 for c in share_view.load() if share_view.state(c) == 'active')
check('at most 5 codes in use at once', n_active == 5)
srv.shutdown()

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
