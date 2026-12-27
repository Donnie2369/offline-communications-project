"""Recovery Kit helper: keeps download-ready copies of operating systems,
rescue tools, firmware, drivers, utilities, manuals and software mirrors, so
computers and networks can be rebuilt with no internet (2026-10-15).

It runs in its own container.  It reads ``manifest.json`` (plus an optional
``manifest-local.json`` in the state folder for site-specific items such as
exact router models), and for each item:

  1. finds the newest version at the maker's own download site;
  2. downloads it to a ``.part`` file (resuming if interrupted);
  3. checks it against the maker's checksum (or size, where that is all the
     maker gives) and refuses to keep anything that does not match;
  4. moves it into ``<kit>/<category>/<item>/<version>/`` and writes a
     ``SHA256SUMS`` there; keeps ``keep`` versions (default 2: the new one and
     one older) and removes older ones it made itself.

Items are checked every ``every_days`` (default 30).  The forms program shows
the status (``status.json``) on the Manager's Offline Resources tab and can ask
for "check now" by writing ``request.json``.  A disk reserve is always kept
free.

Pause, carry on and cancel (2026-10-16): the Manager writes ``control.json``
(``{"paused": true/false, "by": ...}``, kept until changed) and, to cancel
the item being downloaded, ``cancel.json`` (``{"item": <id>}``).  A pause
takes effect within a few seconds, between two pieces of a file; the part
already downloaded is kept and the file carries on from there.  Cancel
throws away the current item's part-file and leaves that item until its next
scheduled check (or "Check" on the card).  The kit's front page (``index.html``) is rebuilt after every change.

Nothing outside the kit folder is ever written, and nothing in it that the
helper did not make is ever removed.
"""

import hashlib
import html
import http.client
import json
import zipfile
import os
import plistlib
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional, Tuple

USER_AGENT = 'KJ6TTN-recovery-kit/1.0 (+offline shelter server)'
STATE_NAME = 'status.json'
REQUEST_NAME = 'request.json'
CONTROL_NAME = 'control.json'
CANCEL_NAME = 'cancel.json'
MARK_NAME = '.made-by-recovery-kit'
GB = 1000 ** 3
# 17 Nov 2026: the boot stick image for this server's own version, fetched through the project hub
BOOTSTICK_WANT = 'bootstick-want.json'          # written by the Manager: {"version": ..., "off": false}
BOOTSTICK_NOW = 'bootstick-now.json'            # the Manager's Get it now (or a new version): look at the image now
BOOTSTICK_HUB_DIR = os.environ.get('RECOVERY_HUB_DIR', '/app/submissions/manager/hub')
BOOTSTICK_DEFAULT_HUB = 'https://hub.hamradiocomms.org'
BOOTSTICK_FLOOR_GB = 10                          # keep at least this free after it (or 10% of the drive)
BOOTSTICK_KEYS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'release-keys.pub')


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(when: Optional[datetime] = None) -> str:
    return (when or utc_now()).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_stamp(text: str) -> Optional[datetime]:
    try:
        return datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def version_key(text: str) -> Tuple:
    """Sort key so 1.10 > 1.9 and 2026-10 > 2026-09; letters sort below numbers."""
    parts = re.split(r'(\d+)', str(text))
    key = []
    for p in parts:
        if not p:
            continue
        if p.isdigit():
            key.append((1, int(p), ''))
        elif p.strip('.-_~+'):
            key.append((0, 0, p.lower()))
    return tuple(key)


def safe_name(text: str) -> str:
    text = re.sub(r'[^A-Za-z0-9._+-]+', '_', str(text)).strip('._')
    return text[:120] or 'file'


RADIO_README = 'README - which program for my radio.txt'


def _chart_names(row: Dict, items: List[Dict]) -> List[Tuple[str, str]]:
    """(item id, item name) for each program the row points at, in the row's order; unknown ids are skipped."""
    by_id = {i['id']: i for i in items}
    return [(u, by_id[u]['name']) for u in row.get('use', []) if u in by_id]


def short_name(name: str) -> str:
    """A kit item's name without its bracketed note: "CHIRP (radio programming)" -> "CHIRP"."""
    return re.sub(r'\s*\([^)]*\)\s*$', '', name) or name


def _chirp_html(make: str, models: List[str]) -> str:
    return ('<div class="cmk" data-make="%s" style="margin:6px 0 8px 14px"><div class="about">CHIRP models: %s</div>'
            '<div style="font-size:.9em;line-height:1.7">%s</div></div>' % (
                html.escape(make.lower()), html.escape(make),
                ' '.join('<span class="cm" style="display:inline-block;background:#eef1f4;border-radius:4px;'
                         'padding:0 5px;margin:1px">%s</span>' % html.escape(mod) for mod in models)))


def radio_chart_html(chart: Dict, items: List[Dict]) -> str:
    """The "which program for my radio" section (2026-11-30): a search box, one fold-out per make with a card per
    model, CHIRP's own model list for that make, and every other make CHIRP supports at the end."""
    makes = chart.get('makes', [])
    chirp = chart.get('chirp') or {}
    out = ['<section id="radio-chart"><h2>Which program for my radio?</h2><p class="about">%s</p>'
           % html.escape(chart.get('intro', '')),
           '<p><input id="rc-q" type="search" placeholder="Type a model, e.g. UV-5R, D710, FT-891" '
           'style="font:inherit;width:100%;max-width:420px;padding:7px 10px;border:1px solid #b8c2cc;border-radius:8px">'
           ' <span id="rc-n" class="chk"></span></p><p id="rc-makes">']
    out.append(' &middot; '.join('<a href="#make-%d">%s</a>' % (n, html.escape(mk.get('short') or mk['make'])) for n, mk in enumerate(makes))
               + (' &middot; <a href="#make-chirp">All CHIRP makes</a>' if chirp else ''))
    out.append('</p>')
    shown = set()
    for n, mk in enumerate(makes):
        # One stacked card per model: a four-column table was unreadable on a phone.
        out.append('<details class="rc-make" id="make-%d" style="border-top:1px solid #e3e7ec;padding:6px 0">'
                   '<summary><b>%s</b></summary>' % (n, html.escape(mk['make'])))
        for row in mk.get('rows', []):
            links = ', '.join('<a href="#item-%s">%s</a>' % (html.escape(i), html.escape(short_name(name)))
                              for i, name in _chart_names(row, items))
            out.append('<div class="rc-row" style="margin:8px 0 8px 14px;padding:6px 10px;border-left:4px solid #9cc0e8">'
                       '<div class="name">%s</div><div>Program: %s</div>%s%s</div>' % (
                           html.escape(row['models']), html.escape(row['program']),
                           ('<div class="about">Cable: %s</div>' % html.escape(row['cable'])) if row.get('cable') else '',
                           ('<div class="about">Files: %s</div>' % links) if links else ''))
        if mk.get('chirp') and mk['chirp'] in chirp:
            out.append(_chirp_html(mk['chirp'], chirp[mk['chirp']]))
            shown.add(mk['chirp'])
        if mk.get('other'):
            out.append('<p class="about" style="margin-left:14px">%s</p>' % html.escape(mk['other']))
        out.append('</details>')
    rest = [k for k in chirp if k not in shown]
    if rest:
        out.append('<details class="rc-make" id="make-chirp" style="border-top:1px solid #e3e7ec;padding:6px 0">'
                   '<summary><b>Every other make CHIRP programs (%d makes)</b></summary><p class="about" '
                   'style="margin-left:14px">Open <a href="#item-chirp">CHIRP</a>, then Radio, Download From Radio, and '
                   'pick the make and model. %s</p>' % (len(rest), html.escape(chart.get('chirp_source', ''))))
        for k in rest:
            out.append(_chirp_html(k, chirp[k]))
        out.append('</details>')
    # Search, and a make picked from the list opens its fold-out.  Without script the fold-outs still work by hand.
    out.append("""<script>(function(){
var q=document.getElementById('rc-q'),n=document.getElementById('rc-n');
function norm(t){return t.toLowerCase().replace(/[^a-z0-9]/g,'');}
function run(){var w=norm(q.value),hits=0;
document.querySelectorAll('#radio-chart .rc-make').forEach(function(d){var any=false;
d.querySelectorAll('.rc-row').forEach(function(r){var ok=!w||norm(r.textContent).indexOf(w)>=0;r.style.display=ok?'':'none';if(ok&&w){any=true;hits++;}});
d.querySelectorAll('.cmk').forEach(function(c){var some=false;c.querySelectorAll('.cm').forEach(function(s){
var ok=!w||norm(s.textContent).indexOf(w)>=0;s.style.display=ok?'':'none';if(ok&&w){some=true;hits++;}});
c.style.display=(!w||some)?'':'none';if(some)any=true;});
if(w){d.open=any;d.style.display=any?'':'none';}else{d.style.display='';d.open=false;}});
n.textContent=w?(hits?hits+' found':'Not found: try fewer letters, or the model list inside CHIRP'):'';}
q.addEventListener('input',run);
document.querySelectorAll('#rc-makes a').forEach(function(a){a.addEventListener('click',function(){
var d=document.getElementById(a.hash.slice(1));if(d){d.open=true;}});});})();</script>""")
    out.append('</section>')
    return '\n'.join(out)


def radio_chart_text(chart: Dict, items: List[Dict]) -> str:
    """The chart as plain text (Windows line ends, so Notepad shows it properly).  Ctrl+F finds a model."""
    lines = ['WHICH PROGRAM FOR MY RADIO?', '', chart.get('intro', '').replace('Type your model in the search box, or find',
                                                                         'Press Ctrl+F to find your model, or find'),
             'Each program is in its own folder next to this file (drivers: 4-drivers-firmware).', '']
    for mk in chart.get('makes', []):
        lines += ['=' * 60, mk['make'].upper(), '=' * 60]
        for row in mk.get('rows', []):
            lines.append('* ' + row['models'])
            lines.append('    Program: ' + row['program'])
            if row.get('cable'):
                lines.append('    Cable:   ' + row['cable'])
            names = [short_name(name) for _, name in _chart_names(row, items)]
            if names:
                lines.append('    Folders: ' + '; '.join(names))
        if mk.get('other'):
            lines.append('  ' + mk['other'])
        lines.append('')
    chirp = chart.get('chirp') or {}
    if chirp:
        lines += ['=' * 60, 'EVERY RADIO CHIRP PROGRAMS, BY MAKE', '=' * 60, chart.get('chirp_source', ''), '']
        for k, models in chirp.items():
            lines.append(k + ': ' + ', '.join(models))
        lines.append('')
    lines.append('Made %s UTC from the Recovery Kit list.' % stamp().replace('T', ' ')[:16])
    return '\r\n'.join(lines) + '\r\n'


