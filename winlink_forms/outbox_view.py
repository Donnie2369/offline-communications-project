"""What is waiting to go out, and what has gone: the Manager's two message tabs.

Waiting to Send gathers everything that has not yet left the server, by every
route:

  * Pat's outbox: single public messages, batch files placed in the Winlink
    outbox, and served-agency forms sent to Pat.  Pat is asked over its HTTP
    interface what it is holding, so the list is what a pickup would get.
  * Public messages still in the queue, not yet packed into a batch file, and
    any held for an operator to check the address.
  * Batch files built but not (yet) in Pat's outbox.
  * Served-agency messages saved on the server for download by hand.

Sent Messages lists every message Pat handed to a station, from Pat's own
record of its sessions (``eventlog.json``): when, to which call sign, and what
it was.  Batch files an operator downloaded by hand are added from the message
log.  Times are UTC.

Nothing here changes anything.  Reading Pat's folder needs ``PAT_DATA_DIR``,
as for the pickup log; without it the lists say so and show what they can.
"""

import glob
import json
import os
from datetime import datetime
from typing import Dict, List, Optional
from urllib import request

from flask import current_app

import direct_rri_welfare as pat_route
import message_log
import pat_pickup
import rri_batch


SENT_LIMIT = 200

KIND_PUBLIC = 'Public message'
KIND_BATCH = 'Batch file'
KIND_OTHER = 'Served agency or other'


def _pat_outbox_listing() -> Optional[List[Dict]]:
    """What Pat says is in its outbox, or None if Pat cannot be asked."""
    import kit_kind      # 30 Oct 2026 : USB-stick-only Pi kit: no Pat to ask
    if kit_kind.usb_only():
        return None
    req = request.Request(current_app.config['PAT_BASE_URL'] + '/api/mailbox/out',
                          headers={'User-Agent': 'offline-comms/winlink_forms'}, method='GET')
    ok, text = pat_route._pat_request(req, timeout=4)
    if not ok:
        return None
    try:
        listing = json.loads(text)
    except ValueError:
        return None
    return listing if isinstance(listing, list) else []


def _known_traffic(log: List[Dict]) -> Dict[str, Dict]:
    """What the message log knows, keyed the way Pat's messages are matched."""
    filed = message_log.filed_by_seq(log)
    singles = {}
    for e in log:
        if e.get('event') == 'pat_posted' and e.get('match'):
            entry = dict(e)
            entry['filed'] = filed.get(e.get('seq'), {})
            singles[e['match']] = entry
    return {'singles': singles, 'batches': pat_pickup._posted_batches(log)}


def _describe(message: Optional[Dict], subject: str, known: Dict[str, Dict],
              files: Optional[List[str]] = None) -> Dict[str, str]:
    """Kind and a one-line description of one of Pat's messages."""
    first_line = (message or {}).get('first_line', '')
    single = known['singles'].get(first_line) if first_line else None
    if single is not None:
        filed = single.get('filed') or {}
        text = 'Message %s' % single.get('seq')
        if filed.get('to_name'):
            text += ' for %s' % filed['to_name']
            if filed.get('to_place'):
                text += ' (%s)' % filed['to_place']
        return {'kind': KIND_PUBLIC, 'text': text, 'seq': single.get('seq')}
    subject = subject or (message or {}).get('subject', '')
    if files is None:
        files = (message or {}).get('files', [])
    batch = pat_pickup.match_posted_batch(known['batches'], subject, files)
    if batch is not None or subject.startswith(pat_pickup.BATCH_SUBJECT_PREFIX):
        seqs = (batch or {}).get('seqs') or []
        text = 'Batch file %s' % ((batch or {}).get('batch') or subject[len(pat_pickup.BATCH_SUBJECT_PREFIX):])
        if seqs:
            text += ' (%d messages: %s)' % (len(seqs), ', '.join(str(s) for s in seqs))
        return {'kind': KIND_BATCH, 'text': text, 'seq': None}
    return {'kind': KIND_OTHER, 'text': subject or '(no subject)', 'seq': None}


