"""The "Add a document" card on the Manager's Offline Resources tab (2026-10-15).

Operators and admins add a manual, map or picture into one of the public
document folders (the same ones the Manuals & Repair page lists), without
File Browser.  The file lands in File Browser's folder, so it can still be
renamed or moved there, and it shows on /info/manuals/ within 10 minutes.

Duplicates are found by content: every document's SHA-256 fingerprint is
kept by the library helper (``hashes.json``, see info_index.py), and an
upload whose fingerprint is already there is refused with where the copy is.
A file with the same name in the chosen folder is refused too.  Nothing is
ever replaced or deleted from here.

Only PDF, text and pictures are taken (checked by their first bytes, not
just the name), up to 200 MB.
"""

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from functools import wraps
from typing import Dict, List, Optional, Tuple

from markupsafe import Markup
from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, session, url_for

import info_index
import manager_settings

documents_bp = Blueprint('documents', __name__)

MAX_BYTES = 200 * 1000 * 1000
TYPES = {'.pdf': (b'%PDF',), '.txt': (), '.jpg': (b'\xff\xd8\xff',), '.jpeg': (b'\xff\xd8\xff',), '.png': (b'\x89PNG',)}
NAME_OK = re.compile(r"[^A-Za-z0-9 ._()&,'+-]")
FILE_OWNER = (1000, 1000)          # File Browser's user, so it can rename and move what is added here


def docs_root() -> str:
    return os.getenv('DOCS_ROOT', '/docs')


def folders() -> List[Tuple[str, str]]:
    """[(folder, label)]: the document sections (2026-10-16: the three in the
    setting, plus every folder holding the section tag; see info_index)."""
    return info_index.discover_sections(docs_root(), os.getenv('INFO_DOCS_FOLDERS', ''))


NEW_SECTION = '__new_section__'


def check_section_name(name: str) -> Tuple[Optional[str], str]:
    """(folder to use, '') or (None, why not).  An existing section of the same
    name (any capitals) is simply used; any other File Browser folder or file
    of that name is refused, so a private folder never becomes public."""
    if not name:
        return None, 'type the new section name'
    if len(name) > info_index.SECTION_NAME_MAX:
        return None, 'at most %d letters' % info_index.SECTION_NAME_MAX
    for folder, _label in folders():
        if folder.lower() == name.lower():
            return folder, ''
    try:
        taken = [n for n in os.listdir(docs_root()) if n.lower() == name.lower()]
    except OSError:
        taken = []
    if taken:
        return None, '"%s" is already a File Browser folder that is not a document section' % taken[0]
    return name, ''


def make_section(name: str) -> None:
    """Create the section folder and its tag file (first line: the name shown)."""
    path = os.path.join(docs_root(), name)
    os.makedirs(path, exist_ok=True)
    tag = os.path.join(path, info_index.SECTION_TAG)
    if not os.path.exists(tag):
        with open(tag, 'w', encoding='utf-8') as f:
            f.write(name + '\n')
    for p in (path, tag):
        try:
            os.chown(p, *FILE_OWNER)
        except OSError:
            pass


def state_dir() -> str:
    path = os.path.join(manager_settings.data_folder(), 'documents')
    os.makedirs(path, exist_ok=True)
    return path


def clean_name(text: str) -> str:
    text = NAME_OK.sub('-', (text or '').strip())
    text = re.sub(r'\s+', ' ', text).strip(' .-')
    return text[:120]


def subfolders(limit_depth: int = 4) -> List[str]:
    """Every folder under the public document folders, as 'Repair Manuals/Generators/Honda'."""
    out = []
    for folder, _label in folders():
        base = os.path.join(docs_root(), folder)
        if not os.path.isdir(base):
            continue
        out.append(folder)
        for cur, dirs, _files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
            rel = os.path.relpath(cur, base)
            depth = 0 if rel == '.' else rel.count(os.sep) + 1
            if depth >= limit_depth:
                dirs[:] = []
            for d in dirs:
                out.append((folder + '/' + (rel + '/' if rel != '.' else '') + d).replace(os.sep, '/'))
    return out


