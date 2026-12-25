"""Field lengths in the Winlink forms that this server fills in (2026-10-29, note 13).

The Manager's boxes (This site's Location and Site name, the Pat card's Call sign) and the server's own code fill
fields in two Winlink forms: the RRI Welfare Radiogram and the ICS-309.  Each form field has its own length limit
(maxlength).  If a Winlink forms update makes one of those fields shorter than what the server may put in it, the
"Winlink standard forms" card says so, the same way it reports a changed RRI region table.

Limits checked against Standard Forms 1.1.20.0 on 29 Oct 2026: radiogram place 25, Opnote1 70, Callsign 16;
ICS-309 TaskName 50, OpName 35, OperId 13, From1 13.
"""
import os
import re
from typing import Dict, List, Optional

# (form file name, field name, what the server puts there, the most the server may put there)
FIELDS = (
    ('RRI Welfare Radiogram.html', 'place', 'radiogram place of origin (This site > Location)', 25),
    ('RRI Welfare Radiogram.html', 'Opnote1', 'radiogram Op Note (sender\'s note + "FROM" site name)', 70),
    ('RRI Welfare Radiogram.html', 'Callsign', 'radiogram station of origin (Pat card > Call sign)', 13),
    ('Form-309_Initial.html', 'TaskName', 'ICS-309 Task Name (site name or location)', 50),
    ('Form-309_Initial.html', 'OpName', 'ICS-309 Operator Name (call sign)', 30),
    ('Form-309_Initial.html', 'OperId', 'ICS-309 Station ID (call sign)', 13),
    ('Form-309_Initial.html', 'From1', 'ICS-309 From (call sign)', 13),
)

_INPUT = re.compile(r'<(?:input|textarea)\b[^>]*>', re.I)
_NAME = re.compile(r'\bname\s*=\s*["\']?([^"\'\s>]+)', re.I)
_MAX = re.compile(r'\bmaxlength\s*=\s*["\']?(\d+)', re.I)


def _find(root: str, filename: str) -> Optional[str]:
    for folder, _dirs, files in os.walk(root):
        if filename in files:
            return os.path.join(folder, filename)
    return None


def limits(root: str) -> Dict[str, Optional[int]]:
    """{'<file>:<field>': maxlength or None (no limit, or the form or field is missing)}."""
    out: Dict[str, Optional[int]] = {}
    pages: Dict[str, str] = {}
    for filename, field, _what, _ours in FIELDS:
        if filename not in pages:
            path = _find(root, filename) if root and os.path.isdir(root) else None
            try:
                with open(path, encoding='utf-8', errors='replace') as f:
                    pages[filename] = f.read()
            except (OSError, TypeError):
                pages[filename] = ''
        found = None
        for tag in _INPUT.findall(pages[filename]):
            n = _NAME.search(tag)
            if n and n.group(1) == field:
                m = _MAX.search(tag)
                found = int(m.group(1)) if m else None
                break
        out['%s:%s' % (filename, field)] = found
    return out


def compare(old_root: str, new_root: str) -> List[str]:
    """Plain-words warnings for fields the new forms made shorter than what the server may put in them."""
    old, new = limits(old_root), limits(new_root)
    warnings = []
    for filename, field, what, ours in FIELDS:
        key = '%s:%s' % (filename, field)
        now, before = new.get(key), old.get(key)
        if now is not None and now < ours:
            warnings.append('%s: the form now takes %d characters (was %s); this server may put up to %d there'
                            % (what, now, before if before is not None else 'no limit', ours))
    return warnings
