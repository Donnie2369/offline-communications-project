"""Pat behind the Manager login (2026-10-18 21:55).

Pat has no login of its own, and nginx passed https://kj6ttn.com/pat/ straight
to it, so anyone on the internet could read the Winlink mailbox and send as
KJ6TTN.  Now nginx asks this app first (auth_request to /forms/auth/pat) and
only lets the page through for someone signed in to the Manager.

The Manager's own login cookie belongs to /forms, so the browser never sends it
to /pat/.  Signing in (and opening the Manager) also sets a small signed "Pat
pass" cookie for /pat/ only.  It names the account and lasts 12 hours; Sign out
removes it, and an account turned off or removed on the Users tab is refused
at once.  Without a valid pass, /pat/ goes to the Manager login and back.
"""

import os

from flask import Blueprint, current_app, redirect, request, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

pat_access_bp = Blueprint('pat_access', __name__)

COOKIE = 'kj6ttn_pat'
PATH = '/pat/'
HOURS = 12
SALT = 'kj6ttn-pat-access-2026-10-18'


def _signer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.secret_key, salt=SALT)


def _set(response):
    response.set_cookie(COOKIE, _signer().dumps({'u': session.get('username', '')}), max_age=HOURS * 3600,
                        path=PATH, httponly=True, samesite='Lax',
                        secure=os.getenv('SESSION_COOKIE_SECURE', '1') != '0')   # https only (2026-10-19)
    return response


def check(token: str) -> str:
    """The account a pass belongs to, if it is valid and that account may still sign in; else ''."""
    if not token:
        return ''
    try:
        data = _signer().loads(token, max_age=HOURS * 3600)
    except (BadSignature, SignatureExpired):
        return ''
    username = (data or {}).get('u', '') if isinstance(data, dict) else ''
    if not username:
        return ''
    import manager_users
    return username if manager_users.lookup(username) else ''


@pat_access_bp.route('/auth/pat')
def auth():
    """Asked by nginx before every /pat/ request: 204 lets it through, 401 sends it to the login."""
    who = check(request.cookies.get(COOKIE, ''))
    return ('', 204, {'X-Pat-User': who}) if who else ('', 401)


@pat_access_bp.before_app_request
def _already_signed_in():
    # Sent to the login from /pat/ while already signed in to the Manager: straight back, with a pass.
    if request.endpoint == 'login' and request.method == 'GET' and session.get('logged_in') \
            and (request.args.get('next') or '').startswith(PATH):
        return _set(redirect(PATH))
    return None


@pat_access_bp.after_app_request
def _pass(response):
    endpoint = request.endpoint or ''
    if endpoint == 'logout':
        response.delete_cookie(COOKIE, path=PATH)
    elif endpoint in ('login', 'manager') and session.get('logged_in'):
        _set(response)
    return response
