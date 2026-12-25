#!/usr/bin/env python3
"""Build the project website and its "Try it" demo into website/dist/ (6 Nov 2026).

    python3 website/build.py            (from the repo top; about half a minute)

  * website/src/*.html   the website's pages; {{HEADER}}, {{FOOTER}} and {{UPDATED}} are filled in here
  * website/src/style.css, site.js
  * dist/demo/           the station's real public pages, saved as plain files (see website/demo-src/demo.js):
      simple/  messaging only: the kit front page, the public message form and the served agency forms
      full/    the full station: front page, Shelter information, games, clock, tools, translator...
      forms/   the message pages, rendered from the real templates by winlink_forms/tools/demo_pages.py
The demo uses only sample names (Sample Community Shelter, N0CALL); nothing in it sends or saves anything.
Rebuild it at each weekly update to stable so it always matches the real station.
"""
import datetime
import os
import re
import shutil
import subprocess
import sys

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(TOP, 'website')
DIST = os.path.join(WEB, 'dist')
DEMO = os.path.join(DIST, 'demo')
TITLE = 'Sample Community Shelter'
INJECT = '<link rel="stylesheet" href="{r}demo.css"><script src="{r}demo.js"></script>\n'


def inject(html, rel):
    tag = INJECT.format(r=rel)
    return html.replace('</head>', tag + '</head>', 1) if '</head>' in html else tag + html


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def kit_front(full):
    html = open(os.path.join(TOP, 'setup', 'kit-front.html'), encoding='utf-8').read()
    html = re.sub(r'<!--(?! AGENCY| /AGENCY| WELFARE| /WELFARE).*?-->\s*', '', html, flags=re.S)
    html = html.replace('SITE_TITLE', TITLE)
    if full:
        # a station with a Shelter Feed shows the feed, not the one-line descriptions
        html = re.sub(r'\s*<p class="st-lead">.*?</p>', '', html, flags=re.S)
        # The full station's home page, as the home station shows it: everything in the left menu, and the middle is
        # the Current Event page (the Shelter Feed), newest post first.
        html = html.replace('<a href="/forms/send">Send a message now</a>',
                            '<a href="./" aria-current="page">Current event</a>\n    <a href="/forms/send">Send a message now</a>\n'
                            '    <a href="/info/">Information resources</a>\n    <a href="/info/noaa/">Weather radio</a>\n'
                            '    <a href="plan.html">Communication plan</a>')
        feed = ('<p>In the event of an emergency, the latest information available will be added here.</p>\n'
                '    <h1>Current Event - Sample Storm</h1>\n'
                '    <div class="st-post"><time>07NOV26 1740</time> Meals: breakfast 7&ndash;9, lunch 12&ndash;1:30, dinner 5:30&ndash;7 '
                'in the main hall. Water and coffee all day by the front desk. <i>(sample post)</i></div>\n'
                '    <div class="st-post"><time>07NOV26 1015</time> A nurse is at the first aid table 10&ndash;4 for prescriptions '
                'left at home. <i>(sample post)</i></div>\n'
                '    <footer class="st-foot">')
        html = html.replace('<footer class="st-foot">', feed, 1)
    return html


def plan_page():
    """The Communication plan, its own page from the menu (as on the home station), not part of the home page."""
    html = kit_front(True)
    html = html.replace('<a href="./" aria-current="page">Current event</a>', '<a href="./">Current event</a>')
    html = html.replace('<a href="plan.html">Communication plan</a>', '<a href="plan.html" aria-current="page">Communication plan</a>')
    s, e = html.index('<p>In the event of an emergency'), html.index('<footer class="st-foot">')
    plan = ('<h1>Communication plan</h1>\n'
            '    <p>Who is on the air today, on which frequencies, and when the radio operator checks in with the county. '
            '<i>(On a real station the operators keep this page up to date from the Manager.)</i></p>\n    ')
    return html[:s] + plan + html[e:]


