"""The manager's pages for the offline library.

These pages show what the download helper has found and take the operator's
choices.  They do no downloading and touch no ZIM file: every action here ends
in a small instruction file for the helper (``library_helper.py``), which does
the work in its own time and reports back through ``status.json``.

Starting a download is deliberately two steps.  The first page is for
choosing; the second states the size, the time it is likely to take and the
room it needs, and will not go further without a tick against "I am not on a
metered connection".
"""

import calendar
import os
import time
from functools import wraps
from typing import Dict, List, Optional, Tuple

from markupsafe import Markup, escape as html_escape
from flask import (Blueprint, flash, jsonify, redirect, render_template, request,
                   session, url_for)

import library_shared as shared
import manager_settings


library_bp = Blueprint('library', __name__)

# Shown on the confirmation page so the time is concrete whatever the link.
REFERENCE_SPEEDS = (
    (5, 'a slow or shared link'),
    (25, 'ordinary home broadband'),
    (100, 'a fast link'),
)
NEW_TITLES_SHOWN = 150


def login_required(f):
    """Same rule as the main app; defined here to avoid a circular import."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            flash('Only an admin can change the offline library.', 'error')
            return redirect(url_for('manager', tab='wiki'))
        return f(*args, **kwargs)
    return wrapper


def staff_required(f):
    """Admins and operators (2026-10-16: both may pause, carry on and cancel downloads)."""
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


def _can_control() -> bool:
    return session.get('role') in ('admin', 'operator')


# --- reading what the helper wrote ------------------------------------------

def files() -> shared.Files:
    return shared.Files(os.path.join(manager_settings.data_folder(), 'library'))


def _shelves() -> Dict[str, Dict]:
    path = os.getenv('LIBRARY_SHELVES_FILE') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'library_shelves.json')
    return {s.get('folder'): s for s in (shared.read_json(path, []) or []) if isinstance(s, dict)}


def _shelf_label(folder: str, shelves: Dict[str, Dict]) -> str:
    shelf = shelves.get(folder)
    return (shelf or {}).get('label') or folder or '(library root)'


def summary() -> Dict:
    """The few facts the main manager page shows about the library."""
    f = files()
    status = shared.read_json(f.status, {}) or {}
    installed = shared.read_json(f.installed, {}) or {}
    items = installed.get('items', [])
    updates = [i for i in items if i.get('status') == 'update']
    return {
        'online': shared.helper_online(status),
        'state': status.get('state', ''),
        'paused': bool(status.get('paused')),
        'pause_reason': status.get('pause_reason', ''),
        'current': status.get('current'),
        'queued': len(status.get('queue') or []),
        'titles': len(items),
        'total': shared.human_size(installed.get('total_bytes', 0)),
        'updates': len(updates),
        'updates_size': shared.human_size(sum(i.get('latest_size', 0) for i in updates)),
        'last_check_at': (status.get('last_check_at') or '')[:16].replace('T', ' '),
        'restart_needed': len(status.get('restart_needed') or []),
    }


def _progress(status: Dict) -> Optional[Dict]:
    current = status.get('current')
    if not current:
        return None
    size, done = current.get('size') or 0, current.get('done') or 0
    speed = current.get('speed_bps') or 0
    import progress_line
    # 24 Nov 2026: the same progress line as every other download (pl); the older fields stay for old pages.
    pl = progress_line.measure('library:%s' % (current.get('id') or 'current')[:60], done, size,
                               speed=speed or None, eta_seconds=current.get('eta_seconds'),
                               started_at=current.get('started_at'), changed_at=current.get('changed_at'),
                               step='checking the download' if current.get('phase') == 'verifying' else '')
    return {
        'filename': current.get('filename', ''),
        'title': current.get('title', ''),
        'phase': current.get('phase', ''),
        'percent': int(done * 100 / size) if size else 0,
        'done': shared.human_size(done),
        'size': shared.human_size(size),
        'speed': ('%.1f Mbps' % (speed * 8 / 1000000.0)) if speed else '',
        'eta': shared.duration_text(current['eta_seconds']) if current.get('eta_seconds') else '',
        'pl': pl,
    }


def _view() -> Dict:
    f = files()
    status = shared.read_json(f.status, {}) or {}
    installed = shared.read_json(f.installed, {}) or {}
    catalog = shared.read_json(f.catalog, {}) or {}
    shelves = _shelves()

    queued_ids = {q.get('id') for q in status.get('queue') or []}
    groups: Dict[str, List[Dict]] = {}
    for item in installed.get('items', []):
        row = dict(item)
        row['size_text'] = shared.human_size(row.get('size', 0))
        row['latest_size_text'] = shared.human_size(row.get('latest_size', 0)) if row.get('latest_size') else ''
        row['bigger_size_text'] = shared.human_size((row.get('bigger') or {}).get('size', 0)) if row.get('bigger') else ''
        row['queued'] = ('%s|%s' % (row.get('folder', ''), row.get('latest_filename', ''))) in queued_ids
        row['pick'] = '|'.join([row.get('stem', ''), row.get('latest_date', ''), row.get('folder', '')])
        groups.setdefault(row.get('folder', ''), []).append(row)

    shelf_rows = []
    for folder in sorted(set(groups) | set(installed.get('folders', [])) & set(shelves)):
        rows = sorted(groups.get(folder, []), key=lambda r: (r.get('title') or r['filename']).lower())
        if not rows and folder not in shelves:
            continue
        shelf_rows.append({
            'folder': folder,
            'label': _shelf_label(folder, shelves),
            'url': (shelves.get(folder) or {}).get('url', ''),
            'container': (shelves.get(folder) or {}).get('container', ''),
            'items': rows,
            'size': shared.human_size(sum(r.get('size', 0) for r in rows)),
            'updates': len([r for r in rows if r.get('status') == 'update']),
            'pickable': len([r for r in rows if r.get('status') == 'update' and not r.get('queued')]),
        })

    all_items = installed.get('items', [])
    updates = [i for i in all_items if i.get('status') == 'update']
    # Copies a newer release of the same title has replaced (left from before
    # old copies were always removed).
    older = []
    for item in shared.older_copies(all_items):
        row = dict(item)
        row['size_text'] = shared.human_size(row.get('size', 0))
        row['shelf'] = _shelf_label(row.get('folder', ''), shelves)
        older.append(row)
    queue = []
    for q in status.get('queue') or []:
        row = dict(q)
        row['size_text'] = shared.human_size(row.get('size', 0))
        row['shelf'] = _shelf_label(row.get('folder', ''), shelves)
        queue.append(row)
    restart = []
    for need in status.get('restart_needed') or []:
        row = dict(need)
        row['shelf'] = _shelf_label(row.get('folder', ''), shelves)
        restart.append(row)

    return {
        'status': status,
        'online': shared.helper_online(status),
        'ever_seen': bool(status.get('helper_at')),
        'progress': _progress(status),
        'shelves': shelf_rows,
        'queue': queue,
        'queue_size': shared.human_size(sum(q.get('size', 0) for q in status.get('queue') or [])),
        'restart': restart,
        'titles': len(all_items),
        'total': shared.human_size(installed.get('total_bytes', 0)),
        'free': shared.human_size(status.get('free_bytes')) if status.get('free_bytes') is not None else '',
        'shelf_choices': [x.get('label') or k for k, x in shelves.items()],
        'disk': shared.human_size(status.get('disk_bytes')) if status.get('disk_bytes') else '',
        'filebrowser': (shared.human_size(status.get('filebrowser_bytes'))
                        if status.get('filebrowser_bytes') is not None else ''),
        'updates': len(updates),
        'updates_size': shared.human_size(sum(i.get('latest_size', 0) for i in updates)),
        'checked': bool(catalog.get('entries')),
        'last_check_at': (status.get('last_check_at') or '')[:16].replace('T', ' '),
        'last_check_error': status.get('last_check_error', ''),
        'catalog_size': shared.human_size(status.get('catalog_bytes')) if status.get('catalog_bytes') else '',
        'settings': dict({'auto_restart': True}, **{k: v for k, v in (status.get('settings') or {}).items()
                                                    if k != 'keep_old'}),
        'older': older,
        'older_size': shared.human_size(sum(i.get('size', 0) for i in older)),
        'docker': bool(status.get('docker')),
        'log': [_log_line(e) for e in shared.read_log(f, 12)],
        'is_admin': session.get('role') == 'admin',
        'can_control': _can_control(),
        'held': bool(status.get('held')),
        'shelf_total': len(shelf_rows),
        'cap': shared.human_size(status.get('cap_bytes')) if status.get('cap_bytes') else '',
        # Not called "session": that would hide the login session from the page.
        'used': shared.human_size(status.get('session_bytes', 0)),
        'zim': _zim_view(shelves),
    }


# --- making a ZIM from a website (2026-10-16; the work is done by zim_maker.py) ---

ZIM_SINCE = {'1y': 'videos from the last year', '2y': 'videos from the last 2 years',
             '5y': 'videos from the last 5 years', 'all': 'all videos'}
ZIM_SCOPES = {'prefix': 'This section only', 'host': 'The whole website', 'page': 'Just this one page'}


def zim_dir() -> str:
    return os.path.join(files().dir, 'zim')


def _zim_view(shelves: Dict[str, Dict]) -> Dict:
    status = shared.read_json(os.path.join(zim_dir(), 'status.json'), {}) or {}
    jobs = (shared.read_json(os.path.join(zim_dir(), 'jobs.json'), {}) or {}).get('jobs', [])
    # Requests the worker has not picked up yet show as waiting.
    try:
        for name in sorted(os.listdir(os.path.join(zim_dir(), 'requests'))):
            req = shared.read_json(os.path.join(zim_dir(), 'requests', name), None)
            if isinstance(req, dict) and req.get('id') and not any(j.get('id') == req['id'] for j in jobs):
                jobs.append(dict(req, state='queued', progress={}))
    except OSError:
        pass
    rows = []
    for j in reversed(jobs):
        row = dict(j)
        row['shelf'] = _shelf_label(j.get('folder', ''), shelves)
        row['shelf_url'] = (shelves.get(j.get('folder', '')) or {}).get('url', '')
        row['size_text'] = shared.human_size(j.get('size')) if j.get('size') else ''
        row['scope_text'] = ZIM_SCOPES.get(j.get('scope', ''), '')
        row['since_text'] = ZIM_SINCE.get(j.get('since') or 'all', '')
        p = j.get('progress') or {}
        row['done'], row['total'] = p.get('done', 0), p.get('total', 0)
        row['unit'] = p.get('unit', '')
        row['percent'] = int(100 * p['done'] / p['total']) if p.get('total') else 0
        row['health'] = (j.get('health') or {}) if j.get('state') == 'running' else {}
        if j.get('state') == 'running':
            # 24 Nov 2026: the shared progress line.  "Last activity" is the worker's own health clock (pages,
            # entries or the book file growing, and video re-encoding counts as work).  The worker's health
            # check already warns about real stalls, so the line's own yellow note waits 20 minutes and stays
            # off while that warning shows.
            import progress_line
            unit = 'steps' if j.get('kind') == 'youtube' else ('entries' if p.get('unit') == 'entries' else 'pages')
            ht = j.get('health_track') or {}
            row['pl'] = progress_line.measure(
                'zim:%s' % (j.get('id') or '')[:40], p.get('done', 0), p.get('total', 0), unit=unit,
                started_at=j.get('started_at'), changed_at=ht.get('changed'),
                stall_after=(10 ** 7) if (row['health'] or j.get('paused')) else 20 * 60)
        if row['health'].get('since'):
            row['health'] = dict(row['health'], since_text=row['health']['since'][:16].replace('T', ' '))
        for k in ('queued_at', 'started_at', 'finished_at', 'paused_at'):
            row[k] = (j.get(k) or '')[:16].replace('T', ' ')
        rows.append(row)
    try:
        age = time.time() - calendar.timegm(time.strptime(status.get('at', ''), '%Y-%m-%dT%H:%M:%SZ'))
    except ValueError:
        age = None
    online = age is not None and age < 60
    # The worker keeps waiting jobs in the order they will run; jobs.json is
    # oldest first, and requests not yet picked up come last.
    active = [r for r in reversed(rows) if r.get('state') in ('queued', 'running')]
    hold = status.get('hold') or (shared.read_json(os.path.join(zim_dir(), 'jobs.json'), {}) or {}).get('hold')
    return {
        'online': online,
        'ever_seen': bool(status.get('at')),
        'image': status.get('image', ''),
        'image_ready': bool(status.get('image_ready')),
        'youtube_image': status.get('youtube_image', ''),
        'youtube_ready': bool(status.get('youtube_ready')),
        # 12 Dec 2026: how fetching the two copier programs went (the copier gets them by itself)
        'image_note': ((status.get('fetch') or {}).get(status.get('image') or '') or {}).get('note', ''),
        'youtube_note': ((status.get('fetch') or {}).get(status.get('youtube_image') or '') or {}).get('note', ''),
        'youtube_key_set': bool(status.get('youtube_key_set')),
        'yt_next_start': status.get('yt_next_start') or '',            # 28 Nov 2026: one YouTube channel a day
        'yt_spacing_hours': status.get('yt_spacing_hours'),
        'docker': bool(status.get('docker')),
        'free': shared.human_size(status.get('free_bytes')) if status.get('free_bytes') is not None else '',
        'min_free': shared.human_size(status.get('min_free_bytes')) if status.get('min_free_bytes') else '',
        'active': active,
        'waiting_count': len([r for r in active if r.get('state') == 'queued']),
        'hold': bool(hold),
        'yt_pause': status.get('yt_pause') or (shared.read_json(os.path.join(zim_dir(), 'jobs.json'), {}) or {}).get('yt_pause'),
        'recent': [r for r in rows if r.get('state') not in ('queued', 'running')][:5],   # last 5 (2026-10-18)
        'shelves': [(k, x.get('label') or k) for k, x in shelves.items()],
        'default_shelf': 'government' if 'government' in shelves else next(iter(shelves), ''),
    }


@library_bp.app_template_global('zim_alert')
def zim_alert():
    """One line in the Manager banner when a running ZIM copy is not really downloading (2026-10-18)."""
    if not session.get('logged_in'):
        return ''
    try:
        jobs = (shared.read_json(os.path.join(zim_dir(), 'jobs.json'), {}) or {}).get('jobs', [])
        job = next((j for j in jobs if j.get('state') == 'running' and (j.get('health') or {}).get('level')), None)
        if not job:
            return ''
        h = job['health']
        cls = 'alert-danger' if h.get('level') == 'stuck' else 'alert-warning'
        return Markup('<div class="alert %s py-2 mb-3 d-print-none" role="alert" id="zimAlert">'
                      '<i class="bi bi-cloud-slash"></i> <strong>Make a ZIM:</strong> %s '
                      '<span class="small">(since %s)</span> '
                      '<a class="alert-link" href="%s#zimCard">See the copy</a></div>'
                      % (cls, html_escape(h.get('text', '')), __import__('agency_queue').ktime(h.get('since') or ''),
                         url_for('manager', tab='wiki')))
    except Exception:
        return ''


@library_bp.route('/manager/library/zim', methods=['POST'])
@admin_required
def zim_start():
    import secrets
    import zim_maker
    form = request.form
    def number(key, default):
        try:
            return int(form.get(key, default))
        except (TypeError, ValueError):
            return -1
    kind = 'youtube' if form.get('kind') == 'youtube' else 'website'
    req = {
        'id': secrets.token_hex(6),
        'kind': kind,
        'url': ((form.get('channel') if kind == 'youtube' else form.get('url')) or '').strip(),
        'title': ' '.join((form.get('title') or '').split()),
        'folder': form.get('folder', ''),
        'scope': form.get('scope', 'prefix'),
        'depth': number('depth', 2),
        'pages': number('pages', 500),
        'by': session.get('username', ''),
        'at': shared.utc_now(),
    }
    if kind == 'youtube':
        req.update({'since': form.get('since', '2y'), 'small': form.get('small') == '1'})
        for k in ('scope', 'depth', 'pages'):
            req.pop(k)
    problem = zim_maker.check_request(req, _shelves())
    if problem:
        flash('Copy not started: %s.' % problem, 'error')
        return redirect(url_for('manager', tab='wiki') + '#zimCard')
    shared.write_json(os.path.join(zim_dir(), 'requests', req['id'] + '.json'), req)
    flash('Copying "%s" will start in a moment. It carries on in the background; this card shows how it is going.'
          % req['title'], 'success')
    return redirect(url_for('manager', tab='wiki') + '#zimCard')


@library_bp.route('/manager/library/zim/<job_id>/cancel', methods=['POST'])
@staff_required
def zim_cancel(job_id):
    import zim_maker
    if not zim_maker.JOB_ID_RE.match(job_id or ''):
        return redirect(url_for('manager', tab='wiki') + '#zimCard')
    pending = os.path.join(zim_dir(), 'requests', job_id + '.json')
    if os.path.exists(pending):          # not picked up yet: just withdraw it
        try:
            os.remove(pending)
        except OSError:
            pass
    else:
        os.makedirs(os.path.join(zim_dir(), 'cancel'), exist_ok=True)
        with open(os.path.join(zim_dir(), 'cancel', job_id), 'w') as f:
            f.write(session.get('username', ''))
    flash('Cancelling that copy. Nothing is added to the library, and what was copied so far is deleted.', 'warning')
    return redirect(url_for('manager', tab='wiki') + '#zimCard')


RETRY_FIELDS = ('kind', 'url', 'title', 'folder', 'scope', 'depth', 'pages', 'since', 'small')


@library_bp.route('/manager/library/zim/<job_id>/retry', methods=['POST'])
@admin_required
def zim_retry(job_id):
    """Start a stopped, failed or cancelled copy again with the same settings (2026-10-18)."""
    import secrets
    import zim_maker
    back = redirect(url_for('manager', tab='wiki') + '#zimCard')
    if not zim_maker.JOB_ID_RE.match(job_id or ''):
        return back
    jobs = (shared.read_json(os.path.join(zim_dir(), 'jobs.json'), {}) or {}).get('jobs', [])
    old = next((j for j in jobs if j.get('id') == job_id), None)
    if not old or old.get('state') not in ('failed', 'cancelled', 'done'):
        flash('That copy is not on the list any more, or is still running.', 'warning')
        return back
    # 23 Nov 2026: say where the copy already is and go to its card.  The order is the card's own (_zim_view):
    # waiting copies in the order they will run, and requests the worker has not picked up yet last.
    active = _zim_view(_shelves()).get('active', [])
    n = 0
    for j in active:
        if j.get('state') == 'queued':
            n += 1
        if j.get('state') in ('queued', 'running') and j.get('url') == old.get('url') \
                and j.get('folder') == old.get('folder'):
            title = old.get('title', '') or j.get('title', '')
            if j.get('state') == 'running':
                where = 'is copying now'
            elif j.get('progress') == {} and not any(x.get('id') == j.get('id') for x in jobs):
                where = 'is waiting, about to be added to the list'
            else:
                where = 'is already waiting, number %d' % n
            flash('"%s" %s. Nothing new was added.' % (title, where), 'warning')
            return redirect(url_for('manager', tab='wiki') + ('#zimJob-%s' % j['id'] if
                            zim_maker.JOB_ID_RE.match(j.get('id') or '') else '#zimCard'))
    req = {k: old[k] for k in RETRY_FIELDS if k in old}
    req.update({'id': secrets.token_hex(6), 'by': session.get('username', ''), 'at': shared.utc_now(),
                'retry_of': job_id})
    problem = zim_maker.check_request(req, _shelves())
    if problem:
        flash('Not started again: %s.' % problem, 'error')
        return back
    shared.write_json(os.path.join(zim_dir(), 'requests', req['id'] + '.json'), req)
    zim_control_write(job_id, 'forget', session.get('username', ''))     # the new copy replaces the old line
    flash('Starting "%s" again from the beginning, with the same settings.' % req.get('title', ''), 'success')
    return back


@library_bp.route('/manager/library/zim/clear-finished', methods=['POST'])
@staff_required
def zim_clear_finished():
    zim_control_write('_all', 'forget_finished', session.get('username', ''))
    flash('Clearing the finished copies off the list. Copies already in the library stay there.', 'success')
    return redirect(url_for('manager', tab='wiki') + '#zimCard')


ZIM_CONTROL_MESSAGES = {
    'pause': 'Pausing that copy. It stays frozen where it is until you press Resume.',
    'resume': 'Resuming that copy.',
    'up': 'Moved up the list.',
    'down': 'Moved down the list.',
    'forget': 'Cleared from the list. A copy already in the library stays there.',
}


def zim_control_write(name: str, action: str, by: str) -> None:
    """Leave an instruction for the ZIM worker (zim_maker.take_controls)."""
    folder = os.path.join(zim_dir(), 'control')
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        f.write('%s %s' % (action, ''.join(c for c in by if c.isalnum() or c in '._-')[:40]))
    os.replace(path + '.tmp', path)


@library_bp.route('/manager/library/zim/<job_id>/<action>', methods=['POST'])
@staff_required
def zim_control(job_id, action):
    import zim_maker
    if not zim_maker.JOB_ID_RE.match(job_id or '') or action not in zim_maker.CONTROL_ACTIONS:
        return redirect(url_for('manager', tab='wiki') + '#zimCard')
    zim_control_write(job_id, action, session.get('username', ''))
    flash(ZIM_CONTROL_MESSAGES[action], 'success')
    return redirect(url_for('manager', tab='wiki') + '#zimCard')


def duration_text(seconds) -> str:
    try:
        s = int(seconds)
    except (TypeError, ValueError):
        return ''
    if s < 60:
        return '%d s' % s
    h, m = divmod(s // 60, 60)
    if h >= 48:
        return '%d days %d h' % (h // 24, h % 24)
    return ('%d h %d min' % (h, m)) if h else ('%d min' % m)


def download_stats_text(entry: Dict) -> str:
    """22 Nov 2026: ", took 31 h 40 min (downloading 28 h 5 min), average 1.8 MB/s, 4 retries", or ''."""
    if not entry.get('seconds') and not entry.get('active_seconds'):
        return ''
    out = ', took %s' % duration_text(entry.get('seconds') or entry.get('active_seconds'))
    if entry.get('active_seconds') and entry.get('seconds') and entry['seconds'] - entry['active_seconds'] > 60:
        out += ' (downloading %s)' % duration_text(entry['active_seconds'])
    if entry.get('avg_bps'):
        out += ', average %s/s' % shared.human_size(entry['avg_bps'])
    if entry.get('tries'):
        out += ', %d retr%s' % (entry['tries'], 'y' if entry['tries'] == 1 else 'ies')
    return out


def _log_line(entry: Dict) -> Dict:
    event = entry.get('event', '')
    file, folder = entry.get('file', ''), entry.get('folder', '')
    by = (' by %s' % entry['by']) if entry.get('by') else ''
    detail = entry.get('detail', '')
    if event == 'installed':
        replaced = entry.get('replaced') or []
        text = 'Installed %s in %s' % (file, folder or 'the library')
        if replaced:
            text += ', replacing %s' % ', '.join(replaced)
        text += download_stats_text(entry)
    elif event == 'failed':
        text = 'Could not install %s: %s' % (file, detail)
    elif event == 'checked':
        text = 'Checked for updates: %s' % detail
    elif event == 'check_failed':
        text = 'Could not check for updates: %s' % detail
    elif event == 'queued':
        text = 'Download started%s: %s' % (by, detail)
    elif event == 'paused':
        text = detail or ('Paused%s' % by)
    elif event == 'resumed':
        text = 'Resumed%s' % by
    elif event == 'stopped':
        text = 'Stopped%s: %s' % (by, detail)
    elif event == 'restarted':
        text = 'Restarted the %s server%s' % (entry.get('container', ''), by)
    elif event == 'refused':
        text = 'Refused: %s' % detail
    elif event == 'settings':
        text = 'Settings changed%s' % by
    elif event == 'removed_older':
        text = 'Removed older copies%s: %s' % (by, detail)
    elif event == 'started':
        text = 'The download helper started'
    elif event == 'zim_queued':
        text = 'Copy asked for%s: %s' % (by, detail)
    elif event == 'zim_started':
        text = 'Copy started: %s' % detail
    elif event == 'zim_made':
        text = 'Copy finished: %s' % detail
    elif event == 'zim_failed':
        text = 'Copy failed: %s' % detail
    elif event == 'zim_cancelled':
        text = 'Copy cancelled: %s' % detail
    elif event == 'zim_paused':
        text = 'Copy paused%s: %s' % (by, detail)
    elif event == 'zim_resumed':
        text = 'Copy carried on%s: %s' % (by, detail)
    elif event == 'zim_maker_started':
        text = 'The ZIM copier started'
    else:
        text = detail or event
    return {'at': (entry.get('at') or '')[:16].replace('T', ' '), 'text': text,
            'bad': event in ('failed', 'check_failed', 'error', 'refused', 'zim_failed')}


# --- choosing what to download ------------------------------------------------

def _resolve(picks: List[str]) -> Tuple[List[Dict], List[str]]:
    """Turn the ticked boxes into files, looked up afresh in the catalog.

    A pick is ``stem|date|folder``.  Only the stem and folder are taken from
    it; everything else about the file comes from the catalog the helper
    fetched, and the folder has to be one the helper found in the library.
    """
    f = files()
    catalog = {e['stem']: e for e in (shared.read_json(f.catalog, {}) or {}).get('entries', [])}
    installed = shared.read_json(f.installed, {}) or {}
    folders = set(installed.get('folders', [])) | {i.get('folder', '') for i in installed.get('items', [])}
    shelves = _shelves()
    chosen, problems, seen = [], [], set()
    for pick in picks:
        parts = str(pick).split('|', 2)
        if len(parts) != 3:
            continue
        stem, date, folder = parts
        entry = catalog.get(stem)
        if entry is None or entry['date'] != date:
            problems.append('%s is not in the catalog as last checked. Check for updates again.' % stem)
            continue
        if folder not in folders:
            problems.append('%s: there is no folder "%s" in the library.' % (entry['title'], folder))
            continue
        key = (stem, folder)
        if key in seen:
            continue
        seen.add(key)
        old = [i for i in installed.get('items', [])
               if i.get('folder') == folder and i.get('stem') == stem and i.get('date', '') < entry['date']]
        chosen.append({
            'stem': stem, 'date': entry['date'], 'folder': folder, 'title': entry['title'],
            'filename': entry['filename'], 'size': entry['size'], 'size_text': shared.human_size(entry['size']),
            'shelf': _shelf_label(folder, shelves),
            'replaces': ', '.join(i['filename'] for i in old),
            'pick': '|'.join([stem, entry['date'], folder]),
        })
    return chosen, problems


def _picks_from_form() -> List[str]:
    """Ticked updates, plus ticked new titles with the folder chosen for each."""
    picks = list(request.form.getlist('item'))
    for new in request.form.getlist('new'):
        stem, _, date = new.partition('|')
        folder = request.form.get('folder:' + stem, '')
        picks.append('|'.join([stem, date, folder]))
    return picks


def _estimates(total: int, measured_bps: int) -> List[Dict]:
    rows = [{'speed': '%d Mbps' % mbps, 'label': label,
             'time': shared.duration_text(shared.eta_seconds(total, mbps))}
            for mbps, label in REFERENCE_SPEEDS]
    if measured_bps:
        mbps = measured_bps * 8 / 1000000.0
        rows.insert(0, {'speed': '%.1f Mbps' % mbps, 'label': 'what this server measured last time',
                        'time': shared.duration_text(shared.eta_seconds(total, mbps)), 'measured': True})
    return rows


def _review_page(chosen: List[Dict], problems: List[str], form: Optional[Dict] = None, code: int = 200):
    status = shared.read_json(files().status, {}) or {}
    total = sum(c['size'] for c in chosen)
    largest = max([c['size'] for c in chosen] or [0])
    free = status.get('free_bytes')
    return render_template(
        'library/review.html', chosen=chosen, problems=problems, form=form or {},
        total=shared.human_size(total), largest=shared.human_size(largest),
        free=shared.human_size(free) if free is not None else '',
        short_of_room=(free is not None and largest > free),
        estimates=_estimates(total, int(status.get('avg_speed_bps') or 0)),
        online=shared.helper_online(status),
    ), code


# --- pages ----------------------------------------------------------------------

def render_panel(part: str = 'all'):
    """The library panel as HTML, for the Wiki tab and the library page.

    Rendered on its own so its names (queue, settings, status...) cannot be
    confused with the Manager page's own.  ``part`` (2026-10-16): the
    Offline Resources tab draws 'top' (what needs doing: storage, downloads,
    restarts, Make a ZIM) above the document and Recovery Kit cards, and
    'bottom' (what is installed, settings, log) below them.
    """
    return Markup(render_template('library/_panel.html', part=part, **_view()))


@library_bp.route('/manager/library')
@login_required
def index():
    return render_template('library/index.html', panel=render_panel())


@library_bp.route('/manager/library/status.json')
@login_required
def status_json():
    status = shared.read_json(files().status, {}) or {}
    return jsonify({
        'online': shared.helper_online(status),
        'state': status.get('state', ''),
        'message': status.get('message', ''),
        'paused': bool(status.get('paused')),
        'queued': len(status.get('queue') or []),
        'progress': _public_progress(_progress(status)),
        'last_check_at': status.get('last_check_at', ''),
    })


def _public_progress(p):
    """The progress for the page's refresh: the progress line's public numbers, no file paths."""
    if not p:
        return None
    import progress_line
    out = {k: v for k, v in p.items() if k != 'pl'}
    out['pl'] = progress_line.public(p.get('pl'))
    return out


@library_bp.route('/manager/library/check', methods=['POST'])
@admin_required
def check():
    shared.write_request(files(), 'check', by=session.get('username', ''))
    flash('Asked the helper to check Kiwix for updates. This page will show the result in a moment.', 'success')
    return redirect(url_for('manager', tab='wiki'))


NEW_TITLE_LANGS = ('en', 'mul')


@library_bp.route('/manager/library/new')
@login_required
def new():
    f = files()
    catalog = (shared.read_json(f.catalog, {}) or {}).get('entries', [])
    installed = shared.read_json(f.installed, {}) or {}
    # English books, and books in many languages at once (Kiwix's 'mul'), 2026-10-15.
    titles = shared.new_titles(installed.get('items', []), catalog, NEW_TITLE_LANGS)
    projects = sorted({t.get('project', '') for t in titles if t.get('project')})

    q = (request.args.get('q') or '').strip()
    project = (request.args.get('project') or '').strip()
    if project:
        titles = [t for t in titles if t.get('project') == project]
    if q:
        needle = q.casefold()
        titles = [t for t in titles if needle in (t.get('title') or '').casefold()
                  or needle in t['stem'].casefold() or needle in (t.get('summary') or '').casefold()]
    matched = len(titles)
    # 2026-11-20: one line per project, its sections folded under it, and parts the library's complete
    # edition already holds marked (and not offered: they would only take disk space twice).
    shown, groups, rows = [], [], 0
    shelves = _shelves()
    folders = sorted(set(installed.get('folders', [])) | {i.get('folder', '') for i in installed.get('items', [])})
    project_of = {e['stem']: e.get('project', '') for e in catalog if e.get('stem')}
    for g in shared.group_new_titles(installed.get('items', []), titles):
        if rows >= NEW_TITLES_SHOWN:
            break
        for m in g['members']:
            m['size_text'] = shared.human_size(m['size'])
            m['pick'] = '%s|%s' % (m['stem'], m['date'])
            m['shelf'] = shared.suggest_shelf(m, installed.get('items', []), project_of, folders)
            shown.append(m)
        g['shelf'] = g['members'][0].get('shelf', '')
        g['size_open_text'] = shared.human_size(g['size_open'])
        rows += len(g['members'])
        g['size_text'] = (shared.human_size(g['size_from']) if g['size_from'] == g['size_to'] else
                          '%s to %s' % (shared.human_size(g['size_from']), shared.human_size(g['size_to'])))
        full = g.get('covered_by')
        if full:
            g['covered_text'] = full.get('filename', '')
            g['newer'] = any(m.get('date', '') > (full.get('date') or '') for m in g['members'] if m.get('covered'))
        if g.get('parts_have'):
            g['parts_have_text'] = shared.human_size(sum(i.get('size', 0) for i in g['parts_have']))
        groups.append(g)
    return render_template(
        'library/new.html', titles=shown, groups=groups, matched=matched, limit=NEW_TITLES_SHOWN, q=q, project=project,
        projects=projects, checked=bool(catalog),
        folders=[{'folder': folder, 'label': _shelf_label(folder, shelves)} for folder in folders if folder],
        is_admin=session.get('role') == 'admin',
    )


@library_bp.route('/manager/library/review', methods=['POST'])
@admin_required
def review():
    chosen, problems = _resolve(_picks_from_form())
    if not chosen:
        for problem in problems:
            flash(problem, 'error')
        if not problems:
            flash('Tick at least one file to download.', 'error')
        return redirect(url_for('library.new' if request.form.getlist('new') or request.form.get('from') == 'new'
                                else 'library.index'))
    return _review_page(chosen, problems)


@library_bp.route('/manager/library/start', methods=['POST'])
@admin_required
def start():
    chosen, problems = _resolve(request.form.getlist('item'))
    if not chosen:
        flash('Nothing was chosen to download.', 'error')
        return redirect(url_for('manager', tab='wiki'))

    form = {'cap_gb': (request.form.get('cap_gb') or '').strip(),
            'unmetered': request.form.get('unmetered') == '1',
            'understand': request.form.get('understand') == '1'}
    errors = list(problems)
    if not form['unmetered']:
        errors.append('Tick the box to confirm this server is not on a metered connection.')
    if not form['understand']:
        errors.append('Tick the box to confirm you have read how long this may take.')
    cap = None
    if form['cap_gb']:
        try:
            cap = float(form['cap_gb'])
            if cap <= 0:
                raise ValueError
        except ValueError:
            errors.append('The data limit must be a number of gigabytes, or left empty for no limit.')
    if errors:
        return _review_page(chosen, errors, form, 400)

    shared.write_request(
        files(), 'download', by=session.get('username', ''),
        items=[{'stem': c['stem'], 'date': c['date'], 'folder': c['folder']} for c in chosen],
        cap_gb=cap, confirm_unmetered=True)
    flash('Download started: %d file(s), %s. It runs in the background; you can close this page.' % (
        len(chosen), shared.human_size(sum(c['size'] for c in chosen))), 'success')
    return redirect(url_for('manager', tab='wiki'))


STAFF_ACTIONS = ('pause', 'resume', 'stop')


@library_bp.route('/manager/library/control', methods=['POST'])
@staff_required
def control():
    action = request.form.get('action', '')
    by = session.get('username', '')
    f = files()
    if action not in STAFF_ACTIONS and session.get('role') != 'admin':
        flash('Only an admin can change the offline library.', 'error')
        return redirect(url_for('manager', tab='wiki'))
    if action in ('pause', 'stop'):
        shared.write_request(f, action, by=by)
        flash('Asked the helper to %s. A file part-way through keeps what has arrived.' % action, 'success')
    elif action == 'resume':
        shared.write_request(f, 'resume', by=by)
        flash('Resuming the downloads.', 'success')
    elif action == 'restart':
        container = request.form.get('container', '')
        if container not in {s.get('container') for s in _shelves().values()}:
            flash('That is not one of the library servers.', 'error')
        else:
            shared.write_request(f, 'restart', by=by, container=container)
            flash('Asked the helper to restart %s.' % container, 'success')
    elif action == 'settings':
        shared.write_request(f, 'settings', by=by,
                             auto_restart=request.form.get('auto_restart') == '1')
        flash('Saved.', 'success')
    elif action == 'remove_older':
        shared.write_request(f, 'remove_older', by=by)
        flash('Asked the helper to remove the older copies. The list updates within a minute.', 'success')
    else:
        flash('Unknown action.', 'error')
    return redirect(url_for('manager', tab='wiki'))
