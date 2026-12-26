#!/usr/bin/env python3
"""meshweb.py - the station's public website over the AREDN mesh (after the 24 Oct 2026 street fair).

A USB network adapter on the server goes to a LAN port of the station's AREDN node.  Mesh users can then
READ the public site (home, library, info, Current Events); nothing else:

  * the adapter gets a fixed mesh address.  Its routes are in a table of their own (25 Dec 2026), used only to
    ANSWER visitors who came in by the adapter: the station's own routes don't change at all, so a node whose
    LAN also reaches the server another way (the QTH, through its gateway) keeps working as before.  The
    adapter is never the internet route and never the name service (the node's DHCP offered both);
  * firewall: from the mesh only new connections to the website on port 80 (and ping).  No https (FCC
    Part 97: nothing scrambled over the mesh), no SSH, nothing passes through the server between the mesh
    and the station's own networks or the internet, in either direction;
  * nginx: requests from mesh addresses may only GET or HEAD public pages; the Manager, forms (all of
    them), Pat, File Browser, the Recovery Kit, the share page and the fair recorder answer 403; never
    redirected to https; each download is kept to a polite speed so the mesh's radio links stay usable.

    python3 meshweb.py find --mac 6c:6e:07:2d:42:60          the adapter now: name, address, gateway (JSON)
    python3 meshweb.py netplan --mac M --addr A/P --gw G       the netplan file for the adapter
    python3 meshweb.py firewall --if NAME                      the firewall script
    python3 meshweb.py nginx IN OUT                            nginx.conf with the mesh rules added (idempotent)
Nothing here changes the computer; the package's install.sh does, with backups.
"""
import argparse
import ipaddress
import json
import re
import subprocess
import sys

MESH_NETS = ('10.0.0.0/8', '44.32.112.0/20')      # AREDN addresses (and the AREDN part of 44net the node routes)
MESH_RATE = '512k'                                # bytes/s per download (about 4 Mbit/s)
TABLE = 142                                       # the adapter's own routing table
MARKNO = 5153                                     # the mark on connections that came in by the adapter (0x1421)
MESH_CONN = 6                                     # connections at once per mesh address
MARK = '# --- Website over the AREDN mesh (meshweb)'
KNOWN = {  # station adapters seen so far: hostname -> (mac, address, node)
    'kj6ttn-gobox': ('6c:6e:07:2d:42:60', '10.96.137.42/27', '10.96.137.33'),
}


# ---- the adapter ---------------------------------------------------------------------------------

def norm_mac(mac):
    m = re.sub(r'[^0-9a-f]', '', (mac or '').lower())
    if len(m) != 12:
        raise ValueError('not a hardware address: %r' % mac)
    return ':'.join(m[i:i + 2] for i in range(0, 12, 2))


def find(mac, ip_addr_json, ip_route_json):
    """From `ip -j addr` and `ip -j route` output: the adapter with this hardware address."""
    mac = norm_mac(mac)
    for link in ip_addr_json:
        if (link.get('address') or '').lower() != mac:
            continue
        name = link.get('ifname')
        addr = None
        for a in link.get('addr_info') or []:
            if a.get('family') == 'inet':
                addr = '%s/%s' % (a['local'], a['prefixlen'])
                break
        gw = None
        for r in ip_route_json:
            if r.get('dev') == name and r.get('gateway') and r.get('dst') in ('default', '10.0.0.0/8'):
                gw = r['gateway']
                if r.get('dst') == '10.0.0.0/8':
                    break
        return {'if': name, 'addr': addr, 'gw': gw, 'up': 'LOWER_UP' in (link.get('flags') or []),
                'default_via_adapter': any(r.get('dev') == name and r.get('dst') == 'default'
                                           for r in ip_route_json)}
    return None


