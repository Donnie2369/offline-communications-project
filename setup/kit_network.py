#!/usr/bin/env python3
"""kit_network.py - the portable kit's own network on LAN 2 (2026-10-21).

The kit (gobox) hands out addresses and names itself, so it works with nothing plugged into the internet
port (LAN 1: Starlink, an EOC network, the house).  LAN 2 goes to the kit's switch and Wi-Fi access point.
One cable carries four networks, kept apart by VLAN tags (an unmanaged switch passes tags through):

  network  VLAN      kit address        range                who                    reaches
  server   -         192.168.208.83     -                    the server itself (kj6ttn.com), as at the QTH
  devices  untagged  192.168.223.1/24   .223.50-.250         access point, switch   everything (management)
  ops      10        192.168.210.1/24   .210.50-.250         operators              server + internet
  info     20        192.168.212.1/22   .212.20-.215.250     the public             server only, welcome pop-up
  calling  30        192.168.216.1/22   .216.20-.219.250     the public             Wi-Fi calling + the server

The SAME numbers as the QTH (21 Oct 07:37: "option a"), so every station and kit looks alike: same
server address, same ranges, the QTH's web server settings work unchanged.  The kit leaves out the QTH's
Switch network (192.168.209.x) so that its internet port can be plugged into a QTH Switch-network port for
internet with no clash.  Known limit: while plugged into the QTH, the kit cannot reach the QTH's server (both
are 192.168.208.83).  A work-around is planned after the 24 Oct street fair (docs/KIT-NETWORK.md).

    python3 setup/kit_network.py write OUT [--lan1 enp1s0] [--lan2 enp2s0]   files for /etc, under OUT
    python3 setup/kit_network.py nginx IN OUT [--host kj6ttn-gobox]          the station's nginx.conf, for the kit
    python3 setup/kit_network.py env                                          KIT_* lines for .env
    ... --wifi wlan0 [--ssid NAME] [--country US]   (21 Nov 2026) this computer's own Wi-Fi is the info network

The computer's own Wi-Fi (21 Nov 2026, being tested on a Raspberry Pi): with --wifi, the info network moves off
VLAN 20 onto the built-in Wi-Fi.  hostapd makes it an open access point (one name), systemd-networkd gives it the
info network's address, and everything else stays the same: the same addresses for phones, the same name service
and welcome pop-up, the same firewall.  For a small shelter with no access point (about 8 phones at once).
Wi-Fi only (22 Nov 2026, "--mode wifi"): the network cable stays on the home, EOC or club router (internet, updates,
check-ins), and only the computer's own Wi-Fi becomes the info network for phones.  No netplan file, so it also works on
Debian 13 / Raspberry Pi OS: NetworkManager is told to leave the Wi-Fi alone, and our own service gives the Wi-Fi its
address and the server its address (192.168.208.83, on a dummy interface).  Addresses, firewall and welcome pop-up for
the Wi-Fi only; the cable is not touched.
Nothing here changes the computer; setup.sh (question "network") shows the files and installs them on yes.
"""

import argparse
import ipaddress
import os
import re
import sys

NETS = [  # name, vlan (0 = untagged), interface suffix, cidr of the kit's address, dhcp first, last, lease
    ('devices', 0, '', '192.168.223.1/24', '192.168.223.50', '192.168.223.250', '12h'),
    ('ops', 10, 'kit-ops', '192.168.210.1/24', '192.168.210.50', '192.168.210.250', '8h'),
    ('info', 20, 'kit-info', '192.168.212.1/22', '192.168.212.20', '192.168.215.250', '4h'),
    ('calling', 30, 'kit-call', '192.168.216.1/22', '192.168.216.20', '192.168.219.250', '4h'),
]
WIFI_SSID = 'KJ6TTN Pi Info (no internet)'   # 21 Nov 2026: not the QTH's or the gobox's name (phones never mix them)
WIFI_COUNTRY = 'US'
SERVER_ADDR = '192.168.208.83'          # the server's own address, the same as the QTH's (on a dummy interface)
SERVER_IF = 'kit-server'
SITE_NAMES = ('kj6ttn.com', 'hamradiocomms.org')
CAPTIVE_API = 'https://kj6ttn.com/captive/api'   # the pop-up's API; the site certificate covers this name
CALLING_PORTS = (('udp', '500'), ('udp', '4500'), ('tcp', '443'), ('udp', '443'))   # IPsec (Wi-Fi calling), HTTPS


