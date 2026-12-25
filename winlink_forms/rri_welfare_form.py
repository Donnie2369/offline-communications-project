"""A public message as the RRI Welfare Radiogram form would submit it (2026-10-20).

The owner: the public fills in our short form; in single mode their answers go into the
Winlink "RRI Welfare Radiogram" form exactly as an operator's filled-in form would submit,
with what the public is not asked (precedence, station, place, number, date and time)
taken from the Manager's Public tab and the moment they pressed Send.  Nothing is made up.

This mirrors the form's own script (``puttogether()`` in RRI Welfare Radiogram.html,
v. 2.7, forms 1.1.20.0-1.1.22.0):

* preamble  ``[SVC]<number> <precedence> [<HX>] <station> <check> <place> <HHMMZ> <MON D>``
* address   name / [street] / ``CITY ST ZIP [country]`` / [phone [EXT n]] / [email] /
            [``OP NOTE ...``], then ``BT``
* text, ``BT``, signature, ``AR``
* subject   ``QTC 1 <precedence> <CITY> <ST> FROM <SIGNATURE>`` (the form warns never to
            change it: the RRI server reads it)
* Cc        ``RRI-ARCHIVE`` only when sent to an RRI-Region address; ours go to FORMSERVER
* the template adds "Express Sending Station" and "Template Version" under the text

Where we differ from the form, on purpose:
* trailing spaces the form leaves at line ends are trimmed;
* the phone is typed as NNN NNN NNNN (how an operator keys it), so a valid number is never cut short;
* an email, street or op note longer than the form's box is kept whole, not cut (it would not deliver);
* Quebec is written PQ (the NTS way) before it is typed in.

17 Nov 2026: every answer is now typed into its box exactly as the form takes it (``type_box``: the
form's own key handlers, refused keys and maximum lengths, then the text set out five groups to a
line by the form's fix()).  tests/test_welfare_matches_form_20261117.py runs Winlink's real form
next to ours on every release and fails on any other difference.
"""

import os
import re
from datetime import datetime, timezone
from typing import Dict, Optional

import rri_radiogram as rg

TEMPLATE_NAME = 'RRI Welfare Radiogram.txt'
FORM_NAME = 'RRI Welfare Radiogram.html'
MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']


# --------------------------------------------------------------------------- the installed form

def find(root: str, name: str) -> Optional[str]:
    """Library-relative path of a file in the forms library, e.g. the template."""
    for dirpath, _, files in os.walk(root or ''):
        if name in files:
            return os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, '/')
    return None


def template_version(root: str) -> str:
    """The form's own hidden ``Templateversion`` value, e.g. 'RRI Welfare Radiogram v. 2.7'.

    '' when the form is not installed: we never invent one.
    """
    rel = find(root, FORM_NAME)
    if not rel:
        return ''
    try:
        with open(os.path.join(root, rel), 'r', encoding='utf-8', errors='ignore') as f:
            page = f.read()
    except OSError:
        return ''
    m = re.search(r'<input[^>]*name="Templateversion"[^>]*>', page, re.I)
    if not m:
        return ''
    v = re.search(r'value="([^"]*)"', m.group(0))
    return ' '.join(v.group(1).split()) if v else ''


# --------------------------------------------------------------------------- typing into the form (17 Nov 2026)
#
# The project team (17 Nov): the server must do exactly what the form does.
# The form cleans each box as it is typed: a handler runs after every key (onkeyup), some keys are
# refused (onkeypress), the browser stops at the box's maxlength, then onchange and onblur run.  The
# functions below are the form's own (RRI Welfare Radiogram v. 2.7, forms 1.1.22.0), copied line for
# line; type_box() types an answer the same way.  tests/test_welfare_matches_form_20261117.py runs the
# real form next to it on every release.

_JS_DIGIT, _JS_NONDIGIT = '[0-9]', '[^0-9]'