def check_addr(addr, gw):
    iface = ipaddress.ip_interface(addr)
    if not iface.ip.is_private or iface.ip not in ipaddress.ip_network('10.0.0.0/8'):
        raise ValueError('%s is not an AREDN (10.x) address' % addr)
    g = ipaddress.ip_address(gw)
    if g not in iface.network or g == iface.ip:
        raise ValueError('the node %s is not on the same small network as %s' % (gw, addr))
    if iface.network.prefixlen < 24:
        raise ValueError('%s: an AREDN node LAN is /24 or smaller' % addr)
    return str(iface), str(g)


def netplan(mac, addr, gw):
    mac = norm_mac(mac)
    addr, gw = check_addr(addr, gw)
    iface = ipaddress.ip_interface(addr)
    ip = str(iface.ip)
    t = '          table: %d\n' % TABLE
    routes = '        - to: %s\n          scope: link\n%s' % (iface.network, t)
    routes += ''.join('        - to: %s\n          via: %s\n          on-link: true\n%s' % (n, gw, t) for n in MESH_NETS)
    return ('# kj6ttn: the USB adapter on the AREDN node (meshweb).  Fixed mesh address.  Its routes are in table %d,\n'
            '# used only for answers to visitors who came in by it: never the internet route, never the name service,\n'
            "# and the station's own routes are untouched.  Undo: delete this file, then\n"
            '#   sudo netplan generate && sudo networkctl reload\n'
            'network:\n'
            '  version: 2\n'
            '  ethernets:\n'
            '    00-kj6ttn-mesh:\n'
            '      renderer: networkd\n'
            '      match:\n'
            '        macaddress: "%s"\n'
            '      dhcp4: false\n'
            '      dhcp6: false\n'
            '      accept-ra: false\n'
            '      link-local: []\n'
            '      optional: true\n'
            '      addresses: [%s/32]\n'
            '      routes:\n%s'
            '      routing-policy:\n'
            '        - from: %s/32\n          table: %d\n          priority: 1420\n'
            '        - from: 0.0.0.0/0\n          mark: %d\n          table: %d\n          priority: 1421\n'
            ) % (TABLE, mac, ip, routes, ip, TABLE, MARKNO, TABLE)


# ---- the firewall ---------------------------------------------------------------------------------

