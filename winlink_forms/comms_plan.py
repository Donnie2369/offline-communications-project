"""The website's Communications Plan, shown as a real ICS-205 form (30 Oct 2026).

The plan is a page of the website (Grav), ``pages/05.current-aux-comm-communications-plan/default.md``.  Setup asks
whether to show it ("Show the communications plan on the website?").  On the Manager's Shelter Feed tab a card
edits the plan in the ICS-205 form's own boxes:

  1 Incident name, 2 date/time prepared, 3 operational period (date and time, from and to),
  4 Basic radio channel use: one row per channel (zone/group, channel #, function, channel name, assignment,
    RX freq, RX tone, TX freq, TX tone, mode A/D/M, remarks),
  5 Special instructions, 6 Prepared by (name, position, date/time).

Saving writes the plan to ``<submissions>/manager/comms-plan/plan.json`` and draws the page as the ICS-205 form
(one HTML table that prints on one landscape page).  Only the page text and its ``title:`` / ``published:`` header
lines are written; every other header line stays.  Grav notices the change by itself.

Nothing is lost: before each save the page as it was (``<stamp>.md``) and the plan as it was (``<stamp>.json``)
go into ``comms-plan/versions/``; "Put back" restores an earlier plan the same way.  Who changed what is in
``changes.jsonl``.  The first time, the plan is read from the page's own text (a plan typed as plain text): each line
becomes a channel row under its bold heading, frequencies and channel numbers picked out, notes to Special
instructions.  The original page is kept as the first version.

The pages folder is mounted at ``/app/grav_pages`` (SITE_GRAV_PAGES); the plan's folder is found by name.
"""

import glob
import html
import json
import os
import re
import secrets
from datetime import datetime, timezone
from typing import Dict, List

from flask import Blueprint, current_app, flash, redirect, request, session, url_for

import updates_feed

comms_plan_bp = Blueprint('comms_plan', __name__)

PAGES = os.environ.get('SITE_GRAV_PAGES', '/app/grav_pages')
MARK = '<!-- kj6ttn-ics205: made by the Manager (Shelter Feed > Communications plan); change it there -->'
TITLE_MAX = 100
ROWS_MAX = 60
VERSIONS_SHOWN = 10
HEAD_FIELDS = {'incident': 80, 'prepared': 40, 'op_from_date': 20, 'op_from_time': 10, 'op_to_date': 20,
               'op_to_time': 10, 'prepared_name': 60, 'prepared_position': 60, 'prepared_when': 40}
SPECIAL_MAX = 3000
ROW_FIELDS = (('zone', 'Zone Grp.', 40), ('ch', 'Ch #', 12), ('function', 'Function', 30),
              ('name', 'Channel Name / Talkgroup', 60), ('assignment', 'Assignment', 40),
              ('rx_freq', 'RX Freq N or W', 20), ('rx_tone', 'RX Tone/NAC', 14), ('tx_freq', 'TX Freq N or W', 20),
              ('tx_tone', 'TX Tone/NAC', 14), ('mode', 'Mode (A, D, or M)', 3), ('remarks', 'Remarks', 160))
_TITLE = re.compile(r'(?m)^title:[ \t]*(.*)$')
_PUBLISHED = re.compile(r'(?m)^published:[ \t]*(.*)$')
_NAME_OK = re.compile(r'^(\d{8}-\d{6}Z)(?:-(\d+))?\.(json|md)$')


# --- the page --------------------------------------------------------------------------------------

def page_file(pages: str = None) -> str:
    """The plan page's file, or '' when the website (or the page) isn't here."""
    pages = pages or PAGES
    for d in sorted(glob.glob(os.path.join(pages, '*communications-plan'))):
        mds = sorted(glob.glob(os.path.join(d, '*.md')))
        if mds:
            return mds[0]
    return ''


def _split(text: str):
    """(header lines without the dashes, body) or (None, text) when there is no header."""
    m = re.match(r'---[ \t]*\n(.*?)\n?---[ \t]*\n?', text, re.S)
    if not m:
        return None, text
    return m.group(1), text[m.end():]


def _yaml_value(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1].replace("''", "'")
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        try:
            return json.loads(raw)
        except ValueError:
            return raw[1:-1]
    return raw


