#!/usr/bin/env python3
"""The article drawing (23 Nov 2026): the shelter server with Wi-Fi, a Message Transfer USB stick and the Message
Manager's laptop, drawn to be read on a letter-size portrait page (large type; the article text has the details).

    python3 gen_article.py          writes svg/article-shelter-server.svg
"""
import os

W, H = 1000, 860
BLUE, DBLUE, ORANGE, DORANGE, GREEN, GREY = '#2b5fa8', '#1d3f73', '#e07b00', '#a85a00', '#1e5a31', '#444'
CABLE = '#2a7fd4'
o = []
a = o.append

a('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
  'font-family="Arial, Helvetica, sans-serif">' % (W, H, W, H))
a('<rect width="%d" height="%d" fill="#ffffff"/>' % (W, H))
a('<text x="500" y="62" text-anchor="middle" font-size="46" font-weight="bold" fill="#1a1a1a">Shelter Server</text>')

# --- the server --------------------------------------------------------------------------------------------
a('<rect x="70" y="110" width="360" height="180" rx="18" fill="#e8f0fb" stroke="%s" stroke-width="4"/>' % BLUE)
a('<text x="250" y="190" text-anchor="middle" font-size="44" font-weight="bold" fill="%s">SERVER</text>' % DBLUE)
a('<text x="250" y="238" text-anchor="middle" font-size="28" fill="%s">Forms and Messages</text>' % DBLUE)

# --- the Message Transfer USB Stick, and the arrow to the radio operator ----------------------------------
a('<rect x="430" y="186" width="14" height="12" rx="1.5" fill="#d7dade" stroke="#8a8d91" stroke-width="1.5"/>')
a('<rect x="444" y="180" width="46" height="24" rx="4" fill="%s" stroke="%s" stroke-width="1.6"/>' % (ORANGE, DORANGE))
a('<rect x="465" y="187" width="17" height="10" rx="1.5" fill="#ffd08a"/>')
a('<text x="620" y="134" text-anchor="middle" font-size="26" font-weight="bold" fill="%s">Message Transfer</text>' % DORANGE)
a('<text x="620" y="166" text-anchor="middle" font-size="26" font-weight="bold" fill="%s">USB Stick</text>' % DORANGE)
a('<path d="M500,192 L752,192" fill="none" stroke="%s" stroke-width="4" stroke-dasharray="12 9"/>' % DORANGE)
a('<path d="M748,180 L772,192 L748,204 Z" fill="%s"/>' % DORANGE)

# radio operator: a person at a radio with an antenna
a('<g stroke="%s" stroke-width="4" stroke-linecap="round" fill="none">' % GREY)
a('<circle cx="812" cy="140" r="16" fill="#f2d6b3"/>')
a('<line x1="812" y1="156" x2="812" y2="216"/>')                       # body
a('<line x1="812" y1="216" x2="798" y2="262"/><line x1="812" y1="216" x2="828" y2="262"/>')   # legs
a('<line x1="812" y1="172" x2="846" y2="196"/><line x1="812" y1="172" x2="790" y2="200"/>')   # arms
a('</g>')
a('<rect x="846" y="182" width="92" height="50" rx="6" fill="#3a3a3a" stroke="#1a1a1a" stroke-width="2"/>')
a('<rect x="855" y="191" width="50" height="20" rx="2" fill="#bfe8ff"/>')
a('<circle cx="922" cy="206" r="10" fill="#666" stroke="#222" stroke-width="1.5"/>')
a('<line x1="928" y1="182" x2="950" y2="110" stroke="#333" stroke-width="4"/>')
a('<path d="M958,112 a12,12 0 0 1 0,20 M966,106 a20,20 0 0 1 0,32" fill="none" stroke="#c07a12" stroke-width="3"/>')
a('<text x="860" y="306" text-anchor="middle" font-size="26" font-weight="bold" fill="%s">Radio Operator,</text>' % DBLUE)
a('<text x="860" y="338" text-anchor="middle" font-size="26" font-weight="bold" fill="%s">Remote or Local</text>' % DBLUE)

