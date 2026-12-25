"""USB sticks, their names, which port they are in, and each trip to the radio operator
(2026-10-27, package usbsticks-20261027; plan: project note usb-sticks-ports-plan-20261027.md).

The owner, 27 Oct:
  * Two kinds of approved stick: a CARRY stick goes to the radio operator (the hand-off writes to
    it); a KEEP stick stays at the site (the copy of every message, also while sending by stick).
  * Names <short name>-C1 / -K1 (a stick's name holds 11 characters at most; since 28 Oct just <short>-1).  The short name is
    up to 6 letters or numbers, from this server's name unless an admin sets it; every stick's tag
    also carries this server's own id, so two servers never mix up their sticks.
  * The Manager card shows where each stick is: a picture of the Raspberry Pi's port end with the
    CARRY and KEEP ports lit, or words on other computers.  A stick in a port not seen before asks
    once which port it is (and, in a USB hub, which hub port from the left).
  * Each time a carry stick is plugged in is a trip: a hand-off slip, an ICS-309 the ham opens with
    the Winlink standard form's Load button, on the stick and here (view, print, download).
  * "Mark sent" when the stick or the signed slip comes back (the ham's call sign and the time),
    "Mark confirmed" when delivery is reported.  Both go into the message log, so Sent Messages,
    the history and our ICS-309 show all four times: filed, left us, sent, confirmed.

2026-10-28 (usbsticks2: "great plan"): ONE kind of stick.  Every approved stick goes to the radio
operator and is just numbered (KJ6TTN-1, KJ6TTN-2).  The full copy (every message as Load-ready files, the
running ICS-309 and the times list) is kept on this server and downloads as one zip; a stick keeps a copy
too only when "also keep a safety copy on this stick" is on.  The ICS-309 opens as the real Winlink form.

The USB helper (usb_handoff/handoff_helper.py) does all writing to sticks; this module only reads
its status and records, and writes requests and the log.  Routes are on the hand-off blueprint.
"""

import glob
import json
import os
import re
import uuid as uuidlib
from datetime import datetime, timezone
from typing import Dict, List, Optional

from flask import (Response, abort, current_app, flash, redirect, render_template, request,
                   session, url_for)
from markupsafe import Markup

import message_log
import stick_files
from handoff_view import _back, _login_required, _read, _write, folder, handoff_bp

SHORT = re.compile(r'^[A-Z0-9]{1,6}$')
TRIP_ID = re.compile(r'^[A-Za-z0-9_-]{1,80}$')
CALL = re.compile(r'^[A-Z0-9/]{3,12}$')
ROLES_ALLOWED = ('admin', 'operator')
SHOW_TRIPS = 10

# The port end of each computer we can draw, left to right as you look at the ports, board flat,
# chips up (draw only what we can know).  Each group is a stack of ports, top then bottom.
# The person checks it against their own computer once (Flip if it is the other way round).
DRAWINGS = {
    'pi4': {'name': 'Raspberry Pi 4', 'groups': [('usb2', 'Black USB 2'), ('usb3', 'Blue USB 3'), ('eth', 'Network jack')]},
    'pi5': {'name': 'Raspberry Pi 5', 'groups': [('eth', 'Network jack'), ('usb3', 'Blue USB 3'), ('usb2', 'Black USB 2')]},
    'pi3bplus': {'name': 'Raspberry Pi 3 B+', 'groups': [('eth', 'Network jack'), ('usb2', 'USB'), ('usb2', 'USB')]},
}
SIDES = ('Front', 'Back', 'Left side', 'Right side', 'Top')
SPOTS = ('Left', 'Middle', 'Right', 'Top', 'Bottom', 'Top left', 'Top right', 'Bottom left', 'Bottom right', 'Only one')


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def _allowed() -> bool:
    return bool(session.get('logged_in')) and session.get('role') in ROLES_ALLOWED


# --- this server: id and short name ------------------------------------------------------

def _identity_path() -> str:
    import manager_settings
    return os.path.join(manager_settings.data_folder(), 'usb-identity.json')


def clean_short(text: str) -> str:
    return re.sub(r'[^A-Z0-9]', '', str(text or '').upper())[:6]


def default_short(machine_name: str) -> str:
    """The short name a server starts with (2026-10-29): the LAST part of its name, so kj6ttn-auxcomm gives
    AUXCOM and kj6ttn-gobox gives GOBOX (before, both gave KJ6TTN and their sticks could not be told apart)."""
    parts = [p for p in re.split(r'[^A-Za-z0-9]+', str(machine_name or '')) if p]
    return clean_short(parts[-1]) if parts else ''


def machine_name() -> str:
    return str(((_read(folder('status.json'), {}) or {}).get('machine') or {}).get('name') or '')


def identity() -> Dict:
    """{'server_id', 'short', 'set_by'}; made on first use (a random id, and the short name from this
    server's own name, e.g. KJ6TTN or GOBOX)."""
    path = _identity_path()
    ident = _read(path, {}) or {}
    changed = False
    if not re.match(r'^[a-f0-9]{12,32}$', str(ident.get('server_id', ''))):
        ident['server_id'] = uuidlib.uuid4().hex[:16]
        changed = True
    name = machine_name()
    if not SHORT.match(str(ident.get('short', ''))):
        ident['short'] = default_short(name) or 'KJ6TTN'
        changed = True
    elif not ident.get('set_by') and name and ident['short'] == clean_short(name) and default_short(name) \
            and default_short(name) != ident['short']:
        # Made by the old rule (first 6 of the whole name) and never set by an admin: move to the new default.
        ident['short'], ident['was'] = default_short(name), ident['short']
        changed = True
    if changed:
        _write(path, ident)
    return ident


