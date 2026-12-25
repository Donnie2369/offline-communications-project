"""Clear out old records: the General tab's "Clear out old records" card.

The owner, 2026-10-14: sent messages and logs older than a set age are deleted on
their own, in days or months.  What goes:

  * message log lines older than the cut-off (the log is rewritten once, under
    its lock, and a ``purged`` line notes what was cleared);
  * public-message records (``records/public-message-*.json``) older than the
    cut-off whose message has left the server (collected, or downloaded);
  * served-agency messages already downloaded (``*_downloaded_*.json``);
  * batch files already sent (the batch store's ``sent`` folder);
  * 2026-10-29 (note 21: the copy is always on): the server's copy of every message
    (usb_copy items) filed before the cut-off whose message has left the server.  Copies already on a
    Server Message Backup USB stay on the stick until it is wiped.

Never touched: anything still waiting to send, the queue itself, and the
Shelter Feed posts (07:57).

2026-10-15, after the first run on the server cleared 49 old test records
nobody expected:

  * Age is the date written in each record (or in its file name), never the
    file's date on disk, which a copy or restore can carry over from anywhere.
    A record whose date cannot be read is kept.
  * Nothing is cleared automatically until an admin has looked at what would
    go (``preview``) and approved it for the current "older than" setting.
    Changing the setting needs a new look first.
"""

import glob
import json
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from flask import current_app

import manager_settings
import message_log

try:
    import fcntl
except ImportError:          # Windows, for development only
    fcntl = None

STATE_NAME = 'purge_state.json'
RUN_EVERY = timedelta(hours=24)
SAMPLE = 8                   # names shown per kind in the preview
_lock = threading.Lock()

_NAME_STAMP = re.compile(r'^(\d{8})_(\d{6})_downloaded_')
_BATCH_STAMP = re.compile(r'_(\d{8})-(\d{4})Z_')


def cutoff(settings: Dict, now: Optional[datetime] = None) -> datetime:
    """The moment before which records are cleared."""
    now = now or datetime.now(timezone.utc)
    amount = int(settings.get('purge_every') or manager_settings.DEFAULTS['purge_every'])
    if settings.get('purge_unit') == 'days':
        return now - timedelta(days=amount)
    return now - timedelta(days=round(amount * 30.44))


def approved(settings: Dict) -> bool:
    """Has an admin previewed and approved clearing at the current setting?"""
    return bool(settings.get('purge_approved')) and \
        settings.get('purge_approved') == manager_settings.purge_label(settings)


def _state_path() -> str:
    return os.path.join(manager_settings.data_folder(), STATE_NAME)


def last_run() -> Dict:
    try:
        with open(_state_path(), 'r', encoding='utf-8') as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_state(state: Dict) -> None:
    path = _state_path()
    tmp = '%s.%s.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, path)


# --- when each record was made -------------------------------------------------

def _parse(text) -> Optional[datetime]:
    """A time written in a record, as UTC.  Times without a zone are taken as UTC
    (the server's containers run on UTC)."""
    if not text:
        return None
    try:
        when = datetime.fromisoformat(str(text).strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc)


def _read_json(path: str) -> Optional[Dict]:
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _public_when(data: Dict) -> Optional[datetime]:
    return _parse(data.get('filed_utc')) or _parse(data.get('timestamp'))


def _agency_when(path: str) -> Optional[datetime]:
    data = _read_json(path)
    when = _parse(data.get('timestamp')) if data else None
    if when is None:
        m = _NAME_STAMP.match(os.path.basename(path))
        if m:
            try:
                when = datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
            except ValueError:
                when = None
    return when


def _batch_when(path: str) -> Optional[datetime]:
    m = _BATCH_STAMP.search(os.path.basename(path))
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M').replace(tzinfo=timezone.utc)
    except ValueError:
        return None


# --- what would go -------------------------------------------------------------

def _delivered_seqs() -> set:
    """Message numbers that have left the server: collected or downloaded."""
    done = set()
    for entry in message_log.read():
        if entry.get('event') in ('picked_up', 'downloaded', 'downloaded_again'):
            if entry.get('seq') is not None:
                done.add(entry['seq'])
            for seq in entry.get('seqs') or []:
                done.add(seq)
    return done


def _old_log_lines(before: datetime) -> int:
    count = 0
    for entry in message_log.read():
        when = message_log.parse_time(entry.get('at', '')) if isinstance(entry, dict) else None
        if when is not None and when < before:
            count += 1
    return count


def _old_public(before: datetime, delivered: set) -> List[str]:
    folder = current_app.config['SUBMISSION_RECORDS_FOLDER']
    found = []
    for path in sorted(glob.glob(os.path.join(folder, 'public-message-*.json'))):
        data = _read_json(path)
        if not data:
            continue
        when = _public_when(data)
        if when is not None and when < before and data.get('seq') in delivered:
            found.append(path)
    return found


def _old_agency(before: datetime) -> List[str]:
    found = []
    for folder in sorted({current_app.config['SUBMISSIONS_FOLDER'], current_app.config['SUBMISSION_RECORDS_FOLDER']}):
        for path in sorted(glob.glob(os.path.join(folder, '*_downloaded_*.json'))):
            when = _agency_when(path)
            if when is not None and when < before:
                found.append(path)
    return found


