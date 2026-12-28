#!/usr/bin/env python3
"""Make a short PDF from one section of docs/GUIDE.md, with its pictures in line (6 Nov 2026).

    python3 docs/tools/make-section-pdf.py "### Install over the internet (Raspberry Pi or PC)" "**For the project team (owner):**" \
        "Raspberry Pi install with a join code" "Pi Install with a Join Code.pdf"

Takes the text from the start marker up to (not including) the end marker, so a paragraph meant only for the
project team can be left out.  Needs python3-markdown and Playwright (Chromium).
"""
import importlib.util
import os
import re
import sys

import markdown
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(os.path.dirname(HERE))
spec = importlib.util.spec_from_file_location('mg', os.path.join(HERE, 'make-guide-page.py'))
mg = importlib.util.module_from_spec(spec); spec.loader.exec_module(mg)

CSS = '''body{font:11pt/1.45 "DejaVu Sans",Arial,sans-serif;color:#222;margin:0}
h1{font-size:19pt;margin:0 0 4px;color:#1d5c66}.sub{color:#555;margin:0 0 14px}
table{border-collapse:collapse;width:100%;font-size:9.5pt}td,th{border:1px solid #ccc;padding:4px 6px;vertical-align:top;text-align:left}
code{background:#f1f3f4;padding:0 3px;border-radius:3px;font-size:9.5pt}pre{background:#f1f3f4;padding:6px 8px;white-space:pre-wrap}
img{max-width:100%}.pics{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:4px 0 12px}
.pics img{border:1px solid #ccc;width:100%;break-inside:avoid}.pics-title{font-weight:bold;color:#1d5c66;margin:10px 0 4px;break-after:avoid}'''


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    start, end, title, out = sys.argv[1:]
    s = open(os.path.join(TOP, 'docs', 'GUIDE.md'), encoding='utf-8').read()
    a = s.index(start); b = s.index(end, a)
    sec = re.sub(r'^#+ .*\n', '', s[a:b], count=1)
    body = markdown.markdown(mg.github_lists(sec), extensions=['tables', 'fenced_code', 'sane_lists'])
    body = mg.inline_images(body, os.path.join(TOP, 'docs'))
    page = ('<!doctype html><html><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>'
            '<h1>%s</h1><p class="sub">From the Server User Guide. Each step has the pictures of its screens right after it.</p>%s'
            '</body></html>') % (title, CSS, title, body)
    tmp = os.path.abspath(out) + '.html'
    open(tmp, 'w', encoding='utf-8').write(page)
    with sync_playwright() as p:
        br = p.chromium.launch(); pg = br.new_page()
        pg.goto('file://' + tmp, wait_until='networkidle'); pg.emulate_media(media='print')
        pg.pdf(path=out, format='Letter', print_background=True,
               margin={'top': '0.5in', 'bottom': '0.6in', 'left': '0.6in', 'right': '0.6in'}, display_header_footer=True,
               header_template='<span></span>',
               footer_template='<div style="font-size:8px;width:100%%;text-align:center;color:#666">%s &middot; page '
                               '<span class="pageNumber"></span> of <span class="totalPages"></span></div>' % title)
        br.close()
    os.remove(tmp)
    print('wrote', out)


if __name__ == '__main__':
    main()
