"""Editing a public message that has not left yet, in the real radiogram form.

The owner, 2026-10-17 (plan in the project note "manager-layout-and-editing"):
"Edit" on Waiting to Send opens the actual RRI Welfare Radiogram form, filled
in and editable.  The form's own Submit button saves the change back to the
waiting message.

What can be changed: the addressee, the text and the signature.  The
preamble (number, precedence, station, place, date and time) stays as it was
filed; the check is worked out again from the new text.

What Save does depends on where the message is:

  * waiting in the batch queue, or held for an address check: changed in
    place.  A held message whose address now routes joins the queue.
  * in Pat's Winlink outbox (single-message mode): the old copy is moved to
    Pat's Archive folder (never deleted) and the corrected one posted, with
    the same message number.  If Pat will not let go of the old copy, nothing
    is changed.
  * not accepted by Pat when it was filed: corrected and sent again.
  * packed into a batch file still in the batch folder: the file is written
    again with the change, same name and numbers (2026-10-17).  If the batch
    file was in Pat's outbox, Pat's copy goes to its Archive folder first and
    the corrected file is posted again.
  * collected, downloaded, or dropped: shown, not changed.

Every edit is kept: the saved message keeps the original as filed and a list
of each change (who, when, each box old and new), and the message log gets an
"edited" line, which shows on the Manager and in the ICS-309.
"""

import copy
import html
import json
import os
import re
import secrets
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from urllib import request as urlrequest

from flask import (Blueprint, Response, current_app, flash, redirect, request,
                   session, url_for)

import form_view
import message_log

edit_view_bp = Blueprint('edit_view', __name__)

# Our name for each box, the radiogram form's name for it, and how the change
# is described in the log.
BOXES = [
    ('name', 'To1', 'Addressee'),
    ('address', 'Address', 'Street address'),
    ('city', 'City', 'City'),
    ('state', 'State', 'State'),
    ('zip', 'ZIP', 'ZIP'),
    ('phone', 'HPhone', 'Phone'),
    ('phone_ext', 'PhoneExtention', 'Phone extension'),
    ('email', 'Email', 'Email'),
    ('op_note', 'Opnote1', 'Operator note'),
    ('message_text', 'MessageTXT', 'Message'),
    ('signature', 'Sig', 'Signature'),
]
# The preamble, and where it goes (set by the station): shown, not changed.
LOCKED = ['SeqNum', 'Priority', 'Callsign', 'place', 'check', 'Date', 'Time1', 'SVC', 'Instructions', 'Mailthisto']
# The form's own load / save-to-file / clear buttons have no place here.
HIDDEN = ['loadbtn', 'savebtn', 'ResetForm', 'txtfiletoread']

EDITABLE = ('queue', 'held', 'in_pat', 'failed', 'batch_folder', 'batch_pat', 'usb')


# --- login ---------------------------------------------------------------------

def _login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


def _token() -> str:
    if not session.get('edit_token'):
        session['edit_token'] = secrets.token_urlsafe(18)
    return session['edit_token']


def _back() -> str:
    return url_for('manager', tab='waiting')


# --- the saved message ---------------------------------------------------------

def _records_folder() -> str:
    return current_app.config['SUBMISSION_RECORDS_FOLDER']


def _load(filename: str) -> Optional[Dict]:
    return form_view._public_record(filename)


def _write_saved(filename: str, data: Dict) -> None:
    path = os.path.join(_records_folder(), filename)
    tmp = path + '.edit.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _record_form(record: Dict) -> Dict[str, str]:
    """Our box names, from a filed message."""
    a = record.get('addressee') or {}
    route = record.get('route') or {}
    return {
        'name': a.get('name', ''), 'address': a.get('address', ''), 'city': a.get('city', ''),
        'state': route.get('state') or '', 'zip': '' if route.get('zip_assumed') else (route.get('zip') or ''),
        'phone': a.get('phone', ''), 'phone_ext': a.get('phone_ext', ''), 'email': a.get('email', ''),
        'op_note': a.get('op_note', ''), 'message_text': record.get('message_text', ''),
        'signature': record.get('signature', ''),
    }


