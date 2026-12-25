"""Make a ZIM from a website (2026-10-16): the worker behind the Manager card.

The Manager's "Make a ZIM from a website" card drops a small request file in
``<state>/requests/``.  This program, in its own container, takes one job at
a time and runs Zimit (openZIM's website copier, a Docker image) for it as a
separate, short-lived container, so a crawl lasting hours never holds up the
forms or the library downloads.  It keeps going after the Manager page is
closed, and picks a running copy back up if this program itself restarts.

When Zimit finishes, the new ZIM goes onto the chosen shelf and that shelf's
Kiwix server is restarted so the book appears.  Nothing already on a shelf is
ever replaced: a name already used gets "-2", "-3" added.

Files (all in ``ZIM_STATE_DIR``, shared with the forms program):
    requests/<id>.json   a new job, written by the Manager
    cancel/<id>          "stop this job", written by the Manager
    control/<id>         "pause", "resume", "up" or "down" for one job, and
    control/_all         "hold" or "release" for "Pause all downloads"
                         (2026-10-16), written by the Manager
    jobs.json            every job and how it went, written only here
    status.json          this program's heartbeat and readiness
The library log (``../library_log.jsonl``) gets a line for each job's result.

Docker is reached through its socket.  This program only ever creates
containers from the one Zimit image it is configured with, named
``zim-maker-job-<id>``, and only ever stops or removes containers with that
name; it restarts only the Kiwix servers named in library_shelves.json.
"""

import http.client
import json
import os
import re
import shutil
import socket
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import library_shared as shared

JOB_ID_RE = re.compile(r'^[a-z0-9]{6,32}$')
CONTROL_ACTIONS = ('pause', 'resume', 'up', 'down', 'forget')   # forget: clear a finished copy off the list (2026-10-18)
ALL_ACTIONS = ('hold', 'release', 'forget_finished')
FINISHED = ('done', 'failed', 'cancelled')
# Exit codes of a container stopped from outside (docker stop / a server or Docker restart): 137 = killed, 143 = stopped.
RESTART_CODES = (137, 143)
SCOPES = ('prefix', 'host', 'page')
CONTAINER_PREFIX = 'zim-maker-job-'
# 22 Nov 2026 (QTH: five YouTube copies failed one after another in a short YouTube block): after this many YouTube
# copies fail in a row, no YouTube copy starts for YT_PAUSE_HOURS (website copies carry on); the card says so.
YT_FAIL_STREAK = 2
YT_PAUSE_HOURS = 6
# 28 Nov 2026: YouTube's "Sign in to confirm you're not a bot" means it is refusing this server's internet address.
# Pulling more only makes the block last longer, so a copy that keeps getting it is stopped at once and YouTube
# copies rest for a day.
YT_BOT_RE = re.compile(r"Sign in to confirm|confirm you.?re not a bot", re.I)
YT_BOT_LIMIT = 3
YT_BOT_PAUSE_HOURS = 24
YT_BOT_WHY = ('YouTube is refusing this server ("Sign in to confirm you\'re not a bot"). It does this to an '
              'internet address that has downloaded a lot. YouTube copies now rest for %d hours; then try ONE '
              'channel. If it keeps happening, see "YouTube says not a bot" in the user guide.' % YT_BOT_PAUSE_HOURS)
# The copier's own words for why it stopped, picked from the end of its log (instead of only "code 1").
REASON_RE = re.compile(r'(More than half of videos failed[^\n]*|[^\n]*(?:ERROR|Error|Exception|FAILED|failed)[^\n]*)')


def kind_of(job: Dict) -> str:
    return 'youtube' if job.get('kind') == 'youtube' else 'website'


def tail_reason(tail: str) -> str:
    """The last line in a copier's log that says what went wrong, cut short; '' if none."""
    found = [m.group(0).strip() for m in REASON_RE.finditer(tail or '')]
    found = [f for f in found if f and not f.startswith('INFO')]
    if not found:
        return ''
    line = re.sub(r'^\[?[\d:\- ,.TZ]+\]?\s*', '', found[-1])        # drop a leading time stamp
    return line[:200]

# Signs in a copier's log that it is not really downloading (2026-10-18: a YouTube copy ran 47 hours
# with stale DNS, skipping every video with "Failed to resolve 'www.youtube.com'").
HEALTH_SIGNS = [
    # (code, level, at least this many in the last lines, pattern, plain words)
    ('dns', 'stuck', 3, re.compile(r'Failed to resolve|Temporary failure in name resolution|Name or service not known|'
                                   r'getaddrinfo failed|Could not resolve host|No address associated with hostname', re.I),
     'it cannot look up internet addresses (DNS), so every %s is failing. If the internet is up, Cancel and '
     'start the copy again (a new copy gets the server\'s current DNS).'),
    ('blocked', 'warn', 3, re.compile(r'HTTP Error 429|Too Many Requests|Sign in to confirm|confirm you.?re not a bot|'
                                      r'HTTP Error 403|rate.?limit', re.I),
     'YouTube is refusing or slowing the downloads (too many requests / sign-in check). It may recover by itself; '
     'if it lasts, pause it and try again later.'),
    ('network', 'warn', 5, re.compile(r'Network is unreachable|Connection refused|Connection reset|Read timed out|'
                                      r'timed out|Connection aborted|net::ERR_', re.I),
     'the internet connection keeps failing. Check the internet; the copy carries on when it is back.'),
    ('failing', 'warn', 5, re.compile(r'could not be downloaded|Unable to download|ERROR:', re.I),
     'many %ss are failing to download; the finished copy will be missing them.'),
]


def utc_now() -> str:
    return shared.utc_now()


def slug(text: str, limit: int = 40) -> str:
    s = re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')
    return s[:limit].strip('-') or 'website'


# --- Docker, through its socket -----------------------------------------------

class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float = 30):
        super().__init__('localhost', timeout=timeout)
        self._path = path

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._path)
        self.sock = sock


class DockerError(Exception):
    pass


