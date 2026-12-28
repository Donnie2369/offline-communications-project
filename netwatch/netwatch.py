"""netwatch: system health, crash reports and a Wi-Fi monitor (2026-10-15).

The owner: "a monitor for the Wi-Fi to collect data how phones are doing and if
our settings are good ... a file you look at to recommend changes", and "for
the whole system a crash report that we can determine any issues and how to
fix".  Kept in the final build (QTH server and Pi kit).

One loop, in its own container:

* every minute, **health**: every container (running, restarts, exit codes,
  out-of-memory, health), every web page tested through nginx, the shelter
  name service, disk / memory / temperature, internet, certificate expiry.
  A change for the worse opens an **incident** with the evidence of that
  moment (log lines, disk, memory) and, for known patterns, a plain cause and
  fix.  A recovery closes it.
* every 5 minutes, **Wi-Fi**: from the UniFi gateway with a view-only local
  account: phones per network, by make; signal; access point; data used;
  access-point load; per-app-type use where UniFi's traffic identification is
  on.  Phones are kept only as make + a scrambled ID: no names, no host names,
  no addresses in any report.
* once a day (and on request from the Manager), **reports** in plain words:
  ``health-YYYY-MM-DD.md``, ``network-YYYY-MM-DD.md`` and, on request, a
  ``report-*.md`` bundle for the project team.

Writes only into its own two folders: ``NETWATCH_DATA`` (raw samples,
secrets; not shared) and ``NETWATCH_REPORTS`` (what the Manager shows).
"""

import getpass
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import sensors
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

GB = 1000 ** 3


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(when: Optional[datetime] = None) -> str:
    return (when or utc_now()).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_stamp(text) -> Optional[datetime]:
    try:
        return datetime.strptime(str(text), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def human(n) -> str:
    if n is None:
        return '?'
    n = float(n)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if abs(n) < 1000 or unit == 'TB':
            return ('%d %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1000.0
    return '?'


SECRET_RE = re.compile(r'(?i)(pass(word)?|secret|token|api[_-]?key|authorization|cookie)(["\']?\s*[:=]\s*)(["\']?)[^\s"\',;&]+')


def redact(text: str) -> str:
    """Take anything that looks like a password or token out of a log line."""
    return SECRET_RE.sub(lambda m: m.group(1) + m.group(3) + m.group(4) + '[hidden]', text)


# --- configuration -------------------------------------------------------------

class Config:
    def __init__(self, env=None):
        env = os.environ if env is None else env
        self.data = env.get('NETWATCH_DATA', '/data')
        self.reports = env.get('NETWATCH_REPORTS', '/app/submissions/manager/netwatch')
        self.docker_socket = env.get('NETWATCH_DOCKER_SOCKET', '/var/run/docker.sock')
        self.check_base = env.get('NETWATCH_CHECK_BASE', 'https://nginx')
        self.check_host = env.get('NETWATCH_CHECK_HOST', 'kj6ttn.com')
        self.check_paths = [p.strip() for p in env.get('NETWATCH_CHECK_PATHS', '').split(',') if p.strip()]
        # Install question (2026-10-20): no weather station means no /weather page to check.
        self.weather_station = env.get('WEATHER_STATION', 'yes').strip().lower() not in ('no', 'false', '0')
        self.dns_server = env.get('NETWATCH_DNS_SERVER', '')
        self.disk_paths = [p.strip() for p in env.get('NETWATCH_DISK_PATHS', '/aux').split(',') if p.strip()]
        self.reserve_gb = float(env.get('NETWATCH_RESERVE_GB', '50'))
        # 11 Nov 2026: minutes after netwatch starts (a restart, an install, an update) before programs and pages count
        # as problems: Docker starts them in order and a check-in sent one minute in said "turned red" (St. George).
        self.startup_grace = float(env.get('NETWATCH_STARTUP_GRACE_MIN', '10') or 0)
        self.unifi_url = env.get('NETWATCH_UNIFI_URL', 'https://192.168.208.1').rstrip('/')
        self.unifi_site = env.get('NETWATCH_UNIFI_SITE', 'default')
        # Access point type (2026-10-22): unifi (UniFi OS or the classic controller), omada, other, basic, none.
        self.ap_type = (env.get('NETWATCH_AP_TYPE', '') or 'unifi').strip().lower()
        self.leases_path = env.get('NETWATCH_LEASES', '/kitleases/kj6ttn-kit.leases')
        self.kit_networks = env.get('NETWATCH_KIT_NETWORKS', '')
        self.calling_networks = [n.strip().lower() for n in env.get('NETWATCH_CALLING_NETWORKS', 'calling').split(',') if n.strip()]
        self.calling_cap_kbps = float(env.get('NETWATCH_CALLING_CAP_KBPS', '3000'))
        self.health_every = float(env.get('NETWATCH_HEALTH_SECONDS', '60'))
        self.wifi_every = float(env.get('NETWATCH_WIFI_SECONDS', '300'))
        self.keep_days = int(env.get('NETWATCH_KEEP_DAYS', '30'))
        self.temp_warn = float(env.get('NETWATCH_TEMP_WARN_C', '85'))
        self.cert_warn_days = int(env.get('NETWATCH_CERT_WARN_DAYS', '14'))
        self.internet_url = env.get('NETWATCH_INTERNET_URL', 'https://www.google.com/generate_204')
        self.timeout = float(env.get('NETWATCH_TIMEOUT', '10'))
        self.known_unhealthy = [c.strip() for c in env.get('NETWATCH_IGNORE_HEALTH', '').split(',') if c.strip()]


DEFAULT_PATHS = ['/', '/forms/login', '/forms/send', '/captive/api', '/recovery/', '/filebrowser/',
                 '/weather', '/pat/']


# --- Docker --------------------------------------------------------------------

class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float = 30):
        super().__init__('localhost', timeout=timeout)
        self._path = path

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._path)
        self.sock = sock


class Docker:
    """Read-only use of the Docker API: list, inspect, logs, events."""

    def __init__(self, path: str):
        self.path = path

    def _get(self, url: str, timeout: float = 30) -> bytes:
        conn = _UnixHTTPConnection(self.path, timeout=timeout)
        conn.request('GET', url)
        resp = conn.getresponse()
        body = resp.read()
        if resp.status != 200:
            raise OSError('Docker said %s for %s' % (resp.status, url))
        return body

    def available(self) -> bool:
        return os.path.exists(self.path)

    def containers(self) -> List[Dict]:
        return json.loads(self._get('/containers/json?all=1'))

    def inspect(self, cid: str) -> Dict:
        return json.loads(self._get('/containers/%s/json' % cid))

    def logs(self, cid: str, tail: int = 60, since: int = 0) -> List[str]:
        raw = self._get('/containers/%s/logs?stdout=1&stderr=1&timestamps=1&tail=%d%s' % (
            cid, tail, ('&since=%d' % since) if since else ''))
        return demux(raw)

    def events(self, since: int, until: int) -> List[Dict]:
        raw = self._get('/events?since=%d&until=%d' % (since, until), timeout=10)
        out = []
        for line in raw.decode('utf-8', 'replace').splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out


