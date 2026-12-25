"""Settings the manager page can change.

They live in the data folder (``submissions/manager/settings.json``), which is
a mounted volume in the production stack, so a choice made on the manager page
survives a restart, a rebuild and an update of the app.  Nothing here needs the
container to be restarted: the file is read on every request.

``public_mode`` decides what the public "Send a Message" form does:

  ``single``  each message is posted to Pat's outbox and goes out by Winlink.
  ``batch``   each message joins the queue and is packed into BPQ batch files.
  ``off``     the form is closed and the public sees a notice instead.

``station_call`` and ``origin_place`` are the station and place of origin
written into every message the public files.  They belong to whoever is on
duty, so any logged-in operator can change them; left blank, the station's
configured defaults are used.  ``tactical_call`` is the shelter's tactical
address (for example SIMISHELTER), optional.  It names the post rather than
the person, so it stays the same when operators change shifts.  It is shown
on the Manager page and the ICS-309, and is where replies will be sent once
replies are built; a radiogram's station of origin is still the licensed call.

``precedence`` is the precedence given to every public message filed from now
on, single or batch.  Admin only; the public never chooses it.  Messages
already filed keep theirs.  ``batch_size`` is how many messages make a full
batch file.  Admin only.

``units`` (2026-10-16) is how the Manager shows measurements: ``metric``
(degrees C) or ``imperial`` (degrees F).  Only the display changes; the
monitor keeps measuring and storing in C.  Any logged-in operator may switch.

``allow_certified`` is not on the page.  C (Certified) is shown greyed out and
refused until this is set to true by hand in ``settings.json``.
"""

import json
import os
import re
import threading
from datetime import datetime, timezone
from typing import Dict, Tuple

from flask import current_app


PUBLIC_MODES = ('single', 'batch', 'off')
UNITS = ('metric', 'imperial')

# Precedences, most used first, as they appear in the drop-down.  C is last
# and is refused unless ``allow_certified`` is set (see the module docstring).
# TEST R and TEST EMERGENCY are deliberately absent: never really used (Steve,
# NTS), and Steve's batch loader would read them as R.
PRECEDENCES = ('TEST W', 'TEST P', 'W', 'P', 'EMERGENCY', 'R', 'C')
TEST_PRECEDENCES = ('TEST W', 'TEST P')

PRECEDENCE_LABELS = {
    'TEST W': 'TEST W, test welfare',
    'TEST P': 'TEST P, test priority',
    'W': 'W, Welfare',
    'P': 'P, Priority',
    'EMERGENCY': 'EMERGENCY',
    'R': 'R, Routine',
    'C': 'C, Certified (not for public messages)',
}

# The one line shown under the drop-down for the choice selected.
PRECEDENCE_HELP = {
    'TEST W': 'Drills and exercises. Same as Welfare, but every message is marked TEST. Use for all testing.',
    'TEST P': 'Drills and exercises that practise time-sensitive traffic. Marked TEST.',
    'W': 'Real event. "I am safe" messages from people in the affected area to family and friends, '
         'and inquiries about them. The normal choice for shelter messages.',
    'P': 'Real event, time matters: important messages with a deadline, or news of a death or serious '
         'injury in the affected area. Use only when the served agency or net asks.',
    'EMERGENCY': 'Life and death, or urgent official disaster traffic. Almost never right for public '
                 'messages; use only on instruction.',
    'R': 'Everyday traffic when there is no emergency. In a disaster it is handled last.',
    'C': 'Not for public messages. For traffic between parties who know each other, handled by RRI '
         'Certified Radio Operators.',
}

# Offered in the drop-down; "Other" takes any whole number in the range.
BATCH_SIZES = (10, 25, 50, 75, 100)
BATCH_MIN, BATCH_MAX = 5, 100        # 100 is the most Steve's loader takes

PUBLIC_MODE_LABELS = {
    'single': 'Single message',
    'batch': 'Batch',
    'off': 'Off',
}

