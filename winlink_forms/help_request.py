"""Get help (8 Nov 2026): the "Get help" card on the Manager's System tab sends a help request to the project team.

- Admins and operators can send one: a box to say what is wrong, and a tick (on by default) to include the station's
  report.  Admins see every request sent from this station and its state; an operator sees the ones they sent.
- The station's report is the same kind of report as "Make a Report": the System tab problems, the system monitor's
  health report and the newest "Make a Report" file, the tamper check and the hub state.  No passwords, keys or
  codes; phone numbers and email addresses are blanked, as in the daily test log.
- A joined station sends it to the project hub at once (POST /api/v1/help, with the station key).  With no internet,
  or on a station that has not joined yet, it is saved here and goes at the next check-in.  The saved file can always
  be downloaded, to email it or carry it on a USB stick.
- The hub answers each check-in with the state of this station's requests (new / seen / done); the card shows it.

Files: <manager data>/hub/help/<ref>.json (readable only here).  Nothing is sent but the message, the report (if
ticked), the software version, the installation ID and whether an admin or an operator wrote it (never a name).

24 Nov 2026: up to 3 pictures or text logs (help_files.py makes them safe: pictures re-saved without location or
camera details, text blanked like the report), kept in <manager data>/hub/help/<ref>/ and sent one by one after the
request (/api/v1/help-file).  Also an optional reply-to email, the kind of problem and whether it is urgent.
Download gives a zip with the request and its files.
"""

import base64
import io
import json
import os
import re
import secrets
import time
import zipfile
from datetime import datetime, timezone
from typing import Dict, List, Optional

from flask import Blueprint, Response, current_app, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

import hub_client

help_bp = Blueprint('help_request', __name__)

MAX_MESSAGE = 5000
MAX_REPORT = 1500 * 1000            # the hub takes 2 MB in all
REF = re.compile(r'^h-\d{8}-\d{6}-[0-9a-f]{6}$')
SECRET = re.compile(r'(?i)(pass(word)?|passwd|secret|token|api[_-]?key|authorization|cookie)(["\']?\s*[:=]\s*)(["\']?)[^\s"\',;&]+')
HASHES = re.compile(r'(pbkdf2:[^\s\'"]*|scrypt:[^\s\'"]*|\$2[aby]\$[^\s\'"]*)')
LONG_HEX = re.compile(r'\b[0-9a-fA-F]{32,}\b')
JOIN_CODE = re.compile(r'\b[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}\b')
EMAIL = re.compile(r"^[^\s@<>\"']{1,64}@[^\s@<>\"']{1,190}\.[A-Za-z]{2,}$")
KINDS = {'broke': 'Something broke', 'howto': 'How do I...?', 'idea': 'Idea or request', 'other': 'Other'}


def folder() -> str:
    d = os.path.join(hub_client.folder(), 'help')
    os.makedirs(d, exist_ok=True)
    return d


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _path(ref: str) -> str:
    return os.path.join(folder(), ref + '.json')


def _files_dir(ref: str) -> str:
    d = os.path.join(folder(), ref)
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def _file_bytes(r: Dict, f: Dict) -> bytes:
    with open(os.path.join(folder(), r['ref'], '%d-%s' % (f['idx'], f['name'])), 'rb') as fh:
        return fh.read()


def files_text(r: Dict) -> str:
    """'2 pictures and 1 log' for the card's list."""
    fs = r.get('files') or []
    pics = sum(1 for f in fs if f.get('type', '').startswith('image/'))
    logs = len(fs) - pics
    parts = (['%d picture%s' % (pics, '' if pics == 1 else 's')] if pics else []) + \
            (['%d log%s' % (logs, '' if logs == 1 else 's')] if logs else [])
    return ' and '.join(parts)