def _known_hashes() -> Dict[str, str]:
    """fingerprint -> where it is, from the library helper's list and this card's own log.

    A document removed with Delete (2026-10-17) is forgotten at once, even
    before the library helper next looks at the folders.
    """
    rows = recent(1000)
    removed = {r.get('path') for r in rows if r.get('removed')}

    def gone(path: str) -> bool:
        return path in removed and not os.path.exists(os.path.join(docs_root(), *path.split('/')))
    known = {}
    try:
        with open(os.path.join(state_dir(), 'hashes.json'), encoding='utf-8') as f:
            data = json.load(f)
        for path, info in (data.get('files') or {}).items():
            if isinstance(info, dict) and info.get('sha256') and not gone(path):
                known[info['sha256']] = path
    except (OSError, ValueError):
        pass
    for row in rows:
        if row.get('sha256') and row.get('ok') and not gone(row.get('path', '')):
            known.setdefault(row['sha256'], row.get('path', ''))
    return known


def recent(n: int = 8) -> List[Dict]:
    rows = []
    try:
        with open(os.path.join(state_dir(), 'log.jsonl'), encoding='utf-8') as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return rows[-n:][::-1]


def _log(row: Dict) -> None:
    with open(os.path.join(state_dir(), 'log.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(row) + '\n')


def human(n) -> str:
    n = float(n or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1000 or unit == 'GB':
            return ('%d %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1000.0
    return '?'


# Why a document was not added, in plain words (2026-10-16: say the
# reason first, then where; the full details stay in log.jsonl).
REASONS = {
    'exists': 'File already exists',
    'same_name': 'Same name already in that folder',
    'type': 'Wrong file type',
    'fake': 'File is not what its name says',
    'too_big': 'Too big',
    'folder': 'Folder not allowed',
    'section': 'Section name not allowed',
}


def short_path(path: str, keep: int = 3) -> str:
    """'Ham Radio/Radio Manuals/Kenwood/Kenwood D-710A/Manuals' -> 'Ham Radio › … › Kenwood D-710A › Manuals'."""
    parts = [p for p in (path or '').split('/') if p]
    if len(parts) > keep:
        parts = parts[:1] + ['…'] + parts[-(keep - 1):]
    return ' › '.join(parts)


def describe(row: Dict) -> Dict:
    """Add what the card shows to one log row, old rows included."""
    r = dict(row)
    r['when'] = (r.get('at') or '')[:16].replace('T', ' ')
    r['size_h'] = human(r.get('bytes'))
    reason = r.get('reason') or ''
    where = r.get('where') or ''
    why = r.get('why') or ''
    if not r.get('ok') and not reason and why.startswith('duplicate of '):
        reason, where = 'exists', why[len('duplicate of '):]
    r['reason'] = reason
    r['reason_text'] = REASONS.get(reason, why or 'Not added')
    path = where or (r.get('path') if r.get('ok') else '')
    folder, _, fname = (path or '').rpartition('/')
    r['where_folder'] = short_path(folder)
    r['where_file'] = fname
    r['where_full'] = path
    r['detail'] = r.get('detail', '')
    # View and Delete (2026-10-17): only for documents added here and still in place.
    r['can_view'] = bool(r.get('ok') and path and _added_here(path)
                         and os.path.isfile(os.path.join(docs_root(), *path.split('/'))))
    return r


def _added_here(path: str) -> bool:
    """Was this file added through this card, and not removed since?"""
    for row in recent(1000):                     # newest first
        if row.get('path') == path:
            return bool(row.get('ok')) and not row.get('removed')
    return False


def _doc_path(rel: str) -> Optional[str]:
    """The full path of a document under the public folders, or None."""
    rel = (rel or '').replace('\\', '/').strip('/')
    if not rel or '..' in rel.split('/'):
        return None
    full = os.path.realpath(os.path.join(docs_root(), *rel.split('/')))
    root = os.path.realpath(docs_root())
    if os.path.commonpath([root, full]) != root or not os.path.isfile(full):
        return None
    return full


def render_card() -> Markup:
    rows = [describe(r) for r in recent()]
    return Markup(render_template('documents/_card.html', places=subfolders(), rows=rows,
                                  sections=folders(), new_section=NEW_SECTION,
                                  section_max=info_index.SECTION_NAME_MAX,
                                  available=os.path.isdir(docs_root()),   # 25 Dec 2026: a new station has no sections yet; New section makes one
                                  max_mb=MAX_BYTES // 1000000, reasons=REASONS))


def _refuse(f_name: str, reason: str, where: str = '', size: int = 0, digest: str = '', detail: str = '') -> None:
    row = {'at': _now(), 'by': session.get('username', ''), 'name': f_name, 'ok': False, 'reason': reason,
           'why': REASONS[reason] + ((': ' + where) if where else '') + ((' (' + detail + ')') if detail else '')}
    if where:
        row['where'] = where
    if size:
        row['bytes'] = size
    if digest:
        row['sha256'] = digest
    if detail:
        row['detail'] = detail
    _log(row)


def staff_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') not in ('admin', 'operator'):
            return redirect(url_for('manager'))
        return f(*args, **kwargs)
    return wrapper


def _back():
    return redirect(url_for('manager', tab='wiki') + '#documentsCard')


@documents_bp.route('/manager/documents/add', methods=['POST'])
@staff_required
def add():
    place = (request.form.get('place') or '').strip().strip('/')
    new_sub = clean_name(request.form.get('new_folder') or '')
    title = clean_name(request.form.get('title') or '')
    f = request.files.get('file')
    if not f or not f.filename:
        flash('Choose the file to add.', 'warning')
        return _back()
    section_to_make = None
    if place == NEW_SECTION:            # new top-level section (2026-10-16)
        typed = (request.form.get('new_section') or '').strip()
        name = clean_name(typed)
        folder, why = check_section_name(name)
        if not folder:
            _refuse(f.filename, 'section', detail=why)
            flash('Not added: section name not allowed (%s).' % why, 'error')
            return _back()
        place = folder
        if folder not in [s for s, _l in folders()]:
            section_to_make = folder
    elif place not in subfolders():
        flash('Choose where the document goes.', 'warning')
        return _back()
    files = [x for x in request.files.getlist('file') if x and x.filename]
    if len(files) > 4:
        flash('Up to 4 documents at a time (%d were chosen). Nothing was added.' % len(files), 'warning')
        return _back()
    for one in files:
        _store_one(one, place, new_sub, title if len(files) == 1 else '', section_to_make, flash)
        section_to_make = section_to_make if place not in [s_ for s_, _l in folders()] else None
    return _back()


def _store_one(f, place, new_sub, title, section_to_make, _say):
    """Check and store one uploaded document (one file of up to 4, 2026-10-24).  Messages go to _say."""
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in TYPES:
        _refuse(f.filename, 'type', detail='only PDF, .txt, .jpg and .png')
        _say('Not added: wrong file type. Only PDF, text (.txt) and pictures (.jpg, .png) can be added here. '
              'Programs and other files belong in File Browser.', 'error')
        return None
    base_name = title or clean_name(os.path.splitext(os.path.basename(f.filename))[0]) or 'document'
    target_dir = os.path.join(docs_root(), *place.split('/'))
    if new_sub:
        target_dir = os.path.join(target_dir, new_sub)
    final = os.path.join(target_dir, base_name + ext)
    root = os.path.realpath(docs_root())
    if os.path.commonpath([root, os.path.realpath(os.path.dirname(final))]) != root:
        _refuse(f.filename, 'folder')
        _say('Not added: that folder is not allowed.', 'error')
        return None
    rel_path = os.path.relpath(final, docs_root()).replace(os.sep, '/')
    if os.path.exists(final):
        _refuse(f.filename, 'same_name', where=rel_path)
        _say('Not added: same name already in that folder ("%s" in %s). Give this one a different title.'
              % (base_name + ext, place + ('/' + new_sub if new_sub else '')), 'error')
        return None

    # The file is received into the top of the documents folder first, so a
    # refused file never leaves a new, empty section or sub-folder behind.
    fd, tmp = tempfile.mkstemp(dir=docs_root(), prefix='.adding-', suffix=ext)
    sha, size, head = hashlib.sha256(), 0, b''
    try:
        with os.fdopen(fd, 'wb') as out:
            while True:
                chunk = f.stream.read(1 << 20)
                if not chunk:
                    break
                if not head:
                    head = chunk[:16]
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError('too big')
                sha.update(chunk)
                out.write(chunk)
        digest = sha.hexdigest()
        magic = TYPES[ext]
        if size == 0 or (magic and not any(head.startswith(m) for m in magic)):
            raise ValueError('not a real %s' % ext)
        if ext == '.txt' and b'\x00' in head:
            raise ValueError('not a text file')
        where = _known_hashes().get(digest)
        if where:
            os.remove(tmp)
            _refuse(f.filename, 'exists', where=where, size=size, digest=digest)
            folder_, _, name_ = where.rpartition('/')
            _say('Not added: file already exists. It is in %s, as "%s". Nothing was changed.'
                  % (short_path(folder_) or 'the top folder', name_), 'warning')
            return None
        os.chmod(tmp, 0o644)
        if section_to_make:
            make_section(section_to_make)
        os.makedirs(target_dir, exist_ok=True)
        try:
            os.chown(tmp, *FILE_OWNER)
            if new_sub:
                os.chown(target_dir, *FILE_OWNER)
        except OSError:
            pass
        os.replace(tmp, final)
    except ValueError as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        if str(e) == 'too big':
            _refuse(f.filename, 'too_big', detail='over %d MB' % (MAX_BYTES // 1000000))
            msg = 'Not added: too big. The limit is %d MB.' % (MAX_BYTES // 1000000)
        else:
            _refuse(f.filename, 'fake', detail=str(e))
            msg = 'Not added: the file is not what its name says (%s).' % e
        _say(msg, 'error')
        return None
    _log({'at': _now(), 'by': session.get('username', ''), 'name': f.filename, 'path': rel_path, 'bytes': size,
          'sha256': digest, 'ok': True})
    _say('Added "%s" to %s%s. It appears on the Manuals & Repair page within 10 minutes.'
          % (base_name + ext, os.path.dirname(rel_path),
             (' (new section "%s" made)' % section_to_make) if section_to_make else ''), 'success')
    return None


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


@documents_bp.route('/manager/documents/view')
@staff_required
def view_document():
    """Open a document added here, in the browser (2026-10-17)."""
    rel = request.args.get('path', '')
    full = _doc_path(rel)
    if not full or not _added_here(rel):
        abort(404)
    return send_file(full, as_attachment=False, download_name=os.path.basename(full))


@documents_bp.route('/manager/documents/delete', methods=['POST'])
@staff_required
def delete_document():
    """Take a document added here off the Manuals page (2026-10-17).

    The file is moved into ``<manager data>/documents/removed/`` (a copy is
    kept in case it was a mistake), a "removed" line goes in the log, and
    the duplicate check forgets it, so the same file can be added again.
    """
    rel = (request.form.get('path') or '').strip()
    full = _doc_path(rel)
    if not full or not _added_here(rel):
        flash('Not removed: only a document added on this card, and still in place, can be removed here. '
              'Others are managed in File Browser.', 'error')
        return _back()
    sha = ''
    for row in recent(1000):
        if row.get('path') == rel and row.get('ok'):
            sha = row.get('sha256', '')
            break
    keep = os.path.join(state_dir(), 'removed')
    os.makedirs(keep, exist_ok=True)
    target = os.path.join(keep, '%s__%s' % (datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S'), os.path.basename(full)))
    import shutil
    shutil.move(full, target)
    _log({'at': _now(), 'by': session.get('username', ''), 'name': os.path.basename(full), 'path': rel,
          'sha256': sha, 'removed': True, 'kept_as': os.path.basename(target)})
    flash('Removed "%s". It leaves the Manuals & Repair page within 10 minutes; a copy is kept on the server.'
          % os.path.basename(full), 'success')
    return _back()
