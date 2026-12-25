"""Drawing kit for the shelter-server setup pictures (same look as the first three)."""
import math

BLUE, BLUE_BG, GREEN, ORANGE, ORANGE_D, GREY = '#1d3f73', '#e8f0fb', '#1e5a31', '#e07b00', '#a85a00', '#666'


def svg(W, H, title, sub, body, badge=''):
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
            f'font-family="Arial, Helvetica, sans-serif">\n<rect width="{W}" height="{H}" fill="#ffffff"/>\n'
            f'<text x="{W//2}" y="40" text-anchor="middle" font-size="26" font-weight="bold" fill="#1a1a1a">{title}</text>\n'
            f'<text x="{W//2}" y="68" text-anchor="middle" font-size="16" fill="#555">{sub}</text>\n')
    return head + badge + ''.join(body) + mark(W, H) + '</svg>\n'


def mark(W, H):
    """The owner's mark, bottom right, where people expect a credit."""
    return f'<text x="{W-16}" y="{H-12}" text-anchor="end" font-size="13" font-weight="bold" fill="#8a8d91">KJ6TTN</text>\n'


def text(x, y, s, size=14, weight='normal', fill='#333', anchor='middle'):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{fill}">{s}</text>\n'


def badge(x, y, s):
    w = 11 * len(s) + 28
    return (f'<rect x="{x - w/2}" y="{y}" width="{w}" height="30" rx="15" fill="#fde8e6" stroke="#c62828" stroke-width="2"/>\n'
            + text(x, y + 21, s, 15, 'bold', '#c62828'))


def server(cx, y, last, sub='(a small computer: Pi, mini PC or Dell)'):
    return (f'<rect x="{cx-130}" y="{y}" width="260" height="160" rx="14" fill="{BLUE_BG}" stroke="#2b5fa8" stroke-width="3"/>\n'
            + text(cx, y + 42, 'THE SERVER', 22, 'bold', BLUE) + text(cx, y + 68, sub, 14, 'normal', BLUE)
            + text(cx, y + 100, 'Keeps every form, radiogram', 15, 'normal', '#1a1a1a')
            + text(cx, y + 120, 'and message in one place', 15, 'normal', '#1a1a1a')
            + (text(cx, y + 145, last, 14, 'bold', BLUE) if last else ''))


def stick(x, y, right=True):
    """A USB stick plugged in at (x, y): x is the port edge; it sticks out to the right (or left)."""
    if right:
        return (f'<rect x="{x}" y="{y-4}" width="10" height="8" rx="1" fill="#d7dade" stroke="#8a8d91" stroke-width="1"/>'
                f'<rect x="{x+10}" y="{y-8}" width="30" height="16" rx="3" fill="{ORANGE}" stroke="{ORANGE_D}" stroke-width="1.2"/>'
                f'<rect x="{x+24}" y="{y-3}" width="11" height="6" rx="1" fill="#ffd08a"/>\n')
    return (f'<rect x="{x-10}" y="{y-4}" width="10" height="8" rx="1" fill="#d7dade" stroke="#8a8d91" stroke-width="1"/>'
            f'<rect x="{x-40}" y="{y-8}" width="30" height="16" rx="3" fill="{ORANGE}" stroke="{ORANGE_D}" stroke-width="1.2"/>'
            f'<rect x="{x-35}" y="{y-3}" width="11" height="6" rx="1" fill="#ffd08a"/>\n')


