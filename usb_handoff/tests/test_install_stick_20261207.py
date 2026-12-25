"""Make a PC install stick (7 Dec 2026), the helper's side, against fake sticks in a temporary folder.

    python3 tests/test_install_stick_20261207.py
"""
import hashlib
import json
import os
os.environ.setdefault('HANDOFF_NAMING_WAIT', '0')
os.environ['INSTALL_STICK_CHUNK'] = str(3000)          # small passes, so a copy takes several
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = tempfile.mkdtemp(prefix='install-stick-test-')
SRC = os.path.join(W, 'kit', 'Install_on_each_device')
os.environ['INSTALL_STICK_SRC'] = SRC
import handoff_helper as hh   # noqa: E402
import install_stick as ist   # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


STATE, USB, CTRL = os.path.join(W, 'state'), os.path.join(W, 'usb'), os.path.join(W, 'ctrl')
os.makedirs(USB)
h = hh.Helper(STATE, USB, need_mount=False, ctrl_dir=CTRL)
hh.write_json(os.path.join(STATE, 'info.json'), {'server_id': 'aaaa1111bbbb2222', 'short': 'KJ6TTN'})


def ask(action, **kw):
    hh.write_json(os.path.join(STATE, 'requests', '%s-%d.json' % (action, len(os.listdir(os.path.join(STATE, 'requests'))))),
                  dict(action=action, by='admin', **kw))


def status():
    return hh.read_json(os.path.join(STATE, 'status.json'), {})['install']


def run(n=200):
    for _ in range(n):
        h.once()
        h.naming.clear()                   # no host namer here: the name "comes back" at once
        if not h.install.job:
            return


# 1. No install files yet: the Manager says so, and Start is refused in plain words.
os.makedirs(os.path.join(USB, 'AAAA-1111'))
h.once()
check('no files yet: the card says so', status()['source']['ok'] is False)
ask('install-stick', uuid='AAAA-1111')
h.once()
res = hh.read_json(os.path.join(STATE, 'install-result.json'), {})
check('no files yet: Start refused', res.get('ok') is False and 'no PC install files' in res.get('detail', ''), res)

# 2. The kit's PC install folder, as make-pc-stick.sh --folder writes it (fingerprints too).
T = os.path.join(SRC, ist.KINDS['pc'][0], ist.TOP)
files = {'install.sh': b'#!/bin/bash\necho hi\n', 'update.sh': b'x' * 10, 'stick-commands.sh': b'y' * 5,
         'STICK-KIND': b'PC (Intel or AMD), Ubuntu 26.04\n', 'MADE-ON': b'qth\n', 'START-HERE.txt': b'steps\n',
         'server/server-files.tar.gz': os.urandom(7000), 'programs/forms.tar': os.urandom(12000),
         'docker-debs/docker-ce_1_amd64.deb': os.urandom(4000), 'windows/README.txt': b'win\n'}
for rel, data in files.items():
    os.makedirs(os.path.dirname(os.path.join(T, rel)), exist_ok=True)
    with open(os.path.join(T, rel), 'wb') as f:
        f.write(data)
with open(os.path.join(T, 'SHA256SUMS'), 'w') as f:
    for rel in ('server/server-files.tar.gz', 'programs/forms.tar', 'docker-debs/docker-ce_1_amd64.deb', 'windows/README.txt'):
        f.write('%s  %s\n' % (hashlib.sha256(files[rel]).hexdigest(), rel))
with open(os.path.join(T, 'SHA256SUMS.top'), 'w') as f:
    for rel in ('install.sh', 'update.sh', 'stick-commands.sh', 'STICK-KIND', 'MADE-ON', 'START-HERE.txt'):
        f.write('%s  %s\n' % (hashlib.sha256(files[rel]).hexdigest(), rel))
h.once()
src = status()['source']
check('files there: the card shows them', src['ok'] and src['files'] == 12 and src['windows'], src)
import re as _re
_want = hashlib.sha256(open(os.path.join(T, 'SHA256SUMS'), 'rb').read() + open(os.path.join(T, 'SHA256SUMS.top'), 'rb').read()).hexdigest()[:16].upper()
check('the kit-card fingerprint is shown, in fours, matching install.sh\'s', src.get('fingerprint') == '-'.join(_want[i:i + 4] for i in range(0, 16, 4))
      and _re.match(r'^[0-9A-F]{4}(-[0-9A-F]{4}){3}$', src['fingerprint']), src.get('fingerprint'))

