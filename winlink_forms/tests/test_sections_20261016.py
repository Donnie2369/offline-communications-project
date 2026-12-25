"""Checks for the update of 2026-10-16 (document sections):

  * a top-level File Browser folder holding ".shelter-section" is a document section;
  * the Manuals page list (library helper) and the Add a document card find them by themselves;
  * "New section" on the Add a document card makes one, and never turns a private
    File Browser folder (Music, Disaster Prep) into a public one.

Run: python3 tests/test_sections_20261016.py   (exit status 0 if all passed)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
APP_ROOT = os.path.dirname(HERE)
sys.path.insert(0, APP_ROOT)

import info_index  # noqa: E402

FAILS = []


def check(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        FAILS.append(what)


SPEC = 'Repair Manuals=Repair Manuals,Ham Radio=Radio,Maps=Maps'
DOCS = tempfile.mkdtemp()
for d in ('Repair Manuals/Generators', 'Ham Radio', 'Maps', 'Music/Artist', 'Disaster Prep', 'Gov & Health'):
    os.makedirs(os.path.join(DOCS, d))
for folder, label in (('Repair Manuals', 'Repair Manuals'), ('Ham Radio', 'Radio'), ('Maps', 'Maps'),
                      ('Gov & Health', 'Government & Health')):
    with open(os.path.join(DOCS, folder, info_index.SECTION_TAG), 'w') as f:
        f.write(label + '\n')
with open(os.path.join(DOCS, 'Ham Radio', 'FT-60 Manual.pdf'), 'wb') as f:
    f.write(b'%PDF-1.4 the radio manual')
with open(os.path.join(DOCS, 'Gov & Health', 'Shelter brochure.pdf'), 'wb') as f:
    f.write(b'%PDF-1.4 shelter housing')
with open(os.path.join(DOCS, 'Disaster Prep', 'private.pdf'), 'wb') as f:
    f.write(b'%PDF-1.4 private')

print('--- finding the sections ---')
secs = info_index.discover_sections(DOCS, SPEC)
check('the three set sections first, in order, then tagged folders A to Z',
      [s for s, _ in secs] == ['Repair Manuals', 'Ham Radio', 'Maps', 'Gov & Health'], secs)
check('the name shown comes from the tag file', dict(secs)['Ham Radio'] == 'Radio' and dict(secs)['Gov & Health'] == 'Government & Health')
check('untagged folders (Music, Disaster Prep) are never sections', 'Music' not in dict(secs) and 'Disaster Prep' not in dict(secs))
open(os.path.join(DOCS, 'Maps', info_index.SECTION_TAG), 'w').close()
check('an empty tag file shows the folder name', dict(info_index.discover_sections(DOCS, SPEC))['Maps'] == 'Maps')
check('a missing root gives no sections, no error', info_index.discover_sections(os.path.join(DOCS, 'nope'), SPEC) == [])
idx = info_index.scan_docs(DOCS, secs)
check('the Manuals page list has a tab for the new section, and nothing private',
      'Government & Health' in [t['label'] for t in idx['tabs']] and 'private.pdf' not in json.dumps(idx))

print('\n--- the library helper writes the list with the new section ---')
tmp = tempfile.mkdtemp()
os.environ.update({'INFO_DOCS_INDEX': os.path.join(tmp, 'docs-index.json'), 'INFO_DOCS_ROOT': DOCS,
                   'INFO_DOCS_FOLDERS': SPEC, 'INFO_DOCS_HASHES': os.path.join(tmp, 'hashes.json'),
                   'INFO_MUSIC_ROOT': os.path.join(DOCS, 'Music'), 'INFO_MUSIC_INDEX': os.path.join(tmp, 'music.json')})
import library_helper  # noqa: E402
h = library_helper.Helper.__new__(library_helper.Helper)
h._music_at, h._music_error = 0, ''
h._log = lambda *a, **k: None
h.music_index(force=True)
written = json.load(open(os.environ['INFO_DOCS_INDEX']))
hashes = json.load(open(os.environ['INFO_DOCS_HASHES']))
check('docs-index.json has the new section', 'Government & Health' in [t['label'] for t in written['tabs']], written.get('tabs'))
check('its documents are fingerprinted for the duplicate check, private ones are not',
      'Gov & Health/Shelter brochure.pdf' in hashes['files'] and not any('Disaster Prep' in k for k in hashes['files']))

print('\n--- Add a document: New section ---')
wtmp = tempfile.mkdtemp()
os.environ.update({
    'SUBMISSIONS_FOLDER': os.path.join(wtmp, 'out'), 'SUBMISSION_RECORDS_FOLDER': os.path.join(wtmp, 'rec'),
    'ADMIN_PASSWORD': 'admin-test-pw', 'OPERATOR_PASSWORD': 'operator-test-pw', 'SECRET_KEY': 'test',
    'STANDARD_FORMS_PATH': os.path.join(wtmp, 'std'), 'DOCS_ROOT': DOCS,
})
os.makedirs(os.environ['SUBMISSION_RECORDS_FOLDER'])
for k in ('ADMIN_PASSWORD_HASH', 'OPERATOR_PASSWORD_HASH'):
    os.environ.pop(k, None)
import app as appmod  # noqa: E402
import documents_view  # noqa: E402

appmod.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, MANAGER_DATA_FOLDER=os.path.join(wtmp, 'manager'))
client = appmod.app.test_client()
os.makedirs(os.path.join(wtmp, 'manager', 'documents'), exist_ok=True)
with open(os.path.join(wtmp, 'manager', 'documents', 'hashes.json'), 'w') as f:
    json.dump(hashes, f)            # the library helper's fingerprints, as on the server
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})


def up(data, name, **form):
    form.update({'file': (io.BytesIO(data), name)})
    return client.post('/manager/documents/add', data=form, content_type='multipart/form-data')


page = client.get('/manager?tab=wiki').get_data(as_text=True)
check('the card offers "New section" and lists the sections by their names',
      documents_view.NEW_SECTION in page and 'New section name' in page and 'Government &amp; Health' in page
      and 'Disaster Prep' not in page)
check('existing sections and their folders are in "Where it goes"', 'Gov &amp; Health' in page and 'Repair Manuals/Generators' in page)

r = up(b'%PDF-1.7 county water notice', 'notice.pdf', place=documents_view.NEW_SECTION, new_section='County Notices',
       title='Boil Water Notice')
dst = os.path.join(DOCS, 'County Notices', 'Boil Water Notice.pdf')
check('an operator makes a new section while adding a document', r.status_code == 302 and os.path.exists(dst))
check('the new section has its tag file with the name typed',
      open(os.path.join(DOCS, 'County Notices', info_index.SECTION_TAG)).read().strip() == 'County Notices')
check('it is found as a section straight away', 'County Notices' in dict(documents_view.folders()))
check('no temporary file is left at the top', not [n for n in os.listdir(DOCS) if n.startswith('.adding-')])

r = up(b'%PDF-1.7 second notice', 'n2.pdf', place=documents_view.NEW_SECTION, new_section='county notices',
       new_folder='2026')
check('typing an existing section name (other capitals) just uses it, with a new folder inside',
      os.path.exists(os.path.join(DOCS, 'County Notices', '2026', 'n2.pdf')) and not os.path.exists(os.path.join(DOCS, 'county notices')))

for name in ('Music', 'disaster prep'):
    r = up(b'%PDF-1.7 sneaky ' + name.encode(), 's.pdf', place=documents_view.NEW_SECTION, new_section=name)
    check('a private File Browser folder can never become a section (%s)' % name,
          not os.path.exists(os.path.join(DOCS, 'Music', 's.pdf')) and not os.path.exists(os.path.join(DOCS, 'Disaster Prep', 's.pdf'))
          and not os.path.exists(os.path.join(DOCS, 'Music', info_index.SECTION_TAG))
          and not os.path.exists(os.path.join(DOCS, 'Disaster Prep', info_index.SECTION_TAG)))

r = up(b'%PDF-1.7 x', 'x.pdf', place=documents_view.NEW_SECTION, new_section='')
check('an empty section name is refused', not [n for n in os.listdir(DOCS) if n.endswith('x.pdf')])
r = up(b'%PDF-1.7 dots', 'd.pdf', place=documents_view.NEW_SECTION, new_section='../../etc')
check('slashes and dots cannot leave the documents folder',
      not os.path.exists(os.path.join(os.path.dirname(DOCS), 'etc')) and not os.path.exists(os.path.join(DOCS, '..', '..', 'etc', 'd.pdf')))
r = up(b'MZ program', 'fake.pdf', place=documents_view.NEW_SECTION, new_section='Empty Section')
check('a refused file leaves no new, empty section behind', not os.path.exists(os.path.join(DOCS, 'Empty Section')))
r = up(b'%PDF-1.4 shelter housing', 'again.pdf', place=documents_view.NEW_SECTION, new_section='Another')
check('a duplicate (already in another section) is refused, and makes no section',
      not os.path.exists(os.path.join(DOCS, 'Another')) or not os.listdir(os.path.join(DOCS, 'Another')))
r = up(b'%PDF-1.7 long', 'l.pdf', place=documents_view.NEW_SECTION, new_section='x' * 60)
check('a name longer than %d letters is refused' % info_index.SECTION_NAME_MAX, not os.path.exists(os.path.join(DOCS, 'x' * 60)))
page = client.get('/manager?tab=wiki').get_data(as_text=True)
check('the Recently list says why a section name was refused', 'Section name not allowed' in page)
r = up(b'%PDF-1.7 normal', 'normal.pdf', place='Maps')
check('adding into an existing section still works', os.path.exists(os.path.join(DOCS, 'Maps', 'normal.pdf')))

print('\n--- Backups card: System backup and Data backup ---')
import manager_settings  # noqa: E402
with appmod.app.app_context():
    BKD = os.path.join(manager_settings.data_folder(), 'backup')
os.makedirs(BKD, exist_ok=True)


def gen():
    page = client.get('/manager?tab=general').get_data(as_text=True)
    c = page[page.index('id="backupCard"'):]
    return c[:c.index('Network device settings')]


client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
card = gen()
check('before the helper reports, Data backup is greyed', 'title="Plug in a backup drive first"' in card and 'Waiting for the backup helper' in card)
r = client.post('/manager/backup/data')
check('and pressing it anyway asks for the drive, no request left', r.status_code == 302 and not os.path.exists(os.path.join(BKD, 'data_request.json')))
with open(os.path.join(BKD, 'data_status.json'), 'w') as f:
    json.dump({'state': 'idle', 'drive': {'connected': False, 'why': 'not connected'}}, f)
check('drive unplugged: the card says to plug one in', 'No backup drive yet' in gen())
with open(os.path.join(BKD, 'data_status.json'), 'w') as f:
    json.dump({'state': 'idle', 'drive': {'connected': True, 'size': 2000398934016, 'free': 1999000000000}}, f)
card = gen()
check('drive connected: the button works', 'title="Plug in a backup drive first"' not in card)
r = client.post('/manager/backup/data')
req = json.load(open(os.path.join(BKD, 'data_request.json')))
check('Data backup leaves a request for the helper, with who asked', r.status_code == 302 and req['by'] == 'admin')
os.remove(os.path.join(BKD, 'data_request.json'))
with open(os.path.join(BKD, 'data_status.json'), 'w') as f:
    json.dump({'state': 'working', 'phase': 'Copying ZIM library', 'current': 'library/wiki/wikipedia_en_all.zim',
               'done_bytes': 300e9, 'total_bytes': 1200e9, 'done_files': 40, 'total_files': 900, 'speed': 250e6,
               'eta_seconds': 3600 * 1 + 60 * 0,
               'drive': {'connected': True, 'size': 2000398934016, 'free': 1700000000000}}, f)
card = gen()
check('while copying: progress, speed, time left, the file, and a Stop button',
      '25%' in card and '300 GB of 1.2 TB' in card and '40 of 900' in card and '250 MB/s' in card
      and 'about 60 minutes left' in card and 'wikipedia_en_all.zim' in card and 'Stop the data backup' in card
      and 'dataBackupProgress' in card, card[card.find('dataBackupProgress') - 200:][:900])   # 24 Nov: the shared progress line
r = client.post('/manager/backup/data/stop')
check('Stop leaves a stop request', os.path.exists(os.path.join(BKD, 'data_stop.json')) and 'Stopping' in gen())
os.remove(os.path.join(BKD, 'data_stop.json'))
with open(os.path.join(BKD, 'data_status.json'), 'w') as f:
    json.dump({'state': 'idle', 'last_ok': {'at': '2026-10-16T21:40:00Z', 'by': 'admin', 'copied': 912, 'copied_bytes': 1.5e12,
                                            'removed': 2, 'seconds': 5400},
               'skipped': ['filebrowser/Odd/what?.txt (name the drive cannot hold)'], 'failed': [],
               'drive': {'connected': True, 'size': 2000398934016, 'free': 450000000000}}, f)
card = gen()
check('finished: when, how much, how long, and what was skipped',
      'Last finished <span class="ktime" data-utc="2026-10-16T21:40:00Z">2026-10-16 21:40 UTC</span> by admin' in card and '912 files copied (1.5 TB) in 1 h 30 min' in card
      and '2 old removed' in card and '1 skipped' in card and 'what?.txt' in card)
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
r = client.post('/manager/backup/data')
check('an operator cannot start a data backup', not os.path.exists(os.path.join(BKD, 'data_request.json')))

print('\n%s' % ('ALL PASSED' if not FAILS else '%d FAILED: %s' % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
