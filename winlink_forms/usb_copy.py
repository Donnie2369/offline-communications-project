"""A copy of every message on a USB stick, on by default (2026-10-25).

Every message this station handles, public welfare messages and served-agency
forms alike, is copied to each approved USB stick that is plugged in, in the
format the forms save them in (the form's own Save data, a .txt that Winlink
Express's Load button reads).  It is a safety copy: messages still go out by
Pat as usual.  (With the USB hand-off switched on, the hand-off sticks are the
delivery; since 2026-10-27 the copy then goes on KEEP sticks, and only sticks
approved before carry/keep rest.)

This module decides WHAT the stick should hold and WHERE on it; the USB helper
(usb_handoff/handoff_helper.py, its own container, no network) does all the
writing, checks every file by reading it back, and checks the whole stick each
time it is plugged in.  Nothing here touches a stick, so a bad or slow stick
can never hold up the server or a sender.

Each message is one item (``<handoff>/copy/items/<id>.json``) with its Save
data, its file name and its place.  ``copy/manifest.json`` lists them all for
the helper.  File names:

    00042 - RRI Welfare Radiogram v. 2.7 - 2026-10-25 17_32Z - Jose Gonzalez.txt
    00043 - ICS 213 v.43.8 - 2026-10-25 17_40Z - Pat Lee (American Red Cross).txt

Every file ends with who sent it (2026-10-25), so the stick can be searched by name; the
number first and the date folders keep them oldest to newest.

Places (folders on the stick, under KJ6TTN-messages/):

    Waiting to send/<UTC date>/        not gone yet
    Collected/<UTC date>/              collected over Winlink, or downloaded by hand
    Not sent (deleted)/<UTC date>/     deleted or dropped by an operator

The helper starts a new date folder ("2026-10-25 (2)") every 1,000 files, so
a FAT32 stick never runs into its limit of files in one folder.
"""

import glob
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional

from flask import (Blueprint, current_app, flash, redirect, request, session,
                   url_for)

usb_copy_bp = Blueprint('usb_copy', __name__)

PLACES = ('active', 'collected', 'not_sent')


# --- folders and settings ---------------------------------------------------------

def folder(*parts) -> str:
    import handoff_view
    base = handoff_view.folder('copy')
    os.makedirs(os.path.join(base, 'items'), exist_ok=True)
    return os.path.join(base, *parts)


def _read(path: str, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path: str, data) -> None:
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def settings() -> Dict:
    # Always on since 2026-10-29 (note 21): "we always make a copy on the server at a minimum".  An old
    # settings.json that switched it off is ignored.  Old records are cleared by "Clear out old records".
    return {'on': True}


def copy_on() -> bool:
    """On unless an admin switched it off.  2026-10-27 (usbsticks): also while sending by USB stick, onto
    KEEP sticks (the helper leaves carry sticks, and sticks from before carry/keep, out of the copy then)."""
    try:
        return settings()['on']
    except Exception:
        return False


def _handoff_on() -> bool:
    try:
        import handoff_view
        return handoff_view.enabled()
    except Exception:
        return False


# --- items ------------------------------------------------------------------------

def _safe(text: str, most: int = 60) -> str:
    return re.sub(r'[:/\\*?"<>|\x00-\x1f]', '_', ' '.join(str(text or '').split()))[:most].strip(' .')


def _utc(text: str) -> Optional[datetime]:
    t = str(text or '').strip().replace('Z', '+00:00')
    try:
        dt = datetime.fromisoformat(t)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _name(seq, form: str, when: datetime, who: str = '') -> str:
    parts = ['%05d' % int(seq) if seq is not None else 'No number', _safe(form, 50) or 'Form',
             when.strftime('%Y-%m-%d %H_%MZ')]
    if who:
        parts.append(_safe(who, 40))
    return ' - '.join(p for p in parts if p)


def sender_label(who: Dict) -> str:
    """Who filed a served-agency form, for its file name (2026-10-25: every file named by number
    and sender, so the stick can be searched by name).  The agency ID is left out of the name."""
    if who.get('operator'):
        return '%s (operator)' % who['operator']
    name = ' '.join(x for x in (str(who.get('first') or '').strip(), str(who.get('last') or '').strip()) if x)
    if not name:
        return 'unknown sender'
    return '%s (%s)' % (name, who['agency']) if who.get('agency') else name


def _digest(content: str) -> str:
    return hashlib.sha1(content.encode('utf-8')).hexdigest()


META = ('id', 'kind', 'seq', 'name', 'day', 'filed', 'form', 'digest', 'place', 'where', 'src_mtime', 'source')