# --- where the message is -------------------------------------------------------

def _queue():
    import rri_batch
    return rri_batch._store()


def _pat_copy(seq) -> Tuple[Optional[str], bool]:
    """(Pat's message id for this message's copy in the outbox, whether Pat answered)."""
    import outbox_view
    import pat_pickup
    listing = outbox_view._pat_outbox_listing()
    if listing is None:
        return None, False
    known = outbox_view._known_traffic(message_log.read())
    for item in listing:
        mid = str(item.get('MID') or '')
        if not mid:
            continue
        message = pat_pickup.find_message(mid)
        info = outbox_view._describe(message, str(item.get('Subject') or ''), known, [])
        if info['kind'] == outbox_view.KIND_PUBLIC and info.get('seq') == seq:
            return mid, True
    return None, True


def locate(saved: Dict) -> Dict:
    """Where a saved public message is now, and whether it can be edited.

    ``where`` is one of queue, held, in_pat, failed (editable) or batched,
    dropped, pat_down, gone, old (not editable), with ``why`` in plain words.
    """
    from rri_store import BATCHED, PENDING, REVIEW
    seq = saved.get('seq')
    record = saved.get('record')
    if not record:
        return {'where': 'old', 'why': 'This message was saved before whole messages were kept, '
                                       'so it cannot be rebuilt for editing.'}
    try:
        queued = _queue().get(record.get('id', '')) if record.get('id') else None
    except Exception:
        current_app.logger.exception('could not look up message %s in the queue', seq)
        queued = None
    if queued is not None:
        if queued['status'] == PENDING:
            return {'where': 'queue', 'record': queued}
        if queued['status'] == REVIEW:
            return {'where': 'held', 'record': queued}
        if queued.get('dropped_utc'):
            return {'where': 'dropped', 'why': 'This message was dropped by %s, so it will not be sent.'
                                               % (queued.get('dropped_by') or 'an operator')}
        return _locate_batch(queued)
    delivery = saved.get('delivery') or {}
    if delivery.get('status') == 'usb_waiting':
        return {'where': 'usb', 'record': record}
    if delivery.get('status') == 'usb':
        return {'where': 'gone', 'why': 'It was copied to USB stick %s for the radio operator, so it can no longer '
                                        'be changed here.' % delivery.get('stick', '')}
    mid, answered = _pat_copy(seq)
    if mid:
        return {'where': 'in_pat', 'record': record, 'mid': mid}
    if not answered:
        return {'where': 'pat_down', 'why': 'Pat (Winlink) is not answering just now, so this page cannot '
                                            'tell whether the message has gone. Try again in a minute.'}
    if (saved.get('delivery') or {}).get('status') == 'failed':
        return {'where': 'failed', 'record': record}
    return {'where': 'gone', 'why': 'It is no longer in the Winlink outbox: a station has most likely '
                                    'collected it already, so it can no longer be changed.'}


def _batch_posted(batch_id: str) -> bool:
    return any(e.get('event') == 'batch_pat_posted' and e.get('batch_id') == batch_id for e in message_log.read())


def _batch_pat_copy(meta: Dict) -> Tuple[Optional[str], bool]:
    """(Pat's message id for this batch file's copy in its outbox, whether Pat answered)."""
    import outbox_view
    import pat_pickup
    listing = outbox_view._pat_outbox_listing()
    if listing is None:
        return None, False
    for item in listing:
        mid = str(item.get('MID') or '')
        if not mid:
            continue
        files = item.get('Files')
        if isinstance(files, list):
            files = [str(f.get('Name', '')) for f in files if isinstance(f, dict)]
        else:
            files = (pat_pickup.find_message(mid) or {}).get('files', [])
        if meta.get('filename') in files:
            return mid, True
    return None, True


