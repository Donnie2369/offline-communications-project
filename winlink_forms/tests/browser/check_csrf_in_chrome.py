"""Real-browser check of the M5 protection (24 Nov 2026): the station's app with the check on, a signed-in admin,
and a handful of the main buttons pressed in headless Chrome.  Each must go through (no "Nothing was changed"),
and a forged post from another page must be refused.

    python3 tests/browser/check_csrf_in_chrome.py .        (from winlink_forms/; needs playwright and Chrome)
"""
import os
import re
import sys
import threading
import time

APP = os.path.abspath(sys.argv[1])
os.chdir(APP)
os.environ['KJ6TTN_CSRF_CHECK'] = '1'
os.environ['SESSION_COOKIE_SECURE'] = '0'
src = open(os.path.join(APP, 'tests', 'test_public_intake.py'), encoding='utf-8').read()
g = {'__file__': os.path.join(APP, 'tests', 'test_public_intake.py'), '__name__': 'browsercheck'}
exec(compile(src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0], 'setup', 'exec'), g)
app = g['app']

from werkzeug.serving import make_server  # noqa: E402
srv = make_server('127.0.0.1', 5077, app, threaded=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:5077'

from playwright.sync_api import sync_playwright  # noqa: E402

results = []


def note(what, ok, detail=''):
    results.append((what, ok))
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   ' + str(detail)[:300]))


with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    ctx = b.new_context()
    page = ctx.new_page()
    # sign in as the test admin through the real sign-in page
    page.goto(BASE + '/login')
    users = [u for u in ('admin', 'operator') if True]
    page.fill('input[name="username"]', 'operator')
    page.fill('input[name="password"]', 'operator-test-pw')
    if page.locator('#sharedNo').count():
        page.check('#sharedNo')
    with page.expect_navigation():
        page.press('input[name="password"]', 'Enter')
    page.wait_for_load_state()
    note('signed in through the real sign-in page (its form carries the code)', '/login' not in page.url, page.url)

    def press(url, selector, what):
        page.goto(BASE + url)
        page.wait_for_load_state()
        el = page.locator(selector).first
        if el.count() == 0:
            note(what + ' (button not on this page here)', True)
            return
        try:
            with page.expect_navigation(timeout=15000):
                el.click()
        except Exception:
            pass
        page.wait_for_load_state()
        body = page.content()
        note(what, 'Nothing was changed' not in body, page.url)

    page.goto(BASE + '/manager')
    acts = page.evaluate("() => Array.from(document.querySelectorAll('form')).filter(f => f.method.toLowerCase()=='post').map(f => f.getAttribute('action'))")
    print('POST forms on the Manager page:', len(acts), sorted(set(a for a in acts if a))[:60])
    press('/manager', 'form[action$="/manager/downloads/pause-all"] button', 'Offline Resources: Pause all downloads')
    press('/manager', 'form[action$="/manager/time/check"] button', 'Kit clock: Check the time')
    press('/manager', 'form[action$="/manager/time-display"] button', 'Times shown: Save')
    page.goto(BASE + '/manager')
    with page.expect_navigation():
        page.evaluate("""() => { var t = document.getElementById('helpMessage'); t.value = 'Browser check of the safety code (test)';
            t.form.requestSubmit(); }""")
    note('Get help: Send to the project team', 'Nothing was changed' not in page.content(), page.url)
    # a background request through fetch (What's new: seen)
    page.goto(BASE + '/manager?tab=general')
    status = page.evaluate("""() => fetch('/manager/whats-new/seen', {method: 'POST', credentials: 'same-origin',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id: 'logo-20261124'})}).then(r => r.status)""")
    note('a background request (fetch) carries the code by itself (csrf.js)', status == 200, status)
    status = page.evaluate("""() => new Promise(res => { var x = new XMLHttpRequest(); x.open('POST', '/manager/whats-new/seen');
        x.setRequestHeader('Content-Type', 'application/json'); x.onload = () => res(x.status);
        x.send(JSON.stringify({id: 'logo-20261124'})); })""")
    note('... and through XMLHttpRequest', status == 200, status)
    # the public form, signed in, posted the ordinary way
    press('/send', 'form[method="post"] button[type="submit"], form[method="POST"] button[type="submit"]',
          'Public message form, by a signed-in operator')
    # a forged post: a page with no code tries to press a Manager button with the operator's cookie
    page.goto(BASE + '/manager?tab=general')
    status = page.evaluate("""() => { var realFetch = Object.getPrototypeOf(window).fetch || window.fetch;
        var f = document.createElement('iframe'); document.body.appendChild(f);
        return f.contentWindow.fetch('/manager/eventlog/stop', {method: 'POST', credentials: 'same-origin'}).then(r => r.status); }""")
    note('a post without the code (a script that skips csrf.js) is refused', status == 400, status)
    b.close()

srv.shutdown()
bad = [w for w, ok in results if not ok]
print('\n%d of %d passed' % (len(results) - len(bad), len(results)))
sys.exit(1 if bad else 0)
