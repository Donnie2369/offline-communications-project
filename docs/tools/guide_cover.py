"""The cover page for the guides (2026-10-28: "a civil defense theme cover page ... fitting for my project").

Styled after the mid-century civil defense posters (navy, signal red and poster paper, heavy condensed
lettering), with the website's own badge (the civil defense "CD" circle and triangle from the site logo, redrawn
sharp; the owner, 28 Oct) inside a ring.  The page says it is not an official government publication.

The lettering is Oswald (SIL Open Font License, docs/tools/fonts/OFL-Oswald.txt), built into the page so the
cover looks the same with no internet, in the Manager's own copy too.
"""
import base64
import html
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(HERE, 'cover-settings.json')


def settings():
    with open(SETTINGS, encoding='utf-8') as f:
        return json.load(f)


def _font(name):
    with open(os.path.join(HERE, 'fonts', name), 'rb') as f:
        return base64.b64encode(f.read()).decode()


EMBLEM = """<svg class="cv-emblem" viewBox="0 0 240 240" role="img" aria-label="Emblem: the civil defense CD badge from the website, inside a ring">
  <defs><path id="cvTop" d="M30,120 A90,90 0 0,1 210,120"/><path id="cvBottom" d="M20,120 A100,100 0 0,0 220,120"/></defs>
  <circle cx="120" cy="120" r="116" style="fill:var(--cv-ink)"/>
  <circle cx="120" cy="120" r="104" fill="none" style="stroke:var(--cv-cream)" stroke-width="3"/>
  <circle cx="120" cy="120" r="70" style="fill:var(--cv-cream)"/>
  <!-- the website's own badge (site logo), redrawn sharp: blue circle, white triangle, red CD -->
  <circle cx="120" cy="120" r="65" fill="#003080"/>
  <path d="M120,59 L172,149 L68,149 Z" fill="#ffffff"/>
  <circle cx="120" cy="121" r="22" fill="none" stroke="#c8000c" stroke-width="9.5"/>
  <clipPath id="cvCD"><circle cx="120" cy="121" r="26.75"/></clipPath>
  <rect x="115" y="93" width="4.6" height="56" fill="#ffffff"/>
  <rect x="119.6" y="93" width="9" height="56" fill="#c8000c" clip-path="url(#cvCD)"/>
  <text text-anchor="middle" font-family="CvOswald, Impact, 'Arial Narrow', sans-serif" font-weight="700" font-size="13.5" letter-spacing="1.3" style="fill:var(--cv-cream)">
    <textPath href="#cvTop" startOffset="50%%" text-anchor="middle" data-cv="ring_top">%(ring_top)s</textPath>
  </text>
  <text text-anchor="middle" font-family="CvOswald, Impact, 'Arial Narrow', sans-serif" font-weight="700" font-size="13.5" letter-spacing="1.3" style="fill:var(--cv-cream)">
    <textPath href="#cvBottom" startOffset="50%%" text-anchor="middle" data-cv="ring_bottom">%(ring_bottom)s</textPath>
  </text>
  <g font-family="CvOswald, Impact, sans-serif" font-size="12" style="fill:var(--cv-cream)" text-anchor="middle">
    <text x="27" y="124">★</text><text x="213" y="124">★</text>
  </g>
</svg>"""


