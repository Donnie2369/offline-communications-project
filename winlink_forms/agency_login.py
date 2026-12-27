"""Served-agency sign-in (2026-10-18 20:21).

Agency staff fill in Winlink forms (ICS-213 and the rest) from any network:
the shelter Wi-Fi, "Calls + Info", Ops, or the internet.  There is no
password.  They give their first and last name, choose their agency from a
list, and give an ID number.  That opens the forms list, the forms and their
Save/Submit, and nothing else: the Manager still needs the operator login.

Who filed each form is kept with it (the submission log beside the saved
file) and in the message log as an ``agency_saved`` line, so it shows on the
Manager and in the ICS-309.  Every sign-in is also written to
``<submissions>/manager/agency/signins.jsonl``.

The agency list is set on the Manager (Served Agency Messages tab).  A
sign-in lasts 12 hours (AGENCY_SIGNIN_HOURS), or until "Sign out".
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from flask import (Blueprint, current_app, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from markupsafe import Markup

import kit_kind  # 30 Oct 2026: public-only kit (AGENCY_FORMS=no)

agency_bp = Blueprint('agency', __name__)

HOURS = float(os.getenv('AGENCY_SIGNIN_HOURS', '12'))
DEFAULT_AGENCIES = [
    'American Red Cross',
    'City Emergency Operations Center (EOC)',
    'County Office of Emergency Services',
    'Fire Department',
    'Police / Sheriff',
    'Public Health',
    'Shelter staff',
    'Salvation Army',
    'CERT',
    'ARES / RACES',
    'ACS (Auxiliary Communications Service)',   # The owner, 22 Oct 2026
]
OTHER = 'Other'
# Pages that need a sign-in (or the operator login).
GATED = {'index', 'show_form', 'save_text_file', 'submit_form'}
NAME_OK = re.compile(r"^[^\x00-\x1f<>]{1,60}$")


def _folder() -> str:
    import manager_settings
    folder = os.path.join(manager_settings.data_folder(), 'agency')
    os.makedirs(folder, exist_ok=True)
    return folder


def agencies() -> List[str]:
    try:
        with open(os.path.join(_folder(), 'agencies.json'), encoding='utf-8') as f:
            items = json.load(f)
        items = [' '.join(str(a).split())[:80] for a in items if str(a).strip()]
        return items or list(DEFAULT_AGENCIES)
    except (OSError, ValueError, TypeError):
        return list(DEFAULT_AGENCIES)


def current() -> Optional[Dict]:
    """The signed-in agency person, or None (expired sign-ins count as none)."""
    who = session.get('agency_user')
    if not isinstance(who, dict):
        return None
    try:
        at = datetime.fromisoformat(who.get('at', ''))
    except ValueError:
        return None
    if datetime.now(timezone.utc) - at > timedelta(hours=HOURS):
        session.pop('agency_user', None)
        return None
    return who


def sender() -> Dict:
    """Who is filing: the agency person, or the operator signed in to the Manager."""
    who = current()
    if who:
        return {k: who.get(k, '') for k in ('first', 'last', 'agency', 'id')}
    if session.get('logged_in'):
        return {'operator': session.get('username', '') or 'operator'}
    return {}


def sender_text(s: Dict) -> str:
    if s.get('operator'):
        return 'operator %s' % s['operator']
    if not s:
        return 'unknown'
    return '%s %s (%s, ID %s)' % (s.get('first', ''), s.get('last', ''), s.get('agency', ''), s.get('id', ''))


def _safe_next(target: str) -> str:
    """Where to go after the sign-in: only a page of this program.  27 Dec 2026: the program lives under /forms, and
    request.path leaves that part out, so signing in from the menu went to the website's front page, not the forms."""
    if target and target.startswith('/') and not target.startswith('//') and '\\' not in target:
        root = (request.script_root or '').rstrip('/')
        if root and target != root and not target.startswith((root + '/', root + '?')):
            target = root + target
        return target
    return url_for('index')


# --- the gate -------------------------------------------------------------------

NOT_OFFERED = ('Served agency forms are not offered at this shelter. '
               'To let family know you are safe, use Send a message to family.')


@agency_bp.before_app_request
def _gate():
    if request.endpoint not in GATED and request.endpoint != 'agency.signin':
        return None
    if session.get('logged_in'):
        return None
    if not kit_kind.agency_forms():
        # 30 Oct 2026 : a public-only kit (setup: "Offer served agency forms here too?" no).
        if request.endpoint == 'save_text_file':
            return jsonify({'success': False, 'error': NOT_OFFERED}), 403
        if request.endpoint == 'submit_form':
            return NOT_OFFERED, 403
        return render_template('agency/not_offered.html', message=NOT_OFFERED), 403
    if request.endpoint not in GATED or current():
        return None
    if request.endpoint in ('save_text_file', 'submit_form'):
        # The page with the form stays as it is: nothing typed is lost.
        msg = ('NOT SAVED: your served-agency sign-in has run out. Open %s in a new tab, sign in, '
               'then come back here and press Submit (or Save) again.' % url_for('agency.signin', _external=False))
        if request.endpoint == 'save_text_file':
            return jsonify({'success': False, 'error': msg}), 401
        return msg, 401
    return redirect(url_for('agency.signin', next=request.full_path if request.query_string else request.path))


