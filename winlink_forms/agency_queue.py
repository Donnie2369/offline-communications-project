"""Served-agency forms out by Winlink, Delete for every waiting message, and UTC/local times
(2026-10-18 20:49–20:57; list in the project note pending-changes-20261018).

1. Every served-agency form waiting to send is in Pat's outbox, so the next
   Winlink connection collects it (public singles already are; batch files go
   once they are built).  A form Pat did not take is posted again every
   minute, and the Manager's red banner says so until it is in.  Each posted
   copy's Pat message id is kept, so:
     * a Winlink pickup of it marks the form collected (it leaves Waiting to
       Send; Sent Messages shows the station);
     * a download by hand takes Pat's copy back out (Pat's Archive), so the
       form is not handed over twice.
2. Delete on every waiting message, served agency and public, with a
   confirmation and an optional reason.  Nothing is thrown away: the message is
   kept and marked deleted, Pat's copy goes to its Archive, and Sent Messages,
   the message log and the ICS-309 say who deleted it and when.
3. Times on the Manager in UTC or local time (a station-wide choice beside
   °C/°F).  Times are stored in UTC; pages mark each one (``|ktime``) and the
   viewer's browser shows it in its own local time when "Local" is chosen.
   The ICS-309 and radiograms stay in UTC.
"""

import copy
import fcntl
import glob
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from flask import (Blueprint, current_app, flash, redirect, request, session,
                   url_for)
from markupsafe import Markup, escape

import message_log

agency_queue_bp = Blueprint('agency_queue', __name__)

STATE = 'agency_queue.json'


# --- small helpers --------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def _records() -> str:
    return current_app.config['SUBMISSION_RECORDS_FOLDER']


def _saved() -> str:
    return current_app.config['SUBMISSIONS_FOLDER']


def _read(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path: str, data) -> None:
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


@contextmanager
def _lock():
    import manager_settings
    with open(os.path.join(manager_settings.data_folder(), '.agency_queue.lock'), 'a') as f:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _who() -> str:
    return session.get('username', '') or session.get('role', '') or 'operator'


def _pat_on() -> bool:
    import kit_kind      # 30 Oct 2026 : USB-stick-only Pi kit: PAT_SEND_ON_SAVE counts as off
    if not kit_kind.pat_send_on_save(current_app.config):
        return False
    try:
        import handoff_view
        return not handoff_view.enabled()
    except Exception:
        return True


# --- the submission log beside each saved form ----------------------------------------

def log_path(name: str) -> Optional[str]:
    """The submission log written when ``name`` was saved, or None."""
    p = os.path.join(_records(), 'submission_log_%s.json' % os.path.splitext(name)[0])
    if os.path.exists(p):
        return p
    for path in glob.glob(os.path.join(_records(), 'submission_log_*.json')):
        if (_read(path, {}) or {}).get('filename') == name:
            return path
    return None


def sub_log(name: str) -> Dict:
    p = log_path(name)
    return (_read(p, {}) or {}) if p else {}


def _set_log(name: str, **changes) -> None:
    p = log_path(name) or os.path.join(_records(), 'submission_log_%s.json' % os.path.splitext(name)[0])
    data = _read(p, {}) or {'filename': name}
    data.update(changes)
    _write(p, data)


# --- Pat ------------------------------------------------------------------------------

def _listing() -> Optional[List[Dict]]:
    import outbox_view
    return outbox_view._pat_outbox_listing()


def _claimed() -> set:
    out = set()
    for path in glob.glob(os.path.join(_records(), 'submission_log_*.json')):
        mid = ((_read(path, {}) or {}).get('pat') or {}).get('mid')
        if mid:
            out.add(mid)
    return out


def _find_mid(subject: str, listing: Optional[List[Dict]] = None) -> str:
    """Pat's id for the copy just posted: in the outbox with this subject, not already someone else's."""
    listing = _listing() if listing is None else listing
    if not listing or not subject:
        return ''
    claimed = _claimed()
    found = [str(i.get('MID') or '') for i in listing
             if str(i.get('Subject') or '').strip() == subject.strip() and str(i.get('MID') or '') not in claimed]
    return found[-1] if found else ''


