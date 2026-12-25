"""Wiring diagrams for docs/GUIDE.md (2026-10-21).  python3 docs/tools/make-diagrams.py docs/images/builds
Example values only where a device's private details would show (no serials, MACs or passwords)."""
import os, sys
from xml.sax.saxutils import escape

OUT = sys.argv[1] if len(sys.argv) > 1 else 'docs/images/builds'
COL = {'net': '#1f6feb', 'mesh': '#8250df', 'wan': '#bf3989', 'poe': '#cf6a00', 'pwr': '#d1242f', 'box': '#f6f8fa',
       'edge': '#57606a', 'text': '#1f2328', 'muted': '#57606a', 'srv': '#dafbe1', 'wifi': '#fff8c5'}


class SVG:
    def __init__(self, w, h, title):
        self.w, self.h, self.parts = w, h, []
        self.text(20, 32, title, 20, bold=True)

    def text(self, x, y, s, size=12, bold=False, color=None, anchor='start'):
        self.parts.append('<text x="%d" y="%d" font-size="%d" font-family="Helvetica,Arial,sans-serif"%s fill="%s" text-anchor="%s">%s</text>'
                          % (x, y, size, ' font-weight="bold"' if bold else '', color or COL['text'], anchor, escape(s)))

    def box(self, x, y, w, h, title, lines=(), fill=None):
        self.parts.append('<rect x="%d" y="%d" width="%d" height="%d" rx="8" fill="%s" stroke="%s" stroke-width="1.5"/>'
                          % (x, y, w, h, fill or COL['box'], COL['edge']))
        self.text(x + 10, y + 20, title, 13, bold=True)
        for i, l in enumerate(lines):
            self.text(x + 10, y + 38 + i * 15, l, 11, color=COL['muted'])

    def line(self, pts, color, label='', lx=None, ly=None, dash=False, width=2.5):
        d = ' '.join('%s%d,%d' % ('M' if i == 0 else 'L', x, y) for i, (x, y) in enumerate(pts))
        self.parts.append('<path d="%s" fill="none" stroke="%s" stroke-width="%s"%s/>'
                          % (d, color, width, ' stroke-dasharray="6,4"' if dash else ''))
        if label:
            if lx is None:
                (x1, y1), (x2, y2) = pts[0], pts[1]
                lx, ly = (x1 + x2) // 2 + 6, (y1 + y2) // 2 - 4
            self.parts.append('<rect x="%d" y="%d" width="%d" height="16" rx="3" fill="white" opacity="0.9"/>'
                              % (lx - 3, ly - 12, 6.2 * len(label) + 6))
            self.text(lx, ly, label, 11, color=color)

    def legend(self, x, y, items):
        for i, (c, s, dash) in enumerate(items):
            yy = y + i * 18
            self.parts.append('<path d="M%d,%d L%d,%d" stroke="%s" stroke-width="3"%s/>'
                              % (x, yy, x + 30, yy, c, ' stroke-dasharray="6,4"' if dash else ''))
            self.text(x + 38, yy + 4, s, 11)

    def save(self, name):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
               '<rect width="100%%" height="100%%" fill="white"/>%s</svg>' % (self.w, self.h, self.w, self.h, ''.join(self.parts)))
        with open(os.path.join(OUT, name), 'w') as f:
            f.write(svg)
        print('saved', name)


