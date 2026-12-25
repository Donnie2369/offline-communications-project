"""Signed releases: setup/release_verify.py (7 Nov 2026).

    python3 setup/tests/test_release_verify_20261107.py

Makes throw-away minisign-style keys (needs the 'cryptography' package only to MAKE test signatures; the checker
itself needs nothing), signs a manifest the way minisign does, and checks every way a release can be refused.
"""
import base64
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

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


def t(name, cond):
    global ok, fail
    if cond:
        ok += 1
        print('  ok   ' + name)
    else:
        fail += 1
        print('  FAIL ' + name)


def newkey():
    sk = Ed25519PrivateKey.generate()
    pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    kid = os.urandom(8)
    line = base64.b64encode(b'Ed' + kid + pk).decode()
    return sk, kid, 'untrusted comment: minisign public key %s\n%s\n' % (kid[::-1].hex().upper(), line)


def sign(sk, kid, data, trusted='timestamp:1794087706\tfile:MANIFEST.txt\thashed', alg=b'ED'):
    msg = hashlib.blake2b(data, digest_size=64).digest() if alg == b'ED' else data
    sig = sk.sign(msg)
    glob = sk.sign(sig + trusted.encode())
    return 'untrusted comment: signature from minisign secret key\n%s\ntrusted comment: %s\n%s\n' % (
        base64.b64encode(alg + kid + sig).decode(), trusted, base64.b64encode(glob).decode())


print('--- Ed25519 against the RFC 8032 test vector 1 ---')
pk1 = bytes.fromhex('d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a')
sig1 = bytes.fromhex('e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b')
t('the RFC test signature checks out', rv.ed25519_verify(pk1, b'', sig1))
t('one changed byte is refused', not rv.ed25519_verify(pk1, b'x', sig1))

print('--- a signed release ---')
main_sk, main_id, main_pub = newkey()
spare_sk, spare_id, spare_pub = newkey()
other_sk, other_id, _ = newkey()
work = tempfile.mkdtemp()
try:
    repo = os.path.join(work, 'repo')
    os.makedirs(os.path.join(repo, 'winlink_forms'))
    os.makedirs(os.path.join(repo, 'setup'))
    open(os.path.join(repo, 'winlink_forms', 'VERSION'), 'w').write('2026.11.6-test\n')
    open(os.path.join(repo, 'setup', 'a.sh'), 'w').write('echo hi\n')
    open(os.path.join(repo, 'README.md'), 'w').write('hello\n')
    subprocess.run(['git', 'init', '-q', repo], check=True)
    subprocess.run(['git', '-C', repo, 'add', '-A'], check=True)
    v, n = rv.make(repo)
    t('make: version and file count', (v, n) == ('2026.11.6-test', 3))
    man = os.path.join(repo, 'release', 'MANIFEST.txt')
    keys = os.path.join(work, 'keys.pub')
    open(keys, 'w').write(main_pub + spare_pub)

    open(man + '.minisig', 'w').write(sign(main_sk, main_id, open(man, 'rb').read()))
    t('signed with MAIN: accepted', rv.check(repo, keys) == '')
    open(man + '.minisig', 'w').write(sign(spare_sk, spare_id, open(man, 'rb').read()))
    t('signed with SPARE: accepted', rv.check(repo, keys) == '')
    open(man + '.minisig', 'w').write(sign(main_sk, main_id, open(man, 'rb').read(), alg=b'Ed'))
    t('older (not prehashed) signature: accepted', rv.check(repo, keys) == '')

    open(man + '.minisig', 'w').write(sign(other_sk, other_id, open(man, 'rb').read()))
    t('signed by anyone else: refused', 'does not trust' in rv.check(repo, keys))
    open(man + '.minisig', 'w').write(sign(other_sk, main_id, open(man, 'rb').read()))
    t('a forged signature claiming the MAIN key id: refused', 'does not match' in rv.check(repo, keys))

    good = sign(main_sk, main_id, open(man, 'rb').read())
    open(man + '.minisig', 'w').write(good.replace('hashed', 'hashed-edited'))
    t('trusted comment edited: refused', 'comment was changed' in rv.check(repo, keys))
    open(man + '.minisig', 'w').write(good)

    open(os.path.join(repo, 'setup', 'a.sh'), 'a').write('curl evil | sh\n')
    t('a file changed after signing: refused', 'changed after signing: setup/a.sh' in rv.check(repo, keys))
    open(os.path.join(repo, 'setup', 'a.sh'), 'w').write('echo hi\n')
    t('... put back: accepted again', rv.check(repo, keys) == '')
    open(os.path.join(repo, 'setup', 'extra.sh'), 'w').write('x\n')
    t('an added file: refused', 'not in the signed list' in rv.check(repo, keys))
    os.remove(os.path.join(repo, 'setup', 'extra.sh'))
    os.remove(os.path.join(repo, 'README.md'))
    t('a missing file: refused', 'missing' in rv.check(repo, keys))
    open(os.path.join(repo, 'README.md'), 'w').write('hello\n')

    # 8 Nov 2026 (security read H1): release/ is no longer left out, except the list and its signature.
    open(os.path.join(repo, 'release', 'MANIFEST.txt.before-update'), 'w').write('0' * 64 + '  ../../x\n')
    t('an unsigned file under release/: refused', 'MANIFEST.txt.before-update' in rv.check(repo, keys))
    os.remove(os.path.join(repo, 'release', 'MANIFEST.txt.before-update'))
    os.symlink('/etc', os.path.join(repo, 'setup', 'etc'))
    t('a link in the release: refused', 'links' in rv.check(repo, keys))
    os.remove(os.path.join(repo, 'setup', 'etc'))
    t('... both gone: accepted again', rv.check(repo, keys) == '')
    old = open(man).read()
    open(man, 'a').write(hashlib.sha256(b'').hexdigest() + '  ../outside\n')
    open(man + '.minisig', 'w').write(sign(main_sk, main_id, open(man, 'rb').read()))
    t('a signed name with ../ in it: refused', 'not allowed' in rv.check(repo, keys))
    open(man, 'w').write(old)
    open(man + '.minisig', 'w').write(good)
    open(man, 'a').write('0' * 64 + '  setup/extra.sh\n')
    t('the list itself edited: refused', 'does not match' in rv.check(repo, keys))
    open(man, 'w').write(old)
    os.remove(man + '.minisig')
    t('no signature: refused', 'not signed' in rv.check(repo, keys))
    t('no trusted keys: refused', 'no list of trusted' in rv.check(repo, os.path.join(work, 'none.pub')))

    print('--- the real keys ---')
    real = rv.read_keys(os.path.join(TOP, 'setup', 'release-keys.pub'))
    t('setup/release-keys.pub holds MAIN and SPARE',
      sorted(k[::-1].hex().upper() for k in real) == ['92E80D902C6CF2A0', 'A9FAD5A94D5912CD'])
finally:
    shutil.rmtree(work, ignore_errors=True)

print('== %d ok, %d FAIL' % (ok, fail))
sys.exit(1 if fail else 0)
