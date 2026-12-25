"""Pictures and text logs sent with a Get help request (24 Nov 2026).

Field request: "be able to drag and drop files that are safe only ... if there's a file size limit to upload, that
should be indicated."

What is taken: screenshots and photos (PNG, JPG/JPEG, WebP, GIF: its first frame; HEIC/HEIF from iPhones when this
station has the HEIF reader, pillow-heif) and plain text logs (.txt, .log, .csv).  Up to 3 files.

What happens to each one before it leaves the station:
* **Pictures are opened and re-saved** as PNG or JPEG by Pillow, from the picture's pixels only.  That throws away
  anything hidden in the file and the photo's location and camera details (EXIF, GPS): a phone photo can carry the
  shelter's exact location.  A picture is turned upright first (EXIF orientation), its long side made at most
  2000 pixels, and then made smaller (JPEG quality, then size) until it fits in 1.5 MB.  A file that Pillow can't
  open as a picture is refused, whatever its name says ("an SVG called .png" is refused here).
* **Text must be UTF-8 with no NUL bytes**, and gets the same blanking as the station's report (no passwords, keys,
  hashes or join codes; phone numbers and email addresses blanked).  Markup (an HTML or SVG file renamed .txt) is
  refused.  Capped at 1.5 MB.
* Anything else is refused with the reason, naming its extension: drawings that can carry code (SVG, PDF), Office
  files, archives (.zip...), programs and scripts.

The hub checks every file again by its bytes, and serves pictures only as PNG or JPEG and text only as plain text.
"""

import hashlib
import io
import os
import re
from typing import Dict, Tuple

MAX_FILES = 3
MAX_BYTES = 1500 * 1000            # after shrinking: what the hub keeps in one row
MAX_UPLOAD = 15 * 1000 * 1000      # what a phone photo may be before shrinking
LONG_SIDE = 2000
PICTURES = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.heic', '.heif'}
TEXTS = {'.txt', '.log', '.csv'}
REFUSE_WHY = [
    ({'.svg', '.svgz', '.pdf', '.ai', '.eps', '.ps'}, 'drawing files can carry hidden code; take a screenshot (PNG) instead'),
    ({'.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.odt', '.ods', '.rtf'},
     'Office files can carry code; take a screenshot, or copy the text into the box'),
    ({'.zip', '.7z', '.rar', '.tar', '.gz', '.tgz', '.bz2', '.xz'}, 'archives are not taken; send the files inside one by one'),
    ({'.exe', '.msi', '.bat', '.cmd', '.com', '.scr', '.ps1', '.vbs', '.js', '.jar', '.sh', '.py', '.lnk', '.reg',
      '.html', '.htm', '.php', '.app', '.dmg', '.apk', '.deb'}, 'programs, scripts and web pages are never taken'),
]
ACCEPT_TEXT = 'Screenshots and photos (PNG, JPG, WebP, GIF, iPhone HEIC) or text logs (.txt, .log, .csv)'
LIMIT_TEXT = 'Up to 3 files, 1.5 MB each after we shrink them.'


class Refused(Exception):
    """The file is not taken; str(e) says why, in plain words."""


def _ext(name: str) -> str:
    return os.path.splitext(name or '')[1].lower()


def why_not(name: str) -> str:
    """Why a file of this name is refused before it is even read ('' when the name is fine)."""
    ext = _ext(name)
    if ext in PICTURES or ext in TEXTS:
        return ''
    for exts, why in REFUSE_WHY:
        if ext in exts:
            return '%s files are not taken: %s' % (ext or 'these', why)
    return '%s files are not taken. %s only.' % (ext or 'Files with no extension', ACCEPT_TEXT)


def _safe_stem(name: str, fallback: str) -> str:
    stem = os.path.splitext(os.path.basename(name or ''))[0]
    stem = re.sub(r'[^A-Za-z0-9._-]+', '-', stem).strip('-.')[:40]
    return stem or fallback


