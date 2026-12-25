"""Batch 2026-10-19: full backup button, version, shared-system notice, Pat link, captive simple link,
ZIM maker disk guard and lighter copies, old-device pages.

    python3 tests/test_batch_20261019.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import backup_view  # noqa: E402
import zim_maker  # noqa: E402

with app.app_context():
    BK = backup_view.folder()

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'

GB = 1000 ** 3
print('\n--- System tab ---')
with open(os.path.join(BK, 'data_status.json'), 'w') as f:
    json.dump({'state': 'idle', 'updated': '2026-10-19T15:00:00Z', 'drive': {'connected': True, 'size': 2000 * GB, 'free': 900 * GB},
               'set': {'id': 'AB12CD', 'count': 1, 'need': 900 * GB, 'capacity': 1800 * GB, 'fits': True, 'short_by': 0,
                       'unplaced': [], 'too_big': [], 'biggest': 300 * GB,
                       'drives': [{'number': '1', 'label': 'Big', 'size': 2000 * GB, 'planned': 900 * GB, 'units': 9,
                                   'waiting': 0, 'waiting_bytes': 0, 'connected': True, 'free': 900 * GB,
                                   'seen': '2026-10-19T15:00:00Z', 'where': 'backup-drive'}]}, 'found': []}, f)
with open(os.path.join(BK, 'status.json'), 'w') as f:
    json.dump({'state': 'idle', 'updated': '2026-10-19T15:00:00Z', 'backups': [],
               'full_last': {'at': '2026-10-19T14:00:00Z', 'by': 'opuser', 'system': 'system-backup-20261019-1400Z.tar.gz',
                             'drives': ['1']}}, f)
html = client.get('/manager?tab=system').get_data(as_text=True)
VER = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'VERSION')).read().strip()
check('the software version shows on the System tab, and at the bottom of the page (5 Nov 2026)', ('Software version ' + VER) in html and 'id="versionFooter"' in html)
check('a Full backup (system + data) button, enabled with a drive plugged in',
      'Full backup (system + data)' in html and '/manager/backup/full' in html)
check('the last full backup is shown', 'Last full backup' in html and 'opuser' in html)
check('the direct Pat address is gone from the Network admin card', '192.168.208.83:8080' not in html)

print('\n--- Full backup request ---')
for n in ('request.json', 'data_request.json'):
    if os.path.exists(os.path.join(BK, n)):
        os.remove(os.path.join(BK, n))
client.post('/manager/backup/full')
req = json.load(open(os.path.join(BK, 'request.json')))
check('pressing it leaves a "full" request for the backup helper', req['action'] == 'full' and req['by'] == 'tester', req)
client.post('/manager/backup/full')
check('pressing it again while waiting does not queue a second one',
      json.load(open(os.path.join(BK, 'request.json')))['at'] == req['at'])
os.remove(os.path.join(BK, 'request.json'))
with client.session_transaction() as s:
    s['role'] = 'operator'
r = client.post('/manager/backup/full')
check('operators cannot start it', not os.path.exists(os.path.join(BK, 'request.json')))
with client.session_transaction() as s:
    s['role'] = 'admin'

print('\n--- shared, public system notice ---')
tpl = os.path.join(HERE, '..', 'templates')
for name in ('documents/_card.html', 'media/_card.html', 'library/_panel.html'):
    check('notice where files are added: %s' % name, "_share_notice.html" in open(os.path.join(tpl, name)).read())
note = open(os.path.join(tpl, '_share_notice.html')).read()
check('the notice says it is shared and public', 'Shared, public system' in note and 'willing to share' in note)
nginx = open(os.path.join(HERE, '..', '..', 'nginx', 'nginx.conf')).read()
check('File Browser gets the same notice (nginx)', 'kjShareNote' in nginx)

print('\n--- ZIM maker ---')


class FakeCfg:
    library = '/'
    min_free = 20 * GB


paused = []
fake = types.SimpleNamespace(cfg=FakeCfg(), free_bytes=lambda: 10 * GB, log=lambda *a, **k: None)


def fake_pause(job, pause, by='', everything=False):
    paused.append(by)
    job['paused'] = True


fake._pause = fake_pause
job = {'title': 'Big channel', 'state': 'running', 'container': 'c1'}
os.environ['MESSAGE_RESERVE_GB'] = '50'
zim_maker.Maker.disk_guard(fake, job)
check('a running copy is paused when the disk drops below the room kept for messages',
      paused == ['disk'] and job['health']['code'] == 'disk' and 'nearly full' in job['health']['text'], job)
fake.free_bytes = lambda: 500 * GB
job2 = {'title': 'Small', 'state': 'running', 'container': 'c2'}
zim_maker.Maker.disk_guard(fake, job2)
check('with room to spare it carries on', 'paused' not in job2 and len(paused) == 1)
os.environ['MESSAGE_RESERVE_GB'] = '1'
fmt = zim_maker.yt_format(360)
check('YouTube: H.264 first (360p, then any height) before anything else',
      fmt.index('height<=360][vcodec^=avc1]') < fmt.index('bv*[vcodec^=avc1]') < fmt.index('vcodec!^=av01'))
src = open(zim_maker.__file__).read()
check('websites: no autoplay of videos, 30 s per page, size limit, lower CPU priority',
      "'--behaviors', 'autofetch,autoscroll,siteSpecific'" in src and "'--behaviorTimeout', '30'" in src
      and "'--sizeSoftLimit'" in src and "'CpuShares': 256" in src)

print('\n--- old phones and tablets ---')
cap = client.get('/captive/welcome')
info = os.path.join(HERE, '..', '..', 'site', 'info')
compat = open(os.path.join(info, 'js', 'compat.js')).read()
check('compat.js: fetch, URLSearchParams, play().catch, old-browser gate, "simple version" link',
      'w.fetch = function' in compat and 'URLSearchParams' in compat and "basic.html" in compat and 'P.play' in compat)
pages = [os.path.join(dp, f) for dp, _d, fs in os.walk(info) for f in fs if f.endswith('.html') and f != 'basic.html']
missing = [p for p in pages if 'compat.js' not in open(p).read()]
check('every info page loads compat.js first (%d pages)' % len(pages), not missing, missing)
late = [p for p in pages if open(p).read().find('compat.js') > open(p).read().find('<script>') > -1]
check('...before any other script', not late, late)
basic = open(os.path.join(info, 'basic.html')).read()
check('the simple version has no scripts and links the shelves (nojs), the message form and the radio',
      '<script' not in basic and '/resources/medical/nojs' in basic and '/forms/send' in basic and '/noaa/stream' in basic)
bad = []
for p in pages:
    t = open(p).read()
    if re.search(r'inset:\s*0', t.replace('top: 0; right: 0; bottom: 0; left: 0; inset: 0', '')):
        bad.append(p)
check('no bare "inset" (iOS before 14.5 ignores it)', not bad, bad)
check('nginx: public Wi-Fi keeps plain http by name; sign-in pages still go to https',
      'geo $public_wifi' in nginx and '"~^http:1:[^:]*:/forms/(send$|static/|direct/rri-welfare/|look/)"           "";' in nginx)
check('nginx: compresses text for the phones', 'gzip_proxied any;' in nginx)
base = open(os.path.join(tpl, 'public', 'base.html')).read()
check('public pages no longer load Bootstrap JavaScript', 'bootstrap.bundle.min.js' not in base)

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
