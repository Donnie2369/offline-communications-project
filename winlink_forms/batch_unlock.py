"""Batch sending: locked unless this station has been unlocked for testing (6 Nov 2026).

Batch is for testing only.  On every station it stays locked, greyed out on the Manager, until an admin types an
unlock code made for THIS station on the project's hub.  The code is checked by the hub once (internet needed then);
after that the station remembers it and works offline.  The hub can take it back: the next check-in that says
"locked" locks it again.  A server whose settings say BATCHING_TEST=yes (the home station and the go box) is
unlocked by those settings.

This only stops Batch being used by accident: the software is open, and anyone determined can change it.

    unlocked()        is Batch unlocked here (by code, or by the server's settings)?
    by_settings()     unlocked by BATCHING_TEST=yes (no code, no "Lock again")
    status()          for the Manager card
"""

import json
import os
from datetime import datetime, timezone
from typing import Dict

from flask import Blueprint, current_app, flash, redirect, request, session, url_for

batch_unlock_bp = Blueprint('batch_unlock', __name__)

WRONG = "That code doesn't unlock Batch on this station."


def by_settings() -> bool:
    return (os.environ.get('BATCHING_TEST') or 'no').strip().lower() in ('yes', 'y', '1', 'on', 'true')


def _path() -> str:
    import manager_settings
    return os.path.join(manager_settings.data_folder(), 'batch_unlock.json')


def _read() -> Dict:
    try:
        with open(_path(), encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError, RuntimeError):
        return {}


def _write(d: Dict) -> None:
    p = _path()
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)
    os.replace(p + '.tmp', p)


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def by_code() -> bool:
    return _read().get('unlocked') is True


def unlocked() -> bool:
    try:
        return by_settings() or by_code()
    except Exception:
        return by_settings()


def status() -> Dict:
    d = _read()
    return {'unlocked': unlocked(), 'by_settings': by_settings(), 'by_code': d.get('unlocked') is True,
            'at': (d.get('at') or '')[:10], 'by': d.get('by', '')}


def lock(why: str, who: str = '') -> None:
    d = _read()
    if d.get('unlocked'):
        d.update(unlocked=False, locked_at=_now(), locked_by=who, locked_why=why)
        _write(d)


def from_checkin(answer: Dict) -> None:
    """The hub's check-in answer says whether this station's unlock still stands; "locked" locks it again."""
    if isinstance(answer, dict) and answer.get('batch') == 'locked' and by_code():
        lock('the project team locked Batch on the hub')


# --- the Manager's buttons ---------------------------------------------------------------------------

def _back():
    return redirect(url_for('manager', tab='public') + '#batchChoice')


@batch_unlock_bp.route('/manager/batch/unlock', methods=['POST'])
def unlock_view():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can unlock Batch.', 'error')
        return _back()
    code = (request.form.get('code') or '').strip().upper()
    if not code:
        flash('Type the unlock code first.', 'error')
        return _back()
    import hub_client
    if not hub_client.joined():
        flash("This station isn't joined to the project's hub yet (System › Hub). Join it first, then unlock.", 'error')
        return _back()
    st = hub_client.state()
    try:
        ans = hub_client._post('/api/v1/batch-unlock', {'code': code},
                               'Station %s:%s' % (st.get('station_id'), hub_client._key()))
    except RuntimeError as e:
        if '(403' in str(e) or '(404' in str(e) or 'not valid' in str(e):
            flash(WRONG, 'error')
        else:
            flash("Couldn't reach the hub to check the code (%s). Unlocking needs internet once." % e, 'error')
        return _back()
    if ans.get('ok') and ans.get('batch') == 'unlocked':
        d = _read()
        d.update(unlocked=True, at=_now(), by=session.get('username', ''))
        _write(d)
        flash('Batch unlocked for testing on this station.', 'success')
    else:
        flash(WRONG, 'error')
    return _back()


@batch_unlock_bp.route('/manager/batch/lock', methods=['POST'])
def lock_view():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can lock Batch.', 'error')
        return _back()
    import manager_settings
    if manager_settings.load().get('public_mode') == 'batch':
        flash('Batch is in use right now: choose Single or Off first, then lock it.', 'error')
        return _back()
    lock('locked on the Manager', session.get('username', ''))
    flash('Batch locked again on this station.', 'success')
    return _back()
