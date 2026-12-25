"""The Recovery Kit card on the Manager's Offline Resources tab.

The kit itself is built by its own helper container (``recovery_kit/``),
which writes ``status.json`` into ``<manager data>/recovery/``.  This module
only reads that file and leaves a ``request.json`` there when an admin presses
"Check for updates now".  It never touches the kit's files.

Pause, carry on and cancel (2026-10-16, admins and operators): ``control.json``
holds the pause; ``cancel.json`` names the item to cancel.  See the helper.
"""

import json
import os
import re
from urllib.parse import quote
from datetime import datetime, timezone
from functools import wraps
from typing import Dict, List

from markupsafe import Markup
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

import manager_settings

recovery_bp = Blueprint('recovery', __name__)

STALE_MINUTES = 30      # the helper writes status at least every few minutes


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            flash('Only an admin can start a Recovery Kit check.', 'error')
            return redirect(url_for('manager', tab='wiki'))
        return f(*args, **kwargs)
    return wrapper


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


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _write(name: str, data: Dict) -> None:
    path = os.path.join(folder(), name)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f)
    os.replace(path + '.tmp', path)


def control() -> Dict:
    try:
        with open(os.path.join(folder(), 'control.json'), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def set_paused(paused: bool, by: str, everything: bool = False) -> None:
    """Used by the card and by "Pause all downloads"."""
    _write('control.json', {'paused': bool(paused), 'by': by, 'at': _now(), 'all': bool(everything and paused)})


def folder() -> str:
    path = os.path.join(manager_settings.data_folder(), 'recovery')
    os.makedirs(path, exist_ok=True)
    return path


def _read_status() -> Dict:
    try:
        with open(os.path.join(folder(), 'status.json'), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def human(n) -> str:
    if n is None:
        return '?'
    n = float(n)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1000 or unit == 'TB':
            return ('%d %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1000.0
    return '?'


STATE_LABELS = {
    'ok': ('In the kit', 'bg-success'),
    'failed': ('Problem', 'bg-danger'),
    'manual': ('Add by hand', 'bg-warning text-dark'),
    'waiting': ('Waiting', 'bg-warning text-dark'),   # 12 Dec 2026: was "for disk space"; the line under the name says why
    'running': ('Downloading now', 'bg-primary'),
    'paused': ('Paused', 'bg-warning text-dark'),
    'cancelled': ('Cancelled; waits for its next check', 'bg-secondary'),
    # 23 Dec 2026: a check that failed only because the maker's site couldn't be reached is not a problem with the kit.
    'offline': ("Can't check now", 'bg-secondary'),
}

# The maker's site couldn't be reached (no internet, or the site is down).
NO_REACH = re.compile(r"timed out|could not list|URLError|Name or service|Temporary failure|unreachable|"
                      r"Connection (refused|reset)|couldn't open the maker's page", re.I)
OFFLINE_WORDS = ("No internet (or the maker's site is down), so it can't look for a newer copy. Any copy already in "
                 "the kit is kept and can still be downloaded. It tries again by itself.")


# Download links on the card (2026-10-20: "lets add the download link").  The helper keeps
# each item in <kit>/<category>/<name>/[<version>/], made safe the same way as here; nginx serves
# the kit read-only at /recovery/.  These must match recovery_helper.safe_name and its index page.
KIT_URL = '/recovery/'
# The few items the manifest files under a folder of their own (software mirrors).
FOLDER_OVERRIDES = {'ubuntu-mirror': 'ubuntu', 'debian-mirror': 'debian',
                    'debian-security-mirror': 'debian-security', 'docker-mirror': 'docker-ubuntu',
                    't2-mac-kernel': 't2-mac-kernel',   # 22 Nov 2026: a fixed folder the boot stick build looks in
                    # 28 Nov 2026: by-hand folders from the go boxes, named as the files are named on the laptops
                    'sdr-software': 'SDR software'}
# Not handed out over the website (security check 2026-10-19; nginx answers 404).
NOT_SERVED = ('9-rebuild-this-server/This_server_s_Docker_images/',)
# Single files handed out with a "Share with a new server" code only (2026-10-20; nginx answers 404 on /recovery/).
NOT_SERVED_FILES = ('9-rebuild-this-server/Install_a_new_server/server-files.tar.gz',)


def safe_name(text) -> str:
    text = re.sub(r'[^A-Za-z0-9._+-]+', '_', str(text)).strip('._')
    return text[:120] or 'file'


def downloads(item_id: str, st: Dict) -> Dict:
    """The links for one item: its files (newest version), or its folder for a mirror."""
    if (st.get('state') or '') not in ('ok', 'running', 'paused', 'cancelled', 'waiting', 'failed', 'manual'):
        return {'files': [], 'folder': ''}
    base = st.get('path') or '%s/%s/' % (safe_name(st.get('category', 'other')),
                                         safe_name(FOLDER_OVERRIDES.get(item_id) or st.get('name', item_id)))
    if not base.endswith('/'):
        base += '/'
    if any(base.startswith(n) for n in NOT_SERVED):
        return {'files': [], 'folder': ''}
    folder = KIT_URL + quote(base)
    method = st.get('method', '')
    if method in ('mirror', 'debmirror'):
        return {'files': [], 'folder': folder if st.get('bytes') else ''}
    vdir = '' if method in ('manual', 'docker_save') or not st.get('version') else safe_name(st['version']) + '/'
    files = []
    for f in st.get('files') or []:
        name = f.get('name') if isinstance(f, dict) else None
        if not name or name.startswith('.') or name in ('SHA256SUMS', 'ADD-BY-HAND.txt'):
            continue
        if (base + vdir + name) in NOT_SERVED_FILES:
            continue
        files.append({'name': name, 'href': folder + quote(vdir + name), 'size': human(f.get('size')) if f.get('size') else ''})
    return {'files': files, 'folder': folder if files else ''}


# Plain words for the helper's problem messages (2026-10-21: "im not sure what error code means").
# First match wins; each says what happened and what (if anything) to do.
EXPLAIN = [
    # 24 Nov 2026: a site that refuses automatic downloaders (Miklor answers 465) is respected, and said plainly.
    (re.compile(r"doesn't allow automatic downloads", re.I),
     "The maker's site doesn't allow automatic downloads. Download these by hand in a browser and add them "
     '(the item says where).'),
    (re.compile(r"couldn't open the maker's page", re.I),
     "The maker's page could not be opened (no internet, the site is down, or it timed out). It tries again by itself."),
    (re.compile(r'code 127|gpgv|binary missing|command not found', re.I),
     'A tool the Recovery Kit program needs is missing from its own program image. Fixed by an update, not by you.'),
    (re.compile(r'\b403\b|Forbidden', re.I),
     'The website refused the download (it blocks automatic downloads). The download list needs another route, '
     'or the file can be added by hand.'),
    (re.compile(r'\b404\b|Not Found', re.I),
     'The file is no longer at that address; the website moved it. The download list needs updating.'),
    (re.compile(r'CERTIFICATE_VERIFY_FAILED|SSL|certificate', re.I),
     "The website's security certificate could not be checked, so nothing was downloaded (a safety check)."),
    (re.compile(r'does not match the maker', re.I),
     "The file did not match the maker's published checksum, so it was thrown away (a safety check). Usually a "
     'mix-up on the website; it tries again tomorrow.'),
    (re.compile(r'no matching files|nothing matching|no files found|no releases', re.I),
     'The website changed how it names or places its files. The download list needs updating.'),
    (re.compile(r'no checksum from the maker', re.I),
     'The maker gives no checksum and this item requires one, so it was not downloaded.'),
    # 23 Dec 2026 (Trailer, offline): "[Errno -3] Temporary failure in name resolution" matched the Errno rule
    # below and read as a program fault.  Can't-reach-the-site comes first.
    (re.compile(r'timed out|could not list|URLError|Name or service|Temporary failure|unreachable|'
                r'Connection (refused|reset)', re.I),
     'The website could not be reached (no internet, or the site is down). It tries again by itself.'),
    (re.compile(r'Directory not empty|OSError|Errno', re.I),
     'A problem in the Recovery Kit program itself (being fixed).'),
    (re.compile(r'room|disk space|reserve', re.I),
     'Not enough free disk space; it waits until there is room.'),
]
CODES = [('127', 'a program was not found (missing from the Recovery Kit program)'),
         ('403', 'the website refused the download'),
         ('404', 'the file is not at that address any more'),
         ('416', 'a resumed download was already complete'),
         ('5xx (500, 502, 503)', 'the website had a problem of its own; it tries again later')]


UNKNOWN = ('Something unexpected stopped this download. It tries again by itself; if it keeps happening, '
           'send the message below with Get help.')


def explain(error: str) -> str:
    """Plain words for a problem.  Never raw program text on its own (24 Nov 2026): an error with no plain
    words gets a general line, and the message itself is shown under "more"."""
    for rx, words in EXPLAIN:
        if rx.search(error or ''):
            return words
    return UNKNOWN if error else ''


def summary() -> Dict:
    """Everything the card shows, grouped by the kit's own categories."""
    status = _read_status()
    items = status.get('items') or {}
    updated = status.get('updated') or ''
    alive = False
    if updated:
        try:
            when = datetime.strptime(updated, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
            alive = (datetime.now(timezone.utc) - when).total_seconds() < STALE_MINUTES * 60
        except ValueError:
            alive = False
    counts = {'ok': 0, 'failed': 0, 'manual': 0, 'waiting': 0, 'running': 0, 'pending': 0, 'paused': 0, 'cancelled': 0,
              'offline': 0}
    groups: Dict[str, List[Dict]] = {}
    for item_id, st in sorted(items.items(), key=lambda kv: (kv[1].get('category', ''), kv[1].get('name', ''))):
        state = st.get('state') or 'pending'
        if state == 'failed' and NO_REACH.search(st.get('error') or ''):
            state = 'offline'
        counts[state if state in counts else 'pending'] += 1
        label, badge = STATE_LABELS.get(state, ('Waiting for first check', 'bg-secondary'))
        groups.setdefault(st.get('category', 'other'), []).append({
            'id': item_id, 'name': st.get('name', item_id), 'version': st.get('version', ''),
            'size': human(st.get('bytes')) if st.get('bytes') else '', 'label': label, 'badge': badge,
            'error': st.get('error', ''), 'plain': OFFLINE_WORDS if state == 'offline' else explain(st.get('error', '')), 'note': st.get('note', ''), 'checked': (st.get('checked_at') or '')[:16].replace('T', ' '),
            'downloads': downloads(item_id, st),
        })
    disk = status.get('disk') or {}
    ctl = control()
    # 24 Nov 2026: the file being fetched now, as the shared progress line.
    fetching = None
    fx = status.get('fetching') or {}
    if status.get('running') and fx.get('item') == status.get('running'):
        import progress_line
        fetching = progress_line.measure('recovery:%s' % str(fx.get('item'))[:60], fx.get('done'), fx.get('total'),
                                         started_at=fx.get('started_at'), changed_at=fx.get('changed_at'))
        fetching['name'] = str(fx.get('name') or '')[:120]
    return {
        'fetching': fetching,
        'available': bool(status),
        'alive': alive,
        'updated': updated[:16].replace('T', ' '),
        'running': (items.get(status.get('running') or '') or {}).get('name', ''),
        'running_id': status.get('running') or '',
        'paused': bool(ctl.get('paused')),
        'paused_by': ctl.get('by', ''),
        'paused_at': (ctl.get('at') or '')[:16].replace('T', ' '),
        'paused_all': bool(ctl.get('all')),
        'cancel_pending': os.path.exists(os.path.join(folder(), 'cancel.json')),
        'counts': counts,
        'groups': [{'id': k, 'title': k.split('-', 1)[-1].replace('-', ' ').capitalize(), 'items': v}
                   for k, v in sorted(groups.items())],
        'kit_size': human(disk.get('kit')) if disk.get('kit') is not None else '',
        'free': human(disk.get('free')) if disk.get('free') is not None else '',
        'reserve': human(disk.get('reserve')) if disk.get('reserve') is not None else '',
        'log': (status.get('log') or [])[-12:],
        'pending_request': os.path.exists(os.path.join(folder(), 'request.json')),
        'codes': CODES,
    }


def render_panel() -> Markup:
    return Markup(render_template('recovery/_panel.html', kit=summary(),
                                  is_admin=session.get('role') == 'admin',
                                  can_control=session.get('role') in ('admin', 'operator')))


def _back():
    return redirect(url_for('manager', tab='wiki') + '#recoveryCard')


@recovery_bp.route('/manager/recovery/pause', methods=['POST'])
@staff_required
def pause():
    set_paused(True, session.get('username', ''))
    flash('Pausing the Recovery Kit. It stops within a few seconds; what has arrived is kept.', 'success')
    return _back()


@recovery_bp.route('/manager/recovery/resume', methods=['POST'])
@staff_required
def resume():
    set_paused(False, session.get('username', ''))
    flash('The Recovery Kit carries on, from where it stopped.', 'success')
    return _back()


@recovery_bp.route('/manager/recovery/cancel', methods=['POST'])
@staff_required
def cancel():
    item = (request.form.get('item') or '').strip()[:80]
    if not item:
        flash('Nothing is downloading to cancel.', 'warning')
        return _back()
    _write('cancel.json', {'item': item, 'by': session.get('username', ''), 'at': _now()})
    flash('Cancelling that download. Its part-file is thrown away; it is tried again at its next check.', 'warning')
    return _back()


@recovery_bp.route('/manager/recovery/check', methods=['POST'])
@admin_required
def check_now():
    item = (request.form.get('item') or '').strip()
    req = {'by': session.get('username', ''), 'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
    if item:
        req['item'] = item[:80]
    path = os.path.join(folder(), 'request.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(req, f)
    os.replace(path + '.tmp', path)
    flash('Asked the Recovery Kit helper to check %s now. It may take a while; the card shows progress.'
          % ('that item' if item else 'everything'), 'success')
    return redirect(url_for('manager', tab='wiki') + '#recoveryCard')