def plan(lan1='enp1s0', lan2='enp2s0', wifi=None, ssid=WIFI_SSID, country=WIFI_COUNTRY, mode='full',
         captive_api=False, nm=False):
    """mode 'full': this computer is the whole network (LAN 2, VLANs); 'wifi': only its Wi-Fi is the info network.
    captive_api: hand out the pop-up's API address (DHCP option 114).  Only with a certificate phones trust: on a kit
    with its own made-up certificate iPhones ask that address, fail quietly and show no pop-up at all (Pi test,
    22 Nov 2026), while without it they make their usual check and get the welcome page.
    nm: NetworkManager runs here (Raspberry Pi OS, Ubuntu desktop): tell it to leave the Wi-Fi alone."""
    if mode == 'wifi' and not wifi:
        raise ValueError('--mode wifi needs --wifi')
    out = []
    for name, vlan, ifname, cidr, first, last, lease in NETS:
        iface = ipaddress.ip_interface(cidr)
        n = {'name': name, 'vlan': vlan, 'if': ifname or lan2, 'cidr': cidr, 'addr': str(iface.ip),
             'net': str(iface.network), 'mask': str(iface.network.netmask), 'first': first,
             'last': last, 'lease': lease, 'wifi': False}
        if wifi and name == 'info':     # 21 Nov 2026: the info network on this computer's own Wi-Fi, not VLAN 20
            n.update({'if': wifi, 'vlan': None, 'wifi': True})
        out.append(n)
    return {'lan1': lan1, 'lan2': lan2, 'nets': out, 'by': {n['name']: n for n in out},
            'macs': {d: port_mac(d) for d in (lan1, lan2) if d and d != 'none'},
            'wifi': wifi, 'ssid': ssid, 'country': country, 'mode': mode, 'captive_api': captive_api, 'nm': nm}


def port_mac(dev):
    """The port's own hardware address, read now (24 Dec 2026), or '' if the port isn't there or its address isn't its
    own (changed or made up: addr_assign_type is not 0).  KIT_SYSNET lets the tests pretend.  The kit's network file
    ties each name to its port by this address: on the Trailer one port dropped off the computer, the other took the
    name enp1s0, and LAN 1's settings landed on the kit's switch side."""
    base = os.path.join(os.environ.get('KIT_SYSNET', '/sys/class/net'), dev)
    try:
        with open(os.path.join(base, 'address')) as f:
            mac = f.read().strip().lower()
    except OSError:
        return ''
    try:
        with open(os.path.join(base, 'addr_assign_type')) as f:
            if f.read().strip() not in ('', '0'):
                return ''
    except OSError:
        pass
    return mac if re.fullmatch(r'([0-9a-f]{2}:){5}[0-9a-f]{2}', mac) and mac != '00:00:00:00:00:00' else ''


def _pin(p, dev):
    """netplan lines that keep this name on this port (by hardware address), if the address is known."""
    mac = p.get('macs', {}).get(dev)
    return ['      match:', '        macaddress: %s' % mac, '      set-name: %s' % dev] if mac else []


def recorded_ports(text):
    """(lan1, lan2) from a kit network file this program wrote before (24 Dec 2026): LAN 2 is the port the VLANs sit
    on, LAN 1 the other port under ethernets ('none' for a one-port kit).  ('', '') if it isn't one of ours."""
    if 'kj6ttn kit network' not in text:
        return '', ''
    m = re.search(r'^      link: (\S+)$', text, re.M)
    lan2 = m.group(1) if m else ''
    eth = re.search(r'^  ethernets:\n((?:    .*\n|      .*\n)*)', text, re.M)
    names = re.findall(r'^    ([^ :]+):$', eth.group(1), re.M) if eth else []
    if not lan2:
        lan2 = names[-1] if names else ''
    others = [n for n in names if n != lan2]
    return (others[0] if others else 'none'), lan2


def netplan_conflicts(p, files):
    """Other netplan files that give one of our ports a name another way (24 Dec 2026, review of the Trailer fix).
    files: {path: text}.  netplan merges entries with the same name, so only an entry under ANOTHER name clashes: one
    that matches one of our hardware addresses, or gives one of our names with set-name.  Returns [(path, entry,
    only_ethernets)]; only_ethernets = the file holds nothing but wired ports (safe to move aside, ours covers them)."""
    try:
        import yaml
    except ImportError:
        return []
    ours = {d: m for d, m in p.get('macs', {}).items() if m}
    names = {d for d in (p['lan1'], p['lan2']) if d and d != 'none'}
    out = []
    for path, text in sorted(files.items()):
        try:
            doc = yaml.safe_load(text) or {}
        except Exception:
            continue
        net = (doc or {}).get('network') or {}
        eths = net.get('ethernets') or {}
        only = set(net) <= {'version', 'renderer', 'ethernets'}
        for key, e in eths.items():
            e = e or {}
            if key in names:
                continue
            mac = str(((e.get('match') or {}).get('macaddress') or '')).lower()
            if (mac and mac in ours.values()) or e.get('set-name') in names:
                out.append((path, key, only))
    return out


def served(p):
    """The kit networks this computer hands out addresses on: all four, or only the Wi-Fi (mode wifi)."""
    return [p['by']['info']] if p['mode'] == 'wifi' else p['nets']


