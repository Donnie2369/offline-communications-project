"""One look on every public page (6 Nov 2026): the shared menu, the station's own website pages, and the home
page rules (feed first; one kind of form opens straight away; both kinds get one short line each).

    python3 tests/test_look_20261106.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(os.path.dirname(HERE))
PAGES = tempfile.mkdtemp(prefix='site-pages-')
FEED = os.path.join(PAGES, '01.current-events')
os.environ['SITE_GRAV_PAGES'] = PAGES
os.environ['UPDATES_PAGES_DIR'] = FEED


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


write(os.path.join(FEED, 'modular.md'), "---\ntitle: \"Current Event - Sample Storm\"\nmenu: 'Current Event'\n---\n\n"
      "In the event of an emergency, the latest information available will be added here.\n\n# Current Event - Sample Storm\n")
write(os.path.join(FEED, 'upd-20261106-101500-aaaaaa', 'default.md'),
      '---\ntitle: "Update"\ndate: "2026-11-06 10:15"\npublished: true\nupdates_feed: true\n---\n\n**06NOV26 1015** Older post\n')
write(os.path.join(FEED, 'upd-20261106-174000-bbbbbb', 'default.md'),
      '---\ntitle: "Update"\ndate: "2026-11-06 17:40"\npublished: true\nupdates_feed: true\n---\n\n**06NOV26 1740** Newer post\n\n![Photo](pic.jpg)\n')
write(os.path.join(FEED, 'upd-20261106-174000-bbbbbb', 'pic.jpg'), 'jpeg')
write(os.path.join(PAGES, '05.current-aux-comm-communications-plan', 'default.md'),
      "---\ntitle: \"KJ6TTN's Communication Plan ICS-205\"\nshow_title: '1'\n---\n\n<div class=\"ics205\"><table><tr><td>Plan</td></tr></table></div>\n")
write(os.path.join(PAGES, '02.public-access-send-a-message', 'default.md'),
      "---\ntitle: 'Send a Message Now'\n---\n\nDuring emergencies, **ham radio** operators help.\n\n[Click Here To Send a Message Now](/forms/send)\n")
write(os.path.join(PAGES, '06.typography', 'default.md'), "---\ntitle: 'EOC Chat'\npublished: false\n---\n\nhidden\n")

_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
app.config['UPDATES_PAGES_DIR'] = FEED
import station_look  # noqa: E402


def env(**kw):
    for k, v in kw.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def labels():
    with app.test_request_context():
        return [m['label'] for m in station_look.menu()]


print('\n--- the menu, by what the station has ---')
env(KIT_KIND='full', WELFARE_FORMS='yes', AGENCY_FORMS='yes')
check('full station: the home station\'s menu, in its order', labels() == ['Current event', 'Send a message now',
      'Check the Post Office', 'Information resources', 'Weather', 'Communication plan', 'Served agency forms',
      'Staff sign-in'], labels())
env(KIT_KIND='usb', AGENCY_FORMS='no')
check('Pi stick kit, public only: no website pages, no agency forms, no Information resources (6 Nov)',
      labels() == ['Send a message now', 'Staff sign-in'], labels())   # no Post Office: no Pat mailbox on this kit
env(KIT_KIND='usb', AGENCY_FORMS='yes', WELFARE_FORMS='no')
check('Pi stick kit, agency only', labels() == ['Served agency forms', 'Staff sign-in'], labels())
r = client.get('/look/menu.json')
d = r.get_json() or {}
check('menu.json for the plain pages: the same menu and a title', r.status_code == 200 and d.get('title')
      and [m['label'] for m in d.get('menu', [])] == labels(), d)

print('\n--- the home page rules ---')
env(KIT_KIND='full', WELFARE_FORMS='yes', AGENCY_FORMS='yes')
h = client.get('/site/').get_data(as_text=True)
check('1. with the Shelter Feed, the home page is the Current Event page', 'Current Event - Sample Storm' in h
      and 'In the event of an emergency' in h, h[:300])
check('   newest post first, its photo served from the post', h.index('Newer post') < h.index('Older post')
      and '/current-events/upd-20261106-174000-bbbbbb/pic.jpg' in h)
check('   the photo itself is served', client.get('/site/current-events/upd-20261106-174000-bbbbbb/pic.jpg').status_code == 200)
check('   the page files themselves are not', client.get('/site/current-events/upd-20261106-174000-bbbbbb/default.md').status_code == 404)
import current_event as _ce  # noqa: E402
with app.test_request_context('/'):
    _ce.set_info('Showers 7 to 9 am\nQuiet <b>hours</b> 10 pm')
h = client.get('/site/').get_data(as_text=True)
check('   the Shelter info box shows as a box, under the heading (25 Dec 2026: visitors saw its code)',
      '<div class="kj-shelter-info"' in h and '&lt;div' not in h and 'kj-shelter-info --' not in h
      and h.index('Current Event - Sample Storm</h1>') < h.index('kj-shelter-info'), h[-1500:])
check('   what staff typed in it can\'t add code to the page', '<b>hours</b>' not in h and 'Quiet &lt;b&gt;hours' in h)
check('   the line above the heading stays as it was', '<p>In the event of an emergency, the latest information available will be added here.</p>' in h)
with app.test_request_context('/'):
    _ce.set_info('')
check('   taken off again', 'kj-shelter-info' not in client.get('/site/').get_data(as_text=True))
env(KIT_KIND='full', AGENCY_FORMS='no')
check('   feed wins even when only public messages are offered', 'Current Event - Sample Storm' in client.get('/site/').get_data(as_text=True))
env(KIT_KIND='usb', WELFARE_FORMS='yes', AGENCY_FORMS='no')
r = client.get('/site/')
check('2. no feed, public messages only: straight to the message page', r.status_code == 302 and r.headers['Location'].endswith('/forms/send'), r.headers.get('Location'))
env(KIT_KIND='usb', WELFARE_FORMS='no', AGENCY_FORMS='yes')
r = client.get('/site/')
check('3. no feed, agency only: straight to the agency sign-in', r.status_code == 302 and r.headers['Location'].endswith('/forms/'), r.headers.get('Location'))
env(KIT_KIND='usb', WELFARE_FORMS='yes', AGENCY_FORMS='yes')
h = client.get('/site/').get_data(as_text=True)
check('4. no feed, both: a welcome with the station name, and where the menu is (22 Nov 2026)',
      'Welcome to ' in h and 'from the menu on the left' in h and 'Tap <strong>☰ Menu</strong>' in h and 'st-menu' in h)

print('\n--- 22 Nov 2026: a full station switches its news off (Features card) ---')
import json as _json  # noqa: E402
import kit_kind as _kk  # noqa: E402
with app.app_context():
    _sp = _kk._settings_path()
os.makedirs(os.path.dirname(_sp), exist_ok=True)
_old = open(_sp).read() if os.path.exists(_sp) else None
_cur = _json.loads(_old) if _old else {}
_cur['news'] = False
open(_sp, 'w').write(_json.dumps(_cur))
env(KIT_KIND='full', WELFARE_FORMS='yes', AGENCY_FORMS='no')
r = client.get('/site/')
check('news off, public only: straight to the send page', r.status_code == 302 and r.headers['Location'].endswith('/forms/send'), r.headers.get('Location'))
env(KIT_KIND='full', WELFARE_FORMS='no', AGENCY_FORMS='yes')
r = client.get('/site/')
check('news off, agency only: the served agency forms list', r.status_code == 302 and r.headers['Location'].endswith('/forms/'), r.headers.get('Location'))
env(KIT_KIND='full', WELFARE_FORMS='yes', AGENCY_FORMS='yes')
h = client.get('/site/').get_data(as_text=True)
check('news off, both: the welcome, and no Current event in the menu', 'Welcome to ' in h and 'Current event' not in h, h[:200])
r = client.get('/site/current-events')
check('news off: the news page leads home', r.status_code == 302)
if _old is None:
    os.remove(_sp)
else:
    open(_sp, 'w').write(_old)
h = client.get('/site/').get_data(as_text=True)
check('news back on: the Current Event page is home again', 'Current Event' in h)

print('\n--- the website\'s own pages ---')
env(KIT_KIND='full', WELFARE_FORMS='yes', AGENCY_FORMS='yes')
h = client.get('/site/current-aux-comm-communications-plan').get_data(as_text=True)
check('Communication plan: its title, the plan as written, the menu marks it', "KJ6TTN&#39;s Communication Plan ICS-205" in h
      and '<div class="ics205">' in h and 'aria-current="page">Communication plan' in h)
h = client.get('/site/public-access-send-a-message').get_data(as_text=True)
check('Send a message page: Markdown read (bold, link)', '<strong>ham radio</strong>' in h
      and '<a href="/forms/send">Click Here To Send a Message Now</a>' in h)
check('a hidden page is not shown', client.get('/site/typography').status_code == 404)
check('an unknown page: a plain "not here" page in the look', client.get('/site/nope').status_code == 404
      and 'Choose a page from the menu' in client.get('/site/nope').get_data(as_text=True))
env(KIT_KIND='usb')
check('Pi stick kit: no website pages', client.get('/site/current-aux-comm-communications-plan').status_code == 404)

print('\n--- the weather radio only when it works ---')
write(os.path.join(PAGES, '03.information-recources-test', 'default.md'),
      "---\ntitle: 'Information Resources'\n---\n\n* [Start here](/info/)\n* [NOAA Weather Radio (live)](/info/noaa/)\n* [Map](/info/map/)\n")
env(KIT_KIND='full')
with app.test_request_context():
    check('menu: Information resources opens the home station\'s Information Resources page',
          [m['href'] for m in station_look.menu() if m['key'] == 'info'] == ['/information-recources-test'])
import noaa_view  # noqa: E402
real_status = noaa_view.status
noaa_view.status = lambda: {'alive': False, 'enabled': True, 'state': 'idle'}
h = client.get('/site/information-recources-test').get_data(as_text=True)
check('radio not answering: its link is left out, the rest stays', '/info/noaa/' not in h and '/info/map/' in h, h[-600:])
check('radio not answering: menu.json says so', client.get('/look/menu.json').get_json()['parts'] == {'noaa': False})
noaa_view.status = lambda: {'alive': True, 'enabled': True, 'state': 'problem'}
check('radio with a problem: not offered', '/info/noaa/' not in client.get('/site/information-recources-test').get_data(as_text=True))
noaa_view.status = lambda: {'alive': True, 'enabled': False, 'state': 'off'}
check('radio turned off: not offered', client.get('/look/menu.json').get_json()['parts'] == {'noaa': False})
noaa_view.status = lambda: {'alive': True, 'enabled': True, 'state': 'idle'}
check('radio on and answering: offered', '/info/noaa/' in client.get('/site/information-recources-test').get_data(as_text=True)
      and client.get('/look/menu.json').get_json()['parts'] == {'noaa': True})
noaa_view.status = real_status

print('\n--- pages one level down (15 Dec 2026: Information Resources > Software gave a bare "Not Found") ---')
write(os.path.join(PAGES, '03.information-recources-test', 'software', 'default.md'),
      "---\ntitle: Software\n---\n\n[Programming docs](/resources/tech/)\n")
write(os.path.join(PAGES, '03.information-recources-test', 'hidden', 'default.md'),
      "---\ntitle: Hidden\npublished: false\n---\n\nno\n")
r = client.get('/site/information-recources-test/software')
check('a page under a page opens', r.status_code == 200 and '<a href="/resources/tech/">Programming docs</a>' in
      r.get_data(as_text=True), r.status_code)
check('with a / on the end too', client.get('/site/information-recources-test/software/').status_code == 200)
check('in the station look, Information resources marked in the menu',
      'Software' in r.get_data(as_text=True) and 'Choose a page from the menu' not in r.get_data(as_text=True))
check('a hidden page under a page is not shown', client.get('/site/information-recources-test/hidden').status_code == 404)
check('an unknown page under a page: the plain "not here" page', 'Choose a page from the menu' in
      client.get('/site/information-recources-test/nope').get_data(as_text=True))
check('a page under an unknown page: "not here"', client.get('/site/nope/software').status_code == 404)
check('no way out of the pages folder', client.get('/site/information-recources-test/..').status_code == 404
      and client.get('/site/information-recources-test/%2e%2e').status_code == 404)
info = open(os.path.join(TOP, 'site', 'info', 'index.html'), encoding='utf-8').read()
check('Shelter information: the radio button starts hidden until the station says it works',
      'href="/info/noaa/" data-st-needs="noaa" hidden' in info and "st-has-noaa" in info)
check('Shelter information: no Send a message link', 'href="/forms/send"' not in info and '/public-access-send-a-message' not in info)

print('\n--- the public pages wear the look ---')
env(KIT_KIND='full', WELFARE_FORMS='yes', AGENCY_FORMS='yes')
with app.app_context():
    import manager_settings
    manager_settings.save({'public_mode': 'single'})
for path, key in [('/send', 'Send a message now'), ('/agency/signin', 'Served agency forms'), ('/login', 'Staff sign-in')]:
    h = client.get(path).get_data(as_text=True)
    check('%s: station look, menu marks "%s", no "Back to Website" bar' % (path, key), '/info/look/station.css' in h
          and 'aria-current="page">%s' % key in h and 'Back to Website' not in h, h[:200])

print('\n--- the web server ---')
conf = open(os.path.join(TOP, 'nginx', 'nginx.conf'), encoding='utf-8').read()
check('home page and website pages go to the station\'s own pages', 'rewrite ^/(.*)$ /forms/site/$1 break;' in conf
      and 'error_page 502 503 504 = @kit_front;' in conf and 'location @kit_front' in conf)
out = tempfile.mktemp(suffix='.conf')
r = subprocess.run([sys.executable, os.path.join(TOP, 'setup', 'nginx_tolerant.py'), os.path.join(TOP, 'nginx', 'nginx.conf'), out],
                   capture_output=True, text=True)
check('the Pi kit\'s "start without the website" step still knows the layout', r.returncode == 0, r.stdout + r.stderr)

print('\n--- Grav removed (6 Nov 2026): the Website pages card ---')
compose = open(os.path.join(TOP, 'docker-compose.yml'), encoding='utf-8').read()
check('docker-compose.yml runs no website program any more', 'dsavell/grav' not in compose and '\n  grav:' not in compose)
check('the old editor address leads to the staff sign-in', 'location ~ ^/(admin|login|forgot_password|reset_password)(/|$) { return 302 /forms/login; }' in conf
      and 'proxy_pass http://grav' not in conf)
with client.session_transaction() as s:
    s['logged_in'] = True; s['role'] = 'admin'; s['username'] = 'tester'
h = client.get('/manager?tab=updates').get_data(as_text=True)
check('Shelter Feed tab: a Website pages card listing the pages', 'websitePagesCard' in h and 'Send a Message Now' in h)
r = client.post('/manager/website-pages', data={'slug': 'public-access-send-a-message', 'title': 'Send a Message',
                                                'text': 'New words with **bold**.', 'shown': 'on'}, follow_redirects=True)
h = client.get('/site/public-access-send-a-message').get_data(as_text=True)
check('saving changes the page', 'New words with <strong>bold</strong>.' in h and '<h1>Send a Message</h1>' in h, h[-400:])
folder = os.path.join(PAGES, '02.public-access-send-a-message')
check('the page as it was is kept beside it', any(n.startswith('default.md.before-') for n in os.listdir(folder)))
client.post('/manager/website-pages', data={'slug': 'public-access-send-a-message', 'title': 'Send a Message', 'text': 'x'})
check('unticking "Show on the website" hides it', client.get('/site/public-access-send-a-message').status_code == 404)
with client.session_transaction() as s:
    s['role'] = 'operator'
client.post('/manager/website-pages', data={'slug': 'public-access-send-a-message', 'title': 'Hacked', 'text': 'x', 'shown': 'on'})
check('an operator cannot change them', 'Hacked' not in open(os.path.join(folder, 'default.md'), encoding='utf-8').read())
client.post('/manager/website-pages', data={'slug': '../../etc', 'title': 'x', 'text': 'x'})

# 15 Nov 2026 (park test): the shelter Wi-Fi must let the plain pages read their menu, or they show the stand-in.
_ng = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'nginx', 'nginx.conf')).read()
check('shelter Wi-Fi lets look/menu.json through', '"~^1/forms/(send$|static/|direct/rri-welfare/|look/)"' in _ng)

print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
