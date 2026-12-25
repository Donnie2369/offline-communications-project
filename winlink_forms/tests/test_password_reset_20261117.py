"""Password reset (17 Nov 2026): own changes need the current password, a reset by
another admin signs that person out and tells them, the recovery code, and
sudo reset-admin (tools/reset_admin.py).

    python3 tests/test_password_reset_20261117.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import subprocess
import sys
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

USERS = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'users')


def flashes(c=None):
    c = c or client
    with c.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


def login(c, user, pw):
    with c.session_transaction() as s:
        s.clear()
    r = c.post('/login', data={'username': user, 'password': pw, 'shared': 'no'})
    return r.status_code == 302 and '/login' not in r.headers.get('Location', '')


def signed_in(c):
    r = c.get('/manager?tab=users')
    return r.status_code == 200


print('\n--- your own password needs the current one, admins too ---')
check('admin signs in', login(client, 'admin', 'admin-test-pw'))
flashes()
client.post('/manager/users/add', data={'username': 'ann', 'role': 'admin', 'password': 'annpass123', 'password2': 'annpass123'})
flashes()
client.post('/manager/users/admin/password', data={'password': 'newadmin99', 'password2': 'newadmin99'})
check('an admin changing their own password without the current one is refused',
      any('current password was not right' in m for m in flashes()))
client.post('/manager/users/admin/password', data={'current': 'admin-test-pw', 'password': 'newadmin99', 'password2': 'newadmin99'})
check('with the current one it changes', any('Password for admin changed' in m for m in flashes()))
check('the Users tab asks for the current password on your own row',
      'Your current password' in client.get('/manager?tab=users').get_data(as_text=True))

print('\n--- a reset by another admin signs that person out and tells them ---')
ann = app.test_client()
check('ann signs in on another computer', login(ann, 'ann', 'annpass123') and signed_in(ann))
flashes(ann)
client.post('/manager/users/ann/password', data={'password': 'reset-by-admin1', 'password2': 'reset-by-admin1'})
flashes()
r = ann.get('/manager?tab=users')
check('ann is signed out at her next click', r.status_code == 302 and '/login' in r.headers.get('Location', ''))
check('and told why', any('password was changed' in m for m in flashes(ann)))
check('the old password no longer works', not login(ann, 'ann', 'annpass123'))
flashes(ann)
check('the new one does', login(ann, 'ann', 'reset-by-admin1'))
check('the next sign-in says who reset it', any('reset by an admin on the Users tab by admin' in m for m in flashes(ann)))
check('the notice shows only once', login(ann, 'ann', 'reset-by-admin1') and not any('reset' in m for m in flashes(ann)))
check('the admin who did it is still signed in', signed_in(client))

print('\n--- recovery code ---')
page = client.get('/manager?tab=users').get_data(as_text=True)
check('the Users tab says none made yet', 'none made yet' in page and 'Make a recovery code' in page)
r = client.post('/manager/users/recovery')
html = r.get_data(as_text=True)
m = re.search(r'([A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4})', html)
check('a new code is shown once', r.status_code == 200 and m is not None)
code = m.group(1) if m else ''
check('no 0, O, 1 or I in it', code and not re.search(r'[01OI]', code))
stored = open(os.path.join(USERS, 'recovery.json')).read()
check('only a hash of it is kept', code and code not in stored and code.replace('-', '') not in stored)
check('the file is owner-only', (os.stat(os.path.join(USERS, 'recovery.json')).st_mode & 0o077) == 0)
check('the Users tab now says when it was made', 'one was made' in client.get('/manager?tab=users').get_data(as_text=True))
anon = app.test_client()
check('the sign-in page links to Forgot password?', 'Forgot password?' in anon.get('/login').get_data(as_text=True))
check('the Forgot page shows the form', 'Recovery code' in anon.get('/forgot').get_data(as_text=True))
h = anon.post('/forgot', data={'username': 'admin', 'code': 'AAAA-BBBB-CCCC-DDDD', 'password': 'xxxxxxxx9', 'password2': 'xxxxxxxx9'}).get_data(as_text=True)
check('a wrong code changes nothing', 'do not match' in h and login(anon, 'admin', 'newadmin99'))
with anon.session_transaction() as s:
    s.clear()
h = anon.post('/forgot', data={'username': 'operator', 'code': code, 'password': 'xxxxxxxx9', 'password2': 'xxxxxxxx9'}).get_data(as_text=True)
check('the code does not work for an operator account', 'do not match' in h)
r = anon.post('/forgot', data={'username': 'ADMIN', 'code': code.lower().replace('-', ' '), 'password': 'recovered-1', 'password2': 'recovered-1'})
html = r.get_data(as_text=True)
m2 = re.search(r'([A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4})', html)
check('the right code (any case, spaces) sets the new password', 'Password set' in html)
check('and a new code is shown once', m2 is not None and m2.group(1) != code)
r = client.get('/manager?tab=users')
check('the admin signed in elsewhere is signed out', r.status_code == 302)
flashes()
check('the new password works', login(anon, 'admin', 'recovered-1'))
check('the next sign-in says it was reset with the recovery code', any('with the recovery code' in m for m in flashes(anon)))
with anon.session_transaction() as s:
    s.clear()
h = anon.post('/forgot', data={'username': 'admin', 'code': code, 'password': 'again-xxx9', 'password2': 'again-xxx9'}).get_data(as_text=True)
check('the used code no longer works', 'do not match' in h)
for _ in range(6):
    h = anon.post('/forgot', data={'username': 'admin', 'code': 'WRONG-CODE', 'password': 'again-xxx9', 'password2': 'again-xxx9'}).get_data(as_text=True)
check('after 5 wrong tries it says to wait an hour', 'Too many wrong tries' in h)
h = anon.post('/forgot', data={'username': 'admin', 'code': m2.group(1) if m2 else '', 'password': 'again-xxx9', 'password2': 'again-xxx9'}).get_data(as_text=True)
check('even the right code waits out the hour', 'Too many wrong tries' in h)
h = anon.post('/forgot', headers={'X-Real-IP': '10.9.8.7'}, data={'username': 'admin', 'code': 'WRONG', 'password': 'again-xxx9', 'password2': 'again-xxx9'}).get_data(as_text=True)
check('someone else\'s junk tries do not lock out a different address', 'Too many wrong tries' not in h and 'do not match' in h)
changes = open(os.path.join(USERS, 'changes.jsonl')).read()
check('the reset is in the change list, never the password or code',
      'recovery code' in changes and 'recovered-1' not in changes and code not in changes)

print('\n--- sudo reset-admin (tools/reset_admin.py) ---')
env = dict(os.environ, RESET_ADMIN_FOLDER=os.path.abspath(USERS), ADMIN_USERNAME='admin', ADMIN_PASSWORD='admin-test-pw')
script = ('import getpass, builtins, runpy, sys; answers=iter(["at-server-9", "at-server-9"]); '
          'getpass.getpass=lambda p="": next(answers); builtins.input=lambda p="": ""; '
          'sys.argv=["reset_admin.py"]; runpy.run_path("tools/reset_admin.py", run_name="__main__")')
r = subprocess.run([sys.executable, '-c', script], cwd=os.path.dirname(HERE), env=env, capture_output=True, text=True)
check('Enter picks the main admin and the password is set', r.returncode == 0 and 'Done. The password for admin' in r.stdout, r.stdout + r.stderr)
check('it works with the new password', login(anon, 'admin', 'at-server-9'))
check('and says it was reset at the server', any('at the server (sudo reset-admin)' in m for m in flashes(anon)))
script_bad = script.replace('"at-server-9", "at-server-9"', '"short", "short", "a" * 9, "b" * 9, "c" * 9, "d" * 9')
r = subprocess.run([sys.executable, '-c', script_bad], cwd=os.path.dirname(HERE), env=env, capture_output=True, text=True)
check('three bad tries change nothing', r.returncode == 1 and 'Nothing changed' in r.stdout and login(anon, 'admin', 'at-server-9'))
wrapper = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'host', 'reset-admin', 'reset-admin')).read()
check('the host command needs sudo and runs the tool in the forms container',
      'id -u' in wrapper and 'docker exec -it winlink-forms python3 tools/reset_admin.py' in wrapper)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED')
