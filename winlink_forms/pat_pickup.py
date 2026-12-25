"""Handing traffic to an operator's Winlink through Pat, and knowing who took it.

Pat listens for Telnet P2P sessions.  An operator's own Winlink program
connects to it, and Pat hands over whatever is waiting for the address that
station answers to.  Single welfare messages have always travelled this way.
This module does two more things with the same arrangement:

  * It puts each **batch file** into Pat's outbox as a Winlink message with
    the file attached, so a batch is collected exactly as a single message is
    and arrives ready to forward.

  * It reads **Pat's own record** of each session -- when it was, which call
    sign connected, which messages went -- and writes "collected by <call
    sign>" into the message log against the message or batch concerned.

Reading Pat's record needs Pat's data folder to be visible here, read-only
(``PAT_DATA_DIR``).  Without it everything else still works; pickups are simply
not logged, and the manager page says so.

Nothing here writes to Pat's folder.  Pat is told things only through its HTTP
interface, the same way the forms always have.
"""

import glob
import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from urllib import request

from flask import current_app

try:
    import fcntl
except ImportError:          # Windows, for development only
    fcntl = None

import direct_rri_welfare as pat_route
import manager_settings
import message_log
import rri_batch


STATE_NAME = 'pat_pickup_state.json'
BATCH_SUBJECT_PREFIX = 'RRI WELFARE BATCH '


# --- where Pat keeps things ------------------------------------------------

def data_dir() -> str:
    """Pat's data folder as seen from here, or '' if it is not connected."""
    configured = str(current_app.config.get('PAT_DATA_DIR') or '').strip()
    if configured and os.path.isdir(configured):
        return configured
    return ''


def _eventlog_path() -> str:
    folder = data_dir()
    return os.path.join(folder, 'eventlog.json') if folder else ''


def available() -> bool:
    """Whether Pat's record of its sessions can be read."""
    path = _eventlog_path()
    return bool(path) and os.path.isfile(path)


def read_message_file(path: str) -> Optional[Dict]:
    """The parts of one of Pat's stored messages that identify it.

    Pat keeps each message as a text header, a blank line, then the body and
    any attachments.  Only the header and the first line of the body are read.
    """
    try:
        with open(path, 'rb') as f:
            raw = f.read(8192)
    except OSError:
        return None
    head, _, rest = raw.partition(b'\r\n\r\n')
    info = {'mid': '', 'subject': '', 'to': '', 'date': '', 'first_line': '', 'files': []}
    for line in head.decode('latin-1', 'replace').split('\r\n'):
        key, _, value = line.partition(':')
        key, value = key.strip().lower(), value.strip()
        if key == 'mid':
            info['mid'] = value
        elif key == 'subject':
            info['subject'] = value
        elif key == 'to':
            info['to'] = value
        elif key == 'date':
            info['date'] = value
        elif key == 'file':
            # "File: <size> <name>"
            info['files'].append(value.split(' ', 1)[-1])
    for line in rest.decode('latin-1', 'replace').splitlines():
        if line.strip():
            info['first_line'] = line.strip()
            break
    return info


def find_message(mid: str) -> Optional[Dict]:
    """Look a message up in Pat's mailbox by its id, wherever it has got to."""
    folder = data_dir()
    if not folder or not mid.isalnum():
        return None
    for box in ('sent', 'out', 'archive'):
        for path in glob.glob(os.path.join(folder, 'mailbox', '*', box, mid + '.b2f')):
            info = read_message_file(path)
            if info:
                return info
    return None


# --- one pass at a time ----------------------------------------------------

class _Lock:
    """Let one worker at a time read Pat's log or post to Pat.

    Four workers each run a background pass.  Without this, two of them could
    read the same new line of Pat's log and both write the pickup down, or
    both post the same batch file.  Whoever does not get the lock skips the
    pass; the next one is a minute away.
    """

    def __init__(self):
        self.handle = None
        self.held = False

    def __enter__(self):
        if fcntl is None:
            self.held = True
            return self
        self.handle = open(os.path.join(manager_settings.data_folder(), '.pat_pickup.lock'), 'a')
        try:
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.held = True
        except OSError:
            self.held = False
        return self

    def __exit__(self, *exc):
        if self.handle is not None:
            if self.held:
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            self.handle.close()
        return False


