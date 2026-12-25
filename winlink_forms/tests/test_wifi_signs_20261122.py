"""Wi-Fi signs with QR codes (22 Nov 2026): the System tab card, the list, the signs, and the operators' password.

    python3 tests/test_wifi_signs_20261122.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import wifi_signs  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def logout():
    with client.session_transaction() as s:
        s.clear()


def page(tab='system'):
    return client.get('/manager?tab=%s' % tab).get_data(as_text=True)


def signs_file():
    with app.app_context():
        return wifi_signs._path()


os.environ.pop('KIT_WIFI_NAME', None)
os.environ.pop('CAPTIVE_SITE_NAME', None)
if os.path.exists(signs_file()):
    os.remove(signs_file())

print('\n--- the Wi-Fi format ---')
check('open Wi-Fi', wifi_signs.wifi_payload('KJ6TTN Info') == 'WIFI:T:nopass;S:KJ6TTN Info;;')
check('special characters escaped', wifi_signs.wifi_payload('a;b,c:d\\e"f') == 'WIFI:T:nopass;S:a\\;b\\,c\\:d\\\\e\\"f;;')
check('with a password', wifi_signs.wifi_payload('Ops', 'p;ss:word') == 'WIFI:T:WPA;S:Ops;P:p\\;ss\\:word;;')
svg = str(wifi_signs.qr_svg('WIFI:T:nopass;S:Test;;', 'Join <b>Test</b>'))
check('a QR code is an SVG with a white quiet zone', svg.startswith('<svg') and 'fill="#fff"' in svg and 'M' in svg)
check('its label carries no markup', '<b>' not in svg)
check('names are cut to 32 characters, no control characters', wifi_signs.clean_name('A\x00B' + 'x' * 50) == 'AB' + 'x' * 30)

print('\n--- the card ---')
logout()
check('signed out: no sign page', client.get('/manager/wifi-signs/print?n=0').status_code == 302)
login('operator')
html = page()
check('an operator sees the card', 'id="wifiSignsCard"' in html)
check('nothing known yet: says so', 'No Wi-Fi names listed yet' in html)
check('an operator cannot change the list', 'Change the Wi-Fi list' not in html)
r = client.post('/manager/wifi-signs', data={'name0': 'X', 'kind0': 'info'})
check('... and a POST from an operator is refused', not os.path.exists(signs_file()))

print('\n--- a Pi with its own Wi-Fi: the name comes from setup ---')
os.environ['KIT_WIFI_NAME'] = 'KJ6TTN Pi Info (no internet)'
html = page()
check('listed, marked from setup', 'KJ6TTN Pi Info (no internet)' in html and 'from setup' in html)
r = client.get('/manager/wifi-signs/print?n=0&layout=door')
body = r.get_data(as_text=True)
check('an operator can print the public sign', r.status_code == 200 and '<svg' in body)
check('the sign has the name, the project and the address', 'KJ6TTN Pi Info (no internet)' in body
      and 'Offline Communication Project' in body and 'kj6ttn.com' in body)
check('two QR codes: join, then the pages', body.count('<svg') == 2)
check('never kept by the browser', 'no-store' in r.headers.get('Cache-Control', ''))
r = client.get('/manager/wifi-signs/print?n=0&layout=cards')
check('8 cards on a page', r.get_data(as_text=True).count('class="card"') == 8)
check('a number not on the list goes back', client.get('/manager/wifi-signs/print?n=9').status_code == 302)
check('nonsense goes back', client.get('/manager/wifi-signs/print?n=x').status_code == 302)

print('\n--- an admin types the access point\'s names ---')
login()
html = page()
check('an admin can change the list', 'Change the Wi-Fi list' in html)
check('the list says saving it does not change any Wi-Fi (23 Nov)', 'id="wifiListNotChange"' in html and 'does not' in html)
r = client.post('/manager/wifi-signs', data={
    'name0': 'KJ6TTN Info (no internet)', 'kind0': 'info',
    'name1': 'KJ6TTN Calls + Info', 'kind1': 'calls',
    'name2': 'KJ6TTN Ops', 'kind2': 'ops',
    'name3': 'kj6ttn info (no internet)', 'kind3': 'info',       # the same name twice: kept once
    'name4': 'Bad kind', 'kind4': 'hacker',
    'name5': '', 'kind5': 'info'})
saved = json.load(open(signs_file()))
check('saved: three, no duplicate, no bad kind', [n['name'] for n in saved['networks']] ==
      ['KJ6TTN Info (no internet)', 'KJ6TTN Calls + Info', 'KJ6TTN Ops'], saved)
check('who and when are kept', saved['changed_by'] == 'tester' and saved['changed_at'])
check('the saved list replaces the setup name', 'KJ6TTN Pi Info' not in page())
r = client.get('/manager/wifi-signs/print?n=1')
check('the Calls + Info sign says what it is for', 'Wi-Fi calling and texts' in r.get_data(as_text=True))

print('\n--- the operators\' Wi-Fi ---')
login('operator')
check('an operator cannot print it', client.get('/manager/wifi-signs/print?n=2').status_code == 302)
check('... nor by POST', client.post('/manager/wifi-signs/print', data={'n': '2', 'password': 'secret-pass'}).status_code == 302)
login()
r = client.get('/manager/wifi-signs/print?n=2&password=secret-pass')
check('the password page says it does not change the Wi-Fi (23 Nov)',
      'id="pwNotChange"' in r.get_data(as_text=True) and 'does not change the Wi-Fi' in r.get_data(as_text=True))
check('a GET only asks for the password (a password in the address is ignored)',
      'type="password"' in r.get_data(as_text=True) and 'secret-pass' not in r.get_data(as_text=True))
r = client.post('/manager/wifi-signs/print', data={'n': '2', 'layout': 'door', 'password': 'short'})
check('a password under 8 characters is refused', 'type="password"' in r.get_data(as_text=True))
r = client.post('/manager/wifi-signs/print', data={'n': '2', 'layout': 'door', 'password': 'correct horse'})
body = r.get_data(as_text=True)
check('the sign is made, with the password written', r.status_code == 200 and 'correct horse' in body and '<svg' in body)
check('it says to keep it out of public view', 'out of public view' in body)
check('no QR to the public pages on it', body.count('<svg') == 1)
check('never kept by the browser', 'no-store' in r.headers.get('Cache-Control', ''))
check('the password is not saved anywhere', 'correct horse' not in open(signs_file()).read())
log_text = ''
check('the admin can empty the list', client.post('/manager/wifi-signs', data={}).status_code == 302
      and json.load(open(signs_file()))['networks'] == [])
check('an emptied list stays empty (setup\'s name does not come back)', 'No Wi-Fi names listed yet' in page())

print('\n--- the help button knows the card ---')
help_js = open(os.path.join(HERE, '..', 'templates', '_help.html'), encoding='utf-8').read()
check('it opens the guide section', "wifiSignsCard: 'wi-fi-signs-qr-codes'" in help_js)
guide = open(os.path.join(HERE, '..', '..', 'docs', 'GUIDE.md'), encoding='utf-8').read()
check('the guide has that section', '#### Wi-Fi signs (QR codes)' in guide)

os.environ.pop('KIT_WIFI_NAME', None)
print('\nFAILED: %d' % len(fails) if fails else '\nALL PASSED')
sys.exit(1 if fails else 0)
