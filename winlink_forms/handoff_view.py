"""USB hand-off, the forms program's side (2026-10-17, to-do item 13; plan in usb-handoff-plan.md).

For servers run by people who are not radio operators.  With the switch on
(Manager, General tab, "USB hand-off"):

  * public welfare messages are NOT sent to Pat.  They are filed, numbered and
    kept, and each is written to an approved USB stick as RRI Welfare
    Radiogram Save data: exactly the boxes the installed form has, in its
    order, so the form's own Load button fills it in Winlink Express;
  * served-agency forms are not posted to Pat either; their saved file (which
    already is the form's Save data) goes on the stick as it is;
  * every file gets a "Send to" address: the radiogram's own, or the one set
    here for that form, or the default (the PinCoACS write-up: the stick goes
    to the radio operator "with the address(es) to send it to").

The copying is done by the usb_handoff helper (usb_handoff/handoff_helper.py),
which checks every file by reading it back.  Only then is a message marked
"copied to USB stick N": a ``usb_copied`` line in the message log, which the
message numbers check, Waiting to Send, Sent Messages and the ICS-309 read.

Control folder: <submissions>/manager/handoff/ (see the helper's docstring).
"""

import fcntl
import glob
import hashlib
import html
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Dict, List, Optional

from flask import (Blueprint, current_app, flash, g, redirect, render_template,
                   request, session, url_for)
from markupsafe import Markup

import message_log

handoff_bp = Blueprint('handoff', __name__)

ADDRESS = re.compile(r'^[A-Za-z0-9@._-]{1,60}$')
HELPER_LATE = 30          # seconds without a status before the helper counts as stopped


# --- folders and settings -------------------------------------------------------------

def folder(*parts) -> str:
    import manager_settings
    base = os.path.join(manager_settings.data_folder(), 'handoff')
    for sub in ('spool', 'done', 'requests', 'processed'):
        os.makedirs(os.path.join(base, sub), exist_ok=True)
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
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def settings() -> Dict:
    s = _read(folder('settings.json'), {}) or {}
    # 30 Oct 2026 : USB-stick-only Pi kit: no Pat there, so messages always leave by USB stick.
    import kit_kind
    if kit_kind.usb_only():
        return {'enabled': True}
    return {'enabled': bool(s.get('enabled'))}   # 2026-10-18: Send to / per-form / contact removed


def enabled() -> bool:
    try:
        return settings()['enabled']
    except Exception:
        current_app.logger.exception('could not read the USB hand-off settings')
        return False


def skip_pat() -> bool:
    """Served-agency forms are not posted to Pat while the hand-off is on (no double send)."""
    return enabled()


def _norm(label: str) -> str:
    return ' '.join(str(label or '').lower().split())


def send_to_for(form_label: str, s: Optional[Dict] = None) -> str:
    """2026-10-18 (usbfields): no station-wide or per-form Send to any more. A served-agency form goes to the
    address its sender put on the form; public radiograms carry their own (Mailthisto)."""
    return ''


@contextmanager
def _lock():
    with open(folder('.lock'), 'a') as f:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


# --- the Save data ------------------------------------------------------------------

_TAG = re.compile(r'<(input|select|textarea)\b([^>]*)>', re.IGNORECASE)
_ATTR = re.compile(r'([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*(?:=\s*("[^"]*"|\'[^\']*\'|[^\s>]+))?')


def _attrs(text: str) -> Dict[str, str]:
    out = {}
    for name, value in _ATTR.findall(text):
        value = value or ''
        if value[:1] in ('"', "'"):
            value = value[1:-1]
        out[name.lower()] = html.unescape(value)
    return out


def form_boxes(page: str) -> List[Dict]:
    """The boxes formDataToObject would read from a form, in page order.

    13 Nov 2026: boxes inside HTML comments (<!-- -->) are not on the page, so they are left
    out.  The RRI Welfare Radiogram form has two (H_Info, tformat); writing them made the
    form's Load stop at H_Info and fill nothing after Precedence (found in a field test).
    """
    page = re.sub(r'<!--.*?-->', '', page, flags=re.S)
    boxes = []
    for m in _TAG.finditer(page):
        tag, a = m.group(1).lower(), _attrs(m.group(2))
        key = a.get('name') or a.get('id')
        kind = (a.get('type') or ('select' if tag == 'select' else 'textarea' if tag == 'textarea' else 'text')).lower()
        if not key or key == 'parseme' or kind in ('button', 'image', 'submit', 'reset'):
            continue
        value = ''
        if tag == 'select':
            end = page.find('</select>', m.end())
            options = re.findall(r'<option\b([^>]*)>(.*?)(?=<option\b|</select>|$)', page[m.end():end if end != -1 else None],
                                 re.IGNORECASE | re.S)
            chosen = [o for o in options if 'selected' in _attrs(o[0])] or options[:1]
            if chosen:
                oa = _attrs(chosen[0][0])
                value = oa['value'] if 'value' in oa else re.sub(r'<[^>]+>', '', chosen[0][1]).strip()
        elif tag == 'textarea':
            end = page.lower().find('</textarea>', m.end())
            value = html.unescape(page[m.end():end]) if end != -1 else ''
        elif kind == 'checkbox':
            value = 1 if 'checked' in a else 0
        elif kind == 'radio':
            value = a.get('value', '') if 'checked' in a else None
        else:
            value = a.get('value', '')
        boxes.append({'key': key, 'kind': kind, 'value': value})
    return boxes


class FormsMissing(RuntimeError):
    """9 Nov 2026 : no RRI Welfare Radiogram form here (no Winlink forms library yet). Said once, plainly."""


_forms_missing_said = {'at': 0.0}


