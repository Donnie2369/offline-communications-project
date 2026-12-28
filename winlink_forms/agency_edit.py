"""Editing a served-agency form that is waiting, and the list of every edit.

The owner, 2026-10-17 (to-do items 10 and 11):

  * "Edit" on a served-agency message waiting to send opens the real Winlink
    form it was made with, filled in.  Saving rewrites the waiting file in the
    same Winlink save-data format (the form's own JSON), keeps the original
    beside it, and swaps Pat's copy if one was posted: the old copy goes to
    Pat's Archive folder (never deleted) and the corrected one is posted.
  * Every edit, public or served agency, is listed with who, when, which
    message and each box old -> new: on Waiting to Send, on Sent Messages and
    on the message's View page.

Kept for each edited served-agency file, in ``records/agency-edits/``:
``<file>.original`` (the file as first saved) and ``<file>.json`` (the list
of edits).  The message log gets an ``agency_edited`` line.
"""

import html
import json
import os
import re
import secrets
import sys
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from urllib import request as urlrequest

from flask import (Blueprint, Response, current_app, flash, jsonify, redirect,
                   request, session, url_for)

import form_view
import message_log

agency_edit_bp = Blueprint('agency_edit', __name__)

EDITS_FOLDER = 'agency-edits'
# Boxes that are not answers: the JSON copy of the form itself, and the like.
SKIP = {'parseme', 'attached_text', 'txtfiletoread', '_edit_token'}
MOST_CHANGES = 40


def _login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


def _back() -> str:
    return url_for('manager', tab='waiting')


def _token() -> str:
    if not session.get('edit_token'):
        session['edit_token'] = secrets.token_urlsafe(18)
    return session['edit_token']


def _waiting_path(name: str) -> Optional[str]:
    if not form_view._safe_name(name) or not name.endswith('.txt'):
        return None
    return os.path.join(current_app.config['SUBMISSIONS_FOLDER'], name)


def _edits_dir() -> str:
    folder = os.path.join(current_app.config['SUBMISSION_RECORDS_FOLDER'], EDITS_FOLDER)
    os.makedirs(folder, exist_ok=True)
    return folder


