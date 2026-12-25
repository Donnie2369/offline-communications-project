"""Batch is greyed out unless BATCHING_TEST=yes (31 Oct 2026).

    python3 tests/test_batching_20261031.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import manager_settings  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'


def mode():
    with app.app_context():
        return manager_settings.load()['public_mode']


os.environ.pop('BATCHING_TEST', None)
html = client.get('/manager?tab=public').get_data(as_text=True)
box = html.split('id="batchChoice"')[1][:600]
check('no BATCHING_TEST: Batch greyed and locked (6 Nov 2026 wording)', 'For testing only. Not an approved method.' in html.split('id="batchChoice"')[1][:2000] and 'disabled' in box)
client.post('/manager/settings', data={'public_mode': 'batch'})
client.post('/manager?tab=public', data={'public_mode': 'batch'})
check('... and it cannot be chosen', mode() != 'batch', mode())
os.environ['BATCHING_TEST'] = 'yes'
html = client.get('/manager?tab=public').get_data(as_text=True)
check('BATCHING_TEST=yes: Batch offered', 'In testing, not offered yet' not in html.split('id="batchChoice"')[1][:600])
client.post('/manager', data={'public_mode': 'batch'})
check('... and can be chosen', mode() == 'batch', mode())
client.post('/manager', data={'public_mode': 'single'})
os.environ.pop('BATCHING_TEST', None)
print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
