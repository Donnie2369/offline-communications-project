"""The "Kit clock" card on the Manager's General tab, and its line in the banner (2026-10-18).

The server itself is the kit's clock (chrony; plan in project note time-plan-20261018.md).  A small
watcher on the server (timewatch.py, outside Docker, every minute) writes
<manager>/time/status.json; this module only reads it, and leaves requests in
<manager>/time/requests/ for the four buttons:

    check     "Check now"              admin or operator
    accept    "Accept the new time"    admin, after ticking "I checked the time against WWV or a phone"
    gps_off   "Stop using GPS"         admin
    gps_on    "Use GPS again"          admin
    set       "Set the server clock to this device's time"  admin, after ticking "I checked this time"
              (30 Oct 2026: a Pi kit with no clock battery, no internet and no GPS comes back with the wrong
              date after a power cut; a phone almost always knows the time.  The request carries the difference
              between the phone and the server, so the delay before the watcher acts doesn't matter.)

The watcher carries them out (it runs as root on the server; this program cannot touch the clock).
"""

import json
import os
import time
from datetime import datetime, timezone
from functools import wraps
from typing import Dict

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from markupsafe import Markup

import manager_settings

time_bp = Blueprint('time_view', __name__)

STALE_SECONDS = 180          # the watcher writes every minute
ACTIONS = {
    'check': ('staff', 'Checking the clock now. The card updates within a few seconds.'),
    'accept': ('admin', 'Accepting the new time: the time service restarts and may correct the clock. '
                        'The card updates within half a minute.'),
    'gps_off': ('admin', 'Stopping GPS: the server keeps its own steady clock until you press "Use GPS again".'),
    'gps_on': ('admin', 'Using GPS again. If it still disagrees with the internet servers it is switched off again.'),
    'set': ('admin', "Setting the server clock. The card updates within half a minute."),
}
SET_MAX_SECONDS = 20 * 366 * 86400   # refuse a "device time" more than 20 years from the server's (a broken phone)
SET_MIN_SECONDS = 2                  # nothing to do below this
KIND_LABEL = {'gps': 'GPS', 'internet': 'Internet time servers', 'refclock': 'Reference clock',
              'own': "Server's own clock (no time source)", 'none': 'None'}


def folder() -> str:
    path = os.path.join(manager_settings.data_folder(), 'time')
    os.makedirs(path, exist_ok=True)
    return path


def human_seconds(s) -> str:
    if s is None:
        return '?'
    a = abs(s)
    if a < 0.001:
        return '%.0f µs' % (a * 1e6)
    if a < 1:
        return '%.1f ms' % (a * 1000)
    if a < 120:
        return '%.1f s' % a
    if a < 7200:
        return '%.0f min' % (a / 60)
    return '%.1f h' % (a / 3600)


# 30 Oct 2026 (clean Pi install): a Pi with no clock battery starts at its card's date (27 Jul) after every unplug,
# and the time watch can't tell (no time source to compare with). The Manager remembers the latest time it has seen
# (and its own programs' date); a clock earlier than that went back, and every message would carry the wrong date.
WENT_BACK_SLACK = 300          # seconds: small corrections are not alarms


def _code_time() -> float:
    try:
        return os.path.getmtime(os.path.abspath(__file__))
    except OSError:
        return 0.0


def _clock_ok():
    """The time an admin last set or accepted ({'target', 'made'} in seconds), or None."""
    try:
        with open(os.path.join(folder(), 'clock-ok.json'), encoding='utf-8') as f:
            ok = json.load(f)
        return ok if isinstance(ok, dict) else None
    except (OSError, ValueError):
        return None


