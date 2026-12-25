"""The Updates feed: posts from the Manager onto the website's Current Events page.

Run with the same Python and Flask as the server (3.9, Flask 2.0.1):
    python tests/test_updates.py
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import json
import os
import re
import shutil
import sys
import tempfile

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)

WORK = tempfile.mkdtemp(prefix='updates-test-')
FORMS = os.path.join(WORK, 'Standard_Forms')
PAGES = os.path.join(WORK, 'grav', '01.current-events')
os.makedirs(FORMS)
os.makedirs(PAGES)
# A page made by hand in Grav, which nothing here may touch.
HAND = os.path.join(PAGES, 'info-from-government')
os.makedirs(HAND)
with open(os.path.join(HAND, 'default.md'), 'w') as f:
    f.write("---\ntitle: 'Info from government'\n---\n\nHand made.\n")
HAND_BEFORE = open(os.path.join(HAND, 'default.md')).read()
os.chdir(WORK)

os.environ.update({
    'FLASK_ENV': 'production', 'SECRET_KEY': 'test-secret', 'STANDARD_FORMS_PATH': FORMS,
    'ADMIN_PASSWORD': 'admin-test-pw', 'OPERATOR_PASSWORD': 'operator-test-pw',
    'PAT_BASE_URL': 'http://127.0.0.1:1', 'RRI_STATION_CALL': 'KJ6TTN', 'RRI_ORIGIN_PLACE': 'LA CA',
    'RRI_TICK_SECONDS': '0', 'UPDATES_PAGES_DIR': PAGES, 'UPDATES_TIMEZONE': 'America/Los_Angeles',
})
# The live server's own accounts (hashed passwords, other user names) must not override the test ones.
for stale in ('BASE_PATH', 'APPLICATION_ROOT', 'RRI_DATA_ROOT', 'PUBLIC_MESSAGE_MODE',
              'ADMIN_PASSWORD_HASH', 'OPERATOR_PASSWORD_HASH', 'ADMIN_USERNAME', 'OPERATOR_USERNAME'):
    os.environ.pop(stale, None)

from PIL import Image           # noqa: E402
from pillow_heif import register_heif_opener  # noqa: E402
register_heif_opener()
import app as app_module        # noqa: E402
import updates_feed             # noqa: E402

app = app_module.app
client = app.test_client()
fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


def ours():
    return sorted(n for n in os.listdir(PAGES) if n.startswith('upd-'))


def page_text(post_id):
    with open(os.path.join(PAGES, post_id, 'default.md'), encoding='utf-8') as f:
        return f.read()


def header(post_id):
    with app.app_context():
        return updates_feed._read_page(os.path.join(PAGES, post_id))


def photo_bytes(fmt='JPEG', size=(4000, 3000), mode='RGB', gps=True):
    img = Image.new(mode, size, (200, 30, 30, 128) if mode == 'RGBA' else (200, 30, 30))
    out = io.BytesIO()
    kwargs = {}
    if gps and fmt == 'JPEG':
        exif = Image.Exif()
        exif[0x010F] = 'PhoneMaker'
        exif[0x8825] = {1: 'N', 2: (34.0, 16.0, 30.0), 3: 'W', 4: (118.0, 47.0, 0.0)}
        kwargs['exif'] = exif.tobytes()
    img.save(out, fmt, **kwargs)
    return out.getvalue()


def post(**fields):
    data = {'text': fields.pop('text', '')}
    data.update(fields)
    return client.post('/manager/updates/post', data=data, content_type='multipart/form-data')


print('\n--- needs a login ---')
resp = post(text='Not logged in')
check('refused without a login', resp.status_code == 302 and '/login' in resp.headers['Location'])
check('and nothing written', ours() == [])

client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})

print('\n--- the Updates tab ---')
html = client.get('/manager?tab=updates').get_data(as_text=True)
check('there is an Updates tab, lit', 'id="tab-updates"' in html
      and re.search(r'<div class="tab-pane show active" id="tab-updates">', html) is not None)
check('with the form, for an operator too', 'name="text"' in html and 'name="files"' in html
      and 'up to 4' in html.lower() and 'Pin to the top' in html)

print('\n--- a text update ---')
resp = post(text='Lunch is served in the main hall.\nBring your own cup.\n\nDinner at 6.')
check('posted', resp.status_code == 302 and len(ours()) == 1, resp.status_code)
first = ours()[0]
text = page_text(first)
h = header(first)
check('a Grav page in its own upd- folder', re.match(r'^upd-\d{8}-\d{6}-[0-9a-f]{6}$', first) is not None, first)
check('with a date Grav sorts by, in local time', re.match(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$', h['date'] or ''), h)
check('the post shows its date and time in the site\'s style', re.search(r'^\*\*\d{2}[A-Z]{3}\d{2} \d{4}\*\* (<span class="kj-age"[^>]*></span> )?Lunch', text, re.M), text)
check('a single line break stays a line break', 'main hall.  \nBring your own cup.' in text, text)
check('paragraphs stay paragraphs', '\n\nDinner at 6.' in text)
check('who posted is recorded', h['updates_by'] == 'operator', h)
html = client.get('/manager?tab=updates').get_data(as_text=True)
check('listed on the Updates tab', 'Lunch is served in the main hall.' in html)

print('\n--- what is typed cannot change the website or the page header ---')
nasty = 'Hello <script>alert(1)</script> & "quotes" \'single\'\n---\ntitle: hacked\n---\nend: yes'
post(text=nasty)
second = [n for n in ours() if n != first][0]
text = page_text(second)
h = header(second)
body = text.split('\n---\n', 1)[1]
check('HTML is shown, not run', '<script>alert' not in body and '&lt;script&gt;' in body, body)   # (the age script is ours)
check('a line of dashes cannot end the header early',
      text.count('\n---\n') == 1 and h is not None and h['title'].startswith('Update '), text[:400])
check('the original text is kept exactly for editing', h['updates_text'] == nasty, h.get('updates_text'))

before = ours()
post(text='Click [here](javascript:alert(1)) or [there](JavaScript : x)')
js = [n for n in ours() if n not in before][0]
body = page_text(js).split('\n---\n', 1)[1]
check('a link cannot carry a script', 'javascript:' not in body.lower().replace(' ', ''), body)
before = ours()
resp = client.post('/manager/updates/post', data={'text': 'From elsewhere'},
                   headers={'Origin': 'https://evil.example'}, content_type='multipart/form-data')
check('a post sent from another website is ignored', ours() == before)
resp = client.post('/manager/updates/post', data={'text': 'From the Manager'},
                   headers={'Origin': 'http://localhost'}, content_type='multipart/form-data')
check('one sent from the Manager is not', len(ours()) == len(before) + 1)
check('the login cookie is not sent with forms from other websites',
      app.config.get('SESSION_COOKIE_SAMESITE') == 'Lax')

print('\n--- photos ---')
before = ours()
resp = post(text='Map of the site', photo=(io.BytesIO(photo_bytes()), 'IMG_0001.JPG'))
photo_post = [n for n in ours() if n not in before][0]
files = os.listdir(os.path.join(PAGES, photo_post))
jpgs = [f for f in files if f.endswith('.jpg') and not f.endswith('-view.jpg')]
views = [f for f in files if f.endswith('-view.jpg')]
check('saved as one full-size JPEG and one smaller copy for the page', len(jpgs) == 1 and len(views) == 1, files)
if jpgs and views:
    with Image.open(os.path.join(PAGES, photo_post, jpgs[0])) as img:
        check('shrunk to 1600 on the long side', max(img.size) == 1600, img.size)
        check('the phone\'s location and other data are gone', len(img.getexif()) == 0, dict(img.getexif()))
    with Image.open(os.path.join(PAGES, photo_post, views[0])) as img:
        check('the page copy fits in 640 x 480', img.size[0] <= 640 and img.size[1] <= 480 and max(img.size) >= 480,
              img.size)
        check('and has no location data either', len(img.getexif()) == 0)
    check('the post shows the smaller copy, and tapping it opens the full size',
          '[![Photo (tap for full size)](%s)](%s)' % (views[0], jpgs[0]) in page_text(photo_post),
          page_text(photo_post))
    # A post made before the smaller copy existed gets one when it is next saved.
    h = header(photo_post)
    os.remove(os.path.join(PAGES, photo_post, views[0]))
    del h['updates_attachment']['view']
    with app.app_context():
        updates_feed._render(os.path.join(PAGES, photo_post), h)
    newer = [f for f in os.listdir(os.path.join(PAGES, photo_post)) if f.endswith('-view.jpg')]
    check('an older post gets its smaller copy when pinned or edited', len(newer) == 1
          and '](%s)](%s)' % (newer[0], jpgs[0]) in page_text(photo_post), page_text(photo_post))
before = ours()
post(text='Logo', photo=(io.BytesIO(photo_bytes('PNG', (300, 200), 'RGBA', gps=False)), 'logo.png'))
png_post = [n for n in ours() if n not in before][0]
check('a PNG with transparency becomes a JPEG on white',
      any(f.endswith('.jpg') for f in os.listdir(os.path.join(PAGES, png_post))))
for fmt, name in (('HEIF', 'IMG_1234.HEIC'), ('TIFF', 'scan.tif'), ('WEBP', 'pic.webp'), ('GIF', 'pic.gif')):
    before = ours()
    post(text='Photo as %s' % fmt, photo=(io.BytesIO(photo_bytes(fmt, (2400, 1800), gps=False)), name))
    new = [n for n in ours() if n not in before]
    jpg = [f for f in os.listdir(os.path.join(PAGES, new[0]))
           if f.endswith('.jpg') and not f.endswith('-view.jpg')] if new else []
    ok = False
    if jpg:
        with Image.open(os.path.join(PAGES, new[0], jpg[0])) as img:
            ok = img.format == 'JPEG' and max(img.size) == 1600
    check('a %s photo (%s) is taken and turned into a shrunk JPEG' % (fmt, name), ok, (new, jpg))
html = client.get('/manager?tab=updates').get_data(as_text=True)
check('the accepted photo kinds are written under the photo box',
      'JPEG (.jpg or .jpeg), PNG, HEIC (iPhone), WEBP, GIF, BMP or TIFF' in html)
check('and that documents must be PDF', 'PDF only. A Word or other document: save or print it as a PDF first' in html)
before = ours()
resp = post(text='Fake', photo=(io.BytesIO(b'<?php echo 1; ?>'), 'shell.jpg'))
check('a file that is not a photo is refused, and nothing is posted, with the kinds that can be used',
      ours() == before and b'could not be read as a photo. Photos can be JPEG' in client.get('/manager?tab=updates').data)
resp = post(text='Huge', photo=(io.BytesIO(b'\xff' * (updates_feed.PHOTO_MAX_BYTES + 10)), 'big.jpg'))
check('a photo over 15 MB is refused', ours() == before)

print('\n--- PDFs ---')
pdf = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'
post(text='Evacuation map', pdf=(io.BytesIO(pdf), '../../Evac Map (final).pdf'))
pdf_post = [n for n in ours() if n not in before][0]
names = os.listdir(os.path.join(PAGES, pdf_post))
check('saved under a safe name, inside its own folder', 'Evac-Map-final.pdf' in names, names)
check('and linked from the post', '[Evac-Map-final.pdf](Evac-Map-final.pdf)' in page_text(pdf_post))
check('nothing written outside the folder', not os.path.exists(os.path.join(WORK, 'Evac Map (final).pdf')))
before = ours()
post(text='Not a pdf', pdf=(io.BytesIO(b'MZ\x90\x00 not a pdf'), 'report.pdf'))
check('a file that is not a PDF is refused', ours() == before)
# 2026-10-24: up to 4 files per post (photos and PDFs together); a 5th is refused.
five = [(io.BytesIO(photo_bytes(size=(50, 50))), 'p%d.jpg' % i) for i in range(4)] + [(io.BytesIO(pdf), 'a.pdf')]
client.post('/manager/updates/post', data={'text': 'Five', 'files': five}, content_type='multipart/form-data')
check('five files in one post are refused', ours() == before)
four = [(io.BytesIO(photo_bytes(size=(50, 50))), 'p%d.jpg' % i) for i in range(3)] + [(io.BytesIO(pdf), 'a.pdf')]
client.post('/manager/updates/post', data={'text': 'Four', 'files': four}, content_type='multipart/form-data')
new4 = [n for n in ours() if n not in before]
check('four files (3 photos + a PDF) make one post', len(new4) == 1, new4)
if new4:
    body4 = page_text(new4[0])
    check('shown as a 2-across grid with the PDF listed', 'grid-template-columns:repeat(2' in body4
          and '3 photos' in body4 and '(PDF' in body4, body4)
    check('the header lists all four', len(header(new4[0]).get('updates_attachments') or []) == 4)
before = ours()
post(text='')
check('an empty update is refused', ours() == before)
post(text='x' * (updates_feed.TEXT_MAX + 1))
check('an over-long update is refused', ours() == before)

print('\n--- pin to top ---')
client.post('/manager/updates/%s/pin' % first, data={'pinned': '1'})
h = header(first)
check('pinned: the date Grav sorts by moves ahead, the real time is kept',
      h['updates_pinned'] is True and int(h['date'][:4]) >= 2100
      and h['updates_posted'][:4] == h['updates_posted'][:4], h)
check('and the post says Pinned', '**Pinned** &middot; **' in page_text(first))
with app.app_context():
    listed_posts = updates_feed.list_posts()
listed = [p['id'] for p in listed_posts]
times = [p['posted'] for p in listed_posts[1:]]
check('pinned first in the list, then newest first', listed[0] == first and times == sorted(times, reverse=True),
      listed)
client.post('/manager/updates/%s/pin' % first, data={'pinned': '0'})
h = header(first)
check('unpinned: back to its real date', h['updates_pinned'] is False and h['date'][:4] == h['updates_posted'][:4]
      and 'Pinned' not in page_text(first), h)
before = ours()
post(text='Pinned at once', pinned='1')
new = [n for n in ours() if n not in before][0]
check('can be pinned when posted', header(new)['updates_pinned'] is True)

print('\n--- edit ---')
client.post('/manager/updates/%s/edit' % photo_post, data={'text': 'Map of the site, updated'},
            content_type='multipart/form-data')
h = header(photo_post)
check('text changed, photo kept', h['updates_text'] == 'Map of the site, updated' and h['updates_attachment']
      and 'updated' in page_text(photo_post), h)
check('who edited is recorded', h['updates_edited_by'] == 'operator', h)
old_photo = h['updates_attachment']['name']
client.post('/manager/updates/%s/edit' % photo_post,
            data={'text': 'New map', 'pdf': (io.BytesIO(pdf), 'map.pdf')}, content_type='multipart/form-data')
names = os.listdir(os.path.join(PAGES, photo_post))
check('replacing the attachment removes the old file', old_photo not in names and 'map.pdf' in names, names)
client.post('/manager/updates/%s/edit' % photo_post, data={'text': 'No file now', 'remove_attachment': '1'},
            content_type='multipart/form-data')
names = os.listdir(os.path.join(PAGES, photo_post))
check('an attachment can be taken off', names == ['default.md'] and header(photo_post)['updates_attachment'] is None,
      names)

print('\n--- remove ---')
client.post('/manager/updates/%s/remove' % second)
check('gone from Current Events', second not in ours())
kept = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'updates-removed', second)
check('kept on the server, with who removed it', os.path.isfile(os.path.join(kept, 'default.md'))
      and json.load(open(os.path.join(kept, 'removed.json')))['removed_by'] == 'operator')

print('\n--- only our own posts can be touched ---')
for bad in ('info-from-government', '..', '..%2F..%2Fetc', 'upd-20261012-000000-zzzzzz'):
    resp = client.post('/manager/updates/%s/remove' % bad)
    check('refused: %s' % bad, resp.status_code in (302, 404))
check('the hand-made page is untouched',
      open(os.path.join(HAND, 'default.md')).read() == HAND_BEFORE and os.path.isdir(HAND))
with app.app_context():
    check('and never listed', all(p['id'].startswith('upd-') for p in updates_feed.list_posts()))

print('\n--- folder not connected ---')
app.config['UPDATES_PAGES_DIR'] = os.path.join(WORK, 'missing')
html = client.get('/manager?tab=updates').get_data(as_text=True)
check('the tab says so (red header badge, note 30)', 'id="feedProblem"' in html and 'is not connected to the Manager' in html)
before = ours()
post(text='Nowhere to go')
check('and nothing is written', ours() == before)
app.config['UPDATES_PAGES_DIR'] = PAGES

print('\n--- Shelter Feed: one line per post, Remove all (2026-10-14) ---')
post(text='Feed post one')
post(text='Feed post two')
have = ours()
check('two or more posts to remove', len(have) >= 2, have)
html = client.get('/manager?tab=updates').get_data(as_text=True)
check('the tab is called Shelter Feed and sits after Sent Messages (29 Oct)',
      'Shelter Feed' in html and html.index('tab=sent"') < html.index('tab=updates"') < html.index('tab=system"'))
check('each post has Pin, Edit and Remove on its line, and there is Remove all',
      'Remove all' in html and html.count('/remove"') >= 2 and 'Edit' in html)
resp = client.post('/manager/updates/remove-all', data={})
check('without the confirm, nothing goes', ours() == have, ours())
resp = client.post('/manager/updates/remove-all', data={'confirm': 'yes'})
check('with it, every post made here is taken down', ours() == [], ours())
check('the hand-made Grav page is left alone', open(os.path.join(HAND, 'default.md')).read() == HAND_BEFORE)
client.get('/logout')
post(text='after logout')
resp = client.post('/manager/updates/remove-all', data={'confirm': 'yes'})
check('Remove all needs a login', resp.status_code == 302 and '/login' in resp.headers.get('Location', ''))

shutil.rmtree(WORK, ignore_errors=True)
print()
if fails:
    print(f'{len(fails)} FAILURE(S):')
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('all checks passed')
