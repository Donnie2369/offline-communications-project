"""Message history: the Message log and Sent messages in one list (2026-10-19).

One row per message: a public message (by its number), a served-agency form
(by its file name), or something else Pat handed over.  Each row says where the
message is now, who sent or collected it and when, and keeps View and Download
again.  The row opens to show every step from the message log.

Download again is written to the message log with the login that pressed it
('copy_downloaded'), so a second copy can always be traced.

Status words, also used by the filter buttons:
    sent      collected over Winlink, downloaded by hand, or copied to a USB stick
    waiting   filed, queued, held, packed in a batch file, or in Pat's outbox
    deleted   deleted or dropped by an operator
    problem   the last thing that happened went wrong (Pat refused it, ...)
"""

import glob
import json
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional

from flask import current_app

import message_log
import outbox_view

LIMIT = 300

PROBLEM_EVENTS = ('pat_failed', 'edit_failed', 'pat_withdraw_failed')
WAIT_TEXT = {
    'filed': 'Waiting', 'queued': 'Waiting for a batch file', 'held': 'Held for an address check',
    'handoff_queued': 'Kept for the USB hand-off', 'agency_saved': 'Waiting',
}


def _fmt(when) -> str:
    return when.strftime('%Y-%m-%d %H:%M') if when else ''


def _new(key, kind: str, title: str) -> Dict:
    return {'key': key, 'kind': kind, 'title': title, 'detail': '', 'state': 'waiting', 'where': 'Waiting',
            'who': '', 'at': '', 'sort': '', 'first': '', 'trail': [], 'file': '', 'record_name': '',
            'agency_file': '', 'copies': 0, 'problem': ''}


def _step(row: Dict, when, text: str, event: str = '', bad: bool = False) -> None:
    row['trail'].append({'at': _fmt(when), 'sort': when.isoformat() if when else '', 'text': text,
                         'event': event, 'bad': bad})


def _set(row: Dict, state: str, where: str, when, who: str = '') -> None:
    row['state'], row['where'] = state, where
    row['at'], row['sort'] = _fmt(when), when.isoformat() if when else row['sort']
    if who:
        row['who'] = who


def _record_time(text: str):
    """A download record's time.  These are written with the server's local clock and no zone
    (app.py), so a time without a zone is read as local and turned into UTC."""
    try:
        when = datetime.fromisoformat(text[:26])
    except ValueError:
        return message_log.parse_time(text)
    if when.tzinfo is None:
        when = when.astimezone()                       # naive = local time on this server
    return when.astimezone(timezone.utc)


def _agency_downloads() -> Dict[str, Dict]:
    """Served-agency form file name -> its downloaded-by-hand record (the latest)."""
    found = {}
    for path in glob.glob(os.path.join(current_app.config['SUBMISSIONS_FOLDER'], '*_downloaded_*.json')):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                record = json.load(f)
        except (OSError, ValueError):
            continue
        name = record.get('original_filename') or ''
        if not name:
            continue
        record['_name'] = os.path.basename(path)
        record['_when'] = _record_time(str(record.get('timestamp', '')))
        if name not in found or (record['_when'] and found[name].get('_when')
                                 and record['_when'] > found[name]['_when']):
            found[name] = record
    return found


def _saved_exists(name: str) -> bool:
    folder = current_app.config.get('SUBMISSIONS_FOLDER') or ''
    return bool(folder and name and os.path.isfile(os.path.join(folder, os.path.basename(name))))


