"""One switch for every download on the server (2026-10-16).

"Pause all downloads" on the Offline Resources tab holds, in one go:

  * the library helper (Kiwix books): a ``hold`` instruction, which also
    keeps anything asked for later from starting;
  * the ZIM copier (websites and YouTube): ``control/_all`` = ``hold``;
  * the Recovery Kit helper: ``control.json`` paused.

"Resume all downloads" lifts all three.  Useful before switching to a
metered connection, or when a shelter opens and the internet line is
wanted for messages.  Admins and operators may use it.

The switch itself is kept in ``<manager data>/downloads.json`` so the
Manager can show it; each helper keeps its own state as well, so a helper
that restarts while held stays held.
"""

import json
import os
from datetime import datetime, timezone
from functools import wraps
from typing import Dict

from markupsafe import Markup
from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

import library_manager
import library_shared as shared
import manager_settings
import recovery_view

downloads_bp = Blueprint('downloads', __name__)


def staff_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') not in ('admin', 'operator'):
            flash('Only an admin or operator can do that.', 'error')
            return redirect(url_for('manager', tab='wiki'))
        return f(*args, **kwargs)
    return wrapper


def _path() -> str:
    return os.path.join(manager_settings.data_folder(), 'downloads.json')


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def state() -> Dict:
    data = shared.read_json(_path(), {}) or {}
    return {'paused': bool(data.get('paused')), 'by': data.get('by', ''),
            'at': (data.get('at') or '')[:16].replace('T', ' ')}


def _save(paused: bool, by: str) -> None:
    shared.write_json(_path(), {'paused': paused, 'by': by, 'at': _now()})


def activity() -> Dict:
    """What is downloading now, in a few words for each, for the bar."""
    lib = library_manager.summary()
    zim = library_manager._zim_view(library_manager._shelves())
    kit = recovery_view.summary()
    running = [j for j in zim['active'] if j.get('state') == 'running']
    if lib.get('current'):
        lib_text = 'downloading %s' % ((lib['current'] or {}).get('title') or (lib['current'] or {}).get('filename') or 'a book')
    elif lib.get('paused') and lib.get('queued'):
        lib_text = 'paused, %d waiting' % lib['queued']
    elif lib.get('queued'):
        lib_text = '%d waiting' % lib['queued']
    else:
        lib_text = 'nothing to download'
    if running:
        zim_text = ('paused: ' if running[0].get('paused') else 'copying ') + running[0].get('title', '')
        if zim.get('waiting_count'):
            zim_text += ', %d waiting' % zim['waiting_count']
    elif zim.get('waiting_count'):
        zim_text = '%d waiting' % zim['waiting_count']
    else:
        zim_text = 'nothing to copy'
    if kit.get('paused'):
        kit_text = 'paused'
    elif kit.get('running'):
        kit_text = 'downloading %s' % kit['running']
    elif kit.get('available'):
        kit_text = 'idle'
    else:
        kit_text = 'not reporting'
    busy = bool(lib.get('current') or lib.get('queued') or running or zim.get('waiting_count') or kit.get('running'))
    return {'library': lib_text, 'zim': zim_text, 'kit': kit_text, 'busy': busy}


def pending() -> Dict:
    """Pause, Resume or Cancel asked for but not yet done by its helper (2026-10-17).

    The page shows "Pausing…" and checks this every second or two, then
    redraws by itself once the helper has done it: no reload by hand.
    """
    def busy(path: str) -> bool:
        try:
            return any(not n.endswith('.tmp') for n in os.listdir(path))
        except OSError:
            return False
    zim = busy(os.path.join(library_manager.zim_dir(), 'control')) or busy(os.path.join(library_manager.zim_dir(), 'cancel'))
    lib = busy(library_manager.files().requests)
    ctl = recovery_view.control()
    st = recovery_view._read_status()
    kit_alive = recovery_view.summary().get('alive')
    kit = bool(kit_alive and ctl and bool(ctl.get('paused')) != bool(st.get('paused')))
    kit = kit or os.path.exists(os.path.join(recovery_view.folder(), 'cancel.json'))
    return {'zim': zim, 'library': lib, 'kit': kit, 'any': zim or lib or kit}


@downloads_bp.route('/manager/downloads/pending.json')
@staff_required
def pending_json():
    return jsonify(pending())


def render_bar() -> Markup:
    return Markup(render_template('downloads/_bar.html', dl=state(), act=activity(),
                                  can_control=session.get('role') in ('admin', 'operator')))


def _back():
    return redirect(url_for('manager', tab='wiki'))


@downloads_bp.route('/manager/downloads/pause-all', methods=['POST'])
@staff_required
def pause_all():
    by = session.get('username', '')
    _save(True, by)
    shared.write_request(library_manager.files(), 'hold', by=by)
    library_manager.zim_control_write('_all', 'hold', by)
    recovery_view.set_paused(True, by, everything=True)
    flash('All downloads are pausing: library books, ZIM copies and the Recovery Kit. '
          'Nothing new starts until "Resume all downloads".', 'success')
    return _back()


@downloads_bp.route('/manager/downloads/resume-all', methods=['POST'])
@staff_required
def resume_all():
    by = session.get('username', '')
    _save(False, by)
    shared.write_request(library_manager.files(), 'release', by=by)
    library_manager.zim_control_write('_all', 'release', by)
    recovery_view.set_paused(False, by)
    flash('Resuming all downloads.', 'success')
    return _back()
