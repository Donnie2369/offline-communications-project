"""The public Post Office: someone who sent a public message comes back to read a reply (R&D, Dec 2026).

Return mail for the public, the companion to agency_mail.py.  A sender keeps the message number printed
on their receipt.  Here they enter that number and the name they signed the message with; if both match a
public message this station filed, the station shows any replies that came back for it.

Why both the number and the name: message numbers run in order (00001, 00002, ...), so a number on its own
could be guessed on a shared kiosk.  Asking for the signed name as well, which is on the same receipt, keeps
one person from reading another's reply by trying numbers.  It is a courtesy gate for a shared screen, not a
password; mail is still carried in the clear over the radio.

A reply is matched to a sent message when the reply's subject (without "RE:"/"FW:") is the message's subject,
or the message number appears in the reply's subject or text (the welfare radiogram carries the number on its
first line, so a reply that quotes it is found).  Reading is exactly as agency_mail does it: Pat's inbox is
only ever read, never changed, and nothing here can delete a message.
"""

import glob
import json
import os
import re
import unicodedata
from typing import Dict, List, Optional

from flask import (Blueprint, Response, abort, current_app, render_template,
                   request)

import agency_mail                       # shared, read-only inbox reading and the matching patterns
import public_intake                     # RECORD_PREFIX and the public message records

public_mail_bp = Blueprint('public_mail', __name__)

SUFFIXES = ('jr', 'sr', 'ii', 'iii', 'iv')          # left out of a name when there is more to it
MAX_SHOWN = 20                           # most replies shown for one message number


def _records_folder() -> str:
    return current_app.config.get('SUBMISSION_RECORDS_FOLDER') or ''


def _name_ok(entered: str, signature: str) -> bool:
    """The name typed in is the name the message was signed with (25 Dec 2026): first and last name both match, whatever
    is in between, in either order, with no regard to capitals, accents or punctuation.  One name on its own is enough
    only when the message was signed with one (a surname alone would be easy to guess on a shared screen)."""
    a, b = _name_words(entered), _name_words(signature)
    if not a or not b:
        return False
    if len(b) == 1:
        return a == b
    if len(a) == 1:
        return False
    return _ends_in(b, a) or _ends_in(a, b)


def _name_words(name: str) -> List[str]:
    text = unicodedata.normalize('NFKD', name or '')
    text = ''.join(c for c in text if not unicodedata.combining(c)).casefold()
    text = re.sub(r"['’`.]", '', text)                       # O'Brien = OBrien, J. = J
    words = re.findall(r'[^\W_]+', text)
    return [w for w in words if w not in SUFFIXES] or words


def _ends_in(name: List[str], other: List[str]) -> bool:
    """The first and the last word of name are both words of other (two different ones)."""
    rest = list(other)
    for w in (name[0], name[-1]):
        if w not in rest:
            return False
        rest.remove(w)
    return True


def public_message(seq: int) -> Optional[Dict]:
    """The public message filed here with this number: its subject and the name it was signed with."""
    folder = _records_folder()
    if not folder or seq < 0:
        return None
    for path in glob.glob(os.path.join(folder, '%s*-%05d.json' % (public_intake.RECORD_PREFIX, seq))):
        try:
            with open(path, encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if data.get('seq') != seq:
            continue
        form = data.get('form_data') or {}
        record = data.get('record') or {}
        return {'seq': seq,
                'subject': str((data.get('delivery') or {}).get('subject') or ''),
                'signature': str(form.get('signature') or record.get('signature') or '')}
    return None


def replies_for(seq: int, subject: str) -> List[Dict]:
    """Messages in Pat's inbox that answer this sent message: by its subject, or by its number in the text."""
    want = agency_mail._norm(agency_mail.PREFIX.sub('', subject).strip()) if subject else ''
    out = []
    for path in agency_mail.inbox_files():
        msg = agency_mail.read_message(path)
        if not msg:
            continue
        subj = agency_mail._norm(agency_mail.PREFIX.sub('', msg.get('subject') or '').strip())
        by_subject = bool(want) and subj == want
        head = '\n'.join((msg.get('body') or '').split('\n')[:agency_mail.HEAD_LINES])
        text = '%s\n%s' % (msg.get('subject') or '', head)
        by_number = seq in {int(n) for n in agency_mail.NUMBER.findall(text)}
        if by_subject or by_number:
            out.append(msg)
    out.sort(key=lambda m: m.get('at') or '', reverse=True)
    return out[:MAX_SHOWN]


def _looked_up() -> Optional[Dict]:
    """Shared by the lookup page and the attachment link: the number and name from the form, checked.

    Returns {'seq', 'subject'} when the number and name match a message filed here, else None.  The same
    None is returned whether the number is unknown or the name is wrong, so the page never says which
    numbers exist.
    """
    digits = re.sub(r'\D', '', request.form.get('number') or '')
    name = (request.form.get('name') or '').strip()
    if not digits or not name:
        return None
    rec = public_message(int(digits))
    if not rec or not _name_ok(name, rec['signature']):
        return None
    return rec


@public_mail_bp.route('/look/', methods=['GET', 'POST'])
def look():
    if request.method == 'GET':
        return render_template('public/look.html')
    number = (request.form.get('number') or '').strip()
    name = (request.form.get('name') or '').strip()
    if not re.sub(r'\D', '', number) or not name:
        return render_template('public/look.html', number=number, name=name,
                               error='Please type your message number, and your first and last name the way you signed it.')
    rec = _looked_up()
    if not rec:
        # Unknown number or wrong name: the same answer either way.
        return render_template('public/look.html', number=number, name=name, searched=True, items=[])
    items = replies_for(rec['seq'], rec['subject'])
    return render_template('public/look.html', number=number, name=name, searched=True,
                           seq=rec['seq'], items=items)


@public_mail_bp.route('/look/<int:seq>/<mid>/file/<int:n>', methods=['POST'])
def attachment(seq, mid, n):
    if not agency_mail.MID_OK.match(mid or ''):
        abort(404)
    rec = _looked_up()
    if not rec or rec['seq'] != seq:
        abort(404)
    msg = next((m for m in replies_for(seq, rec['subject']) if m['mid'] == mid), None)
    if not msg or not (0 <= n < len(msg['files'])):
        abort(404)
    f = msg['files'][n]
    try:
        with open(msg['path'], 'rb') as fh:
            raw = fh.read(4 * 1024 * 1024)
    except OSError:
        abort(404)
    data = raw[f['start']:f['start'] + f['size']]
    safe = re.sub(r'[^A-Za-z0-9._ -]', '_', f['name'])[:120] or 'attachment'
    return Response(data, mimetype='application/octet-stream',
                    headers={'Content-Disposition': 'attachment; filename="%s"' % safe,
                             'X-Content-Type-Options': 'nosniff'})
