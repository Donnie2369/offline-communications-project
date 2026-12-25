"""Forms updates against the real Winlink history, and the safeguards (2026-10-20).

Replays real Standard_Forms releases (1.0.250.0 of Apr 2024 to 1.1.22.0 of Sep 2026, from the
Internet Archive and winlink.org) through the Manager's update button when FORMS_HISTORY_DIR
holds them as <version>.zip; the safeguard checks with made-up libraries always run.

    FORMS_HISTORY_DIR=/path/to/zips SESSION_COOKIE_SECURE=0 python3 tests/test_formshistory_20261020.py
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import json
import os
import re
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault('SESSION_COOKIE_SECURE', '0')
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import forms_versions as fv      # noqa: E402
import rri_welfare_form as wf    # noqa: E402

client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
with app.app_context():
    DATA = manager_settings.data_folder()
offer = {}
app_module._fetch_latest_forms_info = lambda: {'version': offer['v'], 'archive_url': 'https://example/%s.zip' % offer['v']}
app_module._download_zip = lambda url: offer['zip']


def install(version, zip_bytes, force=False):
    offer.update(v=version, zip=zip_bytes)
    data = {'back': 'manager'}
    if force:
        data['force'] = '1'
    client.post('/admin/update_standard_forms', data=data)
    with app.app_context():
        return fv.read_version(FORMS), fv.last_change(DATA)


def send_one():
    n = len(pat.outbox)
    file_message(name='Hist Person', city='Reno', state='NV', zip='89501', message_text='Safe here.', signature='Sam Brown')
    if len(pat.outbox) != n + 1:
        return None, None
    return pat.form_paths[-1], pat.form_fields[-1]


print('\n--- the safeguard: an update that would break single messages is not installed ---')
set_mode('single')
good = io.BytesIO()
with zipfile.ZipFile(good, 'w') as zf:
    for root, _, files in os.walk(FORMS):
        for n in files:
            if n != 'Standard_Forms_Version.dat':
                zf.write(os.path.join(root, n), os.path.relpath(os.path.join(root, n), FORMS))
    zf.writestr('Standard_Forms_Version.dat', '1.1.92.0')
    zf.writestr('General Forms/Bulletin.txt', 'Form: Bulletin_Initial.html\n')
    zf.writestr('General Forms/Bulletin_Initial.html', '<html></html>')
GOOD = good.getvalue()
before = fv.read_version(FORMS) if os.path.exists(os.path.join(FORMS, 'Standard_Forms_Version.dat')) else 'missing'
bad = io.BytesIO()
with zipfile.ZipFile(GOOD and io.BytesIO(GOOD)) as src, zipfile.ZipFile(bad, 'w') as zf:
    for item in src.infolist():
        data = src.read(item.filename)
        if item.filename.endswith('RRI Welfare Radiogram.html'):
            data = data.replace(b'name="To1"', b'name="Addressee"')          # a renamed box
        if item.filename == 'Standard_Forms_Version.dat':
            data = b'1.1.91.0'
        zf.writestr(item, data)
ver, _ = install('1.1.91.0', bad.getvalue())
check('a library where a box we fill was renamed is refused, the forms in use stay', ver == before, ver)
page = client.get('/manager?tab=general').get_data(as_text=True)
check('the General tab says what would break, with "Install anyway"', 'was NOT installed' in page
      and 'To1' in page and 'Install anyway' in page)
ver, lc = install('1.1.91.0', bad.getvalue(), force=True)
check('"Install anyway" installs it and records why', ver == '1.1.91.0' and any('installed anyway' in w for w in lc.get('warnings', [])))
ver, lc = install('1.1.92.0', GOOD)
check('a good library installs, the blocked notice goes, and the download source is recorded',
      ver == '1.1.92.0' and 'was NOT installed' not in client.get('/manager?tab=general').get_data(as_text=True)
      and lc.get('source', {}).get('md5'), (ver, lc.get('source'), [m for m in re.findall(r'NOT installed[^<]{0,80}', client.get('/manager?tab=general').get_data(as_text=True))]))

print('\n--- visible forms survive Winlink renaming or moving folders ---')
with app.app_context():
    cfg = app_module._load_forms_config()
    cfg['enabled_forms'] = ['GENERAL FORMS/Bulletin_Initial.html', 'ICS USA Forms/Gone_Initial.html']
    app_module._save_forms_config(cfg)
    have = app_module.find_supported_forms()
    vis = app_module._visible_set(cfg['enabled_forms'], have)
check('a folder whose capitals changed still matches', 'General Forms/Bulletin_Initial.html' in vis, vis)
page = client.get('/manager?tab=general').get_data(as_text=True)
check('a ticked form that no longer exists is listed on General', 'no longer' in page and 'Gone_Initial.html' in page)
with app.app_context():
    cfg.pop('enabled_forms', None)
    app_module._save_forms_config(cfg)

HIST = os.environ.get('FORMS_HISTORY_DIR', '')
zips = sorted((f for f in os.listdir(HIST) if f.endswith('.zip')), key=lambda f: [int(x) for x in f[:-4].split('.')]) \
    if HIST and os.path.isdir(HIST) else []
if not zips:
    print('\n(no FORMS_HISTORY_DIR: the real-history replay is skipped)')
else:
    print('\n--- replaying %d real Winlink releases: %s ---' % (len(zips), ', '.join(z[:-4] for z in zips)))
    with app.app_context():
        for name in os.listdir(fv.store_dir(DATA)):
            os.remove(os.path.join(fv.store_dir(DATA), name))
    with open(os.path.join(FORMS, 'Standard_Forms_Version.dat'), 'w') as f:
        f.write('1.0.0.0')                       # the update button only goes forward
    for z in zips:
        version = z[:-4]
        with open(os.path.join(HIST, z), 'rb') as f:
            ver, lc = install(version, f.read())
        path, fields = send_one()
        ok = (ver == version and path is not None and 'RRI Welfare Radiogram.txt' in path
              and fields.get('Templateversion', '').startswith('RRI Welfare Radiogram v.')
              and re.match(r'^QTC 1 \S+( \S+)? RENO NV FROM SAM BROWN$', fields.get('Subjectline', '')))
        check('%s installs, and a single message goes out through its RRI Welfare Radiogram (%s)'
              % (version, fields.get('Templateversion') if fields else '-'), bool(ok), (ver, path, fields and fields.get('Subjectline')))
        check('%s: no safeguard warnings' % version, not lc.get('warnings'), lc.get('warnings'))
        if version == '1.1.15.0':
            check('1.1.15.0: the region change (Puerto Rico off Region 4, Hawaii to RRI-RegionHI) is reported',
                  any('RRI-RegionPR' in r for r in lc.get('regions', [])) and any('RRI-Region4' in r for r in lc.get('regions', [])),
                  lc.get('regions'))
        if version == '1.1.18.0':
            check('1.1.18.0: the ICS-309 rename shows as removed and added',
                  any('ICS309' in r for r in lc.get('removed', [])) and any('309' in a for a in lc.get('added', [])),
                  (lc.get('removed'), lc.get('added')))
    with app.app_context():
        kept = fv.list_versions(DATA, FORMS)
    check('only three versions are kept after the replay', len(kept) == 3, [k['version'] for k in kept])

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