def info_fields() -> Dict:
    """What the helper needs for names, the slip and the 309 (added to handoff/info.json)."""
    ident = identity()
    site, place, call = '', '', ''
    try:
        import manager_settings
        s = manager_settings.load()
        site = s.get('site_name') or s.get('site_title') or ''     # 2026-10-28: "This site" name first
        import rri_batch
        place, call = rri_batch.origin_place(), rri_batch.station_call()
        if call == rri_batch.NO_CALL:      # no call sign set: leave the 309's operator boxes empty
            call = ''
    except Exception:
        pass
    machine = (_read(folder('status.json'), {}) or {}).get('machine') or {}
    return {'server_id': ident['server_id'], 'short': ident['short'],
            'server_name': machine.get('name') or ident['short'], 'site': ' - '.join(x for x in (site, place) if x),
            'task_name': (site or place or ident['short'])[:50], 'from_id': ident['short'][:13], 'call': call or ''}


# --- ports ---------------------------------------------------------------------------------

def _ports() -> Dict:
    p = _read(folder('ports.json'), {}) or {}
    p.setdefault('map', {})
    p.setdefault('hubs', {})
    p.setdefault('flip', False)
    return p


def drawing(machine: Dict, flip: bool) -> Optional[Dict]:
    d = DRAWINGS.get((machine or {}).get('kind') or '')
    if not d:
        return None
    groups = list(enumerate(d['groups']))
    if flip:
        groups = groups[::-1]
    out = []
    for i, (kind, label) in groups:
        spots = [] if kind == 'eth' else [('g%d-top' % i, 'top'), ('g%d-bottom' % i, 'bottom')]
        out.append({'kind': kind, 'label': label, 'spots': spots})
    return {'name': d['name'], 'groups': out}


def spot_words(spot: str, machine: Dict) -> str:
    """'g1-top' -> 'top Blue USB 3 port'."""
    m = re.match(r'^g(\d)-(top|bottom)$', spot or '')
    d = DRAWINGS.get((machine or {}).get('kind') or '')
    if not m or not d or int(m.group(1)) >= len(d['groups']):
        return ''
    return '%s %s port' % (m.group(2), d['groups'][int(m.group(1))][1])


def hub_port(port: Dict) -> Optional[int]:
    try:
        return int(str(port.get('devpath', '')).split('.')[-1])
    except ValueError:
        return None


def where(stick: Dict, machine: Dict, ports: Dict) -> Dict:
    """Where this stick is, for the card: the spot to light, words, and what is still unknown."""
    port = stick.get('port') or {}
    hub = port.get('hub') if isinstance(port.get('hub'), dict) else None
    key = (hub or {}).get('key') if hub else port.get('key', '')
    out = {'key': key or '', 'spot': '', 'words': '', 'known': False, 'hub': None, 'hub_known': True}
    if not key:
        out['words'] = 'port not known (the server could not tell)'
        out['known'] = True               # nothing to ask
        return out
    mapped = ports['map'].get(key) or {}
    out['spot'] = mapped.get('spot', '')
    computer = spot_words(out['spot'], machine) if out['spot'] else mapped.get('words', '')
    out['known'] = bool(out['spot'] or mapped.get('words'))
    if hub:
        raw = hub_port(port)
        order = (ports['hubs'].get(hub['key']) or {}).get('order') or {}
        pos = order.get(str(raw)) if raw is not None else None
        name = hub.get('product') or 'USB hub'
        out['hub'] = {'key': hub['key'], 'name': name, 'ports': hub.get('ports') or 0, 'raw': raw, 'pos': pos}
        out['hub_known'] = pos is not None
        hub_text = 'in a USB hub (%s%s)' % (name, ', %d ports' % hub['ports'] if hub.get('ports') else '')
        if pos is not None:
            hub_text += ', hub port %s from the left' % pos
        elif raw is not None:
            hub_text += ', hub port %s' % raw
        out['words'] = hub_text + ('; the hub is in the %s' % computer if computer else '')
    else:
        out['words'] = computer
    return out


# --- trips ---------------------------------------------------------------------------------

def _done_records() -> List[Dict]:
    out = []
    for path in glob.glob(folder('done', '*.json')):
        d = _read(path)
        if isinstance(d, dict):
            out.append(d)
    out.sort(key=lambda d: (d.get('at', ''), d.get('file', '')))
    return out


def trip(tid: str) -> Optional[Dict]:
    if not TRIP_ID.match(tid or ''):
        return None
    t = _read(folder('trips', tid + '.json'))
    return t if isinstance(t, dict) else None


def trip_items(tid: str, done: Optional[List[Dict]] = None) -> List[Dict]:
    return stick_files.by_number([d for d in (done if done is not None else _done_records()) if d.get('trip') == tid])


