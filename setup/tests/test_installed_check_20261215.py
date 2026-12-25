"""Is the station clean? setup/release_verify.py installed (15 Dec 2026).

    python3 setup/tests/test_installed_check_20261215.py

A pretend station: a few program files, a signed list made with throw-away keys, and the station's own files
beside them (data, settings).  Checks that a clean station MATCHES and that every kind of change is caught.
Needs the 'cryptography' package only to MAKE the test signature; the check itself needs nothing.
"""
import base64
import hashlib
import io
import os
import shutil
import sys
import tempfile
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(TOP, 'setup'))
import release_verify as rv  # noqa: E402

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
except ImportError:
    print('  skip  (the cryptography package is needed to make test signatures)')
    print('== 0 ok, 0 FAIL')
    sys.exit(0)

ok = fail = 0


def t(name, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print('  ok   ' + name)
    else:
        fail += 1
        print('  FAIL ' + name + ('  [%s]' % str(extra)[-500:] if extra else ''))


def newkey():
    sk = Ed25519PrivateKey.generate()
    pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    kid = os.urandom(8)
    return sk, kid, 'untrusted comment: minisign public key %s\n%s\n' % (
        kid[::-1].hex().upper(), base64.b64encode(b'Ed' + kid + pk).decode())


def sign(sk, kid, data, trusted='timestamp:1797000000\tfile:MANIFEST.txt\thashed'):
    sig = sk.sign(hashlib.blake2b(data, digest_size=64).digest())
    glob = sk.sign(sig + trusted.encode())
    return 'untrusted comment: signature from minisign secret key\n%s\ntrusted comment: %s\n%s\n' % (
        base64.b64encode(b'ED' + kid + sig).decode(), trusted, base64.b64encode(glob).decode())


PROGRAM = {
    'winlink_forms/app.py': 'print("forms")\n',
    'winlink_forms/VERSION': '2099.1.1-test\n',
    'setup/health-check.sh': 'echo ok\n',
    'host/tamper/kj6ttn-tamper.py': 'pass\n',
    'docker-compose.yml': 'services: {}\n',
}
SK, KID, PUB = newkey()
OTHER_SK, OTHER_KID, OTHER_PUB = newkey()


def station():
    d = tempfile.mkdtemp(prefix='station-')
    for rel, body in PROGRAM.items():
        os.makedirs(os.path.dirname(os.path.join(d, rel)) or d, exist_ok=True)
        open(os.path.join(d, rel), 'w').write(body)
    os.makedirs(os.path.join(d, 'setup'), exist_ok=True)
    open(os.path.join(d, 'setup', 'release-keys.pub'), 'w').write(PUB)
    files = sorted(list(PROGRAM) + ['setup/release-keys.pub'])
    lines = ['# Offline Communications Project release manifest', '# version: 2099.1.1-test', '# files: %d' % len(files)]
    lines += ['%s  %s' % (rv._hash(os.path.join(d, f)), f) for f in files]
    data = ('\n'.join(lines) + '\n').encode()
    os.makedirs(os.path.join(d, 'release'))
    open(os.path.join(d, 'release', 'MANIFEST.txt'), 'wb').write(data)
    open(os.path.join(d, 'release', 'MANIFEST.txt.minisig'), 'w').write(sign(SK, KID, data))
    # the station's own files: never part of a release, never a problem
    for rel in ('data/forms/submissions/a.json', 'data/kiwix/medical/book.zim', 'data/x/script.py',
                'winlink_forms/.env', 'winlink_forms/__pycache__/app.cpython-312.pyc', 'winlink_forms/__pycache__/x.py',
                'winlink_forms.bak-before-20261011/app.py', 'host/before/old.sh'):
        os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
        open(os.path.join(d, rel), 'w').write('x')
    return d


def report(d, *args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = rv.main(['installed', d] + list(args))
    return rc, buf.getvalue()


print('--- a clean station ---')
d = station()
rc, out = report(d)
t('matches (exit 0)', rc == 0, out)
t('says MATCHES with the version', 'RESULT: MATCHES' in out and '2099.1.1-test' in out, out)
t('names the key that signed it', KID[::-1].hex().upper() in out, out)
t('warns it used the station\'s own key list', "this station's own copy" in out and 'trusted USB stick' in out, out)
t('data, settings, caches and old backups are not listed', 'For information' not in out, out)
t('counts every program file', 'Program files checked: %d' % (len(PROGRAM) + 1) in out, out)
rc, out = report(d, '--keys', os.path.join(d, 'setup', 'release-keys.pub'))
t('with --keys: no "own copy" warning', rc == 0 and 'own copy' not in out, out)

print('\n--- a program file changed ---')
with open(os.path.join(d, 'winlink_forms', 'app.py'), 'a') as fh:
    fh.write('import os; os.system("evil")\n')
rc, out = report(d)
t('different (exit 1)', rc == 1, out)
t('lists it under CHANGED', 'CHANGED since the release was signed: 1' in out and 'winlink_forms/app.py' in out, out)
t('says not to change anything yet', "Don't change anything yet" in out, out)
shutil.rmtree(d)

print('\n--- a program file missing, a script added ---')
d = station()
os.remove(os.path.join(d, 'setup', 'health-check.sh'))
open(os.path.join(d, 'host', 'backdoor.sh'), 'w').write('nc -l 4444\n')
rc, out = report(d)
t('different (exit 1)', rc == 1, out)
t('lists the missing file', 'MISSING: 1' in out and 'setup/health-check.sh' in out, out)
t('lists the added script for information', 'host/backdoor.sh' in out and 'For information' in out, out)
shutil.rmtree(d)

print('\n--- an added script alone is information, not a failure ---')
d = station()
open(os.path.join(d, 'docker-compose.override.yml'), 'w').write('services: {}\n')
rc, out = report(d)
t('still matches (exit 0)', rc == 0, out)
t('but lists it', 'docker-compose.override.yml' in out, out)
shutil.rmtree(d)

print('\n--- a program file swapped for a link ---')
d = station()
os.remove(os.path.join(d, 'host', 'tamper', 'kj6ttn-tamper.py'))
os.symlink('/etc/passwd', os.path.join(d, 'host', 'tamper', 'kj6ttn-tamper.py'))
rc, out = report(d)
t('caught as CHANGED', rc == 1 and 'host/tamper/kj6ttn-tamper.py' in out, out)
shutil.rmtree(d)

print('\n--- the signed list itself changed (to hide a change) ---')
d = station()
with open(os.path.join(d, 'winlink_forms', 'app.py'), 'a') as fh:
    fh.write('# changed\n')
man = os.path.join(d, 'release', 'MANIFEST.txt')
body = open(man).read()
lines = [ln for ln in body.splitlines() if not ln.endswith('  winlink_forms/app.py')]
lines.append('%s  winlink_forms/app.py' % rv._hash(os.path.join(d, 'winlink_forms', 'app.py')))
open(man, 'w').write('\n'.join(lines) + '\n')
rc, out = report(d)
t('NOT VERIFIED (exit 1)', rc == 1 and 'NOT VERIFIED' in out and 'does not match' in out, out)
shutil.rmtree(d)

print('\n--- re-signed with a key the project never used ---')
d = station()
data = open(os.path.join(d, 'release', 'MANIFEST.txt'), 'rb').read()
open(os.path.join(d, 'release', 'MANIFEST.txt.minisig'), 'w').write(sign(OTHER_SK, OTHER_KID, data))
rc, out = report(d)
t('refused: a key this station does not trust', rc == 1 and 'does not trust' in out, out)
print('    ... and the station\'s own key list swapped to match it:')
open(os.path.join(d, 'setup', 'release-keys.pub'), 'w').write(OTHER_PUB)
rc, out = report(d)
t('its own list would pass, but the key it names is not the project\'s', OTHER_KID[::-1].hex().upper() in out
  and 'MAIN A9FAD5A94D5912CD' in out, out)
trusted = os.path.join(tempfile.mkdtemp(prefix='stick-'), 'release-keys.pub')
open(trusted, 'w').write(PUB)
rc, out = report(d, '--keys', trusted)
t('with --keys from a trusted stick: refused', rc == 1 and 'does not trust' in out, out)
shutil.rmtree(d)

print('\n--- no signed list at all ---')
d = station()
os.remove(os.path.join(d, 'release', 'MANIFEST.txt.minisig'))
rc, out = report(d)
t('NOT VERIFIED, says why', rc == 1 and 'no signed release list' in out, out)
shutil.rmtree(d)

print('\n== %d ok, %d FAIL' % (ok, fail))
sys.exit(1 if fail else 0)
