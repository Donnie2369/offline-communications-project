"""Manager on a laptop started from the boot stick (12 Nov 2026, BOOT_STICK=yes, KIT_KIND=usb):

    * no Offline Resources or Shelter Feed tab;
    * no system monitor, updates, tamper, hub, help, network, backup or certificate cards;
    * the power card is "Turn off this laptop" only, and it holds back while messages are only in memory.

    python3 tests/test_bootstick_manager_20261112.py      (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys

os.environ.pop('KIT_KIND', None)
os.environ.pop('BOOT_STICK', None)
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import handoff_view  # noqa: E402
import power_view  # noqa: E402


def login():
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = 'admin'
        s['username'] = 'tester'


def page(tab):
    return client.get('/manager?tab=%s' % tab).get_data(as_text=True)


def tab_bar(html):
    i = html.index('id="managerTabs"')
    return html[i:html.index('</ul>', i)]


login()
print('\n--- a server (no boot stick) is unchanged ---')
h = page('system')
check('a server still has Offline Resources', 'tab=wiki' in tab_bar(h))
check('a server still has the restart and shut down card', 'Restart or shut down the server' in h)

os.environ['KIT_KIND'] = 'usb'
os.environ['BOOT_STICK'] = 'yes'
print('\n--- a boot-stick laptop ---')
h = page('system')
bar = tab_bar(h)
check('no Offline Resources tab', 'tab=wiki' not in bar)
check('no Shelter Feed tab', 'tab=updates' not in bar)
check('Waiting to Send, Sent and System tabs stay', all('tab=%s' % t in bar for t in ('waiting', 'sent', 'system')))
for card in ('id="netwatchCard"', 'id="hubCard"', 'id="tamperCard"', 'id="certCard"', 'id="backupCard"'):
    check('no %s' % card, card not in h)
check('the power card says Turn off this laptop', 'Turn off this laptop' in h)
check('no Restart button on a boot stick', 'Restart</button>' not in h)

with app.app_context():
    spool = handoff_view.folder('spool')
    with open(os.path.join(spool, 'm1.json'), 'w') as f:
        json.dump({'content': 'x'}, f)
    pfolder = os.path.join(manager_settings.data_folder(), 'power')
os.makedirs(os.path.join(pfolder, 'requests'), exist_ok=True)
open(os.path.join(pfolder, 'helper.txt'), 'w').write('boot stick\n')
with app.test_request_context():
    check('a filed message not yet on any stick counts as only in memory', power_view.memory_only() == 1)
_real = power_view.memory_only
power_view.memory_only = lambda: 1     # the page's own pass tidies a made-up spool file away, so from here: one message
h = page('system')
check('one message only in memory is shown in red', 'id="memoryOnly"' in h and '1 message only' in h)
client.post('/manager/power/shutdown', data={'checked': '1'})
check('Turn off is held back while a message is only in memory', not os.listdir(os.path.join(pfolder, 'requests')))
client.post('/manager/power/shutdown', data={'checked': '1', 'anyway': '1'})
check('"Turn off anyway" goes ahead', len(os.listdir(os.path.join(pfolder, 'requests'))) == 1)
client.post('/manager/power/restart', data={'checked': '1'})
check('a restart is never asked on a boot stick', len(os.listdir(os.path.join(pfolder, 'requests'))) == 1)
with app.app_context():
    open(os.path.join(handoff_view.folder('done'), 'm1.json'), 'w').write('{}')
power_view.memory_only = lambda: 0
h = page('system')
check('once it is on a stick: "Every message is on a stick"', 'id="memorySafe"' in h)

os.environ.pop('KIT_KIND', None)
os.environ.pop('BOOT_STICK', None)
print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED: %s' % (len(fails), fails)))
sys.exit(1 if fails else 0)
