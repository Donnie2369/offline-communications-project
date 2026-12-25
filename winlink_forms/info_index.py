"""Lists for the public Info pages (2026-10-15).

The Entertainment page's Music tab reads ``music-index.json``: every artist,
album and song in File Browser's ``Music`` folder.  The library helper calls
``write_music_index`` every 10 minutes, so an album added in File Browser
appears on the page by itself.

Only the Music folder is read here.  Other File Browser folders are never
listed on a public page unless they are on the allow-list (see
``info-portal-plan.md``); folders such as "Disaster Prep" stay operator-only.

Layout expected (as found on the server): ``Music/<Artist>/<Album>/<songs>``.
Songs straight under an artist become an album called "Songs"; deeper folders
(``Disc 1``) become albums named "Album / Disc 1".
"""
import json
import os
import re
import tempfile
import time
from typing import Dict, List, Optional, Tuple

AUDIO = ('.mp3', '.m4a')
PICTURES = ('.jpg', '.jpeg', '.png')
COVER_NAMES = ('folder.jpg', 'cover.jpg', 'front.jpg', 'albumartsmall.jpg', 'folder.png', 'cover.png')
_TRACK_NO = re.compile(r'^\s*(?:\d{1,2}-\d{1,3}[\s._-]+|\d{1,3}[\s._-]+)')


def _skip(name: str) -> bool:
    return name.startswith('.') or name.startswith('._')


def song_title(filename: str) -> str:
    """'03 - Pretty Woman.mp3' -> 'Pretty Woman'."""
    base = os.path.splitext(filename)[0]
    title = _TRACK_NO.sub('', base).strip()
    return title or base


def _cover(names: List[str]) -> Optional[str]:
    pics = [n for n in names if n.lower().endswith(PICTURES) and not _skip(n)]
    if not pics:
        return None
    lower = {n.lower(): n for n in pics}
    for want in COVER_NAMES:
        if want in lower:
            return lower[want]
    # Windows Media Player names: AlbumArt_{...}_Small.jpg before _Large.jpg
    small = [n for n in pics if n.lower().endswith('_small.jpg')]
    return sorted(small or pics, key=str.lower)[0]


def scan_music(root: str) -> Dict:
    """Walk ``root`` (the Music folder) and return the index as a dict."""
    artists = []
    songs = 0
    if not os.path.isdir(root):
        return {'artists': [], 'songs': 0, 'albums': 0}
    for artist in sorted(os.listdir(root), key=str.lower):
        apath = os.path.join(root, artist)
        if _skip(artist) or not os.path.isdir(apath) or os.path.islink(apath):
            continue
        albums = []
        for folder, dirs, files in os.walk(apath):
            dirs[:] = sorted((d for d in dirs if not _skip(d) and not os.path.islink(os.path.join(folder, d))),
                             key=str.lower)
            tracks = sorted((f for f in files if f.lower().endswith(AUDIO) and not _skip(f)), key=str.lower)
            if not tracks:
                continue
            rel = os.path.relpath(folder, apath)
            name = 'Songs' if rel == '.' else rel.replace(os.sep, ' / ')
            path = artist if rel == '.' else artist + '/' + rel.replace(os.sep, '/')
            albums.append({'name': name, 'path': path, 'cover': _cover(files),
                           'tracks': [{'t': song_title(f), 'f': f} for f in tracks]})
            songs += len(tracks)
        if albums:
            artists.append({'name': artist, 'albums': albums})
    return {'artists': artists, 'songs': songs, 'albums': sum(len(a['albums']) for a in artists)}


