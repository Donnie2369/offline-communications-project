"""Every message number given out, and where that message is now.

The owner, 2026-10-17: the point is getting the messages out, so nobody may
believe they have them all while one is missing.

A number is given out the moment the public form accepts a message
(``seq.txt`` in the batch store).  For each number from "count from" (the
first number of this event) up to the last one given out, this works out
where the message is, from the message log and the batch queue together:

  gone      collected over Winlink, or downloaded by hand
  waiting   in the queue, in a batch file, or in the Winlink outbox
  attention held for an address check, or Pat would not take it
  dropped   an operator dropped it on purpose
  missing   nothing accounts for it: shown in red, here, on the Manager's
            banner and in the ICS-309

2026-10-25 (usbcopy): served-agency forms take numbers from the same counter
(``agency_saved`` carries the number).  Their rows follow the form's own file:
collected over Winlink, downloaded by hand, deleted, or still waiting.

"Count from" is kept in the data folder (``numbers_check.json``); until it is
set, the check starts at the lowest number in the message log.
"""

import json
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional

from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, session, url_for)

import message_log

message_numbers_bp = Blueprint('message_numbers', __name__)

SETTINGS = 'numbers_check.json'
MOST = 5000          # never more rows than this in one check

LEVEL_ORDER = {'missing': 0, 'attention': 1, 'waiting': 2, 'dropped': 3, 'gone': 4, 'cleared': 5}
LEVEL_LABEL = {'missing': 'Unaccounted for', 'attention': 'Needs an operator', 'waiting': 'Still here, waiting',
               'dropped': 'Dropped on purpose', 'gone': 'Gone out', 'cleared': 'Old record cleared'}


# --- inputs --------------------------------------------------------------------

def _store():
    import rri_batch
    return rri_batch._store()


def next_number() -> Optional[int]:
    """The number the next message will get, without using it up."""
    try:
        with open(os.path.join(_store().root, 'seq.txt')) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def _settings_path() -> str:
    import manager_settings
    return os.path.join(manager_settings.data_folder(), SETTINGS)


def count_from() -> Optional[int]:
    try:
        with open(_settings_path(), encoding='utf-8') as f:
            value = json.load(f).get('from')
        return int(value) if value not in (None, '') else None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def _set_count_from(value: Optional[int], by: str) -> None:
    path = _settings_path()
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'from': value, 'by': by,
                   'at': datetime.now(timezone.utc).replace(microsecond=0).isoformat()}, f)
    os.replace(tmp, path)


def _queue_index() -> Dict[int, Dict]:
    """Message number -> its record in the batch queue (pending, held or batched)."""
    from rri_store import BATCHED, PENDING, REVIEW
    store = _store()
    found = {}
    for state in (BATCHED, REVIEW, PENDING):          # a later state wins on a duplicate
        try:
            records = store.list(state)
        except OSError:
            continue
        for r in records:
            if r.get('seq') is not None:
                found[r['seq']] = r
    return found


def _by_seq(log: List[Dict]) -> Dict[int, List[Dict]]:
    out: Dict[int, List[Dict]] = {}
    for e in log:
        seqs = list(e.get('seqs') or [])
        if e.get('seq') is not None:
            seqs.append(e['seq'])
        for s in seqs:
            try:
                out.setdefault(int(s), []).append(e)
            except (TypeError, ValueError):
                continue
    return out


# --- one number ----------------------------------------------------------------

def _agency_context() -> Dict:
    """What the served-agency rows need: which forms still wait, and which were downloaded or collected."""
    base = current_app.config.get('SUBMISSIONS_FOLDER') or ''
    waiting, gone = set(), set()
    try:
        for n in os.listdir(base):
            if n.endswith('.txt'):
                waiting.add(n)
            elif n.endswith('.json') and ('_downloaded_' in n or '_collected_' in n):
                gone.add(n.split('_downloaded_' if '_downloaded_' in n else '_collected_', 1)[1][:-5])
    except OSError:
        pass
    records = current_app.config.get('SUBMISSION_RECORDS_FOLDER') or ''
    try:
        for n in os.listdir(records):
            if n.endswith('.json') and '_collected_' in n:
                gone.add(n.split('_collected_', 1)[1][:-5])
    except OSError:
        pass
    return {'waiting': waiting, 'gone': gone}