def _admin_clock_ok(target: float) -> None:
    """An admin checked the time and set or accepted it: start the went-back check again from that time."""
    base = folder()
    try:
        os.makedirs(base, exist_ok=True)
        tmp = os.path.join(base, 'clock-ok.json.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'target': round(target, 3), 'made': round(time.time(), 3)}, f)
        os.replace(tmp, os.path.join(base, 'clock-ok.json'))
        seen = os.path.join(base, 'latest-seen.txt')
        if target:
            with open(seen + '.tmp', 'w', encoding='utf-8') as f:
                f.write('%.0f' % target)
            os.replace(seen + '.tmp', seen)
        elif os.path.exists(seen):
            os.remove(seen)
    except OSError:
        pass


def _went_back(now: float = None):
    """A red alarm when this clock is earlier than a time already seen here (or than these programs); else None.
    Otherwise remembers the latest time seen (written at most once a minute)."""
    now = time.time() if now is None else now
    path = os.path.join(folder(), 'latest-seen.txt')
    try:
        seen = float(open(path, encoding='utf-8').read().strip() or 0)
    except (OSError, ValueError):
        seen = 0.0
    # 23 Dec 2026 (Trailer): a clock that ran ahead (7 hours) and was then set right by an admin kept the red
    # banner, because the latest time seen, and the program files' own dates, were stamped while it was ahead.
    # After an admin sets or accepts the time (clock-ok.json), neither counts beyond the corrected time.
    ok = _clock_ok()
    code = _code_time()
    if ok is not None and code <= ok.get('made', 0) + 60:   # program files dated before the admin's check
        code = min(code, ok.get('target') or 0)
    floor = max(seen, code)
    if now < floor - WENT_BACK_SLACK:
        when = datetime.fromtimestamp(floor, timezone.utc).strftime('%d %b %Y %H:%M UTC')
        said = datetime.fromtimestamp(now, timezone.utc).strftime('%d %b %Y %H:%M UTC')
        return {'level': 'red', 'code': 'went_back',
                'text': ('The server clock says %s, but this server was already running at %s: the clock went back '
                         '(usually the power was off and there is no clock battery). Every message filed now gets the '
                         'wrong date. Set the clock: Set the time by hand, or Set the server clock to this device\'s '
                         'time.' % (said, when))}
    if ok and ok.get('made', 0) > ok.get('target', 0) and abs(now - ok['made']) < 300:
        return None   # the corrected time is still being put in place: don't remember the old, fast time
    if now > seen + 60:
        try:
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                f.write('%.0f' % now)
            os.replace(tmp, path)
        except OSError:
            pass
    return None


def status() -> Dict:
    try:
        with open(os.path.join(folder(), 'status.json'), encoding='utf-8') as f:
            st = json.load(f)
        if not isinstance(st, dict):
            st = {}
    except (OSError, ValueError):
        st = {}
    st.setdefault('alarms', [])
    st.setdefault('sources', [])
    st.setdefault('gps', {'present': False})
    st.setdefault('events', [])
    age = time.time() - float(st.get('updated_epoch') or 0)
    st['known'] = bool(st.get('updated'))
    st['stale'] = st['known'] and age > STALE_SECONDS
    st['age'] = human_seconds(age) if st['known'] else ''
    if not st['known']:
        st['alarms'] = [{'level': 'yellow', 'code': 'no_watch',
                         'text': 'The time watch has not reported yet (it starts within a minute of being installed).'}]
        st['level'] = 'yellow'
    elif st['stale']:
        st['alarms'] = [{'level': 'yellow', 'code': 'stale',
                         'text': 'The time watch has not reported for %s; what is shown may be out of date.' % st['age']}] \
            + list(st['alarms'])
        st['level'] = st.get('level') or 'yellow'
    st['kind_label'] = KIND_LABEL.get(st.get('source_kind', 'none'), st.get('source_kind', ''))
    fb = st.get('fast_by')
    st['offset_text'] = ('%s %s' % (human_seconds(fb), 'fast' if fb > 0 else 'slow')) if isinstance(fb, (int, float)) else '?'
    st['error_text'] = human_seconds(st.get('est_error'))
    ppm = st.get('freq_ppm')
    st['drift_text'] = ('%.2f s a day (%.1f ppm %s)' % (abs(ppm) * 86400 / 1e6, abs(ppm), 'slow' if ppm < 0 else 'fast')
                        if isinstance(ppm, (int, float)) else '?')
    went_back = _went_back()
    if went_back:
        st['alarms'] = [went_back] + [a for a in st['alarms'] if a.get('code') not in ('no_watch', 'stale')]
        st['level'] = 'red'
        st['known'] = True
    pending = os.path.join(folder(), 'requests')
    try:
        st['pending'] = any(n.endswith('.json') for n in os.listdir(pending))
    except OSError:
        st['pending'] = False
    for s in st['sources']:
        s['offset_text'] = human_seconds(s.get('offset'))
        s['error_text'] = human_seconds(s.get('error'))
    return st


def _role_ok(need: str) -> bool:
    role = session.get('role')
    return role == 'admin' if need == 'admin' else role in ('admin', 'operator')


def _login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


def _back():
    return redirect(url_for('manager', tab='system') + '#timeCard')


@time_bp.route('/manager/time/<action>', methods=['POST'])
@_login_required
def time_action(action):
    if action not in ACTIONS:
        return _back()
    need, text = ACTIONS[action]
    if not _role_ok(need):
        flash('Only an admin can do that.' if need == 'admin' else 'Only an admin or operator can do that.', 'error')
        return _back()
    if action == 'accept' and request.form.get('checked') != '1':
        flash('Not done: first tick "I checked the time against WWV or a phone".', 'warning')
        return _back()
    req = {'action': action, 'by': session.get('username', ''),
           'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
    if action == 'set':
        if request.form.get('checked') != '1':
            flash('Not done: first tick "I checked this time against another clock".', 'warning')
            return _back()
        # 30 Oct 2026 : or a time typed by hand (from WWV or a trusted clock), sent as the instant the
        # admin pressed Set; the page turns it into milliseconds (UTC or this device's local time).
        how = 'hand' if request.form.get('typed_ms', '').strip() else 'device'
        try:
            device_ms = float(request.form.get('typed_ms' if how == 'hand' else 'device_ms', ''))
        except ValueError:
            device_ms = float('nan')
        if device_ms != device_ms:   # NaN: the page's script did not run
            flash("Not done: no time was sent (is JavaScript off, or the typed time not a real time?).", 'error')
            return _back()
        offset = device_ms / 1000.0 - time.time()
        if abs(offset) > SET_MAX_SECONDS:
            flash("Not done: that time is more than 20 years from the server's; check it.", 'error')
            return _back()
        if abs(offset) < SET_MIN_SECONDS:
            flash('Nothing to do: the server already matches that time (within 2 seconds).', 'info')
            return _back()
        req['offset'] = round(offset, 3)
        req['how'] = how
        req['made_epoch'] = round(time.time(), 3)
    folder_ = os.path.join(folder(), 'requests')
    os.makedirs(folder_, exist_ok=True)
    name = '%d-%s.json' % (int(time.time() * 1000), action)
    tmp = os.path.join(folder_, name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(req, f)
    os.replace(tmp, os.path.join(folder_, name))
    if action == 'set':
        _admin_clock_ok(time.time() + req['offset'])
    elif action == 'accept':
        _admin_clock_ok(0)
    flash(text, 'info')
    return _back()


@time_bp.route('/manager/time.json')
@_login_required
def time_json():
    st = status()
    return jsonify({k: st.get(k) for k in ('level', 'alarms', 'kind_label', 'offset_text', 'error_text', 'age', 'stale')})


@time_bp.app_template_global('time_card')
def time_card():
    try:
        return Markup(render_template('time/_card.html', t=status(), server_ms=int(time.time() * 1000),
                                      is_admin=session.get('role') == 'admin',
                                      is_staff=session.get('role') in ('admin', 'operator')))
    except Exception:
        current_app.logger.exception('could not draw the Kit clock card')
        return ''


@time_bp.app_template_global('time_banner')
def time_banner():
    """One line in the Manager banner when the clock needs attention (red or yellow)."""
    if not session.get('logged_in'):
        return ''
    try:
        st = status()
        # 31 Oct 2026: shown on every Manager tab, but only for the clock having gone back (every message would get the
        # wrong date); the other clock notes stay on the System tab's problems list and the Kit clock card.
        if not any(a.get('code') == 'went_back' for a in st.get('alarms') or []):
            return ''
        return Markup(render_template('time/_banner.html', t=st))
    except Exception:
        current_app.logger.exception('could not draw the time banner')
        return ''
