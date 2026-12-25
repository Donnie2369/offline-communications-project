"""The public "Send a Message" form: one form, whichever way a message leaves.

The person filing a welfare message sees the same page and the same
confirmation every time.  What happens to the message afterwards is the
operator's choice, made on the manager page and stored by ``manager_settings``:

  ``single``  it is posted to Pat's outbox and goes out by Winlink, one
              message at a time (``direct_rri_welfare``).
  ``batch``   it joins the queue and is packed into BPQ batch files
              (``rri_batch``).
  ``off``     the form is closed and a notice is shown instead.

Either way the same checks apply and the message gets its number from the same
counter, so switching modes in the middle of an event neither changes what the
public is asked for nor reissues a message number.

Every message filed here leaves a record in the submissions folder, which is
what the manager page and the Submissions list read.
"""

import json
import os
from datetime import datetime
from typing import Dict, List, Optional

from flask import Blueprint, current_app, g, render_template, request, session

import device_info
import kit_kind  # 31 Oct 2026: forms offered (WELFARE_FORMS)
import direct_rri_welfare as pat_route
import manager_settings
import message_log
import rri_batch


public_intake_bp = Blueprint('public_intake', __name__)

RECORD_PREFIX = 'public-message-'

STATUS_LABELS = {
    'sent': 'Posted to Pat outbox',
    'queued': 'Queued for batch',
    'held': 'Held for address check',
    'failed': 'Not sent (Pat error)',
}


# --- message numbers -------------------------------------------------------

def _merge_legacy_counter() -> None:
    """Start message numbers above where the old single-message form left off.

    That form kept its own counter in the records folder.  Reading one small
    file per message is cheap, and once the shared counter has passed it this
    does nothing.
    """
    legacy = os.path.join(current_app.config['SUBMISSION_RECORDS_FOLDER'], 'rri_seq_num.txt')
    try:
        with open(legacy, 'r') as f:
            next_number = int(f.read().strip())
    except (FileNotFoundError, ValueError, OSError):
        return
    rri_batch.raise_seq_floor(next_number)


# --- records ---------------------------------------------------------------

