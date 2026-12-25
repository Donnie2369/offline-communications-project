"""Next Manager update (2026-10-17): documents View/Delete and title, Pause/Resume, network device files.

    python3 tests/test_manager_20261017.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = tempfile.mkdtemp(prefix='docs-')
os.makedirs(os.path.join(DOCS, 'Repair Manuals', 'Generators'))
os.environ.update({'DOCS_ROOT': DOCS, 'INFO_DOCS_FOLDERS': 'Repair Manuals=Repair Manuals'})
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import backup_view  # noqa: E402
import documents_view  # noqa: E402
import downloads_view  # noqa: E402
import library_manager  # noqa: E402


def login(role):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


login('admin')

print('\n--- Network device settings ---')


def add_dev(kind, name, data, fname):
    return client.post('/manager/backup/device', data={'kind': kind, 'name': name, 'file': (io.BytesIO(data), fname)},
                       content_type='multipart/form-data')


def card():
    html = client.get('/manager?tab=general').get_data(as_text=True)
    return html[html.index('Network device settings'):]


add_dev('grandstream', 'Phone GXP2140 main', b'UF' * 100, 'ec_74_d7_0f_0d_30_1.uf')
c = card()
check('a Grandstream .uf phone backup is taken', 'Added: Phone or phone system (PBX)' in c and 'phone gxp2140 main' in c, c[:1500])
check('the result stays on the card, with the file sent', 'id="deviceResult"' in c and 'ec_74_d7_0f_0d_30_1.uf' in c)
with app.app_context():
    files = backup_view.device_files()
gs = [d for d in files if d['kind'] == 'grandstream']
check('kept under its own device type', gs and gs[0]['ending'] == '.uf', gs)
add_dev('grandstream', '', b'x', 'phone.uf')
check('a Grandstream file needs a name; the card says so', 'Not added: give the device a name' in card())
add_dev('unifi', 'gateway', b'zip', 'backup.uf')
c = card()
check('a wrong type says what that device takes, and that Other takes any file',
      'Not added: wrong file type for Wi-Fi access point or controller' in c and 'Other device&#34; takes any file' in c, c[:800])
add_dev('other', 'PBX UCM6304', b'tar' * 50, 'ucm6304_backup.tar')
add_dev('other', 'Odd box', b'MZ', 'firmware.exe')
add_dev('other', 'No ending', b'data', 'CONFIGFILE')
with app.app_context():
    files = backup_view.device_files()
ends = sorted(d['ending'] for d in files if d['kind'] == 'other')
# 2026-10-18 (uploads-20261018): programs, scripts and shortcuts are refused for every type, Other too.
check('"Other device" takes any file type (kept as it is), except programs and scripts', ends == ['.bin', '.tar'], ends)
with app.app_context():
    d = os.path.join(backup_view.folder(), 'devices', 'other')
check('kept files can only be read by the server', all(oct(os.stat(os.path.join(d, n)).st_mode)[-3:] == '600' for n in os.listdir(d)))
c = card()
check('each row has a Download link', '/manager/backup/device/grandstream/' in c and 'Download</a>' in c)
f0 = [x for x in files if x['kind'] == 'grandstream'][0]
r = client.get('/manager/backup/device/grandstream/%s' % f0['file'])
check('Download gives the file back as it was', r.status_code == 200 and r.data == b'UF' * 100)
r = client.get('/manager/backup/device/grandstream/..%2f..%2fstatus.json')
check('nothing else can be fetched that way', r.status_code == 404)
for i in range(6):
    add_dev('grandstream', 'Phone GXP2140 main', b'v%d' % i, 'cfg%d.uf' % i)
    time.sleep(1.05)
with app.app_context():
    n = len([x for x in backup_view.device_files() if x['kind'] == 'grandstream' and x['name'] == 'phone gxp2140 main'])
check('the last 3 per device are kept (2026-10-18: was 5)', n == 3, n)
with app.app_context():
    log = open(os.path.join(backup_view.folder(), 'devices', 'log.jsonl')).read()
check('refusals are logged with the reason', 'wrong file type' in log and 'give the device a name' in log)

print('\n--- Add a document: View, Delete ---')
login('operator')
pdf = b'%PDF-1.4\n1 0 obj << /Title (Honda EU2200i Owner\'s Manual) >> endobj\n%%EOF\n'


def up(data, name, **form):
    form.update({'place': 'Repair Manuals/Generators', 'file': (io.BytesIO(data), name)})
    return client.post('/manager/documents/add', data=form, content_type='multipart/form-data')


up(pdf, 'eu2200i.pdf', title='Honda EU2200i Owners Manual')
html = client.get('/manager?tab=wiki').get_data(as_text=True)
check('the card has the suggested-title helper', 'docTitleHint' in html and 'Suggested from' in html)
check('the Recently row has View and Delete', '/manager/documents/view?path=' in html and 'documents/delete' in html)
rel = 'Repair Manuals/Generators/Honda EU2200i Owners Manual.pdf'
r = client.get('/manager/documents/view', query_string={'path': rel})
check('View opens the document', r.status_code == 200 and r.data == pdf)
r = client.get('/manager/documents/view', query_string={'path': '../../etc/passwd'})
check('View opens nothing outside the documents', r.status_code == 404)
open(os.path.join(DOCS, 'Repair Manuals', 'Generators', 'private.pdf'), 'wb').write(b'%PDF other')
r = client.get('/manager/documents/view', query_string={'path': 'Repair Manuals/Generators/private.pdf'})
check('View only opens documents added on this card', r.status_code == 404)
up(pdf, 'again.pdf', title='Copy')
check('before Delete, the same file is refused as a duplicate',
      not os.path.exists(os.path.join(DOCS, 'Repair Manuals', 'Generators', 'Copy.pdf')))
client.post('/manager/documents/delete', data={'path': rel})
check('Delete takes the file out of the documents', not os.path.exists(os.path.join(DOCS, *rel.split('/'))))
with app.app_context():
    kept = os.listdir(os.path.join(documents_view.state_dir(), 'removed'))
check('a copy is kept on the server', len(kept) == 1 and kept[0].endswith('Honda EU2200i Owners Manual.pdf'), kept)
html = client.get('/manager?tab=wiki').get_data(as_text=True)
check('Recently says it was removed', 'Removed</strong>' in html)
up(pdf, 'again.pdf', title='Honda EU2200i Owners Manual')
check('after Delete the same file can be added again', os.path.exists(os.path.join(DOCS, *rel.split('/'))))
r = client.post('/manager/documents/delete', data={'path': 'Repair Manuals/Generators/private.pdf'})
check('Delete refuses a file not added on this card', os.path.exists(os.path.join(DOCS, 'Repair Manuals', 'Generators', 'private.pdf')))

print('\n--- Pause and Resume ---')
html = client.get('/manager?tab=wiki').get_data(as_text=True)
check('no "Carry on" left on the Offline Resources tab', 'Carry on' not in html and 'carry on' not in html, '')
check('the tab answers Pause/Resume at once and redraws by itself', 'id="dlPending"' in html and 'Pausing…' in html
      and 'pending.json' in html)
r = client.get('/manager/downloads/pending.json')
check('nothing pending to start with', r.get_json() == {'zim': False, 'library': False, 'kit': False, 'any': False}, r.get_json())
with app.app_context():
    library_manager.zim_control_write('abc123', 'pause', 'tester')
check('a Pause waiting for the ZIM copier shows as pending', client.get('/manager/downloads/pending.json').get_json()['zim'] is True)
with app.app_context():
    os.remove(os.path.join(library_manager.zim_dir(), 'control', 'abc123'))
client.post('/manager/library/control', data={'action': 'pause'})
check('a library Pause waiting for its helper shows as pending', client.get('/manager/downloads/pending.json').get_json()['library'] is True)
flashes = []
with client.session_transaction() as s:
    flashes = [m for _c, m in s.get('_flashes', [])]
r = client.post('/manager/downloads/resume-all')
with client.session_transaction() as s:
    flashes += [m for _c, m in s.get('_flashes', [])]
check('messages say Resume, not carry on', any('Resuming all downloads' in m for m in flashes)
      and not any('carry on' in m.lower() for m in flashes), flashes)

print('\n--- the ZIM copier answers within a second ---')
import zim_maker  # noqa: E402
st = tempfile.mkdtemp()
for sub in ('control', 'cancel', 'requests'):
    os.makedirs(os.path.join(st, sub))
fake = type('W', (), {})()
fake.cfg = type('C', (), {'poll': 5, 'state_dir': st})()
open(os.path.join(st, 'control', 'job1'), 'w').write('pause tester')
t0 = time.time()
zim_maker.Maker._wait(fake)
check('with a Pause waiting, the copier does not sleep its 5 seconds', time.time() - t0 < 1.0, time.time() - t0)

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
