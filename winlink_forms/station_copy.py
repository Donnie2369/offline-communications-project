"""Copy from another station: the shared part (24 Nov 2026).

Field request (24 Nov): a new server with a smaller drive could take nothing from "Share with a new server": the copy
added up everything the other station has and stopped with "Not enough room".  Now the new server's Manager lists
everything the other station offers, grouped so whole sections can be ticked at once or one item at a time, sorted by
section or largest first, against the room on this drive; only the ticked items are copied.

This module is used by both sides of this station:
  * copy_view.py (the Manager card): reads the catalog and status, leaves requests;
  * copy_helper.py (its own small program, the copy-helper container): talks to the other station, builds the
    catalog, copies the files.

Files, in <manager data>/copy-from/  (the Manager's submissions folder, shared by both containers):
  requests/*.json  instructions from the card: look, copy, stop, forget
  secret.json      the other station's address and its share code, mode 0600, while they are needed; removed when
                   the copy finishes or the admin presses Forget.  Never shown on the card.
  catalog.json     what the other station offers, grouped into items, with what is already here
  status.json      what the helper is doing (looking, copying, done, error) and the progress numbers
  copy_log.jsonl   one line per look and copy, for the card's "Earlier copies"
"""

import ipaddress
import json
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import library_shared as shared

CHUNK = 1024 * 1024
PARTS = ('library', 'filebrowser', 'recovery-kit', 'docker-images', 'speech')
SECTION_ORDER = ['programs', 'recovery', 'speech']           # then the library shelves, then File Browser
# Which library shelves come first when the drive can't take everything (best guess, 24 Nov; changeable).
SHELF_PRIORITY = ['medical', 'government', 'self-reliance', 'reference', 'learning', 'faith', 'entertainment', 'videos']
ARM64_SUB = 'Raspberry_Pi_arm64'
IMAGES_PREFIX = '9-rebuild-this-server/This_server_s_Docker_images'
LIST_TIMEOUT = 600


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class Paths:
    def __init__(self, base: str):
        self.dir = base
        self.requests = os.path.join(base, 'requests')
        self.secret = os.path.join(base, 'secret.json')
        self.catalog = os.path.join(base, 'catalog.json')
        self.status = os.path.join(base, 'status.json')
        self.log = os.path.join(base, 'copy_log.jsonl')

    def ensure(self) -> None:
        os.makedirs(self.requests, mode=0o700, exist_ok=True)


def write_request(p: Paths, action: str, by: str = '', **fields) -> None:
    p.ensure()
    body = dict(fields, action=action, by=str(by or '')[:40], at=now_iso())
    name = '%s-%d.json' % (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f'), os.getpid())
    shared.write_json(os.path.join(p.requests, name), body)


def write_secret(p: Paths, address: str, code: str) -> None:
    p.ensure()
    tmp = p.secret + '.tmp'
    try:
        os.remove(tmp)
    except OSError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump({'address': address, 'code': code}, f)
    os.replace(tmp, p.secret)


def read_secret(p: Paths) -> Dict:
    if os.path.islink(p.secret):
        return {}
    return shared.read_json(p.secret, {}) or {}


def forget_secret(p: Paths) -> None:
    try:
        os.remove(p.secret)
    except OSError:
        pass


def log_line(p: Paths, **fields) -> None:
    try:
        p.ensure()
        with open(p.log, 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict(fields, at=now_iso()), sort_keys=True) + '\n')
    except OSError:
        pass


def read_log(p: Paths, limit: int = 8) -> List[Dict]:
    try:
        with open(p.log, encoding='utf-8') as f:
            lines = f.readlines()[-limit:]
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


# --------------------------------------------------------------------------- the other station's address

_allow_loopback = False      # tests only (a pretend station on 127.0.0.1); not settable from outside