def cover_html(kind, version_line, editable=False):
    """kind: "User Guide" and so on; editable: the Cover Editor page (words can be typed on the cover)."""
    st = settings()
    e = lambda k: html.escape(st[k])
    ed = ' contenteditable="true" spellcheck="true"' if editable else ''
    css = """
@font-face{font-family:CvOswald;font-weight:700;src:url(data:font/woff2;base64,FONT700) format("woff2")}
@font-face{font-family:CvOswald;font-weight:500;src:url(data:font/woff2;base64,FONT500) format("woff2")}
/* The cover is one deliberate look (poster paper, navy and signal red) in light and dark alike. */
.cover{--cv-paper:%(paper)s;--cv-ink:%(ink)s;--cv-red:%(red)s;--cv-cream:%(cream)s;
  max-width:60rem;margin:0 auto 2.5rem;background:var(--cv-paper);color:var(--cv-ink);border:3px solid var(--cv-ink);
  box-shadow:0 0 0 6px var(--cv-paper),0 0 0 9px var(--cv-ink);position:relative;overflow:hidden;
  background-image:radial-gradient(color-mix(in srgb,var(--cv-ink) 9%%,transparent) 1px,transparent 1.3px);background-size:6px 6px}
.cover *{box-sizing:border-box}
.cv-band{background:var(--cv-red);color:var(--cv-cream);font:500 .95rem/1 CvOswald,Impact,'Arial Narrow',sans-serif;
  letter-spacing:.32em;text-transform:uppercase;text-align:center;padding:.75rem 1rem;border-bottom:3px solid var(--cv-ink)}
.cv-body{display:grid;justify-items:center;gap:1.1rem;padding:2.2rem 1.25rem 1.6rem;text-align:center}
.cv-emblem{width:min(240px,62vw);height:auto;filter:drop-shadow(3px 4px 0 color-mix(in srgb,var(--cv-ink) 18%%,transparent))}
.cv-title{font:700 clamp(2.6rem,9vw,5.2rem)/.92 CvOswald,Impact,'Arial Narrow',sans-serif;letter-spacing:.04em;
  text-transform:uppercase;margin:.4rem 0 0;color:var(--cv-ink);border:0;padding:0;text-wrap:balance}
.cv-title span{display:block}.cv-title .cv-t2{color:var(--cv-red)}
.cv-kind{display:inline-block;background:var(--cv-ink);color:var(--cv-cream);font:700 clamp(1.2rem,4vw,1.8rem)/1 CvOswald,Impact,sans-serif;
  letter-spacing:.38em;text-transform:uppercase;padding:.6rem 1.1rem .6rem 1.5rem;transform:rotate(-1.5deg)}
.cv-three{display:flex;flex-wrap:wrap;justify-content:center;gap:.5rem 1.4rem;margin:.6rem 0 0;padding:0;list-style:none;
  font:500 1rem/1.2 CvOswald,Impact,'Arial Narrow',sans-serif;letter-spacing:.14em;text-transform:uppercase}
.cv-three li{display:flex;align-items:center;gap:.5rem}
.cv-three li::before{content:"";width:.6rem;height:.6rem;background:var(--cv-red);transform:rotate(45deg)}
.cv-tag{font:italic 600 1.15rem/1.4 Georgia,'Times New Roman',serif;margin:0;max-width:34ch}
.cv-foot{border-top:3px double var(--cv-ink);margin:0 1.25rem;padding:1rem 0 1.2rem;display:grid;gap:.25rem;text-align:center;
  font:500 .8rem/1.45 CvOswald,'Arial Narrow',sans-serif;letter-spacing:.12em;text-transform:uppercase}
.cv-foot .cv-small{font:400 .78rem/1.4 system-ui,sans-serif;letter-spacing:0;text-transform:none;opacity:.8}
@media (max-width:520px){.cv-band{letter-spacing:.18em;font-size:.8rem}}
""" % dict(st['colors'])
    css = css.replace('FONT700', _font('oswald-latin-700-normal.woff2')).replace('FONT500', _font('oswald-latin-500-normal.woff2'))
    return """<style>%(css)s</style>
<section class="cover" aria-label="Cover">
  <div class="cv-band" data-cv="band"%(ed)s>%(band)s</div>
  <div class="cv-body">
    %(emblem)s
    <h1 class="cv-title"><span class="cv-t1" data-cv="title_1"%(ed)s>%(title_1)s</span> <span class="cv-t2" data-cv="title_2"%(ed)s>%(title_2)s</span></h1>
    <div class="cv-kind" data-cv="kind"%(ed)s>%(kind)s</div>
    <ul class="cv-three">%(three)s</ul>
    <p class="cv-tag" data-cv="tagline"%(ed)s>%(tagline)s</p>
  </div>
  <div class="cv-foot">
    <div data-cv="foot"%(ed)s>%(foot)s</div>
    <div class="cv-small">%(version)s</div>
    <div class="cv-small">A volunteer amateur radio project. Not an official government publication.</div>
  </div>
</section>""" % dict(css=css, emblem=EMBLEM % dict(ring_top=e('ring_top'), ring_bottom=e('ring_bottom')), ed=ed,
                     band=e('band'), title_1=e('title_1'), title_2=e('title_2'), kind=html.escape(kind),
                     three=''.join('<li data-cv="three"%s>%s</li>' % (ed, html.escape(x)) for x in st['three']),
                     tagline=e('tagline'), foot=e('foot'), version=version_line)
