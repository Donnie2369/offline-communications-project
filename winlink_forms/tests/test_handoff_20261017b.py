"""Manager update handoff-20261017b: AREDN .backup type, old AREDN copies out of Other,
"Send messages by: Pat (radio) or USB stick", and the Network admin card.

    python3 tests/test_handoff_20261017b.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import backup_view   # noqa: E402
import handoff_view  # noqa: E402


def login(role):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


login('admin')


def general():
    return client.get('/manager?tab=general').get_data(as_text=True)


print('\n--- AREDN backups ---')
with app.app_context():
    root = os.path.join(backup_view.folder(), 'devices')
os.makedirs(os.path.join(root, 'other'), exist_ok=True)
for n in ('20261017-211857__simi-north-antenna.backup', '20261017-213909__qth-aredn-node.backup',
          '20261017-213000__odd-box.bin'):
    with open(os.path.join(root, 'other', n), 'wb') as fh:
        fh.write(b'AREDN' * 10)
html = general()
moved = sorted(os.listdir(os.path.join(root, 'aredn')))
check('AREDN .backup files kept under Other move to the AREDN type, names kept',
      moved == ['20261017-211857__simi-north-antenna.backup', '20261017-213909__qth-aredn-node.backup'], moved)
check('other files under Other stay there', os.listdir(os.path.join(root, 'other')) == ['20261017-213000__odd-box.bin'])
log = open(os.path.join(root, 'log.jsonl')).read()
check('the move is logged once', log.count('Moved 2 AREDN backups') == 1, log)
general()
check('a second look moves nothing more and logs nothing more',
      open(os.path.join(root, 'log.jsonl')).read().count('Moved') == 1)

r = client.post('/manager/backup/device', data={'kind': 'aredn', 'name': '',
                'file': (io.BytesIO(b'AREDN' * 20), 'backup-KJ6TTN-Pointed-To-Simi-North-5G-2026-10-17-14-18.backup')},
                content_type='multipart/form-data')
html = general()
check('the AREDN type now takes AREDN\'s own .backup file', 'Added: AREDN node or radio' in html, html[html.find('deviceResult'):][:400])
with app.app_context():
    kinds = [d['kind'] for d in backup_view.device_files() if d['ending'] == '.backup']
check('three AREDN files listed under the AREDN type', kinds.count('aredn') == 3, kinds)
check('the device list says where to get an AREDN backup and that .backup is accepted',
      'data-ends=".backup, .tar.gz, .tgz"' in html and 'its backup button' in html)
r = client.post('/manager/backup/device', data={'kind': 'aredn', 'name': '',
                'file': (io.BytesIO(b'x'), 'node.zip')}, content_type='multipart/form-data')
check('a wrong file for AREDN is still refused', 'Not added: wrong file type for AREDN node or radio' in general())

print('\n--- Send messages by: Pat (radio) or USB stick ---')
html = general()
card = html[html.index('id="handoff"'):][:9000]
check('the USB sticks card no longer holds the choice (own card since 2026-10-29)', 'Sending messages: Pat (radio) or USB stick' not in card
      and 'id="sendByPat"' not in card)
sendby = html[html.index('id="sendBy"'):][:6000]    # the choice has its own card since 2026-10-29
check('the "Send messages by" card comes before the USB sticks card, with a big status',
      html.index('id="sendBy"') < html.index('id="handoff"') and 'Messages leave by: Pat (radio)' in sendby)
check('one choice, two options, Pat chosen by default',
      'id="sendByPat" name="enabled" value="off" checked' in sendby and 'id="sendByUsb" name="enabled" value="on" ' in sendby
      and 'name="enabled" value="on" checked' not in sendby and 'id="sendByPat"' not in card, sendby[:3000])
check('the card says it covers public and served-agency messages alike', 'Public and served-agency messages alike' in sendby)
client.post('/manager/handoff/settings', data={'enabled': 'on', 'send_to': 'W6EOC'})
with app.app_context():
    on = handoff_view.settings()['enabled']
html = general()
check('choosing USB stick switches the hand-off on', on and 'name="enabled" value="on" checked' in html)
check('the result says USB stick', 'Sending messages: set to USB stick' in html)
client.post('/manager/handoff/settings', data={'enabled': 'off', 'send_to': 'W6EOC'})
with app.app_context():
    off = not handoff_view.settings()['enabled']
html = general()
check('choosing Pat (radio) switches it off', off and 'id="sendByPat" name="enabled" value="off" checked' in html)
check('the big status says Pat (radio)', 'Messages leave by: Pat (radio)' in html)
login('operator')
html = general()
check('an operator sees the state but no choice', 'Only an admin can change how messages are sent' in html
      and 'id="sendByUsb"' not in html)
login('admin')

print('\n--- Network admin card ---')
# Since 31 Oct 2026 each server keeps its own list (a new server starts empty); the QTH's package fills
# the QTH's list once from the old card.  Do the same here, then check the card shows it.
import network_admin  # noqa: E402
with app.app_context():
    network_admin.save({'rows': network_admin.QTH_LIST, 'note': network_admin.QTH_NOTE})
html = general()
check('the System tab has the Network admin card, after System health (moved 2026-10-18)',
      0 <= html.find('id="netwatchCard"') < html.find('id="networkAdmin"') and 'id="networkAdmin"' in
      html[html.index('id="tab-system"'):])
na = html[html.index('id="networkAdmin"'):][:12000]
for link in ('https://192.168.223.1', 'https://unifi.ui.com', 'https://192.168.209.108',
             'http://kj6ttn-qth-node.local.mesh', 'http://10.10.69.129', 'https://10.10.69.140:8089',
             'http://10.10.69.136', 'http://10.10.69.141', 'https://10.10.69.135',
             'kj6ttn-pointed-to-south-mountain-5g', 'kj6ttn-pointedtomellowlane-5g', 'kj6ttn-pointed-to-simi-north-5g'):
    check('links to %s' % link, 'href="%s' % link in na or link in na)
check('every link opens in a new tab without handing over the Manager page (13: direct Pat link removed 2026-10-19)',
      na.count('target="_blank"') == na.count('rel="noopener"') == 13, (na.count('target="_blank"'), na.count('rel="noopener"')))
check('each row says which side to be on', na.count('UniFi side') >= 3 and na.count('AREDN side') >= 8)
r = client.get('/manager?tab=general')
with client.session_transaction() as s:
    s.clear()
r = client.get('/manager?tab=general')
check('nobody logged out sees it (Manager login)', 'networkAdmin' not in r.get_data(as_text=True))

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
