"""Full backup to one big drive (2026-10-19): system backup into SYSTEM/, then the data backup.

Run: python tests/test_full_20261019.py
"""
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ['BACKUP_DRIVE_ALLOW_SAME_DISK'] = '1'
tmp = tempfile.mkdtemp()
home, state, host = os.path.join(tmp, 'home'), os.path.join(tmp, 'state'), os.path.join(tmp, 'host')
usb = os.path.join(tmp, 'usb')
for d in (home, state, host, usb):
    os.makedirs(d)
os.environ.update({'BACKUP_STATE_DIR': state, 'BACKUP_HOST_HOME': home, 'BACKUP_HOST_ROOT': host,
                   'BACKUP_DRIVE': os.path.join(tmp, 'legacy'), 'BACKUP_DRIVES_ROOT': usb})
import data_copy  # noqa: E402
data_copy.RESERVE = 0
data_copy.DRIVES_ROOT = usb
import backup_helper as bh  # noqa: E402

FAILS = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        FAILS.append(label)
        print('       ', str(detail)[:1200])


def touch(path, size):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'x' * size)


data = os.path.join(home, 'docker/auxcomm/data')
touch(os.path.join(data, 'kiwix/medical/med.zim'), 3000)
touch(os.path.join(data, 'filebrowser/data/Maps/map.pdf'), 200)
touch(os.path.join(data, 'recovery-kit/index.html'), 20)

h = bh.Helper(state_dir=state, home=home, host=host)
h.data.drives_root = usb
made = []


def fake_system(by=''):
    """Stands in for the real system backup (tested in test_backup_helper.py)."""
    n = len(made)
    name = 'system-backup-202610%02d-1200Z.tar.gz' % (19 + n)
    path = os.path.join(h.files_dir, name)
    with open(path, 'wb') as f:
        f.write(b's' * (500 + n))
    h.status.setdefault('made', {})[name] = {'made': 'x', 'by': by, 'sha256': 'abc%d' % n}
    made.append(name)
    return path


h.make_system_backup = fake_system


def wait():
    for _ in range(200):
        if not h.data.running():
            break
        time.sleep(0.05)
    h.full_finished()


print('--- no drive plugged in ---')
h.status['log'] = []
json.dump({'action': 'full', 'by': 'admin'}, open(os.path.join(state, 'request.json'), 'w'))
h.run_once()
check('refused, says no drive is plugged in, no system backup made',
      'none of the backup drives' in (h.status['full'].get('error') or '') and not made, h.status.get('full'))

print('--- one drive in the set ---')
os.makedirs(os.path.join(usb, 'DRIVE1'))
msg = h.data.prepare('DRIVE1', 'admin', 'big drive')
check('drive added to the set', 'drive 1' in msg, msg)
json.dump({'action': 'full', 'by': 'admin'}, open(os.path.join(state, 'request.json'), 'w'))
h.run_once()
wait()
top = os.path.join(usb, 'DRIVE1', 'KJ6TTN-backup')
sysd = os.path.join(top, 'SYSTEM')
check('SYSTEM/ holds the new system backup, RESTORE.txt and restore.sh',
      os.path.exists(os.path.join(sysd, made[0])) and os.path.exists(os.path.join(sysd, 'RESTORE.txt'))
      and os.path.exists(os.path.join(sysd, 'restore.sh')), os.listdir(sysd) if os.path.isdir(sysd) else 'none')
readme = open(os.path.join(top, 'README-FULL-BACKUP.txt')).read() if os.path.exists(
    os.path.join(top, 'README-FULL-BACKUP.txt')) else ''
check('README at the top explains both parts and names the backup', made[0] in readme and 'library/' in readme
      and 'PASSWORDS' in readme and 'Clonezilla' in readme, readme[:300])
check('then the data was copied into its usual folders',
      os.path.exists(os.path.join(top, 'library/medical/med.zim')) and os.path.exists(os.path.join(top, 'filebrowser/Maps/map.pdf'))
      and os.path.exists(os.path.join(top, 'recovery-kit/index.html')), h.data_status.get('error'))
check('the full backup is marked finished, with drive and system backup',
      h.status.get('full_last', {}).get('system') == made[0] and h.status['full_last']['drives'] == ['1'], h.status.get('full'))
check('no .part left on the drive', not [n for n in os.listdir(sysd) if n.endswith('.part')], os.listdir(sysd))

print('--- later runs ---')
for _ in range(2):
    json.dump({'action': 'full', 'by': 'admin'}, open(os.path.join(state, 'request.json'), 'w'))
    h.run_once()
    wait()
keep = sorted(n for n in os.listdir(sysd) if n.startswith('system-backup-'))
check('only the newest 2 system backups are kept in SYSTEM/', keep == sorted(made[-2:]), keep)
check('the data step copied nothing new the third time', h.data_status['last_ok']['copied'] == 0, h.data_status.get('last_ok'))
check('SYSTEM/ does not count as room for the data', data_copy._ours(os.path.join(usb, 'DRIVE1')) == 3000 + 200 + 20,
      data_copy._ours(os.path.join(usb, 'DRIVE1')))
check('the data backup never removes SYSTEM/', os.path.isdir(sysd) and len(keep) == 2)

shutil.rmtree(tmp, ignore_errors=True)
print('\n' + ('all checks passed' if not FAILS else '%d FAILED: %s' % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
