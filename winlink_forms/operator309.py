"""Read the radio operator's own ICS-309 back from a carry stick (30-31 Oct 2026).

The carry stick's README asks the operator, after sending, to make Winlink Express's own communications log
(Message > Generate Form 309: tick the folder(s) used, limit the dates to this trip, then "Generate CSV File" or
"Generate 309 PDF") and save it into the stick's folder.  When the stick comes back, the USB helper copies any such
file into <handoff>/operator309/incoming/ with the subject line each of that stick's messages carries
(usb_handoff/handoff_helper.py, find_operator_logs).  This module:

  * reads the file: Winlink Express CSV (any columns, comma or tab) or its 309 PDF (any page layout, one line per
    recipient or combined).  Found by what is inside it, whatever its name;
  * reads its dates in any of Winlink Express's date formats (mm/dd/yy, dd/mm/yy, yy/mm/dd, yyyy-mm-dd, ...; local
    or UTC).  When a date could be read two ways, the reading that falls inside the trip's dates wins; when that still
    doesn't decide, it says so and uses none of them (never a guess);
  * matches lines to the messages on the stick: a line SENT to someone other than our server (not "collected from
    FORMSERVER") whose subject, with any FW:/RE: taken off, is the message's own subject.  One line per message;
    two messages with the same subject are matched in time order and marked "probably";
  * adds "sent by radio by <call> at <time> to <who>" to the message log (usb_sent, so Sent Messages, the history,
    the keep stick's list and our ICS-309 show it), once per file;
  * keeps the operator's file untouched as evidence (incoming/, with its fingerprint).  Only the lines that match our
    messages are shown on any page; the rest of the operator's mailbox is never shown.
No file, or a file that can't be read: nothing changes (Mark sent works as before).
"""

import csv
import glob
import io
import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

MAX_BYTES = 5 * 1024 * 1024
OUR_ADDRESSES = ('FORMSERVER', 'FORMSSERVER')        # the server's tactical address (and an old typo of it)
_TIME = re.compile(r'^\s*(\d{1,4})[/.\-](\d{1,2})[/.\-](\d{1,4})[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(Z|UTC)?\s*$', re.I)
_PREFIX = re.compile(r'^\s*((FWD?|RE|AW|TR)\s*:\s*)+', re.I)
_HEADER_WORDS = {'COMMUNICATIONS LOG', 'TASK #', 'OPERATIONAL PERIOD #', 'LOG', 'TIME', 'FROM', 'TO', 'SUBJECT',
                 'TASK NAME:', 'RADIO OPERATOR NAME:', '309 FORM'}
# Date orders Winlink Express offers (Format of Dates on Report), as positions of (year, month, day) in a/b/c.
ORDERS = (('m', 'd', 'y'), ('d', 'm', 'y'), ('y', 'm', 'd'), ('y', 'd', 'm'))


def norm_subject(text: str) -> str:
    return ' '.join(_PREFIX.sub('', str(text or '')).upper().split())


def _is_ours(addr: str) -> bool:
    a = str(addr or '').upper().split('@')[0].strip()
    return a in OUR_ADDRESSES


# --- reading the file -----------------------------------------------------------------------------

def parse_csv(text: str) -> Optional[Dict]:
    """Winlink Express's "Generate CSV File": a header line, then one line per message (recipients joined by ;)."""
    sample = text[:4096]
    delim = '\t' if sample.count('\t') > sample.count(',') else ','
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    if not rows:
        return None
    head = [h.strip().lower() for h in rows[0]]
    if 'time' not in head or 'subject' not in head:
        return None
    col = {name: head.index(name) for name in ('message id', 'time', 'from', 'to', 'subject', 'mailbox', 'message type')
           if name in head}
    out = []
    for r in rows[1:]:
        if not any(c.strip() for c in r):
            continue

        def get(name):
            i = col.get(name)
            return r[i].strip() if i is not None and i < len(r) else ''
        out.append({'mid': get('message id'), 'time': get('time'), 'from': get('from'),
                    'to': [t.strip() for t in re.split(r'[;,]', get('to')) if t.strip()],
                    'subject': get('subject'), 'mailbox': get('mailbox'), 'type': get('message type')})
    return {'format': 'CSV', 'rows': out, 'header': {}}


