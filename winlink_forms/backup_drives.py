"""Backup drives on the Manager's Backups card (2026-10-17).

The data backup can now use several numbered USB drives (see the backup
helper's drive_set.py).  This adds to the card what the helper reports about
them, and the requests an admin can make: add a plugged-in drive to the set,
take a lost drive out, check again, and safely remove a drive (the server
itself closes it: kj6ttn-usb-eject.path watches ``<manager data>/usb/``).
The routes are added to backup_view's blueprint.
"""

import json
import os
import re
from datetime import datetime, timezone
from typing import Dict

from flask import flash, render_template, request, session

import backup_view
import manager_settings

SAFE_ID = re.compile(r'^[A-Za-z0-9-]{1,64}$')
MESSAGE_MINUTES = 15


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _age_minutes(stamp: str) -> float:
    try:
        when = datetime.strptime(stamp, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - when).total_seconds() / 60
    except (TypeError, ValueError):
        return 1e9


def usb_folder() -> str:
    path = os.path.join(manager_settings.data_folder(), 'usb')
    os.makedirs(path, exist_ok=True)
    return path


def _read(path: str) -> Dict:
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def with_drives(d: Dict) -> Dict:
    """data_summary() plus the drive set, for the card."""
    h = backup_view.human
    st = _read(os.path.join(backup_view.folder(), 'data_status.json'))
    s = st.get('set') or {}
    drives = []
    for x in s.get('drives') or []:
        drives.append({'number': str(x.get('number', '')), 'label': x.get('label', ''),
                       'size': h(x.get('size')), 'planned': h(x.get('planned')), 'units': x.get('units', 0),
                       'waiting': x.get('waiting', 0), 'waiting_bytes': h(x.get('waiting_bytes')),
                       'connected': bool(x.get('connected')),
                       'free': h(x.get('free')) if x.get('free') is not None else '',
                       'seen': (x.get('seen') or '')[:16].replace('T', ' '), 'where': x.get('where', '')})
    names = {x['where']: 'Drive %s' % x['number'] for x in drives}
    eject = _read(os.path.join(usb_folder(), 'eject-result.json'))
    if eject and _age_minutes(eject.get('at', '')) < MESSAGE_MINUTES:
        eject['name'] = names.get(eject.get('target'), 'The drive')
    else:
        eject = {}
    message = st.get('message', '') if _age_minutes(st.get('message_at', '')) < MESSAGE_MINUTES else ''
    d.update({
        'set': s, 'drives': drives,
        'any_connected': any(x['connected'] for x in drives) or (not drives and d.get('connected')),
        'need': h(s.get('need')) if s.get('need') else '', 'capacity': h(s.get('capacity')),
        'short_by': h(s.get('short_by')), 'unplaced': s.get('unplaced') or [], 'too_big': s.get('too_big') or [],
        'found': [{'id': f.get('id', ''), 'size': h(f.get('size')), 'free': h(f.get('free')),
                   'other_set': bool(f.get('other_set'))} for f in st.get('found') or []],
        'next_number': str(max([int(x['number']) for x in drives if x['number'].isdigit()] or [0]) + 1),
        'message': message, 'eject': eject,
        'eject_pending': os.path.exists(os.path.join(usb_folder(), 'eject.json')),
        'notes': st.get('drive_notes') or [],
    })
    return d


def _busy(d: Dict) -> bool:
    return d['working'] or d['pending']


@backup_view.backup_bp.route('/manager/backup/drive/add', methods=['POST'])
@backup_view.admin_required
def add_drive():
    drive, label = request.form.get('drive', ''), (request.form.get('label') or '').strip()[:40]
    if not SAFE_ID.match(drive):
        flash('No such drive.', 'error')
        return backup_view._back()
    if _busy(backup_view.data_summary()):
        flash('Not now: a data backup is running. Add the drive when it has finished.', 'warning')
        return backup_view._back()
    backup_view._drop('data_request.json', {'action': 'prepare', 'drive': drive, 'label': label,
                                            'by': session.get('username', ''), 'at': _now()})
    flash('Adding the drive to the backup. Reload in a few seconds.', 'success')
    return backup_view._back()


@backup_view.backup_bp.route('/manager/backup/drive/forget', methods=['POST'])
@backup_view.admin_required
def forget_drive():
    number = request.form.get('number', '')
    if not number.isdigit():
        flash('No such drive.', 'error')
        return backup_view._back()
    if _busy(backup_view.data_summary()):
        flash('Not now: a data backup is running.', 'warning')
        return backup_view._back()
    backup_view._drop('data_request.json', {'action': 'forget', 'number': number,
                                            'by': session.get('username', ''), 'at': _now()})
    flash('Taking drive %s out of the backup. Reload in a few seconds.' % number, 'success')
    return backup_view._back()


@backup_view.backup_bp.route('/manager/backup/drive/check', methods=['POST'])
@backup_view.admin_required
def check_drives():
    if not _busy(backup_view.data_summary()):
        backup_view._drop('data_request.json', {'action': 'plan', 'by': session.get('username', ''), 'at': _now()})
    flash('Looking at the drives again. Reload in half a minute.', 'info')
    return backup_view._back()


@backup_view.backup_bp.route('/manager/backup/drive/eject', methods=['POST'])
@backup_view.admin_required
def eject_drive():
    target = request.form.get('target', '')
    if not SAFE_ID.match(target):
        flash('No such drive.', 'error')
        return backup_view._back()
    if backup_view.data_summary()['working']:
        flash('Stop the data backup first, then remove the drive.', 'warning')
        return backup_view._back()
    path = os.path.join(usb_folder(), 'eject.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'target': target, 'by': session.get('username', ''), 'at': _now()}, f)
    os.replace(path + '.tmp', path)
    flash('Closing the drive. When this card says it is safe, unplug it.', 'info')
    return backup_view._back()


@backup_view.backup_bp.route('/manager/backup/drive/labels')
@backup_view.admin_required
def drive_labels():
    d = with_drives(backup_view.data_summary())
    return render_template('backup/labels.html', data=d)
