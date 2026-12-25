"""A copied card asks for its own join code (8 Nov 2026, the owner's decision).

When the project hub tells a station it is a copy (the same serial on two machines: it made its own serial, "copied
card", see hub_client.renew_install), its Manager says so plainly, on the Hub card and in a line at the top of the pages
for admins:  "This station is a copy of <parent>.  It needs its own sign-up so it can take updates and be reached on its
own."  A short form (name, email, call sign, affiliation, group, state, news tick) starts with the parent's affiliation
and group, never the parent's name or email.  "Request a join code" sends a sign-up request to the hub tied to this
station's own serial: it waits for the project team's approval and the code is emailed to the address typed in.  With
no internet it is saved here and goes with the next check-in or report.

Then "I have my join code": the admin types the code (the letters show as typed) and the station joins as its own hub
station: a new station key; it keeps its serial and its parent record.  The old shared key and state are set aside
(kept, not deleted), like the Leave button does, and so is the contact copied from the other station.

File (in the Manager's data folder, hub/): copy_signup.json, the request and where it is on the hub:
  state: waiting_to_send / waiting (for approval) / approved (code emailed) / joined / declined / already (another
  request for that email is open) / refused / gone (details deleted on the hub).
"""

import json
import os
import time
from typing import Dict, Optional

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

import hub_client

copy_bp = Blueprint('copy_station', __name__)

STATE_TEXT = {
    'waiting_to_send': 'saved here; it goes to the project team at the next check-in (when the server has internet)',
    'waiting': 'sent; waiting for the project team to approve it',
    'approved': 'approved: the join code was emailed',
    'joined': 'done: this station joined as its own station',
    'declined': 'declined by the project team',
    'already': 'the hub already has an open request for that email: wait for its code, or use another email',
    'refused': 'not taken by the hub',
    'gone': 'the details were deleted on the hub: send a new request',
}
OPEN = ('waiting', 'approved')          # asked about with each check-in until it is done


def _path() -> str:
    return os.path.join(hub_client.folder(), 'copy_signup.json')


