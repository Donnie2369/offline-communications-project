"""Wi-Fi signs: read the Wi-Fi names from a UniFi controller (24 Nov 2026).

Field request (23 Nov, option B): the station's Wi-Fi comes from UniFi access points, so the server doesn't
know its names.  This lets an admin point the Wi-Fi signs card at the UniFi controller, read the names, add them to
the list, and be warned (yellow) when UniFi's names no longer match the printed signs.

**It only ever reads.**  Nothing here can rename or change anything on UniFi: every request it makes is a GET,
except signing in and signing out.  To rename a Wi-Fi, change it in UniFi, then press Look again.

How it signs in, in the order an admin is advised to use:
1. A **View Only** local UniFi account made just for this (never the admin's own login): UniFi OS consoles
   (POST /api/auth/login, the network application under /proxy/network/...) and older stand-alone controllers
   (POST /api/login, /api/s/<site>/rest/wlanconf).  Signed out after each read.
2. A UniFi **API key** (X-API-KEY on /proxy/network/integration/v1/sites/<id>/wifi/broadcasts).  UniFi API keys can
   have more rights than reading, so the guide says to make it while signed in as the View Only account.

Wi-Fi passwords that come back in UniFi's answer (x_passphrase, passphrase, ...) are dropped at once: never kept,
logged or shown.  Names only.

Safety:
* The secret (password or key) is typed once and kept in <manager data>/wifi-signs/unifi.json, mode 0600, never
  shown again ("saved 23 Nov by tester, Change / Remove"), never in a log, report, help request, the Station Record
  or the hub check-in.  The full system backup includes the Manager's data folder, so it is in that backup too
  (the backup holds passwords anyway and is kept private).
* Only the address the admin typed is contacted, and it must be a private (local network) address or a .local
  name that resolves to one.  Short time-outs; redirects are never followed.
* Certificates: a UniFi controller's certificate is usually its own (self-made).  The first time, the card shows
  its fingerprint (SHA-256) and the admin confirms "Trust this controller"; from then on it is pinned, and a
  changed certificate stops the reads with "Certificate changed".  Certificate checking is never quietly off:
  the pin is checked on every connection.
"""

import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit

TIMEOUT = 8
CHECK_EVERY = 24 * 3600
SECRET_KEYS = re.compile(r'(?i)pass|psk|secret|key')   # anything like a Wi-Fi password in UniFi's answer
MAX_ANSWER = 2 * 1000 * 1000
FILE = 'unifi.json'
_allow_loopback = False     # tests only (a fake controller on 127.0.0.1); not settable from outside


class Problem(Exception):
    """A plain-words reason the read didn't work."""


class NeedsTrust(Exception):
    """The controller's certificate isn't trusted yet; .fingerprint says which one."""

    def __init__(self, fingerprint: str):
        super().__init__(fingerprint)
        self.fingerprint = fingerprint


# --------------------------------------------------------------------------- settings (the secret stays here)

