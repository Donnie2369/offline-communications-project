#!/usr/bin/env python3
"""make-guide-page.py - turn a guide (docs/GUIDE.md, docs/INSTALL-UBUNTU.md) into one page that works offline (2026-10-28).

    python3 docs/tools/make-guide-page.py docs/GUIDE.md "Server User Guide" OUT.html
    python3 docs/tools/make-guide-page.py docs/GUIDE.md "Server User Guide" --folder winlink_forms/guide
    python3 docs/tools/make-guide-page.py docs/GUIDE.md "Server User Guide" --check winlink_forms/guide

--folder writes index.html with the pictures as files beside it (the copy the Manager serves, behind its
sign-in, from the "?" beside each card and the account menu).  --check says whether that copy still matches
the guide (exit 1 if not: run --folder again and commit).

The page has every picture inside it, and a clickable table of contents built from every heading:
a panel that stays beside the text on a wide screen, a list at the top on a phone, and a
"Back to contents" link after each part.  Needs the Python 'markdown' package (a few seconds).
"""
import base64
import html
import os
import re
import subprocess
import sys
import time

import markdown

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guide_cover  # noqa: E402


STYLE = """
:root{--bg:#fff;--fg:#1d2433;--mute:#5b6577;--line:#d9dee7;--code:#f3f5f8;--accent:#b4461f;--panel:#f7f8fa;--flash:#fff1b8}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#14171c;--fg:#e6e9ef;--mute:#a3abb9;--line:#333a45;--code:#1e232b;--accent:#f08a5d;--panel:#1a1e24;--flash:#4d4114;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#14171c;--fg:#e6e9ef;--mute:#a3abb9;--line:#333a45;--code:#1e232b;--accent:#f08a5d;--panel:#1a1e24;--flash:#4d4114;color-scheme:dark}
html{scroll-behavior:smooth}
body{background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;
  padding-block:1rem 2rem;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
.layout{max-width:78rem;margin:0 auto;display:grid;grid-template-columns:17rem minmax(0,1fr);gap:2rem;align-items:start}
@media (max-width:900px){.layout{grid-template-columns:minmax(0,1fr)}}
nav.toc{position:sticky;top:1rem;max-height:calc(100vh - 2rem);overflow-y:auto;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:.7rem .8rem;font-size:.92rem}
@media (max-width:900px){nav.toc{position:static;max-height:none}}
nav.toc h2{font-size:.8rem;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);margin:.2rem 0 .5rem;border:0;padding:0}
nav.toc ol{list-style:none;margin:0;padding:0}
nav.toc li{margin:.15rem 0}
nav.toc ol ol{padding-left:.9rem;font-size:.95em}
nav.toc a{color:var(--fg);text-decoration:none;display:block;padding:.15rem .3rem;border-radius:4px}
nav.toc a:hover,nav.toc a:focus-visible{background:var(--bg);color:var(--accent);outline:none}
main{min-width:0;max-width:60rem}
h1,h2,h3{line-height:1.25;scroll-margin-top:1rem;text-wrap:balance}h2{border-top:1px solid var(--line);padding-top:1rem;margin-top:2rem}
code,pre{background:var(--code);border-radius:4px;font-family:ui-monospace,Consolas,monospace;font-size:.92em}
code{padding:.1em .3em}pre{padding:.7rem;overflow-x:auto}pre code{padding:0}
table{border-collapse:collapse;width:100%;margin:.6rem 0;display:block;overflow-x:auto}
th,td{border:1px solid var(--line);padding:.35rem .5rem;text-align:left;vertical-align:top}
img{max-width:100%;height:auto;background:#fff;border:1px solid var(--line);border-radius:6px;margin:.4rem 0}
.pics{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:.6rem;margin:.3rem 0 1rem}.pics img{margin:0}.pics-title{font-weight:600;margin:.8rem 0 .2rem}
a{color:var(--accent)}.foot{color:var(--mute);font-size:.85em;margin-top:2rem}
.back{font-size:.85rem;margin:.8rem 0 0}.back a{color:var(--mute)}
h4,h5{scroll-margin-top:1rem}
.kj-flash{animation:kjflash 4s ease-out 1;border-radius:4px}
@keyframes kjflash{0%,45%{background:var(--flash);box-shadow:0 0 0 .35rem var(--flash)}100%{background:transparent;box-shadow:0 0 0 .35rem transparent}}
"""