def qth():
    s = SVG(1180, 760, 'QTH station: devices and which port goes where (October 2026)')
    s.text(20, 52, 'Two sides: the UniFi side (server, Wi-Fi, internet) and the AREDN mesh side (ham radio network, phones). Example layout for others: your ports may differ.', 12, color=COL['muted'])
    # internet
    s.box(30, 80, 210, 62, 'Internet', ['Spectrum cable at home;', 'Starlink / EOC cable in the field'])
    # UniFi gateway
    s.box(380, 80, 300, 150, 'UniFi Cloud Gateway (UCG-Fiber)', ['router, firewall, Wi-Fi networks (VLANs)',
          'port 5: internet (WAN)', 'port 1: AREDN node WAN', 'port 2: server', 'port 3: Winlink gateway PC (UniFi side)',
          'port 4: EdgeSwitch #2'])
    s.line([(240, 111), (340, 111), (340, 125), (380, 125)], COL['wan'], 'port 5 (WAN)', 248, 106)
    # server
    s.box(820, 70, 330, 96, 'Server: kj6ttn-auxcomm', ['Dell OptiPlex 7040 Micro, Intel i5-6500T', '4 TB NVMe (library, Recovery Kit)',
          'address 192.168.208.83 (kj6ttn.com)', 'USB: weather station, backup drives'], fill=COL['srv'])
    s.line([(680, 150), (750, 150), (750, 118), (820, 118)], COL['net'], 'port 2', 690, 145)
    # switch 2 + APs
    s.box(380, 300, 300, 150, 'EdgeSwitch #2 (managed, PoE)', ['port 2: AGENCY table (Ops network)', 'port 3: TRUSTED (HF laptop)',
          'port 6: SHELTER table (info network)', 'PoE: UniFi access point(s)', 'SFP: link to EdgeSwitch #1 (unused)'])
    s.line([(530, 230), (530, 300)], COL['net'], 'port 4', 540, 270)
    s.box(780, 260, 370, 82, 'Wi-Fi: UAP-AC-M-Pro (U7 Pro Outdoor: now in the kit)', ['KJ6TTN Info (no internet): public, server only',
          'KJ6TTN WiFi Calling Only: public, calling only', 'KJ6TTN Ops: operators, password'], fill=COL['wifi'])
    s.line([(680, 330), (780, 300)], COL['poe'], 'PoE', 715, 305)
    s.box(780, 362, 370, 82, 'Wired tables', ['AGENCY: served agencies (Ops network)', 'SHELTER: public terminal (info network)',
          'TRUSTED: HF laptop (switch network)'])
    s.line([(680, 410), (780, 400)], COL['net'])
    # winlink gateway PC
    s.box(30, 300, 290, 120, 'Winlink gateway PC (RMS)', ['Dell OptiPlex 7040', 'built-in port: AREDN node port 4',
          'USB adapter: UniFi gateway port 3', 'radios: IC-7300 HF, 2 m / 220 / 440 FM', 'RMS Relay, Trimode, Packet, VARA'])
    s.line([(380, 200), (300, 200), (300, 300)], COL['net'], 'port 3', 306, 215)
    # AREDN node
    s.box(30, 500, 290, 120, 'AREDN node: MikroTik hAP ac3', ['mesh network 10.10.69.128/27 (no internet)', 'port 1 (WAN): UniFi port 1',
          'port 2: dumb switch, ham computers', 'port 3: UHF-VHF laptop', 'port 4: Winlink gateway PC', 'port 5: EdgeSwitch #1'], fill='#fbefff')
    s.line([(380, 100), (350, 100), (350, 540), (320, 540)], COL['mesh'], 'port 1 (WAN)', 356, 470)
    s.line([(175, 420), (175, 500)], COL['mesh'], 'port 4', 182, 465)
    s.box(400, 520, 330, 150, 'EdgeSwitch #1 (AREDN only)', ['port 1: from the node (port 5)', 'port 2: phone system UCM6304 (PBX)',
          'port 3: desk phone GXP2140', 'port 4: video phone GXV3370', 'ports 6-8: 3 x LiteBeam (mesh links)', '  24 V passive PoE: never change these'], fill='#fbefff')
    s.line([(320, 600), (400, 600)], COL['mesh'], 'port 5', 330, 595)
    s.box(820, 540, 330, 96, 'Mesh links (radios on the mast)', ['3 x Ubiquiti LiteBeam 5AC Gen2', 'to Simi North, South Mountain,',
          'Mellow Lane (the AREDN mesh)'], fill='#fbefff')
    s.line([(730, 600), (820, 590)], COL['poe'], '24 V passive', 740, 580, dash=True)
    s.legend(30, 680, [(COL['wan'], 'internet', False), (COL['net'], 'UniFi side (VLANs)', False),
                       (COL['mesh'], 'AREDN mesh side', False), (COL['poe'], 'power over the cable', False)])
    s.save('qth-wiring.svg')


