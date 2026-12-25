"""Manager users (2026-10-18 21:40): a Users tab listing everyone who can
sign in to the Manager, with their user name, name, call sign, role and when
their password was last set.  First pass, to look at together.

* Everyone signed in to the Manager sees the whole list.
* An admin adds people, sets or resets anyone's password, changes their
  details or role, turns an account off or on, and removes it.
* Anyone can change their own password (they type the old one first).
* Passwords are kept only as hashes, as before, so nobody (the project team included)
  can read one back: the list shows when each was set and by whom.  A
  forgotten password is reset by an admin, who types the new one.
* The two accounts set in winlink_forms/.env (admin and operator) are listed as
  "built in".  Their password can be changed here; the new one is stored here
  and takes the place of the .env one.  If that is ever forgotten, deleting
  ``<submissions>/manager/users/users.json`` brings back the .env passwords.
* The last admin able to sign in cannot be turned off, demoted or removed.
* An account turned off or removed is signed out at its next click.
* Every change is written to ``users/changes.jsonl`` (who, what, when; never a
  password) and the last 20 show at the bottom of the tab.
"""

import fcntl
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Dict, List, Optional

from flask import (Blueprint, current_app, flash, redirect, render_template, request,
                   session, url_for)
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

users_bp = Blueprint('users', __name__)

ROLES = ('admin', 'operator')
ROLE_TEXT = {'admin': 'Admin (everything)', 'operator': 'Operator (messages, no settings)'}
NAME_OK = re.compile(r'^[A-Za-z0-9._-]{2,32}$')
MIN_LENGTH = 8
BUILTIN: Dict[str, Dict] = {}     # set by app.py: the accounts from .env


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def _ts() -> float:
    """A precise time, for 'signed in before the password was reset?' (17 Nov 2026)."""
    import time
    return round(time.time(), 6)


def _folder() -> str:
    import manager_settings
    folder = os.path.join(manager_settings.data_folder(), 'users')
    os.makedirs(folder, exist_ok=True)
    return folder


def _path() -> str:
    return os.path.join(_folder(), 'users.json')


def _load() -> Dict[str, Dict]:
    try:
        with open(_path(), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: Dict[str, Dict]) -> None:
    tmp = _path() + '.%d.tmp' % os.getpid()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, _path())


@contextmanager
def _locked():
    with open(os.path.join(_folder(), '.lock'), 'a') as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _note(action: str, who: str, **detail) -> None:
    try:
        with open(os.path.join(_folder(), 'changes.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict(at=_now(), by=session.get('username', ''), action=action, user=who, **detail),
                               ensure_ascii=False) + '\n')
    except OSError:
        current_app.logger.exception('could not record a user change')


# --- who can sign in ---------------------------------------------------------------

def accounts() -> Dict[str, Dict]:
    """Every account: the .env ones (with any changes made here) and the ones added here."""
    stored = _load()
    out = {}
    for name, acc in BUILTIN.items():
        extra = stored.get(name) or {}
        out[name] = dict(acc, **{k: v for k, v in extra.items() if k != 'role'}, builtin=True, role=acc['role'])
    for name, acc in stored.items():
        if name not in out and isinstance(acc, dict) and acc.get('password_hash') and not acc.get('removed'):
            out[name] = dict(acc, username=name, builtin=False)
    return out


def canonical(username: str) -> str:
    """The account name as stored, matched without regard to upper/lower case (street fair 2026-10-24:
    phones capitalise the first letter of the user-name box).  '' if there is no such account, or if two
    accounts differ only by case (then only the exact spelling signs in)."""
    username = str(username or '').strip()
    acc = accounts()
    if username in acc:
        return username
    same = [n for n in acc if n.lower() == username.lower()]
    return same[0] if len(same) == 1 else ''


def lookup(username: str) -> Optional[Dict]:
    """The account to check a password against at sign-in, or None (unknown or turned off).
    User names match regardless of case; passwords still must match exactly."""
    acc = accounts().get(canonical(username))
    if not acc or acc.get('disabled'):
        return None
    return acc


