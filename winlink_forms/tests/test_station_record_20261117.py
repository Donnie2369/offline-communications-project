"""Station Record (17 Nov 2026): station_record.py.

    python3 tests/test_station_record_20261117.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import sys
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))


def login(user, pw):
    with client.session_transaction() as s:
        s.clear()
    return client.post('/login', data={'username': user, 'password': pw, 'shared': 'no'}).status_code == 302


print('\n--- the sheet ---')
check('admin signs in', login('admin', 'admin-test-pw'))
check('the System tab has the Station record card', 'id="stationRecordCard"' in client.get('/manager?tab=system').get_data(as_text=True))
html = client.get('/manager/station-record').get_data(as_text=True)
import hub_client  # noqa: E402
with app.test_request_context():
    serial = hub_client.install_info().get('install_id')
check('it opens, with the confidential line at the top', 'Confidential. Keep this sheet somewhere safe, away from the station.' in html)
check('it fills in the station serial and version', serial and serial in html and open(os.path.join(os.path.dirname(HERE), 'VERSION')).read().strip() in html)
check('every section is there', all(x in html for x in ('The station', 'Computer login', 'Manager', 'Wi-Fi', 'Network admin',
                                                       'If a password is lost', 'Filled in by')))
check('three Wi-Fi lines, each with name, Open tick box and password',
      html.count('Open (no password)</span>') == 3 and 'Public: Wi-Fi calling + messages and information' in html)
check('the location line says what to do for a portable kit', 'Leave blank if this kit is portable and goes wherever it' in html)
check('no password or hash is ever on it', 'admin-test-pw' not in html and 'pbkdf2' not in html and 'scrypt' not in html)
blank = client.get('/manager/station-record?blank=1').get_data(as_text=True)
check('the blank sheet has no station facts', serial not in blank and 'Station name' in blank)
os.environ['KIT_KIND'] = 'usb'
html = client.get('/manager/station-record').get_data(as_text=True)
check('on a Pi kit with no Wi-Fi, the Wi-Fi part is shaded "Not set up", lines kept',
      'Not set up on this station when printed' in html and html.count('Open (no password)</span>') == 3)
os.environ.pop('KIT_KIND')

print('\n--- operators ---')
client.post('/manager/users/add', data={'username': 'op2', 'role': 'operator', 'password': 'oppass1234', 'password2': 'oppass1234'})
check('an operator signs in', login('op2', 'oppass1234'))
r = client.get('/manager/station-record')
check('an operator cannot open it', r.status_code == 302)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED')
