"""A way back from a served-agency form (fair testing, 23 Oct 2026).

    SESSION_COOKIE_SECURE=0 python3 tests/test_formnav_20261023.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('SESSION_COOKIE_SECURE', '0')
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

print('\n--- the back bar on a form ---')
os.makedirs(os.path.join(FORMS, 'ICS USA Forms'), exist_ok=True)
with open(os.path.join(FORMS, 'ICS USA Forms', 'Nav Test Initial.html'), 'w') as f:
    f.write('<html><head><title>t</title></head><body class="x"><form action="http://{FormServer}:{FormPort}">'
            '<input name="a"></form></body></html>')
with open(os.path.join(FORMS, 'ICS USA Forms', 'NoBody Initial.html'), 'w') as f:
    f.write('<form><input name="a"></form>')
with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
r = client.get('/form/ICS USA Forms/Nav Test Initial.html')
page = r.get_data(as_text=True)
check('the form opens', r.status_code == 200, r.status_code)
check('the bar is there, once', page.count('id="kj6ttn-form-nav"') == 1)
check('it sits first inside <body>', '<body class="x"><div id="kj6ttn-form-nav"' in page)
check('"All forms" goes to the forms list', 'href="/"' in page.split('kj6ttn-form-nav')[1].split('All forms')[0])
check('"Website" goes to the site', page.split('kj6ttn-form-nav')[1].split('Website')[0].count('href="/"') >= 1)
check('both ask before leaving', page.count('Leave this form? Nothing you have typed is sent yet.') == 2)
check('the form still posts to our server', 'action="/submit' in page or 'action="' + '/submit' in page, page[:400])
r = client.get('/form/ICS USA Forms/NoBody Initial.html')
check('a form with no <body> tag still gets the bar', 'kj6ttn-form-nav' in r.get_data(as_text=True))
import app as appmod  # noqa: E402
check('under /forms the links are /forms/ and /',
      'href="/forms/"' in appmod._add_form_nav('<body>', '/forms/', '/') and
      appmod._add_form_nav('<body>', '/forms/', '/').count('href="/"') == 1)

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