def current(pages: str = None) -> Dict:
    """{'available', 'title', 'shown', 'file', 'url', 'body'} of the page."""
    path = page_file(pages)
    out = {'available': False, 'title': '', 'shown': False, 'file': path, 'url': '', 'body': ''}
    if not path:
        return out
    try:
        text = open(path, encoding='utf-8').read()
    except OSError:
        return out
    head, body = _split(text)
    head = head or ''
    m = _TITLE.search(head)
    p = _PUBLISHED.search(head)
    slug = re.sub(r'^\d+\.', '', os.path.basename(os.path.dirname(path)))
    out.update(available=True, title=_yaml_value(m.group(1)) if m else '', body=body,
               shown=(_yaml_value(p.group(1)).lower() not in ('false', 'no', '0')) if p else True, url='/' + slug)
    return out


# --- the plan --------------------------------------------------------------------------------------

def _folder() -> str:
    f = os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'comms-plan')
    os.makedirs(os.path.join(f, 'versions'), exist_ok=True)
    return f


def _plan_file() -> str:
    return os.path.join(_folder(), 'plan.json')


def empty_plan() -> Dict:
    p = {k: '' for k in HEAD_FIELDS}
    p.update(rows=[], special='')
    return p


# 26 Dec 2026: what a new station's page says until someone fills in its plan (site/grav-user/pages/05...)
NOT_FILLED_IN = "This station's communications plan has not been filled in yet."

# a frequency: 146.52, 145.090 MHz, 10.145.5 (as typed); not a band name (1.25M, 30M) and not a network address
_FREQ = re.compile(r'(?<![\d.])(\d{1,5}\.\d{1,4}(?:\.\d{1,3})?)(?![\d.]|[Mm](?![Hh][Zz]))(\s*MHz)?', re.I)
_ADDRESS = re.compile(r'\b\d{1,3}(?:\.\d{1,3}){3}\b')
_CH = re.compile(r'\bCH\s*#\s*([A-Z]?\d+)\b|\bChannel\s+(\d+)\b|\bCh\s+(\d+)\b', re.I)
_RADIO = re.compile(r'^(Radio\s+[A-Z](?:\s*\([^)]*\))?)\s+(.*)$', re.I)
_DIGITAL = re.compile(r'vara|packet|winlink|aprs|js8|ft8|ads-b|ais|voip|digipeat|mesh|post office', re.I)


def plan_from_text(body: str) -> Dict:
    """The first plan, read from the page's own free text (a plan typed as plain text).  Best effort: every line
    lands somewhere (a row or Special instructions), nothing is dropped."""
    plan = empty_plan()
    special, zone = [], ''
    for raw in body.replace('\r', '').split('\n'):
        line = raw.strip()
        if not line or line.startswith('<!--'):
            continue
        plain = line.replace('**', '').strip()
        m = re.match(r'^Date Prepared\s*[:\-]?\s*(.*)$', plain, re.I)
        if m:
            plan['prepared'] = m.group(1).strip()[:40]
            continue
        m = re.match(r'^Event Name\s*/?\s*ID\s*[:\-]?\s*(.*)$', plain, re.I)
        if m:
            plan['incident'] = m.group(1).strip(' -')[:80]
            continue
        m = re.match(r'^Operational Period\s*[:\-]?\s*From\s+(.*?)\s+to\s+(.*)$', plain, re.I)
        if m:
            plan['op_from_date'], plan['op_to_date'] = m.group(1)[:20], m.group(2)[:20]
            continue
        if re.match(r'^(Call Sign|GPS Position)\b', plain, re.I) or re.match(r'^Note\b', plain, re.I):
            special.append(plain)
            continue
        if line.startswith('**') and line.endswith('**') and line.count('**') == 2:
            zone = plain[:40]
            continue
        row = {k: '' for k, _l, _n in ROW_FIELDS}
        row['zone'] = zone
        rest = plain
        r = _RADIO.match(rest)
        if r:
            row['assignment'], rest = r.group(1)[:40], r.group(2)
        c = _CH.search(rest)
        if c:
            row['ch'] = next(g for g in c.groups() if g)[:12]
        f = None if _ADDRESS.search(rest) else _FREQ.search(rest)
        if f:
            row['rx_freq'] = f.group(1)[:20]
            row['name'] = rest[:f.start()].strip(' -,')[:60]
            row['remarks'] = rest[f.end():].strip(' -,')[:160]
        else:
            row['name'] = rest[:60]
            row['remarks'] = rest[60:220]
        if not row['name']:
            row['name'], row['remarks'] = row['remarks'][:60], row['remarks'][60:]
        if _DIGITAL.search(plain):
            row['mode'] = 'D'
        plan['rows'].append(row)
        if len(plan['rows']) >= ROWS_MAX:
            break
    plan['special'] = '\n'.join(special)[:SPECIAL_MAX]
    return plan