def human(n: Optional[float]) -> str:
    if n is None:
        return '?'
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1000 or unit == 'TB':
            return ('%d %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1000.0
    return '?'


class Problem(Exception):
    """An item could not be fetched or checked.  Shown on the Manager."""


class Hold(Exception):
    """Not enough disk space: stop and wait."""


class Paused(Exception):
    """Paused on the Manager: stop between two pieces, keep what has arrived."""


class Cancelled(Exception):
    """The item being downloaded was cancelled on the Manager."""


# --- configuration -------------------------------------------------------------

class Config:
    def __init__(self, env=None):
        env = os.environ if env is None else env
        self.kit = env.get('KIT_ROOT', '/kit')
        self.server = env.get('SERVER_ROOT', '/server')     # 12 Dec 2026: the station's own folder, read only
        self.state = env.get('RECOVERY_STATE_DIR', '/app/submissions/manager/recovery')
        self.manifest = env.get('RECOVERY_MANIFEST', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'manifest.json'))
        self.reserve_gb = float(env.get('RECOVERY_RESERVE_GB', '50'))
        self.reserve_pct = float(env.get('RECOVERY_RESERVE_PCT', '5'))
        self.tick = float(env.get('RECOVERY_TICK_SECONDS', '600'))
        self.max_rate = int(float(env.get('RECOVERY_MAX_MBPS', '0')) * 1000 * 1000 / 8)  # bytes/s, 0 = no limit
        self.docker_socket = env.get('RECOVERY_DOCKER_SOCKET', '/var/run/docker.sock')
        self.timeout = float(env.get('RECOVERY_TIMEOUT', '60'))
        self.debmirror = env.get('RECOVERY_DEBMIRROR', 'debmirror')
        self.keyrings = env.get('RECOVERY_KEYRINGS', '/usr/share/keyrings')


# --- HTTP ----------------------------------------------------------------------

def ascii_url(url: str) -> str:
    """An address with only plain characters (24 Nov 2026).  A maker's page linked a manual whose name has the
    Roman numeral \u2161 in it, and Python can only send plain characters, so the whole item failed.  Letters
    outside plain ASCII are percent-encoded (a non-ASCII host name becomes its IDNA form); an existing %xx is
    kept as it is, never encoded twice."""
    if all(ord(c) < 128 for c in url):
        return url
    parts = urllib.parse.urlsplit(url)
    netloc = parts.netloc
    if any(ord(c) >= 128 for c in netloc):
        user, at, host = netloc.rpartition('@')
        host, colon, port = host.partition(':')
        netloc = (user + at if at else '') + host.encode('idna').decode('ascii') + (colon + port if colon else '')
    path = urllib.parse.quote(parts.path, safe="/%:@!$&'()*+,;=-._~")
    query = urllib.parse.quote(parts.query, safe="=&%/:+,;@!$'()*-._~?")
    return urllib.parse.urlunsplit((parts.scheme, netloc, path, query, ''))


class Web:
    """Small HTTP client; replaced by a fake in the tests if needed."""

    def __init__(self, cfg: Config):
        self.cfg = cfg

    def open(self, url: str, headers: Optional[Dict] = None, method: str = 'GET'):
        req = urllib.request.Request(ascii_url(url), headers=dict({'User-Agent': USER_AGENT}, **(headers or {})),
                                     method=method)
        return urllib.request.urlopen(req, timeout=self.cfg.timeout)

    def text(self, url: str, limit: int = 50 * 1000 * 1000) -> str:
        with self.open(url) as resp:
            data = resp.read(limit + 1)
        if len(data) > limit:
            raise Problem('page too large: %s' % url)
        if url.endswith('.gz') or data[:2] == b'\x1f\x8b':
            import gzip
            data = gzip.decompress(data)
        return data.decode('utf-8', 'replace')

    def json(self, url: str):
        return json.loads(self.text(url))

    def size(self, url: str) -> Optional[int]:
        try:
            with self.open(url, method='HEAD') as resp:
                value = resp.headers.get('Content-Length')
                return int(value) if value else None
        except (urllib.error.URLError, OSError, ValueError):
            return None


LINK_RE = re.compile(r'''href\s*=\s*["']([^"'#?]+)(?:\?[^"']*)?["']''', re.I)


LINK_Q_RE = re.compile(r'''href\s*=\s*["']([^"'#]+)["']''', re.I)


def links(base: str, page: str, keep_query: bool = False) -> List[str]:
    """Links on a page.  Normally without their ?query; ``keep_query`` keeps it, for sites whose pages
    differ only by it (Alinco's download-article/?post_id=..., 2026-10-21)."""
    found = []
    for href in (LINK_Q_RE if keep_query else LINK_RE).findall(page):
        found.append(urllib.parse.urljoin(base, html.unescape(href)))
    return found


def parse_sums_all(text: str) -> Tuple[Dict[str, Tuple[str, str]], Dict[str, Tuple[str, str]]]:
    """``(by_name, by_path)`` from checksum files in the usual layouts: ``hash  name``, ``hash *name``,
    ``SHA256 (name) = hash`` (BSD), and PGP-signed versions of those.  ``by_path`` keeps folders
    (``w64/putty.exe``); ``by_name`` drops them, and leaves out a name listed twice with different hashes
    (PuTTY lists w32/, w64/ and wa64/putty.exe in one file, 2026-10-21) so the wrong one is never picked."""
    by_name, by_path, clash = {}, {}, set()

    def add(path, algo, h):
        path = path.strip().lstrip('*').lstrip('./') if path.startswith('./') else path.strip().lstrip('*')
        by_path[path] = (algo, h)
        name = os.path.basename(path)
        if name in by_name and by_name[name] != (algo, h):
            clash.add(name)
        by_name[name] = (algo, h)
    for line in text.splitlines():
        line = line.strip()
        m = re.match(r'^(SHA256|SHA512|SHA1|MD5)\s*\((.+)\)\s*=\s*([0-9a-fA-F]+)$', line)
        if m:
            add(m.group(2), m.group(1).lower(), m.group(3).lower())
            continue
        m = re.match(r'^([0-9a-fA-F]{32,128})\s+[ *]?(.+?)\s*$', line)
        if m:
            h = m.group(1).lower()
            algo = {32: 'md5', 40: 'sha1', 64: 'sha256', 128: 'sha512'}.get(len(h))
            if algo:
                add(m.group(2), algo, h)
    for name in clash:
        del by_name[name]
    return by_name, by_path


def parse_sums(text: str) -> Dict[str, Tuple[str, str]]:
    """``name -> (algorithm, hex)``; see parse_sums_all."""
    return parse_sums_all(text)[0]


# --- what to fetch -------------------------------------------------------------
#
# Each "finder" returns (version, [files]); each file is a dict with url, name,
# and optionally algo+hash (from the maker), size (from the maker) and
# check ("maker sha256", "maker md5", "size only", "none").

def _pick(cands: Iterable[Tuple[str, str]], prefer_stable: bool = True) -> Tuple[str, str]:
    cands = list(cands)
    if prefer_stable:
        stable = [c for c in cands if not re.search(r'(alpha|beta|rc\d*|pre|dev|test)', c[0], re.I)]
        cands = stable or cands
    if not cands:
        raise Problem('no version found')
    return max(cands, key=lambda c: version_key(c[0]))


