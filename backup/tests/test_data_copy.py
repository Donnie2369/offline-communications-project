"""Checks for the data backup to the USB drive (2026-10-16).

Run: python tests/test_data_copy.py
"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ['BACKUP_DRIVE_ALLOW_SAME_DISK'] = '1'      # the test "drive" is a folder on the same disk
import data_copy  # noqa: E402

FAILS = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        FAILS.append(label)
        print('       ', str(detail)[:900])


def touch(path, data=b'x', mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)
    if mtime:
        os.utime(path, (mtime, mtime))


tmp = tempfile.mkdtemp()
home, drive, state = os.path.join(tmp, 'home'), os.path.join(tmp, 'drive'), os.path.join(tmp, 'state')
os.makedirs(state)
data = os.path.join(home, 'docker/auxcomm/data')
touch(os.path.join(data, 'kiwix/government/ready_2026-08.zim'), b'Z' * 20000000)
touch(os.path.join(data, 'kiwix/wiki/wiki_2026-01.zim'), b'W' * 3000)
touch(os.path.join(data, 'kiwix/wiki/downloading.zim.part'), b'half')
touch(os.path.join(data, 'filebrowser/data/Maps/LA County.pdf'), b'%PDF map')
touch(os.path.join(data, 'filebrowser/data/Music/A/song.mp3'), b'ID3')
touch(os.path.join(data, 'filebrowser/data/Odd/what?.txt'), b'bad name for exFAT')
os.symlink('/etc/passwd', os.path.join(data, 'filebrowser/data/Odd/link'))
touch(os.path.join(data, 'recovery-kit/os/ubuntu.iso'), b'ISO' * 1000)

sources = data_copy.parse_sources('library=docker/auxcomm/data/kiwix,filebrowser=docker/auxcomm/data/filebrowser/data,'
                                  'recovery-kit=docker/auxcomm/data/recovery-kit,bad=../../etc', home)
check('sources are read from the setting; one leaving the home folder is refused',
      [n for n, _ in sources] == ['library', 'filebrowser', 'recovery-kit'], sources)

saved = []
status = {}
logs = []


def run(dc, by='admin', timeout=30):
    assert dc.start(by)
    dc.thread.join(timeout)
    return status


def make():
    return data_copy.DataCopy(sources, drive, home, state, lambda: saved.append(dict(status)), status, logs.append)


print('--- the drive must be set up ---')
check('no drive: not connected', data_copy.drive_info(drive, home)['connected'] is False)
dc = make()
run(dc)
check('a backup with no drive fails cleanly and copies nothing', 'No backup drive' in status['error'] and not os.path.exists(drive),
      status.get('error'))
os.makedirs(os.path.join(drive, 'KJ6TTN-backup'))
touch(os.path.join(drive, 'KJ6TTN-backup', '.auxcomm-backup-drive'), b'tag')
touch(os.path.join(drive, 'Your own stuff', 'photo.jpg'), b'JPG')
info = data_copy.drive_info(drive, home)
check('with the tag file it is connected, with its free space', info['connected'] and info['free'] > 0, info)
os.environ['BACKUP_DRIVE_ALLOW_SAME_DISK'] = '0'
check('but a "drive" on the server\'s own disk is refused', not data_copy.drive_info(drive, home)['connected'])
os.environ['BACKUP_DRIVE_ALLOW_SAME_DISK'] = '1'

print('\n--- first copy ---')
run(dc)
B = os.path.join(drive, 'KJ6TTN-backup')
check('it finishes with no error', status['state'] == 'idle' and not status['error'] and status.get('last_ok'), status)
check('the library, File Browser and the Recovery Kit are copied into plain folders',
      open(os.path.join(B, 'library/government/ready_2026-08.zim'), 'rb').read() == b'Z' * 20000000
      and os.path.exists(os.path.join(B, 'filebrowser/Maps/LA County.pdf'))
      and os.path.exists(os.path.join(B, 'recovery-kit/os/ubuntu.iso')))
check('times are kept, so the next run knows what is already there',
      abs(os.path.getmtime(os.path.join(B, 'library/wiki/wiki_2026-01.zim'))
          - os.path.getmtime(os.path.join(data, 'kiwix/wiki/wiki_2026-01.zim'))) < 2)
check('files still downloading (.part) are not copied', not os.path.exists(os.path.join(B, 'library/wiki/downloading.zim.part')))
check('names the drive cannot hold, and links, are skipped and listed',
      any('what?.txt' in s for s in status['skipped']) and any('link' in s for s in status['skipped'])
      and not os.path.exists(os.path.join(B, 'filebrowser/Odd/link')), status['skipped'])
check('progress adds up', status['done_files'] == status['total_files'] == 5 and status['done_bytes'] == status['total_bytes'],
      (status['done_files'], status['total_files']))
check('progress was reported while working', any(s.get('state') == 'working' for s in saved))
check('a README.txt explains the folders', 'library/' in open(os.path.join(B, 'README.txt')).read())
check('other things on the drive are left alone', os.path.exists(os.path.join(drive, 'Your own stuff', 'photo.jpg')))
check('no .part files left on the drive', not [n for c, d, f in os.walk(drive) for n in f if n.endswith('.part')])

print('\n--- second copy: only what changed ---')
touch(os.path.join(data, 'kiwix/wiki/wiki_2026-09.zim'), b'NEW' * 100)
os.remove(os.path.join(data, 'kiwix/wiki/wiki_2026-01.zim'))
touch(os.path.join(data, 'filebrowser/data/Maps/LA County.pdf'), b'%PDF map, revised', mtime=time.time() + 60)
run(dc)
check('only the new and changed files are copied', status['done_files'] == 2, status['done_files'])
check('the replaced ZIM is removed from the drive, the new one is there',
      not os.path.exists(os.path.join(B, 'library/wiki/wiki_2026-01.zim')) and os.path.exists(os.path.join(B, 'library/wiki/wiki_2026-09.zim'))
      and status['removed'] == 1)
check('the changed map is updated', open(os.path.join(B, 'filebrowser/Maps/LA County.pdf'), 'rb').read() == b'%PDF map, revised')
run(dc)
check('a third run with nothing new copies nothing', status['done_files'] == 0 and status['total_files'] == 0)

print('\n--- safety ---')
saved_lib = os.path.join(data, 'kiwix')
os.rename(saved_lib, saved_lib + '-away')
os.makedirs(saved_lib)                       # an empty library folder (say a disk not mounted)
run(dc)
check('an empty source folder never wipes its copy on the drive',
      os.path.exists(os.path.join(B, 'library/government/ready_2026-08.zim')) and status['guarded'], status.get('guarded'))
os.rmdir(saved_lib)
os.rename(saved_lib + '-away', saved_lib)

touch(os.path.join(data, 'recovery-kit/os/huge.iso'), b'H' * 10)
real_probe = data_copy.probe
data_copy.probe = lambda d, s: dict(real_probe(d, s), free=5) if d == drive else real_probe(d, s)
run(dc)
data_copy.probe = real_probe
# 2026-10-17: with several drives a run copies what fits and says what did not,
# instead of copying nothing (the drive's own room is still kept spare).
check('a copy that would not fit copies nothing past the spare room, and says so',
      not os.path.exists(os.path.join(B, 'recovery-kit/os/huge.iso'))
      and any('free' in n for n in status.get('drive_notes', [])), status.get('drive_notes'))

print('\n--- stop and carry on ---')
touch(os.path.join(data, 'kiwix/big/big.zim'), b'B' * (60 * 1024 * 1024))
touch(os.path.join(state, 'data_stop.json'), b'{}')     # an old request: cleared when a run starts
dc2 = make()
real_tick = dc2._tick
def tick(force=False):                                   # press Stop part-way through the big file
    if status.get('current', '').endswith('big.zim') and status['done_bytes'] > 0:
        touch(os.path.join(state, 'data_stop.json'), b'{}')
    real_tick(force)
dc2._tick = tick
dc2.start('admin')
dc2.thread.join(30)
dc2._tick = real_tick
check('Stop stops it, with no half file left', status.get('stopped') and not os.path.exists(os.path.join(B, 'library/big/big.zim.part'))
      and not status['error'], status)
check('and the stop request is cleared', not os.path.exists(os.path.join(state, 'data_stop.json')))
run(dc2)
check('pressing Data backup again carries on and finishes',
      os.path.getsize(os.path.join(B, 'library/big/big.zim')) == 60 * 1024 * 1024 and not status['error'])

print('\n--- the helper ---')
os.environ.update({'BACKUP_DRIVE': drive})
import importlib  # noqa: E402
import backup_helper  # noqa: E402
importlib.reload(backup_helper)
hstate = os.path.join(tmp, 'hstate')
os.makedirs(hstate)
import shutil  # noqa: E402
shutil.copy(os.path.join(state, 'drive_set.json'), hstate)     # the same server, so the same set
with open(os.path.join(hstate, 'data_status.json'), 'w') as f:
    json.dump({'state': 'working', 'counts': {'library': 3}}, f)
h = backup_helper.Helper(state_dir=hstate, home=home, host=os.path.join(tmp, 'host'), sock='/nonexistent')
check('after a restart mid-copy the card says so', 'restarted' in h.data_status.get('error', '') and h.data_status['state'] == 'idle')
h.write_data_status()
ds = json.load(open(os.path.join(hstate, 'data_status.json')))
check('the status file says the drive is connected, with its size', ds['drive']['connected'] and ds['drive']['size'] > 0, ds['drive'])
with open(os.path.join(hstate, 'data_request.json'), 'w') as f:
    json.dump({'action': 'data', 'by': 'admin'}, f)
h.run_once()
h.data.thread.join(60)
ds = json.load(open(os.path.join(hstate, 'data_status.json')))
check('a request from the Manager starts the copy; it finishes', ds.get('last_ok', {}).get('by') == 'admin' and ds['state'] == 'idle', ds)
check('the request file is taken', not os.path.exists(os.path.join(hstate, 'data_request.json')))

def test_not_backed_up_folder():
    """3 Nov 2026: a folder marked .not-backed-up (the device folders) is skipped and named, not copied."""
    root = tempfile.mkdtemp()
    touch(os.path.join(root, 'keep', 'a.bin'), b'1234')
    touch(os.path.join(root, '9-rebuild-this-server', 'Install_on_each_device', '.not-backed-up'), b'note')
    touch(os.path.join(root, '9-rebuild-this-server', 'Install_on_each_device', 'Raspberry Pi 5', 'big.img'), b'x' * 100)
    files, skipped = data_copy._walk(root)
    check('marked folder: its files are not in the copy list', not any('Install_on_each_device' in f for f in files), files)
    check('marked folder: other files still copied', os.path.join('keep', 'a.bin') in files, files)
    check('marked folder: named in the skipped list', any('Install_on_each_device' in x and 'not backed up' in x for x in skipped), skipped)


test_not_backed_up_folder()
print('\n' + ('all checks passed' if not FAILS else '%d FAILED: %s' % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
