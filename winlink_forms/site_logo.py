"""The station's logo and group name at the top left of every public page (24 Nov 2026).

An admin picks a logo on the Manager's General tab: one of the project's own icons, or a file they upload (their
ACS, ARES, CERT, club or agency logo), and the group's name beside it ("St. George Emergency Communications").
They take the place of the badge and "Communication Center" at the top left of every public page; the website
title stays on the right (the Flask pages through templates/_station_frame.html, the plain /info pages through
station.js).  The logo also shows above the station's name on the Wi-Fi welcome pop-up.

Uploads are made to look right, whatever comes in:
  * the picture is turned the right way up (phone photos), and empty or plain borders are cut off, so a logo with
    a lot of padding doesn't come out tiny;
  * it is shrunk to at most MAX_H x MAX_W pixels (sharp on high-density screens at the header's size), never
    enlarged; a small file is taken but the card says it will look soft, and how big a file looks sharp;
  * very wide or very tall shapes are taken with a note (they show small);
  * it always sits on a small plate, light or dark: a logo drawn for a white page still shows in dark mode, and a
    white logo gets a dark plate;
  * almost any picture file is taken and turned into a PNG (field request, 24 Nov): PNG, JPEG, GIF, WebP, AVIF,
    HEIC (iPhone), BMP, TIFF, ICO, PSD (Photoshop), JPEG 2000, TGA and the like (Pillow); a Word, PowerPoint, Excel
    or OpenDocument file gives up its biggest picture.
  * not taken, by design (24 Nov, to keep the risk down): SVG, PDF, Illustrator (.ai) and EPS.  These are drawing
    files that can hold code or need a big drawing program to open; a logo never needs them.  The card turns them
    away before upload and the server refuses them too, with the way out (export the logo as PNG).
Nothing is shown to the public until the admin has seen the preview and pressed "Use this logo".

Group logos are not shipped with the project: ARES, CERT, the Red Cross and the like belong to their organisations,
and most only let their own members use them.  A group uploads the logo it already uses, with its permission.

Files: <manager>/logo/  logo.png + logo.json (in use), pending.png + pending.json (preview), original.* (the upload).
"""

import hashlib
import io
import json
import os
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from flask import (Blueprint, current_app, flash, redirect, render_template, request, send_file, session,
                   url_for, abort)
from markupsafe import Markup

site_logo_bp = Blueprint('site_logo', __name__)

ORG_MAX = 60                        # the group's name beside the logo
MAX_BYTES = 10 * 1024 * 1024        # the upload itself
MAX_PIXELS = 40_000_000             # refuse "decompression bombs" (a small file that opens huge)
MAX_H, MAX_W = 240, 960             # stored size: the header shows it about 56 px tall, so 4x for sharp screens
SHARP_H = 112                       # below this height (after trimming) it looks soft on phones: say so
WIDE, TALL = 5.0, 0.6               # width / height beyond which it shows small: say so
TRIM_TOLERANCE = 24                 # how close to the border colour counts as "border"

BUILTIN = {  # the project's own icons (static/logos/), drawn for the project: free to use
    'radio-tower': 'Radio tower',
    'shelter-heart': 'Shelter with a heart',
    'message-waves': 'Message on the air',
}
DRAWING_TYPES = ('.svg', '.svgz', '.pdf', '.ai', '.eps', '.ps')   # never taken (the card checks the same list)
NO_DRAWINGS = ("%s files aren't accepted. They are drawing files that can contain hidden code, so for the safety of "
               "the people using this website the server doesn't take them. Open the logo and save or export it as "
               "PNG (at least 224 pixels tall), then upload that.")


# ------------------------------------------------------------------------------------------------ where it lives
def folder() -> str:
    return os.path.abspath(os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'logo'))


def _read(name: str) -> Dict:
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_atomic(name: str, data: bytes) -> None:
    os.makedirs(folder(), exist_ok=True)
    tmp = os.path.join(folder(), '.' + name + '.tmp')
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, os.path.join(folder(), name))