def _save(r: Dict) -> None:
    path = _path(r['ref'])
    fd = os.open(path + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(r, f, indent=1)
    os.replace(path + '.tmp', path)


def load(ref: str) -> Optional[Dict]:
    if not REF.match(ref or ''):
        return None
    try:
        with open(_path(ref), encoding='utf-8') as f:
            r = json.load(f)
            return r if isinstance(r, dict) else None
    except (OSError, ValueError):
        return None


def all_requests() -> List[Dict]:
    """Every saved request, newest first."""
    out = []
    for name in os.listdir(folder()):
        if name.endswith('.json'):
            r = load(name[:-5])
            if r:
                out.append(r)
    return sorted(out, key=lambda r: (r.get('made_at', ''), r.get('made_ts', 0)), reverse=True)


def scrub(text: str) -> str:
    """No passwords, keys, hashes or join codes; phone numbers and email addresses blanked (as the daily test log)."""
    text = SECRET.sub(lambda m: m.group(1) + m.group(3) + m.group(4) + '(removed)', text)
    text = HASHES.sub('(hash removed)', text)
    text = LONG_HEX.sub('(key removed)', text)
    text = JOIN_CODE.sub('(code removed)', text)
    return hub_client.clean(text)


def station_report() -> str:
    """The station's report: the System tab problems, the test log's facts and the newest Make a Report file."""
    parts = []
    try:
        import system_status
        probs = system_status.problems()
        parts += ['## Problems on the System tab'] + (['- [%s] %s: %s' % (p.get('level', ''), p.get('short', ''), p.get('text', ''))
                                                         for p in probs] or ['- none']) + ['']
    except Exception as e:
        parts.append('(problems list not available: %s)' % str(e)[:100])
    try:
        parts.append(hub_client.test_log())
    except Exception as e:
        parts.append('(station log not available: %s)' % str(e)[:100])
    try:
        import netwatch_view
        bundles = netwatch_view.summary().get('bundles') or []
        if bundles:
            path = os.path.join(netwatch_view.folder(), bundles[0])
            if time.time() - os.path.getmtime(path) < 2 * 86400:
                with open(path, encoding='utf-8', errors='replace') as f:
                    parts += ['', '---', '', '## The newest "Make a Report" file (%s)' % bundles[0], '', f.read(MAX_REPORT)]
    except Exception:
        pass
    from app import software_version
    info = hub_client.install_info()
    st = hub_client.state()
    head = ['# Station report for the project team', '', 'Made %s UTC.' % _now()[:16].replace('T', ' '),
            '- Software version: %s' % (software_version() or 'unknown'),
            '- Installation ID: %s' % (info.get('install_id') or '-'),
            '- Hub: %s' % ('joined as %s (%s), %s' % (st.get('name', ''), st.get('station_id', ''), hub_client.channel())
                           if hub_client.joined() else 'not joined'), '']
    return ('\n'.join(head) + '\n' + scrub('\n'.join(str(p) for p in parts)))[:MAX_REPORT]


def _body(r: Dict) -> Dict:
    from app import software_version
    return {'ref': r['ref'], 'written_at': r.get('made_at', ''), 'version': software_version() or 'unknown',
            'install_id': hub_client.install_info().get('install_id', ''), 'role': r.get('role', ''),
            'message': r.get('message', ''), 'report': r.get('report', '') if r.get('with_report') else '',
            'reply_to': r.get('reply_to', ''), 'kind': r.get('kind', ''), 'urgent': bool(r.get('urgent')),
            'files': len(r.get('files') or [])}


def _send_files(r: Dict, auth: str) -> bool:
    """The request's files, one POST each, after the request itself.  True when every file is on the hub."""
    for f in r.get('files') or []:
        if f.get('sent'):
            continue
        try:
            data = _file_bytes(r, f)
        except OSError:
            f['sent'] = 'missing'
            continue
        try:
            hub_client._post('/api/v1/help-file', {'ref': r['ref'], 'idx': f['idx'], 'name': f['name'], 'type': f['type'],
                                                   'sha256': f['sha256'], 'data': base64.b64encode(data).decode('ascii')},
                             auth, timeout=120)
            f['sent'] = _now()
        except RuntimeError as e:
            r['last_error'] = 'a file did not go yet: %s' % str(e)[:160]
            if '(400' in str(e) or '(413' in str(e):
                f['sent'] = 'refused'
            else:
                return False
    return True


def send_one(r: Dict) -> bool:
    """Send one saved request to the hub now.  True when the hub has it; otherwise it stays waiting (or, if the hub
    refused it for good, is marked so) with the reason."""
    if not hub_client.joined():
        return False
    st = hub_client.state()
    auth = 'Station %s:%s' % (st.get('station_id'), hub_client._key())
    try:
        if r.get('state') != 'sent':
            ans = hub_client._post('/api/v1/help', _body(r), auth)
            r.update(state='sent', sent_at=_now(), hub_id=ans.get('id'), hub_state=ans.get('state', 'new'), last_error='')
        r['files_waiting'] = not _send_files(r, auth)
    except RuntimeError as e:
        r.update(last_try=_now(), last_error=str(e)[:200])
        if '(400' in str(e) or '(413' in str(e):
            r['state'] = 'refused'            # the hub will never take it: download it and email it instead
    _save(r)
    return r.get('state') == 'sent'


def send_waiting() -> int:
    """At a check-in: send every request still waiting, oldest first.  Returns how many went."""
    if not hub_client.joined():
        return 0
    n = 0
    for r in reversed(all_requests()):
        if r.get('state') == 'waiting' or (r.get('state') == 'sent' and r.get('files_waiting')):
            was = r.get('state')
            if send_one(r) and was == 'waiting':
                n += 1
            if r.get('state') == 'waiting' or r.get('files_waiting'):
                break                          # no internet or the hub is away: the rest wait too
    return n


def apply_states(states) -> None:
    """The check-in answer: help:[{ref, state}] (new / seen / done on the hub)."""
    for s in states if isinstance(states, list) else []:
        if isinstance(s, dict) and s.get('state') in ('new', 'seen', 'done'):
            r = load(str(s.get('ref') or ''))
            if r and r.get('hub_state') != s['state']:
                r['hub_state'] = s['state']
                _save(r)


def _mine(r: Dict) -> bool:
    return session.get('role') == 'admin' or r.get('ref') in (session.get('help_refs') or [])


@help_bp.app_template_global('help_card')
def help_card():
    if not session.get('logged_in') or session.get('role') not in ('admin', 'operator'):
        return ''
    try:
        rows = [r for r in all_requests() if _mine(r)][:20]
        import help_files
        for r in rows:
            r['files_text'] = files_text(r)
        return Markup(render_template('hub/_help_card.html', rows=rows, joined=hub_client.joined(),
                                      is_admin=session.get('role') == 'admin',
                                      waiting=sum(1 for r in rows if r.get('state') == 'waiting'),
                                      contact_email=(hub_client.contact() or {}).get('email', ''),
                                      kinds=KINDS, limit_text=help_files.LIMIT_TEXT, accept_text=help_files.ACCEPT_TEXT,
                                      max_files=help_files.MAX_FILES, max_upload=help_files.MAX_UPLOAD,
                                      pictures=sorted(help_files.PICTURES), texts=sorted(help_files.TEXTS)))
    except Exception:
        current_app.logger.exception('could not draw the Get help card')
        return ''


def _back():
    return redirect(url_for('manager', tab='system') + '#helpCard')


@help_bp.route('/manager/help/send', methods=['POST'])
def send_view():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') not in ('admin', 'operator'):
        flash('Only an admin or an operator can send a help request.', 'error')
        return _back()
    msg = re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', (request.form.get('message') or '').replace('\r\n', '\n')).strip()[:MAX_MESSAGE]
    if len(msg) < 3:
        flash('Type what is wrong in the box first.', 'error')
        return _back()
    reply_to = (request.form.get('reply_to') or '').strip()[:254]
    if reply_to and not EMAIL.match(reply_to):
        flash('The "Reply to" email doesn\'t look right (for example jo@example.org). Fix it or leave it empty. '
              'What you typed is kept.', 'error')
        return _back()
    kind = request.form.get('kind') if request.form.get('kind') in KINDS else ''
    urgent = request.form.get('urgent') == 'yes'
    # 24 Nov 2026: up to 3 pictures or text logs, each made safe here before anything is saved.
    import help_files
    uploads = [u for u in request.files.getlist('files') if u and u.filename][:help_files.MAX_FILES + 1]
    if len(uploads) > help_files.MAX_FILES:
        flash('At most %d files. Remove one and press Send again. What you typed is kept.' % help_files.MAX_FILES, 'error')
        return _back()
    cleaned = []
    for i, u in enumerate(uploads):
        try:
            cleaned.append(help_files.clean(u.read(help_files.MAX_UPLOAD + 1), u.filename, i))
        except help_files.Refused as e:
            flash('Not sent: "%s" isn\'t taken: %s. Remove it and press Send again. What you typed is kept.'
                  % (os.path.basename(u.filename)[:60], e), 'error')
            return _back()
    ref = 'h-%s-%s' % (datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S'), secrets.token_hex(3))
    with_report = request.form.get('include_report') == 'yes'
    r = {'ref': ref, 'made_at': _now(), 'made_ts': time.time(), 'role': session.get('role'), 'by': session.get('username', ''),
         'message': msg, 'with_report': with_report, 'report': station_report() if with_report else '', 'state': 'waiting',
         'reply_to': reply_to, 'kind': kind, 'urgent': urgent, 'files': []}
    if cleaned:
        d = _files_dir(ref)
        for i, c in enumerate(cleaned):
            fd = os.open(os.path.join(d, '%d-%s' % (i, c['name'])), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as fh:
                fh.write(c['data'])
            r['files'].append({'idx': i, 'name': c['name'], 'type': c['type'], 'size': c['size'], 'sha256': c['sha256'],
                               'sent': ''})
    _save(r)
    session['help_refs'] = (session.get('help_refs') or [])[-19:] + [ref]
    if hub_client.joined() and send_one(r):
        extra = (' with %s' % files_text(r)) if r.get('files') else ''
        if r.get('files_waiting'):
            flash('Sent to the project team%s; a file is still going, and goes by itself when the connection allows. '
                  'The project team replies by email, usually within a few days.' % extra, 'success')
        else:
            flash('Sent%s. The project team replies by email%s, usually within a few days.'
                  % (extra, ' to ' + reply_to if reply_to else ''), 'success')
        return _back()
    if r.get('state') == 'refused':
        flash('Not sent: the project hub refused it (%s). Press Download and email the file to the project team.' % r.get('last_error', ''), 'error')
        return _back()
    if hub_client.joined():
        st = hub_client.state()                # try again within the hour rather than at tomorrow's check-in
        st['next_due'] = min(float(st.get('next_due') or 0) or time.time(), time.time() + hub_client.RETRY_AFTER_FAIL)
        hub_client._save(st)
        flash('Saved: it goes at the next check-in (no connection to the project hub right now). '
              'Press Download to carry it on a USB stick instead.', 'warning')
    else:
        flash('Saved: it goes at the next check-in. This server has not joined the project hub yet, so press Download '
              'and email the file to the project team, or carry it on a USB stick.', 'warning')
    return _back()


@help_bp.route('/manager/help/<ref>/download')
def download_view(ref):
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    r = load(ref)
    if not r or not _mine(r):
        flash('No such help request.', 'error')
        return _back()
    from app import software_version
    st = hub_client.state()
    state = {'sent': 'Sent to the project team %s' % r.get('sent_at', ''), 'refused': 'Not sent: %s' % r.get('last_error', '')}.get(
        r.get('state'), 'Waiting to send')
    lines = [
        'Help request for the project team', '',
        'Written: %s UTC' % r.get('made_at', '')[:16].replace('T', ' '),
        'Station: %s' % ('%s (%s)' % (st.get('name', ''), st.get('station_id', '')) if hub_client.joined() else 'not joined to the project hub'),
        'Installation ID: %s' % (hub_client.install_info().get('install_id') or '-'),
        'Software version: %s' % (software_version() or 'unknown'),
        'Written by: an %s' % (r.get('role') or 'admin'),
        *(['Reply to: %s' % r['reply_to']] if r.get('reply_to') else []),
        *(['Kind of problem: %s' % KINDS.get(r.get('kind'), '')] if r.get('kind') else []),
        'Stopping you right now: %s' % ('yes, urgent' if r.get('urgent') else 'no'),
        'State: %s' % state, '',
        'What is wrong:', r.get('message', ''), '',
        *(['Files: %s' % ', '.join(f['name'] for f in r.get('files') or []), ''] if r.get('files') else []),
        r.get('report') if r.get('with_report') and r.get('report') else 'No report included.', '']
    text = '\n'.join(lines)
    if not r.get('files'):
        return Response(text, mimetype='text/plain', headers={'Content-Disposition': 'attachment; filename="help-request-%s.txt"' % ref,
                                                              'Cache-Control': 'no-store'})
    # 24 Nov 2026: with files, one zip: the request and the cleaned files (never the originals: they were not kept).
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('help-request-%s.txt' % ref, text)
        for f in r['files']:
            try:
                z.writestr(f['name'], _file_bytes(r, f))
            except OSError:
                pass
    return Response(buf.getvalue(), mimetype='application/zip',
                    headers={'Content-Disposition': 'attachment; filename="help-request-%s.zip"' % ref, 'Cache-Control': 'no-store'})


_online_cache = {'at': 0.0, 'ok': None}


@help_bp.route('/manager/help/online')
def online_view():
    """24 Nov 2026: is the project hub reachable right now?  A quick look (4 s), at most once a minute."""
    from flask import jsonify
    if not session.get('logged_in'):
        return jsonify({'ok': None}), 401
    if time.time() - _online_cache['at'] > 60:
        import urllib.request
        ok = False
        for base in ([hub_client.state().get('hub_url')] if hub_client.state().get('hub_url') else []) + hub_client.hub_urls():
            try:
                with urllib.request.urlopen(urllib.request.Request(base + '/ping', headers={'User-Agent': hub_client.UA}),
                                            timeout=4) as resp:
                    ok = resp.status == 200
                if ok:
                    break
            except Exception:
                continue
        _online_cache.update(at=time.time(), ok=ok)
    return jsonify({'ok': _online_cache['ok'], 'joined': hub_client.joined()})
