""""Install a new server" made on each station from its own signed files (12 Dec 2026).

    cd recovery_kit && python3 tests/test_installkit_20261212.py
"""
import base64
import collections
import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import recovery_helper as rk  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (('  %s' % (detail,)) if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402

WORK = tempfile.mkdtemp(prefix='installkit-')
KIT, STATE, SERVER = (os.path.join(WORK, x) for x in ('kit', 'state', 'server'))
for d in (KIT, STATE):
    os.makedirs(d)
sk = Ed25519PrivateKey.generate()
kid = os.urandom(8)
pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
KEYS = os.path.join(WORK, 'release-keys.pub')
open(KEYS, 'w').write('untrusted comment: test key\n%s\n' % base64.b64encode(b'Ed' + kid + pk).decode())
rk.BOOTSTICK_KEYS = KEYS


def sign(blob, key=sk):
    sig = key.sign(hashlib.blake2b(blob, digest_size=64).digest())
    trusted = 'timestamp:1\tfile:MANIFEST.txt\thashed'
    glob = key.sign(sig + trusted.encode())
    return 'untrusted comment: sig\n%s\ntrusted comment: %s\n%s\n' % (
        base64.b64encode(b'ED' + kid + sig).decode(), trusted, base64.b64encode(glob).decode())


# a small "station": the real kit builder and its scripts, plus a few program files
FILES = ['setup/make-install-kit.py', 'setup/get-server.sh', 'setup/pi-first-start.sh', 'setup/install-server.sh',
         'docs/install-guide.html', 'winlink_forms/app.py', 'README.md']


def make_server(version):
    shutil.rmtree(SERVER, ignore_errors=True)
    for rel in FILES:
        os.makedirs(os.path.dirname(os.path.join(SERVER, rel)) or SERVER, exist_ok=True)
        shutil.copy(os.path.join(REPO, rel), os.path.join(SERVER, rel))
    os.makedirs(os.path.join(SERVER, 'data', 'forms'))
    open(os.path.join(SERVER, 'data', 'forms', 'secret.json'), 'w').write('{"evacuee": "never in the kit"}')
    open(os.path.join(SERVER, '.env'), 'w').write('SECRET_KEY=never-in-the-kit\n')
    open(os.path.join(SERVER, 'winlink_forms', 'VERSION'), 'w').write(version + '\n')
    listed = FILES + ['winlink_forms/VERSION']
    lines = ['# test manifest', '# version: %s' % version]
    for rel in sorted(listed):
        lines.append('%s  %s' % (hashlib.sha256(open(os.path.join(SERVER, rel), 'rb').read()).hexdigest(), rel))
    blob = ('\n'.join(lines) + '\n').encode()
    os.makedirs(os.path.join(SERVER, 'release'))
    open(os.path.join(SERVER, 'release', 'MANIFEST.txt'), 'wb').write(blob)
    open(os.path.join(SERVER, 'release', 'MANIFEST.txt.minisig'), 'w').write(sign(blob))


Disk = collections.namedtuple('Disk', 'total used free')
MANIFEST = os.path.join(WORK, 'manifest.json')
real = {i['id']: i for i in json.load(open(os.path.join(REPO, 'recovery_kit', 'manifest.json')))['items']}
json.dump({'categories': [{'id': '9-rebuild-this-server', 'title': 'Rebuild'}], 'items': [real['server-install']]},
          open(MANIFEST, 'w'))
h = rk.Helper(rk.Config({'KIT_ROOT': KIT, 'RECOVERY_STATE_DIR': STATE, 'RECOVERY_MANIFEST': MANIFEST, 'SERVER_ROOT': SERVER}),
              sleep=lambda s: None, disk=lambda p: Disk(10 ** 12, 0, 10 ** 12))
item = h.manifest()['items'][0]
OUT = os.path.join(KIT, '9-rebuild-this-server', 'Install_a_new_server')


def run():
    h.run_item(item)
    return h.status['items']['server-install']


print('--- the manifest item ---')
check('"Install a new server" is made here now, not added by hand', item['method'] == 'installkit', item)

print('--- a signed station ---')
make_server('2026.12.9-test')
check('due before it has been made', h.due(item, datetime.now(timezone.utc)))
st = run()
check('made', st['state'] == 'ok' and st['version'] == '2026.12.9-test', st)
names = sorted(os.listdir(OUT))
for n in ('server-files.tar.gz', 'install-guide.html', 'get-server.sh', 'pi-first-start.sh', 'install-server.sh',
          'START-HERE.txt', 'START-HERE-by-device.txt', 'vendor-data', 'VERSION.txt', 'SHA256SUMS'):
    check('it has %s' % n, n in names, names)
with tarfile.open(os.path.join(OUT, 'server-files.tar.gz')) as t:
    inside = t.getnames()
check('the program files are in it, under offline-communications-project/',
      'offline-communications-project/winlink_forms/app.py' in inside and 'offline-communications-project/README.md' in inside, inside)
check('the signed list and its signature go in too (a later install can check them)',
      'offline-communications-project/release/MANIFEST.txt' in inside
      and 'offline-communications-project/release/MANIFEST.txt.minisig' in inside)
check('no .env, no data: only listed files', not any('.env' in n or '/data/' in n for n in inside), inside)
sums = dict(l.split('  ')[::-1] for l in open(os.path.join(OUT, 'SHA256SUMS')).read().splitlines())
check('SHA256SUMS matches every file', all(hashlib.sha256(open(os.path.join(OUT, n), 'rb').read()).hexdigest() == sums[n]
                                          for n in sums), sums)
check('files are readable by everyone (nginx serves the kit)', all(os.stat(os.path.join(OUT, n)).st_mode & 0o004 for n in names))
check('the guide page is the one made at release time',
      open(os.path.join(OUT, 'install-guide.html'), 'rb').read() == open(os.path.join(REPO, 'docs', 'install-guide.html'), 'rb').read())

print('--- the work folder and the kit on different drives (the go box, 12 Dec) ---')
import errno
real_rename, real_replace = os.rename, os.replace


def cross(a, b, *k, **kw):
    if str(a).startswith(STATE) and str(b).startswith(KIT):
        raise OSError(errno.EXDEV, 'Invalid cross-device link')
    return real_replace(a, b)


os.rename = os.replace = cross
rk.os.rename = rk.os.replace = cross
make_server('2026.12.9b-test')
st = run()
os.rename, os.replace = real_rename, real_replace
rk.os.rename, rk.os.replace = real_rename, real_replace
check('made anyway: files are copied across, not renamed', st['state'] == 'ok' and st['version'] == '2026.12.9b-test', st)
check('no half-copied files left behind', not [n for n in os.listdir(OUT) if n.endswith('.new')], os.listdir(OUT))

print('--- the same version again ---')
check('not due again', not h.due(item, datetime.now(timezone.utc)))
st = run()
check('up to date, nothing rebuilt', st['state'] == 'ok' and 'up to date' in st['note'], st)

print('--- an update: a new version ---')
make_server('2026.12.10-test')
check('due as soon as the version changes', h.due(item, datetime.now(timezone.utc)))
st = run()
check('made for the new version', st['version'] == '2026.12.10-test' and '2026.12.10-test' in open(os.path.join(OUT, 'VERSION.txt')).read(), st)

print('--- a file changed by hand after the release ---')
good = open(os.path.join(OUT, 'server-files.tar.gz'), 'rb').read()
make_server('2026.12.11-test')
open(os.path.join(SERVER, 'winlink_forms', 'app.py'), 'a').write('\n# changed\n')
st = run()
check('refused, naming the file', st['state'] == 'failed' and 'winlink_forms/app.py' in st.get('error', '') + st.get('note', ''), st)
check('the last good copy is kept', open(os.path.join(OUT, 'server-files.tar.gz'), 'rb').read() == good)

print('--- a list not signed by a trusted key ---')
make_server('2026.12.12-test')
other = Ed25519PrivateKey.generate()
blob = open(os.path.join(SERVER, 'release', 'MANIFEST.txt'), 'rb').read()
open(os.path.join(SERVER, 'release', 'MANIFEST.txt.minisig'), 'w').write(sign(blob, other))
st = run()
check('refused: signature', st['state'] == 'failed' and 'signed' in st.get('error', '') + st.get('note', ''), st)

print('--- a station that is not a signed release (no list) ---')
os.remove(os.path.join(SERVER, 'release', 'MANIFEST.txt'))
st = run()
check('says so plainly, no error', st['state'] == 'manual' and 'not a signed release' in st['note'], st)

shutil.rmtree(WORK, ignore_errors=True)
print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
