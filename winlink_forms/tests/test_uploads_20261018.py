"""Manager update uploads-20261018: Network device settings uploads.

Programs/scripts/shortcuts refused; a zip's names checked (empty, script-only, not a zip);
the Winlink gateway PC type (.zip, not tiny, must hold an RMS folder); old "Other device"
gateway zips move to it; the in-page upload gets a JSON answer; the card has the checks and
progress bar.

    python3 tests/test_uploads_20261018.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import backup_view  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'

JSON = {'X-Requested-With': 'kj6ttn-upload'}


def zip_bytes(entries, backslash=False):
    """entries: {name: bytes}.  backslash=True writes Windows-style names like PowerShell 5 does."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_STORED) as z:
        for n, data in entries.items():
            info = zipfile.ZipInfo(n.replace('/', '\\') if backslash else n)
            z.writestr(info, data)
    return b.getvalue()


def post(kind, filename, data, name='', headers=None):
    r = client.post('/manager/backup/device', data={'kind': kind, 'name': name, 'file': (io.BytesIO(data), filename)},
                    content_type='multipart/form-data', headers=headers or {})
    return r


def answer(kind, filename, data, name=''):
    r = post(kind, filename, data, name, JSON)
    try:
        return r.status_code, json.loads(r.get_data(as_text=True))
    except ValueError:
        return r.status_code, {'raw': r.get_data(as_text=True)[:300]}


with app.app_context():
    ROOT = os.path.join(backup_view.folder(), 'devices')

big = os.urandom(120 * 1000)
GOOD = zip_bytes({'RMS/RMS Relay/RMS Relay.ini': b'[x]\n' + big,
                  'RMS/System Settings/firewall - current.wfw': b'fw',
                  '2m VARA FM/VARAFM.ini': b'v',
                  'RMS/Backup Gateway.bat': b'@echo off'})

print('\n--- programs, scripts and shortcuts are refused ---')
for fn in ('Backup Gateway Settings.bat', 'Backup Gateway.ps1', 'setup.exe', 'RMS Relay - Shortcut.lnk', 'x.cmd'):
    code, a = answer('other', fn, b'@echo off\r\n', name='winlink gateway')
    check('%s refused for Other device' % fn, code == 200 and a.get('ok') is False and 'program, script or shortcut' in a.get('text', ''), a)
code, a = answer('winlink', 'Backup Gateway Settings.bat', b'@echo off')
check('a .bat is refused for the Winlink gateway type too', a.get('ok') is False and 'Backup Gateway.bat' in a.get('text', ''), a)

print('\n--- zips: the accidental one, an empty one, a fake one ---')
code, a = answer('other', 'Backup_Gateway_Settings.zip', zip_bytes({'Backup_Gateway_Settings.bat': b'@echo off\r\n' * 50}),
                 name='winlink gateway')
check('a zip holding only the .bat is refused (the 10-18 08:06 mistake)', a.get('ok') is False
      and 'the zip only holds Backup_Gateway_Settings.bat' in a.get('text', ''), a)
code, a = answer('other', 'empty.zip', zip_bytes({}), name='box')
check('an empty zip is refused', a.get('ok') is False and 'empty' in a.get('text', ''), a)
code, a = answer('other', 'notreally.zip', b'this is not a zip at all' * 10, name='box')
check('a file ending .zip that is not a zip is refused', a.get('ok') is False and 'not a readable zip' in a.get('text', ''), a)
code, a = answer('grandstream', 'pbx.zip', zip_bytes({'config.xml': b'<x/>'}), name='PBX')
check('a normal zip for another device is still added, with what is inside', a.get('ok') is True
      and 'Inside: 1 file in 0 folders.' in a.get('text', ''), a)

print('\n--- Winlink gateway PC type ---')
html = client.get('/manager?tab=general').get_data(as_text=True)
check('the device list offers "Winlink gateway PC" taking .zip',
      'value="winlink" data-ends=".zip"' in html and '>Winlink gateway PC<' in html)
check('it says how to make the zip', 'Backup Gateway.bat' in html[html.index('value="winlink"'):][:600])
code, a = answer('winlink', 'small.zip', zip_bytes({'RMS/RMS Relay/RMS Relay.ini': b'[x]'}))
check('a tiny gateway zip is refused', a.get('ok') is False and 'far too small' in a.get('text', ''), a)
code, a = answer('winlink', 'other-stuff.zip', zip_bytes({'Photos/a.jpg': big}))
check('a big zip with no RMS folder is refused', a.get('ok') is False and 'no RMS folder' in a.get('text', ''), a)
code, a = answer('winlink', 'Winlink Gateway Backup 2026-10-18_1048.zip', GOOD)
check('a real gateway backup is added, named "winlink gateway" by itself, with what is inside',
      a.get('ok') is True and '"winlink gateway"' in a.get('text', '') and 'Inside: 4 files in' in a.get('text', ''), a)