def parse_pdf_text(pages: List[str]) -> Optional[Dict]:
    """The 309 PDF's text, page by page: header lines, then groups of time / from / to (one or more) / subject."""
    joined = '\n'.join(pages)
    if 'COMMUNICATIONS LOG' not in joined.upper():
        return None
    header, rows = {}, []
    for page in pages:
        lines = [ln.strip() for ln in page.splitlines() if ln.strip()]
        body, started = [], False
        for ln in lines:
            up = ln.upper()
            m = re.match(r'^(DATE PREPARED|TIME PREPARED|STATION I\.?D\.?|TASK #|TASK NAME|OPERATIONAL PERIOD #?|RADIO OPERATOR NAME):?\s*(.*)$', up)
            if m and not started:
                key = m.group(1).replace('.', '')
                header[key] = ln[len(ln) - len(m.group(2)):].strip() if m.group(2) else header.get(key, '')
                continue
            if up == 'SUBJECT' and not started:
                started = True
                continue
            if not started or up in _HEADER_WORDS or re.match(r'^PAGE \d+ OF \d+', up) or 'GENERATED BY WINLINK' in up:
                continue
            body.append(ln)
        group = None
        for ln in body:
            if _TIME.match(ln):
                if group:
                    rows.append(group)
                group = {'time': ln, 'lines': []}
            elif group is not None:
                group['lines'].append(ln)
        if group:
            rows.append(group)
    out = []
    for g in rows:
        ls = g['lines']
        if len(ls) < 2:
            continue
        # recipients are single words (call signs, tactical names, e-mail addresses); a subject that wrapped onto
        # several lines is joined back (seen 31 Oct: "BC SA EDS212-smith, 1413Z," / "my name is field")
        frm, rest = ls[0], ls[1:]
        to = []
        while rest and not re.search(r'\s', rest[0]):
            to.append(rest.pop(0))
        if not rest and len(to) > 1:
            rest = [to.pop()]
        subject = ' '.join(rest)
        out.append({'mid': '', 'time': g['time'], 'from': frm, 'to': to, 'subject': subject, 'mailbox': '', 'type': ''})
    return {'format': 'PDF', 'rows': out, 'header': header}


def read_file(path: str) -> Optional[Dict]:
    """The operator's log, or None when the file is not one (or can't be read)."""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, 'rb') as f:
            data = f.read()
    except OSError:
        return None
    if data[:5] == b'%PDF-':
        try:
            from pypdf import PdfReader
        except ImportError:
            return {'format': 'PDF', 'rows': [], 'header': {}, 'error': 'this server cannot read PDF files yet; ask for the CSV'}
        try:
            reader = PdfReader(io.BytesIO(data))
            return parse_pdf_text([p.extract_text() or '' for p in reader.pages])
        except Exception as e:                       # a damaged PDF
            return {'format': 'PDF', 'rows': [], 'header': {}, 'error': 'the PDF could not be read (%s)' % type(e).__name__}
    for enc in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    return parse_csv(text)


# --- dates ----------------------------------------------------------------------------------------

def _candidates(raw: str) -> List[Tuple[str, Tuple]]:
    """Every (order, (y, m, d, H, M, S, utc)) reading of one time."""
    m = _TIME.match(raw or '')
    if not m:
        return []
    parts = [m.group(1), m.group(2), m.group(3)]
    H, M, S = int(m.group(4)), int(m.group(5)), int(m.group(6) or 0)
    out = []
    for order in ORDERS:
        val = dict(zip(order, parts))
        y = int(val['y'])
        if len(val['y']) <= 2:
            y += 2000
        elif len(val['y']) != 4:
            continue
        if len(val['m']) > 2 or len(val['d']) > 2:
            continue
        try:
            datetime(y, int(val['m']), int(val['d']), H, M, S)
        except ValueError:
            continue
        out.append((''.join(order), (y, int(val['m']), int(val['d']), H, M, S, bool(m.group(7)))))
    return out


