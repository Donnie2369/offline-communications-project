"""Clear Waiting to Send, on the Clear out old records card (2026-10-29).

One button for test clutter: deletes every message still on Waiting to Send, public and served-agency alike,
exactly as pressing each Delete button would (agency_queue.delete_public_file / delete_agency_file): taken back
out of Pat or its batch, recorded on Sent Messages, and logged, so each shows in the ICS-309 as
"DELETED by <who> (<reason>): will not be sent".  Only messages waiting to send; nothing already sent, collected
or carried on a USB stick is touched.

Two steps: the first press lists exactly what would go (the second confirmation, in plain words); the second
deletes only the messages on that list, so anything filed in between is kept.
"""
import hashlib
from typing import Dict, List

from flask import session

DEFAULT_REASON = 'Test messages cleared'


def _public_label(m: Dict) -> str:
    seq = m.get('seq')
    return 'Message %s for %s' % (seq if seq is not None else '(no number)', m.get('to') or 'unknown')


def items() -> Dict:
    """{'items': [{'kind', 'key', 'label', 'seq'}], 'not_listed': n} for everything on Waiting to Send now.
    The same lists the tab draws.  'not_listed': held messages with no saved form (dropped by hand there)."""
    import agency_queue
    import handoff_view
    import outbox_view
    o = outbox_view.outgoing(outbox_view.waiting())
    out: List[Dict] = []
    seen = set()

    def add(kind, key, label, seq=None):
        if key and (kind, key) not in seen:
            seen.add((kind, key))
            out.append({'kind': kind, 'key': key, 'label': label, 'seq': seq})

    for m in agency_queue.agency_rows(o.get('by_hand') or []):
        who = ' '.join(x for x in (m.get('first'), m.get('last')) if x) or 'unknown'
        add('agency', m.get('filename'), 'Served-agency %s from %s' % (m.get('form') or 'form', who))
    publics = []
    for g in o.get('queued') or []:
        publics += g.get('messages') or []
    publics += handoff_view.handoff_waiting()
    for r in o.get('ready') or []:
        if r.get('kind') == 'Public message':
            publics.append(r)
        elif r.get('kind') != 'Served agency or other':
            publics += r.get('messages') or []
    not_listed = 0
    for m in o.get('held') or []:
        if m.get('file'):
            publics.append(m)
        else:
            not_listed += 1
    for m in publics:
        add('public', m.get('file'), _public_label(m), m.get('seq'))
    out.sort(key=lambda i: (i['kind'] != 'public', i['seq'] if isinstance(i['seq'], int) else 10 ** 9, i['label']))
    return {'items': out, 'not_listed': not_listed}


def token(listed: List[Dict]) -> str:
    """A short fingerprint of the list the admin was shown."""
    text = '\n'.join('%s:%s' % (i['kind'], i['key']) for i in listed)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]


def clear(keys: List[str], by: str, why: str) -> Dict:
    """Delete the listed messages ('kind:key' strings) that are still waiting.  Returns counts and problems."""
    import agency_queue
    now = {'%s:%s' % (i['kind'], i['key']): i for i in items()['items']}
    done, failed, gone = [], [], 0
    for k in keys:
        item = now.get(k)
        if item is None:
            gone += 1                                   # sent, collected or deleted since the list was shown
            continue
        if item['kind'] == 'agency':
            ok, msg = agency_queue.delete_agency_file(item['key'], by, why)
        else:
            ok, msg = agency_queue.delete_public_file(item['key'], by, why)
        (done if ok or ok is None else failed).append((item['label'], msg))
    kept = len([k for k in now if k not in set(keys)])
    return {'deleted': len(done), 'failed': failed, 'gone': gone, 'kept_new': kept}


def remember_reason(text: str) -> str:
    why = ' '.join((text or '').split())[:200] or DEFAULT_REASON
    session['clear_waiting_reason'] = why
    return why


def reason() -> str:
    return session.get('clear_waiting_reason') or DEFAULT_REASON
