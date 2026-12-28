"""System problems in one place (2026-10-19): no more banners on every Manager tab.

Anything wrong with the server itself is listed at the top of the System tab,
and the System tab shows a red count, like the Waiting to Send count:

  * free space at or below the room kept for messages (disk_guard)
  * the kit clock out of step or not checked (time_view)
  * problems the monitor has open, or the monitor not reporting (netwatch)
  * the website certificate with fewer than 10 days left (cert_view)
  * the backup helper not reporting (backup_view)
  * a ZIM copy that looks stuck (zim_maker health, Offline Resources)
  * the copy of every message: no copy stick in (yellow), a copy stick failing (red) (usb_copy)
  * program files changed since the last approved tamper check (tamper_view)
  * a kit's network ports (24 Dec 2026, from the station-link helper): a port that has dropped off the computer, LAN 1
    on the QTH's network or another kit's switch, the internet cable in the kit's port, LAN 1 with no address

Message problems (a message not saved, a number unaccounted for, ...) are at the
top of the Waiting to Send tab instead (templates/_waiting_problems.html).
"""

import os
from typing import Dict, List

from flask import Blueprint, current_app, g, session, url_for

system_bp = Blueprint('system_status', __name__)


def _add(out: List[Dict], level: str, short: str, text: str, link: str) -> None:
    out.append({'level': level, 'short': short, 'text': text, 'link': link})


def library_folders() -> List[str]:
    """The library's shelf folders, as the shelf list names them."""
    import station_copy
    return [s['folder'] for s in station_copy.shelves() if s.get('folder')]


def fold_empty_shelves(found: List[Dict]):
    """25 Dec 2026 (Trailer, built with no books: "21 system problems").  (the other problems, how many shelves are
    empty): a page or program problem of a shelf that has no book in it is not a fault, so it is counted, not listed."""
    root = os.environ.get('SHARE_LIBRARY_DIR') or '/share/library'
    if not os.path.isdir(root):
        return found, 0
    empty = set()
    for f in library_folders():
        try:
            if not any(n.endswith('.zim') for n in os.listdir(os.path.join(root, f))):
                empty.add(f)
        except FileNotFoundError:
            empty.add(f)
        except OSError:
            pass                                 # can't tell: keep its problems as they are
    rest, hit = [], set()
    for p in found:
        key = str(p.get('key') or '')
        shelf = ''
        if key.startswith('page:/resources/'):
            shelf = key[len('page:/resources/'):].strip('/')
        elif ':kiwix_shelf_' in key:
            shelf = key.split(':kiwix_shelf_', 1)[1].replace('_', '-')
        if shelf in empty:
            hit.add(shelf)
        else:
            rest.append(p)
    return rest, len(hit)


