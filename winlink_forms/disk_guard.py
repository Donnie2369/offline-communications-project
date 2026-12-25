"""Room for messages, and a loud warning when a message could not be saved.

The owner, 2026-10-17: "would be a disaster if someone thinks they have all the
messages and we are missing any. The point is getting the messages out."

Three things:

  * A reserve: the larger of 50 GB or 5% of the disk that holds the messages.
    Library downloads, ZIM copies, uploads on the Manager and videos are
    refused once they would eat into it.  Messages (the public form, served
    agency forms, edits) may still use it.  ``reserve_for(path)`` is the rule;
    the library helper and ZIM maker use the same rule from library_shared.
  * A record of every message that could not be saved.  It is written to
    shared memory first (``/dev/shm``), which works even when the disk is
    full, and to the data folder as well when it can be.
  * A banner on every Manager page: yellow when free space nears the reserve,
    red below it, red when a message could not be saved or when a message
    number is unaccounted for (message_numbers.py).  It refreshes once a
    minute without reloading the page.
"""

import json
import os
import shutil
import tempfile
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

from flask import (Blueprint, current_app, flash, jsonify, redirect, request,
                   session, url_for)

disk_guard_bp = Blueprint('disk_guard', __name__)

GB = 1000 ** 3
RESERVE_GB = float(os.getenv('MESSAGE_RESERVE_GB', '50'))
RESERVE_PCT = float(os.getenv('MESSAGE_RESERVE_PCT', '5'))
# Yellow this far above the reserve.
WARN_GB = float(os.getenv('MESSAGE_RESERVE_WARN_GB', '10'))
# Below this even messages are in danger.
CRITICAL_BYTES = int(float(os.getenv('MESSAGE_CRITICAL_GB', '1')) * GB)
# Requests bigger than this on the Manager are uploads, and are checked.
UPLOAD_CHECK_BYTES = 256 * 1024
# Manager addresses that save messages: these may use the reserve.
MESSAGE_PATHS = ('/manager/edit/',)

FAILURES = 'message_failures.jsonl'
ACK = 'message_failures_ack.json'


def human(n) -> str:
    n = float(n or 0)
    for unit in ('bytes', 'KB', 'MB', 'GB', 'TB'):
        if abs(n) < 1000 or unit == 'TB':
            return ('%d %s' % (n, unit)) if unit == 'bytes' else ('%.1f %s' % (n, unit))
        n /= 1000.0
    return '%.1f TB' % n


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


# --- the reserve ---------------------------------------------------------------

def reserve_for(path: str) -> int:
    """Bytes kept free for messages on the disk holding ``path``."""
    try:
        total = shutil.disk_usage(path).total
    except OSError:
        total = 0
    # 30 Oct 2026 (Pi install): the fixed 50 GB floor was most of a 64 GB card. The floor is now at most a tenth of the
    # disk, so big disks (500 GB and up: the QTH, the gobox) keep exactly what they had; a 64 GB card keeps 6.4 GB.
    floor = min(RESERVE_GB * GB, total * 0.10) if total else RESERVE_GB * GB
    return int(max(floor, total * RESERVE_PCT / 100.0))


def messages_folder() -> str:
    return current_app.config.get('SUBMISSIONS_FOLDER', 'submissions')


def space(path: Optional[str] = None) -> Dict:
    """Free space, reserve and the level for the disk holding ``path``."""
    path = path or messages_folder()
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return {'known': False, 'level': 'red', 'free': 0, 'total': 0, 'reserve': 0,
                'text': 'The free space on the message disk cannot be read.'}
    reserve = reserve_for(path)
    warn = reserve + int(max(WARN_GB * GB, usage.total * 0.02))
    free = usage.free
    if free < CRITICAL_BYTES:
        level = 'red'
        text = ('The message disk is FULL (%s free). New messages may not save. Free space now: '
                'delete old downloads, videos or library files.' % human(free))
    elif free < reserve:
        level = 'red'
        text = ('Free space is below the %s kept for messages (%s free). Downloads, ZIM copies, uploads '
                'and videos are stopped; messages are still being saved.' % (human(reserve), human(free)))
    elif free < warn:
        level = 'yellow'
        text = ('Free space is getting close to the %s kept for messages (%s free). Downloads, uploads and '
                'videos stop at the reserve.' % (human(reserve), human(free)))
    else:
        level = ''
        text = '%s free; %s kept for messages.' % (human(free), human(reserve))
    return {'known': True, 'level': level, 'free': free, 'total': usage.total, 'reserve': reserve,
            'text': text, 'free_text': human(free), 'reserve_text': human(reserve)}