def kit():
    s = SVG(1180, 700, 'Go-box kit: devices and which port goes where (first kit, October 2026)')
    s.text(20, 52, 'Everything runs from one 12 V battery. The server hands out its own addresses, so it works with nothing on the internet port.', 12, color=COL['muted'])
    s.box(30, 90, 230, 70, 'Internet (optional)', ['Starlink Mini, an EOC network,', 'or the house'])
    s.box(370, 80, 380, 150, 'Server: Beelink Mini S13 (gobox)', ['Intel N150, 16 GB, 512 GB SSD (Ubuntu)', '4 TB NVMe (library, Recovery Kit)',
          'LAN 1 (upper port): internet', 'LAN 2 (lower port): the kit network', 'USB: backup drive, seed drive', '12 V 3 A in (Powerpole, 3 A fuse)'], fill=COL['srv'])
    s.line([(260, 125), (370, 125)], COL['wan'], 'LAN 1')
    s.box(370, 300, 380, 120, 'Kit switch: IM-PS054BGE (unmanaged)', ['1 uplink + 4 PoE ports (802.3at, 30 W each)', '12-48 V DC in: full PoE at 12 V',
          'passes the VLAN tags through', 'uplink: from the server LAN 2'])
    s.line([(560, 230), (560, 300)], COL['net'], 'LAN 2 (all four networks)', 570, 270)
    s.box(850, 280, 300, 130, 'Wi-Fi: UniFi U7 Pro Outdoor', ['PoE+ (802.3at), up to 21 W', 'GoBox Info (no internet): VLAN 20', 'GoBox Calls Only + Info: VLAN 30',
          'Ops (password): VLAN 10', 'controller on the server'], fill=COL['wifi'])
    s.line([(750, 345), (850, 345)], COL['poe'], 'PoE 1', 768, 338)
    s.box(850, 440, 300, 80, 'Spare PoE ports', ['second access point, phones (802.3af),', 'operator laptop (devices network)'])
    s.line([(750, 400), (800, 400), (800, 480), (850, 480)], COL['poe'], dash=True)
    # AREDN part of the kit
    s.box(30, 300, 270, 150, 'AREDN node: MikroTik hAP ac3', ['the kit\'s mesh node (ham network)', 'own WAN port; Wi-Fi not used',
          'port 5: passive PoE out at its input voltage', '(24 V in to power the Rocket)', 'GXP1625 phones: 802.3af'], fill='#fbefff')
    s.box(30, 500, 270, 110, 'Mesh radios', ['Ubiquiti Rocket 5AC Lite (sector)', 'Ubiquiti LiteBeam AC (point to point)', '24 V passive PoE: the kit switch can\'t',
          'power these; use the hAP or an injector'], fill='#fbefff')
    s.line([(165, 450), (165, 500)], COL['mesh'], '24 V passive', 172, 480, dash=True)
    s.text(30, 632, 'The AREDN gear joins later (KIT-BUILD.md step 14); the server works without it.', 11, color=COL['muted'])
    # power
    s.box(370, 470, 380, 140, '12 V power (battery, Powerpole)', ['server: 12 V 3 A, 3 A inline fuse (about 1 A normal)', 'switch: 12-48 V DC in (its own fuse; PoE budget',
          '  comes out of this feed)', 'hAP ac3: DC barrel (check its label)', 'plan for 24 hours on battery'])
    s.line([(560, 470), (560, 420)], COL['pwr'], '12 V', 570, 450)
    s.line([(380, 540), (340, 540), (340, 200), (370, 200)], COL['pwr'], '12 V', 300, 380)
    s.legend(850, 560, [(COL['wan'], 'internet (optional)', False), (COL['net'], 'kit network (VLANs)', False),
                            (COL['poe'], 'power over the cable', False), (COL['pwr'], '12 V DC', False)])
    s.save('kit-wiring.svg')


