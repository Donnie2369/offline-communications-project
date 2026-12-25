"""Afternoon batch 2026-10-19: device in the message log, translator, Recovery Kit additions.

    SESSION_COOKIE_SECURE=0 python3 tests/test_afternoon_20261019.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('SESSION_COOKIE_SECURE', '0')
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import device_info  # noqa: E402
import message_log  # noqa: E402

print('\n--- device and network ---')
IPH = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1'
AND = 'Mozilla/5.0 (Linux; Android 14; SM-S918U) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
check('iPhone named with its iOS and browser', device_info.device_of(IPH) == 'iPhone, iOS 17.4, Safari 17', device_info.device_of(IPH))
check('Android named with its model', device_info.device_of(AND) == 'Android 14 (SM-S918U), Chrome 120', device_info.device_of(AND))
check('networks by address', device_info.network_of('192.168.213.4') == 'shelter Wi-Fi'
      and device_info.network_of('192.168.217.9') == 'Calls + Info Wi-Fi' and device_info.network_of('192.168.208.50') == 'Ops network'
      and device_info.network_of('192.168.211.123') == 'AREDN side')

with app.test_request_context('/forms/send', headers={'User-Agent': IPH, 'X-Real-IP': '192.168.213.45'}):
    from flask import request
    cap_dir = os.path.join(os.path.dirname(BASE) if 'BASE' in dir() else '/tmp', 'captive-test')
    os.makedirs(cap_dir, exist_ok=True)
    import time as _t
    json.dump({'192.168.213.45': _t.time()}, open(os.path.join(cap_dir, 'released.json'), 'w'))
    d = device_info.capture(request, cap_dir)
check('capture: address from nginx, network, device, pop-up time',
      d['ip'] == '192.168.213.45' and d['network'] == 'shelter Wi-Fi' and d['device'].startswith('iPhone')
      and d.get('popup_at', '').endswith('Z'), d)
line = message_log.describe({'event': 'filed', 'seq': 7, 'from_name': 'Jane D', 'to_name': 'Bob', 'from_device': d})
check('the Manager log line says who and from which device',
      'filed by Jane D' in line and 'iPhone, iOS 17.4, Safari 17' in line and 'shelter Wi-Fi' in line and '192.168.213.45' in line, line)
line = message_log.describe({'event': 'agency_saved', 'file': 'x.txt', 'form': 'ICS-213', 'sender': 'Pat Lee (CERT)', 'from_device': d})
check('served-agency forms too', 'Pat Lee' in line and 'shelter Wi-Fi' in line, line)
check('older log lines without a device read as before',
      message_log.describe({'event': 'filed', 'seq': 1, 'from_name': 'A', 'to_name': 'B'}) == 'Message 1 filed by A for B')

src = open(os.path.join(HERE, '..', 'public_intake.py')).read()
check('public filings capture the device (log and saved record, never the message)',
      'from_device=g.public_device' in src and "'submitted_from'" in src)
check('agency filings capture it', 'from_device=_dev' in open(os.path.join(HERE, '..', 'app.py')).read())
tpl = os.path.join(HERE, '..', 'templates')
check('the public form says the device is recorded', 'records the device and network' in open(os.path.join(tpl, 'public', 'send.html')).read())
check('the agency sign-in says so', 'records your name, agency and the device' in open(os.path.join(tpl, 'agency', 'signin.html')).read())

print('\n--- translator ---')
root = os.path.join(HERE, '..', '..')
page = open(os.path.join(root, 'site', 'info', 'translate', 'index.html')).read()
check('Translate page: text and listen, secure-page note, compat.js first',
      '/translate/api/text' in page and '/translate/api/listen' in page and 'isSecureContext' in page
      and page.find('compat.js') < page.find('<script>'))
check('linked from the Info page', '/info/translate/' in open(os.path.join(root, 'site', 'info', 'index.html')).read())
ng = open(os.path.join(root, 'nginx', 'nginx.conf')).read()
check('nginx routes /translate/api/ with a limit', 'location /translate/api/' in ng and 'zone=translate' in ng)
dc = open(os.path.join(root, 'docker-compose.yml')).read()
check('translate service and LibreTranslate (started separately, profile)', '  translate:' in dc and 'profiles: ["translator"]' in dc)

print('\n--- Recovery Kit ---')
man = json.load(open(os.path.join(root, 'recovery_kit', 'manifest.json')))
ids = {i['id'] for i in man['items']}
want = {'kiwix-desktop', 'kiwix-android', 'kiwix-tools', 'meshtastic-firmware', 'meshtastic-android', 'js8call', 'varac',
        'organic-maps', 'osmand', 'fdroid', 'tftpd64', 'iperf3-win', 'winmtr', 'rescuezilla', 'virtualbox', 'calibre'}
check('all the new programs are in the kit', want <= ids, sorted(want - ids))
check('no App Store items', not any('apps.apple.com' in json.dumps(i) for i in man['items']))
check('the kit can collect manuals (crawl method)', 'def crawl(' in open(os.path.join(root, 'recovery_kit', 'recovery_helper.py')).read())

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
