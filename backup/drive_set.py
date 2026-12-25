"""A data backup spread over several numbered drives (2026-10-17).

The owner, 2026-10-16: "if the drive isn't big enough for a 4 TB backup and the
person says they have two 1 TB drives and one 2 TB drive, you can back up and
number the drives".

How the backup is split:

  * The data is cut into *units*: one library shelf, one File Browser
    section, one Recovery Kit group (the folders straight under each source).
    A unit goes whole onto one drive, so restoring one shelf needs one drive.
  * Only a unit too big for every drive in the set is split, into its own
    sub-folders (and, at the bottom, single files).  Files are never cut, so
    each drive is plain folders any computer can read on its own.
  * A unit stays on the drive it was first put on while it still fits, so a
    later backup only needs the drives whose units changed.
  * Biggest units are placed first, each on the lowest-numbered drive with
    room.  What fits nowhere is listed, with how much more room is needed.

Everything here is plain data in, plain data out; data_copy.py does the
copying and keeps the set's record in ``drive_set.json``.
"""
import hashlib
import json
import os
import re
import time
from typing import Dict, List, Optional, Tuple

TAG = '.auxcomm-backup-drive'
TOP = 'KJ6TTN-backup'
Files = Dict[str, Tuple[int, float]]           # path inside its source -> (size, mtime)


def utc(t: Optional[float] = None) -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() if t is None else t))


def new_set_id() -> str:
    return hashlib.sha1(('%f-%d' % (time.time(), os.getpid())).encode()).hexdigest()[:6].upper()


# --- the tag file on each drive --------------------------------------------------

def read_tag(mount: str) -> Optional[Dict]:
    """None: not a backup drive.  {'legacy': True}: prepared before sets existed."""
    path = os.path.join(mount, TOP, TAG)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get('set') and str(data.get('number', '')).isdigit():
            return {'set': str(data['set']), 'number': str(int(data['number'])),
                    'prepared': str(data.get('prepared', '')), 'by': str(data.get('by', ''))}
    except (OSError, ValueError):
        pass
    return {'legacy': True}


def write_tag(mount: str, set_id: str, number: str, by: str = '') -> None:
    top = os.path.join(mount, TOP)
    os.makedirs(top, exist_ok=True)
    path = os.path.join(top, TAG)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'set': set_id, 'number': int(number), 'prepared': utc(), 'by': by,
                   'what': 'KJ6TTN server data backup, drive %s of set %s' % (number, set_id)}, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + '.tmp', path)


# --- units -----------------------------------------------------------------------

def _parts(rel: str) -> List[str]:
    return rel.replace('\\', '/').split('/')


def units_of(sources: Dict[str, Files], too_big: int) -> Dict[str, Dict]:
    """{unit key: {'source', 'prefix', 'bytes', 'files': [rel, ...]}}.

    The key is ``<source>/<folder>`` (or deeper when split).  A unit bigger
    than ``too_big`` is split one level at a time; a single file is never split.
    """
    out: Dict[str, Dict] = {}

    def group(name: str, files: List[Tuple[str, int]], depth: int):
        buckets: Dict[str, List[Tuple[str, int]]] = {}
        for rel, size in files:
            p = _parts(rel)
            key = '/'.join(p[:depth]) if len(p) > depth else rel     # a file at this level is its own unit
            buckets.setdefault(key, []).append((rel, size))
        for prefix, items in sorted(buckets.items()):
            total = sum(s for _r, s in items)
            single = len(items) == 1 and items[0][0] == prefix
            if total > too_big and not single:
                group(name, items, depth + 1)
                continue
            out['%s/%s' % (name, prefix)] = {'source': name, 'prefix': prefix, 'bytes': total,
                                             'files': [r for r, _s in items]}

    for name, files in sources.items():
        group(name, [(r, v[0]) for r, v in files.items()], 1)
    return out