def firewall(ifname):
    """The firewall script.  The chains are loaded in one go (iptables-restore), so they are never half
    built; if loading fails, the adapter is shut completely instead (review, 22 Oct)."""
    if not re.match(r'^[A-Za-z0-9_.-]{1,15}$', ifname or ''):
        raise ValueError('not an interface name: %r' % ifname)
    srcs = ','.join(MESH_NETS)
    rules = '\n'.join([
        '*filter',
        ':KJ6TTN-MESH-IN - [0:0]',
        ':KJ6TTN-MESH-FWD - [0:0]',
        ':KJ6TTN-MESH-OUT - [0:0]',
        '# to the server itself: ping only (no SSH, no name service, no addresses, no Samba)',
        '-A KJ6TTN-MESH-IN -i %(if)s -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN',
        '-A KJ6TTN-MESH-IN -i %(if)s -p icmp --icmp-type echo-request -m limit --limit 5/second -j RETURN',
        '-A KJ6TTN-MESH-IN -i %(if)s -j DROP',
        '# passing through (Docker turns port 80 into the nginx container): the website, plain http only,',
        '# from mesh addresses only, at most 16 connections per address',
        '-A KJ6TTN-MESH-FWD -i %(if)s -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN',
        '-A KJ6TTN-MESH-FWD -i %(if)s -p tcp -m conntrack --ctstate DNAT --ctorigdstport 80 '
        '-m connlimit --connlimit-above 16 --connlimit-mask 32 -j DROP',
        '-A KJ6TTN-MESH-FWD -i %(if)s -s %(srcs)s -p tcp -m conntrack --ctstate DNAT --ctorigdstport 80 -j RETURN',
        '-A KJ6TTN-MESH-FWD -i %(if)s -j DROP',
        '# nothing new from the station\'s networks or containers goes out into the mesh',
        '-A KJ6TTN-MESH-FWD -o %(if)s -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN',
        '-A KJ6TTN-MESH-FWD -o %(if)s -j DROP',
        '-A KJ6TTN-MESH-FWD -j RETURN',
        '# the server itself: only replies and ping go out into the mesh (no updates or https over the radio)',
        '-A KJ6TTN-MESH-OUT -o %(if)s -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN',
        '-A KJ6TTN-MESH-OUT -o %(if)s -p icmp -j RETURN',
        '-A KJ6TTN-MESH-OUT -o %(if)s -j DROP',
        'COMMIT',
        '# connections that came in by the adapter are marked, so their answers (the website is in a container)',
        '# go back out by the adapter and not by the station\'s own route',
        '*mangle',
        ':KJ6TTN-MESH-MARK - [0:0]',
        '-A KJ6TTN-MESH-MARK -i %(if)s -m conntrack --ctstate NEW -j CONNMARK --set-mark %(mark)d',
        '-A KJ6TTN-MESH-MARK -m connmark --mark %(mark)d -j MARK --set-mark %(mark)d',
        'COMMIT',
    ]) % {'if': ifname, 'srcs': srcs, 'mark': MARKNO}
    return '\n'.join([
        '#!/bin/sh',
        '# kj6ttn mesh website firewall (meshweb).  Runs early at every start, before the network comes up.',
        '# From the mesh adapter: ping, and new connections to the website on port 80.  Nothing else in or out,',
        '# nothing passes through the server to or from the mesh.  Its own chains only.',
        'IF=%s' % ifname,
        'shut() { iptables -w -C INPUT -i $IF -j DROP 2>/dev/null || iptables -w -I INPUT 1 -i $IF -j DROP',
        '         iptables -w -C FORWARD -i $IF -j DROP 2>/dev/null || iptables -w -I FORWARD 1 -i $IF -j DROP',
        '         iptables -w -C OUTPUT -o $IF -j DROP 2>/dev/null || iptables -w -I OUTPUT 1 -o $IF -j DROP',
        '         echo "kj6ttn mesh website firewall: rules did not load; adapter $IF SHUT" >&2; exit 1; }',
        'iptables -w -N DOCKER-USER 2>/dev/null || true',
        "iptables-restore -w --noflush <<'RULES' || shut",
        rules,
        'RULES',
        'for j in "INPUT KJ6TTN-MESH-IN" "DOCKER-USER KJ6TTN-MESH-FWD" "FORWARD KJ6TTN-MESH-FWD" "OUTPUT KJ6TTN-MESH-OUT"; do',
        '  set -- $j; iptables -w -C $1 -j $2 2>/dev/null || iptables -w -I $1 1 -j $2 || shut',
        'done',
        'iptables -w -t mangle -C PREROUTING -j KJ6TTN-MESH-MARK 2>/dev/null || '
        'iptables -w -t mangle -I PREROUTING 1 -j KJ6TTN-MESH-MARK || shut',
        '# a full shut from an earlier failed run is lifted once the rules are in',
        'for c in "INPUT -i" "FORWARD -i" "OUTPUT -o"; do set -- $c; iptables -w -D $1 $2 $IF -j DROP 2>/dev/null; done',
        '# the check for forged senders must look at the mark too, or it refuses every visitor',
        'sysctl -q -w net.ipv4.conf.all.src_valid_mark=1 || shut',
        '# no answers to forged sources on this adapter',
        'sysctl -q -w net.ipv4.conf.$IF.rp_filter=1 2>/dev/null || true',
        '# IPv6: the adapter has none (accept-ra off, no link-local); refuse it anyway',
        'if command -v ip6tables >/dev/null 2>&1; then',
        '  for c in "INPUT -i" "FORWARD -i" "FORWARD -o" "OUTPUT -o"; do set -- $c',
        '    ip6tables -w -C $1 $2 $IF -j DROP 2>/dev/null || ip6tables -w -I $1 1 $2 $IF -j DROP; done',
        'fi',
        'echo "kj6ttn mesh website firewall: on ($IF)"',
    ]) + '\n'


