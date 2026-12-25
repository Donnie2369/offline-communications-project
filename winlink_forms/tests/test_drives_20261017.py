"""Backup drives on the Manager's Backups card (2026-10-17).

    python3 tests/test_drives_20261017.py        (from winlink_forms/)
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

import backup_view  # noqa: E402

with app.app_context():
    BK = backup_view.folder()
    USB = os.path.join(manager_settings.data_folder(), 'usb')

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'

GB = 1000 ** 3
status = {
    'state': 'idle', 'updated': '2026-10-17T15:00:00Z',
    'drive': {'connected': True, 'size': 1800 * GB, 'free': 200 * GB},
    'set': {'id': 'AB12CD', 'count': 2, 'need': 1540 * GB, 'capacity': 1300 * GB, 'fits': False,
            'short_by': 240 * GB, 'unplaced': ['library/videos'], 'too_big': [], 'biggest': 358 * GB,
            'drives': [{'number': '1', 'label': 'Extreme SSD', 'size': 1800 * GB, 'planned': 1000 * GB, 'units': 12,
                        'waiting': 0, 'waiting_bytes': 0, 'connected': True, 'free': 700 * GB,
                        'seen': '2026-10-17T15:00:00Z', 'where': 'backup-drive'},
                       {'number': '2', 'label': '', 'size': 300 * GB, 'planned': 290 * GB, 'units': 3,
                        'waiting': 2, 'waiting_bytes': 30 * GB, 'connected': False, 'free': None,
                        'seen': '2026-10-16T20:00:00Z', 'where': 'AAAA-1111'}]},
    'found': [{'id': 'CCCC-3333', 'size': 1000 * GB, 'free': 990 * GB, 'other_set': False},
              {'id': 'DDDD-4444', 'size': 500 * GB, 'free': 10 * GB, 'other_set': True}],
}
with open(os.path.join(BK, 'data_status.json'), 'w') as f:
    json.dump(status, f)

print('\n--- the card ---')
html = client.get('/manager?tab=general').get_data(as_text=True)
check('the Backups card shows the backup drives', 'Backup drives' in html and 'set AB12CD' in html)
check('each drive: number, size, what it holds, state',
      'Extreme SSD' in html and 'Plugged in, 700.0 GB free' in html and 'Not plugged in' in html
      and 'Changes waiting: 2 parts, 30.0 GB' in html, '')
check('too little room is said plainly, with the size of drive to add',
      'Not enough room' in html and 'Add a drive of at least 240.0 GB' in html)
check('what is not on any drive is listed', 'library/videos' in html)
check('a new drive plugged in can be added as the next number', 'Add to the backup as drive 3' in html
      and 'CCCC-3333' in html)
check('a drive from another set is left alone', 'belongs to another backup set' in html)
check('Safely remove is offered for the plugged-in drive', 'Safely remove' in html)
check('Data backup can start: a drive of the set is plugged in',
      'disabled title="Plug in a backup drive first"' not in html)

print('\n--- the requests ---')
client.post('/manager/backup/drive/add', data={'drive': 'CCCC-3333', 'label': 'Blue 1TB'})
req = json.load(open(os.path.join(BK, 'data_request.json')))
check('Add leaves a request for the helper', req['action'] == 'prepare' and req['drive'] == 'CCCC-3333'
      and req['label'] == 'Blue 1TB', req)
os.remove(os.path.join(BK, 'data_request.json'))
client.post('/manager/backup/drive/add', data={'drive': '../etc'})
check('a made-up drive name is refused', not os.path.exists(os.path.join(BK, 'data_request.json')))
client.post('/manager/backup/drive/forget', data={'number': '2'})
req = json.load(open(os.path.join(BK, 'data_request.json')))
check('Take out leaves a request', req['action'] == 'forget' and req['number'] == '2', req)
os.remove(os.path.join(BK, 'data_request.json'))
client.post('/manager/backup/drive/eject', data={'target': 'backup-drive'})
ej = json.load(open(os.path.join(USB, 'eject.json')))
check('Safely remove asks the server to close that drive', ej['target'] == 'backup-drive', ej)
html = client.get('/manager?tab=general').get_data(as_text=True)
check('while it closes, the card says so', 'Closing the drive' in html)
os.remove(os.path.join(USB, 'eject.json'))
from datetime import datetime, timezone  # noqa: E402
with open(os.path.join(USB, 'eject-result.json'), 'w') as f:
    json.dump({'target': 'backup-drive', 'ok': True, 'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, f)
html = client.get('/manager?tab=general').get_data(as_text=True)
check('then it says the drive is safe to unplug, by number', 'Drive 1 is safe to unplug now' in html)
client.post('/manager/backup/drive/check')
req = json.load(open(os.path.join(BK, 'data_request.json')))
check('Check again asks the helper to look', req['action'] == 'plan', req)
os.remove(os.path.join(BK, 'data_request.json'))
lab = client.get('/manager/backup/drive/labels').get_data(as_text=True)
check('labels to print, one per drive', 'Drive 1 of 2' in lab and 'Drive 2 of 2' in lab and 'set AB12CD' in lab)

with client.session_transaction() as s:
    s['role'] = 'operator'
r = client.post('/manager/backup/drive/eject', data={'target': 'backup-drive'})
check('only an admin can remove or add drives', not os.path.exists(os.path.join(USB, 'eject.json')))

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
