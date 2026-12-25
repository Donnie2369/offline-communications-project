import sys
import os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from kit import *

# Boot stick page, layout B: a numbered left-to-right story on one floor line.
import re, random
W, H = 1440, 860
F = 470            # the floor everything stands on
D = 990            # ON SITE / OFF SITE line
b = []


def step(x0, n, label, col):
    return (f'<circle cx="{x0}" cy="150" r="16" fill="{col}"/>' + text(x0, 156, str(n), 17, 'bold', '#fff')
            + text(x0 + 26, 157, label, 19, 'bold', col, 'start') + '\n')


def arrow(x1, x2, y):
    return (f'<path d="M{x1},{y} L{x2-14},{y}" stroke="#9aa0a6" stroke-width="4" fill="none"/>'
            f'<path d="M{x2-16},{y-10} L{x2},{y} L{x2-16},{y+10} Z" fill="#9aa0a6"/>\n')


def card(x, y, w, h):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#f6f7f8" stroke="#d5d8dc" stroke-width="1.5"/>\n'


b.append(f'<line x1="30" y1="{F+1}" x2="{W-30}" y2="{F+1}" stroke="#d0d3d6" stroke-width="2"/>\n')
b.append(f'<line x1="{D}" y1="178" x2="{D}" y2="{H-50}" stroke="#8a8d91" stroke-width="2.5" stroke-dasharray="10 8"/>\n')
b.append(text(D - 12, 196, 'ON SITE', 13, 'bold', '#666', 'end') + text(D + 12, 196, 'OFF SITE', 13, 'bold', '#666', 'start'))

b.append(step(46, 1, 'In storage', ORANGE_D))
b.append(step(330, 2, 'Any laptop becomes a kiosk', GREEN))
b.append(step(790, 3, 'Carried by hand', GREEN))
b.append(step(1030, 4, 'Sent by radio or Starlink', BLUE))

# 1. bag of boot sticks on a storage shelf
bx, bw = 40, 200
by_ = F - 112
b.append(f'<rect x="{bx}" y="{by_}" width="{bw}" height="112" rx="14" fill="#dceefb" fill-opacity="0.8" stroke="#7fa7c9" stroke-width="2"/>'
         f'<rect x="{bx}" y="{by_}" width="{bw}" height="11" rx="5" fill="#4d7fb3"/><rect x="{bx}" y="{by_+13}" width="{bw}" height="3" fill="#c62828"/>\n')