def _old_batches(before: datetime) -> List[str]:
    root = current_app.config.get('RRI_DATA_ROOT') or os.path.join(
        current_app.config['SUBMISSIONS_FOLDER'], 'rri')
    found = []
    for path in sorted(glob.glob(os.path.join(root, 'spool', 'sent', '*'))):
        if not os.path.isfile(path):
            continue
        when = _batch_when(path)
        if when is not None and when < before:
            found.append(path)
    return found


def _old_copy(before: datetime) -> List[str]:
    """Ids of copy items filed before ``before`` whose message has left the server (not 'active')."""
    try:
        import usb_copy
        index = usb_copy._index()
    except Exception:
        return []
    found = []
    for item_id, meta in sorted(index.items()):
        when = _parse(meta.get('filed'))
        if when is not None and when < before and (meta.get('place') or 'active') != 'active':
            found.append(item_id)
    return found


def _remove_copy(ids: List[str]) -> int:
    if not ids:
        return 0
    import usb_copy
    index = usb_copy._index()
    removed = 0
    for item_id in ids:
        try:
            os.remove(usb_copy.folder('items', item_id + '.json'))
        except OSError:
            pass
        if index.pop(item_id, None) is not None:
            removed += 1
    usb_copy.write_manifest(index)
    return removed


def _survey(settings: Dict, now: datetime) -> Tuple[datetime, int, List[str], List[str], List[str]]:
    before = cutoff(settings, now)
    return (before, _old_log_lines(before), _old_public(before, _delivered_seqs()),
            _old_agency(before), _old_batches(before))


def preview(now: Optional[datetime] = None) -> Dict:
    """What a clear-out at the current setting would delete.  Deletes nothing."""
    settings = manager_settings.load()
    now = now or datetime.now(timezone.utc)
    before, log_lines, public, agency, batches = _survey(settings, now)
    copy_ids = _old_copy(before)

    def names(paths):
        return [os.path.basename(p) for p in paths[:SAMPLE]]
    return {
        'setting': manager_settings.purge_label(settings),
        'before': before.strftime('%Y-%m-%d'),
        'log_lines': log_lines,
        'public_records': len(public), 'public_names': names(public),
        'agency_downloaded': len(agency), 'agency_names': names(agency),
        'sent_batches': len(batches), 'batch_names': names(batches),
        'copy_items': len(copy_ids),
        'total': log_lines + len(public) + len(agency) + len(batches) + len(copy_ids),
    }


# --- clearing ------------------------------------------------------------------

def _purge_log(before: datetime) -> int:
    """Rewrite the message log without lines older than ``before``."""
    path = message_log.path()
    if not os.path.exists(path):
        return 0
    removed = 0
    with open(path, 'r+', encoding='utf-8') as f:
        if fcntl is not None:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            kept = []
            for line in f:
                try:
                    when = message_log.parse_time(json.loads(line).get('at', ''))
                except (ValueError, AttributeError):
                    when = None
                if when is not None and when < before:
                    removed += 1
                else:
                    kept.append(line)
            if removed:
                f.seek(0)
                f.writelines(kept)
                f.truncate()
        finally:
            if fcntl is not None:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    return removed


def _remove(paths: List[str]) -> int:
    removed = 0
    for path in paths:
        try:
            os.remove(path)
            removed += 1
        except OSError:
            pass
    return removed


def run(force: bool = False, now: Optional[datetime] = None) -> Optional[Dict]:
    """Clear out old records if it is time.  Returns what was done.

    On its own (``force`` False) it runs only when switched on, approved for the
    current setting, and not already run in the last 24 hours.  ``force`` is the
    admin's "Yes, clear these now" after a preview.
    """
    settings = manager_settings.load()
    if not force:
        if not settings.get('purge_on') or not approved(settings):
            return None
    now = now or datetime.now(timezone.utc)
    state = last_run()
    if not force and state.get('at'):
        previous = message_log.parse_time(state['at'])
        if previous is not None and now - previous < RUN_EVERY:
            return None
    if not _lock.acquire(blocking=False):
        return None
    try:
        before, _count, public, agency, batches = _survey(settings, now)
        result = {
            'at': now.replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'before': before.strftime('%Y-%m-%d'),
            'log_lines': _purge_log(before),
            'public_records': _remove(public),
            'agency_downloaded': _remove(agency),
            'sent_batches': _remove(batches),
            'copy_items': _remove_copy(_old_copy(before)),
        }
        cleared = sum(v for k, v in result.items() if isinstance(v, int))
        if cleared:
            message_log.append('purged', detail='%d log lines, %d public records, %d served-agency, '
                               '%d batch files, %d message copies from before %s' % (
                                   result['log_lines'], result['public_records'],
                                   result['agency_downloaded'], result['sent_batches'], result['copy_items'],
                                   result['before']))
        _write_state(result)
        return result
    finally:
        _lock.release()


def tick() -> None:
    """From the background pass: never let a problem here stop the pass."""
    try:
        run()
    except Exception:
        current_app.logger.exception('could not clear out old records')
