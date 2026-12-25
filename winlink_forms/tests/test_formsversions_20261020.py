"""Winlink forms updates: whole-library replace, keep 3 versions, revert, what changed (2026-10-20).

    python tests/test_formsversions_20261020.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import os
import sys
import tempfile
import zipfile

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)

WORK = tempfile.mkdtemp(prefix='formsver-test-')
FORMS = os.path.join(WORK, 'Standard_Forms')
os.makedirs(FORMS)
os.chdir(WORK)
os.environ.update({
    'FLASK_ENV': 'production', 'SECRET_KEY': 'test-secret', 'STANDARD_FORMS_PATH': FORMS,
    'ADMIN_PASSWORD': 'admin-test-pw', 'OPERATOR_PASSWORD': 'operator-test-pw',
    'PAT_BASE_URL': 'http://127.0.0.1:1', 'RRI_STATION_CALL': 'KJ6TTN', 'RRI_ORIGIN_PLACE': 'LA CA',
    'RRI_TICK_SECONDS': '0', 'SESSION_COOKIE_SECURE': '0',
})
for stale in ('BASE_PATH', 'APPLICATION_ROOT', 'RRI_DATA_ROOT', 'PUBLIC_MESSAGE_MODE'):
    os.environ.pop(stale, None)

import app as app_module        # noqa: E402
import forms_versions as fv     # noqa: E402
import manager_settings         # noqa: E402
import rri_welfare_form         # noqa: E402
fv_boxes = [b for b in rri_welfare_form.REQUIRED_BOXES if b != 'Templateversion']

app = app_module.app
client = app.test_client()
fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


def library(version, forms, extra=None, top=''):
    """A forms library as a zip: forms = {'ICS USA Forms/ICS213': 'html body', ...}."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as zf:
        zf.writestr(top + 'Standard_Forms_Version.dat', version + '\n')
        for name, body in forms.items():
            folder, base = name.rsplit('/', 1)
            zf.writestr('%s%s/%s_Initial.html' % (top, folder, base), '<html>%s</html>' % body)
            zf.writestr('%s%s/%s_Viewer.html' % (top, folder, base), '<html>view %s</html>' % body)
            zf.writestr('%s%s/%s.txt' % (top, folder, base),
                        'Form: %s_Initial.html, %s_Viewer.html\nSubject: %s\n' % (base, base, base))
        for path, body in (extra or {}).items():
            zf.writestr(top + path, body)
        # Every real library has the RRI Welfare Radiogram, which the public messages rely on;
        # an update without it is refused (2026-10-20), so the test libraries carry it too.
        zf.writestr(top + 'Radiogram & RRI Forms/RRI Welfare Radiogram.txt',
                    'Form: RRI Welfare Radiogram.html\nSubject: <var Subjectline>\nTo: <var Mailthisto>\n'
                    'Cc: <var ArchiveThis>\nMsg: <var MsgToSend>\n')
        zf.writestr(top + 'Radiogram & RRI Forms/RRI Welfare Radiogram.html',
                    '<div id="pop3"><input name="radiobutton" value="RRI-Region6;"> Region 6 &nbsp; CA, NV <br />'
                    'Close this window</div>'
                    + ''.join('<input name="%s">' % b for b in fv_boxes) +
                    '<input name="Templateversion" type="hidden" value="RRI Welfare Radiogram v. 2.7" />')
    return out.getvalue()


def put_live(zip_bytes):
    for name in os.listdir(FORMS):
        p = os.path.join(FORMS, name)
        if os.path.isdir(p):
            import shutil
            shutil.rmtree(p)
        else:
            os.remove(p)
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        zf.extractall(FORMS)


V1 = library('1.1.20.0', {'ICS USA Forms/ICS213': 'a', 'ICS USA Forms/ICS214': 'b', 'General Forms/Bulletin': 'c'},
             extra={'ICS USA Forms/old_leftover.txt': 'only in 1.1.20'})
V2 = library('1.1.21.0', {'ICS USA Forms/ICS213': 'a2', 'ICS USA Forms/ICS214': 'b', 'General Forms/Bulletin': 'c',
                          'General Forms/Damage Assessment': 'd'})
V3 = library('1.1.22.0', {'ICS USA Forms/ICS213': 'a2', 'ICS USA Forms/ICS214': 'b3',
                          'General Forms/Damage Assessment': 'd'}, top='Standard_Forms/')
V4 = library('1.1.23.0', {'ICS USA Forms/ICS213': 'a4', 'ICS USA Forms/ICS214': 'b3',
                          'General Forms/Damage Assessment': 'd'})

put_live(V1)
offers = {}
app_module._fetch_latest_forms_info = lambda: {'version': offers['v'], 'archive_url': 'https://example/forms.zip'}
app_module._download_zip = lambda url: offers['zip']

client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
with app.app_context():
    data = manager_settings.data_folder()

print('\n--- reading a library ---')
names = sorted(n for n in fv.scan_forms(FORMS) if 'Welfare Radiogram' not in n)
check('forms named as the forms list shows them (folder / name, no _Initial, viewers not separate)',
      names == ['General Forms / Bulletin', 'ICS USA Forms / ICS213', 'ICS USA Forms / ICS214'], names)