kept = os.listdir(os.path.join(ROOT, 'winlink'))
check('it is kept in the winlink folder', len(kept) == 1 and kept[0].endswith('__winlink-gateway.zip'), kept)
code, a = answer('winlink', 'Winlink Gateway Backup.zip', zip_bytes({'RMS/x.ini': big}, backslash=True))
check('a Windows zip with backslash names (PowerShell 5) is understood', a.get('ok') is True, a)
code, a = answer('winlink', 'Gateway 2026-10-18_0012.zip',
                 zip_bytes({'2026-10-18_0012/RMS/RMS Relay/RMS Relay.ini': big, '2026-10-18_0012/VARA HF 7300/VARA.ini': b'v'}))
check('a hand-made zip of the dated folder (RMS one level down) is accepted', a.get('ok') is True, a)

print('\n--- old "Other device" gateway zips move to the new type ---')
os.makedirs(os.path.join(ROOT, 'other'), exist_ok=True)
for n in ('20261018-151500__winlink-gateway.zip', '20261018-070000__winlink-gateway.zip'):
    with open(os.path.join(ROOT, 'other', n), 'wb') as fh:
        fh.write(GOOD)
with open(os.path.join(ROOT, 'other', '20261018-150000__weather-box.zip'), 'wb') as fh:
    fh.write(GOOD)
html = client.get('/manager?tab=general').get_data(as_text=True)
names = sorted(os.listdir(os.path.join(ROOT, 'winlink')))
check('both old gateway zips moved, names kept', '20261018-151500__winlink-gateway.zip' in names
      and '20261018-070000__winlink-gateway.zip' in names, names)
check('other zips under Other stay', '20261018-150000__weather-box.zip' in os.listdir(os.path.join(ROOT, 'other')))
log = open(os.path.join(ROOT, 'log.jsonl')).read()
check('the move is logged once', log.count('Moved 2 Winlink gateway backups') == 1, log[-400:])
client.get('/manager?tab=general')
check('a second look moves and logs nothing more', open(os.path.join(ROOT, 'log.jsonl')).read().count('Winlink gateway backups') == 1)
with app.app_context():
    w = [d for d in backup_view.device_files() if d['kind'] == 'winlink']
check('the list shows them as "Winlink gateway PC"', w and all(d['label'] == 'Winlink gateway PC' for d in w), w[:1])
check('only the last 5 gateway backups are kept', len(w) <= 5, len(w))

print('\n--- plain form post (no script) still works ---')
r = post('winlink', 'Winlink Gateway Backup 2026-10-18_1200.zip', GOOD)
check('without the page script the answer is the usual page, result in the card',
      r.status_code == 302 and '#backupCard' in r.headers.get('Location', ''))
html = client.get('/manager?tab=general').get_data(as_text=True)
check('the card shows the result', 'id="deviceResult"' in html and 'Added: Winlink gateway PC' in html)

print('\n--- the card\'s own upload ---')
card = html[html.index('id="deviceForm"'):][:20000]
check('progress bar and message box are there', 'id="devProgressBar"' in card and 'id="devMsg"' in card)
check('the page checks size, type and scripts before sending',
      'var MAX = 200000000' in card and 'WINLINK_MIN = 50000' in card and "'.bat'" in card)
check('the page tests the file can be read before sending (ERR_ACCESS_DENIED case)',
      'readAsArrayBuffer' in card and 'could not read' in card)
check('a failed send asks the server whether it is up, to say whose side the problem is on',
      "method: 'HEAD'" in card and 'problem is on this computer' in card and 'server cannot be reached' in card)
check('it sends with the header the server answers in JSON for', "'X-Requested-With', 'kj6ttn-upload'" in card)
code, a = answer('edgeswitch', 'startup-config.cfg', b'x')
check('a switch file needs a name, so two switches stay apart (25 Dec 2026)', a.get('ok') is False and 'give the device a name' in a.get('text', ''), a)
code, a = answer('edgeswitch', 'photo.jpg', b'x')
check('a refused file answers JSON with ok false and the reason', a.get('ok') is False and 'wrong file type' in a.get('text', ''), a)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