def js_fixpunct(n: str) -> str:
    """The form's fixpunct()."""
    n = re.sub(r'([0-9])\.([0-9])', r'\1R\2', n)
    n = re.sub(r'DASH ([0-9])', r'M\1', n)
    n = re.sub(r'(\r\n|\n|\r)', ' ', n)
    n = re.sub(r'([^0-9])\.(\S)', r'\1 dot \2', n)
    n = re.sub(r'([^0-9])\.\s', r'\1 X ', n)
    n = n.replace(',', '').replace('-', ' DASH ').replace('?', ' QUERY ').replace('!', '').replace(':', '')
    n = n.replace('@', ' ATSIGN ').replace('"', '').replace('\\', ' BACKSLASH ')
    for ch in '+;~':
        n = n.replace(ch, '')
    n = n.replace('_', ' UNDERSCORE ')
    for ch in "'#%()&*":
        n = n.replace(ch, '')
    n = n.replace('>', ' ')
    for ch in '<$^{}[]\\`|=':
        n = n.replace(ch, '')
    return re.sub(r'\s+', ' ', n)


def js_strippunct(n: str) -> str:
    """The form's Strippunct() (names, place, city, state, country, signature: full stops are kept)."""
    n = re.sub(r'(\r\n|\n|\r)', ' ', n)
    for ch in ',-?!:@"\\+;~':
        n = n.replace(ch, '')
    n = n.replace('_', ' UNDERSCORE ')
    for ch in "'#%()&*":
        n = n.replace(ch, '')
    n = n.replace('>', ' ')
    for ch in '<$^{}[]\\`|=':
        n = n.replace(ch, '')
    return re.sub(r'\s+', ' ', n)


def js_fixemail(n: str) -> str:
    """The form's fixemail() (onchange of the email box)."""
    n = re.sub(r'(\r\n|\n|\r)', ' ', n)
    n = n.replace('.', ' DOT ').replace('@', ' ATSIGN ').replace('  ', ' ')
    return n.replace('/', ' SLASH ').replace('_', ' UNDERSCORE ')


def js_fixphone(ph: str) -> str:
    """The form's fixphone() (onchange of the phone box)."""
    n = re.sub(r'[^\d ]', '', ph).replace('-', '').replace(' ', '').replace('.', '')
    if n.startswith('1'):
        n = n[1:]
    return n[0:3] + ' ' + n[3:6] + ' ' + n[6:10]


def js_rws(s: str) -> str:
    """The form's RWS() (onchange of the message box; its first line has no effect in the form)."""
    t = re.sub(r'\.+$', '', s)
    return t.replace('.', ' X ').strip()


def _addthis(i: int) -> str:
    return '\n' if (i + 1) % 5 == 0 else ' '


def js_fix(text: str) -> str:
    """The form's fix(): the message text cleaned and set out five groups to a line, upper case."""
    s = js_fixpunct(text).strip()
    if s[-2:] == ' X':
        s = s[:-2]
    s = s.strip()
    return ''.join(w + _addthis(i) for i, w in enumerate(s.split(' '))).upper()


def _number_key(ch: str) -> bool:      # isNumberKey(): digits, space, - . /
    c = ord(ch)
    return not (c > 32 and (c < 45 or c > 57))


# box: (maxlength, key allowed?, after every key, onchange, onblur)
_UP = str.upper
BOX_RULES = {
    'place': (25, None, js_strippunct, lambda v: v.upper().replace('.', ' '), None),
    'To1': (35, None, js_strippunct, _UP, _UP),
    'Address': (75, None, js_fixpunct, lambda v: v.upper().replace('.', ''), _UP),
    'City': (50, None, js_strippunct, lambda v: v.upper().replace('.', ''), _UP),
    'State': (2, None, js_strippunct, _UP, _UP),
    'ZIP': (12, lambda ch: ch != ' ', None, _UP, None),
    'country': (25, None, js_strippunct, _UP, _UP),
    'HPhone': (12, _number_key, None, lambda v: js_fixphone(v).upper(), None),
    'PhoneExtention': (5, _number_key, None, None, lambda v: re.sub(r'[^\d ]', '', v)),
    'Email': (65, None, js_fixpunct, js_fixemail, _UP),
    'Opnote1': (70, None, js_fixpunct, lambda v: v.upper().replace('.', ''), _UP),
    'MessageTXT': (None, None, js_fixpunct, lambda v: js_fix(js_rws(v)), None),
    'Sig': (40, None, js_strippunct, None, _UP),
}


# Boxes where the form's length limit would cut off what makes delivery possible (a long email or
# street, after "." becomes " dot "): those are kept whole, the one place we knowingly differ.
NEVER_CUT = ('Email', 'Address', 'Opnote1')