def _state_path() -> str:
    return os.path.join(manager_settings.data_folder(), STATE_NAME)


def _load_state() -> Dict:
    try:
        with open(_state_path(), 'r', encoding='utf-8') as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(state: Dict) -> None:
    path = _state_path()
    tmp = '%s.%s.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp, path)


# --- batch files into Pat's outbox ------------------------------------------

def _batch_precedence(meta: Dict) -> str:
    prec = str(meta.get('precedence') or '').strip().upper()
    if prec:
        return prec
    # Batches built before precedence was recorded: the group was the region.
    return 'W'


def batch_subject(meta: Dict) -> str:
    """The subject a batch file travels under: the one Steve's loader writes.

    ``QTC <count> 1 <precedence>``, for example ``QTC 10 1 TEST W``, so the
    operator can forward the message as it stands.  It is not unique; what
    ties Pat's record of a pickup back to the batch is the attached file's
    name, which is.
    """
    return 'QTC %s 1 %s' % (meta.get('count', len(meta.get('messages', []))), _batch_precedence(meta))


def legacy_batch_subject(meta: Dict) -> str:
    """The subject batches were posted under before 2026-10-12, for matching."""
    name = meta.get('filename', '')
    if name.lower().endswith('.txt'):
        name = name[:-4]
    return BATCH_SUBJECT_PREFIX + name


def _batch_body(meta: Dict) -> str:
    """The body Steve's loader writes, CRLF line ends."""
    count = meta.get('count', len(meta.get('messages', [])))
    lines = [
        # 9 Nov 2026: word for word what RRI's Batch Loader writes ("radiogram(s)", whatever the count)
        '%s radiogram(s) attached in batch file: %s' % (count, meta.get('filename', '')),
        '',
        'Precedence: %s' % _batch_precedence(meta),
    ]
    return '\r\n'.join(lines)


def post_batch(meta: Dict, content: str) -> Tuple[bool, str, str]:
    """Place one batch file in Pat's outbox. Returns (ok, detail, subject)."""
    subject = batch_subject(meta)
    to_addr = pat_route._to_addr()
    fields = {
        'to': to_addr,
        'subject': subject,
        'body': _batch_body(meta),
        'date': datetime.utcnow().replace(microsecond=0).isoformat() + 'Z',
    }
    # CRLF throughout, as the file is on disk: it is a script of BBS commands
    # and a bare LF is not a line ending to a BBS.
    data = content.replace('\r\n', '\n').replace('\n', '\r\n').encode('utf-8')
    files = [('files', meta.get('filename', 'batch.txt'), data, 'text/plain')]
    payload, content_type = pat_route._encode_multipart_formdata(fields, files=files)
    req = request.Request(
        current_app.config['PAT_BASE_URL'] + '/api/mailbox/out',
        data=payload,
        headers={'Content-Type': content_type, 'User-Agent': 'offline-comms/winlink_forms'},
        method='POST',
    )
    ok, detail = pat_route._pat_request(req, timeout=30)
    return ok, detail, subject


def post_unposted_batches() -> Dict:
    """Place in Pat's outbox every batch file that is not there yet.

    Only batches the message log saw being built are considered, so batch
    files that were lying in the outbox before this existed are left alone.
    A batch Pat will not take stays where it is and is tried again next pass.
    Call with the lock held.
    """
    result = {'posted': 0, 'waiting': 0}
    if not handoff_active():
        return result

    log = message_log.read()
    built = {e.get('batch_id') for e in log if e.get('event') == 'batched'}
    posted = {e.get('batch_id') for e in log if e.get('event') == 'batch_pat_posted'}

    for meta in rri_batch.outbox_batches():
        batch_id = meta.get('batch_id')
        # A batch file corrected after an edit (2026-10-17) is posted again.
        if batch_id not in built or (batch_id in posted and not meta.get('repost')):
            continue
        content = rri_batch.read_batch(batch_id)
        if content is None:
            continue
        ok, detail, subject = post_batch(meta, content)
        if not ok:
            result['waiting'] += 1
            current_app.logger.warning('batch %s not accepted by Pat (%s); will try again',
                                       meta.get('filename'), detail)
            continue
        message_log.append(
            'batch_pat_posted',
            batch_id=batch_id,
            batch=meta.get('filename'),
            seqs=[m.get('seq') for m in meta.get('messages', [])],
            to=pat_route._to_addr(),
            match=subject,
            match_file=meta.get('filename'),
            station=rri_batch.station_call(),
        )
        result['posted'] += 1
        if meta.get('repost'):
            import edit_view
            edit_view.clear_repost(batch_id)
    return result


