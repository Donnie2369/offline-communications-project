"""Updates no longer start the certbot container with no command (17 Dec 2026).

`docker compose up` started certbot on every update; with no command it printed "doesn't know how to configure the
web server" and stopped, leaving an "Exited (1)" container.  It is in its own profile now; the nightly renewal
(`docker compose run --rm certbot renew ...`) names it, which turns the profile on.

    python3 setup/tests/test_certbot_profile_20261217.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

TOP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ok = fail = 0


def check(name, cond, extra=''):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(('  ok   ' if cond else '  FAIL ') + name + ('' if cond else '  [%s]' % str(extra)[-300:]))


src = open(os.path.join(TOP, 'docker-compose.yml'), encoding='utf-8').read()
block = re.search(r'\n  certbot:\n(.*?)(?=\n  [a-z_]+:\n|\Z)', src, re.S)
check('certbot is still in the compose file (the nightly renewal runs it)', bool(block))
check('...in its own profile, so "up" leaves it alone', block and 'profiles: ["certbot"]' in block.group(1))
check('...with its certificate folders as before', block and './data/letsencrypt:/etc/letsencrypt' in block.group(1)
      and './data/certbot/cloudflare:/cloudflare:ro' in block.group(1))
check('...and no restart policy (it must never run by itself)', block and 'restart:' not in block.group(1))
health = open(os.path.join(TOP, 'setup', 'health-check.sh'), encoding='utf-8').read()
check('the health check still treats a stopped certbot as normal', 'runs only to renew the certificate' in health)

if shutil.which('docker') and subprocess.run(['docker', 'compose', 'version'], capture_output=True).returncode == 0:
    d = tempfile.mkdtemp()
    shutil.copy(os.path.join(TOP, 'docker-compose.yml'), d)
    open(os.path.join(d, '.env'), 'w').close()
    for f in set(re.findall(r'\./[A-Za-z_/.-]*\.env', src)):
        os.makedirs(os.path.join(d, os.path.dirname(f)), exist_ok=True)
        open(os.path.join(d, f), 'w').close()
    up = subprocess.run(['docker', 'compose', 'config', '--services'], cwd=d, capture_output=True, text=True)
    check('compose: "up" does not start certbot', up.returncode == 0 and 'certbot' not in up.stdout.split(), up.stderr)
    on = subprocess.run(['docker', 'compose', '--profile', 'certbot', 'config', '--services'], cwd=d, capture_output=True, text=True)
    check('compose: with its profile, certbot is there', 'certbot' in on.stdout.split(), on.stderr)
else:
    print('  skip compose checks (docker compose not here)')

print('\n== %d ok, %d FAIL' % (ok, fail))
sys.exit(1 if fail else 0)