def room_for(nbytes: int, path: Optional[str] = None) -> bool:
    """Whether ``nbytes`` more can be written without eating into the reserve."""
    path = path or messages_folder()
    try:
        free = shutil.disk_usage(path).free
    except OSError:
        return False
    return free - int(nbytes or 0) >= reserve_for(path)


# --- messages that could not be saved -----------------------------------------

def _shm_folder() -> str:
    for base in (os.getenv('MESSAGE_GUARD_SHM', ''), '/dev/shm', tempfile.gettempdir()):
        if not base:
            continue
        folder = os.path.join(base, 'kj6ttn-guard')
        try:
            os.makedirs(folder, exist_ok=True)
            return folder
        except OSError:
            continue
    return tempfile.gettempdir()


def _disk_folder() -> Optional[str]:
    try:
        import manager_settings
        return manager_settings.data_folder()
    except Exception:
        return None


def _folders() -> List[str]:
    out = [_shm_folder()]
    disk = _disk_folder()
    if disk and disk not in out:
        out.append(disk)
    return out


def note_failure(kind: str, detail: str, seq=None, **fields) -> Dict:
    """Record that a message could not be saved.  Never raises."""
    ms = int(time.time() * 1000)
    entry = {'id': '%d-%d' % (ms, os.getpid()), 'ms': ms, 'at': _now(), 'kind': kind,
             'detail': str(detail or '')[:300]}
    if seq is not None:
        entry['seq'] = seq
    entry.update({k: v for k, v in fields.items() if v not in (None, '')})
    line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + '\n'
    for folder in _folders():
        try:
            with open(os.path.join(folder, FAILURES), 'a', encoding='utf-8') as f:
                f.write(line)
        except OSError:
            continue
    try:
        current_app.logger.error('MESSAGE NOT SAVED (%s) %s: %s', kind, seq if seq is not None else '', detail)
    except Exception:
        pass
    return entry


def _ack_ms() -> int:
    best = 0
    for folder in _folders():
        try:
            with open(os.path.join(folder, ACK), encoding='utf-8') as f:
                best = max(best, int(json.load(f).get('ms') or 0))
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return best


def failures(include_seen: bool = False) -> List[Dict]:
    """Messages that could not be saved, newest first (only those since the last OK)."""
    seen_until = 0 if include_seen else _ack_ms()
    found = {}
    for folder in _folders():
        try:
            with open(os.path.join(folder, FAILURES), encoding='utf-8') as f:
                for line in f:
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(e, dict) and e.get('id') and int(e.get('ms') or 0) > seen_until:
                        found[e['id']] = e
        except OSError:
            continue
    return sorted(found.values(), key=lambda e: e.get('at', ''), reverse=True)


KIND_TEXT = {
    'public': 'A public welfare message was NOT accepted',
    'public_record': 'A public message was accepted, but its saved copy (for View and Edit) could not be written',
    'log': 'A line could not be written to the message log',
    'agency': 'A served-agency form was NOT saved',
    'edit': 'An edit could not be saved',
}


def describe_failure(e: Dict) -> str:
    text = KIND_TEXT.get(e.get('kind'), 'A message could not be saved')
    if e.get('seq') is not None:
        text += ' (message number %s)' % e['seq']
    if e.get('form'):
        text += ' (%s)' % e['form']
    return '%s at %s UTC: %s' % (text, str(e.get('at', ''))[11:16], e.get('detail') or 'no details')


# --- the banner ----------------------------------------------------------------

