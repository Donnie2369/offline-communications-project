"""The message log: one line for everything that happens to a public message.

A welfare message passes through several hands between the person who files it
and the station that puts it on the air.  This is the record of each step: it
was filed, it was queued or placed in the Winlink outbox, it was packed into a
batch file, an operator collected it.  Each line says when, and who.

It is an append-only file in the data folder
(``submissions/manager/message_log.jsonl``), one JSON object per line, so it
survives restarts and rebuilds, can be read with any text tool, and is never
rewritten: a mistake is corrected by a later line, not by editing an earlier
one.  The ICS-309 page and the manager page are both views of this file.

Events:

  ``filed``             a member of the public filed a message
  ``pat_posted``        a single message was placed in Pat's outbox
  ``pat_failed``        Pat would not take a single message
  ``queued``            a message joined the batch queue
  ``held``              a message is held for an operator to check its address
  ``batched``           messages were packed into a batch file
  ``batch_pat_posted``  a batch file was placed in Pat's outbox as an attachment
  ``picked_up``         an operator's Winlink collected it from Pat
  ``downloaded``        an operator downloaded a batch file by hand
  ``pat_withdrawn``     the Winlink copy of a downloaded batch was taken back
                        out of Pat's outbox, so it is not handed over twice
  ``pat_withdraw_failed``  that could not be done; the batch may be in two hands
  ``downloaded_again``  an operator took a second copy of a collected batch
"""

import json
import os
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

try:
    import fcntl
except ImportError:          # Windows, for development only
    fcntl = None

import manager_settings


LOG_NAME = 'message_log.jsonl'

EVENT_LABELS = {
    'filed': 'Filed by the public',
    'pat_posted': 'Placed in Winlink outbox',
    'pat_failed': 'Not accepted by Pat',
    'queued': 'Queued for batch',
    'held': 'Held for address check',
    'batched': 'Packed into batch file',
    'batch_pat_posted': 'Batch file placed in Winlink outbox',
    'picked_up': 'Collected over Winlink',
    'downloaded': 'Batch file downloaded by hand',
    'pat_withdrawn': 'Winlink copy withdrawn',
    'pat_withdraw_failed': 'Winlink copy could not be withdrawn',
    'downloaded_again': 'Second copy of a batch file downloaded',
    'purged': 'Old records cleared out',
    'edited': 'Changed by an operator before it left',
    'edit_failed': 'Edit could not be made',
    'agency_edited': 'Served-agency form changed before it left',
    'dropped': 'Dropped by an operator',
    'usb_copied': 'Copied to a USB stick',
    'usb_sent': 'Sent by radio from a USB stick (marked by an operator)',
    'usb_confirmed': 'Delivery confirmed (marked by an operator)',
    'number_noted': 'Number accounted for by an operator',
    'handoff_queued': 'Kept for the USB hand-off',
    'agency_saved': 'Served-agency form filed',
    'agency_pat_posted': 'Served-agency form placed in Winlink outbox',
    'agency_collected': 'Served-agency form collected over Winlink',
    'agency_withdrawn': 'Winlink copy of a served-agency form withdrawn',
    'deleted': 'Deleted by an operator',
    'copy_downloaded': 'Copy downloaded again by an operator',
    'agency_downloaded': 'Served-agency form downloaded by hand',
    'agency_mail_assigned': 'Incoming mail given to an agency by an operator',
}

# The steps that move a message from one party to another, as against the
# server's own bookkeeping.  The short form of the ICS-309 shows only these.
HANDOFF_EVENTS = ('filed', 'agency_saved', 'agency_collected', 'agency_downloaded', 'deleted', 'edited', 'agency_edited', 'dropped', 'usb_copied', 'usb_sent', 'usb_confirmed', 'number_noted', 'pat_failed', 'held',
                  'picked_up', 'downloaded',
                  'pat_withdraw_failed', 'downloaded_again')


def path() -> str:
    return os.path.join(manager_settings.data_folder(), LOG_NAME)


