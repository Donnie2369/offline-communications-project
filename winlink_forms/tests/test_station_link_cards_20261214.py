"""Station link on the cards (14 Dec 2026): the Share card shows the link address; the Copy card asks for it and
refuses this station's own address with a plain reason (a kit station holds the QTH's address itself).

    python3 tests/test_station_link_cards_20261214.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')
import json
import os
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import station_copy as sc  # noqa: E402

LINK = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'stationlink', 'status.json')
os.makedirs(os.path.dirname(LINK), exist_ok=True)
os.environ['STATIONLINK_STATUS'] = LINK


def login():
    with client.session_transaction() as s:
        s.clear()
    return client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw', 'shared': 'no'}).status_code == 302


def problem(addr):
    try:
        sc.check_address(addr)
        return ''
    except sc.Problem as e:
        return str(e)


print('\n--- the Copy card refuses this station itself ---')
json.dump({'address': '169.254.37.120', 'interface': 'enp1s0', 'cable': True}, open(LINK, 'w'))
os.environ['KIT_SERVER_ADDR'] = '192.168.208.83'
p = problem('192.168.208.83')
check("a kit station typing the QTH's address: told it's this station", 'is this station itself' in p and 'kit station' in p, p)
check('and told what to type instead', 'link address' in p and 'Share card' in p and 'LAN 1' in p, p)
p = problem('169.254.37.120')
check('its own link address: told it is this station', 'is this station itself' in p, p)
check('another station\'s link address is fine', problem('169.254.200.7') == '', problem('169.254.200.7'))
os.environ['KIT_SERVER_ADDR'] = ''
check('the QTH (not a kit) may be typed by a station that is not a kit', problem('192.168.208.83') == '', problem('192.168.208.83'))

print('\n--- plain reasons ---')
import urllib.error  # noqa: E402
m = sc.plain_error(urllib.error.URLError('timed out'))
check("can't reach: says link address, LAN 1, not Wi-Fi, not the kit network",
      'link address' in m and 'LAN 1' in m and 'not Wi-Fi' in m and 'kit network' in m, m)

print('\n--- the Share card shows the link address ---')
check('admin signs in', login())
html = client.get('/manager?tab=system').get_data(as_text=True)
i = html.find('id="shareLink"')
part = html[i:i + 1500]
check('the link address, big enough to read', '169.254.37.120' in part and 'Other stations reach this one at' in part, part[:400])
check('the wiring rule', 'LAN 1 (internet) ports' in part and 'not Wi-Fi' in part, part[:600])
json.dump({'address': '169.254.37.120', 'interface': 'enp1s0', 'cable': False}, open(LINK, 'w'))
html = client.get('/manager?tab=system').get_data(as_text=True)
check('no cable yet: says so', 'no cable in yet' in html)
os.remove(LINK)
html = client.get('/manager?tab=system').get_data(as_text=True)
check('no helper yet: says it comes with the helpers', "link address isn't set up yet" in html)

print('\n--- the Copy card ---')
html = client.get('/manager?tab=wiki').get_data(as_text=True) + client.get('/manager?tab=system').get_data(as_text=True)
check('asks for the link address', 'its link address from its Share card' in html)
check('says how to connect', "Connect the two stations' <b>LAN 1 (internet) ports</b>" in html)

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILURE(S):\n  - ' % len(fails) + '\n  - '.join(fails)))
import sys  # noqa: E402
sys.exit(1 if fails else 0)
