"""The "System health and Wi-Fi" card on the Manager's General tab (2026-10-15).

netwatch (its own container, ``netwatch/``) writes ``status.json``,
``wifi-status.json``, ``incidents.jsonl`` and reports into
``<manager data>/netwatch/``.  This module only reads them, lets an admin
download them, and leaves ``request.json`` for "Make a Report".
"""

import json
import os
import re
from datetime import datetime, timezone
from functools import wraps
from typing import Dict, List

from markupsafe import Markup
from flask import Blueprint, abort, flash, redirect, render_template, request, send_from_directory, session, url_for

import manager_settings

netwatch_bp = Blueprint('netwatch', __name__)

STALE_MINUTES = 5
RUN_ONCE = re.compile(r'certbot|cert-renew|zim-maker-job')
# "What's working" (2026-10-19): one line per thing people use, joining the container check
# and the page check for it.  (label, container names or prefixes, page paths or prefixes)
FEATURES = (
    ('Website and Current Events', ('winlink-forms',), ('/',)),   # 6 Nov 2026: drawn by the forms program (Grav gone)
    ('Offline library (Kiwix shelves)', ('kiwix_shelf_',), ('/resources/',)),
    ('Served-agency forms and Manager', ('winlink-forms',), ('/forms/login',)),
    ('Public message form', ('winlink-forms-public',), ('/forms/send',)),
    ('Winlink (Pat)', ('pat',), ('/pat/',)),
    ('Wi-Fi welcome page', ('captive', 'shelter-dns'), ('/captive/',)),
    ('Weather radio', ('noaa',), ('/info/noaa/',)),
    ('Weather station page (WeeWX)', (), ('/weather',)),
    ('Video and Current Events posts', ('media',), ()),
    ('Recovery Kit', ('recovery-helper',), ('/recovery/',)),
    ('File Browser', ('filebrowser',), ('/filebrowser/',)),
    ('Web server', ('nginx',), ()),
    ('Backups', ('backup-helper',), ()),
    ('Library downloads and ZIM maker', ('library-helper', 'zim-maker'), ()),
    ('USB hand-off', ('usb-handoff',), ()),
    ('Website certificate helper', ('cert-helper',), ()),
    ('System monitor', ('netwatch',), ()),
)


def _matches(name: str, wanted) -> bool:
    return any(name == w or (w.endswith('_') and name.startswith(w)) for w in wanted)


def working(containers, pages, starting: bool = False) -> list:
    """[{label, ok, detail}] for each feature this server has, then any container no feature names.

    12 Nov 2026: while the monitor is in its start-up wait (``starting``), a line that isn't answering yet
    is marked ``starting`` (grey, "starting up") instead of red; the Pi showed three red lines minutes
    after an update while its problem list correctly said nothing."""
    out, used = [], set()
    for label, names, paths in FEATURES:
        cs = [c for c in containers if _matches(c.get('name') or '', names)]
        exact = [p for p in pages if any((p.get('path') or '') == w for w in paths)]
        ps = exact or [p for p in pages if any((p.get('path') or '').startswith(w) and w != '/' for w in paths)]
        if not cs and not ps:
            continue
        used.update(c.get('name') for c in cs)
        down = [c.get('name') for c in cs if c.get('state') != 'running']
        bad = [p.get('path') for p in ps if not p.get('ok')]
        detail = '; '.join(x for x in (('not running: ' + ', '.join(down)) if down else '',
                                       ('page not answering: ' + ', '.join(bad)) if bad else '') if x)
        ok = not down and not bad
        out.append({'label': label, 'ok': ok, 'starting': starting and not ok,
                    'detail': 'starting up' if starting and not ok else detail,
                    'tip': '%d container%s%s' % (len(cs), '' if len(cs) == 1 else 's',
                                                  (', %d page%s checked' % (len(ps), '' if len(ps) == 1 else 's')) if ps else '')})
    for c in containers:
        if c.get('name') not in used:
            ok = c.get('state') == 'running'
            if (c.get('name') or '').startswith('buildx_buildkit_'):
                # 23 Nov 2026: the Docker build tool made when Pi programs are built on this server. It is stopped
                # on purpose after each build (netwatch never counts it as a problem), so a stopped one is left off
                # the list instead of showing a red "not running"; a running one is named plainly.
                if ok:
                    out.append({'label': 'Pi program build tool (building now)', 'ok': True, 'starting': False,
                                'detail': '', 'tip': 'container ' + c.get('name')})
                continue
            out.append({'label': c.get('name', '?'), 'ok': ok, 'starting': starting and not ok,
                        'detail': '' if ok else ('starting up' if starting else 'not running'), 'tip': 'container'})
    return out
