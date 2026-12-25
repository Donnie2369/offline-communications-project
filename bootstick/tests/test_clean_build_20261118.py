"""The boot stick is built only from the committed release, never from the build machine's working folder
(18 Nov 2026: a leftover account file from a test went onto the sticks and replaced the Manager password).

    python3 bootstick/tests/test_clean_build_20261118.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(os.path.dirname(HERE))
src = open(os.path.join(TOP, 'bootstick', 'build-image.sh'), encoding='utf-8').read()
fails = []


def check(label, cond):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        fails.append(label)


check('the program is taken with git archive (committed files only)', 'git -C "$REPO" archive HEAD:winlink_forms' in src)
check('the website pages too', 'git -C "$REPO" archive HEAD:site/info' in src)
check('no plain copy of the working folder is left', 'cd "$REPO/winlink_forms" && tar' not in src
      and 'cp -r "$REPO/site/info/."' not in src)
check('uncommitted program changes stop the build', 'diff --quiet HEAD' in src)
check('any file in submissions or data stops the build', 'Refusing to build: station data' in src)
print()
if fails:
    print('%d FAILURE(S)' % len(fails))
    sys.exit(1)
print('ALL PASSED')
