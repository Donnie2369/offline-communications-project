"""System tab and the other changes of 2026-10-18 22:34 : System tab, times in UTC or
local everywhere, hover text on the health tiles, website certificate and Renew now, tighter
Kit clock and Backups, weather radio settings under each source, the event in the Current
Events heading, and re-encoding no longer called "stuck".

    python3 tests/test_system_20261018.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import cert_helper  # noqa: E402
import cert_view  # noqa: E402
import zim_maker  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def flashes():
    with client.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


def pane(html, key):
    start = html.index('id="tab-%s"' % key)
    nxt = html.find('class="tab-pane', start + 10)
    return html[start:nxt if nxt != -1 else len(html)]


def nowz(delta=0):
    return (datetime.now(timezone.utc) + timedelta(seconds=delta)).strftime('%Y-%m-%dT%H:%M:%SZ')


login()
with app.app_context():
    NW = os.path.join(manager_settings.data_folder(), 'netwatch')
    CERT = cert_view.folder()
os.makedirs(NW, exist_ok=True)
with open(os.path.join(NW, 'status.json'), 'w') as f:
    json.dump({'at': nowz(), 'internet': True, 'cert_days': 31.6,
               'containers': [{'name': 'winlink-forms', 'state': 'running'}, {'name': 'nginx', 'state': 'running'},
                              {'name': 'auxcomm-certbot-1', 'state': 'exited'},
                              {'name': 'zim-maker-job-c5a99b7e7e10', 'state': 'running'}],
               'pages': [{'path': '/', 'ok': True}, {'path': '/info/', 'ok': True}, {'path': '/forms/send', 'ok': False}],
               'temps': {'cpu': 55}, 'disk': [{'free': 2e12, 'total': 4e12}]}, f)

print('\n--- the System tab ---')
html = client.get('/manager?tab=system').get_data(as_text=True)
system, general = pane(html, 'system'), pane(html, 'general')
check('a System tab in the tab bar', 'bi-cpu"></i> System' in html and 'tab=system' in html)
check('it holds health, clock, certificate, network admin, backups and clearing out',
      all(('id="%s"' % i) in system for i in ('netwatchCard', 'timeCard', 'certCard', 'networkAdmin', 'backupCard', 'purgeCard')))
check('General keeps the day-to-day cards only', 'id="netwatchCard"' not in general and 'id="backupCard"' not in general
      and 'This site' in general and 'id="handoff"' in general and 'id="noaaCard"' not in general)   # NOAA moved 26 Oct; This site 28 Oct
r = client.post('/manager', data={'section': 'units', 'units': 'imperial'})
check('the C/F buttons come back to the System tab', 'tab=system' in r.headers.get('Location', ''))
r = client.post('/manager/time-display', data={'time_display': 'utc'})
check('so do UTC/Local', 'tab=system' in r.headers.get('Location', ''))
flashes()

print("\n--- What's working (2026-10-19: replaces the services and pages tiles) ---")
box = system[system.index("What's working"):][:4000]
check('the certificate renewer and copy jobs are not counted as containers', 'containers running 2/2' in box, box[:400])
check('pages answering is in the heading too', 'pages answering 2/3' in box)
check('hover text says what is counted and what is left out',
      'title="The programs that make up the server' in system and 'Not counted: the nightly certificate renewer' in system
      and 'zim-maker-job-c5a99b7e7e10' in system and 'Not answering: /forms/send' in system)
check('one line per thing people use, green when working', re.search(r'bi-check-circle-fill text-success"></i> Served-agency forms and Manager', box) is not None)
check('the public form shows red, with the page that failed', re.search(r'bi-x-circle-fill text-danger"></i> Public message form <span class="text-danger">\(page not answering: /forms/send\)', box) is not None, box)
check('the website line is green', re.search(r'text-success"></i> Website and Current Events', box) is not None)
check('hottest part and certificate tiles have hover text too', 'title="The warmest temperature sensor' in system
      and 'title="Days until the website' in system)

print('\n--- website certificate ---')
card = system[system.index('id="certCard"'):][:6000]
check('days left and the date it runs out', '32 days left' in card and 'Good until' in card)
check('without the helper, Renew now is off and says why', 'certificate helper is not running' in card
      and re.search(r'<button type="submit" class="btn btn-sm btn-outline-primary"\s+title="[^"]*"\s+disabled', card))
with open(os.path.join(CERT, 'alive.json'), 'w') as f:
    json.dump({'at': nowz(), 'docker': True}, f)
card = pane(client.get('/manager?tab=system').get_data(as_text=True), 'system')
card = card[card.index('id="certCard"'):][:6000]
check('with the helper running, Renew now is on, with a confirmation', 'not running' not in card and 'confirm(' in card
      and re.search(r'title="Get a new certificate now[^"]*"\s*>', card))
login('operator')
client.post('/manager/cert/renew')
check('an operator cannot renew', any('Only an admin' in m for m in flashes()) and not os.path.exists(os.path.join(CERT, 'request.json')))
login()
r = client.post('/manager/cert/renew')
req = json.load(open(os.path.join(CERT, 'request.json')))
check('an admin asks for it: the request is left for the helper', req['by'] == 'tester' and 'certCard' in r.headers['Location'])
client.post('/manager/cert/renew')
check('not twice at once', any('already under way' in m for m in flashes()))


class FakeDocker:
    def __init__(self, exit_code=0, log='Congratulations, all renewals succeeded'):
        self.exit_code, self.log, self.calls, self.created = exit_code, log, [], None

    def available(self):
        return True

    def image_present(self, image):
        return True

    def create(self, name, config):
        self.created = config
        return 'cid1'

    def start(self, cid):
        pass

    def inspect(self, cid):
        return {'State': {'Running': False, 'ExitCode': self.exit_code}}

    def logs(self, cid, tail=40):
        return self.log

    def stop(self, cid):
        pass

    def remove(self, cid):
        self.calls.append('remove')

    def _call(self, method, url, body=None, timeout=30):
        self.calls.append((method, url))
        if url.endswith('/exec'):
            return 201, b'{"Id": "e1"}'
        if url.endswith('/json'):
            return 200, b'{"ExitCode": 0}'
        return 200, b''


cert_helper.STATE = CERT
os.remove(os.path.join(CERT, 'request.json'))
fake = FakeDocker()
st = cert_helper.renew(fake, {'by': 'tester', 'at': nowz()}, sleep=lambda s: None)
check('the helper runs the nightly renewal, forced, with the same folders',
      fake.created['Cmd'][:2] == ['renew', '--force-renewal'] and '--dns-cloudflare' in fake.created['Cmd']
      and any(b.endswith(':/etc/letsencrypt') for b in fake.created['HostConfig']['Binds'])
      and any(b.endswith(':/cloudflare:ro') for b in fake.created['HostConfig']['Binds']))
check('then reloads nginx and tidies up', st['ok'] and ('POST', '/containers/nginx/exec') in fake.calls and 'remove' in fake.calls
      and 'nginx reloaded' in st['text'])
card = pane(client.get('/manager?tab=system').get_data(as_text=True), 'system')
card = card[card.index('id="certCard"'):][:6000]
check('the card says it worked, and Renew now waits a day', 'Renewed.' in card and 'available again after' in card
      and re.search(r'title="Get a new certificate now[^"]*"\s+disabled', card))
client.post('/manager/cert/renew')
check('a second renewal the same day is refused (5 a week limit)', any('5 a week' in m for m in flashes()))
st = cert_helper.renew(FakeDocker(1, 'Error: too many certificates (5) already issued for this exact set'), {'by': 'tester'},
                       sleep=lambda s: None)
check('a refusal from Let\'s Encrypt is said plainly', not st['ok'] and 'weekly limit' in st['text'])
st = cert_helper.renew(FakeDocker(1, 'Failed to resolve acme-v02.api.letsencrypt.org: connection refused'), {'by': 'tester'},
                       sleep=lambda s: None)
check('no internet is said plainly', not st['ok'] and 'no internet' in st['text'])

print('\n--- times in UTC or local everywhere on the Manager ---')
with app.app_context():
    BKD = os.path.join(manager_settings.data_folder(), 'backup')
os.makedirs(BKD, exist_ok=True)
with open(os.path.join(BKD, 'status.json'), 'w') as f:
    json.dump({'updated': nowz(), 'backups': [{'name': 'system-backup-20261018-2227Z.tar.gz', 'bytes': 1, 'made': '2026-10-18T22:27:00Z',
                                               'by': 'admin', 'warnings': [], 'missing': []},
                                              {'name': 'system-backup-20261018-0508Z.tar.gz', 'bytes': 1, 'made': '2026-10-18T05:08:00Z',
                                               'by': 'admin', 'warnings': [], 'missing': []}]}, f)
html = client.get('/manager?tab=system').get_data(as_text=True)
system = pane(html, 'system')
check('backup times are marked', '<span class="ktime" data-utc="2026-10-18T22:27:00Z">2026-10-18 22:27 UTC</span>' in system)
check('a time inside a drop-down is marked too', 'class="ktime" data-utc="2026-10-18T05:08:00Z">2026-10-18 05:08 UTC' in system)
check('health card times are marked', 'Last check <span class="ktime"' in system)
check('the page script handles drop-downs and "(UTC)" headings', '.ktzh:not([data-local])' in html and 'utcText' in html)
src = ''.join(open(os.path.join(HERE, '..', 'templates', p), encoding='utf-8').read()
              for p in ('backup/_card.html', 'backup/_data_box.html', 'backup/_drives.html', 'netwatch/_card.html',
                        'time/_card.html', 'noaa/_card.html', 'library/_panel.html', 'recovery/_panel.html',
                        'media/_card.html', 'documents/_card.html', 'downloads/_bar.html', 'handoff/_card.html',
                        'agency/_card.html', 'rri_batch/console.html'))
left = re.findall(r'\{\{[^}]*\}\}\s?(?:UTC|Z)\b', src)
check('no time on those cards is still written as fixed UTC', not left, left[:5])

print('\n--- Kit clock and Backups are tighter ---')
tc = open(os.path.join(HERE, '..', 'templates', 'time', '_card.html'), encoding='utf-8').read()
check('Kit clock labels and values sit side by side', '.kv { display: grid; grid-template-columns: max-content 1fr' in tc
      and '<dl class="kv small mb-2">' in tc and 'col-sm-' not in tc[tc.index('<dl'):tc.index('</dl>')])
bk = system[system.index('id="backupCard"'):]
check('Backups: explanations fold away, buttons stay', '<summary>About system backups</summary>' in bk
      and 'the drives work</summary>' in bk and 'id="deviceSettings"' in bk     # 27 Dec: the laptop helper only where it is
      and 'System backup</button>' in bk)

print('\n--- weather radio: each source\'s settings under it ---')
gen = pane(client.get('/manager?tab=wiki').get_data(as_text=True), 'wiki')   # NOAA card on Offline Resources (29 Oct)
noaa = gen[gen.index('noaa.save_settings') if 'noaa.save_settings' in gen else gen.index('/manager/noaa'):]
radio = noaa[noaa.index('data-src="radio"'):noaa.index('id="noaaNet"')]
net = noaa[noaa.index('data-src="internet"'):]
net = net[:net.index('</form>')]
check('state, county, station, gain and the station-list check under Radio',
      all(x in radio for x in ('id="noaaState"', 'id="noaaCounty"', 'id="noaaStation"', 'id="noaaGain"', 'Check for station list updates')))
check('stream, fallback, own addresses and Test the streams under Internet',
      all(x in net for x in ('id="noaaChoice"', 'id="noaaFallback"', 'name="custom"', 'Test the internet streams')))
first_button = re.search(r'<button[^>]*>', noaa).group(0)
check('Enter in a box still saves (first button is Save)', 'title="Save"' in first_button and 'formaction' not in first_button)

print('\n--- the event in the Current Events heading ---')
PAGES = tempfile.mkdtemp(prefix='grav-pages-')
MODULAR = ("---\ntitle: 'Current Event - None'\nshow_sidebar: true\ncontent:\n    items: '@self.children'\n"
           "    order:\n        by: date\n        dir: desc\n---\n\nIn the event of an emergency, the latest information available will be added here.\n\n"
           "Some body text with title: in it.\n")
open(os.path.join(PAGES, 'modular.md'), 'w').write(MODULAR)
app.config['UPDATES_PAGES_DIR'] = PAGES
upd = pane(client.get('/manager?tab=updates').get_data(as_text=True), 'updates')
check('a Current event box on the Shelter Feed tab, showing the heading now',
      'id="currentEvent"' in upd and 'No event is set' in upd)
client.post('/manager/updates/event', data={'event': '6.7 Northridge Earthquake'})
page = open(os.path.join(PAGES, 'modular.md')).read()
check('the heading now reads the event', 'title: "Current Event - 6.7 Northridge Earthquake"' in page, page[:120])
EXPECT = MODULAR.replace("title: 'Current Event - None'", 'title: "Current Event - 6.7 Northridge Earthquake"').replace(
    "        dir: desc\n---", "        dir: desc\nshow_title: '0'\nmenu: 'Current Event'\n---").replace(   # menu line since 22 Oct
    "added here.\n", "added here.\n\n# Current Event - 6.7 Northridge Earthquake\n")
check('the sentence first, then the heading under it; Grav\'s own title display off; nothing else changed',
      page == EXPECT, repr(page))
upd = pane(client.get('/manager?tab=updates').get_data(as_text=True), 'updates')
check('the box shows it, with Clear', 'value="6.7 Northridge Earthquake"' in upd and 'value="clear"' in upd)
client.post('/manager/updates/event', data={'event': 'Fire"\nshow_sidebar: false <b>{{x}}</b>'})
page = open(os.path.join(PAGES, 'modular.md')).read()
check('odd typing cannot break the page header', [l for l in page.split('\n') if l.startswith('show_sidebar')] == ['show_sidebar: true'] and '<b>' not in page and '{{' not in page
      and page.split('\n')[1].startswith('title: "Current Event - Fire\\"'), repr(page[:160]))
client.post('/manager/updates/event', data={'action': 'clear'})
page = open(os.path.join(PAGES, 'modular.md')).read()
check('Clear puts None back, in the title and the heading', 'title: "Current Event - None"' in page
      and '# Current Event - None' in page and page.count('# Current Event') == 1 and page.count('show_title') == 1, repr(page))
flashes()
client.post('/manager/updates/event', data={'event': '   '})
check('an empty event is refused (Clear is the way)', any('Clear' in m for m in flashes()))
with client.session_transaction() as s:
    s.clear()
r = client.post('/manager/updates/event', data={'event': 'x'})
check('needs the Manager login', r.status_code == 302 and '/login' in r.headers['Location'])
login()

print('\n--- a YouTube copy re-encoding is working, not stuck ---')
ZW = tempfile.mkdtemp(prefix='zim-')
cfg = zim_maker.Config({'ZIM_STATE_DIR': os.path.join(ZW, 'state'), 'ZIM_WORK': os.path.join(ZW, 'work'),
                        'ZIM_LIBRARY': ZW, 'ZIM_STALL_MINUTES': '30', 'ZIM_HEALTH_SECONDS': '60'})


class LogDocker:
    def __init__(self):
        self.tail = ''

    def logs(self, cid, tail=40):
        return self.tail


clock = [1000000.0]
ld = LogDocker()
maker = zim_maker.Maker(cfg, docker=ld, clock=lambda: clock[0])
job = {'id': 'j1', 'title': 'Gunsmith', 'kind': 'youtube', 'container': 'c1', 'progress': {'done': 8}}
ld.tail = '[download] 100% of 2.82GiB\n[Merger] Merging formats\nINFO:Reencode video to /output/tmp/x/video.webm\n'
for minute in range(0, 95, 1):
    clock[0] += 60
    maker.check_health(job)
check('an hour and a half of re-encoding is not called stuck', not (job.get('health') or {}).get('level'), job.get('health'))
check('the card is told it is re-encoding', 'Re-encoding a video' in job.get('activity', ''))
for minute in range(0, 130):
    clock[0] += 60
    maker.check_health(job)
check('three hours on one video, then half an hour more, is called stuck', (job.get('health') or {}).get('level') == 'stuck')
ld.tail += '[youtube] Extracting URL: q8N5HXved7k\n[download] 1.0% of 2.82GiB\n'
job['progress']['done'] = 9
clock[0] += 60
maker.check_health(job)
check('downloading again clears it', not (job.get('health') or {}).get('level') and 'activity' not in job)

print('\n--- every new button has hover text ---')
untitled = []
for name in ('cert/_card.html', 'noaa/_card.html', 'backup/_card.html', 'manager.html', 'netwatch/_card.html'):
    t = open(os.path.join(HERE, '..', 'templates', name), encoding='utf-8').read()
    for m in re.finditer(r'<(button|a)\b([^>]*)>', t):
        if m.group(1) == 'a' and 'btn' not in m.group(2):
            continue
        if 'title=' not in m.group(2) and 'data-bs-toggle="tab"' not in m.group(2):
            untitled.append('%s:%d' % (name, t[:m.start()].count('\n') + 1))
check('none without', not untitled, untitled)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
