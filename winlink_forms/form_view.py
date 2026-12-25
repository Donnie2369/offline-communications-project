"""Opening a message in the real Winlink form it was made with.

The owner, 2026-10-14: "View" on Waiting to Send and Sent Messages opens the
actual Winlink HTML form with the message's data put into it, for public
radiograms and served-agency forms alike.  "Download again" gives the file
again so an operator can resend it.  Served Agency's form chooser gets
"Preview Form" (the form, read only) and a print button (the blank form).

How a form is shown with data:

  * Most Winlink standard forms come with a *viewer* page: the layout Winlink
    Express shows the receiving station, with ``{var Name}`` where each answer
    goes.  The viewer named on the first line of the form's ``.txt`` template
    (``Form: X_Initial.html,X_Viewer.html``) is used, with every ``{var ...}``
    filled from the saved answers.  That is exactly what Winlink Express shows.
  * Forms without a viewer (the RRI radiogram forms) are shown as their fill-in
    page with the saved answers put into the boxes and every box locked.

Nothing here can send anything: the page is served with its form action
removed, every control disabled, and a banner saying it is view only.
"""

import glob
import html
import json
import os
import re
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

from flask import (Blueprint, Response, abort, current_app, flash, redirect,
                   request, session, url_for)

form_view_bp = Blueprint('form_view', __name__)

RADIOGRAM_FORM = 'RRI Welfare Radiogram.html'
PUBLIC_PREFIX = 'public-message-'
_VAR_RE = re.compile(r'\{var\s+([A-Za-z0-9_]+)\s*\}', re.IGNORECASE)


# --- login (same rule as the main app) ---------------------------------------

def _login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


# --- finding forms -------------------------------------------------------------

def forms_root() -> str:
    return current_app.config['STANDARD_FORMS_PATH']


def _safe_rel(rel: str) -> Optional[str]:
    """A form path inside the forms library, or None if it points outside it."""
    rel = (rel or '').replace('\\', '/').lstrip('/')
    if not rel or '..' in rel.split('/'):
        return None
    full = os.path.normpath(os.path.join(forms_root(), rel))
    if not full.startswith(os.path.normpath(forms_root()) + os.sep) or not os.path.isfile(full):
        return None
    return os.path.relpath(full, forms_root()).replace(os.sep, '/')


def find_form(basename: str) -> Optional[str]:
    """The library path of a form file by its file name, e.g. the radiogram."""
    for path in glob.glob(os.path.join(forms_root(), '**', basename), recursive=True):
        return os.path.relpath(path, forms_root()).replace(os.sep, '/')
    return None


def viewer_for(form_rel: str) -> Optional[str]:
    """The viewer page named in the template that uses ``form_rel``, if any."""
    folder = os.path.dirname(os.path.join(forms_root(), form_rel))
    base = os.path.basename(form_rel).lower()
    for template in glob.glob(os.path.join(folder, '*.txt')):
        try:
            with open(template, 'r', encoding='utf-8', errors='ignore') as f:
                first = f.readline().strip()
        except OSError:
            continue
        if not first.lower().startswith('form:'):
            continue
        refs = [r.strip() for r in first.split(':', 1)[1].split(',') if r.strip()]
        if not refs or os.path.basename(refs[0]).lower() != base:
            continue
        for ref in refs[1:]:
            if 'viewer' in ref.lower():
                candidate = os.path.join(os.path.dirname(form_rel), os.path.basename(ref))
                return _safe_rel(candidate)
    return None


# --- building the page ---------------------------------------------------------

_BANNER = ('<div style="position:sticky;top:0;z-index:99999;background:#1d3557;color:#fff;'
           'font:15px system-ui,sans-serif;padding:8px 14px;display:flex;gap:12px;align-items:center;'
           'flex-wrap:wrap">%s</div>')


