"""Wi-Fi for phones: on or off from the Manager's System tab (22 Nov 2026; admins only).

Only on a station set up with "Wi-Fi for phones" (setup's network step).  Pressing the button leaves one small
request file in <manager>/wifi/requests/; the server's own helper (host/wifi-switch/kj6ttn-wifi-switch, run by
systemd at once and every 30 seconds) turns the Wi-Fi on or off and writes what it is doing to wifi/state.json.
The cable side (router, internet, the Manager by cable) is never touched, so this page stays reachable by cable.
"""

import calendar
import json
import os
import time
from datetime import datetime, timezone

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

wifi_switch_bp = Blueprint('wifi_switch', __name__)
LATE = 120          # the helper writes its state every 30 s; older than this and it is not running


def folder() -> str:
    return os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'wifi')


def _read(name):
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _last():
    try:
        with open(os.path.join(folder(), 'log.jsonl'), encoding='utf-8') as f:
            lines = [ln for ln in f.read().splitlines() if ln.strip()]
        return json.loads(lines[-1]) if lines else {}
    except (OSError, ValueError):
        return {}


def status() -> dict:
    st = _read('state.json')
    try:
        age = time.time() - calendar.timegm(time.strptime(st.get('at', ''), '%Y-%m-%dT%H:%M:%SZ'))
    except ValueError:
        age = None
    try:
        pending = any(n.endswith('.json') for n in os.listdir(os.path.join(folder(), 'requests')))
    except OSError:
        pending = False
    return {'present': bool(st.get('present')), 'on': bool(st.get('on')), 'helper': age is not None and age < LATE,
            'pending': pending, 'last': _last(), 'name': os.environ.get('KIT_WIFI_NAME', '')}


@wifi_switch_bp.route('/manager/wifi-switch/<action>', methods=['POST'])
def wifi_action(action):
    back = redirect(url_for('manager', tab='system') + '#wifiSwitchCard')
    if 'logged_in' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can turn the Wi-Fi on or off.', 'error')
        return back
    if action not in ('on', 'off'):
        return back
    st = status()
    if not st['present'] or not st['helper']:
        flash("Not done: this server's Wi-Fi helper isn't running (cd ~/docker/auxcomm && bash setup/setup.sh host).", 'error')
        return back
    req = os.path.join(folder(), 'requests')
    os.makedirs(req, exist_ok=True)
    name = '%d-%s.json' % (int(time.time() * 1000), action)
    tmp = os.path.join(req, '.' + name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump({'action': action, 'by': session.get('username', ''),
                   'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, fh)
    os.replace(tmp, os.path.join(req, name))
    current_app.logger.warning('wifi: %s asked by %s', action, session.get('username', ''))
    flash('Wi-Fi for phones: turning %s. This card shows it within about 30 seconds.' % action, 'info')
    return back


@wifi_switch_bp.app_template_global('wifi_switch_card')
def wifi_switch_card():
    if session.get('role') != 'admin':
        return ''
    try:
        st = status()
        if not st['present']:
            return ''              # no Wi-Fi for phones on this station: nothing to show
        return Markup(render_template('wifi_switch/_card.html', w=st))
    except Exception:
        current_app.logger.exception('could not draw the Wi-Fi switch card')
        return ''
