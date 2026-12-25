"""The boot stick writer (17 Nov 2026): which sticks it refuses, the signed image, and a whole write
onto a stand-in stick (a plain file), read back and given its files.

    python3 host/bootstick-writer/tests/test_bootstick_writer_20261117.py
"""
import base64
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
except ImportError:
    print('  FAIL the cryptography package is needed to make test signatures (pip install cryptography)')
    sys.exit(1)

tmp = tempfile.mkdtemp(prefix='bswriter-')
data = os.path.join(tmp, 'data')
os.makedirs(os.path.join(data, 'forms', 'submissions', 'manager', 'bootstick', 'requests'))
images = os.path.join(data, 'recovery-kit', 'boot-sticks')
lib = os.path.join(tmp, 'lib')
os.makedirs(lib)
shutil.copy(os.path.join(REPO, 'setup', 'release_verify.py'), lib)

sk = Ed25519PrivateKey.generate()
kid = os.urandom(8)
pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
keys = os.path.join(lib, 'release-keys.pub')
open(keys, 'w').write('untrusted comment: test key\n%s\n' % base64.b64encode(b'Ed' + kid + pk).decode())


def sign(blob):
    sig = sk.sign(hashlib.blake2b(blob, digest_size=64).digest())
    trusted = 'timestamp:1\tfile:SHA256SUMS\thashed'
    glob = sk.sign(sig + trusted.encode())
    return 'untrusted comment: sig\n%s\ntrusted comment: %s\n%s\n' % (
        base64.b64encode(b'ED' + kid + sig).decode(), trusted, base64.b64encode(glob).decode())


VER = '2026.11.17-test'
folder = os.path.join(images, VER)
os.makedirs(folder)
img = os.path.join(folder, 'kj6ttn-bootstick-%s.img' % VER)
blob = os.urandom(3 * 1024 * 1024 + 123)
open(img, 'wb').write(blob)
sums = ('%s  kj6ttn-bootstick-%s.img\n' % (hashlib.sha256(blob).hexdigest(), VER)).encode()
open(os.path.join(folder, 'SHA256SUMS'), 'wb').write(sums)
open(os.path.join(folder, 'SHA256SUMS.minisig'), 'w').write(sign(sums))
fz = os.path.join(data, 'forms', 'submissions', 'manager', 'forms_versions')
os.makedirs(fz)
open(os.path.join(fz, 'v1.zip'), 'wb').write(b'PK\x05\x06' + b'\0' * 18)

os.environ.update(KJ6TTN_BOOTSTICK_TEST='1', KJ6TTN_DATA=data, KJ6TTN_BOOTSTICK_IMAGES=images, KJ6TTN_RELEASE_KEYS=keys, KJ6TTN_LIB=lib)
loader = importlib.machinery.SourceFileLoader('writer', os.path.join(REPO, 'host', 'bootstick-writer', 'kj6ttn-bootstick-writer'))
spec = importlib.util.spec_from_loader('writer', loader)
w = importlib.util.module_from_spec(spec)
loader.exec_module(w)

GB = 1_000_000_000
DEVICES = [
    {'name': 'sda', 'path': '/dev/sda', 'type': 'disk', 'size': 500 * GB, 'tran': 'sata', 'rm': False, 'model': 'SSD',
     'children': [{'path': '/dev/sda2', 'mountpoints': ['/'], 'fstype': 'ext4'}]},
    {'name': 'sdb', 'path': '/dev/sdb', 'type': 'disk', 'size': 32 * GB, 'tran': 'usb', 'rm': True, 'vendor': 'SanDisk',
     'model': 'Ultra', 'serial': 'SPARE1', 'children': [{'path': '/dev/sdb1', 'fstype': 'exfat', 'label': 'STUFF'}]},
    {'name': 'sdc', 'path': '/dev/sdc', 'type': 'disk', 'size': 32 * GB, 'tran': 'usb', 'rm': True, 'serial': 'MSG1',
     'children': [{'path': '/dev/sdc1', 'fstype': 'exfat', 'label': 'AUXCOM-1', 'mountpoints': ['/media/kj6ttn-usb/aa']}]},
    {'name': 'sdd', 'path': '/dev/sdd', 'type': 'disk', 'size': 2000 * GB, 'tran': 'usb', 'rm': False, 'serial': 'BAK1',
     'children': [{'path': '/dev/sdd1', 'fstype': 'ext4', 'label': 'KJ6TTN-DATA1'}]},
    {'name': 'sde', 'path': '/dev/sde', 'type': 'disk', 'size': 8 * GB, 'tran': 'usb', 'rm': True, 'serial': 'SMALL',
     'children': []},
    {'name': 'sdf', 'path': '/dev/sdf', 'type': 'disk', 'size': 64 * GB, 'tran': 'usb', 'rm': True, 'serial': 'USED',
     'children': [{'path': '/dev/sdf1', 'fstype': 'ext4', 'mountpoints': ['/srv/other']}]},
    {'name': 'sdg', 'path': '/dev/sdg', 'type': 'disk', 'size': 16 * GB - 600_000_000, 'tran': 'usb', 'rm': True,
     'serial': 'OLDBOOT', 'children': [{'path': '/dev/sdg1', 'fstype': 'vfat', 'label': 'KJ6TTNBOOT'}]},
]
PEEK = {'/dev/sdc1': 'handoff', '/dev/sdd1': 'backup', '/dev/sdg1': 'boot'}
w.lsblk = lambda: json.loads(json.dumps(DEVICES))
w.system_disks = lambda: {'/dev/sda'}
MSGS = {'/dev/sdc1': 3}