def _read(rel: str) -> str:
    with open(os.path.join(forms_root(), rel), 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()


def _with_base(page: str, rel: str) -> str:
    """So the form's own pictures and scripts load from the forms library."""
    base = url_for('show_form', form_path=os.path.dirname(rel) + '/') if os.path.dirname(rel) else \
        url_for('show_form', form_path='')
    tag = '<base href="%s">' % html.escape(base, quote=True)
    if re.search(r'<head[^>]*>', page, re.IGNORECASE):
        return re.sub(r'(<head[^>]*>)', lambda m: m.group(1) + tag, page, count=1, flags=re.IGNORECASE)
    return tag + page


def _banner(page: str, text: str, actions: str = '') -> str:
    bar = _BANNER % ('<strong>%s</strong>%s' % (html.escape(text), actions))
    if re.search(r'<body[^>]*>', page, re.IGNORECASE):
        return re.sub(r'(<body[^>]*>)', lambda m: m.group(1) + bar, page, count=1, flags=re.IGNORECASE)
    return bar + page


def _no_send(page: str) -> str:
    """Take every way of submitting out of the page."""
    page = re.sub(r'(<form\b[^>]*?)\saction\s*=\s*("[^"]*"|\'[^\']*\'|[^\s>]+)', r'\1', page,
                  flags=re.IGNORECASE)
    return re.sub(r'<form\b', '<form onsubmit="return false"', page, flags=re.IGNORECASE)


_LOCK_SCRIPT = """
<script>
(function () {
  var data = %s;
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
      if (key && Object.prototype.hasOwnProperty.call(lower, key) && lower[key] !== null) { setValue(el, lower[key]); }
    });
  }
  function lock() {
    document.querySelectorAll('input, select, textarea, button').forEach(function (el) {
      el.disabled = true;
    });
    window.saveTextAsFile = function () {};
    window.SaveData = function () {};
  }
  window.addEventListener('load', function () { fill(); lock(); %s });
  document.addEventListener('DOMContentLoaded', function () { fill(); });
})();
</script>
"""


def _inject_end(page: str, script: str) -> str:
    if re.search(r'</body>', page, re.IGNORECASE):
        return re.sub(r'</body>', lambda m: script + m.group(0), page, count=1, flags=re.IGNORECASE)
    return page + script


def _fill_viewer(page: str, data: Dict[str, str]) -> str:
    lower = {str(k).lower(): v for k, v in data.items()}

    def value(m):
        v = lower.get(m.group(1).lower(), '')
        return html.escape('' if v is None else str(v)).replace('\n', '<br>')
    return _VAR_RE.sub(value, page)


def render_form(form_rel: str, data: Optional[Dict[str, str]], title: str,
                actions: str = '', print_now: bool = False, blank: bool = False) -> Response:
    """Show ``form_rel`` with ``data`` (or blank), view only."""
    viewer = viewer_for(form_rel)
    if viewer:
        page = _fill_viewer(_read(viewer), data or {})
        page = _with_base(page, viewer)
        page = _no_send(page)
        if print_now:
            page = _inject_end(page, '<script>window.addEventListener("load",function(){setTimeout(function(){window.print();},300);});</script>')
    else:
        page = _read(form_rel)
        page = _with_base(page, form_rel)
        page = _no_send(page)
        page = _inject_end(page, _LOCK_SCRIPT % (
            json.dumps({} if blank else (data or {}), ensure_ascii=False).replace('</', '<\\/'),
            'setTimeout(function(){window.print();},300);' if print_now else ''))
    if not print_now:
        page = _banner(page, title, actions)
    resp = Response(page, mimetype='text/html')
    resp.headers['Cache-Control'] = 'no-store'
    return resp


# --- the saved data ------------------------------------------------------------

def _records_folder() -> str:
    return current_app.config['SUBMISSION_RECORDS_FOLDER']


def _saved_folder() -> str:
    return current_app.config['SUBMISSIONS_FOLDER']


def _safe_name(name: str) -> bool:
    return bool(name) and os.path.basename(name) == name and not name.startswith('.')


def _public_record(filename: str) -> Optional[Dict]:
    if not _safe_name(filename) or not filename.startswith(PUBLIC_PREFIX):
        return None
    try:
        with open(os.path.join(_records_folder(), filename), 'r', encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _queue_record(seq) -> Optional[Dict]:
    """The full filed message from the batch queue, if it went that way."""
    try:
        import rri_batch
        from rri_store import BATCHED, PENDING, REVIEW
        store = rri_batch._store()
        for state in (PENDING, REVIEW, BATCHED):
            for record in store.list(state):
                if record.get('seq') == seq:
                    return record
    except Exception:
        current_app.logger.exception('could not look up message %s in the queue', seq)
    return None


def _radiogram_date(when) -> str:
    """"OCT 4": the date as the radiogram's preamble writes it."""
    return '%s %d' % (when.strftime('%b').upper(), when.day)


def _filed_time(text: str):
    """When the message was filed, as a UTC time, or None."""
    from datetime import datetime, timezone
    try:
        when = datetime.fromisoformat(str(text).replace('Z', '+00:00'))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc)


def public_fields(saved: Dict) -> Tuple[Dict[str, str], Optional[Dict]]:
    """Radiogram form answers for a saved public message, and the full record if known."""
    import direct_rri_welfare
    record = saved.get('record') or _queue_record(saved.get('seq'))
    if record:
        try:
            # Every box, filled as the RRI Welfare Radiogram fills it (number, precedence,
            # station, check, place, date and time included).
            fields = direct_rri_welfare.build_form_fields(record)
            filed = _filed_time(record.get('filed_utc') or saved.get('submitted_at') or '')
            if filed is not None:
                fields.setdefault('Date', _radiogram_date(filed))
                fields.setdefault('Time1', filed.strftime('%H%MZ'))
            return fields, record
        except Exception:
            current_app.logger.exception('could not build the radiogram for message %s', saved.get('seq'))
    # An older record, saved before the whole message was kept: take the
    # preamble from the message log, and work out the check from the text.
    form = saved.get('form_data') or {}
    fields = _older_preamble(saved, form)
    fields.update({
        'To1': form.get('name', ''), 'Address': form.get('address', ''), 'City': form.get('city', ''),
        'State': form.get('state', ''), 'ZIP': form.get('zip', ''), 'HPhone': form.get('phone', ''),
        'Email': form.get('email', ''), 'Opnote1': form.get('op_note', ''),
        'MessageTXT': form.get('message_text', ''), 'Sig': form.get('signature', ''),
        'SeqNum': str(saved.get('seq', '')),
    })
    return fields, None


def _older_preamble(saved: Dict, form: Dict) -> Dict[str, str]:
    """Station of origin, place, precedence, check, date and time for a record
    saved before 2026-10-15, from the message log and the text."""
    out = {}
    try:
        import message_log
        import rri_radiogram as rg
        for entry in message_log.read():
            if entry.get('event') == 'filed' and entry.get('seq') == saved.get('seq'):
                out['Callsign'] = entry.get('station', '') or ''
                out['place'] = entry.get('place', '') or ''
                out['Priority'] = entry.get('precedence', '') or ''
                break
        text = form.get('message_text', '')
        if text:
            out['check'] = str(rg.count_check(rg.format_message_text(text)))
    except Exception:
        current_app.logger.exception('could not rebuild the preamble for message %s', saved.get('seq'))
    filed = _filed_time(saved.get('filed_utc') or saved.get('timestamp') or '')
    if filed is not None:
        out['Date'] = _radiogram_date(filed)
        out['Time1'] = filed.strftime('%H%MZ')
    return out


def _agency_source(name: str) -> Tuple[Optional[str], str]:
    """(content, original file name) of a served-agency message, waiting or downloaded."""
    if not _safe_name(name):
        return None, ''
    if name.endswith('.txt'):
        path = os.path.join(_saved_folder(), name)
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return f.read(), name
        except OSError:
            return None, name
    if name.endswith('.json'):
        for folder in (_saved_folder(), _records_folder()):
            try:
                with open(os.path.join(folder, name), 'r', encoding='utf-8') as f:
                    record = json.load(f)
            except (OSError, ValueError):
                continue
            return (record.get('form_data') or {}).get('content'), record.get('original_filename', name)
    return None, name


def form_for_saved(original_filename: str) -> Optional[str]:
    """Which library form a saved served-agency message was made with.

    The submission log written at save time records the form's address
    (``/form/<library path>``) beside the saved file's name.
    """
    import urllib.parse
    for path in glob.glob(os.path.join(_records_folder(), 'submission_log_*.json')):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                entry = json.load(f)
        except (OSError, ValueError):
            continue
        if entry.get('filename') != original_filename:
            continue
        form_name = str(entry.get('form_name') or '')
        rel = urllib.parse.unquote(form_name.split('/form/', 1)[-1]) if '/form/' in form_name else ''
        found = _safe_rel(rel)
        if found:
            return found
    # Fall back to the form named at the start of the file name ("ICS213_Initial-...").
    stem = original_filename.rsplit('-', 5)[0] if '-' in original_filename else ''
    return find_form(stem + '.html') if stem else None


def _parse_answers(content: Optional[str]) -> Dict[str, str]:
    try:
        data = json.loads(content or '')
        if isinstance(data, dict):
            return {str(k): '' if v is None else str(v) for k, v in data.items()}
    except ValueError:
        pass
    return {}


# --- routes --------------------------------------------------------------------

def _back_url() -> str:
    """Where Back goes: a page on this site only, never another site or a script."""
    back = request.args.get('back') or ''
    if not back.startswith('/') or back.startswith('//') or '\\' in back:
        return url_for('manager')
    return back


def _actions(download_url: str = '', text_url: str = '') -> str:
    parts = ['<a href="%s" style="color:#fff">&larr; Back to the Manager</a>' % html.escape(
        _back_url(), quote=True)]
    if download_url:
        # 17 Nov 2026: the file to LOAD in Winlink Express, said plainly
        parts.append('<a href="%s" style="color:#fff">Download for Winlink Express (LOAD)</a>' % html.escape(
            download_url, quote=True))
    if text_url:
        parts.append('<a href="%s" style="color:#fff">Radiogram text (read or paste)</a>' % html.escape(
            text_url, quote=True))
    parts.append('<a href="#" onclick="window.print();return false" style="color:#fff">Print</a>')
    return ' &middot; '.join(parts)


@form_view_bp.route('/manager/view/public/<filename>')
@_login_required
def view_public(filename):
    saved = _public_record(filename)
    if saved is None:
        abort(404)
    form_rel = find_form(RADIOGRAM_FORM)
    if not form_rel:
        flash('The RRI Welfare Radiogram form is not in the forms library.', 'error')
        return redirect(url_for('manager', tab='waiting'))
    fields, _record = public_fields(saved)
    edits = saved.get('edits') or []
    title = 'Message %s, view only' % saved.get('seq', '')
    if edits:
        title += ' (changed %d time%s by an operator; the original as filed is kept)' % (
            len(edits), '' if len(edits) == 1 else 's')
    actions = _actions(url_for('form_view.winlink_public', filename=filename),
                       url_for('form_view.download_public', filename=filename))
    actions += ' &middot; <a href="%s" style="color:#fff">Edit</a>' % html.escape(
        url_for('edit_view.edit_public', filename=filename), quote=True)
    import agency_edit
    actions += agency_edit.edits_html(edits)
    return render_form(form_rel, fields, title, actions)


@form_view_bp.route('/manager/download/public/<filename>')
@_login_required
def download_public(filename):
    saved = _public_record(filename)
    if saved is None:
        abort(404)
    _fields, record = public_fields(saved)
    if not record:
        flash('Message %s can no longer be rebuilt as a radiogram file.' % saved.get('seq', ''), 'error')
        return redirect(request.referrer or url_for('manager', tab='sent'))
    import direct_rri_welfare
    text = direct_rri_welfare.build_radiogram_text(record)
    import history_view                      # who took a second copy (2026-10-19)
    history_view.log_copy(seq=saved.get('seq'), file=filename)
    seq = saved.get('seq')
    # 13 Nov 2026: the name says what it is, so nobody picks it for the form's Load (a tester did).
    # 17 Nov 2026: numbered like its loadable twin so the two sort together; no comma in the name (a
    # browser cut the old one short), and the name is also given the RFC 5987 way.
    return Response(text, mimetype='text/plain', headers={
        'Content-Disposition': attachment('%s - Radiogram text - read or paste - not for LOAD.txt' % _num(seq))})


def _num(seq) -> str:
    try:
        return '%05d' % int(seq)
    except (TypeError, ValueError):
        return 'No number'


def attachment(name: str) -> str:
    """A Content-Disposition that keeps the whole file name in every browser (17 Nov 2026)."""
    from urllib.parse import quote
    name = re.sub(r'[\x00-\x1f/\\:*?"<>|]', '_', name).strip(' .') or 'message.txt'
    plain = name.encode('ascii', 'replace').decode('ascii').replace('?', '_')
    return 'attachment; filename="%s"; filename*=UTF-8\'\'%s' % (plain, quote(name, safe=''))


@form_view_bp.route('/manager/winlink/public/<filename>')
@_login_required
def winlink_public(filename):
    """The message as the RRI Welfare Radiogram form's own Save writes it: the file to LOAD in
    Winlink Express (17 Nov 2026).  Named like the stick's files: number, form, time filed, signature."""
    saved = _public_record(filename)
    if saved is None:
        abort(404)
    import handoff_view
    import usb_copy
    try:
        save = handoff_view.radiogram_save_data(saved)
    except Exception as e:                     # no forms library yet, or the record can't be rebuilt
        flash('Message %s: the Winlink Express file could not be made (%s). Install the Winlink forms '
              '(General tab, Winlink standard forms), then try again.' % (saved.get('seq', ''), e), 'error')
        return redirect(url_for('manager', tab='waiting'))
    rec = saved.get('record') or {}
    when = usb_copy._utc(rec.get('filed_utc') or saved.get('filed_utc')) or datetime.now(timezone.utc)
    seq = saved.get('seq')
    name = usb_copy._name(seq if seq is not None else None, save['templateversion'], when, rec.get('signature', ''))
    import history_view
    history_view.log_copy(seq=seq, file=filename)
    return Response(save['content'], mimetype='text/plain', headers={'Content-Disposition': attachment(name + '.txt')})


@form_view_bp.route('/manager/view/agency/<name>')
@_login_required
def view_agency(name):
    content, original = _agency_source(name)
    if content is None:
        abort(404)
    form_rel = form_for_saved(original)
    if not form_rel:
        return Response('<pre>%s</pre>' % html.escape(content), mimetype='text/html')
    import agency_edit
    return render_form(form_rel, _parse_answers(content), '%s, view only' % original,
                       _actions(url_for('form_view.download_agency', name=name))
                       + agency_edit.agency_view_extra(name, original))


@form_view_bp.route('/manager/download/agency/<name>')
@_login_required
def download_agency(name):
    content, original = _agency_source(name)
    if content is None:
        abort(404)
    # Not the "Download" on Waiting to Send, which also marks it collected:
    # this is a copy, and changes nothing, except a line in the message log
    # saying who took it (2026-10-19).
    import history_view
    history_view.log_copy(file=original or name)
    # 17 Nov 2026: named like the stick's files (number, form, time, sender) when the copy knows it
    nice = (original or name)
    try:
        import usb_copy
        item = usb_copy.agency_item(original or name)
        if item and item.get('name'):
            nice = item['name'] + '.txt'
    except Exception:
        pass
    return Response(content, mimetype='text/plain', headers={'Content-Disposition': attachment(nice)})


@form_view_bp.route('/manager/form-preview')
@_login_required
def preview():
    rel = _safe_rel(request.args.get('form', ''))
    if not rel or 'viewer' in os.path.basename(rel).lower():
        abort(404)
    page = _read(rel)
    page = _with_base(page, rel)
    page = _no_send(page)
    page = _inject_end(page, _LOCK_SCRIPT % ('{}', ''))
    page = _banner(page, 'Preview: %s (cannot be filled in or sent here)' % os.path.basename(rel)[:-5],
                   _actions())
    return Response(page, mimetype='text/html')


@form_view_bp.route('/manager/form-print')
@_login_required
def print_blank():
    rel = _safe_rel(request.args.get('form', ''))
    if not rel or 'viewer' in os.path.basename(rel).lower():
        abort(404)
    return render_form(rel, {}, '', print_now=True, blank=True)