def _marks_path(tid: str) -> str:
    os.makedirs(folder('marks'), exist_ok=True)
    return folder('marks', tid + '.json')


def marks(tid: str) -> Dict:
    return _read(_marks_path(tid), {}) or {}


def trips(limit: int = SHOW_TRIPS) -> List[Dict]:
    op = {}
    try:                                   # 31 Oct 2026: the radio operator's own ICS-309, read back from the stick
        import operator309
        operator309.import_new()
        op = operator309.results_by_trip()
    except Exception:
        current_app.logger.exception("could not read the radio operator's ICS-309")
    done = _done_records()
    rows = []
    for path in sorted(glob.glob(folder('trips', '*.json'))):
        t = _read(path)
        if not isinstance(t, dict) or not t.get('id'):
            continue
        items = trip_items(t['id'], done)
        if not items:
            continue
        f = stick_files.slip_facts(items)
        rows.append(dict(t, count=len(items), facts=f, marks=marks(t['id']), oplogs=op.get(t['id'], [])))
    rows.sort(key=lambda t: t.get('started', ''), reverse=True)
    return rows[:limit]


def _before(items: List[Dict], done: List[Dict]) -> Optional[int]:
    nums = [int(d['number']) for d in items if str(d.get('number', '')).isdigit()]
    if not nums:
        return None
    first = min(nums)
    older = [int(d['number']) for d in done if str(d.get('number', '')).isdigit() and int(d['number']) < first]
    return max(older) if older else None