def _fake_peek(p):
    if p['path'] in MSGS:
        p['_messages'] = MSGS[p['path']]
        p['_owner'] = {'label': 'FRY0C4-K1', 'server': 'FRY0C4'}
    return PEEK.get(p['path'], '')


w._peek = _fake_peek
w._release = lambda dev, tries=3: ''
w.time.sleep = lambda s: None
w.run = lambda cmd, timeout=60: type('R', (), {'returncode': 0, 'stdout': '', 'stderr': ''})()

print('\n--- which sticks it will write ---')
by = {s['path']: s for s in w.sticks()}
check('the inside (system) disk is not even listed', '/dev/sda' not in by)
DEVICES[0]['tran'] = 'usb'  # a server that runs from a USB drive
check('a USB system disk is refused: the server runs from it', [x for x in w.sticks() if x['path'] == '/dev/sda'][0]['kind'] == 'system')
DEVICES[0]['tran'] = 'sata'
check('a spare 32 GB stick can be used', by['/dev/sdb']['kind'] == 'spare')
check('a message stick is refused, saying how many messages it holds and whose it is (22 Nov 2026)',
      by['/dev/sdc']['kind'] == 'message-stick' and '3 message files' in by['/dev/sdc']['problem']
      and 'FRY0C4' in by['/dev/sdc']['problem'] and 'tick the box' in by['/dev/sdc']['solution']
      and by['/dev/sdc']['messages'] == 3)
mt = os.path.join(tmp, 'msgstick')
os.makedirs(os.path.join(mt, 'KJ6TTN-handoff', 'FRY0C4 2026-11-19 1800', 'Batch files'))
os.makedirs(os.path.join(mt, 'KJ6TTN-handoff', 'ALREADY-SENT-VIA-QTH'))
os.makedirs(os.path.join(mt, 'KJ6TTN-messages', 'Waiting to send', '00001-01000'))
for rel in ('KJ6TTN-handoff/FRY0C4 2026-11-19 1800/00001 - RRI Welfare Radiogram.txt',
            'KJ6TTN-handoff/FRY0C4 2026-11-19 1800/00002 - RRI Welfare Radiogram.txt',
            'KJ6TTN-handoff/FRY0C4 2026-11-19 1800/README.txt',
            'KJ6TTN-handoff/ALREADY-SENT-VIA-QTH/00003 - done.txt',
            'KJ6TTN-messages/Waiting to send/00001-01000/00004 - copy.txt'):
    open(os.path.join(mt, rel), 'w').write('x')
check('message files are counted by number; README and already-taken ones are not', w._message_files(mt) == 3,
      w._message_files(mt))
check('a backup drive is refused', by['/dev/sdd']['kind'] == 'backup-drive' and 'Backup drives are never erased' in by['/dev/sdd']['solution'])
check('an 8 GB stick is refused: 16 GB or larger', by['/dev/sde']['kind'] == 'too-small' and '16 GB' in by['/dev/sde']['problem'])
check('a drive mounted somewhere else is refused', by['/dev/sdf']['kind'] == 'in-use')
check('an older boot stick (a "16 GB" one) can be written over', by['/dev/sdg']['kind'] == 'boot-stick')

PEEK['/dev/sdg1'] = 'boot-logs'          # 19 Nov 2026: a boot stick whose laptop logs are not collected yet
g = [x for x in w.sticks() if x['path'] == '/dev/sdg'][0]
check('a boot stick with logs not yet collected waits (problem and solution)',
      g['kind'] == 'boot-logs' and 'not collected' in g['problem'] and 'collects them by itself' in g['solution'])