DEFAULTS = {
    # What the Grav "Send a Message Now" link did before there was a switch.
    'public_mode': 'single',
    # Station and place of origin for public messages.  Blank means "use the
    # station's configured default".
    'station_call': '',
    'origin_place': '',
    # The shelter's tactical address, e.g. SIMISHELTER. Optional.
    'tactical_call': '',
    # In batch mode, also place each batch file in Pat's outbox as a Winlink
    # message with the file attached, so an operator collects a batch the same
    # way as a single message.
    'batch_via_pat': True,
    # Who last set them, and when, so the next operator can see.
    'station_changed_by': '',
    'station_changed_at': '',
    # Precedence of public messages from now on. TEST W while testing.
    'precedence': 'TEST W',
    'precedence_changed_by': '',
    'precedence_changed_at': '',
    # Messages in a full batch file. 100 is the most Steve's loader takes.
    'batch_size': 10,
    # C (Certified) stays greyed out and refused until this is set by hand.
    'allow_certified': False,
    # Clear out old records (General tab): on, older than 6 months.
    # Off until an admin has looked at what it would clear (2026-10-15).
    'purge_on': False,
    # The "older than" setting an admin last previewed and approved, e.g.
    # "6 months".  Nothing is cleared automatically unless it matches.
    'purge_approved': '',
    'purge_every': 6,
    'purge_unit': 'months',
    # Degrees C (metric) or F (imperial) on the Manager (2026-10-16).
    'units': 'metric',
    # Times on the Manager in UTC or the viewer's local time (2026-10-18).
    'time_display': 'utc',
    # The website's title (2026-10-22, General tab): the big heading on the home page, the browser tab and
    # the search description.  Blank = whatever the website has now (site_title.py reads it from Grav).
    'site_title': '',
    'site_title_changed_by': '',
    'site_title_changed_at': '',
    # This site's name (2026-10-28, "This site" block): e.g. RANCHO SIMI PARK SHELTER.  Goes in the
    # radiogram's OP NOTE ("FROM RANCHO SIMI PARK SHELTER"), on the hand-off slip and as the ICS-309 task name.
    'site_name': '',
}

def purge_label(settings: Dict) -> str:
    """"6 months" or "10 days": what a clear-out approval is for."""
    return '%s %s' % (settings.get('purge_every'), settings.get('purge_unit'))


PURGE_UNITS = ('days', 'months')
PURGE_MAX = 999

_STRING_KEYS = ('station_call', 'origin_place', 'tactical_call', 'station_changed_by', 'station_changed_at',
                'precedence_changed_by', 'precedence_changed_at', 'site_title', 'site_title_changed_by',
                'site_title_changed_at', 'site_name')
SITE_TITLE_MAX = 40          # 31 Oct 2026 : 40 fits the big heading on a phone

# Letters and digits, with an optional /suffix such as /P or /W6.  Loose on
# purpose: tactical and special-event calls exist, and the point is only to
# keep anything that cannot be sent in a radiogram out of the preamble.
_CALL_RE = re.compile(r'^[A-Z0-9]{3,8}(/[A-Z0-9]{1,4})?$')
# 2026-10-28 ("This site"): the radiogram's place box (RRI Welfare Radiogram "place") holds 25 and
# strips punctuation, so the location is kept to 25 letters and spaces here (it was 30 / 40 before: a conflict).
_PLACE_MAX = 25
SITE_NAME_MAX = 30
# A tactical address: letters and digits, hyphens allowed inside.  Kept to
# 3 to 12 characters, which fits a Winlink address and a radiogram line.
_TACTICAL_RE = re.compile(r'^[A-Z0-9](?:[A-Z0-9-]{1,10})[A-Z0-9]$')


def clean_call(raw) -> Tuple[str, str]:
    """Tidy a call sign typed on the manager page. Returns (value, error)."""
    value = re.sub(r'\s+', '', str(raw or '')).upper()
    if not value:
        return '', ''
    if not _CALL_RE.match(value):
        return '', ('"%s" does not look like a call sign. Use letters and numbers only, '
                    'for example KJ6TTN or KJ6TTN/P.' % value)
    return value, ''


