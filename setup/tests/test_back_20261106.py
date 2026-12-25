"""B = back in setup.sh (6 Nov 2026): back to the previous section, and back to the start of this section.

    python3 setup/tests/test_back_20261106.py        (needs pexpect: pip install pexpect)
"""
import os
import subprocess
import sys
import tempfile

try:
    import pexpect
except ImportError:
    print('skipped: pexpect not installed'); sys.exit(0)

top = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
t = tempfile.mkdtemp()
app, home = os.path.join(t, 'app'), os.path.join(t, 'home')
os.makedirs(app); os.makedirs(home)
subprocess.run('git -C "%s" ls-files -z | (cd "%s" && xargs -0 tar c) | tar x -C "%s"' % (top, top, app), shell=True, check=True)
import re
tv = re.search(r'^Terms version ([0-9.]*[0-9])', open(os.path.join(top, 'docs', 'TERMS.md')).read(), re.M).group(1)
open(os.path.join(app, '.env'), 'w').write('TERMS_ACCEPTED=2026-11-06T12:00Z by test on test (terms %s)\n' % tv)
env = dict(os.environ, HOME=home, SETUP_NO_SUDO='1', SETUP_ALLOW_ROOT='1', TERM='xterm')
c = pexpect.spawn('bash setup/setup.sh timezone station name', cwd=app, env=env, encoding='utf-8', timeout=30)
out = []
c.logfile_read = type('L', (), {'write': lambda self, x: out.append(x), 'flush': lambda self: None})()
c.expect('Time zone'); c.expect(r'B = back\) '); c.sendline('')
c.expect('Station call sign'); c.sendline('B')
c.expect('Time zone'); c.expect(r'B = back\) '); c.sendline('')
c.expect('Station call sign'); c.sendline('N0CALL')
c.expect('Website title'); c.sendline('b')
c.expect('Station call sign'); c.sendline('N0CALL')
c.expect('Website title'); c.sendline('Test Title')
c.expect('find-by-name'); c.sendline('n')
c.expect(pexpect.EOF)
screen = ''.join(out)
envf = open(os.path.join(app, '.env')).read()
fails = []
def check(name, ok):
    print(('  ok    ' if ok else '  FAIL  ') + name)
    if not ok: fails.append(name)
check('B at the first question of a section goes to the previous section', 'Back: the previous section.' in screen)
check('B later in a section goes to the start of the section', 'Back: the start of this section.' in screen)
check('the hint is shown once', screen.count('type B and press Enter to go back') == 1)
check('the answers after going back are the ones kept', 'STATION_CALL=N0CALL' in envf and 'SITE_TITLE=Test Title' in envf)
print('\nALL PASSED' if not fails else '\n%d FAILURE(S)' % len(fails))
sys.exit(1 if fails else 0)
