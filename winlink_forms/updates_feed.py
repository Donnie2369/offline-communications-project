"""The Updates feed: short posts for Current Events, written from the Manager.

An operator types an update, optionally with one photo or one PDF, and posts
it.  Each post becomes its own dated Grav page inside the Current Events
folder, which lists its pages newest first, so it appears on the website at
once with no Grav admin login.

The Current Events folder is mounted into this container (``UPDATES_PAGES_DIR``,
default ``/app/grav_updates``).  Only folders this module made are touched:
each has ``updates_feed: true`` in its header and a name starting ``upd-``.
Pages made by hand in Grav are listed by nothing here and never changed.

Pinning.  Current Events orders by date, newest first, and Grav has no way to
put chosen pages first in a newest-first list.  A pinned post therefore
carries a date 100 years ahead in its ``date`` header (the one Grav sorts by);
the real time it was posted is kept in ``updates_posted`` and is what the post
shows.  Unpinning puts the real date back.

Removing a post moves its folder out of the website into
``<submissions>/manager/updates-removed/``, so a mistake can be put back by hand.

Photos are re-encoded here before they are saved: turned the right way up,
shrunk to at most ``PHOTO_MAX_SIDE`` pixels, and saved as JPEG.  Re-encoding
also drops everything else in the file, including the GPS position a phone
writes into its photos.

Who may post: any logged-in operator or admin (2026-10-12).
"""

import io
import json
import os
import re
import secrets
import shutil
from datetime import datetime, timezone
from functools import wraps
from typing import Dict, List, Optional, Tuple

from flask import (Blueprint, current_app, flash, redirect, request, session,
                   url_for)

try:
    from zoneinfo import ZoneInfo
except ImportError:              # pragma: no cover - Python 3.9 has it
    ZoneInfo = None


updates_bp = Blueprint('updates', __name__)

FOLDER_PREFIX = 'upd-'
_FOLDER_RE = re.compile(r'^upd-\d{8}-\d{6}-[0-9a-f]{6}$')
PAGE_NAME = 'default.md'

TEXT_MAX = 4000
PHOTO_MAX_SIDE = 1600
PHOTO_QUALITY = 82
# The copy shown in the post: fits inside this box (width, height), so a photo
# sits beside the text instead of filling the screen.  Tapping it opens the
# full-size copy.  Also much less to download on a busy shelter Wi-Fi.
PHOTO_VIEW_BOX = (640, 480)
PHOTO_MAX_PIXELS = 50_000_000          # refuse anything bigger before decoding it
PDF_MAX_BYTES = 15 * 1024 * 1024
PHOTO_MAX_BYTES = 15 * 1024 * 1024
# Shelter Feed (2026-10-24): up to 4 photos or PDFs in one post.
FILES_MAX = 4
PIN_YEARS = 100

# What Pillow calls each kind of photo it is allowed to open here.  MPO is
# what some cameras write for a .jpg; HEIF is an iPhone's .heic.
PHOTO_TYPES = ('JPEG', 'MPO', 'PNG', 'GIF', 'WEBP', 'HEIF', 'BMP', 'TIFF')
# Said under the upload boxes and in every refusal, so nobody has to guess.
PHOTO_TYPES_LABEL = 'JPEG (.jpg or .jpeg), PNG, HEIC (iPhone), WEBP, GIF, BMP or TIFF'
PDF_TYPES_LABEL = 'PDF only. A Word or other document: save or print it as a PDF first'

try:
    # iPhone photos (.heic).  Optional: without it everything else still works.
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIC_SUPPORTED = True
except Exception:                # pragma: no cover
    HEIC_SUPPORTED = False


# --- settings ----------------------------------------------------------------

def pages_dir() -> str:
    """The Current Events folder as seen from here, or '' if it is not mounted."""
    folder = str(current_app.config.get('UPDATES_PAGES_DIR') or '').strip()
    return folder if folder and os.path.isdir(folder) else ''


def removed_dir() -> str:
    folder = os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'),
                          'manager', 'updates-removed')
    os.makedirs(folder, exist_ok=True)
    return folder


