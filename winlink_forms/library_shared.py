"""The offline library: what is installed, what Kiwix has, and what differs.

Shared by the two halves of the library updater:

  * the manager pages in the forms program (``library_manager.py``), which show
    the library and take the operator's choices, and
  * the download helper (``library_helper.py``), a separate program that does
    the downloading.

They never call each other.  They read and write a handful of small files in
the data folder (``submissions/manager/library/``), and everything in this
module is about those files and the facts in them.  It uses only the standard
library so the helper needs nothing installed.

How Kiwix names things, which the whole updater leans on:

    wikipedia_en_all_maxi_2026-02.zim
    \\_________________/ \\_____/
           stem           date

The *stem* identifies a title in one size; the date is its release.  An update
is a complete new file with the same stem and a later date -- there are no
patches.  Many titles come in sizes, called flavours: ``maxi`` (everything),
``nopic`` (no pictures) and ``mini`` (introductions only).  A stem without its
flavour is the *family*: ``wikipedia_en_all``.
"""

import json
import os
import re
import threading
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse


FLAVOURS = ('maxi', 'nopic', 'mini')

# 2026-07, or 2026-07a for a second release in the same month.
_ZIM_RE = re.compile(r'^(?P<stem>.+)_(?P<date>\d{4}-\d{2}[a-z]?)\.zim$')
_FLAVOUR_RE = re.compile(r'_(maxi|nopic|mini)$')
_LANG_RE = re.compile(r'^[a-z]{2,3}$')
_SAFE_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*\.zim$')

# The catalog's download links, as Kiwix writes them:
#   <link rel="http://opds-spec.org/acquisition/open-access" type="application/x-zim"
#         href="https://lb.download.kiwix.org/zim/wikipedia/wikipedia_en_all_maxi_2026-02.zim.meta4"
#         length="123980647424" />
_LINK_RE = re.compile(
    r'<link\b[^>]*?type="application/x-zim"[^>]*?>', re.I)
_HREF_RE = re.compile(r'href="([^"]+)"', re.I)
_LENGTH_RE = re.compile(r'length="(\d+)"', re.I)

DEFAULT_CATALOG_URL = 'https://opds.library.kiwix.org/catalog/v2/entries?count=-1'


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


# --- names -----------------------------------------------------------------

def parse_zim_name(filename: str) -> Optional[Dict]:
    """Take a ZIM file name apart, or return None if it is not Kiwix-shaped.

    A file someone made themselves, or renamed, cannot be matched against the
    catalog and is simply left alone.
    """
    match = _ZIM_RE.match(os.path.basename(filename or ''))
    if not match:
        return None
    stem, date = match.group('stem'), match.group('date')
    flavour_match = _FLAVOUR_RE.search(stem)
    flavour = flavour_match.group(1) if flavour_match else ''
    family = stem[:flavour_match.start()] if flavour_match else stem
    lang = ''
    # <project>_<language>_..., with a few projects whose own name has
    # underscores in it, so take the first token that looks like a language.
    for token in stem.split('_')[1:]:
        if _LANG_RE.match(token):
            lang = token
            break
    return {'stem': stem, 'date': date, 'flavour': flavour, 'family': family, 'lang': lang}


def safe_zim_filename(filename: str) -> bool:
    """Whether a name is safe to create in the library: no paths, no surprises."""
    return bool(_SAFE_NAME_RE.match(filename or '')) and '..' not in filename and parse_zim_name(filename) is not None


def title_from_stem(stem: str) -> str:
    """A readable name for a title the catalog gave no title for.

    ``wikipedia_en_medicine_maxi`` becomes "Wikipedia medicine": the language
    and the catch-all "all" say nothing a reader needs.
    """
    info = parse_zim_name(stem + '_2000-01.zim') or {'family': stem, 'lang': ''}
    words = [w for w in info['family'].split('_') if w and w != 'all' and w != info.get('lang')]
    text = ' '.join(words).strip() or stem
    return text[:1].upper() + text[1:]


# --- the catalog -------------------------------------------------------------

def _local(tag: str) -> str:
    return tag.rsplit('}', 1)[-1].lower()


