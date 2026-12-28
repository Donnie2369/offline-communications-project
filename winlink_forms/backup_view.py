"""The "Backups" card on the Manager's General tab (2026-10-15).

The backup helper (its own container, ``backup/``) makes the system backup
when asked and writes ``status.json`` and the files into
``<manager data>/backup/``.  This module only reads that, leaves
``request.json`` when an admin presses "Make a system backup now", lets an
admin download the files, and keeps network device settings files added by
hand (they go into the next system backup).  Admins only: the backups hold
passwords.

Network device settings (2026-10-16, was UniFi only): the UniFi gateway's
``.unifi`` console backup was refused because only the older ``.unf`` was
accepted.  Now each kind of network box has its own place, keeping its last
5 files: ``<backup>/devices/<kind>/<YYYYMMDD-HHMMSS>__<name>.<ext>``.
Files are not opened or checked inside; only the ending and size are.  (2026-10-18: a zip's list of
names is read, never unpacked, to catch an empty zip or one holding only a script; programs, scripts
and shortcuts are refused; the Winlink gateway PC has its own type; the card sends the file itself,
with a progress bar and plain-language messages, and gets a JSON answer.)
"""

import json
import os
import re
import zipfile
from datetime import datetime, timezone
from functools import wraps
from typing import Dict, List, Optional, Tuple

from markupsafe import Markup
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, send_from_directory, session, url_for

import manager_settings

backup_bp = Blueprint('backup', __name__)

STALE_MINUTES = 5
BACKUP_NAME = re.compile(r'^system-backup-\d{8}-\d{4}Z\.tar\.gz$')
UNIFI_NAME = re.compile(r'^unifi-\d{8}-\d{6}\.unf$')          # before 2026-10-16
UNIFI_KEEP = 5
UNIFI_MAX = 200 * 1000 * 1000
DEVICE_KEEP = 3                 # per box (kind + name); 2026-10-18: 5 -> 3 
DEVICE_STALE_DAYS = 30          # a box whose newest copy is older than this is shown in yellow
DEVICE_MAX = UNIFI_MAX
# kind: (label, accepted endings, where to get the file, how to load it back)
# 25 Dec 2026: named by what the device does, not by the first stations' own makes; the make goes in the name ("Trailer
# Linovision switch").  The keys stay as they were (they are the folders the kept files are in), so nothing moves.
CONFIG_ENDINGS = ('.cfg', '.conf', '.config', '.txt', '.bin', '.dat', '.json', '.xml', '.yaml', '.yml', '.tar', '.tar.gz', '.tgz',
                  '.gz', '.zip', '.backup', '.bak', '.rsc', '.unf', '.unifi')