def _stranded(listed_mids) -> Dict:
    """Messages in an outbox folder Pat no longer looks at.

    Pat keeps its mailbox in a folder named after its call sign.  After the
    call sign is changed, whatever was waiting under the old one stays on disk
    but is never handed over.
    """
    folder = pat_pickup.data_dir()
    if not folder or listed_mids is None:
        return {'count': 0, 'folders': []}
    count, folders = 0, set()
    for path in glob.glob(os.path.join(folder, 'mailbox', '*', 'out', '*.b2f')):
        mid = os.path.basename(path)[:-4]
        if mid not in listed_mids:
            count += 1
            folders.add(os.path.basename(os.path.dirname(os.path.dirname(path))))
    return {'count': count, 'folders': sorted(folders)}


def _saved_subject(path: str) -> str:
    """The subject line of a saved served-agency message, if it has one."""
    # Winlink form save data is JSON: its subject box, and which form (2026-10-17).
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            data = json.loads(f.read(200000)) if f.read(1) == '{' and f.seek(0) == 0 else None
        if isinstance(data, dict):
            subject = next((str(data[k]).strip() for k in ('Subjectline', 'Newsubject', 'msg_subject', 'Subject',
                                                         'subject') if str(data.get(k) or '').strip()), '')
            form = str(data.get('Templateversion') or '').strip()
            if subject or form:
                return ' : '.join(x for x in (form, subject) if x)
    except (OSError, ValueError):
        pass
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            for _ in range(15):
                line = f.readline()
                if not line:
                    break
                key, _, value = line.partition(':')
                if key.strip().lower() == 'subject':
                    return value.strip()
    except OSError:
        pass
    return ''


def _wait_fields(since) -> Dict:
    minutes = rri_batch.minutes_since(since)
    return {'minutes': minutes, 'waited': rri_batch.describe_wait(minutes),
            'level': rri_batch.wait_level(minutes)}


def _oldest(times):
    times = [t for t in times if t is not None]
    return min(times) if times else None


def _subject_precedence(subject: str) -> str:
    """W from "QTC 1 W BOSTON MA", TEST W from "QTC 10 1 TEST W"."""
    words = (subject or '').upper().split()
    if len(words) < 3 or words[0] != 'QTC':
        return ''
    rest = words[2:] if not (len(words) > 3 and words[2].isdigit()) else words[3:]
    if not rest:
        return ''
    if rest[0] == 'TEST' and len(rest) > 1:
        return 'TEST ' + rest[1]
    return rest[0]


PRECEDENCE_ORDER = ('EMERGENCY', 'P', 'TEST P', 'W', 'TEST W', 'R', 'C')


def _precedence_sort(prec: str):
    return (PRECEDENCE_ORDER.index(prec) if prec in PRECEDENCE_ORDER else len(PRECEDENCE_ORDER), prec)


# Waiting to Send lists messages in NTS handling order, tests last (2026-10-29, note 24).
SEND_ORDER = ('EMERGENCY', 'P', 'W', 'R', 'C', 'TEST P', 'TEST W')


def send_order(prec: str) -> int:
    p = str(prec or '').strip().upper()
    return SEND_ORDER.index(p) if p in SEND_ORDER else len(SEND_ORDER)