def laptop(x, y, s, header, hcol, lines, buttons=False):
    """Laptop whose lid's top-left corner is (x, y), drawn at scale s (1 = 260 px wide lid).
    Returns (svg, base_left, base_right, base_y)."""
    inner = (f'<rect x="55" y="98" width="260" height="186" rx="10" fill="#2b2b2b"/>'
             f'<rect x="64" y="107" width="242" height="168" rx="2" fill="#ffffff"/>'
             f'<circle cx="185" cy="102.5" r="1.6" fill="#555"/>'
             f'<rect x="64" y="107" width="242" height="26" fill="{hcol}"/>'
             f'<text x="185" y="125" text-anchor="middle" font-size="14" font-weight="bold" fill="#ffffff">{header}</text>')
    yy = 154
    for i, ln in enumerate(lines):
        indent = ln.startswith('  ')
        inner += f'<text x="{86 if indent else 74}" y="{yy}" font-size="13" fill="#1a1a1a">{ln.strip()}</text>'
        nxt = lines[i + 1] if i + 1 < len(lines) else ''
        yy += 18 if nxt.startswith('  ') else 24
    if buttons:
        inner += ('<rect x="74" y="190" width="222" height="16" rx="3" fill="#f1f3f5" stroke="#c9cbce"/>'
                  '<rect x="74" y="214" width="222" height="16" rx="3" fill="#f1f3f5" stroke="#c9cbce"/>'
                  '<rect x="74" y="238" width="150" height="16" rx="3" fill="#f1f3f5" stroke="#c9cbce"/>'
                  '<rect x="234" y="240" width="62" height="24" rx="4" fill="#2a7fd4"/>'
                  '<text x="265" y="257" text-anchor="middle" font-size="13" font-weight="bold" fill="#fff">Send</text>')
    inner += ('<rect x="150" y="282" width="70" height="4" rx="2" fill="#1a1a1a"/>'
              '<path d="M45,285 L325,285 L345,305 L25,305 Z" fill="#c9cbce" stroke="#8a8d91" stroke-width="1.5"/>'
              '<path d="M25,305 L345,305 L343,311 Q342,313 338,313 L32,313 Q28,313 27,311 Z" fill="#9ea1a5"/>'
              '<g fill="#7d8085"><rect x="62" y="288" width="246" height="3.5" rx="1"/><rect x="57" y="293.5" width="256" height="3.5" rx="1"/></g>'
              '<rect x="150" y="299" width="70" height="5" rx="1.5" fill="#b3b6ba" stroke="#8a8d91" stroke-width="1"/>')
    tx, ty = x - 55 * s, y - 98 * s
    return (f'<g transform="translate({tx:.1f},{ty:.1f}) scale({s})">{inner}</g>\n',
            tx + 25 * s, tx + 345 * s, ty + 296 * s)


def person(x, y, big=False):
    if big:
        return (f'<g stroke="#444" stroke-width="3.5" stroke-linecap="round" fill="none"><circle cx="{x}" cy="{y-98}" r="13" fill="#f2d6b3"/>'
                f'<line x1="{x}" y1="{y-85}" x2="{x}" y2="{y-36}"/><line x1="{x}" y1="{y-36}" x2="{x-14}" y2="{y}"/><line x1="{x}" y1="{y-36}" x2="{x+18}" y2="{y-2}"/>'
                f'<line x1="{x}" y1="{y-72}" x2="{x-16}" y2="{y-48}"/><line x1="{x}" y1="{y-72}" x2="{x+26}" y2="{y-64}"/></g>'
                f'<rect x="{x+26}" y="{y-71}" width="22" height="12" rx="3" fill="{ORANGE}" stroke="{ORANGE_D}" stroke-width="1.2"/>\n')
    return (f'<g stroke="#444" stroke-width="2.2" stroke-linecap="round" fill="none"><circle cx="{x}" cy="{y-38}" r="6" fill="#f2d6b3"/>'
            f'<line x1="{x}" y1="{y-32}" x2="{x}" y2="{y-13}"/><line x1="{x}" y1="{y-13}" x2="{x-6}" y2="{y}"/><line x1="{x}" y1="{y-13}" x2="{x+6}" y2="{y}"/>'
            f'<line x1="{x}" y1="{y-27}" x2="{x-8}" y2="{y-17}"/><polyline points="{x},{y-27} {x+9},{y-30} {x+6},{y-38}"/></g>'
            f'<rect x="{x+3.5}" y="{y-46}" width="5" height="10" rx="1" fill="#1d3f73"/>\n')