def status() -> Dict:
    """Everything the banner shows."""
    out = {'space': space(), 'failures': [], 'numbers': None}
    try:
        out['failures'] = [dict(e, text=describe_failure(e)) for e in failures()[:5]]
        out['failure_count'] = len(failures())
    except Exception:
        current_app.logger.exception('could not read the message failure list')
    try:
        import message_numbers
        summary = message_numbers.summary()
        out['numbers'] = summary
    except Exception:
        current_app.logger.exception('could not check the message numbers')
    out['handoff'] = None
    try:
        import handoff_view
        out['handoff'] = handoff_view.banner()
    except Exception:
        current_app.logger.exception('could not check the USB hand-off')
    out['agency'] = None
    try:
        import agency_queue
        out['agency'] = agency_queue.banner()
    except Exception:
        current_app.logger.exception('could not check the served-agency forms')
    out['site'] = None
    try:                              # 2026-10-28 ("This site"): no location yet = the public form is not open
        import rri_batch
        if not rri_batch.origin_place():
            out['site'] = "Set this site's location before the public can send messages"
    except Exception:
        current_app.logger.exception('could not check the site location')
    level = out['space']['level']
    if out['failures'] or (out['numbers'] and out['numbers'].get('bad')) or out['handoff'] or out['agency'] or out['site']:
        level = 'red'
    out['level'] = level
    return out


@disk_guard_bp.app_context_processor
def _inject():
    # Only drawn on Manager pages for someone signed in; the work is skipped
    # everywhere else (the public form above all).
    if not session.get('logged_in'):
        return {}

    def guard_status():
        try:
            return status()
        except Exception:
            current_app.logger.exception('disk guard status failed')
            return {'level': '', 'space': {'known': False}, 'failures': [], 'numbers': None}
    return {'guard_status': guard_status}


def _login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


@disk_guard_bp.route('/manager/guard.json')
@_login_required
def guard_json():
    s = status()
    n = s.get('numbers') or {}
    return jsonify({
        'level': s['level'],
        'space': {k: s['space'].get(k) for k in ('level', 'text', 'free_text', 'reserve_text')},
        'failures': [e['text'] for e in s['failures']],
        'failure_count': s.get('failure_count', 0),
        'numbers_bad': n.get('bad', 0),
        'numbers_text': n.get('bad_text', ''),
        'handoff': s.get('handoff') or '',
        'agency': s.get('agency') or '',
        'site': s.get('site') or '',
    })


@disk_guard_bp.route('/manager/guard/ack', methods=['POST'])
@_login_required
def guard_ack():
    """'I have dealt with these': hide the failures listed so far."""
    entry = {'at': _now(), 'ms': int(time.time() * 1000), 'by': session.get('username', '')}
    for folder in _folders():
        try:
            with open(os.path.join(folder, ACK), 'w', encoding='utf-8') as f:
                json.dump(entry, f)
        except OSError:
            continue
    flash('Marked as dealt with. A new failure will show the red banner again.', 'success')
    back = request.form.get('back') or ''
    if not back.startswith('/') or back.startswith('//'):
        back = url_for('manager')
    return redirect(back)


# --- uploads may not use the reserve ------------------------------------------

@disk_guard_bp.before_app_request
def _guard_uploads():
    if request.method not in ('POST', 'PUT'):
        return None
    path = request.path or ''
    if not path.startswith('/manager/') or path.startswith(MESSAGE_PATHS):
        return None
    size = request.content_length or 0
    if size < UPLOAD_CHECK_BYTES:
        return None
    if room_for(size):
        return None
    s = space()
    text = ('Not saved: the server keeps its last %s free for messages, and this upload (%s) would '
            'use it (%s free now). Free some space first.' % (s.get('reserve_text', ''), human(size),
                                                               s.get('free_text', '')))
    best = request.accept_mimetypes.best_match(['application/json', 'text/html'])
    if best == 'text/html' and request.accept_mimetypes['text/html'] > request.accept_mimetypes['application/json']:
        flash(text, 'error')
        back = request.referrer or ''
        if not back.startswith(request.host_url):
            back = url_for('manager')
        return redirect(back)
    return jsonify({'ok': False, 'error': text}), 507
