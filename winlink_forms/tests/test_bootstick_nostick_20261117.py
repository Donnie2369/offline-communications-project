"""A boot stick laptop with no Message Transfer USB in (17 Nov 2026, a field test): messages are only
in the laptop's memory until they are on a stick, so the public form asks for a volunteer and the
Manager's red banner says plainly that a restart or power cut would lose them.

    python3 tests/test_bootstick_nostick_20261117.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile
from datetime import datetime, timezone

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import handoff_view  # noqa: E402

set_mode('single')


def helper_status(sticks):
    with app.app_context():
        os.makedirs(handoff_view.folder(), exist_ok=True)
        json.dump({'enabled': True}, open(handoff_view.folder('settings.json'), 'w'))
        json.dump({'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'sticks': sticks},
                  open(handoff_view.folder('status.json'), 'w'))


print('\n--- a server (not a boot stick): nothing new ---')
os.environ.pop('BOOT_STICK', None)
helper_status([])
with app.test_request_context():
    check('not a boot stick: memory_only is off', handoff_view.memory_only() is False)
page = client.get('/send').get_data(as_text=True)
check('the public form has no stick note on a server', 'id="noStickNote"' not in page)

print('\n--- a boot stick with no Message Transfer USB in ---')
os.environ['BOOT_STICK'] = 'yes'
with app.test_request_context():
    check('memory_only is on', handoff_view.memory_only() is True)
    b = handoff_view.banner() or ''
check('the Manager banner says no Message Transfer USB is in, and a restart or power cut loses messages',
      'No Message Transfer USB is in' in b and 'power cut' in b, b)
page = client.get('/send').get_data(as_text=True)
check('the public form asks them to tell a volunteer', 'id="noStickNote"' in page and 'tell a volunteer' in page)

print('\n--- only a Server Message Backup USB in, still copying: messages not all safe yet ---')
import usb_copy  # noqa: E402
with app.app_context():
    os.makedirs(usb_copy.folder(), exist_ok=True)
    json.dump({'total': 3}, open(usb_copy.folder('summary.json'), 'w'))
helper_status([{'approved': True, 'backup': False, 'role': 'keep', 'label': 'BAK', 'uuid': 'AAAA-1111',
                'copy': {'on_stick': 2, 'pending': 1}}])
with app.test_request_context():
    check('a backup stick still copying does not count', handoff_view.memory_only() is True)

print('\n--- the boot stick as a complete backup stick (22 Nov 2026) ---')
helper_status([{'approved': True, 'backup': False, 'role': 'keep', 'label': 'BAK', 'uuid': 'AAAA-1111',
                'copy': {'on_stick': 3, 'pending': 0}}])
with app.test_request_context():
    check('every message on the backup stick: not "only in memory"', handoff_view.memory_only() is False)
page = client.get('/send').get_data(as_text=True)
check('the public form does not say the stick is missing', 'id="noStickNote"' not in page)

print('\n--- only the backup stick in, a message waiting (22 Nov 2026, first Mac test) ---')
_orig_wp = handoff_view.waiting_public
handoff_view.waiting_public = lambda: [{'record': {}, '_file': 'x.json'}]
with app.test_request_context():
    st = handoff_view.status()
    check('nothing to write to: no Message Transfer USB counted', st['carry'] == [] and st['waiting'] >= 1, st['carry'])
    check('the backup stick holds every message', st['backup_safe'] is True)
    check('no red banner (the message is safe on the backup stick)', not handoff_view.banner())
with client.session_transaction() as ss:
    ss['logged_in'] = True
    ss['role'] = 'admin'
    ss['username'] = 'tester'
html = client.get('/manager').get_data(as_text=True)
card = html.split('id="handoff"')[1][:2500] if 'id="handoff"' in html else ''
check('the card says it is waiting for a Message Transfer USB, not "Writing: don\'t pull"',
      'waiting for a Message Transfer USB' in card and "Writing 1: don't pull" not in card, card[:600])
check('the Send messages by card says the same', 'waiting for a Message Transfer USB (a copy is safe on the backup stick)' in html)
handoff_view.waiting_public = _orig_wp

print('\n--- a Message Transfer USB in ---')
helper_status([{'approved': True, 'backup': False, 'role': 'carry', 'label': 'KJ6TTN-1'}])
with app.test_request_context():
    check('memory_only is off', handoff_view.memory_only() is False)
page = client.get('/send').get_data(as_text=True)
check('no note on the public form', 'id="noStickNote"' not in page)
os.environ.pop('BOOT_STICK', None)

print('\n--- the site name from the start screen is the page header (22 Nov 2026) ---')
import manager_settings, station_look  # noqa: E402
os.environ.pop('SITE_TITLE', None)
with app.app_context():
    s = json.load(open(manager_settings._path())) if os.path.exists(manager_settings._path()) else {}
    s['site_title'] = 'Rancho Simi Shelter'
    json.dump(s, open(manager_settings._path(), 'w'))
    check('the header uses the site name the start screen saved', station_look.title() == 'Rancho Simi Shelter',
          station_look.title())
check('the start screen also writes SITE_TITLE for the forms program',
      "'SITE_TITLE': clean_line(" in open(os.path.join(HERE, '..', '..', 'bootstick', 'files', 'start_screen.py')).read())

print()
if fails:
    print('%d FAILURE(S):' % len(fails))
    for f in fails:
        print('  - %s' % f)
    sys.exit(1)
print('ALL PASSED')