def waiting() -> Dict:
    """Everything that has not left the server yet."""
    log = message_log.read()
    known = _known_traffic(log)
    filed = message_log.filed_by_seq(log)

    listing = _pat_outbox_listing()
    in_pat = []
    for item in listing or []:
        mid = str(item.get('MID') or '')
        message = pat_pickup.find_message(mid) if mid else None
        to = item.get('To')
        if isinstance(to, list):
            to = ', '.join(str(t.get('Addr', '')) for t in to if isinstance(t, dict))
        files = item.get('Files')
        if isinstance(files, list):
            files = [str(f.get('Name', '')) for f in files if isinstance(f, dict)]
        else:
            files = (message or {}).get('files', [])
        info = _describe(message, str(item.get('Subject') or ''), known, files)
        # How long public traffic has waited: since the oldest message in it
        # was filed.  Served-agency messages are not timed.
        wait = {'minutes': None, 'waited': '', 'level': '', 'precedence': '', 'seqs': []}
        if info['kind'] == KIND_PUBLIC:
            entry = filed.get(info.get('seq')) or {}
            since = entry.get('_when') or message_log.parse_time(str(item.get('Date') or ''))
            wait.update(_wait_fields(since))
            wait['precedence'] = (entry.get('precedence')
                                  or _subject_precedence(str(item.get('Subject') or '')))
            wait['seqs'] = [info.get('seq')]
        elif info['kind'] == KIND_BATCH:
            batch = pat_pickup.match_posted_batch(known['batches'], str(item.get('Subject') or ''), files) or {}
            seqs = batch.get('seqs') or []
            since = (_oldest(filed.get(s, {}).get('_when') for s in seqs)
                     or message_log.parse_time(str(item.get('Date') or '')))
            wait.update(_wait_fields(since))
            wait['precedence'] = _subject_precedence(str(item.get('Subject') or ''))
            wait['seqs'] = seqs
        in_pat.append({
            'mid': mid,
            'when': str(item.get('Date') or (message or {}).get('date', ''))[:16].replace('T', ' '),
            'to': to or (message or {}).get('to', ''),
            'subject': str(item.get('Subject') or (message or {}).get('subject', '')),
            'files': files,
            **info,
            'wait': wait,
        })
    in_pat.sort(key=lambda m: m['when'])

    # Batch files in the outbox folder that Pat is not holding a copy of.
    pat_subjects = {m['subject'] for m in in_pat}
    pat_files = {name for m in in_pat for name in (m.get('files') or [])}
    folder_only = []
    for meta in rri_batch.outbox_batches():
        if (meta.get('filename') in pat_files
                or pat_pickup.legacy_batch_subject(meta) in pat_subjects):
            continue
        seqs = [m.get('seq') for m in meta.get('messages', [])]
        folder_only.append({
            'filename': meta.get('filename', ''),
            'count': meta.get('count', len(meta.get('messages', []))),
            'group': meta.get('group', ''),
            'precedence': meta.get('precedence', ''),
            'regions': meta.get('regions', []),
            'built': str(meta.get('built_utc', ''))[:16].replace('T', ' '),
            'seqs': seqs,
            'wait': _wait_fields(_oldest(filed.get(s, {}).get('_when') for s in seqs)
                                 or message_log.parse_time(str(meta.get('built_utc', '')))),
        })

    # Public messages not yet in any batch file, by precedence group.
    groups = []
    for group, records in rri_batch.pending_by_group().items():
        oldest = rri_batch.oldest_filed(records)
        groups.append({'group': group, 'count': len(records),
                       'precedence': rri_batch.record_precedence(records[0]) if records else '',
                       'regions': rri_batch.regions_of(records),
                       'seqs': [r.get('seq') for r in records],
                       'oldest': oldest.strftime('%Y-%m-%d %H:%M') if oldest else '',
                       'wait': _wait_fields(oldest)})
    groups.sort(key=lambda g: _precedence_sort(g['precedence']))
    queue = rri_batch.queue_counts()

    # Served-agency messages saved on the server, waiting to be downloaded by
    # hand.  Downloading one moves it out of this folder, so it leaves the list.
    saved_folder = current_app.config['SUBMISSIONS_FOLDER']
    saved_list = []
    try:
        names = [n for n in os.listdir(saved_folder) if n.endswith('.txt')]
    except OSError:
        names = []
    for name in names:
        try:
            st = os.stat(os.path.join(saved_folder, name))
        except OSError:
            continue
        saved_list.append({'filename': name, 'bytes': st.st_size,
                           'size': '%.1f KB' % (st.st_size / 1024.0),
                           'modified': datetime.utcfromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M'),
                           'subject': _saved_subject(os.path.join(saved_folder, name))})
    saved_list.sort(key=lambda f: f['modified'])
    saved = len(saved_list)

    listed = None if listing is None else {m['mid'] for m in in_pat}
    total = len(in_pat) + len(folder_only) + queue['pending'] + queue['review'] + saved

    # Every public message not yet collected, by precedence: still in the
    # queue, in a batch file, or a single message in the Winlink outbox.
    by_prec: Dict[str, Dict] = {}

    def _add(prec, count, wait, where):
        row = by_prec.setdefault(prec or '?', {'precedence': prec or '?', 'count': 0,
                                                'minutes': None, 'where': []})
        row['count'] += count
        if wait.get('minutes') is not None and (row['minutes'] is None or wait['minutes'] > row['minutes']):
            row['minutes'] = wait['minutes']
        if where not in row['where']:
            row['where'].append(where)

    for g in groups:
        _add(g['precedence'], g['count'], g['wait'], 'not yet in a batch file')
    for m in in_pat:
        if m['kind'] == KIND_PUBLIC:
            _add(m['wait']['precedence'], 1, m['wait'], 'single, in the Winlink outbox')
        elif m['kind'] == KIND_BATCH:
            _add(m['wait']['precedence'], len(m['wait']['seqs']) or 1, m['wait'], 'batch file in the Winlink outbox')
    for b in folder_only:
        _add(b['precedence'], b['count'], b['wait'], 'batch file in the batch folder')
    public_by_prec = []
    for row in sorted(by_prec.values(), key=lambda r: _precedence_sort(r['precedence'])):
        row.update(_wait_fields_from_minutes(row['minutes']))
        public_by_prec.append(row)
    worst = max((r['minutes'] for r in public_by_prec if r['minutes'] is not None), default=None)

    return {
        'pat_answering': listing is not None,
        'in_pat': in_pat,
        'in_pat_counts': {
            KIND_PUBLIC: len([m for m in in_pat if m['kind'] == KIND_PUBLIC]),
            KIND_BATCH: len([m for m in in_pat if m['kind'] == KIND_BATCH]),
            KIND_OTHER: len([m for m in in_pat if m['kind'] == KIND_OTHER]),
        },
        'folder_only': folder_only,
        'pending_groups': groups,
        'pending': queue['pending'],
        'review': queue['review'],
        'saved_files': saved,
        'saved_list': saved_list,
        'stranded': _stranded(listed),
        'total': total,
        'public_by_precedence': public_by_prec,
        'public_count': sum(r['count'] for r in public_by_prec) + queue['review'],
        'oldest_minutes': worst,
        'level': rri_batch.wait_level(worst),
        'oldest_waited': rri_batch.describe_wait(worst),
    }


