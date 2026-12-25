"""Winlink standard forms: kept versions, full replacement, revert, and what changed (2026-10-20).

Asked for by the owner: an update replaces the whole forms library (never single forms), the
server keeps the live version plus the 2 before it, the operator can go back to any of
them, and after every update or revert the Manager lists the forms that are new, changed
or gone, with a reminder to test them.

Files, all in ``<manager data folder>/forms_versions/``:
    <id>.zip        the whole forms library of one version
    <id>.json       its manifest: version, when kept, how it got here, the forms in it
                    and a fingerprint of each
    last_change.json  the last update or revert: from, to, who, when, and the forms
                    added / changed / removed, plus who confirmed they were tested

A "form" is one fill-in page of the library, as the forms list shows it: the .html named
on the first line (``Form: ...``) of a .txt template.  Its fingerprint covers that .html,
the template and any viewer page named with it, so a change to any of them counts.
"""

import hashlib
import json
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime
from typing import Dict, List, Optional, Tuple

KEEP_OLDER = 2                     # the live version plus this many before it
STORE_NAME = 'forms_versions'
LAST_CHANGE = 'last_change.json'
VERSION_FILE = 'Standard_Forms_Version.dat'
_ID_RE = re.compile(r'^[0-9]{8}T[0-9]{6}Z_[A-Za-z0-9._-]{1,40}$')


# --------------------------------------------------------------------------- reading a library

def read_version(root: str) -> str:
    try:
        with open(os.path.join(root, VERSION_FILE), 'r', encoding='utf-8', errors='ignore') as f:
            return ''.join(f.read().split()) or 'unknown'
    except OSError:
        return 'missing'


def _sha(path: str) -> str:
    h = hashlib.sha256()
    try:
        with open(path, 'rb') as f:
            for block in iter(lambda: f.read(65536), b''):
                h.update(block)
    except OSError:
        return ''
    return h.hexdigest()


def _display(rel_html: str) -> str:
    """'ICS USA Forms/ICS213_Initial.html' -> 'ICS USA Forms / ICS213', as the forms list names it."""
    folder, base = os.path.split(rel_html.replace(os.sep, '/'))
    name = base[:-5] if base.lower().endswith('.html') else base
    if name.endswith('_Initial'):
        name = name[:-8]
    name = name.replace('_', ' ')
    top = folder.split('/', 1)[0] if folder else ''
    return '%s / %s' % (top, name) if top else name


def scan_forms(root: str) -> Dict[str, Dict]:
    """Every form in the library at ``root``: {display name: {'path', 'hash'}}."""
    html_by_base: Dict[str, List[str]] = {}
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if fn.lower().endswith('.html'):
                html_by_base.setdefault(fn, []).append(os.path.relpath(os.path.join(dirpath, fn), root))
    groups: Dict[str, List[str]] = {}
    for dirpath, _, files in os.walk(root):
        for fn in sorted(files):
            if not fn.lower().endswith('.txt'):
                continue
            tpath = os.path.join(dirpath, fn)
            try:
                with open(tpath, 'r', encoding='utf-8', errors='ignore') as f:
                    first = f.readline().strip()
            except OSError:
                continue
            if not first.lower().startswith('form:'):
                continue
            rel_dir = os.path.relpath(dirpath, root)
            refs = [r.strip() for r in first.split(':', 1)[1].split(',') if r.strip()]
            resolved = []
            for ref in refs:
                base = os.path.basename(ref)
                if not base.lower().endswith('.html'):
                    continue
                preferred = os.path.normpath(os.path.join(rel_dir, base))
                if os.path.exists(os.path.join(root, preferred)):
                    resolved.append(preferred)
                elif html_by_base.get(base):
                    resolved.append(sorted(html_by_base[base])[0])
            fill_in = [r for r in resolved if 'viewer.html' not in os.path.basename(r).lower()]
            for rel_html in fill_in:
                members = groups.setdefault(rel_html, [rel_html])
                for extra in [os.path.relpath(tpath, root)] + resolved:
                    if extra not in members:
                        members.append(extra)
    forms: Dict[str, Dict] = {}
    for rel_html, members in groups.items():
        h = hashlib.sha256()
        for rel in sorted(members):
            h.update(rel.replace(os.sep, '/').encode('utf-8'))
            h.update(_sha(os.path.join(root, rel)).encode('ascii'))
        name = _display(rel_html)
        if name in forms:                              # two pages with the same display name
            name = rel_html.replace(os.sep, '/')
        forms[name] = {'path': rel_html.replace(os.sep, '/'), 'hash': h.hexdigest()}
    return forms


def changes(old: Dict[str, Dict], new: Dict[str, Dict]) -> Dict[str, List[str]]:
    """Forms added, changed and removed going from ``old`` to ``new`` (names, sorted)."""
    return {
        'added': sorted(n for n in new if n not in old),
        'changed': sorted(n for n in new if n in old and new[n]['hash'] != old[n]['hash']),
        'removed': sorted(n for n in old if n not in new),
    }


# --------------------------------------------------------------------------- files safely

