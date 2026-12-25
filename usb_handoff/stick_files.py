"""What goes on a USB stick for the radio operator besides the messages (2026-10-27, usbsticks).

The owner, 27 Oct: when a CARRY stick is taken to a ham, it carries

  * a HAND-OFF SLIP (one page to print or read on screen): which server and site, the stick's
    name, the message numbers on it, where the last stick ended, and lines for who carried it
    and the ham's call sign, so nothing is lost between people;
  * an ICS-309 the ham opens in Winlink Express with the standard ICS-309 form's own Load
    button (Winlink "Form 309 v13.12": 30 rows a page, tab-separated, see ics309_save);
  * the same list as a spreadsheet file, with every time we know.

A KEEP stick (stays at the site) gets the running ICS-309 for the whole event.

Plain functions, no file access: the helper writes what these return.  Also used by the
Manager for the same slip and 309 on screen.
"""

import csv
import html
import io
import re
from typing import Dict, List

ROWS_PER_PAGE = 30                     # the Winlink ICS-309 form has 30 rows
FROM_MAX, TO_MAX, SUB_MAX, TIME_MAX = 13, 13, 90, 23
TASKNAME_MAX, DATE_MAX = 50, 18
OPNAME_MAX = 30                        # the 309 Operator Name box (Station ID uses FROM_MAX)


def _one_line(text) -> str:
    return ' '.join(str(text or '').replace('\t', ' ').split())


def hhmm(utc: str) -> str:
    """'2026-10-27T19:05:12Z' -> '1905Z' ('' if not a time)."""
    t = str(utc or '')
    if len(t) >= 16 and t[10] in 'T ' and t[13] == ':':
        return t[11:13] + t[14:16] + 'Z'
    return ''


def short_time(utc: str) -> str:
    """'2026-10-27T19:05:12Z' -> '2026-10-27 19:05Z'."""
    t = str(utc or '')
    return (t[:10] + ' ' + t[11:16] + 'Z') if len(t) >= 16 else t


def number_text(d: Dict) -> str:
    n = d.get('number', d.get('seq'))
    try:
        return '%05d' % int(n)
    except (TypeError, ValueError):
        return ''


NO_NUMBER = 'no number'          # 2026-10-28: forms filed before numbering (say so, not a blank)


def batch_numbers(d: Dict) -> str:
    """9 Nov 2026 : the message numbers inside a batch file, '00041-00050' ('' if not a batch)."""
    if d.get('kind') != 'batch':
        return ''
    nums = sorted(int(n) for n in (d.get('numbers') or []) if str(n).isdigit())
    if not nums:
        return ''
    if nums == list(range(nums[0], nums[-1] + 1)):
        return '%05d' % nums[0] if len(nums) == 1 else '%05d-%05d' % (nums[0], nums[-1])
    return ', '.join('%05d' % n for n in nums)


def all_numbers(d: Dict) -> List[int]:
    """Every message number a row stands for: a batch file stands for all of its messages."""
    if d.get('kind') == 'batch':
        return [int(n) for n in (d.get('numbers') or []) if str(n).isdigit()]
    n = number_text(d)
    return [int(n)] if n else []


def number_shown(d: Dict) -> str:
    return batch_numbers(d) or number_text(d) or NO_NUMBER


_VERSION = re.compile(r'\s+(?:v\.?|vers\.?|version)\s*[0-9].*$', re.IGNORECASE)


def kind_word(d: Dict) -> str:
    """'ICS 213 v.43.8' / 'ICS 206 vers 14.1' -> 'ICS 213' / 'ICS 206'."""
    if d.get('kind') == 'public':
        return 'Welfare radiogram'
    if d.get('kind') == 'batch':
        return 'Batch file'
    form = _VERSION.sub('', _one_line(d.get('form'))).strip()
    return form[:30] or 'Served-agency form'


# Where a served-agency form says it goes (2026-10-28: read the To from inside the form).
# A Winlink address box first; otherwise who the form is addressed to (name or position), which is
# what the ICS-309's To column is for.
# MsgTo is left out on purpose (review 2026-10-28): the server fills it with Pat's placeholder (FORMSERVER).
_ADDRESS_KEYS = ('mailthisto', 'mailto', 'sendto', 'send_to', 'toaddress', 'to_address')
_PLACEHOLDERS = ('FORMSERVER', 'FORMSSERVER')
_NAME_KEYS = ('to', 'toname', 'to_name', 'to1name', 'addressee', 'toposition')
_ADDRESS = re.compile(r'^[A-Za-z0-9@._;, -]{1,120}$')


