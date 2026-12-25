"""The "NOAA Weather Radio" card on the Manager's Shelter Feed tab, last section (moved from General 26 Oct 2026).

The noaa service (its own container, ``noaa/``) plays the sound.  This
module writes its ``settings.json``, asks it to test the internet streams
(``check.json``) and shows its ``status.json``, all in
``<manager data>/noaa/``.  The public page is /info/noaa/.
"""

import json
import os
import re
import threading
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from functools import wraps
from typing import Dict, List

from markupsafe import Markup
from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

import manager_settings

noaa_bp = Blueprint('noaa', __name__)

STALE_SECONDS = 30
CARD = '#noaaCard'

# NOAA Weather Radio frequencies, with the NWS Los Angeles station on each
# (from the NWS Los Angeles office's station list).  KWO37 on Mt. Lukens
# covers Los Angeles and Ventura counties, so it is the one for Simi Valley.
FREQS = [
    ('162.550', 'KWO37 Los Angeles (Mt. Lukens): Los Angeles and Ventura counties'),
    ('162.400', 'KIH34 Santa Barbara'),
    ('162.425', 'KWL22 Malibu marine / WZ2505 Sandberg'),
    ('162.475', 'WWF62 Santa Barbara marine'),
    ('162.525', 'WNG584 Avalon (Catalina)'),
    ('162.450', 'Other area on 162.450'),
    ('162.500', 'Other area on 162.500'),
]
FREQ_LABELS = dict(FREQS)
CHANNELS = ('162.400', '162.425', '162.450', '162.475', '162.500', '162.525', '162.550')

# Every NOAA Weather Radio transmitter in the US and territories, with the counties each covers
# (2026-10-18, for the GitHub version: users anywhere in the country).  The copy shipped with the code is
# noaa_stations.json; "Check for station list updates" (online) writes a newer one to <manager data>/noaa/
# stations.json, which is used instead while it is good.
STATIONS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'noaa_stations.json')
_cache: Dict = {}
MIN_STATIONS = 800                  # a downloaded list smaller than this is not trusted
NOAA_COUNTIES = 'https://www.nws.noaa.gov/nwr/coverage/ccov.php?State=%s'
NOAA_STATIONS = 'https://www.nws.noaa.gov/nwr/coverage/stations.php?State=%s'


def _valid_list(data) -> bool:
    try:
        n = sum(len(v['stations']) for v in data['states'].values())
        return n >= MIN_STATIONS and all(r[1] in CHANNELS for v in data['states'].values() for r in v['stations'])
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


def station_list() -> Dict:
    """{'source', 'as_of', 'states': {XX: {'name', 'stations': [[call, freq, site, tx, power, wfo]],
    'counties': {county: [[call, same, remarks]]}}}, 'updated': bool}"""
    for path, updated in ((os.path.join(folder(), 'stations.json'), True), (STATIONS_FILE, False)):
        try:
            mt = os.path.getmtime(path)
        except OSError:
            continue
        hit = _cache.get(path)
        if hit and hit[0] == mt:
            return hit[1]
        try:
            with open(path, encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if _valid_list(data):
            data['updated'] = updated
            _cache[path] = (mt, data)
            return data
    return {'source': '', 'as_of': '', 'states': {}, 'updated': False}


def find_station(state: str, call: str):
    st = station_list()['states'].get(state) or {}
    return next((r for r in st.get('stations', []) if r[0] == call), None)


def station_label(row) -> str:
    return '%s %s (%s)' % (row[0], row[2], row[3]) if row[3] and row[3] != row[2] else '%s %s' % (row[0], row[2])
GAINS = [('auto', 'Automatic'), ('10', '10 dB'), ('20', '20 dB'), ('30', '30 dB'), ('40', '40 dB'), ('49.6', 'Highest')]

# Volunteer internet streams that were answering on 2026-10-17 (wxradio.org).
# None covers Simi Valley: KWO37 has no working stream.  They are here as a
# fallback for testing, or for when there is no radio dongle.
STREAMS = [
    {'url': 'http://wxradio.org:8000/CA-Victorville-WXM66', 'label': 'Victorville WXM66, 162.500 (High Desert; nearest stream)'},
    {'url': 'http://wxradio.org:8000/CA-Monterey-KEC49', 'label': 'Monterey KEC49, 162.550'},
    {'url': 'http://wxradio.org:8000/CA-MontereyMarine-WWF64', 'label': 'Monterey marine WWF64, 162.450'},
    {'url': 'http://wxradio.org:8000/CA-Yuma-WXL87', 'label': 'Yuma AZ WXL87, 162.550'},
]
MAX_CUSTOM = 10

DEFAULTS = {
    'enabled': False,
    'source': 'radio',
    'radio': {'freq': '162.550', 'label': 'KWO37 Los Angeles', 'gain': 'auto', 'ppm': 0, 'callsign': 'KWO37'},
    'location': {'state': 'CA', 'county': 'Ventura'},
    'internet': {'choice': STREAMS[0]['url'], 'fallback': True, 'custom': []},
}


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            flash('Only an admin can change the weather radio.', 'error')
            return redirect(url_for('manager', tab='wiki') + CARD)
        return f(*args, **kwargs)
    return wrapper


def folder() -> str:
    path = os.path.join(manager_settings.data_folder(), 'noaa')
    os.makedirs(path, exist_ok=True)
    return path


def _read(name: str) -> Dict:
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(name: str, data: Dict) -> None:
    path = os.path.join(folder(), name)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1)
    os.replace(path + '.tmp', path)