def kitnets():
    s = SVG(1180, 480, 'Go-box kit: its networks on LAN 2 and what each may reach (the same numbers as the QTH)')
    rows = [('server', '-', '192.168.208.83', 'the server itself (kj6ttn.com)', 'the same address as the QTH server', '#f6f8fa'),
            ('devices', 'untagged', '192.168.223.1', 'access point, switch, wired laptop', 'everything; the UniFi controller', '#f6f8fa'),
            ('ops', 'VLAN 10', '192.168.210.1', '"KJ6TTN GoBox Ops" (password)', 'the whole server + internet (when LAN 1 has it)', '#ddf4ff'),
            ('info', 'VLAN 20', '192.168.212.1', '"KJ6TTN GoBox Info (no internet)"', 'the server only; every name -> welcome pop-up', '#dafbe1'),
            ('calling', 'VLAN 30', '192.168.216.1', '"KJ6TTN GoBox Calls Only + Info"', 'Wi-Fi calling to the phone company + the server', '#fff8c5')]
    heads = ['network', 'tag', 'kit address', 'who', 'reaches']
    xs = [30, 140, 250, 400, 700]
    for x, h in zip(xs, heads):
        s.text(x, 80, h, 13, bold=True)
    for i, r in enumerate(rows):
        y = 100 + i * 60
        s.parts.append('<rect x="20" y="%d" width="1140" height="50" rx="6" fill="%s" stroke="#d0d7de"/>' % (y, r[5]))
        for x, v in zip(xs, r[:5]):
            s.text(x, y + 30, v, 13, bold=(x == 30))
    s.text(30, 420, 'The server routes between them and LAN 1, and its firewall decides what each may reach. Addresses are handed out by the server (dnsmasq).', 12, color=COL['muted'])
    s.text(30, 440, 'Same numbers as the QTH. For internet from the QTH, plug LAN 1 into a QTH Switch-network port (192.168.209.x); the kit then cannot reach the QTH server.', 12, color=COL['muted'])
    s.save('kit-networks.svg')


# --- Connecting two stations (15 Dec 2026): the station link, four common setups -------------------------------
GOOD, BAD, LINK = '#1a7f37', '#cf222e', '#0969da'


def badge(s, x, y, ok, text):
    c = GOOD if ok else BAD
    s.parts.append('<circle cx="%d" cy="%d" r="13" fill="%s"/>' % (x, y, c))
    s.parts.append('<path d="%s" stroke="white" stroke-width="3" fill="none" stroke-linecap="round"/>'
                   % (('M%d,%d L%d,%d L%d,%d' % (x - 6, y, x - 1, y + 5, x + 7, y - 5)) if ok else
                      ('M%d,%d L%d,%d M%d,%d L%d,%d' % (x - 5, y - 5, x + 5, y + 5, x + 5, y - 5, x - 5, y + 5))))
    s.text(x + 22, y + 5, text, 13, bold=True, color=c)


def station(s, x, y, name, role, link, extra=(), w=300):
    s.box(x, y, w, 80 + 15 * len(extra), name, [role, 'LAN 1 (internet port): ' + link] + list(extra), fill=COL['srv'])


def link_direct():
    s = SVG(1180, 470, 'Connecting two stations: one cable, nothing else')
    s.text(20, 52, 'In the field, or anywhere with no router. Each station gives itself a link address (169.254...), so nothing has to hand out addresses.', 12, color=COL['muted'])
    station(s, 40, 110, 'Station that has the files', 'makes the share code (System tab, Share card)', '169.254.100.193 (example)')
    station(s, 840, 110, 'Station that wants them', 'Copy from another station (Offline Resources)', '169.254.235.207 (example)')
    s.line([(340, 170), (840, 170)], LINK, 'one network cable, LAN 1 to LAN 1', 470, 162)
    s.box(840, 300, 300, 100, 'Your laptop or phone', ['joins the receiving kit\'s Ops Wi-Fi (password)', 'opens https://192.168.208.83/forms/manager',
          '(on a kit, that address is the kit itself)'], fill=COL['wifi'])
    s.line([(990, 300), (990, 228)], COL['poe'], 'Wi-Fi', 1000, 270, dash=True)
    badge(s, 60, 330, True, 'Check first, at the receiving station:  ping -c 3 169.254.100.193  (3 replies)')
    s.text(60, 365, 'Use the LAN 1 port on both, never the kit network port and never Wi-Fi. A Raspberry Pi has only one port: use it.', 12, color=COL['muted'])
    s.text(60, 385, 'A plain server with no Wi-Fi of its own: use a plain switch instead, so a laptop can join too (next picture).', 12, color=COL['muted'])
    s.text(60, 430, 'Not tested yet with a single cable (planned: go box to a new server). The same link worked through a switch, 13-14 Dec 2026.', 11, color=COL['muted'])
    s.save('link-direct.svg')


