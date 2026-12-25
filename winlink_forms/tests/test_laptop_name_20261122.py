"""A boot-stick laptop's name at the foot of every page, with the version (22 Nov 2026, first Mac test).

    python3 tests/test_laptop_name_20261122.py        (from winlink_forms/)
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

print('\n--- no laptop name (a server) ---')
os.environ.pop('LAPTOP_NAME', None)
page = client.get('/send').get_data(as_text=True)
check('no Laptop line on a server', 'Laptop ' not in page.split('st-foot')[-1][:300])
import usb_sticks  # noqa: E402
with app.app_context():
    _ip = usb_sticks._identity_path()
os.makedirs(os.path.dirname(_ip), exist_ok=True)
json.dump({'server_id': 'aaaa1111bbbb2222', 'short': 'GOBOX'}, open(_ip, 'w'))
page = client.get('/send').get_data(as_text=True)
check('a server shows its station short name at the foot (kiosk number)', 'Station GOBOX' in page.split('st-foot')[-1][:400])
print('\n--- a boot-stick laptop ---')
os.environ['LAPTOP_NAME'] = '5HHV2M'
page = client.get('/send').get_data(as_text=True)
foot = page.split('class="st-foot"')[-1][:400] if 'class="st-foot"' in page else ''
check('the public page foot names the laptop', 'Laptop 5HHV2M' in foot, foot)
with client.session_transaction() as ss:
    ss['logged_in'] = True
    ss['role'] = 'admin'
    ss['username'] = 'tester'
mgr = client.get('/manager').get_data(as_text=True)
check('the Manager foot names the laptop next to the version', 'Laptop 5HHV2M · Software version' in mgr)
os.environ['LAPTOP_NAME'] = '<b>X</b>'
check('odd characters are left out', '<b>X' not in client.get('/send').get_data(as_text=True))
os.environ.pop('LAPTOP_NAME', None)
front = open(os.path.join(HERE, '..', '..', 'setup', 'kit-front.html'), encoding='utf-8').read()
check('the plain front page has a place for the laptop name', '<!-- IDENT -->' in front)
print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
