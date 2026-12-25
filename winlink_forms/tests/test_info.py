"""Checks for the Info pages' music list and the batched shelf restarts (2026-10-15).

Run: python tests/test_info.py
"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import info_index  # noqa: E402

FAILS = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        FAILS.append(label)
        print('       ', str(detail)[:600])


def touch(path, data=b'x'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


print('--- the music list ---')
tmp = tempfile.mkdtemp()
music = os.path.join(tmp, 'Music')
touch(os.path.join(music, 'Roy Orbison', 'Unknown Album', '02 - Pretty Woman.mp3'))
touch(os.path.join(music, 'Roy Orbison', 'Unknown Album', '01 Crying.m4a'))
touch(os.path.join(music, 'Roy Orbison', 'Unknown Album', 'Folder.jpg'))
touch(os.path.join(music, 'Roy Orbison', 'Unknown Album', 'AlbumArtSmall.jpg'))
touch(os.path.join(music, 'Roy Orbison', 'Unknown Album', 'desktop.ini'))
touch(os.path.join(music, 'Roy Orbison', 'Unknown Album', 'Thumbs.db'))
touch(os.path.join(music, 'Roy Orbison', 'Unknown Album', '._01 Crying.m4a'))
touch(os.path.join(music, 'U2', 'How to Dismantle an Atomic Bomb', 'Disc 1', '1-01 Vertigo.mp3'))
touch(os.path.join(music, 'U2', 'Loose Song.mp3'))
touch(os.path.join(music, 'B.B. King & Tracy Chapman', 'Unknown Album', 'The Thrill Is Gone #1?.mp3'))
touch(os.path.join(music, 'Empty Artist', 'Pictures', 'a.jpg'))
touch(os.path.join(music, '.hidden', 'x.mp3'))
touch(os.path.join(tmp, 'Disaster Prep', 'secret.mp3'))

idx = info_index.scan_music(music)
names = [a['name'] for a in idx['artists']]
check('artists are listed A to Z, ignoring case; hidden and empty ones are left out',
      names == ['B.B. King & Tracy Chapman', 'Roy Orbison', 'U2'], names)
roy = idx['artists'][1]['albums'][0]
check('songs keep their file name and get a clean title, in track order',
      [t['t'] for t in roy['tracks']] == ['Crying', 'Pretty Woman']
      and [t['f'] for t in roy['tracks']] == ['01 Crying.m4a', '02 - Pretty Woman.mp3'], roy['tracks'])
check('Windows leftovers and Mac "._" files are not songs', len(roy['tracks']) == 2, roy['tracks'])
check('the cover is Folder.jpg when there is one', roy['cover'] == 'Folder.jpg', roy['cover'])
u2 = {a['name']: a for a in idx['artists'][2]['albums']}
check('songs straight under an artist become "Songs"; disc folders keep their album name',
      set(u2) == {'Songs', 'How to Dismantle an Atomic Bomb / Disc 1'}
      and u2['How to Dismantle an Atomic Bomb / Disc 1']['path'] == 'U2/How to Dismantle an Atomic Bomb/Disc 1', u2)
check('a track number like 1-01 is taken off the title',
      u2['How to Dismantle an Atomic Bomb / Disc 1']['tracks'][0]['t'] == 'Vertigo')
check('odd characters in names are kept as they are (the page encodes them)',
      idx['artists'][0]['albums'][0]['tracks'][0]['f'] == 'The Thrill Is Gone #1?.mp3')
check('counts', idx['songs'] == 5 and idx['albums'] == 4, (idx['songs'], idx['albums']))
check('nothing outside the Music folder is read', 'secret' not in json.dumps(idx))

out = os.path.join(tmp, 'info', 'data', 'music-index.json')
info_index.write_music_index(music, out)
data = json.load(open(out, encoding='utf-8'))
check('the file is written whole, readable by everyone, with no temp file left over',
      data['songs'] == 5 and 'generated' in data and oct(os.stat(out).st_mode)[-3:] == '644'
      and os.listdir(os.path.dirname(out)) == ['music-index.json'])
check('a missing Music folder gives an empty list, not an error',
      info_index.scan_music(os.path.join(tmp, 'nope')) == {'artists': [], 'songs': 0, 'albums': 0})

print('\n--- the library helper writes it every 10 minutes ---')
import library_helper  # noqa: E402

state = os.path.join(tmp, 'state')
os.makedirs(state)
os.environ.update({'LIBRARY_ROOT': os.path.join(tmp, 'lib'), 'LIBRARY_STATE_DIR': state,
                   'INFO_MUSIC_ROOT': music, 'INFO_MUSIC_INDEX': os.path.join(tmp, 'info2', 'music-index.json')})
os.makedirs(os.path.join(tmp, 'lib'))
h = library_helper.Helper(sleep=lambda s: None)
h.music_index()
first = os.path.getmtime(os.environ['INFO_MUSIC_INDEX'])
check('the helper writes the music list', h._music_count == (5, 4, 3), getattr(h, '_music_count', None))
touch(os.path.join(music, 'New Artist', 'New Album', 'Song.mp3'))
h.music_index()
check('not again within 10 minutes', json.load(open(os.environ['INFO_MUSIC_INDEX']))['songs'] == 5)
h._music_at -= 601
h.music_index()
check('after 10 minutes the new album is on the list', json.load(open(os.environ['INFO_MUSIC_INDEX']))['songs'] == 6)
os.environ['INFO_MUSIC_INDEX'] = '/proc/nope/music-index.json'
h._music_at = 0
h.music_index()
h._music_at = 0
h.music_index()
errs = [l for l in open(os.path.join(state, 'library.log'), encoding='utf-8') if 'music list' in l] \
    if os.path.exists(os.path.join(state, 'library.log')) else []
check('a failure is logged once and does not stop the helper', len(errs) <= 1 and h._music_error, h._music_error)

print('\n--- documents (Manuals & Repair) ---')
fb = os.path.join(tmp, 'fb')
touch(os.path.join(fb, 'Repair Manuals', 'Generators', 'Honda', 'EU2000i', 'EU2000i Owners Manual.pdf'), b'P' * 100)
touch(os.path.join(fb, 'Repair Manuals', 'Automotive', 'Service Manuals', 'GMC', 'Sierra 2005.PDF'), b'P' * 100)
touch(os.path.join(fb, 'Repair Manuals', 'notes.docx'), b'x')
wrap = os.path.join(fb, 'Ham Radio', 'Raw Software Firmware Manuals and Info')
touch(os.path.join(wrap, 'Yaesu FT 60', 'FT-60 Manual.pdf'), b'P' * 100)
touch(os.path.join(wrap, 'Yaesu FT 60', 'diagram.png'), b'I' * 40000)
touch(os.path.join(wrap, 'Vara', 'VARA HF', 'setup.exe'), b'X')
touch(os.path.join(wrap, 'Vara', 'VARA HF', 'icon.png'), b'I' * 500)
touch(os.path.join(wrap, 'Vara', 'VARA HF', 'readme.txt'), b'T')
touch(os.path.join(wrap, 'Empty Program', 'only.dll'), b'X')
touch(os.path.join(fb, 'Disaster Prep', 'secret.pdf'), b'S')
touch(os.path.join(fb, 'Maps', 'Simi Valley', 'Evacuation Map.pdf'), b'M')
folders = info_index.parse_folders('Repair Manuals=Repair Manuals, Ham Radio=Radio,Maps=Maps,../etc=bad, =x')
check('the folder list is read from the setting; nothing outside the File Browser folder',
      folders == [('Repair Manuals', 'Repair Manuals'), ('Ham Radio', 'Radio'), ('Maps', 'Maps')], folders)
d = info_index.scan_docs(fb, folders)
tabs = {t['label']: t for t in d['tabs']}
check('only the allowed folders are listed; Disaster Prep is not', 'secret' not in json.dumps(d) and set(tabs) == {'Repair Manuals', 'Radio', 'Maps'})
rm = tabs['Repair Manuals']['tree']
names = [x['name'] for x in rm['dirs']]
check('folders are kept, and a folder holding only one folder is shown as one ("Automotive / Service Manuals / GMC")',
      names == ['Automotive / Service Manuals / GMC', 'Generators / Honda / EU2000i'], names)
gmc = rm['dirs'][0]['files'][0]
check('a document keeps its path for opening and a clean title; capital .PDF counts; other types do not',
      gmc == {'n': 'Sierra 2005', 'p': 'Automotive/Service Manuals/GMC/Sierra 2005.PDF', 't': 'pdf', 's': 100}
      and 'notes' not in json.dumps(rm), gmc)
radio = tabs['Radio']['tree']
check('the "Raw Software Firmware Manuals and Info" wrapper is skipped',
      radio['name'] == '' and [x['name'] for x in radio['dirs']] == ['Vara / VARA HF', 'Yaesu FT 60'], radio)
vara = radio['dirs'][0]['files']
check('programs and small icons are hidden; readme text and real pictures are shown',
      [f['n'] for f in vara] == ['readme'] and [f['t'] for f in radio['dirs'][1]['files']] == ['pdf', 'picture']
      and radio['dirs'][1]['files'][0]['p'].startswith('Raw Software Firmware Manuals and Info/'), radio)
check('counts', tabs['Radio']['count'] == 3 and tabs['Repair Manuals']['count'] == 2 and d['documents'] == 6, d['documents'])
out = os.path.join(tmp, 'info3', 'docs-index.json')
info_index.write_docs_index(fb, folders, out)
check('the documents list is written whole', json.load(open(out))['documents'] == 6)
os.environ.update({'INFO_DOCS_INDEX': os.path.join(tmp, 'info4', 'docs-index.json'), 'INFO_DOCS_ROOT': fb,
                   'INFO_DOCS_FOLDERS': 'Repair Manuals=Repair Manuals,Ham Radio=Radio,Maps=Maps',
                   'INFO_MUSIC_INDEX': os.path.join(tmp, 'info4', 'music-index.json')})
h._music_at = 0
h.music_index()
check('the library helper writes it with the music list', getattr(h, '_docs_count', None) == 6
      and os.path.exists(os.environ['INFO_DOCS_INDEX']))

print('\n--- fingerprints for the duplicate check ---')
HROOT = tempfile.mkdtemp()
os.makedirs(os.path.join(HROOT, 'Ham Radio', 'Yaesu'))
os.makedirs(os.path.join(HROOT, 'Private'))
with open(os.path.join(HROOT, 'Ham Radio', 'Yaesu', 'ft60.pdf'), 'wb') as f:
    f.write(b'%PDF ft60')
with open(os.path.join(HROOT, 'Ham Radio', 'setup.exe'), 'wb') as f:
    f.write(b'MZ')
with open(os.path.join(HROOT, 'Private', 'secret.pdf'), 'wb') as f:
    f.write(b'%PDF secret')
HCACHE = os.path.join(tempfile.mkdtemp(), 'documents', 'hashes.json')
got = info_index.update_hashes(HROOT, [('Ham Radio', 'Radio')], HCACHE)
import hashlib
check('every document in the allowed folders gets a fingerprint, nothing else',
      list(got) == ['Ham Radio/Yaesu/ft60.pdf'] and got['Ham Radio/Yaesu/ft60.pdf']['sha256'] == hashlib.sha256(b'%PDF ft60').hexdigest(), got)
reads = []
_real_open = open
def _spy_open(p, *a, **k):
    if str(p).endswith('.pdf'):
        reads.append(p)
    return _real_open(p, *a, **k)
import builtins
builtins.open = _spy_open
try:
    info_index.update_hashes(HROOT, [('Ham Radio', 'Radio')], HCACHE)
finally:
    builtins.open = _real_open
check('an unchanged file is not read again', reads == [], reads)
with open(os.path.join(HROOT, 'Ham Radio', 'new.txt'), 'w') as f:
    f.write('new notes')
got = info_index.update_hashes(HROOT, [('Ham Radio', 'Radio')], HCACHE)
check('a new file is added to the list', 'Ham Radio/new.txt' in got and json.load(open(HCACHE))['files'].keys() == got.keys())

os.environ['INFO_DOCS_HASHES'] = os.path.join(tmp, 'hashes-from-helper.json')
h.music_index(force=True) if 'force' in library_helper.Helper.music_index.__code__.co_varnames else h.music_index()
check('the library helper keeps the fingerprint list when INFO_DOCS_HASHES is set', os.path.exists(os.environ['INFO_DOCS_HASHES']))
del os.environ['INFO_DOCS_HASHES']

print('\n--- batched restarts ---')
calls = []
h.docker_available = lambda: True
h.restart_container = lambda name: (calls.append(name) or (True, ''))
h.q['settings']['auto_restart'] = True
h.q['items'] = [{'folder': 'Stack Exchange', 'id': 'b'}]
h.q['restart_needed'] = [{'folder': 'Stack Exchange', 'container': 'kiwix_server_stackexchange', 'since': time.time()},
                         {'folder': 'Wiki', 'container': 'kiwix_server_wiki', 'since': time.time()}]
h._flush_restarts(batch=True)
check('during a run, a shelf with more files coming waits; another shelf is restarted now',
      calls == ['kiwix_server_wiki'] and [n['folder'] for n in h.q['restart_needed']] == ['Stack Exchange'], calls)
h.q['restart_needed'][0]['since'] = time.time() - 3601
h._flush_restarts(batch=True)
check('but never longer than an hour', calls == ['kiwix_server_wiki', 'kiwix_server_stackexchange'], calls)
h.q['restart_needed'] = [{'folder': 'Stack Exchange', 'container': 'kiwix_server_stackexchange'}]
h._flush_restarts()
check('at the end of a run (or for an entry from before this change) it is restarted',
      calls[-1] == 'kiwix_server_stackexchange' and h.q['restart_needed'] == [], calls)

print()
if FAILS:
    print('%d FAILURE(S):' % len(FAILS))
    for f in FAILS:
        print('  -', f)
    sys.exit(1)
print('all checks passed')
