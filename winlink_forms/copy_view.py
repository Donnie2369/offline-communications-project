"""Copy from another station: the Manager card (24 Nov 2026).  Offline Resources tab, admins only.

The admin types the other station's address and a code from its Manager (System, Share with a new server), presses
Look, and gets everything that station offers: library books by shelf, File Browser folders, the Recovery Kit, the
programs and the translator's voices, each with its size and whether it is here already.  A tick at the top of a
section ticks the whole section; each item can be ticked on its own.  "Show" groups them by section or lists them
largest first.  The chosen total is held against the room on this drive (keeping the space set aside for messages)
and Copy stays off until it fits.  copy_helper.py does the work; station_copy.py says what each file is.
"""

import os
from typing import Dict

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

import library_shared as shared
import manager_settings
import station_copy as sc

copy_bp = Blueprint('copy_from', __name__)

def temp_label(c) -> str:
    """A temperature in the units the Manager uses."""
    import netwatch_view
    try:
        return netwatch_view.temp_text('%.0f C' % float(c), netwatch_view.units())
    except (TypeError, ValueError):
        return '?'


HELPER_QUIET = 90       # no word from the helper for this long: say it isn't running


def paths() -> sc.Paths:
    return sc.Paths(os.path.join(manager_settings.data_folder(), 'copy-from'))


def _back():
    return redirect(url_for('manager', tab='wiki') + '#copyFromCard')


def _admin():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can copy from another station.', 'error')
        return _back()
    return None


def _state() -> Dict:
    p = paths()
    status = shared.read_json(p.status, {}) or {}
    cat = shared.read_json(p.catalog, {}) or {}
    import time
    online = bool(status.get('beat')) and time.time() - float(status.get('beat') or 0) < HELPER_QUIET
    # 23 Dec 2026: a Look or Copy just pressed waits for the helper; count it so the card refreshes by itself.
    try:
        waiting = any(n.endswith('.json') and time.time() - os.path.getmtime(os.path.join(p.requests, n)) < 120
                      for n in os.listdir(p.requests))
    except OSError:
        waiting = False
    return {'status': status, 'cat': cat, 'online': online, 'has_secret': bool(sc.read_secret(p).get('code')),
            'waiting': waiting}


def render_card() -> Markup:
    if session.get('role') != 'admin':
        return Markup('')
    try:
        import kit_kind
        if kit_kind.boot_stick():
            return Markup('')
    except Exception:
        pass
    try:
        s = _state()
        st, cat = s['status'], s['cat']
        items = [dict({k: v for k, v in i.items() if k != 'files'}, count=len(i.get('files') or []))
                 for i in cat.get('items') or []]
        sections = []
        for i in items:
            if not sections or sections[-1]['id'] != i['section']:
                sections.append({'id': i['section'], 'label': i['section_label'], 'items': [], 'auto': 0})
            if i['auto']:
                sections[-1]['auto'] += i['to_copy']
            else:
                sections[-1]['items'].append(i)
        picks = set(st.get('ids') or []) if st.get('state') in ('copying', 'stopped', 'partly', 'error') \
            and st.get('ids') else set(cat.get('picks') or [])
        progress = None
        if st.get('state') == 'copying':
            import progress_line
            progress = progress_line.measure('copyfrom', st.get('done', 0), st.get('total', 0),
                                             started_at=st.get('started_at'), changed_at=st.get('changed_at'),
                                             step='file %d of %d' % (st.get('files_done', 0) + 1,
                                                                     st.get('files_total', 0)))
        return Markup(render_template(
            'copy_from/_card.html', st=st, cat=cat, sections=sections, picks=picks, online=s['online'],
            has_secret=s['has_secret'], log=sc.read_log(paths()), progress=progress, human=shared.human_size,
            temp_label=temp_label, offered=sum(i['to_copy'] for i in items), has_items=bool(items), waiting=s['waiting'],
            busy=s['waiting'] or st.get('state') in ('looking', 'copying', 'update')))
    except Exception:
        current_app.logger.exception('copy from another station card')
        return Markup('')


@copy_bp.route('/manager/copy-from/look', methods=['POST'])
def look():
    stop = _admin()
    if stop:
        return stop
    p = paths()
    try:
        address = sc.check_address(request.form.get('address', ''))
    except sc.Problem as e:
        flash('Copy from another station: %s' % e, 'error')
        return _back()
    import share_view
    code = share_view.normal(request.form.get('code', ''))
    old = sc.read_secret(p)
    if not code and old.get('address') == address:
        code = old.get('code', '')
    if len(code) != 12:
        flash('Copy from another station: type the 12-letter code from the other station (System, Share with a new '
              'server, Make a code).', 'error')
        return _back()
    if _state()['status'].get('state') in ('looking', 'copying', 'update'):
        flash('Copy from another station: wait for the current look or copy to finish, or press Stop.', 'error')
        return _back()
    sc.write_secret(p, address, code)
    sc.write_request(p, 'look', by=session.get('username', ''))
    current_app.logger.warning('copy from another station: look at %s by %s', address, session.get('username', ''))
    flash('Asking %s for its list. This takes from a few seconds to a few minutes.' % address, 'success')
    return _back()


@copy_bp.route('/manager/copy-from/copy', methods=['POST'])
def copy():
    stop = _admin()
    if stop:
        return stop
    s = _state()
    items = s['cat'].get('items') or []
    known = {i['id'] for i in items if not i.get('auto')}
    ids = [i for i in request.form.getlist('pick') if i in known]
    if not ids:
        flash('Copy from another station: tick at least one thing to copy.', 'error')
        return _back()
    need = sc.selection_size(items, ids)
    room = int(s['cat'].get('room') or 0)
    try:
        import shutil
        import disk_guard
        where = os.environ.get('SHARE_LIBRARY_DIR', '/share/library')
        if not os.path.isdir(where):
            where = paths().dir
        room = max(0, shutil.disk_usage(where).free - disk_guard.reserve_for(where))
    except Exception:
        pass
    if need > room:
        flash('Copy from another station: %s chosen, but only %s fits on this drive (keeping the space for '
              'messages). Untick some and try again.' % (shared.human_size(need), shared.human_size(room)), 'error')
        return _back()
    if not s['has_secret']:
        flash('Copy from another station: type the code again and press Look; then Copy.', 'error')
        return _back()
    if s['status'].get('state') in ('looking', 'copying', 'update'):
        flash('Copy from another station: a look or copy is already running.', 'error')
        return _back()
    sc.write_request(paths(), 'copy', by=session.get('username', ''), ids=ids)
    current_app.logger.warning('copy from another station: %d item(s), %s, by %s', len(ids), shared.human_size(need),
                               session.get('username', ''))
    flash('Copying %s. The card shows how it is going; you can leave this page.' % shared.human_size(need), 'success')
    return _back()


@copy_bp.route('/manager/copy-from/stop', methods=['POST'])
def stop_copy():
    stop = _admin()
    if stop:
        return stop
    sc.write_request(paths(), 'stop', by=session.get('username', ''))
    flash('Stopping the copy. What has arrived is kept; Copy carries on from there.', 'success')
    return _back()


@copy_bp.route('/manager/copy-from/forget', methods=['POST'])
def forget():
    stop = _admin()
    if stop:
        return stop
    p = paths()
    sc.forget_secret(p)
    try:
        os.remove(p.catalog)
    except OSError:
        pass
    sc.write_request(p, 'forget', by=session.get('username', ''))
    flash('Forgotten: the other station\'s address, code and list. Nothing copied is removed.', 'success')
    return _back()