# 3. Message sticks and backup drives are never used.
h.approve('AAAA-1111', 'admin', 'carry')
ask('install-stick', uuid='AAAA-1111')
h.once()
res = hh.read_json(os.path.join(STATE, 'install-result.json'), {})
check('a message stick is refused', res.get('ok') is False and 'messages' in res.get('detail', ''), res)
os.makedirs(os.path.join(USB, 'BBBB-2222'))
os.makedirs(os.path.dirname(os.path.join(USB, 'BBBB-2222', hh.BACKUP_TAG)), exist_ok=True)
open(os.path.join(USB, 'BBBB-2222', hh.BACKUP_TAG), 'w').close()
ask('install-stick', uuid='BBBB-2222')
h.once()
res = hh.read_json(os.path.join(STATE, 'install-result.json'), {})
check('a backup drive is refused', res.get('ok') is False and 'backup' in res.get('detail', ''), res)

# 4. FAT32 with a file over 4 GB is refused before anything is written.
fake_info = os.path.join(W, 'mountinfo')
with open(fake_info, 'w') as f:
    f.write('36 25 8:17 / %s rw,relatime - vfat /dev/sdb1 rw\n' % os.path.join(USB, 'CCCC-3333'))
os.makedirs(os.path.join(USB, 'CCCC-3333'))
h.install.mountinfo = fake_info
real_files = h.install.files
h.install.files = lambda: real_files() + [{'rel': 'programs/big.tar', 'size': 5 * 1024 ** 3, 'mtime': 0}]
check('FAT32 + a 5 GB file is refused', 'FAT32' in h.install.start(next(s for s in h.sticks() if s['uuid'] == 'CCCC-3333')))
h.install.files = real_files
check('nothing written to the FAT32 stick', os.listdir(os.path.join(USB, 'CCCC-3333')) == [])

# 5. A spare stick: named KJ6TTN, copied in several passes, then every file read back and checked.
os.makedirs(os.path.join(USB, 'DDDD-4444'))
ask('install-stick', uuid='DDDD-4444')
h.once()
res = hh.read_json(os.path.join(STATE, 'install-result.json'), {})
check('spare stick: started', res.get('ok') is True, res)
lab = hh.read_json(os.path.join(CTRL, 'label.json'), {})
check('the stick is asked to be named KJ6TTN', {'uuid': 'DDDD-4444', 'label': 'KJ6TTN'} in lab.get('items', []), lab)
ask('install-stick', uuid='CCCC-3333')
h.once()
res = hh.read_json(os.path.join(STATE, 'install-result.json'), {})
check('one at a time', res.get('ok') is False and 'already' in res.get('detail', ''), res)
passes = 0
seen_copying = False
while h.install.job and passes < 200:
    h.naming.clear()
    h.once()
    passes += 1
    j = status().get('job')
    seen_copying = seen_copying or bool(j and j['phase'] == 'copy' and 0 < j['copied'] < j['need'])
check('it took several passes (the hand-off keeps working)', passes > 5 and seen_copying, passes)
last = status()['last']
check('finished and checked', last.get('ok') is True and 'read back' in last.get('detail', ''), last)
D = os.path.join(USB, 'DDDD-4444', ist.TOP)
same = all(open(os.path.join(D, rel), 'rb').read() == data for rel, data in files.items())
check('every file is on the stick, the same', same)
check('no half-written files left', not [n for r, _, ns in os.walk(D) for n in ns if n.endswith('.part')])

# 6. Again on the same stick: nothing to copy, only the check.
ask('install-stick', uuid='DDDD-4444')
h.once()
run()
last = status()['last']
check('again: checked, nothing copied twice', last.get('ok') is True)