def after_save(name: str, pat_result: Optional[Dict]) -> None:
    """Called by /save_text once the form is saved: note whether Pat took it, and Pat's id for it."""
    if not pat_result:
        _set_log(name, pat={'ok': False, 'tries': 0, 'detail': 'not posted when saved', 'at': _now()})
        return
    ok = bool(pat_result.get('success'))
    _set_log(name, pat={'ok': ok, 'subject': pat_result.get('subject', ''), 'tries': 1, 'at': _now(),
                        'to': str(pat_result.get('to') or '')[:200],          # 2026-10-29: the For column
                        'mid': _find_mid(pat_result.get('subject', '')) if ok else '',
                        'detail': '' if ok else str(pat_result.get('response') or '')[:200]})


def _post(name: str, content: str, listing: Optional[List[Dict]] = None) -> Tuple[bool, str, str, str]:
    """Make sure one waiting form is in Pat's outbox. Returns (ok, subject, mid, detail).

    Pat builds the message first; if a copy with that subject is already in the
    outbox and belongs to no other form, it is this form's (posted before this
    update, or posted but not noted), so nothing is posted twice.
    """
    import agency_edit
    import form_view
    form_rel = form_view.form_for_saved(name) or ''
    if not form_rel:
        return False, '', '', 'the form it was made with is not in the forms library'
    try:
        ok, fi, subject, body, err = agency_edit._pat_build(content, form_rel)
    except ValueError:
        return False, '', '', 'not Winlink form data'
    if not ok:
        return False, '', '', err
    mid = _find_mid(subject, listing)
    if mid:
        return True, subject, mid, ''
    ok, detail = agency_edit._pat_post(fi, subject, body)
    if not ok:
        return False, subject, '', str(detail)[:200]
    return True, subject, _find_mid(subject), ''


def _archive(mid: str) -> Tuple[bool, str]:
    import edit_view
    return edit_view._archive(mid)


def _sent_mids() -> Dict[str, Dict]:
    """Pat ids handed to a station, with who and when."""
    import outbox_view
    import pat_pickup
    out = {}
    try:
        for ex in outbox_view._exchanges():
            who = pat_pickup._remote_call(ex)
            for mid in ex.get('sent') or []:
                out.setdefault(str(mid), {'who': who, 'at': ex.get('log_time', '')[:19]})
    except Exception:
        current_app.logger.exception('could not read Pat\'s record of pickups')
    return out


def run_pass() -> Dict:
    """Once a minute: post what Pat lacks, mark what a station collected, withdraw what went by hand."""
    result = {'posted': 0, 'failed': 0, 'collected': 0, 'withdrawn': 0}
    with _lock() as got:
        if not got or not _pat_on():
            return result
        listing = _listing()
        if listing is None:
            return result
        in_pat = {str(i.get('MID') or '') for i in listing}
        sent = _sent_mids()
        waiting = {n for n in os.listdir(_saved()) if n.endswith('.txt')} if os.path.isdir(_saved()) else set()

        for path in glob.glob(os.path.join(_records(), 'submission_log_*.json')):
            log = _read(path, {}) or {}
            name, pat = log.get('filename', ''), log.get('pat')
            if not name or not isinstance(pat, dict) or log.get('done'):
                continue
            mid = pat.get('mid') or ''
            if name not in waiting:
                # Gone from waiting (downloaded by hand, deleted): Pat's copy must not go too.
                if mid and mid in in_pat:
                    ok, detail = _archive(mid)
                    message_log.append('agency_withdrawn' if ok else 'pat_withdraw_failed', file=name,
                                       form=log.get('form_name', '').rsplit('/', 1)[-1], mid=mid,
                                       detail='' if ok else str(detail)[:200])
                    result['withdrawn'] += 1 if ok else 0
                    if not ok:
                        continue
                log['done'] = 'left waiting'
                _write(path, log)
                continue
            if mid and mid in sent:
                _collected(name, log, path, sent[mid])
                result['collected'] += 1
                continue
            if pat.get('ok') and (not mid or mid in in_pat):
                if not mid:
                    mid = _find_mid(pat.get('subject', ''), listing)
                    if mid:
                        pat['mid'] = mid
                        _write(path, dict(log, pat=pat))
                continue
            # Not in Pat's outbox (never taken, or lost): post it again.
            try:
                with open(os.path.join(_saved(), name), encoding='utf-8') as f:
                    content = f.read()
            except OSError:
                continue
            ok, subject, mid, detail = _post(name, content, listing)
            pat = {'ok': ok, 'subject': subject, 'tries': int(pat.get('tries') or 0) + 1, 'at': _now(),
                   'detail': detail, 'mid': mid}
            _write(path, dict(log, pat=pat))
            if ok:
                result['posted'] += 1
                message_log.append('agency_pat_posted', file=name, subject=subject, detail='posted again')
            else:
                result['failed'] += 1
        # Forms saved before this update (no Pat note at all): post them too.
        for name in waiting:
            if 'pat' not in sub_log(name):
                _set_log(name, pat={'ok': False, 'tries': 0, 'detail': 'saved before Winlink tracking', 'at': _now()})
    return result


