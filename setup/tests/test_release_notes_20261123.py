"""Release notes drafted from WHATS-NEW (23 Nov 2026).   python3 setup/tests/test_release_notes_20261123.py"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import release_notes as rn  # noqa: E402

W = """# What's new and fixed

## 3.0-test
- After updating, type this once at the server: cd ~/docker/auxcomm && bash setup/setup.sh host
- New: a thing.
- Fixed: a crash
  on start.
## 2.0-test
- After updating, type this once at the server: cd ~/docker/auxcomm && bash setup/setup.sh host
- Security: sticks checked.
- The card is clearer.
## 1.0
- New: first.
"""
fails = []


def check(what, ok, got=''):
    print(('ok   ' if ok else 'FAIL ') + what)
    if not ok:
        print(got)
        fails.append(what)


one = rn.draft('3.0-test', '2.0-test', 'Field Test', W)
check('one version: title without -test, only its own lines', one.startswith('# Field Test 3.0\n') and 'sticks checked' not in one, one)
check('sections: steps first, then New and Fixed', one.index('## Before or after') < one.index('## New') < one.index('## Fixed'), one)
check('a line wrapped in the file is one line', '- A crash on start.' in one, one)
stable = rn.draft('3.0-test', '1.0', 'Stable', W)
check('Stable: everything since the last Stable', 'Sticks checked' in stable and 'A thing.' in stable and 'first' not in stable.split('## Known')[0], stable)
check('the same step repeated in two versions is listed once', stable.count('setup.sh host') == 1, stable)
check('lines with no label go under Changed', '## Changed\n- The card is clearer.' in stable, stable)
check('Known issues and Tested on left to fill in', '## Known issues' in stable and '## Tested on' in stable, stable)
none = rn.draft('1.0', None, 'Stable', W)
check('no one-time steps: says Install now is enough', 'Nothing extra' in none, none)
try:
    rn.draft('1.0', '3.0-test', 'Stable', W)
    check('--since newer than the version is refused', False)
except SystemExit:
    check('--since newer than the version is refused', True)
real = rn.draft('2026.11.22.5-test', '2026.11.22.4-test', 'R&D', open(rn.WHATS_NEW, encoding='utf-8').read())
check('the real WHATS-NEW drafts', '# R&D 2026.11.22.5' in real and '## New' in real, real[:300])
print()
print('%d FAILED' % len(fails) if fails else 'all ok')
sys.exit(1 if fails else 0)