def _agency_row(n: int, saved: Dict, events: List[Dict], ctx: Dict) -> Dict:
    from werkzeug.utils import secure_filename
    name = saved.get('file') or ''
    row = {'seq': n, 'filed': saved.get('at', ''), 'from': saved.get('sender', ''),
           'to': 'Served-agency form %s' % (saved.get('form') or name), 'place': '', 'kind': 'agency', 'file_name': name}

    def at(e):
        return str(e.get('at', ''))[:16].replace('T', ' ')
    for e in events:
        ev = e.get('event')
        if ev == 'deleted':
            row.update(level='dropped', where='Deleted by %s, %s UTC%s: will not be sent' % (
                e.get('by') or 'an operator', at(e), (' (%s)' % e['reason']) if e.get('reason') else ''))
            return row
        if ev == 'agency_collected':
            row.update(level='gone', where='Collected over Winlink by %s, %s UTC' % (e.get('who') or 'a station', at(e)))
            return row
        if ev == 'agency_downloaded':
            row.update(level='gone', where='Downloaded by hand by %s, %s UTC' % (e.get('who') or 'an operator', at(e)))
            return row
        if ev == 'usb_copied':
            row.update(level='gone', where='Copied to USB stick %s (hand-off), %s UTC' % (e.get('stick', ''), at(e)))
            return row
    if name in ctx['waiting']:
        posted = saved.get('pat') == 'posted' or any(e.get('event') == 'agency_pat_posted' for e in events)
        row.update(level='waiting', where='Served-agency form waiting to send%s' % (
            ', in the Winlink outbox' if posted else ''))
        return row
    stem = secure_filename(name[:-4] if name.endswith('.txt') else name)
    stem2 = __import__('re').sub(r'[^A-Za-z0-9_.-]', '_', name[:-4] if name.endswith('.txt') else name)
    if stem in ctx['gone'] or stem2 in ctx['gone']:
        row.update(level='gone', where='Served-agency form downloaded or collected (no time recorded)')
        return row
    row.update(level='missing', where='Served-agency form %s is no longer waiting and nothing records where it went' % name)
    return row