PEEK['/dev/sdg1'] = 'boot'
lg = os.path.join(tmp, 'peeklogs', 'KJ6TTN-boot-stick', 'logs')
os.makedirs(lg)
open(os.path.join(lg, 'A-20261119-1000.txt'), 'w').write('x')
check('one log, not collected', w._uncollected_logs(os.path.join(tmp, 'peeklogs')) == 1)
open(os.path.join(lg, 'collected.txt'), 'w').write('A-20261119-1000.txt 1 abc\n')
check('collected: none left', w._uncollected_logs(os.path.join(tmp, 'peeklogs')) == 0)
check('no logs folder: none', w._uncollected_logs(tmp) == 0)

PEEK['/dev/sdb1'] = 'unreadable'
check('a stick whose filesystem cannot be opened is refused (it might be a locked backup drive)',
      [x for x in w.sticks() if x['path'] == '/dev/sdb'][0]['kind'] == 'cant-check')
del PEEK['/dev/sdb1']
_sd = w.system_disks
w.system_disks = lambda: None
check('if the server cannot tell which drive it runs from, every stick is refused',
      all(x['kind'] == 'system' for x in w.sticks()))
w.system_disks = _sd

print('\n--- the image must be signed ---')
ims = w.images()
check('the signed image is listed as usable', len(ims) == 1 and ims[0]['signed'] and ims[0]['version'] == VER, ims)
open(os.path.join(folder, 'SHA256SUMS.minisig'), 'w').write(sign(b'something else'))
check('a signature that does not match is refused', not w.images()[0]['signed'])
open(os.path.join(folder, 'SHA256SUMS.minisig'), 'w').write(sign(sums))

stick = os.path.join(tmp, 'stick.bin')
os.environ['KJ6TTN_TEST_DEV_sdb'] = stick
open(stick, 'wb').write(b'\xff' * 4 * 1024 * 1024)
put = os.path.join(tmp, 'part1')
os.makedirs(put)
w._add_files = lambda path, req, record: (w._put_files(put, req, record), '')


def ask_write(**over):
    req = {'action': 'write', 'path': '/dev/sdb', 'serial': 'SPARE1', 'size': 32 * GB, 'version': VER,
           'batching': 'locked', 'forms_zip': 'v1.zip', 'parent': 'in_0123456789abcdef', 'by': 'admin', 'ts': time.time()}
    req.update(over)
    return w.do_write(req)


def st():
    return json.load(open(os.path.join(w.FOLDER, 'status.json')))


print('\n--- refusals at write time (checked again by the helper) ---')
check('a different stick in the same place is refused', ask_write(serial='OTHER') == 1 and 'different stick' in st()['problem'])
check('a message stick is refused even if asked for directly', ask_write(path='/dev/sdc', serial='MSG1') == 1
      and 'message stick' in st()['problem'])
check('an override with the wrong message count is refused (the stick changed since)',
      ask_write(path='/dev/sdc', serial='MSG1', override='yes', ack_messages=2) == 1 and 'not the number ticked' in st()['problem'])
check('the system disk is refused even if asked for directly', ask_write(path='/dev/sda', serial='', size=500 * GB) == 1)
check('a strange device name is refused', ask_write(path='/dev/../etc/passwd') == 1)
check('a version with no image is refused', ask_write(version='2026.11.18-test') == 1 and 'no boot stick image' in st()['problem'])
open(img, 'ab').write(b'x')
check('an image changed after signing is refused', ask_write() == 1 and 'does not match' in st()['problem'])
open(img, 'wb').write(blob)
check('nothing was written to the stick by any of those', open(stick, 'rb').read(16) == b'\xff' * 16)

print('\n--- a whole write ---')
check('the write succeeds', ask_write(batching='unlocked') == 0, st())
got = open(stick, 'rb').read(len(blob))
check('the stick holds the image', got == blob)
s = st()
check('status says done, batching unlocked, OK to pull', s['state'] == 'done' and 'OK to pull' in s['message'] and s['batching'] == 'unlocked')
check('the forms were added', os.path.isfile(os.path.join(put, 'forms', 'winlink-forms.zip')))
check('Unlocked writes BATCHING-TEST.txt', os.path.isfile(os.path.join(put, 'BATCHING-TEST.txt')))
rec = json.load(open(os.path.join(put, 'KJ6TTN-boot-stick', 'stick-record.json')))
check('the stick record has its id, version, batching, parent and maker',
      rec['stick_id'].startswith('b-') and rec['version'] == VER and rec['batching'] == 'unlocked'
      and rec['parent'] == 'in_0123456789abcdef' and rec['made_by'] == 'admin')