def note_forms_missing() -> None:
    """One plain warning (at most once an hour per worker) instead of an error dump for every message."""
    import time
    if time.time() - _forms_missing_said['at'] < 3600:
        return
    _forms_missing_said['at'] = time.time()
    current_app.logger.warning('No Winlink forms library on this server, so no safety copy of each message is made '
                               '(batch files are not affected). Get the forms on Manager > General > Winlink '
                               'standard forms (needs internet); the copies are made then.')


# 13 Nov 2026: the boxes that carry the message go first in every welfare file.  The form's Load fills
# boxes in file order and stops at the first name its page doesn't have, so if the radio operator's
# Winlink Express has a different forms version, the message itself is already filled in by then.
FIRST_BOXES = ('SeqNum', 'Priority', 'Callsign', 'check', 'place', 'Time1', 'Date', 'To1', 'Address', 'City',
               'State', 'ZIP', 'HPhone', 'Email', 'MessageTXT', 'Sig', 'Opnote1', 'Mailthisto')

FORMS_ZIP_START = 'Winlink Standard Forms '


def forms_zip(version: str) -> str:
    """A zip of the station's whole Winlink forms library, kept for the USB helper to put on sticks.

    The radio operator then has the exact forms that made the files.  Made once per forms version;
    older copies are removed.  Returns the zip's file name ('' when there is no library).
    """
    import zipfile
    root = current_app.config.get('STANDARD_FORMS_PATH') or ''
    if not root or not os.path.isdir(root):
        return ''
    ver = re.sub(r'[^0-9A-Za-z._-]+', '_', version.strip()) or 'unknown version'
    name = '%s%s.zip' % (FORMS_ZIP_START, ver)
    store = folder('forms')
    os.makedirs(store, exist_ok=True)
    dest = os.path.join(store, name)
    if not os.path.exists(dest):
        tmp = dest + '.tmp'
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zf:
            for base, dirs, files in os.walk(root):
                dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
                for fn in sorted(files):
                    if fn.startswith('.'):
                        continue
                    full = os.path.join(base, fn)
                    zf.write(full, os.path.relpath(full, root))
        os.replace(tmp, dest)
    for old in os.listdir(store):
        if old != name and old.startswith(FORMS_ZIP_START):
            try:
                os.remove(os.path.join(store, old))
            except OSError:
                pass
    return name


def radiogram_save_data(saved: Dict) -> Dict:
    """A public message as the RRI Welfare Radiogram form's own Save button would write it.

    Only boxes the installed form has are written, because the form's Load
    stops at the first name it cannot find.  Returns {'content', 'templateversion', 'send_to'}.
    """
    import form_view
    form_rel = form_view.find_form(form_view.RADIOGRAM_FORM)
    if not form_rel:
        raise FormsMissing('the RRI Welfare Radiogram form is not in the forms library')
    page = form_view._read(form_rel)
    fields, _record = form_view.public_fields(saved)
    lower = {str(k).lower(): v for k, v in fields.items()}
    out: Dict = {}
    for box in form_boxes(page):
        key = box['key']
        if box['kind'] == 'radio':
            if key not in out:
                out[key] = ''
            if key.lower() in lower:
                out[key] = lower[key.lower()]
            elif box['value'] is not None:
                out[key] = box['value']
            continue
        if box['kind'] == 'file':
            continue
        if key.lower() in lower and key != 'Templateversion' and box['kind'] != 'checkbox':
            out[key] = '' if lower[key.lower()] is None else str(lower[key.lower()])
        elif '{' in str(box['value']):
            # An Express placeholder ({MsgSender}, {FormFolder}): Express fills it in itself.
            # Left out, so Load keeps Express's own value (the form uses testCall to know it is in Express).
            continue
        else:
            out[key] = box['value']
    out = dict([(k, out[k]) for k in FIRST_BOXES if k in out] + [(k, v) for k, v in out.items() if k not in FIRST_BOXES])
    return {'content': json.dumps(out, indent=2, ensure_ascii=False),
            'templateversion': ' '.join(str(out.get('Templateversion') or 'RRI Welfare Radiogram').split()),
            'send_to': str(fields.get('Mailthisto') or '')}


# --- filing a public message while the hand-off is on -------------------------------

def intake(record: Dict, form: Dict, mode_settings: Dict):
    """Keep a public message for the USB stick instead of sending it to Pat.

    The saved record IS the message here, so failing to write it is an error
    the sender is told about (public_intake shows "Not accepted").
    """
    import public_intake
    seq = record['seq']
    folder_ = current_app.config['SUBMISSION_RECORDS_FOLDER']
    now = datetime.now()
    name = '%s%s-%05d.json' % (public_intake.RECORD_PREFIX, now.strftime('%Y%m%d_%H%M%S'), seq)
    data = {'form_name': 'Public welfare message', 'timestamp': now.isoformat(), 'filed_utc': record.get('filed_utc', ''),
            'seq': seq, 'delivery': {'mode': 'usb', 'status': 'usb_waiting', 'detail': 'waiting for a USB stick'},
            'form_data': dict(form), 'record': record}
    os.makedirs(folder_, exist_ok=True)
    path = os.path.join(folder_, name)
    try:
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + '.tmp', path)
    except OSError:
        try:
            os.remove(path + '.tmp')
        except OSError:
            pass
        raise
    g.public_saved = True
    try:
        message_log.append('handoff_queued', seq=seq, station=record['origin']['callsign'])
    except Exception:
        current_app.logger.exception('could not log message %s for the USB hand-off', seq)
    try:
        process()
    except Exception:
        current_app.logger.exception('USB hand-off pass after filing failed; the next pass does it')
    return render_template('public/sent.html', record=record, settings=mode_settings, needs_review=False)


# --- the pass: spool what is waiting, account for what was written ------------------

