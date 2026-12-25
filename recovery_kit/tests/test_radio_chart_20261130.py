"""Recovery Kit "which program for my radio?" (30 Nov 2026): the chart in the manifest, by make then model, shown
above the ham radio section of the kit's front page and written as a plain-text README in the ham radio folder.

    python3 tests/test_radio_chart_20261130.py          (from recovery_kit/)
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import recovery_helper as rk  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (('  %r' % (detail,)) if not cond else ''))
    if not cond:
        fails.append(label)


man = json.load(open(os.path.join(HERE, 'manifest.json'), encoding='utf-8'))
chart, items = man.get('radio_chart') or {}, man['items']
ids = {i['id'] for i in items}

print('--- the chart in the manifest ---')
check('there is a chart with makes', len(chart.get('makes', [])) >= 6)
bad = [(mk['make'], u) for mk in chart['makes'] for r in mk['rows'] for u in r.get('use', []) if u not in ids]
check('every program it points at is in the kit list', not bad, bad)
check('every row has models and a program', all(r.get('models') and r.get('program')
                                                  for mk in chart['makes'] for r in mk['rows']))
makes = [mk['make'] for mk in chart['makes']]
for want in ('Kenwood', 'Yaesu', 'Icom', 'Alinco', 'Motorola', 'Hytera', 'Midland', 'Whistler', 'Elecraft'):
    check('make listed: ' + want, any(want in m for m in makes))
rows = ' '.join(r['models'] for mk in chart['makes'] for r in mk['rows'])
check("CHIRP's list is there (80+ makes)", len(chart.get('chirp', {})) >= 80)
check('a make the chart points at for CHIRP exists in the list', all(mk['chirp'] in chart['chirp']
                                                                       for mk in chart['makes'] if mk.get('chirp')))
for model in ('TM-D710G', 'TM-V71A', 'FT-891', 'FTM-6000', 'IC-705', 'DR-235', 'UV-5R', 'BCD996P2'):
    check('the station radio is in the chart: ' + model, model in rows)

print('--- the front page and the README ---')
with tempfile.TemporaryDirectory() as tmp:
    mpath = os.path.join(tmp, 'manifest.json')
    json.dump(man, open(mpath, 'w', encoding='utf-8'))
    kit = os.path.join(tmp, 'kit')
    env = {'KIT_ROOT': kit, 'RECOVERY_STATE_DIR': os.path.join(tmp, 'state'), 'RECOVERY_MANIFEST': mpath}
    h = rk.Helper(rk.Config(env), sleep=lambda s: None)
    check('the helper can be made for a test kit', h is not None)
    if h is not None:
        h.write_index()
        page = open(os.path.join(kit, 'index.html'), encoding='utf-8').read()
        check('the page has the chart', 'id="radio-chart"' in page and 'Which program for my radio?' in page)
        check('a pointer to it near the top', page.index('href="#radio-chart"') < page.index('id="1-operating-systems"'))
        check('the chart sits just above the ham radio section',
              page.index('id="1-operating-systems"') < page.index('id="radio-chart"') < page.index('id="6-ham-radio"'))
        check('one fold-out per make, plus the rest of CHIRP', page.count('<details class="rc-make" id="make-') == len(chart['makes']) + 1)
        check('program links jump to the item', 'href="#item-chirp"' in page and 'id="item-chirp"' in page)
        check('MCP-6A is named for the TM-D710G', 'MCP-6A' in page)
        check('picking a make opens its fold-out', 'd.open=true' in page)
        check('a search box', 'id="rc-q"' in page)
        check("CHIRP's own models are listed (UV-5RA alias)", 'UV-5RA' in page and 'Every other make CHIRP programs' in page)
        check('file links use short names', '>CHIRP</a>' in page)
        readme = os.path.join(kit, '6-ham-radio', rk.RADIO_README)
        check('the README is in the ham radio folder', os.path.exists(readme))
        txt = open(readme, encoding='utf-8', newline='').read() if os.path.exists(readme) else ''
        check('the README has Windows line ends (Notepad)', '\r\n' in txt)
        check('the README is by make, then model', txt.index('KENWOOD') < txt.index('TM-D710G') < txt.index('YAESU'))
        check("the README has CHIRP's full list", 'EVERY RADIO CHIRP PROGRAMS' in txt and 'Quansheng: ' in txt)
        check('the README names the program folders', 'Folders: Kenwood MCP-2A, MCP-6A and MCP-D74; CHIRP' in txt)

print()
print('ALL PASSED' if not fails else 'FAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