UNIT = """[Unit]
Description=kj6ttn mesh website firewall (meshweb: website only, from the AREDN adapter)
# Early, before any network is up, so the adapter is never open at boot (review, 22 Oct).  It needs neither
# Docker nor the kit firewall (it makes DOCKER-USER itself; Docker keeps that chain's rules).
DefaultDependencies=no
After=local-fs.target
Before=network-pre.target
Wants=network-pre.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/kj6ttn-meshweb-firewall

[Install]
WantedBy=multi-user.target
"""


# ---- nginx ----------------------------------------------------------------------------------------

HTTP_BLOCK = MARK + """ (2026-10-22; setup/packages/meshweb-install.sh).
# Requests from mesh addresses: GET/HEAD of public pages only, never https, polite download speed.
geo $from_mesh {
    default            0;
%s}
map "$from_mesh:$request_method:$uri" $mesh_bad_method {
    default                               0;
    "~^1:(GET|HEAD):"                     0;
    "~^1:POST:/info/speedtest/up$"        0;    # the speed test's upload half: thrown away, nothing is kept
    "~^1:"                                1;
}
map "$from_mesh$uri" $mesh_block {
    default                                                                                   0;
    # the public pages' own look (since 6 Nov 2026 the forms program draws them): styles, pictures and the menu
    "~^1/forms/(static|look)/"                                                                0;
    "~*^1/(forms|forms-public|pat|protected|filebrowser|admin|fairlog|share|recovery|translate|manager|captive)(/|$)"  1;
    "~*^1/info/\\.fairlog(/|$)"                                                               1;
    # 25 Dec 2026: no music over amateur radio.  Audio, video and the speed test are fine on AREDN (the owner)
    "~*^1/media/music(/|$)"                                                                   1;
    "~*^1/index\\.php/admin(/|$)"                                                             1;
}
map $from_mesh $https_target {
    1         "";
    default   $https_host;
}
map "$from_mesh$uri" $mesh_rate {
    default                 0;
    "~^1/info/speedtest/"   0;    # a speed test with a limit on it would only measure the limit
    "~^1"                   %s;
}
map $from_mesh $mesh_key {
    1         $binary_remote_addr;
    default   "";
}
limit_conn_zone $mesh_key zone=mesh:1m;
# --- end meshweb

"""

SERVER_RULES = """    # Website over the AREDN mesh (meshweb): read-only public pages, plain http, polite speed (see the top).
    if ($mesh_bad_method) { return 405; }
    if ($mesh_block)      { rewrite ^ /__meshweb_refused last; }
    limit_rate $mesh_rate;
    limit_conn mesh %d;
    location = /__meshweb_refused {
        internal;
        default_type text/plain;
        return 403 "This page is for operators at the station. Mesh visitors can read the public pages.\\n";
    }
""" % MESH_CONN

SERVER_NAMES = r'~^[A-Za-z0-9-]+(\.local)?\.mesh$ ~^[A-Za-z0-9-]+-web$ ~^10\.\d+\.\d+\.\d+$'
MAIN_SERVER_RE = re.compile(r'(?m)^(    server_name hamradiocomms\.org kj6ttn\.com 192\.168\.208\.83)([^;\n]*);\n')
CAPTIVE_RE = re.compile(r'(?m)^(server \{\n    listen 80 default_server;\n    server_name _;\n)')
CAPTIVE_RULES = """    # meshweb: mesh visitors asking for another name get a short note, never the welcome pop-up.
    if ($from_mesh) { rewrite ^ /__meshweb_name last; }
    location = /__meshweb_name {
        internal;
        default_type text/plain;
        return 404 "Open this station's page from the mesh's services list (its name ends in -web.local.mesh).\\n";
    }
"""
HTTPS_IF = '    if ($https_host != "") { return 302 https://$https_host$request_uri; }\n'
HTTPS_IF_OLD = HTTPS_IF.replace('return 302', 'return 301')   # nginx.conf before 8 Nov 2026 (301, now 302)