def note_login(username: str) -> str:
    """Record a sign-in.  Returns a one-time notice if the password was reset since (17 Nov 2026)."""
    notice = ''
    try:
        with _locked():
            data = _load()
            entry = data.setdefault(username, {})
            entry['last_login'] = _now()
            reset = entry.pop('reset_notice', None)
            if isinstance(reset, dict):
                who = (' by ' + reset['by']) if reset.get('by') else ''
                notice = 'Your password was reset %s%s on %s. If that was not expected, tell another admin.' % (
                    reset.get('how', ''), who, (reset.get('at') or '').replace('T', ' ').replace('Z', ' UTC'))
            _save(data)
    except OSError:
        current_app.logger.exception('could not record a sign-in')
    try:
        session['pw_gen'] = int((_load().get(username) or {}).get('pw_gen') or 0)
    except (OSError, ValueError):
        session['pw_gen'] = 0
    return ' '.join(notice.split())


NSF_FOLDER = 'Admin Only - Not Shelter Friendly'


def can_open_nsf(username: str) -> bool:
    """May this person open the "Admin Only - Not Shelter Friendly" File Browser folder?  (2026-10-29,
    note 28): admins always; an operator only when an admin ticked it for them (off by default)."""
    a = accounts().get(username) or {}
    if a.get('disabled'):
        return False
    return a.get('role') == 'admin' or bool(a.get('nsf'))


def _admins_left(acc: Dict[str, Dict], without: str = '') -> int:
    return len([a for n, a in acc.items() if n != without and a['role'] == 'admin' and not a.get('disabled')])


@users_bp.before_app_request
def _still_allowed():
    """An account turned off or removed is signed out at its next click."""
    if not session.get('logged_in') or not session.get('username'):
        return None
    if request.endpoint in ('static', 'login', 'logout'):
        return None
    acc = accounts().get(session['username'])
    gone = acc is None and (_load().get(session['username']) or {}).get('removed')
    if gone or (acc is not None and acc.get('disabled')):
        session.clear()
        flash('Your Manager account was disabled or deleted. Ask an admin.', 'warning')
        return redirect(url_for('login'))
    # 17 Nov 2026: the password was reset after this sign-in (by another admin, a recovery code or
    # sudo reset-admin at the server): sign out here too.
    if acc is not None and int(acc.get('pw_gen') or 0) != int(session.get('pw_gen') or 0):
        session.clear()
        flash('Your Manager password was changed, so you were signed out. Sign in with the new password.', 'warning')
        return redirect(url_for('login'))
    if acc is not None and acc['role'] != session.get('role'):
        session['role'] = acc['role']
    return None


# --- the tab ----------------------------------------------------------------------

@users_bp.app_template_global('users_tab')
def users_tab():
    try:
        acc = accounts()
        rows = []
        for name in sorted(acc, key=lambda n: (acc[n]['role'] != 'admin', n.lower())):
            a = acc[name]
            rows.append({'username': name, 'name': a.get('name', ''), 'call': a.get('call', ''),
                         'role': a['role'], 'builtin': a.get('builtin', False), 'disabled': a.get('disabled', False),
                         'note': a.get('note', ''), 'pw_set': a.get('pw_set', ''), 'pw_by': a.get('pw_by', ''),
                         'created': a.get('created', ''), 'created_by': a.get('created_by', ''),
                         'last_login': a.get('last_login', ''), 'nsf': a['role'] == 'admin' or bool(a.get('nsf'))})
        changes = []
        try:
            with open(os.path.join(_folder(), 'changes.jsonl'), encoding='utf-8') as f:
                lines = f.readlines()[-20:]
            for line in reversed(lines):
                try:
                    changes.append(json.loads(line))
                except ValueError:
                    pass
        except OSError:
            pass
        return Markup(render_template('users/_tab.html', rows=rows, changes=changes, roles=ROLES, recovery=recovery_state(),
                                      role_text=ROLE_TEXT, min_length=MIN_LENGTH,
                                      is_admin=session.get('role') == 'admin', me=session.get('username', '')))
    except Exception:
        current_app.logger.exception('could not draw the Users tab')
        return Markup('<div class="alert alert-danger">The user list could not be read.</div>')