def _entry_from_link(href: str, length: str, extra: Optional[Dict] = None) -> Optional[Dict]:
    """One catalog entry, from its download link.

    The link is the part that cannot be done without, and its shape is fixed;
    titles and descriptions are a nicety and fall back to the file name.
    """
    url = href[:-len('.meta4')] if href.endswith('.meta4') else href
    path = urlparse(url).path
    filename = os.path.basename(path)
    info = parse_zim_name(filename)
    if info is None or not safe_zim_filename(filename):
        return None
    try:
        size = int(length)
    except (TypeError, ValueError):
        size = 0
    extra = extra or {}
    entry = dict(info)
    entry.update({
        'filename': filename,
        'url': url,
        'size': size,
        'project': os.path.basename(os.path.dirname(path)),
        'title': (extra.get('title') or '').strip() or title_from_stem(info['stem']),
        'summary': (extra.get('summary') or '').strip(),
        'category': (extra.get('category') or '').strip(),
    })
    return entry


def parse_catalog(text: str) -> List[Dict]:
    """Read Kiwix's catalog feed into a list of entries, newest per stem.

    Read as XML when it is well-formed, which also gives titles and
    descriptions.  If it is not -- a cut-off download, say -- the download
    links are still picked out of whatever arrived.
    """
    entries: List[Dict] = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        root = None

    if root is not None:
        for node in root.iter():
            if _local(node.tag) != 'entry':
                continue
            extra, href, length = {}, '', ''
            for child in node:
                name = _local(child.tag)
                if name in ('title', 'summary', 'category') and child.text:
                    extra[name] = child.text
                elif name == 'link' and child.get('type', '').lower() == 'application/x-zim':
                    href, length = child.get('href', ''), child.get('length', '')
            entry = _entry_from_link(href, length, extra) if href else None
            if entry:
                entries.append(entry)

    if not entries:
        for link in _LINK_RE.findall(text):
            href = _HREF_RE.search(link)
            length = _LENGTH_RE.search(link)
            entry = _entry_from_link(href.group(1) if href else '', length.group(1) if length else '')
            if entry:
                entries.append(entry)

    newest: Dict[str, Dict] = {}
    for entry in entries:
        seen = newest.get(entry['stem'])
        if seen is None or entry['date'] > seen['date']:
            newest[entry['stem']] = entry
    return sorted(newest.values(), key=lambda e: e['stem'])


# --- what is installed ---------------------------------------------------------

def scan_library(root: str) -> List[Dict]:
    """Every ZIM file under the library folder.

    ``folder`` is the path below the library root with forward slashes, which
    is how a shelf is named everywhere else: ``Leisure/Reading``.
    """
    found = []
    for current, dirs, files in os.walk(root):
        # Hidden folders are work areas (the ZIM maker's .zim-maker), not shelves.
        dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
        for name in sorted(files):
            if not name.lower().endswith('.zim'):
                continue
            path = os.path.join(current, name)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            folder = os.path.relpath(current, root).replace(os.sep, '/')
            item = {'folder': '' if folder == '.' else folder, 'filename': name, 'size': size}
            info = parse_zim_name(name)
            if info:
                item.update(info)
            found.append(item)
    return found


def older_copies(installed: Iterable[Dict]) -> List[Dict]:
    """Files that an installed newer release of the same title has replaced.

    Same shelf, same title (stem), an earlier date.  Never a file whose name
    is not Kiwix-shaped, and never the newest copy of anything.
    """
    newest: Dict[Tuple[str, str], str] = {}
    items = [i for i in installed if i.get('stem') and i.get('date')]
    for item in items:
        key = (item.get('folder', ''), item['stem'])
        if item['date'] > newest.get(key, ''):
            newest[key] = item['date']
    return [dict(i) for i in items if i['date'] < newest[(i.get('folder', ''), i['stem'])]]


def list_folders(root: str) -> List[str]:
    """Every folder under the library root, as shelf names."""
    folders = []
    for current, dirs, _ in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
        rel = os.path.relpath(current, root).replace(os.sep, '/')
        if rel != '.':
            folders.append(rel)
    return folders


def compare(installed: Iterable[Dict], catalog: Iterable[Dict]) -> List[Dict]:
    """Put the newest catalog release beside each installed file.

    Adds ``status`` to each installed item: ``update`` (a newer release
    exists), ``current``, ``unknown`` (a Kiwix-shaped name the catalog does not
    list any more), ``unmanaged`` (not a Kiwix file name at all) or
    ``unchecked`` (there is no catalog yet to compare with).
    """
    by_stem = {entry['stem']: entry for entry in catalog}
    out = []
    for item in installed:
        row = dict(item)
        if not row.get('stem'):
            row['status'] = 'unmanaged'
        elif row['stem'].startswith('local_'):
            row['status'] = 'local'          # made here from a website (zim_maker.py)
        elif not by_stem:
            row['status'] = 'unchecked'
        else:
            latest = by_stem.get(row['stem'])
            if latest is None:
                row['status'] = 'unknown'
            else:
                row['title'] = latest.get('title') or title_from_stem(row['stem'])
                row['latest_date'] = latest['date']
                row['latest_size'] = latest['size']
                row['latest_filename'] = latest['filename']
                row['status'] = 'update' if latest['date'] > row['date'] else 'current'
        row.setdefault('title', title_from_stem(row['stem']) if row.get('stem') else row['filename'])
        if row.get('family'):
            row['edition_text'] = edition_text(row)
            if row.get('flavour') in ('mini', 'nopic') and by_stem.get(row['family'] + '_maxi'):
                row['bigger'] = by_stem[row['family'] + '_maxi']
        out.append(row)
    return out