def current() -> Dict:
    """The logo in use: {} for none, else {'choice', 'v', 'w', 'h', 'plate', 'by', 'at', 'source', 'label'}."""
    info = _read('logo.json')
    if not info.get('choice'):
        return {}
    if info['choice'] == 'upload' and not os.path.exists(os.path.join(folder(), 'logo.png')):
        return {}
    if info['choice'].startswith('builtin:') and info['choice'][8:] not in BUILTIN:
        return {}
    return info


def pending() -> Dict:
    info = _read('pending.json')
    return info if info and os.path.exists(os.path.join(folder(), 'pending.png')) else {}


def url() -> str:
    """The public address of the logo, versioned so browsers fetch a new one at once; '' for none."""
    info = current()
    return '/forms/look/logo.png?v=%s' % info.get('v', '0') if info else ''


def plate() -> str:
    return current().get('plate') or 'light'


def org_name() -> str:
    """The group's name beside the logo ('' = the usual "Communication Center")."""
    return (_read('org.json').get('name') or '').strip()[:ORG_MAX]


def clean_org(text: str) -> str:
    text = ' '.join((text or '').replace('<', '').replace('>', '').split())
    if len(text) > ORG_MAX:
        raise ValueError('The group name is %d characters; the most is %d (it has to fit on a phone).' % (len(text), ORG_MAX))
    return text


# --------------------------------------------------------------------------------------------- making it right
def _sniff(data: bytes, filename: str) -> Optional[str]:
    """'SVG', 'PDF', 'EPS' (drawing files, never taken), 'office' (a Word/PowerPoint/Excel/OpenDocument file) or None."""
    head = data[:1024].lstrip().lower()
    name = (filename or '').lower()
    if data[:4] == b'PK\x03\x04' and name.endswith(('.docx', '.pptx', '.xlsx', '.odt', '.odp', '.ods', '.odg')):
        return 'office'
    if head.startswith(b'%pdf') or name.endswith(('.pdf', '.ai')):
        return 'PDF and Illustrator'
    if head.startswith(b'%!ps') or head.startswith(b'\xc5\xd0\xd3\xc6') or name.endswith(('.eps', '.ps')):
        return 'EPS'
    if name.endswith(('.svg', '.svgz')) or head.startswith(b'<svg') or b'<svg' in data[:4096].lower():
        return 'SVG'
    return None


def _biggest_picture(data: bytes) -> bytes:
    """The biggest picture inside a Word, PowerPoint, Excel or OpenDocument file."""
    import zipfile
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        pics = [i for i in z.infolist() if '/media/' in '/' + i.filename or i.filename.startswith('Pictures/')]
        pics = [i for i in pics if i.filename.lower().rsplit('.', 1)[-1] in
                ('png', 'jpg', 'jpeg', 'gif', 'bmp', 'tif', 'tiff', 'webp') and i.file_size < MAX_BYTES]
    except Exception:
        raise ValueError("That document can't be opened. Save the logo out of it as a picture and upload that.")
    if not pics:
        raise ValueError("There's no picture inside that document. Upload the logo itself.")
    return z.read(max(pics, key=lambda i: i.file_size).filename)


def _trim(im):
    """Cut transparent edges, then a plain border (the colour of the corners), keeping a thin margin."""
    from PIL import ImageChops
    alpha = im.getchannel('A')
    see_through = alpha.getextrema()[0] < 255
    if see_through:                                       # some transparency: cut what can't be seen
        box = alpha.point(lambda a: 255 if a > 8 else 0).getbbox()
        if not box:
            return None
        im = im.crop(box)
    corners = [im.getpixel((0, 0)), im.getpixel((im.width - 1, 0)), im.getpixel((0, im.height - 1)),
               im.getpixel((im.width - 1, im.height - 1))]
    if len(set(corners)) == 1 and corners[0][3] == 255:   # a solid border all round: cut it
        from PIL import Image
        bg = Image.new('RGBA', im.size, corners[0])
        diff = ImageChops.difference(im, bg).convert('L').point(lambda p: 255 if p > TRIM_TOLERANCE else 0)
        box = diff.getbbox()
        if not box:                                       # all one colour: a solid shape (fine) or a blank page
            return im if see_through else None
        pad = max(2, int(0.03 * max(box[2] - box[0], box[3] - box[1])))
        box = (max(0, box[0] - pad), max(0, box[1] - pad), min(im.width, box[2] + pad), min(im.height, box[3] + pad))
        im = im.crop(box)
    return im


