"""Website logo beside the title (24 Nov 2026): upload, the checks that make it look right, preview, use, icons.

    python3 tests/test_site_logo_20261124.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
from PIL import Image  # noqa: E402
import site_logo  # noqa: E402


def png(size, color=(29, 63, 115, 255), bg=None, mode='RGBA', fmt='PNG', box=None):
    """A test logo: a coloured block (box) on a background (bg, or see-through)."""
    im = Image.new(mode, size, bg if bg is not None else (0, 0, 0, 0) if mode == 'RGBA' else (255, 255, 255))
    b = box or (size[0] // 4, size[1] // 4, size[0] * 3 // 4, size[1] * 3 // 4)
    im.paste(Image.new(mode, (b[2] - b[0], b[3] - b[1]), color if mode == 'RGBA' else color[:3]), b[:2])
    out = io.BytesIO()
    im.save(out, fmt)
    return out.getvalue()


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


print('--- making an upload look right ---')
data, info = site_logo.process(png((1200, 1200)), 'big.png')
im = Image.open(io.BytesIO(data))
check('see-through padding is cut off: the logo fills the picture', abs(im.width - im.height) <= 2 and im.height == site_logo.MAX_H, im.size)
check('a good size gives no notes', info['notes'] == [], info['notes'])
data, info = site_logo.process(png((800, 600), bg=(255, 255, 255, 255)), 'white.jpg')
check('a plain white border is cut off too (a little margin kept)', Image.open(io.BytesIO(data)).width < 450, Image.open(io.BytesIO(data)).size)
data, info = site_logo.process(png((80, 60), mode='RGB', fmt='JPEG', bg=(255, 255, 255)), 'tiny.jpg')
im = Image.open(io.BytesIO(data))
check('a small one is never enlarged', im.height <= 60, im.size)
check('and the card says it will look soft, and what size looks sharp', any('soft' in n and '224' in n for n in info['notes']), info['notes'])
_, info = site_logo.process(png((3000, 300), box=(100, 50, 2900, 250)), 'banner.png')
check('a very wide one gets a note', any('very wide' in n for n in info['notes']), info['notes'])
_, info = site_logo.process(png((5000, 5000)), 'huge.png')
check('a huge one is made smaller, with a note', any('very large' in n for n in info['notes']), info['notes'])
_, info = site_logo.process(png((400, 400), color=(255, 255, 255, 255)), 'white-logo.png')
check('a mostly white logo gets a dark plate', info['plate'] == 'dark' and any('dark plate' in n for n in info['notes']), info)
_, info = site_logo.process(png((400, 400)), 'ok.png')
check('a normal logo gets a light plate', info['plate'] == 'light')
SVG = (b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" viewBox="0 0 200 100">'
       b'<rect x="20" y="20" width="160" height="60" fill="#c8000c"/></svg>')
print('\n--- drawing files are not taken (24 Nov: less risk) ---')
for data, name, word in ((SVG, 'club.svg', 'SVG'), (SVG, 'club-renamed.png', 'SVG'),
                         (b'\x1f\x8b\x08\x00', 'club.svgz', 'SVG'),
                         (b'%PDF-1.7 ...', 'logo.pdf', 'PDF'), (b'%PDF-1.5 ...', 'logo.ai', 'Illustrator'),
                         (b'%!PS-Adobe-3.0 EPSF-3.0', 'logo.eps', 'EPS')):
    try:
        site_logo.process(data, name)
        check('refused: %s' % name, False)
    except ValueError as e:
        check('refused, saying why and what to do: %s' % name, word in str(e) and 'hidden code' in str(e) and 'PNG' in str(e), str(e))
import zipfile
z = io.BytesIO()
with zipfile.ZipFile(z, 'w') as zz:
    zz.writestr('word/document.xml', '<w/>')
    zz.writestr('word/media/image1.png', png((40, 40)))
    zz.writestr('word/media/image2.png', png((800, 400)))
    zz.writestr('word/media/image3.svg', SVG * 400)        # bigger, but a drawing: never picked
data, info = site_logo.process(z.getvalue(), 'letterhead.docx')
check('a Word file gives up its biggest picture', Image.open(io.BytesIO(data)).width > 100 and any('document' in n for n in info['notes']), info['notes'])
for fmt, name in (('BMP', 'logo.bmp'), ('TIFF', 'logo.tif'), ('GIF', 'logo.gif'), ('WEBP', 'logo.webp'), ('ICO', 'logo.ico')):
    mode = 'RGB' if fmt == 'BMP' else 'RGBA'
    data, _ = site_logo.process(png((256, 256), mode=mode, fmt=fmt, bg=(255, 255, 255) if mode == 'RGB' else None), name)
    check('%s is taken and turned into a PNG' % fmt, data[:4] == b'\x89PNG')
try:
    av = png((300, 300), fmt='AVIF')
    data, _ = site_logo.process(av, 'logo.avif')
    check('AVIF is taken and turned into a PNG', data[:4] == b'\x89PNG')
except (KeyError, OSError):
    pass
for bad, name, word in ((b'not a picture at all', 'logo.png', 'isn\'t a picture'),
                        (b'', 'logo.png', 'No file'),
                        (png((300, 300), color=(0, 0, 0, 0)), 'blank.png', 'blank')):
    try:
        site_logo.process(bad, name)
        check('refused: %s' % name, False)
    except ValueError as e:
        check('refused with the way out: %s' % name, word in str(e), str(e))
im = Image.new('RGB', (2000, 1000), 'white')
im.paste(Image.new('RGB', (600, 300), (200, 0, 0)), (100, 100))
exif = im.getexif(); exif[0x0112] = 6                  # a phone photo taken on its side
out = io.BytesIO(); im.save(out, 'JPEG', exif=exif)
data, _ = site_logo.process(out.getvalue(), 'phone.jpg')
w, h = Image.open(io.BytesIO(data)).size
check('a phone photo is turned the right way up', h > w, (w, h))

print('\n--- the Manager card and the website ---')
with app.app_context():
    lf = site_logo.folder()
login()
h = client.get('/manager').get_data(as_text=True)
check('the card is on the Manager, with Upload and the icons', 'id="logoCard"' in h and '/manager/logo/upload' in h and 'radio-tower' in h)
card = h.split('id="logoCard"')[1].split('id="formsCard"')[0]
check('it has a drop area, and checks the file type before sending', 'Drag the logo file here' in card and '".svg"' in card and 'hidden code' in card)
accept = card.split('accept="')[1].split('"')[0]
check('the file chooser does not offer SVG, PDF, AI or EPS', not any(x in accept for x in ('svg', 'pdf', '.ai', 'eps')), accept)
page = client.get('/forms/send' if False else '/send').get_data(as_text=True)
check('no logo yet: none on the public page', 'st-logo' not in page)
check('and none at the public address', client.get('/look/logo.png').status_code == 404)
r = client.post('/manager/logo/upload', data={'logo': (io.BytesIO(png((600, 600))), 'club.png')}, content_type='multipart/form-data')
check('an upload is kept for checking first', os.path.exists(os.path.join(lf, 'pending.png')) and os.path.exists(os.path.join(lf, 'original.png')))
check('not on the website yet', client.get('/look/logo.png').status_code == 404 and 'st-logo' not in client.get('/send').get_data(as_text=True))
h = client.get('/manager').get_data(as_text=True)
check('the card shows the preview with Use this logo', '/manager/logo/preview.png' in h and 'Use this logo' in h)
check('the preview is for admins only', client.get('/manager/logo/preview.png').status_code == 200)
login('operator')
check('(an operator gets nothing)', client.get('/manager/logo/preview.png').status_code == 404)
client.post('/manager/logo/use')
check('and an operator cannot put it on the website', not os.path.exists(os.path.join(lf, 'logo.png')))
login()
client.post('/manager/logo/use')
r = client.get('/look/logo.png')
check('Use this logo: it is at the public address, as a PNG', r.status_code == 200 and r.mimetype == 'image/png'
      and r.headers.get('X-Content-Type-Options') == 'nosniff')
page = client.get('/send').get_data(as_text=True)
check('and at the top left of the public pages, in the badge\'s place', 'class="st-logo st-plate-light"' in page.split('class="st-brand')[1].split('</a>')[0]
      and '/forms/look/logo.png?v=' in page and 'Civil defense badge' not in page.split('class="st-brand')[1].split('</a>')[0])
mj = client.get('/look/menu.json').get_json()
check('the plain information pages get it too (menu.json)', mj['logo'].startswith('/forms/look/logo.png?v=') and mj['plate'] == 'light', mj)
v1 = mj['logo']
client.post('/manager/logo/upload', data={'logo': (io.BytesIO(png((500, 500), color=(0, 120, 0, 255))), 'new.png')}, content_type='multipart/form-data')
client.post('/manager/logo/use')
check('a new logo gets a new address, so phones fetch it at once', client.get('/look/menu.json').get_json()['logo'] != v1)
client.post('/manager/logo/upload', data={'logo': (io.BytesIO(b'%!PS-Adobe-3.0 EPSF-3.0'), 'old.eps')}, content_type='multipart/form-data')
h = client.get('/manager').get_data(as_text=True)
check('a refused file leaves the website as it was, and says why', 'EPS files' in h and 'hidden code' in h and client.get('/look/logo.png').status_code == 200)
client.post('/manager/logo/upload', data={'logo': (io.BytesIO(png((500, 500))), 'maybe.png')}, content_type='multipart/form-data')
client.post('/manager/logo/discard')
check("Don't use it forgets the new one", not os.path.exists(os.path.join(lf, 'pending.png')))
client.post('/manager/logo/builtin', data={'name': 'radio-tower'})
r = client.get('/look/logo.png')
check('an icon goes on with one press', r.status_code == 200 and json.load(open(os.path.join(lf, 'logo.json')))['choice'] == 'builtin:radio-tower')
check('(icons sit on no plate: they have their own)', client.get('/look/menu.json').get_json()['plate'] == 'none')
client.post('/manager/logo/builtin', data={'name': '../../etc/passwd'})
check('an unknown icon name is ignored', json.load(open(os.path.join(lf, 'logo.json')))['choice'] == 'builtin:radio-tower')
client.post('/manager/logo/org', data={'org': 'St. George  <b>Emergency</b> Communications'})
page = client.get('/send').get_data(as_text=True)
brand = page.split('class="st-brand')[1].split('</a>')[0]
check('the group name replaces "Communication Center", beside the logo (top left)',
      'St. George bEmergency/b Communications' in brand and 'st-logo' in brand and 'Communication Center' not in brand, brand)
check('the title stays on the right, on its own', '<p class="st-site">' in page and 'st-logo' not in page.split('<p class="st-site">')[1][:200])
check('the plain information pages get the name too', client.get('/look/menu.json').get_json()['org'].startswith('St. George'))
client.post('/manager/logo/org', data={'org': 'x' * 61})
check('a name too long for a phone is refused', client.get('/look/menu.json').get_json()['org'].startswith('St. George'))
client.post('/manager/logo/org', data={'org': ''})
check('empty: back to "Communication Center"', 'Communication Center' in client.get('/send').get_data(as_text=True).split('class="st-brand')[1].split('</a>')[0])
client.post('/manager/logo/remove')
check('No logo takes it off', client.get('/look/logo.png').status_code == 404 and 'st-logo' not in client.get('/send').get_data(as_text=True))
print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
