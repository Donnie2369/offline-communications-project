"""The station side of the hub (5 Nov 2026): join with a code, check in once a day, and the System > Hub card.

6 Nov 2026: EVERY install reports, code or not (the owner, 5 Nov).  Each install has its own installation ID and key
(install.json / install.key, made at install time or on first need).  Three tiers:
  * stable  (public release, not joined): basic: version, hardware, health, problems with their details, feature
            switches, message totals for the day.  The only tier that can be switched off (System > Hub).
  * test    (an old release whose version ends in -test, not joined; none since 25 Dec 2026): full: the above, plus who the station is (site, place, call signs), the
            daily test log and each message's stages by its own message number.
  * code    (joined with a code): the most detail: all of that through the check-in, linked to the named station.
Messages are tracked by the station's own message number: stages and times only (filed, posted, collected...),
never the text, names, addresses, phone numbers or places.

The hub (hub/ in this repo, on Cloudflare) is where the project team sees every station: its version, whether it is a
TEST or a stable station, its health counts, the tamper check and the problems on its System tab.  A TEST station
also sends a fuller log once a day (the daily health report the system monitor already writes, cleaned first).

What is sent, and what never is:
  * sent:   station name and kind (chosen at join), the shelter (site) name and place, the station's call sign,
            tactical call sign and the call sign Pat uses (the owner, 5 Nov 2026), software version, test/stable, counts of OK / warning / failing
            checks, the tamper check result, the short text of each problem on the System tab; test stations also the
            daily health report (programs running, disk, memory, temperature, incidents and their fixes).
  * downloads (22 Nov 2026): for each library book this station finished downloading since the last check-in or
            report, its file name (a public Kiwix book name), size, how long it took, its average speed and how many
            times the connection failed, so the project can see how long installs take on real connections.
  * never:  messages, evacuee names, phone numbers or emails, passwords, files, the library's contents, addresses of
            anyone.  Phone numbers and email addresses are blanked out of the health report before it leaves.
  * contact (8 Nov 2026, joined stations): the "Contact for this station" an admin types on the Hub card (name, email,
            call sign, affiliation, group, state, news tick), so the project can reach the station's owner about
            security fixes.  Saved here (contact.json) and sent once with the next check-in after each change.
            8 Nov 2026: it can be changed at any time (Change contact email); the hub keeps the old one in its history.
            When the project team moves the station to a new owner on the hub, the check-in answer carries the new
            contact (contact_set); it replaces the one here, and the next check-in says it was taken (contact_taken).
  * serial (8 Nov 2026, every install): the installation ID is the station serial (System tab).  How the station was
            installed and the serial of the station it was made from (origin.json, written by the installer) go once,
            and again after a change; with them a scrambled fingerprint of the board or computer (a hash: never its
            serial number), so the hub can tell a copied SD card or disk, which is then given its own serial.
  * copied card (8 Nov 2026, only when an admin sends one): a station the hub told is a copy asks for its own join code
            (the name, email, call sign, affiliation, group, state and news tick typed on its Hub card), tied to its own
            serial; then joins with that code as its own station.  See copy_station.py.
  * get help (8 Nov 2026, only when someone sends one): the message typed on the Get help card, and the station's
            report if ticked (no passwords; phone numbers and emails blanked).  See help_request.py.

Files (in the Manager's data folder, hub/):  state.json (hub address, station ID, name, kind, channel, last
check-in and its result) and station.key (the station's secret key, given once by the hub; readable only here).

The Manager's background pass calls ``maybe_checkin(app)`` once a minute; the check-in itself runs in its own thread
and at most one runs at a time on the server (a lock file), whatever the number of Manager workers.
"""

import fcntl
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from flask import (Blueprint, current_app, flash, redirect, render_template, request, session, url_for)
from markupsafe import Markup

hub_bp = Blueprint('hub', __name__)

# The hub address. A software update can change it (the hub can move). One address only: no backup (5 Nov 2026).
DEFAULT_URLS = ['https://hub.hamradiocomms.org']
KINDS = [('qth', 'Home station (QTH)'), ('gobox', 'Go box'), ('pi', 'Raspberry Pi kit'), ('laptop', 'Laptop'), ('other', 'Other')]


def detect_kind() -> str:
    """What kind of station this is, worked out here (6 Nov 2026, the owner: "we already know this"), not asked:
    a Raspberry Pi from its board; a Windows laptop from its kernel (WSL); a portable kit or a fixed station from the
    install answer "Is this a portable kit?" (KIT in .env, passed in as STATION_KIT)."""
    try:
        with open('/sys/firmware/devicetree/base/model', encoding='utf-8', errors='replace') as f:
            if 'raspberry pi' in f.read().lower():
                return 'pi'
    except OSError:
        pass
    try:
        import platform
        if platform.machine().lower() in ('aarch64', 'arm64'):
            return 'pi'
    except Exception:
        pass
    try:
        with open('/proc/version', encoding='utf-8', errors='replace') as f:
            if 'microsoft' in f.read().lower():
                return 'laptop'
    except OSError:
        pass
    kit = (os.environ.get('STATION_KIT') or '').strip().lower()
    if kit in ('yes', 'y', '1', 'true'):
        return 'gobox'
    return 'qth'          # not a Pi, not a laptop, not a portable kit: a fixed station (also when KIT was never set)
TIERS = ('stable', 'test', 'code')
# Where the donate note points when a stable station turns reporting off (GitHub Sponsors, 6 Nov 2026).
DONATE_URL = os.environ.get('DONATE_URL', 'https://github.com/sponsors/Donnie2369')
DONATE_URL_2 = os.environ.get('DONATE_URL_2', 'https://ko-fi.com/kj6ttn')      # Ko-fi: card, PayPal, no account needed
CHANNELS = ('test', 'stable', 'rd')
OPEN_CHANNELS = ('stable', 'test')      # 26 Dec 2026: updates with no join code; R&D needs one
# 8 Nov 2026: three channels.  The names people see: R&D (ideas being built, may be broken), Field Test (testers'
# stations: the next release, before Stable) and Stable.
CHANNEL_NAMES = {'rd': 'R&D', 'test': 'Field Test', 'stable': 'Stable'}
TIMEOUT = 20
RETRY_AFTER_FAIL = 3600             # a failed check-in is tried again after an hour
LOG_MAX = 200 * 1024                # the hub refuses more
UA = 'offline-comms-station'


def hub_urls() -> List[str]:
    env = os.environ.get('HUB_URLS', '').strip()
    return [u.strip().rstrip('/') for u in env.split(',') if u.strip()] if env else list(DEFAULT_URLS)