def netplan(p):
    l2 = p['lan2']
    dev = p['by']['devices']
    lines = ['# kj6ttn kit network on LAN 2 (written by setup.sh network; see setup/kit_network.py)',
             '# LAN 1: an address from whatever internet it is plugged into (a home router, Starlink, an EOC network),',
             '# optional, so the kit starts without an internet cable.  Each port is tied to its name by its hardware address.',
             'network:', '  version: 2', '  ethernets:'] + (
             # 30 Oct 2026: a one-port Raspberry Pi kit has no internet port ("--lan1 none"): the Pi is the network.
             # 24 Dec 2026: LAN 1 asks for an address itself.  The Trailer's offline install left LAN 1 named but with
             # no DHCP, so a Starlink cable got no address.
             [] if p['lan1'] == 'none' else ['    %s:' % p['lan1']] + _pin(p, p['lan1']) +
             ['      dhcp4: true', '      dhcp6: true', '      optional: true']) + [
             # ignore-carrier: keep the kit's addresses with no cable on LAN 2 (or the switch off).  Without it
             # 192.168.223.1 is missing, the name service can't start and the UniFi controller's ports can't
             # open (found on the gobox, 2026-10-21).
             '    %s:' % l2] + _pin(p, l2) + ['      dhcp4: false', '      dhcp6: false', '      accept-ra: false', '      optional: true',
             '      ignore-carrier: true',
             '      addresses: [%s]' % dev['cidr'],
             '  dummy-devices:',
             '    %s:' % SERVER_IF, '      addresses: [%s/32]' % SERVER_ADDR,
             '  vlans:']
    for n in p['nets']:
        if not n['vlan']:              # untagged (devices), or on the built-in Wi-Fi (info, see wifi_files)
            continue
        lines += ['    %s:' % n['if'], '      id: %d' % n['vlan'], '      link: %s' % l2,
                  '      addresses: [%s]' % n['cidr'], '      optional: true', '      ignore-carrier: true']
    return '\n'.join(lines) + '\n'


def dnsmasq_dhcp(p):
    b = p['by']
    nets = served(p)
    lines = ['# kj6ttn kit: addresses for the kit networks (DHCP only; names are answered elsewhere).',
             'port=0', 'bind-dynamic', 'dhcp-authoritative', 'dhcp-leasefile=/var/lib/misc/kj6ttn-kit.leases',
             'log-dhcp' if os.environ.get('KIT_DHCP_LOG') else '# log-dhcp']
    if p['mode'] == 'wifi':
        lines.append('# Wi-Fi only (the cable stays on the router, which hands out its own addresses there)')
    for n in nets:
        lines.append('interface=%s' % n['if'])
    for n in nets:
        t = n['name']
        lines += ['dhcp-range=set:%s,%s,%s,%s,%s' % (t, n['first'], n['last'], n['mask'], n['lease']),
                  'dhcp-option=tag:%s,option:router,%s' % (t, n['addr']),
                  'dhcp-option=tag:%s,option:dns-server,%s' % (t, SERVER_ADDR if t == 'info' else n['addr'])]
    lines.append('dhcp-option=tag:info,option:domain-search,kit')
    # Tell phones where the welcome pop-up is (DHCP option 114, RFC 8910; 3 Nov 2026).  Samsung phones only try
    # Google's secure check, which an offline kit can't answer, so without this they show no sign-in notice
    # (seen on the gobox 2-3 Nov; the QTH's UniFi gateway has sent it since 14 Oct).  Android 11+ and iOS 14+.
    # 22 Nov 2026: only with a certificate phones trust.  With the kit's own made-up certificate an iPhone asks this
    # address, fails quietly and shows no pop-up at all; without it, it makes its usual check and gets the page.
    for t in ('info', 'calling'):
        if t in {n['name'] for n in nets}:
            if p['captive_api']:
                lines.append('dhcp-option=tag:%s,114,"%s"' % (t, CAPTIVE_API))
            else:
                lines.append('# no pop-up API hint for %s: this kit\'s certificate is its own (phones would not trust it)' % t)
    if p['mode'] != 'wifi':
        lines.append('# UniFi devices on the devices network: where the controller is (option 43, sub-option 1)')
        lines.append('dhcp-option=tag:devices,vendor:ubnt,1,%s' % b['devices']['addr'])
        lines.append('# TP-Link Omada access points: where their controller is (option 138); harmless to others')
        lines.append('dhcp-option=tag:devices,138,%s' % b['devices']['addr'])
    lines.append('# The public networks: devices may not talk to each other through the kit.')
    return '\n'.join(lines) + '\n'


def dnsmasq_dns(p):
    b = p['by']
    listen = ','.join(n['addr'] for n in p['nets'] if n['name'] != 'info')
    return '\n'.join([
        '# kj6ttn kit: names for the devices, ops and calling networks.  The info network has its own name',
        '# service (every name points at the kit, for the welcome pop-up: kit-dns in docker-compose.kit.yml).',
        'listen-address=%s' % listen, 'bind-dynamic', 'no-dhcp-interface=%s' % ','.join(
            n['if'] for n in p['nets'] if n['name'] != 'info'),
        'port=53', 'resolv-file=/run/systemd/resolve/resolv.conf', 'domain-needed', 'bogus-priv',
        'localise-queries', 'addn-hosts=/etc/kj6ttn/kit-hosts', 'cache-size=2000',
        '# With no internet the site names still answer (from kit-hosts); other names fail fast.',
        '# iCloud Private Relay off on the kit networks (2026-10-22): Apple\'s network opt-out is "no such name"',
        '# for these two names; the iPhone asks its user to turn Private Relay off for this Wi-Fi, then uses the',
        '# kit\'s names and reaches the kit (developer.apple.com: prepare-your-network-for-icloud-private-relay).',
        'address=/mask.icloud.com/', 'address=/mask-h2.icloud.com/',
    ]) + '\n'


