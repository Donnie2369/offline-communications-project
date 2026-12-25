"""Manager update zimwatch-20261018: a running ZIM copy that is not really downloading shows on its card
and as a line in the Manager banner on every tab.

    python3 tests/test_zimwatch_20261018.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import library_manager  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'

with app.app_context():
    ZD = library_manager.zim_dir()
os.makedirs(ZD, exist_ok=True)


def jobs(health=None, state='running'):
    j = {'id': 'abc123def456', 'kind': 'youtube', 'url': 'https://www.youtube.com/@AmericanGunsmith',
         'title': 'American Gunsmith Institute', 'folder': 'self-reliance', 'since': 'all', 'small': True,
         'state': state, 'container': 'c1', 'progress': {'done': 3, 'total': 40}, 'started_at': '2026-10-18T20:56:57Z'}
    if health is not None:
        j['health'] = health
    with open(os.path.join(ZD, 'jobs.json'), 'w') as f:
        json.dump({'jobs': [j]}, f)


STUCK = {'level': 'stuck', 'code': 'dns', 'since': '2026-10-17T23:18:07Z',
         'text': 'American Gunsmith Institute: it cannot look up internet addresses (DNS), so every video is failing. '
                 'If the internet is up, Cancel and start the copy again.'}

print('\n--- healthy copy ---')
jobs({})
wiki = client.get('/manager?tab=wiki').get_data(as_text=True)
gen = client.get('/manager?tab=general').get_data(as_text=True)
check('no warning on the card', 'Not downloading:' not in wiki and 'Having trouble:' not in wiki)
check('no banner line', 'id="zimAlert"' not in gen and 'id="zimAlert"' not in wiki)

print('\n--- stuck on DNS ---')
jobs(STUCK)
wiki = client.get('/manager?tab=wiki').get_data(as_text=True)
gen = client.get('/manager?tab=general').get_data(as_text=True)
card = wiki[wiki.index('id="zimCard"'):][:30000]
check('the running copy says Not downloading, in plain words, with since',
      'Not downloading:' in card and 'cannot look up internet addresses' in card and '2026-10-17 23:18' in card, card[:3000])
check('the card text leaves out the title (already shown above it)', 'Not downloading:</strong>\n          it cannot' in card or 'Not downloading:</strong>\n          it cannot'.replace('\n          ', ' ') in card or ': American Gunsmith Institute: it' not in card)
check('banner line on the General tab, red, linking to the copy',
      'id="zimAlert"' in gen and 'alert-danger' in gen[gen.index('id="zimAlert"') - 80:gen.index('id="zimAlert"')]
      and 'Make a ZIM:' in gen and '#zimCard' in gen and '23:18' in gen)
check('and on other tabs', 'id="zimAlert"' in client.get('/manager?tab=submissions').get_data(as_text=True))

print('\n--- throttled (warning) ---')
jobs({'level': 'warn', 'code': 'blocked', 'since': '2026-10-18T21:00:00Z',
      'text': 'American Gunsmith Institute: YouTube is refusing or slowing the downloads.'})
gen = client.get('/manager?tab=general').get_data(as_text=True)
check('yellow banner line', 'id="zimAlert"' in gen and 'alert-warning' in gen[gen.index('id="zimAlert"') - 80:gen.index('id="zimAlert"')])
wiki = client.get('/manager?tab=wiki').get_data(as_text=True)
check('card says Having trouble', 'Having trouble:' in wiki)

print('\n--- finished or cancelled copies never warn ---')
jobs(STUCK, state='cancelled')
check('no banner for a copy that is not running', 'id="zimAlert"' not in client.get('/manager?tab=general').get_data(as_text=True))

print('\n--- text is escaped ---')
jobs({'level': 'stuck', 'code': 'dns', 'since': '2026-10-18T21:00:00Z', 'text': 'X: <script>alert(1)</script>'})
gen = client.get('/manager?tab=general').get_data(as_text=True)
check('no raw script from a title or log in the banner', '<script>alert(1)</script>' not in gen and '&lt;script&gt;' in gen)

with client.session_transaction() as s:
    s.clear()
check('logged out: nothing', 'zimAlert' not in client.get('/forms/login').get_data(as_text=True) if client.get('/forms/login').status_code == 200 else True)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