def _light(im) -> bool:
    """Mostly white or very pale where it can be seen (a logo drawn for a dark background)."""
    small = im.copy()
    small.thumbnail((64, 64))
    total = seen = 0
    for r, g, b, a in small.getdata():
        if a > 64:
            seen += 1
            total += 0.299 * r + 0.587 * g + 0.114 * b
    return bool(seen) and total / seen > 215


def process(data: bytes, filename: str = '') -> Tuple[bytes, Dict]:
    """The upload made ready for the header: (PNG bytes, info).  ValueError with the problem and the way out."""
    from PIL import Image, ImageOps
    if not data:
        raise ValueError('No file came through. Choose the logo file, then press Upload.')
    if len(data) > MAX_BYTES:
        raise ValueError('That file is %.0f MB; the most is 10 MB. A logo needs far less: save a smaller copy '
                         '(PNG, 300 to 1000 pixels tall) and upload that.' % (len(data) / 1e6))
    kind = _sniff(data, filename)
    converted = ''
    if kind == 'office':
        data = _biggest_picture(data)
        converted = 'the biggest picture in the document'
    elif kind:
        raise ValueError(NO_DRAWINGS % kind)
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except Exception:
        pass
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Image.DecompressionBombError:
        raise ValueError('That picture is far too large to open safely. Save a smaller copy (PNG, 300 to 1000 '
                         'pixels tall) and upload that.')
    except Exception:
        raise ValueError("That file isn't a picture this page can read. Most picture files work (PNG, JPEG, GIF, "
                         "WebP, HEIC, BMP, TIFF, PSD...); try saving the logo as PNG and upload that.")
    if getattr(im, 'is_animated', False):
        im.seek(0)
    im = ImageOps.exif_transpose(im)
    im = im.convert('RGBA')
    src_w, src_h = im.size
    im = _trim(im)
    if im is None:
        raise ValueError('That picture is blank (all one colour or see-through). Check it is the right file.')
    w, h = im.size
    notes: List[str] = []
    if h < SHARP_H:
        notes.append('It is small (%d x %d pixels once its border is cut off), so it will look soft, especially on '
                     'phones. A copy at least %d pixels tall looks sharp: ask your group for a bigger one.'
                     % (w, h, SHARP_H * 2))
    if w / h > WIDE:
        notes.append('It is very wide, so it shows small beside the title. A square or stacked version of the '
                     'logo reads better, if your group has one.')
    elif w / h < TALL:
        notes.append('It is tall and narrow, so it shows small beside the title.')
    if converted:
        notes.insert(0, 'Turned into a picture from %s.' % converted)
    if max(src_w, src_h) > 4000:
        notes.append('It was very large (%d x %d); it has been made smaller to load quickly on phones.' % (src_w, src_h))
    im.thumbnail((MAX_W, MAX_H), Image.LANCZOS)            # only ever shrinks
    light = _light(im)
    if light:
        notes.append('It is mostly white, so it is shown on a dark plate to stay visible.')
    out = io.BytesIO()
    im.save(out, 'PNG', optimize=True)
    png = out.getvalue()
    return png, {'w': im.width, 'h': im.height, 'plate': 'dark' if light else 'light', 'notes': notes,
                 'source': os.path.basename(filename or 'logo')[:80], 'from_w': src_w, 'from_h': src_h,
                 'v': hashlib.sha256(png).hexdigest()[:12]}


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _log(what: str) -> None:
    try:
        current_app.logger.warning('logo: %s by %s', what, session.get('username', ''))
    except Exception:
        pass


# ------------------------------------------------------------------------------------------------------ pages
@site_logo_bp.route('/look/logo.png')
def logo_png():
    """Public: the logo in use (or 404)."""
    info = current()
    if not info:
        abort(404)
    if info['choice'] == 'upload':
        path = os.path.join(folder(), 'logo.png')
    else:
        path = os.path.join(current_app.root_path, 'static', 'logos', info['choice'][8:] + '.png')
    resp = send_file(path, mimetype='image/png', max_age=86400 if request.args.get('v') else 60)
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp


@site_logo_bp.route('/manager/logo/preview.png')
def preview_png():
    if session.get('role') != 'admin' or not pending():
        abort(404)
    resp = send_file(os.path.join(folder(), 'pending.png'), mimetype='image/png', max_age=0)
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@site_logo_bp.route('/manager/logo/builtin.png')
def builtin_png():
    name = request.args.get('name', '')
    if name not in BUILTIN:
        abort(404)
    return send_file(os.path.join(current_app.root_path, 'static', 'logos', name + '.png'), mimetype='image/png',
                     max_age=86400)


def _admin_or_back():
    back = redirect(url_for('manager') + '#logoCard')
    if 'logged_in' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can change the website logo.', 'error')
        return back
    return None


@site_logo_bp.route('/manager/logo/<action>', methods=['POST'])
def logo_action(action):
    stop = _admin_or_back()
    if stop:
        return stop
    back = redirect(url_for('manager') + '#logoCard')
    by = session.get('username', '')
    if action == 'upload':
        f = request.files.get('logo')
        data = f.read(MAX_BYTES + 1) if f else b''
        try:
            png, info = process(data, f.filename if f else '')
        except ValueError as e:
            flash('Logo not taken: %s' % e, 'error')
            return back
        ext = os.path.splitext(f.filename or '')[1].lower()[:6] or '.img'
        _write_atomic('original' + ext, data)
        _write_atomic('pending.png', png)
        info.update({'by': by, 'at': _now(), 'original': 'original' + ext})
        _write_atomic('pending.json', json.dumps(info).encode())
        _log('uploaded %s for preview' % info['source'])
        flash('Logo ready to check: see how it looks below, then press "Use this logo".', 'info')
    elif action == 'use':
        p = pending()
        if not p:
            flash('There is no new logo waiting. Upload one first.', 'error')
            return back
        os.replace(os.path.join(folder(), 'pending.png'), os.path.join(folder(), 'logo.png'))
        p.update({'choice': 'upload', 'used_by': by, 'used_at': _now()})
        _write_atomic('logo.json', json.dumps(p).encode())
        try:
            os.remove(os.path.join(folder(), 'pending.json'))
        except OSError:
            pass
        _log('now showing %s' % p.get('source'))
        flash('The logo is now on the website, beside the title.', 'success')
    elif action == 'discard':
        for name in ('pending.png', 'pending.json'):
            try:
                os.remove(os.path.join(folder(), name))
            except OSError:
                pass
        flash('The new logo was not used.', 'info')
    elif action == 'builtin':
        name = request.form.get('name', '')
        if name not in BUILTIN:
            return back
        _write_atomic('logo.json', json.dumps({'choice': 'builtin:' + name, 'v': name + '-1', 'plate': 'none',
                                               'label': BUILTIN[name], 'used_by': by, 'used_at': _now()}).encode())
        _log('now showing the %s icon' % name)
        flash('The website now shows the "%s" icon beside the title.' % BUILTIN[name], 'success')
    elif action == 'org':
        try:
            name = clean_org(request.form.get('org', ''))
        except ValueError as e:
            flash('Group name not changed: %s' % e, 'error')
            return back
        _write_atomic('org.json', json.dumps({'name': name, 'by': by, 'at': _now()}).encode())
        _log('group name set to "%s"' % name)
        flash(('The group name beside the logo is now "%s".' % name) if name else
              'The group name is back to "Communication Center".', 'success')
    elif action == 'remove':
        _write_atomic('logo.json', json.dumps({'choice': '', 'removed_by': by, 'removed_at': _now()}).encode())
        _log('removed')
        flash('The logo is off the website (the uploaded file is kept; upload again to bring one back).', 'info')
    return back


@site_logo_bp.app_template_global('logo_card')
def logo_card():
    if 'logged_in' not in session:
        return ''
    try:
        import station_look
        return Markup(render_template('logo/_card.html', now=current(), p=pending(), builtin=BUILTIN,
                                      refused=list(DRAWING_TYPES),
                                      is_admin=session.get('role') == 'admin', title=station_look.title(),
                                      org=org_name(), org_max=ORG_MAX, sharp_h=SHARP_H * 2))
    except Exception:
        current_app.logger.exception('could not draw the logo card')
        return ''