def _save_record(record: Dict, form: Dict[str, str], mode: str, status: str,
                 detail: str = '', to_addr: str = '', subject: str = '') -> Optional[str]:
    """Write what was filed and what became of it. Returns the file name."""
    folder = current_app.config['SUBMISSION_RECORDS_FOLDER']
    now = datetime.now()
    name = '%s%s-%05d.json' % (RECORD_PREFIX, now.strftime('%Y%m%d_%H%M%S'), record['seq'])
    data = {
        'form_name': 'Public welfare message',
        'timestamp': now.isoformat(),
        'filed_utc': record.get('filed_utc', ''),
        'seq': record['seq'],
        'delivery': {
            'mode': mode,
            'status': status,
            'detail': detail,
            'to': to_addr,
            'subject': subject,
        },
        'form_data': {k: v for k, v in form.items()},
        # The device and network it came from (2026-10-19); kept here, never sent.
        'submitted_from': getattr(g, 'public_device', None) or {},
        # The whole message as filed (preamble, routing, text), so it can be
        # shown in the real radiogram form and downloaded again later.
        'record': record,
    }
    try:
        os.makedirs(folder, exist_ok=True)
        record_path = os.path.join(folder, name)
        with open(record_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        # 2026-12-22 (security): an evacuee record is owner-only (names, address, message text).
        try:
            import records_perms
            records_perms.lock_file(record_path)
        except Exception:
            os.chmod(record_path, 0o600)
    except OSError:
        # The message itself has already been dealt with; a record that cannot
        # be written must not turn that into an error for the sender.
        current_app.logger.exception('could not write the record for message %s', record['seq'])
        _note('public_record', 'the saved copy could not be written; the message itself is safe',
              seq=record['seq'])
        return None
    try:   # 2026-10-25: onto the USB copy stick (the helper writes it; never holds up the sender)
        import usb_copy
        usb_copy.capture_public(name)
    except Exception as e:
        import handoff_view
        if isinstance(e, handoff_view.FormsMissing):     # 9 Nov 2026: one plain line, not a dump per message
            handoff_view.note_forms_missing()
            return name
        current_app.logger.exception('could not put message %s in the USB copy; the next pass does it', record['seq'])
    return name


def recent_messages(limit: int = 10) -> List[Dict]:
    """The latest public messages, newest first, for the manager page."""
    folder = current_app.config['SUBMISSION_RECORDS_FOLDER']
    try:
        names = [n for n in os.listdir(folder)
                 if n.startswith(RECORD_PREFIX) and n.endswith('.json')]
    except OSError:
        return []

    rows = []
    # The file name starts with the time, so name order is filing order.
    for name in sorted(names, reverse=True)[:limit]:
        try:
            with open(os.path.join(folder, name), 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        form = data.get('form_data') or {}
        delivery = data.get('delivery') or {}
        status = delivery.get('status', '')
        rows.append({
            'filename': name,
            # UTC, like the message log; older records only have local time.
            'when': ((data['filed_utc'][:16].replace('T', ' ') + 'Z') if data.get('filed_utc')
                     else (data.get('timestamp') or '')[:16].replace('T', ' ')),
            'seq': data.get('seq'),
            'sender': form.get('signature', ''),
            'to': form.get('name', ''),
            'place': ' '.join(x for x in [form.get('city', ''), form.get('state', '')] if x),
            'mode': manager_settings.PUBLIC_MODE_LABELS.get(delivery.get('mode'), delivery.get('mode', '')),
            'status': status,
            'status_label': STATUS_LABELS.get(status, status),
        })
    return rows


# --- the message log -------------------------------------------------------

def _log(event: str, **fields) -> None:
    """Add a line to the message log.

    The message has been dealt with by the time this is called; a log line
    that cannot be written must not turn that into an error for the sender.
    """
    try:
        message_log.append(event, **fields)
    except Exception as e:
        current_app.logger.exception('could not write %s to the message log', event)
        _note('log', '%s line not written: %s' % (event, e), seq=fields.get('seq'))


# --- the form --------------------------------------------------------------

def _render_form(form_data: Dict, errors: List[str], settings: Dict, status: int = 200):
    try:
        import handoff_view
        no_stick = handoff_view.memory_only()      # 17 Nov 2026: a boot stick with no message stick in
    except Exception:
        no_stick = False
    return render_template('public/send.html', form_data=form_data, errors=errors,
                           settings=settings, no_stick=no_stick, **rri_batch.intake_form_context()), status


def forms_ready() -> bool:
    """The RRI Welfare Radiogram form is in the forms library (needed to write each message to the stick)."""
    try:
        import form_view
        return bool(form_view.find_form(form_view.RADIOGRAM_FORM))
    except Exception:
        current_app.logger.exception('could not check the forms library')
        return False


def _send():
    settings = manager_settings.load()
    mode = settings['public_mode']

    if mode == 'off':
        # 503 on a submission so nothing downstream mistakes it for accepted.
        status = 503 if request.method == 'POST' else 200
        return render_template('public/closed.html', settings=settings), status

    if not rri_batch.origin_place():
        # 2026-10-28 ("This site"): the location is not asked during install; until an admin sets it,
        # the form says so plainly instead of failing on Send.
        status = 503 if request.method == 'POST' else 200
        return render_template('public/closed.html', settings=settings, no_location=True), status

    # 15 Nov 2026 (boot stick test): with the USB hand-off on, each message is written to the stick as a
    # Winlink file built from the RRI Welfare Radiogram form. With no forms library that file can't be made
    # and the message would sit only in memory, so the form is not offered at all until the forms are in.
    import handoff_view
    if mode != 'batch' and handoff_view.enabled() and not forms_ready():
        status = 503 if request.method == 'POST' else 200
        return render_template('public/closed.html', settings=settings, forms_missing=True), status

    if request.method == 'GET':
        return _render_form({}, [], settings)

    form = request.form.to_dict()
    errors, route = rri_batch.intake_validate(form)
    if errors:
        return _render_form(form, errors, settings, 400)

    _merge_legacy_counter()
    record = rri_batch.intake_build_record(form, route)
    seq = record['seq']
    g.public_seq = seq
    station = record['origin']['callsign']
    # Which device and network sent it (2026-10-19): for the operators' log only, never put in the message.
    try:
        g.public_device = device_info.capture(request, os.path.join(manager_settings.data_folder(), 'captive'))
    except Exception:
        g.public_device = {}
    _log('filed', seq=seq, mode=mode, station=station, place=record['origin']['place'],
         precedence=record['precedence'],
         from_name=record['signature'], to_name=record['addressee']['name'],
         to_place=' '.join(x for x in [record['addressee']['city'], route.get('state') or ''] if x),
         to_region=route.get('region') or '',
         from_device=g.public_device)

    # USB hand-off on (2026-10-17): kept for the stick, not sent to Pat.
    # 9 Nov 2026: in Batch mode the message joins the batch queue as usual; each batch file built
    # from it goes on the stick as one file (handoff_view spools it), never to Pat.
    import handoff_view
    if handoff_view.enabled() and mode != 'batch':
        return handoff_view.intake(record, form, settings)

    if mode == 'batch':
        held = not route['routable']
        # Logged once the message is in the queue and before any batch is built
        # from it, so the log reads in the order things happened.
        needs_review = rri_batch.intake_queue(record, after_put=lambda: _log(
            'held' if held else 'queued', seq=seq, station=station,
            detail=(route.get('reason') or '') if held else ''))
        g.public_saved = True
        _save_record(record, form, mode, 'held' if needs_review else 'queued',
                     detail=route.get('reason') or '')
        return render_template('public/sent.html', record=record, settings=settings,
                               needs_review=needs_review)

    ok, detail, fields = pat_route.send_record_to_pat(record)
    if ok:
        g.public_saved = True
    _save_record(record, form, mode, 'sent' if ok else 'failed', detail=detail,
                 to_addr=fields.get('Mailthisto', ''), subject=fields.get('Subjectline', ''))
    if ok:
        # The first line of the radiogram carries the message number, so it is
        # what later ties Pat's record of the pickup back to this message.
        _log('pat_posted', seq=seq, station=station, to=fields.get('Mailthisto', ''),
             subject=fields.get('Subjectline', ''),
             match=(fields.get('MsgToSend', '').splitlines() or [''])[0].strip())
    else:
        _log('pat_failed', seq=seq, station=station, detail=detail[:300])
    if not ok:
        current_app.logger.warning('message %s was not accepted by Pat: %s',
                                   record['seq'], detail)
        # Pat's own error means nothing to the person filing the message, so
        # it goes to the record and the log.  What they typed stays on the page.
        return _render_form(form, [
            'We could not send your message just now. Nothing you typed has been '
            'lost: it is still below. Please try again in a minute, and if it '
            'still does not go, tell the radio operator on duty.'
        ], settings, 502)

    return render_template('public/sent.html', record=record, settings=settings,
                           needs_review=False)


# --- never a bare server error (2026-10-17) ------------------------------------

def _note(kind: str, detail: str, seq=None) -> None:
    try:
        import disk_guard
        disk_guard.note_failure(kind, detail, seq=seq)
    except Exception:
        current_app.logger.exception('could not record a message failure')


@public_intake_bp.route('/send', methods=['GET', 'POST'])
def send():
    """The public form.  Whatever goes wrong, the sender is told plainly.

    If the message was already safe (in the queue, or in Pat's outbox) when
    something later failed, they are told it was received, with its number.
    If it was not, they see "Not accepted, please tell the radio operator",
    with what they typed still on the page, and the Manager shows a red banner.
    """
    # 31 Oct 2026 : a server that offers served agency forms only (setup: forms 2) closes this to visitors.
    if not kit_kind.welfare_forms() and not session.get('logged_in'):
        return render_template('agency/not_offered.html', welfare_off=True,
                               message='Messages to family are not taken at this station. Shelter and agency staff: '
                                       'use Served agency forms.'), 403
    try:
        return _send()
    except Exception as e:
        seq = g.get('public_seq')
        current_app.logger.exception('the public form failed (message number %s)', seq)
        saved = bool(g.get('public_saved'))
        if not saved:
            _note('public', '%s: %s' % (type(e).__name__, e), seq=seq)
        form = request.form.to_dict() if request.method == 'POST' else {}
        try:
            return render_template('public/not_accepted.html', form_data=form, seq=seq, saved=saved,
                                   settings=manager_settings.load()), (200 if saved else 507)
        except Exception:
            current_app.logger.exception('could not show the not-accepted page')
            if saved:
                return ('<h1>Your message has been received</h1><p>Message number %s. Please keep it.</p>'
                        % seq), 200
            return ('<h1>Not accepted</h1><p>Your message could NOT be saved. Please tell the radio operator.'
                    '</p>'), 507
