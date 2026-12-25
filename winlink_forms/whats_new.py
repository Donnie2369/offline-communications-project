"""New after an update: a "New" pill on the Manager tab and on the card (24 Nov 2026).

Like a car's software update: after an update, each card that is new or changed shows a small "New" pill in its
header and a one-line note of what's new; its tab shows "New" too.  Once a person clicks anywhere in that card the
note and pill go away for them (each person sees them once, on any computer).  The tab's pill goes when every new
card on it has been seen.

What is new is listed in whats_new_cards.json, one entry per card, added with each release:
    {"id": "logo-20261124", "since": "2026.11.24", "tab": "general", "card": "logoCard", "who": "admin",
     "text": "Your group's logo and name can now go at the top of the public pages."}
  * since: the build date (or version) that brings it; it shows on stations that updated from an older version;
  * who: "admin" for cards only admins see, else "all".
A brand-new station shows nothing as new (everything is new to it).  An entry stops showing 45 days after the
station first showed it, whether seen or not.

Files: <manager>/whats_new/state.json ({"baseline", "first_shown"}) and seen.json ({user: [ids]}).
"""

import json
import os
import re
import time
from typing import Dict, List, Tuple

from flask import Blueprint, current_app, jsonify, request, session

whats_new_bp = Blueprint('whats_new', __name__)
HERE = os.path.dirname(os.path.abspath(__file__))
ITEMS_FILE = os.path.join(HERE, 'whats_new_cards.json')
SHOW_DAYS = 45


def vkey(version: str) -> Tuple[int, ...]:
    """'2026.11.22.5-test' -> (2026, 11, 22, 5); '2026.11.24' -> (2026, 11, 24)."""
    return tuple(int(n) for n in re.findall(r'\d+', (version or '').split('-')[0])[:4])


def items() -> List[Dict]:
    try:
        with open(ITEMS_FILE, encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        return []
    return [i for i in got if isinstance(i, dict) and i.get('id') and i.get('card') and i.get('since')]


def folder() -> str:
    return os.path.abspath(os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'),
                                        'manager', 'whats_new'))


def _read(name: str) -> Dict:
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(name: str, data: Dict) -> None:
    os.makedirs(folder(), exist_ok=True)
    tmp = os.path.join(folder(), '.' + name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f)
    os.replace(tmp, os.path.join(folder(), name))


def _this_version() -> str:
    try:
        with open(os.path.join(HERE, 'VERSION'), encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return ''


def state() -> Dict:
    """The station's baseline: what it was on before this feature first ran.  Set once.  If the Manager's own
    update just took it from an older version, that older version (so the update's new cards show); otherwise
    (a new station, or updated by hand) the version it is on now (nothing shows as new)."""
    st = _read('state.json')
    if st.get('baseline'):
        return st
    baseline = _this_version()
    try:
        import update_view
        last = update_view.progress()
    except Exception:
        last = {}
    if last.get('from') and vkey(last.get('to', '')) == vkey(baseline) and vkey(last['from']) < vkey(baseline):
        baseline = last['from']
    st = {'baseline': baseline, 'first_shown': {}, 'set_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    try:
        _write('state.json', st)
    except OSError:
        pass
    return st


def unseen(user: str = None, role: str = None) -> List[Dict]:
    """The new cards this person hasn't clicked into yet."""
    user = user if user is not None else session.get('username', '')
    role = role if role is not None else session.get('role', '')
    if not user:
        return []
    st = state()
    base = vkey(st.get('baseline', ''))
    seen = set(_read('seen.json').get(user, []))
    now = time.time()
    shown = st.setdefault('first_shown', {})
    out, changed = [], False
    for it in items():
        if vkey(it['since']) <= base or it['id'] in seen:
            continue
        if it.get('who') == 'admin' and role != 'admin':
            continue
        first = shown.get(it['id'])
        if first is None:
            shown[it['id']] = now
            changed = True
        elif now - first > SHOW_DAYS * 86400:
            continue
        out.append({'id': it['id'], 'tab': it.get('tab', ''), 'card': it['card'], 'text': it.get('text', '')})
    if changed:
        try:
            _write('state.json', st)
        except OSError:
            pass
    return out


def tab_counts(user: str = None, role: str = None) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for it in unseen(user, role):
        if it['tab']:
            counts[it['tab']] = counts.get(it['tab'], 0) + 1
    return counts


@whats_new_bp.route('/manager/whats-new/seen', methods=['POST'])
def mark_seen():
    user = session.get('username', '')
    if not session.get('logged_in') or not user:
        return jsonify({'ok': False}), 403
    wanted = (request.get_json(silent=True) or {}).get('id') or request.form.get('id', '')
    if wanted not in {i['id'] for i in items()}:
        return jsonify({'ok': False}), 400
    seen = _read('seen.json')
    mine = seen.setdefault(user, [])
    if wanted not in mine:
        mine.append(wanted)
        _write('seen.json', seen)
    return jsonify({'ok': True, 'tabs': tab_counts()})


@whats_new_bp.app_context_processor
def _inject():
    def whats_new():
        if not session.get('logged_in'):
            return []
        try:
            return unseen()
        except Exception:
            current_app.logger.exception('could not work out what is new')
            return []
    return {'whats_new': whats_new}
