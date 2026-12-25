"""Boot sticks card: when this version's image arrives in the Recovery Kit, the card asks the writer to list the
images again by itself (13 Dec 2026: the QTH downloaded it, but the card read a list from 19 Nov and said "none").

    python3 tests/test_bootstick_image_arrived_20261213.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import bootstick_view as bv  # noqa: E402
import update_view  # noqa: E402

update_view.this_version = lambda: '2026.12.13-test'
with app.test_request_context('/manager'):
    bf = bv.folder()
    rf = bv._recovery_folder()
os.makedirs(rf, exist_ok=True)
open(os.path.join(bf, 'helper.txt'), 'w').write('installed')
req = os.path.join(bf, 'requests')


def put_devices(at, images):
    json.dump({'at': at, 'sticks': [], 'images': images}, open(os.path.join(bf, 'devices.json'), 'w'))


def put_recovery(state, version, ok_at):
    json.dump({'items': {bv.IMAGE_ITEM: {'state': state, 'version': version, 'ok_at': ok_at}}},
              open(os.path.join(rf, 'status.json'), 'w'))


def clear():
    for n in os.listdir(req):
        os.remove(os.path.join(req, n))


def lists():
    return [n for n in os.listdir(req) if n.endswith('-list.json')]


print('\n--- the image arrived after the last list (the QTH, 13 Dec) ---')
clear()
put_devices('2026-11-20T06:31:00Z', [{'version': '2026.11.22.5-test'}])
put_recovery('ok', '2026.12.13-test', '2026-12-13T15:50:00Z')
with app.test_request_context('/manager'):
    st = bv.state()
check('the card asks the writer to look again', len(lists()) == 1, os.listdir(req))
with app.test_request_context('/manager'):
    bv.state()
check('only once while that request waits', len(lists()) == 1, os.listdir(req))

print('\n--- the writer has looked since ---')
clear()
put_devices('2026-12-13T15:51:00Z', [{'version': '2026.12.13-test'}])
with app.test_request_context('/manager'):
    st = bv.state()
check('the image is on the card now', st['image'] and st['image']['version'] == '2026.12.13-test', st['image'])
check('no new request', not lists())

print('\n--- no image for this version yet ---')
clear()
put_devices('2026-11-20T06:31:00Z', [])
put_recovery('waiting', '2026.11.22.5-test', '2026-11-20T06:00:00Z')
with app.test_request_context('/manager'):
    bv.state()
check('nothing asked', not lists())

print('\n--- the writer helper is not installed ---')
os.remove(os.path.join(bf, 'helper.txt'))
put_recovery('ok', '2026.12.13-test', '2026-12-13T15:50:00Z')
with app.test_request_context('/manager'):
    bv.state()
check('nothing asked (no one would answer)', not lists())

print('\n--- a stick list from weeks ago is not shown as current ---')
open(os.path.join(bf, 'helper.txt'), 'w').write('installed')
json.dump({'at': '2026-11-20T06:31:00Z', 'images': [{'version': '2026.12.13-test'}],
           'sticks': [{'path': '/dev/sda', 'model': 'USB SanDisk 3.2Gen1', 'size': 123000000000, 'removable': True}]},
          open(os.path.join(bf, 'devices.json'), 'w'))
with app.test_request_context('/manager'):
    st = bv.state()
check('old list: no sticks offered, marked stale', st['sticks'] == [] and st['list_stale'] is True, (st['sticks'], st['list_stale']))
login_html = None
with client.session_transaction() as sess:
    sess['logged_in'] = True
    sess['role'] = 'admin'
    sess['username'] = 'tester'
html = client.get('/manager?tab=system').get_data(as_text=True)
check('the card says when it last looked and asks to look again', 'The last look for sticks was' in html)
check('the image counts (it was listed)', 'is on this server and signed' in html or st['image'] is not None)

print('\n--- the card refreshes itself while the image is awaited ---')
json.dump({'at': '2026-11-20T06:31:00Z', 'images': [], 'sticks': []}, open(os.path.join(bf, 'devices.json'), 'w'))
put_recovery('waiting', '', '')
html = client.get('/manager?tab=system').get_data(as_text=True)
m = __import__('re').search(r'id="bootstickCard"[^>]*data-refresh-every="(\d+)"', html)
check('every 20 s while waiting for the image', m and m.group(1) == '20', m and m.group(0))

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
