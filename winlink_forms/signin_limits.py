"""Sign-in time limits for shared computers (7 Nov 2026; the owner's design).

The question, asked once per computer at sign-in (the computer remembers the answer; any admin can change it):

    "Does the public or a served agency also use this computer to enter messages?"

  Yes (shared):  signed out after 15 minutes with no one using it, after a one-minute "Are you still there?".
  No (station):  stays signed in while it watches for messages; every 4 hours (one shift) the password is asked
                 again over the page, so nothing typed is lost.  No answer within 15 minutes: signed out.

Both numbers are settings on the Users tab.  On the public Wi-Fi networks the answer is always "yes".
"Using it" means a person: a mouse, a key, a touch, a page opened or a form sent.  The Waiting to Send tab refreshing
itself does not count, so a shared computer left watching is still signed out.
"""
import json
import os
import time

from flask import (Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for)
from markupsafe import Markup
from werkzeug.security import check_password_hash

signin_bp = Blueprint('signin', __name__)

COOKIE = 'kj6ttn_computer'
SHARED, STATION = 'shared', 'station'
DEFAULTS = {'shared_minutes': 15, 'station_hours': 4}
LIMITS = {'shared_minutes': (5, 240), 'station_hours': (1, 24)}
WARN_SECONDS = 60            # the "Are you still there?" countdown
REAUTH_GRACE = 15 * 60       # station: time to type the password before being signed out
PUBLIC_NETWORKS = ('shelter Wi-Fi', 'Calls + Info Wi-Fi')
QUESTION = 'Does the public or a served agency also use this computer to enter messages?'


def _path() -> str:
    d = os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager')
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, 'signin.json')


def settings() -> dict:
    out = dict(DEFAULTS)
    try:
        with open(_path(), encoding='utf-8') as f:
            saved = json.load(f)
        for k, (lo, hi) in LIMITS.items():
            if isinstance(saved.get(k), int) and lo <= saved[k] <= hi:
                out[k] = saved[k]
    except (OSError, ValueError, AttributeError):
        pass
    return out


def _save(d: dict) -> None:
    with open(_path() + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f)
    os.replace(_path() + '.tmp', _path())


def on_public_network() -> bool:
    try:
        import device_info
        ip = (request.headers.get('X-Real-IP') or request.remote_addr or '').strip()
        return device_info.network_of(ip) in PUBLIC_NETWORKS
    except Exception:
        return False


def computer_kind() -> str:
    """'shared', 'station', or '' when this computer hasn't been asked yet."""
    if on_public_network():
        return SHARED
    k = request.cookies.get(COOKIE, '')
    return k if k in (SHARED, STATION) else ''


def remember_kind(resp, kind: str):
    resp.set_cookie(COOKIE, kind, max_age=400 * 24 * 3600, httponly=True, samesite='Lax',
                    secure=current_app.config.get('SESSION_COOKIE_SECURE', True))
    return resp


def start(kind: str) -> None:
    """Called at sign-in."""
    now = int(time.time())
    session['computer'] = SHARED if (kind != STATION or on_public_network()) else STATION
    session['signed_in_at'] = now
    session['last_active'] = now


def _person_request() -> bool:
    """A person did something: opened a page or sent a form (a page refreshing itself doesn't count)."""
    if request.method == 'POST':
        return True
    mode = request.headers.get('Sec-Fetch-Mode')
    return mode is None or mode == 'navigate'


def deadlines() -> dict:
    s = settings()
    kind = session.get('computer') or SHARED
    if kind == STATION:
        due = int(session.get('signed_in_at') or 0) + s['station_hours'] * 3600
        return {'kind': STATION, 'reauth_at': due, 'out_at': due + REAUTH_GRACE, 'idle': 0}
    idle = s['shared_minutes'] * 60
    out = int(session.get('last_active') or 0) + idle + 15
    return {'kind': SHARED, 'idle': idle, 'out_at': out, 'reauth_at': out}


def _sign_out(why: str):
    session.clear()
    flash(why, 'info')
    if request.headers.get('Sec-Fetch-Mode', 'navigate') != 'navigate' and request.method == 'GET':
        return jsonify({'signed_out': True, 'why': why}), 401
    return redirect(url_for('login'))


EXEMPT = ('static', 'login', 'logout', 'signin.alive', 'signin.confirm', 'signin.when')