def build_demo():
    if os.path.isdir(DEMO):
        shutil.rmtree(DEMO)
    os.makedirs(DEMO)
    subprocess.run([sys.executable, os.path.join('tools', 'demo_pages.py'), DEMO], cwd=os.path.join(TOP, 'winlink_forms'), check=True)
    for n in ('demo.js', 'demo.css'):
        shutil.copy(os.path.join(WEB, 'demo-src', n), os.path.join(DEMO, n))
    # the shared look lives with the information pages (full/info/look/); both front pages use it
    write(os.path.join(DEMO, 'simple', 'index.html'), inject(kit_front(False).replace('/info/look/', '../full/info/look/'), '../'))
    write(os.path.join(DEMO, 'full', 'index.html'), inject(kit_front(True).replace('/info/look/', 'info/look/'), '../'))
    write(os.path.join(DEMO, 'full', 'plan.html'), inject(plan_page().replace('/info/look/', 'info/look/'), '../'))
    write(os.path.join(DEMO, 'index.html'), '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=../try.html">'
          '<title>Try it</title><a href="../try.html">Choose a demo</a>')
    # The information pages, games and tools, as they are on the station.
    src = os.path.join(TOP, 'site', 'info')
    out = os.path.join(DEMO, 'full', 'info')
    # A Dark Room's sound files and translations stay out of the web demo (too many files to publish; the game runs without them).
    shutil.copytree(src, out, ignore=shutil.ignore_patterns('*.map', '__pycache__', 'status.json', '*.flac', 'lang', '*.mo', '*.eot'))
    os.makedirs(os.path.join(out, 'time'), exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    write(os.path.join(out, 'time', 'status.json'), '{"ok": true, "source": "demo", "at": "%s"}\n' % now)
    # SVG fonts must not carry a DOCTYPE line (the publisher refuses XML with DTDs); browsers don't need it.
    for root, _, files in os.walk(out):
        for name in files:
            if name.endswith('.svg'):
                p = os.path.join(root, name)
                t = open(p, encoding='utf-8', errors='replace').read()
                if '<!DOCTYPE' in t:
                    write(p, re.sub(r'<!DOCTYPE[^>]*>', '', t, count=1))
    # Text files must be UTF-8 for the publisher (one puzzle licence file is Latin-1).
    for root, _, files in os.walk(out):
        for name in files:
            if name.endswith(('.txt', '.md', '.css', '.js', '.json', '.svg', '.html')):
                p = os.path.join(root, name)
                raw = open(p, 'rb').read()
                try:
                    raw.decode('utf-8')
                except UnicodeDecodeError:
                    open(p, 'wb').write(raw.decode('latin-1').encode('utf-8'))
    n = 0
    for root, _, files in os.walk(out):
        for name in files:
            if not name.endswith('.html'):
                continue
            path = os.path.join(root, name)
            depth = os.path.relpath(path, DEMO).count(os.sep)          # full/info/x.html -> 2
            rel = '../' * depth
            html = open(path, encoding='utf-8', errors='replace').read()
            info_rel = '../' * (depth - 2) if depth > 2 else './'
            html = re.sub(r'(src|href)="/info/js/', lambda m: '%s="%sjs/' % (m.group(1), info_rel), html)
            html = re.sub(r'(<link[^>]+href=")/info/', lambda m: m.group(1) + info_rel, html)
            write(path, inject(html, rel))
            n += 1
    print('demo: %d information pages' % n)


def build_site():
    srcdir = os.path.join(WEB, 'src')
    header = open(os.path.join(srcdir, '_header.html'), encoding='utf-8').read()
    footer = open(os.path.join(srcdir, '_footer.html'), encoding='utf-8').read()
    updated = datetime.date.today().strftime('%-d %b %Y')
    for name in os.listdir(srcdir):
        p = os.path.join(srcdir, name)
        if name.startswith('_') or os.path.isdir(p):
            continue
        if name.endswith('.html'):
            html = open(p, encoding='utf-8').read()
            here = name[:-5]
            h = header.replace('aria-current-%s' % here, 'aria-current="page"')
            h = re.sub(r'aria-current-[a-z-]+', '', h)
            html = html.replace('{{HEADER}}', h).replace('{{FOOTER}}', footer).replace('{{UPDATED}}', updated)
            write(os.path.join(DIST, name), html)
        else:
            shutil.copy(p, os.path.join(DIST, name))
    print('site: built into %s' % DIST)


if __name__ == '__main__':
    os.makedirs(DIST, exist_ok=True)
    build_demo()
    build_site()