def wifi_icon(cx, y):
    """Small Wi-Fi symbol (arcs opening upward) with its dot at (cx, y)."""
    out = f'<circle cx="{cx}" cy="{y}" r="3" fill="#c07a12"/>'
    for r in (9, 17, 25):
        a1, a2 = math.radians(225), math.radians(315)
        out += (f'<path d="M{cx + r*math.cos(a1):.1f},{y + r*math.sin(a1):.1f} A{r},{r} 0 0 1 {cx + r*math.cos(a2):.1f},{y + r*math.sin(a2):.1f}" '
                f'fill="none" stroke="#c07a12" stroke-width="3"/>')
    return out + '\n'


def walker(x, y):
    """A person standing at a kiosk (no phone)."""
    return (f'<g stroke="#444" stroke-width="3" stroke-linecap="round" fill="none"><circle cx="{x}" cy="{y-78}" r="11" fill="#f2d6b3"/>'
            f'<line x1="{x}" y1="{y-67}" x2="{x}" y2="{y-28}"/><line x1="{x}" y1="{y-28}" x2="{x-11}" y2="{y}"/><line x1="{x}" y1="{y-28}" x2="{x+11}" y2="{y}"/>'
            f'<line x1="{x}" y1="{y-58}" x2="{x+22}" y2="{y-44}"/><line x1="{x}" y1="{y-58}" x2="{x-12}" y2="{y-38}"/></g>\n')


def crowd(cx, y1, n1=8, n2=7, gap=76, y2=None):
    out = [person(round(cx - gap * (n1 - 1) / 2 + i * gap), y1) for i in range(n1)]
    if n2:
        y2 = y2 or y1 + 60
        out += [person(round(cx - gap * (n2 - 1) / 2 + i * gap), y2) for i in range(n2)]
    return ''.join(out)


def arcs(cx, cy, radii=(35, 65, 95)):
    out = ''
    for i, r in enumerate(radii):
        a1, a2 = math.radians(25), math.radians(155)
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        x2, y2 = cx + r * math.cos(a2), cy + r * math.sin(a2)
        out += f'<path d="M{x1:.1f},{y1:.1f} A{r},{r} 0 0 1 {x2:.1f},{y2:.1f}" fill="none" stroke="#c07a12" stroke-width="3.4" opacity="{1-i*0.25}"/>\n'
    return out


def wap(cx, y, sub='cable to the server', w=200, h=70):
    return (f'<rect x="{cx-w/2}" y="{y}" width="{w}" height="{h}" rx="12" fill="#f3f3f3" stroke="#666" stroke-width="2.5"/>\n'
            + text(cx, y + 32, 'Wi-Fi (WAP)', 19, 'bold') + text(cx, y + 55, sub, 14, 'normal', '#555'))


def switch(x0, y, n, w=None, label='Dumb switch', label_side='left'):
    w = w or 40 * n
    ports = [x0 + 20 + 40 * i for i in range(n)]
    out = f'<rect x="{x0}" y="{y}" width="{w}" height="40" rx="6" fill="#3a3d41" stroke="#1f2124" stroke-width="2"/>\n'
    for p in ports:
        out += (f'<rect x="{p-11}" y="{y+18}" width="22" height="15" rx="2" fill="#15171a"/>'
                f'<circle cx="{p-6}" cy="{y+10}" r="2.2" fill="#3ddc6a"/><circle cx="{p+6}" cy="{y+10}" r="2.2" fill="#f0b429"/>\n')
    if label_side == 'left':
        out += text(x0 - 10, y + 25, label, 15, 'bold', anchor='end')
    else:
        out += text(x0 + w / 2, y - 8, label, 15, 'bold')
    return out, ports