class Finder:
    def __init__(self, web: Web, cfg: Config, log: Optional[Callable[[str], None]] = None):
        self.web = web
        self.cfg = cfg
        self.log = log or (lambda text: None)       # 24 Nov 2026: the helper's log, for robots.txt answers

    # ---- generic helpers

    def _attach_sums(self, files: List[Dict], sums_url: Optional[str]) -> None:
        if not sums_url:
            return
        try:
            sums, by_path = parse_sums_all(self.web.text(sums_url))
        except (urllib.error.URLError, OSError, Problem) as e:
            raise Problem('could not read the checksum file %s: %s' % (sums_url, e))
        base = sums_url.rsplit('/', 1)[0] + '/'
        for f in files:
            if f.get('hash'):
                continue
            # by its path beside the checksum file first (w64/putty.exe), then by name
            rel = urllib.parse.unquote(f['url'][len(base):]) if f['url'].startswith(base) else ''
            entry = by_path.get(rel) or sums.get(f['name'])
            if entry:
                f['algo'], f['hash'] = entry
                f['check'] = 'maker ' + entry[0]

    def _sidecar(self, files: List[Dict], suffix: str) -> None:
        for f in files:
            try:
                sums = parse_sums(self.web.text(f['url'] + suffix))
                entry = sums.get(f['name']) or (next(iter(sums.values())) if len(sums) == 1 else None)
                if not entry:
                    text = self.web.text(f['url'] + suffix).strip().split()
                    if text and re.fullmatch(r'[0-9a-fA-F]{64}', text[0]):
                        entry = ('sha256', text[0].lower())
                if entry:
                    f['algo'], f['hash'] = entry
                    f['check'] = 'maker ' + entry[0]
            except (urllib.error.URLError, OSError, Problem):
                pass

    # ---- methods

    def github(self, spec: Dict) -> Tuple[str, List[Dict]]:
        api = spec.get('api', 'https://api.github.com') + '/repos/%s/releases' % spec['repo']
        releases = self.web.json(api + '?per_page=20')
        releases = [r for r in releases if not r.get('draft') and (spec.get('prerelease') or not r.get('prerelease'))]
        if not releases:
            raise Problem('no releases on GitHub for %s' % spec['repo'])
        # 12 Dec 2026: newest first, and take the newest release that has our files.  The T2 kernel's makers
        # publish a second kind of release ("-xanmod1") beside the usual one; when that was the newest, we
        # reported "no matching files" instead of taking the usual release just below it.
        releases.sort(key=lambda r: (r.get('published_at') or '', version_key(r.get('tag_name', ''))), reverse=True)
        newest = releases[0].get('tag_name') or releases[0].get('name') or 'latest'
        for rel in releases:
            version = rel.get('tag_name') or rel.get('name') or 'latest'
            files, sums_asset = [], None
            for asset in rel.get('assets', []):
                name = asset.get('name', '')
                if spec.get('sums') and re.search(spec['sums'], name):
                    sums_asset = asset.get('browser_download_url')
                if any(re.search(p, name) for p in spec.get('assets', [])):
                    f = {'url': asset['browser_download_url'], 'name': name, 'size': asset.get('size')}
                    digest = asset.get('digest') or ''
                    if digest.startswith('sha256:'):
                        f.update(algo='sha256', hash=digest[7:].lower(), check='maker sha256 (GitHub)')
                    files.append(f)
            if spec.get('source_zip') and not files:
                files.append({'url': rel['zipball_url'], 'name': '%s-%s.zip' % (spec['repo'].replace('/', '-'), version)})
            if files:
                break
        if not files:
            raise Problem('no matching files in release %s' % newest)
        self._attach_sums(files, sums_asset)
        return version, files

    def index(self, spec: Dict) -> Tuple[str, List[Dict]]:
        """A directory listing or download page.  ``dir`` (optional) is a regex
        for version folders, newest chosen; ``files`` are regexes for file links
        in that folder (``{ver}`` is replaced by the version found)."""
        url = spec['url']
        version = spec.get('version', '')
        if spec.get('version_json'):
            data = self.web.json(spec['version_json'])
            for key in spec['version_key'].split('.'):
                data = data[key]
            version = str(data)
            url = url.replace('{ver}', version)
        if spec.get('version_text'):
            text = self.web.text(spec['version_text'])
            m = re.search(spec.get('version_re', r'([\d.]+)'), text)
            if not m:
                raise Problem('no version in %s' % spec['version_text'])
            version = m.group(1)
            url = url.replace('{ver}', version)
        if spec.get('dir'):
            page = self.web.text(url)
            cands = []
            for link in links(url, page):
                m = re.search(spec['dir'], link[len(url):] if link.startswith(url) else link)
                if m and link.startswith(url):
                    cands.append((m.group('ver') if 'ver' in m.groupdict() else m.group(1), link if link.endswith('/') else link + '/'))
            # 12 Dec 2026: Ubuntu makes the next version's folder (27.04) months before anything is in it.
            # Try the newest folder first and step down until one holds our files (at most 3).
            tried = []
            while True:
                version, vurl = _pick(cands, spec.get('stable', True))
                url = vurl
                if spec.get('subpath'):
                    url = urllib.parse.urljoin(url, spec['subpath'].replace('{ver}', version))
                tried.append(url)
                try:
                    version, files, found = self._index_files(spec, url, version)
                except Problem:
                    files, found = [], []
                if files or len(tried) >= 3:
                    break
                cands = [c for c in cands if c[1] != vurl]
                if not cands:
                    break
            if not files:
                raise Problem('no matching files at %s' % tried[0])
            return self._index_finish(spec, url, version, files, found)
        version, files, found = self._index_files(spec, url, version)
        if not files:
            raise Problem('no matching files at %s' % url)
        return self._index_finish(spec, url, version, files, found)

    def _index_files(self, spec: Dict, url: str, version: str):
        page = self.web.text(url)
        found = links(url, page)
        files = []
        for pattern in spec['files']:
            pattern = pattern.replace('{ver}', re.escape(version))
            # match on the real file name: %20 in a link is a space (Wireshark's Mac files, 2026-10-21)
            matches = [l for l in found
                       if re.search(pattern, urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(l).path)))]
            if spec.get('newest_file') and matches:
                # Several versions in one folder: take the newest by name.
                def file_ver(l):
                    base = urllib.parse.unquote(os.path.basename(l))
                    m = re.search(spec['newest_file'], base) or re.search(r'(\d+(?:[._-]\d+)+)', base)
                    return version_key(m.group(1)) if m else ()
                matches = [max(matches, key=file_ver)]
                m = re.search(spec['newest_file'], urllib.parse.unquote(os.path.basename(matches[0])))
                if m and not version:
                    version = m.group(1)
            for link in matches:
                name = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(link).path))
                if not any(f['name'] == name for f in files):
                    files.append({'url': link, 'name': name})
        return version, files, found

    def _index_finish(self, spec: Dict, url: str, version: str, files: List[Dict], found) -> Tuple[str, List[Dict]]:
        if not version:
            version = spec.get('fallback_version') or utc_now().strftime('%Y-%m')
        if spec.get('sums'):
            self._attach_sums(files, urllib.parse.urljoin(url, spec['sums'].replace('{ver}', version)))
        if spec.get('sums_re'):
            hit = [l for l in found if re.search(spec['sums_re'], os.path.basename(urllib.parse.urlparse(l).path))]
            if hit:
                self._attach_sums(files, hit[0])
        if spec.get('sidecar'):
            self._sidecar(files, spec['sidecar'])
        return version, files

    def crawl(self, spec: Dict) -> Tuple[str, List[Dict]]:
        """Manual library (2026-10-19): every file a maker's own pages link to (PDF manuals), found by
        following links only under ``follow_prefix`` up to ``depth`` pages deep from ``start``; files must
        match ``file_re`` and start with one of ``file_prefix`` (defaults to the follow prefixes).  Obeys
        robots.txt, waits between pages, and stops at ``max_pages`` / ``max_files``.  The version is a
        fingerprint of the file list, so nothing is downloaded again until the list changes."""
        import hashlib as _h
        import urllib.robotparser as _rp
        follow = spec.get('follow_prefix') or spec['start']
        fprefix = spec.get('file_prefix') or follow
        file_re = re.compile(spec.get('file_re', r'\.pdf$'), re.I)
        depth_max = int(spec.get('depth', 1))
        max_pages, max_files = int(spec.get('max_pages', 300)), int(spec.get('max_files', 3000))
        pause = float(spec.get('pause', 0.7))
        robots: Dict[str, object] = {}

        refused: Dict[str, str] = {}        # host -> why the site refused us (24 Nov 2026)

        def allowed(url: str) -> bool:
            parts = urllib.parse.urlsplit(url)
            host = '%s://%s' % (parts.scheme, parts.netloc)
            if host not in robots:
                rp = _rp.RobotFileParser()
                try:
                    rp.parse(self.web.text(host + '/robots.txt', limit=500000).splitlines())
                except urllib.error.HTTPError as e:
                    if e.code in (404, 410):
                        rp = None               # no robots.txt: allowed
                    elif 400 <= e.code < 500:
                        # 24 Nov 2026: the site answers even robots.txt with a refusal (Miklor: 465, its
                        # protection against automatic downloaders).  Respect it: nothing is fetched there.
                        refused[host] = 'code %d' % e.code
                        self.log('%s: robots.txt answered %d: the site refuses automatic downloads, nothing '
                                 'fetched there' % (parts.netloc, e.code))
                        rp = False
                    else:
                        self.log('%s: robots.txt could not be read (%d); carrying on' % (parts.netloc, e.code))
                        rp = None
                except Exception as e:
                    self.log('%s: robots.txt could not be read (%s); carrying on' % (parts.netloc, e))
                    rp = None
                robots[host] = rp
            rp = robots[host]
            if rp is False:
                return False
            return rp is None or rp.can_fetch(USER_AGENT, url)

        first_error: Dict[str, str] = {}

        seen, files, queue, pages = set(), {}, [(u, 0) for u in spec['start']], 0
        while queue and pages < max_pages and len(files) < max_files:
            url, depth = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            if not allowed(url):
                continue
            try:
                page = self.web.text(url, limit=5 * 1000 * 1000)
            except urllib.error.HTTPError as e:
                first_error.setdefault(url, 'code %d' % e.code)
                continue
            except Exception as e:
                first_error.setdefault(url, str(getattr(e, 'reason', '') or e)[:200])
                continue
            pages += 1
            for link in links(url, page, bool(spec.get('keep_query'))):
                link = link.split('#')[0]
                path = urllib.parse.urlsplit(link).path
                if file_re.search(path) and any(link.startswith(p) for p in fprefix):
                    files.setdefault(link, None)
                elif depth < depth_max and any(link.startswith(p) for p in follow) and link not in seen \
                        and not re.search(r'\.(zip|exe|jpg|jpeg|png|gif|mp4|msi|dmg)$', path, re.I):
                    queue.append((link, depth + 1))
            time.sleep(pause)
        if not files and not pages:
            # 24 Nov 2026: say why the maker's page could not be opened, never "the website changed".
            start_host = '%s://%s' % urllib.parse.urlsplit(spec['start'][0])[:2]
            if start_host in refused:
                raise Problem("the maker's site doesn't allow automatic downloads (%s): %s"
                              % (refused[start_host], spec['start'][0]))
            why = first_error.get(spec['start'][0]) or next(iter(first_error.values()), 'no answer')
            m = re.match(r'code (\d+)$', why)
            if m and 400 <= int(m.group(1)) < 500 and int(m.group(1)) not in (404, 410):
                raise Problem("the maker's site doesn't allow automatic downloads (%s): %s" % (why, spec['start'][0]))
            raise Problem("couldn't open the maker's page (%s): %s" % (why, spec['start'][0]))
        if not files:
            raise Problem('no files found from %s (%d pages read)' % (spec['start'][0], pages))
        out, names = [], set()
        for link in sorted(files)[:max_files]:
            if not allowed(link):
                continue
            base = urllib.parse.unquote(os.path.basename(urllib.parse.urlsplit(link).path)) or 'file.pdf'
            base = re.sub(r'[^A-Za-z0-9._ ()+-]', '_', base)[:120]
            if base.lower() in names:
                stem, ext = os.path.splitext(base)
                base = '%s-%s%s' % (stem, _h.sha1(link.encode()).hexdigest()[:6], ext)
            names.add(base.lower())
            out.append({'url': link, 'name': base, 'optional': True})
        version = 'list-' + _h.sha1('\n'.join(f['url'] for f in out).encode()).hexdigest()[:10]
        return version, out

    def fixed(self, spec: Dict) -> Tuple[str, List[Dict]]:
        version = spec.get('version') or utc_now().strftime('%Y-%m')
        if spec.get('version_text'):
            m = re.search(spec.get('version_re', r'([\d.]+)'), self.web.text(spec['version_text']))
            if not m:
                raise Problem('no version in %s' % spec['version_text'])
            version = m.group(1)
        files = []
        save_as = spec.get('save_as') or []
        for i, url in enumerate(spec['urls']):
            url = url.replace('{ver}', version)
            # An address ending in "/" has no file name (the AREDN PDF, 2026-10-21): use save_as, or a safe default.
            name = (save_as[i] if i < len(save_as) else '') or \
                urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(url).path)) or 'download'
            files.append({'url': url, 'name': name})
        for url in spec.get('optional_urls', []):
            url = url.replace('{ver}', version)
            files.append({'url': url, 'name': urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(url).path)),
                          'optional': True})
        if spec.get('sums'):
            self._attach_sums(files, spec['sums'].replace('{ver}', version))
        if spec.get('sidecar'):
            self._sidecar(files, spec['sidecar'])
        return version, files

    def sourceforge(self, spec: Dict) -> Tuple[str, List[Dict]]:
        """A SourceForge project's files, via its RSS feed (newest first), which
        also gives each file's MD5."""
        feed = self.web.text('https://sourceforge.net/projects/%s/rss?path=%s' % (
            spec['project'], urllib.parse.quote(spec.get('path', '/'))))
        items = re.findall(r'<item>(.*?)</item>', feed, re.S)
        files, version = [], ''
        for pattern in spec['files']:
            best = None
            for item in items:
                title = re.search(r'<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>', item, re.S)
                link = re.search(r'<link>(.*?)</link>', item, re.S)
                md5 = re.search(r'<media:hash algo="md5">([0-9a-f]{32})</media:hash>', item)
                size = re.search(r'filesize="(\d+)"', item)
                if not title or not link:
                    continue
                path = title.group(1).strip()
                name = os.path.basename(path)
                m = re.search(pattern, name)
                if not m:
                    continue
                ver = m.group('ver') if 'ver' in m.groupdict() else (m.group(1) if m.groups() else '')
                cand = (version_key(ver), name, link.group(1).strip(), md5, size, ver)
                if best is None or cand[0] > best[0]:
                    best = cand
            if best:
                _k, name, link, md5, size, ver = best
                f = {'url': link, 'name': name}
                if md5:
                    f.update(algo='md5', hash=md5.group(1), check='maker md5')
                if size:
                    f['size'] = int(size.group(1))
                files.append(f)
                version = version or ver
        if not files:
            raise Problem('nothing matching on SourceForge project %s' % spec['project'])
        return version or utc_now().strftime('%Y-%m'), files

    def alpine(self, spec: Dict) -> Tuple[str, List[Dict]]:
        base = spec['url']
        text = self.web.text(base + 'latest-releases.yaml')
        files, version = [], ''
        for block in re.split(r'\n-\s+', '\n' + text):
            flavor = re.search(r'flavor:\s*(\S+)', block)
            if not flavor or flavor.group(1) not in spec['flavors']:
                continue
            iso = re.search(r'^\s*iso:\s*(\S+)', block, re.M)
            sha = re.search(r'sha256:\s*([0-9a-f]{64})', block)
            ver = re.search(r'^\s*version:\s*(\S+)', block, re.M)
            if iso:
                name = iso.group(1)
                f = {'url': base + name, 'name': name}
                if sha:
                    f.update(algo='sha256', hash=sha.group(1), check='maker sha256')
                files.append(f)
                version = version or (ver.group(1) if ver else '')
        if not files:
            raise Problem('no Alpine images found')
        return version, files

    def mozilla(self, spec: Dict) -> Tuple[str, List[Dict]]:
        versions = self.web.json(spec['versions'])
        version = versions[spec['key']]
        base = spec['base'].replace('{ver}', version)
        files = [{'url': base + urllib.parse.quote(p.replace('{ver}', version)),
                  'name': os.path.basename(p.replace('{ver}', version))}
                 for p in spec['paths']]
        sums = parse_sums_paths(self.web.text(base + 'SHA256SUMS'))
        for f, p in zip(files, spec['paths']):
            entry = sums.get(p.replace('{ver}', version))
            if entry:
                f.update(algo='sha256', hash=entry, check='maker sha256')
        return version, files

    def ui(self, spec: Dict) -> Tuple[str, List[Dict]]:
        """Ubiquiti's firmware service: one query per filter set."""
        files, version = [], ''
        for query in spec['queries']:
            url = 'https://fw-update.ui.com/api/firmware-latest?' + '&'.join(
                'filter=eq~~%s~~%s' % (k, urllib.parse.quote(str(v))) for k, v in query.items())
            data = self.web.json(url)
            for fw in (data.get('_embedded') or {}).get('firmware', []):
                href = ((fw.get('_links') or {}).get('data') or {}).get('href')
                if not href:
                    continue
                name = '%s_%s_%s' % (query.get('platform', 'any'), fw.get('version', ''), os.path.basename(urllib.parse.urlparse(href).path))
                f = {'url': href, 'name': safe_name(name), 'size': fw.get('file_size')}
                if fw.get('sha256_checksum'):
                    f.update(algo='sha256', hash=fw['sha256_checksum'].lower(), check='maker sha256')
                files.append(f)
                version = version or str(fw.get('version', ''))
        if not files:
            raise Problem('Ubiquiti gave no files for these queries')
        return version or utc_now().strftime('%Y-%m'), files

    def macos(self, spec: Dict) -> Tuple[str, List[Dict]]:
        """Full macOS installers (InstallAssistant.pkg) from Apple's public
        software-update catalogue: the newest of each of the latest
        ``majors`` versions."""
        cat, errors = None, []
        for url in spec.get('catalogs') or [spec['catalog']]:
            try:
                cat = plistlib.loads(self.web.text(url, limit=200 * 1000 * 1000).encode('utf-8'))
                break
            except Exception as e:     # try the next catalogue
                errors.append('%s: %s' % (url, e))
        if cat is None:
            raise Problem('no Apple catalogue could be read: ' + '; '.join(errors)[:300])
        found = {}
        for pid, prod in (cat.get('Products') or {}).items():
            meta = prod.get('ExtendedMetaInfo') or {}
            if 'InstallAssistantPackageIdentifiers' not in meta:
                continue
            pkg = next((p for p in prod.get('Packages', []) if str(p.get('URL', '')).endswith('InstallAssistant.pkg')), None)
            dist_url = (prod.get('Distributions') or {}).get('English') or (prod.get('Distributions') or {}).get('en')
            if not pkg or not dist_url:
                continue
            try:
                dist = self.web.text(dist_url)
            except (urllib.error.URLError, OSError):
                continue
            ver = re.search(r'<key>VERSION</key>\s*<string>([\d.]+)</string>', dist)
            build = re.search(r'<key>BUILD</key>\s*<string>(\w+)</string>', dist)
            title = re.search(r'<title>(.*?)</title>', dist, re.S)
            if not ver:
                continue
            v = ver.group(1)
            major = v.split('.')[0]
            name = '%s %s (%s)' % ((title.group(1).strip() if title else 'macOS'), v, build.group(1) if build else pid)
            cand = (version_key(v), {'url': pkg['URL'], 'name': safe_name(name) + '_InstallAssistant.pkg',
                                     'size': pkg.get('Size'), 'check': 'size only'})
            if major not in found or cand[0] > found[major][0]:
                found[major] = cand
        majors = sorted(found, key=lambda m: version_key(m), reverse=True)[:int(spec.get('majors', 3))]
        if not majors:
            raise Problem('no macOS installers in the catalogue')
        files = [found[m][1] for m in majors]
        return 'macOS-' + '-'.join(majors), files