def safe_extract(zip_bytes_or_path, dest: str) -> None:
    """Unzip, refusing any entry that would land outside ``dest`` (no ../ or absolute names)."""
    os.makedirs(dest, exist_ok=True)
    real_dest = os.path.realpath(dest)
    src = zip_bytes_or_path
    if isinstance(src, (bytes, bytearray)):
        import io
        src = io.BytesIO(src)
    with zipfile.ZipFile(src) as zf:
        for info in zf.infolist():
            target = os.path.realpath(os.path.join(real_dest, info.filename))
            if target != real_dest and not target.startswith(real_dest + os.sep):
                raise ValueError('the forms download contains an unsafe path: %s' % info.filename[:80])
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('the forms download contains a link: %s' % info.filename[:80])
        zf.extractall(real_dest)


def library_root(extracted: str) -> str:
    """The folder holding Standard_Forms_Version.dat: the top, or a single folder inside it."""
    if os.path.exists(os.path.join(extracted, VERSION_FILE)):
        return extracted
    entries = [e for e in os.listdir(extracted) if not e.startswith('__MACOSX')]
    if len(entries) == 1 and os.path.isdir(os.path.join(extracted, entries[0])) \
            and os.path.exists(os.path.join(extracted, entries[0], VERSION_FILE)):
        return os.path.join(extracted, entries[0])
    return extracted


def check_library(root: str) -> str:
    """'' when ``root`` looks like a whole forms library, else what is wrong."""
    if read_version(root) in ('missing', 'unknown'):
        return 'it has no %s' % VERSION_FILE
    if not scan_forms(root):
        return 'it contains no forms'
    return ''


