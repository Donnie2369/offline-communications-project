"""Pictures of the real pages for docs/GUIDE.md (2026-10-21).

Runs the forms program here with the test set-up (empty example data, test passwords), serves it on a local
port, and photographs each page with Playwright's Chromium.  No real messages, names or passwords can appear.

    cd winlink_forms && python3 ../docs/tools/make-screens.py ../docs/images/guide
"""
import os
import sys
import threading
sys.path.insert(0, os.getcwd())

INFO_DIR = os.path.join(os.path.dirname(os.path.abspath(os.getcwd())), 'site', 'info')   # before the set-up moves
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '../docs/images/guide')
HERE = os.path.join(os.getcwd(), 'tests')

# 6 Nov 2026: sample website pages (Current Event with two posts, Communication plan) for the home page picture;
# sample names only.
import tempfile as _tf
_SITE = _tf.mkdtemp(prefix='guide-site-')
_FEED = os.path.join(_SITE, '01.current-events')
def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8').write(text)
_w(os.path.join(_FEED, 'modular.md'), '---\ntitle: "Current Event - Sample Storm"\n---\n\nIn the event of an emergency, the '
   'latest information available will be added here.\n\n# Current Event - Sample Storm\n')
_w(os.path.join(_FEED, 'upd-20261107-174000-aaaaaa', 'default.md'), '---\ndate: "2026-11-07 17:40"\npublished: true\n'
   'updates_feed: true\n---\n\n**07NOV26 1740** Dinner is 5:30 to 7 in the main hall. Water and coffee all day by the front desk.\n')
_w(os.path.join(_FEED, 'upd-20261107-101500-bbbbbb', 'default.md'), '---\ndate: "2026-11-07 10:15"\npublished: true\n'
   'updates_feed: true\n---\n\n**07NOV26 1015** A nurse is at the first aid table 10 to 4 for prescriptions left at home.\n')
os.environ['SITE_GRAV_PAGES'] = _SITE
os.environ['UPDATES_PAGES_DIR'] = _FEED
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0], 'set-up', 'exec'))

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

app.config['SESSION_COOKIE_SECURE'] = False
os.environ['SESSION_COOKIE_SECURE'] = '0'
app.config['UPDATES_PAGES_DIR'] = _FEED
import station_look  # noqa: E402
station_look.title = lambda: 'Sample Community Shelter'
# One server for everything, as on a station: /info/ (the plain pages and the look) from site/info, the menu at
# /forms/look/menu.json, and the forms program for the rest.
from werkzeug.middleware.shared_data import SharedDataMiddleware  # noqa: E402
_inner = SharedDataMiddleware(app.wsgi_app, {'/info': INFO_DIR})
def _wsgi(environ, start_response):
    if environ.get('PATH_INFO') == '/forms/look/menu.json':
        environ['PATH_INFO'] = '/look/menu.json'
    elif environ.get('PATH_INFO', '').startswith('/info/') and environ['PATH_INFO'].endswith('/'):
        environ['PATH_INFO'] += 'index.html'
    return _inner(environ, start_response)
srv = make_server('127.0.0.1', 0, _wsgi, threaded=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://kj6ttn.com:%d' % srv.server_port      # the browser maps kj6ttn.com to this computer
os.makedirs(OUT, exist_ok=True)

PUBLIC = [('home-page', '/site/', 900), ('send-form', '/send', 900), ('agency-signin', '/agency/signin', 900),
          ('login', '/login', 700)]
MANAGER = [('manager-general', '/manager?tab=general'), ('manager-feed', '/manager?tab=updates'),
           ('manager-public', '/manager?tab=public'), ('manager-agency', '/manager?tab=agency'),
           ('manager-waiting', '/manager?tab=waiting'), ('manager-sent', '/manager?tab=sent'),
           ('manager-resources', '/manager?tab=wiki'), ('manager-system', '/manager?tab=system'),
           ('manager-users', '/manager?tab=users')]

with sync_playwright() as p:
    b = p.chromium.launch(args=['--host-resolver-rules=MAP kj6ttn.com 127.0.0.1'])
    pg = b.new_page(viewport={'width': 1100, 'height': 900}, device_scale_factor=1)
    for name, path, h in PUBLIC:
        pg.set_viewport_size({'width': 1100, 'height': h})
        pg.goto(BASE + path, wait_until='networkidle')
        pg.screenshot(path=os.path.join(OUT, name + '.png'))
        print('saved', name)
    pg.set_viewport_size({'width': 1100, 'height': 900})
    pg.goto(BASE + '/login', wait_until='networkidle')
    pg.fill('input[name=username]', 'admin')
    pg.fill('input[name=password]', 'admin-test-pw')
    pg.click('button[type=submit]')
    pg.wait_for_load_state('networkidle')
    for name, path in MANAGER:
        pg.goto(BASE + path, wait_until='networkidle')
        pg.screenshot(path=os.path.join(OUT, name + '.png'), full_page=False)
        print('saved', name)
    # the Share card on its own, with a code made for the picture
    pg.goto(BASE + '/manager?tab=system', wait_until='networkidle')
    pg.click('#shareCard button:has-text("Make a code")')
    pg.wait_for_load_state('networkidle')
    el = pg.query_selector('#shareCard')
    if el:
        el.scroll_into_view_if_needed(); el.screenshot(path=os.path.join(OUT, 'share-card.png')); print('saved share-card')
    el = pg.query_selector('#backupCard')
    if el:
        el.screenshot(path=os.path.join(OUT, 'backups-card.png')); print('saved backups-card')
    # 7 Nov 2026: single cards, so the guide can show each one right after the step that uses it
    # Only cards that look as they do on a working station: the clock, power, health, recorder and title cards
    # say "not installed" on the test copy, so they are left out.
    CARDS = [('card-send-by', 'general', '#sendBy'), ('card-hub', 'system', '#hubCard'),
             ('card-clear-out', 'system', '#purgeCard'), ('card-add-person', 'users', '#addPersonCard')]
    for name, tab, sel in CARDS:
        pg.goto(BASE + '/manager?tab=' + tab, wait_until='networkidle')
        el = pg.query_selector(sel)
        if el and el.is_visible():
            el.scroll_into_view_if_needed(); el.screenshot(path=os.path.join(OUT, name + '.png')); print('saved', name)
        else:
            print('skipped', name, '(not on the test copy)')
    # the information pages, from the same server (so their menu is the station's)
    IB = BASE
    for name, path in (('info-front', '/info/'), ('info-clock', '/info/clock/'), ('info-translate', '/info/translate/'),
                       ('info-noaa', '/info/noaa/'), ('info-manuals', '/info/manuals/'),
                       ('info-basic', '/info/basic.html'), ('info-map', '/info/map/')):
        try:
            pg.goto(IB + path, wait_until='load', timeout=15000)
            pg.wait_for_timeout(800)
            pg.screenshot(path=os.path.join(OUT, name + '.png'))
            print('saved', name)
        except Exception as e:
            print('skipped', name, e)
    b.close()
srv.shutdown()