def demux(raw: bytes) -> List[str]:
    """Docker log stream (8-byte frame headers when the container has no TTY)."""
    if len(raw) >= 8 and raw[0] in (0, 1, 2) and raw[1:4] == b'\x00\x00\x00':
        out, i = [], 0
        while i + 8 <= len(raw):
            size = struct.unpack('>I', raw[i + 4:i + 8])[0]
            out.append(raw[i + 8:i + 8 + size])
            i += 8 + size
        raw = b''.join(out)
    return [l for l in raw.decode('utf-8', 'replace').splitlines() if l.strip()]


# --- known problems: cause and fix ---------------------------------------------

KNOWN = [
    (r'address already in use|port is already allocated|bind: address',
     'A port this service needs is already taken by another program or an old container.',
     'Find what holds the port: `docker ps -a --format "{{.Names}} {{.Ports}}" | grep PORT` (PORT from the error). '
     'Stop that old container (`docker stop NAME`), then `docker compose up -d SERVICE`.'),
    (r'(?i)(unable to open|cannot open|invalid zim|zim.*(error|corrupt)|error opening)',
     'A library (ZIM) file is damaged or only half downloaded.',
     'The log line names the file. Move it out of the shelf folder (do not delete until checked), restart the shelf, '
     'and download it again from Offline Resources.'),
    (r'(?i)(connect\(\) failed|no live upstreams|upstream timed out|could not be resolved|host not found in upstream)',
     'nginx cannot reach the service behind a page (502 / 504).',
     'Check that service is running (`docker ps`). If it was just rebuilt, `docker exec nginx nginx -s reload`.'),
    (r'(?i)(out of memory|oom|cannot allocate memory|memoryerror)',
     'A program ran out of memory.',
     'See memory figures in this report; restart the service; if it repeats, tell the project team which service.'),
    (r'(?i)(no space left on device|disk full|errno 28)',
     'The disk is full.',
     'Free space: see "Disk" in this report for what is largest. Old library versions and Docker build cache '
     '(`docker builder prune`) are the usual first places.'),
    (r'(?i)permission denied',
     'A program could not read or write a file because of its permissions.',
     'The log line names the file. Usually fixed by giving the folder back to kj6ttn: `sudo chown -R kj6ttn:kj6ttn FOLDER`.'),
    (r'(?i)traceback \(most recent call last\)|\bexception\b',
     'A program error (Python traceback).',
     'Send this report to the project team; the traceback shows the line at fault.'),
    (r'(?i)(certificate.*expire|ssl.*error|handshake failure)',
     'A certificate problem.',
     'Check the certificate dates in this report; renew with certbot if close.'),
]


def explain(lines: List[str]) -> List[Dict]:
    found, seen = [], set()
    text = '\n'.join(lines)
    for pattern, cause, fix in KNOWN:
        m = re.search(pattern, text)
        if m and cause not in seen:
            seen.add(cause)
            line = next((l for l in lines if re.search(pattern, l)), '')
            found.append({'cause': cause, 'fix': fix, 'line': redact(line)[-300:]})
    return found


ERROR_LINE = re.compile(r'(?i)\b(error|exception|traceback|fatal|critical|failed|panic|denied|refused)\b')


# --- small network checks ------------------------------------------------------

# 11 Nov 2026: programs every station needs; set up but never started (after start-up) is a problem.
ESSENTIAL_CONTAINERS = ('nginx', 'winlink-forms', 'usb-handoff')

# The containers that answer names for the shelter (11 Nov 2026): the name-service check runs only when one is up.
DNS_CONTAINERS = ('shelter-dns', 'kit-dns')


def dns_query(server: str, name: str = 'example.com', timeout: float = 3) -> Tuple[bool, str]:
    """One A-record question over UDP; True if any answer comes back."""
    qid = secrets.randbits(16)
    header = struct.pack('>HHHHHH', qid, 0x0100, 1, 0, 0, 0)
    qname = b''.join(bytes([len(p)]) + p.encode() for p in name.split('.')) + b'\x00'
    packet = header + qname + struct.pack('>HH', 1, 1)
    host, _, port = server.partition(':')
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            s.sendto(packet, (host, int(port or 53)))
            data, _ = s.recvfrom(2048)
        if len(data) < 12 or struct.unpack('>H', data[:2])[0] != qid:
            return False, 'wrong reply'
        answers = struct.unpack('>H', data[6:8])[0]
        return answers > 0, '%d answer(s)' % answers
    except OSError as e:
        return False, str(e)


class _SNIConnection(http.client.HTTPSConnection):
    """HTTPS to one address while naming another site in the TLS handshake."""
    def __init__(self, host, port, sni, context, timeout):
        super().__init__(host, port, timeout=timeout, context=context)
        self._sni = sni
        self._ctx = context

    def connect(self):
        raw = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = self._ctx.wrap_socket(raw, server_hostname=self._sni)


class _Reply:
    """What check_page needs from a reply: its status, usable in ``with``."""
    def __init__(self, status, conn):
        self.status = status
        self._conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._conn.close()
        return False


