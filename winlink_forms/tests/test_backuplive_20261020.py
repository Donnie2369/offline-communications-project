"""Backups card refreshes itself (2026-10-20): /manager/backup/live returns the Data backup box and
the drives list as HTML, so the card updates without Shift+F5.

    python3 tests/test_backuplive_20261020.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import backup_view  # noqa: E402

with app.app_context():
    BK = backup_view.folder()
GB = 1000 ** 3
status = {'state': 'copying', 'updated': '2026-10-20T23:40:00Z',
          'drive': {'connected': True, 'size': 1800 * GB, 'free': 200 * GB},
          'set': {'id': 'AB12CD', 'count': 1, 'need': 1540 * GB, 'capacity': 1800 * GB, 'fits': True,
                  'short_by': 0, 'unplaced': [], 'too_big': [], 'biggest': 358 * GB,
                  'drives': [{'number': '1', 'label': 'Extreme SSD', 'size': 1800 * GB, 'planned': 1540 * GB,
                              'units': 12, 'waiting': 0, 'waiting_bytes': 0, 'connected': True,
                              'free': 200 * GB, 'seen': '2026-10-20T23:40:00Z', 'where': 'backup-drive'}]},
          'found': []}
with open(os.path.join(BK, 'data_status.json'), 'w') as f:
    json.dump(status, f)

print('\n--- live refresh ---')
with client.session_transaction() as s:
    s.clear()
r = client.get('/manager/backup/live')
check('signed-out visitors get no data', r.status_code in (302, 401, 403))

with client.session_transaction() as s:
    s['logged_in'] = True; s['role'] = 'operator'; s['username'] = 'op'
r = client.get('/manager/backup/live')
check('operators get no data (admin only)', r.status_code in (302, 401, 403))

with client.session_transaction() as s:
    s['logged_in'] = True; s['role'] = 'admin'; s['username'] = 'tester'
r = client.get('/manager/backup/live')
check('admin gets an answer', r.status_code == 200)
j = r.get_json() or {}
check('answer has the Data backup box and the drives list', 'data_box' in j and 'drives' in j)
check('the drives list shows the drive', 'Extreme SSD' in j.get('drives', ''))
check('"working" tells the page to check more often', 'working' in j)

html = client.get('/manager?tab=system').get_data(as_text=True)
check('the card has the drives wrapper and the refresh script',
      'id="backupDrives"' in html and '/manager/backup/live' in html)

import sys
print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