def _collected(name: str, log: Dict, path: str, how: Dict) -> None:
    src = os.path.join(_saved(), name)
    try:
        with open(src, encoding='utf-8') as f:
            content = f.read()
    except OSError:
        content = ''
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    rec = os.path.join(_records(), '%s_collected_%s.json' % (stamp, re.sub(r'[^A-Za-z0-9_.-]', '_', name[:-4])))
    _write(rec, {'original_filename': name, 'form_data': {'content': content}, 'collected': how,
                 'sender': log.get('sender') or {}, 'timestamp': datetime.now().isoformat()})
    try:
        os.remove(src)
    except OSError:
        pass
    log['done'] = 'collected'
    _write(path, log)
    message_log.append('agency_collected', file=name, who=how.get('who', ''), mid=(log.get('pat') or {}).get('mid', ''))


# --- what Waiting to Send shows --------------------------------------------------------

def _form_label(content: str, name: str) -> str:
    try:
        data = json.loads(content)
        v = ' '.join(str(data.get('Templateversion') or '').split()) if isinstance(data, dict) else ''
    except ValueError:
        v = ''
    if v:
        m = re.match(r'^(ICS[\s-]?\d+\w*)', v, re.IGNORECASE)
        return m.group(1).upper().replace(' ', '-') if m else v
    return name.rsplit('-', 5)[0].replace('_Initial', '').replace('_', ' ')