# Opened at a part (the "?" beside a Manager card): that part lights up for a few seconds, from its heading to the
# next heading of the same level (22 Nov 2026).  Part of the page, so it works offline.
FLASH = ("<script>(function(){var T,on=[];function off(){on.forEach(function(e){e.classList.remove('kj-flash')});on=[]}"
         "function flash(){clearTimeout(T);off();var id;try{id=decodeURIComponent(location.hash.slice(1))}catch(e){return}"
         "var h=id&&document.getElementById(id);if(!h||!/^H[1-6]$/.test(h.tagName))return;var lv=+h.tagName[1];on=[h];"
         "for(var n=h.nextElementSibling;n&&!(/^H[1-6]$/.test(n.tagName)&&+n.tagName[1]<=lv)&&!n.classList.contains('back');"
         "n=n.nextElementSibling)on.push(n);void h.offsetWidth;on.forEach(function(e){e.classList.add('kj-flash')});T=setTimeout(off,4500)}"
         "window.addEventListener('hashchange',flash);if(document.readyState==='loading')"
         "document.addEventListener('DOMContentLoaded',flash);else flash()})();</script>")


def inline_images(page, base):
    def repl(m):
        src = m.group(2)
        path = os.path.normpath(os.path.join(base, src))
        if src.startswith(('http:', 'https:', 'data:')) or not os.path.isfile(path):
            return m.group(0)
        mime = 'image/svg+xml' if path.endswith('.svg') else 'image/png' if path.endswith('.png') else 'image/jpeg'
        with open(path, 'rb') as f:
            return '%sdata:%s;base64,%s%s' % (m.group(1), mime, base64.b64encode(f.read()).decode(), m.group(3))
    return re.sub(r'(<img[^>]*\bsrc=")([^"]+)(")', repl, page)


def github_lists(text):
    """GitHub shows a list right after a line of text, and nests lists indented by 2 spaces; Python's
    markdown needs a blank line first and 4 spaces.  Make the file read the same in both."""
    out, prev, fence = [], '', False
    for line in text.split('\n'):
        if line.startswith('```'):
            fence = not fence
        if not fence:
            m = re.match(r'^( +)([-*]|\d+\.) ', line)
            if m and len(m.group(1)) % 2 == 0 and len(m.group(1)) % 4 != 0:
                line = ' ' * (len(m.group(1)) * 2) + line.lstrip(' ')
            is_item = re.match(r'^\s*([-*]|\d+\.) ', line)
            prev_item = re.match(r'^\s*([-*]|\d+\.) ', prev) or prev.startswith('    ')
            if is_item and prev.strip() and not prev_item and not prev.startswith('|'):
                out.append('')
        out.append(line); prev = line
    return '\n'.join(out)


def list_code_blocks(text):
    """A copy-paste box inside a numbered step (an indented ``` block) as its own box (7 Nov 2026).

    The markdown package only makes boxes of ``` blocks at the left edge; inside a list it ran the command into
    the sentence.  The block becomes one <pre> line the list keeps, newlines written as &#10;."""
    import html as _html

    def box(m):
        indent = m.group(1)
        lines = [l[len(indent):] if l.startswith(indent) else l.lstrip() for l in m.group(2).split('\n')]
        body = _html.escape('\n'.join(lines)).replace('\n', '&#10;')
        return '%s<pre class="step-code"><code>%s</code></pre>' % (indent, body)
    return re.sub(r'(?ms)^( +)```[a-z]*\n(.*?)\n\1```[ ]*$', box, text)