def _parse_time(text: str) -> str:
    """A time typed on the card ('2026-10-27 19:05', '1905', '19:05Z') as UTC ISO, or ''."""
    t = ' '.join(str(text or '').upper().replace('Z', '').split())
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    m = re.match(r'^(\d{4}-\d{2}-\d{2})[ T](\d{1,2}):?(\d{2})$', t) or re.match(r'^()(\d{1,2}):?(\d{2})$', t)
    if not m:
        return ''
    day = m.group(1) or today
    h, mi = int(m.group(2)), int(m.group(3))
    if h > 23 or mi > 59:
        return ''
    try:
        datetime.strptime(day, '%Y-%m-%d')
    except ValueError:
        return ''
    out = '%sT%02d:%02d:00Z' % (day, h, mi)
    if not m.group(1) and out > _now():           # "1940" typed after midnight UTC means yesterday's 19:40
        from datetime import timedelta
        day = (datetime.strptime(day, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
        out = '%sT%02d:%02d:00Z' % (day, h, mi)
    return out


def _numbers_in(text: str) -> List[int]:
    """'41-45, 50' -> [41..45, 50]."""
    out = []
    for part in re.split(r'[,\s]+', str(text or '')):
        m = re.match(r'^(\d{1,6})(?:-(\d{1,6}))?$', part)
        if not m:
            continue
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if a <= b and b - a <= 5000:
            out += list(range(a, b + 1))
    return out


# --- times for the keep stick's list (filed, left us, sent, confirmed) -------------------------

_times_cache = {'mtime': None, 'data': ({}, {})}


def log_times() -> tuple:
    """({seq: times}, {file: times}) from the message log, read again only when it changed."""
    path = message_log.path()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}, {}
    if _times_cache['mtime'] == mtime:
        return _times_cache['data']
    by_seq, by_file = {}, {}

    def put(entry, key, value, who=''):
        targets = []
        seqs = [s for s in (entry.get('seqs') or []) if s is not None]
        if entry.get('seq') is not None:
            seqs.append(entry['seq'])
        for s in seqs:
            targets.append(by_seq.setdefault(int(s), {}))
        if entry.get('file'):
            targets.append(by_file.setdefault(str(entry['file']), {}))
        for t in targets:
            t[key] = value
            if who:
                t['sent_by'] = who
    try:
        for e in message_log.read():
            ev, at = e.get('event'), e.get('at', '')
            if ev == 'usb_copied':
                put(e, 'left', at)
            elif ev == 'usb_sent':
                put(e, 'sent', e.get('sent') or at, e.get('call', ''))
            elif ev in ('picked_up', 'agency_collected'):
                put(e, 'sent', at, e.get('who', 'Winlink'))
            elif ev == 'usb_confirmed':
                put(e, 'confirmed', e.get('confirmed') or at)
    except Exception:
        current_app.logger.exception('could not read message times for the USB keep stick')
    _times_cache.update(mtime=mtime, data=(by_seq, by_file))
    return by_seq, by_file


def manifest_times(items: List[Dict]) -> Dict[str, Dict]:
    by_seq, by_file = log_times()
    out = {}
    for i in items:
        t = {}
        if i.get('seq') is not None:
            t.update(by_seq.get(int(i['seq'])) or {})
        if i.get('kind') == 'agency' and i.get('source'):
            t.update(by_file.get(str(i['source'])) or {})
        name = str(i.get('name') or '')
        parts = name.split(' - ', 3)
        if len(parts) == 4:
            t['sender'] = parts[3]
        if t:
            out[i['id']] = t
    return out


# --- the card ------------------------------------------------------------------------------

def _options_path() -> str:
    return folder('stick-options.json')


def safety_map() -> Dict[str, bool]:
    """{uuid: True} for sticks that also keep a safety copy while sending by stick (read by the helper too)."""
    opts = _read(_options_path(), {}) or {}
    return {k: bool((v or {}).get('safety')) for k, v in opts.items() if isinstance(v, dict)} if isinstance(opts, dict) else {}


def set_safety(uuid: str, on: bool) -> None:
    if not re.match(r'^[A-Za-z0-9-]{1,64}$', uuid or ''):
        return
    opts = _read(_options_path(), {}) or {}
    if not isinstance(opts, dict):
        opts = {}
    opts[uuid] = {'safety': bool(on), 'by': session.get('username', ''), 'at': _now()}
    _write(_options_path(), opts)


def _leave_path() -> str:
    return folder('stick-leave.json')


def leave_map() -> Dict[str, Dict]:
    """2026-10-30 : sticks someone chose to "Leave alone" (not for messages: storing files, backing up the
    server).  {uuid: {by, at}}.  The helper never writes to a stick that is not approved, so this only changes what
    the card shows: one quiet line instead of asking what the stick is for."""
    d = _read(_leave_path(), {}) or {}
    return {k: v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


def set_leave(uuid: str, on: bool) -> None:
    if not re.match(r'^[A-Za-z0-9-]{1,64}$', uuid or ''):
        return
    d = leave_map()
    if on:
        d[uuid] = {'by': session.get('username', ''), 'at': _now()}
    else:
        d.pop(uuid, None)
    _write(_leave_path(), d)


def writing_now() -> int:
    """Messages being written to a stick right now (live, not the helper's last count: 2026-10-28 fix for
    "OK to pull" shown while the stick was still being written).  -1 = writing, count unknown."""
    import handoff_view
    n = 0
    try:
        if handoff_view.enabled():
            n = len(handoff_view.waiting_public()) + len(handoff_view.waiting_agency()) + handoff_view._batches_waiting()
    except Exception:
        n = 0
    if not n and handoff_view.busy_now():
        return -1
    if not n:                     # review 2026-10-28: the safety copy still going onto a stick for the radio operator
        st = _read(folder('status.json'), {}) or {}
        if any(k.get('role') == 'carry' and ((k.get('copy') or {}).get('pending') or k.get('uuid') in (st.get('naming') or []))
               for k in st.get('sticks') or []):
            return -1
    return n


def naming_now(st: Optional[Dict] = None) -> List[str]:
    """Sticks being named right now (the helper's list, and requests the host has not picked up yet)."""
    st = st if st is not None else (_read(folder('status.json'), {}) or {})
    out = set(st.get('naming') or [])
    req = _read(os.path.join(_usb_dir(), 'label.json'), {}) or {}
    for i in (req.get('items') or []) if isinstance(req, dict) else []:
        if isinstance(i, dict) and i.get('uuid'):
            out.add(str(i['uuid']))
    return sorted(out)


def card_data() -> Dict:
    st = _read(folder('status.json'), {}) or {}
    machine = st.get('machine') or {}
    ports = _ports()
    sticks = []
    for k in st.get('sticks') or []:
        if k.get('backup'):
            continue
        w = where(k, machine, ports)
        sticks.append(dict(k, where=w, old_name=bool(k.get('role') in ('carry', 'keep') and k.get('label')
                                                   and not str(k.get('label')).startswith(identity()['short'] + '-'))))
    lit = {}
    for k in sticks:
        if k.get('approved') and k['where'].get('spot'):
            lit[k['where']['spot']] = k
    label_result = _read(os.path.join(_usb_dir(), 'label-result.json'), {}) or {}
    return {'machine': machine, 'drawing': drawing(machine, ports['flip']), 'flip': ports['flip'],
            'sticks': sticks, 'lit': lit, 'trips': trips(), 'identity': identity(), 'sides': SIDES, 'spots': SPOTS,
            'label_results': (label_result.get('results') or [])[-3:], 'waiting': writing_now(),
            'safety': safety_map(), 'leave': leave_map(), 'handoff_on': _handoff_on(), 'form309': bool(_form309()), 'naming': naming_now(st),
            'ask': [k for k in sticks if k.get('approved') and (not k['where']['known'] or not k['where']['hub_known'])]}


def _handoff_on() -> bool:
    try:
        import handoff_view
        return handoff_view.enabled()
    except Exception:
        return False


def _usb_dir() -> str:
    import manager_settings
    d = os.path.join(manager_settings.data_folder(), 'usb')
    os.makedirs(d, exist_ok=True)
    return d


@handoff_bp.app_template_global('usb_event309_pages')
def usb_event309_pages() -> int:
    try:
        return full_copy_summary()['pages']
    except Exception:
        return 1


@handoff_bp.app_template_global('usb_sticks_card')
def usb_sticks_card(h=None, c=None):
    """The sticks, one line each (2026-10-29: with the copy details of each stick, so nothing is said twice)."""
    try:
        return Markup(render_template('handoff/_sticks.html', u=card_data(), h=h or {}, c=c or {}))
    except Exception:
        current_app.logger.exception('could not draw the USB sticks part of the card')
        return ''


@handoff_bp.app_template_global('usb_trips_card')
def usb_trips_card():
    """Trips to the radio operator, on Sent Messages (2026-10-29). Nothing when there are none."""
    try:
        u = card_data()
        if not u['trips']:
            return ''
        return Markup(render_template('handoff/_trips.html', u=u))
    except Exception:
        current_app.logger.exception('could not draw the trips card')
        return ''


# --- routes --------------------------------------------------------------------------------

def _back_sticks():
    return redirect(url_for('manager', tab='general') + '#usbsticks')


def _back_trips():
    # Trips are on Sent Messages since 2026-10-29 .
    return redirect(url_for('manager', tab='sent') + '#tripsCard')


@handoff_bp.route('/manager/usb/short', methods=['POST'])
@_login_required
def save_short():
    if session.get('role') != 'admin':
        flash('Only an admin can change the short name.', 'error')
        return _back_sticks()
    short = clean_short(request.form.get('short'))
    if not SHORT.match(short):
        flash('Use 1 to 6 letters or numbers for the short name, for example KJ6TTN or RSP.', 'error')
        return _back_sticks()
    ident = identity()
    ident.update(short=short, set_by=session.get('username', ''), set_at=_now())
    _write(_identity_path(), ident)
    flash('Short name set to %s. Sticks are named %s-1, %s-2 and so on, and the Server Message Backup USB %s-BAK; '
          'sticks already named get the new name the next time they are plugged in.' % (short, short, short, short), 'success')
    return _back_sticks()


@handoff_bp.route('/manager/usb/port', methods=['POST'])
@_login_required
def set_port():
    """Which port a stick is in (a spot on the picture, or words), and for a hub, which hub port."""
    if not _allowed():
        abort(403)
    key = str(request.form.get('key', ''))[:300]
    if not key or '|' not in key:
        flash('No such port.', 'error')
        return _back_sticks()
    ports = _ports()
    spot = request.form.get('spot', '')
    if spot:
        if not re.match(r'^g\d-(top|bottom)$', spot):
            flash('No such port on the picture.', 'error')
            return _back_sticks()
        # one spot is one port: a spot chosen again moves to the new key
        for k in [k for k, v in ports['map'].items() if v.get('spot') == spot and k.split('|')[1:2] == key.split('|')[1:2]]:
            del ports['map'][k]
        ports['map'][key] = {'spot': spot, 'by': session.get('username', ''), 'at': _now()}
    elif request.form.get('side'):
        side, pos = request.form.get('side', ''), request.form.get('position', '')
        if side not in SIDES or pos not in SPOTS:
            flash('Choose the side and the place of the port.', 'error')
            return _back_sticks()
        ports['map'][key] = {'words': ('%s, %s' % (side, pos.lower())) if pos != 'Only one' else '%s, the only port there' % side,
                             'by': session.get('username', ''), 'at': _now()}
    hub_key = str(request.form.get('hub_key', ''))[:300]
    raw, pos = request.form.get('hub_raw', ''), request.form.get('hub_pos', '')
    if hub_key and raw.isdigit() and pos.isdigit() and 1 <= int(pos) <= 16:
        h = ports['hubs'].setdefault(hub_key, {'order': {}})
        h['order'][raw] = int(pos)
    _write(folder('ports.json'), ports)
    flash('Port noted.', 'success')
    return _back_sticks()


@handoff_bp.route('/manager/usb/flip', methods=['POST'])
@_login_required
def flip():
    if not _allowed():
        abort(403)
    ports = _ports()
    ports['flip'] = not ports['flip']
    _write(folder('ports.json'), ports)
    flash('Picture turned the other way round.', 'success')
    return _back_sticks()


@handoff_bp.route('/manager/usb/forget-ports', methods=['POST'])
@_login_required
def forget_ports():
    if session.get('role') != 'admin':
        abort(403)
    _write(folder('ports.json'), {'map': {}, 'hubs': {}, 'flip': _ports()['flip']})
    flash('Ports forgotten: each stick asks again which port it is in.', 'success')
    return _back_sticks()


def _trip_or_404(tid: str) -> Dict:
    t = trip(tid)
    if not t:
        abort(404)
    return t


@handoff_bp.route('/manager/usb/trip/<tid>/slip')
@_login_required
def trip_slip(tid):
    if not _allowed():
        abort(403)
    t = _trip_or_404(tid)
    done = _done_records()
    items = trip_items(tid, done)
    page = stick_files.slip_html(t, items, info_fields(), _before(items, done), marks(tid))
    return Response(page, mimetype='text/html; charset=utf-8')


def _trip_309(tid: str):
    t = _trip_or_404(tid)
    items = trip_items(tid)
    info = info_fields()
    rows = stick_files.carry_rows(items, info['from_id'])
    header = {'task_name': info['task_name'], 'prepared': stick_files.short_time(t.get('last_write') or _now())}
    return t, rows, header


@handoff_bp.route('/manager/usb/trip/<tid>/309')
@_login_required
def trip_309(tid):
    if not _allowed():
        abort(403)
    t, rows, header = _trip_309(tid)
    page = stick_files.ics309_html('ICS-309 for USB stick %s (%s)' % (t.get('label', ''), stick_files.short_time(t.get('started'))),
                                   rows, header)
    return Response(page, mimetype='text/html; charset=utf-8')


@handoff_bp.route('/manager/usb/trip/<tid>/309-<int:n>.txt')
@_login_required
def trip_309_file(tid, n):
    if not _allowed():
        abort(403)
    t, rows, header = _trip_309(tid)
    pages = stick_files.pages(rows)
    if not 1 <= n <= len(pages):
        abort(404)
    name = 'ICS-309 %s page %d of %d.txt' % (re.sub(r'[^A-Za-z0-9-]', '', t.get('label', '')) or 'stick', n, len(pages))
    return Response(stick_files.ics309_save(pages[n - 1], header), mimetype='text/plain; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="%s"' % name})


@handoff_bp.route('/manager/usb/safety', methods=['POST'])
@_login_required
def save_safety():
    """2026-10-28: "also keep a safety copy on this stick" (while sending by USB stick)."""
    if session.get('role') != 'admin':
        flash('Only an admin can change what goes on a stick.', 'error')
        return _back_sticks()
    uuid = str(request.form.get('uuid', ''))
    if not re.match(r'^[A-Za-z0-9-]{1,64}$', uuid):
        flash('No such stick.', 'error')
        return _back_sticks()
    on = request.form.get('safety') == 'on'
    set_safety(uuid, on)
    flash('Safety copy on this stick: %s. %s' % ('on' if on else 'off', 'The copy is written within a minute (about '
          'a second a message; the first time can take a few minutes on a busy event).' if on else
          'The full copy stays on this server either way.'), 'success')
    return _back_sticks()


@handoff_bp.route('/manager/usb/leave', methods=['POST'])
@_login_required
def save_leave():
    """2026-10-30 : "Leave it alone" for a stick that is not for messages, and "Use it" to ask again."""
    uuid = str(request.form.get('uuid', ''))
    if not re.match(r'^[A-Za-z0-9-]{1,64}$', uuid):
        flash('No such stick.', 'error')
        return _back_sticks()
    on = request.form.get('leave') == 'on'
    set_leave(uuid, on)
    flash('Stick %s: %s' % (uuid, 'left alone. This server does not write to it; use it for anything else. '
                            'Safely remove it before pulling it out.' if on else
                            'choose what it is for (Message Transfer USB or Server Message Backup USB).'), 'success')
    return _back_sticks()


# --- the ICS-309 as the real Winlink form (2026-10-27 20:48) ---------------------------

FORM309 = 'Form-309_Initial.html'


def _form309() -> str:
    try:
        import form_view
        return form_view.find_form(FORM309) or ''
    except Exception:
        return ''


def _show309(rows: List[Dict], header: Dict, n: int, title: str, download: str):
    import form_view
    rel = _form309()
    pages = stick_files.pages(rows)
    if not 1 <= n <= len(pages):
        abort(404)
    if not rel:
        return None
    data = stick_files.form309_fields(pages[n - 1], header, n, len(pages))
    print_now = request.args.get('print') == '1'
    back = url_for('manager', tab='general') + '#usbsticks'
    acts = ['<a href="%s" style="color:#fff">&larr; Back to the Manager</a>' % back,
            '<a href="%s" style="color:#fff">Download for Winlink Express (Load)</a>' % download,
            '<a href="#" onclick="window.print();return false" style="color:#fff">Print</a>']
    if len(pages) > 1:
        acts.append('Page %d of %d' % (n, len(pages)))
    return form_view.render_form(rel, data, title, ' &middot; '.join(acts), print_now=print_now)


@handoff_bp.route('/manager/usb/trip/<tid>/309/<int:n>/form')
@_login_required
def trip_309_form(tid, n):
    if not _allowed():
        abort(403)
    t, rows, header = _trip_309(tid)
    page = _show309(rows, header, n, 'ICS-309 for USB stick %s, view only' % t.get('label', ''),
                    url_for('handoff.trip_309_file', tid=tid, n=n))
    return page if page is not None else redirect(url_for('handoff.trip_309', tid=tid))


def event_rows() -> tuple:
    """The whole event's ICS-309 (every message this server has), and the items with every time we know."""
    import usb_copy
    index = usb_copy._index()
    items = sorted(index.values(), key=lambda i: (i.get('filed') or '', i['id']))
    times = manifest_times(items)
    full = []
    for i in items:
        t = times.get(i['id']) or {}
        d = dict(i, **{k: t.get(k, '') for k in ('left', 'sent', 'sent_by', 'confirmed', 'sender')})
        d['number'] = i.get('seq')
        if i.get('kind') == 'agency':
            item = _read(usb_copy.folder('items', i['id'] + '.json'), {}) or {}
            d['send_to'] = stick_files.form_to(item.get('content', ''))
        else:
            item = _read(usb_copy.folder('items', i['id'] + '.json'), {}) or {}
            try:
                d['send_to'] = str((json.loads(item.get('content') or '{}') or {}).get('Mailthisto') or '')
            except ValueError:
                d['send_to'] = ''
        d['file'] = '%s/%s/%s.txt' % (PLACE_DIR.get(i.get('place') or 'active', 'Waiting to send'), i.get('day') or 'undated',
                                      i.get('name') or i['id'])
        full.append(d)
    info = info_fields()
    rows = stick_files.keep_rows(full, info['from_id'])
    # The whole-event log is this station's own: its call sign as Operator Name and Station ID (28 Oct).
    # A trip's ICS-309 leaves both empty: the radio operator who sends the messages fills them in.
    header = {'task_name': info['task_name'], 'prepared': stick_files.short_time(_now()),
              'operator': info.get('call', ''), 'station': info.get('call', '')}
    return full, rows, header


PLACE_DIR = {'active': 'Waiting to send', 'collected': 'Collected', 'not_sent': 'Not sent (deleted)'}


@handoff_bp.route('/manager/usb/event309/<int:n>/form')
@_login_required
def event_309_form(n):
    if not _allowed():
        abort(403)
    _items, rows, header = event_rows()
    page = _show309(rows, header, n, 'ICS-309 for the whole event (every message on this server), view only',
                    url_for('handoff.event_309_file', n=n))
    if page is None:
        return Response(stick_files.ics309_html('ICS-309 for the whole event', rows, header), mimetype='text/html; charset=utf-8')
    return page


@handoff_bp.route('/manager/usb/event309-<int:n>.txt')
@_login_required
def event_309_file(n):
    if not _allowed():
        abort(403)
    _items, rows, header = event_rows()
    pages = stick_files.pages(rows)
    if not 1 <= n <= len(pages):
        abort(404)
    return Response(stick_files.ics309_save(pages[n - 1], header), mimetype='text/plain; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="ICS-309 whole event page %d of %d.txt"' % (n, len(pages))})


