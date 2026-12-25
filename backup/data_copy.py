"""Data backup to USB drives (2026-10-16; several numbered drives 2026-10-17).

The "Data backup" button on the Manager's Backups card copies the big data
folders (the ZIM library, File Browser's files, the Recovery Kit) onto the
USB drive set up at /mnt/auxcomm-backup (mounted here at /backup-drive), into
plain folders any computer can read:

    KJ6TTN-backup/library/        <- data/kiwix
    KJ6TTN-backup/filebrowser/    <- data/filebrowser/data
    KJ6TTN-backup/recovery-kit/   <- data/recovery-kit

The drive is used only if it holds KJ6TTN-backup/.auxcomm-backup-drive and is
a different disk from the server's own (so nothing is ever copied onto the
server's disk by mistake when the drive is unplugged).

The first copy takes hours; after that only new or changed files are copied
(same size and time = already there).  Files removed from the server are
removed from the copy too, so replaced ZIMs do not fill the drive, but only
inside KJ6TTN-backup/<folder>/, and never when a source folder looks empty or
much smaller than last time (a missing disk must not wipe the backup).
Before copying, the free space is checked; a copy that would not fit stops
before it starts.  Files the drive cannot hold (exFAT: names with : * ? " < >
| \\, or links) are skipped and listed.  Stop is honoured between chunks;
pressing Data backup again carries on where it stopped.

Several drives (2026-10-17, see drive_set.py): every drive prepared for the
backup is a numbered member of one *set*.  The data is split into whole
shelves / sections / groups, each kept on one drive; a run copies onto
whichever drives of the set are plugged in and says which others still have
changes waiting.  Drives are found at BACKUP_DRIVE (the first drive, opened
by /etc/fstab) and under BACKUP_DRIVES_ROOT (any USB drive the server opens
by itself, /media/kj6ttn-usb/<UUID> on the server).  A drive is never
written to until an admin has added it to the set on the Manager.
"""
import json
import os
import re
import shutil
import tempfile
import threading
import time

import drive_set
from typing import Callable, Dict, List, Optional, Tuple

TAG = '.auxcomm-backup-drive'
TOP = 'KJ6TTN-backup'
CHUNK = 8 * 1024 * 1024
RESERVE = int(float(os.getenv('BACKUP_DRIVE_RESERVE_GB', '2')) * 1e9)
SHRINK_GUARD = 0.5            # a source with under half last run's files: copy, but remove nothing
NOT_BACKED_UP = '.not-backed-up'   # a folder holding this file is left out (see _walk)
SKIP_NAMES = re.compile(r'(\.part$|\.tmp$|\.partial$|\.crdownload$|^\.adding-|^\.~|^~\$|^\.DS_Store$|^Thumbs\.db$|^__pycache__$)')
BAD_EXFAT = re.compile(r'[\\:*?"<>|\x00-\x1f]|[ .]$')
LABELS = {'library': 'ZIM library', 'filebrowser': "File Browser's files", 'recovery-kit': 'Recovery Kit'}


def human(n) -> str:
    n = float(n or 0)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1000 or unit == 'TB':
            return ('%d %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1000.0
    return '?'


def utc(t: Optional[float] = None) -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() if t is None else t))


def parse_sources(spec: str, home: str) -> List[Tuple[str, str]]:
    """'library=docker/auxcomm/data/kiwix,...' -> [('library', '/host/home/docker/auxcomm/data/kiwix'), ...]"""
    out = []
    for part in (spec or '').split(','):
        name, _, rel = part.partition('=')
        name, rel = name.strip(), rel.strip().strip('/')
        if re.match(r'^[a-z0-9-]+$', name) and rel and '..' not in rel.split('/'):
            out.append((name, os.path.join(home, rel)))
    return out


def drive_info(drive: str, server_disk: str) -> Dict:
    """Is the backup drive plugged in and ready?  Size and free space."""
    info = {'connected': False, 'path': drive}
    try:
        if not os.path.isfile(os.path.join(drive, TOP, TAG)):
            info['why'] = 'not connected'
            return info
        if os.stat(drive).st_dev == os.stat(server_disk).st_dev and os.getenv('BACKUP_DRIVE_ALLOW_SAME_DISK') != '1':
            info['why'] = 'the folder is on the server\'s own disk, not the drive'
            return info
        st = os.statvfs(drive)
        info.update({'connected': True, 'size': st.f_blocks * st.f_frsize, 'free': st.f_bavail * st.f_frsize})
    except OSError as e:
        info['why'] = 'cannot read the drive (%s)' % e.strerror
    return info


