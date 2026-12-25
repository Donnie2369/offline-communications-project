"""RRI liaison regions, read from the installed RRI Welfare Radiogram form (2026-10-20).

The Winlink form has a pop-up, "Select the region liaison station where the addressee is
located", with one line per region: a radio button holding the tactical address
(``RRI-Region6``) and the states it covers ("Region 6  CA, NV").  The operator picks the
region from the addressee's state; there is no ZIP lookup.  We read that same table, so a
forms update that moves a state changes our table too, and the forms-update box says so.

If the form cannot be read, the copy below (taken from forms 1.1.20.0, RRI Welfare
Radiogram v. 2.7) is used and ``source`` says "built-in".
"""

import html as _html
import os
import re
from typing import Dict, List, Optional

FORM_NAME = 'RRI Welfare Radiogram.html'

BUILT_IN: List[Dict] = [
    {'address': 'RRI-Region1', 'label': 'Region 1', 'states': ['CT', 'MA', 'ME', 'NH', 'RI', 'VT']},
    {'address': 'RRI-Region2', 'label': 'Region 2', 'states': ['NJ', 'NY']},
    {'address': 'RRI-Region3', 'label': 'Region 3', 'states': ['DC', 'DE', 'MD', 'PA']},
    {'address': 'RRI-Region4', 'label': 'Region 4', 'states': ['FL', 'GA', 'NC', 'SC', 'VA', 'VI']},
    {'address': 'RRI-Region5', 'label': 'Region 5', 'states': ['AL', 'AR', 'LA', 'MS', 'OK', 'TN', 'TX']},
    {'address': 'RRI-Region6', 'label': 'Region 6', 'states': ['CA', 'NV']},
    {'address': 'RRI-Region7', 'label': 'Region 7', 'states': ['AK', 'ID', 'MT', 'OR', 'WA', 'AB', 'BC']},
    {'address': 'RRI-Region8', 'label': 'Region 8', 'states': ['MI', 'OH', 'WV']},
    {'address': 'RRI-Region9', 'label': 'Region 9', 'states': ['IL', 'IN', 'KY', 'WI']},
    {'address': 'RRI-Region10', 'label': 'Region 10', 'states': ['IA', 'KS', 'MN', 'MO', 'ND', 'NE', 'SD', 'MB', 'SK']},
    {'address': 'RRI-Region11', 'label': 'Region 11', 'states': ['NB', 'NS', 'ON', 'PQ']},
    {'address': 'RRI-Region12', 'label': 'Region 12', 'states': ['AZ', 'CO', 'NM', 'UT', 'WY']},
    {'address': 'RRI-RegionHI', 'label': 'Region HI', 'states': ['HI']},
    {'address': 'RRI-RegionPR', 'label': 'Region PR', 'states': ['PR']},
]

# Names the form writes instead of a state code.
_NAMED = {'HAWAII': 'HI', 'PUERTO RICO': 'PR'}
# The forms write Quebec as PQ; the public form and our router use QC.
ALIASES = {'QC': 'PQ'}

_RADIO_RE = re.compile(r'<input[^>]*name="radiobutton"[^>]*value="([^"]*)"[^>]*>(.*?)(?=<input[^>]*name="radiobutton"|Close this window|$)',
                       re.I | re.S)
_cache: Dict[str, Dict] = {}


def _find_form(root: str) -> Optional[str]:
    for dirpath, _, files in os.walk(root):
        if FORM_NAME in files:
            return os.path.join(dirpath, FORM_NAME)
    return None


def parse(page: str) -> List[Dict]:
    """The liaison table from the form's page, in the form's order (duplicates dropped)."""
    start = page.find('id="pop3"')
    if start < 0:
        return []
    end = page.find('Close this window', start)
    block = page[start:end if end > 0 else len(page)]
    rows, seen = [], set()
    for value, after in _RADIO_RE.findall(block):
        address = value.strip().rstrip(';').strip()
        if not address or address in seen:
            continue
        text = _html.unescape(re.sub(r'<[^>]+>', ' ', after.split('<br', 1)[0]))
        text = ' '.join(text.replace('\xa0', ' ').split())
        m = re.match(r'(Region\s+\S+)\s*(.*)$', text, re.I)
        label, rest = (m.group(1), m.group(2)) if m else (address, text)
        states = re.findall(r'\b[A-Z]{2}\b', rest)
        if not states:
            named = _NAMED.get(rest.strip().upper())
            states = [named] if named else []
        seen.add(address)
        rows.append({'address': address, 'label': ' '.join(label.split()), 'states': states})
    return rows


def table(root: str) -> Dict:
    """{'rows': [...], 'source': 'RRI Welfare Radiogram v. 2.7' | 'built-in', 'form': path}."""
    path = _find_form(root) if root and os.path.isdir(root) else None
    if path:
        try:
            mtime = os.path.getmtime(path)
            hit = _cache.get(path)
            if hit and hit['mtime'] == mtime:
                return hit['table']
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                page = f.read()
            rows = parse(page)
            m = re.search(r'name="Templateversion"[^>]*value="([^"]*)"', page) or \
                re.search(r'value="([^"]*)"[^>]*name="Templateversion"', page)
            if rows:
                result = {'rows': rows, 'source': (m.group(1).strip() if m else FORM_NAME[:-5]),
                          'form': os.path.relpath(path, root)}
                _cache[path] = {'mtime': mtime, 'table': result}
                return result
        except OSError:
            pass
    return {'rows': [dict(r) for r in BUILT_IN], 'source': 'built-in', 'form': ''}


def region_for(state: str, root: str) -> Optional[Dict]:
    """The liaison row for a state code, or None (QC is matched as PQ)."""
    code = (state or '').strip().upper()
    code = ALIASES.get(code, code)
    for row in table(root)['rows']:
        if code in row['states']:
            return row
    return None


def compare(old_root: str, new_root: str) -> List[str]:
    """Plain-English differences between two libraries' region tables ([] when the same)."""
    def as_map(root):
        return {r['address']: set(r['states']) for r in table(root)['rows']} if _find_form(root) else {}
    old, new = as_map(old_root), as_map(new_root)
    if not old or not new or old == new:
        return []
    out = []
    for addr in sorted(set(old) | set(new)):
        a, b = old.get(addr), new.get(addr)
        if a is None:
            out.append('%s added (%s)' % (addr, ', '.join(sorted(b))))
        elif b is None:
            out.append('%s removed' % addr)
        elif a != b:
            gained, lost = sorted(b - a), sorted(a - b)
            parts = []
            if gained:
                parts.append('now covers ' + ', '.join(gained))
            if lost:
                parts.append('no longer covers ' + ', '.join(lost))
            out.append('%s %s' % (addr, '; '.join(parts)))
    return out


def current(root: str = None) -> Dict:
    """The table for the forms library in use (app context), or the built-in one."""
    if root is None:
        try:
            from flask import current_app
            root = current_app.config.get('STANDARD_FORMS_PATH')
        except Exception:
            root = None
    return table(root) if root else {'rows': [dict(r) for r in BUILT_IN], 'source': 'built-in', 'form': ''}
