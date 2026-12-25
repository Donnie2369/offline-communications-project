"""Sign-in time limits for shared computers (7 Nov 2026).

    python3 tests/test_signin_20261107.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import signin_limits  # noqa: E402


def sign_in(kind, **extra):
    with client.session_transaction() as s:
        s.clear()
        s.update({'logged_in': True, 'role': 'admin', 'username': 'tester', 'computer': kind,
                  'signed_in_at': int(time.time()), 'last_active': int(time.time())})
        s.update(extra)


def page(tab='general', **headers):
    return client.get('/manager?tab=%s' % tab, headers=headers)


NAV = {'Sec-Fetch-Mode': 'navigate'}
REFRESH = {'Sec-Fetch-Mode': 'cors'}

print('\n--- the sign-in page asks once per computer ---')
client.get('/logout')
html = client.get('/login').get_data(as_text=True)
check('the question is on the sign-in page', signin_limits.QUESTION in html and 'name="shared"' in html)
client.set_cookie('kj6ttn_computer', 'station')
html = client.get('/login').get_data(as_text=True)
check('... and not once this computer has answered', 'name="shared"' not in html)
client.delete_cookie('kj6ttn_computer')

print('\n--- every Manager page ---')
sign_in('shared')
html = page(**NAV).get_data(as_text=True)
check('Log out is in the top bar', 'id="logoutButton"' in html)
check('the "Are you still there?" box is on the page', 'Are you still there?' in html and 'id="signinBox"' in html)
check('the Users tab has the time limits card', 'id="signinCard"' in page('users', **NAV).get_data(as_text=True))

print('\n--- a shared computer ---')
old = int(time.time()) - 16 * 60
sign_in('shared', last_active=old, signed_in_at=old)
r = page(**REFRESH)
check('16 minutes idle: a page refreshing itself is refused', r.status_code == 401)
r = page(**NAV)
with client.session_transaction() as s:
    check('... and the sign-in is gone', 'logged_in' not in s)
sign_in('shared', last_active=int(time.time()) - 14 * 60)
page(**REFRESH)
with client.session_transaction() as s:
    check('14 minutes: still signed in, and the self-refresh did not count as someone using it',
          s.get('logged_in') and s['last_active'] < int(time.time()) - 13 * 60)
page(**NAV)
with client.session_transaction() as s:
    check('opening a page counts as someone using it', s['last_active'] >= int(time.time()) - 2)
sign_in('shared', last_active=int(time.time()) - 14 * 60)
client.post('/manager/session/alive')
with client.session_transaction() as s:
    check('"Stay signed in" (and mouse or keys) resets the clock', s['last_active'] >= int(time.time()) - 2)

print('\n--- a station computer ---')
sign_in('station', signed_in_at=int(time.time()) - 3 * 3600, last_active=int(time.time()) - 3 * 3600)
check('3 hours idle on a station computer: still signed in', page(**REFRESH).status_code == 200)
sign_in('station', signed_in_at=int(time.time()) - 4 * 3600 - 60)
html = page(**NAV).get_data(as_text=True)
check('past 4 hours: still signed in, the password box is on the page', 'Shift check' in html)
r = client.post('/manager/session/confirm', data={'password': 'wrong'})
check('the wrong password is refused', r.status_code == 403)
sign_in('station', signed_in_at=int(time.time()) - 4 * 3600 - 16 * 60)
page(**NAV)
with client.session_transaction() as s:
    check('no one typed it within 15 minutes: signed out', 'logged_in' not in s)

print('\n--- the settings ---')
sign_in('shared')
client.post('/manager/signin-limits', data={'shared_minutes': '30', 'station_hours': '6'})
with app.app_context():
    check('saved: 30 minutes and 6 hours', signin_limits.settings() == {'shared_minutes': 30, 'station_hours': 6})
client.post('/manager/signin-limits', data={'shared_minutes': '1', 'station_hours': '6'})
with app.app_context():
    check('1 minute is refused (5 to 240)', signin_limits.settings()['shared_minutes'] == 30)
sign_in('shared', last_active=int(time.time()) - 20 * 60)
check('with 30 minutes, 20 idle is fine', page(**REFRESH).status_code == 200)
r = client.post('/manager/this-computer', data={'shared': 'no'})
check('an admin can mark this computer station-only', 'kj6ttn_computer=station' in r.headers.get('Set-Cookie', ''))
with client.session_transaction() as s:
    s['role'] = 'operator'
client.post('/manager/signin-limits', data={'shared_minutes': '60', 'station_hours': '6'})
with app.app_context():
    check('an operator cannot change the limits', signin_limits.settings()['shared_minutes'] == 30)

if fails:
    print('\n%d FAILED' % len(fails))
    sys.exit(1)
print('\nALL PASSED')
