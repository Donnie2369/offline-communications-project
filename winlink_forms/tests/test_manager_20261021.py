"""Manager, 21 Oct 2026 evening: plain-words Recovery Kit problems and the temperature history graph.

    python3 tests/test_manager_20261021.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import netwatch_view  # noqa: E402
import recovery_view  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'

print('\n--- plain words for the Recovery Kit problems (the 14 seen on the QTH) ---')
seen = {
    'debian-mirror': ('package mirror stopped with code 127:  gpgv failed: gpgv binary missing?', 'missing from its own'),
    'chirp': ('HTTPError: HTTP Error 403: Forbidden', 'refused the download'),
    'clamav-db': ('download failed (403): https://database.clamav.net/main.cvd', 'refused the download'),
    'js8call': ('URLError: <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed', 'certificate'),
    'putty': ("putty.exe: sha256 does not match the maker's checksum; file thrown away", 'thrown away'),
    'memtest': ('no matching files in release v9.00', 'changed how it names'),
    'veracrypt': ('nothing matching on SourceForge project veracrypt', 'changed how it names'),
    'manuals-uv5r': ('no files found from https://miklor.com/UV5R/UV5R-Manuals.html (0 pages read)', 'changed how'),
    'aredn-docs': ("OSError: [Errno 39] Directory not empty: '/kit/7-manuals/AREDN_documentation/2026-10/'",
                   'Recovery Kit program itself'),
}
for item, (err, want) in seen.items():
    check('%s: %s' % (item, want), want in recovery_view.explain(err), recovery_view.explain(err))
check('an unknown message gets no made-up cause, only the general line (24 Nov 2026)',
      recovery_view.explain('something new') == recovery_view.UNKNOWN and recovery_view.explain('') == '')

with app.app_context():
    rdir = recovery_view.folder()
status = {'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'items': {
    'debian-mirror': {'name': 'Debian stable packages', 'category': '8-software-mirrors', 'state': 'failed',
                      'error': seen['debian-mirror'][0]},
    'rufus': {'name': 'Rufus', 'category': '2-rescue-tools', 'state': 'ok', 'version': 'v4.9', 'note': 'up to date'}},
    'log': []}
for n in os.listdir(rdir):
    if n.endswith('.json') and 'status' in n:
        os.remove(os.path.join(rdir, n))
json.dump(status, open(os.path.join(rdir, getattr(recovery_view, 'STATUS_NAME', 'status.json')), 'w'))
with app.test_request_context():
    s = recovery_view.summary()
row = [i for g in s['groups'] for i in g['items'] if i['id'] == 'debian-mirror']
check('the card gets the plain line for each problem', row and 'missing' in row[0]['plain'], row)
html = client.get('/manager?tab=wiki').get_data(as_text=True)
if 'Debian stable packages' not in html:
    html = client.get('/manager?tab=system').get_data(as_text=True)
check('the page shows the plain line, with the original message underneath',
      'missing from its own program image' in html and 'Message: package mirror stopped with code 127' in html)
check('a "What the problem messages mean" key lists the codes', 'What the problem messages mean' in html
      and '<strong>127</strong>' in html and '<strong>403</strong>' in html)

print('\n--- temperature history graph ---')
with app.app_context():
    nw = netwatch_view.folder()
now = datetime.now(timezone.utc)
hist = []
for m in range(24 * 60, -1, -1):
    if 300 < m < 330:
        continue                                   # the monitor was off for half an hour
    hist.append({'at': (now - timedelta(minutes=m)).strftime('%Y-%m-%dT%H:%M:%SZ'), 'c': 45 + (m % 120) / 10.0,
                 'load': 0.5})
json.dump(hist, open(os.path.join(nw, 'temp-history.json'), 'w'))
with app.test_request_context():
    two = str(netwatch_view.temp_chart(2, 'metric'))
    day = str(netwatch_view.temp_chart(24, 'imperial'))
check('2-hour graph drawn, with the problem line at 85 C', '<svg' in two and 'problem above 85' in two and '-2h' in two)
check('24-hour graph in F when the station uses F, gap where the monitor was off', '<svg' in day
      and 'problem above 185' in day and '&deg;F' in day and day.count('<polyline') == 2, day[:300])
check('lowest / highest / now under the graph', 'Lowest' in two and 'highest' in two and 'now' in two)
json.dump([], open(os.path.join(nw, 'temp-history.json'), 'w'))
with app.test_request_context():
    check('no history yet: says so instead of an empty box', 'Not enough history yet' in str(netwatch_view.temp_chart(2, 'metric')))
json.dump(hist, open(os.path.join(nw, 'temp-history.json'), 'w'))
json.dump({'at': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'temps': {'cpu': 65.0}, 'containers': [], 'pages': []},
          open(os.path.join(nw, 'status.json'), 'w'))
html = client.get('/manager?tab=system').get_data(as_text=True)
if 'Hottest part over time' not in html:
    html = client.get('/manager').get_data(as_text=True)
check('the health card shows the graph with 2 hours / 24 hours buttons', 'Hottest part over time' in html
      and 'for="nwTemp2"' in html and 'for="nwTemp24"' in html and 'data-span="24"' in html)

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
