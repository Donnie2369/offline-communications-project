"""The restart screen (12 Dec 2026): the card sends Restart itself (the page never reloads while the server goes
away), the notice carries its own styling and a timer, and when the server is back a shared computer goes to the
sign-in page while a station computer returns to the same place.  Every other open Manager page says the server
isn't answering and reconnects by itself.

    python3 tests/test_restart_screen_20261212.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import power_view  # noqa: E402
import signin_limits  # noqa: E402


def login(computer='station'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = 'admin'
        s['username'] = 'tester'
        s['computer'] = computer
    client.set_cookie(signin_limits.COOKIE, computer)


with app.app_context():
    pf = power_view.folder()
req = os.path.join(pf, 'requests')
os.makedirs(req, exist_ok=True)
open(os.path.join(pf, 'helper.txt'), 'w').write('installed')
AJAX = {'X-KJ-Ajax': '1'}

print('\n--- the card sends the request itself ---')
login()
d = client.post('/manager/power/restart', data={}, headers=AJAX).get_json()
check('box not ticked: a plain answer, nothing asked', d and d['ok'] is False and 'tick' in d['why'] and not os.listdir(req), d)
d = client.post('/manager/power/restart', data={'checked': '1'}, headers=AJAX).get_json()
check('ticked: ok, and the request is waiting for the helper', d and d['ok'] and d['action'] == 'restart'
      and any(n.endswith('-restart.json') for n in os.listdir(req)), d)
html = client.get('/manager?tab=system').get_data(as_text=True)
check('the waiting line says Restart, not Shut down (bug seen 12 Dec)', 'data-what="restart"' in html, re.findall(r'data-what="\w*"', html))
for n in os.listdir(req):
    os.remove(os.path.join(req, n))
r = client.post('/manager/power/restart', data={'checked': '1'})
check('a plain form post (no JavaScript) still works', r.status_code == 302 and os.listdir(req))
for n in os.listdir(req):
    os.remove(os.path.join(req, n))

print('\n--- the notice works with the server off ---')
html = client.get('/manager?tab=system').get_data(as_text=True)
card = html[html.index('id="powerOverlay"') - 2000:html.index('id="powerOverlay"') + 4000]
check('it carries its own styling (no Bootstrap classes needed)', '#powerOverlay .kjp-box{' in card and 'kjp-spin' in card
      and 'spinner-border' not in card and 'class="card' not in card[card.index('id="powerOverlay"'):])
check('it has a timer', 'id="powerOverlayTime"' in card)
check('no outside files', not re.search(r'(src|href)="https?://', card))

print('\n--- where the page goes when the server is back ---')
check('station computer: same place (data-shared 0)', 'data-shared="0"' in html)
check('the sign-in page is known to the page', 'data-login="/logout"' in html or 'data-login="' in html)
login('shared')
html = client.get('/manager?tab=system').get_data(as_text=True)
check('shared computer: signed out to the sign-in page (data-shared 1)', 'data-shared="1"' in html)

print('\n--- a station that makes the network ---')
os.environ['STATION_KIT'] = 'no'
html = client.get('/manager?tab=system').get_data(as_text=True)
check('not the network: no Wi-Fi note', 'This station makes the network' not in html and 'data-net="0"' in html)
os.environ['STATION_KIT'] = 'yes'
html = client.get('/manager?tab=system').get_data(as_text=True)
check('makes the network: the card says phones drop off and may need to rejoin',
      'This station makes the network' in html and 'may' in html and 'data-net="1"' in html)
os.environ['STATION_KIT'] = 'no'

print('\n--- the scripts ---')
node = shutil.which('node')
scripts = re.findall(r'<script>(.*?)</script>', html, re.S)
power_js = [s for s in scripts if 'powerOverlay' in s]
refresh_js = [s for s in scripts if 'kjPowerBusy' in s and 'CARDNAME' in s]
check('the restart script is on the page', len(power_js) == 1)
check('every refreshing page has the reconnect notice', len(refresh_js) == 1 and 'reconnects by itself' in refresh_js[0])
check('"taking longer than usual" after 6 minutes, with a Try now button', 'LONG=6*60' in power_js[0] and "'Try now'" in power_js[0])
check('shared computers go to the sign-in page, others reload', 'location.href=login' in power_js[0] and 'location.reload()' in power_js[0])
if node:
    for name, js in (('restart', power_js[0]), ('refresh', refresh_js[0])):
        f = tempfile.NamedTemporaryFile('w', suffix='.js', delete=False)
        f.write(js)
        f.close()
        r = subprocess.run([node, '--check', f.name], capture_output=True, text=True)
        check('the %s script is valid JavaScript' % name, r.returncode == 0, r.stderr[:300])
        os.unlink(f.name)
else:
    print('  (node not found: script syntax not checked)')

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
