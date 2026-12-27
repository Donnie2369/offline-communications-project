"""The boot stick image kept ready offline (17 Nov 2026): the Recovery Kit helper asks the project hub for
the image of this server's own version, checks the owner's signature and every fingerprint, unpacks it into
boot-sticks/<version>/, and keeps 10 GB (or 10% of the drive) free instead of the kit's 50 GB reserve.

    cd recovery_kit && python3 tests/test_bootstick_20261117.py
"""
import base64
import collections
import hashlib
import io
import json
import lzma
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import recovery_helper as rk  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (('  %s' % (detail,)) if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
except ImportError:
    print('  FAIL the cryptography package is needed to make test signatures (pip install cryptography)')
    sys.exit(1)

WORK = tempfile.mkdtemp(prefix='bootstick-kit-')
KIT, STATE, HUB = (os.path.join(WORK, x) for x in ('kit', 'state', 'hub'))
for d in (KIT, STATE, HUB):
    os.makedirs(d)
sk = Ed25519PrivateKey.generate()
kid = os.urandom(8)
pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
KEYS = os.path.join(WORK, 'release-keys.pub')
open(KEYS, 'w').write('untrusted comment: test key\n%s\n' % base64.b64encode(b'Ed' + kid + pk).decode())
rk.BOOTSTICK_KEYS = KEYS
rk.BOOTSTICK_HUB_DIR = HUB


def sign(blob, key=sk, key_id=kid):
    sig = key.sign(hashlib.blake2b(blob, digest_size=64).digest())
    trusted = 'timestamp:1\tfile:SHA256SUMS\thashed'
    glob = key.sign(sig + trusted.encode())
    return 'untrusted comment: sig\n%s\ntrusted comment: %s\n%s\n' % (
        base64.b64encode(b'ED' + key_id + sig).decode(), trusted, base64.b64encode(glob).decode())


VER = '2026.11.17.2-test'
NAME = 'kj6ttn-bootstick-%s.img' % VER
IMG = os.urandom(300 * 1024) + b'\0' * (700 * 1024)
XZ = lzma.compress(IMG)
SUMS = ('%s  %s\n%s  %s\n' % (hashlib.sha256(IMG).hexdigest(), NAME, hashlib.sha256(XZ).hexdigest(), NAME + '.xz')).encode()
FILES = {'https://objects.githubusercontent.com/img': XZ, 'https://objects.githubusercontent.com/sums': SUMS,
         'https://objects.githubusercontent.com/sig': sign(SUMS).encode()}
HUB_ANSWER = {'ok': True, 'version': VER, 'files': [
    {'name': NAME + '.xz', 'size': len(XZ), 'url': 'https://objects.githubusercontent.com/img'},
    {'name': 'SHA256SUMS', 'size': len(SUMS), 'url': 'https://objects.githubusercontent.com/sums'},
    {'name': 'SHA256SUMS.minisig', 'size': len(FILES['https://objects.githubusercontent.com/sig']), 'url': 'https://objects.githubusercontent.com/sig'}]}
SEEN = []


class Resp(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data)
        self.status = status
        self.headers = {'Content-Length': str(len(data))}


class FakeWeb:
    def __init__(self):
        self.hub = HUB_ANSWER
        self.cut_img_after = None

    def open(self, url, headers=None, method='GET'):
        SEEN.append((url, dict(headers or {})))
        if '/api/v1/bootstick' in url:
            if (headers or {}).get('Authorization') != 'Station st_0123456789abcdef:' + 'k' * 64:
                raise rk.urllib.error.HTTPError(url, 401, 'no', {}, None)
            return Resp(json.dumps(self.hub).encode())
        data = FILES[url]
        start = 0
        rng = (headers or {}).get('Range')
        if rng:
            start = int(rng.split('=')[1].rstrip('-'))
        body = data[start:]
        if url.endswith('/img') and self.cut_img_after is not None:
            body = body[:self.cut_img_after]
            self.cut_img_after = None
        return Resp(body, 206 if start else 200)

    def size(self, url):
        return len(FILES[url])


Disk = collections.namedtuple('Disk', 'total used free')
DISK = {'total': 64 * 10 ** 9, 'free': 30 * 10 ** 9}


def disk(_p):
    return Disk(DISK['total'], DISK['total'] - DISK['free'], DISK['free'])


MANIFEST = os.path.join(WORK, 'manifest.json')
json.dump({'categories': [{'id': 'boot-sticks', 'title': 'Boot sticks'}], 'items': [
    {'id': 'boot-stick-image', 'name': 'Boot stick image', 'category': 'boot-sticks', 'method': 'bootstick'}]},
    open(MANIFEST, 'w'))
web = FakeWeb()
h = rk.Helper(rk.Config({'KIT_ROOT': KIT, 'RECOVERY_STATE_DIR': STATE, 'RECOVERY_MANIFEST': MANIFEST}), web=web,
              sleep=lambda s: None, disk=disk)
item = h.manifest()['items'][0]


def run():
    h.run_item(item)
    return h.status['items']['boot-stick-image']


def want(**kw):
    json.dump(kw, open(os.path.join(STATE, rk.BOOTSTICK_WANT), 'w'))


print('--- before it knows anything ---')
st = run()
check('no version from the Manager yet: waits, no error', st['state'] == 'waiting' and 'version' in st['note'], st)
want(version=VER)
st = run()
check('not joined, an R&D image: waits, says a join code is needed, or to copy it by hand (26 Dec 2026)',
      st['state'] == 'waiting' and 'join code' in st['note'] and 'by hand' in st['note'], st)
check('... and it asked without a key', SEEN and 'Authorization' not in SEEN[-1][1], SEEN[-1:])
json.dump({'station_id': 'st_0123456789abcdef', 'hub_url': 'https://hub.example'}, open(os.path.join(HUB, 'state.json'), 'w'))
open(os.path.join(HUB, 'station.key'), 'w').write('k' * 64)

print('--- a 64 GB Pi card with 30 GB free: the 50 GB kit reserve does not block it ---')
check('the floor is 10 GB on a 64 GB card', h.bootstick_floor() == 10 * 10 ** 9, h.bootstick_floor())
web.cut_img_after = 1000                 # the connection drops part way: the next run resumes
st = run()
check('a dropped download fails this time and keeps the part', st['state'] == 'failed'
      and os.path.exists(os.path.join(KIT, 'boot-sticks', VER, NAME + '.xz.part')), st)
st = run()
dest = os.path.join(KIT, 'boot-sticks', VER)
check('the next run resumes and finishes', st['state'] == 'ok', st)
check('it asked the hub with the station key, for its own version',
      any('/api/v1/bootstick?version=%s' % VER in u and h_.get('Authorization', '').startswith('Station st_') for u, h_ in SEEN))
check('it resumed with a Range request', any(h_.get('Range') for u, h_ in SEEN if u.endswith('/img')))
check('the unpacked image is in boot-sticks/<version>/ (where the writer looks)',
      open(os.path.join(dest, NAME), 'rb').read() == IMG)
check('the signed list and its signature are kept beside it', os.path.isfile(os.path.join(dest, 'SHA256SUMS'))
      and os.path.isfile(os.path.join(dest, 'SHA256SUMS.minisig')))
check('the compressed download is removed after unpacking (space)', not os.path.exists(os.path.join(dest, NAME + '.xz')))
check('the note says ready, checked', 'ready' in st['note'] and 'checked' in st['note'], st['note'])
n = len(SEEN)
st = run()
check('next time: up to date, nothing downloaded', 'up to date' in st['note'] and len(SEEN) == n, st)

print('--- review, 17 Nov: only GitHub addresses, nothing public before the signature checks ---')
VERX = '2026.11.17.3-test'
want(version=VERX)
saved_hub = web.hub
web.hub = {'ok': True, 'version': VERX, 'files': [
    {'name': 'kj6ttn-bootstick-%s.img.xz' % VERX, 'size': 10, 'url': 'https://objects.githubusercontent.com/img'},
    {'name': 'SHA256SUMS', 'size': 10, 'url': 'file:///app/submissions/manager/hub/station.key'},
    {'name': 'SHA256SUMS.minisig', 'size': 10, 'url': 'https://objects.githubusercontent.com/sig'}]}
st = run()
check('a file:// address from the hub is refused before anything is fetched', st['state'] == 'failed'
      and 'not GitHub' in st['error'] and not os.path.exists(os.path.join(KIT, 'boot-sticks', VERX)), st)
web.hub['files'][1]['url'] = 'http://192.168.1.5/SHA256SUMS'
st = run()
check('a plain http or LAN address is refused too', st['state'] == 'failed' and 'not GitHub' in st['error'], st)
web.hub = saved_hub
want(version=VER)

print('--- a bad signature or a tampered image is never kept ---')
VER2 = '2026.11.18-test'
NAME2 = 'kj6ttn-bootstick-%s.img' % VER2
SUMS2 = ('%s  %s\n%s  %s\n' % (hashlib.sha256(IMG).hexdigest(), NAME2, hashlib.sha256(XZ).hexdigest(), NAME2 + '.xz')).encode()
other = Ed25519PrivateKey.generate()
FILES['https://objects.githubusercontent.com/sums2'] = SUMS2
FILES['https://objects.githubusercontent.com/sig2'] = sign(SUMS2, other, os.urandom(8)).encode()
web.hub = {'ok': True, 'version': VER2, 'files': [
    {'name': NAME2 + '.xz', 'size': len(XZ), 'url': 'https://objects.githubusercontent.com/img'},
    {'name': 'SHA256SUMS', 'size': len(SUMS2), 'url': 'https://objects.githubusercontent.com/sums2'},
    {'name': 'SHA256SUMS.minisig', 'size': len(FILES['https://objects.githubusercontent.com/sig2']), 'url': 'https://objects.githubusercontent.com/sig2'}]}
want(version=VER2)
st = run()
check('signed by someone else: refused, no image kept', st['state'] == 'failed' and 'not signed' in st['error']
      and not os.path.exists(os.path.join(KIT, 'boot-sticks', VER2, NAME2)), st)
check('and nothing from it reached the public Recovery Kit folder', not os.path.exists(os.path.join(KIT, 'boot-sticks', VER2)))
FILES['https://objects.githubusercontent.com/sig2'] = sign(SUMS2).encode()
web.hub['files'][2]['size'] = len(FILES['https://objects.githubusercontent.com/sig2'])
FILES['https://objects.githubusercontent.com/img'] = XZ[:-10] + b'0123456789'
st = run()
check('a download that doesn\'t match its signed fingerprint is thrown away', st['state'] == 'failed'
      and not os.path.exists(os.path.join(KIT, 'boot-sticks', VER2, NAME2)), st)
FILES['https://objects.githubusercontent.com/img'] = XZ

print('--- not enough room, switched off, nothing published ---')
VER3 = '2026.11.19-test'
want(version=VER3)
web.hub = {'ok': True, 'version': VER3, 'files': [dict(f, name=f['name'].replace(VER2, VER3)) for f in web.hub['files']]}
web.hub['files'][0]['size'] = 1347598652        # the real image's size
DISK['free'] = 11 * 10 ** 9
st = run()
check('11 GB free: waits, says how much is needed and kept free', st['state'] == 'waiting' and 'not enough room' in st['note'], st)
DISK['free'] = 30 * 10 ** 9
want(version=VER3, off=True)
st = run()
check('switched off on the card: does nothing, says so', st['state'] == 'off', st)
want(version=VER3)
web.hub = {'ok': True, 'version': VER3, 'none': True, 'note': 'No boot stick image for this version has been published yet.'}
st = run()
check('nothing published for this version: waits with the hub\'s words', st['state'] == 'waiting'
      and 'published' in st['note'], st)
DISK['total'] = 2 * 10 ** 12
check('a 2 TB drive keeps 10% free (200 GB), not 10 GB', h.bootstick_floor() == 200 * 10 ** 9, h.bootstick_floor())
DISK['total'] = 64 * 10 ** 9

print('--- review, 17 Nov: the floor is never shared with other downloads; a checked download is not fetched twice ---')
check('the kit reserve is still the normal one while nothing runs', h.reserve() == int(max(50 * 10 ** 9, DISK['total'] * 0.05)))
VER5 = '2026.11.20-test'
NAME5 = 'kj6ttn-bootstick-%s.img' % VER5
SUMS5 = ('%s  %s\n%s  %s\n' % (hashlib.sha256(IMG).hexdigest(), NAME5, hashlib.sha256(XZ).hexdigest(), NAME5 + '.xz')).encode()
FILES['https://objects.githubusercontent.com/sums5'] = SUMS5
FILES['https://objects.githubusercontent.com/sig5'] = sign(SUMS5).encode()
web.hub = {'ok': True, 'version': VER5, 'files': [
    {'name': NAME5 + '.xz', 'size': len(XZ), 'url': 'https://objects.githubusercontent.com/img'},
    {'name': 'SHA256SUMS', 'size': len(SUMS5), 'url': 'https://objects.githubusercontent.com/sums5'},
    {'name': 'SHA256SUMS.minisig', 'size': len(FILES['https://objects.githubusercontent.com/sig5']),
     'url': 'https://objects.githubusercontent.com/sig5'}]}
d5 = os.path.join(KIT, 'boot-sticks', VER5)
os.makedirs(d5)
open(os.path.join(d5, NAME5 + '.xz'), 'wb').write(XZ)       # left by a run paused while unpacking
want(version=VER5)
SEEN.clear()
st = run()
check('a checked .xz already there is unpacked, not downloaded again', st['state'] == 'ok'
      and not any(u.endswith('/img') for u, _h in SEEN), (st, [u for u, _h in SEEN]))
real_checkpoint = h.checkpoint
VER6 = '2026.11.21-test'
NAME6 = 'kj6ttn-bootstick-%s.img' % VER6
SUMS6 = ('%s  %s\n%s  %s\n' % (hashlib.sha256(IMG).hexdigest(), NAME6, hashlib.sha256(XZ).hexdigest(), NAME6 + '.xz')).encode()
FILES['https://objects.githubusercontent.com/sums6'] = SUMS6
FILES['https://objects.githubusercontent.com/sig6'] = sign(SUMS6).encode()
web.hub = {'ok': True, 'version': VER6, 'files': [
    {'name': NAME6 + '.xz', 'size': len(XZ), 'url': 'https://objects.githubusercontent.com/img'},
    {'name': 'SHA256SUMS', 'size': len(SUMS6), 'url': 'https://objects.githubusercontent.com/sums6'},
    {'name': 'SHA256SUMS.minisig', 'size': len(FILES['https://objects.githubusercontent.com/sig6']),
     'url': 'https://objects.githubusercontent.com/sig6'}]}
want(version=VER6)
calls = {'n': 0}


def cancel_in_unpack(item_id=None):
    calls['n'] += 1
    if item_id and os.path.exists(os.path.join(KIT, 'boot-sticks', VER6, NAME6 + '.part')):
        raise rk.Cancelled('cancelled on the Manager')
    return real_checkpoint(item_id)


h.checkpoint = cancel_in_unpack
st = run()
h.checkpoint = real_checkpoint
check('cancelled while unpacking: no half image left in the public folder', st['state'] == 'cancelled'
      and not os.path.exists(os.path.join(KIT, 'boot-sticks', VER6, NAME6 + '.part'))
      and not os.path.exists(os.path.join(KIT, 'boot-sticks', VER6, NAME6)), st)

print('--- re-review, 17 Nov: a cancel sticks; a part longer than the file is started again ---')
from datetime import datetime, timezone  # noqa: E402
check('after a cancel the image is not due again by itself', not h.due(item, datetime.now(timezone.utc)))
want(version='2026.12.1-test')
h.status['items']['boot-stick-image']['state'] = 'ok'
check('a new version (not cancelled) is due at once', h.due(item, datetime.now(timezone.utc)))
big = os.path.join(WORK, 'fetchtest')
os.makedirs(big)
open(os.path.join(big, 'x.bin.part'), 'wb').write(b'z' * (len(SUMS) + 50))
r = h.fetch({'name': 'x.bin', 'url': 'https://objects.githubusercontent.com/sums', 'size': len(SUMS)}, big, 0)
check('a leftover part longer than the file is thrown away and fetched again', open(os.path.join(big, 'x.bin'), 'rb').read() == SUMS)

print('--- the signature tool and keys are the project\'s own ---')
TOP = os.path.dirname(os.path.dirname(HERE))
check('recovery_kit/release_verify.py is setup/release_verify.py',
      open(os.path.join(TOP, 'setup', 'release_verify.py'), 'rb').read()
      == open(os.path.join(TOP, 'recovery_kit', 'release_verify.py'), 'rb').read())
check('recovery_kit/release-keys.pub is setup/release-keys.pub',
      open(os.path.join(TOP, 'setup', 'release-keys.pub'), 'rb').read()
      == open(os.path.join(TOP, 'recovery_kit', 'release-keys.pub'), 'rb').read())
check('the Dockerfile copies both in', 'release_verify.py release-keys.pub' in open(os.path.join(TOP, 'recovery_kit', 'Dockerfile')).read())

print()
if fails:
    print('%d FAILURE(S):' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED')