def agency_info(name: str) -> Dict:
    """What is kept about the edits to one served-agency file."""
    if not form_view._safe_name(name):
        return {}
    try:
        with open(os.path.join(_edits_dir(), name + '.json'), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _answers(content: str) -> Optional[Dict[str, str]]:
    try:
        data = json.loads(content or '')
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    return {str(k): '' if v is None else (v if isinstance(v, str) else json.dumps(v)) for k, v in data.items()}


def _same(a: str, b: str) -> bool:
    return ' '.join(str(a or '').split()) == ' '.join(str(b or '').split())


def changes(old: Dict[str, str], new: Dict[str, str]) -> List[Dict]:
    out = []
    for key in list(old.keys()) + [k for k in new.keys() if k not in old]:
        if key.lower() in SKIP:
            continue
        a, b = old.get(key, ''), new.get(key, '')
        if _same(a, b):
            continue
        out.append({'box': key, 'old': str(a).strip(), 'new': str(b).strip()})
    return out[:MOST_CHANGES]


def _form_label(answers: Dict[str, str], form_rel: str) -> str:
    return (answers.get('Templateversion') or os.path.basename(form_rel or '')[:-5] or 'form').strip()


# --- Pat ---------------------------------------------------------------------------

def _app_module():
    return sys.modules.get('app') or sys.modules.get('__main__')


def _pat_build(content: str, form_rel: str) -> Tuple[bool, str, str, str, str]:
    """Ask Pat to build the Winlink message for this form data, as /save_text does.

    Returns (ok, forminstance, subject, body, error).  Nothing is posted.
    """
    import uuid
    appmod = _app_module()
    parsed = json.loads(content)
    fields = {str(k): '' if v is None else str(v) for k, v in parsed.items()}
    from direct_rri_welfare import pat_sender
    sender = pat_sender()
    if sender and not fields.get('MsgSender'):
        fields['MsgSender'] = sender
    if not (fields.get('MsgTo') or '').strip():            # 27 Dec 2026: a To the person typed stays (see app.py)
        fields['MsgTo'] = current_app.config.get('PAT_DEFAULT_TO', 'FORMSSERVER')
    fields.setdefault('parseme', content)
    template = appmod._find_template_for_form(current_app.config['STANDARD_FORMS_PATH'], form_rel)
    if not template:
        return False, '', '', '', 'could not find the Standard_Forms .txt template for this form'
    fi = str(uuid.uuid4().int % 1000000000)
    ok, resp = appmod._pat_post_form_submission(template_rel_path=template, form_fields=fields, forminstance=fi)
    if not ok:
        return False, '', '', '', str(resp)[:200]
    ok, built = appmod._pat_get_built_form_message(forminstance=fi)
    if not ok or not isinstance(built, dict):
        return False, '', '', '', (built if isinstance(built, str) else 'Pat did not build the message')[:200]
    return True, fi, built.get('msg_subject') or '', built.get('msg_body') or '<No message body>', ''


def _pat_post(fi: str, subject: str, body: str) -> Tuple[bool, str]:
    appmod = _app_module()
    return appmod._post_to_pat_outbox_from_form(
        to_addr=current_app.config.get('PAT_DEFAULT_TO', 'FORMSSERVER'), forminstance=fi,
        subject=subject, body=body)


def _pat_copies(subject: str) -> Optional[List[str]]:
    """Pat's message ids for served-agency messages in its outbox with this subject (None: Pat down)."""
    import outbox_view
    import pat_pickup
    listing = outbox_view._pat_outbox_listing()
    if listing is None:
        return None
    known = outbox_view._known_traffic(message_log.read())
    found = []
    for item in listing:
        mid = str(item.get('MID') or '')
        if not mid or str(item.get('Subject') or '').strip() != subject.strip():
            continue
        info = outbox_view._describe(pat_pickup.find_message(mid), str(item.get('Subject') or ''), known, [])
        if info['kind'] == outbox_view.KIND_OTHER:
            found.append(mid)
    return found


def _archive(mid: str) -> Tuple[bool, str]:
    import edit_view
    return edit_view._archive(mid)


# --- the page ----------------------------------------------------------------------

_EDIT_SCRIPT = """
<script>
(function () {
  var data = %s, token = %s, saveUrl = %s, backUrl = %s;
  function setValue(el, value) {
    var type = (el.type || '').toLowerCase();
    if (type === 'radio' || type === 'checkbox') {
      el.checked = (String(el.value) === String(value)) || value === true || value === 'true' || value === 'on';
    } else if (el.tagName === 'SELECT') {
      for (var i = 0; i < el.options.length; i++) {
        if (el.options[i].value === String(value) || el.options[i].text === String(value)) { el.selectedIndex = i; break; }
      }
    } else if (type !== 'file' && type !== 'button' && type !== 'submit' && type !== 'reset') {
      el.value = value;
    }
  }
  function fill() {
    var lower = {};
    Object.keys(data).forEach(function (k) { lower[k.toLowerCase()] = data[k]; });
    document.querySelectorAll('input, select, textarea').forEach(function (el) {
      var key = (el.name || el.id || '').toLowerCase();
      if (key === 'parseme') { return; }
      if (key && Object.prototype.hasOwnProperty.call(lower, key) && lower[key] !== null) { setValue(el, lower[key]); }
    });
  }
  function text(el) { return el ? (typeof el.value === 'string' ? el.value : (el.textContent || '')) : ''; }
  function looksJson(t) { t = (t || '').trim(); return t.charAt(0) === '{'; }
  function snapshot(formEl) {
    var parse = document.getElementById('parseme'), content = '';
    if (typeof window.formDataToObject === 'function') {
      try { window.formDataToObject(document.getElementById('myform') || formEl); } catch (e) {}
    }
    content = text(parse);
    if (!looksJson(content) && typeof window.createjson === 'function') {
      try { window.createjson(); } catch (e) {}
      var att = text(document.getElementById('attached_text'));
      if (looksJson(att)) { content = att; }
    }
    return looksJson(content) ? content.trim() : '';
  }
  var busy = false;
  function save(formEl) {
    if (busy) { return; }
    var content = snapshot(formEl);
    if (!content) { alert('This form did not give its data back, so nothing was saved.'); return; }
    if (!confirm('Save this change to the waiting message? The original is kept.')) { return; }
    busy = true;
    fetch(saveUrl, {method: 'POST', credentials: 'same-origin',
                    headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
                    body: JSON.stringify({content: content, token: token})})
      .then(function (r) { return r.json().catch(function () { return {ok: false, message: 'The server did not answer properly (' + r.status + ').'}; }); })
      .then(function (d) {
        busy = false;
        alert(d.message || (d.ok ? 'Saved.' : 'Not saved.'));
        if (d.ok || d.leave) { window.location.href = d.redirect || backUrl; }
      })
      .catch(function () { busy = false; alert('Not saved: the server could not be reached. Nothing was changed.'); });
  }
  function prepare() {
    fill();
    window.saveTextAsFile = function () { save(document.querySelector('form')); };
    window.SaveData = function () { save(document.querySelector('form')); };
    document.querySelectorAll('input[type=file]').forEach(function (el) { el.style.display = 'none'; });
    var formEl = document.getElementById('myform') || document.querySelector('form');
    if (formEl && !formEl.__agencyEdit) {
      formEl.__agencyEdit = true;
      formEl.addEventListener('submit', function (e) {
        if (e.defaultPrevented) { return; }     // the form's own checks said no
        e.preventDefault();
        save(formEl);
      });
    }
  }
  window.addEventListener('load', function () { prepare(); setTimeout(prepare, 600); });
  document.addEventListener('DOMContentLoaded', fill);
})();
</script>
"""


def _set_action(page: str, action: str) -> str:
    page = re.sub(r'(<form\b[^>]*?)\saction\s*=\s*("[^"]*"|\'[^\']*\'|[^\s>]+)', r'\1', page, flags=re.IGNORECASE)
    page = re.sub(r'<form\b', '<form action="%s"' % html.escape(action, quote=True), page, count=1,
                  flags=re.IGNORECASE)
    return _with_token(page)


def _with_token(page: str) -> str:
    """24 Nov 2026 (security read M5): the page's safety code inside the form (csrf_guard.py)."""
    import csrf_guard
    field = str(csrf_guard.csrf_field())
    return re.sub(r'(<form\b[^>]*>)', lambda m: m.group(1) + field, page, count=1, flags=re.IGNORECASE)


@agency_edit_bp.route('/manager/edit/agency/<name>', methods=['GET'])
@_login_required
def edit_agency(name):
    path = _waiting_path(name)
    if not path or not os.path.isfile(path):
        flash('That served-agency message is no longer waiting (downloaded already?), so it cannot be edited.',
              'error')
        return redirect(_back())
    with open(path, encoding='utf-8') as f:
        content = f.read()
    answers = _answers(content)
    form_rel = form_view.form_for_saved(name)
    if answers is None or not form_rel:
        flash('%s cannot be opened in its form (%s), so it cannot be edited here.' % (
            name, 'it is not Winlink form data' if answers is None else 'the form is not in the forms library'),
            'error')
        return redirect(_back())
    page = form_view._read(form_rel)
    page = form_view._with_base(page, form_rel)
    page = _set_action(page, url_for('agency_edit.save_agency', name=name))
    import csrf_guard                                     # 27 Dec 2026: the page's own Save carries the safety code
    page = form_view._inject_end(page, csrf_guard.page_scripts() + _EDIT_SCRIPT % (
        json.dumps(answers, ensure_ascii=False).replace('</', '<\\/'), json.dumps(_token()),
        json.dumps(url_for('agency_edit.save_agency', name=name)), json.dumps(_back())))
    info = agency_info(name)
    done = len(info.get('edits') or [])
    import kit_kind      # 30 Oct 2026 : USB-stick-only Pi kit: no Pat, so no copy to swap
    pat_note = (' Pat\'s copy in the Winlink outbox is swapped for the corrected one.'
                if kit_kind.pat_send_on_save(current_app.config) else '')
    title = 'Editing %s. Change what is needed, then press the form\'s Submit (or Save) button.%s%s' % (
        name, pat_note, (' Edited %d time%s before; the original is kept.' % (done, '' if done == 1 else 's'))
        if done else '')
    actions = ' &middot; '.join([
        '<a href="%s" style="color:#fff">&larr; Cancel, back to the Manager</a>' % html.escape(_back(), quote=True),
        '<a href="%s" style="color:#fff">View as it is now</a>' % html.escape(
            url_for('form_view.view_agency', name=name, back=_back()), quote=True)])
    page = form_view._banner(page, title, actions)
    resp = Response(page, mimetype='text/html')
    resp.headers['Cache-Control'] = 'no-store'
    return resp


def _reply(ok: bool, message: str, status: int = 200, leave: bool = False):
    return jsonify({'ok': ok, 'message': message, 'leave': leave, 'redirect': _back()}), status


@agency_edit_bp.route('/manager/edit/agency/<name>', methods=['POST'])
@_login_required
def save_agency(name):
    data = request.get_json(silent=True) or {}
    if not secrets.compare_digest(str(data.get('token') or ''), session.get('edit_token') or '-'):
        return _reply(False, 'That edit page was out of date. Open Edit again.', 403, leave=True)
    path = _waiting_path(name)
    if not path or not os.path.isfile(path):
        return _reply(False, 'Not changed: %s is no longer waiting (it was downloaded while you were editing).'
                      % name, 409, leave=True)
    import csrf_guard
    new_content = csrf_guard.without_token(str(data.get('content') or '').strip())
    new = _answers(new_content)
    if new is None:
        return _reply(False, 'Not saved: the form did not give back Winlink form data.', 400)
    with open(path, encoding='utf-8') as f:
        old_content = f.read()
    old = _answers(old_content) or {}
    diff = changes(old, new)
    if not diff:
        return _reply(True, 'Nothing was changed.')

    form_rel = form_view.form_for_saved(name) or ''
    who = session.get('username', '') or session.get('role', '') or 'operator'
    label = _form_label(new, form_rel)
    result, pat_text = 'saved', ''

    # Pat first: if its copy cannot be swapped cleanly, nothing is changed.
    swap = None
    import kit_kind      # 30 Oct 2026 : USB-stick-only Pi kit: no Pat copy to swap
    if kit_kind.pat_send_on_save(current_app.config) and form_rel:
        ok, _fi, old_subject, _b, err = _pat_build(old_content, form_rel)
        if not ok:
            return _reply(False, 'Not changed: Pat could not work out the old message to swap (%s). Try again '
                                 'in a minute.' % err, 502)
        mids = _pat_copies(old_subject)
        if mids is None:
            return _reply(False, 'Not changed: Pat (Winlink) is not answering, so its copy cannot be swapped. '
                                 'Try again in a minute.', 502)
        if len(mids) > 1:
            return _reply(False, 'Not changed: Pat holds %d messages with the subject "%s" and this page cannot '
                                 'tell which is this one.' % (len(mids), old_subject), 409)
        swap = mids[0] if mids else ''
        ok, fi, subject, body, err = _pat_build(new_content, form_rel)
        if not ok:
            return _reply(False, 'Not changed: Pat could not build the corrected message (%s).' % err, 502)
        if swap:
            ok, detail = _archive(swap)
            if not ok:
                message_log.append('edit_failed', file=name, form=label, by=who,
                                   detail='Pat would not take the old copy out of its outbox: %s' % str(detail)[:200])
                return _reply(False, 'Not changed: Pat would not take the old copy out of its outbox (%s).'
                              % str(detail)[:120], 502)
            ok, detail = _pat_post(fi, subject, body)
            if ok:
                result, pat_text = 'replaced', ' The corrected copy is in the Winlink outbox.'
            else:
                result = 'not_resent'
                pat_text = (' BUT Pat did not take the corrected copy (%s): the old copy is in Pat\'s Archive '
                            'folder. The file below is corrected; download it by hand or open Edit and save '
                            'again.' % str(detail)[:120])
        else:
            pat_text = (' Pat\'s copy was no longer in its outbox, so a station may already have the old '
                        'version over Winlink.')
            result = 'saved_pat_gone'

    # The original as first saved is kept once; then the waiting file is rewritten in place.
    folder = _edits_dir()
    original = os.path.join(folder, name + '.original')
    st = os.stat(path)
    try:
        if not os.path.exists(original):
            with open(original, 'w', encoding='utf-8') as f:
                f.write(old_content)
        tmp = path + '.edit.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(new_content)
        os.replace(tmp, path)
        os.utime(path, (st.st_atime, st.st_mtime))      # stays in its place in the list
    except OSError as e:
        try:
            import disk_guard
            disk_guard.note_failure('edit', 'served-agency file %s: %s' % (name, e), form=label)
        except Exception:
            pass
        return _reply(False, 'NOT saved: the server could not write the file (%s). The message is as it was.'
                      % e, 507)

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    info = agency_info(name)
    info.setdefault('file', name)
    info.setdefault('form', label)
    info.setdefault('form_path', form_rel)
    info['edits'] = list(info.get('edits') or []) + [{'at': now, 'by': who, 'result': result, 'changes': diff}]
    try:
        with open(os.path.join(folder, name + '.json'), 'w', encoding='utf-8') as f:
            json.dump(info, f, indent=2, ensure_ascii=False)
    except OSError:
        current_app.logger.exception('could not write the edit record for %s', name)
    message_log.append('agency_edited', file=name, form=label, by=who, result=result, changes=diff)
    if result == 'not_resent':
        message_log.append('edit_failed', file=name, form=label, by=who,
                           detail='Pat did not take the corrected copy; the old copy is in Pat\'s Archive')
    boxes = ', '.join(c['box'] for c in diff[:8]) + (' and more' if len(diff) > 8 else '')
    return _reply(result != 'not_resent', '%s changed: %s.%s' % (name, boxes, pat_text), leave=True)


# --- the list of edits ------------------------------------------------------------

def edits_list(limit: int = 200) -> List[Dict]:
    """Every edit and failed edit in the message log, newest first."""
    try:
        import outbox_view
        files = outbox_view._public_files()
    except Exception:
        files = {}
    rows = []
    for e in message_log.read():
        ev = e.get('event')
        if ev not in ('edited', 'edit_failed', 'agency_edited'):
            continue
        if e.get('seq') is not None:
            what, kind = 'Message %s' % e['seq'], 'Public'
            if e.get('to_name'):
                what += ' for %s' % e['to_name']
            view = url_for('form_view.view_public', filename=files[e['seq']]) if files.get(e['seq']) else ''
        else:
            what, kind = '%s (%s)' % (e.get('file', ''), e.get('form', '')), 'Served agency'
            view = url_for('form_view.view_agency', name=e['file']) if e.get('file') and os.path.exists(
                os.path.join(current_app.config['SUBMISSIONS_FOLDER'], e['file'])) else ''
        rows.append({'at': e['_when'].strftime('%Y-%m-%d %H:%M'), 'by': e.get('by', ''), 'kind': kind,
                     'what': what, 'view': view, 'failed': ev == 'edit_failed',
                     'detail': e.get('detail', ''), 'result': e.get('result', ''),
                     'changes': [c for c in (e.get('changes') or []) if isinstance(c, dict)]})
    rows.reverse()
    return rows[:limit]


@agency_edit_bp.app_template_global('edits_list')
def _edits_list_global(limit: int = 200):
    try:
        return edits_list(limit)
    except Exception:
        current_app.logger.exception('could not list the edits')
        return []


def edits_html(edits: List[Dict]) -> str:
    """The edits to one message, for the banner on its View page."""
    if not edits:
        return ''
    items = []
    for ed in edits:
        ch = ''.join('<li><b>%s</b>: &ldquo;%s&rdquo; &rarr; &ldquo;%s&rdquo;</li>' % (
            html.escape(str(c.get('box', ''))), html.escape(str(c.get('old', ''))), html.escape(str(c.get('new', ''))))
            for c in (ed.get('changes') or []) if isinstance(c, dict))
        items.append('<li>%s UTC by <b>%s</b><ul style="margin:0">%s</ul></li>' % (
            html.escape(str(ed.get('at', ''))[:16].replace('T', ' ')), html.escape(str(ed.get('by', '') or 'operator')), ch))
    return ('<details style="flex-basis:100%%;background:#fff;color:#000;border-radius:4px;padding:6px 10px">'
            '<summary style="cursor:pointer"><b>Edits (%d)</b>: who changed what, oldest first</summary>'
            '<ol style="margin:6px 0 0">%s</ol></details>' % (len(edits), ''.join(items)))


def agency_view_extra(name: str, original: str) -> str:
    """Edit link (while waiting) and the edit list, for a served-agency View page."""
    parts = []
    path = _waiting_path(name)
    if path and os.path.isfile(path):
        parts.append(' &middot; <a href="%s" style="color:#fff">Edit</a>' % html.escape(
            url_for('agency_edit.edit_agency', name=name), quote=True))
    info = agency_info(original or name)
    if info.get('edits'):
        parts.append(' &middot; <span>changed %d time%s; the original is kept</span>' % (
            len(info['edits']), '' if len(info['edits']) == 1 else 's'))
        parts.append(edits_html(info['edits']))
    return ''.join(parts)