def _back():
    return redirect(url_for('manager', tab='users'))


def _signed_in() -> bool:
    return bool(session.get('logged_in'))


def _admin() -> bool:
    return _signed_in() and session.get('role') == 'admin'


def _clean(text: str, n: int) -> str:
    return ' '.join((text or '').split())[:n].replace('<', '').replace('>', '')


def _password_problem(pw: str, again: str) -> str:
    if len(pw) < MIN_LENGTH:
        return 'The password must be at least %d characters.' % MIN_LENGTH
    if pw != again:
        return 'The two passwords do not match.'
    return ''


@users_bp.route('/manager/users/add', methods=['POST'])
def add():
    if not _admin():
        flash('Only an admin can add people.', 'error')
        return _back() if _signed_in() else redirect(url_for('login'))
    username = (request.form.get('username') or '').strip()
    role = request.form.get('role', '')
    if not NAME_OK.match(username):
        flash('User name: 2 to 32 letters, numbers, dot, dash or underscore, no spaces.', 'error')
        return _back()
    if role not in ROLES:
        flash('Choose a role.', 'error')
        return _back()
    problem = _password_problem(request.form.get('password') or '', request.form.get('password2') or '')
    if problem:
        flash(problem, 'error')
        return _back()
    with _locked():
        if username in accounts() or username.lower() in {n.lower() for n in accounts()}:
            flash('There is already an account called %s.' % username, 'error')
            return _back()
        data = _load()
        data[username] = {'role': role, 'name': _clean(request.form.get('name'), 60),
                          'call': _clean(request.form.get('call'), 12).upper(),
                          'note': _clean(request.form.get('note'), 120),
                          'nsf': role != 'admin' and request.form.get('nsf') == 'on',     # note 28: off unless ticked
                          'password_hash': generate_password_hash(request.form['password']),
                          'created': _now(), 'created_by': session.get('username', ''),
                          'pw_set': _now(), 'pw_by': session.get('username', '')}
        _save(data)
    _note('added', username, role=role)
    flash('%s added as %s. Give them the password you typed.' % (username, role), 'success')
    return _back()


@users_bp.route('/manager/users/<username>/password', methods=['POST'])
def set_password(username):
    if not _signed_in():
        return redirect(url_for('login'))
    me = session.get('username', '')
    own = username == me
    if not own and not _admin():
        flash('Only an admin can set someone else\'s password.', 'error')
        return _back()
    acc = accounts().get(username)
    if acc is None:
        flash('No such account.', 'error')
        return _back()
    # 17 Nov 2026: changing your own password always needs the current one, admins included.
    if own and not check_password_hash(acc['password_hash'], request.form.get('current') or ''):
        flash('Your current password was not right; nothing changed.', 'error')
        return _back()
    problem = _password_problem(request.form.get('password') or '', request.form.get('password2') or '')
    if problem:
        flash(problem, 'error')
        return _back()
    with _locked():
        data = _load()
        entry = data.setdefault(username, {})
        entry.update(password_hash=generate_password_hash(request.form['password']), pw_set=_now(), pw_by=me)
        if not own:
            # 17 Nov 2026: a reset by someone else signs that person out everywhere and tells them who did it.
            entry['signout_after'] = _now()
            entry['pw_gen'] = int(entry.get('pw_gen') or 0) + 1
            entry['reset_notice'] = {'by': me, 'at': _now(), 'how': 'by an admin on the Users tab'}
        _save(data)
    _note('password set', username)
    flash('Password for %s changed.%s' % (username, '' if own else ' Give them the new password.'), 'success')
    return _back()