REPORT_NAME = re.compile(r'^report-\d{8}-\d{6}\.md$')
DAILY_NAME = re.compile(r'^(health|network)-\d{4}-\d{2}-\d{2}\.md$')


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            flash('Only an admin can see the system reports.', 'error')
            return redirect(url_for('manager'))
        return f(*args, **kwargs)
    return wrapper


def folder() -> str:
    path = os.path.join(manager_settings.data_folder(), 'netwatch')
    os.makedirs(os.path.join(path, 'daily'), exist_ok=True)
    return path


def _json(name: str) -> Dict:
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _recent_incidents(limit: int = 6) -> List[Dict]:
    rows: Dict[str, Dict] = {}
    try:
        with open(os.path.join(folder(), 'incidents.jsonl'), encoding='utf-8') as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                cur = rows.setdefault(rec.get('id', ''), {'what': rec.get('what', ''), 'opened': rec.get('opened', ''),
                                                          'closed': '', 'cause': '', 'fix': ''})
                if rec.get('event') == 'closed':
                    cur['closed'] = rec.get('closed', '')
                explain = ((rec.get('evidence') or {}).get('explain') or [])
                if explain:
                    cur['cause'], cur['fix'] = explain[0].get('cause', ''), explain[0].get('fix', '')
    except OSError:
        pass
    out = sorted(rows.values(), key=lambda r: r['opened'], reverse=True)[:limit]
    for r in out:
        r['opened'] = r['opened'][:16].replace('T', ' ')
        r['closed'] = r['closed'][:16].replace('T', ' ')
    return out


TEMP_TEXT = re.compile(r'(-?\d+(?:\.\d+)?) ?(?:°|&deg;)?C\b')


def to_f(c: float) -> float:
    return c * 9.0 / 5.0 + 32.0


def units() -> str:
    try:
        return manager_settings.load().get('units', 'metric')
    except Exception:          # a settings problem must not hide the health card
        return 'metric'


def temp_text(text: str, unit: str) -> str:
    """'Running hot: cpu 88 C' -> 'Running hot: cpu 190 °F' when imperial; '88 °C' otherwise."""
    if unit == 'imperial':
        return TEMP_TEXT.sub(lambda m: '%.0f °F' % to_f(float(m.group(1))), text or '')
    return TEMP_TEXT.sub(lambda m: '%s °C' % m.group(1), text or '')


TEMP_WARN_C = 85.0