def history(limit: int = LIMIT) -> Dict:
    log = message_log.read()
    filed = message_log.filed_by_seq(log)
    rows: Dict = {}

    def public(seq) -> Dict:
        key = ('p', seq)
        if key not in rows:
            f = filed.get(seq) or {}
            title = 'Message %s' % seq
            detail = ''
            if f.get('to_name'):
                detail = 'for %s' % f['to_name'] + (' (%s)' % f['to_place'] if f.get('to_place') else '')
            if f.get('from_name'):
                detail += (', ' if detail else '') + 'from %s' % f['from_name']
            rows[key] = _new(key, outbox_view.KIND_PUBLIC, title)
            rows[key]['detail'] = detail
            rows[key]['seq'] = seq
        return rows[key]

    def agency(name: str, form: str = '') -> Dict:
        key = ('a', name)
        if key not in rows:
            rows[key] = _new(key, outbox_view.KIND_OTHER, form or name)
            rows[key]['agency_file'] = name
            rows[key]['detail'] = name if form else ''
        elif form and rows[key]['title'] == name:
            rows[key]['title'], rows[key]['detail'] = form, name
        return rows[key]

    for e in log:
        ev = e.get('event')
        when = e['_when']
        text = message_log.describe(e)
        bad = ev in PROBLEM_EVENTS
        seq = e.get('seq')
        seqs = [s for s in (e.get('seqs') or []) if s is not None]
        targets: List[Dict] = []
        if seq is not None and ev not in ('purged',):
            targets = [public(seq)]
        elif seqs:
            targets = [public(s) for s in seqs]
        elif e.get('file') and ev in ('agency_saved', 'agency_pat_posted', 'agency_collected', 'agency_withdrawn',
                                      'agency_edited', 'deleted', 'edit_failed', 'usb_copied', 'copy_downloaded', 'usb_sent', 'usb_confirmed',
                                      'pat_withdraw_failed'):
            targets = [agency(e['file'], e.get('form', '') if ev in ('agency_saved', 'deleted', 'agency_edited') else '')]
        for row in targets:
            _step(row, when, text, ev, bad)
            if not row['first']:
                row['first'] = _fmt(when)
            if ev in ('filed', 'agency_saved'):
                row['who'] = row['who'] or e.get('sender', '')
                if ev == 'agency_saved' and e.get('pat') == 'posted':
                    _set(row, 'waiting', 'In the Winlink outbox', when)
                elif ev == 'agency_saved' and e.get('pat') == 'failed':
                    _set(row, 'problem', 'Not taken by Pat', when)
                    row['problem'] = text
                else:
                    _set(row, 'waiting', WAIT_TEXT.get(ev, 'Waiting'), when)
            elif ev in ('queued', 'held', 'handoff_queued'):
                if row['state'] not in ('sent', 'deleted'):
                    _set(row, 'waiting', WAIT_TEXT[ev], when)
            elif ev == 'batched':
                if row['state'] not in ('sent', 'deleted'):
                    _set(row, 'waiting', 'In batch file %s' % e.get('batch', ''), when)
                row['batch'] = e.get('batch', '')
            elif ev in ('pat_posted', 'batch_pat_posted', 'agency_pat_posted'):
                if row['state'] not in ('sent', 'deleted'):
                    _set(row, 'waiting', 'In the Winlink outbox', when)
            elif ev in ('picked_up', 'agency_collected'):
                who = e.get('who') or 'a station'
                _set(row, 'sent', 'Sent to %s over Winlink' % who, when, who)
            elif ev == 'downloaded':
                who = e.get('who') or 'unknown'
                _set(row, 'sent', 'Downloaded by %s' % who + (' (login %s)' % e['by'] if e.get('by') else ''),
                     when, who)
            elif ev == 'usb_copied':
                _set(row, 'sent', 'Copied to USB stick %s' % e.get('stick', ''), when,
                     'USB stick %s' % e.get('stick', ''))
            elif ev == 'usb_sent':
                _set(row, 'sent', 'Sent by radio by %s (USB stick %s)' % (e.get('call') or 'the radio operator',
                                                                         e.get('stick', '')), when, e.get('call') or '')
            elif ev == 'usb_confirmed' and row['state'] == 'sent' and 'confirmed' not in row['where']:
                row['where'] = row['where'] + ', delivery confirmed'
            elif ev in ('deleted', 'dropped'):
                by = e.get('by') or 'an operator'
                _set(row, 'deleted', ('Deleted by %s' if ev == 'deleted' else 'Dropped by %s') % by, when, by)
            elif ev in ('downloaded_again', 'copy_downloaded'):
                row['copies'] += 1
            elif ev == 'pat_failed':
                if row['state'] not in ('sent', 'deleted'):
                    _set(row, 'problem', 'Not taken by Pat', when)
                    row['problem'] = text
            elif ev == 'number_noted' and row['state'] == 'problem':
                row['state'] = 'waiting'

    # Served-agency forms downloaded by hand (their record, not the log).
    for name, record in _agency_downloads().items():
        row = agency(name, record.get('form_name', '') if ('a', name) not in rows else '')
        login = record.get('downloaded_login', '')
        when = record.get('_when')
        row['record_name'] = record['_name']
        if isinstance(record.get('usb'), dict):
            stick = record['usb'].get('stick', '')
            _step(row, when, 'Copied to USB stick %s' % stick, 'usb_copied')
            if row['state'] != 'sent':
                _set(row, 'sent', 'Copied to USB stick %s' % stick, when, 'USB stick %s' % stick)
        else:
            _step(row, when, 'Downloaded by hand' + (' by %s' % login if login else ''), 'downloaded')
            if row['state'] != 'sent':
                _set(row, 'sent', 'Downloaded by hand' + (' by %s' % login if login else ''), when, login)
        if not row['first']:
            row['first'] = _fmt(when)

    # Anything else Pat handed over that the log does not know (typed in Pat itself, ...).
    try:
        sent = outbox_view.sent(10 ** 6)
    except Exception:
        current_app.logger.exception('history: could not read what Pat handed over')
        sent = {'rows': [], 'available': False}
    for r in sent.get('rows') or []:
        if r.get('how') != 'Winlink' or r.get('kind') != outbox_view.KIND_OTHER:
            continue
        key = ('o', r.get('subject', '') + r.get('sort', ''))
        if key in rows:
            continue
        when = message_log.parse_time(r.get('sort', '')[:19]) if r.get('sort') else None
        row = _new(key, outbox_view.KIND_OTHER, r.get('text') or r.get('subject') or '(no subject)')
        row['detail'] = ('to %s' % r['to']) if r.get('to') else ''
        _step(row, when, 'Handed over by Pat to %s' % (r.get('who') or 'a station'), 'picked_up')
        _set(row, 'sent', 'Sent to %s over Winlink' % (r.get('who') or 'a station'), when, r.get('who', ''))
        row['first'] = _fmt(when)
        rows[key] = row

    files = outbox_view._public_files()
    out = []
    for row in rows.values():
        if row.get('seq') is not None:
            row['file'] = files.get(row['seq'], '')
        elif row['agency_file'] and not row['record_name'] and _saved_exists(row['agency_file']):
            row['record_name'] = os.path.basename(row['agency_file'])
        row['trail'].sort(key=lambda s: s['sort'])
        if not row['sort'] and row['trail']:
            row['sort'] = row['trail'][-1]['sort']
        # Newest activity first: the last step, not only the last change of state.
        row['last'] = row['trail'][-1]['sort'] if row['trail'] else row['sort']
        row['search'] = ' '.join([row['title'], row['detail'], row['where'], row['who'], row['kind']]
                                 + [s['text'] for s in row['trail']]).lower()
        out.append(row)
    out.sort(key=lambda r: r['last'], reverse=True)
    counts = {s: len([r for r in out if r['state'] == s]) for s in ('sent', 'waiting', 'deleted', 'problem')}
    return {
        'available': sent.get('available', False),
        'rows': out[:limit],
        'total': len(out),
        'shown': min(len(out), limit),
        'counts': counts,
        'log_total': len(log),
    }


def log_copy(seq: Optional[int] = None, file: str = '', form: str = '') -> None:
    """Note that an operator downloaded a copy (Download again)."""
    from flask import session
    try:
        message_log.append('copy_downloaded', seq=seq, file=file, form=form, by=session.get('username', '') or 'unknown')
    except Exception:
        current_app.logger.exception('could not log a downloaded copy')