def _private(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if a.is_loopback:
        return _allow_loopback
    return (a.is_private or a.is_link_local) and not a.is_unspecified and not a.is_multicast


class Problem(Exception):
    """A plain-words reason."""


def check_address(text: str) -> str:
    """'https://host[:port]' for an address typed on the card; Problem unless it is on this station's own network."""
    text = (text or '').strip()
    if not re.match(r'^https?://', text, re.I):
        text = 'https://' + text
    u = urllib.parse.urlsplit(text)
    host = (u.hostname or '').lower()
    if not host or u.username or u.password or u.path not in ('', '/') or u.query:
        raise Problem("type just the other station's address: its link address from its Share card, for example "
                      "169.254.37.120")
    # 14 Dec 2026: a kit station holds the QTH's address itself (phones see the same website everywhere), so that
    # address, or this station's own link address, would only ever reach this station.
    kit = os.environ.get('KIT_SERVER_ADDR', '')
    own = {a for a in (kit, link_status().get('address', '')) if a}
    if host in own:
        raise Problem("%s is this station itself%s. Type the other station's link address instead: its Share card "
                      "shows it (169.254...). Connect the two stations' LAN 1 (internet) ports with a cable, a switch "
                      "or the home network." % (host, " (a kit station uses the QTH's address for its own website)"
                                                if host == kit else ''))
    try:
        port = u.port or 443
    except ValueError:
        raise Problem('that port number is not right')
    if not _private(host):
        try:
            addrs = {i[4][0] for i in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)}
        except OSError:
            raise Problem("couldn't find %s on the network" % host)
        if not addrs or not all(_private(a) for a in addrs):
            raise Problem("only a station on this network: its link address (169.254..., the Share card on the "
                          "other station shows it) or a local address")
    shown = '[%s]' % host if ':' in host else host
    return 'https://%s%s' % (shown, '' if port == 443 else ':%d' % port)


# --------------------------------------------------------------------------- talking to it

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Station:
    """The other station's share pages (the same ones setup/pull-data.py uses)."""

    def __init__(self, base: str, code: str):
        self.base = base.rstrip('/')
        self.code = code
        self.left_out: List[Dict] = []          # what the other station's lists keep back, and why (17 Dec 2026)
        # The station's certificate is made for its web name (kj6ttn.com), not its network number, so it is not
        # checked; the code is what proves this server may copy, and every file is checked by size.
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl._create_unverified_context()), _NoRedirect())

    def open(self, path: str, start: int = 0, timeout: int = 60):
        req = urllib.request.Request(self.base + urllib.parse.quote(path),
                                     headers={'X-Share-Code': self.code, 'User-Agent': 'kj6ttn-copy-helper/1'})
        if start:
            req.add_header('Range', 'bytes=%d-' % start)
        return self.opener.open(req, timeout=timeout)

    def hello(self) -> Dict:
        with self.open('/forms/share/hello') as r:
            return json.loads(r.read(200000).decode('utf-8'))

    def listing(self, part: str) -> Dict[str, Tuple[int, int]]:
        files, done = {}, False
        with self.open('/forms/share/list/%s' % part, timeout=LIST_TIMEOUT) as r:
            for raw in r:
                line = raw.decode('utf-8', 'replace').rstrip('\n')
                if line.startswith('# end'):
                    done = True
                    continue
                if line.startswith('# left out ') and len(self.left_out) < 500:
                    # 17 Dec 2026: what the other station keeps back, and why (shown on the card)
                    what, _, why = line[len('# left out '):].partition(': ')
                    self.left_out.append({'part': part, 'path': what[:300], 'why': why[:200]})
                    continue
                if not line or line.startswith('#'):
                    continue
                try:
                    size, mtime, rel = line.split('\t', 2)
                    size, mtime = int(size), int(mtime)
                except ValueError:
                    continue
                rel = os.path.normpath(rel)
                if rel.startswith('..') or os.path.isabs(rel) or rel == '.':
                    continue                             # never write outside the folder
                files[rel] = (size, mtime)
        if not done:
            raise Problem('the list of files from the other station was cut off; press Look again')
        return files