def link_switch():
    s = SVG(1180, 560, 'Connecting two stations: both on one plain (dumb) switch')
    s.text(20, 52, 'Several stations, or a laptop beside them. Both LAN 1 cables on the same unmanaged switch puts them on one network.', 12, color=COL['muted'])
    s.box(440, 80, 300, 70, 'Router: one LAN port (optional)', ['the switch can hang off one router port', '(the QTH test: a UniFi port on the 209 network)'])
    s.box(440, 200, 300, 70, 'Plain switch (unmanaged)', ['any cheap gigabit switch', 'or on its own, with no router at all'])
    s.line([(590, 150), (590, 200)], COL['net'], 'one cable', 600, 182, dash=True)
    station(s, 40, 310, 'Station that has the files', 'for example the QTH', '169.254.100.193 (example)')
    station(s, 840, 310, 'Station that wants them', 'for example the go box', '169.254.235.207 (example)')
    s.line([(190, 310), (190, 235), (440, 235)], LINK, 'LAN 1', 200, 290)
    s.line([(990, 310), (990, 235), (740, 235)], LINK, 'LAN 1', 1000, 290)
    s.box(440, 330, 300, 80, 'Laptop', ['on the same network, to open the', 'Manager (or the kit\'s Ops Wi-Fi)'], fill=COL['wifi'])
    s.line([(590, 270), (590, 330)], LINK, dash=True)
    badge(s, 60, 455, True, 'Tested 13-14 Dec 2026, switch on one UniFi LAN port: QTH to go box, 1.2 TB in 2 h 37 min, 198 GB in 28 min.')
    s.text(60, 485, 'A switch with no router at all should work the same way (the link addresses need nothing else): not tested yet.', 12, color=COL['muted'])
    s.text(60, 505, 'A station moved onto the switch leaves its usual network: its usual address won\'t answer from home. Put the cables back afterwards.', 12, color=COL['muted'])
    s.save('link-switch.svg')


def link_home():
    s = SVG(1180, 480, 'Connecting two stations: one simple home network')
    s.text(20, 52, 'A home with one network (a modem or router with Wi-Fi, no separate networks for different rooms or devices). Nothing to move.', 12, color=COL['muted'])
    s.box(440, 90, 300, 90, 'Home router or modem with Wi-Fi', ['one network for the whole house', '(internet there or not: not needed for the copy)'])
    station(s, 40, 240, 'Station that has the files', 'its usual home address, plus', '169.254.100.193 (example)')
    station(s, 840, 240, 'Station that wants them', 'its usual home address, plus', '169.254.235.207 (example)')
    s.line([(190, 240), (190, 135), (440, 135)], LINK, 'LAN 1', 200, 210)
    s.line([(990, 240), (990, 135), (740, 135)], LINK, 'LAN 1', 1000, 210)
    s.box(440, 260, 300, 80, 'Your laptop', ['on the same home network (cable or Wi-Fi)', 'opens each station by its usual address'], fill=COL['wifi'])
    s.line([(590, 180), (590, 260)], COL['poe'], dash=True)
    badge(s, 60, 400, True, 'Type the link address on the Copy card, not the home address: a kit station answers 192.168.208.83 itself.')
    s.text(60, 440, 'Not tested yet on a home with a single network. If ping to the link address gets no replies, the router is splitting the house: use a dumb switch (previous picture).', 11, color=COL['muted'])
    s.save('link-home.svg')

os.makedirs(OUT, exist_ok=True)
qth(); kit(); kitnets()
link_direct(); link_switch(); link_home()