check('no logging level asked: the record says off', rec.get('logging') == 'off', rec)
log = [json.loads(x) for x in open(os.path.join(w.FOLDER, 'log.jsonl'))]
check('the log has the stick made', log[-1]['done'] == 'made' and log[-1]['stick_id'] == rec['stick_id'])
shutil.rmtree(put); os.makedirs(put)
check('an R&D station\'s stick records full logging', ask_write(logging='full') == 0
      and json.load(open(os.path.join(put, 'KJ6TTN-boot-stick', 'stick-record.json'))).get('logging') == 'full')
shutil.rmtree(put); os.makedirs(put)
check('a Locked stick has no BATCHING-TEST.txt', ask_write() == 0 and not os.path.exists(os.path.join(put, 'BATCHING-TEST.txt'))
      and st()['batching'] == 'locked')
bad = os.path.join(tmp, 'bad.bin')
open(bad, 'wb').write(b'\0' * 4 * 1024 * 1024)
real_pread = os.pread
def flaky(fd, n, off):
    b = real_pread(fd, n, off)
    return (b'\0' + b[1:]) if off == 0 else b
w.os.pread = flaky
time.sleep(0.01)
check('a stick that reads back wrong is reported, not passed', ask_write() == 1 and 'did not read back the same' in st()['problem'])
w.os.pread = real_pread

print('\n--- a message stick, overridden by an admin (22 Nov 2026) ---')
stick2 = os.path.join(tmp, 'stick2.bin')
os.environ['KJ6TTN_TEST_DEV_sdc'] = stick2
open(stick2, 'wb').write(b'\xff' * 4 * 1024 * 1024)
shutil.rmtree(put); os.makedirs(put)
check('with the box ticked naming its 3 messages, it is written', ask_write(path='/dev/sdc', serial='MSG1', override='yes',
      ack_messages=3) == 0 and open(stick2, 'rb').read(len(blob)) == blob, st())
log = [json.loads(x) for x in open(os.path.join(w.FOLDER, 'log.jsonl'))]
ov = [x for x in log if x.get('done') == 'override']
check('the override is logged: who, which stick, how many messages; nothing of what was in them',
      ov and ov[-1]['by'] == 'admin' and ov[-1]['serial'] == 'MSG1' and ov[-1]['messages'] == 3
      and set(ov[-1]) <= {'done', 'by', 'serial', 'labels', 'messages', 'owner', 'at'})
check('a backup drive can never be overridden', ask_write(path='/dev/sdd', serial='BAK1', size=2000 * GB, override='yes',
      ack_messages=0) == 1)
del os.environ['KJ6TTN_TEST_DEV_sdc']

DEVICES[1]['serial'] = ''
check('a stick with no serial number is refused (two of the same model would look alike)',
      ask_write(serial='') == 1 and 'no serial number' in st()['problem'])
DEVICES[1]['serial'] = 'SPARE1'

print('\n--- requests ---')
reqdir = w.REQ
open(os.path.join(reqdir, 'old.json'), 'w').write(json.dumps({'action': 'list', 'ts': time.time() - 3600}))
os.remove(os.path.join(w.FOLDER, 'devices.json')) if os.path.exists(os.path.join(w.FOLDER, 'devices.json')) else None
w.main()
check('a request older than 10 minutes is dropped, not acted on', not os.path.exists(os.path.join(w.FOLDER, 'devices.json'))
      and not os.listdir(reqdir))
open(os.path.join(reqdir, 'new.json'), 'w').write(json.dumps({'action': 'list', 'ts': time.time()}))
w.main()
dev = json.load(open(os.path.join(w.FOLDER, 'devices.json')))
check('a list request writes the sticks and images', len(dev['sticks']) == 6 and dev['images'][0]['signed'])

before = open(stick, 'rb').read(64)
ended = st().get('ended', 0)
open(os.path.join(reqdir, 'resent.json'), 'w').write(json.dumps({'action': 'write', 'path': '/dev/sdb', 'serial': 'SPARE1',
    'size': 32 * GB, 'version': VER, 'batching': 'locked', 'ts': ended - 1}))
w.main()
check('a write asked before the last one ended (a resent click) is dropped', st().get('ended', 0) == ended)
check('the status always has a heartbeat for the card', 'beat' in st())

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED')