def _walk(root: str) -> Tuple[Dict[str, Tuple[int, float]], List[str]]:
    """{relative path: (size, mtime)} of the files to copy, and [skipped, why]."""
    files, skipped = {}, []
    if not os.path.isdir(root):
        return files, skipped
    for cur, dirs, names in os.walk(root):
        rel_dir = os.path.relpath(cur, root)
        keep = []
        for d in sorted(dirs):
            p = os.path.join(cur, d)
            if SKIP_NAMES.search(d):
                continue
            if os.path.islink(p):
                skipped.append('%s (a link)' % os.path.normpath(os.path.join(rel_dir, d)))
            elif os.path.exists(os.path.join(p, NOT_BACKED_UP)):
                # 3 Nov 2026: a folder another tool can make again in minutes from what IS backed up (the Recovery
                # Kit's device folders: links to files kept elsewhere, which this copy would count and copy twice)
                skipped.append('%s/ (made again by its own tool; not backed up)' % os.path.normpath(os.path.join(rel_dir, d)))
            elif BAD_EXFAT.search(d):
                skipped.append('%s/ (name the drive cannot hold)' % os.path.normpath(os.path.join(rel_dir, d)))
            else:
                keep.append(d)
        dirs[:] = keep
        for n in names:
            rel = os.path.normpath(os.path.join(rel_dir, n))
            p = os.path.join(cur, n)
            if SKIP_NAMES.search(n):
                continue
            if os.path.islink(p):
                skipped.append('%s (a link)' % rel)
                continue
            if BAD_EXFAT.search(n):
                skipped.append('%s (name the drive cannot hold)' % rel)
                continue
            try:
                st = os.stat(p)
            except OSError:
                continue
            files[rel] = (st.st_size, st.st_mtime)
    return files, skipped


def _same(src: Tuple[int, float], dst: Tuple[int, float]) -> bool:
    return src[0] == dst[0] and abs(src[1] - dst[1]) <= 2.0


class Stopped(Exception):
    pass




DRIVES_ROOT = os.getenv('BACKUP_DRIVES_ROOT', '/usb-drives')
LEGACY_ID = 'backup-drive'
PLAN_EVERY = float(os.getenv('BACKUP_PLAN_MINUTES', '15')) * 60
Files = Dict[str, Tuple[int, float]]


def probe(path: str, server_disk: str) -> Dict:
    """One place a drive may be: is a drive there, its size and free space, and its tag."""
    info = {'path': path, 'connected': False}
    try:
        if not os.path.isdir(path):
            info['why'] = 'not connected'
            return info
        if os.stat(path).st_dev == os.stat(server_disk).st_dev and os.getenv('BACKUP_DRIVE_ALLOW_SAME_DISK') != '1':
            info['why'] = 'not connected'
            return info
        st = os.statvfs(path)
        info.update({'connected': True, 'size': st.f_blocks * st.f_frsize, 'free': st.f_bavail * st.f_frsize,
                     'tag': drive_set.read_tag(path)})
    except OSError as e:
        info['why'] = 'cannot read the drive (%s)' % e.strerror
    return info


def _ours(path: str) -> int:
    """Bytes our backup already uses on a drive (they count as room for the backup)."""
    total = 0
    top = os.path.join(path, drive_set.TOP)
    try:
        # SYSTEM/ (full backup, 2026-10-19) is not room for the data: it stays.
        folders = [os.path.join(top, d) for d in os.listdir(top)
                   if os.path.isdir(os.path.join(top, d)) and d != 'SYSTEM']
    except OSError:
        folders = []
    for cur, _dirs, names in (w for f in folders for w in os.walk(f)):
        for n in names:
            try:
                total += os.path.getsize(os.path.join(cur, n))
            except OSError:
                pass
    return total