def _locate_batch(queued: Dict) -> Dict:
    """A message packed into a batch file: editable while the file is still here (2026-10-17, item 12)."""
    batch_id = queued.get('batch_id') or ''
    store = _queue()
    meta = store.batch_meta(batch_id) if batch_id else None
    gone = {'where': 'batched', 'why': 'It was packed into batch file %s, which has already been collected or '
                                       'downloaded, so it can no longer be changed.'
                                       % ((meta or {}).get('filename') or batch_id)}
    if meta is None or not os.path.exists(store.batch_path(meta)):
        return gone
    if _batch_posted(batch_id) and not meta.get('repost'):
        mid, answered = _batch_pat_copy(meta)
        if not answered:
            return {'where': 'pat_down', 'why': 'Pat (Winlink) is not answering just now, so this page cannot tell '
                                                'whether batch file %s has gone. Try again in a minute.'
                                                % meta.get('filename')}
        if not mid:
            return gone
        return {'where': 'batch_pat', 'record': queued, 'meta': meta, 'mid': mid}
    return {'where': 'batch_folder', 'record': queued, 'meta': meta}


def _rebuild_batch(store, meta: Dict, new: Dict) -> Tuple[str, Dict]:
    """Write the batch file again with one message changed: same file, same numbers.

    Call with the queue lock held.  Returns (content, meta).
    """
    import rri_batch
    import rri_radiogram as rg
    from rri_store import BATCHED
    records = [r for r in store.list(BATCHED) if r.get('batch_id') == meta['batch_id'] and not r.get('dropped_utc')]
    records = [new if r.get('id') == new.get('id') else r for r in records]
    content = rg.build_batch(records)
    path = store.batch_path(meta)
    tmp = os.path.join(os.path.dirname(path), '.%s.%d.edit.tmp' % (os.path.basename(path), os.getpid()))
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        f.write(content)
    os.replace(tmp, path)
    meta = dict(meta)
    meta['messages'] = [{'id': r['id'], 'seq': r['seq'], 'to': r['addressee']['name'],
                         'dest': f"{r['addressee']['city']} {r['route']['state']} {r['route']['zip']}",
                         'nts': r['route']['nts'], 'check': r['check']} for r in rg.batch_order(records)]
    meta['regions'] = rri_batch.regions_of(records)
    meta['edited_utc'] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    write_batch_meta(store, meta)
    new = dict(new, batch_id=meta['batch_id'])
    new.pop('status', None)
    store.put(new, BATCHED)
    return content, meta


def write_batch_meta(store, meta: Dict) -> None:
    path = store._spool_path('outbox', meta['batch_id'], 'json')
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def clear_repost(batch_id: str) -> None:
    """Called by pat_pickup once a corrected batch file is back in Pat's outbox."""
    store = _queue()
    meta = store.batch_meta(batch_id)
    if meta and meta.pop('repost', None):
        write_batch_meta(store, meta)


# --- the page -------------------------------------------------------------------

