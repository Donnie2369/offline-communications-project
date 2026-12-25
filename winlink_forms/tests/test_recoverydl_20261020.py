"""Recovery Kit card: a Download link for every item (2026-10-20).

    python tests/test_recoverydl_20261020.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
import tempfile

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)
sys.path.insert(0, os.path.join(os.path.dirname(APP_ROOT), 'recovery_kit'))

WORK = tempfile.mkdtemp(prefix='recoverydl-test-')
FORMS = os.path.join(WORK, 'Standard_Forms')
os.makedirs(FORMS)
os.chdir(WORK)
os.environ.update({
    'FLASK_ENV': 'production', 'SECRET_KEY': 'test-secret', 'STANDARD_FORMS_PATH': FORMS,
    'ADMIN_PASSWORD': 'admin-test-pw', 'OPERATOR_PASSWORD': 'operator-test-pw',
    'PAT_BASE_URL': 'http://127.0.0.1:1', 'RRI_TICK_SECONDS': '0', 'SESSION_COOKIE_SECURE': '0',
})
for stale in ('BASE_PATH', 'APPLICATION_ROOT', 'RRI_DATA_ROOT', 'PUBLIC_MESSAGE_MODE'):
    os.environ.pop(stale, None)

import app as app_module      # noqa: E402
import recovery_view          # noqa: E402

app = app_module.app
client = app.test_client()
fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


ISO = 'ubuntu-26.04.1-live-server-amd64.iso'
status = {'updated': '2026-10-20T23:00:00Z', 'disk': {'kit': 5e11, 'free': 1e12, 'reserve': 5e10}, 'items': {
    'ubuntu-server': {'name': 'Ubuntu Server (LTS)', 'category': '1-operating-systems', 'method': 'index',
                      'state': 'ok', 'version': '26.04.1', 'bytes': 2927861760,
                      'files': [{'name': ISO, 'size': 2927861760, 'check': 'maker sha256'}]},
    'rufus': {'name': 'Rufus', 'category': '2-rescue-tools', 'method': 'github', 'state': 'ok', 'version': 'v4.15',
              'bytes': 3e6, 'files': [{'name': 'rufus-4.15.exe', 'size': 1.5e6}, {'name': 'rufus-4.15p.exe', 'size': 1.5e6}]},
    'manuals': {'name': 'Radio manuals', 'category': '5-utilities', 'method': 'manual', 'state': 'ok',
                'files': [{'name': 'IC 7300 manual.pdf', 'size': 9e6}]},
    'win-media': {'name': 'Windows 11 and 10 install media', 'category': '1-operating-systems', 'method': 'manual',
                  'state': 'manual', 'files': []},
    'ubuntu-mirror': {'name': 'Ubuntu package mirror', 'category': '6-mirrors', 'method': 'debmirror', 'state': 'ok',
                      'bytes': 1.5e11},
    'own-images': {'name': "This server's Docker images", 'category': '9-rebuild-this-server', 'method': 'docker_save',
                   'state': 'ok', 'files': [{'name': 'nginx.tar', 'size': 5e7}]},
    'broken': {'name': 'Some tool', 'category': '2-rescue-tools', 'method': 'index', 'state': 'failed', 'error': 'no answer'},
}}
with app.app_context():
    with open(os.path.join(recovery_view.folder(), 'status.json'), 'w') as f:
        json.dump(status, f)


def page(user, pw):
    # A session set directly, so the test also runs inside the live container, whose real
    # accounts do not know the test passwords.
    with client.session_transaction() as s:
        s.clear()
        s.update(logged_in=True, username=user, role=user)
    return client.get('/manager?tab=wiki').get_data(as_text=True)


print('\n--- the card links each item to its file in /recovery/ ---')
html = page('admin', 'admin-test-pw')
iso_href = '/recovery/1-operating-systems/Ubuntu_Server_LTS/26.04.1/' + ISO
check('Ubuntu Server has one Download button to the ISO (newest version folder)',
      'href="%s" download' % iso_href in html, re.findall(r'href="(/recovery/1-op[^"]+)"', html))
check('an item with several files offers each one, plus its folder and checksums',
      '/recovery/2-rescue-tools/Rufus/v4.15/rufus-4.15p.exe' in html and 'Download (2)' in html
      and 'href="/recovery/2-rescue-tools/Rufus/"' in html)
check('a file added by hand links straight from its folder, spaces made safe',
      '/recovery/5-utilities/Radio_manuals/IC%207300%20manual.pdf' in html)
check('a software mirror opens its own folder', 'href="/recovery/6-mirrors/ubuntu/"' in html and 'Open folder' in html)
check("this server's own Docker images are not linked (they are not served)",
      '9-rebuild-this-server' not in ' '.join(re.findall(r'href="([^"]+)"', html)))
check('an item still to add by hand, or with a problem, has no Download button',
      not re.search(r'Windows_11_and_10[^"]*"', html) and '/Some_tool/' not in html)

print('\n--- everyone who sees the card can download ---')
html = page('operator', 'operator-test-pw')
check('an operator sees the Download buttons (no Check buttons)', 'href="%s" download' % iso_href in html
      and 'title="Check this one now"' not in html)

print('\n--- the links match how the helper names its folders ---')
try:
    import recovery_helper
    names = ['Ubuntu Server (LTS)', "This server's Docker images", '1-operating-systems', 'v4.15', 'a/b c', '..x..']
    check('same safe_name as the Recovery Kit helper',
          all(recovery_helper.safe_name(n) == recovery_view.safe_name(n) for n in names))
    m = json.load(open(os.path.join(os.path.dirname(APP_ROOT), 'recovery_kit', 'manifest.json')))
    items = m['items'] if isinstance(m, dict) else m
    check('every manifest folder override is known to the card',
          {i['id']: i['folder'] for i in items if i.get('folder')} == recovery_view.FOLDER_OVERRIDES)
except ImportError as e:
    print('  (helper not importable here: %s)' % e)

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
