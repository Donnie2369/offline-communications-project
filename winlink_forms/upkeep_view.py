"""Upkeep (13 Dec 2026): what the station's upkeep helper (host/upkeep/kj6ttn-upkeep, run as root by systemd) is
doing: the helpers on Ubuntu brought up to date after an update, and the install files for a new server made
while there is internet.  The Manager only reads its status and leaves requests; the helper decides."""
import json
import os
import platform
import re
import time
from typing import Dict

from flask import current_app

# Rough times, shown before anyone presses Get it now (the owner: say how long a Pi takes before they click).
TIMES = {'amd64': 'from a few minutes, when little has changed, to about 3 hours (the Raspberry Pi set is built by emulation)',
         'arm64': 'up to several hours on a Raspberry Pi: its own set is quick, but the PC set is built by emulation'}


def folder(*parts) -> str:
    return os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'upkeep', *parts)


def _read(path, default):
    try:
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
        return d if isinstance(d, type(default)) else default
    except (OSError, ValueError):
        return default


def installed() -> bool:
    return os.path.isfile(folder('helper.txt'))


def arch() -> str:
    m = platform.machine().lower()
    return {'aarch64': 'arm64', 'x86_64': 'amd64'}.get(m, m)


def percent(f: Dict) -> int:
    """How far the install files are, 1 to 99: whole steps done, plus the part of this one its output counts: its stage
    ("3/5") and, inside that, its last line ("2 of 9: ...")."""
    try:
        steps, no = int(f.get('steps') or 0), int(f.get('step_no') or 1)
    except (TypeError, ValueError):
        return 1
    if steps < 1:
        return 1
    part = 0.0
    m = re.match(r'\s*\[?(\d{1,4})\s*(?:of|/)\s*(\d{1,4})\b', str(f.get('detail') or ''))
    if m and 0 < int(m.group(1)) <= int(m.group(2)):
        part = (int(m.group(1)) - 1) / int(m.group(2))
    g = re.match(r'(\d{1,2})/(\d{1,2})$', str(f.get('stage') or ''))
    if g and 0 < int(g.group(1)) <= int(g.group(2)):
        part = (int(g.group(1)) - 1 + part) / int(g.group(2))
    return max(1, min(99, int(100 * (max(0, no - 1) + part) / steps)))


def status() -> Dict:
    st = _read(folder('status.json'), {})
    f = st.get('installfiles') or {}
    if f.get('state') == 'running':
        try:
            beat = time.mktime(time.strptime(f.get('heartbeat') or '', '%Y-%m-%dT%H:%M:%SZ')) - time.timezone
        except ValueError:
            beat = 0
        f['quiet'] = time.time() - beat > 180          # no heartbeat for 3 minutes: say so, don't show it as fine
    a = f.get('arch') or arch()
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'VERSION'), encoding='utf-8') as fh:
            here = fh.read().strip()
    except OSError:
        here = ''
    # 25 Dec 2026: a bar for the card.  The step, and inside it the "3 of 9" its last line counts, when it has one.
    f['pct'] = percent(f) if f.get('state') == 'running' else 0
    # 14 Dec 2026 (QTH): files made by hand or for an older version are shown as such, not as current
    current = f.get('state') == 'ok' and f.get('version') == here
    return {'installed': installed(), 'helpers': st.get('helpers') or {}, 'files': f, 'arch': a, 'version': here,
            'kitnet': st.get('kitnet') or {},
            'current': current,
            'pi': a == 'arm64', 'takes': TIMES.get(a, TIMES['amd64']),
            'pending': os.path.isdir(folder('requests')) and any(n.endswith('.json') for n in os.listdir(folder('requests')))}


def ask(action: str, by: str = '') -> None:
    os.makedirs(folder('requests'), exist_ok=True)
    p = folder('requests', '%d-%s.json' % (int(time.time() * 1000), action))
    with open(p + '.new', 'w', encoding='utf-8') as fh:
        json.dump({'action': action, 'by': by}, fh)
    os.replace(p + '.new', p)