def largest_per_family(catalog: Iterable[Dict], lang='en') -> List[Dict]:
    """The biggest release of each title in the language(s) asked for.

    ``lang`` is one code ('en') or several (('en', 'mul')); 'mul' is Kiwix's
    code for books in many languages at once, such as African Storybooks.
    ``maxi`` when a title has flavours, since that is the complete one.  A
    title published in a single size has no flavour to choose between, so the
    one that exists is the largest there is.
    """
    langs = (lang,) if isinstance(lang, str) else tuple(lang or ())
    families: Dict[str, List[Dict]] = {}
    for entry in catalog:
        if any(langs) and entry.get('lang') not in langs:
            continue
        families.setdefault(entry['family'], []).append(entry)
    chosen = []
    for members in families.values():
        maxi = [m for m in members if m.get('flavour') == 'maxi']
        chosen.append(maxi[0] if maxi else max(members, key=lambda m: m.get('size', 0)))
    return sorted(chosen, key=lambda e: (e.get('project', ''), e.get('title', '').lower(), e['stem']))


def new_titles(installed: Iterable[Dict], catalog: Iterable[Dict], lang='en') -> List[Dict]:
    """Titles in the catalog that are not in the library, and (2026-11-20) the complete size of a title the
    library only has a smaller size of (a "mini" or "nopic"), marked ``bigger_than`` with that file's name."""
    installed = [i for i in installed if i.get('family')]
    out = []
    for entry in largest_per_family(catalog, lang):
        same = [i for i in installed if i['family'] == entry['family']]
        if not same:
            out.append(entry)
        elif entry.get('flavour') == 'maxi' and not any(i.get('flavour') in ('maxi', '') for i in same):
            out.append(dict(entry, bigger_than=same[0].get('filename', '')))
    return out


# --- editions: complete or a part (2026-11-20) -------------------------------------
#
# Kiwix names nearly everything <project>_<language>_<selection>[_<size>]: wikipedia_en_all_maxi is the whole
# Wikipedia with pictures, wikipedia_en_medicine_maxi one slice of it, gutenberg_mul_all every Gutenberg book
# in every language, gutenberg_en_lcc-b one subject section of the English ones.  "all" is the complete one.
# 20 Nov 2026: with the complete Gutenberg on the shelf the Add new titles page offered its 21 subject
# parts (up to 47 GB each) as if they were new books.

FLAVOUR_WORDS = {'maxi': 'with pictures', 'nopic': 'no pictures', 'mini': 'short version (introductions only)'}
LANG_WORDS = {'en': 'English', 'mul': 'many languages'}


def edition(entry: Dict) -> Dict:
    """Which project a title belongs to and whether it is the complete one.

    ``key``: the project ('gutenberg', 'wikipedia', 'movies.stackexchange.com'); ``part``: '' for the
    complete edition ("all"), else the selection ('lcc-b', 'medicine', '100').  A name without a language
    token is its own project, complete."""
    family = entry.get('family') or ''
    lang = entry.get('lang') or ''
    tokens = family.split('_')
    if lang and lang in tokens[1:]:
        i = tokens.index(lang, 1)
        key, selection = '_'.join(tokens[:i]), '_'.join(tokens[i + 1:])
    else:
        key, selection = family, ''
    return {'key': key, 'part': '' if selection in ('', 'all') else selection}


def edition_text(entry: Dict) -> str:
    """Plain words for what a file is: "Complete · English · with pictures" or "One part (lcc-b) · English"."""
    ed = edition(entry)
    words = ['Complete' if not ed['part'] else 'Section: %s' % ed['part']]
    if entry.get('lang'):
        words.append(LANG_WORDS.get(entry['lang'], entry['lang']))
    if entry.get('flavour'):
        words.append(FLAVOUR_WORDS.get(entry['flavour'], entry['flavour']))
    return ' · '.join(words)