def problems() -> List[Dict]:
    out: List[Dict] = []
    sys_tab = url_for('manager', tab='system')
    try:
        import disk_guard
        sp = disk_guard.space()
        if sp.get('level'):
            _add(out, sp['level'], 'Disk space', sp.get('text', 'Free space is low.'), sys_tab + '#netwatchCard')
    except Exception:
        current_app.logger.exception('system problems: disk space')
    try:
        import time_view
        st = time_view.status()
        if st.get('known') and st.get('level'):
            for a in st.get('alarms') or [{'level': st['level'], 'text': 'The kit clock needs a look.'}]:
                _add(out, a.get('level') or st['level'], 'Kit clock', a.get('text', ''), sys_tab + '#timeCard')
    except Exception:
        current_app.logger.exception('system problems: clock')
    try:
        import netwatch_view
        nw = netwatch_view.summary()
        if nw.get('available') and not nw.get('alive'):
            _add(out, 'yellow', 'Monitor', 'The system monitor has not reported for a few minutes; it may be stopped.',
                 sys_tab + '#netwatchCard')
        rest, empty = fold_empty_shelves(nw.get('problems') or [])
        if empty:
            _add(out, 'yellow', 'Library', 'No library books yet on %s. Everything else works. To add books: Offline '
                 'Resources, Copy from another station, or download them there.' % (
                     'any shelf' if empty == len(library_folders()) else '%d of the library shelves' % empty),
                 url_for('manager', tab='wiki') + '#copyFromCard')
        for p in rest:
            _add(out, 'red', 'Health', p.get('what', ''), sys_tab + '#netwatchCard')
    except Exception:
        current_app.logger.exception('system problems: monitor')
    try:
        import wifi_signs         # 24 Nov 2026: UniFi's Wi-Fi names no longer match the printed signs
        wp = wifi_signs.unifi_problem()
        if wp:
            _add(out, wp[0], 'Wi-Fi signs', wp[1], sys_tab + '#wifiSignsCard')
    except Exception:
        current_app.logger.exception('system problems: wifi signs')
    import kit_kind     # 30 Oct 2026 : USB-stick-only Pi kit: no certificate helper, no library there
    try:
        import cert_view
        c = {} if kit_kind.usb_only() else cert_view.state()
        if c.get('days') is not None and c['days'] < 10:
            _add(out, 'red', 'Certificate', 'The website certificate runs out in %.0f days. It renews by itself with '
                 'internet; or press Renew now.' % c['days'], sys_tab + '#certCard')
    except Exception:
        current_app.logger.exception('system problems: certificate')
    try:
        import backup_view
        bk = backup_view.summary()
        if bk.get('available') and not bk.get('alive'):
            _add(out, 'yellow', 'Backups', 'The backup helper has not reported since %s UTC; it may be stopped.'
                 % bk.get('updated', '?'), sys_tab + '#backupCard')
    except Exception:
        current_app.logger.exception('system problems: backups')
    try:
        import tamper_view        # 2026-10-26: program files changed since the last approved check
        tp = tamper_view.problem()
        if tp:
            _add(out, tp[0], 'Tamper check', tp[1], sys_tab + '#tamperCard')
    except Exception:
        current_app.logger.exception('system problems: tamper check')
    try:
        import json                # 25 Dec 2026: installed from a copy whose signature didn't check out (get-server.sh)
        import update_view
        with open(os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'update',
                               'unchecked.json'), encoding='utf-8') as fh:
            u = json.load(fh)
        if isinstance(u, dict) and u.get('version') == update_view.this_version():
            _add(out, 'red', 'Unchecked copy', 'This station was installed from a copy that is not the project\'s signed release '
                 '(%s). Update it, or install it again from a copy you trust, before it is used.' % str(u.get('why') or '?')[:200],
                 sys_tab + '#updateCard')
    except FileNotFoundError:
        pass
    except Exception:
        current_app.logger.exception('system problems: unchecked copy')
    try:
        for level, short, text in network_problems():
            _add(out, level, short, text, sys_tab + '#netportsCard')
    except Exception:
        current_app.logger.exception('system problems: network ports')
    try:
        import usb_copy           # 2026-10-25: copy of every message on a USB stick
        c = usb_copy.status()
        if c.get('level'):
            _add(out, c['level'], 'USB copy', c.get('text', ''), url_for('manager', tab='general') + '#handoff')
    except Exception:
        current_app.logger.exception('system problems: USB copy')
    try:
        import library_manager
        import library_shared as shared
        jobs = (shared.read_json(os.path.join(library_manager.zim_dir(), 'jobs.json'), {}) or {}).get('jobs', [])
        if kit_kind.usb_only():
            jobs = []
        for j in jobs:
            h = j.get('health') or {}
            if j.get('state') == 'running' and h.get('level') == 'stuck':
                _add(out, 'red', 'ZIM copy', h.get('text', '%s looks stuck.' % j.get('title', 'A copy')),
                     url_for('manager', tab='wiki') + '#zimCard')
    except Exception:
        current_app.logger.exception('system problems: ZIM copies')
    if kit_kind.boot_stick():   # 12 Nov 2026: no monitor, certificate, backups, tamper check or library there
        out = [p for p in out if p['short'] not in ('Monitor', 'Health', 'Certificate', 'Backups', 'Tamper check',
                                                     'ZIM copy')]
    return out


