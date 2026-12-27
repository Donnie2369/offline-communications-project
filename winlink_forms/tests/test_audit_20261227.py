"""Things found by clicking through a real station (27 Dec 2026): guide pictures, the page after signing in again, an
unused tab and the sign-in, a download that isn't there.

    python3 tests/test_audit_20261227.py          (from winlink_forms/)
"""
import os
import re
import sys
import tempfile
import time

os.environ['KJ6TTN_CSRF_CHECK'] = '0'
os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import app as station

c = app.test_client()
check('when the sign-in ends: not told to a stranger', c.get('/manager/session/when').status_code == 401)
with c.session_transaction() as s:
    s.update(logged_in=True, username='admin', role='admin', computer='shared', signed_in_at=int(time.time()),
             last_active=int(time.time()) - 600)
page = c.get('/manager/guide/').get_data(as_text=True)
pics = [p for p in set(re.findall(r'<img[^>]+src="([^"]+)"', page)) if not p.startswith(('data:', 'http'))]
gone = [p for p in pics if c.get('/manager/guide/' + p).status_code != 200]
check('every picture in the guide opens (%d)' % len(pics), len(pics) > 80 and not gone, gone[:3])
check('no way out of the pictures folder', c.get('/manager/guide/images/../index.html').status_code == 404)
with c.session_transaction() as s:
    s['last_active'] = int(time.time()) - 600
before = c.get('/manager/session/when').get_json()['out_at']
with c.session_transaction() as s:
    check('asking when it ends does not keep it going', int(time.time()) - s['last_active'] >= 599
          and before - time.time() < 900 - 580)
page = c.get('/manager').get_data(as_text=True)
check('the laptop backup helper is offered only when it is there',
      ('KJ6TTN-laptop-backup.zip' in page) == os.path.isfile(os.path.join(app.static_folder, 'backup', 'KJ6TTN-laptop-backup.zip')))
for base, asked, want in (('http://localhost/forms', '/forms/manager/time/check', False), ('http://localhost/forms', '/forms/manager?tab=system', True),
                          ('http://localhost/forms', '/pat/', True), ('http://localhost/forms', '/forms/nothing-here', False),
                          ('http://localhost', '/manager/time/check', False), ('http://localhost', '/manager', True)):
    with app.test_request_context('/login', base_url=base):
        check('after signing in, %s %s' % (asked, 'opens' if want else 'goes to the Manager instead'), station._can_open(asked) is want)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED')