def type_box(box: str, text: str) -> str:
    """What the form's box holds after an operator types this answer into it ('' stays '')."""
    text = str(text or '')
    if not text:
        return ''
    maxlen, allowed, keyup, change, blur = BOX_RULES[box]
    if box in NEVER_CUT:
        maxlen = None
    v = ''
    for ch in text:
        if allowed and not allowed(ch):
            continue
        if maxlen is not None and len(v) >= maxlen:
            continue
        v += ch
        if keyup:
            v = keyup(v)
    if v == '':
        return ''                  # every key refused: the box never changed, so onchange never fires
    if change:
        v = change(v)
    if blur:
        v = blur(v)
    return v


# --------------------------------------------------------------------------- the form's cleanup

def strip_like_form(text: str) -> str:
    """The form's Strippunct() for names, city, state and signature, then upper case."""
    text = re.sub(r'(\r\n|\n|\r)', ' ', text or '')
    for ch in ',-?!:@"\\+;~\'#%()&*<$^{}[]`|=':
        text = text.replace(ch, '')
    text = text.replace('_', ' UNDERSCORE ').replace('>', ' ')
    return ' '.join(text.split()).upper()


def city_like_form(text: str) -> str:
    """City: Strippunct, and the form's onchange also removes full stops."""
    return ' '.join(strip_like_form(text).replace('.', '').split())


def fixpunct_like_form(text: str) -> str:
    """The form's fixpunct(), as it ends up after typing (it runs on every key press).

    Our shared radiogram cleanup does the same conversions; since forms 1.1.18 the form also turns
    "DASH" before a number into "M" ("-5" -> "M5"), marked "test" in the form, so it is copied here.
    """
    return re.sub(r'DASH (\d)', r'M\1', rg.format_message_text(text))


def street_like_form(text: str) -> str:
    """Street: the form's fixpunct() as typed, then full stops removed and upper case."""
    return ' '.join(fixpunct_like_form(text).replace('.', ' ').split())


def phone_like_form(phone: str) -> str:
    """The form's fixphone(): digits only, a leading 1 dropped, 'NNN NNN NNNN'; '' if under 10."""
    digits = re.sub(r'\D', '', phone or '')
    if digits.startswith('1'):
        digits = digits[1:]
    if len(digits) < 10:
        return ''
    digits = digits[:10]
    return '%s %s %s' % (digits[:3], digits[3:6], digits[6:10])


def email_like_form(email: str) -> str:
    """The form's fixpunct() as typed then fixemail(): spoken punctuation, upper case."""
    return rg.format_email(email)


def check_like_form(text: str) -> str:
    """The form's wordcount(): number of groups, 'ARL ' in front when an ARL text is used."""
    t = ' '.join((text or '').split())
    count = len(t.split(' ')) if t else 0
    first = re.search(r'ARL ', t, re.I)
    inner = re.search(r' ARL ', t, re.I)
    arl = 'ARL ' if (first and first.start() == 0) or (inner and inner.start() > 1) else ''
    return arl + str(count)


def archive_cc(send_to: str) -> str:
    """The form's rule: Cc RRI-ARCHIVE when sent to an RRI-Region address (or WH6FQE)."""
    if 'RRI-Region' in (send_to or '') or (send_to or '').startswith('WH6FQE'):
        return 'RRI-ARCHIVE'
    return ''


# --------------------------------------------------------------------------- building it

def _utc(record: Dict) -> datetime:
    filed = datetime.fromisoformat(str(record['filed_utc']).replace('Z', '+00:00'))
    if filed.tzinfo is None:
        filed = filed.replace(tzinfo=timezone.utc)
    return filed.astimezone(timezone.utc)


def _state(record: Dict) -> str:
    state = strip_like_form((record.get('route') or {}).get('state') or '')
    return 'PQ' if state == 'QC' else state                     # the forms write Quebec as PQ


def _zip(record: Dict) -> str:
    """The postal code as given; the form asks for 00000 when it is not known."""
    route = record.get('route') or {}
    if route.get('zip_assumed') or not route.get('zip'):
        return '00000'
    return str(route.get('zip'))