def form_to(content: str) -> str:
    """The To of a served-agency form's Save data (JSON), or ''."""
    import json
    try:
        data = json.loads(content or '')
    except ValueError:
        return ''
    if not isinstance(data, dict):
        return ''
    lower = {str(k).lower(): _one_line(v) for k, v in data.items() if v not in (None, '')}
    for k in _ADDRESS_KEYS:
        v = lower.get(k, '')
        if v and '{' not in v and _ADDRESS.match(v) and v.upper() not in _PLACEHOLDERS:
            return v[:60]
    for k in _NAME_KEYS:
        v = lower.get(k, '')
        if v and '{' not in v and v.upper() not in _PLACEHOLDERS:
            return v[:60]
    return ''


def subject(d: Dict, with_left: bool = True) -> str:
    """'00041 Welfare radiogram - Jose Gonzalez - left 1905Z' (the time it left us goes in the
    subject, since the 309's one time column is for when the ham sends it)."""
    if d.get('kind') == 'batch':
        # 9 Nov 2026: the Winlink message the batch goes out as (QTC 10 1 W), then the numbers inside it
        text = '%s - Nos %s' % (_one_line(d.get('subject')) or 'Batch file', batch_numbers(d) or '?')
        if with_left and hhmm(d.get('at')):
            text += ' - left ' + hhmm(d.get('at'))
        elif not with_left and hhmm(d.get('filed')):
            text += ' - built ' + hhmm(d.get('filed'))
        return text[:SUB_MAX]
    parts = [x for x in (number_shown(d), kind_word(d)) if x]
    text = ' '.join(parts)
    if _one_line(d.get('sender')):
        text += ' - ' + _one_line(d.get('sender'))
    if with_left and hhmm(d.get('at')):
        text += ' - left ' + hhmm(d.get('at'))
    elif not with_left and hhmm(d.get('filed')):
        text += ' - filed ' + hhmm(d.get('filed'))
    return text[:SUB_MAX]


def ics309_save(rows: List[Dict], header: Dict) -> str:
    """One page of the Winlink ICS-309 form's Save data.

    The form's Save writes 30 lines of Time<TAB>From<TAB>To<TAB>Subject<TAB>, then one line of
    Task, Task name, Date/time prepared, Operational period, Radio operator, Station ID, each
    followed by a tab; its Load reads them back the same way.  The radio operator's name and
    call sign come from header 'operator' / 'station' (the whole-event log: this station's call sign);
    empty for a trip, where the ham fills them in (the form asks for both).
    """
    lines = []
    for i in range(ROWS_PER_PAGE):
        r = rows[i] if i < len(rows) else {}
        cells = [_one_line(r.get('time'))[:TIME_MAX], _one_line(r.get('from'))[:FROM_MAX],
                 _one_line(r.get('to'))[:TO_MAX], _one_line(r.get('subject'))[:SUB_MAX]]
        lines.append('\t'.join(cells) + '\t')
    tail = [_one_line(header.get('task'))[:7], _one_line(header.get('task_name'))[:TASKNAME_MAX],
            _one_line(header.get('prepared'))[:DATE_MAX], _one_line(header.get('period'))[:15],
            _one_line(header.get('operator'))[:OPNAME_MAX], _one_line(header.get('station'))[:FROM_MAX]]
    lines.append('\t'.join(tail) + '\t')
    return '\n'.join(lines) + '\n'


def form309_fields(rows: List[Dict], header: Dict, page: int = 1, of: int = 1) -> Dict[str, str]:
    """One page as the Winlink ICS-309 form's own boxes (Form-309_Initial.html / _Viewer.html: Time1..30,
    From1..30, To1..30, Sub1..30, Task, TaskName, ActivityDateTime1, OpPer, OpName, OperId, Page, Title), so
    the Manager can open the real form filled in (2026-10-27)."""
    out = {'Title': 'Communications Log', 'Page': '%d of %d' % (page, of) if of > 1 else str(page),
           'Task': _one_line(header.get('task'))[:7], 'TaskName': _one_line(header.get('task_name'))[:TASKNAME_MAX],
           'ActivityDateTime1': _one_line(header.get('prepared'))[:DATE_MAX], 'OpPer': _one_line(header.get('period'))[:15],
           'OpName': _one_line(header.get('operator'))[:OPNAME_MAX], 'OperId': _one_line(header.get('station'))[:FROM_MAX],
           'MsgSender': ''}
    for i in range(ROWS_PER_PAGE):
        r = rows[i] if i < len(rows) else {}
        n = i + 1
        out['Time%d' % n] = _one_line(r.get('time'))[:TIME_MAX]
        out['From%d' % n] = _one_line(r.get('from'))[:FROM_MAX]
        out['To%d' % n] = _one_line(r.get('to'))[:TO_MAX]
        out['Sub%d' % n] = _one_line(r.get('subject'))[:SUB_MAX]
    return out


