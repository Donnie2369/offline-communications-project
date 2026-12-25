"""One progress line for every download and copy on the Manager (24 Nov 2026).

Field request (23 Nov): the Translator card only said "downloading..." with no number, so nobody could tell a slow
download from a frozen one.  Every card that downloads or copies something now shows the same line:

    [=========>          ]  42%
    612 MB of 1.5 GB  ·  3.2 MB/s  ·  about 5 minutes left  ·  last activity 4 seconds ago

and, when nothing has moved for a while, a yellow "No progress for 7 minutes" instead of looking alive.

How it works
------------
* measure(key, done, total, ...) turns what a helper reports into the numbers above.  Helpers that already know
  their speed, time left, start time or the time the last bytes arrived pass them in; for the rest the Manager
  watches the count itself: it keeps, per download, the first count it saw and when, and the last time the count
  changed (progress-seen.json in the Manager's data folder).  So speed and "last activity" work for every card,
  even ones whose helper reports only "done" and "total".
* The template partial (templates/_progress_line.html, macro progress_line) draws it, and the small script
  (static/progress_line.js) keeps "last activity" ticking between refreshes and turns the line yellow when the
  quiet time passes the limit.  Cards that refresh themselves call plUpdate(element, data) with public(p).
* Units: 'bytes' (sizes), or a word for counted things ('steps', 'files', 'pages') shown as "4,884 of 28,663 steps".
"""

import json
import os
import re
import threading
import time
from typing import Dict, Optional

import library_shared as shared

FILE_NAME = 'progress-seen.json'
STALL_AFTER = 300          # 5 minutes with no change: say so in yellow
FORGET_AFTER = 2 * 86400   # a download not seen for 2 days is dropped from the file
KEY_RE = re.compile(r'^[A-Za-z0-9_.:-]{1,80}$')
_lock = threading.Lock()


def _folder() -> str:
    try:
        from flask import current_app
        folder = current_app.config.get('MANAGER_DATA_FOLDER') or os.path.join(
            current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager')
    except RuntimeError:                      # outside a request (tests, helpers)
        folder = os.environ.get('PROGRESS_SEEN_FOLDER', '/tmp')
    os.makedirs(folder, exist_ok=True)
    return folder


def _load(path: str) -> Dict:
    try:
        if os.path.islink(path):
            return {}
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path: str, data: Dict) -> None:
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        pass


def _epoch(value) -> Optional[float]:
    """A time from a helper: seconds since 1970, or '2026-11-24T10:41:00Z'."""
    if value in (None, ''):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        import calendar
        return float(calendar.timegm(time.strptime(str(value)[:19], '%Y-%m-%dT%H:%M:%S')))
    except ValueError:
        return None


def count_text(n, unit: str) -> str:
    if unit == 'bytes':
        return shared.human_size(n) or '0 bytes'
    try:
        return '{:,}'.format(int(n))
    except (TypeError, ValueError):
        return '0'


def speed_text(per_second: float, unit: str) -> str:
    if per_second <= 0:
        return ''
    if unit == 'bytes':
        return '%s/s' % shared.human_size(per_second)
    if per_second >= 1:
        return '%s %s a second' % (('%.0f' if per_second >= 10 else '%.1f') % per_second, unit)
    per_minute = per_second * 60
    return '%s %s a minute' % (('%.0f' if per_minute >= 10 else '%.1f') % per_minute, unit)