def folder() -> str:
    import manager_settings
    d = os.path.join(manager_settings.data_folder(), 'hub')
    os.makedirs(d, exist_ok=True)
    return d


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def state() -> Dict:
    try:
        with open(os.path.join(folder(), 'state.json'), encoding='utf-8') as f:
            st = json.load(f)
            return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(st: Dict) -> None:
    path = os.path.join(folder(), 'state.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(st, f, indent=1)
    os.replace(path + '.tmp', path)


def _key() -> str:
    try:
        with open(os.path.join(folder(), 'station.key'), encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return ''


def _save_key(key: str) -> None:
    path = os.path.join(folder(), 'station.key')
    fd = os.open(path + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(key)
    # 24 Dec 2026: owned by the station's user (still 600), so Install now (that user) can read it
    try:
        import records_perms
        records_perms.give_to_station_user(path + '.tmp', submissions_folder=os.path.dirname(os.path.dirname(folder())))
    except Exception:
        pass
    os.replace(path + '.tmp', path)


def joined() -> bool:
    return bool(state().get('station_id') and _key())


def channel() -> str:
    """'rd', 'test' or 'stable'.  A station that has not joined takes stable, or test if an admin chose it."""
    st = state()
    if joined():
        return st.get('channel') if st.get('channel') in CHANNELS else 'stable'
    return st.get('open_channel') if st.get('open_channel') in OPEN_CHANNELS else 'stable'


def set_open_channel(chan: str) -> None:
    """Which updates a station that has not joined takes (no code needed for stable and test)."""
    if chan in OPEN_CHANNELS:
        st = state()
        st['open_channel'] = chan
        _save(st)


def _ask_for_update(app) -> str:
    """Is a newer version out?  Sends nothing about this station.  Returns the problem in plain words, or ''."""
    try:
        import update_view
        return update_view.check()
    except Exception:
        app.logger.exception('could not check for an update')
        return ''


def _post(path: str, body: Dict, auth: str = '', timeout: float = TIMEOUT) -> Dict:
    """POST to the hub, main address first then the backup.  Returns the answer, or raises RuntimeError
    with a plain-words reason."""
    data = json.dumps(body).encode('utf-8')
    last = 'no hub address'
    for base in ([state().get('hub_url')] if state().get('hub_url') else []) + hub_urls():
        req = urllib.request.Request(base + path, data=data, method='POST',
                                     headers={'Content-Type': 'application/json', 'User-Agent': UA,
                                              **({'Authorization': auth} if auth else {})})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                ans = json.loads(r.read(64 * 1024).decode('utf-8') or '{}')
                ans['_hub'] = base
                return ans
        except urllib.error.HTTPError as e:
            try:
                why = json.loads(e.read(4096).decode('utf-8')).get('error', '')
            except Exception:
                why = ''
            # The hub answered: a refusal is final, don't try the backup.
            raise RuntimeError('the hub said no (%d%s)' % (e.code, ': ' + why if why else ''))
        except Exception as e:                       # no internet, DNS, timeout: try the next address
            last = '%s did not answer (%s)' % (base, str(e)[:80])
    raise RuntimeError(last)


# --- what a check-in sends ------------------------------------------------------------------------

def _problems(app) -> List[Dict]:
    import system_status
    with app.test_request_context('/'):
        return system_status.problems()


def checkin_body(app) -> Dict:
    import netwatch_view
    import tamper_view
    from app import software_version
    probs = []
    try:
        probs = _problems(app)
    except Exception:
        app.logger.exception('hub check-in: could not list the problems')
    try:
        nw = netwatch_view.summary()
        ok = int(nw.get('running') or 0) + int(nw.get('pages_ok') or 0)
    except Exception:
        ok = 0
    tp = {}
    try:
        tp = tamper_view.status()
    except Exception:
        pass
    if not getattr(tamper_view, 'SHOWN', True):
        tamper = 'off'                      # switched off by the owner (29 Oct 2026), not broken
    else:
        tamper = 'unknown' if not tp.get('installed') or not tp.get('alive') else ('changed' if tp.get('count') else 'ok')
    at = _now()
    return {
        'version': software_version() or 'unknown',
        'kind': detect_kind(),
        'station': identity(),
        'channel': channel(),
        'health': {'ok': ok, 'warn': sum(1 for p in probs if p.get('level') == 'yellow'),
                   'fail': sum(1 for p in probs if p.get('level') == 'red')},
        'tamper': tamper,
        # level (8 Nov 2026): red problems are emailed to the project team at once; yellow ones wait for its daily summary.
        'errors': [{'at': at, 'area': (p.get('short') or '')[:40], 'text': clean(p.get('text') or '')[:300], 'count': 1,
                    'level': 'red' if p.get('level') == 'red' else 'yellow'}
                   for p in probs][:50],
    }


def identity() -> Dict:
    """Who this station is on the air and where (the owner, 5 Nov 2026): the shelter (site) name, the station's
    call sign, its tactical call sign, and the call sign Pat (the Winlink program) actually uses."""
    out = {}
    try:
        import manager_settings
        s = manager_settings.load()
        out = {'site': (s.get('site_name') or s.get('site_title') or '')[:80], 'call': (s.get('station_call') or '')[:20],
               'tactical': (s.get('tactical_call') or '')[:20], 'place': (s.get('origin_place') or '')[:80]}
    except Exception:
        pass
    try:
        import kit_kind
        import pat_tactical
        if not kit_kind.usb_only():
            out['pat_call'] = (pat_tactical.pat_mycall() or '')[:20]
    except Exception:
        pass
    return out


EMAIL = re.compile(r'[\w.+-]+@[\w-]+(\.[\w-]+)+')
PHONE = re.compile(r'(?<!\d)(\+?\d[\d\s().-]{8,}\d)(?!\d)')


DATE = re.compile(r'\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?Z?)?')


def clean(text: str) -> str:
    """Blank out email addresses and phone-number-like runs of digits.  Dates and times (2026-11-05 14:03) are kept."""
    text = EMAIL.sub('[email]', text)
    kept = []

    def keep(m):
        kept.append(m.group(0))
        return '\x00%d\x00' % (len(kept) - 1)
    text = PHONE.sub('[number]', DATE.sub(keep, text))
    return re.sub(r'\x00(\d+)\x00', lambda m: kept[int(m.group(1))], text)


def test_log() -> str:
    """The fuller log a TEST station sends: the newest daily health report from the system monitor, the open
    problems, the tamper check, and the hub state (no key).  Cleaned, and cut to fit."""
    import netwatch_view
    who = identity()
    parts = ['# Test station log', '', 'Made %s UTC.' % _now()[:16].replace('T', ' '), '',
             '## Station', '- Shelter / site: %s' % (who.get('site') or '(not set)'),
             '- Place: %s' % (who.get('place') or '(not set)'),
             '- Call sign: %s' % (who.get('call') or '(not set)'),
             '- Tactical call sign: %s' % (who.get('tactical') or '(not set)'),
             '- Call sign Pat uses: %s' % (who.get('pat_call') or '(none)'), '']
    try:
        nw = netwatch_view.summary()
        parts += ['## Now', '- Programs running: %s of %s%s' % (nw.get('running'), nw.get('total'),
                  ('; stopped: ' + ', '.join(nw.get('stopped') or [])) if nw.get('stopped') else ''),
                  '- Pages answering: %s of %s%s' % (nw.get('pages_ok'), nw.get('pages'),
                  ('; not answering: ' + ', '.join(nw.get('pages_bad') or [])) if nw.get('pages_bad') else ''),
                  '- Disk free: %s of %s bytes' % (nw.get('disk_free'), nw.get('disk_total')),
                  '- Hottest: %s %s' % (nw.get('hottest'), nw.get('temp_unit')),
                  '- Internet: %s' % nw.get('internet'), '']
        for p in nw.get('problems') or []:
            parts.append('- Open problem: %s' % p.get('what', ''))
        daily = [n for n in (nw.get('daily') or []) if n.startswith('health-')]
        if daily:
            with open(os.path.join(netwatch_view.folder(), 'daily', daily[0]), encoding='utf-8') as f:
                parts += ['', f.read(150 * 1024)]
    except Exception as e:
        parts.append('(system monitor report not available: %s)' % str(e)[:100])
    try:
        import tamper_view
        t = tamper_view.status()
        parts += ['', '## Tamper check', '- changed: %s, new: %s, gone: %s' % (len(t.get('changed') or []),
                  len(t.get('added') or []), len(t.get('removed') or []))]
    except Exception:
        pass
    st = state()
    parts += ['', '## Hub', '- last check-in: %s (%s)' % (st.get('last_checkin', 'never'), st.get('last_result', ''))]
    text = clean('\n'.join(str(p) for p in parts))
    return text[:LOG_MAX]


# --- every install: its own ID, its tier, what it reports (6 Nov 2026) ---------------------------------

# --- station serial and where it came from (8 Nov 2026) -----------------------------------------------
# The station serial is the installation ID.  The installer writes origin.json beside it: how the station was installed
# and the serial of the station it was made from (Share with a new server, or a USB or Pi install stick made there).
METHOD_LABELS = {'hub': 'downloaded from the project hub (join code)',
                 'station': 'copied from another station (Share with a new server)',
                 'usb-stick': 'from a USB install stick', 'pi-stick': 'from a Pi install stick',
                 'copied-card': 'a copied card or disk (it was given its own serial)',
                 'github': 'downloaded from GitHub', 'file': 'from a server file', 'unknown': 'not known'}
SERIAL = re.compile(r'^in_[0-9a-f]{16}$')


def origin() -> Dict:
    """origin.json, written by the installer: {method, parent, at}.  {} when there is none."""
    try:
        with open(os.path.join(folder(), 'origin.json'), encoding='utf-8') as f:
            o = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(o, dict):
        return {}
    return {'method': o.get('method') if o.get('method') in METHOD_LABELS else 'unknown',
            'parent': o.get('parent') if SERIAL.match(str(o.get('parent') or '')) else '',
            'at': str(o.get('at') or '')[:30]}


def _save_origin(o: Dict) -> None:
    path = os.path.join(folder(), 'origin.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(o, f, indent=1)
    os.replace(path + '.tmp', path)


def machine_fingerprint() -> str:
    """A scrambled fingerprint of THIS machine (8 Nov 2026), so the hub can tell a copied SD card or disk: a copy
    carries every file, so this comes from the hardware itself, never from a file in the data folder.  The board's
    serial number on a Raspberry Pi, the computer's own ID (product_uuid) on a PC; only a hash of it leaves the station.
    '' when nothing is readable (the hub then skips the check for this station)."""
    sources = ['/sys/firmware/devicetree/base/serial-number', '/proc/device-tree/serial-number',
               '/sys/class/dmi/id/product_uuid', '/sys/class/dmi/id/board_serial']
    if not os.path.exists('/.dockerenv'):
        sources.append('/etc/machine-id')        # inside the forms container this file belongs to the image, not the machine
    for p in os.environ.get('MACHINE_ID_FILES', '').split(':') if os.environ.get('MACHINE_ID_FILES') else sources:
        try:
            with open(p, 'rb') as f:
                raw = f.read(256).strip(b'\x00\n\r\t ').lower()
        except OSError:
            continue
        txt = raw.decode('ascii', 'replace')
        if len(txt) < 6 or len(set(txt.replace('-', ''))) < 3 or 'o.e.m' in txt or 'default string' in txt or txt == 'none':
            continue                       # blank, all zeros or a maker's placeholder: the same on many machines
        import hashlib
        return 'mf_' + hashlib.sha256(b'offline-comms-machine|' + raw).hexdigest()[:24]
    return ''


def origin_payload(info: Optional[Dict] = None) -> Optional[Dict]:
    """What the next check-in or report says about how this station was installed: once, and again after a change."""
    info = info or install_info()
    o = {'method': info.get('method') or 'unknown', 'parent': info.get('parent') or '', 'at': info.get('origin_at') or info.get('installed_at') or ''}
    sig = json.dumps(o, sort_keys=True)
    return None if info.get('origin_sent') == sig else o


def _origin_saved(sent: Dict) -> None:
    info = install_info()
    info['origin_sent'] = json.dumps(sent, sort_keys=True)
    _save_install(info)


def renew_install(old: str) -> Dict:
    """The hub saw this serial on another machine first (a copied card or disk): make this station its own serial, with
    the old one as its parent ("copied card").  The old files are kept beside the new ones, not deleted."""
    info = install_info()
    if info.get('install_id') != old:
        return info                                     # already done
    stamp = time.strftime('%Y%m%d-%H%M%S')
    for n in ('install.json', 'install.key'):
        p = os.path.join(folder(), n)
        if os.path.exists(p):
            os.replace(p, p + '.copied-' + stamp)
    at = _now()
    _save_origin({'method': 'copied-card', 'parent': old, 'at': at})
    new = {'install_id': 'in_' + os.urandom(8).hex(), 'installed_at': at[:10], 'method': 'copied-card', 'parent': old,
           'origin_at': at, 'copied_from': old, 'copied_at': at}
    _save_install(new)
    return install_info()


def _apply_family(ans: Dict, sent_origin: Optional[Dict]) -> str:
    """The hub's answer about the serial: origin saved, a new serial needed, the parent's affiliation."""
    note = ''
    if sent_origin and ans.get('origin') == 'saved':
        _origin_saved(sent_origin)
    renew = ans.get('install_renew')
    if isinstance(renew, dict) and renew.get('old') == install_info().get('install_id'):
        new = renew_install(renew['old'])
        note = ', this card was a copy: it now has its own serial %s' % new.get('install_id')
    pc = ans.get('parent_contact')
    st = state()
    if isinstance(pc, dict):
        st['parent_contact'] = {'affiliation': str(pc.get('affiliation') or '')[:120], 'group': str(pc.get('group') or '')[:100]}
    elif 'parent_contact' in st and ans.get('ok'):
        st.pop('parent_contact')
    _save(st)
    return note


def install_info() -> Dict:
    """The installation ID record (install.json), made here on first need if the installer did not write one.
    The installer may write {method, installed_at, parent} first; the ID and key are added here.
    8 Nov 2026: origin.json (written by the installer) gives the method and the parent's serial."""
    path = os.path.join(folder(), 'install.json')
    try:
        with open(path, encoding='utf-8') as f:
            info = json.load(f)
            info = info if isinstance(info, dict) else {}
    except (OSError, ValueError):
        info = {}
    changed = False
    if not re.match(r'^in_[0-9a-f]{16}$', str(info.get('install_id') or '')):
        info['install_id'] = 'in_' + os.urandom(8).hex()
        changed = True
    if not info.get('origin_at'):
        o = origin()
        if o:
            info['method'] = o['method']
            if o['parent'] and o['parent'] != info['install_id']:
                info['parent'] = o['parent']
            info['origin_at'] = o['at'] or _now()
            if o['at'][:10] and not info.get('installed_at'):
                info['installed_at'] = o['at'][:10]
            changed = True
    if not info.get('installed_at'):
        info['installed_at'] = _now()[:10]
        changed = True
    if not info.get('method'):
        info['method'] = os.environ.get('INSTALL_METHOD', '') or 'unknown'
        changed = True
    kpath = os.path.join(folder(), 'install.key')
    if not os.path.exists(kpath):
        fd = os.open(kpath + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(os.urandom(32).hex())
        os.replace(kpath + '.tmp', kpath)
    if changed:
        _save_install(info)
    return info


def _save_install(info: Dict) -> None:
    path = os.path.join(folder(), 'install.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(info, f, indent=1)
    os.replace(path + '.tmp', path)


def _install_key() -> str:
    try:
        with open(os.path.join(folder(), 'install.key'), encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return ''


def tier() -> str:
    """code (joined), test (an old -test release, not joined), or stable."""
    if joined():
        return 'code'
    from app import software_version
    return 'test' if '-test' in (software_version() or '') else 'stable'


def reporting_off() -> bool:
    """Only a stable station can switch reporting off; test and code stations are testing with the project."""
    return tier() == 'stable' and bool(install_info().get('reporting_off'))


# message_log events -> the stage names the hub knows
STAGE_OF = {'filed': 'filed', 'agency_saved': 'filed', 'queued': 'queued', 'held': 'held', 'batched': 'batched',
            'pat_posted': 'posted', 'agency_pat_posted': 'posted', 'batch_pat_posted': 'posted',
            'pat_failed': 'post_failed', 'usb_copied': 'usb_copied', 'handoff_queued': 'queued',
            'picked_up': 'collected', 'agency_collected': 'collected', 'downloaded': 'downloaded',
            'agency_downloaded': 'downloaded', 'usb_sent': 'sent', 'usb_confirmed': 'confirmed', 'edited': 'edited',
            'agency_edited': 'edited', 'dropped': 'dropped', 'deleted': 'deleted', 'pat_withdrawn': 'withdrawn',
            'agency_withdrawn': 'withdrawn', 'edit_failed': 'failed', 'pat_withdraw_failed': 'failed'}
LEFT = ('collected', 'downloaded', 'sent', 'confirmed', 'usb_copied', 'dropped', 'deleted')     # no longer waiting here
SENT = ('collected', 'downloaded', 'sent')
FAILED = ('post_failed', 'failed')
STAGE_DETAIL = ('post_failed', 'failed')        # only failures carry a (cleaned, short) reason


def messages_report(per_message: bool, hours: int = 48) -> Dict:
    """Today's message totals, and (test and code) each message's stages by its own number from the last `hours`.
    Only numbers, stage names, times, the form type and precedence: never names, places, addresses or text."""
    import message_log
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    entries = message_log.read(since=now - timedelta(days=30))
    num_of_file = {}
    for e in entries:
        if e.get('event') == 'agency_saved' and e.get('file') and e.get('seq') is not None:
            num_of_file[e['file']] = e['seq']
    stages: Dict[str, List[Dict]] = {}
    for e in entries:
        stage = STAGE_OF.get(e.get('event'))
        if not stage:
            continue
        nums = list(e.get('seqs') or [])
        if e.get('seq') is not None:
            nums.append(e['seq'])
        if not nums and e.get('file') in num_of_file:
            nums.append(num_of_file[e['file']])
        for n in nums:
            if n is None:
                continue
            item = {'msg': str(n), 'stage': stage, 'at': e.get('at', '')}
            if stage == 'filed':
                if e.get('form'):
                    item['form'] = str(e['form'])[:60]
                elif e.get('event') == 'filed':
                    item['form'] = 'Welfare'
                if e.get('precedence'):
                    item['precedence'] = str(e['precedence'])[:20]
            if e.get('mid') and stage in ('collected', 'posted'):
                item['winlink_id'] = str(e['mid'])[:20]
            if stage in STAGE_DETAIL and e.get('detail'):
                item['detail'] = clean(str(e['detail']))[:200]
            item['_when'] = e.get('_when')
            stages.setdefault(str(n), []).append(item)
    today = now.date()
    filed = sent = failed = waiting = stuck = 0
    oldest = 0.0
    for n, items in stages.items():
        kinds = [i['stage'] for i in items]
        f = next((i for i in items if i['stage'] == 'filed'), None)
        filed += 1 if f and f['_when'] and f['_when'].date() == today else 0
        sent += sum(1 for i in items if i['stage'] in SENT and i['_when'] and i['_when'].date() == today)
        failed += sum(1 for i in items if i['stage'] in FAILED and i['_when'] and i['_when'].date() == today)
        if f and f['_when'] and not any(k in LEFT for k in kinds):
            waiting += 1
            age = (now - f['_when']).total_seconds() / 3600
            oldest = max(oldest, age)
            stuck += 1 if age > 24 else 0
    out = {'totals': {'filed': filed, 'sent': sent, 'failed': failed, 'waiting': waiting, 'stuck': stuck,
                      'oldest_waiting_hours': round(oldest, 1)}}
    if per_message:
        since = now - timedelta(hours=hours)
        events = []
        for items in stages.values():
            # a message still waiting is always sent whole, however old (6 Nov 2026: a 5-day-old stuck
            # message showed in the totals but not on the hub's messages page)
            waiting_now = not any(i['stage'] in LEFT for i in items)
            for i in items:
                if i['_when'] and (waiting_now or i['_when'] >= since):
                    events.append({k: v for k, v in i.items() if not k.startswith('_')})
        out['events'] = events[-2000:]
    return out


def hardware() -> Dict:
    """What the station runs on: model, OS, disk, memory, the hottest reading.  No addresses, no serial numbers."""
    out: Dict = {}
    try:
        with open('/sys/firmware/devicetree/base/model', encoding='utf-8', errors='replace') as f:
            out['model'] = f.read().strip('\x00\n ')[:80]
    except OSError:
        try:
            with open('/sys/class/dmi/id/product_name', encoding='utf-8', errors='replace') as f:
                out['model'] = f.read().strip()[:80]
        except OSError:
            pass
    # 11 Nov 2026: which system the station runs (Ubuntu 26.04 is fully supported; Raspberry Pi OS and Debian 13 are
    # being tested).  Read from the station's own /etc/os-release, passed in read-only (docker-compose.yml); never the
    # container's own (that would always say Debian).
    try:
        with open(os.environ.get('HOST_OS_RELEASE', '/host/os-release'), encoding='utf-8', errors='replace') as f:
            rel = dict(l.strip().split('=', 1) for l in f if '=' in l)
        name = rel.get('PRETTY_NAME', '').strip().strip('"\'')
        if name:
            out['os'] = name[:60]
    except (OSError, ValueError):
        pass
    try:
        import platform
        out['arch'] = platform.machine()[:20]
        out['kernel'] = platform.release()[:40]
    except Exception:
        pass
    try:
        with open('/proc/meminfo', encoding='utf-8') as f:
            for line in f:
                if line.startswith('MemTotal:'):
                    out['memory_gb'] = round(int(line.split()[1]) / 1048576, 1)
                elif line.startswith('MemAvailable:'):
                    out['memory_free_gb'] = round(int(line.split()[1]) / 1048576, 1)
    except (OSError, ValueError):
        pass
    try:
        import netwatch_view
        nw = netwatch_view.summary()
        if nw.get('disk_total'):
            out['disk_gb'] = round(int(nw['disk_total']) / 1e9, 1)
            out['disk_free_gb'] = round(int(nw.get('disk_free') or 0) / 1e9, 1)
        if nw.get('hottest') is not None:
            out['hottest'] = nw.get('hottest')
        out['internet'] = str(nw.get('internet') or '')[:20]
    except Exception:
        pass
    return out


def features() -> Dict:
    """Which parts are switched on (from the station's own settings), as yes/no and small counts."""
    env = os.environ.get
    out = {'kit': env('KIT_KIND', 'full'), 'agency_forms': env('AGENCY_FORMS', 'yes') == 'yes',
           'welfare_forms': env('WELFARE_FORMS', 'yes') == 'yes', 'batching': env('BATCHING_TEST', 'no') == 'yes'}
    try:                                   # 13 Nov 2026: the Features card's choice wins over setup's answer
        import kit_kind
        out['offers'] = kit_kind.offers()
        out['agency_forms'], out['welfare_forms'] = kit_kind.agency_forms(), kit_kind.welfare_forms()
    except Exception:
        pass
    try:
        import handoff_view
        out['usb_handoff'] = bool(handoff_view.enabled())
    except Exception:
        pass
    try:
        import kit_kind
        out['usb_only'] = bool(kit_kind.usb_only())
    except Exception:
        pass
    out.update(bootstick_laptops())
    return out


def downloads_report(most: int = 20) -> List[Dict]:
    """22 Nov 2026: library books finished since the last report: name, size, how long, how fast, retries."""
    try:
        import library_manager
        import library_shared
        hist = (library_shared.read_json(library_manager.files().status, {}) or {}).get('history') or []
    except Exception:
        return []
    since = str(state().get('downloads_sent_at') or '')
    out = []
    for h in hist:
        if (not isinstance(h, dict) or not h.get('ok') or 'seconds' not in h
                or str(h.get('at') or '') <= since):
            continue
        out.append({'file': str(h.get('filename') or '')[:120], 'folder': str(h.get('folder') or '')[:40],
                    'size': int(h.get('size') or 0), 'seconds': int(h.get('seconds') or 0),
                    'active_seconds': int(h.get('active_seconds') or 0), 'avg_bps': int(h.get('avg_bps') or 0),
                    'tries': int(h.get('tries') or 0), 'at': str(h.get('at') or '')[:20],
                    'started_at': str(h.get('started_at') or '')[:20]})
    return out[-most:]


def _downloads_sent(sent: List[Dict]) -> None:
    """Remember the newest book reported, so each is sent once."""
    if sent:
        st = state()
        st['downloads_sent_at'] = max(d['at'] for d in sent)
        _save(st)


def bootstick_laptops(days: int = 60, most: int = 5) -> Dict:
    """12 Nov 2026: boot-stick laptops this station has heard of, from the records the USB helper found on
    sticks plugged in here (handoff/laptops/).  Flat, so the hub keeps it as is: a count, then one short line
    each, newest first: name, model, boot stick version, site, last message number, date seen.
    No password hash or other settings ever leave the station."""
    try:
        import handoff_view
        top = handoff_view.folder('laptops')
    except Exception:
        return {}
    rows = []
    try:
        names = os.listdir(top)
    except OSError:
        return {}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime('%Y-%m-%dT%H:%M:%SZ')
    for name in names:
        if not name.endswith('.json'):
            continue
        try:
            with open(os.path.join(top, name), encoding='utf-8') as f:
                rec = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and str(rec.get('saved_at', '')) >= cutoff:
            rows.append(rec)
    if not rows:
        return {}
    rows.sort(key=lambda r: str(r.get('saved_at', '')), reverse=True)
    out = {'bootstick_laptops': len(rows)}
    for i, r in enumerate(rows[:most], 1):
        last = max(int(r.get('next_number') or 1) - 1, 0) if str(r.get('next_number', '')).isdigit() else 0
        ver = str(r.get('bootstick_version') or '')
        ver = ('v' + ver) if re.match(r'^[0-9][0-9A-Za-z.\-]{0,24}$', ver) else ''
        day = str(r.get('saved_at', ''))[:10]
        bits = [clean(str(r.get('laptop_name') or '?')), clean(str(r.get('laptop_model') or '')), ver,
                clean(str(r.get('site') or '')), 'last msg %05d' % last,
                day if re.match(r'^\d{4}-\d{2}-\d{2}$', day) else '']
        out['bootstick_%d' % i] = ' | '.join(b for b in bits if b)[:118]
    return out


def report_body(app, t: str) -> Dict:
    """What an install that has not joined sends (stable: basic; test: full)."""
    import tamper_view   # noqa: F401  (kept for the same health numbers as a check-in)
    base = checkin_body(app)
    info = install_info()
    body = {'version': base['version'], 'tier': t, 'kind': detect_kind(),
            'install': dict({k: info.get(k) for k in ('method', 'installed_at', 'parent') if info.get(k)},
                            **({'machine': machine_fingerprint()} if machine_fingerprint() else {})),
            'health': base['health'], 'errors': base['errors'], 'hardware': hardware(), 'features': features(),
            'messages': messages_report(per_message=(t == 'test')), 'downloads': downloads_report()}
    if t == 'test':
        body['station'] = base['station']
        body['log'] = test_log()
    return body


def _remember_sent(body: Dict) -> None:
    """Keep exactly what went out, for the Manager's "Show what's sent" button."""
    path = os.path.join(folder(), 'last_sent.json')
    try:
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            json.dump({'sent_at': _now(), 'body': body}, f, indent=1)
        os.replace(path + '.tmp', path)
    except OSError:
        pass


def last_sent() -> Dict:
    try:
        with open(os.path.join(folder(), 'last_sent.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def report(app) -> Dict:
    """One report now from an install that has not joined.  Records the result in state.json."""
    st = state()
    t = tier()
    if t == 'code':
        return checkin(app)
    if reporting_off():
        return st
    info = install_info()
    try:
        body = report_body(app, t)
        sent_origin = origin_payload(info)        # 8 Nov 2026: how it was installed, once and after a change
        if sent_origin:
            body['origin'] = sent_origin
        body.update(_copy_extra())                # 8 Nov 2026: a copy's own join code request (copy_station.py)
        ans = _post('/api/v1/report', body, 'Install %s:%s' % (info['install_id'], _install_key()))
        _remember_sent(body)
        _downloads_sent(body.get('downloads') or [])
        cnote = _copy_answer(ans)
        note = ''
        try:
            note = _apply_family(ans, sent_origin)
        except Exception:
            current_app.logger.exception('could not apply the hub\'s answer about the serial')
        _take_notices(ans, 'test' if t == 'test' else 'stable')
        st = state()
        st.update(last_report=_now(), last_result='OK, %s report sent%s%s' % (t, cnote, note), last_error='', hub_url=ans.get('_hub', st.get('hub_url')),
                  next_due=time.time() + (120 if note else 3600 * float(ans.get('next_checkin_hours') or 24)), notices=ans.get('notices') or [])
    except RuntimeError as e:
        st.update(last_try=_now(), last_error=str(e), next_due=time.time() + RETRY_AFTER_FAIL)
    _save(st)
    return st


# --- join, check in, leave ------------------------------------------------------------------------

def join(code: str, name: str, kind: str, chan: str, app, email: str = '', set_aside: str = '') -> Dict:
    """Join with a code.  email (8 Nov 2026): a code from a sign-up is for that email, so it is sent with it.
    set_aside (8 Nov 2026, a copied card joining as its own station): once the hub has given the new key, the old
    station.key and state.json are renamed <name>.<set_aside>-<time> (kept, not deleted, like Leave)."""
    from app import software_version
    body = {'code': code.strip().upper(), 'name': name.strip()[:60], 'kind': kind, 'version': software_version() or 'unknown'}
    if email:
        body['email'] = email.strip().lower()[:120]
    ans = _post('/api/v1/register', body)
    if not ans.get('station_id') or not ans.get('key'):
        raise RuntimeError('the hub did not give a station key')
    if set_aside:
        stamp = time.strftime('%Y%m%d-%H%M%S')
        for n in ('station.key', 'state.json'):
            p = os.path.join(folder(), n)
            if os.path.exists(p):
                os.replace(p, p + '.%s-%s' % (set_aside, stamp))
    _save_key(ans['key'])
    if set_aside and ans.get('channel') in CHANNELS:
        chan = ans['channel']                     # the copy's own sign-up said test or stable
    st = {'hub_url': ans.get('_hub'), 'station_id': ans['station_id'], 'name': name.strip()[:60], 'kind': kind,
          'channel': chan if chan in CHANNELS else 'test', 'joined_at': _now(), 'next_due': 0}
    _save(st)
    _take_notices(ans, st['channel'])              # 8 Nov 2026: the hub's news key, kept from the first answer
    return st


def _copy_extra() -> Dict:
    try:
        import copy_station
        return copy_station.body_extra()
    except Exception:
        current_app.logger.exception('could not add the copy\'s join code request')
        return {}


def _copy_answer(ans: Dict) -> str:
    try:
        import copy_station
        return copy_station.apply_answer(ans)
    except Exception:
        current_app.logger.exception('could not take the hub\'s answer about the join code request')
        return ''


def _take_notices(ans: Dict, chan: str) -> None:
    """Signed notices from the hub's answer (8 Nov 2026, notices.py); a notice that fails its check is not shown."""
    try:
        import notices
        notices.apply(ans, chan)
    except Exception:
        current_app.logger.exception('could not take the hub\'s notices')


def checkin(app) -> Dict:
    """One check-in now (and the test log on a test station).  Records the result in state.json."""
    st = state()
    auth = 'Station %s:%s' % (st.get('station_id'), _key())
    try:
        body = checkin_body(app)
        info = install_info()
        body['install'] = {'id': info['install_id'], **{k: info.get(k) for k in ('method', 'installed_at', 'parent') if info.get(k)}}
        if machine_fingerprint():
            body['install']['machine'] = machine_fingerprint()     # 8 Nov 2026: a hash, so the hub can tell a copied card
        sent_origin = origin_payload(info)
        if sent_origin:
            body['origin'] = sent_origin
        body['hardware'] = hardware()
        body['features'] = features()
        body['messages'] = messages_report(per_message=True, hours=72)
        body['downloads'] = downloads_report()
        sent_contact = contact_payload()          # 8 Nov 2026: once after each change, typed by an admin here
        if sent_contact:
            body['contact'] = sent_contact
        taken = _moved_taken()                    # 8 Nov 2026: tell the hub this Manager shows the moved contact
        if taken:
            body['contact_taken'] = taken
        body.update(_copy_extra())                # 8 Nov 2026: a copy's own join code request (copy_station.py)
        ans = _post('/api/v1/checkin', body, auth)
        _remember_sent(body)
        _downloads_sent(body.get('downloads') or [])
        if sent_contact and ans.get('contact') == 'saved':
            c = contact()
            c['sent_at'] = _now()
            _save_contact(c)
        try:                                  # 8 Nov 2026: moved to a new owner on the hub
            _apply_contact_set(ans.get('contact_set'), taken)
        except Exception:
            current_app.logger.exception('could not apply the new contact from the hub')
        try:                                  # 6 Nov 2026: the hub can lock Batch again (batch_unlock.py)
            import batch_unlock
            batch_unlock.from_checkin(ans)
        except Exception:
            current_app.logger.exception('could not apply the hub\'s Batch answer')
        result = 'OK, %s problem(s) sent' % ans.get('errors_received', 0) + _copy_answer(ans)
        renewed = ''
        try:                                  # 8 Nov 2026: the serial's origin, a copied card, the parent's affiliation
            renewed = _apply_family(ans, sent_origin)
            result += renewed
        except Exception:
            current_app.logger.exception('could not apply the hub\'s answer about the serial')
        _take_notices(ans, channel())
        try:                                  # 8 Nov 2026: Get help: the hub's states, then any request still waiting
            import help_request
            help_request.apply_states(ans.get('help'))
            n = help_request.send_waiting()
            if n:
                result += ', %d help request%s sent' % (n, '' if n == 1 else 's')
        except Exception:
            current_app.logger.exception('could not send the waiting help requests')
        try:                                  # 19 Nov 2026: boot stick logs collected here (stick_logs.py)
            import stick_logs
            result += stick_logs.send_waiting(_post, auth, channel())
        except Exception:
            current_app.logger.exception('could not send the boot stick logs')
        if st.get('channel') in ('test', 'rd'):
            try:
                _post('/api/v1/log', {'kind': 'daily', 'text': test_log()}, auth)
                result += ', test log sent'
            except RuntimeError as e:
                result += ', test log not sent (%s)' % e
        try:                                  # 7 Nov 2026: is a newer version out? (the update pill; update_view.py)
            import update_view
            why = update_view.check()
            if why:
                result += ', update check: ' + why
        except Exception:
            current_app.logger.exception('could not check for an update')
        st = dict(state(), **{k: v for k, v in st.items() if k != 'parent_contact'})
        st.update(last_checkin=_now(), last_result=result, last_error='', hub_url=ans.get('_hub', st.get('hub_url')),
                  next_due=time.time() + (120 if renewed else 3600 * float(ans.get('next_checkin_hours') or 24)),
                  notices=ans.get('notices') or [])
    except RuntimeError as e:
        st.update(last_try=_now(), last_error=str(e), next_due=time.time() + RETRY_AFTER_FAIL)
        if 'key' in str(e).lower() or '(401' in str(e) or '(403' in str(e):
            st['last_error'] += ' (the key may have been cancelled on the hub: join again with a new code)'
    _save(st)
    return st


# --- contact for this station (8 Nov 2026) --------------------------------------------------------

AFFILIATIONS = ['ACS (Auxiliary Communications Service)', 'ARES', 'RACES', 'CERT', 'Amateur radio club',
                'Individual ham radio operator', 'Government agency or EOC',
                'Relief organization (Red Cross, Salvation Army...)', 'Other']
HAM_AFFILIATIONS = AFFILIATIONS[:3] + ['Amateur radio club', 'Individual ham radio operator']
US_STATES = ['Alabama', 'Alaska', 'Arizona', 'Arkansas', 'California', 'Colorado', 'Connecticut', 'Delaware',
             'District of Columbia', 'Florida', 'Georgia', 'Hawaii', 'Idaho', 'Illinois', 'Indiana', 'Iowa', 'Kansas',
             'Kentucky', 'Louisiana', 'Maine', 'Maryland', 'Massachusetts', 'Michigan', 'Minnesota', 'Mississippi',
             'Missouri', 'Montana', 'Nebraska', 'Nevada', 'New Hampshire', 'New Jersey', 'New Mexico', 'New York',
             'North Carolina', 'North Dakota', 'Ohio', 'Oklahoma', 'Oregon', 'Pennsylvania', 'Rhode Island',
             'South Carolina', 'South Dakota', 'Tennessee', 'Texas', 'Utah', 'Vermont', 'Virginia', 'Washington',
             'West Virginia', 'Wisconsin', 'Wyoming', 'Puerto Rico', 'Guam', 'US Virgin Islands', 'American Samoa',
             'Northern Mariana Islands', 'Outside the US']
CONTACT_EMAIL = re.compile(r'^[^\s@<>"\'(),;:\\]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$')
CONTACT_CALL = re.compile(r'^([A-Z0-9]{1,4}/)?(?=[A-Z0-9]*[0-9])(?=[A-Z0-9]*[A-Z])[A-Z0-9]{3,7}(/[A-Z0-9]{1,4})?$')


def contact() -> Dict:
    """The saved contact (contact.json): name, email, call, affiliation, group, state, news, saved_at, sent_at."""
    try:
        with open(os.path.join(folder(), 'contact.json'), encoding='utf-8') as f:
            c = json.load(f)
            return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_contact(c: Dict) -> None:
    path = os.path.join(folder(), 'contact.json')
    fd = os.open(path + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(c, f, indent=1)
    os.replace(path + '.tmp', path)


def check_contact(form):
    """Read and check the contact form.  Returns (values, list of problems in plain words)."""
    def get(k, n):
        return re.sub(r'[\x00-\x1f\x7f]+', ' ', str(form.get(k) or '')).strip()[:n]
    v = {'name': get('name', 80), 'email': get('email', 120).lower(), 'call': re.sub(r'\s+', '', get('call', 20).upper()),
         'affiliation': get('affiliation', 80), 'other': get('affiliation_other', 80), 'group': get('group', 100),
         'state': get('state', 40), 'news': form.get('news') == 'yes'}
    bad = []
    if not v['name']:
        bad.append('Type a name.')
    if not CONTACT_EMAIL.match(v['email']):
        bad.append('Type an email address that works.')
    if v['affiliation'] not in AFFILIATIONS:
        bad.append('Choose an affiliation.')
    if v['affiliation'] == 'Other' and not v['other']:
        bad.append('You chose Other: say what kind of group.')
    if v['affiliation'] != 'Other':
        v['other'] = ''
    if v['affiliation'] in HAM_AFFILIATIONS and not v['call']:
        bad.append('A call sign is needed for %s.' % v['affiliation'])
    if v['call'] and not CONTACT_CALL.match(v['call']):
        bad.append('That call sign does not look right (letters and numbers, e.g. KJ6TTN).')
    if v['state'] not in US_STATES:
        bad.append('Choose a state (or Outside the US).')
    return v, bad


def _moved_taken() -> str:
    """After a move on the hub: the time of the new contact, sent back until the hub stops sending it."""
    c = contact()
    return str(c.get('hub_moved_at') or '')[:40] if c.get('hub_moved_at') and not c.get('moved_taken') else ''


def _apply_contact_set(cs, taken: str) -> None:
    """The hub moved this station to a new owner: their contact replaces the one here (nothing to send back)."""
    c = contact()
    if not isinstance(cs, dict) or not cs.get('email'):
        if taken and c.get('hub_moved_at') == taken:
            c['moved_taken'] = True               # the hub has it: stop saying so
            _save_contact(c)
        return
    at = str(cs.get('at') or '')[:40]
    if c.get('hub_moved_at') == at and c.get('email') == str(cs.get('email'))[:120].lower():
        return                                    # already shown; the next check-in says so
    def get(k, n):
        return re.sub(r'[\x00-\x1f\x7f]+', ' ', str(cs.get(k) or '')).strip()[:n]
    aff, other = get('affiliation', 120), ''
    if aff.startswith('Other: '):
        aff, other = 'Other', aff[7:87]
    elif aff not in AFFILIATIONS:
        aff = ''
    st = get('state', 40)
    now = _now()
    c.update(name=get('name', 80), email=get('email', 120).lower(), call=get('call', 20).upper(), affiliation=aff,
             other=other, group=get('group', 100), state=st if st in US_STATES else '', news=cs.get('news') is True,
             saved_at=now, sent_at=now, hub_moved_at=at, moved_taken=False, moved_on=now)
    _save_contact(c)


def contact_payload() -> Optional[Dict]:
    """What the next check-in carries: the contact, only when it changed since it was last sent."""
    c = contact()
    if not c.get('email') or (c.get('sent_at') and c.get('sent_at') >= c.get('saved_at', '')):
        return None
    aff = c.get('affiliation') or ''
    if aff == 'Other' and c.get('other'):
        aff = 'Other: ' + c['other']
    return {'name': c.get('name', ''), 'email': c.get('email', ''), 'call': c.get('call', ''), 'affiliation': aff,
            'group': c.get('group', ''), 'state': c.get('state', ''), 'news': bool(c.get('news'))}


def maybe_checkin(app) -> None:
    """Called once a minute.  Starts a check-in (joined) or a report (every other install) when one is due;
    never blocks the background pass."""
    if time.time() < float(state().get('next_due') or 0):
        return
    if not joined() and os.environ.get('HUB_REPORTS', 'on') == 'off':
        return
    lock_path = os.path.join(folder(), 'checkin.lock')

    def run():
        # 7 Nov 2026: the app context comes first. state() looks up the data folder through the app, and in
        # this new thread it failed before the context was entered, so no check-in or report ever went out.
        try:
            with app.app_context(), open(lock_path, 'w') as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    return                                  # another worker is doing it
                if time.time() < float(state().get('next_due') or 0):
                    return
                if joined():
                    checkin(app)
                else:
                    # 26 Dec 2026: updates need no code.  With reporting off, only the question "what is the newest
                    # version?" goes out, once a day.
                    off = reporting_off()
                    if not off:
                        report(app)
                    why = _ask_for_update(app)
                    if off:
                        st = state()
                        st['next_due'] = time.time() + (RETRY_AFTER_FAIL if why else 24 * 3600)
                        _save(st)
        except Exception:
            app.logger.exception('hub check-in failed; tried again later')

    threading.Thread(target=run, daemon=True).start()


# --- the card and its buttons ---------------------------------------------------------------------

def _admin_only():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can change the hub settings.', 'error')
        return redirect(url_for('manager', tab='system') + '#hubCard')
    return None


@hub_bp.app_template_global('hub_card')
def hub_card():
    try:
        st = state()
        c = contact()
        # 8 Nov 2026: a station made from another starts with that station's affiliation and group (from the hub).
        pc = st.get('parent_contact') if isinstance(st.get('parent_contact'), dict) else {}
        start = dict(c)
        if pc and not c.get('email'):
            aff = pc.get('affiliation') or ''
            if aff.startswith('Other: '):
                start.update(affiliation='Other', other=aff[7:87])
            elif aff in AFFILIATIONS:
                start['affiliation'] = aff
            if pc.get('group') and not start.get('group'):
                start['group'] = pc['group']
        from urllib.parse import urlencode
        q = {k: v for k, v in (('affiliation', pc.get('affiliation') or ''), ('group', pc.get('group') or '')) if v}
        signup = (st.get('hub_url') or hub_urls()[0]) + '/signup' + ('?' + urlencode(q) if q else '')
        info = install_info()
        return Markup(render_template('hub/_card.html', h=st, joined=joined(), urls=hub_urls(), kinds=KINDS,
                                      is_admin=session.get('role') == 'admin', tier=tier(), this_kind=detect_kind(), off=reporting_off(),
                                      install=info, donate_url=DONATE_URL, donate_url_2=DONATE_URL_2,
                                      thanks=request.args.get('reporting') == 'off', contact=start, saved_contact=c,
                                      from_parent=bool(pc and not c.get('email')), signup_url=signup,
                                      how=METHOD_LABELS.get(info.get('method') or 'unknown', info.get('method')),
                                      affiliations=AFFILIATIONS, us_states=US_STATES))
    except Exception:
        current_app.logger.exception('could not draw the hub card')
        return ''


@hub_bp.app_template_global('station_serial')
def station_serial() -> str:
    """The station serial shown on the System tab (8 Nov 2026): the installation ID itself."""
    try:
        return install_info().get('install_id', '')
    except Exception:
        return ''


@hub_bp.app_template_global('hub_test_station')
def hub_test_station() -> str:
    """'' on a Stable station; else the channel's name (Field Test or R&D) for the bar at the top of every page."""
    try:
        c = channel()
        return CHANNEL_NAMES[c] if c in ('test', 'rd') else ''
    except Exception:
        return ''


def _back():
    return redirect(url_for('manager', tab='system') + '#hubCard')


@hub_bp.route('/manager/hub/join', methods=['POST'])
def join_view():
    stop = _admin_only()
    if stop:
        return stop
    code, name = request.form.get('code', ''), request.form.get('name', '')
    kind = detect_kind()                              # worked out, not asked (6 Nov 2026)
    chan = request.form.get('channel') if request.form.get('channel') in CHANNELS else 'test'
    if not code.strip() or not name.strip():
        flash('Type the join code and a name for this station.', 'error')
        return _back()
    try:
        join(code, name, kind, chan, current_app)
        checkin(current_app._get_current_object())
        flash('Joined the hub as "%s" (%s, %s station). First check-in: %s' % (name.strip(), dict(KINDS).get(kind, kind), chan,
              state().get('last_result') or state().get('last_error')), 'success')
    except RuntimeError as e:
        flash('Could not join the hub: %s. Check the code (it works once, for 7 days) and the internet.' % e, 'error')
    return _back()


@hub_bp.route('/manager/hub/checkin', methods=['POST'])
def checkin_view():
    stop = _admin_only()
    if stop:
        return stop
    if not joined():
        flash('This station has not joined the hub yet.', 'error')
        return _back()
    st = checkin(current_app._get_current_object())
    if st.get('last_error'):
        flash('Check-in did not go through: %s. It tries again by itself within the hour.' % st['last_error'], 'error')
    else:
        flash('Checked in: %s.' % st.get('last_result'), 'success')
    return _back()


@hub_bp.route('/manager/hub/channel', methods=['POST'])
def channel_view():
    stop = _admin_only()
    if stop:
        return stop
    chan = request.form.get('channel')
    if chan in CHANNELS and joined():
        st = state()
        st['channel'] = chan
        st['next_due'] = 0                                  # tell the hub at the next minute
        _save(st)
        flash('This station is now a %s station.' % chan.upper(), 'success')
    return _back()


@hub_bp.route('/manager/hub/leave', methods=['POST'])
def leave_view():
    stop = _admin_only()
    if stop:
        return stop
    if request.form.get('confirm', '').strip().upper() != 'LEAVE':
        flash('Type LEAVE to confirm.', 'error')
        return _back()
    for n in ('station.key', 'state.json'):
        p = os.path.join(folder(), n)
        if os.path.exists(p):
            os.replace(p, p + '.left-' + time.strftime('%Y%m%d-%H%M%S'))      # kept, not deleted
    flash('This station has left the hub. It no longer checks in. (The old key is kept on the server; ask the '
          'project team to cancel it on the hub.)', 'success')
    return _back()


@hub_bp.route('/manager/hub/contact', methods=['POST'])
def contact_view():
    """Save the contact for this station; it goes to the hub at the next check-in (works offline)."""
    stop = _admin_only()
    if stop:
        return stop
    v, bad = check_contact(request.form)
    if bad:
        flash('Contact not saved: ' + ' '.join(bad), 'error')
        return _back()
    c = contact()
    c.update(v)
    c['saved_at'] = _now()
    c.pop('sent_at', None)
    _save_contact(c)
    flash('Saved. Goes to the project team with the next check-in (Check in now sends it at once).', 'success')
    return _back()


@hub_bp.route('/manager/hub/contact-later', methods=['POST'])
def contact_later_view():
    """Hide the "Add contact details" note (asked once; the form stays on the card)."""
    stop = _admin_only()
    if stop:
        return stop
    c = contact()
    c['asked_later'] = _now()
    _save_contact(c)
    return _back()


@hub_bp.route('/manager/hub/reporting', methods=['POST'])
def reporting_view():
    """Switch reporting off or on (stable stations only).  Turning it off shows a friendly donate note once."""
    stop = _admin_only()
    if stop:
        return stop
    if tier() != 'stable':
        flash('Test and joined stations always report: they are testing with the project team.', 'error')
        return _back()
    info = install_info()
    off = request.form.get('reporting') == 'off'
    info['reporting_off'] = off
    _save_install(info)
    if off:
        return redirect(url_for('manager', tab='system', reporting='off') + '#hubCard')
    st = state()
    st['next_due'] = 0
    _save(st)
    flash('Reporting is on again. Thank you: it helps every station.', 'success')
    return _back()


@hub_bp.route('/manager/hub/sent')
def sent_view():
    """Exactly what this station last sent to the hub."""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    ls = last_sent()
    text = json.dumps(ls.get('body') or {}, indent=2, ensure_ascii=False)
    return render_template('hub/sent.html', sent_at=ls.get('sent_at'), text=text, tier=tier(), off=reporting_off())