def _row(n: int, events: List[Dict], record: Optional[Dict], outbox_ids, sent_ids, purged: bool,
         agency_events: Optional[Dict[str, List[Dict]]] = None, agency_ctx: Optional[Dict] = None) -> Dict:
    from rri_store import BATCHED, PENDING, REVIEW
    saved = next((e for e in events if e.get('event') == 'agency_saved'), None)
    if saved is not None and agency_ctx is not None:
        # Served-agency file names are only unique to the minute: once a form has left, a new one can get
        # the same name.  Only what happened to the file after THIS form was saved, until the next one, counts.
        same = (agency_events or {}).get(saved.get('file') or '', [])
        pos = next((i for i, e in enumerate(same) if e is saved), None)
        if pos is not None:
            nxt = next((i for i in range(pos + 1, len(same)) if same[i].get('event') == 'agency_saved'), len(same))
            same = same[pos + 1:nxt]
        row = _agency_row(n, saved, same, agency_ctx)
        noted = [e for e in events if e.get('event') == 'number_noted']
        if row['level'] == 'missing' and noted:
            row.update(level='dropped', where='Accounted for by %s: %s (was: %s)' % (
                noted[-1].get('by') or 'an operator', noted[-1].get('detail') or '', row['where']))
        return row
    filed = None
    names = {}
    for e in events:
        if e.get('event') == 'filed':
            filed = e
            names = {k: e.get(k, '') for k in ('from_name', 'to_name', 'to_place')}
        elif e.get('event') == 'edited':
            names.update({k: e[k] for k in ('from_name', 'to_name', 'to_place') if e.get(k)})
    if record and not names.get('to_name'):
        a = record.get('addressee') or {}
        names = {'from_name': record.get('signature', ''), 'to_name': a.get('name', ''),
                 'to_place': ' '.join(x for x in [a.get('city', ''), (record.get('route') or {}).get('state') or ''] if x)}
    row = {'seq': n, 'filed': (filed or {}).get('at', '') or (record or {}).get('filed_utc', ''),
           'from': names.get('from_name', ''), 'to': names.get('to_name', ''), 'place': names.get('to_place', '')}

    noted = [e for e in events if e.get('event') == 'number_noted']

    def done(level, where):
        if level == 'missing' and noted:
            # An operator looked into it and said what became of it.
            level, where = 'dropped', 'Accounted for by %s, %s UTC: %s (was: %s)' % (
                noted[-1].get('by') or 'an operator', str(noted[-1].get('at', ''))[:16].replace('T', ' '),
                noted[-1].get('detail') or '', where)
        row.update(level=level, where=where)
        return row

    # Deleted on Waiting to Send (2026-10-18, agency_queue.py): who and why.
    for e in events:
        if e.get('event') == 'deleted':
            return done('dropped', 'Deleted by %s, %s UTC%s: will not be sent'
                        % (e.get('by') or 'an operator', str(e.get('at', ''))[:16].replace('T', ' '),
                           (' (%s)' % e['reason']) if e.get('reason') else ''))

    # Taken by a station: the first taking counts.
    for e in events:
        if e.get('event') == 'picked_up':
            what = ('in batch file %s' % e['batch']) if e.get('batch') else 'on its own'
            return done('gone', 'Collected over Winlink by %s (%s), %s UTC'
                        % (e.get('who') or 'a station', what, str(e.get('at', ''))[:16].replace('T', ' ')))
        if e.get('event') == 'downloaded':
            return done('gone', 'Downloaded by hand by %s in batch file %s, %s UTC'
                        % (e.get('who') or 'an operator', e.get('batch', ''), str(e.get('at', ''))[:16].replace('T', ' ')))
        if e.get('event') == 'usb_copied':
            return done('gone', 'Copied to USB stick %s by %s, %s UTC'
                        % (e.get('stick', ''), e.get('by') or 'an operator', str(e.get('at', ''))[:16].replace('T', ' ')))

    if record is not None:
        status = record.get('status')
        if status == PENDING:
            return done('waiting', 'In the queue for a batch file')
        if status == REVIEW:
            return done('attention', 'Held: the address needs checking (fix it on Waiting to Send)')
        if status == BATCHED:
            if record.get('dropped_utc'):
                return done('dropped', 'Dropped by %s, %s UTC: will not be sent'
                            % (record.get('dropped_by') or 'an operator', str(record['dropped_utc'])[:16].replace('T', ' ')))
            batch_id = record.get('batch_id') or ''
            posted = any(e.get('event') == 'batch_pat_posted' and e.get('batch_id') == batch_id for e in events)
            name = next((e.get('batch') for e in events if e.get('batch_id') == batch_id and e.get('batch')), batch_id)
            if batch_id in outbox_ids:
                if posted:
                    return done('waiting', 'In batch file %s, in the Winlink outbox' % name)
                return done('waiting', 'In batch file %s, in the batch folder' % name)
            if batch_id in sent_ids:
                return done('gone', 'Batch file %s was collected from the batch folder' % name)
            if posted:
                return done('waiting', 'In batch file %s: Pat had it; the pickup is not logged yet' % name)
            return done('missing', 'Batch file %s is no longer in the batch folder and no pickup is recorded'
                        % name)

    # Single-message mode: Pat's outbox.
    last = None
    for e in events:
        if e.get('event') in ('pat_posted', 'pat_failed', 'queued', 'held', 'batched', 'dropped', 'handoff_queued'):
            last = e
    if last is not None:
        ev = last.get('event')
        if ev == 'pat_posted':
            return done('waiting', 'In the Winlink outbox, waiting for a station')
        if ev == 'pat_failed':
            why = ' '.join(str(last.get('detail') or '').split())[:160]
            return done('attention', 'Pat would not take it when it was filed%s; the sender was asked to try '
                                     'again. Open Edit to send it now, or check it was sent again.'
                        % ((' (Pat said: %s)' % why) if why else ''))
        if ev == 'handoff_queued':
            return done('waiting', 'Kept for the USB hand-off: waiting for a stick')
        if ev == 'dropped':
            return done('dropped', 'Dropped by %s: will not be sent' % (last.get('by') or 'an operator'))
        return done('missing', 'The log says it was %s, but it is not in the queue'
                    % message_log.EVENT_LABELS.get(ev, ev).lower())
    if filed is not None:
        return done('missing', 'Filed, but never reached the queue or the Winlink outbox')
    if purged:
        return done('cleared', 'Old record cleared out')
    return done('missing', 'Number given out, but nothing about this message was saved')


