"""Boot stick logs collected here, and sending them to the hub (19 Nov 2026).

A boot stick stays in its laptop and keeps the laptop's log on itself.  When the stick is plugged into this station,
the USB helper (usb_handoff/handoff_helper.py) copies each new log into handoff/sticklogs/<stick>/ and adds this
station's line to the stick's sync.txt.  This module:

  * sends the collected logs to the hub at each check-in (hub_client.checkin calls send_waiting), first asking the
    hub which it already has (another station may have sent the same log), a few per check-in;
  * remembers what went in hub/sticklogs-sent.json ({stick: {file: sha256}}), which the helper reads for the
    "hub sent / pending" part of the next sync line;
  * gives the Boot sticks card its summary (summary()).

How much goes to the hub follows this station's channel (logging by channel, 18 Nov 2026): R&D and Field Test send
the log as collected (the stick's own level already made Field Test logs lighter); Stable sends only a summary
(the top of the log and a count of warning and error lines).  Logs never hold message contents.
"""

import base64
import gzip
import json
import os
import re
import time
from typing import Dict, List

PER_CHECKIN = 10                     # logs sent per check-in at most
BYTES_PER_CHECKIN = 30 * 1000 * 1000  # and at most this much log text
SAFE_KEY = re.compile(r'^(b-[0-9a-f]{8}|u-[A-Za-z0-9-]{1,64})$')
SAFE_NAME = re.compile(r'^[A-Za-z0-9_-]{1,40}-\d{8}-\d{4}\.txt$')


def _now() -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def _read(path: str, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f)
    os.replace(tmp, path)


def folder() -> str:
    import handoff_view
    return handoff_view.folder('sticklogs')


def sent_path() -> str:
    import hub_client
    return os.path.join(hub_client.folder(), 'sticklogs-sent.json')


def sent() -> Dict:
    d = _read(sent_path(), {}) or {}
    return d if isinstance(d, dict) else {}


def sticks() -> List[Dict]:
    """Each stick this station has collected from: its index (files, sync lines), newest first."""
    out = []
    top = folder()
    try:
        keys = os.listdir(top)
    except OSError:
        return out
    for key in keys:
        if not SAFE_KEY.match(key):
            continue
        idx = _read(os.path.join(top, key, 'index.json'), {}) or {}
        if isinstance(idx, dict) and isinstance(idx.get('files'), dict):
            idx['key'] = key
            out.append(idx)
    out.sort(key=lambda i: str(i.get('seen') or ''), reverse=True)
    return out


def waiting() -> List[Dict]:
    """Logs not yet at the hub: [{'key', 'file', 'sha256', 'bytes', 'path', 'index'}], oldest first."""
    done = sent()
    out = []
    for idx in sticks():
        for name, rec in (idx.get('files') or {}).items():
            if not SAFE_NAME.match(name) or not isinstance(rec, dict):
                continue
            if (done.get(idx['key']) or {}).get(name) == rec.get('sha256'):
                continue
            path = os.path.join(folder(), idx['key'], name)
            if os.path.isfile(path):
                out.append({'key': idx['key'], 'file': name, 'sha256': rec.get('sha256', ''), 'bytes': rec.get('bytes', 0),
                            'collected': rec.get('collected', ''), 'path': path, 'index': idx})
    out.sort(key=lambda w: w['collected'])
    return out


def summary_text(data: bytes) -> bytes:
    """A Stable station sends only this: the top of the log and how many warning and error lines it has."""
    text = data.decode('utf-8', 'replace')
    lines = text.splitlines()
    bad = sum(1 for ln in lines if re.search(r'\b(error|fail(ed|ure)?|traceback|critical)\b', ln, re.I))
    warn = sum(1 for ln in lines if re.search(r'\bwarn(ing)?\b', ln, re.I))
    head = '\n'.join(lines[:60])
    return ('%s\n\n== summary only (Stable station): %d lines in the whole log, %d with errors, %d with warnings ==\n'
            % (head, len(lines), bad, warn)).encode('utf-8')