def _safe(text: str) -> str:
    return re.sub(r'[:/\\*?"<>|\x00-\x1f]', '_', ' '.join(str(text or '').split()))[:80]


def _stamp(dt: datetime) -> str:
    return dt.strftime('%Y-%m-%d %H_%M')


def waiting_public() -> List[Dict]:
    """Public messages kept for the stick and not yet copied to one."""
    import public_intake
    folder_ = current_app.config['SUBMISSION_RECORDS_FOLDER']
    found = []
    for path in sorted(glob.glob(os.path.join(folder_, public_intake.RECORD_PREFIX + '*.json'))):
        data = _read(path)
        if isinstance(data, dict) and (data.get('delivery') or {}).get('status') == 'usb_waiting':
            data['_file'] = os.path.basename(path)
            found.append(data)
    return found


def waiting_agency() -> List[str]:
    folder_ = current_app.config['SUBMISSIONS_FOLDER']
    try:
        return sorted(n for n in os.listdir(folder_) if n.endswith('.txt'))
    except OSError:
        return []


def _spool_public(s: Dict) -> set:
    ids = set()
    for saved in waiting_public():
        try:
            save = radiogram_save_data(saved)
        except Exception as e:
            current_app.logger.exception('could not build the Save data for message %s', saved.get('seq'))
            _note('public', 'message %s could not be prepared for the USB stick: %s' % (saved.get('seq'), e),
                  saved.get('seq'))
            continue
        seq = saved['seq']
        rec = saved.get('record') or {}
        digest = hashlib.sha1(save['content'].encode('utf-8')).hexdigest()[:10]
        item_id = 'p-%05d-%s' % (seq, digest)
        ids.add(item_id)
        path = folder('spool', item_id + '.json')
        if os.path.exists(path):
            continue
        filed = (rec.get('filed_utc') or saved.get('filed_utc') or '')[:16].replace('T', ' ').replace(':', '_')
        _write(path, {
            'id': item_id, 'kind': 'public', 'seq': seq, 'source': saved['_file'],
            'name': '%s - No %04d %s - %sZ' % (_safe(save['templateversion']), seq, _safe(rec.get('signature', '')), filed),
            'content': save['content'], 'form': save['templateversion'],
            'number': seq, 'sender': ' '.join(str(rec.get('signature', '')).split())[:60],   # 2026-10-27: slip and ICS-309
            'send_to': save['send_to'] or send_to_for(save['templateversion'], s),
            'what': 'for %s' % ((rec.get('addressee') or {}).get('name', '')),
            'queued': rec.get('filed_utc') or saved.get('filed_utc') or ''})
    return ids


