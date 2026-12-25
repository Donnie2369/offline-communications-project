"""What kind of kit this server is (30 Oct 2026 : USB-stick-only Pi kit).

KIT_KIND comes from docker-compose (forms and forms_public):

  ``full``  the QTH or the go-box: every program (the default).
  ``usb``   a Raspberry Pi kit with no radio. Messages leave only on a Message
            Transfer USB stick. It runs only nginx, forms, forms_public,
            usb_handoff, backup_helper, captive, netwatch, recovery_helper and
            kit_dns, so the Manager hides what is not there (Pat, Shelter Feed,
            the library, translator, video, weather radio, certificate...).

Read at call time (not once at start-up), so the tests can switch it.
"""

import os

# Programs (container names) that are NOT on the USB-stick-only kit. The System
# tab does not list them as problems there. Underscores and hyphens count the same.
ABSENT_PROGRAMS = ('grav', 'kiwix', 'library-helper', 'zim-maker', 'filebrowser', 'libretranslate',
                   'translate', 'media', 'noaa', 'pat', 'certbot', 'cert-helper', 'cert-renew', 'unifi', 'omada')
# Pages that belong to those programs.
ABSENT_PAGES = ('/pat/', '/resources/', '/filebrowser/', '/info/noaa/', '/weather', '/translate',
                '/current-events', '/library/')


def kind() -> str:
    return (os.environ.get('KIT_KIND') or 'full').strip().lower() or 'full'


def usb_only() -> bool:
    """True on the Raspberry Pi kit that sends by USB stick only (KIT_KIND=usb)."""
    return kind() == 'usb'


def boot_stick() -> bool:
    """12 Nov 2026: a laptop started from the boot stick (BOOT_STICK=yes, set by its start screen). It is a
    USB-stick-only kit too, but with no system monitor, backups, updates, hub or library on it, and its messages
    live in memory until they are on a stick."""
    return (os.environ.get('BOOT_STICK') or '').strip().lower() in ('yes', 'y', '1', 'on', 'true')


OFFERS = ('public', 'agency', 'both')
_offers_cache = {'path': '', 'mtime': None, 'value': ''}


def _settings_path() -> str:
    try:
        from flask import current_app, has_app_context
        if has_app_context():
            base = current_app.config.get('MANAGER_DATA_FOLDER') or os.path.join(
                current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager')
            return os.path.join(base, 'settings.json')
    except Exception:
        pass
    return os.path.join(os.environ.get('SUBMISSIONS_FOLDER', '/app/submissions'), 'manager', 'settings.json')


def offers() -> str:
    """13 Nov 2026 (Features card): what this station takes, 'public', 'agency' or 'both'.  The Manager's choice
    (settings.json "offers") wins; a station that never chose keeps what setup wrote (AGENCY_FORMS/WELFARE_FORMS)."""
    path = _settings_path()
    try:
        mt = os.stat(path).st_mtime
        if _offers_cache['path'] != path or _offers_cache['mtime'] != mt:
            import json
            with open(path, encoding='utf-8') as f:
                v = json.load(f).get('offers', '')
            _offers_cache.update(path=path, mtime=mt, value=v if v in OFFERS else '')
        if _offers_cache['value']:
            return _offers_cache['value']
    except (OSError, ValueError, AttributeError):
        pass
    no = ('no', 'n', '0', 'off', 'false')
    agency = (os.environ.get('AGENCY_FORMS') or 'yes').strip().lower() not in no
    welfare = (os.environ.get('WELFARE_FORMS') or 'yes').strip().lower() not in no
    return 'public' if not agency else ('agency' if not welfare else 'both')


def news_on() -> bool:
    """22 Nov 2026 (Features card): shelter news (the Current Event page) on, unless the Manager switched it off
    (settings.json "news": false).  Read from the same file as offers(), so the welcome pop-up's own program sees
    it too.  The USB-stick-only kit has no news either way (station_look.has_website)."""
    try:
        import json
        with open(_settings_path(), encoding='utf-8') as f:
            return json.load(f).get('news') is not False
    except (OSError, ValueError, AttributeError):
        return True


def agency_forms() -> bool:
    """30 Oct 2026 : does this kit offer served agency forms?  No = a public-only station: no agency sign-in or
    forms list for visitors.  The Manager's own operators (signed in) can still open the forms.
    13 Nov 2026: from the Features card, else AGENCY_FORMS from setup."""
    return offers() != 'public'


def welfare_forms() -> bool:
    """31 Oct 2026 : does this server offer the public health and welfare form to visitors?  No closes it to
    visitors; the Manager's own operators (signed in) can still open it.
    13 Nov 2026: from the Features card, else WELFARE_FORMS from setup."""
    return offers() != 'agency'


def batching() -> bool:
    """31 Oct 2026 : RRI batch files are still being tested with the NTS hub operators, so the Manager's
    "Batch" choice is greyed out unless this server opts in with BATCHING_TEST=yes in .env (the QTH and the gobox do).
    A server already set to Batch keeps it (nothing is stranded)."""
    # 6 Nov 2026: or unlocked for testing with a code made for this station on the hub (batch_unlock.py)
    try:
        import batch_unlock
        return batch_unlock.unlocked()
    except Exception:
        return (os.environ.get('BATCHING_TEST') or 'no').strip().lower() in ('yes', 'y', '1', 'on', 'true')


def pat_send_on_save(config) -> bool:
    """PAT_SEND_ON_SAVE as it really applies: always off on the USB-stick-only kit (no Pat there)."""
    return bool(config.get('PAT_SEND_ON_SAVE')) and not usb_only()


def _norm(name: str) -> str:
    return str(name or '').strip().lower().replace('_', '-')


def program_absent(name: str) -> bool:
    """Is this container one the USB-stick-only kit does not run? (False on a full kit.)"""
    if not usb_only():
        return False
    n = _norm(name)
    return any(n == a or n.startswith(a + '-') or n.startswith(a + '.') for a in ABSENT_PROGRAMS)


def page_absent(path: str) -> bool:
    """Is this page one the USB-stick-only kit does not have? (False on a full kit.)"""
    if not usb_only():
        return False
    p = str(path or '').strip()
    return any(p == a.rstrip('/') or p.startswith(a) for a in ABSENT_PAGES)


def problem_absent(problem: dict) -> bool:
    """A netwatch problem about a program or page the kit does not have, or the certificate (no cert helper)."""
    if not usb_only():
        return False
    key = str((problem or {}).get('key') or '')
    what = str((problem or {}).get('what') or '')
    kind_, _, thing = key.partition(':')
    if kind_ in ('down', 'restarting', 'oom', 'unhealthy') and program_absent(thing):
        return True
    if kind_ == 'page' and page_absent(thing):
        return True
    if key == 'cert':
        return True
    if not key:                    # older records: judge by the words
        first = what.split(' ')[0] if what else ''
        if program_absent(first):
            return True
        if what.startswith('Page ') and page_absent(what.split(' ')[1] if len(what.split(' ')) > 1 else ''):
            return True
    return False
