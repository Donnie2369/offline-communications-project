"""Protection on the Manager's buttons (24 Nov 2026, security read M5).

The risk: while someone is signed in, their browser sends the sign-in cookie with every request to the station.
A page they happen to open (another program on the same address, a crafted message shown in a list, a page on the
shelter Wi-Fi) could make the browser press a Manager button without them clicking it ("cross-site request
forgery").  The sign-in cookie was already SameSite=Lax, which stops other websites; this adds the two defences
the OWASP Cross-Site Request Forgery Prevention Cheat Sheet recommends, using the framework's own protection
(Flask-WTF's CSRFProtect) rather than a home-made one:

1. **A secret token in every form and every background request.**  Each sign-in gets a random token, kept in the
   sign-in (session).  Every POST form carries it as a hidden field (``{{ csrf_field() }}``, one Jinja function
   used in every template), and every background request sends it in an ``X-CSRFToken`` header (static/js/
   csrf.js, loaded on every page, reads it from ``<meta name="csrf-token">``).  A request from a signed-in
   browser without the right token is refused.  The token never expires during the sign-in
   (WTF_CSRF_TIME_LIMIT=None), so a kiosk or a form left open all afternoon still works.

2. **Where the request came from.**  Browsers say so: ``Sec-Fetch-Site`` ("same-origin", "same-site",
   "cross-site", "none") and ``Origin``.  A changing request marked cross-site, or whose Origin names another
   host, is refused, signed in or not.

Who is checked: the token is required whenever the request carries a sign-in (a Manager user, or a served-agency
sign-in).  The public pages (the message form, the agency sign-in, the welcome pop-up) also carry the token, but
it is not required from someone who is not signed in: the public Wi-Fi keeps plain http for old phones, where
the sign-in cookie (https only) cannot be kept, so a required token would refuse every message from those phones.
Someone who isn't signed in has nothing to be forged on their behalf; the Origin check still applies to them.

Not checked (EXEMPT, each with its reason): programs that are not browsers and prove who they are some other way.

A refused request never changes anything.  It gets a plain page ("This page was open too long or came from
somewhere else ...") with a Back button, and a line in the log; never a bare "400 Bad Request".  The public
message form is shown again with what the person typed, so nothing is lost.
"""

import json
import os
from typing import Dict, Optional
from urllib.parse import urlsplit

from flask import current_app, render_template, request, session
from flask_wtf.csrf import CSRFError, CSRFProtect, generate_csrf
from markupsafe import Markup

csrf = CSRFProtect()

# Endpoints that are not posted by a browser.  Each one proves who it is in its own way.
EXEMPT: Dict[str, str] = {
    'rri_batch.api_ack_batch': "the radio station's pickup agent (a program on the radio laptop): it sends a "
                               'bearer token, never a browser cookie',
}

CHANGING = ('POST', 'PUT', 'PATCH', 'DELETE')


def signed_in() -> bool:
    return bool(session.get('logged_in') or session.get('agency_user'))


def _host(value: str) -> str:
    try:
        return (urlsplit(value).hostname or '').lower()
    except ValueError:
        return ''


def _own_host() -> str:
    return (request.host or '').split(':')[0].strip('[]').lower()


def where_from_problem() -> Optional[str]:
    """Why the request's origin is refused, or None."""
    site = (request.headers.get('Sec-Fetch-Site') or '').lower()
    if site == 'cross-site':
        return 'sent from another website (Sec-Fetch-Site: cross-site)'
    origin = request.headers.get('Origin')
    if origin and origin != 'null':
        if _host(origin) != _own_host():
            return 'sent from another address (Origin %s)' % origin[:80]
    elif origin == 'null' and signed_in():
        return 'sent from a page with no address (Origin null)'
    return None


def csrf_field() -> Markup:
    """The hidden field every POST form carries: {{ csrf_field() }}."""
    return Markup('<input type="hidden" name="csrf_token" value="%s">' % generate_csrf())


def csrf_meta() -> Markup:
    """For background requests: <meta name="csrf-token">, read by static/js/csrf.js."""
    return Markup('<meta name="csrf-token" content="%s">' % generate_csrf())


def page_scripts() -> str:
    """For a Winlink form page, which is not one of our templates (27 Dec 2026): the code and csrf.js, so the page's
    own Save and Submit requests carry it.  Without this, every served agency form was refused."""
    from flask import url_for
    return '%s\n<script src="%s"></script>\n' % (csrf_meta(), url_for('static', filename='js/csrf.js'))


def without_token(content: str) -> str:
    """A form's saved answers (JSON) without the page's safety code: the form gathers every box, hidden ones too."""
    if 'csrf_token' not in (content or ''):
        return content
    try:
        data = json.loads(content)
    except ValueError:
        return content
    if not isinstance(data, dict) or 'csrf_token' not in data:
        return content
    del data['csrf_token']
    return json.dumps(data, indent=2, ensure_ascii=False)


def _refused(reason: str):
    current_app.logger.warning('refused a %s to %s: %s (signed in: %s, from %s)', request.method, request.path,
                               reason, 'yes' if signed_in() else 'no', request.remote_addr)
    typed = ''
    if request.endpoint == 'public_intake.send':           # keep what someone typed on the public form
        typed = (request.form.get('message_text') or request.form.get('message') or '')[:5000]
    return render_template('csrf_refused.html', reason=reason, typed=typed,
                           back=request.referrer if _host(request.referrer or '') == _own_host() else ''), 400


def init(app) -> None:
    app.config.setdefault('WTF_CSRF_TIME_LIMIT', None)     # valid for the whole sign-in
    app.config.setdefault('WTF_CSRF_SSL_STRICT', False)    # the Origin check below replaces the Referer rule
    app.config.setdefault('WTF_CSRF_CHECK_DEFAULT', False) # checked in guard() below, for signed-in requests
    app.config.setdefault('WTF_CSRF_HEADERS', ['X-CSRFToken', 'X-CSRF-Token'])
    csrf.init_app(app)
    # Off only for the older tests, which post bare forms (setup/tests/run-all.sh sets KJ6TTN_CSRF_CHECK=0, the
    # same way they turn off the https-only cookie).  Never in a real station: it says so loudly in the log.
    checking = os.environ.get('KJ6TTN_CSRF_CHECK', '1') != '0'
    if not checking:
        app.logger.warning('KJ6TTN_CSRF_CHECK=0: the Manager buttons are NOT protected (tests only)')
    app.jinja_env.globals['csrf_field'] = csrf_field
    app.jinja_env.globals['csrf_meta'] = csrf_meta

    @app.before_request
    def guard():
        if request.method not in CHANGING or request.endpoint in EXEMPT:
            return None
        if not checking:                                   # the older tests only (KJ6TTN_CSRF_CHECK=0)
            return None
        why = where_from_problem()
        if why:
            return _refused(why)
        if signed_in():
            request.environ['kj6ttn.csrf_reading'] = True     # the check sees the code; handlers never do (app.py)
            try:
                csrf.protect()
            except CSRFError as e:
                return _refused(e.description or 'the page\'s safety code was missing or out of date')
            finally:
                request.environ.pop('kj6ttn.csrf_reading', None)
        return None

    @app.errorhandler(CSRFError)
    def _csrf_error(e):
        return _refused(e.description or 'the page\'s safety code was missing')