def by_number(items: List[Dict]) -> List[Dict]:
    """Oldest message number first (forms without a number after, by when they were written)."""
    def key(d):
        n = number_text(d)
        return (0, int(n), '') if n else (1, 0, str(d.get('at', '')))
    return sorted(items, key=key)


def pages(rows: List[Dict]) -> List[List[Dict]]:
    return [rows[i:i + ROWS_PER_PAGE] for i in range(0, len(rows), ROWS_PER_PAGE)] or [[]]


def carry_rows(items: List[Dict], from_id: str) -> List[Dict]:
    """The ham's 309 rows for what is on a carry stick: Time left for the ham."""
    return [{'time': '', 'from': from_id, 'to': _one_line(d.get('send_to')), 'subject': subject(d, True)}
            for d in items]


def keep_rows(items: List[Dict], from_id: str) -> List[Dict]:
    """The site's running 309 (keep stick): Time = when it went out, if we know."""
    out = []
    for d in items:
        sent = d.get('sent') or ''
        out.append({'time': short_time(sent) if sent else '', 'from': from_id, 'to': _one_line(d.get('send_to')),
                    'subject': subject(dict(d, at=d.get('left')), bool(d.get('left'))) if d.get('left') else subject(d, False)})
    return out


def _cell(text) -> str:
    """A spreadsheet cell from public text: one that starts like a formula (= + - @) is kept as text (review)."""
    t = _one_line(text)
    return "'" + t if t[:1] in ('=', '+', '-', '@') else t