def _wait_fields_from_minutes(minutes) -> Dict:
    return {'waited': rri_batch.describe_wait(minutes), 'level': rri_batch.wait_level(minutes)}


def badge() -> Dict:
    """What the Waiting to Send tab's badge shows: count and colour.

    Cheap enough to ask for once a minute from every open Manager page: only
    the queue, the batch folder, Pat's outbox listing and the message log.
    """
    w = waiting()
    # Served-agency forms count too (2026-10-19: green under 15 minutes, yellow 15-30, red after 30).
    agency = len(w['saved_list'])
    minutes = w['oldest_minutes']
    # 22 Nov 2026 (first Mac boot-stick test): public messages kept for a USB stick (boot sticks, USB-only kits,
    # any station with the USB hand-off on) are waiting too; the badge left them out.
    usb = 0
    try:
        import handoff_view
        if handoff_view.enabled():
            for saved in handoff_view.waiting_public():
                usb += 1
                rec = saved.get('record') or {}
                when = message_log.parse_time((rec.get('filed_utc') or '').replace('+00:00', 'Z'))
                m = rri_batch.minutes_since(when)
                if m is not None:
                    minutes = m if minutes is None else max(minutes, m)
    except Exception:
        current_app.logger.exception('could not count the messages waiting for a USB stick')
    if agency:
        try:
            first = datetime.strptime(w['saved_list'][0]['modified'], '%Y-%m-%d %H:%M')
            agency_minutes = max(0, int((datetime.utcnow() - first).total_seconds() // 60))
            minutes = agency_minutes if minutes is None else max(minutes, agency_minutes)
        except (ValueError, KeyError):
            pass
    return {'count': w['public_count'] + usb + agency, 'public': w['public_count'] + usb, 'agency': agency,
            'total': w['total'], 'level': rri_batch.wait_level(minutes) if minutes is not None else w['level'],
            'oldest': rri_batch.describe_wait(minutes) if minutes is not None else w['oldest_waited'],
            'minutes': minutes}


def _exchanges() -> List[Dict]:
    """Every session in Pat's log in which Pat handed messages over."""
    path = os.path.join(pat_pickup.data_dir(), 'eventlog.json') if pat_pickup.data_dir() else ''
    if not path or not os.path.isfile(path):
        return []
    found = []
    with open(path, 'rb') as f:
        for line in f:
            try:
                entry = json.loads(line.decode('utf-8', 'replace'))
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get('sent'):
                found.append(entry)
    return found


def sent(limit: int = SENT_LIMIT) -> Dict:
    """Every message that has left the server, newest first."""
    log = message_log.read()
    known = _known_traffic(log)
    rows = []
    for exchange in _exchanges():
        when = message_log.parse_time(exchange.get('log_time', ''))
        who = pat_pickup._remote_call(exchange)
        for mid in exchange.get('sent') or []:
            mid = str(mid)
            message = pat_pickup.find_message(mid)
            info = _describe(message, (message or {}).get('subject', ''), known)
            batch = (pat_pickup.match_posted_batch(known['batches'], (message or {}).get('subject', ''),
                                                   (message or {}).get('files', [])) or {}
                     if info['kind'] == KIND_BATCH else {})
            rows.append({
                'batch': batch.get('batch', ''),
                'at': when.strftime('%Y-%m-%d %H:%M') if when else '',
                'sort': when.isoformat() if when else '',
                'who': who,
                'how': 'Winlink',
                'to': (message or {}).get('to', ''),
                'subject': (message or {}).get('subject', '') or '(no longer on file)',
                **info,
            })
    for entry in log:
        if entry.get('event') not in ('downloaded', 'downloaded_again'):
            continue
        seqs = entry.get('seqs') or []
        text = 'Batch file %s' % entry.get('batch', '')
        if seqs:
            text += ' (%d messages: %s)' % (len(seqs), ', '.join(str(s) for s in seqs))
        if entry.get('event') == 'downloaded_again':
            text += ', second copy'
        rows.append({
            'batch': entry.get('batch', ''),
            'at': entry['_when'].strftime('%Y-%m-%d %H:%M'),
            'sort': entry['_when'].isoformat(),
            'who': entry.get('who', ''),
            'how': 'Downloaded by hand' + (' (login: %s)' % entry['by'] if entry.get('by') else ''),
            'to': '', 'subject': entry.get('batch', ''),
            'kind': KIND_BATCH, 'text': text, 'seq': None,
        })
    # Deleted messages, public and served agency (2026-10-18, agency_queue.py): who and why.
    for entry in log:
        if entry.get('event') != 'deleted':
            continue
        public = entry.get('seq') is not None
        rows.append({
            'at': entry['_when'].strftime('%Y-%m-%d %H:%M'), 'sort': entry['_when'].isoformat(),
            'who': 'Deleted by %s' % (entry.get('by') or 'an operator'),
            'how': 'Deleted, not sent' + ((': %s' % entry['reason']) if entry.get('reason') else ''),
            'to': '', 'subject': entry.get('file', ''),
            'kind': KIND_PUBLIC if public else KIND_OTHER,
            'text': ('Message %s%s' % (entry['seq'], (' for %s' % entry['to_name']) if entry.get('to_name') else ''))
                    if public else '%s (%s)%s' % (entry.get('form', ''), entry.get('file', ''),
                                                 (', from %s' % entry['sender']) if entry.get('sender') else ''),
            'seq': entry['seq'] if public else None, 'deleted': True,
        })
    # Public messages copied to a USB stick (2026-10-17, handoff_view.py).
    filed_usb = message_log.filed_by_seq(log)
    for entry in log:
        if entry.get('event') != 'usb_copied' or entry.get('seq') is None:
            continue
        f = filed_usb.get(entry['seq']) or {}
        rows.append({
            'at': entry['_when'].strftime('%Y-%m-%d %H:%M'), 'sort': entry['_when'].isoformat(),
            'who': 'USB stick %s' % entry.get('stick', ''),
            'how': 'Copied to USB stick %s' % entry.get('stick', '') + (' (send to %s)' % entry['to'] if entry.get('to') else ''),
            'to': entry.get('to', ''), 'subject': entry.get('file', ''),
            'kind': KIND_PUBLIC, 'seq': entry['seq'],
            'text': 'Message %s%s' % (entry['seq'], (' for %s' % f['to_name']) if f.get('to_name') else ''),
        })
    # Served-agency messages downloaded by hand from the server.
    for path in glob.glob(os.path.join(current_app.config['SUBMISSIONS_FOLDER'], '*_downloaded_*.json')):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                record = json.load(f)
        except (OSError, ValueError):
            continue
        when = message_log.parse_time(str(record.get('timestamp', '')))
        login = record.get('downloaded_login', '')
        rows.append({
            'record_name': os.path.basename(path),
            'at': when.strftime('%Y-%m-%d %H:%M') if when else '',
            'sort': when.isoformat() if when else '',
            'who': login,
            'how': (('Copied to USB stick %s' % record['usb'].get('stick')
                     + (' (send to %s)' % record['usb']['send_to'] if record['usb'].get('send_to') else ''))
                    if isinstance(record.get('usb'), dict) else
                    'Downloaded by hand' + (' (login: %s)' % login if login else '')),
            'to': '', 'subject': record.get('original_filename', ''),
            'kind': KIND_OTHER, 'text': record.get('original_filename', '') or record.get('form_name', ''),
            'seq': None,
        })
    files = _public_files()
    for row in rows:
        row['file'] = files.get(row.get('seq'), '') if row.get('seq') is not None else ''
    rows.sort(key=lambda r: r['sort'], reverse=True)
    return {
        'available': pat_pickup.available(),
        'rows': rows[:limit],
        'total': len(rows),
        'shown': min(len(rows), limit),
        'by_kind': {k: len([r for r in rows if r['kind'] == k]) for k in (KIND_PUBLIC, KIND_BATCH, KIND_OTHER)},
    }


def pat_call_sign() -> str:
    """The call sign Pat itself sends as, from its settings file; '' if unknown.

    Only that one value is read.  The same file can hold the Winlink password,
    which is never passed on.
    """
    folder = pat_pickup.data_dir()
    if not folder:
        return ''
    try:
        with open(os.path.join(folder, 'config.json'), 'r', encoding='utf-8') as f:
            value = json.load(f).get('mycall', '')
    except (OSError, ValueError, AttributeError):
        return ''
    return str(value or '').strip().upper()


def pat_tactical_addresses() -> List[str]:
    """The tactical (auxiliary) addresses Pat collects mail for, from its settings.

    Pat lists them as ``auxiliary_addresses``.  An entry may carry its Winlink
    password after a colon (``SIMISHELTER:secret``); only the address before
    the colon is ever read out, and the password goes nowhere.
    """
    folder = pat_pickup.data_dir()
    if not folder:
        return []
    try:
        with open(os.path.join(folder, 'config.json'), 'r', encoding='utf-8') as f:
            entries = json.load(f).get('auxiliary_addresses') or []
    except (OSError, ValueError, AttributeError):
        return []
    found = []
    for entry in entries if isinstance(entries, list) else []:
        address = str(entry or '').split(':', 1)[0].strip().upper()
        if address and address not in found:
            found.append(address)
    return found


# --- Waiting to Send as one list (2026-10-13 and 14) ---------------------
#
# One table instead of five: what is queued for a batch file (with any message
# that needs a fix marked by a warning sign), what is ready to collect in the
# Winlink outbox, and what must be downloaded by hand.  Built from waiting(),
# so it shows exactly the same things.

def _public_files() -> Dict:
    """Message number -> its saved record's file name."""
    folder = current_app.config['SUBMISSION_RECORDS_FOLDER']
    found = {}
    for path in glob.glob(os.path.join(folder, 'public-message-*.json')):
        name = os.path.basename(path)
        try:
            found[int(name.rsplit('-', 1)[1].split('.')[0])] = name
        except (IndexError, ValueError):
            continue
    return found


def _message_row(seq, filed: Dict, files: Dict, since=None) -> Dict:
    entry = filed.get(seq) or {}
    return {
        'seq': seq,
        'from': entry.get('from_name', ''),
        'to': entry.get('to_name', ''),
        'place': entry.get('to_place', ''),
        'precedence': str(entry.get('precedence') or '').upper(),
        'saved': entry.get('at', ''),
        'file': files.get(seq, ''),
        'wait': _wait_fields(since or entry.get('_when')),
    }


def _forward_to(entry: Dict) -> str:
    """Where the operator forwards a single public message: its RRI liaison address.

    From the region worked out when it was filed, or (older log lines) from the state at the end
    of "CITY ST", using the region table of the installed RRI Welfare Radiogram form.
    """
    region = entry.get('to_region') or ''
    if not region:
        words = str(entry.get('to_place') or '').split()
        if words:
            try:
                import rri_routing
                region = rri_routing.region_of(words[-1]) or ''
            except Exception:
                region = ''
    return region


def outgoing(w: Optional[Dict] = None) -> Dict:
    """Everything waiting, as the sections of one list."""
    w = w or waiting()
    log = message_log.read()
    filed = message_log.filed_by_seq(log)
    files = _public_files()
    batch_size = rri_batch.batch_max()

    held = []
    try:
        from rri_store import REVIEW
        for record in rri_batch._store().list(REVIEW):
            addressee = record.get('addressee') or {}
            route = record.get('route') or {}
            row = _message_row(record.get('seq'), filed, files,
                               message_log.parse_time(record.get('filed_utc', '')))
            row.update({
                'id': record.get('id', ''),
                'precedence': record.get('precedence', ''),
                'from': row['from'] or record.get('signature', ''),
                'to': row['to'] or addressee.get('name', ''),
                'place': row['place'] or ' '.join(x for x in [addressee.get('city', ''), route.get('state', '')] if x),
                'problem': route.get('reason', '') or 'The address needs checking.',
            })
            held.append(row)
    except Exception:
        current_app.logger.exception('could not list the messages held for an address check')

    queued = []
    for group, records in rri_batch.pending_by_group().items():
        oldest = rri_batch.oldest_filed(records)
        queued.append({
            'group': group,
            'precedence': rri_batch.record_precedence(records[0]) if records else group,
            'count': len(records),
            'of': batch_size,
            'regions': rri_batch.regions_of(records),
            'wait': _wait_fields(oldest),
            'messages': [_message_row(r.get('seq'), filed, files,
                                      message_log.parse_time(r.get('filed_utc', ''))) for r in records],
        })
    queued.sort(key=lambda g: (send_order(g['precedence']), g['precedence']))

    ready = []
    for m in w['in_pat']:
        row = {'kind': m['kind'], 'precedence': m['wait'].get('precedence', ''), 'wait': m['wait'],
               'when': m['when'], 'text': m['text'], 'subject': m['subject'], 'messages': [],
               'seq': m.get('seq'), 'file': files.get(m.get('seq'), ''), 'files': m.get('files') or [],
               'mid': m.get('mid', '')}
        if m['kind'] == KIND_PUBLIC:
            entry = filed.get(m.get('seq')) or {}
            row.update({'from': entry.get('from_name', ''), 'to': entry.get('to_name', ''),
                        'place': entry.get('to_place', ''), 'forward_to': _forward_to(entry),
                        'precedence': str(entry.get('precedence') or row['precedence'] or '').upper(),
                        'saved': entry.get('at', '')})
        elif m['kind'] == KIND_BATCH:
            row['messages'] = [_message_row(seq, filed, files) for seq in m['wait'].get('seqs') or []]
        ready.append(row)
    for b in w['folder_only']:
        ready.append({'kind': 'Batch file (folder)', 'precedence': b['precedence'] or b['group'],
                      'wait': b['wait'], 'when': b['built'], 'text': b['filename'], 'subject': b['filename'],
                      'filename': b['filename'], 'seq': None, 'file': '',
                      'messages': [_message_row(seq, filed, files) for seq in b['seqs']]})

    # Highest precedence first, tests last; the longest wait first within each (note 24).
    ready.sort(key=lambda r: (send_order(r.get('precedence')), (r['wait'] or {}).get('minutes') is None,
                              -((r['wait'] or {}).get('minutes') or 0)))
    by_hand = list(w['saved_list'])
    return {
        'held': held,
        'queued': queued,
        'ready': ready,
        'by_hand': by_hand,
        'counts': {
            'queued': sum(g['count'] for g in queued) + len(held),
            'attention': len(held),
            'ready': len(ready),
            'by_hand': len(by_hand),
        },
        'batch_folder': (rri_batch.queue_counts() or {}).get('outbox_dir', ''),
    }