def check():
    """Runs before every request.  Returns a response when the sign-in has run out, else None."""
    if not session.get('logged_in') or request.endpoint in EXEMPT:
        return None
    if 'signed_in_at' not in session:                     # signed in before this was installed
        start(computer_kind() or SHARED)
        return None
    now = int(time.time())
    d = deadlines()
    if now > d['out_at']:
        if d['kind'] == STATION:
            return _sign_out('Signed out: the shift sign-in ran out and the password was not typed again.')
        return _sign_out('Signed out after %d minutes with no one using this computer.' % (d['idle'] // 60))
    if d['kind'] == SHARED and _person_request():
        session['last_active'] = now
    return None


# --- the page side --------------------------------------------------------------------------------

@signin_bp.app_template_global('signin_watch')
def signin_watch():
    """The small script on every Manager page that shows the warning or the password box."""
    if not session.get('logged_in'):
        return ''
    d = deadlines()
    return Markup(render_template('signin/_watch.html', d=d, warn=WARN_SECONDS, now=int(time.time()),
                                  user=session.get('username', '')))


@signin_bp.route('/manager/session/when')
def when():
    """When this sign-in really ends (27 Dec 2026).  A second, unused tab asks before it signs everyone out: the person
    may be busy in another tab.  Only asks; it never keeps a sign-in going."""
    if not session.get('logged_in'):
        return jsonify({'signed_out': True}), 401
    d = deadlines()
    resp = jsonify({'ok': True, 'out_at': d['out_at'], 'reauth_at': d['reauth_at'], 'idle': d['idle'], 'now': int(time.time())})
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@signin_bp.route('/manager/session/alive', methods=['POST'])
def alive():
    if not session.get('logged_in'):
        return jsonify({'signed_out': True}), 401
    if (session.get('computer') or SHARED) == SHARED:
        session['last_active'] = int(time.time())
    d = deadlines()
    return jsonify({'ok': True, 'out_at': d['out_at'], 'now': int(time.time())})


@signin_bp.route('/manager/session/confirm', methods=['POST'])
def confirm():
    """Station computer, end of a shift: the password again, without leaving the page."""
    if not session.get('logged_in'):
        return jsonify({'signed_out': True}), 401
    import manager_users
    user = manager_users.lookup(session.get('username', ''))
    if not user or not check_password_hash(user['password_hash'], request.form.get('password') or ''):
        return jsonify({'ok': False, 'why': 'That password is not right. Try again.'}), 403
    session['signed_in_at'] = int(time.time())
    current_app.logger.warning('shift sign-in renewed by %s', session.get('username', ''))
    d = deadlines()
    return jsonify({'ok': True, 'reauth_at': d['reauth_at'], 'now': int(time.time())})


# --- the Users tab card ---------------------------------------------------------------------------

@signin_bp.app_template_global('signin_card')
def signin_card():
    if session.get('role') != 'admin':
        return ''
    return Markup(render_template('signin/_card.html', s=settings(), kind=computer_kind(),
                                  public=on_public_network(), question=QUESTION, limits=LIMITS))


@signin_bp.route('/manager/signin-limits', methods=['POST'])
def save_limits():
    if session.get('role') != 'admin':
        flash('Only an admin can change the sign-in time limits.', 'error')
        return redirect(url_for('manager', tab='users'))
    new = settings()
    try:
        for k, (lo, hi) in LIMITS.items():
            v = int(request.form.get(k, new[k]))
            if not lo <= v <= hi:
                raise ValueError(k)
            new[k] = v
    except ValueError:
        flash('Shared computers: 5 to 240 minutes. Station computers: 1 to 24 hours.', 'error')
        return redirect(url_for('manager', tab='users') + '#signinCard')
    _save(new)
    flash('Sign-in time limits saved: %d minutes (shared), %d hours (station).'
          % (new['shared_minutes'], new['station_hours']), 'success')
    return redirect(url_for('manager', tab='users') + '#signinCard')


@signin_bp.route('/manager/this-computer', methods=['POST'])
def save_kind():
    if session.get('role') != 'admin':
        flash('Only an admin can change this.', 'error')
        return redirect(url_for('manager', tab='users'))
    kind = STATION if request.form.get('shared') == 'no' else SHARED
    if on_public_network():
        kind = SHARED
    session['computer'] = kind
    session['signed_in_at'] = session['last_active'] = int(time.time())
    flash('This computer: %s.' % ('the public or an agency also uses it' if kind == SHARED
                                  else 'only the station uses it'), 'success')
    return remember_kind(redirect(url_for('manager', tab='users') + '#signinCard'), kind)