@users_bp.route('/manager/users/<username>/details', methods=['POST'])
def details(username):
    if not _admin():
        flash('Only an admin can change accounts.', 'error')
        return _back() if _signed_in() else redirect(url_for('login'))
    acc = accounts()
    if username not in acc:
        flash('No such account.', 'error')
        return _back()
    role = request.form.get('role', acc[username]['role'])
    if acc[username].get('builtin'):
        role = acc[username]['role']
    if role not in ROLES:
        role = acc[username]['role']
    if acc[username]['role'] == 'admin' and role != 'admin' and _admins_left(acc, without=username) == 0:
        flash('%s is the last admin, so it stays an admin.' % username, 'error')
        return _back()
    with _locked():
        data = _load()
        entry = data.setdefault(username, {})
        entry.update(name=_clean(request.form.get('name'), 60), call=_clean(request.form.get('call'), 12).upper(),
                     note=_clean(request.form.get('note'), 120))
        if not acc[username].get('builtin'):
            entry['role'] = role
        nsf_before = bool(entry.get('nsf'))
        entry['nsf'] = role != 'admin' and request.form.get('nsf') == 'on'
        _save(data)
    _note('details changed', username, role=role)
    if bool(entry['nsf']) != nsf_before:
        _note('Not Shelter Friendly folder ' + ('allowed' if entry['nsf'] else 'taken away'), username)
    flash('%s saved.' % username, 'success')
    return _back()


@users_bp.route('/manager/users/<username>/<action>', methods=['POST'])
def switch(username, action):
    if action not in ('disable', 'enable', 'remove'):
        return _back()
    if not _admin():
        flash('Only an admin can change accounts.', 'error')
        return _back() if _signed_in() else redirect(url_for('login'))
    acc = accounts()
    if username not in acc:
        flash('No such account.', 'error')
        return _back()
    if action in ('disable', 'remove') and acc[username]['role'] == 'admin' and not acc[username].get('disabled') \
            and _admins_left(acc, without=username) == 0:
        flash('%s is the last admin able to sign in, so it cannot be disabled or deleted.' % username, 'error')
        return _back()
    if action == 'remove' and acc[username].get('builtin'):
        flash('%s is built in (set in .env); it can be disabled but not deleted.' % username, 'error')
        return _back()
    with _locked():
        data = _load()
        if action == 'remove':
            # Kept as a marker so anyone still signed in as it is signed out.
            data[username] = {'removed': True, 'removed_at': _now(), 'removed_by': session.get('username', '')}
        else:
            data.setdefault(username, {})['disabled'] = action == 'disable'
        _save(data)
    _note({'disable': 'disabled', 'enable': 'enabled', 'remove': 'deleted'}[action], username)
    flash('%s %s.' % (username, {'disable': 'disabled: it can no longer sign in', 'enable': 'enabled',
                                 'remove': 'deleted'}[action]), 'success')
    return _back()


# --- recovery code (17 Nov 2026) ----------------------------------------------------------
#
# For when every admin password is lost.  One code per station, kept only as a hash in
# users/recovery.json.  An admin makes it on the Users tab (shown once); "Forgot password?"
# on the sign-in page takes it with a new password for an admin account.  Wrong tries are
# limited, and a used code is replaced by a new one, shown once.  The other way back in is
# "sudo reset-admin" at the server itself.

RECOVERY_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'    # no 0/O or 1/I, easy to copy from paper
RECOVERY_TRIES = 5                                        # wrong tries allowed per hour, per address
RECOVERY_TRIES_ALL = 50                                   # and from everyone together (the code has about 80 bits)
RECOVERY_WINDOW = 3600


def _recovery_path() -> str:
    return os.path.join(_folder(), 'recovery.json')


def _recovery_load() -> Dict:
    try:
        with open(_recovery_path(), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _recovery_save(data: Dict) -> None:
    tmp = _recovery_path() + '.%d.tmp' % os.getpid()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, _recovery_path())


def _client_address() -> str:
    """The address a try came from (nginx passes the real one on), shortened to a fingerprint."""
    import hashlib
    raw = (request.headers.get('X-Real-IP') or request.headers.get('X-Forwarded-For', '').split(',')[0]
           or request.remote_addr or '').strip()
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def _new_code() -> str:
    import secrets
    raw = ''.join(secrets.choice(RECOVERY_ALPHABET) for _ in range(16))
    return '-'.join(raw[i:i + 4] for i in range(0, 16, 4))


