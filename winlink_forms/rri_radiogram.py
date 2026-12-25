"""Building a radiogram, and packing radiograms into a BPQ batch file.

The radiogram format is fixed by RRI/NTS and is described in the RRI Traffic
Operations Aid.  The text substitutions here (period to X, decimal point to R,
@ to ATSIGN and so on) exist because a radiogram has to survive being read
aloud on a phone net and sent by hand in Morse, so it carries a restricted
character set end to end.

The batch file format is the one the RRI Welfare Radiogram Batch File Creator
emits.  It is not a Winlink attachment: it is a script of BPQ32/FBB BBS
commands.  Each message is

    ST <postcode>@NTS<ST> < <originating call>
    <precedence> <CITY> <area> <exchange>
    <preamble>
    <address block>
    BT
    <message text>
    BT
    <signature>
    /EX

``ST`` is the BBS "send traffic" command and ``/EX`` ends message entry, so a
BBS reading the file routes every message independently off its own ``ST``
line.  Nothing downstream needs to know how the file was grouped.
"""

from datetime import datetime
from typing import Dict, List, Optional
import re


MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG',
          'SEP', 'OCT', 'NOV', 'DEC']

# Radiogram texts are counted in groups and sent five groups to a line.
GROUPS_PER_LINE = 5


def format_message_text(text: str) -> str:
    """Convert free text into radiogram-legal groups.

    Punctuation either becomes a spoken group (a sentence-ending period becomes
    X, "@" becomes ATSIGN) or is dropped.  A decimal point becomes R, so
    "146.750" is sent as "146R750".
    """
    text = re.sub(r'(\r\n|\n|\r)', ' ', text or '')
    text = re.sub(r'(\d)\.(\d)', r'\1R\2', text)          # decimal point -> R
    text = re.sub(r'([^\d])\.(\S)', r'\1 DOT \2', text)   # abbreviations, URLs
    text = re.sub(r'([^\d])\.\s', r'\1 X ', text)         # end of sentence
    # X separates sentences; the last one carries no X. The RRI text creator
    # strips a trailing X for the same reason, and the check has to match what
    # is actually sent -- a receiving station uses it to tell whether a group
    # was lost in relay.
    text = re.sub(r'\.\s*$', '', text)
    text = re.sub(r'-', ' DASH ', text)
    text = re.sub(r'\?', ' QUERY ', text)
    text = re.sub(r'@', ' ATSIGN ', text)
    text = text.replace('_', ' UNDERSCORE ')
    text = text.replace('\\', ' BACKSLASH ')
    for ch in ',!:"+;~\'#%()&*<$^{}[]`|=':
        text = text.replace(ch, '')
    text = text.replace('>', ' ')
    text = ' '.join(text.split()).upper()
    return text.strip()


def format_phone(phone: str) -> str:
    """Return a ten-digit phone as "NNN NNN NNNN", or "" if it is not one.

    A leading long-distance 1 is dropped.  Anything that is not ten digits is
    discarded rather than sent: a half-remembered number costs a delivering
    station a wasted call, and the message can still be delivered on the
    address.
    """
    digits = re.sub(r'\D', '', phone or '')
    if digits.startswith('1') and len(digits) == 11:
        digits = digits[1:]
    if len(digits) != 10:
        return ''
    return f'{digits[:3]} {digits[3:6]} {digits[6:]}'


def format_email(email: str) -> str:
    """Spell an email address the way it has to be read on the air."""
    spoken = ((email or '')
              .replace('@', ' ATSIGN ')
              .replace('.', ' DOT ')
              .replace('_', ' UNDERSCORE ')
              .replace('-', ' DASH ')
              .replace('/', ' SLASH '))
    return ' '.join(spoken.upper().split())


def strip_punctuation(text: str) -> str:
    """Clean a name, street or city for the address block."""
    text = re.sub(r'(\r\n|\n|\r)', ' ', text or '')
    for ch in ',.-?!:@"\\+;~\'#%()&*<$^{}[]`|=':
        text = text.replace(ch, ' ' if ch in '.-' else '')
    text = text.replace('>', ' ')
    return ' '.join(text.split()).upper()


def count_check(formatted_text: str) -> int:
    """The check is the number of groups in the message body."""
    return len(formatted_text.split()) if formatted_text else 0


def wrap_groups(formatted_text: str, per_line: int = GROUPS_PER_LINE) -> str:
    """Lay the message out five groups to a line, as sent."""
    groups = formatted_text.split()
    lines = [' '.join(groups[i:i + per_line])
             for i in range(0, len(groups), per_line)]
    return '\n'.join(lines)


