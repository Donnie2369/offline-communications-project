"""Wi-Fi for phones card on the System tab (22 Nov 2026).

    python3 tests/test_wifi_switch_card_20261122.py        (from winlink_forms/)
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
import wifi_switch_view  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


with app.app_context():
    wf = wifi_switch_view.folder()
os.makedirs(wf, exist_ok=True)
login()
check('no Wi-Fi for phones on this station: no card', 'id="wifiSwitchCard"' not in client.get('/manager?tab=system').get_data(as_text=True))
json.dump({'present': True, 'on': True, 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, open(os.path.join(wf, 'state.json'), 'w'))
h = client.get('/manager?tab=system').get_data(as_text=True)
check('with it: the card says On, with Turn off', 'id="wifiSwitchCard"' in h and '>On</span>' in h and '/manager/wifi-switch/off' in h)
client.post('/manager/wifi-switch/off')
req = os.listdir(os.path.join(wf, 'requests'))
check('Turn off leaves one request for the helper', len(req) == 1 and req[0].endswith('-off.json'), req)
login('operator')
for n in os.listdir(os.path.join(wf, 'requests')):
    os.remove(os.path.join(wf, 'requests', n))
client.post('/manager/wifi-switch/off')
check('an operator cannot', not os.listdir(os.path.join(wf, 'requests')))
login()
client.post('/manager/wifi-switch/reboot')
check('an unknown action does nothing', not os.listdir(os.path.join(wf, 'requests')))
json.dump({'present': True, 'on': True, 'at': '2026-01-01T00:00:00Z'}, open(os.path.join(wf, 'state.json'), 'w'))
h = client.get('/manager?tab=system').get_data(as_text=True)
check('helper not running: says what to type, no button', 'helper not running' in h and 'setup.sh host' in h
      and '/manager/wifi-switch/off' not in h.split('id="wifiSwitchCard"')[1][:3000])
print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