DEVICES = {
    'edgeswitch': ('Network switch or PoE switch', CONFIG_ENDINGS,
                   'the switch\'s own web page. EdgeSwitch: System, Configuration Backup, Download. Linovision: System '
                   'Config, Management Config, HTTP, Download Startup Config. Other makes: look for Backup or Export',
                   'the same page of the switch: Upload or Restore (same model)'),
    'unifi': ('Wi-Fi access point or controller', CONFIG_ENDINGS,
              'UniFi: Settings, System (or Control Plane), Backups, Download. Omada: Settings, Maintenance, Backup. '
              'Other makes: the access point\'s own Backup or Export page',
              'the same page of the controller or access point: Restore, and choose the file'),
    'mikrotik': ('Router or gateway', CONFIG_ENDINGS,
                 'the router\'s own web page: Backup or Export. MikroTik: WinBox or WebFig, Files, Backup (or System, '
                 'Export for an .rsc). A UniFi gateway: Settings, Control Plane, Backups',
                 'the same page of the router: Restore. MikroTik: drag the .backup into Files, then Restore'),
    # 2026-10-17 late: AREDN's own backup page saves a file ending in .backup (the old type only took
    # .tar.gz/.tgz and refused it).  Nodes and the LBE radios alike.
    'aredn': ('AREDN node or radio', ('.backup', '.tar.gz', '.tgz'),
              'the AREDN node or radio page, logged in from the AREDN side: its backup button (saves a .backup file)',
              'the AREDN node or radio page: restore from backup (same model and firmware)'),
    # Grandstream phones and PBX (2026-10-17): a GXP2140's full backup is a .uf file.
    'grandstream': ('Phone or phone system (PBX)', ('.uf', '.bin', '.cfg', '.txt', '.xml', '.tar', '.tar.gz', '.tgz', '.zip'),
                    'Grandstream phone: Maintenance, Upgrade and Provisioning, Download/Export config (.uf is the full backup). '
                    'PBX UCM6304: Maintenance, Backup',
                    'Phone: Maintenance, Upgrade and Provisioning, Upload config. PBX: Maintenance, Backup, Restore'),
    # The Winlink gateway PC (2026-10-18): one zip made by C:\RMS\Backup Gateway.bat on that PC (its RMS
    # and VARA folders plus a "System Settings" export).  The zip's list of names is read (never unpacked).
    'winlink': ('Winlink gateway PC', ('.zip',),
                'the gateway PC: double-click C:\\RMS\\Backup Gateway.bat (Yes for administrator), then add the '
                '"Winlink Gateway Backup ....zip" it puts on the Desktop',
                'put the folders in the zip back where they came from on the gateway PC; the System Settings '
                'folder holds the firewall, power plan, Startup shortcuts and network settings'),
    # Any file at all (2026-10-17): kept exactly as it is, never opened or run.
    'other': ('Other device', ('any file',),
              'the device\'s own backup or export page',
              'the device\'s own restore page'),
}
NAMED_KINDS = ('other', 'grandstream', 'edgeswitch', 'unifi', 'mikrotik')         # a name is needed so the file can be found again
DEVICE_FILE = re.compile(r'^(\d{8}-\d{6})__([a-z0-9-]{1,40})((?:\.[a-z0-9]{1,10}){1,2})$')
DEVICE_RESULT_MINUTES = 30
# 2026-10-18: the gateway's backup .bat (1.16 KB) was zipped and sent instead of the backup it makes.
# Programs, scripts and shortcuts are never a settings file, so they are refused for every device type,
# on their own or as the only thing in a zip.
SCRIPT_ENDINGS = ('.bat', '.cmd', '.ps1', '.psm1', '.vbs', '.vbe', '.wsf', '.exe', '.msi', '.com', '.scr',
                  '.lnk', '.url', '.reg')
WINLINK_MIN = 50 * 1000                        # a real gateway backup is megabytes
DEFAULT_NAMES = {'winlink': 'winlink-gateway'}
SCRIPT_TEXT = ('Not added: this looks like a program, script or shortcut (%s), not a settings backup. '
               'On the Winlink gateway, double-click C:\\RMS\\Backup Gateway.bat and add the '
               '"Winlink Gateway Backup ....zip" it puts on the Desktop.')


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            flash('Only an admin can make or download backups.', 'error')
            return redirect(url_for('manager'))
        return f(*args, **kwargs)
    return wrapper


def folder() -> str:
    path = os.path.join(manager_settings.data_folder(), 'backup')
    os.makedirs(os.path.join(path, 'unifi'), exist_ok=True)
    return path


