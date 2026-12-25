"""Manager, 22 Oct 2026: the website title (General tab), the tactical call written to Pat, the Station on
duty placeholders, and the pop-up's Wi-Fi label.

    python3 tests/test_manager_20261022.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import cert_helper  # noqa: E402
import captive_portal  # noqa: E402
import manager_settings  # noqa: E402,F811
import outbox_view  # noqa: E402,F811
import pat_tactical  # noqa: E402
import site_title  # noqa: E402

# --- stand-in website files (as on the QTH) ------------------------------------------------------------
G = tempfile.mkdtemp(prefix='grav-')
os.makedirs(os.path.join(G, 'config'))
os.makedirs(os.path.join(G, 'home'))
SITE = os.path.join(G, 'config', 'site.yaml')
HOME = os.path.join(G, 'home', 'default.md')
open(SITE, 'w').write("title: 'KJ6TTN''s Civil Defense Project'\ndefault_lang: en\nauthor:\n  name: 'Joe Bloggs'\n"
                      "metadata:\n  description: 'KJ6TTN''s Civil Defense Project'\nsummary:\n  enabled: true\n")
open(HOME, 'w').write("---\ntitle: 'KJ6TTN''s Civil Defense Project'\nbody_classes: 'title-center title-h1h2'\n"
                      "show_title: '1'\n---\n\n<p>title: not front matter</p>\n")
site_title.CONFIG, site_title.HOME = SITE, HOME


def login(role='admin', name='tester'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = name


login()
print('\n--- the website title ---')
now = site_title.current()
check('reads the title as the website has it now', now == {'title': "KJ6TTN's Civil Defense Project",
                                                          'heading': "KJ6TTN's Civil Defense Project",
                                                          'readable': True}, now)
html = client.get('/manager?tab=general').get_data(as_text=True)
check('General tab has the Website title card, filled in', 'id="siteTitleCard"' in html
      and 'value="KJ6TTN&#39;s Civil Defense Project"' in html, html[html.find('siteTitleCard'):][:600])
r = client.post('/manager', data={'section': 'site_title', 'site_title': "Simi Valley's Shelter Info"})
site = open(SITE).read()
home = open(HOME).read()
check('saved: browser tab title', "title: 'Simi Valley''s Shelter Info'" in site.splitlines()[0], site)
check('saved: search description too', "  description: 'Simi Valley''s Shelter Info'" in site, site)
check('saved: home page heading', "title: 'Simi Valley''s Shelter Info'" in home.splitlines()[1], home)
check('every other line kept', 'default_lang: en' in site and "name: 'Joe Bloggs'" in site
      and 'enabled: true' in site and "body_classes: 'title-center title-h1h2'" in home
      and '<p>title: not front matter</p>' in home)
check('the original files are kept once', open(SITE + '.before-title').read().startswith("title: 'KJ6TTN''s")
      and open(HOME + '.before-title').read().count('KJ6TTN') == 1)
with app.app_context():
    st = manager_settings.load()
check('settings: title, by, when', st['site_title'] == "Simi Valley's Shelter Info" and st['site_title_changed_by'] == 'tester'
      and st['site_title_changed_at'], st)
msg = client.get('/manager').get_data(as_text=True)
check('says what changed', 'Website title is now' in msg and 'home page heading' in msg)
client.post('/manager', data={'section': 'site_title', 'site_title': 'Second <b>title</b>'})
check('refuses angle brackets; nothing changed', "Simi Valley''s Shelter Info" in open(SITE).read())
client.post('/manager', data={'section': 'site_title', 'site_title': ''})
check('refuses an empty title', "Simi Valley''s Shelter Info" in open(SITE).read())
login('operator', 'op1')
client.post('/manager', data={'section': 'site_title', 'site_title': 'Operator title'})
check('only an admin can change it', 'Operator title' not in open(SITE).read())
html = client.get('/manager?tab=general').get_data(as_text=True)
check('an operator sees it greyed out', 'id="siteTitle"' in html and 'disabled' in html[html.find('id="siteTitle"'):][:400])
login()
site_title.HOME = os.path.join(G, 'missing', 'default.md')
html = client.get('/manager?tab=general').get_data(as_text=True)
check('files not mounted: the card says so instead of failing', "can&#39;t be read from here" in html or "can't be read from here" in html)
site_title.HOME = HOME

print('\n--- the tactical call, written to Pat ---')
cfg_path = os.path.join(pat.data_dir, 'config.json')
json.dump({'mycall': 'XXFFDD', 'secure_login_password': 'keep-me',
           'auxiliary_addresses': ['OLDTAC:secretpw', 'SECOND'], 'listen': ['telnet', 'http']},
          open(cfg_path, 'w'), indent=4)
pat_tactical.CONFIG = cfg_path
with app.app_context():
    print('  (Pat folder: %s)' % pat_pickup.data_dir())
    check('the card shows Pat\'s tactical call', outbox_view.pat_tactical_addresses() == ['OLDTAC', 'SECOND'])
html = client.get('/manager').get_data(as_text=True)
check('admin: the tactical call is a box to type in', 'name="tactical_call"' in html and 'value="OLDTAC"' in html)
client.post('/manager', data={'section': 'station', 'station_call': 'W1AW', 'origin_place': 'Newington CT',
                              'tactical_call': 'shelter-1'})
cfg = json.load(open(cfg_path))
check('written to Pat: first address replaced', cfg['auxiliary_addresses'] == ['SHELTER-1', 'SECOND'], cfg)
check('the old address\'s password is not carried to the new one', 'secretpw' not in json.dumps(cfg))
check('every other Pat setting kept', cfg['mycall'] == 'XXFFDD' and cfg['secure_login_password'] == 'keep-me'
      and cfg['listen'] == ['telnet', 'http'])
backups = [n for n in os.listdir(pat.data_dir) if n.startswith('config.json.before-tactical-')]
check('the old Pat settings are kept', len(backups) == 1
      and 'OLDTAC:secretpw' in open(os.path.join(pat.data_dir, backups[0])).read(), backups)
with app.app_context():
    pstate = os.path.join(manager_settings.data_folder(), 'pat')
req = json.load(open(os.path.join(pstate, 'request.json')))
check('Pat restart asked of the helper', req['action'] == 'restart' and req['by'] == 'tester'
      and 'OLDTAC -> SHELTER-1' in req['why'], req)
with app.app_context():
    check('the call sign and place saved as before', manager_settings.load()['station_call'] == 'W1AW'
          and manager_settings.load()['origin_place'] == 'NEWINGTON CT')
msg = client.get('/manager').get_data(as_text=True)
check('says Pat is restarting', 'Pat is restarting' in msg)
check('same address again: keeps its password, no new copy', pat_tactical.new_aux(['TAC:pw', 'X'], 'TAC') == ['TAC:pw', 'X'])
check('cleared: removes only the first', pat_tactical.new_aux(['TAC:pw', 'X'], '') == ['X'])
check('no duplicate if it was further down', pat_tactical.new_aux(['A', 'B'], 'B') == ['B'])
os.remove(os.path.join(pstate, 'request.json'))
login('operator', 'op1')
client.post('/manager', data={'section': 'station', 'station_call': 'W1AW', 'origin_place': 'Newington CT',
                              'tactical_call': 'OTHER'})
check('an operator cannot change it', json.load(open(cfg_path))['auxiliary_addresses'][0] == 'SHELTER-1')
html = client.get('/manager').get_data(as_text=True)
check('an operator sees it read-only', 'name="tactical_call"' not in html and 'SHELTER-1' in html)
login()
client.post('/manager', data={'section': 'station', 'station_call': 'W1AW', 'origin_place': 'Newington CT',
                              'tactical_call': 'bad call!'})
check('a bad tactical call is refused, Pat untouched', json.load(open(cfg_path))['auxiliary_addresses'][0] == 'SHELTER-1')
check('saving the same call again does not touch Pat', not os.path.exists(os.path.join(pstate, 'request.json')) and
      (client.post('/manager', data={'section': 'station', 'station_call': 'W1AW', 'origin_place': 'X',
                                     'tactical_call': 'SHELTER-1'}) and not os.path.exists(os.path.join(pstate, 'request.json'))))

print('\n--- the helper restarts Pat ---')


class FakeDocker:
    def __init__(self, running=True):
        self.calls, self.running = [], running

    def _call(self, method, url, body=None, timeout=30):
        self.calls.append((method, url))
        return 204, b''

    def inspect(self, cid):
        return {'State': {'Running': self.running, 'Restarting': False}}

    def logs(self, cid, tail=40):
        return 'pat: bad config line 3'


cert_helper.PAT_STATE = pstate
d = FakeDocker()
out = cert_helper.restart_pat(d, req, sleep=lambda s: None)
check('restarts the pat container', ('POST', '/containers/pat/restart?t=10') in d.calls and out['ok'], out)
st = pat_tactical.restart_status(pstate)
check('status for the card', st['state'] == 'done' and st['ok'] and 'restarted' in st['text'])
html = client.get('/manager').get_data(as_text=True)
check('the card shows Pat restarted', 'Pat: Pat restarted with the new settings.' in html)
out = cert_helper.restart_pat(FakeDocker(running=False), req, sleep=lambda s: None)
check('Pat not running after: says so, with its last lines', not out['ok'] and 'bad config' in out['log'])

print('\n--- Station on duty placeholders ---')
app.config['RRI_STATION_CALL'] = ''
app.config['RRI_ORIGIN_PLACE'] = ''
with app.app_context():
    manager_settings.save({'station_call': '', 'origin_place': ''})
html = client.get('/manager').get_data(as_text=True)
check('nothing set: obvious examples, and NOCALL said plainly (This site, 2026-10-28)', 'none: messages say NOCALL' in html
      and 'e.g. SIMI VALLEY CA' in html)
check('no KJ6TTN pretending to be set', 'placeholder="KJ6TTN"' not in html and 'e.g. KJ6TTN' not in html)
app.config['RRI_STATION_CALL'] = 'KJ6TTN'
html = client.get('/manager').get_data(as_text=True)
check('a station default: shown as the default', 'station default: KJ6TTN' in html)

print('\n--- the pop-up\'s Wi-Fi label ---')
with app.app_context():
    folder = manager_settings.data_folder()
os.environ['CAPTIVE_STATE_DIR'] = os.path.join(folder, 'captive')
os.environ['RRI_STATION_CALL'] = ''
with app.app_context():
    manager_settings.save({'station_call': 'W6XYZ'})
check('the call on duty', captive_portal.station_label() == 'W6XYZ', captive_portal.station_label())
with app.app_context():
    manager_settings.save({'station_call': ''})
os.environ['RRI_STATION_CALL'] = 'kj6ttn'
check('else the station default', captive_portal.station_label() == 'KJ6TTN')
os.environ['RRI_STATION_CALL'] = ''
check('else nothing (no made-up call)', captive_portal.station_label() == '')
tpl = open(os.path.join(APP_ROOT, 'templates', 'captive', 'welcome.html')).read()
check('the template has no call sign typed in (22 Nov 2026: the project line comes from the code)', 'KJ6TTN' not in tpl and '{{ project }}' in tpl)

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
