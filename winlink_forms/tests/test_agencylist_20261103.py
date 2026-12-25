"""After the 2 Nov presentation (3 Nov 2026): the served agency forms list no longer offers the public
welfare message at the top, and the agency sign-in page no longer says "No password".

    python3 tests/test_agencylist_20261103.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import sys
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

GEN = os.path.join(FORMS, 'General Forms')
os.makedirs(GEN, exist_ok=True)
open(os.path.join(GEN, 'ICS213_Initial.html'), 'w').write(
    '<html><body><form id="myform" action="http://{FormServer}:{FormPort}"><input name="Subjectline"></form></body></html>')
open(os.path.join(GEN, 'ICS213.txt'), 'w').write('Form: ICS213_Initial.html\nSubject: <var Subjectline>\n')

print('\n--- the sign-in page ---')
page = client.get('/agency/signin').get_data(as_text=True)
check('no "No password" line for the public to read', 'No password' not in page)
check('still says name, agency and ID go with every form', 'agency and ID are attached to every form' in page)

print('\n--- the agency forms list ---')
r = client.post('/agency/signin', data={'first': 'Pat', 'last': 'Lee', 'agency': 'American Red Cross', 'id': 'ARC-1234'})
check('agency staff sign in', r.status_code in (302, 303), r.status_code)
page = client.get('/').get_data(as_text=True)
check('the list shows the agency forms', 'ICS213' in page or 'ICS 213' in page)
check('no "Direct Forms" welfare message at the top', 'Direct Forms' not in page and 'Welfare message' not in page)
page = client.get('/?q=welfare').get_data(as_text=True)
check('searching "welfare" does not bring it back', 'Direct Forms' not in page)
check('the public welfare form itself still works', client.get('/send').status_code == 200)

print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