class Docker:
    """The few Docker calls this needs.  Tests replace it with a fake."""

    def __init__(self, socket_path: str):
        self.path = socket_path

    def available(self) -> bool:
        try:
            return bool(self.path) and os.path.exists(self.path) and not os.path.isfile(self.path) \
                and not os.path.isdir(self.path)
        except OSError:
            return False

    def _call(self, method: str, url: str, body=None, timeout: float = 30) -> Tuple[int, bytes]:
        try:
            conn = _UnixHTTPConnection(self.path, timeout=timeout)
            headers = {'Content-Type': 'application/json'} if body is not None else {}
            conn.request(method, url, body=json.dumps(body) if body is not None else None, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            conn.close()
            return resp.status, data
        except (OSError, http.client.HTTPException) as e:
            raise DockerError(str(e))

    def image_present(self, image: str) -> bool:
        status, _ = self._call('GET', '/images/%s/json' % urllib.parse.quote(image, safe=''))
        return status == 200

    def pull(self, image: str) -> str:
        """Fetch an image from its registry (needs internet).  '' when it worked, else why not (12 Dec 2026)."""
        repo, _, tag = image.rpartition(':') if ':' in image.split('/')[-1] else (image, '', 'latest')
        try:
            conn = _UnixHTTPConnection(self.path, timeout=3600)
            conn.request('POST', '/images/create?fromImage=%s&tag=%s' % (urllib.parse.quote(repo, safe=''), urllib.parse.quote(tag)))
            resp = conn.getresponse()
            last = ''
            for line in resp:                     # Docker streams one JSON line per step
                try:
                    d = json.loads(line.decode('utf-8', 'replace'))
                except ValueError:
                    continue
                if d.get('error'):
                    last = str(d['error'])[:200]
            conn.close()
        except (OSError, http.client.HTTPException) as e:
            return str(e)[:200]
        if resp.status != 200:
            return 'Docker said %s' % resp.status
        return last

    def load(self, path: str) -> str:
        """Load an image from a saved .tar (docker save).  '' when it worked, else why not (12 Dec 2026)."""
        try:
            size = os.path.getsize(path)
            conn = _UnixHTTPConnection(self.path, timeout=3600)
            with open(path, 'rb') as f:
                conn.request('POST', '/images/load?quiet=1', body=f,
                             headers={'Content-Type': 'application/x-tar', 'Content-Length': str(size)})
                resp = conn.getresponse()
                data = resp.read()
            conn.close()
        except (OSError, http.client.HTTPException) as e:
            return str(e)[:200]
        if resp.status != 200:
            return 'Docker said %s' % resp.status
        text = data.decode('utf-8', 'replace')
        return text[:200] if '"error"' in text else ''

    def create(self, name: str, config: Dict) -> str:
        status, data = self._call('POST', '/containers/create?name=%s' % urllib.parse.quote(name), config)
        if status != 201:
            raise DockerError('Docker would not create the copier (%s): %s' % (status, data[:300].decode('utf-8', 'replace')))
        return json.loads(data.decode('utf-8'))['Id']

    def start(self, cid: str) -> None:
        status, data = self._call('POST', '/containers/%s/start' % cid)
        if status not in (204, 304):
            raise DockerError('Docker would not start the copier (%s): %s' % (status, data[:300].decode('utf-8', 'replace')))

    def inspect(self, cid: str) -> Optional[Dict]:
        status, data = self._call('GET', '/containers/%s/json' % cid)
        if status == 404:
            return None
        if status != 200:
            raise DockerError('Docker answered %s' % status)
        return json.loads(data.decode('utf-8'))

    def logs(self, cid: str, tail=40) -> str:
        status, data = self._call('GET', '/containers/%s/logs?stdout=1&stderr=1&tail=%s' % (cid, tail))
        if status != 200:
            return ''
        return demux(data)

    def cpu_seconds(self, cid: str) -> Optional[float]:
        """Processor time the copier has used so far, in seconds (None if Docker won't say)."""
        status, data = self._call('GET', '/containers/%s/stats?stream=false&one-shot=true' % cid, timeout=30)
        if status != 200:
            return None
        try:
            return int(json.loads(data.decode('utf-8'))['cpu_stats']['cpu_usage']['total_usage']) / 1e9
        except (ValueError, KeyError, TypeError):
            return None

    def stop(self, cid: str) -> None:
        self._call('POST', '/containers/%s/stop?t=30' % cid, timeout=60)

    def pause(self, cid: str) -> None:
        # Docker freezes every process in the copier where it stands.
        status, data = self._call('POST', '/containers/%s/pause' % cid)
        if status not in (204, 304, 409):           # 409: already paused
            raise DockerError('Docker would not pause the copier (%s): %s' % (status, data[:200].decode('utf-8', 'replace')))

    def unpause(self, cid: str) -> None:
        status, data = self._call('POST', '/containers/%s/unpause' % cid)
        if status not in (204, 304, 409):           # 409: not paused
            raise DockerError('Docker would not carry on the copier (%s): %s' % (status, data[:200].decode('utf-8', 'replace')))

    def remove(self, cid: str) -> None:
        self._call('DELETE', '/containers/%s?force=1' % cid)

    def restart(self, name: str) -> Tuple[bool, str]:
        try:
            status, data = self._call('POST', '/containers/%s/restart?t=10' % name, timeout=60)
        except DockerError as e:
            return False, str(e)
        return (status in (200, 204)), ('' if status in (200, 204) else 'Docker answered %s' % status)


def demux(data: bytes) -> str:
    """Docker's log stream has an 8-byte header before each piece (no TTY)."""
    out, i = [], 0
    while i + 8 <= len(data) and data[i] in (0, 1, 2) and data[i + 1:i + 4] == b'\x00\x00\x00':
        size = int.from_bytes(data[i + 4:i + 8], 'big')
        out.append(data[i + 8:i + 8 + size])
        i += 8 + size
    if i < len(data):           # not framed (or a TTY): keep it as it is
        out.append(data[i:])
    return b''.join(out).decode('utf-8', 'replace')


# --- settings -----------------------------------------------------------------

class Config:
    def __init__(self, env=None):
        env = os.environ if env is None else env
        get = lambda k, d='': (env.get(k) or d)
        self.state_dir = get('ZIM_STATE_DIR', '/app/submissions/manager/library/zim')
        self.library = get('ZIM_LIBRARY', '/library')
        # Where Zimit works (inside the library's disk, so the finished file
        # is moved onto its shelf in an instant); the same folder as the
        # Docker host sees it, for Zimit's own container.
        self.work = get('ZIM_WORK', '/library/.zim-maker')
        self.work_host = get('ZIM_WORK_HOST', '')
        self.image = get('ZIMIT_IMAGE', 'ghcr.io/openzim/zimit:3.1.3')
        # YouTube channels and playlists (2026-10-16): openZIM's youtube2zim,
        # with a YouTube Data API key kept in a file only this program reads.
        self.youtube_image = get('YOUTUBE_IMAGE', 'ghcr.io/openzim/youtube:latest')
        # 12 Dec 2026: every full station gets both programs by itself: from the Recovery Kit's saved programs
        # (no internet needed), else from the internet; looked at on start and every few hours.
        self.kit_images = get('ZIM_KIT_IMAGES', '/kit-images')
        self.fetch_every = float(get('ZIM_FETCH_EVERY_HOURS', '6')) * 3600
        self.secrets = get('ZIM_SECRETS', '/secrets')
        self.socket = get('ZIM_DOCKER_SOCKET', '/var/run/docker.sock')
        self.shelves_file = get('LIBRARY_SHELVES_FILE',
                                os.path.join(os.path.dirname(os.path.abspath(__file__)), 'library_shelves.json'))
        self.min_free = int(float(get('ZIM_MIN_FREE_GB', '20')) * 1e9)
        # 2026-10-30 : a website copy with fewer real pages than this is not put on a shelf.
        self.min_pages = max(1, int(get('ZIM_MIN_PAGES', '3') or 3))
        self.cpus = float(get('ZIM_CPUS', '2'))
        self.memory = int(float(get('ZIM_MEMORY_GB', '4')) * 1024 ** 3)
        self.workers = int(get('ZIM_WORKERS', '2'))
        # YouTube copies (2026-10-19): videos fetched at a time, and keep YouTube's own small MP4 as it is.
        # 28 Nov 2026: one video at a time (was 2), with a pause between videos, so YouTube is less likely to
        # block the server ("not a bot").
        self.yt_concurrency = max(1, int(get('ZIM_YT_CONCURRENCY', '1')))
        self.yt_sleep = get('ZIM_YT_SLEEP', '5:20')               # seconds between videos, "least:most" ('' = none)
        # 28 Nov 2026: bring the copy's downloader (yt-dlp) up to date as each copy starts: YouTube changes often
        # and the copier image is only rebuilt now and then (the QTH's was a year old).  Needs internet, which
        # a copy needs anyway; if it fails the copy runs with the downloader in the image.
        self.yt_update = get('ZIM_YT_UPDATE', '1') not in ('0', 'no', 'false')
        # 28 Nov 2026: at most one YouTube channel or playlist STARTS per this many hours, however many are on the
        # list, so a station never pulls enough to be blocked ("not a bot").  0 turns the limit off.  Retry on a
        # YouTube copy starts it now (the admin means to try now).
        self.yt_spacing_hours = max(0.0, float(get('ZIM_YT_SPACING_HOURS', '24') or 0))
        self.yt_skip_reencode = get('ZIM_YT_SKIP_REENCODE', '1') not in ('0', 'no', 'false')
        self.poll = float(get('ZIM_POLL_SECONDS', '5'))
        self.keep_jobs = int(get('ZIM_KEEP_JOBS', '5'))     # finished copies kept on the list (2026-10-18: 30 -> 5)
        # Health check of a running copy (2026-10-18): how often, and how long with nothing downloaded
        # before it is called stuck.
        self.health_every = float(get('ZIM_HEALTH_SECONDS', '60'))
        self.stall_minutes = float(get('ZIM_STALL_MINUTES', '30'))


# Longest one video may take to re-encode before the copy is called stuck (2026-10-18).


def yt_format(height: int) -> str:
    """yt-dlp format: H.264 MP4 up to `height` (plays everywhere, no re-encoding needed), then anything
    up to that height except AV1 (slow to decode on small processors), then whatever there is."""
    h = int(height)
    return ('bv*[height<=%d][vcodec^=avc1]+ba[ext=m4a]/b[height<=%d][ext=mp4]/'
            'bv*[vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]/'
            'bv*[height<=%d][vcodec!^=av01]+ba/b[height<=%d]/bv*+ba/b' % (h, h, h, h))


# Run inside the copy's own container before youtube2zim (see youtube_command).  Reads the format from
# the Y2Z_FORMAT setting the container is started with.
# Run inside the copy's own container before youtube2zim (see youtube_command), in this order:
#   1. (Y2Z_UPDATE) bring yt-dlp up to date, with its JavaScript helper (28 Nov 2026);
#   2. change youtube2zim's yt-dlp options (Y2Z_PATCH, below): the format, a pause between videos, the cookies file;
#      1 Dec 2026: also the least pause between every request YouTube answers (was 1 s).  yt-dlp's pause between
#      videos only comes before a download, so on the QTH (30 Nov) videos YouTube refused were tried every 3 s.
#   3. (Y2Z_HANDLE) look up the channel ID behind an @name (28 Nov 2026);
#   4. run youtube2zim.
YT_OPTIONS_PATCH = (
    "import os,youtube2zim.scraper as s\n"
    "p=s.__file__;t=open(p).read()\n"
    "o=chr(34)+'format'+chr(34)+': '+chr(34)+'bestvideo*+bestaudio/best'+chr(34)\n"
    "f=os.environ.get('Y2Z_FORMAT','')\n"
    "x='';w=[]\n"
    "sl=os.environ.get('Y2Z_SLEEP','')\n"
    "if sl:\n"
    "    a,_,b=sl.partition(':');a=int(a or 0);b=max(a,int(b or a))\n"
    "    x+=', \"sleep_interval\": %d, \"max_sleep_interval\": %d, \"sleep_interval_requests\": %d' % (a,b,max(1,a))\n"
    "    w.append('a pause of %d-%d seconds between videos, %d between requests' % (a,b,max(1,a)))\n"
    "c=os.environ.get('Y2Z_COOKIES','')\n"
    "if c and os.path.exists(c):\n"
    "    x+=', \"cookiefile\": %r' % c\n"
    "    w.append('signed in with the saved YouTube cookies')\n"
    "ok=bool(f) and o in t\n"
    "ok and open(p,'w').write(t.replace(o,chr(34)+'format'+chr(34)+': '+repr(f)+x))\n"
    "print('FORMAT CHANGED: '+f+(' ('+', '.join(w)+')' if w else '') if ok else 'FORMAT NOT CHANGED (copy runs the old way)')\n")
YT_FORMAT_PATCH = (
    'if [ -n "$Y2Z_UPDATE" ]; then if pip install -q -U "yt-dlp[default]" deno >/dev/null 2>&1; '
    'then echo "DOWNLOADER UPDATED: yt-dlp $(python3 -m yt_dlp --version)"; '
    'else echo "DOWNLOADER UPDATE FAILED (using the one in the image)"; fi; fi; '
    'python3 -c "$Y2Z_PATCH"; '
    'if [ -n "$Y2Z_HANDLE" ]; then ID=$(python3 -c "$Y2Z_RESOLVE" "$@"); n=; for a; do shift; '
    'if [ "$n" = 1 ]; then a="$ID"; n=; fi; [ "$a" = "--id" ] && n=1; set -- "$@" "$a"; done; fi; exec "$@"')

# 28 Nov 2026: an @name address is a YouTube "handle", which is not the same as the channel's old user name, so
# youtube2zim (which only knows channel IDs, user names and playlists) failed with "Invalid playlistId" for
# @MikeHaduckMasonry.  The copy's own container (the copier itself has no network) asks the YouTube API for the
# channel ID behind the handle just before youtube2zim starts, and puts it after --id.  If the lookup fails it
# says so in the log and keeps the name, which is what happened before.  The key is read from the --api-key
# argument and never printed.
YT_RESOLVE = (
    "import json,os,sys,urllib.parse,urllib.request\n"
    "h=os.environ.get('Y2Z_HANDLE','');a=sys.argv[1:]\n"
    "k=a[a.index('--api-key')+1] if '--api-key' in a and a.index('--api-key')+1<len(a) else ''\n"
    "i=h\n"
    "try:\n"
    "    u='https://www.googleapis.com/youtube/v3/channels?part=id&forHandle='+urllib.parse.quote('@'+h)+'&key='+urllib.parse.quote(k)\n"
    "    d=json.load(urllib.request.urlopen(u,timeout=30))\n"
    "    i=((d.get('items') or [{}])[0].get('id')) or h\n"
    "    print(('CHANNEL FOUND: @%s is %s' % (h,i)) if i!=h else ('NO CHANNEL FOR @%s, trying the name as it is' % h),file=sys.stderr)\n"
    "except Exception as e:\n"
    "    print('CHANNEL LOOKUP FAILED for @%s (%s), trying the name as it is' % (h,type(e).__name__),file=sys.stderr)\n"
    "print(i)\n")
_YT_CHANNEL_ID = re.compile(r'^UC[A-Za-z0-9_-]{22}$')


def youtube_handle(text: str) -> str:
    """The handle (without @) when the address is a channel's @name or a bare name, else '' (a channel ID or a
    playlist is used as it is)."""
    yid, why = youtube_id(text)
    if why or _YT_CHANNEL_ID.match(yid):
        return ''
    t = (text or '').strip()
    if '://' in t or t.startswith(('youtube.com', 'www.youtube.com', 'm.youtube.com')):
        try:
            parts = urllib.parse.urlsplit(t if '://' in t else 'https://' + t)
        except ValueError:
            return ''
        if urllib.parse.parse_qs(parts.query).get('list'):
            return ''
        segs = [x for x in parts.path.split('/') if x]
        return yid if segs and segs[0].startswith('@') else ''
    return yid

ENCODE_LIMIT_MINUTES = float(os.environ.get('ZIM_ENCODE_LIMIT_MINUTES', '180'))
# 2026-11-20: while a website copy builds or finishes its book it downloads nothing, so "nothing new on
# disk" is not enough to call it stuck: it is still working while its processor is busy, at least this
# share of one core on average between two checks.
BUSY_SHARE = float(os.environ.get('ZIM_BUSY_SHARE', '0.05'))

# --- the worker ---------------------------------------------------------------

class Maker:
    def __init__(self, cfg: Optional[Config] = None, docker=None, clock=time.time):
        self.cfg = cfg or Config()
        self.docker = docker or Docker(self.cfg.socket)
        self.clock = clock
        for sub in ('requests', 'cancel', 'control'):
            os.makedirs(os.path.join(self.cfg.state_dir, sub), exist_ok=True)
        self.jobs_path = os.path.join(self.cfg.state_dir, 'jobs.json')
        self.status_path = os.path.join(self.cfg.state_dir, 'status.json')
        saved = shared.read_json(self.jobs_path, {}) or {}
        self.jobs: List[Dict] = saved.get('jobs', [])
        # "Pause all downloads" (2026-10-16): {'by', 'at'} while held, else None.
        self.hold: Optional[Dict] = saved.get('hold') or None
        self.yt_pause: Optional[Dict] = saved.get('yt_pause') or None
        # When the last YouTube copy started (epoch seconds), kept even after the list is cleared (28 Nov 2026).
        self.yt_last_start: float = float(saved.get('yt_last_start') or 0)
        self.library_files = shared.Files(os.path.dirname(self.cfg.state_dir.rstrip('/')))
        self._images: Dict[str, Tuple[bool, float]] = {}
        self.fetch: Dict[str, Dict] = {}            # image -> {'state', 'note', 'at'} (12 Dec 2026)
        self._fetch_thread = None

    # files

    def save(self) -> None:
        done = [j for j in self.jobs if j['state'] in ('done', 'failed', 'cancelled')]
        if len(done) > self.cfg.keep_jobs:            # forget the oldest finished ones
            drop = {id(j) for j in done[:len(done) - self.cfg.keep_jobs]}
            self.jobs = [j for j in self.jobs if id(j) not in drop]
        shared.write_json(self.jobs_path, {'jobs': self.jobs, 'hold': self.hold, 'yt_pause': self.yt_pause,
                                           'yt_last_start': self.yt_last_start})

    def log(self, event: str, **fields) -> None:
        try:
            shared.append_log(self.library_files, event, **fields)
        except OSError:
            pass

    def shelves(self) -> Dict[str, Dict]:
        data = shared.read_json(self.cfg.shelves_file, []) or []
        return {s['folder']: s for s in data if isinstance(s, dict) and s.get('folder')}

    def image_ready(self, image: str = '') -> bool:
        image = image or self.cfg.image
        ok, at = self._images.get(image, (False, None))
        if at is None or self.clock() - at > 300:
            try:
                ok = self.docker.available() and self.docker.image_present(image)
            except DockerError:
                ok = False
            self._images[image] = (ok, self.clock())
        return bool(ok)

    @staticmethod
    def kit_tar_name(image: str) -> str:
        """The Recovery Kit helper's name for a saved image (recovery_helper.safe_name + .tar)."""
        text = re.sub(r'[^A-Za-z0-9._+-]+', '_', image).strip('._')
        return (text[:120] or 'file') + '.tar'

    def ensure_images(self, wait: bool = False) -> None:
        """Both copier programs on this station, with no one typing anything (12 Dec 2026).  In the background, so
        the rest of the copier keeps answering; the card shows what happened."""
        if self._fetch_thread is not None and self._fetch_thread.is_alive():
            return
        now = self.clock()
        todo = []
        for image in (self.cfg.image, self.cfg.youtube_image):
            f = self.fetch.get(image) or {}
            if self.image_ready(image):
                continue
            if f.get('state') == 'failed' and now - float(f.get('t') or 0) < self.cfg.fetch_every:
                continue
            todo.append(image)
        if not todo or not self.docker.available():
            return

        def work():
            try:
                fetch_all()
            except Exception as e:            # never let a fetch take the copier down
                for image in todo:
                    if (self.fetch.get(image) or {}).get('state') == 'getting':
                        self.fetch[image] = {'state': 'failed', 'note': 'could not get it (%s); tries again in a few hours'
                                             % str(e)[:120], 'at': utc_now(), 't': self.clock()}

        def fetch_all():
            for image in todo:
                self.fetch[image] = {'state': 'getting', 'note': 'getting it now', 'at': utc_now(), 't': self.clock()}
                tar = os.path.join(self.cfg.kit_images, self.kit_tar_name(image))
                why = ''
                if os.path.isfile(tar):
                    self.fetch[image]['note'] = 'loading it from the Recovery Kit (no internet needed)'
                    why = self.docker.load(tar)
                    if not why:
                        self._images.pop(image, None)
                        if self.image_ready(image):
                            self.fetch[image] = {'state': 'ok', 'note': 'loaded from the Recovery Kit', 'at': utc_now(), 't': self.clock()}
                            self.log('zim_image', detail='%s loaded from the Recovery Kit' % image)
                            continue
                self.fetch[image]['note'] = 'fetching it from the internet (about 1 to 2 GB)'
                why = self.docker.pull(image) or ''
                self._images.pop(image, None)
                if not why and self.image_ready(image):
                    self.fetch[image] = {'state': 'ok', 'note': 'fetched from the internet', 'at': utc_now(), 't': self.clock()}
                    self.log('zim_image', detail='%s fetched from the internet' % image)
                else:
                    self.fetch[image] = {'state': 'failed', 'at': utc_now(), 't': self.clock(),
                                         'note': 'not here yet: it comes by itself when this station has internet, or '
                                                 'with the Recovery Kit from another station (tries again in a few hours)'
                                                 + (' [%s]' % why[:120] if why else '')}
                    self.log('error', detail='could not get %s: %s' % (image, why or 'not found after fetching'))

        import threading
        self._fetch_thread = threading.Thread(target=work, daemon=True)
        self._fetch_thread.start()
        if wait:
            self._fetch_thread.join()

    def _key_path(self) -> str:
        return os.path.join(self.cfg.secrets, 'youtube_api_key')

    def youtube_key(self) -> str:
        try:
            with open(self._key_path(), encoding='utf-8') as f:
                return f.read().strip()
        except OSError:
            return ''

    def free_bytes(self) -> int:
        try:
            st = os.statvfs(self.cfg.library)
            return st.f_bavail * st.f_frsize
        except OSError:
            return 0

    def write_status(self) -> None:
        shared.write_json(self.status_path, {
            'at': utc_now(), 'docker': self.docker.available(), 'image': self.cfg.image,
            'image_ready': self.image_ready(), 'free_bytes': self.free_bytes(), 'min_free_bytes': self.cfg.min_free,
            'work_host_set': bool(self.cfg.work_host),
            'youtube_image': self.cfg.youtube_image, 'youtube_ready': self.image_ready(self.cfg.youtube_image),
            'fetch': {k: {kk: vv for kk, vv in v.items() if kk != 't'} for k, v in self.fetch.items()},
            'youtube_key_set': bool(self.youtube_key()),
            'youtube_cookies_set': os.path.exists(self._cookies_path()),
            'hold': self.hold, 'yt_pause': self.yt_pause,
            'yt_spacing_hours': self.cfg.yt_spacing_hours,
            'yt_next_start': self._iso(self.yt_next_start()) if self.yt_next_start() > self.clock() else '',
        })

    # requests in

    def take_requests(self) -> None:
        folder = os.path.join(self.cfg.state_dir, 'requests')
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if not name.endswith('.json'):
                continue
            req = shared.read_json(path, None)
            try:
                os.remove(path)
            except OSError:
                pass
            problem = check_request(req, self.shelves())
            if problem:
                self.log('refused', detail='copy to the library: %s' % problem)
                continue
            if any(j['id'] == req['id'] for j in self.jobs):
                continue
            job = {k: req.get(k) for k in ('id', 'kind', 'url', 'title', 'folder', 'scope', 'depth', 'pages',
                                           'since', 'small', 'by')}
            job.update({'state': 'queued', 'queued_at': utc_now(), 'progress': {}, 'error': ''})
            if req.get('retry_of') and job.get('kind') == 'youtube':
                job['now'] = True                 # 28 Nov 2026: Retry also skips the one-a-day wait
            if req.get('retry_of') and job.get('kind') == 'youtube' and self.yt_pause:
                self.yt_pause = None              # 22 Nov 2026: an admin pressed Retry: they want to try now
                self.log('zim_resumed', detail='YouTube copies carry on (Retry pressed)', by=job.get('by', ''))
            self.jobs.append(job)
            self.log('zim_queued', detail='%s (%s), on %s' % (job['title'], job['url'], job['folder']), by=job['by'])
        self.save()

    def take_cancels(self) -> None:
        folder = os.path.join(self.cfg.state_dir, 'cancel')
        for name in sorted(os.listdir(folder)):
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass
            for job in self.jobs:
                if job['id'] == name and job['state'] in ('queued', 'running'):
                    if job['state'] == 'running' and job.get('container'):
                        try:
                            if job.get('paused'):
                                self.docker.unpause(job['container'])
                            self.docker.stop(job['container'])
                            self.docker.remove(job['container'])
                        except DockerError:
                            pass
                    self._clean(job)
                    job.update({'state': 'cancelled', 'finished_at': utc_now()})
                    self.log('zim_cancelled', detail=job['title'])
        self.save()

    def take_controls(self) -> None:
        """Pause, resume, move up or down one job; hold or release them all."""
        folder = os.path.join(self.cfg.state_dir, 'control')
        for name in sorted(os.listdir(folder), key=lambda n: os.path.getmtime(os.path.join(folder, n))
                           if os.path.exists(os.path.join(folder, n)) else 0):
            path = os.path.join(folder, name)
            try:
                with open(path, encoding='utf-8') as f:
                    words = f.read().split()
                os.remove(path)
            except OSError:
                continue
            action = words[0] if words else ''
            by = words[1][:40] if len(words) > 1 else ''
            if name == '_all' and action == 'forget_finished':
                gone = [j for j in self.jobs if j['state'] in FINISHED]
                self.jobs = [j for j in self.jobs if j['state'] not in FINISHED]
                if gone:
                    self.log('zim_cleared', detail='%d finished cop%s cleared from the list' % (
                        len(gone), 'y' if len(gone) == 1 else 'ies'), by=by)
            elif name == '_all' and action in ALL_ACTIONS:
                self._hold(action == 'hold', by)
            elif JOB_ID_RE.match(name) and action in CONTROL_ACTIONS:
                job = next((j for j in self.jobs if j['id'] == name), None)
                if job is None:
                    continue
                if action == 'forget':
                    if job['state'] in FINISHED:          # never a queued or running copy
                        self.jobs = [j for j in self.jobs if j is not job]
                elif action in ('up', 'down'):
                    self._move(job, -1 if action == 'up' else 1)
                else:
                    self._pause(job, action == 'pause', by)
        self.save()

    def _pause(self, job: Dict, pause: bool, by: str = '', everything: bool = False) -> None:
        if job['state'] != 'running' or not job.get('container') or bool(job.get('paused')) == pause:
            return
        try:
            (self.docker.pause if pause else self.docker.unpause)(job['container'])
        except DockerError as e:
            self.log('error', detail='could not %s "%s": %s' % ('pause' if pause else 'resume', job['title'], e))
            return
        if pause:
            job.update({'paused': True, 'paused_at': utc_now(), 'paused_by': by, 'paused_by_all': everything})
            self.log('zim_paused', detail=job['title'], by=by)
        else:
            for k in ('paused', 'paused_at', 'paused_by', 'paused_by_all'):
                job.pop(k, None)
            if (job.get('health') or {}).get('code') == 'disk':
                job['health'] = {}
            self.log('zim_resumed', detail=job['title'], by=by)

    def _hold(self, hold: bool, by: str = '') -> None:
        running = [j for j in self.jobs if j['state'] == 'running']
        if hold:
            if not self.hold:
                self.hold = {'by': by, 'at': utc_now()}
            for r in running:
                if not r.get('paused'):
                    self._pause(r, True, by, everything=True)
        else:
            self.hold = None
            for r in running:
                if r.get('paused'):
                    self._pause(r, False, by)

    def _move(self, job: Dict, step: int) -> None:
        """Move a waiting job one place up or down among the waiting ones."""
        if job['state'] != 'queued':
            return
        waiting = [i for i, j in enumerate(self.jobs) if j['state'] == 'queued']
        here = waiting.index(self.jobs.index(job))
        there = here + step
        if 0 <= there < len(waiting):
            a, b = waiting[here], waiting[there]
            self.jobs[a], self.jobs[b] = self.jobs[b], self.jobs[a]

    # running

    def _work(self, job: Dict) -> str:
        return os.path.join(self.cfg.work, job['id'])

    def _clean(self, job: Dict) -> None:
        shutil.rmtree(self._work(job), ignore_errors=True)

    def command(self, job: Dict) -> List[str]:
        if job.get('kind') == 'youtube':
            return self.youtube_command(job)
        host = urllib.parse.urlsplit(job['url']).hostname or ''
        when = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        # --name is REQUIRED (2026-10-18): Zimit 3.1.3 has no --name of its own, but it hands every option it
        # doesn't know to warc2zim 2.3.1, where --name is required, and it tests warc2zim's options before
        # crawling.  Without it every website copy stopped after a second with "code 2"
        # (EXIT_CODE_WARC2ZIM_CHECK_FAILED).  The finished file is still renamed when it goes onto its shelf.
        cmd = ['zimit', '--seeds', job['url'], '--name', job.get('stem') or 'local_%s' % slug(job['title']),
               # The ZIM's own title and description have short limits.
               '--title', job['title'][:30], '--description', ('Copy of %s made %s' % (host, when))[:80],
               '--scopeType', job['scope'], '--pageLimit', str(job['pages']),
               '--workers', str(self.cfg.workers),
               # 2026-10-19: Zimit's defaults also play every video on a page (autoplay) and wait up to
               # 90 s per page; this keeps the rest (scrolling, lazy images, site fixes) and caps the wait.
               '--behaviors', 'autofetch,autoscroll,siteSpecific', '--behaviorTimeout', '30',
               # Stop crawling (and still make the ZIM) before the room kept for messages is reached.  Half
               # the spare room: the crawl's WARC files and the ZIM made from them are on the disk together.
               '--sizeSoftLimit', str(max(1, (self.free_bytes() - max(self.cfg.min_free,
                                                                       shared.message_reserve(self.cfg.library))) // 2)),
               '--output', '/output', '--zimit-progress-file', '/output/progress.json',
               # 2026-11-20: and the second step's own count (entries written into the book), so the card
               # can say which step it is on and how far along (see _read_progress).
               '--warc2zim-progress-file', '/output/build-progress.json']
        if job['scope'] != 'page':
            cmd[cmd.index('--pageLimit'):cmd.index('--pageLimit')] = ['--depth', str(job['depth'])]
        return cmd

    def youtube_command(self, job: Dict) -> List[str]:
        """youtube2zim (openZIM, checked against its --help on 2026-10-16 and its source on 2026-10-19).

        2026-10-19: youtube2zim always asks YouTube for the best copy ("bestvideo*+bestaudio/best",
        hard-coded), so even a "smaller" copy downloaded 4K AV1 (over 1 GB a video) and then spent about
        45 minutes a video shrinking it to 480 px wide.  Now:
          * YouTube is asked for an H.264 MP4 of at most 360p ("smaller") or 720p (unticked), which YouTube
            already has, and it goes into the ZIM as it is (--skip-reencoding): no re-encoding at all;
          * MP4/H.264 plays on every phone and tablet, including old iPads and iPhones that cannot play
            WebM at all;
          * two videos are fetched at a time (--concurrency 2).
        The format is changed inside the copy's own throwaway container just before it starts (the
        format line is not an option of youtube2zim); if a future youtube2zim no longer has that line
        the copy still runs, the old way, and the log says "FORMAT NOT CHANGED".
        """
        yid = youtube_id(job['url'])[0]
        when = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        cmd = ['youtube2zim', '--id', yid, '--api-key', self.youtube_key(), '--name', job['stem'],
               '--title', job['title'][:30], '--description', ('YouTube videos, copied %s' % when)[:80],
               '--format', 'mp4', '--output', '/output', '--tmp-dir', '/output/tmp',
               '--stats-filename', '/output/stats.json',
               '--concurrency', str(self.cfg.yt_concurrency)]
        if job.get('small', True):
            cmd.append('--low-quality')
        if self.cfg.yt_skip_reencode:
            cmd.append('--skip-reencoding')
        since = SINCE.get(job.get('since') or 'all')
        if since:
            cmd += ['--dateafter', since]
        # sh -c '<patch>; exec "$@"' sh youtube2zim ...: the arguments stay separate words (no quoting).
        return ['sh', '-c', YT_FORMAT_PATCH, 'sh'] + cmd

    def youtube_env(self, job: Dict) -> List[str]:
        env = ['Y2Z_FORMAT=%s' % self.youtube_format(job), 'Y2Z_PATCH=%s' % YT_OPTIONS_PATCH]
        if self.cfg.yt_sleep:
            env.append('Y2Z_SLEEP=%s' % self.cfg.yt_sleep)
        if self.cfg.yt_update:
            env.append('Y2Z_UPDATE=1')
        if youtube_handle(job['url']):
            env += ['Y2Z_HANDLE=%s' % youtube_handle(job['url']), 'Y2Z_RESOLVE=%s' % YT_RESOLVE]
        if self._copy_cookies(job):
            env.append('Y2Z_COOKIES=/output/.yt-cookies.txt')
        return env

    def _cookies_path(self) -> str:
        return os.path.join(self.cfg.secrets, 'youtube_cookies.txt')

    def _copy_cookies(self, job: Dict) -> bool:
        """28 Nov 2026: if cookies from a signed-in YouTube account have been saved (set-youtube-cookies), put a
        copy in this copy's own folder (only its container sees it; the folder is deleted when the copy ends)."""
        try:
            with open(self._cookies_path(), 'rb') as f:
                data = f.read()
        except OSError:
            return False
        if not data.strip():
            return False
        dest = os.path.join(self._work(job), '.yt-cookies.txt')
        try:
            fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(data)
        except OSError:
            return False
        return True

    def youtube_format(self, job: Dict) -> str:
        return yt_format(360 if job.get('small', True) else 720)

    def start_next(self) -> None:
        """22 Nov 2026: one YouTube copy and one website copy at a time, side by side (they pull from different
        places, so a website copy no longer waits behind a long channel).  Never two YouTube copies: YouTube refuses
        a station that pulls too much."""
        if self.hold:
            return
        running = {kind_of(j) for j in self.jobs if j['state'] == 'running'}
        yt_paused = self.youtube_paused()
        for kind in ('youtube', 'website'):
            if kind in running or (kind == 'youtube' and yt_paused):
                continue
            job = next((j for j in self.jobs if j['state'] == 'queued' and kind_of(j) == kind), None)
            if not job:
                continue
            if kind == 'youtube' and not job.get('now'):
                nxt = self.yt_next_start()
                if nxt > self.clock():
                    when = self._iso(nxt)
                    if job.get('waiting_until') != when:
                        job['waiting_until'] = when
                        self.log('zim_waiting', detail='"%s" waits for the one-a-day YouTube limit until %s'
                                 % (job['title'], when))
                        self.save()
                    continue
            job.pop('waiting_until', None)
            self._start(job)

    def yt_next_start(self) -> float:
        """Earliest time the next YouTube copy may start (the one-a-day limit, 28 Nov 2026)."""
        if not self.cfg.yt_spacing_hours or not self.yt_last_start:
            return 0.0
        return self.yt_last_start + self.cfg.yt_spacing_hours * 3600

    @staticmethod
    def _iso(when: float) -> str:
        return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(when))

    def _start(self, job: Dict) -> None:
        why = ''
        youtube = job.get('kind') == 'youtube'
        image = self.cfg.youtube_image if youtube else self.cfg.image
        if not self.docker.available():
            why = 'this program has not been given control of Docker'
        elif not self.cfg.work_host:
            why = 'ZIM_WORK_HOST is not set in docker-compose.yml'
        elif not self.image_ready(image):
            f = self.fetch.get(image) or {}
            why = 'the %s program is not on this server yet: %s' % ('YouTube copier' if youtube else 'Zimit',
                                                                   f.get('note') or 'it is fetched by itself')
        elif youtube and not self.youtube_key():
            why = 'no YouTube API key has been set yet (see the card)'
        elif self.free_bytes() < max(self.cfg.min_free, shared.message_reserve(self.cfg.library)):
            why = 'less than %s free on the library disk (room is kept for messages)' % shared.human_size(
                max(self.cfg.min_free, shared.message_reserve(self.cfg.library)))
        if why:
            if job.get('waiting') != why:
                job['waiting'] = why
                self.log('error', detail='copy "%s" is waiting: %s' % (job['title'], why))
                self.save()
            return
        job['waiting'] = ''
        job['stem'] = 'local_%s' % slug(job['title'])
        work = self._work(job)
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        config = {
            'Image': image,
            'Cmd': self.command(job),
            'Labels': {'auxcomm.zim-maker': job['id']},
            'Env': self.youtube_env(job) if youtube else [],
            'HostConfig': {
                'Binds': ['%s/%s:/output' % (self.cfg.work_host.rstrip('/'), job['id'])],
                'ShmSize': 1024 ** 3,                      # Chrome needs it
                'NanoCpus': int(self.cfg.cpus * 1e9),      # leave the rest of the server room
                'CpuShares': 256,                          # 2026-10-19: and give way to the website when busy
                'Memory': self.cfg.memory,
                'RestartPolicy': {'Name': 'no'},
            },
        }
        try:
            cid = self.docker.create(CONTAINER_PREFIX + job['id'], config)
            job.update({'container': cid, 'state': 'running', 'started_at': utc_now()})
            if youtube:
                self.yt_last_start = self.clock()
            self.save()
            self.docker.start(cid)
        except DockerError as e:
            if job.get('container'):
                try:
                    self.docker.remove(job['container'])
                except DockerError:
                    pass
            self._fail(job, str(e), '')
            return
        self.log('zim_started', detail='%s (%s)' % (job['title'], job['url']), by=job.get('by', ''))

    def _fail(self, job: Dict, why: str, tail: str) -> None:
        job.pop('health', None)
        job.pop('health_track', None)
        self._clean(job)
        key = self.youtube_key()
        if key:                                   # never keep the key in a log
            tail, why = tail.replace(key, '[key]'), why.replace(key, '[key]')
        if '\n[...]\n' in tail:                    # 1 Dec 2026: the log's first lines stay above its end
            head, _, rest = tail.partition('\n[...]\n')
            head = head[:1500]
            tail = head + '\n[...]\n' + rest[-(4000 - len(head) - 7):]
        else:
            tail = tail[-4000:]
        job.update({'state': 'failed', 'finished_at': utc_now(), 'error': why, 'log_tail': tail})
        self.log('zim_failed', detail='%s: %s' % (job['title'], why))
        if job.get('kind') == 'youtube':
            self._youtube_streak()
        self.save()

    def _youtube_streak(self) -> None:
        """22 Nov 2026: YT_FAIL_STREAK YouTube copies failed in a row (newest finished first): pause YouTube copies."""
        done = sorted((j for j in self.jobs if j.get('kind') == 'youtube' and j['state'] in ('done', 'failed')),
                      key=lambda j: j.get('finished_at') or '', reverse=True)[:YT_FAIL_STREAK]
        if len(done) == YT_FAIL_STREAK and all(j['state'] == 'failed' for j in done) and not self.yt_pause:
            until = time.time() + YT_PAUSE_HOURS * 3600
            self.yt_pause = {'until': until, 'at': utc_now(),
                             'until_text': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(until)),
                             'why': '%d YouTube copies failed in a row (last: %s)' % (YT_FAIL_STREAK, done[0].get('title', ''))}
            self.log('error', detail='YouTube copies paused for %d hours: %s' % (YT_PAUSE_HOURS, self.yt_pause['why']))

    def _bot_pause(self, job: Dict) -> None:
        until = time.time() + YT_BOT_PAUSE_HOURS * 3600
        self.yt_pause = {'until': until, 'at': utc_now(), 'bot': True,
                         'until_text': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(until)),
                         'why': 'YouTube is refusing this server ("not a bot") on %s' % job.get('title', '')}
        self.log('error', detail='YouTube copies paused for %d hours: %s' % (YT_BOT_PAUSE_HOURS, self.yt_pause['why']))
        self.save()

    def _head_and_tail(self, job: Dict, tail: str, head_lines: int = 30) -> str:
        """1 Dec 2026: a YouTube copy's log with its first lines kept (DOWNLOADER UPDATED, FORMAT CHANGED,
        CHANNEL FOUND: what the copy started with) above the tail.  On the QTH (30 Nov) the tail began part way
        through the refused videos, so the card couldn't show whether the downloader had been updated."""
        try:
            whole = self.docker.logs(job['container'], tail='all')
        except DockerError:
            return tail
        lines = whole.splitlines()
        if not whole or len(lines) <= head_lines:
            return tail or whole
        head = '\n'.join(lines[:head_lines])
        if tail and head in tail:
            return tail
        key = self.youtube_key()
        if key:
            head = head.replace(key, '[key]')
        return head + '\n[...]\n' + tail

    def _bot_block(self, job: Dict, tail: str) -> None:
        """A running YouTube copy keeps getting "not a bot": stop it now (every further try makes the block last
        longer), say why, and rest YouTube copies for a day."""
        tail = self._head_and_tail(job, tail)
        try:
            self.docker.stop(job['container'])
        except DockerError:
            pass
        try:
            self.docker.remove(job['container'])
        except DockerError:
            pass
        self._fail(job, YT_BOT_WHY, tail)
        self._bot_pause(job)

    def youtube_paused(self) -> bool:
        if self.yt_pause and time.time() >= float(self.yt_pause.get('until') or 0):
            self.yt_pause = None
            self.log('zim_resumed', detail='YouTube copies carry on after the pause')
            self.save()
        return bool(self.yt_pause)

    def _read_progress(self, job: Dict) -> None:
        """Website copies have two steps (2026-11-20).  Step 1, copying pages: Zimit's progress.json counts
        pages.  Step 2, building the book: warc2zim's build-progress.json counts entries written into the
        ZIM; when every entry is written the book is finished off (search index, tidy-up) with no count
        at all.  job['stage'] is 'copying', 'building' or 'finishing'."""
        if job.get('kind') != 'youtube':
            b = shared.read_json(os.path.join(self._work(job), 'build-progress.json'), None)
            if isinstance(b, dict) and isinstance(b.get('written'), (int, float)) and isinstance(b.get('total'), (int, float)):
                written, total = int(b['written']), int(b['total'])
                job['stage'] = 'finishing' if total and written >= total else 'building'
                job['progress'] = {'done': written, 'total': total, 'unit': 'entries', 'at': utc_now()}
                return
            job['stage'] = 'copying'
        p = shared.read_json(os.path.join(self._work(job), 'stats.json' if job.get('kind') == 'youtube'
                                          else 'progress.json'), None)
        if isinstance(p, dict):
            done = p.get('done', p.get('crawled'))
            total = p.get('total')
            if isinstance(done, (int, float)):
                job['progress'] = {'done': int(done), 'total': int(total) if isinstance(total, (int, float)) else 0,
                                   'at': utc_now()}

    def _book_size(self, job: Dict) -> int:
        """Size of the book file being written (the .zim, or libzim's .zim.tmp), not the copied pages."""
        total = 0
        for root, _dirs, names in os.walk(self._work(job)):
            for n in names:
                if n.endswith('.zim') or '.zim.' in n:
                    try:
                        total += os.path.getsize(os.path.join(root, n))
                    except OSError:
                        pass
        return total

    def watch(self) -> None:
        """22 Nov 2026: one YouTube copy and one website copy can run at once, so look at each running one."""
        for job in [j for j in self.jobs if j['state'] == 'running']:
            self._watch_one(job)

    def _watch_one(self, job: Dict) -> None:
        try:
            info = self.docker.inspect(job['container'])
        except DockerError:
            return                                      # try again next time
        self._read_progress(job)
        if info is None:
            self._fail(job, 'the copier container disappeared', '')
            return
        state = info.get('State') or {}
        if state.get('Running'):
            try:
                self.disk_guard(job, paused=bool(state.get('Paused')))
            except Exception as e:                  # never stop a copy over the guard itself
                print('zim maker: disk guard: %s' % e, flush=True)
            try:
                self.check_health(job, paused=bool(state.get('Paused')))
            except Exception as e:                  # the health check must never stop a copy
                print('zim maker: health check: %s' % e, flush=True)
            if bool(state.get('Paused')) != bool(job.get('paused')):
                # Paused or carried on outside the Manager (docker pause by hand).
                if state.get('Paused'):
                    job.update({'paused': True, 'paused_at': job.get('paused_at') or utc_now()})
                else:
                    for k in ('paused', 'paused_at', 'paused_by', 'paused_by_all'):
                        job.pop(k, None)
            self.save()
            return
        was_paused = bool(job.get('paused'))
        for k in ('paused', 'paused_at', 'paused_by', 'paused_by_all'):
            job.pop(k, None)
        code = state.get('ExitCode')
        tail = ''
        try:
            # 28 Nov 2026: YouTube copies keep more of the log, to see "not a bot" on any video, not just the last few lines
            tail = self.docker.logs(job['container'], tail=2000 if job.get('kind') == 'youtube' else 40)
        except DockerError:
            pass
        if job.get('kind') == 'youtube':
            tail = self._head_and_tail(job, tail)
        try:
            self.docker.remove(job['container'])
        except DockerError:
            pass
        zims = sorted(n for n in os.listdir(self._work(job)) if n.endswith('.zim')) if os.path.isdir(self._work(job)) else []
        if code != 0 or not zims:
            tool = 'The YouTube copier' if job.get('kind') == 'youtube' else 'Zimit'
            why = '%s stopped with code %s' % (tool, code) if code != 0 else '%s finished but made no ZIM file' % tool
            said = tail_reason(tail)
            if said:
                why += ': %s' % said
            if 'api_key' in tail.lower() or 'api key' in tail.lower():
                why += ' (check the YouTube API key)'
            if 'crawl' in tail.lower() and 'incomplete' in tail.lower():
                why += ' (the copy was incomplete)'
            if code in RESTART_CODES:
                why = ('Stopped by a restart of the server or of Docker (code %s). A copy cannot carry on '
                       'after that: press Retry to start it again' % code)
            if was_paused:
                why = ('it was stopped while paused, most likely by a restart of the server or of Docker. '
                       'A copy cannot carry on after that: start it again')
            elif job.get('kind') == 'youtube' and YT_BOT_RE.search(tail):
                self._fail(job, YT_BOT_WHY, tail)
                self._bot_pause(job)
                return
            self._fail(job, why, tail)
            return
        self._place(job, os.path.join(self._work(job), zims[0]), tail)

    def _work_size(self, job: Dict) -> int:
        total = 0
        for root, _dirs, names in os.walk(self._work(job)):
            for n in names:
                try:
                    total += os.path.getsize(os.path.join(root, n))
                except OSError:
                    pass
        return total

    def disk_guard(self, job: Dict, paused: bool = False) -> None:
        """2026-10-19: free space was only checked when a copy started.  A big copy (YouTube has no limit
        of its own) could then eat the room kept for messages.  Now a running copy is paused as soon as
        the library disk drops below that room, and says so; Resume carries on once space is freed."""
        if paused or job.get('paused'):
            return
        keep = shared.message_reserve(self.cfg.library)
        free = self.free_bytes()
        if free >= keep:
            return
        self._pause(job, True, 'disk')
        if job.get('paused'):
            job['health'] = {'level': 'stuck', 'code': 'disk', 'since': utc_now(),
                             'text': '%s: paused, the library disk is nearly full (%s free; %s is kept for messages). '
                                     'Free some space (or delete an old book), then press Resume.'
                                     % (job['title'], shared.human_size(free), shared.human_size(keep))}
            self.log('error', detail=job['health']['text'])

    def check_health(self, job: Dict, paused: bool = False) -> None:
        """Once a minute while a copy runs: is it really downloading?  Sets job['health'] =
        {'level': '' | 'warn' | 'stuck', 'code', 'text', 'since'} and logs each change once."""
        now = self.clock()
        h = job.setdefault('health_track', {})
        if paused:                                   # a paused copy is meant to be still
            h.clear()
            if job.get('health') and (job['health'] or {}).get('code') != 'disk':   # keep "disk full" showing
                job['health'] = {}
            return
        if now - h.get('checked', 0) < self.cfg.health_every:
            return
        h['checked'] = now
        size = self._work_size(job)
        done = (job.get('progress') or {}).get('done')
        if size != h.get('size') or done != h.get('done'):
            h.update({'size': size, 'done': done, 'changed': now})
        h.setdefault('changed', now)
        try:
            tail = self.docker.logs(job['container'], tail=200)
        except DockerError:
            tail = ''
        key = self.youtube_key()
        if key:
            tail = tail.replace(key, '[key]')
        if job.get('kind') == 'youtube' and len(YT_BOT_RE.findall(tail)) >= YT_BOT_LIMIT:
            self._bot_block(job, tail)
            return
        # Re-encoding a downloaded video (2026-10-18): youtube2zim shrinks each video with ffmpeg, which
        # takes the processor up to an hour per video and downloads nothing.  That is work, not a stall,
        # unless one video takes longer than ENCODE_LIMIT_MINUTES.
        enc_at = tail.rfind('Reencode video')
        if enc_at != -1 and enc_at > max(tail.rfind('[download]'), tail.rfind('Extracting URL')):
            h.setdefault('encoding_since', now)
            if now - h['encoding_since'] < ENCODE_LIMIT_MINUTES * 60:
                h['changed'] = now
            job['activity'] = 'Re-encoding a video (processor work, no download)'
        else:
            h.pop('encoding_since', None)
            job.pop('activity', None)
        stage = job.get('stage')
        if stage in ('building', 'finishing'):
            # Step 2 downloads nothing (2026-11-20: Teaching American History sat at "4048 of 4048" for
            # five hours, called stuck with no way to tell working from hung).  Count the processor too.
            try:
                cpu = self.docker.cpu_seconds(job['container'])
            except (DockerError, AttributeError):
                cpu = None
            busy = (cpu is not None and h.get('cpu') is not None and now > h.get('cpu_at', now)
                    and cpu - h['cpu'] >= BUSY_SHARE * (now - h['cpu_at']))
            if cpu is not None:
                h['cpu'], h['cpu_at'] = cpu, now
            if busy:
                h['changed'] = now
            ago = int((now - h['changed']) / 60)
            if stage == 'building':
                job['activity'] = ('Step 2 of 2: building the book from the copied pages (book file %s so far)'
                                   % shared.human_size(self._book_size(job)))
            else:
                job['activity'] = ('Step 2 of 2: every page is in; finishing the book (search index and tidy-up). '
                                   'This part has no count; book file %s' % shared.human_size(self._book_size(job))
                                   + ('; the processor is busy, so it is working' if busy else
                                      ('; last sign of work %d minutes ago' % ago if ago >= 2 else '')))
        what = 'video' if job.get('kind') == 'youtube' else 'page'
        found = None
        for code, level, least, pattern, words in HEALTH_SIGNS:
            n = len(pattern.findall(tail))
            if n >= least:
                found = (code, level, ('%s: ' % job['title']) + (words % what if '%s' in words else words))
                break
        idle = (now - h['changed']) / 60.0
        if idle >= self.cfg.stall_minutes and stage in ('building', 'finishing'):
            found = ('build_stalled', 'stuck',
                     job['title'] + ': building the book has stopped: nothing written and the processor idle for '
                     '%d minutes. If it stays like this, Cancel and start the copy again.' % idle)
        elif idle >= self.cfg.stall_minutes:
            stall = (job['title'] + ': nothing has been downloaded for %d minutes, so the copy looks stuck. '
                     'Check the internet; if it is fine, Cancel and start the copy again.' % idle)
            if not found or found[1] != 'stuck':
                found = ('stalled', 'stuck', stall + ((' (Also: %s)' % found[2].split(': ', 1)[1]) if found else ''))
        old = job.get('health') or {}
        if found:
            code, level, text = found
            if old.get('code') != code or old.get('level') != level:
                job['health'] = {'level': level, 'code': code, 'text': text, 'since': utc_now()}
                self.log('zim_health', detail=text)
            else:
                old['text'] = text
        elif old.get('level'):
            job['health'] = {}
            self.log('zim_health', detail='%s: downloading normally again.' % job['title'])

    def _place(self, job: Dict, made: str, tail: str) -> None:
        job.pop('health', None)
        job.pop('health_track', None)
        shelf = self.shelves().get(job['folder']) or {}
        if job.get('kind') != 'youtube':
            # 2026-10-30 : never put a near-empty copy on a shelf (vcemergency.com gave 0 pages, winlink.org
            # and the SBA 1 page each: cards that led nowhere).  Counted the way Kiwix counts; if the book cannot be
            # read here, the copier's own count of pages done is used.
            # Neither count to hand: the copy goes on as before (no number is not the same as zero).
            counts = zim_counts(made)
            done = (job.get('progress') or {}).get('done')
            pages = counts[0] if counts else (int(done) if isinstance(done, (int, float)) else None)
            least = 1 if job.get('scope') == 'page' else self.cfg.min_pages
            job['pages_found'] = pages
            if pages is not None and pages < least:
                aside = os.path.join(self.cfg.work, '_too-small')
                try:
                    os.makedirs(aside, exist_ok=True)
                    os.replace(made, os.path.join(aside, '%s_%s.zim' % (job.get('stem') or job['id'], job['id'])))
                except OSError:
                    pass
                self._fail(job, thin_reason(pages, least, job.get('url', '')), tail)
                return
        dest_dir = os.path.join(self.cfg.library, job['folder'])
        month = datetime.now(timezone.utc).strftime('%Y-%m')
        # local_<title>_2026-10.zim; a second copy the same month is 2026-10a, then b...
        name, letters = '%s_%s.zim' % (job['stem'], month), iter('abcdefghijklmnopqrstuvwxyz')
        while os.path.exists(os.path.join(dest_dir, name)):
            name = '%s_%s%s.zim' % (job['stem'], month, next(letters))
        try:
            os.makedirs(dest_dir, exist_ok=True)
            os.chmod(made, 0o644)
            os.replace(made, os.path.join(dest_dir, name))
        except OSError as e:
            self._fail(job, 'could not put the file on the shelf: %s' % e, tail)
            return
        size = os.path.getsize(os.path.join(dest_dir, name))
        self._clean(job)
        job.update({'state': 'done', 'finished_at': utc_now(), 'file': name, 'size': size, 'log_tail': ''})
        self.log('zim_made', detail='%s: %s (%s) on %s' % (job['title'], name, shared.human_size(size),
                                                           shelf.get('label') or job['folder']))
        container = str(shelf.get('container') or '')
        if container and re.match(r'^[A-Za-z0-9][A-Za-z0-9_.-]*$', container):
            ok, detail = self.docker.restart(container)
            if ok:
                job['restarted'] = True
                self.log('restarted', container=container, folder=job['folder'])
            else:
                job['restart_error'] = detail
                self.log('error', detail='could not restart %s: %s' % (container, detail))
        self.save()

    def resume(self) -> None:
        """After this program restarts: a job it had started is still running in Docker."""
        for job in self.jobs:
            if job['state'] == 'running' and not job.get('container'):
                job['state'] = 'queued'
        self.save()

    def tick(self) -> None:
        self.ensure_images()
        self.take_requests()
        self.take_cancels()
        self.take_controls()
        self.watch()
        self.start_next()
        self.write_status()

    def run(self) -> None:
        self.resume()
        self.log('zim_maker_started')
        while True:
            try:
                self.tick()
            except Exception as e:            # never die; say why once in a while
                print('zim maker: %s: %s' % (type(e).__name__, e), flush=True)
            self._wait()

    def _wait(self) -> None:
        """Sleep until the next pass, but take Pause, Resume and Cancel within half a second (2026-10-17)."""
        end = time.time() + self.cfg.poll
        while time.time() < end:
            for sub in ('control', 'cancel', 'requests'):
                try:
                    if os.listdir(os.path.join(self.cfg.state_dir, sub)):
                        return
                except OSError:
                    pass
            time.sleep(0.5)