def load_plan(page: Dict = None) -> Dict:
    """The saved plan; the first time, the one read from the page's text."""
    try:
        with open(_plan_file(), encoding='utf-8') as f:
            p = json.load(f)
        if isinstance(p, dict):
            base = empty_plan()
            base.update({k: str(p.get(k) or '') for k in list(HEAD_FIELDS) + ['special']})
            base['rows'] = [{k: str(r.get(k) or '') for k, _l, _n in ROW_FIELDS}
                            for r in (p.get('rows') or []) if isinstance(r, dict)][:ROWS_MAX]
            base['saved'] = True
            return base
    except (OSError, ValueError):
        pass
    page = page or current()
    if page.get('available') and MARK not in page.get('body', '') and page['body'].strip() != NOT_FILLED_IN:
        p = plan_from_text(page['body'])
        p['from_text'] = True
        return p
    return empty_plan()


def _clean(value, limit: int, multiline: bool = False) -> str:
    t = str(value or '').replace('\r\n', '\n').replace('\r', '\n')
    t = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', t)
    if not multiline:
        t = ' '.join(t.split())
    return t[:limit].strip()


def plan_from_form(form) -> Dict:
    plan = empty_plan()
    for k, n in HEAD_FIELDS.items():
        plan[k] = _clean(form.get(k), n)
    plan['special'] = _clean(form.get('special'), SPECIAL_MAX, multiline=True)
    cols = {k: form.getlist(k + '[]') for k, _l, _n in ROW_FIELDS}
    count = max((len(v) for v in cols.values()), default=0)
    for i in range(count):
        row = {k: _clean(cols[k][i] if i < len(cols[k]) else '', n) for k, _l, n in ROW_FIELDS}
        row['mode'] = row['mode'].upper()
        if any(row.values()):
            plan['rows'].append(row)
    plan['rows'] = plan['rows'][:ROWS_MAX]
    return plan


# --- the form, drawn ---------------------------------------------------------------------------------

_STYLE = ('.ics205{font:13px/1.3 Arial,Helvetica,sans-serif;color:#000;background:#fff;max-width:100%;overflow-x:auto}'
          '.ics205 table{border-collapse:collapse;width:100%;min-width:900px}'
          '.ics205 td,.ics205 th{border:1px solid #000;padding:3px 5px;vertical-align:top;text-align:left}'
          '.ics205 th{font-weight:bold;background:#f0f0f0;font-size:12px}'
          '.ics205 .t{font-size:18px;font-weight:bold;text-align:center;border-right:none}'
          '.ics205 .b{font-weight:bold;white-space:nowrap}.ics205 .lbl{font-size:.85em;font-weight:bold;display:block}'
          '.ics205 .pre{white-space:pre-wrap}.ics205 .foot{font-size:.85em}'
          '@media print{@page{size:landscape;margin:8mm}.ics205{font-size:8.5px;line-height:1.15}'
          '.ics205 table{min-width:0}.ics205 td,.ics205 th{padding:1px 3px}.ics205 th{font-size:8px}.ics205 .t{font-size:13px}}')


def render(plan: Dict) -> str:
    """The page text: the ICS-205 form as one HTML block (no blank lines, so the website keeps it whole)."""
    e = lambda v: html.escape(str(v or ''), quote=True)  # noqa: E731
    br = lambda v: e(v).replace('\n', '<br>')  # noqa: E731
    out = [MARK, '<style>%s</style>' % _STYLE, '<div class="ics205">', '<table>',
           '<tr><td class="t" colspan="5">INCIDENT RADIO COMMUNICATIONS PLAN (ICS 205)</td>'
           '<td colspan="6" style="border-left:none"></td></tr>',
           '<tr><td colspan="4"><span class="lbl">1. Incident Name:</span>%s</td>'
           '<td colspan="3"><span class="lbl">2. Date/Time Prepared:</span>%s</td>'
           '<td colspan="4"><span class="lbl">3. Operational Period:</span>Date From: %s &nbsp; Date To: %s'
           '<br>Time From: %s &nbsp; Time To: %s</td></tr>'
           % (e(plan.get('incident')), e(plan.get('prepared')), e(plan.get('op_from_date')),
              e(plan.get('op_to_date')), e(plan.get('op_from_time')), e(plan.get('op_to_time'))),
           '<tr><td colspan="11" class="b">4. Basic Radio Channel Use:</td></tr>',
           '<tr>%s</tr>' % ''.join('<th>%s</th>' % e(label) for _k, label, _n in ROW_FIELDS)]
    for r in plan.get('rows') or []:
        out.append('<tr>%s</tr>' % ''.join('<td>%s</td>' % e(r.get(k)) for k, _l, _n in ROW_FIELDS))
    if not plan.get('rows'):
        out.append('<tr>%s</tr>' % ('<td>&nbsp;</td>' * len(ROW_FIELDS)))
    out += ['<tr><td colspan="11"><span class="lbl">5. Special Instructions:</span><div class="pre">%s</div></td></tr>'
            % br(plan.get('special')),
            '<tr><td colspan="7"><span class="lbl">6. Prepared by (Communications Unit Leader):</span>'
            'Name: %s &nbsp; Position: %s</td><td colspan="4"><span class="lbl">Date/Time:</span>%s</td></tr>'
            % (e(plan.get('prepared_name')), e(plan.get('prepared_position')), e(plan.get('prepared_when'))),
            '<tr><td colspan="11" class="foot">ICS 205 &nbsp;·&nbsp; This plan can change; the radio desk has the '
            'latest.</td></tr>',
            '</table>', '</div>']
    return '\n'.join(out)


