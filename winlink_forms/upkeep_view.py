"""Upkeep (13 Dec 2026): what the station's upkeep helper (host/upkeep/kj6ttn-upkeep, run as root by systemd) is
doing: the helpers on Ubuntu brought up to date after an update, and the install files for a new server made
while there is internet.  The Manager only reads its status and leaves requests; the helper decides."""
import json
import os
import platform
import time
from typing import Dict

from flask import current_app

# Rough times, shown before anyone presses Get it now (the owner: say how long a Pi takes before they click).
TIMES = {'amd64': 'about 1 to 3 hours in all (the Raspberry Pi set is built by emulation)',
         'arm64': 'several hours on a Raspberry Pi: its own set is quick, but the PC set is built by emulation'}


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