def clean_tactical(raw) -> Tuple[str, str]:
    """Tidy a tactical call typed on the manager page. Returns (value, error)."""
    value = re.sub(r'\s+', '', str(raw or '')).upper()
    if not value:
        return '', ''
    if not _TACTICAL_RE.match(value):
        return '', ('"%s" does not look like a tactical call. Use 3 to 12 letters and numbers '
                    '(a hyphen is allowed in the middle), for example SIMISHELTER.' % value)
    return value, ''


def clean_place(raw) -> Tuple[str, str]:
    """Tidy a place of origin. Returns (value, error).

    A radiogram carries capital letters, digits and spaces, so punctuation is
    dropped here rather than discovered on the air: "Simi Valley, CA" becomes
    "SIMI VALLEY CA".
    """
    value = re.sub(r"[^A-Za-z ]", ' ', str(raw or ''))
    value = ' '.join(value.split()).upper()
    if not value:
        return '', ''
    if len(value) > _PLACE_MAX:
        return '', ('The location is too long. Keep it to %d letters and spaces (the radiogram\'s place box holds %d), '
                    'for example SIMI VALLEY CA.' % (_PLACE_MAX, _PLACE_MAX))
    return value, ''


def clean_site_name(raw) -> Tuple[str, str]:
    """This site's name, for the OP NOTE: capital letters, digits and spaces, at most SITE_NAME_MAX."""
    value = ' '.join(re.sub(r"[^A-Za-z0-9 ]", ' ', str(raw or '')).split()).upper()
    if len(value) > SITE_NAME_MAX:
        return '', 'The site name is too long. Keep it to %d letters, numbers and spaces, for example RANCHO SIMI PARK SHELTER.' % SITE_NAME_MAX
    return value, ''


def clean_site_title(raw) -> Tuple[str, str]:
    """Tidy a website title typed on the General tab. Returns (value, error).

    One line of ordinary text: no angle brackets (the title goes into web pages) and no control
    characters.  Apostrophes and accents are fine ("KJ6TTN's Civil Defense Project").
    """
    value = ' '.join(str(raw or '').split())
    if not value:
        return '', 'Type a title for the website, for example "Simi Valley Shelter Information".'
    if len(value) > SITE_TITLE_MAX:
        return '', 'The title is too long. Keep it to %d characters.' % SITE_TITLE_MAX
    if re.search(r'[<>{}\\\x00-\x1f]', value):
        return '', 'Use letters, numbers and ordinary punctuation only (no < > { } or backslash).'
    return value, ''


