"""The website certificate on the System tab (2026-10-18 22:34): days left and "Renew now".

Days left come from the monitor (netwatch checks the certificate nginx serves).
"Renew now" (admin, needs internet) asks the certificate helper (cert_helper.py)
for a forced renewal, at most once a day: Let's Encrypt allows 5 certificates a
week for the same names, and the nightly job may use some of them.
"""

import json
import os
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

cert_bp = Blueprint('cert', __name__)

ONCE_EVERY_HOURS = 24
HELPER_STALE_SECONDS = 120


def folder() -> str:
    import manager_settings
    path = os.path.join(manager_settings.data_folder(), 'cert')
    os.makedirs(path, exist_ok=True)
    return path


def _read(name, default=None):
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _when(text):
    try:
        return datetime.strptime(text or '', '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _last_forced():
    """When the last renewal asked from here finished well, or None."""
    last = None
    try:
        with open(os.path.join(folder(), 'history.jsonl'), encoding='utf-8') as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get('ok'):
                    last = _when(e.get('finished_at')) or last
    except OSError:
        pass
    return last


def state() -> dict:
    import netwatch_view
    nw = netwatch_view._json('status.json')
    days = nw.get('cert_days')
    checked = _when(nw.get('at', ''))
    expires = (checked + timedelta(days=days)).strftime('%Y-%m-%d') if (days is not None and checked) else ''
    status = _read('status.json', {}) or {}
    alive = _read('alive.json', {}) or {}
    helper_at = _when(alive.get('at', ''))
    helper_ok = bool(helper_at and (datetime.now(timezone.utc) - helper_at).total_seconds() < HELPER_STALE_SECONDS)
    last = _last_forced()
    wait_until = (last + timedelta(hours=ONCE_EVERY_HOURS)) if last else None
    if wait_until and wait_until <= datetime.now(timezone.utc):
        wait_until = None
    return {
        'days': days, 'expires': expires, 'level': ('red' if days is not None and days < 10 else
                                                    'yellow' if days is not None and days < 30 else ''),
        'pending': os.path.exists(os.path.join(folder(), 'request.json')) or status.get('state') == 'running',
        'status': status, 'helper_ok': helper_ok, 'docker': alive.get('docker'),
        'wait_until': wait_until.strftime('%Y-%m-%dT%H:%M:%SZ') if wait_until else '',
        'internet': nw.get('internet'),
    }


@cert_bp.app_template_global('cert_card')
def cert_card():
    try:
        return Markup(render_template('cert/_card.html', c=state(), is_admin=session.get('role') == 'admin'))
    except Exception:
        current_app.logger.exception('could not draw the certificate card')
        return ''


def _back():
    return redirect(url_for('manager', tab='system') + '#certCard')


@cert_bp.route('/manager/cert/renew', methods=['POST'])
def renew():
    if not session.get('logged_in'):
        return redirect(url_for('login', next=request.url))
    if session.get('role') != 'admin':
        flash('Only an admin can renew the certificate.', 'error')
        return _back()
    c = state()
    if c['pending']:
        flash('A renewal is already under way.', 'info')
        return _back()
    if c['wait_until']:
        flash('The certificate was renewed from here in the last %d hours, so not again yet (Let\'s Encrypt allows only '
              '5 a week). Try after %s UTC.' % (ONCE_EVERY_HOURS, c['wait_until'][:16].replace('T', ' ')), 'warning')
        return _back()
    if not c['helper_ok']:
        flash('Not asked: the certificate helper is not running, so nothing would happen.', 'error')
        return _back()
    tmp = os.path.join(folder(), 'request.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'by': session.get('username', ''),
                   'at': datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')}, f)
    os.replace(tmp, os.path.join(folder(), 'request.json'))
    flash('Renewal asked for. It takes a minute or two (Cloudflare needs a minute to publish the check). '
          'Reload this page to see how it went.', 'success')
    return _back()