def cert_days_left(host: str, port: int, sni: str, timeout: float = 10) -> Optional[float]:
    """Days until the site certificate served by ``host`` for ``sni`` expires."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((host, port), timeout=timeout) as raw:
        with ctx.wrap_socket(raw, server_hostname=sni) as tls:
            der = tls.getpeercert(binary_form=True)
    if not der:
        return None
    pem = ssl.DER_cert_to_PEM_cert(der)
    with tempfile.NamedTemporaryFile('w', suffix='.pem', delete=False) as f:
        f.write(pem)
        path = f.name
    try:
        info = ssl._ssl._test_decode_cert(path)       # standard library, no extra packages
    finally:
        os.remove(path)
    not_after = datetime.strptime(info['notAfter'], '%b %d %H:%M:%S %Y %Z').replace(tzinfo=timezone.utc)
    return (not_after - utc_now()).total_seconds() / 86400.0


def read_meminfo(path: str = '/proc/meminfo') -> Dict:
    out = {}
    try:
        with open(path) as f:
            for line in f:
                k, _, v = line.partition(':')
                if v.strip().endswith('kB'):
                    out[k] = int(v.split()[0]) * 1024
    except OSError:
        pass
    return {'total': out.get('MemTotal'), 'available': out.get('MemAvailable'), 'swap_free': out.get('SwapFree'),
            'swap_total': out.get('SwapTotal')}


def read_temps(root: str = '/sys/class/thermal') -> Dict[str, float]:
    temps = {}
    try:
        for zone in sorted(os.listdir(root)):
            if not zone.startswith('thermal_zone'):
                continue
            try:
                with open(os.path.join(root, zone, 'temp')) as f:
                    value = int(f.read().strip()) / 1000.0
                try:
                    with open(os.path.join(root, zone, 'type')) as f:
                        kind = f.read().strip()
                except OSError:
                    kind = zone
                if 0 < value < 150:
                    temps['%s (%s)' % (kind, zone)] = value
            except (OSError, ValueError):
                continue
    except OSError:
        pass
    return temps


def read_load(path: str = '/proc/loadavg') -> Optional[List[float]]:
    try:
        with open(path) as f:
            return [float(x) for x in f.read().split()[:3]]
    except (OSError, ValueError):
        return None


# --- UniFi ---------------------------------------------------------------------

class UniFi:
    """Read-only: logs in with a view-only local account, reads stats."""

    def __init__(self, base: str, site: str, user: str, password: str, timeout: float = 15):
        self.base, self.site, self.user, self.password, self.timeout = base, site, user, password, timeout
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE          # the gateway's own self-made certificate, on site
        self.cookie, self.csrf = '', ''

    def _req(self, path: str, body: Optional[Dict] = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method='POST' if data else 'GET')
        req.add_header('Content-Type', 'application/json')
        req.add_header('Accept', 'application/json')
        if self.cookie:
            req.add_header('Cookie', self.cookie)
        if self.csrf:
            req.add_header('X-CSRF-Token', self.csrf)
        return urllib.request.urlopen(req, timeout=self.timeout, context=self.ctx)

    def login(self) -> None:
        with self._req('/api/auth/login', {'username': self.user, 'password': self.password, 'remember': False}) as r:
            cookies = r.headers.get_all('Set-Cookie') or []
            self.cookie = '; '.join(c.split(';', 1)[0] for c in cookies)
            self.csrf = r.headers.get('X-CSRF-Token') or r.headers.get('X-Updated-CSRF-Token') or ''

    def get(self, what: str, body: Optional[Dict] = None) -> List[Dict]:
        path = '/proxy/network/api/s/%s/%s' % (self.site, what)
        try:
            resp = self._req(path, body)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                self.login()
                resp = self._req(path, body)
            else:
                raise
        with resp:
            data = json.loads(resp.read().decode('utf-8', 'replace'))
        return data.get('data', []) if isinstance(data, dict) else []


# What make a phone is, from what UniFi knows, without keeping its name.
MAKE_WORDS = [
    ('Samsung', r'(?i)samsung|galaxy|\bsm-[a-z]\d'), ('Apple', r'(?i)apple|iphone|ipad|macbook|\bmac\b|watch'),
    ('Google', r'(?i)google|pixel|chromecast|nest'), ('Motorola', r'(?i)motorola|moto\b|moto[ -]?[gez]'),
    ('OnePlus', r'(?i)oneplus'), ('LG', r'(?i)\blg\b|lg electronics'), ('Xiaomi', r'(?i)xiaomi|redmi|poco'),
    ('TCL / Alcatel', r'(?i)tcl|alcatel'), ('Huawei', r'(?i)huawei|honor'), ('Nokia / HMD', r'(?i)nokia|hmd'),
    ('Microsoft', r'(?i)microsoft|surface|windows'), ('Amazon', r'(?i)amazon|kindle|fire'),
    ('Intel / PC', r'(?i)intel|realtek|dell|lenovo|hewlett|hp inc|asus|acer'),
]
OS_WORDS = [('Android', r'(?i)android'), ('iOS', r'(?i)\bios\b|iphone|ipad'), ('Windows', r'(?i)windows'),
            ('macOS', r'(?i)mac ?os|macintosh')]

# UniFi traffic-identification categories (ids as UniFi reports them).
DPI_CATEGORIES = {
    0: 'Instant messaging', 1: 'File sharing (P2P)', 3: 'File transfer', 4: 'Video and music streaming',
    5: 'Mail and collaboration', 6: 'Voice over IP (calls)', 7: 'Database', 8: 'Games', 9: 'Network management',
    10: 'Remote access', 11: 'Proxy / VPN', 12: 'Stock market', 13: 'Web browsing', 14: 'Software and security updates',
    15: 'Web instant messaging', 17: 'Business', 18: 'Network protocols', 19: 'Network protocols',
    20: 'Network protocols', 23: 'Private protocols', 24: 'Social networks', 255: 'Unknown',
}


def make_of(client: Dict) -> Tuple[str, str]:
    text = ' '.join(str(client.get(k, '')) for k in ('oui', 'dev_vendor_name', 'hostname', 'name', 'device_name', 'fingerprint_name'))
    make = next((m for m, rx in MAKE_WORDS if re.search(rx, text)), '')
    if not make:
        make = 'Unknown (private address)' if client.get('is_random_mac') or str(client.get('oui', '')).strip() in ('', 'Private') else 'Other'
    os_name = next((o for o, rx in OS_WORDS if re.search(rx, text + ' ' + str(client.get('os_name', '')))), '')
    if not os_name and make == 'Samsung':
        os_name = 'Android'
    if not os_name and make == 'Apple':
        os_name = 'iOS'
    return make, os_name


# --- the watcher ---------------------------------------------------------------

class Netwatch:
    def __init__(self, cfg: Optional[Config] = None, docker: Optional[Docker] = None, opener=None,
                 disk=shutil.disk_usage, now=utc_now):
        self.cfg = cfg or Config()
        self.docker = docker or Docker(self.cfg.docker_socket)
        self.opener = opener or self._open
        self.disk = disk
        self.now = now
        for d in (self.cfg.data, self.cfg.reports, os.path.join(self.cfg.data, 'samples'),
                  os.path.join(self.cfg.reports, 'daily')):
            os.makedirs(d, exist_ok=True)
        self.state = self._load(os.path.join(self.cfg.data, 'state.json'), {'open': {}, 'containers': {}, 'fails': {}})
        self.salt = self._salt()
        self.started = self.now()       # 11 Nov 2026: for the start-up grace period
        self.unifi = None               # the access point reader (ap_readers.py)
        self._reader_reason = ''

    # ---- small file helpers

    @staticmethod
    def _load(path: str, default):
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    @staticmethod
    def _save(path: str, data) -> None:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)

    def _append(self, path: str, record: Dict) -> None:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record) + '\n')

    def _salt(self) -> bytes:
        path = os.path.join(self.cfg.data, 'salt')
        if not os.path.exists(path):
            with open(path, 'wb') as f:
                f.write(secrets.token_bytes(32))
            os.chmod(path, 0o600)
        with open(path, 'rb') as f:
            return f.read()

    def scramble(self, mac: str) -> str:
        """Stable, unreadable ID for a phone: the same phone always gets the same ID."""
        return hmac.new(self.salt, mac.lower().encode(), hashlib.sha256).hexdigest()[:10]

    # ---- web checks

    def _open(self, url: str, host: str = ''):
        """GET ``url`` without following redirects.  ``host`` is sent both as
        the Host header and as the TLS server name (SNI): nginx refuses a
        handshake for a name it does not serve (``ssl_reject_handshake``), so
        connecting to https://nginx must still say "kj6ttn.com" (2026-10-15)."""
        parts = urllib.parse.urlsplit(url)
        target = (parts.path or '/') + ('?' + parts.query if parts.query else '')
        name = host or parts.hostname
        if parts.scheme == 'https':
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            conn = _SNIConnection(parts.hostname, parts.port or 443, sni=name,
                                  context=ctx, timeout=self.cfg.timeout)
        else:
            conn = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=self.cfg.timeout)
        try:
            conn.request('GET', target, headers={'User-Agent': 'netwatch/1.0', 'Host': name})
            resp = conn.getresponse()
            resp.read()
            return _Reply(resp.status, conn)
        except Exception:
            conn.close()
            raise

    def check_page(self, path: str) -> Dict:
        url = self.cfg.check_base + path
        began = time.monotonic()
        try:
            with self.opener(url, self.cfg.check_host) as r:
                code = r.status
        except urllib.error.HTTPError as e:
            code = e.code
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            return {'path': path, 'ok': False, 'code': None, 'ms': None, 'error': str(getattr(e, 'reason', e))[:200]}
        ms = int((time.monotonic() - began) * 1000)
        return {'path': path, 'ok': code < 400, 'code': code, 'ms': ms}

    # ---- one health pass

    def health(self) -> Dict:
        now = self.now()
        snap = {'at': stamp(now), 'containers': [], 'pages': [], 'problems': []}
        # containers
        if self.docker.available():
            try:
                for c in self.docker.containers():
                    name = (c.get('Names') or ['?'])[0].lstrip('/')
                    info = self.docker.inspect(c['Id'])
                    st = info.get('State', {})
                    row = {'name': name, 'image': c.get('Image', ''), 'state': st.get('Status', ''),
                           'restarts': info.get('RestartCount', 0), 'exit': st.get('ExitCode'),
                           'oom': bool(st.get('OOMKilled')), 'health': (st.get('Health') or {}).get('Status', ''),
                           'started': st.get('StartedAt', '')[:19], 'policy': (info.get('HostConfig', {}).get('RestartPolicy') or {}).get('Name', ''),
                           'id': c['Id']}
                    snap['containers'].append(row)
            except OSError as e:
                snap['problems'].append({'key': 'docker', 'what': 'Could not read Docker', 'detail': str(e)})
        else:
            snap['problems'].append({'key': 'docker', 'what': 'Docker is not reachable from netwatch', 'detail': self.cfg.docker_socket})
        prev = self.state.get('containers', {})
        starting = (now - self.started).total_seconds() < self.cfg.startup_grace * 60
        if starting:
            snap['starting'] = True
        problems_before = len(snap['problems'])
        for row in snap['containers']:
            p = prev.get(row['name'], {})
            # Containers that are meant to be stopped (restart policy "no") are not a problem,
            # nor one that was created but never started (a leftover, e.g.
            # kiwix_server_programming_unknown): it was never part of the running set.
            # 8 Nov 2026: a Docker build tool (buildx_buildkit_*, made when Pi programs are built on this server) is
            # not part of the server; it is stopped after each build, so stopped is normal.
            if row['name'].startswith('buildx_buildkit_'):
                continue
            # 11 Nov 2026: one of the programs every station needs, set up but never started once start-up is over
            # (start-up stopped part-way): no web pages, or no message reaching a USB stick, and nothing said so.
            if row['state'] == 'created' and row['name'] in ESSENTIAL_CONTAINERS:
                snap['problems'].append({'key': 'down:' + row['name'], 'what': '%s was set up but never started' % row['name'],
                                         'container': row['name']})
            if row['state'] not in ('running', 'restarting', 'created') and row['policy'] not in ('', 'no'):
                snap['problems'].append({'key': 'down:' + row['name'], 'what': '%s is %s' % (row['name'], row['state']),
                                         'container': row['name']})
            if row['state'] == 'restarting' or (p and row['restarts'] > p.get('restarts', 0)):
                snap['problems'].append({'key': 'restarting:' + row['name'], 'what': '%s keeps restarting (%d restarts)' % (
                    row['name'], row['restarts']), 'container': row['name']})
            if row['oom']:
                snap['problems'].append({'key': 'oom:' + row['name'], 'what': '%s was stopped for running out of memory' % row['name'],
                                         'container': row['name']})
            if row['health'] == 'unhealthy' and row['name'] not in self.cfg.known_unhealthy:
                snap['problems'].append({'key': 'unhealthy:' + row['name'], 'what': '%s reports itself unhealthy' % row['name'],
                                         'container': row['name']})
        self.state['containers'] = {r['name']: {'restarts': r['restarts'], 'state': r['state']} for r in snap['containers']}
        if starting:            # still starting: programs not counted yet (their restart counts are still kept)
            del snap['problems'][problems_before:]
        # pages (two failures in a row before it counts)
        fails = self.state.setdefault('fails', {})
        for path in self.cfg.check_paths or DEFAULT_PATHS:
            if not self.cfg.weather_station and path.startswith('/weather'):
                continue
            res = self.check_page(path)
            snap['pages'].append(res)
            if res['ok']:
                fails.pop(path, None)
            else:
                fails[path] = fails.get(path, 0) + 1
                if fails[path] >= 2 and not starting:
                    snap['problems'].append({'key': 'page:' + path, 'what': 'Page %s fails (%s)' % (
                        path, res.get('code') or res.get('error')), 'page': path})
        # shelter name service
        # 11 Nov 2026: only when this station runs one (shelter-dns at the QTH, kit-dns on a kit that is the network).
        # A station plugged into a router runs neither: asking the fixed address there gave a false FAIL (a Pi in
        # St. George), or a false OK when another station on the same network answered (the owner's Pi at home).
        # A name service that should run but is stopped is already reported above as down.  Docker unreadable:
        # ask anyway, as before.
        if self.cfg.dns_server and snap['containers'] and not any(
                r['name'] in DNS_CONTAINERS and r['state'] in ('running', 'restarting') for r in snap['containers']):
            snap['dns'] = {'ok': None, 'detail': 'no name service on this station'}
        elif self.cfg.dns_server:
            ok, detail = dns_query(self.cfg.dns_server)
            snap['dns'] = {'ok': ok, 'detail': detail}
            if not ok and not starting:
                snap['problems'].append({'key': 'dns', 'what': 'The shelter name service does not answer (%s)' % detail,
                                         'container': 'shelter-dns'})
        # disk, memory, temperature, load
        snap['disk'] = []
        for path in self.cfg.disk_paths:
            try:
                d = self.disk(path)
                # 11 Nov 2026: the same rule as the Manager (disk_guard.reserve_for, 30 Oct): the 50 GB floor is at most a
                # tenth of the disk.  It was a fixed 50 GB here, so a Pi's 62 GB card with 46 GB free showed
                # "Disk nearly full" (St. George).  Big disks (the QTH, the gobox) keep exactly what they had.
                reserve = max(min(self.cfg.reserve_gb * GB, d.total * 0.10), d.total * 0.05)
                snap['disk'].append({'path': path, 'total': d.total, 'free': d.free})
                if d.free < reserve:
                    snap['problems'].append({'key': 'disk:' + path, 'what': 'Disk nearly full: %s free on %s' % (human(d.free), path)})
            except OSError:
                continue
        snap['memory'] = read_meminfo()
        mem = snap['memory']
        if mem.get('total') and mem.get('available') is not None and mem['available'] < 0.05 * mem['total']:
            snap['problems'].append({'key': 'memory', 'what': 'Memory nearly used up: %s left' % human(mem['available'])})
        snap['temps'] = read_temps()
        hot = {k: v for k, v in snap['temps'].items() if v >= self.cfg.temp_warn}
        if hot:
            snap['problems'].append({'key': 'temp', 'what': 'Running hot: ' + ', '.join('%s %.0f C' % kv for kv in hot.items())})
        # 25 Dec 2026: the drives too, each against its own limits, and each part's highest today
        snap['sensors'] = sensors.read()
        for name, row in snap['sensors'].items():
            if name == 'processor':
                continue                        # the rule above has it
            if row['limit'] and row['c'] >= row['limit']:
                snap['problems'].append({'key': 'temp:' + name, 'what': 'Too hot: %s %.0f C, at its limit of %.0f C' % (name, row['c'], row['limit'])})
            elif row['c'] >= sensors.warn_at(row, self.cfg.temp_warn):
                snap['problems'].append({'key': 'temp:' + name, 'what': 'Running hot: %s %.0f C' % (name, row['c'])})
        today = now.strftime('%Y-%m-%d')
        if self.state.get('temp_day') != today:
            self.state['temp_day'], self.state['temp_peaks'] = today, {}
        snap['temp_peaks'] = dict(sensors.peak(self.state.setdefault('temp_peaks', {}), snap['sensors']))
        snap['load'] = read_load()
        # internet (only noted; the shelter works without it)
        try:
            with self.opener(self.cfg.internet_url, '') as r:
                snap['internet'] = r.status < 400
        except urllib.error.HTTPError as e:
            snap['internet'] = e.code < 400
        except (urllib.error.URLError, OSError):
            snap['internet'] = False
        # certificate, once an hour
        last_cert = parse_stamp(self.state.get('cert_checked', ''))
        if last_cert is None or now - last_cert > timedelta(hours=1):
            try:
                host = urllib.parse.urlparse(self.cfg.check_base).hostname
                self.state['cert_days'] = cert_days_left(host, 443, self.cfg.check_host, self.cfg.timeout)
            except Exception as e:      # noqa: BLE001 - shown in the report, never fatal
                self.state['cert_days'] = None
                self.state['cert_error'] = str(e)[:200]
            self.state['cert_checked'] = stamp(now)
        snap['cert_days'] = self.state.get('cert_days')
        if snap['cert_days'] is not None and snap['cert_days'] < self.cfg.cert_warn_days:
            snap['problems'].append({'key': 'cert', 'what': 'The site certificate expires in %.0f days' % snap['cert_days']})
        self._incidents(snap, now)
        self._save(os.path.join(self.cfg.reports, 'status.json'), {
            k: v for k, v in snap.items() if k != 'containers'} | {
            'containers': [{k: v for k, v in r.items() if k != 'id'} for r in snap['containers']],
            'open_incidents': list(self.state['open'].values())})
        self._save(os.path.join(self.cfg.data, 'state.json'), self.state)
        self._append(os.path.join(self.cfg.data, 'samples', 'health-%s.jsonl' % now.strftime('%Y-%m-%d')), {
            'at': snap['at'], 'problems': [p['key'] for p in snap['problems']],
            'pages_ms': {p['path']: p['ms'] for p in snap['pages']}, 'mem_avail': mem.get('available'),
            'temps': snap['temps'], 'sensors': {k: v['c'] for k, v in snap['sensors'].items()},
            'load': snap['load'], 'internet': snap.get('internet'),
            'disk_free': {d['path']: d['free'] for d in snap['disk']}})
        self._history(snap, now)
        return snap

    # Temperature history for the Manager's graph (2026-10-21: "a 2 hour graph ... some sort of
    # reference of history").  The last 24 hours, one point a minute: hottest sensor (C) and 1-minute load.
    HISTORY_HOURS = 24

    def _history(self, snap: Dict, now: datetime) -> None:
        path = os.path.join(self.cfg.reports, 'temp-history.json')
        cutoff = stamp(now - timedelta(hours=self.HISTORY_HOURS))
        hist = self._load(path, None)
        if not isinstance(hist, list):
            hist = self._history_seed(now)
        temps = snap.get('temps') or {}
        if hist and hist[-1].get('at') == snap['at']:
            hist.pop()                                  # the seed already has this minute
        hist.append({'at': snap['at'], 'c': round(max(temps.values()), 1) if temps else None,
                     'load': (snap.get('load') or [None])[0]})
        hist = [h for h in hist if h.get('at', '') >= cutoff]
        try:
            self._save(path, hist)
        except OSError:
            pass

    def _history_seed(self, now: datetime) -> List[Dict]:
        """First run (or the file was lost): rebuild the last 24 hours from the minute samples."""
        out = []
        for day in sorted({(now - timedelta(days=1)).strftime('%Y-%m-%d'), now.strftime('%Y-%m-%d')}):
            try:
                with open(os.path.join(self.cfg.data, 'samples', 'health-%s.jsonl' % day), encoding='utf-8') as f:
                    for line in f:
                        try:
                            r = json.loads(line)
                        except ValueError:
                            continue
                        t = r.get('temps') or {}
                        out.append({'at': r.get('at', ''), 'c': round(max(t.values()), 1) if t else None,
                                    'load': (r.get('load') or [None])[0]})
            except OSError:
                continue
        return out

    def _evidence(self, problem: Dict, snap: Dict, now: datetime) -> Dict:
        ev = {'disk': snap.get('disk'), 'memory': snap.get('memory'), 'temps': snap.get('temps'), 'load': snap.get('load')}
        name = problem.get('container')
        if not name and problem.get('page'):
            name = 'nginx'
        if name and self.docker.available():
            row = next((r for r in snap['containers'] if r['name'] == name), None)
            if row:
                try:
                    lines = [redact(l)[:400] for l in self.docker.logs(row['id'], tail=80)]
                    ev['log_tail'] = lines[-40:]
                    ev['error_lines'] = [l for l in lines if ERROR_LINE.search(l)][-15:]
                    ev['explain'] = explain(lines)
                except OSError as e:
                    ev['log_error'] = str(e)
        try:
            since = int((now - timedelta(minutes=30)).timestamp())
            ev['recent_events'] = [
                '%s %s %s' % (datetime.fromtimestamp(e.get('time', 0), timezone.utc).strftime('%H:%M:%S'),
                              e.get('Actor', {}).get('Attributes', {}).get('name', ''), e.get('Action', e.get('status', '')))
                for e in self.docker.events(since, int(now.timestamp())) if e.get('Type') == 'container'][-25:]
        except OSError:
            pass
        return ev

    def _incidents(self, snap: Dict, now: datetime) -> None:
        open_ = self.state.setdefault('open', {})
        current = {p['key']: p for p in snap['problems']}
        path = os.path.join(self.cfg.reports, 'incidents.jsonl')
        for key, p in current.items():
            if key in open_:
                open_[key]['last_seen'] = stamp(now)
                continue
            inc = {'id': '%s-%s' % (now.strftime('%Y%m%d%H%M%S'), hashlib.sha1(key.encode()).hexdigest()[:6]),
                   'key': key, 'what': p['what'], 'opened': stamp(now), 'last_seen': stamp(now),
                   'evidence': self._evidence(p, snap, now)}
            open_[key] = {k: inc[k] for k in ('id', 'key', 'what', 'opened', 'last_seen')}
            self._append(path, dict(inc, event='opened'))
        for key in list(open_):
            if key not in current:
                inc = open_.pop(key)
                self._append(path, dict(inc, event='closed', closed=stamp(now)))

    # ---- Wi-Fi

    def unifi_client(self):
        """The reader for this station's access points (ap_readers.py), or None with the reason kept."""
        cred = self._load(os.path.join(self.cfg.data, 'unifi.json'), {})
        if self.unifi is None:
            import ap_readers
            self.unifi, self._reader_reason = ap_readers.make_reader(self.cfg.ap_type, self.cfg, cred)
            if self.unifi is not None and hasattr(self.unifi, 'login') and not isinstance(self.unifi, ap_readers.OmadaReader):
                self.unifi.login()
        return self.unifi

    def wifi(self) -> Optional[Dict]:
        now = self.now()
        self._reader_reason = ''
        try:
            uni = self.unifi_client()
        except Exception as e:      # noqa: BLE001
            self._wifi_status({'ok': False, 'error': 'could not log in to the access point controller: %s' % str(e)[:200]})
            self.unifi = None
            return None
        if uni is None:
            self._wifi_status({'ok': False, 'error': getattr(self, '_reader_reason', '') or
                               'no UniFi view-only account set yet (run: docker exec -it netwatch python netwatch.py set-unifi)'})
            return None
        note = ''
        try:
            if hasattr(uni, 'fetch'):
                clients, devices, dpi, note = uni.fetch()
            else:                   # an object with get() only (older stand-ins)
                clients = uni.get('stat/sta')
                devices = uni.get('stat/device')
                try:
                    dpi = uni.get('stat/stadpi', {'type': 'by_cat'})
                except (urllib.error.URLError, OSError, ValueError):
                    dpi = []
        except Exception as e:      # noqa: BLE001
            self.unifi = None
            self._wifi_status({'ok': False, 'error': 'Wi-Fi read failed: %s' % str(e)[:200]})
            return None
        sample = {'at': stamp(now), 'clients': [], 'aps': [], 'dpi': {}}
        ap_names = {d.get('mac'): d.get('name') or d.get('model') or 'AP' for d in devices}
        dpi_by_mac = {}
        for entry in dpi:
            cats = {}
            for c in entry.get('by_cat', []) or []:
                cats[str(c.get('cat'))] = cats.get(str(c.get('cat')), 0) + int(c.get('rx_bytes', 0)) + int(c.get('tx_bytes', 0))
            if entry.get('mac'):
                dpi_by_mac[entry['mac']] = cats
        for c in clients:
            if c.get('is_wired'):
                continue
            make, os_name = make_of(c)
            pid = self.scramble(c.get('mac', ''))
            sample['clients'].append({
                'id': pid, 'make': make, 'os': os_name, 'net': c.get('essid') or c.get('network') or '?',
                'ap': ap_names.get(c.get('ap_mac'), '?'), 'radio': c.get('radio_proto') or c.get('radio') or '',
                'signal': c.get('signal') if c.get('signal') is not None else c.get('rssi'),
                'rx': int(c.get('rx_bytes', 0) or 0), 'tx': int(c.get('tx_bytes', 0) or 0),
                'rate_rx': c.get('rx_bytes-r'), 'rate_tx': c.get('tx_bytes-r'), 'uptime': c.get('uptime'),
                'dpi': dpi_by_mac.get(c.get('mac', ''), {})})
        for d in devices:
            if d.get('type') not in ('uap', 'udm', 'uxg', 'ugw') and not d.get('radio_table'):
                continue
            radios = []
            for r in d.get('radio_table_stats', []) or []:
                radios.append({'radio': r.get('radio'), 'channel': r.get('channel'), 'busy': r.get('cu_total'),
                               'self': r.get('cu_self_rx', 0) + r.get('cu_self_tx', 0) if r.get('cu_self_rx') is not None else None,
                               'clients': r.get('num_sta'), 'satisfaction': r.get('satisfaction')})
            sample['aps'].append({'name': d.get('name') or d.get('model'), 'model': d.get('model'),
                                  'clients': d.get('num_sta'), 'radios': radios, 'state': d.get('state'),
                                  'satisfaction': d.get('satisfaction')})
        self._append(os.path.join(self.cfg.data, 'samples', 'wifi-%s.jsonl' % now.strftime('%Y-%m-%d')), sample)
        self._wifi_status({'ok': True, 'clients': len(sample['clients']), 'aps': len(sample['aps']), 'at': sample['at'],
                           'dpi': bool(dpi), 'kind': getattr(uni, 'flavour', '') or getattr(uni, 'kind', ''),
                           'note': note})
        return sample

    def _wifi_status(self, info: Dict) -> None:
        info['checked'] = stamp(self.now())
        self._save(os.path.join(self.cfg.reports, 'wifi-status.json'), info)

    # ---- daily network report

    def network_report(self, day: str) -> str:
        path = os.path.join(self.cfg.data, 'samples', 'wifi-%s.jsonl' % day)
        samples = []
        try:
            with open(path, encoding='utf-8') as f:
                for line in f:
                    try:
                        samples.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            pass
        out = ['# Wi-Fi report for %s' % day, '']
        if not samples:
            out.append('No Wi-Fi samples for this day (UniFi not connected, or netwatch was not running).')
            return '\n'.join(out) + '\n'
        nets = defaultdict(lambda: {'peak': 0, 'peak_at': '', 'phones': set(), 'makes': Counter(),
                                    'bytes_by_make': Counter(), 'bytes': 0, 'dpi': Counter(), 'rate_peak': 0, 'rate_peak_at': '',
                                    'weak': set()})
        last_bytes, ap_stats = {}, defaultdict(lambda: {'busy': [], 'clients': [], 'satisfaction': []})
        dpi_max = {}
        for s in samples:
            per_net = Counter()
            rate = Counter()
            for c in s.get('clients', []):
                n = nets[c['net']]
                per_net[c['net']] += 1
                n['phones'].add(c['id'])
                key = (c['id'], c['net'])
                total = c['rx'] + c['tx']
                prev = last_bytes.get(key)
                if prev is not None and total >= prev:
                    n['bytes_by_make'][c['make']] += total - prev
                    n['bytes'] += total - prev
                last_bytes[key] = total
                rate[c['net']] += (c.get('rate_rx') or 0) + (c.get('rate_tx') or 0)
                if isinstance(c.get('signal'), (int, float)) and c['signal'] < -75:
                    n['weak'].add(c['id'])
                for cat, b in (c.get('dpi') or {}).items():
                    # counters since the phone connected: keep each phone's highest, then add phones up
                    k = (c['id'], c['net'], cat)
                    dpi_max[k] = max(dpi_max.get(k, 0), b)
            for net, count in per_net.items():
                if count > nets[net]['peak']:
                    nets[net]['peak'], nets[net]['peak_at'] = count, s['at'][11:16]
            for net, r in rate.items():
                if r > nets[net]['rate_peak']:
                    nets[net]['rate_peak'], nets[net]['rate_peak_at'] = r, s['at'][11:16]
            for ap in s.get('aps', []):
                st = ap_stats[ap['name']]
                if ap.get('clients') is not None:
                    st['clients'].append(ap['clients'])
                if ap.get('satisfaction') is not None:
                    st['satisfaction'].append(ap['satisfaction'])
                for r in ap.get('radios', []):
                    if r.get('busy') is not None:
                        st['busy'].append((r.get('radio'), r.get('channel'), r['busy']))
        for (pid, net, cat), b in dpi_max.items():
            nets[net]['dpi'][cat] += b
        # makes per network: count phones, not samples
        phone_make = {}
        for s in samples:
            for c in s.get('clients', []):
                phone_make[(c['id'], c['net'])] = c['make']
        for (pid, net), make in phone_make.items():
            nets[net]['makes'][make] += 1

        advice = []
        out.append('## Summary')
        for net, n in sorted(nets.items()):
            calling = any(w in net.lower() for w in self.cfg.calling_networks)
            out.append('- **%s**: %d phones in the day, at most %d at once (%s UTC); %s used.' % (
                net, len(n['phones']), n['peak'], n['peak_at'], human(n['bytes'])))
            if calling and n['rate_peak']:
                kbps = n['rate_peak'] * 8 / 1000.0
                share = kbps / self.cfg.calling_cap_kbps if self.cfg.calling_cap_kbps else 0
                out.append('  Busiest moment: %.0f kbps (%s UTC), %.0f%% of the %.0f kbps cap.' % (
                    kbps, n['rate_peak_at'], share * 100, self.cfg.calling_cap_kbps))
                if share >= 0.8:
                    advice.append('**%s** reached %.0f%% of its speed cap at %s UTC. If calls broke up then, raise the cap '
                                  'or find what used it (below).' % (net, share * 100, n['rate_peak_at']))
            total_dpi = sum(n['dpi'].values())
            if calling and total_dpi:
                upd = n['dpi'].get('14', 0)
                stream = n['dpi'].get('4', 0)
                if upd / total_dpi > 0.2:
                    advice.append('**%s**: software and app updates were %.0f%% of the traffic UniFi identified. Suggest blocking '
                                  'update traffic on that network (UniFi traffic rules: block "Software updates" for this network).' % (
                                      net, 100 * upd / total_dpi))
                if stream / total_dpi > 0.2:
                    advice.append('**%s**: video and music streaming were %.0f%% of identified traffic. Suggest blocking '
                                  'streaming on the calling network.' % (net, 100 * stream / total_dpi))
            if n['phones'] and len(n['weak']) / len(n['phones']) > 0.25:
                advice.append('**%s**: %d of %d phones had weak signal (below -75 dBm) at some point. An access point may be '
                              'badly placed, or some phones are too far from it.' % (net, len(n['weak']), len(n['phones'])))
        out.append('')
        out.append('## Phones by make')
        for net, n in sorted(nets.items()):
            makes = ', '.join('%s %d' % kv for kv in n['makes'].most_common() if kv[1])
            out.append('- **%s**: %s' % (net, makes or 'none'))
        out.append('')
        out.append('## Data used, by make')
        for net, n in sorted(nets.items()):
            if n['bytes']:
                out.append('- **%s**: ' % net + ', '.join('%s %s (%.0f%%)' % (m, human(b), 100 * b / n['bytes'])
                                                         for m, b in n['bytes_by_make'].most_common() if b))
        out.append('')
        out.append('## By type of traffic (UniFi traffic identification)')
        any_dpi = False
        for net, n in sorted(nets.items()):
            total = sum(n['dpi'].values())
            if total:
                any_dpi = True
                out.append('- **%s**: ' % net + ', '.join('%s %.0f%%' % (DPI_CATEGORIES.get(int(c), 'category %s' % c), 100 * b / total)
                                                         for c, b in Counter(n['dpi']).most_common(8)))
        if not any_dpi:
            out.append('- Not available: switch on UniFi traffic identification to see updates, video, calls and so on.')
        out.append('')
        out.append('## Access points')
        busy_by_ap = {}
        for name, st in sorted(ap_stats.items()):
            peak_busy = max((b for _, _, b in st['busy']), default=None)
            busy_by_ap[name] = peak_busy
            chans = sorted({'%s ch %s' % (r, ch) for r, ch, _ in st['busy'] if ch})
            out.append('- **%s**: up to %s phones; air busiest %s%%; %s; satisfaction low point %s.' % (
                name, max(st['clients'], default='?'), peak_busy if peak_busy is not None else '?', ', '.join(chans) or 'channels ?',
                min(st['satisfaction'], default='?')))
            if peak_busy is not None and peak_busy >= 70:
                advice.append('**%s**: the air was %s%% busy at its worst. Suggest a different channel or a narrower channel width '
                              'on that access point.' % (name, peak_busy))
        loads = {n: max(st['clients'], default=0) for n, st in ap_stats.items()}
        if len(loads) >= 2:
            hi, lo = max(loads.items(), key=lambda kv: kv[1]), min(loads.items(), key=lambda kv: kv[1])
            if hi[1] >= 10 and hi[1] > 2 * max(lo[1], 1):
                advice.append('**%s** carried %d phones while **%s** had %d. Moving %s, or lowering its power, would share the load.' % (
                    hi[0], hi[1], lo[0], lo[1], lo[0]))
        out.append('')
        out.append('## Suggested changes')
        out.extend(['- ' + a for a in advice] or ['- None today.'])
        out.append('')
        out.append('_Phones are shown only by make; no names, addresses or web pages are kept. %d samples._' % len(samples))
        return '\n'.join(out) + '\n'

    # ---- daily health report and the bundle for the project team

    def _incidents_since(self, since: datetime) -> List[Dict]:
        path = os.path.join(self.cfg.reports, 'incidents.jsonl')
        out = []
        try:
            with open(path, encoding='utf-8') as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    when = parse_stamp(rec.get('closed') or rec.get('opened'))
                    if when and when >= since:
                        out.append(rec)
        except OSError:
            pass
        return out

    def health_report(self, since: datetime, title: str, full: bool = False) -> str:
        status = self._load(os.path.join(self.cfg.reports, 'status.json'), {})
        out = ['# %s' % title, '', 'Made %s UTC by netwatch.' % stamp(self.now()).replace('T', ' ')[:16], '']
        opened = [r for r in self._incidents_since(since) if r.get('event') == 'opened']
        closed = {r['id']: r for r in self._incidents_since(since) if r.get('event') == 'closed'}
        open_now = status.get('open_incidents', [])
        out.append('## Summary')
        out.append('- **Problems now:** %s' % ('none' if not open_now else '; '.join(i['what'] for i in open_now)))
        out.append('- **Incidents in this period:** %d' % len(opened))
        if status.get('internet') is not None:
            out.append('- **Internet:** %s' % ('up' if status['internet'] else 'down (the shelter still works)'))
        if status.get('cert_days') is not None:
            out.append('- **Site certificate:** %.0f days left' % status['cert_days'])
        for d in status.get('disk', []):
            out.append('- **Disk %s:** %s free of %s' % (d['path'], human(d['free']), human(d['total'])))
        mem = status.get('memory') or {}
        if mem.get('total'):
            out.append('- **Memory:** %s free of %s' % (human(mem.get('available')), human(mem['total'])))
        if status.get('temps'):
            out.append('- **Temperature:** ' + ', '.join('%s %.0f C' % kv for kv in sorted(status['temps'].items())))
        for name, row in sorted((status.get('sensors') or {}).items()):
            out.append('- **%s:** %.0f C now, highest today %.0f C%s' % (
                name[:1].upper() + name[1:], row['c'], (status.get('temp_peaks') or {}).get(name, row['c']),
                ' (its limit %.0f C)' % row['limit'] if row.get('limit') else ''))
        out.append('')
        if opened:
            out.append('## Incidents')
            for inc in opened:
                end = closed.get(inc['id'])
                out.append('### %s' % inc['what'])
                out.append('- Started %s UTC; %s.' % (inc['opened'].replace('T', ' ')[:16],
                                                     ('fixed itself / was fixed at %s UTC' % end['closed'].replace('T', ' ')[:16]) if end else 'still open'))
                ev = inc.get('evidence') or {}
                for e in ev.get('explain', []):
                    out.append('- **Likely cause:** %s' % e['cause'])
                    out.append('- **How to fix:** %s' % e['fix'])
                    if e.get('line'):
                        out.append('- Log line: `%s`' % e['line'].replace('`', "'"))
                if ev.get('error_lines'):
                    out.append('- Error lines:')
                    out.append('```')
                    out.extend(ev['error_lines'][-8:])
                    out.append('```')
                if full and ev.get('log_tail'):
                    out.append('- Last log lines:')
                    out.append('```')
                    out.extend(ev['log_tail'][-25:])
                    out.append('```')
                if full and ev.get('recent_events'):
                    out.append('- Recent container events: ' + '; '.join(ev['recent_events'][-10:]))
                out.append('')
        out.append('## Services')
        for c in status.get('containers', []):
            flag = '' if c.get('state') == 'running' else ' **(%s)**' % c.get('state')
            out.append('- %s%s: restarts %s%s%s' % (c['name'], flag, c.get('restarts'),
                                                   ', health %s' % c['health'] if c.get('health') else '',
                                                   ', out of memory' if c.get('oom') else ''))
        out.append('')
        out.append('## Pages')
        for p in status.get('pages', []):
            out.append('- %s: %s%s' % (p['path'], p.get('code') or p.get('error'), (', %d ms' % p['ms']) if p.get('ms') is not None else ''))
        if status.get('dns'):
            d = status['dns']
            out.append('- shelter name service: %s' % ('none on this station (not the network)' if d.get('ok') is None
                                                       else 'answers' if d['ok'] else 'NOT answering (%s)' % d['detail']))
        out.append('')
        wifi = self._load(os.path.join(self.cfg.reports, 'wifi-status.json'), {})
        # 11 Nov 2026: a station with no access point controller set up (a Pi plugged into a router) leaves the
        # Wi-Fi monitor out of the report; it said "not working: no view-only account" on a Pi with no UniFi.
        never_set = not wifi.get('ok') and any(w in str(wifi.get('error', '')) for w in (
            'view-only account set yet', 'no controller address', 'no Wi-Fi monitor on this station'))
        if wifi and not never_set:
            out.append('## Wi-Fi monitor')
            out.append('- %s' % ('reading UniFi: %s phones, %s access points%s' % (
                wifi.get('clients'), wifi.get('aps'), '' if wifi.get('dpi') else ' (traffic identification off)') if wifi.get('ok')
                else 'not working: %s' % wifi.get('error')))
            out.append('')
        return '\n'.join(out) + '\n'

    def make_bundle(self) -> str:
        now = self.now()
        text = self.health_report(now - timedelta(days=7), 'Report for the project team (last 7 days)', full=True)
        day = now.strftime('%Y-%m-%d')
        text += '\n---\n\n' + self.network_report(day)
        name = 'report-%s.md' % now.strftime('%Y%m%d-%H%M%S')
        with open(os.path.join(self.cfg.reports, name), 'w', encoding='utf-8') as f:
            f.write(redact(text))
        return name

    def daily(self, day: Optional[str] = None) -> None:
        now = self.now()
        day = day or (now - timedelta(days=1)).strftime('%Y-%m-%d')
        start = datetime.strptime(day, '%Y-%m-%d').replace(tzinfo=timezone.utc)
        with open(os.path.join(self.cfg.reports, 'daily', 'health-%s.md' % day), 'w', encoding='utf-8') as f:
            f.write(self.health_report(start, 'System health for %s' % day))
        with open(os.path.join(self.cfg.reports, 'daily', 'network-%s.md' % day), 'w', encoding='utf-8') as f:
            f.write(self.network_report(day))
        self.prune(now)

    def prune(self, now: datetime) -> None:
        cutoff = (now - timedelta(days=self.cfg.keep_days)).strftime('%Y-%m-%d')
        folder = os.path.join(self.cfg.data, 'samples')
        for name in os.listdir(folder):
            m = re.search(r'(\d{4}-\d\d-\d\d)\.jsonl$', name)
            if m and m.group(1) < cutoff:
                os.remove(os.path.join(folder, name))
        reports = sorted(n for n in os.listdir(self.cfg.reports) if n.startswith('report-'))
        for name in reports[:-20]:
            os.remove(os.path.join(self.cfg.reports, name))

    # ---- loop

    def take_request(self) -> Optional[Dict]:
        path = os.path.join(self.cfg.reports, 'request.json')
        if not os.path.exists(path):
            return None
        req = self._load(path, {})
        try:
            os.remove(path)
        except OSError:
            pass
        return req if isinstance(req, dict) else {}

    def loop(self) -> None:
        print('%s netwatch started' % stamp(), flush=True)
        next_wifi = 0.0
        last_day = self.state.get('last_daily', '')
        while True:
            try:
                self.health()
            except Exception:
                traceback.print_exc()
            if time.monotonic() >= next_wifi:
                next_wifi = time.monotonic() + self.cfg.wifi_every
                try:
                    self.wifi()
                except Exception:
                    traceback.print_exc()
            today = self.now().strftime('%Y-%m-%d')
            if today != last_day:
                try:
                    self.daily()
                except Exception:
                    traceback.print_exc()
                last_day = self.state['last_daily'] = today
                self._save(os.path.join(self.cfg.data, 'state.json'), self.state)
            req = self.take_request()
            if req is not None:
                try:
                    name = self.make_bundle()
                    self._save(os.path.join(self.cfg.reports, 'last-bundle.json'), {'name': name, 'at': stamp(self.now())})
                except Exception:
                    traceback.print_exc()
            slept = 0.0
            while slept < self.cfg.health_every:
                if os.path.exists(os.path.join(self.cfg.reports, 'request.json')):
                    break
                time.sleep(2)
                slept += 2