def boxes(record: Dict, send_to: str, sender: str, template_ver: str) -> Dict[str, str]:
    """Every box of the form, filled as the operator's form would be at Submit.

    17 Nov 2026: each answer is typed into its box the way the form takes it (type_box: the form's
    own key handlers and maximum lengths), so the loadable file and the message match the form exactly.
    """
    a = record.get('addressee') or {}
    when = _utc(record)
    text = type_box('MessageTXT', record.get('message_text') or record.get('formatted_text') or '')
    out = {
        'SVC': '',
        'SeqNum': str(int(record['seq'])),
        'Priority': str(record.get('precedence') or '').strip().upper(),
        'Instructions': 'NONE',
        'H_Info': '',
        'Callsign': str((record.get('origin') or {}).get('callsign') or '').strip().upper(),
        'check': check_like_form(text),
        'place': type_box('place', str((record.get('origin') or {}).get('place') or '')),
        'Time1': when.strftime('%H%MZ'),
        'Date': '%s %d' % (MONTHS[when.month - 1], when.day),
        'To1': type_box('To1', a.get('name', '')),
        'Address': type_box('Address', a.get('address', '')),
        'City': type_box('City', a.get('city', '')),
        'State': type_box('State', _state(record)),
        'ZIP': type_box('ZIP', _zip(record)),
        'country': '',
        # typed the way an operator keys a number in (NNN NNN NNNN), so a valid number written
        # "1-555-123-4567" is never cut by the form's 12-character box and dropped
        'HPhone': type_box('HPhone', rg.format_phone(a.get('phone', ''))),
        'PhoneExtention': type_box('PhoneExtention', a.get('phone_ext', '') or ''),
        'Email': type_box('Email', a.get('email', '')),
        'Opnote1': type_box('Opnote1', a.get('op_note', '')),
        'MessageTXT': text,
        'Sig': type_box('Sig', record.get('signature', '')),
        'Mailthisto': send_to,
        'Templateversion': template_ver,
        'MsgSender': sender,
    }
    out['check2'] = out['check']
    out['ArchiveThis'] = archive_cc(send_to)
    out['MsgToSend'] = message_text(out)
    phone = _phone_line_value(out.get('HPhone', ''))
    res = phone.split(' ')
    out['FinalPhone'] = (res[0] + ' ' + (res[1] if len(res) > 1 else '')) if phone else ' '
    state = out['State'] if len(out['State']) >= 2 else ''
    out['Subjectline'] = 'QTC 1 ' + out['Priority'] + ' ' + out['City'] + ' ' + state + ' FROM ' + out['Sig']
    return out


def _phone_line_value(a6: str) -> str:
    """puttogether(): a phone with 1 to 9 digits is left out of the message."""
    n = re.sub(r'[^\d ]', '', a6 or '').replace(' ', '')
    return '' if 0 < len(n) < 10 else (a6 or '')


def message_text(b: Dict[str, str]) -> str:
    """MsgToSend, line for line as the form's puttogether() builds it (line ends trimmed)."""
    instructions = '' if b.get('Instructions', 'NONE') in ('', 'NONE') else b['Instructions'] + ' '
    seq = re.sub(r'^0+', '', b.get('SeqNum', ''))
    preamble = '%s%s %s %s%s %s %s %s %s' % (b.get('SVC', ''), seq, b['Priority'], instructions, b['Callsign'],
                                             b['check'], b['place'], b['Time1'], b['Date'])
    lines = [' '.join(preamble.split()), b['To1']]
    if b.get('Address'):
        lines.append(b['Address'])
    state = b['State'] if len(b.get('State', '')) >= 2 else ''
    lines.append(b['City'] + ' ' + state + ' ' + b['ZIP'] + ' ' + b.get('country', ''))
    phone = _phone_line_value(b.get('HPhone', ''))
    if phone:
        ext = (' EXT ' + b['PhoneExtention']) if b.get('PhoneExtention') else ''
        lines.append(phone + ' ' + ext)
    if b.get('Email'):
        lines.append(b['Email'])
    if b.get('Opnote1'):
        lines.append('OP NOTE ' + b['Opnote1'])
    lines += ['BT', b['MessageTXT'].strip(), 'BT', b['Sig'], 'AR']
    return '\n'.join(line.rstrip() for line in '\n'.join(lines).split('\n'))


# --------------------------------------------------------------------------- will a forms library still work?