def ago_text(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return '%d second%s ago' % (seconds, '' if seconds == 1 else 's')
    minutes = seconds // 60
    if minutes < 120:
        return '%d minute%s ago' % (minutes, '' if minutes == 1 else 's')
    return '%d hours ago' % (minutes // 60)


def quiet_text(seconds: float) -> str:
    minutes = max(1, int(seconds // 60))
    if minutes < 120:
        return 'No progress for %d minute%s' % (minutes, '' if minutes == 1 else 's')
    return 'No progress for %d hours' % (minutes // 60)


def measure(key: str, done, total=0, *, unit: str = 'bytes', speed=None, eta_seconds=None, started_at=None,
            changed_at=None, stall_after: int = STALL_AFTER, step: str = '', now: Optional[float] = None,
            remember: bool = True) -> Dict:
    """The numbers for one progress line.

    key          a short name for this download ('library:current', 'speech:voices', 'zim:<job id>' ...)
    done, total  how much is done and the whole amount (total 0 or None when not known)
    unit         'bytes', or a plural word for counted things ('steps', 'files', 'pages')
    speed        per second, if the helper knows it (bytes, or units)
    eta_seconds  time left, if the helper knows it
    started_at   when it started (epoch or ISO time), if the helper knows it
    changed_at   when the count last moved (epoch or ISO time), if the helper knows it
    step         what it is doing right now, in words ('getting the list of voices'), shown before the numbers
    """
    now = time.time() if now is None else float(now)
    try:
        done = max(0, int(done or 0))
    except (TypeError, ValueError):
        done = 0
    try:
        total = max(0, int(total or 0))
    except (TypeError, ValueError):
        total = 0
    started, changed = _epoch(started_at), _epoch(changed_at)

    seen = {}
    if remember and KEY_RE.match(key or ''):
        path = os.path.join(_folder(), FILE_NAME)
        with _lock:
            data = _load(path)
            seen = data.get(key) or {}
            if not seen or done < int(seen.get('done', 0)) or total != int(seen.get('total', 0)):
                # a new download, or the same name started again: start watching from here
                seen = {'first_done': done, 'first_at': now, 'done': done, 'total': total, 'changed_at': now}
            elif done != int(seen.get('done', 0)):
                seen.update(done=done, changed_at=now)
            seen['seen_at'] = now
            data[key] = seen
            for k in [k for k, v in data.items() if now - float((v or {}).get('seen_at', 0)) > FORGET_AFTER]:
                data.pop(k, None)
            _save(path, data)

    if changed is None:
        changed = float(seen.get('changed_at', now)) if seen else now
    if speed in (None, 0) and seen and now - float(seen.get('first_at', now)) >= 5:
        moved = done - int(seen.get('first_done', done))
        span = now - float(seen['first_at'])
        speed = moved / span if moved > 0 and span > 0 else 0
    if (speed in (None, 0)) and started and now - started >= 5 and done > 0:
        speed = done / (now - started)
    speed = float(speed or 0)
    if eta_seconds in (None, 0) and total and speed > 0 and done < total:
        eta_seconds = (total - done) / speed

    idle = max(0.0, now - changed)
    stalled = idle >= stall_after and (not total or done < total)
    if stalled:                     # an average speed and a time left would look alive: leave them out
        speed, eta_seconds = 0.0, None
    out = {
        'known_total': bool(total),
        'percent': min(100, int(done * 100 / total)) if total else 0,
        'done': done,
        'total': total,
        'unit': unit,
        'done_text': count_text(done, unit),
        'total_text': count_text(total, unit) if total else '',
        'speed_text': speed_text(speed, unit),
        'eta_text': shared.duration_text(eta_seconds) + ' left' if eta_seconds else '',
        'step': step,
        'changed_at': changed,
        'idle': idle,
        'idle_text': ago_text(idle),
        'stall_after': int(stall_after),
        'stalled': stalled,
        'stall_text': quiet_text(idle) if stalled else '',
    }
    out['numbers'] = numbers_text(out)
    return out


def numbers_text(p: Dict) -> str:
    """'612 MB of 1.5 GB · 3.2 MB/s · about 5 minutes left' (or '4,884 steps so far' with no total)."""
    unit_word = '' if p.get('unit') == 'bytes' else ' ' + p.get('unit', '')
    if p.get('known_total'):
        parts = ['%s of %s%s' % (p['done_text'], p['total_text'], unit_word)]
    elif p.get('done'):
        parts = ['%s%s so far' % (p['done_text'], unit_word)]
    else:
        parts = []                  # nothing yet (a step in words says what is happening)
    if p.get('speed_text'):
        parts.append(p['speed_text'])
    if p.get('eta_text'):
        parts.append(p['eta_text'])
    return ' · '.join(parts)


def public(p: Optional[Dict]) -> Optional[Dict]:
    """What a card's refresh sends to the page (no file paths, nothing private)."""
    if not p:
        return None
    keep = ('known_total', 'percent', 'unit', 'done_text', 'total_text', 'speed_text', 'eta_text', 'step',
            'changed_at', 'idle', 'stall_after', 'stalled', 'stall_text')
    out = {k: p.get(k) for k in keep}
    out['numbers'] = p.get('numbers') or numbers_text(p)
    return out