def fingerprint(files: Files, rels: List[str]) -> str:
    h = hashlib.sha1()
    for r in sorted(rels):
        size, mtime = files[r]
        h.update(('%s\0%d\0%d\n' % (r, size, int(mtime))).encode('utf-8', 'surrogateescape'))
    return h.hexdigest()[:16]


# --- the plan --------------------------------------------------------------------

def plan(units: Dict[str, Dict], drives: Dict[str, Dict], assign: Dict[str, str]) -> Dict:
    """Which drive each unit goes on.

    ``drives``: {'1': {'capacity': bytes it can hold for us}, ...}.
    ``assign``: last time's choices, kept while they still fit.
    Returns {'assign', 'unplaced': [keys], 'used': {n: bytes}, 'need', 'capacity',
    'short_by', 'biggest', 'too_big_for_any': [keys]}.
    """
    order = sorted(drives, key=int)
    room = {n: max(0, int(drives[n].get('capacity') or 0)) for n in order}
    used = {n: 0 for n in order}
    new_assign: Dict[str, str] = {}
    by_size = sorted(units, key=lambda k: (-units[k]['bytes'], k))

    for k in by_size:                                       # 1. keep where it was, if it fits
        n = assign.get(k)
        if n in room and used[n] + units[k]['bytes'] <= room[n]:
            new_assign[k] = n
            used[n] += units[k]['bytes']
    unplaced = []
    for k in by_size:                                       # 2. the rest: first drive with room
        if k in new_assign:
            continue
        for n in order:
            if used[n] + units[k]['bytes'] <= room[n]:
                new_assign[k] = n
                used[n] += units[k]['bytes']
                break
        else:
            unplaced.append(k)
    need = sum(u['bytes'] for u in units.values())
    capacity = sum(room.values())
    biggest_drive = max(room.values()) if room else 0
    return {
        'assign': new_assign, 'unplaced': unplaced, 'used': used, 'need': need, 'capacity': capacity,
        'short_by': sum(units[k]['bytes'] for k in unplaced),
        'biggest': max((u['bytes'] for u in units.values()), default=0),
        'too_big_for_any': [k for k in unplaced if units[k]['bytes'] > biggest_drive],
    }


def contents_text(set_id: str, drives: Dict[str, Dict], units: Dict[str, Dict], assign: Dict[str, str],
                  done: Dict[str, Dict[str, str]], human) -> str:
    """CONTENTS.txt, written to every drive of the set: what is on which drive."""
    lines = ['KJ6TTN server data backup, set %s: what is on which drive' % set_id,
             'Written %s UTC. Every drive of the set carries this same list.' % utc().replace('T', ' ').rstrip('Z'),
             '']
    for n in sorted(drives, key=int):
        d = drives[n]
        mine = sorted(k for k, v in assign.items() if v == n)
        lines.append('Drive %s of %d%s: %s planned' % (n, len(drives),
                                                       (' (%s)' % d['label']) if d.get('label') else '',
                                                       human(sum(units[k]['bytes'] for k in mine if k in units))))
        for k in mine:
            if k in units:
                flag = '' if (done.get(n) or {}).get(k) else '   (not copied yet)'
                lines.append('    %-60s %10s%s' % (k, human(units[k]['bytes']), flag))
        lines.append('')
    left = sorted(k for k in units if k not in assign)
    if left:
        lines.append('NOT ON ANY DRIVE (the set is too small):')
        lines += ['    %-60s %10s' % (k, human(units[k]['bytes'])) for k in left]
        lines.append('')
    lines += ['Folders: library/ = ZIM library (data/kiwix), filebrowser/ = File Browser\'s files',
              '(data/filebrowser/data), recovery-kit/ = Recovery Kit (data/recovery-kit).',
              'To restore, copy each folder back to the same place under /home/kj6ttn/docker/auxcomm/data/',
              'from whichever drive holds it (see RESTORE.txt in the system backup).']
    return '\n'.join(lines) + '\n'


SAFE_ID = re.compile(r'^[A-Za-z0-9-]{1,64}$')