# --- Wi-Fi access point, cabled to the server --------------------------------------------------------------
a('<line x1="200" y1="290" x2="200" y2="380" stroke="#666" stroke-width="5"/>')
a('<rect x="40" y="380" width="320" height="76" rx="14" fill="#f3f3f3" stroke="#666" stroke-width="3"/>')
a('<text x="200" y="414" text-anchor="middle" font-size="25" font-weight="bold" fill="#333">Wi-Fi Access Point</text>')
a('<text x="200" y="444" text-anchor="middle" font-size="25" font-weight="bold" fill="#333">(WAP)</text>')
for r, op in ((40, 1.0), (75, 0.75), (110, 0.5)):
    a('<path d="M%.1f,%.1f A%d,%d 0 0 1 %.1f,%.1f" fill="none" stroke="#c07a12" stroke-width="5" opacity="%.2f"/>'
      % (200 + r * 0.906, 456 + r * 0.423, r, r, 200 - r * 0.906, 456 + r * 0.423, op))

# --- Cat5 cable to the Message Manager's laptop ------------------------------------------------------------
a('<rect x="372" y="282" width="18" height="15" rx="2" fill="#bfe0ff" stroke="%s" stroke-width="2.5"/>' % CABLE)
a('<path d="M381,297 L381,330 Q381,342 393,342 L478,342 Q490,342 490,354 L490,628 Q490,640 502,640 L560,640" '
  'fill="none" stroke="%s" stroke-width="7" stroke-linecap="round"/>' % CABLE)
a('<text x="476" y="500" text-anchor="end" font-size="28" font-weight="bold" fill="%s">Cat5</text>' % CABLE)
a('<text x="476" y="532" text-anchor="end" font-size="28" font-weight="bold" fill="%s">Cable</text>' % CABLE)

# laptop (same drawing as the guide's, larger; the screen shows only its heading)
a('<g transform="translate(520,330) scale(1.15)">')
a('<rect x="55" y="98" width="260" height="186" rx="10" fill="#2b2b2b"/>')
a('<rect x="64" y="107" width="242" height="168" rx="2" fill="#ffffff"/>')
a('<rect x="64" y="107" width="242" height="34" fill="#2e7d46"/>')
a('<text x="185" y="131" text-anchor="middle" font-size="19" font-weight="bold" fill="#ffffff">MANAGER PAGE</text>')
for i, w in enumerate((190, 160, 175, 120)):
    a('<rect x="80" y="%d" width="%d" height="9" rx="4" fill="#cfd4da"/>' % (160 + i * 26, w))
a('<path d="M45,285 L325,285 L345,305 L25,305 Z" fill="#c9cbce" stroke="#8a8d91" stroke-width="1.5"/>')
a('<path d="M25,305 L345,305 L343,311 Q342,313 338,313 L32,313 Q28,313 27,311 Z" fill="#9ea1a5"/>')
a('<g fill="#7d8085"><rect x="62" y="288" width="246" height="3.5" rx="1"/><rect x="57" y="293.5" width="256" height="3.5" rx="1"/></g>')
a('<rect x="150" y="299" width="70" height="5" rx="1.5" fill="#b3b6ba" stroke="#8a8d91" stroke-width="1"/>')
a('</g>')
a('<text x="733" y="738" text-anchor="middle" font-size="28" font-weight="bold" fill="%s">Message Manager\'s Laptop</text>' % GREEN)

# --- evacuees on their smartphones -------------------------------------------------------------------------
def person(x, y, s=1.8):
    a('<g transform="translate(%.1f,%.1f) scale(%.2f)">' % (x, y, s))
    a('<g stroke="#444" stroke-width="2.2" stroke-linecap="round" fill="none"><circle cx="0" cy="0" r="6" fill="#f2d6b3"/>'
      '<line x1="0" y1="6" x2="0" y2="25"/><line x1="0" y1="25" x2="-6" y2="38"/><line x1="0" y1="25" x2="6" y2="38"/>'
      '<line x1="0" y1="11" x2="-8" y2="21"/><polyline points="0,11 9,8 6,0"/></g>'
      '<rect x="3.5" y="-8" width="5" height="10" rx="1" fill="#1d3f73"/>')
    a('</g>')


for i in range(5):
    person(70 + i * 88, 600)
for i in range(4):
    person(114 + i * 88, 708)
a('<text x="250" y="830" text-anchor="middle" font-size="28" font-weight="bold" fill="#8a540a">Evacuees on their Smartphones</text>')
a('<text x="985" y="848" text-anchor="end" font-size="15" font-weight="bold" fill="#8a8d91">KJ6TTN</text>')
a('</svg>')

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'svg', 'article-shelter-server.svg')
open(out, 'w').write('\n'.join(o) + '\n')
print(out)
