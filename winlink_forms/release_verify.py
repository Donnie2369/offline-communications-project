#!/usr/bin/env python3
"""Signed releases (7 Nov 2026, review S1).

Every release carries release/MANIFEST.txt (the SHA-256 of every file) and release/MANIFEST.txt.minisig, the project
owner's signature on it, made offline with minisign.  A station checks both before it installs anything:

    python3 setup/release_verify.py check <unpacked folder> --keys <setup/release-keys.pub>
        exit 0: signed by a trusted key, and every file matches;  exit 1: refused (the reason is printed)

    python3 setup/release_verify.py installed <station folder> [--keys <trusted key list>]
        a RUNNING station: is every program file still the one the signed release holds?  Reads only.
        exit 0: signed, and nothing changed or missing;  exit 1: something to look at (listed)

    python3 setup/release_verify.py make <repository folder>
        writes release/MANIFEST.txt from the files git tracks (the release step; the owner then signs it)

The trusted keys are setup/release-keys.pub: the MAIN key and a SPARE kept locked away, so a lost or exposed MAIN key
never strands a station.  A station checks with the keys it already has, never with keys from the download.

Plain Python 3, nothing to install (Ed25519 from RFC 8032; BLAKE2b from hashlib), so it works on a Pi with no internet.
"""
import base64
import hashlib
import os
import subprocess
import sys

# ---------- Ed25519 signature check (RFC 8032, section 5.1.7) ----------
_P = 2 ** 255 - 19
_Q = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _inv(x):
    return pow(x, _P - 2, _P)


def _recover_x(y, sign):
    if y >= _P:
        return None
    x2 = (y * y - 1) * _inv(_D * y * y + 1)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _I % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


_GY = 4 * _inv(5) % _P
_G = (_recover_x(_GY, 0), _GY, 1, _recover_x(_GY, 0) * _GY % _P)


def _add(a, b):
    A = (a[1] - a[0]) * (b[1] - b[0]) % _P
    B = (a[1] + a[0]) * (b[1] + b[0]) % _P
    C = 2 * a[3] * b[3] * _D % _P
    Dd = 2 * a[2] * b[2] % _P
    E, F, G, H = B - A, Dd - C, Dd + C, B + A
    return (E * F % _P, G * H % _P, F * G % _P, E * H % _P)


def _mul(s, pt):
    q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            q = _add(q, pt)
        pt = _add(pt, pt)
        s >>= 1
    return q


def _equal(a, b):
    return (a[0] * b[2] - b[0] * a[2]) % _P == 0 and (a[1] * b[2] - b[1] * a[2]) % _P == 0


def _decompress(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, 'little')
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    return None if x is None else (x, y, 1, x * y % _P)


def ed25519_verify(public, msg, sig):
    if len(public) != 32 or len(sig) != 64:
        return False
    A = _decompress(public)
    R = _decompress(sig[:32])
    if A is None or R is None:
        return False
    s = int.from_bytes(sig[32:], 'little')
    if s >= _Q:
        return False
    h = int.from_bytes(hashlib.sha512(sig[:32] + public + msg).digest(), 'little') % _Q
    return _equal(_mul(s, _G), _add(R, _mul(h, A)))


# ---------- minisign files ----------
def read_keys(path):
    """{key id (8 bytes): public key (32 bytes)} from a file of minisign public keys."""
    keys = {}
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('untrusted comment:'):
            continue
        raw = base64.b64decode(line)
        if len(raw) == 42 and raw[:2] == b'Ed':
            keys[raw[2:10]] = raw[10:]
    return keys


def verify_minisig(data, sig_text, keys):
    """'' when data is signed by one of keys, else the reason.  Returns (reason, key id hex, trusted comment)."""
    lines = [ln.rstrip('\r') for ln in sig_text.splitlines() if ln.strip()]
    if len(lines) < 4 or not lines[0].startswith('untrusted comment:') or not lines[2].startswith('trusted comment: '):
        return 'the signature file is not a minisign signature', '', ''
    try:
        raw = base64.b64decode(lines[1])
        glob = base64.b64decode(lines[3])
    except ValueError:
        return 'the signature file is damaged', '', ''
    if len(raw) != 74 or len(glob) != 64:
        return 'the signature file is damaged', '', ''
    alg, key_id, sig = raw[:2], raw[2:10], raw[10:]
    kid = key_id[::-1].hex().upper()
    if key_id not in keys:
        return 'signed by a key this station does not trust (%s)' % kid, kid, ''
    pk = keys[key_id]
    if alg == b'ED':
        signed = hashlib.blake2b(data, digest_size=64).digest()
    elif alg == b'Ed':
        signed = data
    else:
        return 'unknown signature type', kid, ''
    if not ed25519_verify(pk, signed, sig):
        return 'the signature does not match the files (changed after signing?)', kid, ''
    trusted = lines[2][len('trusted comment: '):]
    if not ed25519_verify(pk, sig + trusted.encode('utf-8'), glob):
        return 'the signature comment was changed', kid, ''
    return '', kid, trusted


