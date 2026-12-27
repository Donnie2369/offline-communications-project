"""Real-browser check (27 Dec 2026): a served-agency person signs in, fills in a form and presses Submit, then
Save, with the safety code (csrf_guard.py) ON, under /forms, the way a station runs it.  On 27 Dec every form was
refused ("Error saving check-in to server"): the page's own request did not carry the code, and the older tests
switch the check off.

    python3 tests/browser/check_agency_form_in_chrome.py .     (from winlink_forms/; needs playwright and Chrome)
"""
import json
import os
import sys
import threading

APP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
os.chdir(APP)
os.environ.update(KJ6TTN_CSRF_CHECK='1', SESSION_COOKIE_SECURE='0',
                  MESSAGE_RESERVE_GB='0', MESSAGE_RESERVE_PCT='0')
src = open(os.path.join(APP, 'tests', 'test_public_intake.py'), encoding='utf-8').read()
g = {'__file__': os.path.join(APP, 'tests', 'test_public_intake.py'), '__name__': 'browsercheck'}
exec(compile(src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0], 'setup', 'exec'), g)
app = g['app']
folder = os.path.join(g['FORMS'], 'General Forms')
os.makedirs(folder, exist_ok=True)
with open(os.path.join(folder, 'ICS213_Initial.html'), 'w') as f:
    f.write('''<html><body><form id="myform" action="http://{FormServer}:{FormPort}" method="post">
<input name="Subjectline"><input name="Templateversion" type="hidden" value="ICS 213 v1">
<input id="parseme" name="parseme" type="hidden"><input type="submit" value="Submit">
<button type="button" id="save" onclick="SaveData()">Save</button></form>
<script>
function formDataToObject(f){var o={};Array.from(new FormData(f).entries()).forEach(function(e){if(e[0]!='parseme')o[e[0]]=e[1];});
 document.getElementById('parseme').value=JSON.stringify(o);}
function SaveData(){} function saveTextAsFile(){}
document.getElementById('myform').addEventListener('submit',function(){formDataToObject(this);},true);
</script></body></html>''')
with open(os.path.join(folder, 'ICS213.txt'), 'w') as f:
    f.write('Form: ICS213_Initial.html\nSubject: <var Subjectline>\n')

from werkzeug.serving import make_server  # noqa: E402


def under_forms(environ, start_response):                  # as app.py does on a station (the set-up above clears it)
    environ['SCRIPT_NAME'] = '/forms'
    environ['PATH_INFO'] = environ['PATH_INFO'][len('/forms'):] or '/'
    return app(environ, start_response)


srv = make_server('127.0.0.1', 5078, under_forms, threaded=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:5078/forms'
from playwright.sync_api import sync_playwright  # noqa: E402

bad = 0


def note(what, ok, detail=''):
    global bad
    bad += 0 if ok else 1
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   ' + str(detail)[:300]))


with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    page = b.new_page()
    said = []
    page.on('dialog', lambda d: (said.append(d.message), d.accept('test.txt')))
    form = BASE + '/form/General%20Forms/ICS213_Initial.html'
    page.goto(form)
    page.fill('input[name="first"]', 'Pat')
    page.fill('input[name="last"]', 'Lee')
    page.select_option('select[name="agency"]', 'American Red Cross')
    page.fill('input[name="id"]', '77')
    with page.expect_navigation():
        page.click('button:has-text("Continue to the forms")')
    note('after the sign-in, the form asked for is on the screen', page.url == form, page.url)
    for button, subject in (('input[type="submit"]', 'By Submit'), ('#save', 'By Save')):
        page.goto(form)
        page.wait_for_timeout(700)
        page.fill('input[name="Subjectline"]', subject)
        said.clear()
        page.click(button)
        page.wait_for_timeout(2500)
        note(subject + ': the person is told it is saved', any('Your form is saved' in s for s in said), said)
    folder = app.config['SUBMISSIONS_FOLDER']
    kept = [json.load(open(os.path.join(folder, n))) for n in os.listdir(folder) if n.endswith('.txt')]
    note('both are on the server', sorted(k.get('Subjectline', '') for k in kept) == ['By Save', 'By Submit'], kept)
    note('the safety code is not in the saved form', kept and not any('csrf_token' in k for k in kept), kept)

    # an operator corrects one of them from the Manager
    name = [n for n in sorted(os.listdir(folder)) if n.endswith('.txt')][0]
    op = b.new_context().new_page()
    op.on('dialog', lambda d: (said.append(d.message), d.accept()))
    op.goto(BASE + '/login')
    op.fill('input[name="username"]', 'operator')
    op.fill('input[name="password"]', 'operator-test-pw')
    if op.locator('#sharedNo').count():
        op.check('#sharedNo')
    with op.expect_navigation():
        op.press('input[name="password"]', 'Enter')
    op.goto(BASE + '/manager/edit/agency/' + name)
    op.wait_for_timeout(1200)
    op.fill('input[name="Subjectline"]', 'Corrected')
    said.clear()
    op.click('input[type="submit"]')
    op.wait_for_timeout(2500)
    now = json.load(open(os.path.join(folder, name)))
    note('an operator can correct a waiting form', now.get('Subjectline') == 'Corrected' and 'csrf_token' not in now, (said, now))
    b.close()
print('ALL PASSED' if not bad else '%d FAILED' % bad)
os._exit(1 if bad else 0)