def clean_url(raw: str) -> str:
    u = (raw or '').strip()
    if not u.startswith(('http://', 'https://')) or len(u) > 300 or any(c.isspace() or c in '<>"\'`' for c in u):
        return ''
    return u


def all_streams(custom: List[str]) -> List[Dict]:
    out = list(STREAMS)
    known = {s['url'] for s in out}
    for u in custom:
        if u not in known:
            out.append({'url': u, 'label': 'Added: ' + u})
            known.add(u)
    return out


def settings() -> Dict:
    """The card's view: DEFAULTS filled from what was saved."""
    saved = _read('settings.json')
    s = json.loads(json.dumps(DEFAULTS))
    s['enabled'] = saved.get('enabled') is True
    if saved.get('source') in ('radio', 'internet'):
        s['source'] = saved['source']
    r = saved.get('radio') or {}
    loc = saved.get('location') or {}
    if loc.get('state') in station_list()['states']:
        s['location']['state'] = loc['state']
        s['location']['county'] = str(loc.get('county') or '')
    if r.get('freq') in CHANNELS:
        s['radio']['freq'] = r['freq']
        s['radio']['callsign'] = str(r.get('callsign') or '')
        s['radio']['label'] = str(r.get('label') or '') or FREQ_LABELS.get(r['freq'], r['freq'] + ' MHz').split(':')[0].split(' (')[0]
        if not r.get('callsign') and r.get('label') is None:
            s['radio']['callsign'] = ''
    if str(r.get('gain')) in dict(GAINS):
        s['radio']['gain'] = str(r['gain'])
    try:
        s['radio']['ppm'] = max(-100, min(100, int(r.get('ppm', 0))))
    except (TypeError, ValueError):
        pass
    i = saved.get('internet') or {}
    s['internet']['custom'] = [u for u in (clean_url(x) for x in (i.get('custom') or [])) if u][:MAX_CUSTOM]
    urls = [x['url'] for x in all_streams(s['internet']['custom'])]
    if i.get('choice') in urls:
        s['internet']['choice'] = i['choice']
    s['internet']['fallback'] = i.get('fallback') is not False
    s['updated_by'], s['updated_at'] = saved.get('updated_by', ''), saved.get('updated_at', '')
    return s