# --- saving, versions ----------------------------------------------------------------------------------

def _stamp() -> str:
    return datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%SZ')


def _free_name(folder: str, base: str) -> str:
    """A version name not used yet by either the .md or the .json of any earlier save."""
    n, name = 0, base
    while os.path.exists(os.path.join(folder, name + '.md')) or os.path.exists(os.path.join(folder, name + '.json')):
        n += 1
        name = '%s-%d' % (base, n)
    return name


def _keep(path: str) -> str:
    """Keep the page (and the plan, if saved) as they are now. Returns the version's name (no extension)."""
    folder = os.path.join(_folder(), 'versions')
    name = _free_name(folder, _stamp())
    with open(path, encoding='utf-8') as src, open(os.path.join(folder, name + '.md'), 'w', encoding='utf-8') as dst:
        dst.write(src.read())
    if os.path.isfile(_plan_file()):
        with open(_plan_file(), encoding='utf-8') as src, \
                open(os.path.join(folder, name + '.json'), 'w', encoding='utf-8') as dst:
            dst.write(src.read())
    return name


def _note(what: str, **extra) -> None:
    try:
        with open(os.path.join(_folder(), 'changes.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict({'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                                     'by': session.get('username', ''), 'what': what}, **extra),
                               ensure_ascii=False) + '\n')
    except OSError:
        current_app.logger.exception('could not note a communications plan change')


def _write(path: str, text: str) -> None:
    tmp = path + '.tmp-%s' % secrets.token_hex(4)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(text)
    updates_feed._match_owner(tmp, os.path.dirname(path))
    os.replace(tmp, path)


def _set_line(head: str, rx, line: str) -> str:
    return rx.sub(lambda _m: line, head, count=1) if rx.search(head) else (head + '\n' + line if head else line)


def save(plan: Dict, title: str, shown: bool, pages: str = None) -> str:
    """Write the plan and the page (after keeping both as they were). Returns the kept version's name, or ''
    when nothing changed. Raises ValueError/OSError."""
    path = page_file(pages)
    if not path:
        raise ValueError('the Communications Plan page is not on this server')
    old = open(path, encoding='utf-8').read()
    head, _body = _split(old)
    head = head if head is not None else ''
    if title:
        head = _set_line(head, _TITLE, 'title: %s' % json.dumps(title, ensure_ascii=True))
    head = _set_line(head, _PUBLISHED, 'published: %s' % ('true' if shown else 'false'))
    new = '---\n' + head.strip('\n') + '\n---\n\n' + render(plan) + '\n'
    data = {k: plan.get(k, '') for k in list(HEAD_FIELDS) + ['special', 'rows']}
    try:
        same_plan = json.load(open(_plan_file(), encoding='utf-8')) == data
    except (OSError, ValueError):
        same_plan = False
    if new == old and same_plan:
        return ''
    kept = _keep(path)
    tmp = _plan_file() + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _plan_file())
    _write(path, new)
    return kept


def set_shown(shown: bool, pages: str = None) -> str:
    """13 Nov 2026 (Features card): show or hide the page on the website, nothing else changed.  Keeps the page as
    it was first.  Returns the kept version's name, or '' when nothing changed.  Raises ValueError/OSError."""
    path = page_file(pages)
    if not path:
        raise ValueError('the Communications Plan page is not on this server')
    old = open(path, encoding='utf-8').read()
    head, body = _split(old)
    head = head if head is not None else ''
    head = _set_line(head, _PUBLISHED, 'published: %s' % ('true' if shown else 'false'))
    new = '---\n' + head.strip('\n') + '\n---\n' + body
    if new == old:
        return ''
    kept = _keep(path)
    _write(path, new)
    _note('shown on the website' if shown else 'hidden from the website', version=kept)
    return kept