def kiosk(cx, top):
    x = cx - 36
    return (f'<rect x="{x}" y="{top}" width="72" height="50" rx="5" fill="#2b2b2b"/><rect x="{x+4}" y="{top+4}" width="64" height="42" rx="1" fill="#ffffff"/>'
            f'<rect x="{x+4}" y="{top+4}" width="64" height="9" fill="#2e7d46"/><rect x="{x+9}" y="{top+18}" width="44" height="3" rx="1" fill="#c9cbce"/>'
            f'<rect x="{x+9}" y="{top+25}" width="52" height="3" rx="1" fill="#c9cbce"/><rect x="{x+9}" y="{top+32}" width="36" height="3" rx="1" fill="#c9cbce"/>'
            f'<rect x="{x+40}" y="{top+38}" width="22" height="6" rx="1.5" fill="#2a7fd4"/>'
            f'<path d="M{x-6},{top+50} L{x+78},{top+50} L{x+84},{top+58} L{x-12},{top+58} Z" fill="#c9cbce" stroke="#8a8d91" stroke-width="1"/>\n')


def kiosk_row(ports, ks, top, sy):
    """Cables from switch ports (bottom at sy) to kiosks, staggered so they don't overlap."""
    out = ''
    order = sorted(zip(ports, ks), key=lambda pk: pk[0])
    n = len(order)
    for i, (p, k) in enumerate(order):
        yy = sy + 20 + i * 6 if k < p else sy + 20 + (n - 1 - i) * 6
        out += f'<path d="M{p},{sy} L{p},{yy} L{k},{yy} L{k},{top}" fill="none" stroke="#777" stroke-width="2.2"/>\n'
    return out + ''.join(kiosk(k, top) for k in ks)


def radio(x, y, w=220, h=80, label=True):
    """Radio box with its top-left at (x, y); antenna to the left of it."""
    out = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#3a3a3a" stroke="#1a1a1a" stroke-width="2"/>'
           f'<rect x="{x+15}" y="{y+12}" width="{w*0.48:.0f}" height="34" rx="3" fill="#bfe8ff"/>'
           f'<text x="{x+15+w*0.24:.0f}" y="{y+34}" text-anchor="middle" font-size="13" font-weight="bold" fill="{BLUE}">WINLINK</text>'
           f'<circle cx="{x+w-55}" cy="{y+35}" r="22" fill="#666" stroke="#222" stroke-width="2"/><circle cx="{x+w-55}" cy="{y+35}" r="6" fill="#999"/>')
    for i in range(4):
        out += f'<rect x="{x+15+25*i}" y="{y+55}" width="18" height="10" rx="2" fill="#777"/>'
    ax = x - 90
    out += (f'<path d="M{x},{y+45} L{ax},{y+45} L{ax},{y+63}" fill="none" stroke="#111" stroke-width="4"/>'
            f'<line x1="{ax}" y1="{y+63}" x2="{ax}" y2="{y-27}" stroke="#333" stroke-width="4"/>'
            f'<line x1="{ax}" y1="{y+63}" x2="{ax-20}" y2="{y+80}" stroke="#333" stroke-width="3"/>'
            f'<line x1="{ax}" y1="{y+63}" x2="{ax+20}" y2="{y+80}" stroke="#333" stroke-width="3"/>'
            f'<path d="M{ax+10},{y-17} a14,14 0 0 1 0,22 M{ax+18},{y-24} a24,24 0 0 1 0,36" fill="none" stroke="#c07a12" stroke-width="2.5"/>'
            f'<path d="M{ax-10},{y-17} a14,14 0 0 0 0,22 M{ax-18},{y-24} a24,24 0 0 0 0,36" fill="none" stroke="#c07a12" stroke-width="2.5"/>\n')
    if label:
        out += text(x + w / 2, y + 105, 'UHF/VHF or HF radio', 16, 'bold') + text(ax, y + 105, 'Antenna', 14)
        out += starlink_line(x + w / 2, y + 128, 14) + starlink_dish(ax + 45, y + 62, False)
    return out


