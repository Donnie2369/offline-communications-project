"""Checks for the data backup over several numbered drives (2026-10-17).

Run: python tests/test_drive_set.py
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ['BACKUP_DRIVE_ALLOW_SAME_DISK'] = '1'      # test "drives" are folders on the same disk
import data_copy  # noqa: E402
import drive_set  # noqa: E402

FAILS = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        FAILS.append(label)
        print('       ', str(detail)[:1200])


def touch(path, size, mtime=1700000000):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'x' * size)
    os.utime(path, (mtime, mtime))


print('--- the plan, on its own ---')
files = {'library': {'big/a.zim': (600, 0), 'big/b.zim': (500, 0), 'mid/c.zim': (400, 0), 'small/d.zim': (50, 0),
                     'top.txt': (5, 0)}}
units = drive_set.units_of(files, too_big=2000)
check('one unit per shelf, a file at the top is its own unit',
      sorted(units) == ['library/big', 'library/mid', 'library/small', 'library/top.txt'], sorted(units))
units_small = drive_set.units_of(files, too_big=700)
check('a shelf bigger than every drive is split into smaller parts (files are never cut)',
      'library/big/a.zim' in units_small and 'library/big/b.zim' in units_small and 'library/mid' in units_small,
      sorted(units_small))
pl = drive_set.plan(units, {'1': {'capacity': 1200}, '2': {'capacity': 500}}, {})
check('biggest first, lowest-numbered drive with room',
      pl['assign'] == {'library/big': '1', 'library/mid': '2', 'library/small': '1', 'library/top.txt': '1'}
      and not pl['unplaced'], pl)
pl2 = drive_set.plan(units, {'1': {'capacity': 1200}, '2': {'capacity': 500}},
                     {'library/mid': '1', 'library/small': '2'})
check('last time\'s places are kept while they fit',
      pl2['assign']['library/mid'] == '1' and pl2['assign']['library/small'] == '2', pl2['assign'])
pl3 = drive_set.plan(units, {'1': {'capacity': 1000}}, {})
check('a set too small says what is left out and how much more room is needed',
      pl3['unplaced'] and pl3['short_by'] == sum(units[k]['bytes'] for k in pl3['unplaced']), pl3)

# --- the real thing, with folders standing in for drives ---------------------
tmp = tempfile.mkdtemp()
home, state = os.path.join(tmp, 'home'), os.path.join(tmp, 'state')
usb = os.path.join(tmp, 'usb')                      # /media/kj6ttn-usb on the server
os.makedirs(state)
legacy = os.path.join(tmp, 'legacy-mount')           # /mnt/auxcomm-backup, nothing plugged in
data = os.path.join(home, 'docker/auxcomm/data')
touch(os.path.join(data, 'kiwix/self-reliance/sr1.zim'), 600)
touch(os.path.join(data, 'kiwix/entertainment/ent.zim'), 450)
touch(os.path.join(data, 'kiwix/medical/med.zim'), 300)
touch(os.path.join(data, 'kiwix/faith/f.zim'), 40)
touch(os.path.join(data, 'filebrowser/data/Music/song.mp3'), 200)
touch(os.path.join(data, 'filebrowser/data/Maps/map.pdf'), 20)
touch(os.path.join(data, 'recovery-kit/1-operating-systems/u.iso'), 350)
touch(os.path.join(data, 'recovery-kit/index.html'), 2)
sources = data_copy.parse_sources('library=docker/auxcomm/data/kiwix,filebrowser=docker/auxcomm/data/filebrowser/data,'
                                  'recovery-kit=docker/auxcomm/data/recovery-kit', home)
TOTAL = 600 + 450 + 300 + 40 + 200 + 20 + 350 + 2

FREE = {}
real_probe = data_copy.probe


def fake_probe(path, server_disk):
    p = real_probe(path, server_disk)
    for name, free in FREE.items():
        if path.endswith('/' + name) and p.get('connected'):
            p['free'] = free - data_copy._ours(path)
            p['size'] = free + 100
    return p


data_copy.probe = fake_probe
data_copy.RESERVE = 0
status, logs = {}, []


def make():
    return data_copy.DataCopy(sources, legacy, home, state, lambda: None, status, logs.append, drives_root=usb)


def plug(name, free):
    os.makedirs(os.path.join(usb, name), exist_ok=True)
    FREE[name] = free


def unplug(name):
    shutil.move(os.path.join(usb, name), os.path.join(tmp, 'shelf-' + name))
    FREE.pop(name, None)


def replug(name, free):
    shutil.move(os.path.join(tmp, 'shelf-' + name), os.path.join(usb, name))
    FREE[name] = free


def run(dc):
    assert dc.start('admin')
    dc.thread.join(30)
    return status


def on(name):
    """Files of our backup on drive ``name`` (relative to KJ6TTN-backup)."""
    root = os.path.join(usb, name, 'KJ6TTN-backup')
    out = set()
    for cur, _d, names in os.walk(root):
        for n in names:
            rel = os.path.relpath(os.path.join(cur, n), root)
            if '/' in rel:
                out.add(rel)
    return out


print('\n--- adding drives ---')
dc = make()
plug('AAAA-1111', 1300)
plug('BBBB-2222', 700)
dc.refresh_plan(force=True)
check('drives that are not in the set are listed, never written to',
      sorted(f['id'] for f in status.get('found', [])) == ['AAAA-1111', 'BBBB-2222']
      and not os.path.exists(os.path.join(usb, 'AAAA-1111', 'KJ6TTN-backup')), status.get('found'))
run(dc)
check('a backup with no drives in the set says so and copies nothing', 'No backup drive yet' in status['error'],
      status['error'])
msg = dc.prepare('AAAA-1111', 'admin', 'Big black')
check('first drive added as drive 1', 'drive 1' in msg and drive_set.read_tag(os.path.join(usb, 'AAAA-1111'))['number'] == '1', msg)
msg = dc.prepare('BBBB-2222', 'admin')
check('second drive added as drive 2', 'drive 2' in msg, msg)
check('a drive cannot be added twice', 'already' in dc.prepare('BBBB-2222', 'admin'))
s = status['set']
check('the plan says whether the set holds everything',
      s['need'] == TOTAL and s['fits'] is True and s['capacity'] == 2000, s)

print('\n--- first backup, both drives plugged in ---')
run(dc)
check('it finishes with no error', not status['error'], status['error'])
a, b = on('AAAA-1111'), on('BBBB-2222')
check('every file is on exactly one drive', len(a & b) == 0 and len(a | b) == 8, (sorted(a), sorted(b)))
check('whole shelves stay together on one drive',
      all(not ({x for x in a if x.startswith(p)} and {x for x in b if x.startswith(p)})
          for p in ('library/self-reliance', 'library/entertainment', 'filebrowser/Music')))
check('each drive holds no more than its room', sum(os.path.getsize(os.path.join(usb, 'AAAA-1111/KJ6TTN-backup', x)) for x in a) <= 1300
      and sum(os.path.getsize(os.path.join(usb, 'BBBB-2222/KJ6TTN-backup', x)) for x in b) <= 700)
for d in ('AAAA-1111', 'BBBB-2222'):
    txt = open(os.path.join(usb, d, 'KJ6TTN-backup', 'CONTENTS.txt')).read()
    check('%s carries the list of what is on every drive' % d, 'Drive 1 of 2' in txt and 'Drive 2 of 2' in txt
          and 'library/self-reliance' in txt and 'NOT ON ANY DRIVE' not in txt, txt)
check('README says which drive it is', 'drive 2 of 2' in open(os.path.join(usb, 'BBBB-2222', 'KJ6TTN-backup', 'README.txt')).read())
dc.refresh_plan(force=True)
check('afterwards both drives are up to date', all(d['waiting'] == 0 for d in status['set']['drives']), status['set'])

print('\n--- one drive at a time ---')
unplug('BBBB-2222')
where_mid = json.load(open(os.path.join(state, 'drive_set.json')))['assign']
shelf_on_2 = sorted(k for k, v in where_mid.items() if v == '2')[0]
src_name, prefix = shelf_on_2.split('/', 1)
src_dir = dict(sources)[src_name]
changed = None
for cur, _d, names in os.walk(os.path.join(src_dir, prefix)):
    for n in names:
        changed = os.path.join(cur, n)
        break
touch(changed, os.path.getsize(changed), mtime=1700009999)
dc.refresh_plan(force=True)
d2 = [d for d in status['set']['drives'] if d['number'] == '2'][0]
d1 = [d for d in status['set']['drives'] if d['number'] == '1'][0]
check('a change on a shelf kept on drive 2 shows "changes waiting" on drive 2 only',
      d2['waiting'] == 1 and not d2['connected'] and d1['waiting'] == 0, status['set']['drives'])
run(dc)
check('a run with only drive 1 plugged in works and leaves drive 2\'s shelves alone',
      not status['error'] and status['done_files'] == 0 and status.get('run_drives') == ['1'], status)
replug('BBBB-2222', 700)
run(dc)
check('plugging drive 2 back in copies just the change', status['done_files'] == 1 and status.get('run_drives') == ['1', '2'],
      status)

print('\n--- the set gets too small ---')
touch(os.path.join(data, 'kiwix/videos/v.zim'), 500)
run(dc)
check('what does not fit is listed with the room needed, and the rest is still backed up',
      any('too small' in n for n in status['drive_notes']) and not status['error'], status['drive_notes'])
dc.refresh_plan(force=True)
check('the card can say how much more room is needed', status['set']['fits'] is False and status['set']['short_by'] > 0,
      status['set'])
plug('CCCC-3333', 800)
dc.prepare('CCCC-3333', 'admin')
run(dc)
check('a third drive takes what did not fit', any(x.startswith('library/videos') for x in on('CCCC-3333')), sorted(on('CCCC-3333')))
dc.refresh_plan(force=True)
check('now it all fits again', status['set']['fits'] and all(d['waiting'] == 0 for d in status['set']['drives']),
      status['set'])

print('\n--- files gone from the server ---')
os.remove(os.path.join(data, 'kiwix/faith/f.zim'))
os.rmdir(os.path.join(data, 'kiwix/faith'))
run(dc)
check('a file removed from the server is removed from its drive',
      not any(x.startswith('library/faith') for x in on('AAAA-1111') | on('BBBB-2222') | on('CCCC-3333')))

print('\n--- taking a lost drive out of the set ---')
unplug('CCCC-3333')
msg = dc.forget('3', 'admin')
check('a drive can be taken out of the set', 'no longer part' in msg, msg)
dc.refresh_plan(force=True)
check('its shelves are planned onto the others (or listed as not fitting)',
      len(status['set']['drives']) == 2 and (status['set']['unplaced'] or status['set']['fits']), status['set'])

print('\n--- the drive made on 2026-10-16 (one drive, before sets) ---')
state2 = os.path.join(tmp, 'state2')
os.makedirs(state2)
old = os.path.join(tmp, 'old-drive')
os.makedirs(os.path.join(old, 'KJ6TTN-backup', 'library', 'medical'))
with open(os.path.join(old, 'KJ6TTN-backup', '.auxcomm-backup-drive'), 'w') as f:
    f.write('tag')
shutil.copy(os.path.join(data, 'kiwix/medical/med.zim'), os.path.join(old, 'KJ6TTN-backup/library/medical/med.zim'))
shutil.copystat(os.path.join(data, 'kiwix/medical/med.zim'), os.path.join(old, 'KJ6TTN-backup/library/medical/med.zim'))
FREE['old-drive'] = 5000
st2 = {}
dc2 = data_copy.DataCopy(sources, old, home, state2, lambda: None, st2, logs.append, drives_root=os.path.join(tmp, 'none'))
dc2.refresh_plan(force=True)
tag = drive_set.read_tag(old)
check('it becomes drive 1 of the set by itself', tag.get('number') == '1' and st2['set']['count'] == 1, (tag, st2.get('set')))
status_backup = status
status = st2
dc2.st = st2
assert dc2.start('admin')
dc2.thread.join(30)
check('and the files already on it are not copied again (8 files on the server, 1 already there)',
      not st2['error'] and st2['done_files'] == 7, st2)

print('\n' + ('all checks passed' if not FAILS else '%d FAILED: %s' % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