# 7. A file that reads back wrong (a failing stick) is caught.
p = os.path.join(D, 'programs', 'forms.tar')
data = bytearray(open(p, 'rb').read())
data[100] ^= 0xFF
st = os.stat(p)
with open(p, 'wb') as f:
    f.write(bytes(data))
os.utime(p, (st.st_mtime, st.st_mtime))        # same size and time: it looks copied, but is not right
ask('install-stick', uuid='DDDD-4444')
h.once()
run()
last = status()['last']
check('a bad file is caught', last.get('ok') is False and 'did not read back' in last.get('detail', '')
      and 'programs/forms.tar' in last.get('bad', []), last)

# 8. Pulled out part way: stops plainly; Start again carries on.
os.makedirs(os.path.join(USB, 'EEEE-5555'))
ask('install-stick', uuid='EEEE-5555')
h.once()
h.naming.clear()
h.once()
h.once()
os.rename(os.path.join(USB, 'EEEE-5555'), os.path.join(W, 'pulled'))
h.once()
last = status()['last']
check('pulled out: stops, says to plug it in again', last.get('ok') is False and 'pulled out' in last.get('detail', ''), last)
os.rename(os.path.join(W, 'pulled'), os.path.join(USB, 'EEEE-5555'))
ask('install-stick', uuid='EEEE-5555')
h.once()
run()
check('Start again finishes it', status()['last'].get('ok') is True, status()['last'])

# 9. Stop.
os.makedirs(os.path.join(USB, 'FFFF-6666'))
ask('install-stick', uuid='FFFF-6666')
h.once()
ask('install-stop')
h.once()
check('Stop stops it', 'job' not in status() and 'stopped' in status()['last'].get('detail', ''), status())

# 10. The Pi install stick (7 Dec 2026): its own folder, its own top folder on the stick.
check('no Pi files yet: the card says so', status()['sources']['pi']['ok'] is False)
P = os.path.join(SRC, ist.KINDS['pi'][0], 'KJ6TTN-PI-INSTALL')
pfiles = {'install.sh': b'#!/bin/bash\necho pi\n', 'START-HERE.txt': b'pi steps\n', 'pi-programs/forms.tar': os.urandom(9000),
          'docker-debs/docker-ce_1_arm64.deb': os.urandom(3000)}
for rel, data in pfiles.items():
    os.makedirs(os.path.dirname(os.path.join(P, rel)), exist_ok=True)
    open(os.path.join(P, rel), 'wb').write(data)
with open(os.path.join(P, 'SHA256SUMS'), 'w') as f:
    for rel in ('pi-programs/forms.tar', 'docker-debs/docker-ce_1_arm64.deb'):
        f.write('%s  %s\n' % (hashlib.sha256(pfiles[rel]).hexdigest(), rel))
with open(os.path.join(P, 'SHA256SUMS.top'), 'w') as f:
    for rel in ('install.sh', 'START-HERE.txt'):
        f.write('%s  %s\n' % (hashlib.sha256(pfiles[rel]).hexdigest(), rel))
h.once()
check('Pi files there: the card shows them', status()['sources']['pi']['ok'] and status()['sources']['pc']['ok'])
os.makedirs(os.path.join(USB, 'GGGG-7777'))
ask('install-stick', uuid='GGGG-7777', kind='pi')
h.once()
run()
last = status()['last']
check('the Pi stick is made and checked', last.get('ok') is True and last.get('kind') == 'pi', last)
G = os.path.join(USB, 'GGGG-7777')
check('it holds the Pi folder, not the PC one', os.path.isdir(os.path.join(G, 'KJ6TTN-PI-INSTALL'))
      and not os.path.exists(os.path.join(G, ist.TOP)))
check('every Pi file is there, the same',
      all(open(os.path.join(G, 'KJ6TTN-PI-INSTALL', r), 'rb').read() == d for r, d in pfiles.items()))
ask('install-stick', uuid='GGGG-7777', kind='mac')
h.once()
res = hh.read_json(os.path.join(STATE, 'install-result.json'), {})
check('an unknown kind is refused', res.get('ok') is False, res)

print('\n%d check(s) failed' % len(fails) if fails else '\nAll install-stick checks passed')
sys.exit(1 if fails else 0)