def _picture(data: bytes, name: str, idx: int) -> Tuple[str, str, bytes]:
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        import pillow_heif                     # iPhone photos, when the station has the HEIF reader
        pillow_heif.register_heif_opener()
    except Exception:
        pass
    Image.MAX_IMAGE_PIXELS = 80_000_000        # refuse picture bombs (a tiny file that opens to billions of pixels)
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        if _ext(name) in ('.heic', '.heif'):
            raise Refused('this station cannot open iPhone HEIC photos; take a screenshot instead, or set the '
                          'phone to save photos as JPG (Settings > Camera > Formats > Most Compatible)')
        raise Refused("it isn't really a picture, whatever its name says")
    fmt = img.format
    if fmt not in ('PNG', 'JPEG', 'MPO', 'WEBP', 'GIF', 'HEIF'):
        raise Refused('only PNG, JPG, WebP, GIF or HEIC pictures are taken (this one is %s)' % (fmt or 'unknown'))
    if getattr(img, 'n_frames', 1) > 1:
        img.seek(0)                            # a moving GIF or WebP: its first frame
    img = ImageOps.exif_transpose(img)         # upright, before the details are dropped
    has_alpha = img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info)
    img = img.convert('RGBA' if has_alpha else 'RGB')
    img.thumbnail((LONG_SIDE, LONG_SIDE))
    stem = _safe_stem(name, 'picture-%d' % (idx + 1))
    # A screenshot (few colours, sharp text) stays sharp as PNG when it fits; a photo becomes JPEG.
    if fmt == 'PNG' or has_alpha:
        out = io.BytesIO()
        img.save(out, 'PNG', optimize=True)    # new file from pixels only: no text chunks, no EXIF
        if out.tell() <= MAX_BYTES:
            return stem + '.png', 'image/png', out.getvalue()
    rgb = img.convert('RGB')
    for scale in (1.0, 0.8, 0.6, 0.45, 0.3):
        work = rgb if scale == 1.0 else rgb.resize((max(1, int(rgb.width * scale)), max(1, int(rgb.height * scale))))
        for quality in (85, 75, 65, 55, 45):
            out = io.BytesIO()
            work.save(out, 'JPEG', quality=quality, optimize=True)   # no exif= : nothing of the old file goes along
            if out.tell() <= MAX_BYTES:
                return stem + '.jpg', 'image/jpeg', out.getvalue()
    raise Refused('the picture is still too big after shrinking it')


def _text(data: bytes, name: str, idx: int) -> Tuple[str, str, bytes]:
    if b'\x00' in data:
        raise Refused("it isn't plain text (it has binary parts)")
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise Refused("it isn't plain text in UTF-8; open it in Notepad and Save As with UTF-8")
    if re.match(r'\s*<(?:!doctype|html|svg|\?xml|script)', text, re.I):
        raise Refused('it is a web page or drawing, not a text log')
    import help_request
    text = help_request.scrub(text.replace('\r\n', '\n'))
    out = text.encode('utf-8')
    if len(out) > MAX_BYTES:
        out = out[:MAX_BYTES - 200].decode('utf-8', 'ignore').encode('utf-8') + b'\n\n(cut here: the rest was over 1.5 MB)\n'
    return _safe_stem(name, 'log-%d' % (idx + 1)) + '.txt', 'text/plain', out


def clean(data: bytes, name: str, idx: int) -> Dict:
    """One uploaded file, made safe to send: {'name', 'type', 'size', 'sha256', 'data'}; Refused if it isn't taken."""
    why = why_not(name)
    if why:
        raise Refused(why)
    if not data:
        raise Refused('the file is empty')
    if len(data) > MAX_UPLOAD:
        raise Refused('it is over 15 MB; take a screenshot instead')
    if _ext(name) in TEXTS:
        new_name, mime, out = _text(data, name, idx)
    else:
        new_name, mime, out = _picture(data, name, idx)
    return {'name': new_name, 'type': mime, 'size': len(out), 'sha256': hashlib.sha256(out).hexdigest(), 'data': out}