# --- pages ----------------------------------------------------------------------

@agency_bp.route('/agency/signin', methods=['GET', 'POST'])
def signin():
    names = agencies()
    data = {'first': '', 'last': '', 'agency': '', 'other': '', 'id': ''}
    errors = []
    nxt = _safe_next(request.values.get('next', ''))
    if request.method == 'POST':
        data = {k: ' '.join((request.form.get(k) or '').split()) for k in data}
        if not data['first'] or not NAME_OK.match(data['first']):
            errors.append('First name')
        if not data['last'] or not NAME_OK.match(data['last']):
            errors.append('Last name')
        agency = data['agency']
        if agency == OTHER:
            agency = data['other']
        elif agency not in names:
            agency = ''
        if not agency or not NAME_OK.match(agency):
            errors.append('Agency')
        if not data['id'] or not NAME_OK.match(data['id']):
            errors.append('ID number')
        if not errors:
            who = {'first': data['first'][:40], 'last': data['last'][:40], 'agency': agency[:80],
                   'id': data['id'][:30], 'at': datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
            session['agency_user'] = who
            try:
                with open(os.path.join(_folder(), 'signins.jsonl'), 'a', encoding='utf-8') as f:
                    f.write(json.dumps(dict(who, ip=request.headers.get('X-Real-IP') or request.remote_addr or '',
                                            event='signin'), ensure_ascii=False) + '\n')
            except OSError:
                current_app.logger.exception('could not record a served-agency sign-in')
            return redirect(nxt)
    return render_template('agency/signin.html', data=data, errors=errors, agencies=names, other=OTHER,
                           next=nxt, hours=int(HOURS)), (400 if errors else 200)


@agency_bp.route('/agency/signout')
def signout():
    who = session.pop('agency_user', None)
    if who:
        try:
            with open(os.path.join(_folder(), 'signins.jsonl'), 'a', encoding='utf-8') as f:
                f.write(json.dumps(dict(who, at=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                                        event='signout'), ensure_ascii=False) + '\n')
        except OSError:
            pass
    flash('Signed out.', 'success')
    return redirect(url_for('agency.signin'))


@agency_bp.app_template_global('agency_bar')
def agency_bar():
    """'Signed in as …  Sign out' for the top of the forms list."""
    who = current()
    if not who:
        return ''
    mail_on, mail_new = False, 0
    try:                                 # 2 Dec 2026 (R&D): the agency's mail, once an admin turns it on
        import agency_mail
        mail_on = agency_mail.agency_reading_on()
        mail_new = agency_mail.unread_count(who) if mail_on else 0
    except Exception:
        current_app.logger.exception('could not count agency mail')
    return Markup(render_template('agency/_bar.html', who=who, mail_on=mail_on, mail_new=mail_new))


# --- the Manager: the agency list -------------------------------------------------

@agency_bp.app_template_global('agency_card')
def agency_card():
    try:
        recent = []
        path = os.path.join(_folder(), 'signins.jsonl')
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                lines = f.readlines()[-200:]
            for line in reversed(lines):
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get('event') == 'signin':
                    recent.append(e)
                if len(recent) >= 15:
                    break
        return Markup(render_template('agency/_card.html', agencies=agencies(), recent=recent, hours=int(HOURS)))
    except Exception:
        current_app.logger.exception('could not draw the served-agency sign-in card')
        return ''


@agency_bp.route('/manager/agency/list', methods=['POST'])
def save_list():
    if not session.get('logged_in') or session.get('role') != 'admin':
        flash('Only an admin can change the agency list.', 'error')
        return redirect(url_for('manager', tab='users'))
    items = []
    for line in (request.form.get('agencies') or '').splitlines():
        line = ' '.join(line.split())[:80]
        if line and line != OTHER and line not in items:
            items.append(line)
    tmp = os.path.join(_folder(), 'agencies.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(items or DEFAULT_AGENCIES, f, indent=2, ensure_ascii=False)
    os.replace(tmp, os.path.join(_folder(), 'agencies.json'))
    flash('Agency list saved (%d agencies, plus "Other").' % len(items or DEFAULT_AGENCIES), 'success')
    return redirect(url_for('manager', tab='users'))