def set_unifi(cfg: Config) -> int:
    """Typed by the owner once: the view-only UniFi account.  Never printed."""
    print('UniFi view-only account for netwatch (on the gateway: a local admin with "View Only" access).')
    user = input('User name: ').strip()
    password = getpass.getpass('Password (not shown): ')
    path = os.path.join(cfg.data, 'unifi.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'user': user, 'password': password}, f)
    os.chmod(path, 0o600)
    try:
        import ap_readers
        uni, why = ap_readers.make_reader(cfg.ap_type, cfg, {'user': user, 'password': password})
        if uni is None:
            print('Saved. (%s)' % why)
            return 0
        clients, _devices, _dpi, _note = uni.fetch() if not hasattr(uni, 'login') or isinstance(uni, ap_readers.OmadaReader) \
            else (uni.login() or uni.fetch())
        print('OK: logged in (%s); %d devices connected right now.' % (getattr(uni, 'flavour', '') or uni.kind, len(clients)))
        return 0
    except Exception as e:      # noqa: BLE001
        print('Saved, but the test log-in failed: %s' % e)
        return 1


def main(argv: List[str]) -> int:
    cfg = Config()
    if len(argv) > 1 and argv[1] == 'set-unifi':
        return set_unifi(cfg)
    nw = Netwatch(cfg)
    if len(argv) > 1 and argv[1] == 'once':
        snap = nw.health()
        print(json.dumps({'problems': snap['problems'], 'pages': snap['pages']}, indent=1))
        nw.wifi()
        print(nw.make_bundle())
        return 0
    nw.loop()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