# ---------- the manifest ----------
SKIP_TOP = ('release', '.git')
# 8 Nov 2026 (security read H1): only these two files under release/ are left out of the comparison; any other
# file there is refused like any other unsigned file.
RELEASE_FILES = ('release/MANIFEST.txt', 'release/MANIFEST.txt.minisig')


def safe_name(rel):
    """A listed name must stay inside the folder: no leading /, no '..' or '.' parts, no control characters."""
    if not rel or rel.startswith('/') or '\\' in rel or any(ord(c) < 32 or ord(c) == 127 for c in rel):
        return False
    return all(p not in ('', '.', '..') for p in rel.split('/'))


def _hash(path):
    h = hashlib.sha256()
    if os.path.islink(path):
        h.update(os.readlink(path).encode('utf-8'))
    else:
        with open(path, 'rb') as f:
            for chunk in iter(lambda: f.read(1 << 20), b''):
                h.update(chunk)
    return h.hexdigest()


def tree_files(top, skip=SKIP_TOP):
    out = []
    for root, dirs, files in os.walk(top):
        rel = os.path.relpath(root, top)
        if rel == '.':
            dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            out.append(os.path.normpath(os.path.join(rel, name)).replace(os.sep, '/'))
        for d in list(dirs):
            if os.path.islink(os.path.join(root, d)):
                out.append(os.path.normpath(os.path.join(rel, d)).replace(os.sep, '/'))
                dirs.remove(d)
    return sorted(out)