# --- checking a request (used here and by the Manager page) --------------------------------


def zim_counts(path: str) -> Optional[Tuple[int, int]]:
    """(pages, media) inside a ZIM, as Kiwix counts them; None if it cannot be read here (2026-10-30)."""
    try:
        from libzim.reader import Archive
    except ImportError:
        return None
    try:
        a = Archive(path)
        return int(a.article_count), int(a.media_count)
    except Exception:
        return None


def thin_reason(pages: int, least: int, url: str) -> str:
    """Plain words for a copy that came out (nearly) empty."""
    host = urllib.parse.urlsplit(url or '').hostname or 'the site'
    return ('only %d page%s could be copied from %s (at least %d needed), so it was not put on the shelf. '
            'The site probably builds its pages with scripts or turns away copiers. Look for the same '
            'information as PDFs (Add a document) or on another site.' % (pages, '' if pages == 1 else 's', host, least))

def check_url(url: str) -> str:
    """'' if the address may be copied, otherwise why not."""
    try:
        parts = urllib.parse.urlsplit((url or '').strip())
    except ValueError:
        return 'that is not a web address'
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        return 'the address must start with http:// or https://'
    host = parts.hostname.lower()
    if parts.username or parts.password:
        return 'addresses with a user name or password are not copied'
    if host == 'localhost' or host.endswith('.localhost') or host.endswith('.local') or '.' not in host:
        return 'only websites on the internet can be copied'
    if re.match(r'^[\d.]+$', host) or ':' in host:
        return 'use the website\'s name, not a number'
    if host in ('kj6ttn.com', 'hamradiocomms.org') or host.endswith('.kj6ttn.com'):
        return 'that is this server\'s own site'
    return ''