def offsite_station(L, T):
    """The designated off-site Winlink station: small laptop at (L, T) plus radio and antenna to its right."""
    lap, bl, br, by = laptop(L, T, 0.65, 'WINLINK EXPRESS', BLUE, ['• Loads the messages', '  from the USB stick', '• Forwards them by radio'])
    R = L + 205
    out = text(L + 120, T - 30, 'Designated off-site Winlink station', 16, 'bold', BLUE) + lap
    out += (f'<path d="M{L+169},{T+70} L{R},{T+70}" stroke="#444" stroke-width="3"/>'
            f'<rect x="{R}" y="{T+45}" width="92" height="46" rx="6" fill="#3a3a3a" stroke="#1a1a1a" stroke-width="2"/>'
            f'<rect x="{R+8}" y="{T+53}" width="52" height="18" rx="2" fill="#bfe8ff"/>'
            f'<text x="{R+34}" y="{T+66}" text-anchor="middle" font-size="9" font-weight="bold" fill="{BLUE}">WINLINK</text>'
            f'<circle cx="{R+76}" cy="{T+62}" r="10" fill="#666" stroke="#222" stroke-width="1.5"/>'
            f'<path d="M{R+92},{T+68} L{R+110},{T+68}" stroke="#111" stroke-width="3"/>'
            f'<line x1="{R+110}" y1="{T+81}" x2="{R+110}" y2="{T+13}" stroke="#333" stroke-width="3"/>'
            f'<line x1="{R+110}" y1="{T+81}" x2="{R+98}" y2="{T+93}" stroke="#333" stroke-width="2.5"/>'
            f'<line x1="{R+110}" y1="{T+81}" x2="{R+122}" y2="{T+93}" stroke="#333" stroke-width="2.5"/>'
            f'<path d="M{R+118},{T+21} a10,10 0 0 1 0,16 M{R+124},{T+16} a17,17 0 0 1 0,26" fill="none" stroke="#c07a12" stroke-width="2"/>'
            f'<path d="M{R+102},{T+21} a10,10 0 0 0 0,16 M{R+96},{T+16} a17,17 0 0 0 0,26" fill="none" stroke="#c07a12" stroke-width="2"/>\n')
    out += text(R + 55, T + 125, 'UHF/VHF or HF radio', 13)
    out += starlink_line(R + 55, T + 143, 13) + starlink_dish(R + 140, T + 71, False)
    return out, bl, by


def starlink_dish(cx, cy, label=True):
    """A small Starlink dish on a short mast; (cx, cy) is the dish centre."""
    out = (f'<line x1="{cx}" y1="{cy+4}" x2="{cx}" y2="{cy+22}" stroke="#555" stroke-width="2.5"/>'
           f'<line x1="{cx-9}" y1="{cy+22}" x2="{cx+9}" y2="{cy+22}" stroke="#555" stroke-width="2.5"/>'
           f'<rect x="{cx-16}" y="{cy-8}" width="32" height="15" rx="2" fill="#f4f4f4" stroke="#555" stroke-width="2" transform="rotate(-25 {cx} {cy})"/>\n')
    if label:
        out += text(cx, cy + 36, 'Starlink', 11, 'normal', '#555')
    return out


def starlink_line(cx, y, size=14):
    """Plain second line under a radio label."""
    return text(cx, y, 'or Telnet via Starlink', size, 'normal', '#333')

def divider(D, y0=96, y1=660):
    return (f'<line x1="{D}" y1="{y0}" x2="{D}" y2="{y1}" stroke="#8a8d91" stroke-width="2.5" stroke-dasharray="10 8"/>\n'
            + text(D - 14, y0 + 16, 'ON SITE', 14, 'bold', '#666', 'end') + text(D + 14, y0 + 16, 'OFF SITE', 14, 'bold', '#666', 'start'))


def dashed(d, arrow_to=None):
    out = f'<path d="{d}" fill="none" stroke="{ORANGE_D}" stroke-width="2.5" stroke-dasharray="7 6"/>\n'
    if arrow_to:
        x, y = arrow_to
        out += f'<path d="M{x-16},{y-8} L{x},{y} L{x-16},{y+8} Z" fill="{ORANGE_D}"/>\n'
    return out


def cable(d, color='#666', w=4):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>\n'
