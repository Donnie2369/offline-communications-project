"""Checks for the NOAA Weather Radio card on the Manager (2026-10-17).

Run: python3 tests/test_noaa_20261017.py   (exit status 0 if all passed)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
FAILS = []


def check(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        FAILS.append(what)


wtmp = tempfile.mkdtemp()
os.environ.update({
    'SUBMISSIONS_FOLDER': os.path.join(wtmp, 'out'), 'SUBMISSION_RECORDS_FOLDER': os.path.join(wtmp, 'rec'),
    'ADMIN_PASSWORD': 'admin-test-pw', 'OPERATOR_PASSWORD': 'operator-test-pw', 'SECRET_KEY': 'test',
    'STANDARD_FORMS_PATH': os.path.join(wtmp, 'std'),
})
os.makedirs(os.environ['SUBMISSION_RECORDS_FOLDER'])
for k in ('ADMIN_PASSWORD_HASH', 'OPERATOR_PASSWORD_HASH'):
    os.environ.pop(k, None)
import app as appmod  # noqa: E402
import noaa_view  # noqa: E402

mgr = os.path.join(wtmp, 'manager')
appmod.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, MANAGER_DATA_FOLDER=mgr)
client = appmod.app.test_client()
NOAA = os.path.join(mgr, 'noaa')


def saved():
    return json.load(open(os.path.join(NOAA, 'settings.json')))


def page():
    return client.get('/manager?tab=general').get_data(as_text=True)


print('--- operator ---')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
html = page()
check('the card is on General, off to start with', 'id="noaaCard"' in html and '>Off</span>' in html)
check('an operator sees no settings form', 'noaa/save' not in html and 'Only an admin can turn it on' in html)
r = client.post('/manager/noaa/save', data={'enabled': '1'})
check('an operator cannot change it', r.status_code == 302 and not os.path.exists(os.path.join(NOAA, 'settings.json')))
client.get('/logout')

print('--- admin: radio ---')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
html = page()
check('admin sees the form, KWO37 first and chosen (2026-10-18: from the NOAA list, covering Ventura County)',
      'noaa/save' in html and 'value="KWO37" selected' in html and 'KWO37 Los Angeles (Mt. Lukens/Tujunga)' in html
      and 'Covers Ventura County' in html)
check('the four built-in streams are listed', html.count('wxradio.org:8000/CA-') >= 4)
client.post('/manager/noaa/save', data={'enabled': '1', 'source': 'radio', 'freq': '162.400', 'gain': '40', 'ppm': '-3',
                                        'choice': noaa_view.STREAMS[1]['url'], 'fallback': '1', 'custom': ''})
s = saved()
check('saved: on, radio, 162.400, label, gain, ppm',
      s['enabled'] is True and s['source'] == 'radio' and s['radio'] == {'freq': '162.400', 'label': 'KIH34 Santa Barbara',
                                                                        'gain': '40', 'ppm': -3, 'callsign': ''}, s)
check('saved: the full stream list for the service, in order, with the choice',
      [u['url'] for u in s['internet']['urls']] == [x['url'] for x in noaa_view.STREAMS]
      and s['internet']['choice'] == noaa_view.STREAMS[1]['url'] and s['internet']['fallback'] is True, s['internet'])
check('who and when recorded', s['updated_by'] == 'admin' and s['updated_at'].endswith('Z'))

print('--- admin: internet, own streams ---')
r = client.post('/manager/noaa/save', data={'enabled': '1', 'source': 'internet', 'freq': '999', 'gain': 'loud', 'ppm': '0',
                                            'choice': 'https://my.example/kwo37', 'custom':
                                            'https://my.example/kwo37\nnot a url\njavascript:alert(1)\nhttp://a b'},
                follow_redirects=True)
s = saved()
check('own stream added at the end and chosen', s['internet']['urls'][-1]['url'] == 'https://my.example/kwo37'
      and s['internet']['choice'] == 'https://my.example/kwo37', s['internet'])
check('bad addresses refused and named', s['internet']['custom'] == ['https://my.example/kwo37'] and
      'Not added' in r.get_data(as_text=True))
check('fallback unticked is saved as off', s['internet']['fallback'] is False)
check('bad frequency and gain ignored (kept the old ones)', s['radio']['freq'] == '162.400' and s['radio']['gain'] == '40')
r = client.post('/manager/noaa/save', data={'enabled': '1', 'source': 'radio', 'freq': '162.550', 'gain': 'auto', 'ppm': 'x'},
                follow_redirects=True)
check('a ppm that is not a number is refused with a message', 'whole number' in r.get_data(as_text=True)
      and saved()['radio']['freq'] == '162.400')

print('--- status shown on the card ---')
os.makedirs(NOAA, exist_ok=True)
from datetime import datetime, timezone  # noqa: E402
nowz = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
json.dump({'at': nowz, 'enabled': True, 'state': 'playing', 'listeners': 3, 'station': 'KIH34 Santa Barbara, 162.400 MHz',
           'since': nowz, 'problem': '', 'mb_sent': 1.5, 'active_url': '',
           'checks': {noaa_view.STREAMS[0]['url']: {'ok': True, 'at': nowz, 'detail': 'answering'},
                      noaa_view.STREAMS[1]['url']: {'ok': False, 'at': nowz, 'detail': '404'}}},
          open(os.path.join(NOAA, 'status.json'), 'w'))
html = page()
check('playing badge with the number of phones', 'Playing to 3 phones' in html)
check('stream test results show in the list', ' · working ' in html and ' · not working ' in html)
json.dump({'at': '2020-01-01T00:00:00Z', 'enabled': True, 'state': 'playing', 'listeners': 0},
          open(os.path.join(NOAA, 'status.json'), 'w'))
check('an old status file: says the service is not running', 'Radio service not running' in page())

print('--- test the streams ---')
client.post('/manager/noaa/check')
check('asks the service to test the streams', os.path.exists(os.path.join(NOAA, 'check.json')))
check('button shows it is testing', 'Testing the streams' in page())

print('--- off ---')
client.post('/manager/noaa/save', data={'source': 'radio', 'freq': '162.550', 'gain': 'auto', 'ppm': '0'})
check('unticking "on" turns it off', saved()['enabled'] is False and '>Off</span>' in page())

print('\nALL PASSED' if not FAILS else '\n%d FAILED' % len(FAILS))
sys.exit(1 if FAILS else 0)