# --- the check -----------------------------------------------------------------

def check(first: Optional[int] = None, last: Optional[int] = None) -> Dict:
    """Every number from ``first`` (count from) to ``last`` (the last given out)."""
    log = message_log.read()
    events = _by_seq(log)
    nxt = next_number()
    filed_seqs = sorted(s for s, es in events.items() if any(e.get('event') in ('filed', 'agency_saved') for e in es))
    start = first if first is not None else count_from()
    if start is None:
        start = filed_seqs[0] if filed_seqs else (nxt or 1)
    end = last if last is not None else ((nxt - 1) if nxt else (filed_seqs[-1] if filed_seqs else start - 1))
    if filed_seqs and last is None:
        end = max(end, filed_seqs[-1])
    clipped = False
    if end - start + 1 > MOST:
        start, clipped = end - MOST + 1, True
    index = _queue_index()
    store = _store()
    outbox_ids = {m.get('batch_id') for m in store.list_outbox()}
    sent_ids = set()
    try:
        sent_ids = {n[:-len('.json')] for n in os.listdir(os.path.join(store.spool_root, 'sent'))
                    if n.endswith('.json')}
    except OSError:
        current_app.logger.exception('could not list collected batch files')
    purged = any(e.get('event') == 'purged' for e in log)
    lowest = filed_seqs[0] if filed_seqs else None

    agency_events = _agency_events(log)
    agency_ctx = _agency_context()
    rows = []
    for n in range(start, end + 1):
        was_purged = purged and lowest is not None and n < lowest
        rows.append(_row(n, events.get(n, []), index.get(n), outbox_ids, sent_ids, was_purged, agency_events, agency_ctx))
    counts = {k: 0 for k in LEVEL_ORDER}
    for r in rows:
        counts[r['level']] += 1
    return {'start': start, 'end': end, 'next': nxt, 'rows': rows, 'counts': counts, 'clipped': clipped,
            'count_from': count_from(), 'problems': [r for r in rows if r['level'] in ('missing', 'attention')]}


def _agency_events(log: List[Dict]) -> Dict[str, List[Dict]]:
    out: Dict[str, List[Dict]] = {}
    for e in log:
        if e.get('file') and e.get('event') in ('agency_saved', 'agency_pat_posted', 'agency_collected', 'agency_withdrawn',
                                                 'agency_downloaded', 'agency_edited', 'deleted', 'usb_copied'):
            out.setdefault(e['file'], []).append(e)
    return out


def states(seqs) -> Dict[int, Dict]:
    """Where each of these numbered messages is now (the same rows as the check), for the USB copy
    (2026-10-25).  Any numbers, not only the "count from" range."""
    seqs = sorted({int(x) for x in seqs})
    if not seqs:
        return {}
    log = message_log.read()
    events = _by_seq(log)
    index = _queue_index()
    store = _store()
    outbox_ids = {m.get('batch_id') for m in store.list_outbox()}
    try:
        sent_ids = {n[:-len('.json')] for n in os.listdir(os.path.join(store.spool_root, 'sent')) if n.endswith('.json')}
    except OSError:
        sent_ids = set()
    agency_events = _agency_events(log)
    agency_ctx = _agency_context()
    return {n: _row(n, events.get(n, []), index.get(n), outbox_ids, sent_ids, False, agency_events, agency_ctx)
            for n in seqs}