def _tidy_code(code: str) -> str:
    return re.sub(r'[^A-Z0-9]', '', (code or '').upper())


def recovery_state() -> Dict:
    """For the Users tab: when the code was made and by whom (never the code)."""
    d = _recovery_load()
    if not d.get('hash'):
        return {'made': '', 'by': ''}
    return {'made': (d.get('made') or '').replace('T', ' ').replace('Z', ' UTC'), 'by': d.get('by', '')}


def make_recovery_code(by: str) -> str:
    """A new code (the old one stops working).  Returned once; only its hash is kept."""
    code = _new_code()
    with _locked():
        d = _recovery_load()
        d.update(hash=generate_password_hash(_tidy_code(code)), made=_now(), by=by, tries=[])
        _recovery_save(d)
    return code


@users_bp.route('/manager/users/recovery', methods=['POST'])
def recovery_make():
    if not _admin():
        flash('Only an admin can make a recovery code.', 'error')
        return _back() if _signed_in() else redirect(url_for('login'))
    code = make_recovery_code(session.get('username', ''))
    _note('recovery code made', session.get('username', ''))
    return _no_store(render_template('users/recovery_code.html', code=code, after_reset=False))


@users_bp.route('/forgot', methods=['GET', 'POST'])
def forgot():
    """Forgot password?  An admin account gets a new password with the station's recovery code."""
    if request.method == 'GET':
        return render_template('users/forgot.html', has_code=bool(_recovery_load().get('hash')))
    import time as _time
    username = canonical(request.form.get('username') or '')
    code = _tidy_code(request.form.get('code') or '')
    problem = _password_problem(request.form.get('password') or '', request.form.get('password2') or '')
    with _locked():
        d = _recovery_load()
        now = int(_time.time())
        who = _client_address()
        tries = [t for t in d.get('tries', []) if isinstance(t, list) and len(t) == 2 and isinstance(t[0], int)
                 and now - t[0] < RECOVERY_WINDOW]
        mine = [t for t in tries if t[1] == who]
        if len(mine) >= RECOVERY_TRIES or len(tries) >= RECOVERY_TRIES_ALL:
            flash('Too many wrong tries. Wait an hour and try again, or use sudo reset-admin at the server.', 'error')
            return render_template('users/forgot.html', has_code=True)
        acc = accounts().get(username) if username else None
        good = bool(d.get('hash')) and check_password_hash(d['hash'], code)
        if not good or not acc or acc['role'] != 'admin' or acc.get('disabled'):
            if d.get('hash'):
                tries.append([now, who])
                d['tries'] = tries[-200:]
                _recovery_save(d)
            flash('That recovery code and admin user name do not match. Nothing changed.', 'error')
            return render_template('users/forgot.html', has_code=bool(d.get('hash')))
        if problem:
            flash(problem, 'error')
            return render_template('users/forgot.html', has_code=True)
        data = _load()
        entry = data.setdefault(username, {})
        entry.update(password_hash=generate_password_hash(request.form['password']), pw_set=_now(),
                     pw_by='recovery code', signout_after=_now(), pw_gen=int(entry.get('pw_gen') or 0) + 1,
                     reset_notice={'by': '', 'at': _now(), 'how': 'with the recovery code'})
        _save(data)
        new = _new_code()
        d.update(hash=generate_password_hash(_tidy_code(new)), made=_now(), by='(after a reset)', tries=[])
        _recovery_save(d)
    try:
        with open(os.path.join(_folder(), 'changes.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict(at=_now(), by='recovery code', action='password reset with the recovery code',
                                    user=username)) + '\n')
    except OSError:
        current_app.logger.exception('could not record a recovery reset')
    return _no_store(render_template('users/recovery_code.html', code=new, after_reset=True, username=username))


def _no_store(html):
    """The code is shown once: the browser must not keep the page (the back button on a shared computer)."""
    from flask import make_response
    r = make_response(html)
    r.headers['Cache-Control'] = 'no-store'
    r.headers['Pragma'] = 'no-cache'
    return r