def load() -> Dict:
    try:
        with open(_path(), encoding='utf-8') as f:
            r = json.load(f)
            return r if isinstance(r, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(r: Dict) -> None:
    fd = os.open(_path() + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(r, f, indent=1)
    os.replace(_path() + '.tmp', _path())


def is_copy(info: Optional[Dict] = None) -> bool:
    """The hub told this station it is a copy, and it has not joined as its own station yet."""
    info = info or hub_client.install_info()
    return bool(info.get('copied_from')) and not info.get('own_join_at')


def needs_signup(info: Optional[Dict] = None) -> bool:
    """24 Dec 2026: a copy (above), or a station made from another one (install stick, a share) that hasn't joined.
    Both ask for a join code on the Hub card itself (the request waits on the station until it has internet)."""
    info = info or hub_client.install_info()
    return is_copy(info) or (bool(info.get('parent')) and not hub_client.joined() and not info.get('own_join_at'))


def parent() -> Dict:
    """Who this station was copied from: the serial, and the station name when it still shares that station's key."""
    info = hub_client.install_info()
    st = hub_client.state()
    return {'serial': info.get('copied_from') or info.get('parent') or '',
            'name': (st.get('name') or '') if hub_client.joined() else ''}


def start_values() -> Dict:
    """What the form starts with: the request already typed, or the parent's affiliation and group only."""
    r = load()
    if r.get('email'):
        return r
    c = hub_client.contact()                       # copied from the other station with the card: never its name or email
    pc = hub_client.state().get('parent_contact') if isinstance(hub_client.state().get('parent_contact'), dict) else {}
    out = {}
    if c.get('affiliation') in hub_client.AFFILIATIONS:
        out['affiliation'] = c['affiliation']
        if c['affiliation'] == 'Other':
            out['other'] = c.get('other') or ''
    elif pc.get('affiliation'):
        aff = pc['affiliation']
        if aff.startswith('Other: '):
            out.update(affiliation='Other', other=aff[7:87])
        elif aff in hub_client.AFFILIATIONS:
            out['affiliation'] = aff
    out['group'] = c.get('group') or pc.get('group') or ''
    return out                                     # affiliation and group only: the state, news tick and the rest are typed


def _payload(r: Dict) -> Dict:
    return {'ref': r['ref'], 'install_id': r.get('install_id', ''), 'parent': r.get('parent', ''), 'name': r.get('name', ''),
            'email': r.get('email', ''), 'call': r.get('call', ''), 'affiliation': r.get('affiliation', ''),
            'affiliation_other': r.get('other', ''), 'group': r.get('group', ''), 'state': r.get('state', ''),
            'news': bool(r.get('news')), 'channel': r.get('channel') or hub_client.channel()}


def _auth() -> str:
    if hub_client.joined():
        st = hub_client.state()
        return 'Station %s:%s' % (st.get('station_id'), hub_client._key())
    return 'Install %s:%s' % (hub_client.install_info()['install_id'], hub_client._install_key())


def send_now(r: Dict) -> bool:
    """Send the request at once.  True when the hub took it; with no internet it stays saved for the next check-in."""
    try:
        ans = hub_client._post('/api/v1/signup-request', _payload(r), _auth())
        _take(r, ans.get('signup_request'))
    except RuntimeError as e:
        r.update(last_try=hub_client._now(), last_error=str(e)[:200])
        if '(400' in str(e) or '(403' in str(e):
            r['state'] = 'refused'
    _save(r)
    return r.get('state') not in ('waiting_to_send', 'refused')


def _take(r: Dict, a) -> None:
    if not isinstance(a, dict) or a.get('ref') != r.get('ref') or a.get('state') not in STATE_TEXT:
        return
    if r.get('state') == 'joined':
        return
    r['state'] = a['state']
    r['last_error'] = ' '.join(str(x) for x in (a.get('errors') or []))[:300]
    r.setdefault('sent_at', hub_client._now())
    r['checked_at'] = hub_client._now()


def body_extra() -> Dict:
    """What the next check-in or report carries: the request (not sent yet), or a question about where it is."""
    r = load()
    if not r.get('ref') or r.get('install_id') != hub_client.install_info().get('install_id'):
        return {}
    if r.get('state') == 'waiting_to_send':
        return {'signup_request': _payload(r)}
    if r.get('state') in OPEN:
        return {'signup_check': {'ref': r['ref']}}
    return {}


def apply_answer(ans: Dict) -> str:
    """The hub's answer to a check-in or report.  Returns a few words for the check-in result, or ''."""
    r = load()
    a = ans.get('signup_request') if isinstance(ans, dict) else None
    if not r.get('ref') or not isinstance(a, dict) or a.get('ref') != r.get('ref'):
        return ''
    was = r.get('state')
    _take(r, a)
    _save(r)
    return ', join code request sent' if was == 'waiting_to_send' and r.get('state') != was else ''


def _admin_only():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can change the hub settings.', 'error')
        return redirect(url_for('manager', tab='system') + '#hubCard')
    return None


def _back():
    return redirect(url_for('manager', tab='system') + '#hubCopy')


@copy_bp.app_template_global('copy_card')
def copy_card():
    """The part of the Hub card for a copied station (empty for every other station)."""
    try:
        info = hub_client.install_info()
        if not info.get('copied_from') and not needs_signup(info):
            return ''
        r = load()
        return Markup(render_template('hub/_copy_card.html', copy=needs_signup(info), made_from=not info.get('copied_from'),
                                      info=info, p=parent(), r=r,
                                      v=start_values(), state_text=STATE_TEXT.get(r.get('state'), ''),
                                      is_admin=session.get('role') == 'admin', affiliations=hub_client.AFFILIATIONS,
                                      us_states=hub_client.US_STATES, kind=dict(hub_client.KINDS).get(hub_client.detect_kind())))
    except Exception:
        current_app.logger.exception('could not draw the copied-station part of the hub card')
        return ''


@copy_bp.app_template_global('copy_line')
def copy_line():
    """Admins: one line at the top of Manager pages while this station is a copy without its own sign-up."""
    try:
        if session.get('role') != 'admin' or not is_copy():
            return ''
        return Markup(render_template('hub/_copy_line.html', p=parent(), r=load()))
    except Exception:
        current_app.logger.exception('could not draw the copied-station line')
        return ''


@copy_bp.route('/manager/hub/copy-request', methods=['POST'])
def request_view():
    stop = _admin_only()
    if stop:
        return stop
    if not needs_signup():
        flash('This station has joined as its own station already (it is not a copy or a new station waiting for a sign-up).', 'error')
        return _back()
    v, bad = hub_client.check_contact(request.form)
    if bad:
        flash('Request not sent: ' + ' '.join(bad), 'error')
        return _back()
    info = hub_client.install_info()
    r = dict(v, ref='cs-%s-%s' % (time.strftime('%Y%m%d-%H%M%S'), os.urandom(2).hex()), install_id=info['install_id'],
             parent=info.get('copied_from') or info.get('parent') or '', parent_name=parent()['name'], channel=hub_client.channel(),
             written_at=hub_client._now(), state='waiting_to_send')
    _save(r)
    if send_now(r):
        flash('Sent to the project team. It waits for their approval; then the join code is emailed to %s.' % r['email'], 'success')
    elif r.get('state') == 'refused':
        flash('The hub did not take the request: %s' % r.get('last_error', ''), 'error')
    else:
        flash('Saved on this server. It goes to the project team at the next check-in, when the server has internet.', 'success')
    return _back()


@copy_bp.route('/manager/hub/copy-join', methods=['POST'])
def join_view():
    """'I have my join code': join as this station's own hub station.  The old shared key and state are set aside."""
    stop = _admin_only()
    if stop:
        return stop
    if not needs_signup():
        flash('This station has joined as its own station already (it is not a copy or a new station waiting for a sign-up).', 'error')
        return _back()
    r = load()
    code, name = request.form.get('code', ''), request.form.get('name', '')
    if not code.strip() or not name.strip():
        flash('Type the join code from the email and a name for this station.', 'error')
        return _back()
    app = current_app._get_current_object()
    chan = r.get('channel') or hub_client.channel()
    try:
        st = hub_client.join(code, name, hub_client.detect_kind(), chan, app, email=r.get('email', ''), set_aside='copy-left')
    except RuntimeError as e:
        flash('Could not join: %s. Check the code (it works once, within 24 hours, from the email sent to %s) and the internet.'
              % (e, r.get('email') or 'the address in the request'), 'error')
        return _back()
    stamp = time.strftime('%Y%m%d-%H%M%S')
    cpath = os.path.join(hub_client.folder(), 'contact.json')
    if os.path.exists(cpath):
        os.replace(cpath, cpath + '.copied-' + stamp)          # the other station's contact: kept, not deleted
    if r.get('email'):
        c = {k: r.get(k) for k in ('name', 'email', 'call', 'affiliation', 'other', 'group', 'state', 'news')}
        c.update(saved_at=hub_client._now(), sent_at=hub_client._now())     # the hub has it from the sign-up
        hub_client._save_contact(c)
    info = hub_client.install_info()
    info['own_join_at'] = hub_client._now()
    info['own_station_id'] = st.get('station_id')
    hub_client._save_install(info)
    r.update(state='joined', joined_at=hub_client._now())
    _save(r)
    hub_client.checkin(app)
    flash('Joined the hub as its own station "%s". It keeps its serial %s; the old shared key is kept on the server, set aside. '
          'First check-in: %s' % (name.strip(), info['install_id'], hub_client.state().get('last_result') or hub_client.state().get('last_error')), 'success')
    return _back()