def temp_chart(hours: int, unit: str) -> Markup:
    """A small line graph of the hottest sensor over the last ``hours`` (2026-10-21), from the monitor's
    temp-history.json.  Plain SVG, no script; a dashed line marks where the monitor raises a problem."""
    hist = _json_list('temp-history.json')
    now = datetime.now(timezone.utc)
    pts = []
    for h in hist:
        try:
            when = datetime.strptime(h.get('at', ''), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        age = (now - when).total_seconds() / 3600.0
        if 0 <= age <= hours and isinstance(h.get('c'), (int, float)):
            pts.append((age, to_f(h['c']) if unit == 'imperial' else h['c']))
    if len(pts) < 2:
        return Markup('<p class="small text-muted mb-0">Not enough history yet (the monitor adds a point each minute).</p>')
    warn = to_f(TEMP_WARN_C) if unit == 'imperial' else TEMP_WARN_C
    vals = [v for _, v in pts]
    lo = min(min(vals), warn) - 5
    hi = max(max(vals), warn) + 3
    w, hgt, pl, pr, pt, pb = 600, 120, 34, 6, 6, 18
    iw, ih = w - pl - pr, hgt - pt - pb

    def x(age):
        return pl + iw * (1 - age / hours)

    def y(v):
        return pt + ih * (1 - (v - lo) / (hi - lo))
    # break the line where the monitor was off for more than 5 minutes
    segs, cur, last = [], [], None
    for age, v in sorted(pts, key=lambda p: -p[0]):
        if last is not None and last - age > 5 / 60.0:
            segs.append(cur)
            cur = []
        cur.append('%.1f,%.1f' % (x(age), y(v)))
        last = age
    segs.append(cur)
    u = '&deg;' + ('F' if unit == 'imperial' else 'C')
    out = ['<svg viewBox="0 0 %d %d" class="nw-temp-chart" role="img" aria-label="Hottest part, last %d hours">'
           % (w, hgt, hours)]
    for frac in (0, 0.5, 1):
        v = lo + (hi - lo) * frac
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#e5e7eb"/><text x="%d" y="%.1f" font-size="10" '
                   'fill="#6b7280" text-anchor="end">%.0f</text>' % (pl, w - pr, y(v), y(v), pl - 4, y(v) + 3, v))
    out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#dc2626" stroke-dasharray="4 3"/>'
               '<text x="%d" y="%.1f" font-size="10" fill="#dc2626" text-anchor="end">problem above %.0f%s</text>'
               % (pl, w - pr, y(warn), y(warn), w - pr, y(warn) - 3, warn, u))
    ticks = [(hours, '-%dh' % hours), (hours / 2.0, '-%gh' % (hours / 2.0)), (0, 'now')]
    for age, label in ticks:
        out.append('<text x="%.1f" y="%d" font-size="10" fill="#6b7280" text-anchor="middle">%s</text>'
                   % (min(max(x(age), pl + 12), w - pr - 12), hgt - 4, label))
    for seg in segs:
        if seg:
            out.append('<polyline fill="none" stroke="#2563eb" stroke-width="1.8" points="%s"/>' % ' '.join(seg))
    out.append('</svg><div class="small text-muted">Lowest %.0f%s, highest %.0f%s, now %.0f%s</div>' % (
        min(vals), u, max(vals), u, sorted(pts)[0][1], u))
    return Markup(''.join(out))


def _json_list(name: str) -> list:
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


# 12 Nov 2026: the same words netwatch uses to leave the Wi-Fi monitor out of its report when no access
# point controller was ever set up (a Pi plugged into a router); the card hides the line too.
WIFI_NEVER_SET = ('view-only account set yet', 'no controller address', 'no Wi-Fi monitor on this station')


def wifi_never_set(wifi: Dict) -> bool:
    return not wifi.get('ok') and any(w in str(wifi.get('error', '')) for w in WIFI_NEVER_SET)


def temp_parts(status: Dict, unit: str) -> List[Dict]:
    """25 Dec 2026: each part's temperature now, its highest today (UTC) and its own limit, for the health card."""
    show = (lambda c: '%.0f °F' % to_f(c)) if unit == 'imperial' else (lambda c: '%.0f °C' % c)
    out = []
    for name, r in sorted((status.get('sensors') or {}).items(), key=lambda kv: (kv[0] != 'processor', kv[0])):
        try:
            out.append({'name': name, 'now': show(r['c']), 'peak': show((status.get('temp_peaks') or {}).get(name, r['c'])),
                        'limit': show(r['limit']) if r.get('limit') else ''})
        except (TypeError, KeyError, ValueError):
            continue
    return out


