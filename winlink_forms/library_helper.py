#!/usr/bin/env python3
"""The library download helper.

A separate program from the forms.  It keeps the offline library up to date:
it asks Kiwix what the newest release of each title is, downloads the ones the
operator has chosen, checks each download, and swaps it in.

It is separate on purpose.  A full refresh of the library can run for days on
a slow link, and it must survive the forms program being restarted, a
connection that drops every few hours, and the server being rebooted.  So it
holds no state in memory that matters: the queue is a file, a part-finished
download is a file, and it picks both up again whenever it starts.

It takes instructions only as small files the manager page leaves in
``<state>/requests/``, and reports only by writing ``<state>/status.json``.
Nothing it is told is trusted as given: a download is only ever of a file the
Kiwix catalog lists, from Kiwix's own address, into a folder that already
exists inside the library.

What it guarantees for each file:

  * The file already in service is not touched until its replacement has been
    downloaded completely and its SHA-256 matches the one Kiwix publishes.
  * A download that is interrupted continues from where it stopped.
  * It never starts a file there is not room for.

Run it with ``python library_helper.py``.  Settings come from the environment;
see ``Config`` below.
"""

import calendar
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import sys
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple
from urllib import error, request
from urllib.parse import urlparse

import info_index
import library_shared as shared


VERSION = 1
CHUNK = 1024 * 1024
HELD_REASON = 'All downloads are paused ("Pause all downloads" on the Manager)'



def download_stats(item: Dict, now: Optional[float] = None) -> Dict:
    """22 Nov 2026: {started_at, seconds (start to finish, waits included), active_seconds (time spent downloading),
    avg_bps (bytes downloaded / active seconds), tries (connection failures along the way)}."""
    out = {'started_at': item.get('started_at', ''), 'tries': int(item.get('tries') or 0),
           'active_seconds': int(float(item.get('active_seconds') or 0))}
    active = float(item.get('active_seconds') or 0)
    try:
        start = calendar.timegm(time.strptime(item.get('started_at', ''), '%Y-%m-%dT%H:%M:%SZ'))
        out['seconds'] = max(0, int((now or time.time()) - start))
    except (ValueError, TypeError):
        out['seconds'] = out['active_seconds']
    got = int(item.get('got_bytes') or 0)
    out['avg_bps'] = int(got / active) if active > 0 and got else 0
    return out


# 22 Nov 2026: a book that fails this many times in a row goes to the end of the list.
MOVE_TO_END_AFTER = 3

class Config:
    """Settings, read once from the environment."""

    def __init__(self, env=None):
        env = os.environ if env is None else env
        get = lambda key, default='': str(env.get(key, default) or default).strip()  # noqa: E731

        def number(key: str, default: int) -> int:
            try:
                return int(get(key, str(default)))
            except ValueError:
                return default

        # The folder the Kiwix servers read their ZIM files from.
        self.root = get('LIBRARY_ROOT', '/library')
        # Shared with the forms program: instructions in, status out.
        self.state_dir = get('LIBRARY_STATE_DIR', '/app/submissions/manager/library')
        self.catalog_url = get('LIBRARY_CATALOG_URL', shared.DEFAULT_CATALOG_URL)
        # Which folder belongs to which Kiwix server.
        self.shelves_file = get('LIBRARY_SHELVES_FILE',
                                os.path.join(os.path.dirname(os.path.abspath(__file__)), 'library_shelves.json'))
        # How the helper restarts a Kiwix server once a new file is in place.
        # Present only if docker-compose.yml hands it to this container.
        self.docker_socket = get('LIBRARY_DOCKER_SOCKET', '/var/run/docker.sock')
        # Downloads are only ever started from these hosts.  A mirror the
        # download is redirected to may be anywhere; the checksum is what
        # says whether what arrived is right.
        self.allowed_hosts = [h.strip().lower() for h in get('LIBRARY_ALLOWED_HOSTS', 'kiwix.org').split(',') if h.strip()]
        self.allow_http = get('LIBRARY_ALLOW_HTTP', '') == '1'      # tests only
        self.poll_seconds = number('LIBRARY_POLL_SECONDS', 5)
        self.retry_seconds = number('LIBRARY_RETRY_SECONDS', 60)
        self.max_retries = number('LIBRARY_MAX_RETRIES', 0)        # 0: keep trying
        # How long to leave a restart Docker turned down before asking again.
        self.restart_retry_seconds = number('LIBRARY_RESTART_RETRY_SECONDS', 300)
        # Room to leave free beyond the file itself.
        self.free_margin = number('LIBRARY_FREE_MARGIN_MB', 1024) * 1000 * 1000
        self.timeout = number('LIBRARY_TIMEOUT_SECONDS', 60)
        self.watchdog_seconds = number('LIBRARY_WATCHDOG_MINUTES', 10) * 60     # 0: no watchdog (22 Nov 2026)
        self.status_every = float(get('LIBRARY_STATUS_SECONDS', '2') or 2)
        # How often, through a download, to look for Pause or Stop.
        self.tick_seconds = float(get('LIBRARY_TICK_SECONDS', '1') or 1)


class Retry(Exception):
    """Something that may well work if tried again: the connection, mostly."""


class Fail(Exception):
    """This file cannot be had as things stand; move on to the next."""


class Hold(Exception):
    """Stop the whole queue and wait for the operator: no room, say."""