def pick_order(times: List[str], start: datetime, end: datetime, zone) -> Tuple[Optional[str], str]:
    """The date order that reads every time and puts the most of them inside start..end (UTC).
    (order, note); order None when no order fits or two fit equally and read the dates differently."""
    scores = {}
    for order in (''.join(o) for o in ORDERS):
        ok, inside, readings = True, 0, []
        for raw in times:
            c = dict(_candidates(raw))
            if order not in c:
                ok = False
                break
            t = _to_utc(c[order], zone)
            readings.append(t)
            if start <= t <= end:
                inside += 1
        if ok and times:
            scores[order] = (inside, tuple(readings))
    if not scores:
        return None, 'the dates in it could not be read'
    best = max(s[0] for s in scores.values())
    top = [o for o, s in scores.items() if s[0] == best]
    if len({scores[o][1] for o in top}) > 1:
        if best == 0:
            return None, 'none of its dates fall on the dates this stick was out'
        return None, 'its dates can be read two ways (day/month or month/day); please save it again as yyyy-mm-dd'
    return top[0], ''


def _to_utc(c: Tuple, zone) -> datetime:
    y, mo, d, H, M, S, utc = c
    t = datetime(y, mo, d, H, M, S, tzinfo=timezone.utc if utc else zone)
    return t.astimezone(timezone.utc)


def to_utc(raw: str, order: str, zone) -> Optional[datetime]:
    c = dict(_candidates(raw)).get(order)
    return _to_utc(c, zone) if c else None


# --- matching -------------------------------------------------------------------------------------

def match(log: Dict, items: List[Dict], subjects: Dict[str, List[str]], start: datetime, end: datetime, zone,
          utc_file: bool = False) -> Dict:
    """Which of this stick's messages the log shows as sent on.

    items: the stick's messages (done records: id, number, kind, source, at).  subjects: item id -> the subject
    line(s) that message carries.  start/end: when the stick was out (UTC), with room either side."""
    rows = log.get('rows') or []
    zone_used = timezone.utc if utc_file else zone
    order, note = pick_order([r['time'] for r in rows], start, end, zone_used)
    res = {'format': log.get('format'), 'lines': len(rows), 'order': order, 'note': note or log.get('error', ''),
           'matched': [], 'unmatched': [], 'operator': '', 'station': ''}
    h = log.get('header') or {}
    res['operator'] = str(h.get('RADIO OPERATOR NAME', ''))[:40]
    res['station'] = str(h.get('STATION ID', ''))[:12]
    if not order:
        res['unmatched'] = [_item_brief(d) for d in items]
        return res
    sent = []
    for r in rows:
        if not r.get('to') or all(_is_ours(t) for t in r['to']):
            continue                                   # collected from our server, not sent on
        t = to_utc(r['time'], order, zone_used)
        if t is None or not (start <= t <= end):
            continue
        sent.append(dict(r, when=t, key=norm_subject(r['subject'])))
    sent.sort(key=lambda r: r['when'])
    by_subject: Dict[str, List[Dict]] = {}
    for d in items:
        for s in subjects.get(d['id'], []):
            k = norm_subject(s)
            if k:
                by_subject.setdefault(k, [])
                if d not in by_subject[k]:
                    by_subject[k].append(d)
    taken = set()
    for r in sent:
        cands = [d for d in by_subject.get(r['key'], []) if d['id'] not in taken]
        if not cands:
            continue
        cands.sort(key=lambda d: (str(d.get('number') or ''), d.get('at', '')))
        d = cands[0]
        taken.add(d['id'])
        same = len(by_subject.get(r['key'], [])) > 1
        res['matched'].append(dict(_item_brief(d), sent=r['when'].strftime('%Y-%m-%dT%H:%M:00Z'),
                                   call=_call(r.get('from')), to='; '.join(r['to'])[:120], subject=r['subject'][:120],
                                   mid=r.get('mid', '')[:20], probably=same))
    res['unmatched'] = [_item_brief(d) for d in items if d['id'] not in taken]
    return res


def _call(addr: str) -> str:
    a = str(addr or '').upper().split('@')[0]
    return re.sub(r'[^A-Z0-9/-]', '', a)[:12]


def _item_brief(d: Dict) -> Dict:
    return {'id': d.get('id', ''), 'number': d.get('number'), 'kind': d.get('kind', ''), 'source': d.get('source', ''),
            'seq': d.get('seq'), 'form': d.get('form', ''), 'trip': d.get('trip', ''),
            'numbers': list(d.get('numbers') or [])}


# --- the Manager's side ---------------------------------------------------------------------------

def folder(*parts) -> str:
    import handoff_view
    base = handoff_view.folder('operator309')
    os.makedirs(os.path.join(base, 'incoming'), exist_ok=True)
    os.makedirs(os.path.join(base, 'results'), exist_ok=True)
    return os.path.join(base, *parts)