_EDIT_SCRIPT = """
<script>
(function () {
  var data = %s, locked = %s, hidden = %s, token = %s;
  function setValue(el, value) {
    var type = (el.type || '').toLowerCase();
    if (type === 'radio' || type === 'checkbox') {
      el.checked = (String(el.value) === String(value));
    } else if (el.tagName === 'SELECT') {
      for (var i = 0; i < el.options.length; i++) {
        if (el.options[i].value === String(value) || el.options[i].text === String(value)) { el.selectedIndex = i; break; }
      }
    } else if (type !== 'file' && type !== 'button' && type !== 'submit' && type !== 'reset') {
      el.value = value;
    }
  }
  function byName(n) {
    return document.getElementById(n) || document.getElementsByName(n)[0] || null;
  }
  function fill() {
    var lower = {};
    Object.keys(data).forEach(function (k) { lower[k.toLowerCase()] = data[k]; });
    document.querySelectorAll('input, select, textarea').forEach(function (el) {
      var key = (el.name || el.id || '').toLowerCase();
      if (key && Object.prototype.hasOwnProperty.call(lower, key) && lower[key] !== null) { setValue(el, lower[key]); }
    });
  }
  function prepare() {
    fill();
    locked.forEach(function (n) {
      var el = byName(n);
      if (!el) { return; }
      el.readOnly = true;
      if (el.tagName === 'SELECT') { el.style.pointerEvents = 'none'; el.tabIndex = -1; }
      el.style.background = '#e9ecef';
      el.title = 'Part of the preamble: kept as filed';
    });
    hidden.forEach(function (n) {
      var el = byName(n);
      if (el) { el.style.display = 'none'; }
    });
    var t = byName('testCall');
    if (t) { t.value = data.Callsign || 'STATION'; }
    var s = byName('Submit') || document.querySelector('input[type=submit]');
    if (s) { s.style.visibility = 'visible'; s.value = 'Save the change'; }
    var form = document.getElementById('myform') || document.forms[0];
    if (form && !form.querySelector('input[name=_edit_token]')) {
      var h = document.createElement('input');
      h.type = 'hidden'; h.name = '_edit_token'; h.value = token;
      form.appendChild(h);
    }
  }
  window.saveTextAsFile = function () {};
  window.SaveData = function () {};
  window.addEventListener('load', prepare);
  document.addEventListener('DOMContentLoaded', fill);
})();
</script>
"""


def _set_action(page: str, action: str) -> str:
    """Point the form at our save address, and ask before saving."""
    page = re.sub(r'(<form\b[^>]*?)\saction\s*=\s*("[^"]*"|\'[^\']*\'|[^\s>]+)', r'\1', page,
                  flags=re.IGNORECASE)
    page = re.sub(r'(<form\b[^>]*?)\sonsubmit\s*=\s*("[^"]*"|\'[^\']*\')', r'\1', page,
                  flags=re.IGNORECASE)
    confirm = "return confirm('Save this change to the waiting message? The message number stays the same.')"
    page = re.sub(r'<form\b', '<form action="%s" onsubmit="%s"' % (html.escape(action, quote=True), confirm),
                  page, count=1, flags=re.IGNORECASE)
    import csrf_guard                                     # 24 Nov 2026 (security read M5): the safety code
    field = str(csrf_guard.csrf_field())
    return re.sub(r'(<form\b[^>]*>)', lambda m: m.group(1) + field, page, count=1, flags=re.IGNORECASE)