SINCE = {'1y': 'today-1year', '2y': 'today-2years', '5y': 'today-5years', 'all': ''}
_YT_HOSTS = ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be')
_YT_NAME = re.compile(r'^[A-Za-z0-9_.-]{2,100}$')


def youtube_id(text: str) -> Tuple[str, str]:
    """(id for youtube2zim, '') from a channel or playlist address or name, or ('', why not)."""
    text = (text or '').strip()
    if text.startswith('@'):
        text = text[1:]
    elif '://' in text or text.startswith(('youtube.com', 'www.youtube.com', 'm.youtube.com')):
        try:
            parts = urllib.parse.urlsplit(text if '://' in text else 'https://' + text)
        except ValueError:
            return '', 'that is not a YouTube address'
        if (parts.hostname or '').lower() not in _YT_HOSTS:
            return '', 'that is not a YouTube address'
        lst = urllib.parse.parse_qs(parts.query).get('list')
        segs = [x for x in parts.path.split('/') if x]
        if lst:
            text = lst[0]
        elif segs and segs[0].startswith('@'):
            text = segs[0][1:]
        elif len(segs) >= 2 and segs[0] in ('channel', 'c', 'user'):
            text = segs[1]
        else:
            return '', 'use the channel\'s address (youtube.com/@name) or a playlist address'
    if not _YT_NAME.match(text):
        return '', 'that does not look like a YouTube channel or playlist'
    return text, ''