def kit_hosts(p, host='kj6ttn-gobox'):
    names = ' '.join(SITE_NAMES + (host, host + '.kit'))
    # "unifi": where a factory-reset UniFi access point looks for its controller (on the devices network)
    return '%s %s\n%s unifi\n' % (SERVER_ADDR, names, p['by']['devices']['addr'])


def firewall(p):
    """A shell script: forwarding and NAT out of LAN 1, and what each kit network may reach."""
    l1, l2 = p['lan1'], p['lan2']
    b = p['by']
    ops, info, call, dev = b['ops']['if'], b['info']['if'], b['calling']['if'], b['devices']['if']
    allnets = '192.168.208.0/20'      # the kit's networks (the same numbers as the QTH's)
    s = ['#!/bin/sh', '# kj6ttn kit firewall (written by setup.sh network; see setup/kit_network.py).',
         '# Runs at every start, after Docker.  Rebuilds its own chains only; Docker\'s rules are left alone.',
         '# Docker sends published ports (80/443) through FORWARD, so the rules for the public networks sit in',
         '# DOCKER-USER (allowed there: the website and the pop-up; Calling also: Wi-Fi calling to the internet).',
         'set -e', 'L1=%s' % l1, 'ipt() { iptables -w "$@"; }',
         'sysctl -q -w net.ipv4.ip_forward=1',
         'chain() { ipt -t "$1" -N "$2" 2>/dev/null || ipt -t "$1" -F "$2"; ipt -t "$1" -C "$3" -j "$2" 2>/dev/null || ipt -t "$1" -I "$3" 1 -j "$2"; }',
         'ipt -N DOCKER-USER 2>/dev/null || true',
         'chain filter KJ6TTN-IN INPUT', 'chain filter KJ6TTN-FWD DOCKER-USER', 'chain nat KJ6TTN-NAT POSTROUTING',
         '# also straight from FORWARD: the limits hold even while Docker is stopped',
         'ipt -C FORWARD -j KJ6TTN-FWD 2>/dev/null || ipt -I FORWARD 1 -j KJ6TTN-FWD',
         '',
         '# --- to the kit itself (SSH, the controller, ...): the public networks get only addresses, names, ping',
         'for IF in %s %s; do' % (info, call),
         '  ipt -A KJ6TTN-IN -i $IF -p udp --dport 67 -j RETURN',
         '  ipt -A KJ6TTN-IN -i $IF -p udp --dport 53 -j RETURN',
         '  ipt -A KJ6TTN-IN -i $IF -p tcp --dport 53 -j RETURN',
         '  ipt -A KJ6TTN-IN -i $IF -p icmp -j RETURN',
         '  ipt -A KJ6TTN-IN -i $IF -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN',
         '  ipt -A KJ6TTN-IN -i $IF -j DROP',
         'done',
         '',
         '# --- passing through the kit',
         'ipt -A KJ6TTN-FWD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT',
         '# Pat P2P (8774) only from Ops and the devices network: never from LAN 1 (Starlink, EOC, house; 23 Dec 2026)',
         'ipt -A KJ6TTN-FWD -i $L1 -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8774 -j DROP',
         '# the website and the pop-up (Docker turned 80/443 on the kit into the nginx container)',
         'for IF in %s %s %s %s; do' % (info, call, ops, dev),
         '  ipt -A KJ6TTN-FWD -i $IF -p tcp -m conntrack --ctstate DNAT --ctorigdstport 80 -j RETURN',
         '  ipt -A KJ6TTN-FWD -i $IF -p tcp -m conntrack --ctstate DNAT --ctorigdstport 443 -j RETURN',
         'done',
         '# operators and the kit\'s own devices: the internet (when LAN 1 has it) and the server\'s other services',
         'ipt -A KJ6TTN-FWD -i %s -o $L1 -j ACCEPT' % ops,
         'ipt -A KJ6TTN-FWD -i %s -o $L1 -j ACCEPT' % dev,
         'ipt -A KJ6TTN-FWD -i %s -m conntrack --ctstate DNAT -j RETURN' % ops,
         'ipt -A KJ6TTN-FWD -i %s -m conntrack --ctstate DNAT -j RETURN' % dev]
    s.append('# Wi-Fi calling only: IPsec to the phone company, and HTTPS (phones check in over it)')
    for proto, port in CALLING_PORTS:
        s.append('ipt -A KJ6TTN-FWD -i %s -o $L1 -p %s --dport %s -j ACCEPT' % (call, proto, port))
    s += ['# everything else from the kit networks stops here (no internet for Info, no network-to-network)',
          'for IF in %s %s %s %s; do ipt -A KJ6TTN-FWD -i $IF -j DROP; done' % (info, call, ops, dev),
          'ipt -A KJ6TTN-FWD -j RETURN',
          '',
          '# --- out of LAN 1 under the kit\'s own address',
          'ipt -t nat -A KJ6TTN-NAT -s %s -o $L1 -j MASQUERADE' % allnets,
          'echo "kj6ttn kit firewall: on (LAN 1 = $L1)"']
    return '\n'.join(s) + '\n'