def _spool_agency(s: Dict) -> set:
    ids = set()
    base = current_app.config['SUBMISSIONS_FOLDER']
    for name in waiting_agency():
        path = os.path.join(base, name)
        try:
            with open(path, encoding='utf-8') as f:
                content = f.read()
            st = os.stat(path)
        except OSError:
            continue
        try:
            answers = json.loads(content)
            label = ' '.join(str(answers.get('Templateversion') or '').split()) if isinstance(answers, dict) else ''
        except ValueError:
            label = ''
        label = label or name.rsplit('-', 5)[0]
        digest = hashlib.sha1((name + '\0' + content).encode('utf-8')).hexdigest()[:12]
        item_id = 'a-%s' % digest
        ids.add(item_id)
        spath = folder('spool', item_id + '.json')
        if os.path.exists(spath):
            continue
        when = datetime.fromtimestamp(st.st_mtime, timezone.utc)
        number, sender = None, ''
        try:                      # 2026-10-27: its message number and sender, for the slip and the ICS-309
            import agency_queue
            import usb_copy
            log = agency_queue.sub_log(name)
            number, sender = log.get('seq'), usb_copy.sender_label(log.get('sender') or {})
        except Exception:
            current_app.logger.exception('could not read the number of %s for the USB stick', name)
        _write(spath, {
            'id': item_id, 'kind': 'agency', 'seq': None, 'source': name, 'number': number, 'sender': sender,
            'name': '%s - %sZ' % (_safe(label), _stamp(when)), 'content': content, 'form': label,
            'send_to': _form_to(content) or send_to_for(label, s), 'what': name,
            'queued': when.replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')})
    return ids


BATCH_SEND_TO = 'RRI HUB'      # the ham picks the hub or tactical address (comm plan, or Steve's loader)


def built_batches() -> List[Dict]:
    """9 Nov 2026 : batch files built here and still in the batch outbox (not yet on a stick, downloaded or
    collected). Only those the message log saw being built, as for Pat: older files lying in the folder
    are left alone."""
    import rri_batch
    built = {e.get('batch_id') for e in message_log.read() if e.get('event') == 'batched'}
    return [m for m in rri_batch.outbox_batches() if m.get('batch_id') in built]


def _spool_batches(s: Dict) -> set:
    """Each batch file goes on the stick as one file, unchanged, beside the message files. The ham attaches it
    to one Winlink message (README: To, Subject and body to use) or runs it through RRI's Batch Loader."""
    import pat_pickup
    import rri_batch
    ids = set()
    for meta in built_batches():
        batch_id = str(meta.get('batch_id') or '')
        content = rri_batch.read_batch(batch_id)
        if not batch_id or content is None:
            continue
        # CRLF throughout, as for Pat: a batch file is a script of BBS commands.
        content = content.replace('\r\n', '\n').replace('\n', '\r\n')
        digest = hashlib.sha1(content.encode('utf-8')).hexdigest()[:10]
        item_id = re.sub(r'[^A-Za-z0-9_.-]', '_', 'b-%s-%s' % (batch_id, digest))[:80]
        ids.add(item_id)
        path = folder('spool', item_id + '.json')
        if os.path.exists(path):
            continue
        seqs = [m.get('seq') for m in meta.get('messages', []) if m.get('seq') is not None]
        nums = sorted(int(n) for n in seqs if str(n).isdigit())
        filename = str(meta.get('filename') or batch_id + '.txt')
        _write(path, {
            'id': item_id, 'kind': 'batch', 'seq': None, 'batch_id': batch_id, 'source': batch_id,
            'name': filename, 'content': content,
            'form': 'RRI batch file', 'number': nums[0] if nums else None, 'numbers': nums,
            'precedence': pat_pickup._batch_precedence(meta), 'count': len(seqs),
            'subject': pat_pickup.batch_subject(meta), 'body': pat_pickup._batch_body(meta),
            'sender': '%d radiogram%s' % (len(seqs), '' if len(seqs) == 1 else 's'),
            'send_to': BATCH_SEND_TO, 'what': 'batch file %s' % filename,
            'queued': meta.get('built_utc') or ''})
    return ids


def _form_to(content: str) -> str:
    """2026-10-28 : a served-agency form's To, read from inside the form, for the stick and its ICS-309."""
    try:
        import stick_files
        return stick_files.form_to(content)
    except Exception:
        return ''


def _account(done: Dict) -> None:
    """A file the helper wrote and checked: mark its message copied to stick N."""
    if done.get('kind') == 'batch':
        # 9 Nov 2026: the batch leaves the batch outbox (so it is not downloaded or handed on twice), and each
        # message in it is marked copied, as a single message on a stick is, with the batch file named.
        import rri_batch
        batch_id = done.get('batch_id') or done.get('source') or ''
        batch = os.path.basename(str(done.get('file') or ''))
        try:
            moved = rri_batch.mark_batch_collected(batch_id, 'copied to USB stick %s' % (done.get('label') or done.get('stick')))
        except Exception:
            current_app.logger.exception('could not take batch %s out of the batch outbox', batch_id)
            moved = True
        if not moved:
            # It had already left the outbox (downloaded by hand in the seconds before the stick was written).
            _note('public', 'Batch file %s is on USB stick %s but had already left the batch outbox (downloaded by '
                  'hand?). Make sure it is sent only once.' % (batch, done.get('label') or done.get('stick')))
        for seq in done.get('numbers') or []:
            message_log.append('usb_copied', seq=seq, stick=done.get('label') or done.get('stick'),
                               file=done.get('file'), batch=batch, batch_id=batch_id,
                               to=done.get('send_to'), by='USB hand-off')
        return
    if done.get('kind') == 'public':
        rpath = os.path.join(current_app.config['SUBMISSION_RECORDS_FOLDER'], done.get('source') or '')
        data = _read(rpath)
        if isinstance(data, dict) and (data.get('delivery') or {}).get('status') == 'usb_waiting':
            data['delivery'] = dict(data['delivery'], status='usb', stick=done.get('stick'), file=done.get('file'),
                                    detail='copied to USB stick %s' % done.get('stick'), at=done.get('at'))
            _write(rpath, data)
        message_log.append('usb_copied', seq=done.get('seq'), stick=done.get('label') or done.get('stick'), file=done.get('file'),
                           to=done.get('send_to'), by='USB hand-off')
    else:
        name = done.get('source') or ''
        base = current_app.config['SUBMISSIONS_FOLDER']
        src = os.path.join(base, name)
        if name and os.path.exists(src):
            with open(src, encoding='utf-8') as f:
                content = f.read()
            record = {'form_name': os.path.splitext(name)[0], 'form_data': {'content': content},
                      'timestamp': datetime.now().isoformat(), 'downloaded_by': 'USB stick %s' % done.get('stick'),
                      'downloaded_login': 'USB stick %s' % done.get('stick'), 'original_filename': name,
                      'usb': {k: done.get(k) for k in ('stick', 'file', 'at', 'send_to')}, 'files': {}}
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            rec = os.path.join(base, '%s_downloaded_%s.json' % (stamp, re.sub(r'[^A-Za-z0-9_.-]', '_', name[:-4])))
            _write(rec, record)
            os.remove(src)
        message_log.append('usb_copied', file=name, form=done.get('form'), stick=done.get('label') or done.get('stick'),
                           to=done.get('send_to'), by='USB hand-off')


def _note(kind, detail, seq=None):
    try:
        import disk_guard
        disk_guard.note_failure(kind, detail, seq=seq)
    except Exception:
        pass


def process() -> None:
    """One pass.  Safe from any worker: only one runs at a time."""
    with _lock() as got:
        if not got:
            return
        s = settings()
        info = {'station': '', 'place': '', 'forms_version': ''}
        try:
            import rri_batch
            info.update(station=rri_batch.station_call(), place=rri_batch.origin_place())
            import sys
            appmod = sys.modules.get('app') or sys.modules.get('__main__')
            info['forms_version'] = appmod._read_standard_forms_version(current_app.config['STANDARD_FORMS_PATH'])
        except Exception:
            pass
        try:                      # 2026-10-27 (usbsticks): names, slip and ICS-309 details for the helper
            import usb_sticks
            info.update(usb_sticks.info_fields())
        except Exception:
            current_app.logger.exception('could not add the stick details for the USB helper')
        try:                      # 13 Nov 2026: the forms library itself goes on the sticks too
            info['forms_zip'] = forms_zip(info.get('forms_version') or '')
        except Exception:
            current_app.logger.exception('could not make the forms library copy for the USB sticks')
        try:                      # 19 Nov 2026: for the sync record the helper writes on boot sticks
            import update_view
            info['program_version'] = update_view.this_version()
        except Exception:
            pass
        if _read(folder('info.json')) != info:
            _write(folder('info.json'), info)
        # What was written: accounted for first, so nothing is spooled twice.
        for path in sorted(glob.glob(folder('done', '*.json'))):
            mark = folder('processed', os.path.basename(path))
            if os.path.exists(mark):
                continue
            done = _read(path)
            if not isinstance(done, dict):
                continue
            try:
                _account(done)
            except Exception as e:
                current_app.logger.exception('could not account for %s', path)
                _note('log', 'USB stick %s: %s could not be recorded (%s)' % (done.get('stick'), done.get('file'), e))
                continue
            open(mark, 'w').close()
        if not s['enabled']:
            return
        keep = _spool_public(s) | _spool_agency(s)
        try:                      # 9 Nov 2026: batch files built here go on the stick as files
            keep |= _spool_batches(s)
        except Exception as e:
            current_app.logger.exception('could not prepare the batch files for the USB stick')
            _note('public', 'batch files could not be prepared for the USB stick: %s' % e)
            keep |= {os.path.basename(p)[:-5] for p in glob.glob(folder('spool', 'b-*.json'))}
        # A message changed since it was spooled: the old version is withdrawn if not yet written.
        for path in glob.glob(folder('spool', '*.json')):
            item_id = os.path.basename(path)[:-5]
            if item_id not in keep and not os.path.exists(folder('done', item_id + '.json')):
                try:
                    os.remove(path)
                except OSError:
                    pass


# --- what the Manager shows ---------------------------------------------------------

def _batches_waiting() -> int:
    """9 Nov 2026 : batch files built and not yet written and checked on a stick (each counts as one file).

    A batch stays in the batch outbox until the next pass accounts for it, so the outbox alone would say
    "writing" for up to a minute after the stick already has it: what counts is whether the helper has
    written its spooled file (a done record), or not spooled it yet."""
    try:
        spool = os.listdir(folder('spool'))
        done = set(os.listdir(folder('done')))
        n = 0
        for meta in built_batches():
            prefix = re.sub(r'[^A-Za-z0-9_.-]', '_', 'b-%s-' % meta.get('batch_id', ''))
            mine = [x for x in spool if x.startswith(prefix)]
            if not mine or not any(x in done for x in mine):
                n += 1
        return n
    except Exception:
        current_app.logger.exception('could not count the batch files waiting for a USB stick')
        return 1          # unknown: never say "OK to pull" on a guess


def _backup_complete(approved) -> bool:
    """A Server Message Backup USB is in and holds every message (so nothing is only on this computer).

    9 Dec 2026: this used to call usb_copy.status(), which calls status() here again: a loop to Python's depth
    limit on every Manager page (about 7 s each time on the QTH, 501 records; pages timed out)."""
    try:
        import usb_copy
        return usb_copy.keep_complete(approved)
    except Exception:
        current_app.logger.exception('could not tell whether the Server Message Backup USB holds every message')
        return False


def status() -> Dict:
    s = settings()
    st = _read(folder('status.json'), {}) or {}
    age = None
    try:
        age = (datetime.now(timezone.utc) - datetime.strptime(st.get('at', ''), '%Y-%m-%dT%H:%M:%SZ')
               .replace(tzinfo=timezone.utc)).total_seconds()
    except ValueError:
        pass
    sticks = st.get('sticks') or []
    approved = [x for x in sticks if x.get('approved') and not x.get('backup')]
    # 22 Nov 2026 (first Mac boot-stick test): only a Message Transfer USB is written to; with just the Server
    # Message Backup USB in, the card said "Writing 1: don't pull" though nothing was being written.
    carry = [x for x in approved if x.get('role') != 'keep']
    waiting = len(waiting_public()) + len(waiting_agency()) + _batches_waiting() if s['enabled'] else 0
    result = _read(folder('approve-result.json'), {}) or {}
    online = age is not None and age < HELPER_LATE
    return {'settings': s, 'online': online, 'sticks': sticks, 'approved': approved, 'carry': carry,
            'backup_safe': _backup_complete(approved),
            'waiting': waiting, 'helper_waiting': st.get('waiting', 0), 'oldest': st.get('oldest', ''),
            'errors': st.get('errors') or [], 'approve_result': result,
            'refused': [r for r in (st.get('refused') or []) if isinstance(r, dict)][:5],   # 24 Nov 2026
            'busy': busy_now(), 'pending': pending(waiting if online else 0, approved),
            'pat_waiting': len(waiting_agency()) + len(waiting_public()) if not s['enabled'] else 0,
            'pat_posted': in_pat_outbox() if not s['enabled'] else 0}


def in_pat_outbox() -> int:
    """Served-agency forms still waiting here that were already posted to Pat's outbox (review 2026-10-28: switching
    to USB stick would send those both ways unless they are deleted in Pat first)."""
    n = 0
    try:
        import agency_queue
        for name in waiting_agency():
            if ((agency_queue.sub_log(name) or {}).get('pat') or {}).get('ok'):
                n += 1
    except Exception:
        current_app.logger.exception('could not count the forms already in Pat\'s outbox')
    return n


def busy_now() -> bool:
    """The helper is writing to a stick right now (busy.json, refreshed for every file)."""
    b = _read(folder('busy.json'), {}) or {}
    try:
        when = datetime.strptime(str(b.get('at', '')), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return abs((datetime.now(timezone.utc) - when).total_seconds()) < 30


def pending(waiting: int = 0, approved=None) -> List[Dict]:
    """What the USB card is waiting for right now, each with how long it usually takes (2026-10-27:
    say how long, so nobody thinks it is frozen).  The card refreshes itself every 10 s while this is not empty."""
    import manager_settings
    out = []
    names = []
    try:
        names = os.listdir(folder('requests'))
    except OSError:
        pass
    if any(n.endswith('-approve.json') for n in names):
        out.append({'text': 'Setting up the stick', 'usual': 'usually a few seconds'})
    if any(n.endswith('-check.json') for n in names):
        out.append({'text': 'Starting the check of every file on the stick', 'usual': 'a few minutes on a full stick'})
    usb = os.path.join(manager_settings.data_folder(), 'usb')
    naming = (_read(folder('status.json'), {}) or {}).get('naming') or []
    if os.path.exists(os.path.join(usb, 'label.json')) or naming:
        out.append({'text': 'Naming the stick: it closes and opens again',
                    'usual': 'usually under 30 seconds; do not pull it'})
    if os.path.exists(os.path.join(usb, 'eject.json')):
        out.append({'text': 'Closing the stick so it can be pulled', 'usual': 'usually a few seconds'})
    if waiting and [k for k in (approved or []) if k.get('role') != 'keep']:
        out.append({'text': 'Writing %d message%s to the stick: do not pull it' % (waiting, '' if waiting == 1 else 's'),
                    'usual': 'about a second each'})
    elif busy_now():
        out.append({'text': 'Writing to the stick: do not pull it', 'usual': 'about a second a message'})
    return out


def memory_only() -> bool:
    """17 Nov 2026 (a field test): a boot stick laptop runs from memory, so messages that are not on a
    Message Transfer USB yet are lost if the laptop restarts or loses power.  True while that is so: on a
    boot stick, hand-off on, and no approved Message Transfer USB in."""
    try:
        import kit_kind
        if not kit_kind.boot_stick() or not enabled():
            return False
        st = status()
        if [k for k in st['approved'] if k.get('role') != 'keep']:
            return False
        # 22 Nov 2026 (review of the 19 Nov QTH run): with the boot stick left in as the backup stick, every message
        # is safe on it, but the public form told people "the message stick is not plugged in".  A complete backup
        # stick counts as safe (as the Turn off card already did).
        try:
            import usb_copy
            if any(k.get('role') == 'keep' and k.get('complete') for k in usb_copy.status().get('sticks', [])):
                return False
        except Exception:
            pass
        return True
    except Exception:
        current_app.logger.exception('could not tell whether a Message Transfer USB is in')
        return False


MEMORY_WORDS = ('On this boot stick laptop they are only in its memory: if it restarts or loses power '
                'before a stick is in, they are lost.')


def banner() -> Optional[str]:
    """The red banner's line about the hand-off, or None."""
    if not enabled():
        return None
    st = status()
    if memory_only() and st['online']:
        if st['waiting']:
            return '%s NOT on any USB stick. Put in an approved Message Transfer USB now. %s' % (
                _waiting_words(st['waiting']), MEMORY_WORDS)
        return ('No Message Transfer USB is in. Put one in before messages are taken: on this boot stick laptop '
                'messages are only in its memory until they are on a stick, and a restart or power cut loses them.')
    if not st['online']:
        return ('USB hand-off is on but its helper is not running: messages are NOT being written to a stick. '
                '(docker compose up -d usb_handoff)')
    if st['waiting'] and not st['carry'] and not st['backup_safe']:
        return '%s NOT on any USB stick. Put in an approved stick.' % _waiting_words(st['waiting'])
    recent = [e for e in st['errors'] if str(e.get('at', '')) >= datetime.now(timezone.utc).strftime('%Y-%m-%dT%H')]
    if recent and st['waiting']:
        return 'USB hand-off: %s (%s not on a stick yet)' % (recent[0].get('text'), _waiting_words(st['waiting']))
    return None


def _waiting_words(total: int) -> str:
    """9 Nov 2026 : '3 messages and 2 batch files' (a batch file holds many messages: say files, not messages)."""
    files = min(_batches_waiting(), total)
    msgs = total - files
    parts = []
    if msgs:
        parts.append('%d message%s' % (msgs, '' if msgs == 1 else 's'))
    if files:
        parts.append('%d batch file%s' % (files, '' if files == 1 else 's'))
    return ' and '.join(parts) or '%d message%s' % (total, '' if total == 1 else 's')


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


def _back_sendby():
    return redirect(url_for('manager', tab='general') + '#sendBy')


def _back_sticks_card():
    return redirect(url_for('manager', tab='general') + '#usbsticks')


@handoff_bp.app_template_global('handoff_card')
def handoff_card():
    try:
        process()
    except Exception:
        current_app.logger.exception('USB hand-off pass failed')
    c = {'on': True, 'active': False, 'level': '', 'text': '', 'online': True, 'sticks': [], 'total': 0, 'unapproved': []}
    try:
        import usb_copy           # 2026-10-25: the copy of every message shares this card
        c = usb_copy.status()
    except Exception:
        current_app.logger.exception('could not read the USB copy status')
    try:
        return Markup(render_template('handoff/_card.html', h=status(), c=c))
    except Exception:
        current_app.logger.exception('could not draw the USB hand-off card')
        return ''


@handoff_bp.app_template_global('usb_copy_card')
def usb_copy_card():
    """"Copy of every message", its own card on General (2026-10-29)."""
    try:
        import usb_copy
        c = usb_copy.status()
        return Markup(render_template('handoff/_copy.html', c=c))
    except Exception:
        current_app.logger.exception('could not draw the copy card')
        return ''


def no_call_sign() -> bool:
    try:
        import rri_batch
        return not rri_batch.has_call_sign()
    except Exception:
        return False


@handoff_bp.app_template_global('sendby_card')
def sendby_card(pat_answering=True):
    """The small "Send messages by" card at the top of General (2026-10-29)."""
    try:
        return Markup(render_template('handoff/_sendby.html', h=status(), pat_answering=pat_answering, no_call=no_call_sign()))
    except Exception:
        current_app.logger.exception('could not draw the Send messages by card')
        return ''


@handoff_bp.app_template_global('handoff_waiting')
def handoff_waiting() -> List[Dict]:
    """Public messages waiting for a stick, as Waiting to Send rows."""
    if not session.get('logged_in'):
        return []
    rows = []
    try:
        import rri_batch
        for saved in waiting_public():
            rec = saved.get('record') or {}
            a = rec.get('addressee') or {}
            when = message_log.parse_time((rec.get('filed_utc') or '').replace('+00:00', 'Z'))
            minutes = rri_batch.minutes_since(when)
            rows.append({'seq': saved.get('seq'), 'from': rec.get('signature', ''), 'to': a.get('name', ''),
                         'place': ' '.join(x for x in [a.get('city', ''), (rec.get('route') or {}).get('state') or ''] if x),
                         'precedence': str(rec.get('precedence') or saved.get('precedence') or '').upper(),
                         'saved': rec.get('filed_utc', ''),
                         'file': saved['_file'], 'wait': {'waited': rri_batch.describe_wait(minutes),
                                                          'level': rri_batch.wait_level(minutes)}})
        import outbox_view                      # highest precedence first, tests last (note 24)
        rows.sort(key=lambda r: outbox_view.send_order(r.get('precedence')))
    except Exception:
        current_app.logger.exception('could not list messages waiting for a USB stick')
    return rows


@handoff_bp.route('/manager/handoff/settings', methods=['POST'])
@_login_required
def save_settings():
    if session.get('role') != 'admin':
        flash('Only an admin can change the USB hand-off.', 'error')
        return _back_sendby()
    s = settings()
    import kit_kind
    if kit_kind.usb_only():
        # 30 Oct 2026 : USB-stick-only Pi kit: there is nothing to choose.
        flash('This kit sends by USB stick only; there is nothing to change.', 'info')
        return _back_sendby()
    want = request.form.get('enabled') == 'on'
    if not want and no_call_sign():
        # 26 Dec 2026 (the owner): a message can't leave by radio without the station's own call sign.
        flash('Not saved: sending by Pat (radio) needs a call sign. Type yours on the Winlink (Pat) card, below, and '
              'press Save there. Then choose Pat (radio) again.', 'error')
        return _back_sendby()
    if want and not s['enabled']:
        # 2026-10-28 : switching to USB stick hands off everything already waiting (15 old test forms
        # on 27 Oct): say how many first, and go ahead only once that is ticked.
        n = len(waiting_agency()) + len(waiting_public())
        if n and request.form.get('ok_waiting') != str(n):
            posted = in_pat_outbox()
            flash('Not switched yet: %d message%s waiting would also be written to the USB stick.%s If that is what you '
                  'want, tick "Yes, these %d go to the stick" and press Save again.' % (
                      n, '' if n == 1 else 's',
                      (' %d of them %s already in Pat\'s outbox: delete %s there first, or %s go both ways (by radio '
                       'and by stick).' % (posted, 'is' if posted == 1 else 'are', 'it' if posted == 1 else 'them',
                                          'it will' if posted == 1 else 'they will')) if posted else '', n),
                  'warning')
            return _back_sendby()
    s['enabled'] = want
    # 2026-10-18 (usbfields): Send to, per-form addresses and contact are no longer set here.
    for k in ('send_to', 'form_send_to', 'contact'):
        s.pop(k, None)
    _write(folder('settings.json'), s)
    message_log_note = 'on' if s['enabled'] else 'off'
    current_app.logger.info('USB hand-off switched %s by %s', message_log_note, session.get('username'))
    flash('Sending messages: %s.' % (
        'set to USB stick: public messages and served-agency forms go to the stick, not to Pat'
        if s['enabled'] else 'set to Pat (radio): messages go out by Winlink as usual'), 'success')
    try:
        process()
    except Exception:
        current_app.logger.exception('USB hand-off pass failed')
    try:
        import usb_copy           # the copy rests while the hand-off is on, and starts again when it is off
        usb_copy.write_manifest()
    except Exception:
        current_app.logger.exception('could not update the USB copy after the hand-off switch')
    return _back_sendby()


@handoff_bp.route('/manager/handoff/approve', methods=['POST'])
@_login_required
def approve():
    uuid = request.form.get('uuid', '')
    if not re.match(r'^[A-Za-z0-9-]{1,64}$', uuid):
        flash('No such stick.', 'error')
        return _back()
    # 2026-10-29 (note 22): two kinds, named plainly: a Message Transfer USB goes to the radio operator
    # ('carry' inside); a Server Message Backup USB stays in the server and keeps every message ('keep' inside).
    role = 'keep' if request.form.get('role') == 'keep' else 'carry'
    take = request.form.get('take') == 'yes'     # a stick from another server, taken over by an admin
    if take and session.get('role') != 'admin':
        flash('Only an admin can take over a stick from another server.', 'error')
        return _back()
    try:                          # 2026-10-30: a stick once "left alone" is used after all
        import usb_sticks
        if uuid in usb_sticks.leave_map():
            usb_sticks.set_leave(uuid, False)
    except Exception:
        current_app.logger.exception('could not clear "left alone" for stick %s', uuid)
    _write(folder('requests', '%d-approve.json' % int(datetime.now().timestamp() * 1000)),
           {'action': 'approve', 'uuid': uuid, 'by': session.get('username', ''), 'role': role, 'take': take})
    try:                          # review 2026-10-28: only the new-stick form sets it, and only an admin
        import usb_sticks
        if request.form.get('safety_choice') == '1' and session.get('role') == 'admin':
            usb_sticks.set_safety(uuid, request.form.get('safety') == 'on')
    except Exception:
        current_app.logger.exception('could not save the safety copy choice for stick %s', uuid)
    flash('Stick %s is being set up as a %s. In a few seconds it gets its name (it closes and opens again for that, '
          'under 30 seconds: do not pull it), and it is used from now on whenever it is plugged in.%s' % (
              uuid, 'Server Message Backup USB' if role == 'keep' else 'Message Transfer USB',
              ' Leave it in: it keeps a copy of every message.' if role == 'keep' else ''), 'success')
    return _back_sticks_card()


@handoff_bp.route('/manager/handoff/eject', methods=['POST'])
@_login_required
def eject():
    """Safely remove: the same host service as the backup drives (kj6ttn-usb-eject)."""
    import manager_settings
    uuid = request.form.get('uuid', '')
    if not re.match(r'^[A-Za-z0-9-]{1,64}$', uuid):
        flash('No such stick.', 'error')
        return _back()
    usb = os.path.join(manager_settings.data_folder(), 'usb')
    os.makedirs(usb, exist_ok=True)
    _write(os.path.join(usb, 'eject.json'), {'target': uuid, 'by': session.get('username', '')})
    flash('Closing stick %s. Wait for "safe to unplug" (a few seconds), then pull it.' % uuid, 'info')
    return _back()


# 2026-10-27 (usbsticks): carry and keep sticks, names, ports, trips, Mark sent (routes on this blueprint).
import usb_sticks  # noqa: E402,F401


# --- Make a PC or Pi install stick (7 Dec 2026) -------------------------------------------------------
# The USB helper copies the Recovery Kit's PC install files onto a spare stick (usb_handoff/install_stick.py),
# names it KJ6TTN, and reads every file back.  For a field build with no internet.

def install_stick_state() -> Dict:
    st = status()
    raw = _read(folder('status.json'), {}) or {}
    ins = raw.get('install') or {}
    spare = []
    for s in raw.get('sticks') or []:
        if not isinstance(s, dict):
            continue
        why = ''
        if s.get('backup'):
            why = 'a backup drive'
        elif s.get('approved') or s.get('foreign'):
            why = 'used for messages'
        elif not s.get('writable'):
            why = 'locked (read-only)'
        spare.append({'uuid': s.get('uuid', ''), 'gb': round((s.get('total') or 0) / 1e9, 1),
                      'free_gb': round((s.get('free') or 0) / 1e9, 1), 'why': why, 'port': s.get('port') or {}})
    res = _read(folder('install-result.json'), {}) or {}
    sources = ins.get('sources') or {'pc': ins.get('source') or {}}
    for k in ('pc', 'pi'):
        sources.setdefault(k, {})
    import upkeep_view
    # 23 Dec 2026: right after "Make the ... install stick" the request waits for the USB helper; count it as busy so
    # the card keeps refreshing instead of being drawn idle until someone reloads the page.
    try:
        import time as _t
        waiting = any(n.endswith('-install-stick.json') and _t.time() - os.path.getmtime(folder('requests', n)) < 120
                      for n in os.listdir(folder('requests')))
    except OSError:
        waiting = False
    return {'online': st.get('online', True), 'sources': sources, 'job': ins.get('job'), 'waiting': waiting,
            'last': ins.get('last') or {}, 'sticks': spare, 'result': res, 'upkeep': upkeep_view.status()}


@handoff_bp.app_template_global('install_stick_card')
def install_stick_card():
    try:
        return Markup(render_template('handoff/_install_stick.html', i=install_stick_state()))
    except Exception:
        current_app.logger.exception('could not draw the install sticks card')
        return ''


def _back_install():
    return redirect(url_for('manager', tab='system') + '#installStickCard')


@handoff_bp.route('/manager/usb/install-stick', methods=['POST'])
@_login_required
def install_stick_start():
    if session.get('role') != 'admin':
        flash('Only an admin can make an install stick.', 'error')
        return _back_install()
    uuid = request.form.get('uuid', '')
    kind = 'pi' if request.form.get('kind') == 'pi' else 'pc'
    if not re.match(r'^[A-Za-z0-9-]{1,64}$', uuid):
        flash('No such stick.', 'error')
        return _back_install()
    _write(folder('requests', '%d-install-stick.json' % int(datetime.now().timestamp() * 1000)),
           {'action': 'install-stick', 'uuid': uuid, 'kind': kind, 'by': session.get('username', '')})
    flash('Starting: the stick is named KJ6TTN first (it closes and opens again, under 30 seconds: do not pull it), '
          'then the files are copied and every one is read back. This card shows how far it has got.', 'info')
    return _back_install()


@handoff_bp.route('/manager/usb/install-files', methods=['POST'])
@_login_required
def install_files_action():
    """13 Dec 2026: the install files are made by the station itself (host/upkeep); Get it now or Stop."""
    import upkeep_view
    if session.get('role') != 'admin':
        flash('Only an admin can do this.', 'error')
        return _back_install()
    if not upkeep_view.installed():
        flash("Not yet: this station's helpers are older than this version. The Updates card says what to do.", 'error')
        return _back_install()
    if request.form.get('do') == 'stop':
        upkeep_view.ask('stop', session.get('username', ''))
        flash('Stopping. What is made so far is kept; it starts again by itself later, or with Get it now.', 'info')
    else:
        upkeep_view.ask('installfiles', session.get('username', ''))
        flash('Making the install files now. It takes %s; this card shows each step. The station keeps working meanwhile.'
              % upkeep_view.status()['takes'], 'info')
    return _back_install()


@handoff_bp.route('/manager/usb/install-stick/stop', methods=['POST'])
@_login_required
def install_stick_stop():
    if session.get('role') != 'admin':
        flash('Only an admin can stop it.', 'error')
        return _back_install()
    _write(folder('requests', '%d-install-stop.json' % int(datetime.now().timestamp() * 1000)), {'action': 'install-stop'})
    flash('Stopping. What is on the stick stays; Start carries on from there.', 'info')
    return _back_install()
