"""The Features card (13 Nov 2026): an admin switches what the station takes, and the communications plan.

    python3 tests/test_features_20261113.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import comms_plan  # noqa: E402
import kit_kind  # noqa: E402
import site_pages  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def logout():
    with client.session_transaction() as s:
        s.clear()


def page(tab='system'):
    return client.get('/manager?tab=%s' % tab).get_data(as_text=True)


pages = tempfile.mkdtemp()
os.makedirs(os.path.join(pages, '03.current-aux-comm-communications-plan'))
plan_md = os.path.join(pages, '03.current-aux-comm-communications-plan', 'default.md')
open(plan_md, 'w').write('---\ntitle: "Communications Plan"\npublished: true\n---\n\nRadio A 2M\n')
comms_plan.PAGES = pages
site_pages.PAGES = pages
for k in ('AGENCY_FORMS', 'WELFARE_FORMS'):
    os.environ.pop(k, None)

print('\n--- the card ---')
login('operator')
check('an operator does not see the card', 'id="featuresCard"' not in page())
login()
html = page()
check('an admin sees it on the System tab', 'id="featuresCard"' in html)
with app.app_context():
    check('nothing chosen, no setup answer: both', kit_kind.offers() == 'both')
check('... and Both is ticked', 'value="both" id="offers-both"\n                   checked' in html or
      'id="offers-both"\n                   checked' in html, html.split('id="featuresCard"')[1][:1500])
check('the plan switch shows, on', 'id="featPlan"' in html and 'aria-label="Communications plan on the website"' in html)
check('weather and network are shown, not switches', 'set at install' in html and 'setup only' in html)

print('\n--- setup said public only; the Manager has not chosen ---')
os.environ['AGENCY_FORMS'] = 'no'
with app.app_context():
    check("setup's answer is used", kit_kind.offers() == 'public' and not kit_kind.agency_forms())
os.environ.pop('AGENCY_FORMS')

print('\n--- switch to served agency only ---')
r = client.post('/manager/features', data={'offers': 'agency', 'plan_present': '1', 'plan_shown': '1'})
check('saved, back to the card', r.status_code == 302 and '#featuresCard' in r.headers['Location'])
with app.app_context():
    check('served agency only now', kit_kind.offers() == 'agency' and kit_kind.agency_forms()
          and not kit_kind.welfare_forms())
    import manager_settings
    s = manager_settings.load()
check('who and when are noted', s.get('offers_changed_by') == 'tester' and s.get('offers_changed_at'))
os.environ['WELFARE_FORMS'] = 'yes'
os.environ['AGENCY_FORMS'] = 'no'
with app.app_context():
    check("the Manager's choice wins over setup's", kit_kind.offers() == 'agency')
os.environ.pop('WELFARE_FORMS')
os.environ.pop('AGENCY_FORMS')
logout()
r = client.get('/send')
check('a visitor no longer gets the public message form', r.status_code == 403
      and 'Messages to family are not taken' in r.get_data(as_text=True), r.status_code)
login()
check('the Public tab says so and points to the card', 'Features card' in page('public'))

print('\n--- the communications plan ---')
client.post('/manager/features', data={'offers': 'agency', 'plan_present': '1'})
text = open(plan_md).read()
check('switched off: hidden, the plan itself kept', 'published: false' in text and 'Radio A 2M' in text)
check('the page as it was is kept', any(n.endswith('.md') for n in os.listdir(os.path.join(
    app.config['SUBMISSIONS_FOLDER'], 'manager', 'comms-plan', 'versions'))))
client.post('/manager/features', data={'offers': 'agency', 'plan_present': '1', 'plan_shown': '1'})
check('switched on again: shown', 'published: true' in open(plan_md).read())

print('\n--- back to both ---')
client.post('/manager/features', data={'offers': 'both', 'plan_present': '1', 'plan_shown': '1'})
with app.app_context():
    check('both', kit_kind.offers() == 'both' and kit_kind.welfare_forms() and kit_kind.agency_forms())
print('\n--- 22 Nov 2026: shelter news on or off ---')
_sw = html.split('id="featNews"')[1][:120] if 'id="featNews"' in html else ''
check('the news switch shows, on', 'checked' in _sw, _sw)
with app.app_context():
    check('news is on by default', kit_kind.news_on())
r = client.post('/manager/features', data={'offers': 'both', 'news_present': '1', 'plan_present': '1', 'plan_shown': '1'}, follow_redirects=True)
with app.app_context():
    check('switched off', not kit_kind.news_on())
check('... and the page says what the home page does now', 'shelter news is off' in r.get_data(as_text=True))
check('... and who changed it', 'by tester' in page().split('Shelter news on the website</div>')[1].split('id="featNews"')[0])
client.post('/manager/features', data={'offers': 'both', 'news_present': '1', 'news_shown': '1', 'plan_present': '1', 'plan_shown': '1'})
with app.app_context():
    check('switched back on', kit_kind.news_on())
login('operator')
client.post('/manager/features', data={'offers': 'both', 'news_present': '1'})
with app.app_context():
    check('an operator cannot switch it off', kit_kind.news_on())
login()

r = client.post('/manager/features', data={'offers': 'everything'})
with app.app_context():
    check('a made-up choice is refused', kit_kind.offers() == 'both')
login('operator')
client.post('/manager/features', data={'offers': 'public'})
with app.app_context():
    check('an operator cannot change it', kit_kind.offers() == 'both')

print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
