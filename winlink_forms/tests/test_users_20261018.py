"""Users tab, and the smaller changes of 2026-10-18 21:40 (one served-agency list,
Pat on the network admin card, "Make a Report", hover text on buttons).

    python3 tests/test_users_20261018.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))


def flashes():
    with client.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


def pane(html, key):
    start = html.index('id="tab-%s"' % key)
    nxt = html.find('class="tab-pane', start + 10)
    return html[start:nxt if nxt != -1 else len(html)]


def login(user, pw):
    with client.session_transaction() as s:
        s.clear()
    r = client.post('/login', data={'username': user, 'password': pw})
    flashes()
    return r.status_code == 302 and '/login' not in r.headers.get('Location', '')


def users_pane():
    return pane(client.get('/manager?tab=users').get_data(as_text=True), 'users')


print('\n--- the Users tab ---')
check('the .env admin signs in as before', login('admin', 'admin-test-pw'))
page = client.get('/manager?tab=users').get_data(as_text=True)
check('a Users tab on the Manager', 'id="tab-users"' in page and 'bi-person-badge"></i> Users' in page)
u = pane(page, 'users')
check('it lists everyone, the built-in accounts too', 'admin' in u and 'operator' in u and u.count('built in') >= 2)
check('no password or hash is ever on the page', 'pbkdf2' not in page and 'scrypt' not in page and 'admin-test-pw' not in page)

print('\n--- adding people ---')
client.post('/manager/users/add', data={'username': 'kj6abc', 'name': 'Ann Lee', 'call': 'kj6abc', 'role': 'operator',
                                        'password': 'short', 'password2': 'short'})
check('a short password is refused', any('at least 8' in m for m in flashes()))
client.post('/manager/users/add', data={'username': 'kj6abc', 'name': 'Ann Lee', 'call': 'kj6abc', 'role': 'operator',
                                        'password': 'longenough1', 'password2': 'different1'})
check('two different passwords are refused', any('do not match' in m for m in flashes()))
client.post('/manager/users/add', data={'username': 'kj6abc', 'name': 'Ann Lee', 'call': 'kj6abc', 'role': 'operator',
                                        'password': 'longenough1', 'password2': 'longenough1', 'note': 'night shift'})
check('added', any('kj6abc added as operator' in m for m in flashes()))
u = users_pane()
check('shown with name, call sign (upper case), role and note', 'Ann Lee' in u and 'KJ6ABC' in u and 'night shift' in u)
client.post('/manager/users/add', data={'username': 'KJ6ABC', 'role': 'operator', 'password': 'x' * 9, 'password2': 'x' * 9})
check('the same name twice is refused', any('already an account' in m for m in flashes()))
client.post('/manager/users/add', data={'username': 'bad name', 'role': 'operator', 'password': 'x' * 9, 'password2': 'x' * 9})
check('a name with a space is refused', any('User name' in m for m in flashes()))
stored = open(os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'users', 'users.json')).read()
check('the password is stored only as a hash', 'longenough1' not in stored and 'password_hash' in stored)

print('\n--- the new person signs in ---')
check('kj6abc signs in', login('kj6abc', 'longenough1'))
with client.session_transaction() as s:
    check('as an operator', s.get('role') == 'operator')
u = users_pane()
check('an operator sees the whole list too', 'admin' in u and 'kj6abc' in u)
check('but not the Add form', 'Add a person' not in u)
client.post('/manager/users/add', data={'username': 'sneaky', 'role': 'admin', 'password': 'x' * 9, 'password2': 'x' * 9})
check('an operator cannot add people', 'sneaky' not in users_pane())
client.post('/manager/users/admin/password', data={'password': 'y' * 9, 'password2': 'y' * 9})
check('nor set someone else\'s password', login('admin', 'admin-test-pw'))
login('kj6abc', 'longenough1')
client.post('/manager/users/kj6abc/password', data={'current': 'wrong', 'password': 'newpass99', 'password2': 'newpass99'})
check('own password: the current one must be right', any('not right' in m for m in flashes()))
client.post('/manager/users/kj6abc/password', data={'current': 'longenough1', 'password': 'newpass99', 'password2': 'newpass99'})
check('own password changed', login('kj6abc', 'newpass99') and not login('kj6abc', 'longenough1'))

print('\n--- an admin manages accounts ---')
login('admin', 'admin-test-pw')
client.post('/manager/users/kj6abc/details', data={'name': 'Ann Lee', 'call': 'KJ6ABC', 'role': 'admin', 'note': ''})
check('role changed', 'bg-danger">admin' in users_pane().split('kj6abc')[1][:2000])
client.post('/manager/users/kj6abc/password', data={'password': 'resetpass1', 'password2': 'resetpass1'})
check('a forgotten password is reset by an admin', login('kj6abc', 'resetpass1'))
with client.session_transaction() as s:
    check('and the role change took effect', s.get('role') == 'admin')
login('admin', 'admin-test-pw')
# kj6abc is signed in elsewhere; turning it off signs it out at its next click.
other = app.test_client()
other.post('/login', data={'username': 'kj6abc', 'password': 'resetpass1'})
check('kj6abc is signed in on another device', other.get('/manager').status_code == 200)
client.post('/manager/users/kj6abc/disable')
check('turned off: it cannot sign in', not login('kj6abc', 'resetpass1'))
r = other.get('/manager')
check('and the other device is signed out at its next click', r.status_code == 302 and '/login' in r.headers['Location'])
login('admin', 'admin-test-pw')
check('shown as disabled', '>disabled</span>' in users_pane())
client.post('/manager/users/kj6abc/enable')
check('turned on again', login('kj6abc', 'resetpass1'))
login('admin', 'admin-test-pw')
client.post('/manager/users/kj6abc/remove')
check('removed', '<strong>kj6abc</strong>' not in users_pane() and not login('kj6abc', 'resetpass1'))

print('\n--- built-in accounts and the last admin ---')
login('admin', 'admin-test-pw')
client.post('/manager/users/admin/disable')
check('the last admin cannot be turned off', any('last admin' in m for m in flashes()) and login('admin', 'admin-test-pw'))
client.post('/manager/users/operator/remove')
check('a built-in account cannot be removed', any('built in' in m for m in flashes()))
client.post('/manager/users/operator/password', data={'password': 'operator-new-1', 'password2': 'operator-new-1'})
check('a built-in password can be changed here, replacing the .env one',
      login('operator', 'operator-new-1') and not login('operator', 'operator-test-pw'))
login('admin', 'admin-test-pw')
u = users_pane()
check('each change is listed with who made it', 'Recent changes' in u and 'admin password set operator' in
      re.sub(r'<[^>]+>', '', u).replace('  ', ' '))
check('last sign-in shown', 'never' in u or 'class="ktime"' in u)

print('\n--- the smaller changes ---')
page = client.get('/manager?tab=general').get_data(as_text=True)
check('Pat is on the network admin card (behind the login only; the direct port was closed 2026-10-19)',
      'http://192.168.208.83:8080' not in page and 'Pat, the Winlink program' in page)
w = pane(client.get('/manager?tab=waiting').get_data(as_text=True), 'waiting')
check('the second served-agency list is gone', 'Their copies in the Winlink outbox' not in w)
src = open(os.path.join(HERE, '..', 'templates', 'netwatch', '_card.html')).read()
check('"Make a Report"', 'Make a Report' in src)
untitled = []
for root, _dirs, files in os.walk(os.path.join(HERE, '..', 'templates')):
    for name in files:
        rel = os.path.relpath(os.path.join(root, name), os.path.join(HERE, '..', 'templates'))
        if not name.endswith('.html') or rel.startswith(('public', 'captive')) or rel in (
                'index.html', 'form.html', 'login.html', 'direct_rri_welfare.html', 'agency/signin.html',
                'rri_batch/intake.html', 'rri_batch/sent.html'):
            continue
        t = open(os.path.join(root, name), encoding='utf-8').read()
        for m in re.finditer(r'<(button|a)\b([^>]*)>', t):
            if m.group(1) == 'a' and 'btn' not in m.group(2):
                continue
            if 'title=' not in m.group(2) and 'data-bs-toggle="tab"' not in m.group(2):
                untitled.append('%s:%d' % (rel, t[:m.start()].count('\n') + 1))
check('every Manager button has hover text', not untitled, untitled[:10])

print('\n--- Pat behind the Manager login ---')
import pat_access
fresh = app.test_client()
check('without a pass, nginx is told no', fresh.get('/auth/pat').status_code == 401)
r = fresh.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
sc = ' '.join(r.headers.getlist('Set-Cookie'))
# Any order and number of attributes (Secure and HttpOnly both come before Path since 19 Oct).
m = re.search(r'kj6ttn_pat=([^;\s]+)(?:;[^;]*)*?; Path=/pat/(?:;|\s|$)', sc)
check('signing in gives a Pat pass for /pat/ only', m is not None, sc)
token = m.group(1) if m else ''
with app.test_request_context():
    check('the pass names the account', pat_access.check(token) == 'admin')
    check('a forged pass is refused', pat_access.check('eyJ1IjoiYWRtaW4ifQ.x.y') == '')
c2 = app.test_client()
# nginx passes the /pat/ request's cookies along with its question.
from importlib.metadata import version as _version
_wz = _version('werkzeug')
if int(_wz.split('.')[0]) >= 3 or _wz.startswith('2.3'):
    c2.set_cookie('kj6ttn_pat', token)
else:
    c2.set_cookie('localhost', 'kj6ttn_pat', token)
r = c2.get('/auth/pat')
check('with the pass, nginx is told yes', r.status_code == 204, r.status_code)
r = fresh.get('/login?next=/pat/')
check('already signed in: the login sends straight back to Pat', r.status_code == 302 and r.headers['Location'].endswith('/pat/'))
r = fresh.get('/logout')
check('Sign out takes the pass away', re.search(r'kj6ttn_pat=(""|);', ' '.join(r.headers.getlist('Set-Cookie'))) is not None,
      r.headers.getlist('Set-Cookie'))

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