def slug(text: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')[:40]


def ending(filename: str, allowed) -> str:
    low = (filename or '').lower()
    return next((e for e in sorted(allowed, key=len, reverse=True) if low.endswith(e)), '')


def _aredn_out_of_other(root: str) -> None:
    """Once: AREDN .backup files that had to be added as "Other device" (before the AREDN type took
    .backup) move to the AREDN folder, names kept.  Any .backup under Other is an AREDN one here
    (the kit has no plain MikroTik router).  Logged once in devices/log.jsonl."""
    src, dst = os.path.join(root, 'other'), os.path.join(root, 'aredn')
    try:
        names = [n for n in os.listdir(src) if DEVICE_FILE.match(n) and n.lower().endswith('.backup')]
    except OSError:
        return
    if not names:
        return
    os.makedirs(dst, exist_ok=True)
    moved = []
    for n in sorted(names):
        if os.path.exists(os.path.join(dst, n)):
            continue
        try:
            os.replace(os.path.join(src, n), os.path.join(dst, n))
            moved.append(n)
        except OSError:
            continue
    if moved:
        row = {'ok': True, 'text': 'Moved %d AREDN backup%s from Other device to AREDN node or radio: %s'
               % (len(moved), '' if len(moved) == 1 else 's', ', '.join(moved)),
               'file': '', 'by': 'system', 'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
        try:
            with open(os.path.join(root, 'log.jsonl'), 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(row) + '\n')
        except OSError:
            pass


def _winlink_out_of_other(root: str) -> None:
    """Once (2026-10-18): the Winlink gateway zips added as "Other device" before the gateway had its
    own type (name starting "winlink", ending .zip) move to the Winlink gateway PC folder, names kept.
    Logged once in devices/log.jsonl."""
    src, dst = os.path.join(root, 'other'), os.path.join(root, 'winlink')
    try:
        names = [n for n in os.listdir(src)
                 if DEVICE_FILE.match(n) and DEVICE_FILE.match(n).group(2).startswith('winlink')
                 and n.lower().endswith('.zip')]
    except OSError:
        return
    if not names:
        return
    os.makedirs(dst, exist_ok=True)
    moved = []
    for n in sorted(names):
        if os.path.exists(os.path.join(dst, n)):
            continue
        try:
            os.replace(os.path.join(src, n), os.path.join(dst, n))
            moved.append(n)
        except OSError:
            continue
    if moved:
        row = {'ok': True, 'text': 'Moved %d Winlink gateway backup%s from Other device to Winlink gateway PC: %s'
               % (len(moved), '' if len(moved) == 1 else 's', ', '.join(moved)),
               'file': '', 'by': 'system', 'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
        try:
            with open(os.path.join(root, 'log.jsonl'), 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(row) + '\n')
        except OSError:
            pass


def _script_ending(filename: str) -> str:
    low = os.path.basename((filename or '').replace('\\', '/')).lower()
    return next((e for e in SCRIPT_ENDINGS if low.endswith(e)), '')


def _zip_look(path: str):
    """The names inside a zip, never unpacked: (files, folders, script_files, names) or None if it is
    not a readable zip.  Windows zips may use backslashes."""
    try:
        with zipfile.ZipFile(path) as z:
            names = [i.filename.replace('\\', '/') for i in z.infolist()]
    except (zipfile.BadZipFile, OSError, ValueError, RuntimeError, NotImplementedError):
        return None
    files = [n for n in names if n and not n.endswith('/')]
    folders = set()
    for n in names:
        parts = n.rstrip('/').split('/')
        rng = len(parts) if n.endswith('/') else len(parts) - 1
        for i in range(1, rng + 1):
            folders.add('/'.join(parts[:i]))
    scripts = [n for n in files if _script_ending(n)]
    return files, folders, scripts, names


def device_files() -> List[Dict]:
    """Every network device settings file kept, newest first, with the old UniFi ones."""
    out = []
    root = os.path.join(folder(), 'devices')
    _aredn_out_of_other(root)
    _winlink_out_of_other(root)
    for kind in DEVICES:
        d = os.path.join(root, kind)
        if not os.path.isdir(d):
            continue
        for n in os.listdir(d):
            m = DEVICE_FILE.match(n)
            if not m:
                continue
            p = os.path.join(d, n)
            when = datetime.strptime(m.group(1), '%Y%m%d-%H%M%S')
            out.append({'kind': kind, 'label': DEVICES[kind][0], 'name': m.group(2).replace('-', ' '),
                        'file': n, 'ending': m.group(3), 'size': human(os.path.getsize(p)),
                        'added': when.strftime('%Y-%m-%d %H:%M'), 'sort': m.group(1)})
    for u in unifi_files():
        stamp_ = u['name'][6:21]
        out.append({'kind': 'unifi', 'label': DEVICES['unifi'][0], 'name': 'gateway', 'file': u['name'],
                    'ending': '.unf', 'size': u['size'], 'added': u['added'], 'sort': stamp_, 'old': True})
    out.sort(key=lambda r: r['sort'], reverse=True)
    return out


def device_groups(files: Optional[List[Dict]] = None) -> Dict:
    """One line per box (2026-10-18): the device files grouped by kind and name, newest first in each."""
    files = device_files() if files is None else files
    groups: Dict[Tuple[str, str], Dict] = {}
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for f in files:                                  # files come newest first
        g = groups.get((f['kind'], f['name']))
        if g is None:
            when = datetime.strptime(f['added'], '%Y-%m-%d %H:%M')
            age = max(0, (now - when).days)
            g = groups[(f['kind'], f['name'])] = {
                'kind': f['kind'], 'label': f['label'], 'name': f['name'], 'slug': slug(f['name']),
                'newest': f, 'older': [], 'age_days': age, 'stale': age > DEVICE_STALE_DAYS,
                'renamable': not f.get('old')}
        else:
            g['older'].append(f)
    rows = sorted(groups.values(), key=lambda g: (g['label'].lower(), g['name']))
    newest = max((g['newest']['sort'] for g in rows), default='')
    oldest = min((g['newest']['sort'] for g in rows), default='')
    fmt = lambda st: ('%s-%s-%s' % (st[0:4], st[4:6], st[6:8])) if len(st) >= 8 else ''
    return {'rows': rows, 'count': len(rows), 'files': len(files), 'newest': fmt(newest), 'oldest': fmt(oldest),
            'stale': sum(1 for g in rows if g['stale']), 'stale_days': DEVICE_STALE_DAYS,
            'names': sorted({g['name'] for g in rows if g['renamable']})}


def _prune_device(d: str, name: str) -> None:
    """Keep the newest DEVICE_KEEP files of one box."""
    same = sorted((n for n in os.listdir(d) if (DEVICE_FILE.match(n) or [None, None, None])[2] == name), reverse=True)
    for old in same[DEVICE_KEEP:]:
        try:
            os.remove(os.path.join(d, old))
        except OSError:
            pass


def human(n) -> str:
    if n is None:
        return '?'
    n = float(n)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1000 or unit == 'TB':
            return ('%d %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1000.0
    return '?'


def _status() -> Dict:
    try:
        with open(os.path.join(folder(), 'status.json'), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def unifi_files() -> List[Dict]:
    out = []
    d = os.path.join(folder(), 'unifi')
    for n in sorted(os.listdir(d), reverse=True):
        if UNIFI_NAME.match(n):
            p = os.path.join(d, n)
            out.append({'name': n, 'size': human(os.path.getsize(p)),
                        'added': datetime.fromtimestamp(os.path.getmtime(p), timezone.utc).strftime('%Y-%m-%d %H:%M')})
    return out


def summary() -> Dict:
    st = _status()
    updated = st.get('updated') or ''
    alive = False
    if updated:
        try:
            when = datetime.strptime(updated, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
            alive = (datetime.now(timezone.utc) - when).total_seconds() < STALE_MINUTES * 60
        except ValueError:
            pass
    backups = []
    for b in st.get('backups') or []:
        if not BACKUP_NAME.match(b.get('name', '')):
            continue
        backups.append({'name': b['name'], 'size': human(b.get('bytes')),
                        'made': (b.get('made') or '')[:16].replace('T', ' '), 'by': b.get('by', ''),
                        'sha256': b.get('sha256', ''), 'warnings': b.get('warnings') or [],
                        'missing': b.get('missing') or []})
    return {
        'available': bool(st), 'alive': alive, 'updated': updated[:16].replace('T', ' '),
        'working': st.get('state') == 'working', 'step': st.get('step', ''),
        'error': st.get('error', ''), 'backups': backups,
        'pending': os.path.exists(os.path.join(folder(), 'request.json')),
        # Full backup (2026-10-19): system backup into SYSTEM/ on the drive(s), then the data backup.
        'full': st.get('full') or {},
        'full_last': dict(st.get('full_last') or {}, when=((st.get('full_last') or {}).get('at') or '')[:16].replace('T', ' ')),
        'free': human(st.get('free')) if st.get('free') is not None else '',
        'log': (st.get('log') or [])[-6:], 'unifi': unifi_files(),
        'devices': device_files(),
        'boxes': device_groups(),
        'device_keep': DEVICE_KEEP,
        'named_kinds': list(NAMED_KINDS),
        'device_last': _device_last(),
        'device_kinds': [(k, v[0], ', '.join(v[1]), v[2], v[3]) for k, v in DEVICES.items()],
    }


def data_summary() -> Dict:
    """The Data backup box (2026-10-16): the drive and the copy, from the helper's data_status.json."""
    try:
        with open(os.path.join(folder(), 'data_status.json'), encoding='utf-8') as f:
            st = json.load(f)
        if not isinstance(st, dict):
            st = {}
    except (OSError, ValueError):
        st = {}
    drive = st.get('drive') or {}
    total, done = st.get('total_bytes') or 0, st.get('done_bytes') or 0
    eta = st.get('eta_seconds')
    last = st.get('last_ok') or {}
    if last:
        last = dict(last)
        last['when'] = (last.get('at') or '')[:16].replace('T', ' ')
        last['size'] = human(last.get('copied_bytes'))
        secs = int(last.get('seconds') or 0)
        last['took'] = ('%d h %d min' % (secs // 3600, secs % 3600 // 60)) if secs >= 3600 else ('%d min' % max(1, secs // 60))
    return {
        'known': bool(st),
        'connected': bool(drive.get('connected')),
        'why': drive.get('why', 'not connected'),
        'size': human(drive.get('size')) if drive.get('size') else '',
        'free': human(drive.get('free')) if drive.get('free') is not None else '',
        'working': st.get('state') == 'working',
        'pending': os.path.exists(os.path.join(folder(), 'data_request.json')),
        'stopping': os.path.exists(os.path.join(folder(), 'data_stop.json')),
        'phase': st.get('phase', ''), 'current': st.get('current', ''),
        'pct': int(done * 100 / total) if total else 0,
        'done': human(done), 'total': human(total),
        'files': '%s of %s' % (st.get('done_files') or 0, st.get('total_files') or 0),
        'speed': (human(st.get('speed')) + '/s') if st.get('speed') else '',
        'eta': ('%d h %d min' % (eta // 3600, eta % 3600 // 60)) if isinstance(eta, int) and eta >= 3600
               else (('%d min' % max(1, eta // 60)) if isinstance(eta, int) else ''),
        'error': st.get('error', ''), 'stopped': (st.get('stopped') or '')[:16].replace('T', ' ')
                                                  if not st.get('last_ok') or (st.get('stopped') or '') > (last.get('at') or '') else '',
        'last': last, 'skipped': (st.get('skipped') or [])[:50], 'failed': (st.get('failed') or [])[:50],
        'guarded': st.get('guarded') or [],
        # 24 Nov 2026: the shared progress line (bar, numbers, speed, time left, last activity).
        'progress': _data_progress(st) if st.get('state') == 'working' and total else None,
    }


def _data_progress(st: Dict) -> Dict:
    import progress_line
    p = progress_line.measure('backup:data', st.get('done_bytes') or 0, st.get('total_bytes') or 0,
                              speed=st.get('speed') or None,
                              eta_seconds=st.get('eta_seconds') if isinstance(st.get('eta_seconds'), int) else None,
                              started_at=st.get('started_at'), step=st.get('phase', ''))
    return p


def _with_drives(d: Dict) -> Dict:
    """The data backup's numbered drives (2026-10-17, backup_drives.py)."""
    import backup_drives
    return backup_drives.with_drives(d)


def render_card() -> Markup:
    return Markup(render_template('backup/_card.html', bk=summary(), data=_with_drives(data_summary()),
                                  is_admin=session.get('role') == 'admin',
                                  device_max=DEVICE_MAX, winlink_min=WINLINK_MIN))


def _back():
    return redirect(url_for('manager', tab='system') + '#backupCard')


@backup_bp.route('/manager/backup/live')
@admin_required
def live():
    """The parts of the Backups card that change, for the card's live refresh (2026-10-20)."""
    data = _with_drives(data_summary())
    return jsonify({'working': bool(data.get('working') or data.get('pending')),
                    'data_box': render_template('backup/_data_box.html', data=data, bk=summary(), is_admin=True),
                    'drives': render_template('backup/_drives.html', data=data, bk=summary(), is_admin=True)})


@backup_bp.route('/manager/backup/system', methods=['POST'])
@admin_required
def make_system():
    path = os.path.join(folder(), 'request.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'action': 'system', 'by': session.get('username', ''),
                   'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, f)
    os.replace(path + '.tmp', path)
    flash('Making a system backup. It takes a minute or two: reload the page, then download it from the Backups card.', 'success')
    return _back()


def _drop(name: str, payload: Dict) -> None:
    path = os.path.join(folder(), name)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(payload, f)
    os.replace(path + '.tmp', path)


@backup_bp.route('/manager/backup/data', methods=['POST'])
@admin_required
def make_data():
    d = _with_drives(data_summary())
    if not d['any_connected']:
        flash('Data backup: none of the backup drives is plugged in. Plug one in, or add a new drive on this card.',
              'warning')
        return _back()
    if d['working'] or d['pending']:
        flash('A data backup is already running.', 'info')
        return _back()
    _drop('data_request.json', {'action': 'data', 'by': session.get('username', ''),
                                'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    flash('Data backup started. The first one takes hours; later ones only copy what is new. '
          'Progress shows on this card.', 'success')
    return _back()


@backup_bp.route('/manager/backup/full', methods=['POST'])
@admin_required
def make_full():
    """Full backup to one big drive (2026-10-19): a new system backup copied into SYSTEM/ on every backup
    drive plugged in, then the data backup (library, File Browser, Recovery Kit; only what changed)."""
    d = _with_drives(data_summary())
    bk = summary()
    if not d['any_connected']:
        flash('Full backup: none of the backup drives is plugged in. Plug one in, or add a new drive on this card.',
              'warning')
        return _back()
    if d['working'] or d['pending'] or bk['working'] or bk['pending'] or (bk['full'] or {}).get('state') in ('working', 'data'):
        flash('A backup is already running; wait for it to finish.', 'info')
        return _back()
    _drop('request.json', {'action': 'full', 'by': session.get('username', ''),
                           'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    flash('Full backup started: first a new system backup (a minute or two) goes into SYSTEM/ on the drive, then the '
          'data backup copies what is new. Progress shows on this card.', 'success')
    return _back()


@backup_bp.route('/manager/backup/data/stop', methods=['POST'])
@admin_required
def stop_data():
    _drop('data_stop.json', {'by': session.get('username', ''),
                             'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    flash('Stopping the data backup after the current piece. Press Data backup later to carry on where it stopped.', 'info')
    return _back()


@backup_bp.route('/manager/backup/files/<name>')
@admin_required
def download(name):
    if not BACKUP_NAME.match(name):
        abort(404)
    return send_from_directory(os.path.abspath(os.path.join(folder(), 'files')), name,
                               mimetype='application/gzip', as_attachment=True)


@backup_bp.route('/manager/backup/download')
@admin_required
def download_pick():
    """The "Older" drop-down under the newest system backup (2026-10-18)."""
    name = request.args.get('name', '')
    if not BACKUP_NAME.match(name):
        abort(404)
    return redirect(url_for('backup.download', name=name))


def _any_ending(filename: str) -> str:
    """The ending a file of any type is kept under ('.bin' if it has none worth keeping)."""
    low = os.path.basename(filename or '').lower()
    if low.endswith('.tar.gz'):
        return '.tar.gz'
    ext = os.path.splitext(low)[1]
    return ext if re.match(r'^\.[a-z0-9]{1,10}$', ext) else '.bin'


def _device_result(ok: bool, text: str, filename: str = ''):
    """Say what happened in the card itself, where it stays (2026-10-17: a refused .uf file
    was only said at the top of the page, so it looked as if nothing happened), and log it."""
    d = os.path.join(folder(), 'devices')
    os.makedirs(d, exist_ok=True)
    row = {'ok': ok, 'text': text, 'file': os.path.basename(filename or '')[:120],
           'by': session.get('username', ''), 'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
    with open(os.path.join(d, 'last.json.tmp'), 'w', encoding='utf-8') as fh:
        json.dump(row, fh)
    os.replace(os.path.join(d, 'last.json.tmp'), os.path.join(d, 'last.json'))
    with open(os.path.join(d, 'log.jsonl'), 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(row) + '\n')
    flash(text, 'success' if ok else 'error')
    if _wants_json():
        return jsonify({'ok': ok, 'text': text, 'file': row['file']})
    return _back()


def _wants_json() -> bool:
    """The card's own upload (2026-10-18) sends with a progress bar and reads the answer itself."""
    return request.headers.get('X-Requested-With') == 'kj6ttn-upload'


def _device_last() -> Dict:
    try:
        with open(os.path.join(folder(), 'devices', 'last.json'), encoding='utf-8') as fh:
            row = json.load(fh)
        when = datetime.strptime(row.get('at', ''), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - when).total_seconds() < DEVICE_RESULT_MINUTES * 60:
            return row
    except (OSError, ValueError, TypeError):
        pass
    return {}


@backup_bp.route('/manager/backup/device/<kind>/<name>')
@admin_required
def device_download(kind, name):
    """Fetch a kept settings file back, to load it into a replacement device."""
    if kind not in DEVICES or not DEVICE_FILE.match(name or ''):
        abort(404)
    return send_from_directory(os.path.abspath(os.path.join(folder(), 'devices', kind)), name, as_attachment=True)


@backup_bp.route('/manager/backup/device', methods=['POST'])
@admin_required
def add_device():
    kind = request.form.get('kind', '')
    f = request.files.get('file')
    if kind not in DEVICES:
        flash('Choose which network device the file is from.', 'warning')
        return _back()
    label, allowed = DEVICES[kind][0], DEVICES[kind][1]
    if not f or not f.filename:
        return _device_result(False, 'Not added: choose the %s settings file first.' % label)
    bad = _script_ending(f.filename)
    if bad:
        return _device_result(False, SCRIPT_TEXT % bad, f.filename)
    end = _any_ending(f.filename) if kind == 'other' else ending(f.filename, allowed)
    if not end:
        return _device_result(False, 'Not added: wrong file type for %s. It takes %s (%s). "Other device" takes any file.'
                              % (label, ', '.join(allowed), DEVICES[kind][2]), f.filename)
    name = slug(request.form.get('name', ''))
    if kind in NAMED_KINDS and not name:
        return _device_result(False, 'Not added: give the device a name (for example "Trailer PoE switch") '
                                     'so the file can be found later.', f.filename)
    name = name or DEFAULT_NAMES.get(kind) or slug(label.split()[-1])
    d = os.path.join(folder(), 'devices', kind)
    os.makedirs(d, exist_ok=True)
    stored = '%s__%s%s' % (datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S'), name, end)
    tmp = os.path.join(d, stored + '.part')
    f.save(tmp)
    size = os.path.getsize(tmp)
    if size == 0 or size > DEVICE_MAX:
        os.remove(tmp)
        return _device_result(False, 'Not added: the file is empty or too big (over %s).' % human(DEVICE_MAX), f.filename)
    inside = ''
    if end == '.zip':
        look = _zip_look(tmp)
        refuse = ''
        if look is None:
            refuse = ('Not added: the file ends in .zip but is not a readable zip (damaged, or only partly '
                      'copied). Make the zip again and add the new one.')
        else:
            files, folders, scripts, names = look
            if not files:
                refuse = 'Not added: the zip is empty (no files inside).'
            elif len(scripts) == len(files):
                refuse = SCRIPT_TEXT % ('the zip only holds ' + ', '.join(os.path.basename(n) for n in scripts[:3]))
            elif kind == 'winlink' and size < WINLINK_MIN:
                refuse = ('Not added: only %s, far too small for a Winlink gateway backup (it is normally many MB). '
                          'On the gateway, double-click C:\\RMS\\Backup Gateway.bat and add the zip it puts on the '
                          'Desktop.' % human(size))
            elif kind == 'winlink' and not any(p.split('/')[-1].lower() == 'rms' for p in folders):
                refuse = ('Not added: this zip has no RMS folder in it, so it is not a Winlink gateway backup. '
                          'Add the "Winlink Gateway Backup ....zip" that Backup Gateway.bat puts on the Desktop.')
            else:
                inside = ' Inside: %d file%s in %d folder%s.' % (len(files), '' if len(files) == 1 else 's',
                                                                 len(folders), '' if len(folders) == 1 else 's')
        if refuse:
            os.remove(tmp)
            return _device_result(False, refuse, f.filename)
    os.chmod(tmp, 0o600)
    os.replace(tmp, os.path.join(d, stored))
    _prune_device(d, name)
    return _device_result(True, 'Added: %s, "%s" (%s). It goes into the next system backup.%s'
                          % (label, name.replace('-', ' '), human(size), inside), f.filename)


@backup_bp.route('/manager/backup/device/rename', methods=['POST'])
@admin_required
def rename_device():
    """Rename a box (2026-10-18), e.g. to merge "south moutain" into "south mountain": every kept file of it
    gets the new name, then only the newest DEVICE_KEEP of the merged box are kept."""
    kind = request.form.get('kind', '')
    old, new = slug(request.form.get('old', '')), slug(request.form.get('new', ''))
    back = redirect(url_for('manager', tab='system') + '#deviceList')
    if kind not in DEVICES or not old or not new:
        flash('Not renamed: give the new name (letters and numbers).', 'error')
        return back
    if old == new:
        return back
    d = os.path.join(folder(), 'devices', kind)
    moved = 0
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        m = DEVICE_FILE.match(n)
        if not m or m.group(2) != old:
            continue
        target = '%s__%s%s' % (m.group(1), new, m.group(3))
        if os.path.exists(os.path.join(d, target)):
            continue
        os.replace(os.path.join(d, n), os.path.join(d, target))
        moved += 1
    if not moved:
        flash('Nothing renamed: no %s called "%s" was found.' % (DEVICES[kind][0], old.replace('-', ' ')), 'warning')
        return back
    _prune_device(d, new)
    flash('Renamed %s "%s" to "%s" (%d file%s). The newest %d of "%s" are kept.' % (
        DEVICES[kind][0], old.replace('-', ' '), new.replace('-', ' '), moved, '' if moved == 1 else 's',
        DEVICE_KEEP, new.replace('-', ' ')), 'success')
    return back


@backup_bp.route('/manager/backup/unifi', methods=['POST'])
@admin_required
def add_unifi():
    f = request.files.get('unifi')
    if not f or not f.filename:
        flash('Choose the UniFi backup file (.unf) first.', 'warning')
        return _back()
    if not f.filename.lower().endswith('.unf'):
        flash('That is not a UniFi backup file: it should end in .unf (UniFi: Settings, Control Plane, Backups, Download).', 'error')
        return _back()
    d = os.path.join(folder(), 'unifi')
    name = 'unifi-%s.unf' % datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    tmp = os.path.join(d, name + '.part')
    f.save(tmp)
    size = os.path.getsize(tmp)
    if size == 0 or size > UNIFI_MAX:
        os.remove(tmp)
        flash('That file is empty or too big (over %s) for a UniFi backup.' % human(UNIFI_MAX), 'error')
        return _back()
    os.replace(tmp, os.path.join(d, name))
    for old in [u['name'] for u in unifi_files()][UNIFI_KEEP:]:
        try:
            os.remove(os.path.join(d, old))
        except OSError:
            pass
    flash('UniFi settings file added (%s). It goes into the next system backup.' % human(size), 'success')
    return _back()