def _zone():
    name = str(current_app.config.get('UPDATES_TIMEZONE') or 'America/Los_Angeles')
    if ZoneInfo is not None:
        try:
            return ZoneInfo(name)
        except Exception:
            current_app.logger.warning('time zone %s not known here; using UTC', name)
    return timezone.utc


def _now_local() -> datetime:
    return datetime.now(timezone.utc).astimezone(_zone()).replace(microsecond=0)


# --- login -------------------------------------------------------------------

def _same_site_request() -> bool:
    """Whether a POST came from a page on this server.

    Browsers say where a form was sent from.  A post or removal must come from
    the Manager itself, not from a page elsewhere that an operator happens to
    have open while logged in.
    """
    source = request.headers.get('Origin') or request.headers.get('Referer') or ''
    if not source:
        # Some privacy settings drop both; the login still applies.
        return True
    host = re.sub(r'^[a-z][a-z0-9+.-]*://', '', source.lower()).split('/', 1)[0]
    return host == (request.host or '').lower()


def login_required(f):
    """Any logged-in operator or admin, from a page on this server."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if request.method == 'POST' and not _same_site_request():
            flash('That request did not come from the Manager, so it was ignored.', 'error')
            return _back()
        return f(*args, **kwargs)
    return wrapper


def _back():
    return redirect(url_for('manager', tab='updates'))


# --- the page file -----------------------------------------------------------
#
# Written and read only by this module, so the header is kept to one value per
# line, each written with json.dumps: a JSON string is valid YAML, so whatever
# an operator types cannot break out of its line.

def _yaml_value(value) -> str:
    # ASCII only: \u escapes, so no character (U+2028, say) can act as a line break.
    return json.dumps(value, ensure_ascii=True)


def _write_page(folder: str, header: Dict, body: str) -> None:
    lines = ['---']
    for key, value in header.items():
        lines.append('%s: %s' % (key, _yaml_value(value)))
    lines += ['---', '', body.rstrip() + '\n']
    path = os.path.join(folder, PAGE_NAME)
    tmp = path + '.tmp-%s' % secrets.token_hex(4)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    _match_owner(tmp, folder)
    os.replace(tmp, path)


def _read_page(folder: str) -> Optional[Dict]:
    """The header of one of our posts, or None if it is not one."""
    try:
        with open(os.path.join(folder, PAGE_NAME), 'r', encoding='utf-8') as f:
            text = f.read()
    except OSError:
        return None
    if not text.startswith('---\n'):
        return None
    head, sep, _body = text[4:].partition('\n---\n')
    if not sep:
        return None
    header = {}
    for line in head.splitlines():
        key, colon, value = line.partition(': ')
        if not colon:
            continue
        try:
            header[key.strip()] = json.loads(value)
        except ValueError:
            header[key.strip()] = value.strip().strip('\'"')
    if header.get('updates_feed') is not True:
        return None
    return header


def _match_owner(path: str, like: str) -> None:
    """Give a new file or folder the owner and group of the Grav folder.

    This container runs as root; Grav runs as its own user.  Without this,
    Grav's admin could show a post but not edit or delete it.
    """
    try:
        st = os.stat(like)
        os.chown(path, st.st_uid, st.st_gid)
        os.chmod(path, 0o2775 if os.path.isdir(path) else 0o664)
    except OSError:
        pass


# --- what an operator typed --------------------------------------------------

def _clean_text(raw: str) -> str:
    """The update's text, safe to put in a Grav page.

    Grav here renders HTML found in a page as HTML, so < > & are written as
    entities: an update shows exactly what was typed, and a stray tag cannot
    change the website.  Lines are kept as lines.
    """
    text = (raw or '').replace('\r\n', '\n').replace('\r', '\n').strip()
    # Control characters have no place in a notice.
    text = ''.join(ch for ch in text if ch in '\n\t' or ord(ch) >= 32)
    text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    # A Markdown link can carry a script; a notice has no use for one.
    text = re.sub(r'(?i)\b(javascript|vbscript|data)\s*:', r'\1&#58;', text)
    # A line on its own of three dashes would read as the end of a header.
    text = re.sub(r'^(\s*)---+\s*$', r'\1&mdash;', text, flags=re.M)
    return text


AGE_SCRIPT = (
    '<script>(function(){if(window.kjAgeOn)return;window.kjAgeOn=1;'
    'function t(){var n=Date.now(),e=document.querySelectorAll(".kj-age");'
    'for(var i=0;i<e.length;i++){var p=Date.parse(e[i].getAttribute("data-t")),m=Math.floor((n-p)/60000),s;'
    'if(isNaN(p)||m<-5){e[i].textContent="";continue}'
    'if(m<1)s="just now";else if(m<60)s=m+(m==1?" minute":" minutes")+" ago";'
    'else if(m<1440){var h=Math.floor(m/60);s=h+(h==1?" hour":" hours")+" ago"}'
    'else{var d=Math.floor(m/1440);s=d==1?"yesterday":d+" days ago"}'
    'e[i].textContent="\u00b7 posted "+s}}'
    'if(document.readyState=="loading")document.addEventListener("DOMContentLoaded",t);else t();'
    'setInterval(t,60000)})();</script>')


def _age_tag(posted: datetime) -> str:
    return '<span class="kj-age" data-t="%s" style="color:#667;font-size:.9em"></span>' % posted.isoformat()


def _markdown_body(text: str, posted: datetime, attachment: Optional[Dict],
                   pinned: bool) -> str:
    stamp = posted.strftime('%d%b%y %H%M').upper()
    lines = []
    # How old the post is, counted on the reader's phone ("posted 2 hours ago"), so people can judge for
    # themselves how fresh it is and nobody has to promise updates (2026-10-25).
    first = '**%s** %s' % (stamp, _age_tag(posted))
    if pinned:
        first = '**Pinned** &middot; ' + first
    paragraphs = [p for p in re.split(r'\n\s*\n', text) if p.strip()]
    if paragraphs:
        # A single line break shows as a line break (Grav here does not do that by itself).
        paragraphs = [p.replace('\n', '  \n') for p in paragraphs]
        lines.append(first + ' ' + paragraphs[0])
        lines += paragraphs[1:]
    else:
        lines.append(first)
    if attachment:
        name = attachment['name']
        if attachment['kind'] == 'photo' and attachment.get('view'):
            # The smaller copy in the post; tapping it opens the full-size one.
            lines.append('[![%s (tap for full size)](%s)](%s)' % (
                attachment.get('label') or 'Photo', attachment['view'], name))
        elif attachment['kind'] == 'photo':
            lines.append('![%s](%s)' % (attachment.get('label') or 'Photo', name))
        elif attachment['kind'] in ('video', 'audio', 'live') and re.match(r'^(vid|aud|live)-[0-9a-f]{12}$',
                                                                           attachment.get('media', '')):
            # Video and live (2026-10-17, media_view.py): played by /info/media/player.html.
            # Viewers are told plainly whether it is live now or recorded earlier.
            src = '/info/media/player.html?id=%s' % attachment['media']
            if attachment['kind'] == 'live' and not attachment.get('ended'):
                lines.append('<strong style="color:#c1121f">&#9679; LIVE now</strong>')
            elif attachment['kind'] == 'live':
                try:
                    when = datetime.fromisoformat(attachment['ended']).strftime('%d %b %Y %H:%M')
                except (TypeError, ValueError):
                    when = ''
                lines.append('**Recorded earlier**%s' % ((' &middot; was live until %s' % when) if when else ''))
            else:
                lines.append('**Recorded earlier**')
            lines.append('<iframe src="%s" title="%s" style="width:100%%;max-width:760px;aspect-ratio:16/9;border:0;'
                         'background:#000" allow="autoplay; fullscreen" allowfullscreen></iframe>'
                         % (src, 'Live video' if attachment['kind'] == 'live' else 'Video'))
            lines.append('[Open the %s on its own page](%s)' % (
                'sound' if attachment['kind'] == 'audio' else 'video', src))
        else:
            lines.append('[%s](%s)' % (attachment.get('label') or name, name))
    lines.append(AGE_SCRIPT)                     # on its own line: the page's markdown leaves a script block alone
    return '\n\n'.join(lines)


def _safe_pdf_name(original: str) -> str:
    """A file name for an uploaded PDF: letters, digits, dash and underscore."""
    stem = os.path.splitext(os.path.basename(original or ''))[0]
    stem = re.sub(r'[^A-Za-z0-9_-]+', '-', stem).strip('-_')[:60]
    return (stem or 'document') + '.pdf'


def _read_upload(storage, limit: int) -> Tuple[bytes, str]:
    """The uploaded file's bytes, or an error if it is too big."""
    data = storage.stream.read(limit + 1)
    if len(data) > limit:
        return b'', 'too big'
    return data, ''