def _mark(key: str, name: str, sha: str) -> None:
    d = sent()
    d.setdefault(key, {})[name] = sha
    _write(sent_path(), d)


def send_waiting(post, auth: str, chan: str) -> str:
    """Send the waiting logs (post = hub_client._post).  Returns words for the check-in result, or ''."""
    todo = waiting()
    if not todo:
        return ''
    try:
        ans = post('/api/v1/stick-log/have', {'items': [{'stick': w['key'], 'file': w['file'], 'sha256': w['sha256']}
                                                         for w in todo[:200]]}, auth)
        have = {(h.get('stick'), h.get('file'), h.get('sha256')) for h in ans.get('have') or [] if isinstance(h, dict)}
    except RuntimeError as e:
        if '(404' in str(e):
            return ', %d boot stick log%s waiting (the hub does not take them yet)' % (len(todo), '' if len(todo) == 1 else 's')
        return ', boot stick logs not sent (%s)' % e
    already = 0
    for w in todo:
        if (w['key'], w['file'], w['sha256']) in have:
            _mark(w['key'], w['file'], w['sha256'])
            already += 1
    todo = [w for w in todo if (w['key'], w['file'], w['sha256']) not in have]
    n, total, problem = 0, 0, ''
    for w in todo:
        if n >= PER_CHECKIN or total >= BYTES_PER_CHECKIN:
            break
        try:
            with open(w['path'], 'rb') as f:
                data = f.read(BYTES_PER_CHECKIN + 1)
        except OSError:
            continue
        summary = chan == 'stable'
        body = summary_text(data) if summary else data
        idx = w['index']
        payload = {'stick': w['key'], 'stick_id': idx.get('stick_id') or '', 'label': str(idx.get('label') or '')[:40],
                   'boot': bool(idx.get('boot')), 'file': w['file'], 'sha256': w['sha256'], 'bytes': len(data),
                   'summary': summary, 'collected': w['collected'],
                   'gz': base64.b64encode(gzip.compress(body, 6)).decode('ascii'),
                   'sync': [str(s.get('line') or '')[:400] for s in (idx.get('sync') or [])[-20:] if isinstance(s, dict)]}
        try:
            ans = post('/api/v1/stick-log', payload, auth, timeout=180)   # a big log on a slow link
        except RuntimeError as e:
            problem = str(e)
            break
        if ans.get('ok'):
            _mark(w['key'], w['file'], w['sha256'])
            n += 1
            total += len(data)
    left = len(waiting())
    words = ''
    if n or already:
        words = ', %d boot stick log%s sent' % (n + already, '' if n + already == 1 else 's')
    if problem:
        words += ', boot stick logs stopped (%s)' % problem
    if left:
        words += ', %d still waiting' % left
    return words


def summary() -> Dict:
    """For the Boot sticks card: per stick, how many logs, how many wait for the hub, its last sync lines."""
    done = sent()
    rows = []
    try:
        import usb_sticks
        me = usb_sticks.identity().get('server_id') or ''
    except Exception:
        me = ''
    for idx in sticks()[:20]:
        files = idx.get('files') or {}
        wait = [n for n, r in files.items() if isinstance(r, dict) and (done.get(idx['key']) or {}).get(n) != r.get('sha256')]
        sync = [s for s in (idx.get('sync') or []) if isinstance(s, dict)]
        rows.append({'stick': idx.get('stick_id') or idx.get('label') or idx['key'], 'logs': len(files), 'waiting': len(wait),
                     'seen': idx.get('seen', ''), 'sync': sync[-5:],
                     'elsewhere': [s for s in sync if s.get('ok') and not s.get('mine') and s.get('id') != me][-1:]})
    return {'sticks': rows, 'waiting': sum(r['waiting'] for r in rows)}