@agency_queue_bp.app_template_global('agency_rows')
def agency_rows(by_hand: List[Dict]) -> List[Dict]:
    """The served-agency table: form, last name, agency, ID, saved, Winlink outbox state."""
    rows = []
    listing = None
    pat_on = False
    try:
        pat_on = _pat_on()
        listing = _listing() if pat_on else None
    except Exception:
        pass
    in_pat = {str(i.get('MID') or '') for i in listing or []}
    subjects = [str(i.get('Subject') or '').strip() for i in listing or []]
    for f in by_hand:
        name = f['filename']
        log = sub_log(name)
        s = log.get('sender') or {}
        try:
            with open(os.path.join(_saved(), name), encoding='utf-8') as fh:
                content = fh.read(20000)
        except OSError:
            content = ''
        pat = log.get('pat') or {}
        if not pat_on:
            state = ('off', 'USB hand-off / download only')
        elif listing is None:
            state = ('unknown', 'Pat not answering')
        elif (pat.get('mid') and pat['mid'] in in_pat) or (pat.get('ok') and not pat.get('mid')
                                                             and pat.get('subject', '').strip() in subjects):
            state = ('in', 'In the Winlink outbox')
        else:
            state = ('out', 'NOT in the Winlink outbox: retrying every minute'
                     + ((' (%s)' % pat['detail']) if pat.get('detail') else ''))
        # 2026-10-29 (note 26): the same columns as the public list: number, the form's own urgency if it
        # has one, who it is for, and how long it has waited (yellow at 15 minutes, red at 30).
        import outbox_view
        # The file's own time, in UTC (the record's 'timestamp' is the program's local time).
        try:
            saved_when = datetime.strptime(str(f.get('modified') or ''), '%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)
        except ValueError:
            saved_when = None
        rows.append(dict(f, form=_form_label(content, name),
                         last=s.get('last') or (('operator %s' % s['operator']) if s.get('operator') else ''),
                         first=s.get('first', ''), agency=s.get('agency', ''), agency_id=s.get('id', ''),
                         saved_iso=log.get('timestamp', ''), pat_state=state[0], pat_text=state[1],
                         seq=log.get('seq'), precedence=_form_precedence(content),
                         to=str(pat.get('to') or _form_to(content) or ''),
                         wait=outbox_view._wait_fields(saved_when)))
    return rows


_PREC_LINE = re.compile(r'^\s*(?:precedence|priority|prec)\s*[:=]\s*([A-Za-z ]{1,20})\s*$', re.I | re.M)
_TO_LINE = re.compile(r'^\s*(?:to|msgto|mailthisto|sendto)\s*[:=]\s*(\S[^\r\n]{0,120})$', re.I | re.M)


def _form_precedence(content: str) -> str:
    """The form's own urgency, when it has such a field (many forms, such as the ICS-213, have none)."""
    m = _PREC_LINE.search(content or '')
    return m.group(1).strip().upper() if m else ''


def _form_to(content: str) -> str:
    m = _TO_LINE.search(content or '')
    return m.group(1).strip() if m else ''


@agency_queue_bp.app_template_global('agency_orphans')
def agency_orphans(rows: List[Dict]) -> List[Dict]:
    """Served-agency or other messages in Pat's outbox that belong to no waiting form (2026-10-18 21:40).

    Each waiting form's own copy shows in its row (Winlink outbox column), so
    only these are listed, as a warning: something put in Pat another way, or
    a form that left Waiting to Send while its copy stayed.  What to do about
    them is still to be decided with the owner.
    """
    mids, subjects = set(), set()
    waiting = set(os.listdir(_saved())) if os.path.isdir(_saved()) else set()
    for path in glob.glob(os.path.join(_records(), 'submission_log_*.json')):
        log = _read(path, {}) or {}
        pat = log.get('pat') or {}
        if log.get('filename') not in waiting or not isinstance(pat, dict):
            continue
        if pat.get('mid'):
            mids.add(pat['mid'])
        elif pat.get('ok') and pat.get('subject'):
            subjects.add(pat['subject'].strip())
    return [r for r in rows if r.get('mid') not in mids and (r.get('subject') or '').strip() not in subjects]


def banner() -> Optional[str]:
    """Red banner line: served-agency forms that are not in the Winlink outbox."""
    try:
        if not _pat_on():
            return None
        listing = _listing()
        if listing is None:
            return None
        in_pat = {str(i.get('MID') or '') for i in listing}
        subjects = [str(i.get('Subject') or '').strip() for i in listing]
        missing = 0
        for name in os.listdir(_saved()):
            if not name.endswith('.txt'):
                continue
            pat = sub_log(name).get('pat') or {}
            if (pat.get('mid') and pat['mid'] in in_pat) or (pat.get('ok') and pat.get('subject', '').strip() in subjects):
                continue
            missing += 1
        if missing:
            return ('%d served-agency form%s NOT in the Winlink outbox, so a Winlink connection would not collect '
                    '%s (retried every minute; see Waiting to Send)' % (missing, '' if missing == 1 else 's',
                                                                          'it' if missing == 1 else 'them'))
    except Exception:
        current_app.logger.exception('could not check served-agency forms against Pat')
    return None


# --- Delete ----------------------------------------------------------------------------

def _login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


def _back():
    return redirect(url_for('manager', tab='waiting'))


def _reason() -> str:
    return ' '.join((request.form.get('reason') or '').split())[:200]


@agency_queue_bp.route('/manager/delete/agency/<name>', methods=['POST'])
@_login_required
def delete_agency(name):
    ok, msg = delete_agency_file(name, _who(), _reason())
    flash(msg, {True: 'success', False: 'error'}.get(ok, 'info'))
    return _back()


def delete_agency_file(name, by, why):
    """Delete one waiting served-agency form, as its Delete button does.  (True|False, plain-words result).
    Shared with Clear Waiting to Send (2026-10-29)."""
    import form_view
    if not form_view._safe_name(name) or not name.endswith('.txt') or not os.path.isfile(os.path.join(_saved(), name)):
        return False, ('That served-agency form is no longer waiting (collected or downloaded), so nothing was deleted.')
    log = sub_log(name)
    mid = (log.get('pat') or {}).get('mid') or ''
    if mid:
        listing = _listing()
        if listing is None:
            return False, ('Nothing deleted: Pat (Winlink) is not answering, so its copy cannot be taken back. Try again in a '
                  'minute.')
        if mid in {str(i.get('MID') or '') for i in listing}:
            ok, detail = _archive(mid)
            if not ok:
                return False, ('Nothing deleted: Pat would not take its copy back out of the outbox (%s).' % str(detail)[:120])
    src = os.path.join(_saved(), name)
    with open(src, encoding='utf-8') as f:
        content = f.read()
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    _write(os.path.join(_records(), '%s_deleted_%s.json' % (stamp, re.sub(r'[^A-Za-z0-9_.-]', '_', name[:-4]))),
           {'original_filename': name, 'form_data': {'content': content}, 'sender': log.get('sender') or {},
            'deleted': {'by': by, 'at': _now(), 'reason': why}, 'timestamp': datetime.now().isoformat()})
    os.remove(src)
    if log_path(name):
        _set_log(name, done='deleted')
    import agency_login
    message_log.append('deleted', file=name, form=_form_label(content, name), by=by, reason=why,
                       sender=agency_login.sender_text(log.get('sender') or {}))
    return True, ('Served-agency form %s deleted%s. It will not be sent; Sent Messages records who deleted it.'
                  % (_form_label(content, name), (' (%s)' % why) if why else ''))


@agency_queue_bp.route('/manager/delete/public/<filename>', methods=['POST'])
@_login_required
def delete_public(filename):
    ok, msg = delete_public_file(filename, _who(), _reason())
    flash(msg, {True: 'success', False: 'error'}.get(ok, 'info'))
    return _back()


def delete_public_file(filename, by, why):
    """Delete one waiting public message, as its Delete button does.  (True|False|None, plain-words result);
    None = it was already deleted.  Shared with Clear Waiting to Send (2026-10-29)."""
    import edit_view
    import form_view
    import pat_pickup
    import rri_batch
    import rri_radiogram as rg
    from rri_store import BATCHED, PENDING, REVIEW
    saved = form_view._public_record(filename)
    if saved is None:
        return False, ('No such message.')
    seq = saved.get('seq')
    if (saved.get('delivery') or {}).get('status') == 'deleted':
        return None, ('Message %s was already deleted.' % seq)
    where = edit_view.locate(saved)
    w = where['where']
    if w not in edit_view.EDITABLE:
        return False, ('Message %s was not deleted. %s' % (seq, where.get('why', '')))
    now = _now()
    store = rri_batch._store()
    detail = ''
    if w in ('queue', 'held'):
        with store.queue_lock():
            rec = store.get(where['record']['id'])
            if rec is None or rec['status'] not in (PENDING, REVIEW):
                return False, ('Message %s was not deleted: it was packed into a batch file just now. Try again.' % seq)
            rec.update(batch_id=None, dropped_utc=now, dropped_by=by, deleted_reason=why)
            store.move(rec, BATCHED)
    elif w == 'in_pat':
        ok, d = _archive(where['mid'])
        if not ok:
            return False, ('Message %s was NOT deleted: Pat would not take it back out of the outbox (%s).' % (seq, str(d)[:120]))
    elif w in ('batch_folder', 'batch_pat'):
        meta = where['meta']
        with store.queue_lock():
            meta_now = store.batch_meta(meta['batch_id'])
            if meta_now is None or not os.path.exists(store.batch_path(meta_now)):
                return False, ('Message %s was not deleted: batch file %s was collected just now.' % (seq, meta.get('filename')))
            if w == 'batch_pat':
                ok, d = _archive(where['mid'])
                if not ok:
                    return False, ('Message %s was NOT deleted: Pat would not take batch file %s back (%s).'
                          % (seq, meta.get('filename'), str(d)[:120]))
            rec = store.get(where['record']['id'])
            rest = [r for r in store.list(BATCHED) if r.get('batch_id') == meta['batch_id']
                    and not r.get('dropped_utc') and r.get('id') != rec.get('id')]
            rec.update(dropped_utc=now, dropped_by=by, deleted_reason=why, deleted_from_batch=meta['batch_id'])
            store.put(rec, BATCHED)
            if rest:
                content = rg.build_batch(rest)
                path = store.batch_path(meta_now)
                tmp = path + '.del.tmp'
                with open(tmp, 'w', encoding='utf-8', newline='') as f:
                    f.write(content)
                os.replace(tmp, path)
                meta_now['messages'] = [m for m in meta_now.get('messages', []) if m.get('seq') != seq]
                meta_now['count'] = len(rest)
                if w == 'batch_pat':
                    meta_now['repost'] = True
                edit_view.write_batch_meta(store, meta_now)
                detail = 'batch file %s written again without it (%d left)' % (meta_now.get('filename'), len(rest))
            else:
                store.mark_batch_sent(meta['batch_id'], note='every message in it was deleted')
                detail = 'batch file %s had no other messages; it was set aside' % meta_now.get('filename')
        if rest and w == 'batch_pat':
            ok, d, subject = pat_pickup.post_batch(meta_now, content)
            if ok:
                edit_view.clear_repost(meta_now['batch_id'])
                message_log.append('batch_pat_posted', batch_id=meta_now['batch_id'], batch=meta_now.get('filename'),
                                   seqs=[m.get('seq') for m in meta_now.get('messages', [])],
                                   to=__import__('direct_rri_welfare')._to_addr(), match=subject,
                                   match_file=meta_now.get('filename'), detail='posted again after message %s was deleted' % seq)
            else:
                detail += '; Pat did not take it back yet, tried again every minute'
    # 'failed' (never reached Pat) and 'usb' (waiting for a stick): nothing to take back.
    data = dict(saved)
    data['delivery'] = dict(saved.get('delivery') or {}, status='deleted', detail='deleted by %s' % by)
    data['deleted'] = {'by': by, 'at': now, 'reason': why, 'where': w}
    edit_view._write_saved(filename, data)
    rec = data.get('record') or {}
    message_log.append('deleted', seq=seq, by=by, reason=why, where=w, detail=detail,
                       to_name=(rec.get('addressee') or {}).get('name', ''))
    return True, ('Message %s deleted%s. It will not be sent; Sent Messages records who deleted it.%s'
                  % (seq, (' (%s)' % why) if why else '', (' ' + detail[0].upper() + detail[1:] + '.') if detail else ''))


# --- UTC or local times ---------------------------------------------------------------

def time_display() -> str:
    try:
        import manager_settings
        return manager_settings.load().get('time_display', 'utc')
    except Exception:
        return 'utc'


@agency_queue_bp.app_template_global('time_display')
def _time_display_global():
    return time_display()


def _ktime_parts(value):
    """('2026-10-18T21:05:00Z', '2026-10-18 21:05') from a stored UTC time, or ('', text)."""
    text = str(value or '').strip()
    t = text.replace('Z', '').replace('T', ' ')[:16]
    if re.match(r'^\d{4}-\d\d-\d\d \d\d:\d\d$', t):
        return t.replace(' ', 'T') + ':00Z', t
    return '', text


@agency_queue_bp.app_template_filter('ktime')
def ktime(value) -> Markup:
    """A UTC time, marked so the page can show it in local time when that is chosen."""
    iso, t = _ktime_parts(value)
    if not t:
        return Markup('')
    if not iso:
        return escape(t) if not re.match(r'^\d\d:\d\d', t) else Markup('%s UTC' % escape(t))
    return Markup('<span class="ktime" data-utc="%s">%s UTC</span>' % (iso, escape(t)))


@agency_queue_bp.app_template_filter('kiso')
def kiso(value) -> str:
    """For an element that cannot hold a span (a drop-down option): its data-utc value."""
    return _ktime_parts(value)[0]


@agency_queue_bp.app_template_filter('kplain')
def kplain(value) -> str:
    """'2026-10-18 21:05 UTC' as plain text; the page swaps it for local time inside a data-utc element."""
    iso, t = _ktime_parts(value)
    return ('%s UTC' % t) if iso else t


@agency_queue_bp.route('/manager/time-display', methods=['POST'])
@_login_required
def set_time_display():
    import manager_settings
    choice = request.form.get('time_display', '')
    try:
        manager_settings.save({'time_display': choice})
    except ValueError as e:
        flash(str(e), 'error')
        return redirect(url_for('manager', tab='system'))
    flash('Times now show in %s.' % ('your local time' if choice == 'local' else 'UTC'), 'success')
    return redirect(url_for('manager', tab='system') + '#netwatchCard')