def full_copy_summary() -> Dict:
    try:
        import usb_copy
        summary = _read(usb_copy.folder('summary.json'), {}) or {}
    except Exception:
        summary = {}
    total = int(summary.get('total') or 0)
    return {'total': total, 'pages': max(1, (total + stick_files.ROWS_PER_PAGE - 1) // stick_files.ROWS_PER_PAGE),
            'at': summary.get('at', '')}


@handoff_bp.route('/manager/usb/full-copy.zip')
@_login_required
def full_copy_zip():
    """Every message as the Load-ready file, the event's ICS-309 and the times list, as one zip (2026-10-27)."""
    if not _allowed():
        abort(403)
    import tempfile
    import zipfile
    import usb_copy
    items, rows, header = event_rows()
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H%MZ')
    top = 'KJ6TTN-messages %s' % stamp
    tmp = tempfile.SpooledTemporaryFile(max_size=64 * 1024 * 1024)
    used = set()
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
        for d in items:
            item = _read(usb_copy.folder('items', d['id'] + '.json'), {}) or {}
            if item.get('content') is None:
                continue
            path = '%s/%s' % (top, d['file'])
            n = 2
            while path in used:
                path = '%s/%s (%d).txt' % (top, d['file'][:-4], n)
                n += 1
            used.add(path)
            z.writestr(path, str(item['content']))
        pages = stick_files.pages(rows)
        for n, page in enumerate(pages, 1):
            z.writestr('%s/ICS-309/ICS-309 page %d of %d.txt' % (top, n, len(pages)), stick_files.ics309_save(page, header))
        z.writestr('%s/Message times.csv' % top, stick_files.list_csv(items))
        z.writestr('%s/README.txt' % top, '\r\n'.join([
            'KJ6TTN full copy of every message, made %s' % stamp,
            '',
            'Waiting to send / Collected / Not sent (deleted): one file per message, the form\'s own Save data.',
            'In Winlink Express open the same form (for example ICS USA Forms > ICS 213, or the RRI Welfare',
            'Radiogram) and press Load, then pick the file.',
            'ICS-309: the whole event\'s communications log, 30 rows a page. Winlink Express > ICS USA Forms >',
            'ICS 309 > Load Form 309 Data, pick a page.',
            'Message times.csv: filed, left us, sent by the radio operator, confirmed, for every message.',
            '',
            'It holds names, phone numbers and addresses: keep it safe.', '']))
    size = tmp.tell()
    tmp.seek(0)
    current_app.logger.info('full copy downloaded by %s: %d messages, %d bytes', session.get('username'), len(items), size)

    def stream():
        try:
            while True:
                chunk = tmp.read(256 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            tmp.close()
    return Response(stream(), mimetype='application/zip', headers={
        'Content-Disposition': 'attachment; filename="%s.zip"' % top, 'Content-Length': str(size),
        'Cache-Control': 'no-store'})


@handoff_bp.route('/manager/usb/trip/<tid>/sent', methods=['POST'])
@_login_required
def mark_sent(tid):
    """The carry stick or its signed slip came back: the ham sent these ("Mark sent")."""
    if not _allowed():
        abort(403)
    t = _trip_or_404(tid)
    call = re.sub(r'\s', '', str(request.form.get('call', '')).upper())
    name = ' '.join(str(request.form.get('name', '')).split())[:40]
    sent = _parse_time(request.form.get('sent', '')) or _now()
    if not CALL.match(call):
        flash('Type the radio operator\'s call sign (letters and numbers, for example KJ6TTN).', 'error')
        return _back_trips()
    if marks(tid).get('call'):
        flash('This trip was already marked sent by %s.' % marks(tid)['call'], 'warning')
        return _back_trips()
    items = by_message(trip_items(tid))
    seqs = sorted(int(d['seq']) for d in items if d.get('kind') == 'public' and str(d.get('seq', '')).isdigit())
    who = session.get('username', '')
    _write(_marks_path(tid), {'call': call, 'name': name, 'sent': sent, 'by': who, 'at': _now()})   # first: no double log
    if seqs:
        message_log.append('usb_sent', seqs=seqs, stick=t.get('label', ''), call=call, name=name, sent=sent, by=who)
    for d in items:
        if d.get('kind') != 'public' and d.get('source'):
            message_log.append('usb_sent', file=d['source'], form=d.get('form', ''), stick=t.get('label', ''),
                               call=call, name=name, sent=sent, by=who)
    _refresh_copy()
    flash('Marked sent by %s at %s UTC: %d message%s from %s.' % (call, stick_files.short_time(sent), len(items),
                                                                  '' if len(items) == 1 else 's', t.get('label', '')), 'success')
    return _back_trips()


def by_message(items: List[Dict]) -> List[Dict]:
    """9 Nov 2026 : a batch file stands for each public message in it, so Mark sent and Mark confirmed
    record every message number (and confirming typed numbers can pick single messages out of a batch)."""
    out = []
    for d in items:
        if d.get('kind') != 'batch':
            out.append(d)
            continue
        for n in d.get('numbers') or []:
            if str(n).isdigit():
                out.append(dict(d, kind='public', seq=int(n), number=int(n), source='',
                                id='%s#%s' % (d.get('id', ''), n)))
    return out


@handoff_bp.route('/manager/usb/trip/<tid>/confirmed', methods=['POST'])
@_login_required
def mark_confirmed(tid):
    """Delivery reported back (all of this trip, or the numbers typed).

    Fix 28 Oct (the owner's QTH test): blank Numbers used to confirm only numbered messages, so a trip of
    served-agency forms without numbers confirmed nothing.  Blank now means every message on the trip,
    numbered or not (an un-numbered form is kept by its file name, as Mark sent does)."""
    if not _allowed():
        abort(403)
    t = _trip_or_404(tid)
    items = by_message(trip_items(tid))

    def num(d):
        n = str(d.get('number', ''))
        return int(n) if n.isdigit() else None
    typed = _numbers_in(request.form.get('numbers', ''))
    if typed:
        chosen = [d for d in items if num(d) is not None and num(d) in set(typed)]
        if not chosen:
            flash('None of those numbers were on %s.' % t.get('label', 'that stick'), 'error')
            return _back_trips()
    else:
        chosen = list(items)
    if not chosen:
        flash('%s has no messages to confirm.' % t.get('label', 'That stick'), 'warning')
        return _back_trips()
    when = _parse_time(request.form.get('confirmed', '')) or _now()
    note = ' '.join(str(request.form.get('note', '')).split())[:120]
    who = session.get('username', '')
    public = [num(d) for d in chosen if d.get('kind') == 'public' and num(d) is not None]
    if public:
        message_log.append('usb_confirmed', seqs=public, stick=t.get('label', ''), confirmed=when, detail=note, by=who)
    for d in chosen:
        if d.get('kind') != 'public' and d.get('source'):
            message_log.append('usb_confirmed', file=d['source'], stick=t.get('label', ''), confirmed=when, detail=note, by=who)
    m = marks(tid)
    m.setdefault('confirmed', {})
    for d in chosen:
        key = str(num(d)) if num(d) is not None else 'file:' + str(d.get('source') or d.get('name') or d.get('id', ''))
        m['confirmed'][key] = when
    _write(_marks_path(tid), m)
    _refresh_copy()
    numbered = sorted(n for n in (num(d) for d in chosen) if n is not None)
    others = len(chosen) - len(numbered)
    what = ', '.join(x for x in (stick_files.ranges(numbered) if numbered else '',
                                 ('%d form%s without a number' % (others, '' if others == 1 else 's')) if others else '') if x)
    flash('Delivery confirmed for %s.' % (what or 'the messages'), 'success')
    return _back_trips()
    when = _parse_time(request.form.get('confirmed', '')) or _now()
    note = ' '.join(str(request.form.get('note', '')).split())[:120]
    who = session.get('username', '')
    public = [d for d in items if d.get('kind') == 'public' and str(d.get('number', '')).isdigit() and int(d['number']) in wanted]
    if public:
        message_log.append('usb_confirmed', seqs=[int(d['number']) for d in public], stick=t.get('label', ''),
                           confirmed=when, detail=note, by=who)
    for d in items:
        if d.get('kind') != 'public' and d.get('source') and str(d.get('number', '')).isdigit() and int(d['number']) in wanted:
            message_log.append('usb_confirmed', file=d['source'], stick=t.get('label', ''), confirmed=when, detail=note, by=who)
    m = marks(tid)
    m.setdefault('confirmed', {})
    for n in wanted:
        m['confirmed'][str(n)] = when
    _write(_marks_path(tid), m)
    _refresh_copy()
    flash('Delivery confirmed for %s.' % (stick_files.ranges(wanted) or 'the messages'), 'success')
    return _back_trips()


def _refresh_copy() -> None:
    try:
        import usb_copy
        usb_copy.write_manifest()
    except Exception:
        current_app.logger.exception('could not update the keep stick list after a mark')
