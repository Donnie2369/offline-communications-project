"""Manager update time-20261018: Kit clock card, banner line and the four buttons.

    python3 tests/test_time_20261018.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import time_view  # noqa: E402


def login(role):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def general():
    return client.get('/manager?tab=general').get_data(as_text=True)


with app.app_context():
    TDIR = time_view.folder()
REQ = os.path.join(TDIR, 'requests')


def write_status(**over):
    st = {'updated': '2026-10-18T21:00:00Z', 'updated_epoch': time.time(), 'chrony_running': True, 'synced': True,
          'stratum': 3, 'ref': 'time.cloudflare.com', 'leap': 'Normal', 'fast_by': 0.0001, 'est_error': 0.012,
          'freq_ppm': -2.4, 'source_kind': 'internet', 'source_name': 'time.cloudflare.com', 'holdover_since': None,
          'nts_count': 4, 'agree_count': 3, 'gps': {'present': False}, 'alarms': [], 'level': '',
          'sources': [{'name': 'time.cloudflare.com', 'state': '*', 'reach_pct': 100, 'offset': -0.0005,
                       'error': 0.02, 'nts': True, 'held': False, 'kind': 'internet', 'mode': 'server'},
                      {'name': 'nts.netnod.se', 'state': '+', 'reach_pct': 100, 'offset': 0.001,
                       'error': 0.05, 'nts': True, 'held': False, 'kind': 'internet', 'mode': 'server'}],
          'events': [{'at': '2026-10-18T20:59:00Z', 'level': 'info', 'text': 'Time source back (x); holdover ended.'}]}
    st.update(over)
    with open(os.path.join(TDIR, 'status.json'), 'w') as f:
        json.dump(st, f)


def requests_made():
    return sorted(n for n in os.listdir(REQ) if n.endswith('.json')) if os.path.isdir(REQ) else []


login('admin')
print('\n--- before the watch reports ---')
html = general()
check('the card is on the General tab, right after System health',
      'id="timeCard"' in html and html.find('id="netwatchCard"') < html.find('id="timeCard"') < html.find('id="networkAdmin"'))
check('it says the watch has not reported yet', 'Not reporting yet' in html and 'has not reported yet' in html)
check('no banner line while nothing is known', 'id="timeBanner"' not in html)

print('\n--- all well ---')
write_status()
html = general()
card = html[html.index('id="timeCard"'):][:12000]
check('badge On time, source and offset shown', 'On time' in card and 'Internet time servers' in card and '100 µs fast' in card, card[:1500])
check('drift as seconds a day', '0.21 s a day (2.4 ppm slow)' in card)
check('authenticated count', '4 (NTS), 3 in agreement' in card)
check('GPS not fitted yet, so no GPS buttons', 'Not fitted yet' in card and 'action="/manager/time/gps_' not in card)
check('sources table with the shield for NTS', 'bi-shield-check' in card and 'in use' in card)
check('runbook mentions WWV and the frequencies', 'WWV' in card and '2.5, 5, 10, 15 or 20 MHz' in card)
check('link to the World clock page', 'href="/info/clock/"' in card)
check('no banner when all is well', 'id="timeBanner"' not in html)

print('\n--- red: refused jump ---')
write_status(level='red', alarms=[{'level': 'red', 'code': 'refused_jump',
                                   'text': 'A time source wanted to move the clock by +7.3 s and was refused (limit 5 s).'}])
html = general()
# 2026-10-19: no banner on every tab; the System tab lists it and shows a red count.
sysp = client.get('/manager?tab=system').get_data(as_text=True)
sysp_box = sysp[sysp.index('id="systemProblems"') - 120:][:1500] if 'id="systemProblems"' in sysp else ''
check('listed at the top of the System tab, red, linking to the card', 'alert-danger' in sysp_box
      and '+7.3 s' in sysp_box and '#timeCard' in sysp_box and 'Kit clock' in sysp_box, sysp_box)
check('no banner line any more', 'id="timeBanner"' not in html)
check('the Accept section opens by itself', '<details class="mb-2" open>' in html)
check('the System tab shows a red count from any tab', re.search(r'bg-danger" id="systemBadge"[^>]*Kit clock', client.get('/manager?tab=wiki').get_data(as_text=True)) is not None)

print('\n--- buttons ---')
r = client.post('/manager/time/accept', data={})
check('accept without the tick is refused, nothing written', requests_made() == [])
r = client.post('/manager/time/accept', data={'checked': '1'})
made = requests_made()
check('accept with the tick leaves one request', len(made) == 1 and made[0].endswith('-accept.json'), made)
req = json.load(open(os.path.join(REQ, made[0])))
check('request says who', req['action'] == 'accept' and req['by'] == 'tester')
os.remove(os.path.join(REQ, made[0]))
client.post('/manager/time/rm-rf', data={})
check('unknown action writes nothing', requests_made() == [])

print('\n--- GPS fitted and held ---')
write_status(level='red', gps={'present': True, 'held': True, 'used': False, 'vs_internet': 1.2},
             alarms=[{'level': 'red', 'code': 'gps_held', 'text': 'GPS is switched off.'}])
html = general()
check('Use GPS again button for an admin', 'Use GPS again</button>' in html and 'Switched off' in html)
client.post('/manager/time/gps_on')
check('gps_on request written', any(n.endswith('-gps_on.json') for n in requests_made()))
for n in requests_made():
    os.remove(os.path.join(REQ, n))

print('\n--- operator ---')
login('operator')
html = general()
check('operator sees Check now but not Accept or GPS buttons',
      'Check now' in html and 'Accept the new time</button>' not in html and 'action="/manager/time/gps_' not in html)
client.post('/manager/time/accept', data={'checked': '1'})
client.post('/manager/time/gps_off')
check('operator cannot accept or switch GPS', requests_made() == [])
client.post('/manager/time/check')
check('operator can ask for a check', any(n.endswith('-check.json') for n in requests_made()))

print('\n--- set the clock from this device (30 Oct 2026) ---')
for n in requests_made():
    os.remove(os.path.join(REQ, n))
login('admin')
html = general()
check('the card compares with this device and has the set form for an admin',
      'id="timeDevice"' in html and 'data-server-ms="' in html and "Set the server clock to this device's time</button>" in html)
_dev = (time.time() + 93 * 86400) * 1000
client.post('/manager/time/set', data={'device_ms': str(_dev)})
check('set without the tick is refused', requests_made() == [])
client.post('/manager/time/set', data={'checked': '1', 'device_ms': ''})
check('set with no device time (script off) is refused', requests_made() == [])
client.post('/manager/time/set', data={'checked': '1', 'device_ms': str((time.time() + 30 * 366 * 86400) * 1000)})
check('a device 30 years out is refused', requests_made() == [])
client.post('/manager/time/set', data={'checked': '1', 'device_ms': str(time.time() * 1000)})
check('a device that already matches: nothing to do', requests_made() == [])
client.post('/manager/time/set', data={'checked': '1', 'device_ms': str(_dev)})
made = requests_made()
check('set with the tick leaves one request with the difference', len(made) == 1 and made[0].endswith('-set.json'), made)
req = json.load(open(os.path.join(REQ, made[0])))
check('the request holds about +93 days, who, and when it was made',
      abs(req['offset'] - 93 * 86400) < 30 and req['by'] == 'tester' and abs(req['made_epoch'] - time.time()) < 30, req)
os.remove(os.path.join(REQ, made[0]))
check('the set-by-hand box is there for an admin (date, time, UTC or local)',
      'id="timeHandForm"' in html and 'id="timeHandZone"' in html and 'UTC (as WWV says it)' in html)
client.post('/manager/time/set', data={'checked': '1', 'typed_ms': str((time.time() - 3 * 3600) * 1000), 'device_ms': ''})
made = requests_made()
req = json.load(open(os.path.join(REQ, made[0]))) if made else {}
check('a time typed by hand is sent as "by hand", about -3 hours', len(made) == 1 and req.get('how') == 'hand'
      and abs(req['offset'] + 3 * 3600) < 30, req)
for n in made:
    os.remove(os.path.join(REQ, n))
client.post('/manager/time/set', data={'checked': '1', 'typed_ms': 'not a time'})
check('a typed time that is not a time is refused', requests_made() == [])
login('operator')
html = general()
check('an operator does not see the set-by-hand box', 'id="timeHandForm"' not in html)
client.post('/manager/time/set', data={'checked': '1', 'device_ms': str(_dev)})
check('an operator sees the comparison but cannot set the clock',
      'id="timeDevice"' in html and 'id="timeSetForm"' not in html and requests_made() == [])

print('\n--- stale status ---')
login('admin')
write_status(updated_epoch=time.time() - 600)
html = general()
check('stale watch is said, and counted on the System tab', 'has not reported for 10 min' in html and 'id="systemBadge"' in html)

print('\n--- JSON and logged out ---')
j = client.get('/manager/time.json').get_json()
check('time.json gives level and alarms', j and j['stale'] is True and j['level'] == 'yellow')
with client.session_transaction() as s:
    s.clear()
r = client.get('/manager/time.json')
check('time.json needs a login', r.status_code == 302)
r = client.post('/manager/time/check')
check('buttons need a login', r.status_code == 302)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
