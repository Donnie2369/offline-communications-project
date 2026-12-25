"""Tamper check on the System tab (the owner's to-do, 26 Oct 2026).

The checking itself is done by the server, as root, every 5 minutes (host/tamper/kj6ttn-tamper.py),
so nothing in the website can change the approved fingerprints.  This card only shows its status.json
and lets an admin accept the changes after a real install (it writes accept.json; the check takes the
new fingerprints on its next run and logs who accepted).
"""
import json
import os
from datetime import datetime, timezone

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

tamper_bp = Blueprint('tamper', __name__)
STALE_MINUTES = 20
# Off (2026-10-29): "remove the tamper check but keep it in our files to possibly come back".
# The card and its System problem are not shown. Set True to bring it back (and put
# /etc/cron.d/kj6ttn-tamper back from the managertabs package's before/ folder).
SHOWN = False


def folder() -> str:
    import manager_settings
    return os.path.join(manager_settings.data_folder(), 'tamper')


def _read(name, default=None):
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _history(n=5):
    out = []
    try:
        with open(os.path.join(folder(), 'history.jsonl'), encoding='utf-8') as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return list(reversed(out[-n:]))


def status() -> dict:
    st = _read('status.json', {}) or {}
    alive = False
    try:
        when = datetime.strptime(st.get('updated', ''), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        alive = (datetime.now(timezone.utc) - when).total_seconds() < STALE_MINUTES * 60
    except ValueError:
        pass
    return dict(st, installed=bool(st), alive=alive,
                pending=os.path.exists(os.path.join(folder(), 'accept.json')), history=_history())


def problem():
    """(level, text) for the System problems list, or None."""
    if not SHOWN:
        return None
    st = status()
    if not st['installed']:
        return None
    if not st['alive']:
        return ('yellow', 'The tamper check has not reported for %d minutes; it may be stopped.' % STALE_MINUTES)
    if st.get('count'):
        return ('red', '%d program file%s changed since the last approved check. If you just installed something, '
                'look at the list and press Accept.' % (st['count'], '' if st['count'] == 1 else 's'))
    return None


@tamper_bp.app_template_global('tamper_card')
def tamper_card():
    if not SHOWN:
        return ''
    try:
        return Markup(render_template('tamper/_card.html', t=status(), is_admin=session.get('role') == 'admin'))
    except Exception:
        current_app.logger.exception('could not draw the tamper card')
        return ''


@tamper_bp.route('/manager/tamper/accept', methods=['POST'])
def accept():
    if not session.get('logged_in'):
        return redirect(url_for('login', next=request.url))
    back = redirect(url_for('manager', tab='system') + '#tamperCard')
    if session.get('role') != 'admin':
        flash('Only an admin can accept program changes.', 'error')
        return back
    why = (request.form.get('why') or '').strip()[:120]
    os.makedirs(folder(), exist_ok=True)
    tmp = os.path.join(folder(), 'accept.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'by': session.get('username', ''), 'why': why,
                   'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, f)
    os.replace(tmp, os.path.join(folder(), 'accept.json'))
    flash('Accepted. The check takes the new fingerprints within 5 minutes (reload to see it).', 'success')
    return back