def replace_all(live: str, new_root: str) -> None:
    """Make ``live`` exactly ``new_root``: everything in ``live`` goes, everything new comes in.

    ``live`` itself stays (it is a mounted folder in Docker); only what is inside it changes.
    """
    os.makedirs(live, exist_ok=True)
    for name in os.listdir(live):
        path = os.path.join(live, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    for name in os.listdir(new_root):
        src = os.path.join(new_root, name)
        dst = os.path.join(live, name)
        if os.path.isdir(src) and not os.path.islink(src):
            shutil.copytree(src, dst, symlinks=False)
        elif os.path.isfile(src):
            shutil.copy2(src, dst)


# --------------------------------------------------------------------------- the kept versions

def store_dir(data_folder: str) -> str:
    path = os.path.join(data_folder, STORE_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def _now() -> str:
    return datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')


def _write_json(path: str, data) -> None:
    tmp = path + '.%d.tmp' % os.getpid()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def list_versions(data_folder: str, live_root: Optional[str] = None) -> List[Dict]:
    """Kept versions, newest first; the one matching the live library is marked ``live``."""
    folder = store_dir(data_folder)
    out = []
    for fn in os.listdir(folder):
        if not fn.endswith('.json') or fn == LAST_CHANGE:
            continue
        vid = fn[:-5]
        if not _ID_RE.match(vid) or not os.path.exists(os.path.join(folder, vid + '.zip')):
            continue
        try:
            with open(os.path.join(folder, fn), 'r', encoding='utf-8') as f:
                man = json.load(f)
        except (OSError, ValueError):
            continue
        man['id'] = vid
        man['form_count'] = len(man.get('forms') or {})
        out.append(man)
    out.sort(key=lambda m: m.get('kept_at', ''), reverse=True)
    if live_root is not None and out:
        live_forms = scan_forms(live_root)
        live_version = read_version(live_root)
        for m in out:
            m['live'] = (m.get('version') == live_version and (m.get('forms') or {}) == live_forms)
    return out


def keep(data_folder: str, root: str, how: str) -> str:
    """Save the whole library at ``root`` as a kept version (same version and content: no copy)."""
    folder = store_dir(data_folder)
    version = read_version(root)
    forms = scan_forms(root)
    for m in list_versions(data_folder):
        if m.get('version') == version and (m.get('forms') or {}) == forms:
            return m['id']
    safe_version = re.sub(r'[^A-Za-z0-9._-]', '_', version)[:40] or 'unknown'
    vid = '%s_%s' % (datetime.utcnow().strftime('%Y%m%dT%H%M%SZ'), safe_version)
    n = 1
    while os.path.exists(os.path.join(folder, vid + '.zip')):
        n += 1
        vid = '%s_%s-%d' % (datetime.utcnow().strftime('%Y%m%dT%H%M%SZ'), safe_version[:36], n)
    tmp_zip = os.path.join(folder, vid + '.zip.tmp')
    with zipfile.ZipFile(tmp_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
        for dirpath, _, files in os.walk(root):
            for fn in sorted(files):
                full = os.path.join(dirpath, fn)
                if os.path.islink(full):
                    continue
                zf.write(full, os.path.relpath(full, root))
    os.replace(tmp_zip, os.path.join(folder, vid + '.zip'))
    _write_json(os.path.join(folder, vid + '.json'),
                {'version': version, 'kept_at': datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%S.%fZ'),
                 'how': how, 'forms': forms})
    return vid


def prune(data_folder: str, live_root: str) -> List[str]:
    """Keep the live version and the KEEP_OLDER newest others; remove the rest. Returns removed ids."""
    versions = list_versions(data_folder, live_root)
    others = [m for m in versions if not m.get('live')]
    removed = []
    for m in others[KEEP_OLDER:]:
        for ext in ('.zip', '.json'):
            try:
                os.remove(os.path.join(store_dir(data_folder), m['id'] + ext))
            except OSError:
                pass
        removed.append(m['id'])
    return removed


def last_change(data_folder: str) -> Dict:
    try:
        with open(os.path.join(store_dir(data_folder), LAST_CHANGE), 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _record(data_folder: str, action: str, before_version: str, after_version: str,
            diff: Dict[str, List[str]], by: str) -> Dict:
    data = {'action': action, 'from': before_version, 'to': after_version, 'at': _now(), 'by': by,
            'added': diff['added'], 'changed': diff['changed'], 'removed': diff['removed'],
            'regions': diff.get('regions', []), 'field_limits': diff.get('field_limits', []),
            'tested_at': '', 'tested_by': '', 'warnings': [], 'source': {}}
    _write_json(os.path.join(store_dir(data_folder), LAST_CHANGE), data)
    return data


def mark_tested(data_folder: str, by: str) -> Dict:
    data = last_change(data_folder)
    if data:
        data['tested_at'] = _now()
        data['tested_by'] = by
        _write_json(os.path.join(store_dir(data_folder), LAST_CHANGE), data)
    return data


# --------------------------------------------------------------------------- update and revert

class Blocked(ValueError):
    """The new library would break something we rely on; nothing was changed."""

    def __init__(self, version: str, problems: List[str]):
        super().__init__('not installed: ' + '; '.join(problems))
        self.version, self.problems = version, problems


BLOCKED = 'last_blocked.json'


def last_blocked(data_folder: str) -> Dict:
    try:
        with open(os.path.join(store_dir(data_folder), BLOCKED), 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def install(data_folder: str, live: str, new_root: str, by: str, action: str = 'update',
            precheck=None, force: bool = False, source: Dict = None) -> Dict:
    """Replace the whole live library with ``new_root``, keeping versions and recording what changed.

    The live library is saved first, so whatever happens next the operator can go back.
    Raises ValueError (live untouched) if ``new_root`` is not a whole forms library.
    ``precheck(root)`` -> {'problems': [...], 'warnings': [...]} looks at what our own pages rely
    on (the RRI Welfare Radiogram): problems stop an update unless ``force``; warnings are listed.
    """
    problem = check_library(new_root)
    if problem:
        raise ValueError('not installed: %s' % problem)
    found = precheck(new_root) if precheck else {}
    problems, warnings = list(found.get('problems') or []), list(found.get('warnings') or [])
    if problems and not force and action == 'update':
        _write_json(os.path.join(store_dir(data_folder), BLOCKED),
                    {'version': read_version(new_root), 'at': _now(), 'by': by, 'problems': problems})
        raise Blocked(read_version(new_root), problems)
    if force and problems:
        warnings = ['installed anyway, although: ' + '; '.join(problems)] + warnings
    elif problems:                                   # a revert is never stopped, only noted
        warnings = problems + warnings
    before_version = read_version(live)
    before_forms = scan_forms(live) if os.path.isdir(live) else {}
    if before_forms:
        keep(data_folder, live, 'live before the %s to %s' % (action, read_version(new_root)))
    after_forms = scan_forms(new_root)
    try:
        import rri_regions                     # the RRI liaison table inside the welfare form
        regions = rri_regions.compare(live, new_root) if before_forms else []
    except Exception:
        regions = []
    try:
        import form_limits                     # 2026-10-29 (note 13): fields we fill that got shorter
        field_limits = form_limits.compare(live, new_root) if before_forms else []
    except Exception:
        field_limits = []
    replace_all(live, new_root)
    keep(data_folder, live, 'installed from Winlink' if action == 'update' else 'reverted to')
    prune(data_folder, live)
    diff = changes(before_forms, after_forms)
    diff['regions'] = regions
    diff['field_limits'] = field_limits
    record = _record(data_folder, action, before_version, read_version(live), diff, by)
    if warnings or source:
        record['warnings'] = warnings
        record['source'] = source or {}
        _write_json(os.path.join(store_dir(data_folder), LAST_CHANGE), record)
    try:
        os.remove(os.path.join(store_dir(data_folder), BLOCKED))
    except OSError:
        pass
    return record


def revert(data_folder: str, live: str, vid: str, by: str, precheck=None) -> Dict:
    """Make a kept version the live library again (whole library, never single forms)."""
    if not _ID_RE.match(vid or ''):
        raise ValueError('unknown version')
    zpath = os.path.join(store_dir(data_folder), vid + '.zip')
    if not os.path.exists(zpath):
        raise ValueError('that version is no longer kept')
    with tempfile.TemporaryDirectory(prefix='forms_revert_') as tmp:
        safe_extract(zpath, tmp)
        return install(data_folder, live, tmp, by, action='revert', precheck=precheck)
