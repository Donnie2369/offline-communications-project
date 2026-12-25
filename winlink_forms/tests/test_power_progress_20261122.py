"""Restart / Shut down: the card says what is happening after the press (22 Nov 2026).

    python3 tests/test_power_progress_20261122.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import power_view  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


print('\n--- power progress ---')
login()
with app.app_context():
    pf = power_view.folder()
req = os.path.join(pf, 'requests')
os.makedirs(pf, exist_ok=True)
open(os.path.join(pf, 'helper.txt'), 'w').write('installed')

html = client.get('/manager?tab=system').get_data(as_text=True)
check('nothing asked: the progress line is hidden', 'id="powerProgress"' in html and 'data-pending="0"' in html)
d = client.get('/manager/power/status').get_json()
check('status: nothing waiting', d['pending'] is False and d['stuck'] is False)

client.post('/manager/power/shutdown', data={'checked': '1'})
html = client.get('/manager?tab=system').get_data(as_text=True)
check('after the press: the line shows, with what was asked', 'data-pending="1"' in html and 'data-what="shutdown"' in html
      and 'Shut down asked' in html)
d = client.get('/manager/power/status').get_json()
check('status: waiting, not stuck yet', d['pending'] and d['action'] == 'shutdown' and not d['stuck'] and d['age'] < 5, d)

old = time.time() - 45
for n in os.listdir(req):
    os.utime(os.path.join(req, n), (old, old))
d = client.get('/manager/power/status').get_json()
check('45 seconds and the helper never took it: stuck', d['pending'] and d['stuck'] and d['age'] >= 45, d)
html = client.get('/manager?tab=system').get_data(as_text=True)
check('the page knows how to say "Not started yet" and what to do', 'Not started yet' in html and 'sudo poweroff' in html)

print('\n--- 25 Dec 2026: Try now loads the page again, and the station\'s numbers are on the screen ---')
check('Try now reloads instead of asking once more', "label:'Try now', on:function(){ stopAll(); location.reload(); }" in html)
check('a request that hangs is given up', 'AbortController' in html)
with app.test_request_context('/manager', base_url='https://192.168.1.50'):
    from flask import session as _s
    _s['role'] = 'admin'
    card = str(power_view.power_card())
check('the number this page was opened by is there', 'data-addresses="192.168.1.50' in card, card[:300])
check('a name is not shown as a number', power_view.station_addresses('kj6ttn.com') == [] or all(a[0].isdigit() for a in power_view.station_addresses('kj6ttn.com')))
check('a port is taken off, and nothing odd gets in', power_view.station_addresses('10.0.0.5:8443')[:1] == ['10.0.0.5']
      and '<' not in ''.join(power_view.station_addresses('"><b>')))

for n in os.listdir(req):
    os.remove(os.path.join(req, n))
with open(os.path.join(pf, 'log.jsonl'), 'a') as f:
    f.write(json.dumps({'done': 'nothing', 'why': 'an update is installing', 'at_server': '2026-11-22 23:00:00'}) + '\n')
d = client.get('/manager/power/status').get_json()
check('the helper refused: the reason comes back', not d['pending'] and d['last_done'] == 'nothing'
      and d['last_why'] == 'an update is installing', d)

login('operator')
r = client.get('/manager/power/status')
check('an operator cannot ask the status', r.status_code == 403)

print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