def _index() -> Dict[str, Dict]:
    """Every message's details (no content), from the manifest: the pass never has to open every item."""
    man = _read(folder('manifest.json'), {}) or {}
    return {i['id']: dict(i) for i in man.get('items') or [] if isinstance(i, dict) and i.get('id')}


def _put_item(item: Dict, index: Dict[str, Dict]) -> bool:
    """Write the item if it is new or changed.  Returns True when written (and updates ``index``)."""
    old = index.get(item['id'])
    if old and old.get('digest') == item['digest'] and old.get('src_mtime') == item.get('src_mtime'):
        return False
    if old:                                   # keep what the pass worked out about it, and its first name
        item['place'], item['where'] = old.get('place', 'active'), old.get('where', '')
        item['name'], item['day'], item['filed'] = old.get('name', item['name']), old.get('day', item['day']), \
            old.get('filed', item['filed'])
    item.setdefault('place', 'active')
    item.setdefault('where', '')
    _write(folder('items', item['id'] + '.json'), item)
    index[item['id']] = {k: item.get(k) for k in META}
    return True


def public_item(name: str) -> Optional[Dict]:
    """The item for a public message record (records folder file name)."""
    import handoff_view
    path = os.path.join(current_app.config['SUBMISSION_RECORDS_FOLDER'], name)
    saved = _read(path)
    if not isinstance(saved, dict) or saved.get('seq') is None:
        return None
    save = handoff_view.radiogram_save_data(saved)
    rec = saved.get('record') or {}
    when = _utc(rec.get('filed_utc') or saved.get('filed_utc')) or datetime.fromtimestamp(os.path.getmtime(path), timezone.utc)
    seq = int(saved['seq'])
    return {'id': 'n%06d' % seq, 'kind': 'public', 'seq': seq, 'source': name,
            'src_mtime': os.path.getmtime(path), 'form': save['templateversion'],
            'name': _name(seq, save['templateversion'], when, rec.get('signature', '')),
            'day': when.strftime('%Y-%m-%d'), 'filed': when.strftime('%Y-%m-%dT%H:%M:%SZ'),
            'content': save['content'], 'digest': _digest(save['content'])}


def agency_item(name: str) -> Optional[Dict]:
    """The item for a served-agency form still in the submissions folder (its Save data, as saved)."""
    import agency_queue
    path = os.path.join(current_app.config['SUBMISSIONS_FOLDER'], name)
    try:
        with open(path, encoding='utf-8') as f:
            content = f.read()
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    log = agency_queue.sub_log(name)
    seq = log.get('seq')
    try:
        answers = json.loads(content)
        form = ' '.join(str(answers.get('Templateversion') or '').split()) if isinstance(answers, dict) else ''
    except ValueError:
        form = ''
    form = form or name.rsplit('-', 5)[0].replace('_', ' ')
    when = datetime.fromtimestamp(mtime, timezone.utc)
    known = _read(folder('agency-index.json'), {}) or {}
    first = known.get(name)           # the first time we saw it: an edit keeps its file name and time
    if first:
        when = _utc(first) or when
    item_id = ('n%06d' % int(seq)) if seq is not None else 'a-%s' % hashlib.sha1(name.encode('utf-8')).hexdigest()[:12]
    return {'id': item_id, 'kind': 'agency', 'seq': seq, 'source': name, 'src_mtime': mtime, 'form': form,
            'name': _name(seq, form, when, sender_label(log.get('sender') or {})), 'day': when.strftime('%Y-%m-%d'),
            'filed': when.strftime('%Y-%m-%dT%H:%M:%SZ'), 'content': content, 'digest': _digest(content)}


def capture_public(name: str) -> None:
    if not settings()['on']:
        return
    item = public_item(name)
    index = _index()
    if item and _put_item(item, index):
        write_manifest(index)


def capture_agency(name: str) -> None:
    if not settings()['on']:
        return
    idx_path = folder('agency-index.json')
    idx = _read(idx_path, {}) or {}
    idx[name] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')   # just saved (a name can come round again)
    _write(idx_path, idx)
    item = agency_item(name)
    index = _index()
    if item and _put_item(item, index):
        write_manifest(index)


# --- the pass -----------------------------------------------------------------------

# 13 Nov 2026: raise this when the way Save data is built changes, so every message is worked out again
# once and sticks get corrected files (format 2: boxes inside HTML comments left out of welfare files;
# format 3: the boxes that carry the message come first).
SAVE_FORMAT = 3


def _mtimes() -> Dict[str, float]:
    seen = _read(folder('seen.json'), {}) or {}
    if seen.get('_format') != SAVE_FORMAT:
        return {}
    return seen


