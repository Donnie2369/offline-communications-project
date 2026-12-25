"""The message log laid out as an ICS-309 Communications Log.

An ICS-309 is a table of traffic handled: for each entry a time, who it came
from, who it went to, their message numbers, and a line saying what it was.
The message log already holds all of that, so this module only chooses the
lines for a period and puts each into those columns.

Times are UTC throughout, as they are in the log and on the radiograms.
"""

import csv
import io
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import message_log


PUBLIC_ID = 'PUBLIC'
QUEUE_ID = 'BATCH QUEUE'
INPUT_FORMAT = '%Y-%m-%dT%H:%M'


def _parse_input(value: str) -> Optional[datetime]:
    """Read a date and time typed into the page, as UTC."""
    text = str(value or '').strip()
    for fmt in (INPUT_FORMAT, '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def period(args) -> Tuple[datetime, datetime]:
    """The operational period asked for, or today so far if none was."""
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    start = _parse_input(args.get('start', '')) or now.replace(hour=0, minute=0)
    end = _parse_input(args.get('end', ''))
    if end is None:
        # To the end of the current minute, so a line written a moment ago is in.
        end = now.replace(second=59)
    elif end.second == 0:
        end = end.replace(second=59)
    if end < start:
        start, end = end, start
    return start, end


def _numbers(entry: Dict) -> str:
    return ', '.join(str(s) for s in (entry.get('seqs') or []))


def row_for(entry: Dict, default_station: str) -> Optional[Dict]:
    """Put one log line into ICS-309 columns, or None if it has no place there."""
    event = entry.get('event')
    station = entry.get('station') or default_station or 'STATION'
    seq = entry.get('seq')
    number = '' if seq is None else str(seq)
    batch = entry.get('batch', '')
    row = {
        'time': entry['_when'].strftime('%H:%M'),
        'date': entry['_when'].strftime('%Y-%m-%d'),
        'from_id': station, 'from_msg': '', 'to_id': '', 'to_msg': '',
        'message': '', 'event': event,
    }

    if event == 'filed':
        row.update(from_id=PUBLIC_ID, to_id=station, to_msg=number)
        row['message'] = 'Welfare message from %s for %s%s. Received on the public form.' % (
            entry.get('from_name') or 'a member of the public',
            entry.get('to_name') or 'unknown',
            (', ' + entry['to_place']) if entry.get('to_place') else '')
    elif event == 'pat_posted':
        row.update(from_msg=number, to_id=entry.get('to') or 'WINLINK OUTBOX')
        row['message'] = 'Placed in the Winlink outbox for pickup.'
    elif event == 'pat_failed':
        row.update(from_msg=number, to_id='WINLINK OUTBOX')
        row['message'] = 'NOT placed in the Winlink outbox: Pat did not accept it. Sender asked to retry.'
    elif event == 'queued':
        row.update(from_msg=number, to_id=QUEUE_ID)
        row['message'] = 'Queued for a batch file.'
    elif event == 'held':
        row.update(from_msg=number, to_id=QUEUE_ID)
        row['message'] = 'Held for an operator to check the address.'
    elif event == 'batched':
        row.update(to_id=QUEUE_ID)
        row['message'] = 'Batch file %s built. Messages: %s.' % (batch, _numbers(entry))
    elif event == 'batch_pat_posted':
        row.update(to_id=entry.get('to') or 'WINLINK OUTBOX')
        row['message'] = 'Batch file %s placed in the Winlink outbox for pickup. Messages: %s.' % (
            batch, _numbers(entry))
    elif event == 'picked_up':
        row.update(to_id=entry.get('who') or 'UNKNOWN')
        if batch:
            row['message'] = 'Batch file %s collected over Winlink (Telnet P2P). Messages: %s.' % (
                batch, _numbers(entry))
        else:
            row['from_msg'] = number
            row['message'] = 'Collected over Winlink (Telnet P2P).'
    elif event == 'downloaded':
        row.update(to_id=entry.get('who') or 'UNKNOWN')
        row['message'] = 'Batch file %s downloaded by hand%s. Messages: %s.' % (
            batch, (' (login: %s)' % entry['by']) if entry.get('by') else '', _numbers(entry))
    elif event == 'pat_withdrawn':
        row.update(to_id=entry.get('to') or 'WINLINK OUTBOX')
        row['message'] = ('Winlink copy of batch file %s withdrawn from the outbox after the download, '
                          'so it is not handed over twice.' % batch)
    elif event == 'pat_withdraw_failed':
        row.update(to_id=entry.get('to') or 'WINLINK OUTBOX')
        row['message'] = ('Winlink copy of batch file %s could NOT be withdrawn after the download. '
                          'It may be handed over twice.%s' % (
                              batch, (' ' + entry['detail']) if entry.get('detail') else ''))
    elif event == 'downloaded_again':
        row.update(to_id=entry.get('who') or 'UNKNOWN')
        row['message'] = 'SECOND COPY of batch file %s downloaded%s. Messages: %s.' % (
            batch, (' (login: %s)' % entry['by']) if entry.get('by') else '', _numbers(entry))
    elif event == 'edited':
        row.update(from_msg=number, to_id=station)
        row['message'] = 'Changed by %s before it left (original kept): %s.' % (
            entry.get('by') or 'an operator', message_log.changes_text(entry))
    elif event == 'edit_failed':
        row.update(from_msg=number, to_id=station)
        row['message'] = 'Edit NOT made%s: %s' % ((' to ' + entry['file']) if entry.get('file') else '',
                                                 entry.get('detail') or 'unknown reason')
    elif event == 'agency_edited':
        row.update(to_id=station)
        row['message'] = 'Served-agency form %s (%s) changed by %s before it left (original kept): %s.' % (
            entry.get('file', ''), entry.get('form', ''), entry.get('by') or 'an operator',
            message_log.changes_text(entry))
    elif event == 'dropped':
        row.update(from_msg=number, to_id=QUEUE_ID)
        row['message'] = 'Dropped by %s: will not be sent.' % (entry.get('by') or 'an operator')
    elif event == 'deleted':
        row.update(from_msg=number, to_id=station)
        row['message'] = 'DELETED by %s%s: will not be sent.%s' % (
            entry.get('by') or 'an operator', (' (%s)' % entry['reason']) if entry.get('reason') else '',
            (' Served-agency form %s.' % (entry.get('form') or entry.get('file', ''))) if not number else '')
    elif event == 'agency_collected':
        row.update(to_id=entry.get('who') or 'UNKNOWN')
        row['message'] = 'Served-agency form %s collected over Winlink (Telnet P2P).' % entry.get('file', '')
    elif event == 'agency_saved':
        row.update(from_id=(entry.get('agency') or 'SERVED AGENCY')[:30], to_id=station)
        row['message'] = 'Served-agency form %s (%s) received from %s.%s' % (
            entry.get('form', ''), entry.get('file', ''), entry.get('sender') or 'unknown',
            {'posted': ' Placed in the Winlink outbox.', 'failed': ' NOT taken by Pat.'}.get(entry.get('pat'), ''))
    elif event == 'number_noted':
        row.update(from_msg=number, to_id=station)
        row['message'] = 'Number accounted for by %s: %s' % (entry.get('by') or 'an operator', entry.get('detail') or '')
    elif event == 'usb_sent':        # 2026-10-27: marked on the Manager when the carry stick or slip came back
        row.update(from_id=entry.get('stick') or 'USB STICK', from_msg=number or _numbers(entry),
                   to_id=entry.get('call') or 'RADIO OPERATOR')
        row['message'] = 'Sent by radio by %s from USB stick %s%s (marked by %s). Messages: %s.' % (
            entry.get('call') or 'the radio operator', entry.get('stick', ''),
            (' at %s' % entry['sent']) if entry.get('sent') else '', entry.get('by') or 'an operator',
            _numbers(entry) or number or entry.get('file', ''))
        if entry.get('to') or entry.get('detail'):      # 31 Oct: read back from the operator's own ICS-309
            row['message'] += ' To %s; %s.' % (entry.get('to') or '?', entry.get('detail') or '')
    elif event == 'usb_confirmed':
        row.update(from_msg=number or _numbers(entry), to_id=station)
        row['message'] = 'Delivery confirmed%s (marked by %s). Messages: %s.%s' % (
            (' at %s' % entry['confirmed']) if entry.get('confirmed') else '', entry.get('by') or 'an operator',
            _numbers(entry) or number or entry.get('file', ''), (' ' + entry['detail']) if entry.get('detail') else '')
    elif event == 'usb_copied':
        row.update(to_id=entry.get('stick') or 'USB STICK')
        row['message'] = 'Copied to USB stick %s by %s. Messages: %s.' % (
            entry.get('stick', ''), entry.get('by') or 'an operator', _numbers(entry) or number)
    else:
        return None
    return row


def rows(start: datetime, end: datetime, detail: str, default_station: str) -> List[Dict]:
    """The lines of the log for the period, as ICS-309 rows, oldest first.

    ``detail`` is ``all`` for every step, or ``handoff`` for only the steps
    where a message changed hands.
    """
    out = []
    for entry in message_log.read(since=start, until=end):
        if detail == 'handoff' and entry.get('event') not in message_log.HANDOFF_EVENTS:
            continue
        row = row_for(entry, default_station)
        if row is not None:
            out.append(row)
    return out


def to_csv(header: Dict, log_rows: List[Dict]) -> str:
    """The same log as a spreadsheet file."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator='\r\n')
    writer.writerow(['COMMUNICATIONS LOG (ICS 309)'])
    writer.writerow(['Incident name', header.get('incident', '')])
    writer.writerow(['Operational period (UTC)', '%s to %s' % (header.get('start', ''), header.get('end', ''))])
    writer.writerow(['Radio net name or position', header.get('net', '')])
    writer.writerow(['Radio operator', header.get('operator', '')])
    writer.writerow(['Station', '%s %s' % (header.get('station', ''), header.get('place', ''))])
    if header.get('tactical'):
        writer.writerow(['Tactical call', header['tactical']])
    writer.writerow(['Prepared by', header.get('prepared_by', '')])
    writer.writerow(['Date and time prepared (UTC)', header.get('prepared_at', '')])
    writer.writerow([])
    writer.writerow(['Date', 'Time (UTC)', 'From', 'From msg #', 'To', 'To msg #', 'Message'])
    for row in log_rows:
        writer.writerow([row['date'], row['time'], row['from_id'], row['from_msg'],
                         row['to_id'], row['to_msg'], row['message']])
    return buf.getvalue()


# --- the same log in the real Winlink ICS 309 form (8 Nov 2026) ------------------------------
#
# The owner, 8 Nov: Message history > ICS-309 opens Winlink's own standard "ICS 309" form, filled
# in, instead of our drawn table.  The form is the one in the station's Winlink standard forms
# library (Form-309_Initial.html, shown through its viewer page, as the USB-stick ICS-309 is).
# The form has four columns (time, from, to, subject) and 30 rows a page.

FORM_FILE = 'Form-309_Initial.html'


def form_rows(log_rows: List[Dict]) -> List[Dict]:
    """Our rows in the form's four columns: time, from, to, subject."""
    out = []
    for r in log_rows:
        numbers = []
        if r.get('from_msg'):
            numbers.append('msg ' + r['from_msg'])
        if r.get('to_msg') and r.get('to_msg') != r.get('from_msg'):
            numbers.append('msg ' + r['to_msg'])
        message = r.get('message', '')
        subject = ('%s: %s' % (', '.join(numbers), message)) if numbers else message
        out.append({'time': '%s %sZ' % (r.get('date', ''), r.get('time', '')),
                    'from': r.get('from_id', ''), 'to': r.get('to_id', ''), 'subject': subject})
    return out


def form_period(start: str, end: str) -> str:
    """'2026-11-08 00:00' to '2026-11-08 23:59' -> '11/08 0000-2359' (the form's box holds 15)."""
    if len(start) < 16 or len(end) < 16:
        return ('%s-%s' % (start, end))[:15]
    s_day, e_day = start[5:7] + '/' + start[8:10], end[5:7] + '/' + end[8:10]
    if start[:10] == end[:10]:
        return '%s %s%s-%s%s' % (s_day, start[11:13], start[14:16], end[11:13], end[14:16])
    return '%s-%s' % (s_day, e_day)


def form_header(header: Dict) -> Dict:
    """Our page's heading in the form's boxes (see stick_files.form309_fields)."""
    return {'task': '', 'task_name': header.get('incident', ''),
            'prepared': '%sZ' % header.get('prepared_at', ''),
            'period': form_period(header.get('start', ''), header.get('end', '')),
            'operator': header.get('operator', ''), 'station': header.get('station', '')}