def _prepare_photo(data: bytes) -> Tuple[bytes, str]:
    """A shrunk JPEG of an uploaded photo, or an error in plain words."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return b'', 'Photos cannot be added on this server yet (the image library is missing).'
    Image.MAX_IMAGE_PIXELS = PHOTO_MAX_PIXELS
    try:
        with Image.open(io.BytesIO(data)) as probe:
            kind = probe.format
            width, height = probe.size
        if kind not in PHOTO_TYPES:
            return b'', 'That kind of photo cannot be used. Photos can be %s.' % PHOTO_TYPES_LABEL
        if width * height > PHOTO_MAX_PIXELS:
            return b'', 'That photo is too large to process. Use a smaller one.'
        with Image.open(io.BytesIO(data)) as img:
            img.seek(0)
            img = ImageOps.exif_transpose(img)
            if img.mode in ('RGBA', 'LA', 'P'):
                img = img.convert('RGBA')
                flat = Image.new('RGB', img.size, (255, 255, 255))
                flat.paste(img, mask=img.split()[-1])
                img = flat
            elif img.mode != 'RGB':
                img = img.convert('RGB')
            img.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
            out = io.BytesIO()
            # A fresh image carries no EXIF unless given one: the GPS position goes.
            img.save(out, 'JPEG', quality=PHOTO_QUALITY, optimize=True, progressive=True)
            return out.getvalue(), ''
    except Image.DecompressionBombError:
        return b'', 'That photo is too large to process. Use a smaller one.'
    except Exception:
        current_app.logger.exception('could not read an uploaded photo')
        return b'', 'That file could not be read as a photo. Photos can be %s.' % PHOTO_TYPES_LABEL


def _view_copy(jpeg: bytes) -> bytes:
    """The smaller copy shown in the post, made from the saved full-size JPEG."""
    from PIL import Image
    with Image.open(io.BytesIO(jpeg)) as img:
        img = img.convert('RGB')
        img.thumbnail(PHOTO_VIEW_BOX)
        out = io.BytesIO()
        img.save(out, 'JPEG', quality=PHOTO_QUALITY, optimize=True, progressive=True)
        return out.getvalue()


def _view_name(name: str) -> str:
    return os.path.splitext(name)[0] + '-view.jpg'


def _ensure_view(folder: str, attachment: Dict) -> None:
    """Give a photo its smaller copy if it has none (posts made before 2026-10-13)."""
    if attachment.get('kind') != 'photo':
        return
    if attachment.get('view') and os.path.exists(os.path.join(folder, attachment['view'])):
        return
    full = os.path.join(folder, attachment['name'])
    try:
        with open(full, 'rb') as f:
            data = f.read()
        view = _view_name(attachment['name'])
        _save(folder, view, _view_copy(data))
        attachment['view'] = view
    except Exception:
        current_app.logger.exception('could not make the smaller copy of %s', full)


def _check_pdf(data: bytes) -> str:
    if not data.startswith(b'%PDF-'):
        return 'That file is not a PDF. Documents must be a PDF: save or print a Word or other document as a PDF first.'
    return ''


def _attachment_from_request(folder: str) -> Tuple[Optional[Dict], str]:
    """Save the uploaded photo or PDF into ``folder``.  Returns (attachment, problem)."""
    photo = request.files.get('photo')
    pdf = request.files.get('pdf')
    has_photo = bool(photo and photo.filename)
    has_pdf = bool(pdf and pdf.filename)
    if has_photo and has_pdf:
        return None, 'Add a photo or a PDF, not both.'
    if has_photo:
        data, problem = _read_upload(photo, PHOTO_MAX_BYTES)
        if problem:
            return None, 'That photo is bigger than 15 MB.'
        jpeg, problem = _prepare_photo(data)
        if problem:
            return None, problem
        name = 'photo-%s.jpg' % secrets.token_hex(3)
        _save(folder, name, jpeg)
        view = _view_name(name)
        _save(folder, view, _view_copy(jpeg))
        return {'kind': 'photo', 'name': name, 'view': view, 'label': 'Photo'}, ''
    if has_pdf:
        data, problem = _read_upload(pdf, PDF_MAX_BYTES)
        if problem:
            return None, 'That PDF is bigger than 15 MB.'
        problem = _check_pdf(data)
        if problem:
            return None, problem
        name = _safe_pdf_name(pdf.filename)
        _save(folder, name, data)
        return {'kind': 'pdf', 'name': name, 'label': name}, ''
    return None, ''


def _one_upload(folder: str, storage) -> Tuple[Optional[Dict], str]:
    """Save one uploaded photo or PDF (told apart by its first bytes and name)."""
    data, problem = _read_upload(storage, max(PHOTO_MAX_BYTES, PDF_MAX_BYTES))
    label = os.path.basename(storage.filename or 'file')[:60]
    if problem:
        return None, '%s is bigger than 15 MB.' % label
    if data.startswith(b'%PDF-') or (storage.filename or '').lower().endswith('.pdf'):
        problem = _check_pdf(data)
        if problem:
            return None, problem
        name = _safe_pdf_name(storage.filename)
        if os.path.exists(os.path.join(folder, name)):
            name = '%s-%s.pdf' % (os.path.splitext(name)[0][:54], secrets.token_hex(2))
        _save(folder, name, data)
        return {'kind': 'pdf', 'name': name, 'label': name, 'size': len(data)}, ''
    jpeg, problem = _prepare_photo(data)
    if problem:
        return None, '%s: %s' % (label, problem)
    name = 'photo-%s.jpg' % secrets.token_hex(3)
    _save(folder, name, jpeg)
    view = _view_name(name)
    _save(folder, view, _view_copy(jpeg))
    return {'kind': 'photo', 'name': name, 'view': view, 'label': 'Photo'}, ''


def _uploads_given() -> list:
    """Every file sent with the post: the 'files' box (several at once) plus the older 'photo'/'pdf' boxes."""
    out = [f for f in request.files.getlist('files') if f and f.filename]
    for k in ('photo', 'pdf'):
        f = request.files.get(k)
        if f and f.filename:
            out.append(f)
    return out


def _attachments_from_request(folder: str) -> Tuple[List[Dict], str]:
    """Save up to FILES_MAX uploaded photos/PDFs into ``folder``.  Returns (attachments, problem);
    on a problem nothing new is left behind."""
    given = _uploads_given()
    if len(given) > FILES_MAX:
        return [], 'Up to %d photos or PDFs in one post (%d were chosen).' % (FILES_MAX, len(given))
    saved = []
    for f in given:
        att, problem = _one_upload(folder, f)
        if problem:
            for a in saved:
                for n in (a.get('name'), a.get('view')):
                    if n:
                        try:
                            os.remove(os.path.join(folder, n))
                        except OSError:
                            pass
            return [], problem
        saved.append(att)
    return saved, ''


def attachments_of(header: Dict) -> List[Dict]:
    """A post's files: the list (2026-10-24 on) or the single older one."""
    many = header.get('updates_attachments')
    if isinstance(many, list) and many:
        return [a for a in many if isinstance(a, dict)]
    one = header.get('updates_attachment')
    return [one] if isinstance(one, dict) and one else []