def _folder() -> str:
    from flask import current_app
    base = current_app.config.get('MANAGER_DATA_FOLDER') or os.path.join(
        current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager')
    d = os.path.join(base, 'wifi-signs')
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def _path() -> str:
    return os.path.join(_folder(), FILE)


def load() -> Dict:
    try:
        if os.path.islink(_path()):
            return {}
        with open(_path(), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(d: Dict) -> None:
    path = _path()
    tmp = path + '.tmp'
    try:
        os.remove(tmp)
    except OSError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, path)


def public(d: Optional[Dict] = None) -> Dict:
    """What the card may show: never the password or the key."""
    d = load() if d is None else d
    return {k: d.get(k) for k in ('address', 'how', 'username', 'site', 'saved_at', 'saved_by', 'fingerprint',
                                  'trusted', 'new_fingerprint', 'found', 'checked_at', 'error', 'sites')} | {
        'has_secret': bool(d.get('password') or d.get('api_key'))}


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


# --------------------------------------------------------------------------- the address

def _private(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if a.is_loopback:
        return _allow_loopback
    return (a.is_private or a.is_link_local) and not a.is_unspecified and not a.is_multicast


def check_address(text: str) -> Tuple[str, int, str]:
    """(host, port, clean address) for an address an admin typed; Problem if it isn't a local one."""
    text = (text or '').strip()
    if not re.match(r'^https?://', text, re.I):
        text = 'https://' + text
    u = urlsplit(text)
    if u.scheme.lower() != 'https':
        raise Problem('use https (UniFi controllers answer on https)')
    host = (u.hostname or '').lower()
    if not host or u.username or u.password or (u.path not in ('', '/')) or u.query:
        raise Problem('type just the controller\'s address, for example https://192.168.1.1')
    port = u.port or 443
    if _private(host):
        return host, port, 'https://%s%s' % (host if ':' not in host else '[%s]' % host, '' if port == 443 else ':%d' % port)
    if not re.match(r'^[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})*\.local$', host):
        raise Problem("only a controller on this station's own network: a local address such as 192.168.1.1, "
                      "or a name ending in .local")
    try:
        addrs = {i[4][0] for i in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)}
    except OSError:
        raise Problem("couldn't find %s on the network" % host)
    if not addrs or not all(_private(a) for a in addrs):
        raise Problem('%s does not point to a local address' % host)
    return host, port, 'https://%s%s' % (host, '' if port == 443 else ':%d' % port)


# --------------------------------------------------------------------------- talking to it (pinned, no redirects)

def fingerprint_of(host: str, port: int) -> str:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE          # we look at the certificate ourselves and compare its fingerprint
    try:
        with socket.create_connection((host, port), timeout=TIMEOUT) as raw:
            with ctx.wrap_socket(raw, server_hostname=host) as s:
                der = s.getpeercert(binary_form=True)
    except (OSError, ssl.SSLError) as e:
        raise Problem("couldn't reach the controller (%s)" % (getattr(e, 'strerror', None) or str(e))[:80])
    return ':'.join('%02X' % b for b in hashlib.sha256(der).digest())


class _Pinned(http.client.HTTPSConnection):
    """An https connection that refuses any certificate but the pinned one."""

    def __init__(self, host, port, pin):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        super().__init__(host, port, timeout=TIMEOUT, context=ctx)
        self._pin = pin

    def connect(self):
        super().connect()
        der = self.sock.getpeercert(binary_form=True)
        got = ':'.join('%02X' % b for b in hashlib.sha256(der).digest())
        if got != self._pin:
            self.close()
            raise NeedsTrust(got)


class _Session:
    def __init__(self, host: str, port: int, pin: str):
        self.host, self.port, self.pin = host, port, pin
        self.cookies: Dict[str, str] = {}
        self.headers: Dict[str, str] = {}

    def call(self, method: str, path: str, body: Optional[Dict] = None) -> Tuple[int, object]:
        conn = _Pinned(self.host, self.port, self.pin)
        hdrs = {'Accept': 'application/json', 'User-Agent': 'kj6ttn-wifi-signs'}
        hdrs.update(self.headers)
        if self.cookies:
            hdrs['Cookie'] = '; '.join('%s=%s' % kv for kv in self.cookies.items())
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            hdrs['Content-Type'] = 'application/json'
        try:
            conn.request(method, path, body=data, headers=hdrs)
            r = conn.getresponse()
            raw = r.read(MAX_ANSWER + 1)
            for k, v in r.getheaders():
                if k.lower() == 'set-cookie':
                    name, _, rest = v.partition('=')
                    self.cookies[name.strip()] = rest.split(';', 1)[0]
                if k.lower() == 'x-csrf-token' or k.lower() == 'x-updated-csrf-token':
                    self.headers['X-CSRF-Token'] = v
        except NeedsTrust:
            raise
        except (OSError, http.client.HTTPException) as e:
            raise Problem("couldn't reach the controller (%s)" % str(e)[:80])
        finally:
            conn.close()
        if len(raw) > MAX_ANSWER:
            raise Problem('the controller sent far too much')
        try:
            return r.status, json.loads(raw.decode('utf-8') or 'null')
        except ValueError:
            return r.status, None


# --------------------------------------------------------------------------- reading the names

def _strip_secrets(obj):
    """Drop anything that looks like a password from UniFi's answer, at once, before anything else sees it."""
    if isinstance(obj, dict):
        return {k: _strip_secrets(v) for k, v in obj.items() if not SECRET_KEYS.search(k)}
    if isinstance(obj, list):
        return [_strip_secrets(v) for v in obj]
    return obj


def _rows_from_wlanconf(data) -> List[Dict]:
    out = []
    for w in (data or {}).get('data') or [] if isinstance(data, dict) else []:
        if isinstance(w, dict) and w.get('name'):
            out.append({'name': str(w['name'])[:32], 'enabled': bool(w.get('enabled', True)),
                        'hidden': bool(w.get('hide_ssid')), 'open': (w.get('security') or 'open') == 'open'})
    return out


def _rows_from_broadcasts(data) -> List[Dict]:
    out = []
    items = data.get('data') if isinstance(data, dict) else data
    for w in items or []:
        if isinstance(w, dict) and w.get('name'):
            sec = w.get('securityConfiguration') or {}
            out.append({'name': str(w['name'])[:32], 'enabled': bool(w.get('enabled', True)),
                        'hidden': bool(w.get('hideName') or w.get('hidden') or w.get('broadcastingHidden')),
                        'open': str(sec.get('type') or 'OPEN').upper() == 'OPEN'})
    return out


def read_names(cfg: Dict) -> Dict:
    """{'networks': [{name, enabled, hidden, open}], 'sites': [...]}.  Problem or NeedsTrust on trouble."""
    host, port, _ = check_address(cfg.get('address', ''))
    pin = cfg.get('fingerprint') if cfg.get('trusted') else ''
    if not pin:
        raise NeedsTrust(fingerprint_of(host, port))
    s = _Session(host, port, pin)
    site = cfg.get('site') or ''
    if cfg.get('how') == 'key':
        s.headers['X-API-KEY'] = cfg.get('api_key', '')
        st, data = s.call('GET', '/proxy/network/integration/v1/sites')
        if st in (401, 403):
            raise Problem('the UniFi API key was refused')
        if st != 200:
            raise Problem("the controller didn't answer the API key route (%d)" % st)
        sites = [x for x in (data.get('data') if isinstance(data, dict) else data) or [] if isinstance(x, dict)]
        chosen = next((x for x in sites if x.get('id') == site or x.get('internalReference') == site), sites[0] if sites else None)
        if not chosen:
            raise Problem('the controller has no sites')
        st, data = s.call('GET', '/proxy/network/integration/v1/sites/%s/wifi/broadcasts' % chosen.get('id'))
        if st in (401, 403):
            raise Problem("this API key can't read Wi-Fi settings")
        if st != 200:
            raise Problem("the controller didn't list the Wi-Fi (%d)" % st)
        return {'networks': _rows_from_broadcasts(_strip_secrets(data)),
                'sites': [{'id': x.get('id'), 'name': x.get('name') or x.get('internalReference')} for x in sites]}
    # A View Only account: UniFi OS console first, then an older stand-alone controller.
    creds = {'username': cfg.get('username', ''), 'password': cfg.get('password', ''), 'remember': False}
    st, _ = s.call('POST', '/api/auth/login', creds)
    prefix, logout = '/proxy/network', '/api/auth/logout'
    if st == 404:
        st, _ = s.call('POST', '/api/login', creds)
        prefix, logout = '', '/api/logout'
    if st in (400, 401, 403):
        raise Problem('the UniFi account was refused (check the user name and password)')
    if st not in (200, 204):
        raise Problem("the controller didn't take the sign-in (%d)" % st)
    try:
        st, data = s.call('GET', prefix + '/api/self/sites')
        sites = [x for x in (data or {}).get('data') or [] if isinstance(x, dict)] if isinstance(data, dict) else []
        names = [x.get('name') for x in sites if x.get('name')] or ['default']
        site = site if site in names else names[0]
        st, data = s.call('GET', prefix + '/api/s/%s/rest/wlanconf' % site)
        if st in (401, 403):
            raise Problem("this account can't read Wi-Fi settings")
        if st != 200:
            raise Problem("the controller didn't list the Wi-Fi (%d)" % st)
        return {'networks': _rows_from_wlanconf(_strip_secrets(data)),
                'sites': [{'id': x.get('name'), 'name': x.get('desc') or x.get('name')} for x in sites]}
    finally:
        try:
            s.call('POST', logout, {})
        except Exception:
            pass


def look(cfg: Dict) -> Dict:
    """Read now and keep what was found (names only) and when.  Never raises."""
    try:
        got = read_names(cfg)
        cfg.update(found=got['networks'], sites=got['sites'], checked_at=_now(), error='')
    except NeedsTrust as e:
        cfg['new_fingerprint'] = e.fingerprint
        cfg['checked_at'] = _now()
        cfg['error'] = ('Certificate changed: the controller now shows a different certificate. If you replaced or '
                        'reset the controller, check the fingerprint below and press Trust; otherwise someone may be '
                        'pretending to be it.') if cfg.get('trusted') else ''
    except Problem as e:
        cfg.update(error=str(e)[:200], checked_at=_now())
    except Exception as e:                    # never a raw error on the card
        cfg.update(error="the controller's answer couldn't be read", checked_at=_now())
        try:
            from flask import current_app
            current_app.logger.warning('unifi read: %s', type(e).__name__)
        except Exception:
            pass
    return cfg


def drift(saved: List[Dict], found: List[Dict]) -> List[str]:
    """Plain lines when UniFi's names no longer match the printed signs (only names UniFi broadcasts count)."""
    on = [f['name'] for f in found or [] if f.get('enabled') and not f.get('hidden')]
    names = [s.get('name') for s in saved or [] if s.get('name')]
    gone = [n for n in names if n not in on]
    new = [n for n in on if n not in names]
    if len(gone) == 1 and len(new) == 1:
        return ['UniFi now calls it %s; your signs say %s. Update the list and reprint.' % (new[0], gone[0])]
    return ['UniFi has no Wi-Fi called %s any more; your signs still say it. Update the list and reprint.' % n
            for n in gone]


def daily(app) -> None:
    """Once a day (the Manager's background pass): read the names again, quietly."""
    with app.app_context():
        cfg = load()
        if not (cfg.get('trusted') and (cfg.get('password') or cfg.get('api_key'))):
            return
        if time.time() - _epoch(cfg.get('checked_at')) < CHECK_EVERY:
            return
        save(look(cfg))


def _epoch(text) -> float:
    try:
        return datetime.strptime(str(text), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return 0.0