def utc_now() -> str:
    """The time, to the second, in UTC, as it is written in the log."""
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_time(value: str) -> Optional[datetime]:
    """Read a time from the log, or from Pat's log, as an aware UTC datetime."""
    text = str(value or '').strip()
    if not text:
        return None
    # Pat writes nanoseconds, which fromisoformat on Python 3.9 will not take.
    if text.endswith('Z'):
        text = text[:-1]
    if '.' in text:
        text = text.split('.', 1)[0]
    if '+' in text[10:]:
        text = text[:10] + text[10:].split('+', 1)[0]
    try:
        return datetime.strptime(text[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def append(event: str, at: str = '', **fields) -> Dict:
    """Add one line to the log and return it.

    ``at`` is when the thing happened, which for a pickup read out of Pat's own
    log is earlier than now.  Empty values are left out to keep lines short.
    """
    if event not in EVENT_LABELS:
        raise ValueError('unknown log event: %r' % (event,))
    entry = {'at': at or utc_now(), 'event': event}
    for key, value in fields.items():
        if value is None or value == '' or value == []:
            continue
        entry[key] = value
    line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + '\n'

    # One write of one short line, under a lock, so lines from four workers
    # never interleave.
    with open(path(), 'a', encoding='utf-8') as f:
        if fcntl is not None:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.write(line)
            f.flush()
        finally:
            if fcntl is not None:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    return entry


def read(since: Optional[datetime] = None, until: Optional[datetime] = None) -> List[Dict]:
    """Every line in the period, oldest first.

    Sorted by when each thing happened rather than by when it was written: a
    pickup is logged the next time Pat's log is read, which may be a minute
    after the fact.  A line that cannot be read is skipped, not fatal.
    """
    entries = []
    try:
        with open(path(), 'r', encoding='utf-8') as f:
            for number, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                when = parse_time(entry.get('at', ''))
                if when is None:
                    continue
                if since is not None and when < since:
                    continue
                if until is not None and when > until:
                    continue
                entry['_when'] = when
                entry['_line'] = number
                entries.append(entry)
    except FileNotFoundError:
        return []
    entries.sort(key=lambda e: (e['_when'], e['_line']))
    return entries


def describe(entry: Dict) -> str:
    """One plain sentence for a log line, for the manager page.  Filings also say which device and network
    they came from (2026-10-19)."""
    text = _describe(entry)
    if entry.get('event') in ('filed', 'agency_saved') and entry.get('from_device'):
        import device_info
        dev = device_info.text(entry)
        if dev:
            text += ' \u2014 from ' + dev
    return text


def _describe(entry: Dict) -> str:
    event = entry.get('event')
    seq = entry.get('seq')
    number = ('Message %s' % seq) if seq is not None else ''
    batch = entry.get('batch', '')
    seqs = entry.get('seqs') or []
    numbers = ', '.join(str(s) for s in seqs)

    if event == 'filed':
        text = '%s filed by %s for %s' % (number, entry.get('from_name') or 'the public',
                                         entry.get('to_name') or 'unknown')
        if entry.get('to_place'):
            text += ' (%s)' % entry['to_place']
        return text
    if event == 'pat_posted':
        return '%s placed in the Winlink outbox for %s' % (number, entry.get('to') or 'pickup')
    if event == 'pat_failed':
        why = ' '.join(str(entry.get('detail') or '').split())[:160]      # 26 Dec 2026: Pat's own reason too
        return '%s was not accepted by Pat%s' % (number, (': ' + why) if why else '')
    if event == 'queued':
        return '%s queued for a batch file' % number
    if event == 'held':
        return '%s held for an operator to check the address' % number
    if event == 'batched':
        return 'Batch file %s built with %s message(s): %s' % (batch, len(seqs), numbers)
    if event == 'batch_pat_posted':
        return 'Batch file %s placed in the Winlink outbox for %s' % (batch, entry.get('to') or 'pickup')
    if event == 'picked_up':
        who = entry.get('who') or 'an unknown station'
        if batch:
            return 'Batch file %s collected over Winlink by %s (messages %s)' % (batch, who, numbers)
        return '%s collected over Winlink by %s' % (number, who)
    if event == 'downloaded':
        text = 'Batch file %s downloaded by hand by %s' % (batch, entry.get('who') or 'unknown')
        if entry.get('by'):
            text += ' (login: %s)' % entry['by']
        return text
    if event == 'pat_withdrawn':
        return 'Winlink copy of batch file %s withdrawn from the outbox, so it is not handed over twice' % batch
    if event == 'pat_withdraw_failed':
        text = 'Winlink copy of batch file %s could NOT be withdrawn; it may be handed over twice' % batch
        if entry.get('detail'):
            text += ' (%s)' % entry['detail']
        return text
    if event == 'downloaded_again':
        text = 'Second copy of batch file %s downloaded by %s' % (batch, entry.get('who') or 'unknown')
        if entry.get('by'):
            text += ' (login: %s)' % entry['by']
        return text
    if event == 'edited':
        return '%s changed by %s before it left: %s' % (number, entry.get('by') or 'an operator', changes_text(entry))
    if event == 'edit_failed':
        return '%s could not be changed: %s' % (number or entry.get('file') or 'A message',
                                                entry.get('detail') or 'unknown reason')
    if event == 'agency_edited':
        return 'Served-agency form %s (%s) changed by %s before it left: %s' % (
            entry.get('file', ''), entry.get('form', ''), entry.get('by') or 'an operator', changes_text(entry))
    if event == 'dropped':
        return '%s dropped by %s: it will not be sent' % (number, entry.get('by') or 'an operator')
    if event == 'number_noted':
        return '%s accounted for by %s: %s' % (number, entry.get('by') or 'an operator', entry.get('detail') or '')
    if event == 'usb_sent':          # 2026-10-27 (usbsticks): the ham sent what a carry stick held
        return '%s sent by radio by %s from USB stick %s%s' % (
            number or entry.get('file') or 'Messages %s' % numbers, entry.get('call') or 'the radio operator',
            entry.get('stick', ''), (' at %s' % entry['sent']) if entry.get('sent') else '')
    if event == 'usb_confirmed':
        return '%s delivery confirmed%s%s' % (
            number or entry.get('file') or 'Messages %s' % numbers,
            (' at %s' % entry['confirmed']) if entry.get('confirmed') else '',
            (' (%s)' % entry['detail']) if entry.get('detail') else '')
    if event == 'usb_copied':
        return '%s copied to USB stick %s%s' % (   # 2026-10-18: no "(send to ?)" when the address is on the form
            number or entry.get('file') or 'Messages %s' % numbers, entry.get('stick', ''),
            ' (send to %s)' % entry['to'] if entry.get('to') else '')
    if event == 'deleted':
        what = number or ('Served-agency form %s' % (entry.get('form') or entry.get('file', '')))
        return '%s deleted by %s%s: it will not be sent' % (
            what, entry.get('by') or 'an operator', (' (%s)' % entry['reason']) if entry.get('reason') else '')
    if event == 'agency_collected':
        return 'Served-agency form %s collected over Winlink by %s' % (entry.get('file', ''), entry.get('who') or 'a station')
    if event == 'agency_pat_posted':
        return 'Served-agency form %s placed in the Winlink outbox (%s)' % (entry.get('file', ''), entry.get('detail') or '')
    if event == 'agency_withdrawn':
        return 'Winlink copy of served-agency form %s withdrawn: it went another way' % entry.get('file', '')
    if event == 'agency_downloaded':
        return 'Served-agency form %s downloaded by hand by %s' % (entry.get('file', ''), entry.get('who') or 'an operator')
    if event == 'agency_mail_assigned':
        # 2 Dec 2026 (R&D): agency mail
        return 'Incoming mail %s given to %s%s by %s' % (entry.get('mid', ''), entry.get('agency') or 'automatic',
                                                       (' (%s)' % entry['person']) if entry.get('person') else '',
                                                       entry.get('by') or 'an operator')
    if event == 'agency_saved':
        # 2026-10-25 (usbcopy): served-agency forms get a message number from the same counter as public messages.
        return 'Served-agency form %s%s filed by %s%s' % (
            entry.get('form') or entry.get('file', ''), (' (message %s)' % seq) if seq is not None else '',
            entry.get('sender') or 'unknown',
            {'posted': ', placed in the Winlink outbox', 'failed': ', NOT taken by Pat'}.get(entry.get('pat'), ''))
    if event == 'copy_downloaded':
        what = number or ('Served-agency form %s' % (entry.get('form') or entry.get('file', '')))
        return 'Copy of %s downloaded again by %s' % (what[0].lower() + what[1:] if what.startswith('Served') else what,
                                                      entry.get('by') or 'an operator')
    if event == 'handoff_queued':
        return '%s kept for the USB hand-off (not sent to Pat)' % number
    if event == 'purged':
        return 'Old records cleared out: %s' % (entry.get('detail') or 'nothing')
    return EVENT_LABELS.get(event, str(event))


def changes_text(entry: Dict, limit: int = 60) -> str:
    """'Addressee "A" to "B"; Message "..." to "..."' for an edited line."""
    def short(v):
        v = ' '.join(str(v or '').split())
        return v if len(v) <= limit else v[:limit - 3] + '...'
    parts = ['%s "%s" to "%s"' % (c.get('box', ''), short(c.get('old')), short(c.get('new')))
             for c in (entry.get('changes') or []) if isinstance(c, dict)]
    return '; '.join(parts) or 'no boxes listed'


def filed_by_seq(entries: Iterable[Dict]) -> Dict:
    """Each message's 'filed' line, with names and place as last edited."""
    filed = {}
    for e in entries:
        if e.get('event') == 'filed':
            filed[e.get('seq')] = e
        elif e.get('event') == 'edited' and e.get('seq') in filed:
            f = dict(filed[e.get('seq')])
            for key in ('from_name', 'to_name', 'to_place'):
                if e.get(key):
                    f[key] = e[key]
            filed[e.get('seq')] = f
    return filed


def handoffs_by_seq(entries: Iterable[Dict]) -> Dict[int, Dict]:
    """For each message number, who took it and when, if anyone has.

    A message is taken either on its own or inside a batch file.  The first
    taking is the one reported; a second pickup of the same message is in the
    log but does not replace it.
    """
    taken: Dict[int, Dict] = {}
    for entry in entries:
        if entry.get('event') not in ('picked_up', 'downloaded'):
            continue
        seqs = list(entry.get('seqs') or [])
        if entry.get('seq') is not None:
            seqs.append(entry['seq'])
        for seq in seqs:
            taken.setdefault(seq, {
                'who': entry.get('who', ''),
                'at': entry.get('at', ''),
                'how': 'Winlink' if entry['event'] == 'picked_up' else 'by hand',
            })
    return taken