def _save(folder: str, name: str, data: bytes) -> None:
    path = os.path.join(folder, name)
    with open(path, 'wb') as f:
        f.write(data)
    _match_owner(path, folder)


# --- the posts ---------------------------------------------------------------

def _grav_date(when: datetime) -> str:
    return when.strftime('%Y-%m-%d %H:%M')


def _sort_date(posted: datetime, pinned: bool) -> str:
    if pinned:
        try:
            return _grav_date(posted.replace(year=posted.year + PIN_YEARS))
        except ValueError:          # 29 February
            return _grav_date(posted.replace(year=posted.year + PIN_YEARS, day=28))
    return _grav_date(posted)


def _folder(post_id: str) -> str:
    """The folder of one of our posts, or '' if ``post_id`` is not one."""
    root = pages_dir()
    if not root or not _FOLDER_RE.match(post_id or ''):
        return ''
    folder = os.path.join(root, post_id)
    if not os.path.isdir(folder) or _read_page(folder) is None:
        return ''
    return folder


def _render(folder: str, header: Dict) -> None:
    posted = datetime.fromisoformat(header['updates_posted'])
    pinned = bool(header.get('updates_pinned'))
    header['date'] = _sort_date(posted, pinned)
    files = attachments_of(header)
    for a in files:
        _ensure_view(folder, a)
    if files:                       # keep the older single-file key in step with the list
        header['updates_attachment'] = files[0]
    if len(files) > 1:
        body = _markdown_body(header.get('updates_text_html', ''), posted, None, pinned)
        body += '\n\n' + _gallery(files)
    else:
        body = _markdown_body(header.get('updates_text_html', ''), posted, files[0] if files else None, pinned)
    _write_page(folder, header, body)