class PatchError(Exception):
    pass


def nginx_patch(text):
    """nginx.conf with the mesh rules.  Already patched: returned unchanged."""
    if MARK in text:
        return text
    m = list(MAIN_SERVER_RE.finditer(text))
    if len(m) != 1:
        raise PatchError('the main site block (server_name hamradiocomms.org kj6ttn.com 192.168.208.83) '
                         'was found %d times, expected once' % len(m))
    if text.count(HTTPS_IF) == 0 and text.count(HTTPS_IF_OLD) == 1:
        text = text.replace(HTTPS_IF_OLD, HTTPS_IF)
    if text.count(HTTPS_IF) != 1:
        raise PatchError('the https redirect line was found %d times, expected once' % text.count(HTTPS_IF))
    if len(CAPTIVE_RE.findall(text)) != 1:
        raise PatchError('the welcome pop-up server block (listen 80 default_server) was not found once')
    first_server = re.search(r'(?m)^server \{', text)
    if not first_server:
        raise PatchError('no server block')
    geo_lines = ''.join('    %-18s 1;\n' % n for n in MESH_NETS)
    http = HTTP_BLOCK % (geo_lines, MESH_RATE)
    # 1. the http-level maps, just before the first server block
    text = text[:first_server.start()] + http + text[first_server.start():]
    # 2. mesh names on the main site: names ending .local.mesh and 10.x numbers
    m = MAIN_SERVER_RE.search(text)
    names = m.group(2) + ' ' + SERVER_NAMES
    text = text[:m.start()] + m.group(1) + names + ';\n' + SERVER_RULES + text[m.end():]
    # 3. the welcome pop-up server: mesh visitors asking for another name get a short note
    text = CAPTIVE_RE.sub(lambda mm: mm.group(1) + CAPTIVE_RULES, text, count=1)
    # 4. mesh visitors are never sent to https
    text = text.replace(HTTPS_IF, '    if ($https_target != "") { return 302 https://$https_target$request_uri; }   '
                                  '# meshweb: never https for the mesh\n')
    return text


# ---- command line -----------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    f = sub.add_parser('find')
    f.add_argument('--mac', required=True)
    n = sub.add_parser('netplan')
    n.add_argument('--mac', required=True)
    n.add_argument('--addr', required=True)
    n.add_argument('--gw', required=True)
    w = sub.add_parser('firewall')
    w.add_argument('--if', dest='ifname', required=True)
    g = sub.add_parser('nginx')
    g.add_argument('src')
    g.add_argument('dst')
    k = sub.add_parser('known')
    k.add_argument('host')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'find':
            addrs = json.loads(subprocess.run(['ip', '-j', 'addr'], capture_output=True, text=True).stdout or '[]')
            routes = json.loads(subprocess.run(['ip', '-j', '-4', 'route'], capture_output=True,
                                               text=True).stdout or '[]')
            r = find(a.mac, addrs, routes)
            if not r:
                print('no adapter with hardware address %s (is it plugged into the server?)' % a.mac,
                      file=sys.stderr)
                return 2
            print(json.dumps(r))
        elif a.cmd == 'netplan':
            sys.stdout.write(netplan(a.mac, a.addr, a.gw))
        elif a.cmd == 'firewall':
            sys.stdout.write(firewall(a.ifname))
        elif a.cmd == 'nginx':
            text = open(a.src, encoding='utf-8').read()
            out = nginx_patch(text)
            open(a.dst, 'w', encoding='utf-8').write(out)
            print('already has the mesh rules' if out == text else 'mesh rules added')
        elif a.cmd == 'known':
            v = KNOWN.get(a.host)
            if not v:
                return 1
            print(' '.join(v))
    except (ValueError, PatchError) as e:
        print('meshweb: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
