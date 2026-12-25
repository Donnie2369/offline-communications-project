"""The user guide inside the Manager (2026-10-28): the "?" beside each card and "User guide" in the account
menu open this server's own copy of the guide; signed-in only; every part a "?" can open exists.

    python3 tests/test_guide_20261028.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import guide_view  # noqa: E402

GUIDE = os.path.join(guide_view.GUIDE_DIR, 'index.html')
page = open(GUIDE, encoding='utf-8').read() if os.path.isfile(GUIDE) else ''
parts = set(re.findall(r'<h[1-6] id="([^"]+)"', page))

print('--- the copy of the guide that ships with the program ---')
check('guide/index.html is there, with its contents panel', 'id="contents"' in page and len(parts) > 30)
pics = re.findall(r'<img[^>]*\bsrc="([^"]+)"', page)
check('every picture it shows is beside it', pics and all(os.path.isfile(os.path.join(guide_view.GUIDE_DIR, p)) for p in pics))
check('pictures are files, not built in (keeps updates small)', not any(p.startswith('data:') for p in pics))

print('\n--- signed out ---')
with client.session_transaction() as s:
    s.clear()
r = client.get('/manager/guide/')
check('the guide asks for the Manager sign-in', r.status_code == 302 and '/login' in r.headers.get('Location', ''))
r = client.get('/manager/guide/images/guide/' + os.path.basename(pics[0]) if pics else '/manager/guide/images/guide/x.png')
check('its pictures too (403)', r.status_code == 403)
h = client.get('/send').get_data(as_text=True)
check('the public form has no guide link', 'manager/guide' not in h)

print('\n--- signed in as an operator ---')
with client.session_transaction() as s:
    s['logged_in'] = True; s['role'] = 'operator'; s['username'] = 'op1'
r = client.get('/manager/guide/')
check('the guide opens', r.status_code == 200 and 'Server User Guide' in r.get_data(as_text=True))
check('it is not cached for long and not indexed', r.headers.get('Cache-Control') == 'no-cache' and r.headers.get('X-Robots-Tag') == 'noindex')
if pics:
    r = client.get('/manager/guide/' + pics[0])
    check('a picture opens', r.status_code == 200 and r.data[:4] in (b'\x89PNG', b'<?xm', b'<svg'))
check('no way out of the guide folder', client.get('/manager/guide/images/guide/../../../app.py').status_code in (403, 404))
check('only pictures are handed out there', client.get('/manager/guide/images/guide/index.html').status_code == 404)
check('/manager/guide without the / goes to the page', client.get('/manager/guide').status_code in (301, 302, 308))

print('\n--- the Manager page ---')
with client.session_transaction() as s:
    s['role'] = 'admin'; s['username'] = 'admin1'
h = client.get('/manager?tab=general').get_data(as_text=True)
check('the "?" script is on the Manager', 'window.kjHelp' in h and 'kj-help' in h)
check('"User guide" is in the account menu', re.search(r'dropdown-item" href="[^"]*/manager/guide/"[^>]*>\s*<i class="bi bi-book"></i> User guide', h) is not None)
check('there is no Guide link along the tabs (the "?" covers it)', not re.search(r'id="managerTabs"[^§]*?manager/guide', h.split('</ul>')[0]))
helpsrc = open(os.path.join(os.path.dirname(HERE), 'templates', '_help.html'), encoding='utf-8').read()
ids_with_text = re.findall(r"^\s+'?([A-Za-z-]+)'?: '", helpsrc.split('var SAYS = {')[1].split('};')[0], re.M)
check('hovering a "?" says what the card is for (2026-10-29): text for every card with an id',
      all(k in ids_with_text for k in ('stationCard', 'sendBy', 'handoff', 'noaaCard', 'historyCard', 'backupCard', 'shareCard'))
      and "says(card) + ' Click for more in the user guide" in helpsrc, ids_with_text)
lists = helpsrc[helpsrc.index('var CARD'):helpsrc.index('function part')]
asked = set(re.findall(r":\s*'([a-z0-9-]+)'", lists)) | set(re.findall(r"\['[^']+', '([a-z0-9-]+)'\]", lists)) | {'the-manager'}
missing = sorted(a for a in asked if a not in parts)
check('every part a "?" can open is a heading in the guide (%d parts)' % len(asked), not missing)
if missing:
    print('       missing:', missing)
refresh = open(os.path.join(os.path.dirname(HERE), 'templates', '_refresh.html'), encoding='utf-8').read()
check('cards that refresh themselves get their "?" back', 'window.kjHelp' in refresh)


print('\n--- one part of the guide for every Manager card (22 Nov 2026) ---')
TPL = os.path.join(os.path.dirname(HERE), 'templates')
# Pages of their own, with no tabs and no "?" buttons: their cards are not Manager cards.
NOT_MANAGER = {'ics309.html', 'public/send.html', 'rri_batch/intake.html', 'rri_batch/console.html', 'library/new.html'}
card_map = dict(re.findall(r"^\s*'?([A-Za-z-]+)'?: '([a-z0-9-]+)'", helpsrc[helpsrc.index('var CARD'):helpsrc.index('var TAB')], re.M)
                + re.findall(r"[{,]\s*'?([A-Za-z-]+)'?: '([a-z0-9-]+)'", helpsrc[helpsrc.index('var CARD'):helpsrc.index('var TAB')]))
says_keys = set(re.findall(r"^\s+'?([A-Za-z-]+)'?: '", helpsrc.split('var SAYS = {')[1].split('};')[0], re.M))
no_id, tpl_ids = [], set()
for dp, _, fs in os.walk(TPL):
    for f in fs:
        rel = os.path.relpath(os.path.join(dp, f), TPL).replace(os.sep, '/')
        if not f.endswith('.html'):
            continue
        src = open(os.path.join(dp, f), encoding='utf-8').read()
        if rel in NOT_MANAGER:
            check('%s is a page of its own (no "?" buttons there)' % rel, '_help.html' not in src and 'tab-pane' not in src)
            continue
        for tag in re.findall(r'<div\b[^>]*\bclass="card mb-4[^>]*>', src):
            m = re.search(r'\bid="([^"]+)"', tag)
            if not m:
                no_id.append('%s: %s' % (rel, tag[:70])); continue
            v = m.group(1)
            names = re.findall(r"'([A-Za-z]+Card)'", v) if '{{' in v else [v]
            if not names:
                no_id.append('%s: %s' % (rel, tag[:70]))
            tpl_ids.update(names)
check('every Manager card has an id in its template (%d cards)' % len(tpl_ids), not no_id and len(tpl_ids) > 50, no_id)
check('every card id has its own part in the "?" list (CARD)', all(i in card_map for i in tpl_ids), sorted(i for i in tpl_ids if i not in card_map))
check('no card opens a tab\'s chapter: every part is its own section', not (set(card_map.values()) & {'general', 'shelter-feed', 'public-messages',
      'served-agency-messages', 'waiting-to-send', 'sent-messages', 'offline-resources', 'system', 'users', 'the-manager'}))
check('every card\'s part is a heading in the built guide', all(a in parts for a in card_map.values()),
      sorted(a for a in card_map.values() if a not in parts))
check('no part is a repeated heading (an "_1" anchor moves when a heading is added)', not any(re.search(r'_\d+$', a) for a in card_map.values()))
check('every card has hover text (SAYS)', all(k in says_keys for k in card_map), sorted(k for k in card_map if k not in says_keys))
check('no card is found by its title any more (no TITLE list)', 'var TITLE' not in helpsrc and 'SAYS_TITLE' not in helpsrc)
check('a card with no title bar still gets its "?"', 'kj-corner' in helpsrc and 'data-help-here' in helpsrc)
check('the part opened lights up for a few seconds (works offline, no outside files)',
      'kj-flash' in page and '@keyframes kjflash' in page and 'hashchange' in page and not re.search(r'<script[^>]+src=', page))

for kit, env in (('full kit', {}), ('USB-stick-only kit', {'KIT_KIND': 'usb'}), ('boot-stick laptop', {'BOOT_STICK': 'yes'})):
    for k, v in env.items():
        os.environ[k] = v
    try:
        with client.session_transaction() as s:
            s['logged_in'] = True; s['role'] = 'admin'; s['username'] = 'admin1'
        h = client.get('/manager?tab=general').get_data(as_text=True)
    finally:
        for k in env:
            os.environ.pop(k, None)
    shown = [re.search(r'\bid="([^"]*)"', t) for t in re.findall(r'<div\b[^>]*\bclass="card mb-4[^>]*>', h)]
    ids = [m.group(1) if m else None for m in shown]
    check('%s: every card on the Manager page has its own part of the guide (%d cards)' % (kit, len(ids)),
          ids and all(i in card_map for i in ids), [i for i in ids if i not in card_map])

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