def _covers(full: Dict, part: Dict) -> bool:
    """Whether an installed complete edition holds everything in ``part``: same project, and the same
    language or many languages.  A complete copy without pictures still holds every article."""
    return (edition(full)['key'] == edition(part)['key'] and not edition(full)['part']
            and full.get('lang') in (part.get('lang'), 'mul') and full.get('flavour') != 'mini')


# Where a new title goes by default (2026-11-20: every new title defaulted to the first shelf in the
# alphabet, "Books, Music & Games", even DevDocs programming manuals).  First choice: the shelf already
# holding that collection; then the shelf holding most of that Kiwix project; then these.
PROJECT_SHELVES = [
    (('devdocs', 'stack_exchange', 'freecodecamp', 'zimit_tech'), 'tech'),
    (('stackoverflow',), 'stackoverflow'),
    (('gutenberg', 'openlibrary', 'mutopia'), 'entertainment'),
    (('wikipedia', 'wiktionary', 'wikivoyage', 'wikiquote', 'wikinews', 'wikisource', 'wikispecies', 'vikidia',
      'wikibooks', 'wikiversity'), 'reference'),
    (('ted', 'videos', 'youtube'), 'videos'),
    (('phet', 'khan', 'khanacademy', 'libretexts', 'openstax', 'ck12', 'mooc'), 'learning'),
    (('ifixit', 'appropedia', 'energypedia', 'zimgit'), 'self-reliance'),
    (('wikem', 'mdwiki', 'medlineplus', 'medicine', 'nhs', 'who'), 'medical'),
]


def suggest_shelf(entry: Dict, installed: Iterable[Dict], project_of: Optional[Dict[str, str]] = None,
                  folders: Iterable[str] = ()) -> str:
    """The shelf a new title most likely belongs on.  ``project_of`` maps an installed stem to its Kiwix
    project (the catalog's download folder), which the files themselves don't carry."""
    folders = [f for f in folders if f]
    installed = [i for i in installed if i.get('folder')]
    key = edition(entry)['key'] if entry.get('family') else ''
    same = [i['folder'] for i in installed if i.get('family') and edition(i)['key'] == key]
    project = entry.get('project') or ''
    if not same and project and project != 'other' and project_of:
        same = [i['folder'] for i in installed if project_of.get(i.get('stem', '')) == project]
    if same:
        best = max(set(same), key=same.count)
        if not folders or best in folders:
            return best
    words = ' '.join([project, key, entry.get('category') or '']).lower()
    for names, folder in PROJECT_SHELVES:
        if any(n in words for n in names) and (not folders or folder in folders):
            return folder
    return folders[0] if folders else ''


def group_new_titles(installed: Iterable[Dict], titles: Iterable[Dict]) -> List[Dict]:
    """Fold the new titles of one project into one group, and say what the library already holds.

    Each group: {'key', 'title', 'members', 'covered_by' (the installed complete edition that already holds
    the parts, or None), 'parts_have' (installed parts the complete edition offered here would replace),
    'size_from', 'size_to'}.  Members of a covered group get 'covered': True."""
    installed = [i for i in installed if i.get('family')]
    groups: Dict[str, Dict] = {}
    order: List[str] = []
    for t in titles:
        key = edition(t)['key']
        if key not in groups:
            groups[key] = {'key': key, 'members': []}
            order.append(key)
        groups[key]['members'].append(dict(t))
    out = []
    for key in order:
        g = groups[key]
        members = g['members']
        names = {m.get('title') or title_from_stem(m['stem']) for m in members}
        g['title'] = names.pop() if len(names) == 1 else key.split('.')[0].replace('-', ' ').capitalize()
        g['covered_by'] = None
        for m in members:
            m['edition_text'] = edition_text(m)
            m['part'] = edition(m)['part']
            full = next((i for i in installed if edition(m)['part'] and _covers(i, m)), None)
            if full:
                m['covered'] = True
                m['covered_by'] = full.get('filename', '')
                g['covered_by'] = g['covered_by'] or full
        g['has_complete'] = any(not edition(m)['part'] for m in members)
        if g['has_complete']:
            whole = next(m for m in members if not edition(m)['part'])
            g['parts_have'] = [i for i in installed if edition(i)['key'] == key and edition(i)['part'] and _covers(whole, i)]
        else:
            g['parts_have'] = []
        sizes = [m.get('size', 0) for m in members]
        g['size_from'], g['size_to'] = min(sizes), max(sizes)
        g['size_open'] = sum(m.get('size', 0) for m in members if not m.get('covered'))
        g['open_count'] = sum(1 for m in members if not m.get('covered'))
        out.append(g)
    return out