def check_request(req, shelves: Dict[str, Dict]) -> str:
    if not isinstance(req, dict):
        return 'unreadable request'
    if not JOB_ID_RE.match(str(req.get('id', ''))):
        return 'bad request id'
    if not (req.get('title') or '').strip() or len(req['title']) > 80:
        return 'a title of up to 80 letters is needed'
    if req.get('folder') not in shelves:
        return 'choose one of the shelves'
    req.setdefault('by', '')
    if req.get('kind', 'website') == 'youtube':
        why = youtube_id(req.get('url', ''))[1]
        if why:
            return why
        if req.get('since', 'all') not in SINCE:
            return 'choose which videos'
        req['small'] = bool(req.get('small', True))
        return ''
    if req.get('kind', 'website') != 'website':
        return 'unknown kind of copy'
    req['kind'] = 'website'
    why = check_url(req.get('url', ''))
    if why:
        return why
    if req.get('scope') not in SCOPES:
        return 'choose how far to stay'
    if not isinstance(req.get('depth'), int) or not 1 <= req['depth'] <= 5:
        return 'depth must be 1 to 5'
    if not isinstance(req.get('pages'), int) or not 10 <= req['pages'] <= 20000:
        return 'at most 10 to 20,000 pages'
    req.setdefault('by', '')
    return ''


