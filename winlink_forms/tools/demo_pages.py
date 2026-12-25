"""Save the public message pages for the website's "Try it" demo (6 Nov 2026).

Runs the forms program the way the tests do (temporary folders, a stand-in Pat; nothing touches a real server) and
saves, from the real templates:
    send.html            the public "Send a message to family" form
    sent.html            the page the public sees after sending (from one made-up message)
    agency-signin.html   the served agency sign-in
    agency-forms.html    the served agency forms list
    ics213.html          an ICS-213 General Message (the project's own stand-in page, not the Winlink form file)
into OUT/forms/, and the station's own styles and icons into OUT/static/.  setup/make-demo.py calls this.

    cd winlink_forms && python3 tools/demo_pages.py /path/to/demo
"""
import os
import re
import shutil
import sys

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else 'demo')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.argv = [os.path.join(TESTS, 'test_public_intake.py')]
__file__ = os.path.join(TESTS, 'test_public_intake.py')
_src = open(os.path.join(TESTS, 'test_public_intake.py'), encoding='utf-8').read()
_src = _src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0]
# Sample station details only: no real call sign or place in the demo.
_src = _src.replace("'RRI_STATION_CALL': 'KJ6TTN'", "'RRI_STATION_CALL': 'N0CALL'").replace("'RRI_ORIGIN_PLACE': 'LA CA'",
                                                                                         "'RRI_ORIGIN_PLACE': 'ANYTOWN USA'")
exec(compile(_src, 'set-up', 'exec'))

# A few served agency forms for the list.  The ICS-213 page is the project's own simple stand-in (the ICS forms are
# public-domain U.S. government forms); the Winlink form files themselves are not copied into the demo.
ICS213 = open(os.path.join(ROOT, 'tools', 'demo_ics213.html'), encoding='utf-8').read()
for folder, name, body in (('ICS USA Forms', 'ICS213', ICS213), ('ICS USA Forms', 'ICS214', '<html></html>'),
                           ('ICS USA Forms', 'ICS205', '<html></html>'), ('ICS USA Forms', 'ICS309', '<html></html>'),
                           ('General Forms', 'Bulletin', '<html></html>'), ('General Forms', 'Damage Assessment', '<html></html>')):
    d = os.path.join(FORMS, folder)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name + '_Initial.html'), 'w', encoding='utf-8') as f:
        f.write(body)
    with open(os.path.join(d, name + '_Viewer.html'), 'w', encoding='utf-8') as f:
        f.write('<html></html>')
    with open(os.path.join(d, name + '.txt'), 'w', encoding='utf-8') as f:
        f.write('Form: %s_Initial.html, %s_Viewer.html\nSubject: %s\n' % (name, name, name))

with app.app_context():
    manager_settings.save({'site_name': 'Sample Community Shelter', 'site_title': 'Sample Community Shelter',
                           'station_call': 'N0CALL', 'origin_place': 'ANYTOWN USA', 'public_mode': 'single'})

BASE = 'http://localhost/forms/'          # pages as the real station serves them, under /forms


def get(path, **kw):
    r = client.get(path, base_url=BASE, follow_redirects=True, **kw)
    return r.get_data(as_text=True)


pages = {'send.html': get('/send')}
r = client.post('/send', base_url=BASE, follow_redirects=True,
                data=dict(name='Ann Brown', address='12 Elm St', city='Boston', state='MA', zip='02108',
                          phone='617 555 1234', email='', op_note='',
                          message_text='I am safe and well. Will contact you when able.', signature='Sam Brown'))
pages['sent.html'] = r.get_data(as_text=True)
pages['agency-signin.html'] = get('/agency/signin')
with app.app_context():
    import agency_login
    names = agency_login.agencies()
client.post('/agency/signin', base_url=BASE, data={'first': 'Pat', 'last': 'Sample', 'agency': names[0] if names else 'Other',
                                                   'other': 'Sample Agency', 'id': '1234'})
pages['agency-forms.html'] = get('/')
pages['ics213.html'] = get('/form/ICS USA Forms/ICS213_Initial.html')

os.makedirs(os.path.join(OUT, 'forms'), exist_ok=True)
static_out = os.path.join(OUT, 'static')
if os.path.isdir(static_out):
    shutil.rmtree(static_out)
shutil.copytree(os.path.join(ROOT, 'static'), static_out,
                ignore=shutil.ignore_patterns('*.map', '*.md', 'uploads', '__pycache__'))
for name, html in pages.items():
    html = re.sub(r'(src|href)="/forms/static/', r'\1="../static/', html)
    html = re.sub(r'(src|href)="/static/', r'\1="../static/', html)
    html = html.replace('</head>', '<link rel="stylesheet" href="../demo.css"><script src="../demo.js"></script>\n</head>', 1)
    with open(os.path.join(OUT, 'forms', name), 'w', encoding='utf-8') as f:
        f.write(html)
    print('saved forms/%s (%d KB)' % (name, len(html) // 1024))