def write_music_index(root: str, out_path: str) -> Dict:
    """Write the index atomically (a reader never sees half a file)."""
    index = scan_music(root)
    index['generated'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out_path), suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(index, f, ensure_ascii=False, separators=(',', ':'))
        os.chmod(tmp, 0o644)
        os.replace(tmp, out_path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return index


# --- documents: Manuals & Repair (2026-10-15) ------------------------------

DOC_TYPES = {'.pdf': 'pdf', '.txt': 'text', '.jpg': 'picture', '.jpeg': 'picture', '.png': 'picture'}
MIN_PICTURE = 30 * 1000        # smaller pictures are icons and screenshots inside program folders


def _doc_tree(base: str, rel: str = '') -> Optional[Dict]:
    """One folder: its documents and its sub-folders that hold any.  None if empty."""
    path = os.path.join(base, rel) if rel else base
    try:
        names = sorted(os.listdir(path), key=str.lower)
    except OSError:
        return None
    files, dirs = [], []
    for n in names:
        if _skip(n):
            continue
        p = os.path.join(path, n)
        r = (rel + '/' + n) if rel else n
        if os.path.islink(p):
            continue
        if os.path.isdir(p):
            sub = _doc_tree(base, r)
            if sub:
                dirs.append(sub)
            continue
        kind = DOC_TYPES.get(os.path.splitext(n)[1].lower())
        if not kind:
            continue
        try:
            size = os.path.getsize(p)
        except OSError:
            continue
        if kind == 'picture' and size < MIN_PICTURE:
            continue
        files.append({'n': os.path.splitext(n)[0], 'p': r, 't': kind, 's': size})
    if not files and not dirs:
        return None
    files.sort(key=lambda f: (f['t'] == 'picture', f['n'].lower()))     # documents before pictures
    node = {'name': os.path.basename(rel) if rel else '', 'files': files, 'dirs': dirs}
    # A folder holding nothing but one sub-folder is shown as that sub-folder.
    while not node['files'] and len(node['dirs']) == 1 and node['name']:
        child = node['dirs'][0]
        node = dict(child, name=node['name'] + ' / ' + child['name'])
    return node


def scan_docs(root: str, folders: List[Tuple[str, str]]) -> Dict:
    """folders: [(folder under root, tab label)].  Only these folders are read."""
    tabs, total = [], 0
    for folder, label in folders:
        base = os.path.join(root, folder)
        tree = _doc_tree(base) if os.path.isdir(base) else None
        if tree:
            # Skip a lone wrapper folder at the top too ("Raw Software Firmware Manuals and Info").
            while not tree['files'] and len(tree['dirs']) == 1:
                tree = dict(tree['dirs'][0], name='')
        count = 0
        stack = [tree] if tree else []
        while stack:
            t = stack.pop()
            count += len(t['files'])
            stack.extend(t['dirs'])
        total += count
        tabs.append({'folder': folder, 'label': label, 'count': count, 'tree': tree})
    return {'tabs': tabs, 'documents': total}


def parse_folders(spec: str) -> List[Tuple[str, str]]:
    """'Repair Manuals=Repair Manuals,Ham Radio=Radio' -> [(folder, label), ...]"""
    out = []
    for part in (spec or '').split(','):
        if not part.strip():
            continue
        folder, _, label = part.partition('=')
        folder = folder.strip()
        if not folder or '/' in folder or folder.startswith('.'):
            continue
        out.append((folder, (label or folder).strip()))
    return out


# Document sections (2026-10-16).  A top-level File Browser folder is a public
# document section when it holds this small tag file; its first line is the
# name shown on the Manuals page (empty: the folder's name).  The Manager's
# "Add a document" card makes new sections this way, and nginx serves
# /media/docs/<folder>/ only for folders that hold the tag, so other File
# Browser folders (Music, Disaster Prep, ...) are never shown or served here.
SECTION_TAG = '.shelter-section'
SECTION_NAME_MAX = 40


def section_label(folder_path: str) -> Optional[str]:
    try:
        with open(os.path.join(folder_path, SECTION_TAG), encoding='utf-8', errors='replace') as f:
            first = f.readline().strip()
    except OSError:
        return None
    return first[:SECTION_NAME_MAX] or os.path.basename(folder_path.rstrip('/'))


def discover_sections(root: str, spec: str = '') -> List[Tuple[str, str]]:
    """[(folder, label)]: the folders in the setting first (in its order), then
    every other top-level folder holding the tag file, A to Z."""
    out, seen = [], set()
    for folder, label in parse_folders(spec):
        path = os.path.join(root, folder)
        if os.path.isdir(path):
            out.append((folder, section_label(path) or label))
            seen.add(folder)
    try:
        names = sorted(os.listdir(root), key=str.lower)
    except OSError:
        names = []
    for name in names:
        path = os.path.join(root, name)
        if name in seen or name.startswith('.') or os.path.islink(path) or not os.path.isdir(path):
            continue
        label = section_label(path)
        if label:
            out.append((name, label))
    return out


def write_docs_index(root: str, folders: List[Tuple[str, str]], out_path: str) -> Dict:
    index = scan_docs(root, folders)
    index['generated'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out_path), suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(index, f, ensure_ascii=False, separators=(',', ':'))
        os.chmod(tmp, 0o644)
        os.replace(tmp, out_path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return index


# --- fingerprints for the duplicate check (2026-10-15) --------------------------

def update_hashes(root: str, folders: List[Tuple[str, str]], cache_path: str) -> Dict:
    """SHA-256 of every document in the allowed folders, kept in ``cache_path``.

    Only files that are new or changed (size or time) are read again, so after
    the first run this takes a moment.  The Manager's "Add a document" refuses
    an upload whose fingerprint is already here.
    """
    import hashlib
    try:
        with open(cache_path, encoding='utf-8') as f:
            old = json.load(f).get('files') or {}
    except (OSError, ValueError):
        old = {}
    files = {}
    for folder, _label in folders:
        base = os.path.join(root, folder)
        for cur, dirs, names in os.walk(base):
            dirs[:] = [d for d in dirs if not _skip(d)]
            for n in names:
                if _skip(n) or os.path.splitext(n)[1].lower() not in DOC_TYPES:
                    continue
                p = os.path.join(cur, n)
                rel = os.path.relpath(p, root).replace(os.sep, '/')
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                prev = old.get(rel)
                if prev and prev.get('size') == st.st_size and prev.get('mtime') == int(st.st_mtime):
                    files[rel] = prev
                    continue
                h = hashlib.sha256()
                try:
                    with open(p, 'rb') as fh:
                        for chunk in iter(lambda: fh.read(1 << 20), b''):
                            h.update(chunk)
                except OSError:
                    continue
                files[rel] = {'size': st.st_size, 'mtime': int(st.st_mtime), 'sha256': h.hexdigest()}
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(cache_path), suffix='.tmp')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump({'updated': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'files': files}, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, cache_path)
    return files
