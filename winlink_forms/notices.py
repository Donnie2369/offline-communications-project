"""Signed notices from the project hub, shown inside the Manager (8 Nov 2026).

Email is never the only way the project reaches a station: the hub hands its notices out with each check-in or report,
and the Manager shows them as a line at the top of its pages (admins, until dismissed) and in the Notices list on the
Hub card.  A notice is shown only when its signature checks out; anything else is not shown, and is logged.

Two kinds:
  * security: signed offline by the project owner with the release key, exactly like a release (minisign), checked
    against the keys this station already trusts (release-keys.pub, the same file as setup/release-keys.pub).
  * news:     signed by the hub with its own news key.  The station keeps (pins) that key the first time it hears it;
    a different key later is refused, unless the change itself comes in a security notice (a "News-key:" line).

A notice is plain text: header lines, an empty line, then the text:
    Notice: security            (or news)
    ID: s-2026-11-20-1          (letters, numbers, dot, dash, underscore; up to 40)
    Channel: all                (test, stable or all)
    Date: 2026-11-20
    Title: Update now: a fix for the sign-in page
    News-key: <base64>          (security notices only, when the hub's news key changes)

    The text.

The check (Ed25519 and minisign) is release_verify.py, the same file as setup/release_verify.py: plain Python, nothing
to install.  Kept in notices.json in the hub folder: the notices that checked out, the ones dismissed, the pinned news
key, and the last few refused (for the Hub card).
"""

import base64
import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

import release_verify

notices_bp = Blueprint('notices', __name__)

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = ('news', 'security')
CHANNELS = ('test', 'stable', 'rd', 'all')
MAX_NOTICE = 8 * 1024
MAX_KEPT = 20
ID_RE = re.compile(r'^[A-Za-z0-9._-]{1,40}$')


def keys_file() -> str:
    return os.environ.get('NOTICE_KEYS_FILE') or os.path.join(HERE, 'release-keys.pub')


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _path() -> str:
    import hub_client
    return os.path.join(hub_client.folder(), 'notices.json')


def load() -> Dict:
    try:
        with open(_path(), encoding='utf-8') as f:
            d = json.load(f)
            d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    d.setdefault('notices', [])
    d.setdefault('dismissed', [])
    d.setdefault('refused', [])
    d.setdefault('news_key', {})
    return d


def _save(d: Dict) -> None:
    path = _path()
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)
    os.replace(path + '.tmp', path)


def parse(text: str) -> Optional[Dict]:
    """The notice's header lines and text, or None when it is not a notice."""
    text = (text or '').lstrip('\ufeff')       # a BOM (Windows Notepad) is signed with the rest, but is not a header
    m = re.search(r'\r?\n\r?\n', text)
    if not m:
        return None
    h = {}
    for line in text[:m.start()].split('\n'):
        hm = re.match(r'^([A-Za-z-]+):\s*(.*?)\s*$', line.rstrip('\r'))
        if not hm:
            return None
        h[hm.group(1).lower()] = hm.group(2)
    if h.get('notice') not in KINDS or not ID_RE.match(h.get('id') or '') or h.get('channel') not in CHANNELS or not h.get('title'):
        return None
    return {'kind': h['notice'], 'id': h['id'], 'channel': h['channel'], 'title': h['title'][:200],
            'date': (h.get('date') or '')[:20], 'news_key': h.get('news-key') or '', 'body': text[m.end():].strip()[:4000]}


def _key_bytes(b64: str) -> Optional[bytes]:
    try:
        raw = base64.b64decode(str(b64 or ''), validate=True)
    except (ValueError, TypeError):
        return None
    return raw if len(raw) == 32 else None


def _refuse(d: Dict, nid: str, why: str) -> None:
    try:
        current_app.logger.warning('hub notice %s not shown: %s', nid or '(no ID)', why)
    except Exception:
        pass
    if not any(r.get('id') == nid and r.get('why') == why for r in d['refused']):
        d['refused'] = ([{'id': nid, 'why': why, 'at': _now()}] + d['refused'])[:10]


def check_one(d: Dict, item: Dict) -> Optional[Dict]:
    """The notice if its signature checks out, else None (refused and logged)."""
    if not isinstance(item, dict):
        _refuse(d, '', 'not a notice')
        return None
    text, sig, kind = item.get('text'), item.get('sig'), item.get('kind')
    if not isinstance(text, str) or not isinstance(sig, str) or len(text) > MAX_NOTICE or len(sig) > 4096:
        _refuse(d, '', 'not a notice (missing or too big)')
        return None
    n = parse(text)
    if not n or n['kind'] != kind:
        _refuse(d, n['id'] if n else '', 'not a notice (its header lines are wrong)')
        return None
    data = text.encode('utf-8')
    if kind == 'security':
        try:
            keys = release_verify.read_keys(keys_file())
        except (OSError, ValueError):
            keys = {}
        if not keys:
            _refuse(d, n['id'], 'this station has no list of trusted keys')
            return None
        why, _, _ = release_verify.verify_minisig(data, sig, keys)
        if why:
            _refuse(d, n['id'], 'security notice not signed correctly: ' + why)
            return None
    else:
        pk = _key_bytes(d['news_key'].get('key'))
        if not pk:
            _refuse(d, n['id'], 'no news key from the hub yet')
            return None
        try:
            raw = base64.b64decode(sig, validate=True)
        except (ValueError, TypeError):
            raw = b''
        if not release_verify.ed25519_verify(pk, data, raw):
            _refuse(d, n['id'], 'news notice not signed with the hub\'s news key')
            return None
    n['verified_at'] = _now()
    return n