def _iso(s: str) -> Optional[datetime]:
    try:
        return datetime.strptime(str(s)[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def import_new() -> int:
    """Read each operator log the USB helper left, once.  Returns how many were read now."""
    import message_log
    import updates_feed
    import usb_sticks
    done = usb_sticks._done_records()
    n = 0
    for meta_path in sorted(glob.glob(folder('incoming', '*.json'))):
        key = os.path.basename(meta_path)[:-5]
        out_path = folder('results', key + '.json')
        if os.path.exists(out_path):
            continue
        try:
            with open(meta_path, encoding='utf-8') as f:
                meta = json.load(f)
        except (OSError, ValueError):
            continue
        evidence = folder('incoming', os.path.basename(str(meta.get('copy', ''))))
        log = read_file(evidence) if meta.get('copy') else None
        uuid = meta.get('uuid', '')
        found_at = str(meta.get('found', '')) or '9999'
        mine = [d for d in done if d.get('uuid') == uuid and str(d.get('at', '')) <= found_at]
        latest = max((d.get('trip', '') for d in mine), key=lambda t: max(x.get('at', '') for x in mine if x.get('trip') == t),
                     default='')
        # the trip that went out to this operator (the stick's latest), and any older trip of it not yet marked sent
        items = [d for d in mine if d.get('trip') == latest or not usb_sticks.marks(d.get('trip', '')).get('call')]
        if log is None or not items:
            result = {'key': key, 'name': meta.get('name', ''), 'uuid': uuid, 'read': False,
                      'note': 'not a Winlink Express log' if log is None else 'no messages went out on this stick',
                      'matched': [], 'unmatched': []}
        else:
            times = [_iso(d.get('at', '')) for d in items if _iso(d.get('at', ''))]
            start = min(times) - timedelta(hours=12) if times else datetime.now(timezone.utc) - timedelta(days=30)
            found = _iso(meta.get('found', '')) or datetime.now(timezone.utc)
            end = found + timedelta(hours=1)
            result = match(log, items, meta.get('subjects') or {}, start, end, updates_feed._zone())
            result.update(key=key, name=meta.get('name', ''), uuid=uuid, read=True, found=meta.get('found', ''),
                          sha256=meta.get('sha256', ''), stick=meta.get('label', ''))
            for m in result['matched']:
                detail = "from the operator's ICS-309 (%s)%s" % (meta.get('name', '')[:60], ', probably' if m['probably'] else '')
                nums = [int(n) for n in (m.get('numbers') or []) if str(n).isdigit()] if m['kind'] == 'batch' else []
                if nums:                      # 9 Nov 2026: one Winlink message carried every number in the batch
                    message_log.append('usb_sent', seqs=nums, stick=meta.get('label', ''), call=m['call'],
                                       sent=m['sent'], to=m['to'], detail=detail, by='ICS-309 read-back')
                elif m['kind'] == 'public' and str(m.get('number') or '').isdigit():
                    message_log.append('usb_sent', seqs=[int(m['number'])], stick=meta.get('label', ''), call=m['call'],
                                       sent=m['sent'], to=m['to'], detail=detail, by='ICS-309 read-back')
                elif m.get('source'):
                    message_log.append('usb_sent', file=m['source'], form=m.get('form', ''), stick=meta.get('label', ''),
                                       call=m['call'], sent=m['sent'], to=m['to'], detail=detail, by='ICS-309 read-back')
        with open(out_path + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=1)
        os.replace(out_path + '.tmp', out_path)
        n += 1
    return n


def results_by_trip() -> Dict[str, List[Dict]]:
    """trip id -> the operator logs read for it (what matched, what didn't), for the Trips card."""
    out: Dict[str, List[Dict]] = {}
    for path in sorted(glob.glob(folder('results', '*.json'))):
        try:
            with open(path, encoding='utf-8') as f:
                r = json.load(f)
        except (OSError, ValueError):
            continue
        trips = {m.get('trip') for m in r.get('matched', []) + r.get('unmatched', []) if m.get('trip')}
        for tid in trips:
            mine = dict(r, matched=[m for m in r.get('matched', []) if m.get('trip') == tid],
                        unmatched=[m for m in r.get('unmatched', []) if m.get('trip') == tid])
            out.setdefault(tid, []).append(mine)
    return out
