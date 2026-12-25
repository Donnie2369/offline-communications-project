import sys
import os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from kit import *

out = {}

# ---- 4. Winlink operator on site: Wi-Fi and wired kiosk options (tree, as the off-site one) ----
W, H = 1440, 690
b = [radio(140, 225, 190)]
lap, bl, br, by = laptop(415, 98, 1, 'WINLINK EXPRESS', BLUE,
                         ['• Peer-to-peer (P2P) session', '  with Pat Winlink on the server', '• Collects waiting messages', '• Next: forward them by radio'])
b.append(lap)
b.append(cable(f'M330,270 L352,270 L352,{by} L{bl+8},{by}', '#444', 4))
b.append(text(585, 336, "Radio operator's laptop", 16, 'bold', GREEN))
cx = 1010
b.append(server(cx, 98, 'Pat Winlink holds them for pickup'))
sw, ports = switch(cx - 160, 300, 8, label='Dumb switch', label_side='top')
b.append(cable(f'M{cx},258 L{cx},300'))
b.append(sw)
b.append(cable(f'M{ports[0]-20},316 L{br+30},316 L{br+30},{by} L{br-8},{by}', '#2a7fd4', 5))
b.append(text(br + 42, 296, 'Cat6 cable', 14, 'bold', '#2a7fd4', 'start'))
b.append(text(br + 42, 310, 'Winlink P2P', 13, 'bold', '#2a7fd4', 'start'))
ks = [470, 560, 650, 740, 830]
b.append(kiosk_row(ports[0:5], ks, 440, 333))
b.append(text(650, 520, 'Wired kiosk laptops', 16, 'bold', GREEN) + text(650, 538, 'Fill out a form, press Send', 14))
wx = ports[6] + 20
b.append(cable(f'M{ports[6]},333 L{ports[6]},372 L{wx},372 L{wx},395'))
b.append(wap(wx + 40, 395, 'on the switch', 180, 64))
b.append(arcs(wx + 40, 459, (28, 52, 76)))
b.append(crowd(wx + 40, 580, 6, 5, 62, 634))
b.append(text(wx + 40, 660, 'Evacuees on the Wi-Fi:', 16, 'bold', '#8a540a') + text(wx + 40, 679, 'open the shelter page, fill out a form, press Send', 15, 'bold', '#8a540a'))
out['4-operator-on-site-wifi-and-kiosks'] = svg(W, H, 'Shelter server with a Winlink operator on site: Wi-Fi and wired kiosk options',
    "The radio operator's Winlink Express collects every message from the server and forwards it by radio. Wired kiosks let evacuees without a phone send one too.", b)

# ---- 5. Boot stick kiosk: one laptop, no server ----
W, H = 1520, 824
b = []
# a club's bag of pre-made boot sticks
b.append('<rect x="6" y="100" width="230" height="130" rx="14" fill="#dceefb" fill-opacity="0.7" stroke="#7fa7c9" stroke-width="2"/>'
         '<rect x="6" y="100" width="230" height="12" rx="6" fill="#4d7fb3"/><rect x="6" y="114" width="230" height="3" fill="#c62828"/>\n')