# The boxes we fill and the template lines we rely on.
REQUIRED_BOXES = ('SeqNum', 'Priority', 'Callsign', 'check', 'place', 'Time1', 'Date', 'To1', 'Address', 'City',
                  'State', 'ZIP', 'HPhone', 'PhoneExtention', 'Email', 'Opnote1', 'MessageTXT', 'Sig',
                  'Mailthisto', 'ArchiveThis', 'Subjectline', 'MsgToSend', 'Templateversion')
REQUIRED_TEMPLATE = ('<var Subjectline>', '<var Mailthisto>', '<var MsgToSend>')
# Fingerprints of the form's own scripts that this module copies, from every release checked
# (forms 1.0.250.0 of Apr 2024 to 1.1.22.0 of Sep 2026).  A new fingerprint means Winlink changed
# how the form builds the message, so ours may no longer match it.
KNOWN_SCRIPTS = {
    'puttogether': {'35ba606f54'},
    'fixpunct': {'7ab614ea07', 'fd43850ae7'},
    'Strippunct': {'b44fdd56b3'},
    'fixphone': {'a3168179b3'},
    'wordcount': {'1f567357ef', 'af93423c3e'},
}


def _script_fingerprint(page: str, name: str) -> str:
    import hashlib
    m = re.search(r'function\s+%s\s*\([^)]*\)\s*\{' % re.escape(name), page)
    if not m:
        return ''
    k, depth = page.find('{', m.start()), 0
    while k < len(page):
        depth += (page[k] == '{') - (page[k] == '}')
        if depth == 0:
            break
        k += 1
    body = re.sub(r'\s+', '', re.sub(r'//[^\n]*', '', page[m.start():k + 1]))
    return hashlib.sha1(body.encode('utf-8', 'ignore')).hexdigest()[:10]


def priority_options(root: str) -> list:
    """The precedences the installed form offers (R, EMERGENCY, P, W, TEST P, TEST W today)."""
    rel = find(root, FORM_NAME)
    if not rel:
        return []
    with open(os.path.join(root, rel), 'r', encoding='utf-8', errors='ignore') as f:
        page = f.read()
    start = page.find('name="Priority"')
    if start < 0:
        return []
    return re.findall(r'<option[^>]*value="([^"]*)"', page[start:page.find('</select>', start)])


def library_check(root: str) -> dict:
    """Would single public messages still work with the forms library at ``root``?

    {'problems': [...]}: single messages would fail or be wrong; the update is not installed.
    {'warnings': [...]}: they still go out, but the form changed in a way to test.
    """
    problems, warnings = [], []
    tpl, page_rel = find(root, TEMPLATE_NAME), find(root, FORM_NAME)
    if not tpl:
        problems.append('the RRI Welfare Radiogram template (%s) is missing' % TEMPLATE_NAME)
    else:
        with open(os.path.join(root, tpl), 'r', encoding='utf-8', errors='ignore') as f:
            ttext = f.read()
        lost = [v for v in REQUIRED_TEMPLATE if v not in ttext]
        if lost:
            problems.append('the RRI Welfare Radiogram template no longer has %s' % ', '.join(lost))
    if not page_rel:
        problems.append('the RRI Welfare Radiogram form page (%s) is missing' % FORM_NAME)
        return {'problems': problems, 'warnings': warnings}
    with open(os.path.join(root, page_rel), 'r', encoding='utf-8', errors='ignore') as f:
        page = f.read()
    names = set(re.findall(r'name="([^"]+)"', page))
    gone = [b for b in REQUIRED_BOXES if b not in names]
    if gone:
        problems.append('boxes we fill are no longer on the form: %s' % ', '.join(gone))
    if not template_version(root):
        problems.append('the form no longer has a version box (Templateversion)')
    try:
        import rri_regions
        if not rri_regions.parse(page):
            problems.append('the RRI region table could not be read from the form')
    except Exception:
        problems.append('the RRI region table could not be read from the form')
    changed = [n for n, known in KNOWN_SCRIPTS.items() if _script_fingerprint(page, n) not in known]
    if changed:
        warnings.append('the RRI Welfare Radiogram changed how it builds the message (%s); check that a test '
                        'single message still matches the form, or put the previous forms back'
                        % ', '.join(changed))
    return {'problems': problems, 'warnings': warnings}