def link_status() -> dict:
    """This station's link address (host/stationlink writes it), or {}."""
    p = os.environ.get('STATIONLINK_STATUS') or '/app/submissions/manager/stationlink/status.json'
    try:
        with open(p, encoding='utf-8') as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def plain_error(e: Exception) -> str:
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 401:
            return ('the other station refused the code (wrong, run out or stopped). Ask its admin for a new one: '
                    'System, Share with a new server, Make a code.')
        if e.code == 429:
            return 'too many wrong codes from here: wait 10 minutes, then try again'
        return 'the other station answered %d' % e.code
    if isinstance(e, Problem):
        return str(e)
    if isinstance(e, (urllib.error.URLError, OSError)):
        reason = getattr(e, 'reason', e)
        return ("couldn't reach the other station (%s). Use its link address (its Share card shows it), and connect "
                "the two stations' LAN 1 (internet) ports: a cable straight between them, a switch, or the home "
                "network, not Wi-Fi and not the other station's kit network." % str(reason)[:80])
    return 'the other station sent something that could not be read'


# --------------------------------------------------------------------------- grouping into items

def shelves() -> List[Dict]:
    path = os.getenv('LIBRARY_SHELVES_FILE') or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                             'library_shelves.json')
    return shared.read_json(path, []) or []


def _book_title(name: str) -> str:
    info = shared.parse_zim_name(name)
    if not info:
        return name
    extra = ', '.join(x for x in (info.get('flavour'), info.get('date')) if x)
    return '%s%s' % (shared.title_from_stem(info['stem']), ' (%s)' % extra if extra else '')


def for_processor(files: Dict, machine: str) -> Dict:
    arm = machine.lower() in ('aarch64', 'arm64')
    pre = ARM64_SUB + os.sep
    return {rel: v for rel, v in files.items() if rel.startswith(pre) == arm}


def group(listings: Dict[str, Dict], have, labels: Optional[Dict[str, str]] = None) -> List[Dict]:
    """Items to tick.  listings: part -> {rel: (size, mtime)};  have(part, rel) -> local size or None.

    Each item: id, part, section, section_label, title, kind, size, to_copy, files, files_to_copy, auto.
      library        one item per book (.zim) on each shelf; the shelf's other small files (index, covers) are an
                     'auto' item that goes along when any book of that shelf is ticked
      filebrowser    one item per top folder (Music, Maps ...), and the loose files at the top
      recovery-kit   one item per top folder
      docker-images  one item: this server's programs (only the set this processor runs)
      speech         one item per top folder (voices, listening models ...)
    """
    labels = labels or {s.get('folder'): s.get('label') for s in shelves()}
    items: Dict[str, Dict] = {}

    def add(iid, part, section, section_label, title, kind, rel, size, mtime, auto=False):
        it = items.get(iid)
        if it is None:
            it = items[iid] = {'id': iid, 'part': part, 'section': section, 'section_label': section_label,
                               'title': title, 'kind': kind, 'size': 0, 'to_copy': 0, 'files': [],
                               'files_to_copy': 0, 'auto': auto}
        it['size'] += size
        it['files'].append([rel, size, mtime])
        if have(part, rel) != size:
            it['to_copy'] += size
            it['files_to_copy'] += 1

    for part, files in listings.items():
        for rel, (size, mtime) in sorted(files.items()):
            top, _, rest = rel.partition(os.sep)
            if part == 'library':
                shelf = top if rest else ''
                sec = 'library:%s' % (shelf or '_top')
                slabel = 'Library: %s' % (labels.get(shelf) or (shelf.replace('-', ' ').title() if shelf else 'other'))
                if rel.endswith('.zim'):
                    add('library:%s' % rel, part, sec, slabel, _book_title(os.path.basename(rel)), 'book', rel, size, mtime)
                else:
                    add('library:%s/_other' % (shelf or '_top'), part, sec, slabel, 'Index and cover files', 'extras',
                        rel, size, mtime, auto=True)
            elif part == 'filebrowser':
                if rest:
                    add('filebrowser:%s' % top, part, 'filebrowser', 'File Browser', top, 'folder', rel, size, mtime)
                else:
                    add('filebrowser:_files', part, 'filebrowser', 'File Browser', 'Loose files at the top', 'folder',
                        rel, size, mtime)
            elif part == 'recovery-kit':
                add('recovery-kit:%s' % (top if rest else '_files'), part, 'recovery', 'Recovery Kit',
                    top if rest else 'Loose files at the top', 'folder', rel, size, mtime)
            elif part == 'docker-images':
                add('docker-images:all', part, 'programs', "This server's programs", 'Programs (Docker images) for '
                    'this kind of computer: lets a station start with no internet', 'programs', rel, size, mtime)
            elif part == 'speech':
                add('speech:%s' % (top if rest else '_files'), part, 'speech', 'Translator voices and models',
                    top if rest else 'Loose files', 'voices', rel, size, mtime)
    # 17 Dec 2026: each station makes these for itself, for its own version (install folders, boot stick image,
    # the Recovery Kit's own index page), so a station that already has its own copy shows them as "not here" for
    # ever.  They are marked, and "Everything not here yet" leaves them out; they can still be ticked one by one.
    # A station with none of its own (a new one, no internet) gets them as usual: that is how it gets them.
    for it in items.values():
        if it['id'] in OWN_ITEMS and 0 < it['to_copy'] < it['size']:
            it['own'] = True
    return sorted(items.values(), key=lambda i: (section_rank(i['section']), i['title'].lower()))


