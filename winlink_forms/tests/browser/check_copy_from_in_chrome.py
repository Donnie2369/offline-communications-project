"""Real-browser check of the Copy from another station card (24 Nov 2026): section ticks, Show (by section or largest
first), the chosen total against the room, and Copy turning off when it doesn't fit.  The card is drawn from a
catalog written here (no other station needed).

    python3 tests/browser/check_copy_from_in_chrome.py .        (from winlink_forms/; needs playwright and Chrome)
"""
import json
import os
import sys
import threading

APP = os.path.abspath(sys.argv[1])
os.chdir(APP)
os.environ['SESSION_COOKIE_SECURE'] = '0'
src = open(os.path.join(APP, 'tests', 'test_public_intake.py'), encoding='utf-8').read()
g = {'__file__': os.path.join(APP, 'tests', 'test_public_intake.py'), '__name__': 'browsercheck'}
exec(compile(src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0], 'setup', 'exec'), g)
app = g['app']

import copy_view  # noqa: E402
import station_copy as sc  # noqa: E402
import library_shared as shared  # noqa: E402

MB = 1000 * 1000
listings = {'library': {'medical/a_en_all_2026-01.zim': (3 * MB, 1), 'medical/b_en_all_2026-01.zim': (2 * MB, 1),
                        'reference/wikipedia_en_all_maxi_2026-01.zim': (9 * MB, 1)},
            'filebrowser': {'Music/x.mp3': (4 * MB, 1)},
            # 17 Dec 2026: a station's own folder it already has part of (its own install files)
            'recovery-kit': {'9-rebuild-this-server/a.txt': (1 * MB, 1), '9-rebuild-this-server/b.txt': (1 * MB, 1)}}
have = lambda p, r: (1 * MB) if r == '9-rebuild-this-server/a.txt' else None  # noqa: E731
items = sc.group(listings, have)
with app.app_context():
    p = copy_view.paths()
    p.ensure()
    shared.write_json(p.catalog, {'station': 'QTH', 'address': 'https://192.168.208.83', 'looked_at': sc.now_iso(),
                                  'items': items, 'picks': [], 'room': 10 * MB, 'free': 12 * MB, 'reserve': 2 * MB})
    import time
    shared.write_json(p.status, {'state': 'ready', 'beat': time.time()})

from werkzeug.serving import make_server  # noqa: E402
srv = make_server('127.0.0.1', 5078, app, threaded=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:5078'
from playwright.sync_api import sync_playwright  # noqa: E402
fails = []


def note(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   ' + str(detail)[:200]))
    if not ok:
        fails.append(what)


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    page = b.new_page()
    page.goto(BASE + '/login')
    page.fill('input[name="username"]', 'admin')
    page.fill('input[name="password"]', 'admin-test-pw')
    if page.locator('#sharedNo').count():
        page.check('#sharedNo')
    with page.expect_navigation():
        page.press('input[name="password"]', 'Enter')
    page.goto(BASE + '/manager?tab=wiki')
    card = page.locator('#copyFromCard')
    note('the card is there', card.count() == 1)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    chosen = lambda: page.inner_text('#copyFromChosen')  # noqa: E731
    go = page.locator('#copyFromGo')
    note('nothing ticked: Copy is off', go.is_disabled() and chosen() == '0 B')
    page.check('input.cf-group[data-group="library:medical"]')
    note('the Health section tick ticks both its books (5 MB)', chosen() == '5.0 MB'
         and page.locator('input.cf-pick[data-group="library:medical"]:checked').count() == 2, chosen())
    note('Copy is on when it fits', not go.is_disabled())
    page.uncheck('input.cf-pick[value="library:medical/b_en_all_2026-01.zim"]')
    ind = page.evaluate("document.querySelector('input.cf-group[data-group=\"library:medical\"]').indeterminate")
    note('one unticked: the section tick shows part-ticked', ind and chosen() == '3.0 MB', chosen())
    page.check('input.cf-pick[value="library:reference/wikipedia_en_all_maxi_2026-01.zim"]')
    note('over the room (12 MB of 10 MB): red, says so, Copy off',
         go.is_disabled() and page.locator('#copyFromOver').is_visible(), chosen())
    page.select_option('#copyFromSort', 'size')
    order = page.evaluate("Array.from(document.querySelectorAll('#copyFromList tr.cf-row')).map(r => +r.dataset.size)")
    note('largest first', order == sorted(order, reverse=True), order)
    note('section headers hidden, each row says its section',
         not page.locator('tr.cf-head').first.is_visible() and page.locator('.cf-sec-badge').first.is_visible())
    page.select_option('#copyFromSort', 'section')
    note('back to sections', page.locator('tr.cf-head').first.is_visible())
    page.check('input.cf-all')
    note('Everything ticks all four', page.locator('input.cf-pick:checked').count() == 4)
    own = 'input.cf-pick[value="recovery-kit:9-rebuild-this-server"]'
    note("...but not the station's own folder (17 Dec)", page.locator(own).count() == 1 and not page.is_checked(own))
    note('its note says why', 'makes its own for its version' in page.inner_text('#copyFromCard'))
    note('"Everything" still shows fully ticked', page.is_checked('input.cf-all')
         and not page.evaluate("document.querySelector('input.cf-all').indeterminate"))
    page.check(own)
    note('it can still be ticked on its own', page.is_checked(own))
    page.uncheck(own)
    note("no \"Not saved yet\" banner for ticking", "Not saved yet" not in page.inner_text("#copyFromCard"))
    page.reload()
    note('Show is remembered', page.input_value('#copyFromSort') == 'section')
    note("no script errors", not errors, errors)
    b.close()
srv.shutdown()
print('\nFAILED: %d' % len(fails) if fails else '\nALL PASSED')
sys.exit(1 if fails else 0)
