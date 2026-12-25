"""The helpers on Ubuntu itself, older than the program (22 Nov 2026): Install now can't replace them, so the
Manager says so and gives the one line to type at the server.

    python3 tests/test_helpers_stamp_20261122.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
sys.path.insert(0, os.path.join(REPO, 'setup'))
import helpers_stamp  # noqa: E402


def login():
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = 'admin'
        s['username'] = 'tester'


print('\n--- the fingerprint ---')
a = helpers_stamp.fingerprint(REPO)
check('the same files give the same fingerprint', a == helpers_stamp.fingerprint(REPO))
t = tempfile.mkdtemp()
for d in ('host/power', 'setup', 'winlink_forms'):
    os.makedirs(os.path.join(t, d))
shutil.copy(os.path.join(REPO, 'host', 'power', 'kj6ttn-power'), os.path.join(t, 'host', 'power'))
one = helpers_stamp.fingerprint(t)
with open(os.path.join(t, 'host', 'power', 'kj6ttn-power'), 'a') as fh:
    fh.write('\n# changed\n')
check('a changed helper changes the fingerprint', helpers_stamp.fingerprint(t) != one)
os.makedirs(os.path.join(t, 'host', 'power', 'tests'))
open(os.path.join(t, 'host', 'power', 'tests', 'x.py'), 'w').write('x')
two = helpers_stamp.fingerprint(t)
open(os.path.join(t, 'host', 'power', 'tests', 'x.py'), 'w').write('y')
check('a helper\'s tests do not count', helpers_stamp.fingerprint(t) == two)

print('\n--- the Manager ---')
with app.app_context():
    sub = app.config.get('SUBMISSIONS_FOLDER', 'submissions')
hj = os.path.join(sub, 'manager', 'helpers.json')
login()
html = client.get('/manager?tab=system').get_data(as_text=True)
check('nothing known: no warning', 'id="helpersOld"' not in html)
subprocess.run([sys.executable, os.path.join(REPO, 'setup', 'helpers_stamp.py'), 'wanted', sub], check=True)
html = client.get('/manager?tab=system').get_data(as_text=True)
check('an update noted what it wants, setup host never ran since: the warning and the line to type',
      'id="helpersOld"' in html and 'setup/setup.sh host' in html)
check('24 Nov: a Copy button and the step-by-step guide link; no button that runs it',
      'id="helpersCopy"' in html and '#running-the-helpers-update-command-line' in html
      and 'method="POST" action="/manager/helpers' not in html)
guide = open(os.path.join(REPO, 'docs', 'GUIDE.md'), encoding='utf-8').read()
check('24 Nov: the guide says how to open a command line (own screen, Windows ssh, the first-time question, the hidden password)',
      '#### Running the helpers update (command line)' in guide and 'Ctrl+Alt+T' in guide and 'ssh n0call@192.168.1.50' in guide
      and 'Are you sure you want to continue connecting' in guide and 'Nothing shows while you type the password' in guide)
subprocess.run([sys.executable, os.path.join(REPO, 'setup', 'helpers_stamp.py'), 'installed', sub], check=True)
html = client.get('/manager?tab=system').get_data(as_text=True)
check('setup host put the same helpers in: no warning', 'id="helpersOld"' not in html)
d = json.load(open(hj))
d['wanted'] = 'something-newer'
json.dump(d, open(hj, 'w'))
check('a newer version wants other helpers: the warning', 'id="helpersOld"' in client.get('/manager?tab=system').get_data(as_text=True))
out = subprocess.run([sys.executable, os.path.join(REPO, 'setup', 'helpers_stamp.py'), 'check', sub],
                     capture_output=True, text=True).stdout
check('the update log gets the same line', 'bash setup/setup.sh host' in out)
check('Install now notes what it wants after a good update', 'helpers_stamp.py" wanted' in
      open(os.path.join(REPO, 'setup', 'hub-update-steps.sh')).read())
check('setup host records what it put in', 'helpers_stamp.py" installed' in open(os.path.join(REPO, 'setup', 'setup.sh')).read())

print()
if fails:
    print('%d FAILURE(S):' % len(fails))
    for f in fails:
        print('  - %s' % f)
    sys.exit(1)
print('ALL PASSED')