import random
random.seed(7)
for i in range(9):
    x0 = 28 + (i % 5) * 40 + random.randint(-6, 6); y0 = 133 + (i // 5) * 42 + random.randint(-5, 5); a_ = random.randint(-35, 35)
    b.append(f'<g transform="rotate({a_} {x0+15} {y0+8})"><rect x="{x0}" y="{y0}" width="30" height="16" rx="3" fill="{ORANGE}" stroke="{ORANGE_D}" stroke-width="1.2"/><rect x="{x0+30}" y="{y0+4}" width="9" height="8" rx="1" fill="#d7dade" stroke="#8a8d91" stroke-width="1"/></g>\n')
b.append(text(121, 218, 'BOOT STICKS', 14, 'bold', '#2b5f8f'))
b.append(text(8, 254, 'Pre-made boot sticks, in storage', 15, 'bold', ORANGE_D, 'start'))
b.append(text(8, 273, 'Kept ready for the next emergency.', 13, 'normal', ORANGE_D, 'start'))
b.append(text(8, 290, 'The club or group decides how many,', 13, 'normal', ORANGE_D, 'start'))
b.append(text(8, 307, 'based on shelter size and number of shelters.', 13, 'normal', ORANGE_D, 'start'))
# the kiosk laptop and its two sticks (the flow)
lap, bl, br, by = laptop(390, 150, 1.35, 'SEND A MESSAGE', '#2e7d46', ['Fill out the form, then press Send'], buttons=True)
b.append(lap)
b.append(stick(bl + 6, by, right=False))
b.append(text(bl - 20, by - 66, 'Boot stick', 15, 'bold', ORANGE_D, 'end'))
b.append(text(bl - 20, by - 48, 'stays in: starts the laptop and', 13, 'normal', ORANGE_D, 'end'))
b.append(text(bl - 20, by - 32, 'keeps a copy of every message', 13, 'normal', ORANGE_D, 'end'))
b.append(stick(br - 6, by, right=True))
b.append(text(br + 6, by - 40, 'Message Transfer stick', 15, 'bold', ORANGE_D, 'start'))
b.append(text(br + 6, by - 22, 'pull it when it says OK to pull', 13, 'normal', ORANGE_D, 'start'))
b.append(text((bl + br) / 2, by + 52, 'Kiosk laptop, started from the boot stick', 16, 'bold', GREEN))
b.append(text((bl + br) / 2, by + 72, 'Any laptop that can start from USB. No server, no network.', 14))
D = 1110
b.append(person(1000, 360, big=True))
b.append(text(1000, 430, 'Message handler', 15, 'bold', GREEN) + text(1000, 448, 'carries the stick by hand', 13))
b.append(dashed(f'M{br+40},{by} L915,{by}'))
b.append(divider(D, 96, 760))
st, sl, sy = offsite_station(1150, 260)
b.append(st)
b.append(dashed(f'M1052,295 L{sl-14},295', (sl - 2, 295)))
b.append(f'<g transform="translate({(bl + br) / 2 - 315:.0f},0)">')
# below: the scene at the shelter, drawn to the people's size
F = 728                                   # floor
b.append(f'<line x1="70" y1="{F+1}" x2="560" y2="{F+1}" stroke="#d0d3d6" stroke-width="2"/>\n')
b.append(f'<rect x="330" y="{F-50}" width="170" height="7" rx="2" fill="#a9784f" stroke="#7d5535" stroke-width="1.5"/>'
         f'<rect x="338" y="{F-43}" width="6" height="43" fill="#8b6340"/><rect x="486" y="{F-43}" width="6" height="43" fill="#8b6340"/>\n')
sl2, a2, c2, d2 = laptop(395, F - 50 - 66, 0.3, 'SEND A MESSAGE', '#2e7d46', [], buttons=True)
b.append(sl2)
b.append(f'<rect x="{a2-11}" y="{d2-3}" width="11" height="6" rx="1.5" fill="{ORANGE}" stroke="{ORANGE_D}" stroke-width="0.8"/>\n')
# chair and seated person facing the laptop
b.append(f'<rect x="262" y="{F-34}" width="40" height="6" rx="2" fill="#6b6f74"/><rect x="262" y="{F-74}" width="6" height="46" rx="2" fill="#6b6f74"/>'
         f'<line x1="266" y1="{F-28}" x2="266" y2="{F}" stroke="#6b6f74" stroke-width="4"/><line x1="298" y1="{F-28}" x2="298" y2="{F}" stroke="#6b6f74" stroke-width="4"/>\n')
b.append(f'<g stroke="#444" stroke-width="3" stroke-linecap="round" fill="none"><circle cx="286" cy="{F-92}" r="11" fill="#f2d6b3"/>'
         f'<line x1="286" y1="{F-81}" x2="284" y2="{F-38}"/><line x1="284" y1="{F-38}" x2="318" y2="{F-38}"/><line x1="318" y1="{F-38}" x2="320" y2="{F}"/>'
         f'<line x1="285" y1="{F-70}" x2="318" y2="{F-56}"/><line x1="318" y1="{F-56}" x2="352" y2="{F-58}"/></g>\n')
for x in (200, 140):
    b.append(walker(x, F))
b.append(text(320, F + 34, 'At the shelter: people take turns,', 15, 'bold', '#8a540a') + text(320, F + 53, 'fill out a form, press Send', 15, 'bold', '#8a540a'))
b.append(text(320, F + 78, 'Set up as many boot stick laptops as the shelter needs: one stick each.', 14, 'normal', '#333'))
b.append('</g>\n')
out['5-boot-stick-laptop-no-server'] = svg(W, H, 'Boot stick kiosk: one laptop, no server',
    'Start any laptop from the boot stick, no server needed. People fill out forms on it; messages go onto a USB stick for an off-site Winlink station.', b)

# ---- 7. Served agency desk, with a Winlink operator on site ----
W, H = 1440, 690
b = [radio(140, 225, 190)]
lap, bl, br, by = laptop(415, 98, 1, 'WINLINK EXPRESS', BLUE,
                         ['• Peer-to-peer (P2P) session', '  with Pat Winlink on the server', '• Collects waiting messages', '• Next: forward them by radio'])
b.append(lap)
b.append(cable(f'M330,270 L352,270 L352,{by} L{bl+8},{by}', '#444', 4))
b.append(text(585, 336, "Radio operator's laptop", 16, 'bold', GREEN))
cx = 1010
b.append(server(cx, 98, 'Pat Winlink holds them for pickup'))
sw, ports = switch(cx - 140, 300, 7, label='Dumb switch', label_side='top')
b.append(cable(f'M{cx},258 L{cx},300'))
b.append(sw)
b.append(cable(f'M{ports[0]-20},316 L{br+30},316 L{br+30},{by} L{br-8},{by}', '#2a7fd4', 5))
b.append(text(br + 42, 296, 'Cat6 cable', 14, 'bold', '#2a7fd4', 'start'))
b.append(text(br + 42, 310, 'Winlink P2P', 13, 'bold', '#2a7fd4', 'start'))
for i, lx in enumerate([340, 600]):
    l2, a, c, d = laptop(lx, 430, 0.62, 'ICS-213 GENERAL MESSAGE', '#b3541e', ['To: Ventura County EOC', 'Subject: Cots needed', 'Message: ...'])
    b.append(l2)
    b.append(cable(f'M{ports[1+i]},333 L{ports[1+i]},{392+i*8} L{c+16},{392+i*8} L{c+16},{d} L{c-6},{d}'))
b.append(text(560, 600, 'Served agency desk', 16, 'bold', '#b3541e'))
b.append(text(560, 619, 'Red Cross, CERT or the EOC sign in and fill out their own Winlink forms', 14))
wx = ports[5]
b.append(cable(f'M{wx},333 L{wx},395'))
b.append(wap(wx + 50, 395, 'on the switch', 180, 64))
b.append(arcs(wx + 50, 459, (28, 52, 76)))
b.append(crowd(wx + 50, 580, 6, 5, 62, 634))
b.append(text(wx + 50, 660, 'Evacuees on the Wi-Fi:', 16, 'bold', '#8a540a') + text(wx + 50, 679, 'open the shelter page, fill out a form, press Send', 15, 'bold', '#8a540a'))

out['7-served-agency-desk'] = svg(W, H, 'Shelter server with a Winlink operator on site: Wi-Fi and served agency desk options',
    'The radio operator collects every message from the server and forwards it by radio. Agency staff fill out their own Winlink forms at the desk.', b)

# ---- 8. Planned: any PC as the server, started from a boot stick ----
W, H = 1440, 640
b = [badge(720, 82, 'PLANNED: NOT TESTED, MAY NOT WORK')]
pcx, pcy = 380, 150
b.append(f'<rect x="{pcx}" y="{pcy}" width="260" height="120" rx="12" fill="#2f3337" stroke="#15171a" stroke-width="3"/>'
         f'<rect x="{pcx+20}" y="{pcy+20}" width="150" height="10" rx="3" fill="#4a4f55"/><circle cx="{pcx+230}" cy="{pcy+28}" r="7" fill="#3ddc6a"/>'
         f'<rect x="{pcx+20}" y="{pcy+80}" width="22" height="12" rx="2" fill="#15171a"/><rect x="{pcx+50}" y="{pcy+80}" width="22" height="12" rx="2" fill="#15171a"/>\n')
b.append(stick(pcx + 260, pcy + 86, right=True))
b.append(text(pcx + 130, pcy + 60, 'ANY PC', 22, 'bold', '#ffffff'))
b.append(text(pcx - 24, pcy + 50, 'THE SERVER,', 17, 'bold', BLUE, 'end') + text(pcx - 24, pcy + 70, 'from the boot stick', 17, 'bold', BLUE, 'end'))
b.append(text(pcx - 24, pcy + 92, 'A spare desktop or mini PC;', 14, 'normal', BLUE, 'end') + text(pcx - 24, pcy + 110, 'nothing installed on it', 14, 'normal', BLUE, 'end'))
b.append(text(pcx + 312, pcy + 92, 'Boot stick: stays in', 14, 'bold', ORANGE_D, 'start'))
b.append(text(pcx + 312, pcy + 110, 'starts the PC and', 13, 'normal', ORANGE_D, 'start') + text(pcx + 312, pcy + 126, 'keeps every message', 13, 'normal', ORANGE_D, 'start'))
b.append(cable(f'M{pcx+130},{pcy+120} L{pcx+130},{pcy+175}'.replace(f'{pcy+175}', f'{pcy+180}')))
b.append(wap(pcx + 130, 390, 'cable to the PC'))
b.append(cable(f'M{pcx+130},{pcy+180} L{pcx+130},390'))
b.append(arcs(pcx + 130, 460))
b.append(crowd(pcx + 130, 600, 8, 0, 76))
b.append(text(pcx + 130, 628, 'Evacuees on the Wi-Fi: open the shelter page, fill out a form, press Send.', 16, 'bold', '#8a540a'))
b.append(f'<rect x="960" y="160" width="430" height="230" rx="12" fill="#f6f8fa" stroke="#c9cbce" stroke-width="2"/>\n')
b.append(text(1175, 196, 'What it would take', 18, 'bold', '#333'))
for i, ln in enumerate(['• Any PC that can start from a USB stick', '• One boot stick', '• A Wi-Fi access point for phones', '• Messages leave the same ways:', 'a Winlink operator on site,', 'or a USB stick carried off site']):
    b.append(text(985 if ln.startswith('•') else 1000, 232 + i * 26, ln, 16, 'normal', '#333', 'start'))
out['8-planned-any-pc-server-mode'] = svg(W, H, 'Planned: any PC as the server, from a boot stick: Wi-Fi option',
    'An idea still to try: a PC starts from the boot stick and runs the whole server from memory, with a Wi-Fi access point for phones.', b)

# ---- 9. Planned: the shelter pages over the AREDN mesh (off-site server, on-site shelter) ----
W, H = 1440, 690
D = 720
b = [badge(720, 82, 'PLANNED: NOT TESTED')]
b.append(f'<line x1="{D}" y1="150" x2="{D}" y2="660" stroke="#8a8d91" stroke-width="2.5" stroke-dasharray="10 8"/>\n')
b.append(text(300, 160, 'OFF SITE', 16, 'bold', '#666'))
b.append(text(1130, 160, 'ON SITE: AT THE SHELTER', 16, 'bold', '#666'))

def node(x, y):
    return (f'<rect x="{x}" y="{y}" width="130" height="54" rx="8" fill="#1d1f22" stroke="#000" stroke-width="2"/>'
            + ''.join(f'<rect x="{x+14+i*22}" y="{y+32}" width="15" height="11" rx="2" fill="#3a3d41"/>' for i in range(5))
            + f'<circle cx="{x+112}" cy="{y+14}" r="4" fill="#3ddc6a"/>\n' + text(x + 65, y + 80, 'AREDN node', 16, 'bold', BLUE))

def mast(x, top, bottom, face_right=True):
    sweep = 1 if face_right else 0
    out = f'<line x1="{x}" y1="{top}" x2="{x}" y2="{bottom}" stroke="#555" stroke-width="5"/>\n'
    for dy in (top + 10, top + 80):
        out += f'<path d="M{x},{dy} a32,32 0 0 {sweep} 0,64 Z" fill="#d9dde0" stroke="#555" stroke-width="2"/>\n'
    return out + text(x, bottom + 26, 'Mesh radios', 15, 'bold', BLUE)

# off site: server -> node -> mesh radios
cx = 160
b.append(server(cx, 190, 'Shelter pages and forms'))
b.append(cable(f'M{cx+130},270 L400,270', '#2a7fd4', 5))
b.append(text(345, 236, 'USB network', 13, 'bold', '#2a7fd4'))
b.append(text(345, 254, 'adapter', 13, 'bold', '#2a7fd4'))
b.append(node(400, 243))
b.append(cable('M530,270 L560,270 L560,220 L590,220', '#444', 3))
b.append(mast(600, 160, 390, True))

# RF link across the line
for k, dy in enumerate((-30, 0, 30)):
    b.append(dashed(f'M650,{235+dy} Q{D},{175+dy} 800,{235+dy}'))
b.append(f'<rect x="{D-60}" y="282" width="120" height="44" fill="#fff"/>')
b.append(text(D, 300, 'RF link', 15, 'bold', ORANGE_D))
b.append(text(D, 318, '(amateur radio)', 13, 'normal', ORANGE_D))

# on site: mesh radios -> node -> switch -> laptops
b.append(mast(850, 160, 390, False))
b.append(cable('M840,220 L870,220 L870,270 L920,270', '#444', 3))
b.append(node(920, 243))
sw, ports = switch(1090, 400, 6, label='Dumb switch', label_side='top')
b.append(cable(f'M1050,270 L1110,270 L1110,400', '#444', 4))
b.append(sw)
ks = [900, 1000, 1100, 1200, 1300]
b.append(kiosk_row(ports[1:], ks, 500, 440))
b.append(text(1100, 595, 'Shelter laptops on the switch', 16, 'bold', GREEN))
b.append(text(1100, 617, 'read the shelter pages and fill out message forms', 14))
b.append(text(1100, 639, 'The Manager stays off the mesh.', 14, 'normal', '#555'))

# the server's own Winlink radio (Pat Winlink sends messages out)
R, T = 114, 355
b.append(cable(f'M{cx},350 L{cx},{T+45}', '#444', 3))
b.append(f'<rect x="{R}" y="{T+45}" width="92" height="46" rx="6" fill="#3a3a3a" stroke="#1a1a1a" stroke-width="2"/>'
         f'<rect x="{R+8}" y="{T+53}" width="52" height="18" rx="2" fill="#bfe8ff"/>'
         f'<text x="{R+34}" y="{T+66}" text-anchor="middle" font-size="9" font-weight="bold" fill="{BLUE}">WINLINK</text>'
         f'<circle cx="{R+76}" cy="{T+62}" r="10" fill="#666" stroke="#222" stroke-width="1.5"/>'
         f'<path d="M{R+92},{T+68} L{R+110},{T+68}" stroke="#111" stroke-width="3"/>'
         f'<line x1="{R+110}" y1="{T+81}" x2="{R+110}" y2="{T+13}" stroke="#333" stroke-width="3"/>'
         f'<line x1="{R+110}" y1="{T+81}" x2="{R+98}" y2="{T+93}" stroke="#333" stroke-width="2.5"/>'
         f'<line x1="{R+110}" y1="{T+81}" x2="{R+122}" y2="{T+93}" stroke="#333" stroke-width="2.5"/>'
         f'<path d="M{R+118},{T+21} a10,10 0 0 1 0,16 M{R+124},{T+16} a17,17 0 0 1 0,26" fill="none" stroke="#c07a12" stroke-width="2"/>'
         f'<path d="M{R+102},{T+21} a10,10 0 0 0 0,16 M{R+96},{T+16} a17,17 0 0 0 0,26" fill="none" stroke="#c07a12" stroke-width="2"/>\n')
b.append(text(R + 55, T + 120, 'UHF/VHF or HF radio', 13))
b.append(starlink_line(R + 55, T + 138, 13))
b.append(starlink_dish(R + 140, T + 71, False))
b.append(text(R + 185, T + 62, 'Pat Winlink on the server', 13, 'bold', BLUE, 'start'))
b.append(text(R + 185, T + 80, 'sends the messages out', 13, 'normal', BLUE, 'start'))

# privacy note, off-site side
b.append('<rect x="60" y="540" width="560" height="96" rx="10" fill="#fff6e5" stroke="#b26a00" stroke-width="2" stroke-dasharray="6 4"/>\n')
b.append(text(340, 570, 'Still being worked out: privacy for messages', 15, 'bold', '#b26a00'))
b.append(text(340, 596, 'The mesh is open: Part 97 allows no encryption,', 14, 'normal', '#7a4a00'))
b.append(text(340, 618, 'so anyone on the mesh could read a message.', 14, 'normal', '#7a4a00'))
out['9-planned-aredn-mesh'] = svg(W, H, 'Planned: shelter server on the AREDN mesh: pages and message forms over RF',
    'An idea still to try: the server sits off site; the shelter reaches it over amateur radio mesh links (plain http).', b)

for name, s in out.items():
    open(os.path.join(HERE, 'svg', f'new-{name}.svg'), 'w').write(s)
print('\n'.join(out))