# --- room kept for messages (2026-10-17) ----------------------------------------

def message_reserve(path: str) -> int:
    """Bytes never used by downloads on the disk holding ``path``: the larger of
    50 GB or 5% of the disk (MESSAGE_RESERVE_GB / MESSAGE_RESERVE_PCT), the same
    rule as the forms program's disk_guard.  Messages may use it; nothing else."""
    import shutil
    try:
        total = shutil.disk_usage(path).total
    except OSError:
        total = 0
    gb = float(os.environ.get('MESSAGE_RESERVE_GB', '50'))
    pct = float(os.environ.get('MESSAGE_RESERVE_PCT', '5'))
    return int(max(gb * 1000 ** 3, total * pct / 100.0))


# --- sizes and times -----------------------------------------------------------

def human_size(n) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return ''
    for unit in ('bytes', 'KB', 'MB', 'GB', 'TB'):
        if n < 1000 or unit == 'TB':
            if unit == 'bytes':
                return '%d bytes' % n
            return ('%.0f %s' if n >= 100 else '%.1f %s') % (n, unit)
        n /= 1000.0
    return ''


def duration_text(seconds: float) -> str:
    """A length of time the way a person would say it: 'about 3 days'."""
    seconds = max(0.0, float(seconds))
    if seconds < 45:
        return 'under a minute'
    if seconds < 90:
        return 'about a minute'
    minutes = seconds / 60.0
    if minutes < 90:
        return 'about %d minutes' % round(minutes)
    hours = minutes / 60.0
    if hours < 36:
        return 'about %d hours' % round(hours)
    days = hours / 24.0
    if days < 14:
        return 'about %.1f days' % days if days < 4 else 'about %d days' % round(days)
    return 'about %d weeks' % round(days / 7.0)


def eta_seconds(size_bytes: float, megabits_per_second: float) -> float:
    if megabits_per_second <= 0:
        return 0.0
    return float(size_bytes) * 8.0 / (megabits_per_second * 1000000.0)


# --- the shared files ------------------------------------------------------------

def read_json(path: str, default=None):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path: str, data) -> None:
    """Write a file so that a reader never sees half of it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = '%s.%s.%s.tmp' % (path, os.getpid(), threading.get_ident())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


class Files:
    """Where the shared files are, given the library's state folder."""

    def __init__(self, state_dir: str):
        self.dir = state_dir
        self.status = os.path.join(state_dir, 'status.json')
        self.catalog = os.path.join(state_dir, 'catalog.json')
        self.installed = os.path.join(state_dir, 'installed.json')
        self.queue = os.path.join(state_dir, 'queue.json')
        self.log = os.path.join(state_dir, 'library_log.jsonl')
        self.requests = os.path.join(state_dir, 'requests')

    def ensure(self) -> None:
        os.makedirs(self.requests, exist_ok=True)


def write_request(files: Files, action: str, by: str = '', **fields) -> str:
    """Leave an instruction for the helper.  Returns the file name.

    Named by time so the helper takes them in the order they were given.
    """
    files.ensure()
    body = {'action': action, 'by': by, 'at': utc_now()}
    body.update(fields)
    name = '%s-%s-%s.json' % (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f'),
                              os.getpid(), threading.get_ident())
    write_json(os.path.join(files.requests, name), body)
    return name


def append_log(files: Files, event: str, **fields) -> Dict:
    """Add a line to the library's own log of what was downloaded and when."""
    entry = {'at': utc_now(), 'event': event}
    entry.update({k: v for k, v in fields.items() if v not in (None, '', [])})
    os.makedirs(files.dir, exist_ok=True)
    with open(files.log, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + '\n')
    return entry


def read_log(files: Files, limit: int = 20) -> List[Dict]:
    """The latest lines of the library log, newest first."""
    try:
        with open(files.log, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except OSError:
        return []
    out = []
    for line in reversed(lines[-limit * 3:]):
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
        if len(out) >= limit:
            break
    return out


def helper_online(status: Optional[Dict], max_age_seconds: int = 90) -> bool:
    """Whether the helper has reported in recently."""
    if not status or not status.get('helper_at'):
        return False
    try:
        seen = datetime.strptime(status['helper_at'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return (datetime.now(timezone.utc) - seen).total_seconds() <= max_age_seconds
