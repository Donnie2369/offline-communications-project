"""Hand a radiogram straight to a BPQ mail server over SMTP.

BPQMail has an SMTP listener, and it gives NTS treatment to anything addressed
``<zip>@nts<st>`` or ``<zip>@nts<st>.nts`` -- the trailing ``.nts`` is there so
that mail clients which insist on a dot in the domain can be used, and BPQMail
strips it.  Once filed, BPQMail routes the message itself by longest-prefix
match on the ZIP against its forwarding table.

That makes the whole custom transport unnecessary.  Instead of building batch
files, spooling them and having an agent collect them, the server sends an
email; BPQ does the routing, the queuing and the store-and-forward, which is
what a BBS has always been for.

The ``.nts`` suffix is used here on purpose: a bare ``98101@ntswa`` is not a
valid domain and some SMTP paths reject it.

Sources:
  https://www.cantab.net/users/john.wiseman/Documents/NTSFacilities.html
  https://www.cantab.net/users/john.wiseman/Documents/MailServer.html
"""

import smtplib
from datetime import datetime
from email.message import EmailMessage
from typing import Dict, Tuple

import rri_radiogram as rg


def nts_address(route: Dict) -> str:
    """The NTS mailbox for a destination: 98101 + WA -> 98101@ntswa.nts"""
    return f"{route['zip']}@nts{route['state']}.nts".lower()


def build_subject(record: Dict) -> str:
    """The subject line a traffic handler expects to see in a message list.

    ``QTC 1 W`` says one message, precedence Welfare; the town and state say
    where it is going, which is what an operator scans a listing for.
    """
    addressee = record['addressee']
    parts = ['QTC 1', record['precedence'].upper(),
             rg.strip_punctuation(addressee.get('city', '')),
             record['route']['state'], record['route']['zip']]
    return ' '.join(p for p in parts if p)


def build_body(record: Dict) -> str:
    """The radiogram itself, without the BBS ``ST``/``/EX`` wrapper.

    Those two lines are message-entry commands for a BBS terminal session.
    Over SMTP the envelope carries the same information, so including them
    would put two stray lines in the message text.
    """
    route = record['route']
    filed = record['filed_utc']

    preamble = rg.build_preamble(
        seq=record['seq'],
        precedence=record['precedence'],
        callsign=record['origin']['callsign'],
        check=record['check'],
        place=record['origin']['place'],
        when=datetime.fromisoformat(filed),
    )
    address_block = rg.build_address_block(
        {**record['addressee'], 'state': route['state'], 'zip': route['zip']})

    return '\r\n'.join([
        preamble,
        address_block,
        'BT',
        rg.wrap_groups(record['formatted_text']),
        'BT',
        rg.strip_punctuation(record['signature']),
        'AR',
    ])


def submit(record: Dict, cfg: Dict) -> Tuple[bool, str]:
    """Send one radiogram to BPQMail. Returns (ok, detail).

    Every failure is reported rather than raised: the caller leaves the message
    in the pending queue and tries again later, which is the right answer
    whether BPQ is down, restarting, or simply not up yet.
    """
    to_addr = nts_address(record['route'])
    message = EmailMessage()
    message['From'] = cfg['from_addr']
    message['To'] = to_addr
    message['Subject'] = build_subject(record)
    message.set_content(build_body(record))

    try:
        with smtplib.SMTP(cfg['host'], int(cfg['port']), timeout=int(cfg.get('timeout', 30))) as smtp:
            if cfg.get('user'):
                smtp.login(cfg['user'], cfg.get('password', ''))
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as e:
        return False, f'{type(e).__name__}: {e}'
    return True, f'submitted to {to_addr} via {cfg["host"]}:{cfg["port"]}'