def data_folder() -> str:
    """Where manager-owned files are kept, created on first use."""
    folder = current_app.config.get('MANAGER_DATA_FOLDER') or os.path.join(
        current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager')
    os.makedirs(folder, exist_ok=True)
    return folder


def _path() -> str:
    return os.path.join(data_folder(), 'settings.json')


def _defaults() -> Dict:
    settings = dict(DEFAULTS)
    # Lets a deployment choose the starting mode without anyone logging in.
    # Once the manager page has saved a choice, the saved choice wins.
    env_mode = (os.getenv('PUBLIC_MESSAGE_MODE', '') or '').strip().strip('"\'').lower()
    if env_mode in PUBLIC_MODES:
        settings['public_mode'] = env_mode
    return settings


def load() -> Dict:
    """Current settings, with a default for anything missing or unreadable."""
    settings = _defaults()
    try:
        with open(_path(), 'r', encoding='utf-8') as f:
            saved = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        saved = {}
    if isinstance(saved, dict):
        if saved.get('public_mode') in PUBLIC_MODES:
            settings['public_mode'] = saved['public_mode']
        if isinstance(saved.get('allow_certified'), bool):
            settings['allow_certified'] = saved['allow_certified']
        if isinstance(saved.get('purge_on'), bool):
            settings['purge_on'] = saved['purge_on']
        every = saved.get('purge_every')
        if isinstance(every, int) and not isinstance(every, bool) and 1 <= every <= PURGE_MAX:
            settings['purge_every'] = every
        if saved.get('purge_unit') in PURGE_UNITS:
            settings['purge_unit'] = saved['purge_unit']
        if saved.get('units') in UNITS:
            settings['units'] = saved['units']
        if saved.get('time_display') in ('utc', 'local'):
            settings['time_display'] = saved['time_display']
        if isinstance(saved.get('purge_approved'), str):
            settings['purge_approved'] = saved['purge_approved']
        # Batch files always go into the Winlink outbox: Steve's net takes them
        # as Winlink attachments (2026-10-14).  The old switch is ignored;
        # a file can still be downloaded by hand from Waiting to Send.
        settings['batch_via_pat'] = True
        # Ours, or one a newer forms library added (letters and spaces only).
        if saved.get('precedence') in PRECEDENCES or re.fullmatch(r'[A-Z][A-Z ]{0,19}', str(saved.get('precedence') or '')):
            settings['precedence'] = saved['precedence']
        size = saved.get('batch_size')
        if isinstance(size, int) and not isinstance(size, bool) and BATCH_MIN <= size <= BATCH_MAX:
            settings['batch_size'] = size
        for key in _STRING_KEYS:
            if isinstance(saved.get(key), str):
                settings[key] = saved[key]
        if saved.get('offers') in ('public', 'agency', 'both'):      # 13 Nov 2026: the Features card
            settings['offers'] = saved['offers']
            for key in ('offers_changed_by', 'offers_changed_at'):
                if isinstance(saved.get(key), str):
                    settings[key] = saved[key]
        if saved.get('news') is False:                                # 22 Nov 2026: news switched off (Features card)
            settings['news'] = False
        for key in ('news_changed_by', 'news_changed_at'):
            if isinstance(saved.get(key), str):
                settings[key] = saved[key]
    return settings


def station_overrides() -> Dict[str, str]:
    """What the operator on duty has set, for ``rri_batch`` to apply."""
    settings = load()
    return {'call': settings['station_call'], 'place': settings['origin_place'],
            'tactical': settings['tactical_call'], 'site': settings['site_name']}


NEW_PRECEDENCE_HELP = 'New in the installed Winlink forms; no description here yet. Ask your net before using it.'


def offered_precedences(form_options=None) -> list:
    """The precedences the public messages may use: the ones the installed RRI Welfare Radiogram offers.

    the owner, 2026-10-20: the drop-down offers only what the form offers, in our order and with our
    descriptions; a choice the form adds later is shown with a "new" note.  ``form_options`` is the
    form's own list (rri_welfare_form.priority_options); with no list (form unreadable) ours is used.
    This only ever applies to the public messages: served-agency forms keep their own choices.
    """
    if not form_options:
        return list(PRECEDENCES)
    wanted = [str(o).strip().upper() for o in form_options if str(o).strip()]
    ours = [p for p in PRECEDENCES if p in wanted]
    return ours + [p for p in wanted if p not in PRECEDENCES]


def form_precedences() -> list:
    """offered_precedences() for the forms library in use (app context)."""
    try:
        import rri_welfare_form
        return offered_precedences(rri_welfare_form.priority_options(current_app.config['STANDARD_FORMS_PATH']))
    except Exception:
        return list(PRECEDENCES)


def precedence_label(value: str) -> str:
    return PRECEDENCE_LABELS.get(value, value)


def precedence_help(value: str) -> str:
    return PRECEDENCE_HELP.get(value, NEW_PRECEDENCE_HELP)


def precedence_allowed(value: str, settings: Dict = None) -> bool:
    """Whether ``value`` may be used for public messages now."""
    if value not in PRECEDENCES and value not in form_precedences():
        return False
    if value == 'C':
        return bool((settings if settings is not None else load()).get('allow_certified'))
    return True


def batch_overrides() -> Dict:
    """Precedence and batch size chosen on the manager page, for ``rri_batch``."""
    settings = load()
    precedence = settings['precedence']
    if not precedence_allowed(precedence, settings):
        # C saved earlier, then allow_certified switched off again by hand.
        precedence = DEFAULTS['precedence']
    return {'precedence': precedence, 'batch_size': settings['batch_size']}


def save(changes: Dict) -> Dict:
    """Merge ``changes`` into the saved settings and return the result.

    Written to a temporary file and moved into place, so a reader in another
    worker never sees half a file.
    """
    settings = load()
    if 'public_mode' in changes:
        if changes['public_mode'] not in PUBLIC_MODES:
            raise ValueError('unknown public message mode: %r' % (changes['public_mode'],))
        settings['public_mode'] = changes['public_mode']
    if 'batch_via_pat' in changes:
        settings['batch_via_pat'] = bool(changes['batch_via_pat'])
    if 'precedence' in changes:
        value = str(changes['precedence'] or '').strip().upper()
        if value not in form_precedences():
            raise ValueError('Choose a precedence from the list (the ones the installed RRI Welfare Radiogram offers).')
        if not precedence_allowed(value, settings):
            raise ValueError('C (Certified) is not for public messages and is switched off on this server.')
        if value != settings['precedence']:
            settings['precedence'] = value
            settings['precedence_changed_by'] = str(changes.get('changed_by') or '')[:40]
            settings['precedence_changed_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M') + 'Z'
    if 'batch_size' in changes:
        try:
            size = int(str(changes['batch_size']).strip())
        except (TypeError, ValueError):
            size = 0
        if not BATCH_MIN <= size <= BATCH_MAX:
            raise ValueError('The batch size must be a whole number from %d to %d.' % (BATCH_MIN, BATCH_MAX))
        settings['batch_size'] = size
    if 'time_display' in changes:
        if changes['time_display'] not in ('utc', 'local'):
            raise ValueError('Choose UTC or local time.')
        settings['time_display'] = changes['time_display']
    if 'units' in changes:
        if changes['units'] not in UNITS:
            raise ValueError('Choose metric or imperial.')
        settings['units'] = changes['units']
    if 'purge_on' in changes:
        settings['purge_on'] = bool(changes['purge_on'])
    if 'purge_every' in changes:
        try:
            every = int(str(changes['purge_every']).strip())
        except (TypeError, ValueError):
            every = 0
        if not 1 <= every <= PURGE_MAX:
            raise ValueError('Clear out records older than a whole number from 1 to %d.' % PURGE_MAX)
        settings['purge_every'] = every
    if 'purge_unit' in changes:
        if changes['purge_unit'] not in PURGE_UNITS:
            raise ValueError('Choose days or months.')
        settings['purge_unit'] = changes['purge_unit']
    if 'purge_approved' in changes:
        settings['purge_approved'] = str(changes['purge_approved'] or '')
    if 'station_call' in changes or 'origin_place' in changes or 'tactical_call' in changes or 'site_name' in changes:
        for key, clean in (('station_call', clean_call), ('origin_place', clean_place),
                           ('tactical_call', clean_tactical), ('site_name', clean_site_name)):
            if key in changes:
                if str(changes[key] or '') == str(settings.get(key) or ''):
                    continue              # unchanged (e.g. a location saved before the 25 limit): not checked again
                value, problem = clean(changes[key])
                if problem:
                    raise ValueError(problem)
                settings[key] = value
        settings['station_changed_by'] = str(changes.get('changed_by') or '')[:40]
        settings['station_changed_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M') + 'Z'

    if 'offers' in changes:                                          # 13 Nov 2026: the Features card
        if changes['offers'] not in ('public', 'agency', 'both'):
            raise ValueError('Choose public messages, served agency or both.')
        if changes['offers'] != settings.get('offers'):
            settings['offers'] = changes['offers']
            settings['offers_changed_by'] = str(changes.get('changed_by') or '')[:40]
            settings['offers_changed_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M') + 'Z'

    if 'news' in changes:                                            # 22 Nov 2026: the Features card
        want = bool(changes['news'])
        if want != (settings.get('news') is not False):
            if want:
                settings.pop('news', None)
            else:
                settings['news'] = False
            settings['news_changed_by'] = str(changes.get('changed_by') or '')[:40]
            settings['news_changed_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M') + 'Z'

    if 'site_title' in changes:
        value, problem = clean_site_title(changes['site_title'])
        if problem:
            raise ValueError(problem)
        settings['site_title'] = value
        settings['site_title_changed_by'] = str(changes.get('changed_by') or '')[:40]
        settings['site_title_changed_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M') + 'Z'

    path = _path()
    tmp = '%s.%s.%s.tmp' % (path, os.getpid(), threading.get_ident())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(settings, f, indent=2, sort_keys=True)
    os.replace(tmp, path)
    return settings