def summary() -> Dict:
    """Counts only, for the banner and the Waiting to Send box."""
    c = check()
    bad = c['counts']['missing']
    missing = [r['seq'] for r in c['rows'] if r['level'] == 'missing']
    return {'start': c['start'], 'end': c['end'], 'counts': c['counts'], 'bad': bad,
            'attention': c['counts']['attention'], 'missing_numbers': missing[:20],
            'bad_text': ('%d message number%s unaccounted for: %s%s' % (
                bad, '' if bad == 1 else 's', ', '.join(str(s) for s in missing[:10]),
                ' and more' if bad > 10 else '') if bad else '')}


def for_period(start_text: str, end_text: str) -> Dict:
    """The numbers filed in an ICS-309 period, with any gaps between them."""
    def parse(t):
        try:
            return datetime.strptime(str(t)[:16], '%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    since, until = parse(start_text), parse(end_text)
    if until is not None:
        until = until.replace(second=59)
    seqs = sorted(e['seq'] for e in message_log.read(since=since, until=until)
                  if e.get('event') == 'filed' and isinstance(e.get('seq'), int))
    if not seqs:
        return {'start': None, 'end': None, 'rows': [], 'counts': {k: 0 for k in LEVEL_ORDER}, 'problems': []}
    return check(seqs[0], seqs[-1])


# --- pages ---------------------------------------------------------------------

@message_numbers_bp.app_template_global('numbers_summary')
def _numbers_summary():
    try:
        return summary()
    except Exception:
        current_app.logger.exception('could not check the message numbers')
        return None


@message_numbers_bp.app_template_global('numbers_for_period')
def _numbers_for_period(start_text, end_text):
    try:
        return for_period(start_text, end_text)
    except Exception:
        current_app.logger.exception('could not check the message numbers for the ICS-309')
        return None


def _login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


@message_numbers_bp.route('/manager/numbers')
@_login_required
def numbers_page():
    show = request.args.get('show', 'problems')
    c = check()
    rows = c['rows'] if show == 'all' else [r for r in c['rows'] if r['level'] in ('missing', 'attention', 'waiting')]
    try:
        import outbox_view
        files = outbox_view._public_files()
    except Exception:
        files = {}
    for r in rows:
        r['file'] = files.get(r['seq'], '')
    return render_template('numbers/page.html', c=c, rows=list(reversed(rows)), show=show,
                           labels=LEVEL_LABEL)


@message_numbers_bp.route('/manager/numbers/count-from', methods=['POST'])
@_login_required
def set_count_from():
    value = (request.form.get('from') or '').strip()
    who = session.get('username', '') or 'operator'
    if request.form.get('action') == 'new_event':
        nxt = next_number()
        _set_count_from(nxt, who)
        flash('New event: message numbers are counted from %s on.' % nxt, 'success')
    elif value == '':
        _set_count_from(None, who)
        flash('Counting from the first number in the message log.', 'success')
    elif value.isdigit() and int(value) > 0:
        _set_count_from(int(value), who)
        flash('Message numbers are counted from %s on.' % value, 'success')
    else:
        flash('"Count from" must be a message number.', 'error')
    return redirect(url_for('message_numbers.numbers_page'))


@message_numbers_bp.route('/manager/numbers/note', methods=['POST'])
@_login_required
def note_number():
    """An operator says what became of a number shown in red (it is logged, never hidden silently)."""
    seq = (request.form.get('seq') or '').strip()
    note = ' '.join((request.form.get('note') or '').split())[:200]
    if not seq.isdigit() or not note:
        flash('Say what became of the message (for example "sender filed it again as 31").', 'error')
    else:
        message_log.append('number_noted', seq=int(seq), by=session.get('username', '') or 'operator', detail=note)
        flash('Number %s accounted for: %s' % (seq, note), 'success')
    return redirect(url_for('message_numbers.numbers_page'))