def make(top):
    files = subprocess.run(['git', '-C', top, 'ls-files', '-z'], check=True, capture_output=True).stdout.decode('utf-8')
    files = sorted(f for f in files.split('\0') if f and f.split('/')[0] not in SKIP_TOP)
    version = open(os.path.join(top, 'winlink_forms', 'VERSION'), encoding='utf-8').read().strip()
    lines = ['# Offline Communications Project release manifest',
             '# version: %s' % version,
             '# files: %d' % len(files)]
    for f in files:
        lines.append('%s  %s' % (_hash(os.path.join(top, f)), f))
    os.makedirs(os.path.join(top, 'release'), exist_ok=True)
    with open(os.path.join(top, 'release', 'MANIFEST.txt'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')
    return version, len(files)


def check(top, keys_path):
    """'' when the unpacked release at top is signed by a trusted key and every file matches; else the reason."""
    man = os.path.join(top, 'release', 'MANIFEST.txt')
    sig = man + '.minisig'
    if not os.path.isfile(keys_path):
        return "this station has no list of trusted release keys (%s)" % keys_path
    if not os.path.isfile(man) or not os.path.isfile(sig):
        return 'this release is not signed'
    keys = read_keys(keys_path)
    if not keys:
        return 'the list of trusted release keys is empty'
    data = open(man, 'rb').read()
    why, kid, _ = verify_minisig(data, open(sig, encoding='utf-8').read(), keys)
    if why:
        return why
    want = {}
    for line in data.decode('utf-8').splitlines():
        if not line or line.startswith('#'):
            continue
        digest, _, path = line.partition('  ')
        if not safe_name(path) or path.split('/')[0] == 'release':
            return 'the signed list has a name that is not allowed: %s' % path[:120]
        want[path] = digest
    have = [f for f in tree_files(top, skip=('.git',)) if f not in RELEASE_FILES]
    links = [f for f in have if os.path.islink(os.path.join(top, f))]
    if links:
        return 'the release holds links, which are not allowed: %s' % ', '.join(links[:5])
    extra = [f for f in have if f not in want]
    missing = [f for f in want if f not in set(have)]
    if extra:
        return 'files that are not in the signed list: %s' % ', '.join(extra[:5])
    if missing:
        return 'files missing from the download: %s' % ', '.join(missing[:5])
    for f in have:
        if _hash(os.path.join(top, f)) != want[f]:
            return 'a file was changed after signing: %s' % f
    return ''


# ---------- a running station against its signed list (15 Dec 2026, the owner: "is the station clean?") ----------
# Reads only.  The signed list must check out; then every file it names must be there and unchanged.  Files the list
# doesn't name are the station's own (its settings, messages, library ...): only program-like ones in the program
# folders are listed, for information, because a station is expected to have some (its .env, its own compose files).
INFO_EXT = ('.py', '.sh', '.js', '.html', '.css', '.conf', '.yml', '.yaml', '.service', '.timer', '.php', '.twig',
            '.pl', '.rb', '.so', '.exe', '.ps1', '.bat')
INFO_SKIP = ('data', '.git', 'release', '__pycache__', 'node_modules')
KNOWN_KEYS = 'MAIN A9FAD5A94D5912CD, SPARE 92E80D902C6CF2A0'


def installed(top, keys_path):
    """Compare a running station with its signed list.  Returns a dict; 'problem' is '' only when all is well."""
    r = {'problem': '', 'kid': '', 'comment': '', 'version': '', 'checked': 0, 'changed': [], 'missing': [],
         'unreadable': [], 'extra': []}
    man = os.path.join(top, 'release', 'MANIFEST.txt')
    sig = man + '.minisig'
    if not os.path.isfile(keys_path):
        r['problem'] = 'no list of trusted release keys at %s' % keys_path
        return r
    if not os.path.isfile(man) or not os.path.isfile(sig):
        r['problem'] = 'this station has no signed release list (release/MANIFEST.txt and its .minisig)'
        return r
    keys = read_keys(keys_path)
    if not keys:
        r['problem'] = 'the list of trusted release keys is empty'
        return r
    data = open(man, 'rb').read()
    why, r['kid'], r['comment'] = verify_minisig(data, open(sig, encoding='utf-8').read(), keys)
    if why:
        r['problem'] = 'the release list itself: ' + why
        return r
    want = {}
    for line in data.decode('utf-8').splitlines():
        if line.startswith('# version:'):
            r['version'] = line.split(':', 1)[1].strip()
        if not line or line.startswith('#'):
            continue
        digest, _, path = line.partition('  ')
        if not safe_name(path) or path.split('/')[0] == 'release':
            r['problem'] = 'the signed list has a name that is not allowed: %s' % path[:120]
            return r
        want[path] = digest
    for f in sorted(want):
        full = os.path.join(top, f)
        if not os.path.lexists(full):
            r['missing'].append(f)
            continue
        if os.path.islink(full) and not os.path.lexists(os.path.realpath(full)):
            r['changed'].append(f)
            continue
        try:
            if _hash(full) != want[f]:
                r['changed'].append(f)
        except OSError:
            r['unreadable'].append(f)
        r['checked'] += 1
    folders = {f.split('/')[0] for f in want if '/' in f}
    for f in tree_files(top, skip=INFO_SKIP):
        parts = f.split('/')
        if f in want or f in RELEASE_FILES or (len(parts) > 1 and parts[0] not in folders):
            continue
        if any(p in INFO_SKIP or p.startswith('before') or '.bak' in p for p in parts[:-1]):
            continue
        if f.lower().endswith(INFO_EXT):
            r['extra'].append(f)
    if r['changed'] or r['missing'] or r['unreadable']:
        r['problem'] = 'files differ from the signed release'
    return r


def installed_report(top, keys_path, own_keys):
    r = installed(top, keys_path)
    print('Station folder: %s' % os.path.abspath(top))
    print('Trusted keys:   %s%s' % (keys_path, '  (this station\'s own copy)' if own_keys else ''))
    if own_keys:
        print('  For a station you suspect, run this from a trusted USB stick with --keys <the stick\'s key list>:')
        print('  a changed station could have changed its own key list and this program too.')
    if r['kid']:
        print('Signed by key:  %s  (the project\'s keys: %s)' % (r['kid'], KNOWN_KEYS))
    if r['version']:
        print('Release:        %s' % r['version'])
    if r['problem'] and not (r['changed'] or r['missing'] or r['unreadable']):
        print('\nNOT VERIFIED: %s' % r['problem'])
        return 1
    print('Program files checked: %d' % r['checked'])
    for label, items, note in (('CHANGED since the release was signed', r['changed'], ''),
                               ('MISSING', r['missing'], ''),
                               ('COULD NOT READ', r['unreadable'], ' (run it again with sudo in front)')):
        if items:
            print('\n%s: %d%s' % (label, len(items), note))
            for f in items[:50]:
                print('  ' + f)
            if len(items) > 50:
                print('  ... and %d more' % (len(items) - 50))
    if r['extra']:
        print('\nFor information: %d program-like file(s) in the program folders that the release does not hold.'
              % len(r['extra']))
        print('Some are expected (this station\'s own settings); look at any you don\'t recognise:')
        for f in r['extra'][:30]:
            print('  ' + f)
        if len(r['extra']) > 30:
            print('  ... and %d more' % (len(r['extra']) - 30))
    if r['problem']:
        print('\nRESULT: DIFFERENT. Some program files are not the ones the project signed (listed above).')
        print('Don\'t change anything yet: note the list (event recorder, ICS-214) and tell the project team.')
        return 1
    print('\nRESULT: MATCHES. Every program file is the one in the signed release %s.' % r['version'])
    print('This covers the program files only: not the settings, accounts, Docker images or Ubuntu itself.')
    return 0


def main(argv):
    if len(argv) >= 2 and argv[0] == 'make':
        v, n = make(argv[1])
        print('release/MANIFEST.txt written: version %s, %d files.  Sign it with:  minisign -S -s main.key -m MANIFEST.txt' % (v, n))
        return 0
    if len(argv) in (2, 4) and argv[0] == 'installed' and (len(argv) == 2 or argv[2] == '--keys'):
        own = len(argv) == 2
        keys = os.path.join(argv[1], 'setup', 'release-keys.pub') if own else argv[3]
        return installed_report(argv[1], keys, own)
    if len(argv) >= 4 and argv[0] == 'check' and argv[2] == '--keys':
        why = check(argv[1], argv[3])
        if why:
            print('NOT SIGNED CORRECTLY: ' + why)
            return 1
        print('Signed by the project owner; every file matches.')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