def _page(filename: str, saved: Dict, fields: Dict[str, str], where: Dict, errors: List[str]) -> Response:
    form_rel = form_view.find_form(form_view.RADIOGRAM_FORM)
    page = form_view._read(form_rel)
    page = form_view._with_base(page, form_rel)
    seq = saved.get('seq', '')
    back = '<a href="%s" style="color:#fff">&larr; Cancel, back to the Manager</a>' % html.escape(_back(), quote=True)
    view = '<a href="%s" style="color:#fff">View as it is now</a>' % html.escape(
        url_for('form_view.view_public', filename=filename, back=_back()), quote=True)
    if where['where'] not in EDITABLE:
        # Shown, not changed: the same locked page as View, with the reason.
        page = form_view._no_send(page)
        page = form_view._inject_end(page, form_view._LOCK_SCRIPT % (
            json.dumps(fields, ensure_ascii=False).replace('</', '<\\/'), ''))
        page = form_view._banner(page, 'Message %s cannot be edited. %s' % (seq, where['why']), ' &middot; '.join([back]))
    else:
        page = _set_action(page, url_for('edit_view.save_public', filename=filename))
        page = form_view._inject_end(page, _EDIT_SCRIPT % (
            json.dumps(fields, ensure_ascii=False).replace('</', '<\\/'),
            json.dumps(LOCKED), json.dumps(HIDDEN), json.dumps(_token())))
        note = {
            'queue': 'Waiting in the batch queue: the change is made in place.',
            'held': 'Held for an address check: fix the address here and it joins the queue.',
            'in_pat': 'In the Winlink outbox: Save swaps in the corrected copy, same message number.',
            'failed': 'Pat did not take it when it was filed: Save corrects it and sends it again.',
            'usb': 'Kept for the USB hand-off and not yet on a stick: the change is made before it is written.',
            'batch_folder': 'Packed into batch file %s (batch folder): Save writes the file again with the '
                            'change, same file name and numbers.' % (where.get('meta') or {}).get('filename', ''),
            'batch_pat': 'Packed into batch file %s, in the Winlink outbox: Save takes the file back from Pat, '
                         'writes it again with the change (same numbers) and puts it back.'
                         % (where.get('meta') or {}).get('filename', ''),
        }[where['where']]
        edits = len(saved.get('edits') or [])
        title = 'Editing message %s. %s%s Then press "Save the change" at the bottom.' % (
            seq, note, (' Edited %d time%s before; the original is kept.' % (edits, '' if edits == 1 else 's'))
            if edits else '')
        actions = ' &middot; '.join([back, view])
        if errors:
            actions += ('<div style="flex-basis:100%;background:#f8d7da;color:#58151c;border:1px solid #f1aeb5;'
                        'padding:8px 12px;border-radius:4px">' + '<br>'.join(html.escape(e) for e in errors)
                        + '</div>')
        page = form_view._banner(page, title, actions)
    resp = Response(page, mimetype='text/html')
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@edit_view_bp.route('/manager/edit/public/<filename>', methods=['GET'])
@_login_required
def edit_public(filename):
    saved = _load(filename)
    if saved is None:
        flash('No such message.', 'error')
        return redirect(_back())
    if not form_view.find_form(form_view.RADIOGRAM_FORM):
        flash('The RRI Welfare Radiogram form is not in the forms library.', 'error')
        return redirect(_back())
    where = locate(saved)
    if where.get('record'):
        saved = dict(saved, record=where['record'])
    fields, _record = form_view.public_fields(saved)
    return _page(filename, saved, fields, where, [])


# --- saving ---------------------------------------------------------------------

def _posted(old: Dict[str, str]) -> Dict[str, str]:
    """The boxes as sent.  The form itself capitalises everything and wraps the
    text into lines when Submit is pressed, so a box that differs from what was
    filed only in capitals or spacing keeps what was filed."""
    out = {}
    for ours, theirs, _label in BOXES:
        value = ' '.join((request.form.get(theirs) or '').split())
        was = old.get(ours) or ''
        out[ours] = was if value.upper() == ' '.join(was.split()).upper() else value
    return out


def _changes(old: Dict[str, str], new: Dict[str, str], old_formatted: str, new_formatted: str) -> List[Dict]:
    out = []
    for ours, _theirs, label in BOXES:
        a, b = (old.get(ours) or '').strip(), (new.get(ours) or '').strip()
        if ours == 'message_text':
            if old_formatted == new_formatted:
                continue
        elif ours == 'state':
            if a.upper() == b.upper():
                continue
        elif a == b:
            continue
        out.append({'box': label, 'old': a, 'new': b})
    return out


def _apply(record: Dict, form: Dict[str, str], route: Dict) -> Dict:
    import rri_radiogram as rg
    new = copy.deepcopy(record)
    formatted = rg.format_message_text(form['message_text'])
    if formatted == record.get('formatted_text'):
        form['message_text'] = record.get('message_text', '')   # the form only re-typed it
    new['route'] = route
    new['addressee'] = dict(new.get('addressee') or {}, **{
        k: form[k] for k in ('name', 'address', 'city', 'phone', 'phone_ext', 'email', 'op_note')})
    new['message_text'] = form['message_text']
    new['formatted_text'] = rg.format_message_text(form['message_text'])
    new['check'] = rg.count_check(new['formatted_text'])
    new['signature'] = form['signature']
    new['edited_utc'] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    new.pop('status', None)
    return new