def build_preamble(seq: int, precedence: str, callsign: str, check: int,
                   place: str, when: datetime, include_time: bool = True) -> str:
    """Assemble the preamble line.

    ``when`` is the time the *sender* filed the message, not the time the
    radiogram was typed.  In a busy intake those can be hours apart, and the
    filing time is the one that matters to the addressee.
    """
    parts: List[str] = [str(seq), precedence.strip().upper(), callsign.strip().upper(),
                        str(check), place.strip().upper()]
    if include_time:
        parts.append(f'{when.hour:02d}{when.minute:02d}Z')
    parts.append(f'{MONTHS[when.month - 1]} {when.day}')
    return ' '.join(p for p in parts if p)


def build_address_block(addressee: Dict[str, str]) -> str:
    """The addressee lines, between the preamble and the first BT.

    Order is fixed: name, street, city/state/postcode, phone, email, op note.
    A missing phone is stated as NO PHONE rather than omitted, so a delivering
    station knows the number is absent rather than lost in relay.
    """
    lines = [strip_punctuation(addressee.get('name', ''))]

    street = strip_punctuation(addressee.get('address', ''))
    if street:
        lines.append(street)

    city = strip_punctuation(addressee.get('city', ''))
    lines.append(' '.join(x for x in [city, addressee.get('state', ''),
                                      addressee.get('zip', '')] if x).strip())

    phone = format_phone(addressee.get('phone', ''))
    ext = re.sub(r'\D', '', addressee.get('phone_ext', '') or '')
    if phone:
        lines.append(f'{phone} EXT {ext}' if ext else phone)
    else:
        lines.append('NO PHONE')

    email = format_email(addressee.get('email', ''))
    if email:
        lines.append(email)

    op_note = strip_punctuation(addressee.get('op_note', ''))
    if op_note:
        lines.append(f'OP NOTE {op_note}')

    return '\n'.join(line for line in lines if line)


def build_radiogram(record: Dict) -> str:
    """Render one queued message as a BPQ batch entry.

    ``record`` is a queue record as written by ``rri_store``; everything the
    entry needs has already been resolved and validated by then.
    """
    route = record['route']
    addressee = record['addressee']
    call = record['origin']['callsign'].upper()
    precedence = record['precedence'].upper()

    st_line = f"ST {route['zip']}@{route['nts']} < {call}"

    # The summary line carries the destination city and the phone's area code
    # and exchange, which is what a BBS operator scans when triaging a batch.
    phone = format_phone(addressee.get('phone', ''))
    phone_part = f'{phone[:3]} {phone[4:7]}' if phone else 'NO PHONE'
    city = strip_punctuation(addressee.get('city', ''))
    # Routine carries no precedence word on this line: Steve's RRI Radiogram
    # Batch Loader reads the precedence of the whole file from here and takes a
    # line starting with the city as Routine. TEST W stays "TEST W".
    line_prec = '' if precedence == 'R' else precedence
    summary_line = ' '.join(x for x in (line_prec, city, phone_part) if x)

    filed = datetime.fromisoformat(record['filed_utc'])
    preamble = build_preamble(
        seq=record['seq'],
        precedence=precedence,
        callsign=call,
        check=record['check'],
        place=record['origin']['place'],
        when=filed,
    )

    body = wrap_groups(record['formatted_text'])
    signature = strip_punctuation(record['signature'])

    return '\n'.join([
        st_line,
        summary_line,
        preamble,
        # A ZIP borrowed from the state capital is for routing (the ST line above),
        # not the addressee's address, so it stays out of the address block.
        build_address_block({**addressee, 'state': route['state'],
                             'zip': '' if route.get('zip_assumed') else route['zip']}),
        'BT',
        body,
        'BT',
        signature,
        '/EX',
    ])


def _region_key(region: str):
    """RRI-Region2 before RRI-Region10; anything without a number after them."""
    found = re.search(r'(\d+)', region or '')
    return (0, int(found.group(1)), region) if found else (1, 0, region or '')


def batch_order(records: List[Dict]) -> List[Dict]:
    """The order messages are written into a batch file.

    By region, then state, so the file reads in order for the operator who
    takes it (one precedence per file, regions mixed).  Inside a state, filing
    order, with the message number as the tiebreaker for any filed in the same
    second.
    """
    def key(r):
        route = r.get('route') or {}
        return (_region_key(route.get('region') or ''), route.get('state') or '',
                r.get('filed_utc', ''), r.get('seq', 0))
    return sorted(records, key=key)


def build_batch(records: List[Dict]) -> str:
    """Join rendered radiograms into one batch file, in ``batch_order``.

    Every radiogram ends with /EX: Steve's loader counts the radiograms by it.

    CRLF throughout, applied once at the end: the file is fed to a BBS over a
    Telnet session, where a bare LF is not a line ending.
    """
    ordered = batch_order(records)
    text = '\n\n'.join(build_radiogram(r) for r in ordered) + '\n'
    return text.replace('\r\n', '\n').replace('\n', '\r\n')