def unposted_batch_count() -> int:
    """Batch files built but not yet in Pat's outbox, for the manager page."""
    if not handoff_active():
        return 0
    log = message_log.read()
    built = {e.get('batch_id') for e in log if e.get('event') == 'batched'}
    posted = {e.get('batch_id') for e in log if e.get('event') == 'batch_pat_posted'}
    return len([m for m in rri_batch.outbox_batches()
                if m.get('batch_id') in built and m.get('batch_id') not in posted])


# --- who collected what ------------------------------------------------------

def _new_exchanges(state: Dict) -> List[Dict]:
    """Sessions added to Pat's log since the last pass.

    Pat appends one line per event.  The position reached is remembered, so a
    pass reads only what is new.  A half-written last line is left for the
    next pass, and a log that has shrunk has been replaced, so it is read from
    the start again.
    """
    path = _eventlog_path()
    try:
        size = os.path.getsize(path)
    except OSError:
        return []
    offset = int(state.get('offset', 0) or 0)
    if offset > size:
        offset = 0
    exchanges = []
    with open(path, 'rb') as f:
        f.seek(offset)
        while True:
            line = f.readline()
            if not line or not line.endswith(b'\n'):
                break
            offset += len(line)
            try:
                entry = json.loads(line.decode('utf-8', 'replace'))
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get('sent'):
                exchanges.append(entry)
    state['offset'] = offset
    return exchanges


def _remote_call(exchange: Dict) -> str:
    """The call sign of the station that connected."""
    call = str(exchange.get('targetcall') or '').strip().upper()
    if call:
        return call
    for address in exchange.get('remote_fw') or []:
        if isinstance(address, dict) and address.get('Addr'):
            return str(address['Addr']).strip().upper()
    return ''


def record_pickups() -> int:
    """Write into the message log what Pat's log says was collected.

    A single message is recognised by the first line of its text, the
    radiogram preamble, which carries its number and is never repeated.  A
    batch is recognised by the name of its attached file (batches posted
    before 2026-10-12 by their old, unique subject).  Anything else Pat handed over -- a
    served agency's ICS form, say -- is not public traffic and is ignored.
    Call with the lock held.  Returns how many pickups were logged.
    """
    if not available():
        return 0
    state = _load_state()
    exchanges = _new_exchanges(state)
    if not exchanges:
        _save_state(state)
        return 0

    log = message_log.read()
    singles = {e['match']: e for e in log if e.get('event') == 'pat_posted' and e.get('match')}
    batches = _posted_batches(log)
    known = {e.get('mid') for e in log if e.get('event') == 'picked_up'}

    logged = 0
    for exchange in exchanges:
        when = message_log.parse_time(exchange.get('log_time', ''))
        at = when.strftime('%Y-%m-%dT%H:%M:%SZ') if when else ''
        who = _remote_call(exchange)
        for mid in exchange.get('sent') or []:
            mid = str(mid)
            if mid in known:
                continue
            message = find_message(mid)
            if not message:
                continue
            posted = singles.get(message['first_line'])
            if posted is not None:
                message_log.append('picked_up', at=at, seq=posted.get('seq'), who=who, mid=mid,
                                   station=posted.get('station'))
            else:
                posted = match_posted_batch(batches, message['subject'], message.get('files'))
                if posted is None:
                    continue
                message_log.append('picked_up', at=at, batch_id=posted.get('batch_id'),
                                   batch=posted.get('batch'), seqs=posted.get('seqs'),
                                   who=who, mid=mid, station=posted.get('station'))
                # The operator has it, so it leaves the outbox folder too.
                try:
                    rri_batch.mark_batch_collected(
                        posted.get('batch_id'), 'collected by %s over Winlink' % (who or 'unknown'))
                except Exception:
                    current_app.logger.exception('could not take batch %s out of the outbox',
                                                 posted.get('batch'))
            known.add(mid)
            logged += 1
    _save_state(state)
    return logged