def _for(channel: str) -> tuple:
    """The notice channels a station takes: its own and 'all'; an R&D station also takes Field Test's (8 Nov 2026)."""
    return ('all', channel, 'test') if channel == 'rd' else ('all', channel)


def apply(ans: Dict, channel: str) -> int:
    """Take the notices from a check-in or report answer.  Returns how many are shown.  An answer without the
    notices list (an older hub) changes nothing."""
    if not isinstance(ans, dict):
        return 0
    d = load()
    hub_key = ans.get('news_key')
    if _key_bytes(hub_key) and not d['news_key'].get('key'):
        d['news_key'] = {'key': hub_key, 'pinned_at': _now(), 'by': 'first answer from the hub'}
    items = ans.get('signed_notices')
    if not isinstance(items, list):
        _save(d)
        return len(d['notices'])
    items = [i for i in items[:MAX_KEPT * 2]]
    is_sec = lambda i: isinstance(i, dict) and i.get('kind') == 'security'   # noqa: E731
    shown: List[Dict] = []
    # 1. security notices: checked with the release keys; one may bring a new news key
    for item in [i for i in items if is_sec(i)]:
        n = check_one(d, item)
        if not n:
            continue
        if n['news_key'] and _key_bytes(n['news_key']) and n['news_key'] != d['news_key'].get('key'):
            d['news_key'] = {'key': n['news_key'], 'pinned_at': _now(), 'by': 'security notice ' + n['id']}
        if n['channel'] in _for(channel) and not any(s['id'] == n['id'] for s in shown):
            shown.append(n)
    # 2. the hub's news key must be the one pinned here
    if _key_bytes(hub_key) and hub_key != d['news_key'].get('key'):
        _refuse(d, '', 'the hub offered a different news key; refused (a change needs a security notice)')
    # 3. news notices: checked with the pinned key only
    for item in [i for i in items if not is_sec(i)]:
        n = check_one(d, item)
        if n and n['channel'] in _for(channel) and not any(s['id'] == n['id'] for s in shown):
            shown.append(n)
    shown.sort(key=lambda n: n.get('date') or '', reverse=True)      # newest first
    shown.sort(key=lambda n: n['kind'] != 'security')                # security ones on top (the sort keeps that order)
    old = {n['id']: n for n in d['notices']}
    for n in shown:
        if n['id'] in old:
            n['verified_at'] = old[n['id']].get('verified_at', n['verified_at'])
    d['notices'] = shown[:MAX_KEPT]
    _save(d)
    return len(d['notices'])


def notices() -> List[Dict]:
    d = load()
    out = []
    for n in d['notices']:
        out.append(dict(n, dismissed=n['id'] in d['dismissed']))
    return out


# --- the line at the top and the Hub card's list ---------------------------------------------------------

@notices_bp.app_template_global('notice_line')
def notice_line():
    """Admins: the newest notice not dismissed yet (security first), as one line at the top of Manager pages."""
    try:
        if session.get('role') != 'admin':
            return ''
        live = [n for n in notices() if not n['dismissed']]
        if not live:
            return ''
        return Markup(render_template('hub/_notice_line.html', n=live[0], more=len(live) - 1))
    except Exception:
        current_app.logger.exception('could not draw the notice line')
        return ''


@notices_bp.app_template_global('hub_notices')
def hub_notices() -> Dict:
    try:
        d = load()
        return {'list': notices(), 'refused': d['refused'], 'news_key': d['news_key']}
    except Exception:
        return {'list': [], 'refused': [], 'news_key': {}}


@notices_bp.route('/manager/notices/dismiss', methods=['POST'])
def dismiss_view():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    back = request.form.get('back') or ''
    target = redirect(back if back.startswith('/') and not back.startswith('//') else url_for('manager', tab='system') + '#hubNotices')
    if session.get('role') != 'admin':
        flash('Only an admin can dismiss a notice.', 'error')
        return target
    nid = request.form.get('id', '')
    d = load()
    if any(n['id'] == nid for n in d['notices']) and nid not in d['dismissed']:
        d['dismissed'] = (d['dismissed'] + [nid])[-200:]
        _save(d)
    return target