class DataCopy:
    """One copy run at a time, in its own thread; reports through status (a dict) and save().

    Also keeps the drive set (``drive_set.json`` in the state folder): which
    numbered drives belong to the backup, how much each can hold, which unit
    of data lives on which drive, and what was last copied to each.
    """

    def __init__(self, sources: List[Tuple[str, str]], drive: str, server_disk: str, state_dir: str,
                 save: Callable[[], None], status: Dict, log: Callable[[str], None],
                 drives_root: Optional[str] = None):
        self.sources, self.drive, self.server_disk, self.state_dir = sources, drive, server_disk, state_dir
        self.drives_root = DRIVES_ROOT if drives_root is None else drives_root
        self.save, self.st, self.log = save, status, log
        self.thread: Optional[threading.Thread] = None
        self._last_save = 0.0
        self._lock = threading.Lock()
        self.last_plan = 0.0

    # --- the set's record ------------------------------------------------------

    def set_path(self) -> str:
        return os.path.join(self.state_dir, 'drive_set.json')

    def load_set(self) -> Dict:
        try:
            with open(self.set_path(), encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get('id'):
                data.setdefault('drives', {})
                data.setdefault('assign', {})
                data.setdefault('done', {})
                return data
        except (OSError, ValueError):
            pass
        return {'id': drive_set.new_set_id(), 'created': utc(), 'drives': {}, 'assign': {}, 'done': {}}

    def save_set(self, data: Dict) -> None:
        path = self.set_path()
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=1)
        os.replace(path + '.tmp', path)

    # --- drives --------------------------------------------------------------------

    def places(self) -> List[Tuple[str, str]]:
        """(id, path) of every place a drive can appear."""
        out = []
        if self.drive:
            out.append((LEGACY_ID, self.drive))
        try:
            for n in sorted(os.listdir(self.drives_root)):
                p = os.path.join(self.drives_root, n)
                if drive_set.SAFE_ID.match(n) and n != LEGACY_ID and os.path.isdir(p):
                    out.append((n, p))
        except OSError:
            pass
        return out

    def scan(self, data: Dict) -> Tuple[Dict[str, Dict], List[Dict]]:
        """({number: probe} for the set's drives plugged in now, [drives that are not in the set])."""
        mine, others = {}, []
        for pid, path in self.places():
            p = probe(path, self.server_disk)
            if not p['connected']:
                continue
            p['id'] = pid
            tag = p.get('tag')
            if tag and tag.get('legacy') and not data['drives']:
                # The drive prepared on 2026-10-16, before sets: it becomes drive 1.
                drive_set.write_tag(path, data['id'], '1', 'adopted')
                data['drives']['1'] = {'size': p['size'], 'capacity': p['free'] + _ours(path) - RESERVE,
                                       'seen': utc(), 'prepared': utc(), 'where': pid, 'label': ''}
                self.save_set(data)
                self.log('The backup drive already in use became drive 1 of set %s' % data['id'])
                tag = p['tag'] = drive_set.read_tag(path)
            if tag and tag.get('set') == data['id'] and tag.get('number') in data['drives']:
                mine[tag['number']] = p
            else:
                p['other_set'] = bool(tag and not tag.get('legacy'))
                p['legacy'] = bool(tag and tag.get('legacy'))
                others.append(p)
        return mine, others

    def prepare(self, place_id: str, by: str = '', label: str = '') -> str:
        """Add the drive at ``place_id`` to the set as the next number.  Returns a message."""
        if self.running():
            return 'Not now: a data backup is running.'
        with self._lock:
            data = self.load_set()
            mine, others = self.scan(data)
            target = next((p for p in others if p['id'] == place_id), None)
            if target is None:
                return 'That drive is not plugged in, or is already in the set.'
            if target.get('other_set'):
                return ('That drive belongs to another backup set. Delete its KJ6TTN-backup folder on a '
                        'computer first if it may be reused.')
            number = str(max([int(n) for n in data['drives']] or [0]) + 1)
            drive_set.write_tag(target['path'], data['id'], number, by)
            data['drives'][number] = {'size': target['size'],
                                      'capacity': target['free'] + _ours(target['path']) - RESERVE,
                                      'seen': utc(), 'prepared': utc(), 'where': place_id,
                                      'label': (label or '')[:40]}
            self.save_set(data)
        self.log('Drive %s (%s) added to backup set %s by %s' % (number, human(target['size']), data['id'], by or '?'))
        self.refresh_plan(force=True)
        return 'Added as drive %s of the set. Write "KJ6TTN backup, drive %s" on it.' % (number, number)

    def forget(self, number: str, by: str = '') -> str:
        """Take a lost or broken drive out of the set; what it held is placed again."""
        if self.running():
            return 'Not now: a data backup is running.'
        with self._lock:
            data = self.load_set()
            if number not in data['drives']:
                return 'There is no drive %s in the set.' % number
            data['drives'].pop(number)
            data['done'].pop(number, None)
            data['assign'] = {k: v for k, v in data['assign'].items() if v != number}
            self.save_set(data)
        self.log('Drive %s taken out of backup set %s by %s' % (number, data['id'], by or '?'))
        self.refresh_plan(force=True)
        return 'Drive %s is no longer part of the set. What it held goes on the other drives at the next backup.' % number

    # --- looking at the data ---------------------------------------------------------

    def _walk_sources(self) -> Tuple[Dict[str, Files], List[str]]:
        files, skipped = {}, []
        for name, src in self.sources:
            if os.path.isdir(src):
                f, s = _walk(src)
                files[name] = f
                skipped.extend('%s/%s' % (name, x) for x in s)
        return files, skipped

    def _units(self, files: Dict[str, Files], data: Dict) -> Dict[str, Dict]:
        caps = [int(d.get('capacity') or 0) for d in data['drives'].values()]
        return drive_set.units_of(files, max(caps) if caps else 1 << 62)

    def refresh_plan(self, force: bool = False) -> None:
        """Work out the plan and what each drive is waiting for, for the card (no copying)."""
        if self.running() or (not force and time.time() - self.last_plan < PLAN_EVERY):
            return
        self.last_plan = time.time()
        try:
            with self._lock:
                data = self.load_set()
                mine, others = self.scan(data)
                for n, p in mine.items():
                    d = data['drives'][n]
                    d['size'], d['seen'], d['where'] = p['size'], utc(), p['id']
                files, _skipped = self._walk_sources()
                units = self._units(files, data)
                pl = drive_set.plan(units, data['drives'], data['assign'])
                self.st['set'] = self._summary(data, units, pl, files, mine, others)
                self.st['found'] = [{'id': p['id'], 'size': p['size'], 'free': p['free'],
                                     'other_set': p.get('other_set', False)} for p in others]
        except Exception as e:                        # the card must still show
            self.st['set_error'] = str(e)
        self.save()

    def _summary(self, data: Dict, units: Dict, pl: Dict, files: Dict, mine: Dict, others: List) -> Dict:
        drives = []
        for n in sorted(data['drives'], key=int):
            d = data['drives'][n]
            keys = [k for k, v in pl['assign'].items() if v == n]
            waiting = [k for k in keys
                       if (data['done'].get(n) or {}).get(k) != drive_set.fingerprint(files[units[k]['source']],
                                                                                      units[k]['files'])]
            drives.append({'number': n, 'label': d.get('label', ''), 'size': d.get('size', 0),
                           'capacity': d.get('capacity', 0), 'planned': pl['used'].get(n, 0),
                           'units': len(keys), 'waiting': len(waiting),
                           'waiting_bytes': sum(units[k]['bytes'] for k in waiting),
                           'connected': n in mine, 'free': mine[n]['free'] if n in mine else None,
                           'seen': d.get('seen', ''), 'where': mine[n]['id'] if n in mine else d.get('where', '')})
        return {'id': data['id'], 'drives': drives, 'count': len(drives), 'need': pl['need'],
                'capacity': pl['capacity'], 'fits': not pl['unplaced'], 'short_by': pl['short_by'],
                'unplaced': pl['unplaced'][:30], 'too_big': pl['too_big_for_any'][:10],
                'biggest': pl['biggest'], 'at': utc()}

    # --- control -------------------------------------------------------------

    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def start(self, by: str = '') -> bool:
        if self.running():
            return False
        self._clear_stop()
        self.thread = threading.Thread(target=self._run, args=(by,), daemon=True)
        self.thread.start()
        return True

    def stop_path(self) -> str:
        return os.path.join(self.state_dir, 'data_stop.json')

    def _clear_stop(self):
        try:
            os.remove(self.stop_path())
        except OSError:
            pass

    def _check_stop(self):
        if os.path.exists(self.stop_path()):
            raise Stopped()

    def _tick(self, force: bool = False):
        now = time.time()
        if force or now - self._last_save > 3:
            self._last_save = now
            p = self.st
            if p.get('done_bytes') and p.get('started_at'):
                speed = p['done_bytes'] / max(1.0, now - p['started_at'])
                p['speed'] = speed
                left = max(0, p.get('total_bytes', 0) - p['done_bytes'])
                p['eta_seconds'] = int(left / speed) if speed > 0 else None
            self.save()

    # --- the run -----------------------------------------------------------------

    def _run(self, by: str):
        st = self.st
        st.update({'state': 'working', 'phase': 'Checking the drives', 'by': by, 'started': utc(),
                   'started_at': time.time(), 'finished': '', 'error': '', 'done_bytes': 0, 'total_bytes': 0,
                   'done_files': 0, 'total_files': 0, 'current': '', 'speed': 0, 'eta_seconds': None,
                   'skipped': [], 'failed': [], 'removed': 0, 'guarded': [], 'drive_notes': []})
        self._tick(force=True)
        try:
            with self._lock:
                self._copy_all()
                st['phase'] = 'Making sure everything is written to the drive'
                self._tick(force=True)
                os.sync()
            st.update({'state': 'idle', 'phase': '', 'current': '', 'finished': utc()})
            st['last_ok'] = {'at': st['finished'], 'by': by, 'files': st['total_files'], 'bytes': st['total_bytes'],
                             'copied': st['done_files'], 'copied_bytes': st['done_bytes'], 'removed': st['removed'],
                             'skipped': len(st['skipped']), 'failed': len(st['failed']),
                             'seconds': int(time.time() - st['started_at']), 'drives': st.get('run_drives', [])}
            self.log('Data backup finished (drive%s %s): %d files copied (%s), %d removed, %d skipped, %d failed'
                     % ('s' if len(st.get('run_drives', [])) != 1 else '', ', '.join(st.get('run_drives', [])),
                        st['done_files'], human(st['done_bytes']), st['removed'], len(st['skipped']), len(st['failed'])))
        except Stopped:
            st.update({'state': 'idle', 'phase': '', 'current': '', 'finished': utc(), 'error': '',
                       'stopped': utc()})
            self.log('Data backup stopped by request; press Data backup again to carry on.')
        except Exception as e:                       # report, never crash the helper
            st.update({'state': 'idle', 'phase': '', 'current': '', 'finished': utc(), 'error': str(e)})
            self.log('Data backup failed: %s' % e)
        finally:
            self._clear_stop()
            self._tick(force=True)
            self.last_plan = 0.0
            threading.Thread(target=self.refresh_plan, kwargs={'force': True}, daemon=True).start()

    def _copy_all(self):
        st = self.st
        data = self.load_set()
        mine, others = self.scan(data)
        if not data['drives']:
            raise RuntimeError('No backup drive yet. Plug in a USB drive and press "Add to the backup" next to it.')
        if not mine:
            raise RuntimeError('None of the backup drives is plugged in (the set has %d: %s).'
                               % (len(data['drives']), ', '.join('drive %s' % n for n in sorted(data['drives'], key=int))))
        counts = st.setdefault('counts', {})       # files per folder last run, for the shrink guard

        # 1. Look at the server.
        st['phase'] = 'Looking at the files on the server'
        self._tick(force=True)
        files, skipped = {}, []
        guarded = set()
        for name, src in self.sources:
            self._check_stop()
            if not os.path.isdir(src):
                st['guarded'].append('%s: folder not found on the server, left as it is on the drives'
                                     % LABELS.get(name, name))
                guarded.add(name)
                continue
            f, s = _walk(src)
            files[name] = f
            skipped.extend('%s/%s' % (name, x) for x in s)
            prev = counts.get(name) or 0
            if (not f) or (prev and len(f) < prev * SHRINK_GUARD):
                st['guarded'].append('%s: only %d files on the server (%d last time); nothing removed from the drives'
                                     % (LABELS.get(name, name), len(f), prev))
                guarded.add(name)
        st['skipped'] = skipped[:200]

        # 2. How much room each plugged-in drive has for us now, then the plan.
        for n, p in mine.items():
            self._check_stop()
            d = data['drives'][n]
            d.update({'size': p['size'], 'capacity': max(0, p['free'] + _ours(p['path']) - RESERVE),
                      'seen': utc(), 'where': p['id']})
        units = self._units(files, data)
        pl = drive_set.plan(units, data['drives'], data['assign'])
        data['assign'] = pl['assign']
        self.save_set(data)
        unit_of = {}
        for k, u in units.items():
            for r in u['files']:
                unit_of[(u['source'], r)] = k
        fps = {k: drive_set.fingerprint(files[u['source']], u['files']) for k, u in units.items()}
        if pl['unplaced']:
            st['drive_notes'].append('The set is too small: %s (%d part%s) not on any drive; about %s more room needed. '
                                     'Add another drive.' % (human(pl['short_by']), len(pl['unplaced']),
                                                              '' if len(pl['unplaced']) == 1 else 's', human(pl['short_by'])))

        # 3. Each plugged-in drive: work out what to remove and copy.
        work = []
        for n in sorted(mine, key=int):
            p = mine[n]
            top = os.path.join(p['path'], drive_set.TOP)
            remove, copy = [], []
            done_n = data['done'].setdefault(n, {})
            for name, _src in self.sources:
                dst = os.path.join(top, name)
                os.makedirs(dst, exist_ok=True)
                self._remove_parts(dst)
                dfiles, _ = _walk(dst)
                sfiles = files.get(name, {})
                for r in dfiles:
                    if name in guarded:
                        break
                    if r not in sfiles:
                        remove.append((name, r))                      # gone from the server
                        continue
                    k = unit_of.get((name, r))
                    home = pl['assign'].get(k)
                    if home == n or home is None:
                        continue
                    if (data['done'].get(home) or {}).get(k) == fps.get(k):
                        remove.append((name, r))                      # safely on its new drive already
                for k, home in pl['assign'].items():
                    if home != n or units[k]['source'] != name:
                        continue
                    for r in units[k]['files']:
                        if r not in dfiles or not _same(sfiles[r], dfiles[r]):
                            copy.append((k, name, r))
            work.append((n, p, top, remove, copy))
        st['total_bytes'] = sum(files[name][r][0] for _n, _p, _t, _rm, cp in work for _k, name, r in cp)
        st['total_files'] = sum(len(w[4]) for w in work)
        st['all_files'] = sum(len(f) for f in files.values())
        st['all_bytes'] = sum(v[0] for f in files.values() for v in f.values())
        st['run_drives'] = [n for n, *_ in work]

        # 4. Remove, then copy, one drive at a time.
        for n, p, top, remove, copy in work:
            label = 'drive %s' % n
            if remove:
                st['phase'] = 'Removing old copies from %s' % label
                self._tick(force=True)
            for name, r in remove:
                self._check_stop()
                try:
                    os.remove(os.path.join(top, name, r))
                    st['removed'] += 1
                except OSError:
                    pass
            for name, _src in self.sources:
                self._prune_empty(os.path.join(top, name))
            done_n = data['done'].setdefault(n, {})
            for k in list(done_n):
                if pl['assign'].get(k) != n:
                    done_n.pop(k, None)
            free = probe(p['path'], self.server_disk).get('free', 0)
            need = sum(files[name][r][0] for _k, name, r in copy)
            if need + RESERVE > free:
                st['drive_notes'].append('Drive %s: %s to copy but only %s free (keeping %s spare); '
                                         'copying what fits.' % (n, human(need), human(free), human(RESERVE)))
            st['phase'] = 'Copying to %s' % label
            failed_units = set()
            room = free - RESERVE
            for k, name, r in sorted(copy, key=lambda c: (c[0], c[2])):
                self._check_stop()
                size = files[name][r][0]
                if size > room:
                    failed_units.add(k)
                    st['done_bytes'] += size
                    continue
                st['current'] = '%s: %s/%s' % (label, name, r)
                ok = self._copy_one(os.path.join(files_root(self.sources, name), r), os.path.join(top, name, r),
                                    files[name][r])
                if ok:
                    room -= size
                else:
                    failed_units.add(k)
            for k, home in pl['assign'].items():
                if home == n and k not in failed_units:
                    done_n[k] = fps[k]
            st['current'] = ''
            for name in files:
                if name not in guarded:
                    counts[name] = len(files[name])
            self.save_set(data)
            self._write_index(p['path'], data, units, pl)
            self._write_note(top, n, data)
        # The list of what is where goes on every plugged-in drive, after all of them are done.
        for n, p, *_ in work:
            self._write_index(p['path'], data, units, pl)

    def _copy_one(self, src: str, dst: str, meta: Tuple[int, float]) -> bool:
        st = self.st
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        part = dst + '.part'
        before = st['done_bytes']
        try:
            with open(src, 'rb') as fi, open(part, 'wb') as fo:
                while True:
                    self._check_stop()
                    chunk = fi.read(CHUNK)
                    if not chunk:
                        break
                    fo.write(chunk)
                    st['done_bytes'] += len(chunk)
                    self._tick()
                # 2026-10-19: on the drive for real before it counts as copied (a drive pulled right after
                # "finished" must not hold half-written files that the next run trusts by size and time).
                fo.flush()
                os.fsync(fo.fileno())
            now = os.stat(src)
            if now.st_size != meta[0] or abs(now.st_mtime - meta[1]) > 2.0:
                raise OSError('it changed while being copied; it will be copied next time')
            os.utime(part, (meta[1], meta[1]))
            os.replace(part, dst)
            st['done_files'] += 1
            return True
        except Stopped:
            self._rm(part)
            raise
        except OSError as e:
            self._rm(part)
            st['done_bytes'] = before + meta[0]       # keep the progress bar honest
            if e.errno == 28:                          # ENOSPC
                raise RuntimeError('The drive is full.')
            st['failed'].append('%s (%s)' % (st['current'], e.strerror or e))
            del st['failed'][100:]
            return False

    @staticmethod
    def _rm(path: str):
        try:
            os.remove(path)
        except OSError:
            pass

    def _remove_parts(self, dst: str):
        for cur, _dirs, names in os.walk(dst):
            for n in names:
                if n.endswith('.part'):
                    self._rm(os.path.join(cur, n))

    @staticmethod
    def _prune_empty(dst: str):
        for cur, dirs, names in os.walk(dst, topdown=False):
            if cur != dst and not dirs and not names:
                try:
                    os.rmdir(cur)
                except OSError:
                    pass

    def _write_index(self, mount: str, data: Dict, units: Dict, pl: Dict):
        top = os.path.join(mount, drive_set.TOP)
        try:
            text = drive_set.contents_text(data['id'], data['drives'], units, pl['assign'], data['done'], human)
            with open(os.path.join(top, 'CONTENTS.txt'), 'w', encoding='utf-8') as f:
                f.write(text)
            with open(os.path.join(top, 'set.json'), 'w', encoding='utf-8') as f:
                json.dump({'set': data['id'], 'written': utc(),
                           'drives': {n: {'size': d.get('size'), 'label': d.get('label', '')}
                                      for n, d in data['drives'].items()},
                           'on_drive': pl['assign']}, f, indent=1)
        except OSError:
            pass

    def _write_note(self, top: str, number: str = '1', data: Optional[Dict] = None):
        count = len((data or {}).get('drives') or {}) or 1
        text = ('KJ6TTN server data backup, drive %s of %d (set %s)\n'
                'Last finished on this drive: %s UTC\n\n'
                'library/       the ZIM library (data/kiwix on the server)\n'
                'filebrowser/   File Browser\'s files (data/filebrowser/data)\n'
                'recovery-kit/  the Recovery Kit (data/recovery-kit)\n\n'
                'With several drives, each holds whole shelves and sections; CONTENTS.txt\n'
                '(on every drive) says which drive holds what.\n\n'
                'Plain folders: any computer can read them. To restore, copy each folder back\n'
                'to the same place under /home/kj6ttn/docker/auxcomm/data/ (see RESTORE.txt in\n'
                'the system backup).\n') % (number, count, (data or {}).get('id', ''),
                                            utc().replace('T', ' ').rstrip('Z'))
        try:
            with open(os.path.join(top, 'README.txt'), 'w', encoding='utf-8') as f:
                f.write(text)
        except OSError:
            pass


def files_root(sources: List[Tuple[str, str]], name: str) -> str:
    return dict(sources)[name]