def network_problems(st=None, now=None):
    """24 Dec 2026 (Trailer): what the station-link helper (root, on the computer itself, every minute) saw on a kit's
    two ports, in plain words with what to do.  [(level, short, text)].  Nothing from a status older than 15 minutes."""
    import calendar
    import time
    if st is None:
        import station_copy
        st = station_copy.link_status()
    if not st or not st.get('ports'):
        return []
    try:
        at = calendar.timegm(time.strptime(st.get('at', ''), '%Y-%m-%dT%H:%M:%SZ'))
    except ValueError:
        return []
    if (now or time.time()) - at > 900:
        return []
    out = []
    ports = st['ports']
    for side, what in (('LAN 1', 'your internet'), ('LAN 2', 'the kit: switch and access point')):
        p = ports.get(side)
        if p and not p.get('there'):
            out.append(('red', 'Network port', 'The network port %s (%s, %s) is missing: the computer doesn\'t see it. '
                        'Shut down, unplug the power for 30 seconds, and start again (a plain restart isn\'t enough). '
                        'If it stays missing, the port has failed.' % (p.get('dev', '?'), side, what)))
    c = st.get('clash')
    if c:
        out.append(('red', 'Network', 'LAN 1 (%s) got the address %s, one of this kit\'s own numbers: it is plugged into '
                    'the QTH\'s network or another kit\'s switch, so the kit\'s own devices can stop answering. Plug LAN 1 '
                    'into your internet instead (a home router, Starlink, an EOC network), or leave it empty.'
                    % (c.get('port', '?'), str(c.get('address', '?')).split('/')[0])))
    r = (st.get('kit_port_router') or {}).get('servers') or []
    l1 = ports.get('LAN 1', {}).get('dev', 'LAN 1')
    kits = [x for x in r if x.startswith('192.168.223.')]
    if kits:
        out.append(('red', 'Network', 'Another kit is handing out addresses on this kit\'s switch (%s): the two kits\' '
                    'networks are joined, and both use the same numbers. Unplug the cable that joins them (to copy '
                    'between two stations, use LAN 1 on each).' % ports.get('LAN 2', {}).get('dev', 'LAN 2')))
    elif r:
        out.append(('red', 'Network', 'A router (%s) is handing out addresses on the kit\'s port (%s): the internet '
                    'cable is in the wrong port. Move it to LAN 1 (%s). Until then this kit may hand out addresses on '
                    'that network too.' % (', '.join(r), ports.get('LAN 2', {}).get('dev', 'LAN 2'), l1)))
    p1 = ports.get('LAN 1')
    if p1 and p1.get('there') and p1.get('cable') and not p1.get('ipv4') and not c:
        lr = st.get('lan1_router')
        if lr is not None and not lr.get('servers'):
            out.append(('yellow', 'Network', 'LAN 1 (%s) has a cable in, but nothing at the other end hands out addresses '
                        '(is the router or Starlink on?). Everything on the kit still works without internet.' % l1))
        elif lr is not None:
            out.append(('yellow', 'Network', 'LAN 1 (%s) has a cable in and a router answers, but LAN 1 has no address '
                        'yet: this kit was set up before 2026.12.24. Press Apply the kit network again '
                        '(System, Network ports card).' % l1))
    return out


@system_bp.app_template_global('system_problems')
def system_problems() -> List[Dict]:
    """Worked out once per page."""
    if not session.get('logged_in'):
        return []
    if '_system_problems' not in g:
        try:
            g._system_problems = problems()
        except Exception:
            current_app.logger.exception('could not work out the system problems')
            g._system_problems = []
    return g._system_problems
