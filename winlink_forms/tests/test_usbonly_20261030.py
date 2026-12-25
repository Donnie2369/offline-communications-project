"""USB-stick-only kit (30 Oct 2026): a Raspberry Pi kit with no radio, KIT_KIND=usb.

    * Messages leave only on a USB stick: "Send messages by" offers no choice, nothing goes to Pat.
    * No Pat card (a "Call sign" card instead), no Pat badges or links.
    * No Shelter Feed tab, no library / ZIM / File Browser documents / translator / weather radio /
      certificate / website title / network admin cards.
    * The System problems list does not report the programs that are not on that kit.
    * With KIT_KIND unset, the Manager is as before.

    python3 tests/test_usbonly_20261030.py      (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
from datetime import datetime, timezone

os.environ.pop('KIT_KIND', None)
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import handoff_view  # noqa: E402
import kit_kind  # noqa: E402

TABS = ('general', 'public', 'agency', 'waiting', 'sent', 'system', 'wiki', 'users')
CARDS_GONE = ('id="patCard"', 'id="zimCard"', 'id="installedCard"', 'id="documentsCard"', 'id="speechCard"',
              'id="noaaCard"', 'id="certCard"', 'id="mediaCard"', 'id="siteTitleCard"')  # 31 Oct: networkAdmin now one list per server, shown on every kit


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def page(tab='general'):
    r = client.get('/manager?tab=%s' % tab)
    return r.status_code, r.get_data(as_text=True)


def tab_bar(html):
    i = html.index('id="managerTabs"')
    return html[i:html.index('</ul>', i)]


def problems_box(html):
    m = re.search(r'id="systemProblems".*?</div>\s*</div>', html, re.S)
    return m.group(0) if m else ''


def full():
    os.environ.pop('KIT_KIND', None)


def usb():
    os.environ['KIT_KIND'] = 'usb'


login()
with app.app_context():
    NW = os.path.join(manager_settings.data_folder(), 'netwatch')
os.makedirs(NW, exist_ok=True)
now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
with open(os.path.join(NW, 'status.json'), 'w') as f:
    json.dump({'at': now, 'internet': False, 'cert_days': 3,
               'containers': [{'name': 'winlink-forms', 'state': 'running'}, {'name': 'nginx', 'state': 'running'},
                              {'name': 'pat', 'state': 'exited'}, {'name': 'kiwix_shelf_medical', 'state': 'exited'},
                              {'name': 'libretranslate', 'state': 'exited'}, {'name': 'library-helper', 'state': 'exited'},
                              {'name': 'usb-handoff', 'state': 'exited'}],
               'pages': [{'path': '/forms/send', 'ok': True}, {'path': '/pat/', 'ok': False},
                         {'path': '/filebrowser/', 'ok': False}],
               'open_incidents': [
                   {'id': 1, 'key': 'down:pat', 'what': 'pat is exited', 'opened': now, 'last_seen': now},
                   {'id': 2, 'key': 'down:kiwix_shelf_medical', 'what': 'kiwix_shelf_medical is exited', 'opened': now, 'last_seen': now},
                   {'id': 3, 'key': 'down:libretranslate', 'what': 'libretranslate is exited', 'opened': now, 'last_seen': now},
                   {'id': 4, 'key': 'down:library-helper', 'what': 'library-helper is exited', 'opened': now, 'last_seen': now},
                   {'id': 5, 'key': 'page:/pat/', 'what': 'Page /pat/ fails (502)', 'opened': now, 'last_seen': now},
                   {'id': 6, 'key': 'cert', 'what': 'The site certificate expires in 3 days', 'opened': now, 'last_seen': now},
                   {'id': 7, 'key': 'down:usb-handoff', 'what': 'usb-handoff is exited', 'opened': now, 'last_seen': now}],
               'temps': {'cpu': 50}, 'disk': [{'free': 2e12, 'total': 4e12}]}, f)

print('\n--- KIT_KIND unset: the Manager as before ---')
full()
check('usb_only() is False', not kit_kind.usb_only())
code, html = page('general')
check('the General tab opens', code == 200)
check('the Winlink (Pat) card is there', 'id="patCard"' in html and 'Winlink (Pat)' in html)
check('the Shelter Feed tab is there', 'tab=updates' in tab_bar(html) and 'Shelter Feed' in tab_bar(html)
      and 'id="tab-updates"' in html)
check('Send messages by offers Pat and USB stick', 'id="sendByPat"' in html and 'id="sendByUsb"' in html)
check('the website title card is there', 'id="siteTitleCard"' in html)
code, html = page('wiki')
check('Offline Resources keeps the library, documents, translator and weather radio cards',
      all(('id="%s"' % c) in html for c in ('documentsCard', 'speechCard', 'noaaCard', 'recoveryCard')))
code, html = page('system')
check('System keeps the certificate and network admin cards', 'id="certCard"' in html and 'id="networkAdmin"' in html)
box = problems_box(html)
check('System problems name Pat and the library (they are expected here)', 'pat is exited' in box
      and 'kiwix_shelf_medical' in box and 'libretranslate' in box, box[:400])

print('\n--- KIT_KIND=usb: the USB-stick-only Pi kit ---')
usb()
check('usb_only() reads KIT_KIND each time', kit_kind.usb_only())
for tab in TABS:
    code, html = page(tab)
    check('the %s tab still opens (200)' % tab, code == 200, code)
    check('  ... and has no card for a program that is not there (%s)' % tab,
          not [c for c in CARDS_GONE if c in html], [c for c in CARDS_GONE if c in html])
    check('  ... no Shelter Feed tab, no Pat link', 'tab=updates' not in tab_bar(html) and 'Shelter Feed' not in tab_bar(html)
          and 'id="tab-updates"' not in html and 'href="/pat/"' not in html)
code, html = page('updates')
check('the old Shelter Feed address still opens, on General', code == 200 and 'id="tab-updates"' not in html
      and re.search(r'tab-pane show active" id="tab-general"', html) is not None)

code, html = page('general')
check('a Call sign card instead of the Pat card', 'id="callCard"' in html and 'id="stationCall"' in html
      and '</i> Winlink (Pat)</strong>' not in html)
check('no tactical call (it lives in Pat)', 'name="tactical_call"' not in html)
check('no Pat badges', 'Pat not running' not in html and 'id="patBadge"' not in html)
m = re.search(r'id="sendBy".*?</div>\s*</div>', html, re.S)
card = m.group(0) if m else ''
check('Send messages by says USB stick, with no choice', 'Messages leave by: USB stick' in card
      and 'This kit sends by USB stick only' in card and 'id="sendByPat"' not in card and 'name="enabled"' not in card, card[:500])
check('... the Pat choice is shown greyed, with the reason (31 Oct)', 'Pat (radio): not on this kit' in card
      and re.search(r'<fieldset class="mb-1" disabled>', card) is not None)

code, html = page('wiki')
check('Offline Resources keeps the Recovery Kit', 'id="recoveryCard"' in html)
code, html = page('waiting')
check('Waiting to Send has no "Pat not running" badges', 'pat-down' not in html and 'Pat not running' not in html)
code, html = page('system')
box = problems_box(html)
check('System problems: nothing about Pat, the library, the translator or the certificate',
      not re.search(r'pat is|/pat/|kiwix|libretranslate|library-helper|certificate', box, re.I), box[:600])
check('... but a real problem on this kit is still listed', 'usb-handoff is exited' in box, box[:600])
check('the health card does not list them as stopped', 'kiwix_shelf_medical' not in html and 'libretranslate' not in html)

print('\n--- KIT_KIND=usb: messages go the USB route ---')
with app.app_context():
    check('the hand-off counts as on', handoff_view.enabled() and handoff_view.skip_pat())
    check('PAT_SEND_ON_SAVE counts as off', not kit_kind.pat_send_on_save({'PAT_SEND_ON_SAVE': True}))
r = client.post('/manager/handoff/settings', data={'enabled': 'off'})
with app.app_context():
    check('asking for Pat changes nothing', r.status_code in (302, 303) and handoff_view.enabled())
set_mode('single')
before_forms, before_out = len(pat.forms), len(pat.outbox)
with app.app_context():
    before_usb = len(handoff_view.waiting_public())
r = file_message(name='Usb Only')
with app.app_context():
    after_usb = len(handoff_view.waiting_public())
check('a public message is filed', r.status_code == 200, r.status_code)
check('... it is kept for the USB stick', after_usb == before_usb + 1, (before_usb, after_usb))
check('... and nothing went to Pat', len(pat.forms) == before_forms and len(pat.outbox) == before_out)


print('\n--- AGENCY_FORMS=no: a public-only kit (30 Oct 2026) ---')
usb()
os.environ['AGENCY_FORMS'] = 'no'
check('agency_forms() is False', not kit_kind.agency_forms())
with client.session_transaction() as s:
    s.clear()
for path in ('/', '/agency/signin'):
    r = client.get(path)
    body = r.get_data(as_text=True)
    check('visitor at %s: told it is not offered, pointed to Send a message' % path,
          r.status_code == 403 and 'not offered at this shelter' in body and '/send' in body, r.status_code)
r = client.post('/save_text', data={})
check('visitor saving an agency form: refused, not saved', r.status_code == 403, r.status_code)
r = client.get('/send')
check('the public Send a message form still opens', r.status_code == 200, r.status_code)
login()
r = client.get('/')
check('a signed-in operator can still open the forms list', r.status_code == 200, r.status_code)
code, html = page('agency')
check('Served Agency tab says they are not offered here', 'not offered at this' in html)
os.environ['AGENCY_FORMS'] = 'yes'
with client.session_transaction() as s:
    s.clear()
r = client.get('/')
check('AGENCY_FORMS=yes: a visitor goes to the agency sign-in as before', r.status_code == 302 and 'agency/signin' in r.headers.get('Location', ''), r.status_code)
os.environ.pop('AGENCY_FORMS', None)
code, html = page('agency')
login()
code, html = page('agency')
check('unset: no "not offered" note', 'not offered at this' not in html)

print('\n--- back to a full kit ---')
full()
code, html = page('general')
check('the Pat card is back', 'id="patCard"' in html and 'id="callCard"' not in html)

print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
