#!/usr/bin/env python3
"""check-install-demo.py - keeps the installer, the install guide and the Install Screen Demo in step (2026-10-28).

    python3 setup/check-install-demo.py        (a few seconds; reads only; no internet)

Checks:
  1. Every line the demo shows as "works today" is still word for word in the installer's scripts
     (setup.sh, get-server.sh, import-data.sh, progress.sh, health-check.sh), unless it is listed in
     setup/install-demo-not-in-scripts.txt (lines Ubuntu itself prints, or demo-only lines).
  2. Every install-guide link in the demo points at a heading that exists in docs/.
  3. Every setup step in setup.sh has a row in the guide's part F table.
  4. The demo's footer ("Matches the installer as of <version>") names the version in winlink_forms/VERSION
     (8 Nov 2026), so it is checked again at every release.  Numbers that change with each release (versions,
     dates, file counts, sizes) are ‹placeholders› in the demo, shown in amber; they match any value the
     installer fills in.
Run it after changing any of those files.  A FAIL line says what to change: the demo
(docs/demo/install-screen-demo.html, then republish the Install Screen Demo page), the guide
(docs/INSTALL-UBUNTU.md), or the list of exceptions.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, 'docs', 'demo', 'install-screen-demo.html')
SCRIPTS = ['setup/setup.sh', 'setup/get-server.sh', 'setup/import-data.sh', 'setup/pull-data.py', 'setup/progress.sh', 'setup/health-check.sh']
EXCEPT = os.path.join(ROOT, 'setup', 'install-demo-not-in-scripts.txt')


def squash(t):
    return re.sub(r'\s+', ' ', t).strip()


def blank_subshells(t):
    """Replace every $( ... ) (with any ( ) and quotes inside) by one marker, so the strings around it read as templates."""
    out, i = [], 0
    while i < len(t):
        if t.startswith('$(', i):
            depth, j = 0, i + 1
            while j < len(t):
                if t[j] == '(':
                    depth += 1
                elif t[j] == ')':
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            out.append('$X'); i = j + 1
        else:
            out.append(t[i]); i += 1
    return ''.join(out)


def anchor(heading):  # GitHub's way of turning a heading into a link
    a = heading.strip().lower()
    a = re.sub(r'[^\w\- ]', '', a)
    return a.replace(' ', '-')


def main():
    bad = 0
    demo = open(DEMO, encoding='utf-8').read()
    src = squash(' '.join(open(os.path.join(ROOT, f), encoding='utf-8').read() for f in SCRIPTS))
    src = src.replace("'\"'\"'", "'")         # shell's way of writing a ' inside '...'
    src = src.replace("\\'", "'")             # Python's way (pull-data.py)
    # 3 Nov 2026: setup.sh prints the terms notice from docs/TERMS.md (between the two markers), so its words count too
    terms = open(os.path.join(ROOT, 'docs/TERMS.md'), encoding='utf-8').read()
    terms = terms[terms.find('<!-- terms -->'):terms.find('<!-- end terms -->')].replace('**', '')
    src += ' ' + squash(terms)
    try:
        allowed = {squash(l) for l in open(EXCEPT, encoding='utf-8') if l.strip() and not l.startswith('#')}
    except FileNotFoundError:
        allowed = set()

    # 1. today's lines.  The scripts' own strings are templates: $name, ${...}, $(...) and printf's %s are
    #    filled in when the installer runs, so they match any text in the demo.
    tmpl = set()
    for f in SCRIPTS:
        raw = open(os.path.join(ROOT, f), encoding='utf-8').read()
        strs = []
        for t in (raw, blank_subshells(raw)):               # with and without the $( ... ) parts
            for line in t.split('\n'):                       # one line at a time, so one odd quote can't shift the rest
                strs += re.findall(r'"((?:[^"\\]|\\.)*)"', line) + re.findall(r"'([^'\n]*)'", line)
        for q in strs:
            q = q.replace('\\n', ' ').replace('\\r', ' ')
            q = re.sub(r'\$\((?:[^()]|\([^()]*\))*\)', '\x00', q)          # $( ... ) with one level of ( ) inside
            q = re.sub(r'\\?\$\{[^}]*\}|\\?\$[A-Za-z_][A-Za-z_0-9]*|\$[0-9*@#?]|%-?[0-9.]*[sdf]', '\x00', q)
            q = squash(q.replace('\\"', '"').replace("\\\\", "\\"))
            q = re.sub(r'^(== |OK\s+|WARN\s+|FAIL\s+)', '', q)
            if len(q.replace('\x00', '')) >= 6:
                tmpl.add(q)
    pats_full, pats_head = [], []
    for q in tmpl:
        parts = q.split('\x00')
        pats_full.append(re.compile('.*?'.join(re.escape(x) for x in parts) + r'\Z', re.S))
        for k in range(1, len(parts)):   # the demo line may stop where the script fills something in
            pats_head.append(re.compile('.*?'.join(re.escape(x) for x in parts[:k]) + r'.*\Z', re.S))
    found = missing = 0
    # 8 Nov 2026: every call on a line is checked (the rest of the line is only looked at, not used up); before,
    # only the first out(...) of a line was.  ‹...› in a demo line stands for a value the installer fills in
    # (a version, date, size or count): it matches wherever the script prints a variable.
    for m in re.finditer(r"\b(out|h|ask)\('((?:[^'\\]|\\.)*)'(?=([^\n]*))", demo):
        kind, text, rest = m.group(1), m.group(2), m.group(3)
        if re.search(r",\s*'[^']*'\s*,\s*1\)\s*;", rest) or re.search(r"\bp:1\b", rest) or re.match(r"\s*,\s*1\)", rest):
            continue                                   # marked planned
        text = squash(text.replace("\\'", "'").replace('\\\\', '\\'))
        text = re.sub(r'^(OK|WARN|FAIL|ok)\s+', '', text) if re.match(r'^(OK|WARN|FAIL|ok)\s+\S', text) and not text.startswith('OK:') else text
        if kind == 'ask':
            text = squash(re.sub(r'\s*\[[^\]]*\]:?\s*$', '', text))   # the [Y/n] or [default] part is added by the script
            text = text.rstrip(':').strip() if text.endswith(':') and len(text) > 20 else text
        if len(text) < 14 or (text.startswith('(') and text.endswith(')')):
            continue
        joined = rest.lstrip().startswith('+')
        cands = [t for t in pats_full] + (pats_head if joined else [])
        ok = text in src or any(pt.match(text) for pt in cands) or any(pt.match(text + ':') for pt in pats_full)
        if ok:
            found += 1
        elif text in allowed:
            pass
        else:
            missing += 1; bad += 1
            print('  FAIL  demo line not in the installer:', text[:110])
    print('  %s    %d demo lines match the installer (%d listed as Ubuntu\'s own or demo-only)' % ('OK' if not missing else '--', found, len(allowed)))

    # 2. guide links
    heads = {}
    for doc in ('INSTALL-UBUNTU.md', 'GUIDE.md'):
        heads[doc] = {anchor(h) for h in re.findall(r'^#{2,4} (.+)$', open(os.path.join(ROOT, 'docs', doc), encoding='utf-8').read(), re.M)}
    links = set(re.findall(r"'((?:INSTALL-UBUNTU|GUIDE)\.md)#([a-z0-9\-]+)'", demo))
    for doc, a in sorted(links):
        if a not in heads[doc]:
            bad += 1; print('  FAIL  the demo links to %s#%s, which is not a heading there any more' % (doc, a))
    print('  OK    %d guide links checked' % len(links))

    # 3. every setup step is in the guide's table
    steps = re.search(r'^ALL=\(([^)]*)\)', open(os.path.join(ROOT, 'setup/setup.sh'), encoding='utf-8').read(), re.M).group(1).split()
    guide = open(os.path.join(ROOT, 'docs', 'INSTALL-UBUNTU.md'), encoding='utf-8').read()
    for st in steps:
        if not re.search(r'^\| %s\b' % re.escape(st), guide, re.M):
            bad += 1; print('  FAIL  setup step "%s" has no row in the guide (docs/INSTALL-UBUNTU.md, part F table)' % st)
    print('  OK    %d setup steps looked for in the guide' % len(steps))

    # 4. the footer says which installer version the demo matches; it must be the version in winlink_forms/VERSION,
    #    so the demo is looked at again at every release (8 Nov 2026).
    version = open(os.path.join(ROOT, 'winlink_forms', 'VERSION'), encoding='utf-8').read().strip()
    fm = re.search(r'Matches the installer as of ([^<\s]+?)\.?<', demo)
    if not fm:
        bad += 1; print('  FAIL  the demo has no footer line "Matches the installer as of <version>"')
    elif fm.group(1) != version:
        bad += 1; print('  FAIL  the demo footer says it matches the installer as of %s, but winlink_forms/VERSION is %s: '
                        'check the demo against this release, then change its footer to %s' % (fm.group(1), version, version))
    else:
        print('  OK    the demo footer matches this version (%s)' % version)

    print('== %s' % ('all in step' if not bad else '%d FAIL: update the demo, the guide or the exceptions list' % bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