def summary() -> Dict:
    status = _json('status.json')
    unit = units()
    wifi = _json('wifi-status.json')
    updated = status.get('at', '')
    alive = False
    if updated:
        try:
            when = datetime.strptime(updated, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
            alive = (datetime.now(timezone.utc) - when).total_seconds() < STALE_MINUTES * 60
        except ValueError:
            pass
    # Run-once tools are not services (2026-10-18): the nightly certificate renewer is normally stopped,
    # and ZIM copy jobs come and go.  They are left out of "services running", and said so on hover.
    every = status.get('containers') or []
    # 30 Oct 2026 : USB-stick-only Pi kit: programs that aren't on that kit (Pat, library,
    # translator...) are left out, so they never show as stopped or as problems.
    import kit_kind
    every = [c for c in every if not kit_kind.program_absent(c.get('name') or '')]
    containers = [c for c in every if not RUN_ONCE.search(c.get('name') or '')]
    running = sum(1 for c in containers if c.get('state') == 'running')
    stopped = [c.get('name', '?') for c in containers if c.get('state') != 'running']
    jobs = [c.get('name', '?') for c in every if RUN_ONCE.search(c.get('name') or '') and c.get('state') == 'running']
    pages = [p for p in (status.get('pages') or [])
             if not kit_kind.page_absent(p.get('path') or p.get('name') or p.get('url') or '')]
    pages_bad = [p.get('path') or p.get('name') or p.get('url') or '?' for p in pages if not p.get('ok')]
    daily = []
    try:
        daily = sorted((n for n in os.listdir(os.path.join(folder(), 'daily')) if DAILY_NAME.match(n)), reverse=True)[:14]
    except OSError:
        pass
    bundles = []
    try:
        bundles = sorted((n for n in os.listdir(folder()) if REPORT_NAME.match(n)), reverse=True)[:3]
    except OSError:
        pass
    temps = status.get('temps') or {}
    disk = (status.get('disk') or [{}])[0]
    hottest = max(temps.values()) if temps else None
    problems = [dict(p, what=temp_text(p.get('what', ''), unit)) for p in (status.get('open_incidents') or [])
                if not kit_kind.problem_absent(p)]
    incidents = [dict(i, what=temp_text(i.get('what', ''), unit), cause=temp_text(i.get('cause', ''), unit),
                      fix=temp_text(i.get('fix', ''), unit)) for i in _recent_incidents()
                 if not kit_kind.problem_absent(i)]
    return {
        'available': bool(status), 'alive': alive, 'updated': updated[:16].replace('T', ' '),
        'problems': problems,
        'running': running, 'total': len(containers), 'stopped': stopped, 'jobs': jobs,
        'pages_ok': sum(1 for p in pages if p.get('ok')), 'pages': len(pages), 'pages_bad': pages_bad,
        'page_paths': [p.get('path') or p.get('name') or p.get('url') or '?' for p in pages],
        'working': working(containers, pages, bool(status.get('starting'))),
        'starting': bool(status.get('starting')),
        'internet': status.get('internet'), 'cert_days': status.get('cert_days'),
        'hottest': (to_f(hottest) if unit == 'imperial' else hottest) if hottest is not None else None,
        'temp_unit': 'F' if unit == 'imperial' else 'C',
        'parts': temp_parts(status, unit),
        'temp_chart_2h': temp_chart(2, unit), 'temp_chart_24h': temp_chart(24, unit),
        'units': unit,
        'disk_free': disk.get('free'), 'disk_total': disk.get('total'),
        'wifi': wifi, 'wifi_never_set': wifi_never_set(wifi), 'incidents': incidents, 'daily': daily, 'bundles': bundles,
        'pending': os.path.exists(os.path.join(folder(), 'request.json')),
    }


def render_card() -> Markup:
    try:
        import downloads_view
        dl = downloads_view.state()
    except Exception:
        dl = {}
    return Markup(render_template('netwatch/_card.html', nw=summary(), dl=dl, is_admin=session.get('role') == 'admin'))


@netwatch_bp.route('/manager/netwatch/report', methods=['POST'])
@admin_required
def make_report():
    path = os.path.join(folder(), 'request.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'by': session.get('username', ''), 'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, f)
    os.replace(path + '.tmp', path)
    flash('Asked for a report. It is ready in about a minute: reload the page and download it from the System health card.', 'success')
    return redirect(url_for('manager', tab='system') + '#netwatchCard')


@netwatch_bp.route('/manager/netwatch/files/<name>')
@admin_required
def report_file(name):
    if not REPORT_NAME.match(name):
        abort(404)
    return send_from_directory(os.path.abspath(folder()), name, mimetype='text/markdown', as_attachment=True)


@netwatch_bp.route('/manager/netwatch/daily/<name>')
@admin_required
def daily_file(name):
    if not DAILY_NAME.match(name):
        abort(404)
    return send_from_directory(os.path.abspath(os.path.join(folder(), 'daily')), name, mimetype='text/markdown', as_attachment=True)
