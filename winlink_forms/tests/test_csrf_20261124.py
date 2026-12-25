"""Protection on the Manager's buttons (24 Nov 2026, security read M5; csrf_guard.py).

    python3 tests/test_csrf_20261124.py        (from winlink_forms/)

Proves: every route that changes something refuses a signed-in request without the page's safety code (except
the listed machine endpoints); the code from the page works as a form field and as a header; requests from other
websites are refused signed in or not; the public form still works with no sign-in (plain http phones); every
POST form in every template carries the code; every page that sends background requests loads csrf.js; the code
never ends up inside a message.
"""
import glob
import os
import re
import sys

os.environ['KJ6TTN_CSRF_CHECK'] = '1'            # this test: the real check (the older tests turn it off)
os.environ['SESSION_COOKIE_SECURE'] = '0'
HERE = os.path.dirname(os.path.abspath(__file__))
APP_ROOT = os.path.dirname(HERE)
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import csrf_guard  # noqa: E402

fails = []


def check(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        fails.append(what)


def sign_in(role='admin'):
    with client.session_transaction() as s:
        s.clear()
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def sign_out():
    with client.session_transaction() as s:
        s.clear()


def token_from(html):
    m = re.search(r'name="csrf-token" content="([^"]+)"', html) or re.search(r'name="csrf_token" value="([^"]+)"', html)
    return m.group(1) if m else ''


REFUSED = 'Nothing was changed'

print('--- the settings ---')
check('the code lasts the whole sign-in (a kiosk left open all day still works)', app.config['WTF_CSRF_TIME_LIMIT'] is None)
check('plain-http kits and the pop-up are not broken by the https Referer rule', app.config['WTF_CSRF_SSL_STRICT'] is False)
check('the sign-in cookie stays SameSite=Lax', app.config['SESSION_COOKIE_SAMESITE'] == 'Lax')

print('\n--- every changing route, signed in, with no code ---')
sign_in()
skipped, refused, let_through = [], [], []
for rule in app.url_map.iter_rules():
    if not ({'POST', 'PUT', 'PATCH', 'DELETE'} & set(rule.methods)):
        continue
    if rule.endpoint in csrf_guard.EXEMPT:
        skipped.append(rule.endpoint)
        continue
    url = re.sub(r'<(?:[^:>]+:)?([^>]+)>', 'x1', rule.rule)
    r = client.post(url, data={'a': '1'})
    (refused if (r.status_code == 400 and REFUSED in r.get_data(as_text=True)) else let_through).append(
        (rule.rule, r.status_code))
check('all %d changing routes refuse a signed-in request with no code' % len(refused), not let_through, let_through[:10])
check('only the listed machine endpoints are left out, each with its reason', skipped == list(csrf_guard.EXEMPT)
      and all(len(v) > 20 for v in csrf_guard.EXEMPT.values()), skipped)

print('\n--- with the code from the page ---')
page = client.get('/manager?tab=general').get_data(as_text=True)
tok = token_from(page)
check('the Manager page carries the code (meta tag and form fields)', tok and 'name="csrf_token" value="%s"' % tok in page)
r = client.post('/manager/whats-new/seen', data={'csrf_token': tok, 'id': 'logo-20261124'})
check('a form with the code goes through', r.status_code == 200 and REFUSED not in r.get_data(as_text=True), r.status_code)
r = client.post('/manager/whats-new/seen', data={'id': 'logo-20261124'}, headers={'X-CSRFToken': tok})
check('a background request with the X-CSRFToken header goes through', r.status_code == 200, r.status_code)
r = client.post('/manager/whats-new/seen', data={'csrf_token': 'not-the-code', 'key': 'x'})
check('a wrong code is refused', r.status_code == 400 and REFUSED in r.get_data(as_text=True))
html = r.get_data(as_text=True)
check('the refusal is a plain page: what happened, what to do, a Back button', 'Go back, reload the page' in html
      and ('Back</a>' in html or 'Back</button>' in html))
sign_out()
sign_in()
r = client.post('/manager/whats-new/seen', data={'csrf_token': tok, 'key': 'x'})
check("another sign-in's code is refused", r.status_code == 400 and REFUSED in r.get_data(as_text=True))

print('\n--- where the request came from ---')
page = client.get('/manager?tab=general').get_data(as_text=True)
tok = token_from(page)
r = client.post('/manager/whats-new/seen', data={'csrf_token': tok, 'key': 'x'}, headers={'Sec-Fetch-Site': 'cross-site'})
check('a request from another website is refused, even with the code', r.status_code == 400 and REFUSED in r.get_data(as_text=True))
r = client.post('/manager/whats-new/seen', data={'csrf_token': tok, 'key': 'x'}, headers={'Origin': 'https://evil.example'})
check('an Origin naming another host is refused', r.status_code == 400)
r = client.post('/manager/whats-new/seen', data={'csrf_token': tok, 'id': 'logo-20261124'},
                headers={'Origin': 'https://localhost:8443', 'Sec-Fetch-Site': 'same-origin'})
check('the station itself (same host, any port) is fine', r.status_code == 200, r.status_code)
sign_out()
r = client.post('/send', data={'message': 'Help'}, headers={'Sec-Fetch-Site': 'cross-site'})
check('not signed in: a request from another website is still refused', r.status_code == 400 and REFUSED in r.get_data(as_text=True))
r = client.post('/login', data={'username': 'x', 'password': 'y'}, headers={'Origin': 'https://evil.example'})
check('the sign-in page refuses a post from another website (no forced sign-in)', r.status_code == 400)

print('\n--- the public form, not signed in (plain http phones) ---')
r = client.post('/send', data={'message': 'Help'})
check('no sign-in, no code: not refused by this check (the phone may not keep cookies on plain http)',
      REFUSED not in r.get_data(as_text=True), r.status_code)
r = client.post('/send', data={'message_text': 'We are safe at the high school'}, headers={'Sec-Fetch-Site': 'cross-site'})
check('a refused public message is shown again, so nothing typed is lost',
      'We are safe at the high school' in r.get_data(as_text=True))

print('\n--- the code never goes into a message ---')
with app.test_request_context('/submit', method='POST', data={'csrf_token': 'abc', 'Name': 'Jo'}):
    from flask import request
    check('a handler reading the form never sees the code', 'csrf_token' not in request.form
          and request.form.get('Name') == 'Jo' and 'csrf_token' not in request.form.to_dict())
    request.environ['kj6ttn.csrf_reading'] = True
    check('... only the check does', request.form.get('csrf_token') == 'abc')

print('\n--- every page ---')


def form_tags(text):
    """Every <form ...> opening tag, ending at its real '>' (quotes inside attributes are skipped)."""
    i = 0
    while True:
        i = text.lower().find('<form', i)
        if i < 0:
            return
        j, quote = i + 5, None
        while j < len(text):
            c = text[j]
            if text.startswith('{{', j):
                j = text.find('}}', j) + 2
                continue
            if quote:
                if c == quote:
                    quote = None
            elif c in '"\'':
                quote = c
            elif c == '>':
                break
            j += 1
        yield text[i:j + 1], j + 1
        i = j + 1


missing = []
for p in glob.glob(os.path.join(APP_ROOT, 'templates', '**', '*.html'), recursive=True):
    if os.sep + 'captive' + os.sep in p:          # the pop-up's own small program (captive_portal.py), no sign-in
        continue
    s = open(p, encoding='utf-8').read()
    for tag, end in form_tags(s):
        if re.search(r'\bmethod\s*=\s*["\']?post', tag, re.I) and 'csrf_field()' not in s[end:end + 80]:
            missing.append(os.path.relpath(p, APP_ROOT))
check('every POST form in every template carries {{ csrf_field() }} right after its tag (never inside an attribute)',
      not missing, missing)
base = open(os.path.join(APP_ROOT, 'templates', 'base.html'), encoding='utf-8').read()
check('every Manager page has the code for background requests, and csrf.js in its head',
      'csrf_meta()' in base and base.index('js/csrf.js') < base.index('</head>'))
cam = open(os.path.join(APP_ROOT, 'templates', 'media', 'camera.html'), encoding='utf-8').read()
check('the camera page (its own page, sends video in the background) has them too', 'csrf-token' in cam and 'js/csrf.js' in cam)
js = open(os.path.join(APP_ROOT, 'static', 'js', 'csrf.js'), encoding='utf-8').read()
check('csrf.js adds the header to fetch and XMLHttpRequest, and the field to a form built by a script',
      'window.fetch = function' in js and 'XMLHttpRequest.prototype.send' in js and "name = 'csrf_token'" in js)
src = open(os.path.join(APP_ROOT, 'app.py'), encoding='utf-8').read()
check('Winlink forms served to agencies get the code inside each form', 'csrf_guard.csrf_field()' in src)
for name in ('agency_edit.py', 'edit_view.py'):
    check('%s: the edit page built from a Winlink form gets the code' % name,
          'csrf_guard.csrf_field()' in open(os.path.join(APP_ROOT, name), encoding='utf-8').read())

print()
if fails:
    print('FAILED: %d' % len(fails))
    sys.exit(1)
print('ALL PASSED')