def list_csv(items: List[Dict]) -> str:
    """Spreadsheet list with every time we know (filed, left us, sent, confirmed)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\r\n')
    w.writerow(['Message number', 'What', 'From (sender)', 'Send to', 'Filed (UTC)', 'Left us (UTC)',
                'Sent by ham (UTC)', 'Sent by', 'Confirmed (UTC)', 'File'])
    for d in items:
        w.writerow([number_shown(d), _cell(kind_word(d)), _cell(d.get('sender')), _cell(d.get('send_to')),
                    short_time(d.get('filed')), short_time(d.get('left') or d.get('at')), short_time(d.get('sent')),
                    _cell(d.get('sent_by')), short_time(d.get('confirmed')), _cell(d.get('file', ''))])
    return buf.getvalue()


def ranges(nums: List[int]) -> str:
    """[41, 42, 43, 50] -> '41 to 43, 50'."""
    nums = sorted(set(nums))
    out, start, prev = [], None, None
    for n in nums:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append(str(start) if start == prev else '%d to %d' % (start, prev))
            start = prev = n
    if start is not None:
        out.append(str(start) if start == prev else '%d to %d' % (start, prev))
    return ', '.join(out)


def slip_facts(items: List[Dict], before: int = None) -> Dict:
    nums = sorted({n for d in items for n in all_numbers(d)})
    batches = [d for d in items if d.get('kind') == 'batch']
    in_batches = sum(len(all_numbers(d)) for d in batches)
    return {'count': len(items) - len(batches) + in_batches, 'files': len(items), 'batches': len(batches),
            'in_batches': in_batches,
            'public': sum(1 for d in items if d.get('kind') == 'public') + in_batches,
            'agency': sum(1 for d in items if d.get('kind') not in ('public', 'batch')),
            'first': nums[0] if nums else None, 'last': nums[-1] if nums else None,
            'ranges': ranges(nums), 'gaps': sorted(set(range(nums[0], nums[-1] + 1)) - set(nums)) if nums else [],
            'before': before}


def slip_html(trip: Dict, items: List[Dict], info: Dict, before: int = None, marks: Dict = None) -> str:
    """The hand-off slip as one printable page (opens in any web browser)."""
    e = html.escape
    f = slip_facts(items, before)
    marks = marks or {}
    num = lambda n: ('%05d' % n) if n is not None else ''
    rows = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        e(number_shown(d)), e(kind_word(d)), e(_one_line(d.get('sender'))), e(_one_line(d.get('send_to')) or 'on the form'),
        e(short_time(d.get('at')))) for d in items)
    line = lambda label, value='': ('<tr><th>%s</th><td class="fill">%s</td></tr>' % (e(label), e(value)))
    if f['first'] is not None:
        holds = 'Messages %s to %s (%d message%s%s)' % (num(f['first']), num(f['last']), f['count'],
                                                        '' if f['count'] == 1 else 's',
                                                        ', not all numbers in between' if f['gaps'] else '')
    else:
        holds = '%d message%s' % (f['count'], '' if f['count'] == 1 else 's')
    if f['batches']:          # 9 Nov 2026
        holds += '; %d of them in %d RRI batch file%s (each sent as one Winlink message, see README.txt)' % (
            f['in_batches'], f['batches'], '' if f['batches'] == 1 else 's')
    gaps = ('<p class="note">Numbers in that range that are NOT on this stick (sent another way or on another stick): %s</p>'
            % e(ranges(f['gaps']))) if f['gaps'] else ''
    before_line = ('The stick before ended at message %s.' % num(before)) if before is not None else 'This is the first stick of this event.'
    return '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hand-off slip %(label)s</title>
<style>
body{font-family:Arial,Helvetica,sans-serif;color:#111;background:#fff;margin:24px;max-width:800px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:20px 0 6px}
table{border-collapse:collapse;width:100%%;font-size:14px}th,td{border:1px solid #888;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#eee;width:34%%}td.fill{height:26px}.list th{width:auto}.note{font-size:13px;color:#333}
.big{font-size:18px;font-weight:bold}@media print{body{margin:10mm}button{display:none}}
</style></head><body>
<button onclick="window.print()">Print</button>
<h1>USB hand-off slip</h1>
<p>%(server)s &middot; %(site)s</p>
<table>
<tr><th>Stick</th><td class="big">%(label)s</td></tr>
<tr><th>On this stick</th><td class="big">%(holds)s</td></tr>
<tr><th>Before this stick</th><td>%(before)s</td></tr>
<tr><th>Written (UTC)</th><td>%(written)s</td></tr>
%(pulled)s
%(carried)s
%(ham)s
%(call)s
%(signature)s
%(received)s
%(sent)s
</table>
%(gaps)s
<p class="note">The shelter keeps one copy of this slip; the radio operator signs the other. The ICS-309 files on the
stick open in Winlink Express with the standard ICS-309 form's Load button. These messages have NOT been sent by radio
from the site, and nobody else is sending them. <b>Radio operator: after sending, please save Winlink Express's own
ICS-309 log (Message &gt; Generate Form 309: your Sent folder, this trip's dates, "Generate CSV File") onto this stick's
KJ6TTN-handoff folder</b>; the shelter's server reads it when the stick comes back (see README.txt).</p>
<h2>Messages on this stick</h2>
<table class="list"><tr><th>Number</th><th>What</th><th>From</th><th>Send to</th><th>Left us (UTC)</th></tr>%(rows)s</table>
</body></html>
''' % {'label': e(trip.get('label') or 'stick'), 'server': e(info.get('server_name') or info.get('short') or 'KJ6TTN server'),
       'site': e(info.get('site') or ''), 'holds': e(holds), 'before': e(before_line),
       'written': e(short_time(trip.get('last_write') or trip.get('started'))),
       'pulled': line('Pulled out (UTC)', short_time(trip.get('ended'))),
       'carried': line('Carried by'), 'ham': line('Received by (radio operator)', marks.get('name', '')),
       'call': line('Call sign', marks.get('call', '')), 'signature': line('Signature (radio operator)'),
       'received': line('Time received'),
       'sent': line('Sent by radio (UTC)', short_time(marks.get('sent', ''))),
       'gaps': gaps, 'rows': rows}


def ics309_html(title: str, rows: List[Dict], header: Dict) -> str:
    """The same 309 on screen / to print (the Manager's view of a stick's 309)."""
    e = html.escape
    body = []
    for n, page in enumerate(pages(rows), 1):
        trs = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            e(r.get('time', '')), e(r.get('from', '')), e(r.get('to', '')), e(r.get('subject', ''))) for r in page)
        body.append('<h2>Page %d of %d</h2><table><tr><th>Time</th><th>From</th><th>To</th><th>Subject</th></tr>%s</table>'
                    % (n, len(pages(rows)), trs))
    return '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>body{font-family:Arial,Helvetica,sans-serif;color:#111;background:#fff;margin:24px}
table{border-collapse:collapse;width:100%%;font-size:13px}th,td{border:1px solid #888;padding:4px 6px;text-align:left}
th{background:#eee}h1{font-size:20px}h2{font-size:15px;margin-top:18px}.note{font-size:13px}
@media print{button{display:none}h2{page-break-before:always}h2:first-of-type{page-break-before:auto}}</style></head><body>
<button onclick="window.print()">Print</button>
<h1>%(title)s</h1>
<p class="note">Task name: %(task)s &middot; prepared %(prepared)s UTC &middot; Radio operator and station ID: filled in by the
radio operator. Time column: when the message was sent by radio.</p>
%(body)s
</body></html>
''' % {'title': e(title), 'task': e(header.get('task_name', '')), 'prepared': e(header.get('prepared', '')),
       'body': ''.join(body)}