def _posted_batches(log: List[Dict]) -> Dict[str, Dict]:
    """Batches placed in Pat's outbox, by attached file name and by old subject."""
    found = {'files': {}, 'subjects': {}}
    for e in log:
        if e.get('event') != 'batch_pat_posted':
            continue
        name = e.get('match_file') or e.get('batch')
        if name:
            found['files'][name] = e
        if e.get('match') and str(e['match']).startswith(BATCH_SUBJECT_PREFIX):
            found['subjects'][e['match']] = e
    return found


def match_posted_batch(batches: Dict, subject: str, files) -> Optional[Dict]:
    """The posted batch one of Pat's messages is, or None."""
    for name in files or []:
        if name in batches['files']:
            return batches['files'][name]
    return batches['subjects'].get(subject or '')


# --- the pass ----------------------------------------------------------------

def run_pass() -> Dict:
    """Post what is waiting to Pat, then log what has been collected.

    Called from the background pass every minute and when the manager page is
    opened.  Never raises: a problem here is logged and tried again later.
    """
    result = {'posted': 0, 'waiting': 0, 'picked_up': 0, 'ran': False}
    try:
        with _Lock() as lock:
            if not lock.held:
                return result
            result['ran'] = True
            result.update(post_unposted_batches())
            result['picked_up'] = record_pickups()
    except Exception:
        current_app.logger.exception('Winlink handoff pass failed; will try again')
    return result


# --- what the full app registers with rri_batch ------------------------------

def handoff_active() -> bool:
    """Whether batch files are also being placed in Pat's outbox.

    9 Nov 2026: never while messages leave by USB stick (the hand-off, or the USB-stick-only kit):
    each batch file goes on the stick instead (handoff_view), so it is not sent twice."""
    try:
        import handoff_view
        if handoff_view.enabled():
            return False
    except Exception:
        current_app.logger.exception('could not read the USB hand-off setting')
    return bool(manager_settings.load().get('batch_via_pat', True))


def on_batch_built(meta: Dict) -> None:
    """Log that a batch file was built.  Cheap: called with the queue lock held."""
    message_log.append(
        'batched',
        batch_id=meta.get('batch_id'),
        batch=meta.get('filename'),
        group=meta.get('group'),
        seqs=[m.get('seq') for m in meta.get('messages', [])],
        detail=meta.get('reason'),
        station=rri_batch.station_call(),
    )


def _pat_get_json(path: str):
    """Ask Pat for something over its HTTP interface. Returns (ok, value)."""
    req = request.Request(current_app.config['PAT_BASE_URL'] + path,
                          headers={'User-Agent': 'offline-comms/winlink_forms'}, method='GET')
    ok, text = pat_route._pat_request(req, timeout=10)
    if not ok:
        return False, text
    try:
        return True, json.loads(text)
    except ValueError:
        return False, text


def _listing_files(item: Dict) -> List[str]:
    files = item.get('Files')
    if isinstance(files, list):
        names = [str(f.get('Name', '')) for f in files if isinstance(f, dict)]
        if names:
            return names
    message = find_message(str(item.get('MID') or ''))
    return (message or {}).get('files', [])