def _human_size(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ''
    return '%.1f MB' % (n / 1048576.0) if n >= 1048576 else '%d KB' % max(1, n // 1024)


def _gallery(files: List[Dict]) -> str:
    """Several files in one post (2026-10-24): photos as a 2-across grid of squares that open full size
    when tapped (two side by side; three or four as a 2 x 2), then PDFs as a list with their size."""
    from html import escape
    photos = [a for a in files if a.get('kind') == 'photo']
    others = [a for a in files if a.get('kind') != 'photo']
    out = []
    if photos:
        cells = []
        for a in photos:
            src = a.get('view') or a['name']
            cells.append('<a href="%s" title="Tap for full size"><img src="%s" alt="%s" loading="lazy" '
                         'style="width:100%%;aspect-ratio:1/1;object-fit:cover;border-radius:6px;display:block"></a>'
                         % (escape(a['name']), escape(src), escape(a.get('label') or 'Photo')))
        out.append('<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;max-width:760px">'
                   + ''.join(cells) + '</div>')
        out.append('<small>%d photos &middot; tap one for full size</small>' % len(photos))
    for a in others:
        size = _human_size(a.get('size'))
        out.append('&#128196; [%s](%s)%s' % (a.get('label') or a['name'], a['name'], (' (PDF, %s)' % size) if size else ' (PDF)'))
    return '\n\n'.join(out)


def _expires_label(header: Dict) -> str:
    when = _expires_at(header)
    if not when:
        return ''
    now = _now_local()
    clock = when.strftime('%I:%M %p').lstrip('0')
    return ('until ' + clock) if when.date() == now.date() else ('until ' + when.strftime('%a %d %b ') + clock)


def list_posts() -> List[Dict]:
    """Our posts, pinned first, then newest first, for the Manager."""
    root = pages_dir()
    if not root:
        return []
    posts = []
    for name in os.listdir(root):
        if not _FOLDER_RE.match(name):
            continue
        header = _read_page(os.path.join(root, name))
        if header is None:
            continue
        posted = header.get('updates_posted', '')
        files = attachments_of(header)
        attachment = files[0] if files else None
        posts.append({
            'id': name,
            'posted': posted,
            'posted_label': posted[:16].replace('T', ' '),
            'pinned': bool(header.get('updates_pinned')),
            'by': header.get('updates_by', ''),
            'edited': header.get('updates_edited', ''),
            'edited_by': header.get('updates_edited_by', ''),
            'text': header.get('updates_text', ''),
            'attachment': attachment,
            'attachments': files,
            'expires': header.get('updates_expires', ''),
            'expires_input': (header.get('updates_expires') or '')[:16],
            'expires_label': _expires_label(header),
        })
    posts.sort(key=lambda p: (p['pinned'], p['posted'], p['id']), reverse=True)
    return posts


def status() -> Dict:
    return {'connected': bool(pages_dir()), 'folder': current_app.config.get('UPDATES_PAGES_DIR', '')}


@updates_bp.route('/manager/updates/post', methods=['POST'])
@login_required
def post():
    root = pages_dir()
    if not root:
        flash('The website\'s Current Events folder is not connected to this program, so nothing '
              'can be posted from here. See the Updates tab.', 'error')
        return _back()
    raw = request.form.get('text', '')
    if len(raw) > TEXT_MAX:
        flash('The update is too long. Keep it under %d characters.' % TEXT_MAX, 'error')
        return _back()
    text = _clean_text(raw)
    files_given = bool(_uploads_given())
    if not text and not files_given:
        flash('Type an update, or add a photo or PDF.', 'error')
        return _back()
    expires, problem = parse_expires(request.form.get('expires', ''))
    if problem:
        flash(problem + ' Nothing was posted.', 'error')
        return _back()

    posted = _now_local()
    post_id = '%s%s-%s' % (FOLDER_PREFIX, posted.strftime('%Y%m%d-%H%M%S'), secrets.token_hex(3))
    folder = os.path.join(root, post_id)
    os.mkdir(folder)
    _match_owner(folder, root)
    try:
        attachments, problem = _attachments_from_request(folder)
        if problem:
            shutil.rmtree(folder, ignore_errors=True)
            flash(problem + ' Nothing was posted.', 'error')
            return _back()
        attachment = attachments[0] if attachments else None
        header = {
            'title': 'Update %s' % posted.strftime('%d %b %Y %H:%M'),
            'date': '',
            # Stated, so no Grav setting about publish dates can hide a post.
            'published': True,
            'updates_feed': True,
            'updates_posted': posted.isoformat(),
            'updates_pinned': request.form.get('pinned') == '1',
            'updates_by': session.get('username', ''),
            'updates_text': raw.replace('\r\n', '\n').strip(),
            'updates_text_html': text,
            'updates_attachment': attachment,
            'updates_attachments': attachments,
        }
        if expires:
            header['updates_expires'] = expires
        _render(folder, header)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        current_app.logger.exception('could not write an update')
        flash('The update could not be saved. Nothing was posted.', 'error')
        return _back()
    flash('Posted. It is on Current Events now.', 'success')
    return _back()


@updates_bp.route('/manager/updates/<post_id>/edit', methods=['POST'])
@login_required
def edit(post_id):
    folder = _folder(post_id)
    if not folder:
        flash('No such update.', 'error')
        return _back()
    header = _read_page(folder)
    raw = request.form.get('text', '')
    if len(raw) > TEXT_MAX:
        flash('The update is too long. Keep it under %d characters.' % TEXT_MAX, 'error')
        return _back()
    expires, problem = parse_expires(request.form.get('expires', ''))
    if problem:
        flash(problem + ' Nothing was changed.', 'error')
        return _back()
    olds = attachments_of(header)
    attachments, problem = _attachments_from_request(folder)
    if problem:
        flash(problem + ' Nothing was changed.', 'error')
        return _back()
    if attachments or request.form.get('remove_attachment') == '1':
        keep = {n for a in attachments for n in (a.get('name'), a.get('view')) if n}
        for old in olds:
            if old.get('kind') in ('video', 'audio', 'live'):
                continue                      # a video's files belong to the media service, not this folder
            for n in (old.get('name'), old.get('view')):
                if n and os.path.basename(n) == n and n not in keep:
                    try:
                        os.remove(os.path.join(folder, n))
                    except OSError:
                        pass
        header['updates_attachment'] = attachments[0] if attachments else None
        header['updates_attachments'] = attachments
    text = _clean_text(raw)
    if not text and not attachments_of(header):
        flash('An update needs some text, a photo or a PDF. To take it down, use Remove.', 'error')
        return _back()
    header['updates_text'] = raw.replace('\r\n', '\n').strip()
    header['updates_text_html'] = text
    if expires:
        header['updates_expires'] = expires
    else:
        header.pop('updates_expires', None)
    header['updates_edited'] = _now_local().isoformat()
    header['updates_edited_by'] = session.get('username', '')
    _render(folder, header)
    flash('Saved.', 'success')
    return _back()


@updates_bp.route('/manager/updates/<post_id>/pin', methods=['POST'])
@login_required
def pin(post_id):
    folder = _folder(post_id)
    if not folder:
        flash('No such update.', 'error')
        return _back()
    header = _read_page(folder)
    header['updates_pinned'] = request.form.get('pinned') == '1'
    _render(folder, header)
    flash('Pinned to the top of Current Events.' if header['updates_pinned']
          else 'Unpinned. It is back in date order.', 'success')
    return _back()


def _end_its_live(folder: str) -> None:
    """Removing a live's post ends the live too (2026-10-21), so it can't block the next Go live."""
    try:
        att = _read_page(folder).get('updates_attachment') or {}
        if att.get('kind') == 'live' and att.get('media') and not att.get('ended'):
            import media_view
            try:
                who = session.get('username', '')
            except RuntimeError:                 # background pass (an expired post): no one signed in
                who = 'automatic'
            media_view.end_live(att['media'], who, 'its post was removed')
    except Exception:          # noqa: BLE001 - removing the post must never fail because of this
        pass


def parse_expires(raw: str) -> Tuple[Optional[str], str]:
    """The "Show until" box (a local date and time, e.g. 2026-10-25T13:00) as a stored time, or ('', '') if empty.
    Returns (iso, problem)."""
    raw = (raw or '').strip()
    if not raw:
        return '', ''
    try:
        when = datetime.strptime(raw[:16], '%Y-%m-%dT%H:%M')
    except ValueError:
        return None, 'The "Show until" time was not understood.'
    now = _now_local()
    when = when.replace(tzinfo=now.tzinfo)
    if when <= now:
        return None, 'The "Show until" time has already passed.'
    return when.isoformat(), ''


def _expires_at(header: Dict) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(header.get('updates_expires') or '')
    except (TypeError, ValueError):
        return None


def expire_due() -> int:
    """Take down posts whose "Show until" time has passed (called once a minute). Copies are kept."""
    root = pages_dir()
    if not root:
        return 0
    now, done = _now_local(), 0
    for name in os.listdir(root):
        if not _FOLDER_RE.match(name):
            continue
        folder = os.path.join(root, name)
        header = _read_page(folder)
        when = _expires_at(header) if header else None
        if when and when <= now:
            _take_down(name, folder, by='automatic', why='its "Show until" time passed')
            done += 1
    return done


def _take_down(post_id: str, folder: str, by: Optional[str] = None, why: str = '') -> None:
    """Move one post out of the website, keeping a copy on the server."""
    if by is None:
        by = session.get('username', '')
    _end_its_live(folder)
    target = os.path.join(removed_dir(), post_id)
    if os.path.exists(target):
        target += '-' + secrets.token_hex(2)
    shutil.move(folder, target)
    try:
        with open(os.path.join(target, 'removed.json'), 'w', encoding='utf-8') as f:
            json.dump({'removed_at': _now_local().isoformat(), 'removed_by': by, 'why': why}, f)
    except OSError:
        pass


@updates_bp.route('/manager/updates/<post_id>/remove', methods=['POST'])
@login_required
def remove(post_id):
    folder = _folder(post_id)
    if not folder:
        flash('No such update.', 'error')
        return _back()
    _take_down(post_id, folder)
    flash('Removed from Current Events. A copy is kept on the server.', 'success')
    return _back()


def take_down_all(why: str = '') -> int:
    """Every post made from the Manager off the website, a copy of each kept.  How many."""
    n = 0
    for post in list_posts():
        folder = _folder(post['id'])
        if folder:
            _take_down(post['id'], folder, why=why)
            n += 1
    return n


@updates_bp.route('/manager/updates/remove-all', methods=['POST'])
@login_required
def remove_all():
    """Every post made from here, after an "Are you sure?" on the page.

    The page asks first; the form then sends confirm=yes.  Pages made by hand
    in Grav are not ours and are left alone.  Copies are kept on the server.
    """
    if request.form.get('confirm') != 'yes':
        flash('Nothing was removed.', 'info')
        return _back()
    removed = take_down_all()
    flash('Removed %d update(s) from Current Events. Copies are kept on the server.' % removed, 'success')
    return _back()