def save(s: Dict) -> None:
    """Write what the Manager shows plus the full ordered stream list the service needs."""
    out = json.loads(json.dumps(s))
    out['internet']['urls'] = all_streams(s['internet']['custom'])
    out['updated_by'] = session.get('username', '')
    out['updated_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    _write('settings.json', out)


def status() -> Dict:
    st = _read('status.json')
    alive = False
    if st.get('at'):
        try:
            when = datetime.strptime(st['at'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
            alive = (datetime.now(timezone.utc) - when).total_seconds() < STALE_SECONDS
        except ValueError:
            pass
    st['alive'] = alive
    for key in ('since', 'problem_at'):
        st[key] = (st.get(key) or '')[:16].replace('T', ' ')
    checks = st.get('checks') or {}
    for c in checks.values():
        c['at'] = (c.get('at') or '')[:16].replace('T', ' ')
    st['checks'] = checks
    return st


def state_view(state: str) -> Dict:
    """One state's counties and stations for the card's drop-downs."""
    st = station_list()['states'].get(state) or {}
    return {'counties': sorted(st.get('counties', {})),
            'cover': {c: [x[0] for x in rows] for c, rows in st.get('counties', {}).items()},
            'remarks': {c: {x[0]: x[2] for x in rows if x[2]} for c, rows in st.get('counties', {}).items()},
            'stations': [{'call': r[0], 'freq': r[1], 'label': station_label(r), 'wfo': r[5]} for r in st.get('stations', [])]}


def update_status() -> Dict:
    return _read('stations-update.json')


def render_card() -> Markup:
    s = settings()
    sl = station_list()
    return Markup(render_template('noaa/_card.html', nr=s, st=status(), freqs=FREQS, gains=GAINS,
                                  channels=CHANNELS, states=[(k, v['name']) for k, v in sl['states'].items()],
                                  sv=state_view(s['location']['state']), list_as_of=sl.get('as_of', ''),
                                  list_updated=sl.get('updated'), upd=update_status(),
                                  streams=all_streams(s['internet']['custom']),
                                  check_pending=os.path.exists(os.path.join(folder(), 'check.json')),
                                  is_admin=session.get('role') == 'admin'))


@noaa_bp.route('/manager/noaa/save', methods=['POST'])
@admin_required
def save_settings():
    s = settings()
    f = request.form
    s['enabled'] = f.get('enabled') == '1'
    if f.get('source') in ('radio', 'internet'):
        s['source'] = f['source']
    if f.get('state') in station_list()['states']:
        s['location']['state'] = f['state']
        s['location']['county'] = ' '.join((f.get('county') or '').split())[:60]
    row = find_station(s['location']['state'], f.get('station', '')) if f.get('station') else None
    if row:                                            # a station from the NOAA list (2026-10-18)
        s['radio'].update(freq=row[1], callsign=row[0], label=station_label(row))
    elif f.get('freq') in CHANNELS:                    # just a frequency (an unlisted station)
        s['radio'].update(freq=f['freq'], callsign='',
                          label=FREQ_LABELS.get(f['freq'], f['freq'] + ' MHz').split(':')[0].split(' (')[0])
    if f.get('gain') in dict(GAINS):
        s['radio']['gain'] = f['gain']
    try:
        s['radio']['ppm'] = max(-100, min(100, int(f.get('ppm') or 0)))
    except ValueError:
        flash('The frequency correction must be a whole number (usually 0).', 'error')
        return redirect(url_for('manager', tab='wiki') + CARD)
    custom, refused = [], []
    for line in (f.get('custom') or '').splitlines():
        if not line.strip():
            continue
        u = clean_url(line)
        (custom if u else refused).append(u or line.strip())
    if refused:
        flash('Not added (a stream address starts with http:// or https:// and has no spaces): %s'
              % ', '.join(refused[:3]), 'error')
    s['internet']['custom'] = custom[:MAX_CUSTOM]
    urls = [x['url'] for x in all_streams(s['internet']['custom'])]
    if f.get('choice') in urls:
        s['internet']['choice'] = f['choice']
    elif s['internet']['choice'] not in urls:
        s['internet']['choice'] = urls[0]
    s['internet']['fallback'] = f.get('fallback') == '1'
    save(s)
    flash('Weather radio %s. %s' % (
        'is on' if s['enabled'] else 'is off',
        ('Listening: /info/noaa/' if s['enabled'] else 'The public page now says it is off.')), 'success')
    return redirect(url_for('manager', tab='wiki') + CARD)


@noaa_bp.route('/manager/noaa/check', methods=['POST'])
@admin_required
def check_streams():
    _write('check.json', {'by': session.get('username', ''),
                          'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    flash('Testing the internet streams. Takes about half a minute with internet; reload the page to see the results.',
          'success')
    return redirect(url_for('manager', tab='wiki') + CARD)


@noaa_bp.route('/manager/noaa/stations.json')
def stations_json():
    """The counties and stations of one state, for the card's drop-downs (logged-in staff)."""
    if 'logged_in' not in session:
        return jsonify({'error': 'login'}), 403
    state = request.args.get('state', '')
    if state not in station_list()['states']:
        return jsonify({'error': 'unknown state'}), 404
    return jsonify(state_view(state))


# --- "Check for station list updates" (2026-10-18): needs internet; never replaces a good list with a bad one ---

class _Table(HTMLParser):
    """Every table row as a list of cell texts (stdlib only)."""
    def __init__(self):
        super().__init__()
        self.rows, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self._row = []
        elif tag in ('td', 'th') and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self._row is not None and self._cell is not None:
            self._row.append(' '.join(''.join(self._cell).split()))
            self._cell = None
        elif tag == 'tr' and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _fetch(url: str, timeout: float = 30) -> str:
    req = Request(url, headers={'User-Agent': 'KJ6TTN shelter server (NOAA station list check)'})
    with urlopen(req, timeout=timeout) as r:              # nosec: fixed NOAA addresses only
        return r.read(3_000_000).decode('utf-8', 'replace')


def parse_state(counties_html: str, stations_html: str):
    """Rows as the NOAA coverage pages lay them out (county, SAME, transmitter, call, frequency, remarks) and
    (site, transmitter, call, frequency, power, office).  Rows that do not fit are skipped."""
    call = re.compile(r'^[A-Z]{1,3}[0-9]{2,4}$')
    p = _Table()
    p.feed(stations_html)
    stations = [[r[2], r[3], r[0], r[1], r[4], r[5]] for r in p.rows
                if len(r) >= 6 and call.match(r[2]) and r[3] in CHANNELS]
    p = _Table()
    p.feed(counties_html)
    counties: Dict[str, List] = {}
    for r in p.rows:
        if len(r) >= 6 and call.match(r[3]) and r[4] in CHANNELS and re.match(r'^\d{6}$', r[1]):
            counties.setdefault(r[0], []).append([r[3], r[1], r[5]])
    return sorted(stations, key=lambda x: (x[2], x[0])), dict(sorted(counties.items()))


def compare(old: Dict, new: Dict) -> Dict:
    def flat(d):
        return {(k, r[0]): (r[1], r[2]) for k, v in d.get('states', {}).items() for r in v['stations']}
    a, b = flat(old), flat(new)
    return {'added': sorted('%s %s %s' % (k[0], k[1], b[k][0]) for k in b.keys() - a.keys()),
            'removed': sorted('%s %s %s' % (k[0], k[1], a[k][0]) for k in a.keys() - b.keys()),
            'changed': sorted('%s %s %s -> %s' % (k[0], k[1], a[k][0], b[k][0]) for k in a.keys() & b.keys()
                              if a[k][0] != b[k][0])}


def run_update(fetch=_fetch) -> Dict:
    """Download every state's list from NOAA.  Writes stations.json only when the result looks complete."""
    current = station_list()
    states = {}
    for code, info in current['states'].items():
        try:
            stations, counties = parse_state(fetch(NOAA_COUNTIES % code), fetch(NOAA_STATIONS % code))
        except Exception as e:          # noqa: BLE001 - any network or page problem
            return {'ok': False, 'text': 'Could not reach NOAA (%s: %s). The station list was not changed.'
                                         % (type(e).__name__, str(e)[:120])}
        states[code] = {'name': info['name'], 'stations': stations or info['stations'],
                        'counties': counties or info['counties'], 'kept_old': not stations}
    new = {'source': 'NOAA Weather Radio station and county coverage listing (nws.noaa.gov/nwr), downloaded by this server',
           'as_of': datetime.now(timezone.utc).strftime('%Y-%m-%d'), 'states': states}
    fresh = sum(1 for v in states.values() if not v['kept_old'])
    if fresh < len(states) // 2 or not _valid_list(new):
        return {'ok': False, 'text': 'NOAA answered, but its pages could not be read as a station list (only %d of %d '
                                     'states). The page layout may have changed. The station list was not changed.'
                                     % (fresh, len(states))}
    changes = compare(current, new)
    _write('stations.json', new)
    _cache.clear()
    n = sum(len(v) for v in changes.values())
    return {'ok': True, 'changes': changes,
            'text': 'Station list updated from NOAA: %d added, %d removed, %d changed frequency.%s' % (
                len(changes['added']), len(changes['removed']), len(changes['changed']),
                '' if fresh == len(states) else ' %d states could not be read and kept their old list.'
                % (len(states) - fresh)) if n or fresh != len(states) else 'Station list checked with NOAA: no changes.'}


def _update_thread(app, by: str) -> None:
    with app.app_context():                # the Manager's data folder comes from the app's settings
        try:
            result = run_update()
        except Exception as e:              # noqa: BLE001
            result = {'ok': False, 'text': 'The check failed (%s). The station list was not changed.' % e}
        result.update(state='done', by=by, at=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
        _write('stations-update.json', result)


@noaa_bp.route('/manager/noaa/update-stations', methods=['POST'])
@admin_required
def update_stations():
    st = update_status()
    if st.get('state') == 'working':
        try:
            started = datetime.strptime(st.get('at', ''), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - started).total_seconds() < 900:
                flash('Already checking NOAA for station list changes.', 'warning')
                return redirect(url_for('manager', tab='wiki') + CARD)
        except ValueError:
            pass
    _write('stations-update.json', {'state': 'working', 'by': session.get('username', ''),
                                    'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    from flask import current_app
    threading.Thread(target=_update_thread, args=(current_app._get_current_object(), session.get('username', '')),
                     daemon=True).start()
    flash('Checking NOAA for station list changes. Needs internet; takes a few minutes. Reload the page to see the result.',
          'success')
    return redirect(url_for('manager', tab='wiki') + CARD)