def withdraw_batch(subject: str, filename: str = '') -> Tuple[str, str]:
    """Take a batch's Winlink copy back out of Pat's outbox.

    Used when the batch has just been downloaded by hand: the copy waiting in
    Pat would otherwise be handed to the next station that connects, and the
    same traffic would be in two hands.  The message is moved to Pat's archive
    folder, not deleted, using the same request Pat's own web page makes for
    its Archive button.

    Returns (state, detail) where state is ``withdrawn``, ``gone`` (it was no
    longer in the outbox, so a station has most likely already collected it)
    or ``failed``.
    """
    ok, listing = _pat_get_json('/api/mailbox/out')
    if not ok or not isinstance(listing, list):
        return 'failed', 'Pat did not list its outbox: %s' % str(listing)[:200]
    if filename:
        # Subjects are no longer unique (QTC 10 1 W); the file name is.
        mids = [str(m.get('MID')) for m in listing
                if isinstance(m, dict) and m.get('MID') and filename in _listing_files(m)]
    else:
        mids = [str(m.get('MID')) for m in listing
                if isinstance(m, dict) and m.get('Subject') == subject and m.get('MID')]
    if not mids:
        return 'gone', 'It was no longer in the Winlink outbox, so it may already have been collected.'

    for mid in mids:
        req = request.Request(
            current_app.config['PAT_BASE_URL'] + '/api/mailbox/archive',
            data=b'',
            headers={'X-Pat-SourcePath': '/api/mailbox/out/' + mid,
                     'User-Agent': 'offline-comms/winlink_forms'},
            method='POST',
        )
        ok, detail = pat_route._pat_request(req, timeout=10)
        if not ok:
            return 'failed', 'Pat would not move it out of its outbox: %s' % str(detail)[:200]
    return 'withdrawn', ''


def _batch_fields(meta: Dict) -> Dict:
    return {
        'batch_id': meta.get('batch_id'),
        'batch': meta.get('filename'),
        'seqs': [m.get('seq') for m in meta.get('messages', [])],
        'station': rri_batch.station_call(),
    }


def on_batch_download(meta: Optional[Dict], callsign: str) -> Dict:
    """Log a download by hand, and stop the same batch going out by Winlink.

    Returns ``{'problem': ...}`` to refuse the download, or ``{'note': ...}``
    for the batch's entry in the collected list.
    """
    from flask import flash, session

    call, problem = manager_settings.clean_call(callsign)
    if problem:
        return {'problem': problem}
    if not call:
        return {'problem': 'Enter your call sign to download a batch file. '
                           'It is recorded in the message log.'}
    meta = meta or {}
    login = session.get('username', '')
    fields = _batch_fields(meta)
    message_log.append('downloaded', who=call, by=login, **fields)

    # If a copy is waiting in Pat's outbox, take it back, or the next station
    # to connect by Winlink would be handed the same batch.
    log = message_log.read()
    batch_id = meta.get('batch_id')
    posted = [e for e in log if e.get('event') == 'batch_pat_posted' and e.get('batch_id') == batch_id]
    collected = [e for e in log if e.get('event') == 'picked_up' and e.get('batch_id') == batch_id]
    if posted and not collected:
        state, detail = withdraw_batch(posted[-1].get('match') or batch_subject(meta),
                                       posted[-1].get('match_file') or posted[-1].get('batch')
                                       or meta.get('filename', ''))
        if state == 'withdrawn':
            message_log.append('pat_withdrawn', to=pat_route._to_addr(), **fields)
        else:
            message_log.append('pat_withdraw_failed', to=pat_route._to_addr(), detail=detail, **fields)
            flash('Batch file %s was downloaded, but its copy in the Winlink outbox could not be '
                  'withdrawn. %s Tell the other operators it has been taken by hand, so it is not '
                  'sent twice.' % (meta.get('filename', ''), detail), 'warning')

    note = 'downloaded by %s' % call
    if login:
        note += ' (login: %s)' % login
    return {'note': note}


def on_batch_redownload(meta: Optional[Dict], callsign: str, confirmed: bool) -> Dict:
    """Log a second copy of a collected batch.  Returns a problem to refuse it."""
    from flask import session

    call, problem = manager_settings.clean_call(callsign)
    if problem:
        return {'problem': problem}
    if not call:
        return {'problem': 'Enter your call sign to download a batch file again. '
                           'It is recorded in the message log.'}
    if not confirmed:
        return {'problem': 'This batch file has already been collected once. Tick '
                           '"I need another copy" to download it again.'}
    message_log.append('downloaded_again', who=call, by=session.get('username', ''),
                       **_batch_fields(meta or {}))
    return {}
