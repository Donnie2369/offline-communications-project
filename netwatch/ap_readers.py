"""Readers for the Wi-Fi monitor, one per access point type (2026-10-22: "it must fit whatever
network people choose").  Each returns the same shape, the UniFi one netwatch already understands:

    clients: [{'mac', 'essid', 'ap_mac', 'signal', 'rx_bytes', 'tx_bytes', 'uptime', 'is_wired', 'hostname',
               'oui', 'radio_proto'}]
    devices: [{'type': 'uap', 'mac', 'name', 'model', 'num_sta', 'state', 'radio_table_stats': [...]}]
    dpi:     UniFi's traffic categories, or []
    note:    one line for the card when some figures can't be had with this type

Types (AP_TYPE from setup.sh, NETWATCH_AP_TYPE in the container):
  unifi   UniFi OS gateway (/api/auth/login, /proxy/network/...) or the classic UniFi Network Application
          (/api/login, /api/...), found by itself.  The QTH's UCG Fiber is the first, the gobox's controller
          the second.  Tested against stand-ins of both.
  omada   TP-Link Omada controller (software or OC200/OC300), API v2.  NOT YET TRIED ON HARDWARE.
  other   any access point with VLANs, no controller to read; and
  basic   one network, no VLANs: what the server itself knows - the kit's DHCP leases per network.
          Per-radio figures (channel, busy %, signal) need a supported controller; the card says so.
Read-only everywhere: view-only accounts, GET requests (plus each controller's log-in).
"""
import ipaddress
import json
import os
import ssl
import time
import urllib.error
import urllib.request
import http.cookiejar
from typing import Dict, List, Optional, Tuple

TYPES = ('unifi', 'omada', 'other', 'basic', 'none')


class ReaderError(Exception):
    pass


def _opener(timeout: float):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE              # controllers on site use their own self-made certificates
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx),
                                       urllib.request.HTTPCookieProcessor(jar)), jar


# --- UniFi (both kinds) ----------------------------------------------------------------------------------

class UniFiReader:
    kind = 'unifi'

    def __init__(self, base: str, site: str, user: str, password: str, timeout: float = 15):
        self.base, self.site, self.user, self.password, self.timeout = base.rstrip('/'), site, user, password, timeout
        self.op, self.jar = _opener(timeout)
        self.prefix, self.csrf, self.flavour = None, '', ''

    def _req(self, path: str, body: Optional[Dict] = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method='POST' if data else 'GET',
                                     headers={'Content-Type': 'application/json', 'Accept': 'application/json'})
        if self.csrf:
            req.add_header('X-CSRF-Token', self.csrf)
        with self.op.open(req, timeout=self.timeout) as r:
            tok = r.headers.get('X-CSRF-Token') or r.headers.get('X-Updated-CSRF-Token')
            if tok:
                self.csrf = tok
            raw = r.read()
        return json.loads(raw.decode('utf-8', 'replace') or '{}')

    def login(self) -> None:
        creds = {'username': self.user, 'password': self.password}
        try:                                       # UniFi OS (gateways, Cloud Keys, UniFi OS Server)
            self._req('/api/auth/login', dict(creds, remember=False))
            self.prefix, self.flavour = '/proxy/network', 'UniFi OS'
            return
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise ReaderError('UniFi refused the view-only account (wrong name or password)')
        except (urllib.error.URLError, OSError, ValueError):
            pass
        try:                                       # the classic Network Application (the gobox's controller)
            self._req('/api/login', creds)
            self.prefix, self.flavour = '', 'UniFi Network Application'
        except urllib.error.HTTPError as e:
            raise ReaderError('UniFi log-in failed (%s)' % e.code)
        except (urllib.error.URLError, OSError) as e:
            raise ReaderError('UniFi controller not answering at %s (%s)' % (self.base, e))

    def get(self, what: str, body: Optional[Dict] = None) -> List[Dict]:
        if self.prefix is None:
            self.login()
        path = '%s/api/s/%s/%s' % (self.prefix, self.site, what)
        try:
            data = self._req(path, body)
        except urllib.error.HTTPError as e:
            if e.code != 401:
                raise
            self.login()
            data = self._req(path, body)
        return data.get('data', []) if isinstance(data, dict) else []

    def fetch(self) -> Tuple[List[Dict], List[Dict], List[Dict], str]:
        clients, devices = self.get('stat/sta'), self.get('stat/device')
        try:
            dpi = self.get('stat/stadpi', {'type': 'by_cat'})
        except (urllib.error.URLError, OSError, ValueError):
            dpi = []
        return clients, devices, dpi, ''


# --- TP-Link Omada (NOT YET TRIED ON HARDWARE) -----------------------------------------------------------

