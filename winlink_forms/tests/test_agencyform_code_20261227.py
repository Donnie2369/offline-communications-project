"""Served-agency forms with the safety code ON, as on a station (27 Dec 2026).  The older agency tests switch the
check off, so they missed that every form was refused.  The real-browser version: tests/browser/.

    python3 tests/test_agencyform_code_20261227.py          (from winlink_forms/)
"""
import json
import os
import re
import sys
import tempfile

os.environ['KJ6TTN_CSRF_CHECK'] = '1'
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
SAVED = app.config['SUBMISSIONS_FOLDER']
FORM = '/form/General%20Forms/ICS213_Initial.html'


def code_in(page):
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', page) or re.search(r'name="csrf_token" value="([^"]+)"', page)
    return m.group(1) if m else ''


who = app.test_client()
r = who.post('/agency/signin', data={'first': 'Pat', 'last': 'Lee', 'agency': 'American Red Cross', 'id': '77',
                                     'csrf_token': code_in(who.get('/agency/signin').get_data(as_text=True))})
check('signed in', r.status_code == 302, r.status_code)
page = who.get(FORM).get_data(as_text=True)
meta = re.search(r'<meta name="csrf-token" content="([^"]+)"', page)
check('the form page carries the code and the script that sends it', bool(meta) and 'js/csrf.js' in page)
check('the script comes before the page\'s own save', page.find('js/csrf.js') < page.find('/save_text'))
check('a failure says plainly that it was not saved', 'NOT SAVED: the server did not take this form' in page
      and 'Error saving' not in page.replace('Error saving form: ', ''))
body = {'content': json.dumps({'Templateversion': 'ICS 213 v1', 'Subjectline': 'Water', 'csrf_token': 'xyz'}),
        'filename': 'x.txt', 'form_name': FORM}
r = who.post('/save_text', json=body)
check('without the code it is refused', r.status_code == 400 and not [n for n in os.listdir(SAVED) if n.endswith('.txt')])
r = who.post('/save_text', json=body, headers={'X-CSRFToken': meta.group(1) if meta else ''})
kept = [open(os.path.join(SAVED, n)).read() for n in os.listdir(SAVED) if n.endswith('.txt')]
check('with it the form is saved', r.status_code == 200 and r.get_json()['success'] and len(kept) == 1, r.status_code)
check('and the code is not kept in the form', kept and 'csrf_token' not in kept[0] and 'Water' in kept[0], kept)

# the To the person typed stays in the form; only the envelope goes to the pickup address
import agency_edit
import app as station
given = {}


def _take(*, template_rel_path, form_fields, forminstance):
    given.clear()
    given.update(form_fields)
    return False, 'stop here'


station._pat_post_form_submission = _take
app.config['PAT_SEND_ON_SAVE'] = True
app.config['PAT_DEFAULT_TO'] = 'FORMSERVER'
for typed, want in (('typed@example.org', 'typed@example.org'), ('', 'FORMSERVER'), (None, 'FORMSERVER')):
    form = {'Templateversion': 'ICS 213 v1', 'Subjectline': 'To box'}
    if typed is not None:
        form['MsgTo'] = typed
    given.clear()
    who.post('/save_text', json={'content': json.dumps(form), 'filename': 'x.txt', 'form_name': FORM}, headers={'X-CSRFToken': meta.group(1)})
    check('To box %r reaches Pat as %s' % (typed, want), given.get('MsgTo') == want, given.get('MsgTo'))
    given.clear()
    with app.test_request_context('/'):
        agency_edit._pat_build(json.dumps(form), 'General Forms/ICS213_Initial.html')
    check('and the same after a correction in the Manager', given.get('MsgTo') == want, given.get('MsgTo'))

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if _.startswith("check('")))
