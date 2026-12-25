"""Bring replies in from a stick into Pat's inbox (R&D, Dec 2026).

The companion to the hand-off that carries messages OUT: a radio operator who collected the replies for a
station (addressed to its call or a tactical) drops the Winlink message files in a folder on an approved
hand-off stick, and when that stick is plugged in here they are added to the station's Pat inbox, where the
Post Office and agency mail can read them.

Safety, by rule: this only ADDS files to Pat's inbox.  It never changes, overwrites or deletes anything
already there, and never touches anything on the stick.  A file whose message id is already in the inbox is
left alone, so plugging the same stick in twice brings nothing in twice.  At worst a bad file is skipped; no
existing mail can be harmed.

On the stick:

  KJ6TTN-incoming/<anything>.b2f      one Winlink message each, as Pat and Winlink Express store them
"""

import hashlib
import os
import re

TOP = 'KJ6TTN-incoming'                 # the folder on the stick that holds replies to bring in
MID_RE = re.compile(rb'(?im)^[ \t]*Mid[ \t]*:[ \t]*([A-Za-z0-9]{1,20})[ \t]*\r?$')
MID_OK = re.compile(r'^[A-Za-z0-9]{1,20}$')
MAX_BYTES = 8 * 1024 * 1024             # a single message file is never larger than this
MAX_FILES = 500                         # most brought in from one stick in one pass


def _inbox_dir(pat_data_dir, call=''):
    """Pat's inbox folder (mailbox/<call>/in).  With no call given, use the one call folder Pat already has;
    if there are none or several, do nothing (we must not guess which call to file under)."""
    base = os.path.join(pat_data_dir, 'mailbox')
    if call and MID_OK.match(call.replace('-', '').replace('/', '')):
        return os.path.join(base, call, 'in')
    try:
        calls = [n for n in os.listdir(base) if os.path.isdir(os.path.join(base, n))]
    except OSError:
        return ''
    return os.path.join(base, calls[0], 'in') if len(calls) == 1 else ''


def _mid_of(raw, fallback):
    m = MID_RE.search(raw[:4096])
    mid = m.group(1).decode('ascii') if m else ''
    return mid if MID_OK.match(mid) else (fallback if MID_OK.match(fallback) else '')


def _add_only(dest, raw):
    """Write raw to dest, but only if dest does not already exist.  Returns True if it was added.

    Uses a temp file and a hard link so an existing file is never overwritten (os.link fails if the
    destination exists); the temp file is always removed.
    """
    folder = os.path.dirname(dest)
    tmp = os.path.join(folder, '.%s.part' % hashlib.sha1(dest.encode('utf-8')).hexdigest()[:10])
    try:
        with open(tmp, 'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, dest)           # fails with FileExistsError if it is already there: never overwrite
            return True
        except FileExistsError:
            return False
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def import_stick(mount, pat_data_dir, call=''):
    """Add new reply files from <mount>/KJ6TTN-incoming into Pat's inbox.

    Returns {'added', 'skipped', 'bad', 'inbox'}.  'skipped' are messages already in the inbox.
    """
    out = {'added': 0, 'skipped': 0, 'bad': 0, 'inbox': ''}
    src = os.path.join(mount, TOP)
    if not pat_data_dir or not os.path.isdir(src):
        return out
    inbox = _inbox_dir(pat_data_dir, call)
    if not inbox:
        return out
    try:
        os.makedirs(inbox, exist_ok=True)
    except OSError:
        return out
    out['inbox'] = inbox
    try:
        names = sorted(n for n in os.listdir(src) if n.lower().endswith('.b2f'))
    except OSError:
        return out
    for name in names[:MAX_FILES]:
        path = os.path.join(src, name)
        try:
            with open(path, 'rb') as f:
                raw = f.read(MAX_BYTES + 1)
        except OSError:
            out['bad'] += 1
            continue
        if not raw or len(raw) > MAX_BYTES:
            out['bad'] += 1
            continue
        mid = _mid_of(raw, os.path.splitext(name)[0])
        if not mid:
            out['bad'] += 1
            continue
        dest = os.path.join(inbox, mid + '.b2f')
        if os.path.exists(dest):
            out['skipped'] += 1
            continue
        try:
            added = _add_only(dest, raw)
        except OSError:
            out['bad'] += 1
            continue
        if added:
            out['added'] += 1
        else:
            out['skipped'] += 1
    return out