OWN_ITEMS = ('recovery-kit:9-rebuild-this-server', 'recovery-kit:boot-sticks', 'recovery-kit:_files')
STICK_ITEMS = ('recovery-kit:9-rebuild-this-server', 'recovery-kit:boot-sticks')


def mark_own(items: List[Dict], other_version: str, other_sets: Dict, this_version: str, this_sets: Dict) -> None:
    """24 Dec 2026 (one-pass offline build).  Whether the install sticks (9-rebuild-this-server) and the boot stick
    images come along with "Everything not here yet".  Until today they were always left out once a station held part
    of them, and a station built from an install stick always does (the stick puts some in), so the Trailer never got
    them: a station built offline couldn't make sticks for the next one.  Now:
      - this station has its own complete set for its version: left out, as before (it makes its own);
      - the other station has a complete set for the SAME version: brought ("same version as this one");
      - the other station's set is for another version: offered, not ticked by "Everything", with a note;
      - the other station has no complete set: offered, not ticked, with a note (nothing half-made comes by itself).
    An older station (its hello says no version) keeps the old rule."""
    if not other_version:
        return
    mine = bool(this_sets) and all(this_sets.values())
    theirs = bool(other_sets) and any(other_sets.values())
    for it in items:
        if it['id'] not in OWN_ITEMS or not it['to_copy']:
            continue
        it.pop('own', None)
        if it['id'] not in STICK_ITEMS:                 # the Recovery Kit's own front page: each station makes its own
            it['own'], it['own_why'] = True, 'own'
        elif mine:
            it['own'], it['own_why'] = True, 'own'
        elif not theirs:
            it['own'], it['own_why'] = True, 'none'
        elif other_version != this_version:
            it['own'], it['own_why'] = True, 'version'
        else:
            it['own_why'] = 'same'
        it['other_version'] = other_version


def section_rank(section: str) -> Tuple[int, int, str]:
    if section in SECTION_ORDER:
        return (0, SECTION_ORDER.index(section), '')
    if section.startswith('library:'):
        shelf = section.split(':', 1)[1]
        return (1, SHELF_PRIORITY.index(shelf) if shelf in SHELF_PRIORITY else len(SHELF_PRIORITY), shelf)
    return (2, 0, section)


def default_picks(items: List[Dict], room: int) -> List[str]:
    """What starts ticked: nothing (6 Dec 2026).  The admin ticks what this station should copy; the room line and
    Copy button guard the size.  (Until then, everything that fitted started ticked.)"""
    return []


def chosen_files(items: List[Dict], ids) -> List[Tuple[str, str, int, int]]:
    """[(part, rel, size, mtime)] for the ticked items, plus each touched shelf's own small files."""
    ids = set(ids)
    sections = {i['section'] for i in items if i['id'] in ids}
    out = []
    for i in items:
        if i['id'] in ids or (i['auto'] and i['section'] in sections):
            out.extend((i['part'], rel, size, mtime) for rel, size, mtime in i['files'])
    return out


def selection_size(items: List[Dict], ids) -> int:
    ids = set(ids)
    sections = {i['section'] for i in items if i['id'] in ids}
    return sum(i['to_copy'] for i in items if i['id'] in ids or (i['auto'] and i['section'] in sections))
