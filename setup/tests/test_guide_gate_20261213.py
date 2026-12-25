"""The release check's guide gate (13 Dec 2026, the owner: the guide goes out with the update, not after).

    python3 setup/tests/test_guide_gate_20261213.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
fails = []


def check(label, cond, extra=''):
    print('  %s %s%s' % ('ok  ' if cond else 'FAIL', label, '' if cond else '  [%s]' % str(extra)[-600:]))
    if not cond:
        fails.append(label)


def run(d):
    r = subprocess.run([sys.executable, os.path.join(d, 'setup', 'check-release.py')], capture_output=True, text=True, cwd=d)
    return r.returncode, r.stdout + r.stderr


W = tempfile.mkdtemp(prefix='guidegate-')
D = os.path.join(W, 'repo')
subprocess.run(['git', 'clone', '-q', '--no-hardlinks', REPO, D], check=True)
# the working copy as it is now (uncommitted changes included)
for rel in subprocess.run(['git', '-C', REPO, 'ls-files', '-m', '-o', '--exclude-standard'], capture_output=True, text=True).stdout.split():
    if os.path.isfile(os.path.join(REPO, rel)):
        os.makedirs(os.path.dirname(os.path.join(D, rel)), exist_ok=True)
        shutil.copy2(os.path.join(REPO, rel), os.path.join(D, rel))
subprocess.run(['git', '-C', D, 'add', '-A'], check=True)
subprocess.run(['git', '-C', D, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'now', '--allow-empty'], check=True)
subprocess.run([sys.executable, 'setup/release_verify.py', 'make', '.'], cwd=D, capture_output=True, check=True)
VER = open(os.path.join(D, 'winlink_forms', 'VERSION')).read().strip()

print('--- same version as the last signed list: passes ---')
rc, out = run(D)
check('passes', rc == 0, out)
check('no review list when nothing is being released', 'Guide review for this release' not in out, out)

print('\n--- a new version, a screen changed, the guide not ---')
open(os.path.join(D, 'winlink_forms', 'VERSION'), 'w').write('2099.1.1-test\n')
with open(os.path.join(D, 'winlink_forms', 'templates', 'handoff', '_install_stick.html'), 'a') as fh:
    fh.write('\n{# a change #}\n')
rc, out = run(D)
check('fails', rc != 0, out)
check('says the guide has not changed since the last version', 'docs/GUIDE.md has not changed since %s' % VER in out, out)
check('lists the changed screen for the review', '- winlink_forms/templates/handoff/_install_stick.html' in out, out)
check('asks about room, sizes and times', 'room, sizes and times' in out, out)

print('\n--- the guide updated, but its Manager copy not rebuilt ---')
with open(os.path.join(D, 'docs', 'GUIDE.md'), 'a') as fh:
    fh.write('\nA new line for the change.\n')
rc, out = run(D)
check('fails', rc != 0, out)
check("names the Manager's copy and the line that rebuilds it", "Manager's copy of the guide doesn't match" in out
      and 'make-guide-page.py' in out, out)
check('the guide-unchanged line is gone', 'has not changed since' not in out, out)

print('\n--- the Manager copy and the install guide page rebuilt (the page shows the version): passes ---')
subprocess.run([sys.executable, 'docs/tools/make-guide-page.py', 'docs/GUIDE.md', 'Server User Guide', '--folder',
                'winlink_forms/guide'], cwd=D, capture_output=True, check=True)
subprocess.run([sys.executable, 'setup/make-install-kit.py', '--guide', 'docs/install-guide.html'], cwd=D, capture_output=True, check=True)
rc, out = run(D)
check('passes', rc == 0, out)
check('still shows the review list', 'Guide review for this release' in out, out)

print('\n--- the install guide changed, its page not rebuilt ---')
with open(os.path.join(D, 'docs', 'INSTALL-UBUNTU.md'), 'a') as fh:
    fh.write('\nA new install note.\n')
rc, out = run(D)
check('fails, naming the page and the line that rebuilds it', rc != 0 and 'install-guide.html is older' in out, out)

shutil.rmtree(W, ignore_errors=True)
print('\n%s' % ('ALL PASSED' if not fails else '%d FAILURE(S):\n  - ' % len(fails) + '\n  - '.join(fails)))
sys.exit(1 if fails else 0)