def _archive(mid: str) -> Tuple[bool, str]:
    """Move one message from Pat's outbox to its Archive folder (Pat's own Archive button)."""
    import direct_rri_welfare as pat_route
    req = urlrequest.Request(
        current_app.config['PAT_BASE_URL'] + '/api/mailbox/archive', data=b'',
        headers={'X-Pat-SourcePath': '/api/mailbox/out/' + mid,
                 'User-Agent': 'offline-comms/winlink_forms'},
        method='POST')
    return pat_route._pat_request(req, timeout=10)


def _place(record: Dict) -> str:
    route = record.get('route') or {}
    return ' '.join(x for x in [(record.get('addressee') or {}).get('city', ''), route.get('state') or ''] if x)


@edit_view_bp.route('/manager/edit/public/<filename>', methods=['POST'])
@_login_required
def save_public(filename):
    import rri_batch
    from rri_store import PENDING, REVIEW
    saved = _load(filename)
    if saved is None:
        flash('No such message.', 'error')
        return redirect(_back())
    if not secrets.compare_digest(request.form.get('_edit_token', ''), session.get('edit_token') or '-'):
        flash('That edit page was out of date. Open Edit again.', 'error')
        return redirect(url_for('edit_view.edit_public', filename=filename))

    where = locate(saved)
    if where['where'] not in EDITABLE:
        flash('Message %s was not changed. %s' % (saved.get('seq'), where['why']), 'error')
        return redirect(_back())

    record = where['record']
    form = _posted(_record_form(record))
    errors, route = rri_batch.intake_validate(form)
    if errors:
        fields, _r = form_view.public_fields(dict(saved, record=record))
        fields.update({theirs: request.form.get(theirs, '') for _o, theirs, _l in BOXES})
        return _page(filename, saved, fields, where, ['Not saved yet:'] + errors), 400

    new = _apply(record, form, route)
    changes = _changes(_record_form(record), form, record.get('formatted_text', ''), new['formatted_text'])
    if not changes:
        flash('Message %s: nothing was changed.' % saved.get('seq'), 'info')
        return redirect(_back())

    seq = saved.get('seq')
    who = session.get('username', '') or session.get('role', '') or 'operator'
    station = (new.get('origin') or {}).get('callsign', '')
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    delivery = dict(saved.get('delivery') or {})
    moved_to = ''
    result = 'saved'

    if where['where'] in ('batch_folder', 'batch_pat'):
        return _save_in_batch(filename, saved, where, record, form, route, new, changes, seq, who, station, now,
                              delivery)

    if where['where'] == 'usb':
        # Not yet on a stick: the saved message is the copy; the hand-off pass writes the new version.
        delivery.update(status='usb_waiting')
        result = 'saved'
    elif where['where'] in ('queue', 'held'):
        store = _queue()
        with store.queue_lock():
            current = store.get(record['id'])
            if current is None or current['status'] not in (PENDING, REVIEW):
                flash('Message %s was not changed: it was packed into a batch file while you were editing.'
                      % seq, 'error')
                return redirect(_back())
            new['status'] = current['status']
            to_state = PENDING if route['routable'] else REVIEW
            store.move(new, to_state)
        new.pop('status', None)
        if where['where'] == 'held' and to_state == PENDING:
            moved_to = 'queue'
            delivery.update(status='queued', detail='')
        elif to_state == REVIEW:
            delivery.update(status='held', detail=route.get('reason') or '')
    else:
        if where['where'] == 'in_pat':
            ok, detail = _archive(where['mid'])
            if not ok:
                message_log.append('edit_failed', seq=seq, station=station, by=who,
                                   detail='Pat would not take the old copy out of its outbox: %s' % str(detail)[:200])
                flash('Message %s was NOT changed: Pat would not take the old copy out of its outbox (%s). '
                      'It is still waiting as it was.' % (seq, str(detail)[:120]), 'error')
                return redirect(_back())
        import direct_rri_welfare as pat_route
        ok, detail, fields = pat_route.send_record_to_pat(new)
        delivery.update(status='sent' if ok else 'failed', detail=detail,
                        to=fields.get('Mailthisto', ''), subject=fields.get('Subjectline', ''))
        if ok:
            result = 'replaced' if where['where'] == 'in_pat' else 'resent'
        else:
            result = 'not_resent'

    # The saved message: the original as filed is kept the first time.
    data = dict(saved)
    data.setdefault('original', {'record': saved.get('record'), 'form_data': saved.get('form_data') or {}})
    data['record'] = new
    data['form_data'] = dict(saved.get('form_data') or {}, **form)
    data['delivery'] = delivery
    data['edits'] = list(saved.get('edits') or []) + [{
        'at': now, 'by': who, 'where': where['where'], 'result': result, 'changes': changes}]
    try:
        _write_saved(filename, data)
    except OSError:
        current_app.logger.exception('could not write the edited record for message %s', seq)

    message_log.append('edited', seq=seq, station=station, by=who, where=where['where'], result=result,
                       changes=changes, from_name=new.get('signature', ''),
                       to_name=(new.get('addressee') or {}).get('name', ''), to_place=_place(new))
    if result in ('replaced', 'resent'):
        message_log.append('pat_posted', seq=seq, station=station, to=fields.get('Mailthisto', ''),
                           subject=fields.get('Subjectline', ''),
                           match=(fields.get('MsgToSend', '').splitlines() or [''])[0].strip())
    elif result == 'not_resent':
        message_log.append('pat_failed', seq=seq, station=station, detail=str(detail)[:300])
    if moved_to == 'queue':
        message_log.append('queued', seq=seq, station=station, detail='address fixed by edit')
        try:
            rri_batch._drain_pending(_queue(), wait=False)
        except Exception:
            current_app.logger.exception('batching after an edit failed; message %s stays queued', seq)

    boxes = ', '.join(c['box'] for c in changes)
    if result == 'not_resent':
        flash('Message %s was corrected (%s) but Pat did not take it: %s. The old copy is in Pat\'s Archive '
              'folder. Open Edit and press Save again to retry.' % (seq, boxes, str(detail)[:120]), 'error')
    else:
        flash('Message %s changed: %s. %s' % (seq, boxes, {
            'saved': ('Still waiting for the USB stick.' if where['where'] == 'usb' else
                      'Still waiting in the queue.' if route['routable'] else 'Still held: the address needs checking.'),
            'replaced': 'The corrected copy is in the Winlink outbox.',
            'resent': 'Sent to the Winlink outbox.',
        }[result]), 'success')
    return redirect(_back())