class OmadaReader:
    kind = 'omada'

    def __init__(self, base: str, site: str, user: str, password: str, timeout: float = 15):
        self.base, self.site_name, self.user, self.password, self.timeout = base.rstrip('/'), site, user, password, timeout
        self.op, self.jar = _opener(timeout)
        self.cid, self.token, self.site_id = '', '', ''

    def _req(self, path: str, body: Optional[Dict] = None) -> Dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method='POST' if data else 'GET',
                                     headers={'Content-Type': 'application/json', 'Accept': 'application/json'})
        if self.token:
            req.add_header('Csrf-Token', self.token)
        with self.op.open(req, timeout=self.timeout) as r:
            out = json.loads(r.read().decode('utf-8', 'replace') or '{}')
        if isinstance(out, dict) and out.get('errorCode', 0) not in (0, None):
            raise ReaderError('Omada: %s (code %s)' % (out.get('msg', 'error'), out.get('errorCode')))
        return out.get('result', {}) if isinstance(out, dict) else {}

    def login(self) -> None:
        try:
            info = self._req('/api/info')
            self.cid = info.get('omadacId') or ''
            res = self._req('/%s/api/v2/login' % self.cid, {'username': self.user, 'password': self.password})
            self.token = res.get('token', '')
            sites = self._req('/%s/api/v2/sites?currentPage=1&currentPageSize=100' % self.cid).get('data', [])
        except urllib.error.HTTPError as e:
            raise ReaderError('Omada log-in failed (%s)' % e.code)
        except (urllib.error.URLError, OSError) as e:
            raise ReaderError('Omada controller not answering at %s (%s)' % (self.base, e))
        pick = [s for s in sites if s.get('name') == self.site_name] or sites
        if not pick:
            raise ReaderError('Omada: no site to read')
        self.site_id = pick[0].get('id', '')

    def fetch(self) -> Tuple[List[Dict], List[Dict], List[Dict], str]:
        if not self.site_id:
            self.login()
        base = '/%s/api/v2/sites/%s' % (self.cid, self.site_id)
        cl = self._req(base + '/clients?currentPage=1&currentPageSize=1000&filters.active=true').get('data', [])
        dv = self._req(base + '/devices')
        dv = dv if isinstance(dv, list) else dv.get('data', [])
        clients = [{'mac': c.get('mac', ''), 'essid': c.get('ssid') or c.get('networkName') or '?',
                    'ap_mac': c.get('apMac', ''), 'signal': c.get('rssi'), 'rx_bytes': c.get('trafficDown', 0) or 0,
                    'tx_bytes': c.get('trafficUp', 0) or 0, 'uptime': c.get('uptime'),
                    'is_wired': not c.get('wireless', True), 'hostname': c.get('name') or c.get('hostName') or '',
                    'oui': c.get('vendor') or '', 'radio_proto': c.get('wifiMode') or ''} for c in cl]
        devices = [{'type': 'uap', 'mac': d.get('mac', ''), 'name': d.get('name') or d.get('model'),
                    'model': d.get('model'), 'num_sta': d.get('clientNum'),
                    'state': 1 if d.get('status') in (14, 1, 'connected') or d.get('statusCategory') == 1 else 0,
                    'radio_table_stats': []} for d in dv if d.get('type') in ('ap', None)]
        return clients, devices, [], 'Omada: channel use and per-radio figures are not read yet.'


# --- no controller: the kit's own DHCP leases --------------------------------------------------------------

def read_leases(path: str) -> List[Dict]:
    """dnsmasq's lease file: 'expiry mac ip hostname client-id' per line."""
    out = []
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                p = line.split()
                if len(p) >= 4:
                    out.append({'expiry': int(p[0]) if p[0].isdigit() else 0, 'mac': p[1].lower(), 'ip': p[2],
                                'hostname': '' if p[3] == '*' else p[3]})
    except OSError:
        pass
    return out


class LeasesReader:
    kind = 'leases'

    def __init__(self, leases_path: str, networks: Dict[str, str], kind: str = 'other', clock=time.time):
        self.path, self.kind, self.clock = leases_path, kind, clock
        self.nets = [(name, ipaddress.ip_network(cidr)) for name, cidr in networks.items()]

    def net_of(self, ip: str) -> str:
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            return '?'
        return next((name for name, n in self.nets if a in n), 'other')

    def fetch(self) -> Tuple[List[Dict], List[Dict], List[Dict], str]:
        now = self.clock()
        live = [l for l in read_leases(self.path) if not l['expiry'] or l['expiry'] > now]
        clients = [{'mac': l['mac'], 'essid': self.net_of(l['ip']), 'ap_mac': '', 'signal': None, 'rx_bytes': 0,
                    'tx_bytes': 0, 'uptime': None, 'is_wired': False, 'hostname': l['hostname'], 'oui': '',
                    'radio_proto': ''} for l in live]
        devices = [{'type': 'uap', 'mac': '', 'name': 'Access point (%s)' % ('basic' if self.kind == 'basic' else 'no controller'),
                    'model': '', 'num_sta': len([c for c in clients if c['essid'] not in ('devices',)]),
                    'state': 1, 'radio_table_stats': []}]
        note = ('No controller to read for this access point type: devices are counted from the kit\'s own '
                'address list (DHCP), per network. Channel, busy % and signal need a supported controller '
                '(UniFi or Omada).')
        return clients, devices, [], note


KIT_NETWORKS = {'devices': '192.168.223.0/24', 'ops': '192.168.210.0/24', 'info': '192.168.212.0/22',
                'calling': '192.168.216.0/22'}


def make_reader(kind: str, cfg, cred: Dict):
    """The reader for this station, or None (with the reason)."""
    kind = (kind or 'unifi').strip().lower()
    if kind not in TYPES:
        return None, 'unknown access point type %r' % kind
    if kind == 'none':
        return None, 'no Wi-Fi monitor on this station'
    if kind in ('other', 'basic'):
        nets = KIT_NETWORKS
        try:
            nets = json.loads(cfg.kit_networks) if cfg.kit_networks else KIT_NETWORKS
        except ValueError:
            pass
        return LeasesReader(cfg.leases_path, nets, kind), ''
    if not cfg.unifi_url:
        return None, 'no controller address set (NETWATCH_UNIFI_URL)'
    if not cred.get('user'):
        return None, ('no view-only account set yet (run: docker exec -it netwatch python netwatch.py set-unifi)')
    cls = OmadaReader if kind == 'omada' else UniFiReader
    return cls(cfg.unifi_url, cfg.unifi_site, cred['user'], cred.get('password', ''), cfg.timeout), ''