class Interrupted(Exception):
    """The operator pressed Pause or Stop."""


class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float = 60):
        super().__init__('localhost', timeout=timeout)
        self._path = path

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._path)
        self.sock = sock


class Helper:
    def __init__(self, config: Optional[Config] = None, sleep: Callable[[float], None] = time.sleep):
        self.cfg = config or Config()
        self.files = shared.Files(self.cfg.state_dir)
        self.files.ensure()
        self.sleep = sleep
        self.q = self._load_queue()
        self.state = 'idle'
        self.message = ''
        self.current: Optional[Dict] = None
        self._last_status = 0.0
        self._speed_marks: List[Tuple[float, int]] = []
        # 22 Nov 2026 (QTH: Project Gutenberg sat on "downloading" until the helper was restarted by hand): the
        # helper notes the time every time it does anything; a watchdog restarts it if that stops for too long.
        self.alive = time.time()

    # --- the queue, kept in a file ----------------------------------------

    def _load_queue(self) -> Dict:
        q = shared.read_json(self.files.queue, {}) or {}
        q.setdefault('items', [])
        q.setdefault('paused', False)
        q.setdefault('pause_reason', '')
        # "Pause all downloads" on the Manager (2026-10-16): while held, nothing
        # downloads, including files asked for after the button was pressed.
        q.setdefault('held', False)
        q.setdefault('cap_bytes', 0)
        q.setdefault('session_bytes', 0)
        q.setdefault('restart_needed', [])
        q.setdefault('history', [])
        q.setdefault('settings', {})
        q['settings'].setdefault('auto_restart', True)
        # Old releases are never kept (2026-10-13): the setting that
        # allowed it is gone, and a value saved before then is dropped.
        q['settings'].pop('keep_old', None)
        q.setdefault('last_check_at', '')
        q.setdefault('last_check_error', '')
        q.setdefault('catalog_bytes', 0)
        q.setdefault('avg_speed_bps', 0)
        return q

    def _save_queue(self) -> None:
        shared.write_json(self.files.queue, self.q)

    def _log(self, event: str, **fields) -> None:
        try:
            shared.append_log(self.files, event, **fields)
        except OSError:
            pass

    # --- shelves and restarts ---------------------------------------------

    def shelves(self) -> List[Dict]:
        data = shared.read_json(self.cfg.shelves_file, []) or []
        return [s for s in data if isinstance(s, dict) and s.get('folder') is not None]

    def _container_for(self, folder: str) -> str:
        for shelf in self.shelves():
            if shelf.get('folder') == folder:
                return str(shelf.get('container') or '')
        return ''

    def docker_available(self) -> bool:
        path = self.cfg.docker_socket
        try:
            return bool(path) and os.path.exists(path) and not os.path.isfile(path) and not os.path.isdir(path)
        except OSError:
            return False

    def restart_container(self, name: str) -> Tuple[bool, str]:
        """Restart one Kiwix server so it sees its new files.

        Only ever a container named in the shelves file.
        """
        allowed = {str(s.get('container')) for s in self.shelves() if s.get('container')}
        if name not in allowed or not re.match(r'^[A-Za-z0-9][A-Za-z0-9_.-]*$', name):
            return False, 'not one of the library servers'
        if not self.docker_available():
            return False, 'the helper has not been given control of Docker'
        try:
            conn = _UnixHTTPConnection(self.cfg.docker_socket)
            conn.request('POST', '/containers/%s/restart?t=10' % name)
            resp = conn.getresponse()
            body = resp.read().decode('utf-8', 'replace')
            conn.close()
        except OSError as e:
            return False, str(e)
        if resp.status in (204, 200):
            return True, ''
        return False, 'Docker answered %s %s' % (resp.status, body[:200])

    # A shelf with more files still to come waits for them, but never longer
    # than this, so a new book is not hidden for hours behind a big download.
    RESTART_BATCH_MAX_WAIT = 3600

    def _flush_restarts(self, batch: bool = False) -> None:
        """Restart the servers whose shelves have a new file in place.

        With ``batch`` (after each file during a download run), a shelf that
        still has files waiting in the list is left alone until its last one
        is in, or for at most an hour.  So a run of 180 Stack Exchange updates
        restarts that shelf once, not 180 times (2026-10-15: each restart takes
        the shelf off line for a moment).

        A restart that cannot be done is kept, with the reason, for the
        manager page to show and to be tried again.
        """
        if not self.q['restart_needed']:
            return
        auto = bool(self.q['settings'].get('auto_restart'))
        now = time.time()
        still = []
        coming = {i.get('folder') for i in self.q['items']} if batch else set()
        shelf_folders = {s.get('folder') for s in self.shelves()}
        for need in self.q['restart_needed']:
            folder = need.get('folder', '')
            # A restart note for a folder that no longer exists (a shelf removed or
            # renamed) is dropped, not shown for ever (2026-10-17).
            if (folder and folder not in shelf_folders and not os.path.isdir(os.path.join(self.cfg.root, folder))
                    and (not (self._container_for(folder) or need.get('container'))
                         or 'no such container' in (need.get('error') or '').lower())):
                continue
            # Looked up afresh every time (2026-10-16): a shelf noted before it
            # had its own library server (the Oct 15 reorganisation) was stuck
            # as "No server is set up for this folder" for good.
            container = self._container_for(folder) or need.get('container', '')
            need['container'] = container
            if folder in coming and now - float(need.get('since') or now) < self.RESTART_BATCH_MAX_WAIT:
                still.append(need)
                continue
            if not auto or not container:
                still.append(need)
                continue
            if not self.docker_available():
                self._restart_failed(need, 'the helper has not been given control of Docker')
                still.append(need)
                continue
            if now - float(need.get('tried_at') or 0) < self.cfg.restart_retry_seconds:
                still.append(need)
                continue
            ok, detail = self.restart_container(container)
            if ok:
                self._log('restarted', container=container, folder=folder)
            else:
                need['tried_at'] = now
                self._restart_failed(need, detail)
                still.append(need)
        self.q['restart_needed'] = still
        self._save_queue()

    def _restart_failed(self, need: Dict, detail: str) -> None:
        # Said once in the log, not on every pass.
        if need.get('error') != detail:
            need['error'] = detail
            self._log('error', detail='could not restart %s: %s' % (need.get('container', ''), detail))

    def _need_restart(self, folder: str) -> None:
        container = self._container_for(folder)
        for need in self.q['restart_needed']:
            if need.get('folder') == folder:
                # A newer file than the one a failed try was for: try again now.
                need.pop('tried_at', None)
                need['container'] = container or need.get('container', '')
                return
        self.q['restart_needed'].append({'folder': folder, 'container': container, 'since': time.time()})

    # --- status -------------------------------------------------------------

    def write_status(self, force: bool = False) -> None:
        now = time.time()
        if not force and now - self._last_status < self.cfg.status_every:
            return
        self._last_status = now
        try:
            usage = shutil.disk_usage(self.cfg.root)
            free, disk = usage.free, usage.total
        except OSError:
            free = disk = None
        shared.write_json(self.files.status, {
            'helper_at': shared.utc_now(),
            'version': VERSION,
            'state': self.state,
            'message': self.message,
            'current': self.current,
            'queue': [{k: i.get(k) for k in ('id', 'filename', 'folder', 'size', 'title', 'replaces', 'status', 'error')}
                      for i in self.q['items']],
            'paused': self.q['paused'],
            'pause_reason': self.q['pause_reason'],
            'held': bool(self.q.get('held')),
            'cap_bytes': self.q['cap_bytes'],
            'session_bytes': self.q['session_bytes'],
            'restart_needed': self.q['restart_needed'],
            'history': self.q['history'][-30:],
            'settings': self.q['settings'],
            'docker': self.docker_available(),
            'last_check_at': self.q['last_check_at'],
            'last_check_error': self.q['last_check_error'],
            'catalog_bytes': self.q['catalog_bytes'],
            'avg_speed_bps': self.q['avg_speed_bps'],
            'free_bytes': free,
            'disk_bytes': disk,
            'filebrowser_bytes': self.filebrowser_size(),
            'library_root_ok': os.path.isdir(self.cfg.root),
        })

    # File Browser's files, for the Offline Resources storage boxes.  Adding
    # up a large tree takes a while, so it is counted at most every 10 minutes.
    FILEBROWSER_EVERY = 600

    def filebrowser_size(self):
        root = os.getenv('FILEBROWSER_ROOT', '/filebrowser')
        if not os.path.isdir(root):
            return None
        now = time.time()
        cached = getattr(self, '_fb_cache', None)
        if cached and now - cached[0] < self.FILEBROWSER_EVERY:
            return cached[1]
        total = 0
        for folder, _dirs, files in os.walk(root):
            for name in files:
                try:
                    total += os.lstat(os.path.join(folder, name)).st_size
                except OSError:
                    pass
        self._fb_cache = (now, total)
        return total

    # --- instructions -------------------------------------------------------

    def _take_requests(self) -> List[Dict]:
        try:
            names = sorted(n for n in os.listdir(self.files.requests) if n.endswith('.json'))
        except OSError:
            return []
        out = []
        for name in names:
            path = os.path.join(self.files.requests, name)
            body = shared.read_json(path)
            try:
                os.remove(path)
            except OSError:
                pass
            if isinstance(body, dict) and body.get('action'):
                out.append(body)
        return out

    def handle_requests(self) -> None:
        for req in self._take_requests():
            try:
                self._handle(req)
            except Exception as e:      # one bad instruction must not stop the rest
                self._log('error', detail='could not carry out %s: %s' % (req.get('action'), e))
        self._save_queue()

    def _handle(self, req: Dict) -> None:
        action, by = req.get('action'), str(req.get('by') or '')[:40]
        if action == 'check':
            self._pending_check = True
        elif action == 'download':
            self.enqueue(req.get('items') or [], req.get('cap_gb'), by, bool(req.get('confirm_unmetered')))
        elif action == 'pause':
            if self.q['items'] and not self.q['paused']:
                self.q['paused'], self.q['pause_reason'] = True, 'Paused by %s' % (by or 'the operator')
                self._log('paused', by=by)
        elif action == 'hold':
            # "Pause all downloads": also holds files asked for later.
            if not self.q.get('held'):
                self.q['held'] = True
                self._log('paused', by=by, detail='All downloads paused%s' % ((' by %s' % by) if by else ''))
            if self.q['items'] and not self.q['paused']:
                self.q['paused'], self.q['pause_reason'] = True, HELD_REASON
        elif action == 'release':
            if self.q.get('held'):
                self.q['held'] = False
                self._log('resumed', by=by)
                if self.q['paused'] and self.q['pause_reason'] == HELD_REASON:
                    self.q['paused'], self.q['pause_reason'] = False, ''
                    self.q['session_bytes'] = 0
        elif action == 'resume':
            if self.q.get('held'):
                # Resuming the library alone also lifts "Pause all" for it.
                self.q['held'] = False
            if self.q['paused']:
                self.q['paused'], self.q['pause_reason'] = False, ''
                # A new go-ahead starts the data limit counting again.
                self.q['session_bytes'] = 0
                cap = req.get('cap_gb')
                if cap is not None:
                    self.q['cap_bytes'] = self._cap_bytes(cap)
                self._log('resumed', by=by)
        elif action == 'stop':
            if self.q['items']:
                self._log('stopped', by=by, detail='%d file(s) taken off the list' % len(self.q['items']))
            # What has arrived of a part-finished file is kept, so choosing
            # it again later carries on rather than starting over.
            self.q['items'] = []
            self.q['paused'], self.q['pause_reason'] = False, ''
            self.q['session_bytes'] = 0
        elif action == 'remove_older':
            self.remove_older_copies(by)
        elif action == 'restart':
            container = str(req.get('container') or '')
            ok, detail = self.restart_container(container)
            if ok:
                self.q['restart_needed'] = [n for n in self.q['restart_needed'] if n.get('container') != container]
                self._log('restarted', container=container, by=by)
            else:
                self._log('error', detail='could not restart %s: %s' % (container, detail))
        elif action == 'settings':
            for key in ('auto_restart',):
                if key in req:
                    self.q['settings'][key] = bool(req[key])
            for need in self.q['restart_needed']:
                need.pop('tried_at', None)
            self._log('settings', by=by, detail=json.dumps(self.q['settings'], sort_keys=True))

    @staticmethod
    def _cap_bytes(cap_gb) -> int:
        try:
            value = float(cap_gb)
        except (TypeError, ValueError):
            return 0
        return int(value * 1000 * 1000 * 1000) if value > 0 else 0

    def enqueue(self, wanted: List[Dict], cap_gb, by: str, confirmed: bool) -> int:
        """Add files to the download list.  Returns how many were added.

        Each one is looked up in the catalog again here.  The address, the
        size and the file name all come from the catalog, never from the
        instruction, and the folder has to be one that exists in the library.
        """
        if not confirmed:
            self._log('refused', by=by, detail='no confirmation that the connection is not metered')
            return 0
        catalog = {e['stem']: e for e in (shared.read_json(self.files.catalog, {}) or {}).get('entries', [])}
        folders = set(shared.list_folders(self.cfg.root)) | {''}
        installed = shared.scan_library(self.cfg.root)
        queued = {i['id'] for i in self.q['items']}
        added = 0
        for want in wanted:
            if not isinstance(want, dict):
                continue
            stem, date, folder = str(want.get('stem') or ''), str(want.get('date') or ''), str(want.get('folder') or '')
            entry = catalog.get(stem)
            if entry is None or entry['date'] != date:
                self._log('refused', by=by, detail='%s %s is not in the catalog as checked; check for updates again' % (stem, date))
                continue
            if folder not in folders or folder.startswith('/') or '..' in folder.split('/'):
                self._log('refused', by=by, detail='%s: no such folder in the library: %s' % (stem, folder))
                continue
            if not self._url_allowed(entry['url']) or not shared.safe_zim_filename(entry['filename']):
                self._log('refused', by=by, detail='%s: the catalog address is not one of Kiwix\'s' % stem)
                continue
            item_id = '%s|%s' % (folder, entry['filename'])
            if item_id in queued:
                continue
            here = [i for i in installed if i['folder'] == folder]
            if any(i['filename'] == entry['filename'] for i in here):
                continue        # already have exactly this release
            old = sorted((i for i in here if i.get('stem') == stem and i.get('date', '') < entry['date']),
                         key=lambda i: i['date'])
            self.q['items'].append({
                'id': item_id, 'stem': stem, 'date': entry['date'], 'filename': entry['filename'],
                'url': entry['url'], 'size': entry['size'], 'folder': folder, 'title': entry.get('title', ''),
                'replaces': [i['filename'] for i in old], 'status': 'queued', 'error': '', 'by': by,
            })
            queued.add(item_id)
            added += 1
        if added:
            self.q['cap_bytes'] = self._cap_bytes(cap_gb)
            self.q['session_bytes'] = 0
            if self.q.get('held'):
                self.q['paused'], self.q['pause_reason'] = True, HELD_REASON
            else:
                self.q['paused'], self.q['pause_reason'] = False, ''
            self._log('queued', by=by, detail='%d file(s), %s' % (
                added, shared.human_size(sum(i['size'] for i in self.q['items']))))
        return added

    # --- talking to Kiwix -----------------------------------------------------

    def _url_allowed(self, url: str) -> bool:
        parts = urlparse(url)
        if parts.scheme != 'https' and not (self.cfg.allow_http and parts.scheme == 'http'):
            return False
        host = (parts.hostname or '').lower()
        return any(host == allowed or host.endswith('.' + allowed) for allowed in self.cfg.allowed_hosts)

    def _open(self, url: str, headers: Optional[Dict] = None):
        if not self._url_allowed(url):
            raise Fail('not a Kiwix address: %s' % url)
        req = request.Request(url, headers=dict({'User-Agent': 'kj6ttn-library-helper/%s' % VERSION}, **(headers or {})))
        try:
            return request.urlopen(req, timeout=self.cfg.timeout)
        except error.HTTPError as e:
            if e.code == 416:
                raise
            if e.code in (404, 410):
                raise Fail('Kiwix no longer has this file (%s). Check for updates again.' % e.code)
            raise Retry('Kiwix answered %s' % e.code)
        except (error.URLError, socket.timeout, ConnectionError, http.client.HTTPException, OSError) as e:
            raise Retry('no connection: %s' % getattr(e, 'reason', e))

    def _fetch_text(self, url: str, limit: int = 300 * 1000 * 1000) -> str:
        try:
            with self._open(url) as resp:
                data = resp.read(limit + 1)
        except (socket.timeout, ConnectionError, http.client.HTTPException, OSError) as e:
            raise Retry('connection lost: %s' % e)
        if len(data) > limit:
            raise Fail('unexpectedly large answer from %s' % url)
        return data.decode('utf-8', 'replace')

    def expected_sha256(self, url: str) -> str:
        """The checksum Kiwix publishes for a file."""
        try:
            match = re.search(r'\b([0-9a-fA-F]{64})\b', self._fetch_text(url + '.sha256', 10000))
            if match:
                return match.group(1).lower()
        except Fail:
            pass
        text = self._fetch_text(url + '.meta4', 5 * 1000 * 1000)
        match = re.search(r'<hash[^>]*type="sha-?256"[^>]*>\s*([0-9a-fA-F]{64})\s*</hash>', text, re.I)
        if not match:
            raise Fail('Kiwix publishes no checksum for this file, so it cannot be verified')
        return match.group(1).lower()

    # --- checking for updates ---------------------------------------------------

    def rescan(self) -> None:
        """Write down what is installed, beside the newest the catalog has."""
        self._last_scan = time.time()
        catalog = (shared.read_json(self.files.catalog, {}) or {}).get('entries', [])
        installed = shared.scan_library(self.cfg.root) if os.path.isdir(self.cfg.root) else []
        shared.write_json(self.files.installed, {
            'scanned_at': shared.utc_now(),
            'items': shared.compare(installed, catalog),
            'folders': shared.list_folders(self.cfg.root) if os.path.isdir(self.cfg.root) else [],
            'total_bytes': sum(i['size'] for i in installed),
        })

    def check(self) -> bool:
        """Fetch Kiwix's catalog and compare it with the library."""
        self.state, self.message = 'checking', 'Asking Kiwix for its catalog'
        self.write_status(force=True)
        try:
            text = self._fetch_text(self.cfg.catalog_url)
            entries = shared.parse_catalog(text)
            if not entries:
                raise Fail('the catalog arrived but listed no files')
        except (Retry, Fail) as e:
            self.q['last_check_error'] = str(e)
            self._log('check_failed', detail=str(e))
            self.state, self.message = 'idle', ''
            self._save_queue()
            return False
        shared.write_json(self.files.catalog, {'fetched_at': shared.utc_now(), 'bytes': len(text.encode('utf-8')),
                                               'entries': entries})
        self.q['last_check_at'], self.q['last_check_error'] = shared.utc_now(), ''
        self.q['catalog_bytes'] = len(text.encode('utf-8'))
        self.rescan()
        updates = [i for i in (shared.read_json(self.files.installed, {}) or {}).get('items', []) if i.get('status') == 'update']
        self._log('checked', detail='%d title(s) in the catalog; %d of yours have a newer release' % (len(entries), len(updates)))
        self.state, self.message = 'idle', ''
        self._save_queue()
        return True

    # --- downloading ---------------------------------------------------------------

    def _tick(self) -> None:
        """Called through a long job: take instructions, report, stop if told to."""
        self.alive = time.time()
        before = (self.q['paused'], len(self.q['items']))
        self.handle_requests()
        if self._pending_check:
            # A check is small and quick; it does not have to wait a week for
            # the download in progress to finish.
            self._pending_check = False
            state = (self.state, self.message)
            self.check()
            self.state, self.message = state
        self.write_status()
        self.music_index()          # also during a long download
        if self.current is not None:
            still_wanted = any(i['id'] == self.current['id'] for i in self.q['items'])
            if self.q['paused'] or not still_wanted:
                raise Interrupted()
        elif (self.q['paused'], len(self.q['items'])) != before and self.q['paused']:
            raise Interrupted()

    def _wait(self, seconds: float) -> None:
        end = time.time() + seconds
        while True:
            self._tick()
            left = end - time.time()
            if left <= 0:
                return
            self.sleep(min(1.0, left))

    def _target_dir(self, folder: str) -> str:
        root = os.path.realpath(self.cfg.root)
        path = os.path.realpath(os.path.join(root, folder))
        if os.path.commonpath([root, path]) != root or not os.path.isdir(path):
            raise Fail('the folder %r is not in the library' % folder)
        return path

    def _note_speed(self, done: int) -> float:
        now = time.time()
        self._speed_marks.append((now, done))
        self._speed_marks = [m for m in self._speed_marks if now - m[0] <= 20][-200:]
        first = self._speed_marks[0]
        span = now - first[0]
        return (done - first[1]) / span if span > 0.5 else 0.0

    def _fetch_file(self, item: Dict, part: str) -> None:
        """Download one file into ``part``, continuing whatever is already there."""
        size = int(item.get('size') or 0)
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if size and have > size:
            os.remove(part)         # more than the whole file: not ours, start again
            have = 0

        if size and have == size:
            return

        target = os.path.dirname(part)
        # Never into the room kept for messages (2026-10-17).
        keep = max(self.cfg.free_margin, shared.message_reserve(target))
        need = max(0, size - have) + keep
        free = shutil.disk_usage(target).free
        if (size and free < need) or free < keep:
            raise Hold('Not enough room for %s: it needs %s and there is %s free (%s is kept for messages).' % (
                item['filename'], shared.human_size(need), shared.human_size(free), shared.human_size(keep)))

        headers = {'Range': 'bytes=%d-' % have} if have else {}
        try:
            resp = self._open(item['url'], headers)
        except error.HTTPError:
            # 416: asked to continue past the end, so what is here is the lot.
            return
        with resp:
            if have and resp.status != 206:
                have = 0            # the mirror would not continue; start the file again
            self._speed_marks = []
            done = have
            last_tick = time.time()
            try:
                with open(part, 'ab' if have else 'wb') as out:
                    while True:
                        try:
                            block = resp.read(CHUNK)
                        except (socket.timeout, ConnectionError, http.client.HTTPException, OSError) as e:
                            raise Retry('connection lost: %s' % e)
                        if not block:
                            break
                        out.write(block)
                        done += len(block)
                        self.q['session_bytes'] += len(block)
                        speed = self._note_speed(done)
                        self.current.update({'done': done, 'speed_bps': int(speed), 'changed_at': int(time.time()),
                                             'eta_seconds': int((size - done) / speed) if speed > 0 and size else None})
                        cap = self.q['cap_bytes']
                        if cap and self.q['session_bytes'] >= cap:
                            out.flush()
                            raise Hold('The data limit of %s for this run has been reached. '
                                       'Press Resume to carry on.' % shared.human_size(cap))
                        if time.time() - last_tick >= self.cfg.tick_seconds:
                            out.flush()
                            last_tick = time.time()
                            if speed > 0:
                                self.q['avg_speed_bps'] = int(speed)
                            self._tick()
            except OSError as e:
                if getattr(e, 'errno', None) == 28:
                    raise Hold('The disk filled up while downloading %s.' % item['filename'])
                raise
        if size and os.path.getsize(part) < size:
            raise Retry('the connection closed early')

    def _sha256(self, path: str) -> str:
        digest = hashlib.sha256()
        last_tick = time.time()
        with open(path, 'rb') as f:
            while True:
                block = f.read(CHUNK * 4)
                if not block:
                    break
                digest.update(block)
                if time.time() - last_tick >= 1.0:
                    last_tick = time.time()
                    self._tick()
        return digest.hexdigest()

    def _swap_in(self, item: Dict, part: str, final: str) -> List[str]:
        """Put a verified file into service and retire the one it replaces."""
        target = os.path.dirname(final)
        os.replace(part, final)
        try:
            # Same owner and permissions as the folder it lives in, so the
            # Kiwix server can read it whoever this helper runs as.
            st = os.stat(target)
            os.chmod(final, 0o644)
            os.chown(final, st.st_uid, st.st_gid)
        except (OSError, AttributeError):
            pass

        # The release it replaces is always removed: old copies are never kept.
        removed = []
        names = set(item.get('replaces') or [])
        # Also any other older release of the same title on this shelf.
        for other in os.listdir(target):
            info = shared.parse_zim_name(other)
            if info and info['stem'] == item['stem'] and info['date'] < item['date']:
                names.add(other)
        for name in sorted(names):
            info = shared.parse_zim_name(name)
            # Only ever an older release of the very same title.
            if not info or info['stem'] != item['stem'] or info['date'] >= item['date'] or not shared.safe_zim_filename(name):
                continue
            for path in (os.path.join(target, name), os.path.join(target, name + '.sha256')):
                try:
                    os.remove(path)
                    if path.endswith('.zim'):
                        removed.append(name)
                except OSError:
                    pass
        return removed

    def remove_older_copies(self, by: str = '') -> List[Dict]:
        """Remove every file a newer release of the same title has replaced.

        For libraries updated before old copies were always removed.  Works
        from a fresh look at the disk, not from the page that asked, and
        never touches the newest copy of anything.
        """
        if not os.path.isdir(self.cfg.root):
            return []
        root = os.path.realpath(self.cfg.root)
        removed = []
        for item in shared.older_copies(shared.scan_library(self.cfg.root)):
            name = item['filename']
            folder = os.path.realpath(os.path.join(root, item.get('folder', '')))
            if not shared.safe_zim_filename(name) or not (folder == root or folder.startswith(root + os.sep)):
                continue
            for path in (os.path.join(folder, name), os.path.join(folder, name + '.sha256')):
                try:
                    os.remove(path)
                except OSError:
                    continue
                if path.endswith('.zim'):
                    removed.append(item)
        if removed:
            self._log('removed_older', by=by, detail='%d older file(s), %s freed: %s' % (
                len(removed), shared.human_size(sum(i.get('size', 0) for i in removed)),
                ', '.join(i['filename'] for i in removed)))
            # A library server still has the old file open until it restarts.
            for folder in sorted({i.get('folder', '') for i in removed}):
                self._need_restart(folder)
            self._flush_restarts()
        else:
            self._log('removed_older', by=by, detail='no older copies found')
        self.rescan()
        return removed

    def download(self, item: Dict) -> None:
        """Download, verify and swap in one file.  Raises on anything short of that."""
        target = self._target_dir(item['folder'])
        if not shared.safe_zim_filename(item['filename']) or not self._url_allowed(item['url']):
            raise Fail('refusing an unexpected file name or address')
        final = os.path.join(target, item['filename'])
        part = final + '.part'

        self.current = {'id': item['id'], 'filename': item['filename'], 'folder': item['folder'],
                        'title': item.get('title', ''), 'size': item.get('size', 0),
                        'done': os.path.getsize(part) if os.path.exists(part) else 0,
                        'speed_bps': 0, 'eta_seconds': None, 'phase': 'downloading',
                        'started_at': int(time.time()), 'changed_at': int(time.time())}   # 24 Nov: progress line
        self.state, self.message = 'downloading', ''
        item['status'] = 'downloading'
        # 22 Nov 2026: how long each book took and how fast, kept with it (across retries and restarts) for the log,
        # the card and the project hub
        item.setdefault('started_at', shared.utc_now())
        self.write_status(force=True)

        if not os.path.exists(final):
            t0, before = time.time(), os.path.getsize(part) if os.path.exists(part) else 0
            try:
                self._fetch_file(item, part)
            finally:
                item['active_seconds'] = round(float(item.get('active_seconds') or 0) + (time.time() - t0), 2)
                after = os.path.getsize(part) if os.path.exists(part) else 0
                item['got_bytes'] = int(item.get('got_bytes') or 0) + max(0, after - before)
            if not os.path.exists(part):
                # 17 Dec 2026: something else moved the half-finished file away while it was being written (14 Dec,
                # go box: the copy from another station did, and the rest landed inside the book on the shelf)
                raise Fail('The half-finished download was moved away by something else while it was being written, '
                           'so nothing was put on the shelf. Check that book on the shelf before using it.')
            self.current['phase'] = 'verifying'
            self.state = 'verifying'
            self.write_status(force=True)
            expected = self.expected_sha256(item['url'])
            actual = self._sha256(part)
            if actual != expected:
                try:
                    os.remove(part)
                except OSError:
                    pass
                raise Fail('The download did not match Kiwix\'s checksum, so it was thrown away. '
                           'The file in service has not been touched.')
            removed = self._swap_in(item, part, final)
        else:
            # 17 Dec 2026: the book is already on the shelf, put there by something else (a copy from another station,
            # or by hand).  Never call it installed unchecked: it must match Kiwix's checksum, and if it doesn't it is
            # left exactly as it is and the download says so (14 Dec, go box: a damaged Gutenberg was logged
            # "installed" this way).
            self.current['phase'] = 'verifying'
            self.state = 'verifying'
            self.write_status(force=True)
            if self._sha256(final) != self.expected_sha256(item['url']):
                raise Fail('This book is already on the shelf (put there by a copy from another station or by hand), '
                           'but it does not match Kiwix\'s checksum, so it may be damaged. It was left as it is: '
                           'compare its size with the station it came from, or delete it and download it again.')
            try:
                os.remove(part)            # an old half-finished download of the same book is not needed any more
            except OSError:
                pass
            removed = []

        self._need_restart(item['folder'])
        stats = download_stats(item)
        self._log('installed', file=item['filename'], folder=item['folder'], size=item.get('size'),
                  replaced=removed, by=item.get('by'), **stats)
        self.q['history'].append(dict({'at': shared.utc_now(), 'filename': item['filename'], 'folder': item['folder'],
                                       'size': item.get('size'), 'replaced': removed, 'ok': True}, **stats))

    def work(self) -> None:
        """Go through the download list until it is empty or something stops it."""
        retries = 0
        while self.q['items'] and not self.q['paused']:
            item = self.q['items'][0]
            try:
                self.download(item)
            except Interrupted:
                item['status'] = 'queued'
                break
            except Retry as e:
                retries += 1
                item['tries'] = int(item.get('tries') or 0) + 1
                item['status'], item['error'] = 'waiting', str(e)
                self.state, self.message = 'waiting', 'Waiting to try again: %s' % e
                self._save_queue()
                self.write_status(force=True)
                if self.cfg.max_retries and retries >= self.cfg.max_retries:
                    self.q['paused'], self.q['pause_reason'] = True, 'Gave up after %d tries: %s' % (retries, e)
                    self._log('paused', detail=self.q['pause_reason'])
                    break
                # 22 Nov 2026 (QTH: Project Gutenberg kept timing out with 208 books waiting behind it): after
                # MOVE_TO_END_AFTER tries in a row, the book goes to the end of the list (its part file is kept, so
                # it carries on from there later) and the next one is tried.
                if retries >= MOVE_TO_END_AFTER and len(self.q['items']) > 1:
                    self.q['items'] = [i for i in self.q['items'] if i['id'] != item['id']] + [item]
                    item['status'] = 'queued'
                    item['error'] = 'Moved to the end of the list after %d tries (%s); it carries on from where it got to.' % (
                        retries, e)
                    self._log('moved_to_end', file=item['filename'], folder=item['folder'], detail=str(e))
                    retries = 0
                    self.current = None
                    self._save_queue()
                    self.write_status(force=True)
                    continue
                try:
                    self._wait(self.cfg.retry_seconds)
                except Interrupted:
                    break
                continue
            except Hold as e:
                item['status'] = 'queued'
                self.q['paused'], self.q['pause_reason'] = True, str(e)
                self._log('paused', detail=str(e))
                break
            except Fail as e:
                self._log('failed', file=item['filename'], folder=item['folder'], detail=str(e))
                self.q['history'].append({'at': shared.utc_now(), 'filename': item['filename'],
                                          'folder': item['folder'], 'ok': False, 'error': str(e)})
                self.q['items'] = [i for i in self.q['items'] if i['id'] != item['id']]
            else:
                self.q['items'] = [i for i in self.q['items'] if i['id'] != item['id']]
            retries = 0
            self.current = None
            self._save_queue()
            self.rescan()
            self._flush_restarts(batch=True)
            self.write_status(force=True)

        self.current = None
        self.q['history'] = self.q['history'][-50:]
        if self.q['paused']:
            self.state, self.message = 'paused', self.q['pause_reason']
        else:
            self.state, self.message = 'idle', ''
        self._save_queue()

    # --- the loop ---------------------------------------------------------------------

    _pending_check = False
    _last_scan = 0.0

    def run_once(self) -> None:
        """One pass: instructions, a check if one was asked for, then the list."""
        self.handle_requests()
        if self._pending_check:
            self._pending_check = False
            self.check()
        elif time.time() - self._last_scan > 600:
            # Notice ZIM files someone has added or removed by hand.
            self.rescan()
        self.work()
        self._flush_restarts()
        self.write_status(force=True)
        self.music_index()

    # --- lists for the public Info pages (2026-10-15) ------------------------

    MUSIC_EVERY = 600
    _music_at = 0.0
    _music_error = ''

    def music_index(self, force: bool = False) -> None:
        """Rewrite the Music tab's list every 10 minutes (see info_index.py)."""
        out = os.getenv('INFO_MUSIC_INDEX', '')
        root = os.getenv('INFO_MUSIC_ROOT', '/filebrowser/Music')
        if not out or (not force and time.time() - self._music_at < self.MUSIC_EVERY):
            return
        self._music_at = time.time()
        try:
            idx = info_index.write_music_index(root, out)
            self._music_error = ''
            self._music_count = (idx['songs'], idx['albums'], len(idx['artists']))
            docs_out = os.getenv('INFO_DOCS_INDEX', '')
            if docs_out:
                # Sections found by their tag file (2026-10-16), so a section made
                # in the Manager appears without changing any setting.
                docs_root = os.getenv('INFO_DOCS_ROOT', '/filebrowser')
                sections = info_index.discover_sections(docs_root, os.getenv('INFO_DOCS_FOLDERS', ''))
                d = info_index.write_docs_index(docs_root, sections, docs_out)
                self._docs_count = d['documents']
                hashes = os.getenv('INFO_DOCS_HASHES', '')
                if hashes:          # fingerprints for the Manager's duplicate check
                    info_index.update_hashes(docs_root, sections, hashes)
        except Exception as e:          # never stop the library for this
            detail = 'music list: %s: %s' % (type(e).__name__, e)
            if detail != self._music_error:
                self._music_error = detail
                self._log('error', detail=detail)

    def stalled_for(self, now: Optional[float] = None) -> float:
        return (now or time.time()) - self.alive

    def watchdog_check(self, now: Optional[float] = None) -> bool:
        """True (and logged) when the helper has done nothing for WATCHDOG_MINUTES: something is stuck (a
        download that hangs without timing out, a name lookup that never answers)."""
        if self.stalled_for(now) < self.cfg.watchdog_seconds:
            return False
        detail = ('the helper did nothing for %d minutes (stuck on %s); restarting itself. '
                  'A part-finished download carries on from where it got to.' % (
                      self.stalled_for(now) // 60, (self.current or {}).get('filename') or 'nothing in particular'))
        try:
            self._log('restarted_itself', detail=detail)
        except Exception:
            pass
        return True

    def start_watchdog(self) -> None:
        if self.cfg.watchdog_seconds <= 0:
            return

        def watch():
            while True:
                time.sleep(30)
                if self.watchdog_check():
                    os._exit(3)          # Docker starts it again (restart: unless-stopped)

        threading.Thread(target=watch, name='watchdog', daemon=True).start()

    def run_forever(self) -> None:
        self._log('started', detail='library at %s' % self.cfg.root)
        self.rescan()
        self.write_status(force=True)
        self.music_index(force=True)
        self.start_watchdog()
        while True:
            self.alive = time.time()
            try:
                self.run_once()
            except Exception as e:      # never die: log it and carry on
                self._log('error', detail='%s: %s' % (type(e).__name__, e))
                self.state, self.message = 'idle', 'Recovered from an error: %s' % e
                self.current = None
                try:
                    self.write_status(force=True)
                except OSError:
                    pass
            # Answer Pause and Resume within half a second, not at the next pass (2026-10-17).
            waited = 0.0
            while waited < self.cfg.poll_seconds:
                self.alive = time.time()
                try:
                    if any(n.endswith('.json') for n in os.listdir(self.files.requests)):
                        break
                except OSError:
                    pass
                self.sleep(0.5)
                waited += 0.5


if __name__ == '__main__':
    try:
        Helper().run_forever()
    except KeyboardInterrupt:
        sys.exit(0)
