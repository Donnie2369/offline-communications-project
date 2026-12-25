"""'Note for delivery' on the public message form (2026-10-24).

A drop-down of the delivery notes NTS operators actually write, plus "Other" (typed, at most OTHER_MAX
characters).  The chosen note goes in the radiogram's address block as ``OP NOTE <note>``.

Sources (research 2026-10-24, kept in the project notes as delivery-note-options):
  * NTS 2.0 Traffic Delivery Standard (https://nts2.arrl.org/nts-2-0-traffic-delivery-standard/): a phone
    call, text or in-person contact delivers a welfare message; a voicemail only if the greeting confirms
    the name; a text or e-mail only once the addressee replies.  Mailing a postcard is NOT allowed for
    Welfare messages, so it is not offered.
  * Published OP NOTE examples are short, capital letters, no punctuation (e.g. OP NOTE WORKDAY ONLY).
    No official list or length limit exists; OTHER_MAX = the longest option (35 characters).
  * ARRL/RRI Handling Instructions (HX) are a different thing (they go in the preamble) and are not offered
    to the public.
"""
import re

# (value written in the radiogram, label the public sees)
OPTIONS = [
    ('TEXT PREFERRED', 'Text message is best'),
    ('EMAIL PREFERRED', 'E-mail is best'),
    ('CALL ONLY NO TEXT', "Phone call only, please don't text"),
    ('NO VOICEMAIL', "Please don't leave a voicemail"),
    ('CALL 8 AM TO 8 PM ONLY', 'Call between 8 AM and 8 PM only'),
    ('WORKDAY ONLY', 'Weekdays / work hours only'),
    ('HEARING IMPAIRED TEXT OR EMAIL ONLY', 'Deaf or hard of hearing: text or e-mail only'),
    ('ADDRESSEE SPEAKS SPANISH', 'They speak Spanish'),
    ('ANY HOUSEHOLD MEMBER MAY ACCEPT', 'Anyone in the household may take the message'),
]
OTHER = 'OTHER'
OTHER_MAX = max(len(v) for v, _l in OPTIONS)        # 35
_ALLOWED = re.compile(r'[^A-Z0-9 /]+')


def clean_other(text: str) -> str:
    """Upper case, letters/digits/space and '/' only, single spaces, at most OTHER_MAX characters."""
    text = _ALLOWED.sub(' ', str(text or '').upper())
    return ' '.join(text.split())[:OTHER_MAX].strip()


def resolve(form) -> str:
    """The note to send, from the form: a listed choice, 'Other' + the typed text, or an older free-text
    note (forms filled in before 2026-10-24 and the operators' own edit page)."""
    choice = str(form.get('op_note') or '').strip()
    if choice.upper() == OTHER:
        return clean_other(form.get('op_note_other'))
    for value, _label in OPTIONS:
        if choice.upper() == value:
            return value
    return choice


# The radiogram's OP NOTE box (RRI Welfare Radiogram "Opnote1") holds 70 characters.
OPNOTE_MAX = 70


def with_site(note: str, site: str) -> str:
    """The OP NOTE with this site's name (2026-10-28, "This site"): "TEXT PREFERRED X FROM RANCHO SIMI PARK
    SHELTER" (X is the radiogram's full stop).  The sender's delivery note always wins: if both do not fit in 70,
    the site is left out."""
    note = ' '.join(str(note or '').split())
    site = ' '.join(str(site or '').split())
    if not site:
        return note[:OPNOTE_MAX]
    tail = 'FROM ' + site
    if not note:
        return tail[:OPNOTE_MAX]
    both = '%s X %s' % (note, tail)
    return both if len(both) <= OPNOTE_MAX else note[:OPNOTE_MAX]