random.seed(7)
for i in range(9):
    x0 = bx + 16 + (i % 5) * 34 + random.randint(-5, 5); y0 = by_ + 28 + (i // 5) * 36 + random.randint(-4, 4); a_ = random.randint(-35, 35)
    b.append(f'<g transform="rotate({a_} {x0+13} {y0+7})"><rect x="{x0}" y="{y0}" width="26" height="14" rx="3" fill="{ORANGE}" stroke="{ORANGE_D}" stroke-width="1.2"/>'
             f'<rect x="{x0+26}" y="{y0+3}" width="8" height="8" rx="1" fill="#d7dade" stroke="#8a8d91" stroke-width="1"/></g>\n')
b.append(text(bx + bw / 2, by_ + 102, 'BOOT STICKS', 13, 'bold', '#2b5f8f'))
b.append(arrow(255, 300, F - 56))

# 2. kiosk at the shelter: table, laptop with both sticks, people in line
S = 1.3
tx, ty = 312 - 128 * S, F - 728 * S
g = []
g.append('<rect x="330" y="678" width="170" height="7" rx="2" fill="#a9784f" stroke="#7d5535" stroke-width="1.5"/>'
         '<rect x="338" y="685" width="6" height="43" fill="#8b6340"/><rect x="486" y="685" width="6" height="43" fill="#8b6340"/>\n')
sl2, a2, c2, d2 = laptop(395, 728 - 50 - 66, 0.3, 'SEND A MESSAGE', '#2e7d46', [], buttons=True)
g.append(sl2)
g.append(f'<rect x="{a2-11}" y="{d2-3}" width="11" height="6" rx="1.5" fill="{ORANGE}" stroke="{ORANGE_D}" stroke-width="0.8"/>\n')
g.append(f'<rect x="{c2}" y="{d2-3}" width="11" height="6" rx="1.5" fill="{ORANGE}" stroke="{ORANGE_D}" stroke-width="0.8"/>\n')
g.append('<rect x="262" y="694" width="40" height="6" rx="2" fill="#6b6f74"/><rect x="262" y="654" width="6" height="46" rx="2" fill="#6b6f74"/>'
         '<line x1="266" y1="700" x2="266" y2="728" stroke="#6b6f74" stroke-width="4"/><line x1="298" y1="700" x2="298" y2="728" stroke="#6b6f74" stroke-width="4"/>\n')
g.append('<g stroke="#444" stroke-width="3" stroke-linecap="round" fill="none"><circle cx="286" cy="636" r="11" fill="#f2d6b3"/>'
         '<line x1="286" y1="647" x2="284" y2="690"/><line x1="284" y1="690" x2="318" y2="690"/><line x1="318" y1="690" x2="320" y2="728"/>'
         '<line x1="285" y1="658" x2="318" y2="672"/><line x1="318" y1="672" x2="352" y2="670"/></g>\n')
for x in (200, 140):
    g.append(walker(x, 728))
b.append(f'<g transform="translate({tx:.1f},{ty:.1f}) scale({S})">' + ''.join(g) + '</g>\n')
lsx, rsx, ssy = tx + (a2 - 6) * S, tx + (c2 + 6) * S, ty + d2 * S
b.append(f'<path d="M{lsx:.0f},{ssy-6:.0f} L{lsx-25:.0f},{ssy-110:.0f}" stroke="{ORANGE_D}" stroke-width="1.8" fill="none"/>'
         + text(lsx - 29, ssy - 132, 'Boot stick', 15, 'bold', ORANGE_D, 'end') + text(lsx - 29, ssy - 114, 'stays in', 13, 'normal', ORANGE_D, 'end'))
b.append(f'<path d="M{rsx:.0f},{ssy-6:.0f} L{rsx+25:.0f},{ssy-110:.0f}" stroke="{ORANGE_D}" stroke-width="1.8" fill="none"/>'
         + text(rsx + 29, ssy - 132, 'Message Transfer stick', 15, 'bold', ORANGE_D, 'start') + text(rsx + 29, ssy - 114, 'pull when it says OK to pull', 13, 'normal', ORANGE_D, 'start'))
b.append(arrow(805, 840, F - 40))

# 3. message handler, then across the line
b.append(f'<g transform="translate({880 - 880*1.1:.1f},{F - F*1.1:.1f}) scale(1.1)">' + person(880, F, big=True) + '</g>\n')
b.append(dashed(f'M945,{F-78} L1035,{F-78}', arrow_to=(1038, F - 78)))

# 4. off-site station on a desk (labels go in the card below)
SS = 1.05
probe, pbl, pby = offsite_station(0, 0)
st, sl, sy = offsite_station(0, 0)
st = re.sub(r'<text[^>]*>(Designated off-site Winlink station|UHF/VHF or HF radio|or Telnet via Starlink)</text>', '', st)
ox, oy = 1048, (F - 52) - pby * SS
b.append(f'<g transform="translate({ox},{oy:.1f}) scale({SS})">' + st + '</g>\n')

# cards
cy, ch = F + 50, 290
b.append(card(30, cy, 220, ch))
b.append(text(140, cy + 32, 'Pre-made boot sticks', 16, 'bold', ORANGE_D))
for k, ln in enumerate(['Kept ready for the', 'next emergency.', '', 'The club or group', 'decides how many,', 'based on shelter size', 'and number of shelters.']):
    b.append(text(140, cy + 62 + k * 22, ln, 14, 'normal', '#333'))

b.append(card(275, cy, 525, ch))
b.append(text(537, cy + 32, 'At the shelter', 16, 'bold', GREEN))
b.append(stick(300, cy + 66) + text(358, cy + 64, 'Boot stick: stays in. Starts any laptop that can', 14, 'normal', '#333', 'start')
         + text(358, cy + 83, 'start from USB and keeps a copy of every message.', 14, 'normal', '#333', 'start'))
b.append(stick(300, cy + 122) + text(358, cy + 120, 'Message Transfer stick: pull it when the laptop', 14, 'normal', '#333', 'start')
         + text(358, cy + 139, 'says OK to pull.', 14, 'normal', '#333', 'start'))
b.append(text(537, cy + 176, 'Evacuees or served agencies take turns:', 15, 'bold', '#8a540a'))
b.append(text(537, cy + 195, 'fill out a form, press Send.', 15, 'bold', '#8a540a'))
b.append(text(537, cy + 224, 'No server, no network needed.', 14, 'normal', '#333'))
b.append(text(537, cy + 252, 'Set up as many boot stick laptops as the', 14, 'normal', '#333'))
b.append(text(537, cy + 271, 'shelter needs: one stick each.', 14, 'normal', '#333'))

b.append(card(820, cy, 150, ch))
b.append(text(895, cy + 32, 'Message', 16, 'bold', GREEN) + text(895, cy + 51, 'handler', 16, 'bold', GREEN))
for k, ln in enumerate(['Carries the', 'Message Transfer', 'stick to the', 'off-site station.']):
    b.append(text(895, cy + 82 + k * 22, ln, 14, 'normal', '#333'))

b.append(card(1010, cy, 400, ch))
b.append(text(1210, cy + 32, 'Designated off-site Winlink station', 16, 'bold', BLUE))
for k, ln in enumerate(['Winlink Express loads the messages', 'from the stick and sends them by:', '', 'UHF/VHF or HF radio,', 'or Telnet via Starlink.']):
    b.append(text(1210, cy + 62 + k * 22, ln, 14, 'normal', '#333'))

page = svg(W, H, 'Boot stick kiosk: no server',
           'Any laptop starts from a boot stick and becomes a message kiosk. A message handler carries the messages to an off-site Winlink station.', b)
open(os.path.join(HERE, 'svg', 'new-5b-boot-stick-layout-b.svg'), 'w').write(page)
print('ok')