def _github_asset_link(url) -> bool:
    """17 Nov 2026: the boot stick image is only ever downloaded from GitHub's own release-asset hosts."""
    try:
        u = urllib.parse.urlparse(str(url or ''))
    except ValueError:
        return False
    host = (u.hostname or '').lower()
    return u.scheme == 'https' and (host == 'github.com' or host.endswith('.githubusercontent.com'))


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def parse_sums_paths(text: str) -> Dict[str, str]:
    """``path -> sha256`` for Mozilla-style SHA256SUMS (paths with folders)."""
    out = {}
    for line in text.splitlines():
        m = re.match(r'^([0-9a-f]{64})\s+[ *]?(.+)$', line.strip())
        if m:
            out[m.group(2).lstrip('./')] = m.group(1)
    return out


# --- the helper ----------------------------------------------------------------

class Helper:
    def __init__(self, cfg: Optional[Config] = None, web: Optional[Web] = None,
                 sleep: Callable[[float], None] = time.sleep, disk=shutil.disk_usage):
        self.cfg = cfg or Config()
        self.web = web or Web(self.cfg)
        self.find = Finder(self.web, self.cfg, log=lambda text: self.log(text))
        self.sleep = sleep
        self.disk = disk
        os.makedirs(self.cfg.state, exist_ok=True)
        os.makedirs(self.cfg.kit, exist_ok=True)
        self.status = self._load_status()
        self.lock = threading.RLock()
        self.mirror_thread: Optional[threading.Thread] = None
        self._pending: Optional[Dict] = None
        self._control_cache = (0.0, {})
        self._current_part: Optional[str] = None

    # ---- pause and cancel (2026-10-16)

    def _read_json(self, name: str) -> Dict:
        try:
            with open(os.path.join(self.cfg.state, name), encoding='utf-8') as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def control(self, fresh: bool = False) -> Dict:
        at, data = self._control_cache
        if fresh or time.monotonic() - at > 3:
            data = self._read_json(CONTROL_NAME)
            self._control_cache = (time.monotonic(), data)
        return data

    def paused(self, fresh: bool = False) -> bool:
        return bool(self.control(fresh).get('paused'))

    def checkpoint(self, item_id: Optional[str] = None) -> None:
        """Called between pieces of work: stop here if paused or cancelled."""
        if self.paused():
            raise Paused('paused on the Manager')
        if item_id:
            cancel = self._read_json(CANCEL_NAME)
            if cancel.get('item') in (item_id, '*'):
                try:
                    os.remove(os.path.join(self.cfg.state, CANCEL_NAME))
                except OSError:
                    pass
                raise Cancelled('cancelled on the Manager%s' % ((' by %s' % cancel['by']) if cancel.get('by') else ''))

    # ---- manifest and status

    def manifest(self) -> Dict:
        with open(self.cfg.manifest, encoding='utf-8') as f:
            data = json.load(f)
        local = os.path.join(self.cfg.state, 'manifest-local.json')
        if os.path.exists(local):
            try:
                with open(local, encoding='utf-8') as f:
                    extra = json.load(f)
                data['items'] = data.get('items', []) + extra.get('items', [])
            except (OSError, ValueError) as e:
                self.log('manifest-local.json could not be read: %s' % e)
        return data

    def _load_status(self) -> Dict:
        try:
            with open(os.path.join(self.cfg.state, STATE_NAME), encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault('items', {})
                data.setdefault('log', [])
                return data
        except (OSError, ValueError):
            pass
        return {'items': {}, 'log': []}

    def save_status(self) -> None:
        with self.lock:
            self.status['updated'] = stamp()
            self.status['disk'] = self.disk_info()
            path = os.path.join(self.cfg.state, STATE_NAME)
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.status, f, indent=1)
            os.replace(tmp, path)

    def log(self, text: str) -> None:
        with self.lock:
            line = '%s %s' % (stamp(), text)
            print(line, flush=True)
            self.status.setdefault('log', []).append(line)
            self.status['log'] = self.status['log'][-80:]

    def item_state(self, item_id: str) -> Dict:
        return self.status['items'].setdefault(item_id, {})

    # ---- disk

    def reserve(self) -> int:
        total = self.disk(self.cfg.kit).total
        return int(max(self.cfg.reserve_gb * GB, total * self.cfg.reserve_pct / 100.0))

    def disk_info(self) -> Dict:
        try:
            d = self.disk(self.cfg.kit)
            return {'total': d.total, 'free': d.free, 'reserve': self.reserve(), 'kit': self.kit_bytes()}
        except OSError:
            return {}

    def kit_bytes(self) -> int:
        total = 0
        for root, _dirs, files in os.walk(self.cfg.kit):
            for name in files:
                try:
                    total += os.path.getsize(os.path.join(root, name))
                except OSError:
                    pass
        return total

    def room_for(self, size: Optional[int], reserve: Optional[int] = None) -> None:
        free = self.disk(self.cfg.kit).free
        keep = self.reserve() if reserve is None else reserve
        need = (size or 0) + keep
        if free < need:
            raise Hold('not enough room: %s free, %s needed (%s kept in reserve)' % (
                human(free), human(need), human(keep)))

    # ---- downloading

    def fetch(self, f: Dict, dest_dir: str, reserve: Optional[int] = None) -> Dict:
        """Download one file into ``dest_dir`` and check it.  Returns the file record."""
        if not f.get('name') or f['name'] in ('.', '..') or '/' in f['name']:
            raise Problem('no usable file name for %s (the download list needs a save_as name)' % f.get('url'))
        os.makedirs(dest_dir, exist_ok=True)
        stray = os.path.join(dest_dir, '.part')      # left by the nameless download before 2026-10-21
        if os.path.isfile(stray):
            os.remove(stray)
        final = os.path.join(dest_dir, f['name'])
        part = final + '.part'
        size = f.get('size') or self.web.size(f['url'])
        self.room_for(max(0, (size or 0) - (os.path.getsize(part) if os.path.exists(part) else 0)), reserve)
        algo = f.get('algo') or 'sha256'
        hashes = {'sha256': hashlib.sha256()}
        if algo != 'sha256':
            hashes[algo] = hashlib.new(algo)
        start = 0
        if os.path.exists(part) and size and os.path.getsize(part) > size:
            os.remove(part)                 # longer than the file itself (re-published smaller): start again
        if os.path.exists(part):
            start = os.path.getsize(part)
            with open(part, 'rb') as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b''):
                    for h in hashes.values():
                        h.update(chunk)
        headers = {'Range': 'bytes=%d-' % start} if start else {}
        try:
            resp = self.web.open(f['url'], headers=headers)
        except urllib.error.HTTPError as e:
            if e.code == 416 and start:
                resp = None
            else:
                raise Problem('download failed (%s): %s' % (e.code, f['url']))
        except (urllib.error.URLError, OSError) as e:
            raise Problem('download failed: %s (%s)' % (f['url'], e))
        if resp is not None:
            with resp:
                if start and getattr(resp, 'status', 200) != 206:
                    # The server ignored the resume; start again.
                    start = 0
                    hashes = {k: hashlib.new(k) for k in hashes}
                mode = 'ab' if start else 'wb'
                began, got = time.monotonic(), 0
                last_check = got
                self._current_part = part
                # 24 Nov 2026: the file being fetched, for the Manager's progress line (bar, numbers, speed,
                # time left, last activity).  Saved at most every 5 seconds.
                total = size
                if not total:
                    try:
                        total = int(resp.headers.get('Content-Length') or 0) + start
                    except (AttributeError, TypeError, ValueError):
                        total = 0
                now = time.time()
                self.status['fetching'] = {'item': self.status.get('running'), 'name': f['name'], 'done': start,
                                           'total': int(total or 0), 'started_at': int(now), 'changed_at': int(now)}
                last_save = 0.0
                with open(part, mode) as out:
                    while True:
                        self.checkpoint(self.status.get('running'))
                        chunk = resp.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                        for h in hashes.values():
                            h.update(chunk)
                        got += len(chunk)
                        fx = self.status.get('fetching') or {}
                        fx.update(done=start + got, changed_at=int(time.time()))
                        if time.monotonic() - last_save >= 5:
                            last_save = time.monotonic()
                            try:
                                self.save_status()
                            except OSError:
                                pass
                        if got - last_check > 512 * 1000 * 1000:
                            last_check = got
                            self.room_for(0, reserve)
                        if self.cfg.max_rate:
                            ahead = got / self.cfg.max_rate - (time.monotonic() - began)
                            if ahead > 0:
                                self.sleep(ahead)
        self._current_part = None
        self.status.pop('fetching', None)
        actual = os.path.getsize(part)
        if size and actual != size:
            raise Problem('%s: size %d, expected %d (kept the partial file to resume)' % (f['name'], actual, size))
        if f.get('hash'):
            got_hash = hashes[algo].hexdigest()
            if got_hash != f['hash']:
                os.remove(part)
                raise Problem('%s: %s does not match the maker\'s checksum; file thrown away' % (f['name'], algo))
            check = f.get('check') or ('maker ' + algo)
        elif f.get('check') == 'size only' and size:
            check = 'size only'
        else:
            check = 'none (maker gives no checksum)'
        os.replace(part, final)
        return {'name': f['name'], 'size': actual, 'sha256': hashes['sha256'].hexdigest(), 'check': check, 'url': f['url']}

    def item_dir(self, item: Dict) -> str:
        return os.path.join(self.cfg.kit, safe_name(item['category']), safe_name(item.get('folder') or item['name']))

    def write_sums(self, folder: str, records: List[Dict]) -> None:
        with open(os.path.join(folder, 'SHA256SUMS'), 'w', encoding='utf-8') as f:
            for r in records:
                f.write('%s  %s\n' % (r['sha256'], r['name']))
        with open(os.path.join(folder, MARK_NAME), 'w', encoding='utf-8') as f:
            json.dump({'made': stamp(), 'files': records}, f, indent=1)

    def prune(self, item: Dict, keep_version: str) -> List[str]:
        """Keep the ``keep`` newest version folders the helper made itself."""
        base = self.item_dir(item)
        keep = int(item.get('keep', 2))
        made = []
        for name in os.listdir(base) if os.path.isdir(base) else []:
            path = os.path.join(base, name)
            if os.path.isdir(path) and os.path.exists(os.path.join(path, MARK_NAME)):
                made.append((os.path.getmtime(os.path.join(path, MARK_NAME)), name))
        made.sort(reverse=True)
        removed = []
        for _when, name in made[keep:]:
            if name == safe_name(keep_version):
                continue
            shutil.rmtree(os.path.join(base, name), ignore_errors=True)
            removed.append(name)
        return removed

    # ---- one item

    def due(self, item: Dict, now: datetime) -> bool:
        st = self.status['items'].get(item['id']) or {}
        if item.get('method') == 'installkit':     # 12 Dec 2026: rebuilt whenever the station's version changes
            if self._server_version() and self._server_version() != st.get('version'):
                last = parse_stamp(st.get('checked_at', ''))
                if st.get('state') != 'failed' or last is None or now - last >= timedelta(hours=1):
                    return True
        if item.get('method') == 'bootstick':      # a new server version: look for its image at the next pass
            w = self._read_json(BOOTSTICK_WANT)
            last = parse_stamp(st.get('checked_at', ''))
            recent = last is not None and now - last < timedelta(hours=1)
            if w.get('version') and not w.get('off') and w.get('version') != st.get('version') \
                    and st.get('state') not in ('failed', 'cancelled') and not (st.get('state') == 'waiting' and recent):
                return True
        last = parse_stamp(st.get('checked_at', ''))
        if last is None:
            return True
        wait = timedelta(days=float(item.get('every_days', 30)))
        if st.get('state') == 'failed':
            wait = min(wait, timedelta(hours=float(item.get('retry_hours', 24))))
        return now - last >= wait

    def run_item(self, item: Dict) -> None:
        st = self.item_state(item['id'])
        st.update(name=item['name'], category=item['category'], about=item.get('about', ''),
                  method=item['method'], state='running', started_at=stamp())
        self.status['running'] = item['id']
        self.save_status()
        try:
            method = item['method']
            if method == 'manual':
                self.manual(item, st)
            elif method == 'mirror':
                self.mirror(item, st)
            elif method == 'debmirror':
                self.debmirror(item, st)
            elif method == 'docker_save':
                self.docker_save(item, st)
            elif method == 'local_zip':
                self.local_zip(item, st)
            elif method == 'bootstick':
                self.bootstick(item, st)
            elif method == 'installkit':
                self.installkit(item, st)
            else:
                finder = getattr(self.find, method, None)
                if finder is None:
                    raise Problem('unknown method %s' % method)
                version, files = finder(item)
                self.store(item, st, version, files)
            if st.get('state') == 'running':
                st['state'] = 'ok'
            st['error'] = ''
        except Hold as e:
            st['state'] = 'waiting'
            st['error'] = str(e)
            self.log('%s: %s' % (item['name'], e))
            raise
        except Paused:
            st['state'] = 'paused'
            st['error'] = ''
            st['note'] = 'paused; carries on from where it stopped'
            self.log('%s: paused' % item['name'])
            self._current_part = None
            st['started_at'] = st.get('started_at', '')
            self.status['running'] = None
            self.save_status()
            raise
        except Cancelled as e:
            st['state'] = 'cancelled'
            st['error'] = ''
            st['note'] = str(e)
            if self._current_part and os.path.exists(self._current_part):
                try:
                    os.remove(self._current_part)
                except OSError:
                    pass
            self._current_part = None
            self.log('%s: %s' % (item['name'], e))
        except Exception as e:      # one bad item must never stop the others
            st['state'] = 'failed'
            st['error'] = str(e) if isinstance(e, Problem) else '%s: %s' % (type(e).__name__, e)
            self.log('%s failed: %s' % (item['name'], st['error']))
            if not isinstance(e, (Problem, urllib.error.URLError, OSError)):
                traceback.print_exc()
        finally:
            if st.get('state') != 'paused':
                st['checked_at'] = stamp()
            self.status['running'] = None
            self.save_status()

    def store(self, item: Dict, st: Dict, version: str, files: List[Dict]) -> None:
        base = self.item_dir(item)
        vdir = os.path.join(base, safe_name(version))
        if st.get('version') == version and os.path.exists(os.path.join(vdir, MARK_NAME)):
            st['note'] = 'up to date'
            return
        records, skipped = [], 0
        for f in files:
            if not f.get('hash') and item.get('require_checksum'):
                raise Problem('%s: no checksum from the maker, and this item requires one' % f['name'])
            self.log('%s: downloading %s' % (item['name'], f['name']))
            try:
                records.append(self.fetch(f, vdir))
            except (Paused, Cancelled, Hold):
                raise
            except Exception as e:                       # 24 Nov 2026: any error, not only Problem
                if not f.get('optional'):
                    raise
                skipped += 1
                self.log('%s: skipped optional %s (%s)' % (item['name'], f['name'], e))
        if not records:
            raise Problem('nothing could be downloaded')
        self.write_sums(vdir, records)
        removed = self.prune(item, version)
        st.update(version=version, files=records, ok_at=stamp(), note='new version' + (
            '; removed older %s' % ', '.join(removed) if removed else '') + (
            '; %d file%s skipped (see the log)' % (skipped, '' if skipped == 1 else 's') if skipped else ''),
            bytes=sum(r['size'] for r in records), skipped=skipped)
        self.log('%s: %s in place (%s)' % (item['name'], version, human(st['bytes'])))

    # ---- the boot stick image (17 Nov 2026)

    def bootstick_floor(self) -> int:
        """Free space kept after the boot stick image: 10 GB or 10% of the drive, whichever is larger (not the
        kit's 50 GB reserve, so a 64 GB Raspberry Pi card can keep one too)."""
        total = self.disk(self.cfg.kit).total
        return int(max(BOOTSTICK_FLOOR_GB * GB, total * 0.10))

    def _hub_creds(self) -> Tuple[str, str, str]:
        try:
            with open(os.path.join(BOOTSTICK_HUB_DIR, 'state.json'), encoding='utf-8') as f:
                hub = json.load(f)
            with open(os.path.join(BOOTSTICK_HUB_DIR, 'station.key'), encoding='utf-8') as f:
                key = f.read().strip()
        except (OSError, ValueError):
            return '', '', ''
        if not isinstance(hub, dict) or not hub.get('station_id') or not key:
            return '', '', ''
        return str(hub.get('hub_url') or BOOTSTICK_DEFAULT_HUB).rstrip('/'), str(hub['station_id']), key

    def _verified_sums(self, folder: str) -> Dict[str, str]:  # noqa: C901
        """The image's fingerprint list, if the project owner's signature on it checks out; else Problem."""
        import release_verify
        with open(os.path.join(folder, 'SHA256SUMS'), 'rb') as fh:
            data = fh.read(1 << 20)
        with open(os.path.join(folder, 'SHA256SUMS.minisig'), encoding='utf-8') as fh:
            sig = fh.read(4096)
        why, _kid, _trusted = release_verify.verify_minisig(data, sig, release_verify.read_keys(BOOTSTICK_KEYS))
        if why:
            shutil.rmtree(folder, ignore_errors=True) if folder.startswith(self.cfg.state) else None
            raise Problem('the boot stick image is not signed by the project (%s); nothing was kept' % why)
        out = {}
        for line in data.decode('utf-8', 'replace').splitlines():
            m = re.match(r'^([0-9a-fA-F]{64})\s+\*?(\S+)$', line.strip())
            if m:
                out[os.path.basename(m.group(2))] = m.group(1).lower()
        return out

    def bootstick(self, item: Dict, st: Dict) -> None:
        """Keep the signed boot stick image for this server's own version in boot-sticks/<version>/, so the
        Manager's Make a boot stick works with no internet.  Asks the project hub for short-lived links (the hub
        holds the download rights), checks the owner's signature and every fingerprint, then unpacks it."""
        want = self._read_json(BOOTSTICK_WANT)
        version = str(want.get('version') or '')
        if want.get('off'):
            st.update(state='off', note='switched off on the Boot sticks card (slow or paid-by-the-gigabyte internet)')
            return
        if not re.match(r'^\d{4}\.\d{1,2}\.\d{1,4}(\.\d{1,3})?(-test)?$', version):
            st.update(state='waiting', note='waiting for the Manager to say this server\'s version')
            return
        dest = os.path.join(self.cfg.kit, 'boot-sticks', version)
        name = 'kj6ttn-bootstick-%s.img' % version
        img = os.path.join(dest, name)
        if os.path.isfile(img) and os.path.isfile(os.path.join(dest, 'SHA256SUMS')) \
                and os.path.isfile(os.path.join(dest, 'SHA256SUMS.minisig')):
            st.update(version=version, note='up to date (%s is here)' % version)
            return
        hub, station, key = self._hub_creds()
        # 26 Dec 2026: Stable and Field Test images need no join code
        hub = hub or BOOTSTICK_DEFAULT_HUB
        try:
            with self.web.open('%s/api/v1/bootstick?version=%s' % (hub, urllib.parse.quote(version)),
                               headers={'Authorization': 'Station %s:%s' % (station, key)} if station else {}) as r:
                ans = json.loads(r.read(64 * 1024).decode('utf-8') or '{}')
        except urllib.error.HTTPError as e:
            if e.code in (404, 502, 503):        # an older hub, or the hub can't reach GitHub just now
                st.update(state='waiting', note='the project hub does not offer the image right now (%s); tries again later'
                          % e.code)
                return
            if e.code == 401 and not station:
                st.update(state='waiting', note='this version\'s image needs a join code (R&D), so it was not fetched; join on '
                                                'the Hub card, or copy it in by hand (Boot sticks card)')
                return
            raise Problem('the hub said no (%s)' % e.code)
        except (urllib.error.URLError, OSError, ValueError) as e:
            st.update(state='waiting', note='no internet or no hub right now (%s); tries again later' % str(e)[:80])
            return
        if ans.get('none') or not ans.get('files'):
            st.update(state='waiting', note=ans.get('note') or 'no boot stick image for %s has been published yet' % version)
            return
        files = {f.get('name'): f for f in ans['files'] if isinstance(f, dict)}
        xz = files.get(name + '.xz')
        if not xz or 'SHA256SUMS' not in files or 'SHA256SUMS.minisig' not in files:
            raise Problem('the hub\'s answer is missing a file')
        size = int(xz.get('size') or 0)
        floor = self.bootstick_floor()
        free = self.disk(self.cfg.kit).free
        have = os.path.getsize(os.path.join(dest, name + '.xz.part')) if os.path.exists(os.path.join(dest, name + '.xz.part')) else 0
        need = (size - have) + int(size * 1.5)            # the download, then the unpacked image beside it
        if free - need < floor:
            st.update(state='waiting', note='not enough room: %s free, needs %s plus %s kept free; free up space '
                                            'or copy the image in from another station' % (human(free), human(need), human(floor)))
            return
        for f in (xz, files['SHA256SUMS'], files['SHA256SUMS.minisig']):
            if not _github_asset_link(f.get('url')):
                raise Problem('the hub gave a download address that is not GitHub\'s; nothing was downloaded')
        # The two small files are checked in the helper's own (private) folder first: nothing reaches the public
        # Recovery Kit folder until the project's signature on the fingerprint list checks out.
        stage = os.path.join(self.cfg.state, 'bootstick-stage')
        shutil.rmtree(stage, ignore_errors=True)
        os.makedirs(stage)
        for small in ('SHA256SUMS', 'SHA256SUMS.minisig'):
            self.fetch({'name': small, 'url': files[small]['url'], 'size': files[small].get('size')}, stage, floor)
        sums = self._verified_sums(stage)
        if name not in sums or name + '.xz' not in sums:
            shutil.rmtree(stage, ignore_errors=True)
            raise Problem('the signed fingerprint list does not cover %s' % name)
        os.makedirs(dest, exist_ok=True)
        xzpath = os.path.join(dest, name + '.xz')
        if not (os.path.isfile(xzpath) and _sha256_file(xzpath) == sums[name + '.xz']):
            self.log('%s: downloading %s' % (item['name'], name + '.xz'))
            self.fetch({'name': name + '.xz', 'url': xz['url'], 'size': size, 'hash': sums[name + '.xz'],
                        'algo': 'sha256', 'check': 'project signature'}, dest, floor)
        self.log('%s: unpacking %s' % (item['name'], name))
        import lzma
        h = hashlib.sha256()
        part = img + '.part'
        try:
            with lzma.open(xzpath, 'rb') as src, open(part, 'wb') as out:
                n = 0
                for chunk in iter(lambda: src.read(1 << 20), b''):
                    self.checkpoint(item['id'])
                    out.write(chunk)
                    h.update(chunk)
                    n += len(chunk)
                    if n % (256 << 20) < (1 << 20):
                        self.room_for(0, floor)
                out.flush()
                os.fsync(out.fileno())
            if h.hexdigest() != sums[name]:
                raise Problem('the unpacked image does not match its signed fingerprint; thrown away')
        except BaseException:
            try:                               # never leave an unchecked image in the public folder
                os.remove(part)
            except OSError:
                pass
            raise
        for small in ('SHA256SUMS', 'SHA256SUMS.minisig'):
            shutil.copyfile(os.path.join(stage, small), os.path.join(dest, small + '.tmp'))
            os.replace(os.path.join(dest, small + '.tmp'), os.path.join(dest, small))
        shutil.rmtree(stage, ignore_errors=True)
        os.replace(part, img)
        os.remove(xzpath)                      # the unpacked image is what the writer uses
        with open(os.path.join(dest, MARK_NAME), 'w', encoding='utf-8') as f:
            json.dump({'made': stamp(), 'files': [{'name': name, 'size': os.path.getsize(img), 'sha256': sums[name],
                                                   'check': 'project signature'}]}, f, indent=1)
        st.update(version=version, ok_at=stamp(), bytes=os.path.getsize(img),
                  note='%s ready: signature and fingerprint checked' % version)
        self.log('%s: %s ready (%s)' % (item['name'], version, human(os.path.getsize(img))))

    # ---- "Install a new server", made here from this station's own signed files (12 Dec 2026)

    def _server_version(self) -> str:
        try:
            with open(os.path.join(self.cfg.server, 'winlink_forms', 'VERSION'), encoding='utf-8') as f:
                return f.read().strip()[:40]
        except OSError:
            return ''

    def installkit(self, item: Dict, st: Dict) -> None:
        """Every station keeps "Install a new server" for its own version, so it can build another server with no
        internet (install sticks, a cable, Copy from another station).  Made only from files that match the
        station's signed file list; the list and its signature go in too.  Needs no internet."""
        import release_verify
        import tarfile
        root = self.cfg.server
        version = self._server_version()
        man = os.path.join(root, 'release', 'MANIFEST.txt')
        sig = man + '.minisig'
        if not version or not os.path.isfile(man) or not os.path.isfile(sig):
            st.update(state='manual', note='this station\'s files are not a signed release, so the folder is not made '
                                           'here (put it here by hand)')
            return
        dest = self.item_dir(item)
        if st.get('version') == version and os.path.isfile(os.path.join(dest, 'server-files.tar.gz')):
            st.update(note='up to date (%s)' % version)
            return
        with open(man, 'rb') as f:
            data = f.read()
        with open(sig, encoding='utf-8') as f:
            why, _kid, _trusted = release_verify.verify_minisig(data, f.read(4096), release_verify.read_keys(BOOTSTICK_KEYS))
        if why:
            raise Problem('this station\'s file list is not signed by the project (%s); the last good copy is kept' % why)
        listed = []
        for line in data.decode('utf-8', 'replace').splitlines():
            if line.startswith('#') or not line.strip():
                continue
            h, _, rel = line.partition('  ')
            if not release_verify.safe_name(rel) or rel.startswith('setup/packages/'):
                continue
            listed.append((h.lower(), rel))
        bad = [rel for h, rel in listed if not os.path.lexists(os.path.join(root, rel))
               or release_verify._hash(os.path.join(root, rel)) != h]
        if bad:
            raise Problem('%d of this station\'s files differ from its signed release (first: %s); the folder is not '
                          'made from them and the last good copy is kept' % (len(bad), bad[0]))
        stage = os.path.join(self.cfg.state, 'installkit-stage')
        shutil.rmtree(stage, ignore_errors=True)
        os.makedirs(stage)
        self.room_for(200 * 1024 * 1024)
        tgz = os.path.join(stage, 'server-files.tar.gz')
        prefix = 'offline-communications-project/'
        with tarfile.open(tgz, 'w:gz') as tar:
            for _h, rel in listed + [('', 'release/MANIFEST.txt'), ('', 'release/MANIFEST.txt.minisig')]:
                self.checkpoint(item['id'])
                tar.add(os.path.join(root, rel), arcname=prefix + rel, recursive=False)
        guide = os.path.join(root, 'docs', 'install-guide.html')
        if os.path.isfile(guide):
            shutil.copy(guide, os.path.join(stage, 'install-guide.html'))
        import importlib.util
        spec = importlib.util.spec_from_file_location('make_install_kit', os.path.join(root, 'setup', 'make-install-kit.py'))
        mk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mk)
        mk.write_station_texts(stage, time.strftime('%Y-%m-%d'))
        with open(os.path.join(stage, 'VERSION.txt'), 'w', encoding='utf-8') as f:
            f.write('%s\nMade on this station from its own signed files, %s.\n' % (version, stamp()))
        records = []
        for name in sorted(os.listdir(stage)):
            path = os.path.join(stage, name)
            records.append({'name': name, 'size': os.path.getsize(path), 'sha256': _sha256_file(path),
                            'check': 'made here from the signed release'})
        os.makedirs(dest, exist_ok=True)
        keep = {r['name'] for r in records} | {'SHA256SUMS', MARK_NAME}
        for name in os.listdir(dest):                 # what an older copy (or ADD-BY-HAND.txt) left behind
            if name not in keep and os.path.isfile(os.path.join(dest, name)):
                os.remove(os.path.join(dest, name))
        for r in records:
            # 12 Dec 2026 (go box): the helper's work folder and the kit can be on different drives, where a plain
            # rename fails ("Invalid cross-device link").  Copy beside the file, then swap it in.
            final = os.path.join(dest, r['name'])
            tmp = os.path.join(dest, '.' + r['name'] + '.new')
            shutil.copyfile(os.path.join(stage, r['name']), tmp)
            os.chmod(tmp, 0o644)
            os.replace(tmp, final)
        shutil.rmtree(stage, ignore_errors=True)
        self.write_sums(dest, records)
        st.update(state='ok', version=version, files=records, ok_at=stamp(), bytes=sum(r['size'] for r in records),
                  note='made here for %s from this station\'s signed files' % version)
        self.log('%s: made for %s (%d files listed)' % (item['name'], version, len(listed)))

    def manual(self, item: Dict, st: Dict) -> None:
        base = self.item_dir(item)
        os.makedirs(base, exist_ok=True)
        readme = os.path.join(base, 'ADD-BY-HAND.txt')
        with open(readme, 'w', encoding='utf-8') as f:
            f.write('%s\n\n%s\n\nWhere to get it: %s\n\nPut the files in this folder.  The kit lists '
                    'whatever is here.\n' % (item['name'], item.get('about', ''), item.get('where', '')))
        present = [n for n in os.listdir(base) if n != 'ADD-BY-HAND.txt' and not n.startswith('.')]
        st['files'] = [{'name': n, 'size': os.path.getsize(os.path.join(base, n)) if os.path.isfile(os.path.join(base, n)) else None}
                       for n in sorted(present)]
        st['state'] = 'ok' if present else 'manual'
        st['note'] = '%d file(s) added by hand' % len(present) if present else 'to be added by hand'

    # ---- a folder this server already has, zipped (2026-10-22: the Winlink forms library)

    def local_zip(self, item: Dict, st: Dict) -> None:
        """Zip a folder mounted read-only into the helper (``source``) as one file (``save_as``).

        The version is read from ``version_file`` in that folder when there is one; otherwise it is the date
        of the newest file.  A new zip is made only when the version changes."""
        src = item['source']
        if not os.path.isdir(src) or not any(os.scandir(src)):
            raise Problem('%s is empty or not mounted into the helper' % src)
        version = ''
        vf = item.get('version_file')
        if vf:
            try:
                with open(os.path.join(src, vf), encoding='utf-8', errors='ignore') as f:
                    version = ''.join(f.read().split())
            except OSError:
                version = ''
        newest = 0.0
        count = 0
        for root, _dirs, names in os.walk(src):
            for n in names:
                count += 1
                try:
                    newest = max(newest, os.path.getmtime(os.path.join(root, n)))
                except OSError:
                    pass
        if not version:
            version = time.strftime('%Y-%m-%d', time.gmtime(newest or time.time()))
        vdir = os.path.join(self.item_dir(item), safe_name(version))
        if st.get('version') == version and os.path.exists(os.path.join(vdir, MARK_NAME)):
            st['note'] = 'up to date'
            return
        os.makedirs(vdir, exist_ok=True)
        name = item.get('save_as') or (safe_name(item['name']) + '.zip')
        part = os.path.join(vdir, name + '.part')
        top = item.get('zip_folder') or os.path.basename(src.rstrip('/'))
        h = hashlib.sha256()
        with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED) as z:
            for root, _dirs, names in os.walk(src):
                for n in sorted(names):
                    full = os.path.join(root, n)
                    z.write(full, os.path.join(top, os.path.relpath(full, src)))
                self.checkpoint(item['id'])
        with open(part, 'rb') as f:
            for block in iter(lambda: f.read(1 << 20), b''):
                h.update(block)
        final = os.path.join(vdir, name)
        os.replace(part, final)
        record = {'name': name, 'size': os.path.getsize(final), 'sha256': h.hexdigest(),
                  'check': 'made on this server from its own copy (%d files)' % count, 'url': ''}
        self.write_sums(vdir, [record])
        removed = self.prune(item, version)
        st.update(version=version, files=[record], ok_at=stamp(), bytes=record['size'],
                  note='new copy' + ('; removed older %s' % ', '.join(removed) if removed else ''))
        self.log('%s: %s in place (%s)' % (item['name'], version, human(record['size'])))

    # ---- a whole site folder (AREDN)

    def mirror(self, item: Dict, st: Dict) -> None:
        root = item['url']
        dest = self.item_dir(item)
        include = re.compile(item.get('include', '.'))
        exclude = re.compile(item['exclude']) if item.get('exclude') else None
        max_files = int(item.get('max_files', 20000))
        todo, seen, files = [root], set(), []
        while todo:
            url = todo.pop()
            if url in seen:
                continue
            seen.add(url)
            try:
                page = self.web.text(url)
            except (urllib.error.URLError, OSError) as e:
                raise Problem('could not list %s: %s' % (url, e))
            for link in links(url, page):
                if not link.startswith(root) or link == url or len(link) <= len(url) and link.endswith('/'):
                    continue
                rel = link[len(root):]
                if exclude and exclude.search(rel):
                    continue
                if link.endswith('/'):
                    if link.startswith(url):
                        todo.append(link)
                elif include.search(rel):
                    files.append((link, rel))
            if len(files) > max_files:
                raise Problem('more than %d files under %s; check the include list' % (max_files, root))
        got = skipped = 0
        sums_by_dir: Dict[str, Dict] = {}
        for link, rel in sorted(set(files)):
            target_dir = os.path.join(dest, os.path.dirname(rel))
            name = os.path.basename(rel)
            final = os.path.join(target_dir, name)
            folder_url = link.rsplit('/', 1)[0] + '/'
            if folder_url not in sums_by_dir:
                sums_by_dir[folder_url] = {}
                for sname in item.get('sums_names', ['sha256sums', 'SHA256SUMS']):
                    try:
                        sums_by_dir[folder_url].update(parse_sums(self.web.text(folder_url + sname)))
                        break
                    except (urllib.error.URLError, OSError, Problem):
                        continue
            if os.path.exists(final):
                remote = self.web.size(link)
                if remote is None or remote == os.path.getsize(final):
                    skipped += 1
                    continue
            self.checkpoint(item['id'])
            f = {'url': link, 'name': name}
            entry = sums_by_dir[folder_url].get(name)
            if entry:
                f['algo'], f['hash'] = entry
            self.fetch(f, target_dir)
            got += 1
        os.makedirs(dest, exist_ok=True)
        with open(os.path.join(dest, MARK_NAME), 'w', encoding='utf-8') as fh:
            json.dump({'made': stamp(), 'source': root}, fh)
        st.update(version=stamp()[:10], note='%d new, %d already here, %d in all' % (got, skipped, got + skipped),
                  files_count=got + skipped, ok_at=stamp())
        st['bytes'] = sum(os.path.getsize(os.path.join(r, n)) for r, _d, ns in os.walk(dest) for n in ns)
        self.log('%s: %s' % (item['name'], st['note']))

    # ---- Debian/Ubuntu package mirrors

    def debmirror(self, item: Dict, st: Dict) -> None:
        dest = self.item_dir(item)
        os.makedirs(dest, exist_ok=True)
        self.room_for(int(float(item.get('expect_gb', 0)) * GB))
        keyring = item.get('keyring', '')
        if item.get('key_url'):
            keyring = self._fetch_key(item)
        cmd = [self.cfg.debmirror, '--verbose', '--progress', '--nosource', '--method=' + item.get('protocol', 'https'),
               '--host=' + item['host'], '--root=' + item['root'], '--dist=' + ','.join(item['dists']),
               '--section=' + ','.join(item['sections']), '--arch=' + ','.join(item.get('arch', ['amd64'])),
               '--rsync-extra=none', '--diff=none']
        if not item.get('plain'):
            cmd += ['--i18n', '--getcontents']
        if keyring:
            cmd.append('--keyring=' + (keyring if os.path.isabs(keyring) else os.path.join(self.cfg.keyrings, keyring)))
        else:
            cmd.append('--ignore-release-gpg')
        cmd.append(dest)
        self.log('%s: starting package mirror (%s)' % (item['name'], ' '.join(cmd[5:9])))
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        tail = []
        last_room_check = time.monotonic()
        for line in proc.stdout:
            tail.append(line.rstrip())
            tail = tail[-15:]
            try:
                self.checkpoint(item['id'])
            except (Paused, Cancelled):
                # debmirror keeps what it has; the next run fetches only the rest.
                proc.terminate()
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise
            if time.monotonic() - last_room_check > 60:
                last_room_check = time.monotonic()
                try:
                    self.room_for(0)
                except Hold:
                    proc.terminate()
                    raise
                st['note'] = tail[-1][:200]
                self.save_status()
        code = proc.wait()
        st['tail'] = tail
        if code != 0:
            raise Problem('package mirror stopped with code %d: %s' % (code, ' | '.join(tail[-3:])))
        with open(os.path.join(dest, MARK_NAME), 'w', encoding='utf-8') as fh:
            json.dump({'made': stamp(), 'host': item['host']}, fh)
        st.update(version=stamp()[:10], ok_at=stamp(), note='mirror up to date')
        st['bytes'] = sum(os.path.getsize(os.path.join(r, n)) for r, _d, ns in os.walk(dest) for n in ns)
        with open(os.path.join(dest, 'HOW-TO-USE.txt'), 'w', encoding='utf-8') as fh:
            fh.write(item.get('how', '') + '\n')

    def _fetch_key(self, item: Dict) -> str:
        """A maker's signing key, accepted only if its fingerprint is the one
        written in the manifest."""
        keydir = os.path.join(self.cfg.state, 'keys')
        os.makedirs(keydir, exist_ok=True)
        armored = os.path.join(keydir, safe_name(item['id']) + '.asc')
        ring = os.path.join(keydir, safe_name(item['id']) + '.gpg')
        with self.web.open(item['key_url']) as resp:
            data = resp.read(1000 * 1000)
        with open(armored, 'wb') as fh:
            fh.write(data)
        home = os.path.join(keydir, 'gnupg')
        os.makedirs(home, mode=0o700, exist_ok=True)
        if os.path.exists(ring):
            os.remove(ring)
        subprocess.run(['gpg', '--homedir', home, '--batch', '--no-default-keyring', '--keyring', ring, '--import', armored],
                       check=True, capture_output=True)
        out = subprocess.run(['gpg', '--homedir', home, '--batch', '--no-default-keyring', '--keyring', ring,
                              '--with-colons', '--fingerprint'], check=True, capture_output=True, text=True).stdout
        fprs = re.findall(r'^fpr:+([0-9A-F]{40}):', out, re.M)
        want = item['key_fingerprint'].replace(' ', '').upper()
        if want not in fprs:
            raise Problem('the signing key at %s is not the expected one (%s)' % (item['key_url'], want))
        return ring

    # ---- saved Docker images

    def docker_save(self, item: Dict, st: Dict) -> None:
        dest = self.item_dir(item)
        os.makedirs(dest, exist_ok=True)
        conn = _UnixHTTPConnection(self.cfg.docker_socket, timeout=self.cfg.timeout)
        conn.request('GET', '/containers/json?all=1')
        resp = conn.getresponse()
        if resp.status != 200:
            raise Problem('Docker said %s to the container list' % resp.status)
        containers = json.loads(resp.read())
        images = {}
        for c in containers:
            ref = c.get('Image') or ''
            if ref and not ref.startswith('sha256:'):
                images[ref] = c.get('ImageID') or ''
        # 12 Dec 2026: images that only run now and then (the ZIM copier's Zimit and YouTube programs) are saved
        # too when this station has them, so a station built from this one with no internet gets them as well.
        for ref in item.get('extra_images') or []:
            if ref in images:
                continue
            conn = _UnixHTTPConnection(self.cfg.docker_socket, timeout=self.cfg.timeout)
            conn.request('GET', '/images/%s/json' % urllib.parse.quote(ref, safe=''))
            resp = conn.getresponse()
            data = resp.read()
            if resp.status == 200:
                try:
                    images[ref] = json.loads(data).get('Id') or ''
                except ValueError:
                    pass
        records = []
        old = {r['name']: r for r in st.get('files') or []}
        for ref, image_id in sorted(images.items()):
            name = safe_name(ref) + '.tar'
            final = os.path.join(dest, name)
            prev = old.get(name)
            if prev and prev.get('image_id') == image_id and os.path.exists(final):
                records.append(prev)
                continue
            self.room_for(2 * GB)
            conn = _UnixHTTPConnection(self.cfg.docker_socket, timeout=600)
            conn.request('GET', '/images/%s/get' % urllib.parse.quote(ref, safe=''))
            resp = conn.getresponse()
            if resp.status != 200:
                self.log('%s: Docker said %s for %s' % (item['name'], resp.status, ref))
                continue
            part = final + '.part'
            h = hashlib.sha256()
            self._current_part = part
            with open(part, 'wb') as out:
                for chunk in iter(lambda: resp.read(1 << 20), b''):
                    self.checkpoint(item['id'])
                    out.write(chunk)
                    h.update(chunk)
            self._current_part = None
            os.replace(part, final)
            records.append({'name': name, 'size': os.path.getsize(final), 'sha256': h.hexdigest(),
                            'check': 'made here from the running image', 'image': ref, 'image_id': image_id})
        self.write_sums(dest, records)
        with open(os.path.join(dest, 'HOW-TO-USE.txt'), 'w', encoding='utf-8') as fh:
            fh.write('Load an image back with:  docker load -i <file>.tar\n'
                     'These are the images the server was running on %s.\n' % stamp()[:10])
        st.update(version=stamp()[:10], files=records, ok_at=stamp(), bytes=sum(r['size'] for r in records),
                  note='%d images' % len(records))

    # ---- front page

    def write_radio_readme(self, chart: Dict, items: List[Dict]) -> None:
        """The same chart as plain text in the ham radio folder, so it still helps once the files are copied to a stick."""
        folder = os.path.join(self.cfg.kit, safe_name('6-ham-radio'))
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, RADIO_README)
            with open(path + '.tmp', 'w', encoding='utf-8') as f:
                f.write(radio_chart_text(chart, items))
            os.replace(path + '.tmp', path)
        except OSError as e:
            self.log('radio chart: could not write %s: %s' % (RADIO_README, e))

    def write_index(self) -> None:
        manifest = self.manifest()
        cats = manifest.get('categories', [])
        items = manifest.get('items', [])
        out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width, initial-scale=1">'
               '<title>Recovery Kit</title><style>'
               'body{font:16px/1.45 system-ui,sans-serif;margin:0;background:#f4f6f8;color:#1b2430}'
               'main{max-width:1000px;margin:auto;padding:16px}h1{margin:.2em 0}'
               'section{background:#fff;border-radius:10px;padding:12px 16px;margin:14px 0;box-shadow:0 1px 3px #0002}'
               'h2{margin:.3em 0 .5em;border-left:5px solid #1d3557;padding-left:8px}'
               '.item{border-top:1px solid #e3e7ec;padding:8px 0}.item:first-of-type{border-top:0}'
               '.name{font-weight:600}.about{color:#4a5563;font-size:.93em}.files{margin:.3em 0 0 0;padding:0;list-style:none}'
               '.files li{font-size:.92em;word-break:break-all}.chk{color:#5c6b7a;font-size:.85em}'
               '.bad{color:#b00020}.todo{color:#8a6d00}code{background:#eef1f4;padding:1px 4px;border-radius:4px}'
               '</style></head><body><main>'
               '<h1>Recovery Kit</h1><p>Software to rebuild computers and networks with no internet. '
               'Every file was checked against the maker\'s checksum where the maker gives one; each folder also has a '
               '<code>SHA256SUMS</code>. Check a file yourself: Windows <code>certutil -hashfile FILE SHA256</code>, '
               'Mac <code>shasum -a 256 FILE</code>, Linux <code>sha256sum FILE</code>.</p>'
               '<p>To start: put <b>Ventoy</b> (Rescue tools) on a USB stick, then copy any ISO onto the stick and boot from it.</p>']
        # 2026-10-30 : the "which files for which computer" guide first, for anyone building a server.
        if os.path.exists(os.path.join(self.cfg.kit, '9-rebuild-this-server', 'START-HERE-by-device.txt')):
            out.insert(len(out) - 1,
                       '<p style="background:#fff8e1;border:1px solid #e0c060;border-radius:8px;padding:10px 12px">'
                       '<b>Building or rebuilding a server?</b> Start here: '
                       '<a href="9-rebuild-this-server/START-HERE-by-device.txt">Which files for which computer, and '
                       'what each program is for</a> (Intel/AMD mini PC, Raspberry Pi, a laptop). Then '
                       '<a href="#9-rebuild-this-server">Install a new server</a>.</p>')
        # 2026-11-30 : "which program for my radio?", by make then model, from the manifest's radio_chart.
        chart = manifest.get('radio_chart') or {}
        if chart.get('makes'):
            out.append('<p style="background:#e8f1fb;border:1px solid #9cc0e8;border-radius:8px;padding:10px 12px">'
                       '<b>Programming a radio?</b> <a href="#radio-chart">Which program for my radio</a>: '
                       'find the make, then the model.</p>')
            self.write_radio_readme(chart, items)
        for cat in cats:
            mine = [i for i in items if i['category'] == cat['id']]
            if not mine:
                continue
            if cat['id'] == '6-ham-radio' and chart.get('makes'):
                out.append(radio_chart_html(chart, items))     # just above the ham radio programs it points at
            out.append('<section id="%s"><h2>%s</h2><p class="about">%s</p>' % (
                html.escape(cat['id']), html.escape(cat['title']), html.escape(cat.get('about', ''))))
            for it in mine:
                st = self.status['items'].get(it['id']) or {}
                base = '%s/%s/' % (safe_name(it['category']), safe_name(it.get('folder') or it['name']))
                out.append('<div class="item" id="item-%s"><div class="name">%s</div><div class="about">%s</div>' % (
                    html.escape(it['id']), html.escape(it['name']), html.escape(it.get('about', ''))))
                files = st.get('files') or []
                if it['method'] in ('mirror', 'debmirror'):
                    out.append('<div><a href="%s">Open the folder</a> <span class="chk">%s, %s</span></div>' % (
                        html.escape(base), html.escape(st.get('note', '')), human(st.get('bytes'))))
                elif files:
                    vdir = '' if it['method'] in ('manual', 'docker_save') else safe_name(st.get('version', '')) + '/'
                    out.append('<ul class="files">')
                    for f in files:
                        out.append('<li><a href="%s%s%s">%s</a> <span class="chk">%s%s</span></li>' % (
                            html.escape(base), html.escape(vdir), urllib.parse.quote(f['name']), html.escape(f['name']),
                            human(f.get('size')), (', checked: ' + html.escape(f['check'])) if f.get('check') else ''))
                    out.append('</ul>')
                    if st.get('version') and it['method'] not in ('manual',):
                        out.append('<div class="chk">Version %s. <a href="%s">Older copy and checksums</a></div>' % (
                            html.escape(st['version']), html.escape(base)))
                if st.get('state') == 'failed':
                    out.append('<div class="bad">Not fetched yet: %s</div>' % html.escape(st.get('error', '')))
                elif st.get('state') == 'manual' or (not files and it['method'] == 'manual'):
                    out.append('<div class="todo">To be added by hand. %s</div>' % html.escape(it.get('where', '')))
                elif not st:
                    out.append('<div class="todo">Waiting for the first download.</div>')
                out.append('</div>')
            out.append('</section>')
        out.append('<p class="chk">Updated %s UTC.</p></main></body></html>' % stamp().replace('T', ' ')[:16])
        path = os.path.join(self.cfg.kit, 'index.html')
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            f.write('\n'.join(out))
        os.replace(path + '.tmp', path)

    # ---- requests and the loop

    def take_request(self) -> Optional[Dict]:
        path = os.path.join(self.cfg.state, REQUEST_NAME)
        if not os.path.exists(path):
            return None
        try:
            with open(path, encoding='utf-8') as f:
                req = json.load(f)
        except (OSError, ValueError):
            req = {}
        try:
            os.remove(path)
        except OSError:
            pass
        return req if isinstance(req, dict) else {}

    def pass_once(self, force: bool = False, only: Optional[str] = None) -> None:
        manifest = self.manifest()
        now = utc_now()
        for item in manifest.get('items', []):
            if item.get('off'):
                continue
            if only and item['id'] != only:
                continue
            if self.paused(fresh=True):
                break
            if item['method'] == 'debmirror':
                # Long: run beside the downloads, one at a time.
                if (force or self.due(item, now) or (self.status['items'].get(item['id']) or {}).get('state') == 'paused') \
                        and not (self.mirror_thread and self.mirror_thread.is_alive()):
                    self.mirror_thread = threading.Thread(target=self._mirror_safe, args=(item,), daemon=True)
                    self.mirror_thread.start()
                continue
            if force or self.due(item, now) or (self.status['items'].get(item['id']) or {}).get('state') == 'paused':
                try:
                    self.run_item(item)
                except (Hold, Paused):
                    break
                req = self.take_request()
                if req:
                    self._pending = req
            self.write_index()
        self.write_index()
        self.save_status()

    def _mirror_safe(self, item: Dict) -> None:
        try:
            self.run_item(item)
        except (Hold, Paused):
            pass

    def loop(self) -> None:
        self.log('Recovery Kit helper started; kit at %s' % self.cfg.kit)
        self._pending = None
        self.write_index()
        self.save_status()
        while True:
            if self.paused(fresh=True):
                if not self.status.get('paused'):
                    self.status['paused'] = True
                    self.log('paused on the Manager%s' % ((' by %s' % self.control().get('by')) if self.control().get('by') else ''))
                    self.save_status()
                self.sleep(1)                      # answer Pause and Resume within a second (2026-10-17)
                continue
            if self.status.get('paused'):
                self.status['paused'] = False
                self.log('resumed')
                self.save_status()
            req = self._pending or self.take_request()
            self._pending = None
            if not req and os.path.exists(os.path.join(self.cfg.state, BOOTSTICK_NOW)):
                try:                       # the Boot sticks card's Get it now (17 Nov 2026), never lost behind another request
                    os.remove(os.path.join(self.cfg.state, BOOTSTICK_NOW))
                except OSError:
                    pass
                req = {'item': 'boot-stick-image'}
            if req:
                self.log('asked to check %s' % (req.get('item') or 'everything'))
                self.pass_once(force=True, only=req.get('item'))
            else:
                self.pass_once()
            waited = 0.0
            while waited < self.cfg.tick:
                if os.path.exists(os.path.join(self.cfg.state, REQUEST_NAME)) or self.paused(fresh=True) \
                        or os.path.exists(os.path.join(self.cfg.state, BOOTSTICK_NOW)):
                    break
                self.sleep(1)
                waited += 1
                self.save_status() if waited % 60 == 0 else None


class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float = 60):
        super().__init__('localhost', timeout=timeout)
        self._path = path

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._path)
        self.sock = sock


def main(argv: List[str]) -> int:
    helper = Helper()
    if len(argv) > 1 and argv[1] == 'once':
        helper._pending = None
        helper.pass_once(force=True, only=argv[2] if len(argv) > 2 else None)
        return 0
    if len(argv) > 1 and argv[1] == 'list':
        for item in helper.manifest().get('items', []):
            print('%-28s %-12s %s' % (item['id'], item['method'], item['name']))
        return 0
    helper.loop()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