def firewall_wifi(p):
    """Wi-Fi only (22 Nov 2026): the cable stays on the router; only the Wi-Fi is limited.  Phones on it reach the
    server's pages and the pop-up (Docker turns 80/443 into the web server), addresses and names; nothing else, and
    no internet.  Nothing about the cable changes."""
    info = p['by']['info']['if']
    return '\n'.join([
        '#!/bin/sh', '# kj6ttn kit firewall, Wi-Fi only (written by setup.sh network; see setup/kit_network.py).',
        '# Runs at every start, after Docker.  Rebuilds its own chains only; Docker\'s rules are left alone.',
        'set -e', 'IF=%s' % info, 'ipt() { iptables -w "$@"; }',
        'chain() { ipt -t "$1" -N "$2" 2>/dev/null || ipt -t "$1" -F "$2"; ipt -t "$1" -C "$3" -j "$2" 2>/dev/null || ipt -t "$1" -I "$3" 1 -j "$2"; }',
        'ipt -N DOCKER-USER 2>/dev/null || true',
        'chain filter KJ6TTN-IN INPUT', 'chain filter KJ6TTN-FWD DOCKER-USER',
        'ipt -C FORWARD -j KJ6TTN-FWD 2>/dev/null || ipt -I FORWARD 1 -j KJ6TTN-FWD',
        '# a full kit\'s NAT chain is not needed here: emptied if it is left from before',
        'ipt -t nat -F KJ6TTN-NAT 2>/dev/null || true',
        '# --- to this computer itself: addresses, names, ping only',
        'ipt -A KJ6TTN-IN -i $IF -p udp --dport 67 -j RETURN',
        'ipt -A KJ6TTN-IN -i $IF -p udp --dport 53 -j RETURN',
        'ipt -A KJ6TTN-IN -i $IF -p tcp --dport 53 -j RETURN',
        'ipt -A KJ6TTN-IN -i $IF -p icmp -j RETURN',
        'ipt -A KJ6TTN-IN -i $IF -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN',
        'ipt -A KJ6TTN-IN -i $IF -j DROP',
        '# --- passing through: the website and the pop-up only; no internet, nothing else on the home network',
        'ipt -A KJ6TTN-FWD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT',
        'ipt -A KJ6TTN-FWD -i $IF -p tcp -m conntrack --ctstate DNAT --ctorigdstport 80 -j RETURN',
        'ipt -A KJ6TTN-FWD -i $IF -p tcp -m conntrack --ctstate DNAT --ctorigdstport 443 -j RETURN',
        'ipt -A KJ6TTN-FWD -i $IF -j DROP',
        'ipt -A KJ6TTN-FWD -j RETURN',
        'echo "kj6ttn kit firewall: on (Wi-Fi only, $IF)"',
    ]) + '\n'


def nm_unmanaged(p):
    return '\n'.join([
        '# kj6ttn kit: this computer\'s own Wi-Fi is the phones\' Wi-Fi (hostapd, kj6ttn-kit-wifi), so NetworkManager',
        '# leaves it alone.  Delete this file and restart NetworkManager to have it back for joining a Wi-Fi.',
        '[keyfile]', 'unmanaged-devices=interface-name:%s' % p['wifi'],
    ]) + '\n'


def check_ssid(ssid):
    """A Wi-Fi name hostapd takes as written: 1-32 bytes, one line."""
    if not ssid or len(ssid.encode('utf-8')) > 32 or '\n' in ssid or '\r' in ssid:
        raise ValueError('Wi-Fi name must be 1 to 32 characters on one line: %r' % ssid)
    return ssid


def hostapd_conf(p):
    info = p['by']['info']
    return '\n'.join([
        '# kj6ttn kit: this computer\'s own Wi-Fi as the open info network (written by setup.sh network;',
        '# see setup/kit_network.py).  Phones get addresses, names and the welcome pop-up from the kit, as on',
        '# the access point\'s info network.  No password: the firewall lets them reach the server\'s pages only.',
        'interface=%s' % info['if'],
        'driver=nl80211',
        'ctrl_interface=/run/hostapd',
        'ssid=%s' % check_ssid(p['ssid']),
        'utf8_ssid=1',
        'country_code=%s' % p['country'],
        'ieee80211d=1',
        '# 2.4 GHz channel 6: the farthest reach and every phone can join',
        'hw_mode=g',
        'channel=6',
        'ieee80211n=1',
        'wmm_enabled=1',
        'auth_algs=1',
        'ignore_broadcast_ssid=0',
        '# phones may not talk to each other through the Wi-Fi',
        'ap_isolate=1',
    ]) + '\n'