def set_youtube_key() -> None:
    """docker exec -it zim-maker python zim_maker.py set-youtube-key"""
    import getpass
    cfg = Config()
    key = getpass.getpass('YouTube Data API key (not shown): ').strip()
    if not re.match(r'^[A-Za-z0-9_-]{20,100}$', key):
        print('That does not look like an API key; nothing saved.')
        sys.exit(1)
    os.makedirs(cfg.secrets, mode=0o700, exist_ok=True)
    path = os.path.join(cfg.secrets, 'youtube_api_key')
    fd = os.open(path + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(key + '\n')
    os.replace(path + '.tmp', path)
    print('YOUTUBE KEY SAVED (ends ...%s). It is checked the first time a channel is copied.' % key[-4:])


def set_youtube_cookies() -> None:
    """docker exec -i zim-maker python zim_maker.py set-youtube-cookies < cookies.txt   (28 Nov 2026)
    Saves cookies exported from a browser signed in to a SPARE YouTube account (Netscape cookies.txt layout), for
    when YouTube refuses the server with "not a bot".  'clear' as the second word removes them."""
    cfg = Config()
    path = os.path.join(cfg.secrets, 'youtube_cookies.txt')
    if sys.argv[2:] == ['clear']:
        try:
            os.remove(path)
            print('YOUTUBE COOKIES REMOVED.')
        except OSError:
            print('No YouTube cookies were saved.')
        return
    data = sys.stdin.read()
    lines = [l for l in data.splitlines() if l.strip() and not l.startswith('#')]
    yt = [l for l in lines if len(l.split('\t')) >= 7 and ('youtube.com' in l.split('\t')[0] or 'google.com' in l.split('\t')[0])]
    if not yt:
        print('That does not look like a cookies.txt file with YouTube cookies in it; nothing saved.')
        sys.exit(1)
    os.makedirs(cfg.secrets, mode=0o700, exist_ok=True)
    fd = os.open(path + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write('# Netscape HTTP Cookie File\n' + '\n'.join(lines) + '\n')
    os.replace(path + '.tmp', path)
    print('YOUTUBE COOKIES SAVED (%d YouTube/Google cookies). The next YouTube copy uses them.' % len(yt))


if __name__ == '__main__':
    if sys.argv[1:] == ['set-youtube-key']:
        set_youtube_key()
    elif sys.argv[1:2] == ['set-youtube-cookies']:
        set_youtube_cookies()
    else:
        Maker().run()
