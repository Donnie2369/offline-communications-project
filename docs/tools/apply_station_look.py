#!/usr/bin/env python3
"""Put a plain information page into the one station look (6 Nov 2026).

    python3 docs/tools/apply_station_look.py site/info/index.html [more pages...]
    python3 docs/tools/apply_station_look.py --all          (every page listed in PAGES below)

Adds the shared stylesheet and menu script to <head>, the class "st-page" to <body>, and the menu + header around
the page's own content.  The menu is filled in the browser from the station (/forms/look/menu.json), so it always
shows only the parts this station has; the links written here are only the fallback.  The page's own colours are
mapped onto the station colours by station.css.  Run it again and nothing changes (the page is marked).
"""
import os
import re
import sys

TOP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MARK = '<!-- station-look -->'
# Pages that get the frame.  Left out on purpose: basic.html (the simple page for very old phones), the video
# player (full screen, opened from the Shelter Feed) and the games themselves (full screen).
PAGES = ['site/info/index.html', 'site/info/source/index.html', 'site/info/manuals/index.html',
         'site/info/entertainment/index.html', 'site/info/tools/index.html', 'site/info/clock/index.html',
         'site/info/map/index.html', 'site/info/noaa/index.html', 'site/info/translate/index.html',
         'site/info/games/credits.html', 'site/info/food/index.html']

HEAD = ('<link rel="icon" href="/info/look/favicon.png">\n<link rel="stylesheet" href="/info/look/station.css">\n'
        '<script src="/info/look/station.js"></script>\n')
BADGE = ('<svg viewBox="0 0 132 132" role="img" aria-label="Civil defense badge"><circle cx="66" cy="66" r="65" fill="#003080"/>'
         '<path d="M66,5 L118,95 L14,95 Z" fill="#ffffff"/><circle cx="66" cy="67" r="22" fill="none" stroke="#c8000c" '
         'stroke-width="9.5"/><clipPath id="stCD"><circle cx="66" cy="67" r="26.75"/></clipPath><rect x="61" y="39" '
         'width="4.6" height="56" fill="#ffffff"/><rect x="65.6" y="39" width="9" height="56" fill="#c8000c" '
         'clip-path="url(#stCD)"/></svg>')
OPEN = ('<div class="st-wrap">\n  <nav class="st-menu" aria-label="Menu" data-st-auto>\n    <h2>Menu</h2>\n'
        '    <a href="/info/">Information resources</a>\n    <a href="/forms/login">Staff sign-in</a>\n  </nav>\n'
        '  <main class="st-main"><div class="st-inner">\n'
        '    <button class="st-toggle" type="button" aria-label="Menu" aria-expanded="true"><svg viewBox="0 0 24 24" '
        'aria-hidden="true"><path d="M3 6h18M3 12h18M3 18h18" stroke="currentColor" stroke-width="2.4" '
        'stroke-linecap="round"/></svg></button>\n'
        '    <header class="st-header">\n      <a class="st-brand" href="/">' + BADGE + ' Communication Center</a>\n'
        '      <p class="st-site" data-st-title>Shelter information</p>\n    </header>\n')
CLOSE = ('    <footer class="st-foot"><a href="/info/source/">Source code and licence</a></footer>\n'
         '  </div></main>\n</div>\n')


def apply(text):
    if MARK in text:
        return text
    if '</head>' not in text or not re.search(r'<body[^>]*>', text) or '</body>' not in text:
        raise ValueError('no <head> or <body>')
    text = text.replace('</head>', HEAD + '</head>', 1)

    def body(m):
        tag = m.group(0)
        if 'class="' in tag:
            tag = tag.replace('class="', 'class="st-page ', 1)
        else:
            tag = tag[:-1] + ' class="st-page">'
        return tag + '\n' + MARK + '\n' + OPEN
    text = re.sub(r'<body[^>]*>', body, text, count=1)
    # "Shelter home" links: the menu and the badge do that now (the owner: nothing doubled).
    text = re.sub(r'\s*<a class="home" href="/">[^<]*</a>', '', text)
    i = text.rindex('</body>')
    return text[:i] + CLOSE + text[i:]


def main(args):
    paths = PAGES if args == ['--all'] else args
    for p in paths:
        full = p if os.path.isabs(p) else os.path.join(TOP, p)
        with open(full, encoding='utf-8') as f:
            old = f.read()
        new = apply(old)
        if new != old:
            with open(full, 'w', encoding='utf-8') as f:
                f.write(new)
            print('look applied: %s' % p)
        else:
            print('already in the look: %s' % p)


if __name__ == '__main__':
    main(sys.argv[1:] or ['--all'])