def build(md_path, title, inline=True):
    text = list_code_blocks(github_lists(open(md_path, encoding='utf-8').read()))
    body = markdown.markdown(text, extensions=['tables', 'fenced_code', 'toc', 'sane_lists'])
    if inline:
        body = inline_images(body, os.path.dirname(os.path.abspath(md_path)))
    body = re.sub(r'<a href="(?!https?:|#)[^"]*">([^<]*)</a>', r'\1', body)   # other repo files don't exist offline
    heads = re.findall(r'<h([23]) id="([^"]+)">(.*?)</h\1>', body)
    toc, open_sub = ['<nav class="toc" id="contents" aria-label="Contents"><h2>Contents</h2><ol>'], False
    for level, hid, label in heads:
        label = re.sub(r'<[^>]+>', '', label)
        if level == '2':
            if open_sub:
                toc.append('</ol></li>'); open_sub = False
            else:
                toc.append('</li>') if len(toc) > 1 else None
            toc.append('<li><a href="#%s">%s</a>' % (hid, label))
        else:
            if not open_sub:
                toc.append('<ol>'); open_sub = True
            toc.append('<li><a href="#%s">%s</a></li>' % (hid, label))
    toc.append('</ol></li>' if open_sub else '</li>')
    toc.append('</ol></nav>')
    toc = ''.join(x for x in toc if x)
    # "Back to contents" before every part after the first
    first = [True]
    def back(m):
        if first[0]:
            first[0] = False; return m.group(0)
        return '<p class="back"><a href="#contents">Back to contents</a></p>' + m.group(0)
    body = re.sub(r'<h2 id="', lambda m: m.group(0), body)
    body = re.sub(r'<h2 id="[^"]+">', back, body)
    kind = guide_cover.settings()['kind'].get(os.path.basename(md_path))   # which guides get the cover (cover-settings.json)
    cover = ''
    if kind:
        vfile = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(md_path))), 'winlink_forms', 'VERSION')
        ver = open(vfile).read().strip() if os.path.isfile(vfile) else ''
        line = ('Guide made %s for program version %s' % (time.strftime('%d %b %Y'), ver)) if inline else \
               ('This copy came with program version %s' % ver)
        cover = guide_cover.cover_html(kind, html.escape(line))
    if not inline:
        sha = 'see VERSION'                  # the folder copy must not change just because a commit was made
    else:
      try:
        sha = subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], text=True, cwd=os.path.dirname(os.path.abspath(md_path))).strip()
      except Exception:
        sha = '?'
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            ''
            '<title>%s</title><style>%s</style></head><body>%s<div class="layout">%s<main>%s'
            '<p class="back"><a href="#contents">Back to contents</a></p>'
            '<p class="foot">Copy of %s, version %s, made %s.</p></main></div>%s</body></html>'
            % (html.escape(title), STYLE, cover, toc, body, os.path.relpath(md_path), sha, time.strftime('%Y-%m-%d') if inline else 'with the program', FLASH))


def folder_copy(md_path, title):
    """The page and the pictures it uses, as {relative path: bytes}."""
    page = build(md_path, title, inline=False)
    files = {'index.html': page.encode('utf-8')}
    base = os.path.dirname(os.path.abspath(md_path))
    for src in sorted(set(re.findall(r'<img[^>]*\bsrc="([^"]+)"', page))):
        if src.startswith(('http:', 'https:', 'data:')):
            continue
        path = os.path.normpath(os.path.join(base, src))
        if os.path.isfile(path):
            files[src] = open(path, 'rb').read()
    return files


if __name__ == '__main__':
    if len(sys.argv) == 5 and sys.argv[3] in ('--folder', '--check'):
        want = folder_copy(sys.argv[1], sys.argv[2]); out = sys.argv[4]
        if sys.argv[3] == '--check':
            have = {}
            for dp, _, fs in os.walk(out):
                for f in fs:
                    rel = os.path.relpath(os.path.join(dp, f), out).replace(os.sep, '/')
                    have[rel] = open(os.path.join(dp, f), 'rb').read()
            stale = sorted(k for k in set(want) | set(have) if want.get(k) != have.get(k))
            if stale:
                print('The Manager\'s copy of the guide is out of date (%d files differ, e.g. %s).' % (len(stale), stale[0]))
                print('Run: python3 docs/tools/make-guide-page.py %s "%s" --folder %s' % (sys.argv[1], sys.argv[2], out))
                sys.exit(1)
            print('The Manager\'s copy of the guide matches %s (%d files).' % (sys.argv[1], len(want))); sys.exit(0)
        for rel, data in want.items():
            dest = os.path.join(out, rel); os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, 'wb') as f:
                f.write(data)
        print('wrote', out, '(%d files)' % len(want)); sys.exit(0)
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    page = build(sys.argv[1], sys.argv[2])
    with open(sys.argv[3], 'w', encoding='utf-8') as f:
        f.write(page)
    print('wrote', sys.argv[3], len(page), 'bytes;', page.count('href="#'), 'contents links')
