"""Security check fixes, 2026-10-19.

    SESSION_COOKIE_SECURE=0 python3 tests/test_secfix_20261019.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('SESSION_COOKIE_SECURE', '0')
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

print('\n--- removed and checked routes ---')
r = client.get('/debug?x=<script>alert(1)</script>')
check('the debug page is gone', r.status_code == 404, r.status_code)
import agency_login  # noqa: E402
with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
for bad in ('../app.py', '..%2fapp.py', 'x/../../app.py', '/etc/hostname'):
    r = client.get('/form/' + bad)
    check('form path %r is refused' % bad, r.status_code in (404, 302, 308) and b'secret_key' not in r.data, r.status_code)
with client.session_transaction() as s:
    s.clear()

print('\n--- login redirect ---')
import manager_users  # noqa: E402
src = open(os.path.join(HERE, '..', 'app.py'), encoding='utf-8').read()
check('after login only our own pages are followed',
      "next_page.startswith('/') and not next_page.startswith('//')" in src)

print('\n--- cookies ---')
out = subprocess.run([sys.executable, '-c',
                      'import os; os.environ.pop("SESSION_COOKIE_SECURE", None);'
                      'src = open("app.py").read(); import re;'
                      'print("SECURE_DEFAULT_ON" if "os.getenv(\'SESSION_COOKIE_SECURE\', \'1\') != \'0\'" in src else "NO")'],
                     cwd=os.path.join(HERE, '..'), capture_output=True, text=True).stdout.strip()
check('the login cookie is https-only unless the tests turn it off', out == 'SECURE_DEFAULT_ON', out)
pa = open(os.path.join(HERE, '..', 'pat_access.py'), encoding='utf-8').read()
check('the Pat cookie is https-only too', "secure=os.getenv('SESSION_COOKIE_SECURE', '1') != '0'" in pa)

print('\n--- images and backups ---')
di = open(os.path.join(HERE, '..', '.dockerignore')).read().split()
check('the settings file never goes into the images (.dockerignore)', '.env' in di and 'submissions/' in di)
ep = open(os.path.join(HERE, '..', 'entrypoint.sh')).read()
check('system backups stay root-only (not opened up at start)', 'chmod 600' in ep and '-prune' in ep)

print('\n--- nginx and compose ---')
ng = open(os.path.join(HERE, '..', '..', 'nginx', 'nginx.conf')).read()
check('the saved Docker images are not served', 'location ^~ /recovery/9-rebuild-this-server/This_server_s_Docker_images/' in ng)
check('the Manager is told the visit is https', ng.count('proxy_set_header X-Forwarded-Proto $scheme;') >= 3)
check('login pages have a limit on tries', 'zone=logins' in ng and 'location = /forms/login' in ng
      and 'location = /filebrowser/api/login' in ng)
check('Manager, Pat and File Browser cannot be framed by other sites', ng.count('X-Frame-Options SAMEORIGIN') >= 4)
check('Tailscale names no longer served', 'ts\\.net' not in ng)
dc = open(os.path.join(HERE, '..', '..', 'docker-compose.yml')).read()
check('Grav has no port of its own on the server', '8090:80' not in dc)
check('Pat P2P defaults to localhost, IPv4, overridable by PAT_P2P_BIND (2026-12-22)',
      '"${PAT_P2P_BIND:-127.0.0.1}:8774:8774"' in dc)

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