print('\n--- the first look keeps the library in use ---')
page = client.get('/manager?tab=general').get_data(as_text=True)
check('the General tab lists kept versions, with the one in use marked',
      'Kept versions' in page and '1.1.20.0' in page and 'in use' in page)
check('no test reminder before any update', 'I have tested these forms' not in page)

print('\n--- an update replaces the whole library ---')
offers.update(v='1.1.21.0', zip=V2)
resp = client.post('/admin/update_standard_forms', data={'back': 'manager'})
page = client.get(resp.headers['Location']).get_data(as_text=True)
check('installed 1.1.21.0', fv.read_version(FORMS) == '1.1.21.0')
check('files only in the old library are gone (whole replace, not file by file)',
      not os.path.exists(os.path.join(FORMS, 'ICS USA Forms', 'old_leftover.txt')))
check('the flash says how many forms are new and changed and asks for a test',
      '1 new' in page and '1 changed' in page and 'Please test' in page, page[:0])
check('the General tab names the new and changed forms',
      'New forms (1):</strong> General Forms / Damage Assessment' in page
      and 'Changed forms (1):</strong> ICS USA Forms / ICS213' in page)
check('with the reminder and an "I have tested" button', 'I have tested these forms' in page
      and 'before an agency relies on it' in page)

print('\n--- the operator can confirm the test ---')
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
client.post('/admin/standard_forms_tested')
with app.app_context():
    lc = fv.last_change(data)
check('the test is recorded with who', lc.get('tested_at') and lc.get('tested_by') == 'operator', lc)
page = client.get('/manager?tab=general').get_data(as_text=True)
check('an operator sees no revert buttons', 'Use this version' not in page)
check('an operator cannot revert', client.post('/admin/revert_standard_forms', data={'version': 'x'}).status_code in (302, 403)
      and fv.read_version(FORMS) == '1.1.21.0')
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})

print('\n--- the zip may hold the library inside one folder; removed forms are listed ---')
offers.update(v='1.1.22.0', zip=V3)
client.post('/admin/update_standard_forms', data={'back': 'manager'})
check('a library inside a single top folder is found and installed', fv.read_version(FORMS) == '1.1.22.0'
      and not os.path.exists(os.path.join(FORMS, 'Standard_Forms')))
with app.app_context():
    lc = fv.last_change(data)
check('removed and changed forms are recorded', lc.get('removed') == ['General Forms / Bulletin']
      and lc.get('changed') == ['ICS USA Forms / ICS214'] and lc.get('added') == [], lc)
check('a new update clears the earlier "tested" mark', lc.get('tested_at') == '')

print('\n--- only the version in use plus 2 before it are kept ---')
offers.update(v='1.1.23.0', zip=V4)
client.post('/admin/update_standard_forms', data={'back': 'manager'})
with app.app_context():
    kept = fv.list_versions(data, FORMS)
check('three versions kept: 1.1.23 (in use), 1.1.22, 1.1.21', [k['version'] for k in kept] == ['1.1.23.0', '1.1.22.0', '1.1.21.0']
      and kept[0]['live'] and not kept[1]['live'], [(k['version'], k.get('live')) for k in kept])

print('\n--- revert puts a whole older version back ---')
old_id = [k['id'] for k in kept if k['version'] == '1.1.21.0'][0]
resp = client.post('/admin/revert_standard_forms', data={'version': old_id})
page = client.get(resp.headers['Location']).get_data(as_text=True)
check('1.1.21.0 is in use again, whole library', fv.read_version(FORMS) == '1.1.21.0'
      and os.path.exists(os.path.join(FORMS, 'General Forms', 'Bulletin_Initial.html')))
check('and the revert lists what changed back, with the test reminder',
      'put back from 1.1.23.0 to 1.1.21.0' in page and 'Bulletin' in page and 'I have tested these forms' in page)
with app.app_context():
    kept = fv.list_versions(data, FORMS)
check('still three kept, the reverted one marked in use, the newer ones still there to go forward',
      sorted(k['version'] for k in kept) == ['1.1.21.0', '1.1.22.0', '1.1.23.0']
      and [k['version'] for k in kept if k['live']] == ['1.1.21.0'])

print('\n--- nothing unsafe or broken gets in ---')
bad = io.BytesIO()
with zipfile.ZipFile(bad, 'w') as zf:
    zf.writestr('Standard_Forms_Version.dat', '9.9.9.9')
    zf.writestr('../escape.txt', 'x')
offers.update(v='9.9.9.9', zip=bad.getvalue())
client.post('/admin/update_standard_forms', data={'back': 'manager'})
check('a download with ../ paths is refused and the forms in use stay', fv.read_version(FORMS) == '1.1.21.0'
      and not os.path.exists(os.path.join(WORK, 'escape.txt')))
empty = io.BytesIO()
with zipfile.ZipFile(empty, 'w') as zf:
    zf.writestr('Standard_Forms_Version.dat', '9.9.9.8')
offers.update(v='9.9.9.8', zip=empty.getvalue())
client.post('/admin/update_standard_forms', data={'back': 'manager'})
check('a download with no forms in it is refused and the forms in use stay', fv.read_version(FORMS) == '1.1.21.0'
      and fv.scan_forms(FORMS))
check('a made-up version id is refused', client.post('/admin/revert_standard_forms',
      data={'version': '../../etc'}).status_code == 302 and fv.read_version(FORMS) == '1.1.21.0')

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