def wifi_network(p):
    info = p['by']['info']
    return '\n'.join([
        '# kj6ttn kit: the info network\'s address on this computer\'s own Wi-Fi (setup.sh network).',
        '[Match]', 'Name=%s' % info['if'], '',
        '[Link]', 'RequiredForOnline=no', '',
        '[Network]', 'Address=%s' % info['cidr'], 'ConfigureWithoutCarrier=yes', 'LinkLocalAddressing=no',
        'IPv6AcceptRA=no',
    ]) + '\n'


# 22 Nov 2026 (Pi test): two parts.  The addresses come first, before Docker starts, so the name service can open
# its address; the Wi-Fi itself waits until the welcome pop-up and the name service answer, so a phone joining
# right after a restart is not left with no pop-up (before, the Wi-Fi was up about 2 minutes before them).
# rfkill: Ubuntu 26.04 on a Pi has no rfkill program; the Wi-Fi is unblocked through /sys instead.
UNIT_WIFI_ADDR = """[Unit]
Description=kj6ttn kit: addresses for this computer's own Wi-Fi and the server (before Docker)
Before=docker.service
After=systemd-networkd.service NetworkManager.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/kj6ttn-kit-wifi-addr

[Install]
WantedBy=multi-user.target
"""

WIFI_ADDR_SCRIPT = """#!/bin/sh
# kj6ttn kit: this computer's own Wi-Fi gets the info network's address, and the server its own address
# (192.168.208.83, the same as the QTH's), before Docker starts.  Written by setup.sh network.
IF=@IF@
for f in /sys/class/rfkill/*/soft; do [ -w "$f" ] && echo 0 > "$f" 2>/dev/null; done
ip link show @SRV@ >/dev/null 2>&1 || ip link add @SRV@ type dummy 2>/dev/null || true
if ip link show @SRV@ >/dev/null 2>&1; then
    ip link set @SRV@ up; ip addr replace @SADDR@/32 dev @SRV@
else
    ip addr replace @SADDR@/32 dev lo     # no dummy interfaces in this kernel: the loopback carries it
fi
ip addr replace @CIDR@ dev "$IF"
exit 0
"""

WIFI_WAIT_SCRIPT = """#!/bin/sh
# kj6ttn kit: before the Wi-Fi comes on, wait (at most 4 minutes) for the welcome pop-up and the name service, so a
# phone that joins straight after a restart gets the pop-up.  Written by setup.sh network.
command -v docker >/dev/null 2>&1 || exit 0
i=0
while [ "$i" -lt 48 ]; do
    [ "$(docker inspect -f '{{.State.Running}}' captive kit-dns 2>/dev/null | grep -c true)" = 2 ] && { sleep 3; exit 0; }
    i=$((i+1)); sleep 5
done
echo "kj6ttn-kit-wifi: the welcome pop-up or the name service is not running after 4 minutes; Wi-Fi on anyway"
exit 0
"""

UNIT_WIFI = """[Unit]
Description=kj6ttn kit: this computer's own Wi-Fi as the info network (hostapd)
After=network.target docker.service kj6ttn-kit-wifi-addr.service
Wants=kj6ttn-kit-wifi-addr.service

[Service]
# Wait (at most 4 minutes) until the welcome pop-up and the name service are running, then switch the Wi-Fi on.
TimeoutStartSec=300
ExecStartPre=-/usr/local/sbin/kj6ttn-kit-wifi-wait
ExecStartPre=-/usr/local/sbin/kj6ttn-kit-wifi-addr
ExecStart=/usr/sbin/hostapd /etc/kj6ttn/hostapd-wifi.conf
# give the Wi-Fi its kit address again once hostapd has it up
ExecStartPost=-/bin/sh -c 'sleep 2; ip addr replace @CIDR@ dev @IF@'
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
"""

UNIT_DHCP = """[Unit]
Description=kj6ttn kit: addresses for the kit networks (dnsmasq, DHCP only)
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=/usr/sbin/dnsmasq --keep-in-foreground --conf-file=/etc/kj6ttn/dnsmasq-dhcp.conf
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
"""
UNIT_DNS = UNIT_DHCP.replace('addresses for the kit networks (dnsmasq, DHCP only)',
                             'names for the ops, devices and calling networks (dnsmasq)').replace(
    'dnsmasq-dhcp.conf', 'dnsmasq-dns.conf')
UNIT_FW = """[Unit]
Description=kj6ttn kit firewall (forwarding, NAT and limits for the kit networks)
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/kj6ttn-kit-firewall

[Install]
WantedBy=multi-user.target
"""