def run_pass() -> Dict:
    """Pick up anything new or changed, work out where each message is now, and update the manifest."""
    if not settings()['on']:
        write_manifest()                 # tells the helper it is off
        return {'on': False}
    import public_intake
    seen = _mtimes()
    new_seen: Dict[str, float] = {'_format': SAVE_FORMAT}
    changed = 0
    index = _index()
    records = current_app.config['SUBMISSION_RECORDS_FOLDER']
    for path in glob.glob(os.path.join(records, public_intake.RECORD_PREFIX + '*.json')):
        name = os.path.basename(path)
        try:
            m = os.path.getmtime(path)
        except OSError:
            continue
        new_seen['p:' + name] = m
        if seen.get('p:' + name) == m:
            continue
        import handoff_view
        try:
            item = public_item(name)
        except handoff_view.FormsMissing:
            # 9 Nov 2026: no forms library yet: said once, and tried again quietly each pass until the forms arrive
            new_seen.pop('p:' + name, None)
            handoff_view.note_forms_missing()
            continue
        except Exception as e:
            current_app.logger.exception('USB copy: message record %s could not be prepared', name)
            _note('message %s could not be prepared for the USB copy: %s' % (name, e))
            continue
        if item and _put_item(item, index):
            changed += 1
    base = current_app.config['SUBMISSIONS_FOLDER']
    try:
        waiting = sorted(n for n in os.listdir(base) if n.endswith('.txt'))
    except OSError:
        waiting = []
    idx = _read(folder('agency-index.json'), {}) or {}
    idx_changed = False
    for name in waiting:
        try:
            m = os.path.getmtime(os.path.join(base, name))
        except OSError:
            continue
        if name not in idx:
            idx[name] = datetime.fromtimestamp(m, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            idx_changed = True
        new_seen['a:' + name] = m
        if seen.get('a:' + name) == m:
            continue
        item = agency_item(name)
        if item and _put_item(item, index):
            changed += 1
    if idx_changed:
        _write(folder('agency-index.json'), idx)
    _write(folder('seen.json'), new_seen)
    moved = _update_places(index)
    write_manifest(index)
    return {'on': True, 'changed': changed, 'moved': moved}


def _update_places(index: Dict[str, Dict]) -> int:
    """Collected / not sent / still waiting, from the numbers check (same rows as the Manager)."""
    import message_numbers
    items = [i for i in index.values() if (i.get('place') or 'active') == 'active']
    if not items:
        return 0
    rows = {}
    seqs = [i['seq'] for i in items if i.get('seq') is not None]
    try:
        rows = message_numbers.states(seqs)
    except Exception:
        current_app.logger.exception('USB copy: could not work out where messages are')
        return 0
    base = current_app.config['SUBMISSIONS_FOLDER']
    moved = 0
    for i in items:
        place, where = 'active', ''
        if i.get('seq') is not None:
            r = rows.get(int(i['seq'])) or {}
            level = r.get('level')
            if level == 'gone':
                place, where = 'collected', r.get('where', '')
            elif level == 'dropped':
                place, where = 'not_sent', r.get('where', '')
        elif i.get('kind') == 'agency' and not os.path.exists(os.path.join(base, i.get('source') or '')):
            place, where = 'collected', 'No longer waiting on the server'
        if place != 'active':
            i.update(place=place, where=where)
            full = _read(folder('items', i['id'] + '.json'))
            if isinstance(full, dict):
                full.update(place=place, where=where)
                _write(folder('items', i['id'] + '.json'), full)
            moved += 1
    return moved


def write_manifest(index: Optional[Dict[str, Dict]] = None) -> None:
    index = _index() if index is None else index
    items = sorted(index.values(), key=lambda i: (i.get('filed') or '', i['id']))
    data = {'on': copy_on(), 'handoff': _handoff_on(), 'items': items, 'times': {}}
    try:                                  # 2026-10-27: filed / left us / sent / confirmed for the keep stick's list
        import usb_sticks
        data['times'] = usb_sticks.manifest_times(items)
    except Exception:
        current_app.logger.exception('could not add the message times for the USB keep stick')
    old = _read(folder('manifest.json'), {}) or {}
    if {k: old.get(k) for k in data} == data:
        return
    data['at'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    _write(folder('manifest.json'), data)
    places = {p: 0 for p in PLACES}
    for i in items:
        places[i.get('place') or 'active'] = places.get(i.get('place') or 'active', 0) + 1
    _write(folder('summary.json'), {'total': len(items), 'places': places, 'at': data['at']})


def _note(detail: str) -> None:
    """A copy problem is not a lost message (the message itself is saved and goes out as usual), so it is
    logged and shown on the card, not on the red "message not saved" banner."""
    try:
        problems = (_read(folder('problems.json'), []) or [])[:19]
        _write(folder('problems.json'), [{'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                                          'text': detail[:300]}] + problems)
    except Exception:
        pass


# --- what the Manager shows ------------------------------------------------------------

def keep_complete(approved) -> bool:
    """A Server Message Backup USB among these approved sticks holds every message.

    9 Dec 2026: handoff_view.status() used to ask status() here, which asks handoff_view.status() again: a loop
    that ran until Python's depth limit (about 7 s on the QTH) before the error was caught quietly.  This
    reads the same two things status() uses (the helper's stick list and the copy summary) and asks nothing back."""
    total = int((_read(folder('summary.json'), {}) or {}).get('total') or 0)
    for k in approved or []:
        if k.get('role') != 'keep':
            continue
        c = k.get('copy') or {}
        if c.get('on_stick', 0) >= total and not c.get('pending'):
            return True
    return False


def status() -> Dict:
    """The copy's state for the card, the System tab and the tests."""
    import handoff_view
    st = handoff_view.status()
    total = int((_read(folder('summary.json'), {}) or {}).get('total') or 0)   # not the whole manifest: it can be big
    sticks = []
    hand = handoff_view.enabled()
    try:
        import usb_sticks
        safety = usb_sticks.safety_map()
    except Exception:
        safety = {}
    for k in st['approved']:
        # 2026-10-28 (one kind of stick): the copy goes to every approved stick while sending by Pat; while
        # sending by stick only to sticks with the safety copy on (and older KEEP sticks).  The helper does the same.
        # 2026-10-29: as the helper does: the Server Message Backup USB (role keep) always, a Message Transfer USB
        # only with its safety copy ticked, in either sending mode; sticks from before roles only while sending by Pat.
        if k.get('role') == 'carry' and not safety.get(k.get('uuid')):
            continue
        if k.get('role') is None and hand:
            continue
        c = k.get('copy') or {}
        check = c.get('check') or {}
        sticks.append(dict(k, copy=c, check=check, on_stick=c.get('on_stick', 0), pending=c.get('pending', 0),
                           complete=(c.get('on_stick', 0) >= total and not c.get('pending'))))
    on = settings()['on']
    active = copy_on()
    level, text = '', ''
    backups = [k for k in sticks if k.get('role') == 'keep']
    if active and total and st['online'] and not backups:
        # 2026-10-29 (note 22): the Server Message Backup USB keeps every message off the server.
        level, text = 'yellow', ('No Server Message Backup USB in: the copy of %d message%s is on this server only. '
                                 'Messages still go out as usual; plug in a stick and choose Server Message Backup USB.'
                                 % (total, '' if total == 1 else 's'))
    elif active and not st['online']:
        level, text = 'yellow', 'The USB helper is not answering, so messages are not being copied to a stick.'
    bad = [k for k in sticks if (k['check'].get('failed') or 0) > 0]
    if active and bad:
        level, text = 'red', 'Copy stick %s: %d file%s could not be written or read back. Try another stick.' % (
            bad[0].get('label') or bad[0].get('number'), bad[0]['check']['failed'], '' if bad[0]['check']['failed'] == 1 else 's')
    return {'on': on, 'active': active, 'handoff': handoff_view.enabled(), 'total': total, 'sticks': sticks,
            'online': st['online'], 'level': level, 'text': text, 'unapproved': [k for k in st['sticks']
            if not k.get('approved') and not k.get('backup')]}


def _login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


def _back():
    return redirect(url_for('manager', tab='general') + '#handoff')


@usb_copy_bp.route('/manager/usbcopy/settings', methods=['POST'])
@_login_required
def save_settings():
    # 2026-10-29 (note 21): the copy is always on; the switch is gone.  An old page posting here changes nothing.
    flash('The copy of every message is always kept on this server.', 'success')
    try:
        run_pass()
    except Exception:
        current_app.logger.exception('USB copy pass failed')
    return redirect(url_for('manager', tab='general') + '#handoff')


@usb_copy_bp.route('/manager/usbcopy/check', methods=['POST'])
@_login_required
def check_now():
    import handoff_view
    uuid = request.form.get('uuid', '')
    if not re.match(r'^[A-Za-z0-9-]{1,64}$', uuid):
        flash('No such stick.', 'error')
        return _back()
    handoff_view._write(handoff_view.folder('requests', '%d-check.json' % int(datetime.now().timestamp() * 1000)),
                        {'action': 'check', 'uuid': uuid, 'by': session.get('username', '')})
    flash('Checking every message on stick %s: each file is read back. This takes a few minutes on a full stick.'
          % uuid, 'info')
    return _back()