def versions() -> List[Dict]:
    """Earlier plans that can be put back (newest first): saves that kept a plan (.json), and the very first
    page from before the form (.md with no .json)."""
    folder = os.path.join(_folder(), 'versions')
    seen = {}
    for n in os.listdir(folder):
        m = _NAME_OK.match(n)
        if m:
            key = n.rsplit('.', 1)[0]
            seen.setdefault(key, set()).add(m.group(3))
    def order(key):
        m = re.match(r'^(\d{8}-\d{6}Z)(?:-(\d+))?$', key)
        return (m.group(1), int(m.group(2) or 0))
    out = []
    for key in sorted(seen, key=order, reverse=True)[:VERSIONS_SHOWN]:
        when = datetime.strptime(key[:16], '%Y%m%d-%H%M%SZ').replace(tzinfo=timezone.utc)
        out.append({'name': key, 'when': when.strftime('%d %b %Y %H:%M UTC'),
                    'kind': 'form' if 'json' in seen[key] else 'page'})
    return out


def restore(name: str, pages: str = None) -> str:
    """Put an earlier version back: its plan if it has one (drawn as the form), else its page as it was."""
    if not re.match(r'^\d{8}-\d{6}Z(-\d+)?$', name or ''):
        raise ValueError('that is not one of the kept versions')
    folder = os.path.join(_folder(), 'versions')
    path = page_file(pages)
    if not path:
        raise ValueError('the Communications Plan page is not on this server')
    js, md = os.path.join(folder, name + '.json'), os.path.join(folder, name + '.md')
    if os.path.isfile(js):
        plan = json.load(open(js, encoding='utf-8'))
        page = current(pages)
        return save(plan, page['title'], page['shown'], pages) or name
    if os.path.isfile(md):
        kept = _keep(path)
        _write(path, open(md, encoding='utf-8').read())
        try:
            os.replace(_plan_file(), os.path.join(folder, kept + '.json'))   # the old page is free text again
        except OSError:
            pass
        return kept
    raise ValueError('that version is not here any more')


# --- Manager -------------------------------------------------------------------------------------------

@comms_plan_bp.app_template_global('comms_plan')
def _comms_plan_global():
    try:
        cp = current()
        if cp['available']:
            cp['plan'] = load_plan(cp)
            cp['versions'] = versions()
        cp['fields'] = ROW_FIELDS
        return cp
    except Exception:
        current_app.logger.exception('could not read the communications plan')
        return {'available': False}


def _back():
    return redirect(url_for('manager', tab='updates') + '#commsPlanCard')


@comms_plan_bp.route('/manager/comms-plan', methods=['POST'])
@updates_feed.login_required
def save_route():
    plan = plan_from_form(request.form)
    title = _clean(request.form.get('title'), TITLE_MAX)
    title = re.sub(r'[<>{}]', '', title)
    shown = request.form.get('shown') == 'on'
    if not plan['rows']:
        flash('The plan has no channels, so nothing was changed. (To hide the page, untick "Show on the website".)',
              'error')
        return _back()
    try:
        kept = save(plan, title, shown)
    except (OSError, ValueError) as e:
        current_app.logger.exception('could not save the communications plan')
        flash('The communications plan was not changed: %s.' % e, 'error')
        return _back()
    if not kept:
        flash('No changes to save.', 'info')
        return _back()
    _note('saved', shown=shown, rows=len(plan['rows']), before=kept)
    flash('Communications plan saved (%d channel%s)%s. The earlier one is kept (Earlier versions).'
          % (len(plan['rows']), '' if len(plan['rows']) == 1 else 's',
             '' if shown else ', and hidden from the website'), 'success')
    return _back()


@comms_plan_bp.route('/manager/comms-plan/restore', methods=['POST'])
@updates_feed.login_required
def restore_route():
    name = request.form.get('version', '')
    try:
        kept = restore(name)
    except (OSError, ValueError) as e:
        flash('Nothing was put back: %s.' % e, 'error')
        return _back()
    _note('put back', version=name, before=kept)
    flash('The plan from %s is back on the website. The one it replaced is kept too.' % name[:15], 'success')
    return _back()
