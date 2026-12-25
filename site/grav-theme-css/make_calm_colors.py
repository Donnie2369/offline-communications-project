#!/usr/bin/env python3
"""Make kj-calm-colors.css from the Editorial theme's main.css.

Every rule in the theme that uses its coral-red accent (#f56a6a) is copied with the
same selector and the colour swapped (this file loads after the theme's, so it wins
without !important; !important is kept only where the theme used it) for the info site's teal, so the main website matches /info/ and
passes the readability (contrast) minimum. Run:  python3 make_calm_colors.py path/to/main.css
"""
import re, sys, tinycss2

TEAL = '#1d5c66'           # info site --teal, 7.6:1 on white
TEAL_RGB = '29, 92, 102'
RED = re.compile(r'#f56a6a', re.I)
RED_RGBA = re.compile(r'rgba\(\s*245\s*,\s*106\s*,\s*106\s*,', re.I)

def fix(value):
    v = RED.sub(TEAL, value)
    v = RED_RGBA.sub('rgba(%s,' % TEAL_RGB, v)
    return v

def walk(rules, out, indent=''):
    for r in rules:
        if r.type == 'qualified-rule':
            sel = tinycss2.serialize(r.prelude).strip()
            decls = tinycss2.parse_declaration_list(r.content, skip_whitespace=True, skip_comments=True)
            keep = []
            for d in decls:
                if d.type != 'declaration':
                    continue
                val = tinycss2.serialize(d.value).strip()
                if RED.search(val) or RED_RGBA.search(val):
                    keep.append('%s  %s: %s%s;' % (indent, d.lower_name, fix(val), ' !important' if d.important else ''))
            if keep:
                out.append('%s%s {\n%s\n%s}' % (indent, ' '.join(sel.split()), '\n'.join(keep), indent))
        elif r.type == 'at-rule' and r.lower_at_keyword == 'media' and r.content:
            inner = []
            walk(tinycss2.parse_rule_list(r.content, skip_whitespace=True, skip_comments=True), inner, indent + '  ')
            if inner:
                out.append('@media %s {\n%s\n}' % (tinycss2.serialize(r.prelude).strip(), '\n'.join(inner)))

HEAD = """/* kj-calm-colors: KJ6TTN shelter server (made by make_calm_colors.py, do not edit by hand).
   Calm, readable colours for the main website so it matches the /info/ pages.
   Replaces the theme's coral-red accent with teal and darkens light grey text.
   Added to the theme's custom.css between the kj-calm-colors markers by the install script. */
body, input, select, textarea { color: #2f383e; }
::placeholder { color: #69757c !important; opacity: 1; }
a:hover, a:focus { color: #14454d !important; border-bottom-color: #14454d !important; }
.button.primary:hover, button.primary:hover, input[type="submit"].primary:hover { background-color: #14454d !important; }
.button.primary, button.primary, input[type="submit"].primary { color: #ffffff !important; }
"""

def main(path):
    sheet = tinycss2.parse_stylesheet(open(path, encoding='utf-8').read(), skip_whitespace=True, skip_comments=True)
    out = []
    walk(sheet, out)
    # The hover/focus rules above must win over the swapped theme rules, so they go last.
    body = HEAD.split('\n')
    head_lines = [l for l in body if not l.startswith(('a:hover', '.button.primary'))]
    tail_lines = [l for l in body if l.startswith(('a:hover', '.button.primary'))]
    sys.stdout.write('\n'.join(head_lines) + '\n' + '\n'.join(out) + '\n/* hover states last so they win */\n' + '\n'.join(tail_lines) + '\n')

if __name__ == '__main__':
    main(sys.argv[1])