def write(out, p, host):
    files = {}
    info = p['by']['info']
    if p['wifi']:
        addr = (WIFI_ADDR_SCRIPT.replace('@IF@', p['wifi']).replace('@SRV@', SERVER_IF)
                .replace('@SADDR@', SERVER_ADDR).replace('@CIDR@', info['cidr']))
        files.update({
            'etc/kj6ttn/hostapd-wifi.conf': (hostapd_conf(p), 0o644),
            'usr/local/sbin/kj6ttn-kit-wifi-addr': (addr, 0o755),
            'usr/local/sbin/kj6ttn-kit-wifi-wait': (WIFI_WAIT_SCRIPT, 0o755),
            'etc/systemd/system/kj6ttn-kit-wifi-addr.service': (UNIT_WIFI_ADDR, 0o644),
            'etc/systemd/system/kj6ttn-kit-wifi.service': (UNIT_WIFI.replace('@IF@', p['wifi']).replace(
                '@CIDR@', info['cidr']), 0o644),
        })
        if p['nm']:
            files['etc/NetworkManager/conf.d/60-kj6ttn-wifi.conf'] = (nm_unmanaged(p), 0o644)
    if p['mode'] == 'wifi':
        files.update({
            'etc/kj6ttn/dnsmasq-dhcp.conf': (dnsmasq_dhcp(p), 0o644),
            'usr/local/sbin/kj6ttn-kit-firewall': (firewall_wifi(p), 0o755),
            'etc/systemd/system/kj6ttn-kit-dhcp.service': (UNIT_DHCP, 0o644),
            'etc/systemd/system/kj6ttn-kit-firewall.service': (UNIT_FW, 0o644),
        })
    else:
        if p['wifi']:
            files['etc/systemd/network/60-kj6ttn-wifi.network'] = (wifi_network(p), 0o644)
        files.update({
            'etc/netplan/60-kj6ttn-kit.yaml': (netplan(p), 0o600),
            'etc/kj6ttn/dnsmasq-dhcp.conf': (dnsmasq_dhcp(p), 0o644),
            'etc/kj6ttn/dnsmasq-dns.conf': (dnsmasq_dns(p), 0o644),
            'etc/kj6ttn/kit-hosts': (kit_hosts(p, host), 0o644),
            'usr/local/sbin/kj6ttn-kit-firewall': (firewall(p), 0o755),
            'etc/systemd/system/kj6ttn-kit-dhcp.service': (UNIT_DHCP, 0o644),
            'etc/systemd/system/kj6ttn-kit-dns.service': (UNIT_DNS, 0o644),
            'etc/systemd/system/kj6ttn-kit-firewall.service': (UNIT_FW, 0o644),
        })
    for rel, (text, mode) in files.items():
        path = os.path.join(out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            f.write(text)
        os.chmod(path, mode)
    return sorted(files)


def env_lines(p):
    b = p['by']
    return '\n'.join(['KIT_NETWORK=%s' % ('wifi' if p['mode'] == 'wifi' else 'yes'), 'KIT_INFO_NET=%s' % b['info']['net'], 'KIT_SERVER_ADDR=%s' % SERVER_ADDR,
                      'KIT_CALL_NET=%s' % b['calling']['net'], 'KIT_OPS_ADDR=%s' % b['ops']['addr'],
                      'KIT_DEVICES_ADDR=%s' % b['devices']['addr'],
                      'KIT_WIFI_IF=%s' % (p['wifi'] or ''),
                      # 24 Dec 2026: which port is which, for the health check, the Manager (a port that has dropped
                      # off, LAN 1 on the wrong network) and setup (never rebuild the kit with a port missing)
                      'KIT_LAN1=%s' % ('' if p['mode'] == 'wifi' else p['lan1']),
                      'KIT_LAN2=%s' % ('' if p['mode'] == 'wifi' else p['lan2']),
                      'KIT_LAN1_MAC=%s' % ('' if p['mode'] == 'wifi' else p['macs'].get(p['lan1'], '')),
                      'KIT_LAN2_MAC=%s' % ('' if p['mode'] == 'wifi' else p['macs'].get(p['lan2'], '')),
                      # 24 Dec 2026: Pat P2P (8774) on the network only with the full kit firewall (it refuses LAN 1)
                      'KIT_PAT_P2P=%s' % ('127.0.0.1' if p['mode'] == 'wifi' else '0.0.0.0'),
                      # the pop-up shows the Wi-Fi's real name (22 Nov 2026: it said "Info (no internet)" on any kit)
                      'KIT_WIFI_NAME=%s' % (p['ssid'] if p['wifi'] else '')]) + '\n'


def nginx(text, p, host='kj6ttn-gobox'):
    """The station's nginx.conf for the kit.  The addresses are the same as the QTH's, so only the kit's own
    name is added (so https://<host>.local is answered, not refused).  Raises if a spot is missing."""
    h = re.escape(host).replace('\\', '\\\\')
    changes = [
        # (?=[ ;]): also when other names follow, e.g. the mesh names meshweb adds (review, 22 Oct)
        (r'(server_name hamradiocomms\.org kj6ttn\.com 192\.168\.208\.83)(?=[ ;])', r'\1 %s %s.local' % (host, host), 1),
        (r'\|192\\\.168\\\.10\\\.83\)', r'|192\\.168\\.10\\.83|%s(\\.local)?)' % h, 1),
        # 30 Oct: no longer needs ")" right after localhost (addresses by number were added there)
        (r'(server_name "~\^\(\?!\(kj6ttn\\\.com\|hamradiocomms\\\.org\|localhost)(?=[|)])',
         r'\1|%s(\\.local)?' % h, 1),
    ]
    for pat, rep, want in changes:
        text, n = re.subn(pat, rep, text)
        if n != want:
            raise ValueError('nginx.conf: expected %d of %r, found %d' % (want, pat, n))
    # 24 Dec 2026: on a kit, only this kit's own .local name (any .local name was let through since 6 Nov).  A laptop
    # with cables to two kits reached the go box when it asked for kj6ttn-trailer.local (both are 192.168.223.1), and
    # with every .local name let through it would have shown the go box's Manager under the Trailer's name.
    # Files older than 6 Nov have neither spot: nothing to take out there.
    text = text.replace('|[0-9.]+|[a-zA-Z0-9-]+\\.local)$).+$', '|[0-9.]+)$).+$', 1)
    text = re.sub(r' "~\^\[a-z0-9-\]\+\\\.local\$";', ';', text, count=1)
    if OTHER_LOCAL_MARK not in text:
        text = text.rstrip('\n') + '\n\n' + other_local_block(host)
    return text


OTHER_LOCAL_MARK = '# kj6ttn kit: another station\'s .local name'


def other_local_block(host):
    """A plain page for another station's .local name on plain http (24 Dec 2026)."""
    page = ('<!doctype html><meta name=viewport content=\\"width=device-width\\"><title>Not this station</title>'
            '<body style=\\"font-family:sans-serif;max-width:36em;margin:2em auto;padding:0 1em\\">'
            '<h1>This is %s, not $host</h1><p>Your computer reached <b>%s</b> when it asked for <b>$host</b>. '
            'It is probably connected to two kits at once (both kits use the same numbers).</p>'
            '<p>Unplug one of the cables, or reach the other station by its link address (169.254...), shown on its '
            '<i>Share with a new server</i> card.</p><p>This station: <a href=\\"http://%s.local/\\">%s.local</a></p>'
            % (host, host, host, host))
    return '\n'.join([OTHER_LOCAL_MARK + ' (written by setup.sh; see setup/kit_network.py nginx)',
                      'server {', '    listen 80;', '    server_name "~^[a-z0-9-]+\\.local$";',
                      '    default_type text/html;', '    add_header Cache-Control "no-store" always;',
                      '    return 200 "%s";' % page, '}', ''])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['write', 'nginx', 'env', 'show', 'ports', 'conflicts'])
    ap.add_argument('args', nargs='*')
    ap.add_argument('--lan1', default='enp1s0')
    ap.add_argument('--lan2', default='enp2s0')
    ap.add_argument('--host', default='kj6ttn-gobox')
    ap.add_argument('--wifi', default='', help="this computer's own Wi-Fi (e.g. wlan0) carries the info network")
    ap.add_argument('--ssid', default=WIFI_SSID)
    ap.add_argument('--country', default=WIFI_COUNTRY)
    ap.add_argument('--mode', choices=['full', 'wifi'], default='full',
                    help="full: this computer is the network; wifi: only its Wi-Fi, the cable stays on the router")
    ap.add_argument('--captive-api', action='store_true', help='hand out the pop-up API address (trusted certificate only)')
    ap.add_argument('--nm', action='store_true', help='NetworkManager runs here: tell it to leave the Wi-Fi alone')
    a = ap.parse_args()
    try:
        p = plan(a.lan1, a.lan2, a.wifi or None, a.ssid, a.country, a.mode, a.captive_api, a.nm)
    except ValueError as e:
        sys.exit(str(e))
    if p['wifi']:
        try:
            check_ssid(p['ssid'])
        except ValueError as e:
            sys.exit(str(e))
    if a.cmd == 'write':
        for f in write(a.args[0], p, a.host):
            print(f)
    elif a.cmd == 'nginx':
        with open(a.args[0]) as f:
            text = f.read()
        out = nginx(text, p, a.host)
        with open(a.args[1], 'w') as f:
            f.write(out)
        print('nginx.conf for the kit written: %s' % a.args[1])
    elif a.cmd == 'env':
        sys.stdout.write(env_lines(p))
    elif a.cmd == 'ports':          # ports FILE: "LAN1 LAN2" from a kit network file written before
        try:
            with open(a.args[0]) as f:
                print('%s %s' % recorded_ports(f.read()))
        except (IndexError, OSError):
            print(' ')
    elif a.cmd == 'conflicts':      # conflicts FILE...: "path<TAB>entry<TAB>only-ethernets(yes|no)" per clash
        files = {}
        for f in a.args:
            try:
                with open(f) as fh:
                    files[f] = fh.read()
            except OSError:
                pass
        for path, key, only in netplan_conflicts(p, files):
            print('%s\t%s\t%s' % (path, key, 'yes' if only else 'no'))
    else:
        for n in served(p):
            where = 'Wi-Fi %-4s' % n['if'] if n['wifi'] else 'VLAN %-9s' % (n['vlan'] or 'untagged')
            print('%-8s %-14s %-18s %s - %s' % (n['name'], where, n['cidr'], n['first'], n['last']))
        if p['wifi']:
            print('(info: open Wi-Fi "%s" from this computer, country %s)' % (p['ssid'], p['country']))


if __name__ == '__main__':
    main()
