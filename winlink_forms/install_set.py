"""Does this station hold a complete set of install sticks for a version? (24 Dec 2026, one-pass offline build)

The Install sticks card's folders (Recovery Kit, 9-rebuild-this-server/Install_on_each_device) are made by the upkeep
helper while the station has internet, or arrive with Copy from another station.  A station built offline can only
make sticks for the next one if it holds a complete set, so the Copy card asks the other station (its hello) whether
its set is complete and for which version, and brings it when the versions match.

A set counts when its stick folder has its SHA256SUMS and its MADE-ON says the version (sticks made from 2026.12.24
on), or, for a set made before that, when the upkeep helper's own status says it made that set for that version."""
import json
import os
from typing import Dict

SUBDIRS = {
    'pc': os.path.join('PC or laptop (Intel or AMD)', '2 - Add contents to USB drive', 'KJ6TTN-PC-INSTALL'),
    'pi': os.path.join('Raspberry Pi 5', '3 - Add contents to USB drive', 'KJ6TTN-PI-INSTALL'),
}


def made_on(folder: str) -> Dict[str, str]:
    out = {}
    try:
        with open(os.path.join(folder, 'MADE-ON'), encoding='utf-8') as fh:
            for line in fh:
                k, sep, v = line.strip().partition('=')
                if sep:
                    out[k] = v
    except OSError:
        pass
    return out


def sets(recovery_kit: str, version: str, upkeep_status: str = '') -> Dict[str, bool]:
    """{'pc': True|False, 'pi': True|False} for this version."""
    base = os.path.join(recovery_kit, '9-rebuild-this-server', 'Install_on_each_device')
    up = {}
    try:
        with open(upkeep_status, encoding='utf-8') as fh:
            up = (json.load(fh) or {}).get('installfiles') or {}
    except (OSError, ValueError, AttributeError):
        pass
    out = {}
    for kind, sub in SUBDIRS.items():
        d = os.path.join(base, sub)
        if not version or not os.path.isfile(os.path.join(d, 'SHA256SUMS')):
            out[kind] = False
            continue
        v = made_on(d).get('version')
        out[kind] = (v == version) if v else (up.get('version') == version and up.get('state') == 'ok')
    return out