def _save_in_batch(filename, saved, where, record, form, route, new, changes, seq, who, station, now, delivery):
    """Save an edit to a message already packed into a batch file (2026-10-17, item 12).

    The batch file keeps its name and every message its number.  If Pat holds
    the file, Pat's copy is moved to its Archive folder first (never deleted);
    if Pat will not let go of it, nothing is changed.  The corrected file is
    then posted again.  Should that post fail, the file is marked to be posted
    again by the background pass, which tries every minute.
    """
    import pat_pickup
    import rri_batch
    from rri_store import BATCHED
    meta = where['meta']
    name = meta.get('filename', '')
    if not route.get('routable'):
        flash('Message %s was not changed: a message inside a batch file needs an address that routes (%s).'
              % (seq, route.get('reason') or 'the address needs checking'), 'error')
        return redirect(url_for('edit_view.edit_public', filename=filename))
    if rri_batch._group_key(dict(new, route=route)) != meta.get('group'):
        flash('Message %s was not changed: with the new address it belongs in a different batch group (%s, not %s). '
              'Drop it and have it filed again instead.' % (seq, rri_batch._group_key(dict(new, route=route)),
                                                              meta.get('group')), 'error')
        return redirect(_back())

    store = _queue()
    with store.queue_lock():
        current = store.get(record['id'])
        meta_now = store.batch_meta(meta['batch_id'])
        if (current is None or current['status'] != BATCHED or current.get('batch_id') != meta['batch_id']
                or current.get('dropped_utc') or meta_now is None or not os.path.exists(store.batch_path(meta_now))):
            flash('Message %s was not changed: batch file %s was collected while you were editing.' % (seq, name),
                  'error')
            return redirect(_back())
        if where['where'] == 'batch_pat':
            ok, detail = _archive(where['mid'])
            if not ok:
                message_log.append('edit_failed', seq=seq, station=station, by=who,
                                   detail='Pat would not take batch file %s out of its outbox: %s'
                                          % (name, str(detail)[:200]))
                flash('Message %s was NOT changed: Pat would not take batch file %s out of its outbox (%s). It is '
                      'still waiting as it was.' % (seq, name, str(detail)[:120]), 'error')
                return redirect(_back())
            meta_now['repost'] = True
        try:
            content, meta_now = _rebuild_batch(store, meta_now, new)
        except OSError as e:
            try:
                import disk_guard
                disk_guard.note_failure('edit', 'batch file %s: %s' % (name, e), seq=seq)
            except Exception:
                pass
            flash('Message %s: batch file %s could NOT be written again (%s).%s' % (
                seq, name, e, ' Pat\'s copy is in its Archive folder; the file in the batch folder is unchanged '
                              'and will be posted again.' if where['where'] == 'batch_pat' else ''), 'error')
            if where['where'] == 'batch_pat':
                write_batch_meta(store, dict(store.batch_meta(meta['batch_id']) or meta, repost=True))
            return redirect(_back())

    result = 'batch_saved'
    if where['where'] == 'batch_pat':
        ok, detail, subject = pat_pickup.post_batch(meta_now, content)
        if ok:
            clear_repost(meta_now['batch_id'])
            message_log.append('batch_pat_posted', batch_id=meta_now['batch_id'], batch=name,
                               seqs=[m.get('seq') for m in meta_now.get('messages', [])],
                               to=__import__('direct_rri_welfare')._to_addr(), match=subject, match_file=name,
                               station=station, detail='posted again after message %s was changed' % seq)
            result = 'batch_replaced'
        else:
            result = 'batch_not_resent'

    data = dict(saved)
    data.setdefault('original', {'record': saved.get('record'), 'form_data': saved.get('form_data') or {}})
    data['record'] = dict(new, batch_id=meta_now['batch_id'])
    data['record'].pop('status', None)
    data['form_data'] = dict(saved.get('form_data') or {}, **form)
    data['delivery'] = dict(delivery, status='batched', detail='batch file %s' % name)
    data['edits'] = list(saved.get('edits') or []) + [{
        'at': now, 'by': who, 'where': where['where'], 'result': result, 'batch': name, 'changes': changes}]
    try:
        _write_saved(filename, data)
    except OSError:
        current_app.logger.exception('could not write the edited record for message %s', seq)
    message_log.append('edited', seq=seq, station=station, by=who, where=where['where'], result=result,
                       batch=name, changes=changes, from_name=new.get('signature', ''),
                       to_name=(new.get('addressee') or {}).get('name', ''), to_place=_place(new))
    boxes = ', '.join(c['box'] for c in changes)
    if result == 'batch_not_resent':
        message_log.append('edit_failed', seq=seq, station=station, by=who,
                           detail='batch file %s corrected but Pat did not take it back yet: %s; tried again every '
                                  'minute' % (name, str(detail)[:150]))
        flash('Message %s changed (%s) in batch file %s, but Pat did not take the file back yet (%s). It is tried '
              'again every minute; until then it waits in the batch folder.' % (seq, boxes, name, str(detail)[:120]),
              'warning')
    else:
        flash('Message %s changed: %s. Batch file %s written again with the same numbers%s.' % (
            seq, boxes, name, ' and put back in the Winlink outbox' if result == 'batch_replaced' else ''),
            'success')
    return redirect(_back())
