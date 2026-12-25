"""Which device sent a form (2026-10-19).

The message log notes, for every public message and every served-agency form,
the device and network it came from, so operators can see "who sent what" at a
public shelter.  This stays on the server: it is never put into the Winlink
message itself.  The public form and the agency sign-in say that it is kept.

What the server can know without help from the gateway:
  * the phone's network address (nginx's X-Real-IP; a phone cannot fake it);
  * which Wi-Fi that address belongs to;
  * the device family, system and browser, from the browser's own description;
  * when that address tapped Continue on the welcome pop-up.
The hardware (MAC) address and the phone's own name are only known to the
UniFi gateway, so they are not here.
"""
import ipaddress
import json
import os
import re
import time
from typing import Dict

NETWORKS = [
    ('192.168.212.0/22', 'shelter Wi-Fi'),
    ('192.168.216.0/22', 'Calls + Info Wi-Fi'),
    ('192.168.211.0/24', 'AREDN side'),
    ('10.10.69.0/24', 'AREDN mesh'),
    ('192.168.208.0/20', 'Ops network'),
    ('127.0.0.0/8', 'the server itself'),
    ('172.16.0.0/12', 'the server itself'),
]


def network_of(ip: str) -> str:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return ''
    for net, label in NETWORKS:
        if a in ipaddress.ip_network(net):
            return label
    return 'internet' if a.is_global else 'other network'


def _ver(m, n=1) -> str:
    return m.group(n).replace('_', '.') if m else ''


def device_of(ua: str) -> str:
    """'iPhone, iOS 17.4, Safari' / 'Android 14 (SM-S918U), Chrome 120' / 'Windows, Edge 129'."""
    ua = ua or ''
    if not ua:
        return 'unknown device'
    # system
    if 'iPad' in ua:
        system = 'iPad, iPadOS %s' % _ver(re.search(r'OS (\d+[_\d]*)', ua))
    elif 'iPhone' in ua:
        system = 'iPhone, iOS %s' % _ver(re.search(r'OS (\d+[_\d]*)', ua))
    elif 'Android' in ua:
        m = re.search(r'Android ([\d.]+)(?:;\s*([^;)]+))?', ua)
        model = (m.group(2) or '').strip() if m else ''
        model = '' if model in ('K', 'Mobile', 'wv') else model
        system = 'Android %s%s' % (m.group(1) if m else '', (' (%s)' % model) if model else '')
    elif 'Windows' in ua:
        system = 'Windows'
    elif 'Macintosh' in ua or 'Mac OS X' in ua:
        system = 'Mac'
    elif 'CrOS' in ua:
        system = 'Chromebook'
    elif 'Linux' in ua:
        system = 'Linux'
    else:
        system = 'other device'
    # browser
    for pattern, name in ((r'EdgA?/(\d+)', 'Edge'), (r'SamsungBrowser/(\d+)', 'Samsung Internet'),
                          (r'Firefox/(\d+)', 'Firefox'), (r'FxiOS/(\d+)', 'Firefox'), (r'CriOS/(\d+)', 'Chrome'),
                          (r'OPR/(\d+)', 'Opera'), (r'Chrome/(\d+)', 'Chrome'), (r'Version/(\d+)[\d.]* .*Safari', 'Safari')):
        m = re.search(pattern, ua)
        if m:
            return '%s, %s %s' % (system.strip().rstrip(','), name, m.group(1))
    if 'CaptiveNetworkSupport' in ua or 'wispr' in ua.lower():
        return '%s, sign-in pop-up' % system
    return system.strip()


def popup_time(ip: str, state_dir: str) -> str:
    """When this address tapped Continue on the welcome pop-up (UTC), if known."""
    try:
        with open(os.path.join(state_dir, 'released.json'), encoding='utf-8') as f:
            when = (json.load(f) or {}).get(ip)
        return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(float(when))) if when else ''
    except (OSError, ValueError, TypeError):
        return ''


def capture(request, captive_dir: str = '') -> Dict:
    """The facts for one request, ready to store (short strings only)."""
    ip = (request.headers.get('X-Real-IP') or request.remote_addr or '').strip()[:45]
    ua = (request.headers.get('User-Agent') or '')[:300]
    out = {'ip': ip, 'network': network_of(ip), 'device': device_of(ua), 'ua': ua}
    p = popup_time(ip, captive_dir) if captive_dir else ''
    if p:
        out['popup_at'] = p
    return out


def text(entry: Dict) -> str:
    """'iPhone, iOS 17.4, Safari 17 · shelter Wi-Fi · 192.168.213.45' for the Manager's log."""
    d = entry.get('from_device') or {}
    if not isinstance(d, dict) or not (d.get('device') or d.get('ip')):
        return ''
    return ' · '.join(x for x in (d.get('device', ''), d.get('network', ''), d.get('ip', '')) if x)
