"""The boot stick image kept ready offline, the Manager's side (17 Nov 2026): it tells the Recovery Kit helper
this server's version (and wakes it after an update), and the Boot sticks card shows the download and offers
Get it now and an on/off switch.

    python3 tests/test_bootstick_image_20261117.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
KITRO = tempfile.mkdtemp(prefix='kit-ro-')
os.environ['RECOVERY_KIT_READONLY'] = KITRO
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import bootstick_view  # noqa: E402
import recovery_view  # noqa: E402
import update_view  # noqa: E402


def login(user='admin', pw='admin-test-pw'):
    with client.session_transaction() as s:
        s.clear()
    client.post('/login', data={'username': user, 'password': pw})


with app.app_context():
    RF = recovery_view.folder()
    here = update_view.this_version()
    for n in ('bootstick-want.json', 'bootstick-now.json'):
        try:
            os.remove(os.path.join(RF, n))
        except OSError:
            pass

print('\n--- the background pass tells the helper this server\'s version ---')
with app.app_context():
    bootstick_view.ensure_image_wanted()
want = json.load(open(os.path.join(RF, 'bootstick-want.json')))
check('the version is written for the helper', want == {'version': here, 'off': False}, want)
check('and the helper is woken for the image', json.load(open(os.path.join(RF, 'bootstick-now.json'))).get('item') == 'boot-stick-image')
os.remove(os.path.join(RF, 'bootstick-now.json'))
with app.app_context():
    bootstick_view.ensure_image_wanted()
check('next minute, same version: not woken again', not os.path.exists(os.path.join(RF, 'bootstick-now.json')))

print('\n--- the card ---')
login()
with app.app_context():
    open(os.path.join(bootstick_view.folder(), 'helper.txt'), 'w').write('installed by the test')


def card():
    with app.test_request_context():
        from flask import session
        session['logged_in'] = True
        session['role'] = 'admin'
        return str(bootstick_view.bootstick_card())


json.dump({'running': 'boot-stick-image', 'items': {'boot-stick-image': {'state': 'running', 'note': ''}}},
          open(os.path.join(RF, 'status.json'), 'w'))
os.makedirs(os.path.join(KITRO, 'boot-sticks', here), exist_ok=True)
open(os.path.join(KITRO, 'boot-sticks', here, 'kj6ttn-bootstick-%s.img.xz.part' % here), 'wb').truncate(675 * 10 ** 6)
html = card()
check('while it downloads (older helper): Downloading it now, a rough percent', 'Downloading it now' in html and 'About 42% so far' in html)
# 24 Nov 2026: a helper that reports the file it is fetching: the real size and the shared progress line
import time as _t  # noqa: E402
json.dump({'running': 'boot-stick-image', 'items': {'boot-stick-image': {'state': 'running', 'note': '',
           'checked_at': '2026-11-24T09:15:00Z'}},
           'fetching': {'item': 'boot-stick-image', 'name': 'kj6ttn-bootstick.img.xz', 'done': 789_233_210,
                        'total': 1_578_466_420, 'started_at': int(_t.time()) - 600, 'changed_at': int(_t.time())}},
          open(os.path.join(RF, 'status.json'), 'w'))
html = card()
check('24 Nov: the real size from the helper (1.6 GB, not "about 1.3 GB")', '(1.6 GB)' in html and 'about 1.3 GB' not in html, html[html.find('Downloading'):][:300])
check('24 Nov: the shared progress line with 50% and last activity', 'bootstickImageProgress' in html and '50%' in html
      and 'last activity' in html)
check('24 Nov: "looked" is when the helper last looked for the image', '2026-11-24T09:15:00Z' in html or '2026-11-24 09:15' in html)
json.dump({'running': 'boot-stick-image', 'items': {'boot-stick-image': {'state': 'running', 'note': ''}}},
          open(os.path.join(RF, 'status.json'), 'w'))
check('and the card refreshes itself (every 20 s since 13 Dec)', 'data-refresh-every="20"' in html)
json.dump({'running': None, 'items': {'boot-stick-image': {'state': 'failed', 'error': 'the hub said no (401)'}}},
          open(os.path.join(RF, 'status.json'), 'w'))
html = card()
check('a failed download says why and offers Get it now', 'The download stopped' in html and 'the hub said no' in html
      and 'Get it now' in html)
json.dump({'running': None, 'items': {'boot-stick-image': {'state': 'waiting',
                                                           'note': 'not enough room: 4 GB free, needs 3 GB plus 10 GB kept free'}}},
          open(os.path.join(RF, 'status.json'), 'w'))
check('waiting for room says how much', 'not enough room' in card())
json.dump({'running': None, 'items': {'boot-stick-image': {'state': 'ok', 'note': '%s ready: signature and fingerprint checked' % here}}},
          open(os.path.join(RF, 'status.json'), 'w'))
html = card()
check('once downloaded: says so and points to Look for sticks, not "no image yet" (18 Nov)',
      'has been downloaded' in html and 'on this server yet' not in html)
json.dump({'running': None, 'items': {'boot-stick-image': {'state': 'ok', 'note': '2026.01.01.1-test ready: signature and fingerprint checked'}}},
          open(os.path.join(RF, 'status.json'), 'w'))
html = card()
check('an older version\'s "ready" note does not say this version is downloaded (18 Nov, 17.2 note on a 17.3 server)',
      'has been downloaded' not in html and 'on this server yet' in html and '2026.01.01.1-test ready' not in html)

print('\n--- the buttons ---')
r = client.post('/manager/bootstick/image', data={'do': 'off'})
check('Switch the download off is kept', json.load(open(os.path.join(RF, 'bootstick-want.json')))['off'] is True)
check('the card then says it is off and offers to switch it back on', 'Download switched off' in card()
      and 'Switch the download back on' in card())
with app.app_context():
    json.dump({'version': 'older', 'off': True}, open(os.path.join(RF, 'bootstick-want.json'), 'w'))
    bootstick_view.ensure_image_wanted()
check('after an update it stays off (and does not wake the helper)', json.load(open(os.path.join(RF, 'bootstick-want.json')))
      == {'version': here, 'off': True} and not os.path.exists(os.path.join(RF, 'bootstick-now.json')))
r = client.post('/manager/bootstick/image', data={'do': 'now'})
check('Get it now switches it on and wakes the helper', json.load(open(os.path.join(RF, 'bootstick-want.json')))['off'] is False
      and json.load(open(os.path.join(RF, 'bootstick-now.json')))['item'] == 'boot-stick-image')
with client.session_transaction() as s:
    s.clear()
r = client.post('/manager/bootstick/image', data={'do': 'off'})
check('not signed in: refused', r.status_code in (302, 401, 403)
      and json.load(open(os.path.join(RF, 'bootstick-want.json')))['off'] is False)

print()
if fails:
    print('%d FAILURE(S):' % len(fails))
    for f in fails:
        print('  - %s' % f)
    sys.exit(1)
print('ALL PASSED')
