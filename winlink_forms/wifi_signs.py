"""Wi-Fi signs with QR codes (22 Nov 2026): print a sign for each of this station's Wi-Fi networks.

The Manager's System tab lists the Wi-Fi names this station has (a Pi's own Wi-Fi comes from setup; names set in an
access point's own app are typed in once by an admin).  Each name gets a printable sign: a QR code that joins that
Wi-Fi, the name in large letters, "no internet is expected", and a second QR code that opens the station's home page.
Two layouts: one sign per page (a door) or eight small cards per page (to hand out).

Kinds of Wi-Fi:
  info   the public information Wi-Fi (open): any signed-in staff member may print
  calls  the Calls + Info Wi-Fi (open): any signed-in staff member may print
  ops    the operators' Wi-Fi (with a password): admins only.  The password is typed each time a sign is printed and
         is never saved, logged or put in an address; the sign warns that anyone who photographs it can join.

Everything is made here, offline (qrcodegen.py, kept in this folder), as SVG in one page: nothing to download.
"""

import json
import os
import re
from datetime import datetime, timezone
from typing import Dict, List

from flask import (Blueprint, Response, current_app, flash, redirect, render_template, request, session, url_for)
from markupsafe import Markup

import qrcodegen
from project_info import PROJECT_NAME

wifi_signs_bp = Blueprint('wifi_signs', __name__)

KINDS = {
    'info': 'Public information Wi-Fi (open)',
    'calls': 'Calls + Info Wi-Fi (open)',
    'ops': "Operators' Wi-Fi (password)",
}
MAX_NETWORKS = 6
MAX_NAME = 32          # the most a Wi-Fi name can hold
MAX_PASSWORD = 63      # the most a WPA2/WPA3 passphrase can hold
LAYOUTS = ('door', 'cards')
FILE_NAME = 'wifi-signs.json'


# --------------------------------------------------------------------------- the list

def _folder() -> str:
    folder = current_app.config.get('MANAGER_DATA_FOLDER') or os.path.join(
        current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager')
    os.makedirs(folder, exist_ok=True)
    return folder


def _path() -> str:
    return os.path.join(_folder(), FILE_NAME)


def clean_name(raw) -> str:
    """A Wi-Fi name as typed: no control characters, at most 32 characters."""
    name = re.sub(r'[\x00-\x1f\x7f]', '', str(raw or '')).strip()
    return name[:MAX_NAME]


def _from_setup() -> List[Dict]:
    """What setup knows: the Pi's own Wi-Fi (setup's network step)."""
    name = clean_name(os.environ.get('KIT_WIFI_NAME', ''))
    return [{'name': name, 'kind': 'info', 'from': 'setup'}] if name else []


def networks() -> List[Dict]:
    """[{'name', 'kind', 'from'}]: the admin's saved list; with none saved yet, what setup knows."""
    try:
        if os.path.islink(_path()):
            raise OSError('link')
        with open(_path(), encoding='utf-8') as f:
            saved = json.load(f)
        out = []
        for n in (saved.get('networks') or [])[:MAX_NETWORKS]:
            name, kind = clean_name(n.get('name')), n.get('kind')
            if name and kind in KINDS:
                out.append({'name': name, 'kind': kind, 'from': 'saved'})
        if saved.get('saved'):
            return out
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return _from_setup()


def save(rows: List[Dict], by: str) -> List[Dict]:
    clean, seen = [], set()
    for r in rows:
        name, kind = clean_name(r.get('name')), r.get('kind')
        if not name or kind not in KINDS or name.lower() in seen:
            continue
        seen.add(name.lower())
        clean.append({'name': name, 'kind': kind})
    clean = clean[:MAX_NETWORKS]
    body = {'saved': True, 'networks': clean, 'changed_by': str(by or '')[:40],
            'changed_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}
    path = _path()
    if os.path.islink(path):
        os.unlink(path)
    tmp = path + '.tmp'
    if os.path.islink(tmp):
        os.unlink(tmp)
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(body, f, indent=1)
    os.replace(tmp, path)
    return clean


def last_change() -> Dict:
    try:
        with open(_path(), encoding='utf-8') as f:
            s = json.load(f)
        return {'by': s.get('changed_by', ''), 'at': s.get('changed_at', '')}
    except (OSError, ValueError, AttributeError):
        return {}


# --------------------------------------------------------------------------- QR codes

def _esc(value: str) -> str:
    """The Wi-Fi QR format needs \\ ; , : and " escaped with a backslash."""
    return re.sub(r'([\\;,:"])', r'\\\1', value)


def wifi_payload(name: str, password: str = '') -> str:
    if password:
        return 'WIFI:T:WPA;S:%s;P:%s;;' % (_esc(name), _esc(password))
    return 'WIFI:T:nopass;S:%s;;' % _esc(name)


def qr_svg(text: str, label: str = 'QR code') -> Markup:
    """One QR code as an SVG (black on white, with the 4-module quiet zone scanners need)."""
    qr = qrcodegen.QrCode.encode_text(text, qrcodegen.QrCode.Ecc.MEDIUM)
    size, border = qr.get_size(), 4
    parts = []
    for y in range(size):
        for x in range(size):
            if qr.get_module(x, y):
                parts.append('M%d,%dh1v1h-1z' % (x + border, y + border))
    full = size + border * 2
    label = re.sub(r'[<>&"]', '', label)
    return Markup('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" role="img" aria-label="%s" '
                  'shape-rendering="crispEdges"><rect width="100%%" height="100%%" fill="#fff"/>'
                  '<path d="%s" fill="#000"/></svg>' % (full, full, label, ''.join(parts)))


def site_address() -> Dict:
    name = (os.environ.get('CAPTIVE_SITE_NAME') or 'kj6ttn.com').strip()
    name = re.sub(r'[^A-Za-z0-9.\-]', '', name) or 'kj6ttn.com'
    return {'name': name, 'url': 'http://%s/' % name}


# --------------------------------------------------------------------------- the card and pages

@wifi_signs_bp.app_template_global('wifi_signs_card')
def wifi_signs_card():
    try:
        nets = networks()
        uni = unifi_box(nets)
        return Markup(render_template('wifi_signs/_card.html', nets=nets, kinds=KINDS,
                                      changed=last_change(), max_networks=MAX_NETWORKS,
                                      is_admin=session.get('role') == 'admin', uni=uni))
    except Exception:
        current_app.logger.exception('wifi signs card')
        return ''


def _back():
    return redirect(url_for('manager', tab='system') + '#wifiSignsCard')


@wifi_signs_bp.route('/manager/wifi-signs', methods=['POST'])
def save_view():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can change the Wi-Fi list.', 'error')
        return _back()
    rows = []
    for i in range(MAX_NETWORKS):
        rows.append({'name': request.form.get('name%d' % i, ''), 'kind': request.form.get('kind%d' % i, '')})
    try:
        kept = save(rows, session.get('username', ''))
    except OSError as e:
        flash('The Wi-Fi list could not be saved: %s' % e, 'error')
        return _back()
    current_app.logger.warning('wifi signs: list saved by %s (%d networks)', session.get('username', ''), len(kept))
    flash('Saved: %d Wi-Fi network%s.' % (len(kept), '' if len(kept) == 1 else 's'), 'success')
    return _back()


def _station_name() -> str:
    """The station's own name for the top of the sign (the website title), or nothing if it is the default."""
    try:
        import station_look
        name = station_look.title()
        return '' if name.strip().lower() == station_look.DEFAULT_TITLE.lower() else name
    except Exception:
        return ''


def _no_store(resp: Response) -> Response:
    resp.headers['Cache-Control'] = 'no-store, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Referrer-Policy'] = 'no-referrer'
    return resp


@wifi_signs_bp.route('/manager/wifi-signs/print', methods=['GET', 'POST'])
def print_view():
    """GET ?n=<number>&layout=door|cards: a sign for an open Wi-Fi.  The operators' Wi-Fi: GET shows the password
    box (admins only), POST makes the sign.  The password never goes in an address, a file or the log."""
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    nets = networks()
    try:
        n = int(request.values.get('n', ''))
        net = nets[n]
    except (ValueError, IndexError):
        flash('That Wi-Fi is not on the list.', 'error')
        return _back()
    layout = request.values.get('layout', 'door')
    layout = layout if layout in LAYOUTS else 'door'
    site = site_address()
    password = ''
    if net['kind'] == 'ops':
        if session.get('role') != 'admin':
            flash("Only an admin can print the operators' Wi-Fi sign.", 'error')
            return _back()
        if request.method != 'POST':
            return _no_store(Response(render_template('wifi_signs/password.html', net=net, n=n, layout=layout)))
        password = request.form.get('password', '')
        if not (8 <= len(password) <= MAX_PASSWORD) or re.search(r'[\x00-\x1f\x7f]', password):
            flash('A Wi-Fi password is 8 to 63 characters.', 'error')
            return _no_store(Response(render_template('wifi_signs/password.html', net=net, n=n, layout=layout)))
    current_app.logger.info('wifi signs: %s printed a %s sign for a %s Wi-Fi', session.get('username', ''),
                            layout, net['kind'])
    page = render_template('wifi_signs/print.html', project=PROJECT_NAME, net=net, layout=layout, site=site, station=_station_name(),
                           kind_label=KINDS[net['kind']], password=password,
                           wifi_qr=qr_svg(wifi_payload(net['name'], password), 'Join %s' % net['name']),
                           site_qr=qr_svg(site['url'], 'Open %s' % site['name']),
                           cards=range(8))
    return _no_store(Response(page))


# --------------------------------------------------------------------------- reading the names from UniFi (24 Nov 2026)
# unifi_read.py does the talking; it only ever reads.  Admins only.  The secret (password or API key) is never shown.

def unifi_shown() -> bool:
    """Not on a Pi with its own Wi-Fi (setup knows the name), a USB-stick-only kit or a boot stick."""
    try:
        import kit_kind
        if kit_kind.usb_only() or kit_kind.boot_stick():
            return False
    except Exception:
        pass
    return not clean_name(os.environ.get('KIT_WIFI_NAME', ''))


def unifi_box(nets: List[Dict]) -> Dict:
    if not unifi_shown():
        return {}
    import unifi_read
    p = unifi_read.public()
    listed = {n['name'] for n in nets}
    found = p.get('found') or []
    p['offer'] = [f for f in found if f.get('enabled') and not f.get('hidden') and f['name'] not in listed]
    p['not_offered'] = [f for f in found if not f.get('enabled') or f.get('hidden')]
    p['drift'] = unifi_read.drift(nets, found) if p.get('checked_at') and found and not p.get('error') else []
    on = {f['name'] for f in found if f.get('enabled') and not f.get('hidden')}
    gone = [n['name'] for n in nets if n['name'] not in on]
    p['swap'] = (gone[0], p['offer'][0]['name']) if p['drift'] and len(gone) == 1 and len(p['offer']) == 1 else None
    for f in p['offer']:
        f['guess'] = 'info' if f.get('open') else 'ops'
    p['shown'] = True
    return p


def unifi_problem():
    """(level, text) for System problems when UniFi's names and the signs disagree, else None."""
    if not unifi_shown():
        return None
    import unifi_read
    cfg = unifi_read.load()
    if not cfg.get('trusted'):
        return None
    if cfg.get('error', '').startswith('Certificate changed'):
        return ('yellow', 'The UniFi controller shows a different certificate; Wi-Fi names were not read.')
    lines = unifi_read.drift(networks(), cfg.get('found') or []) if cfg.get('found') else []
    return ('yellow', lines[0]) if lines else None


def _admin_only():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can set up reading the Wi-Fi names from UniFi.', 'error')
        return _back()
    if not unifi_shown():
        return _back()
    return None


def _say(cfg: Dict) -> None:
    if cfg.get('error'):
        flash('UniFi: %s' % cfg['error'], 'error')
    elif cfg.get('new_fingerprint') and not cfg.get('trusted'):
        flash('Check the controller\'s fingerprint, then press Trust this controller.', 'warning')
    else:
        n = len(cfg.get('found') or [])
        flash('Read %d Wi-Fi name%s from UniFi.' % (n, '' if n == 1 else 's'), 'success')


@wifi_signs_bp.route('/manager/wifi-signs/unifi', methods=['POST'])
def unifi_save_view():
    stop = _admin_only()
    if stop:
        return stop
    import unifi_read
    cfg = unifi_read.load()
    try:
        _, _, address = unifi_read.check_address(request.form.get('address', ''))
    except unifi_read.Problem as e:
        flash('UniFi: %s' % e, 'error')
        return _back()
    how = 'key' if request.form.get('how') == 'key' else 'account'
    if address != cfg.get('address'):
        for k in ('fingerprint', 'trusted', 'new_fingerprint', 'found', 'sites', 'checked_at', 'error'):
            cfg.pop(k, None)
    cfg.update(address=address, how=how, site=re.sub(r'[^A-Za-z0-9_\-]', '', request.form.get('site', ''))[:40])
    if how == 'account':
        cfg['username'] = re.sub(r'[\x00-\x1f\x7f]', '', request.form.get('username', ''))[:64] or cfg.get('username', '')
        if request.form.get('password'):
            cfg['password'] = request.form['password'][:256]
        cfg.pop('api_key', None)
    else:
        if request.form.get('api_key'):
            cfg['api_key'] = re.sub(r'\s', '', request.form['api_key'])[:256]
        cfg.pop('password', None)
        cfg.pop('username', None)
    if not (cfg.get('password') or cfg.get('api_key')):
        flash('UniFi: type the View Only account\'s password (or the API key).', 'error')
        return _back()
    cfg.update(saved_at=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
               saved_by=str(session.get('username', ''))[:40])
    unifi_read.look(cfg)
    unifi_read.save(cfg)
    current_app.logger.warning('wifi signs: UniFi reading set up by %s (%s, %s)', session.get('username', ''),
                               address, how)
    _say(cfg)
    return _back()


@wifi_signs_bp.route('/manager/wifi-signs/unifi/trust', methods=['POST'])
def unifi_trust_view():
    stop = _admin_only()
    if stop:
        return stop
    import unifi_read
    cfg = unifi_read.load()
    want = cfg.get('new_fingerprint')
    if not want or request.form.get('fingerprint') != want:
        flash('UniFi: the fingerprint changed while you were looking; check it again.', 'error')
        return _back()
    cfg.update(fingerprint=want, trusted=True, error='')
    cfg.pop('new_fingerprint', None)
    unifi_read.look(cfg)
    unifi_read.save(cfg)
    current_app.logger.warning('wifi signs: UniFi controller certificate trusted by %s (%s)',
                               session.get('username', ''), want)
    _say(cfg)
    return _back()


@wifi_signs_bp.route('/manager/wifi-signs/unifi/look', methods=['POST'])
def unifi_look_view():
    stop = _admin_only()
    if stop:
        return stop
    import unifi_read
    cfg = unifi_read.look(unifi_read.load())
    unifi_read.save(cfg)
    _say(cfg)
    return _back()


@wifi_signs_bp.route('/manager/wifi-signs/unifi/add', methods=['POST'])
def unifi_add_view():
    stop = _admin_only()
    if stop:
        return stop
    import unifi_read
    found = {f['name'] for f in unifi_read.load().get('found') or [] if f.get('enabled') and not f.get('hidden')}
    rows = [{'name': n['name'], 'kind': n['kind']} for n in networks()]
    for i in range(20):
        name = request.form.get('add%d' % i, '')
        if name and name in found:
            rows.append({'name': name, 'kind': request.form.get('kind%d' % i, '')})
    for i in range(20):                                  # "Replace": a renamed Wi-Fi takes the old row's place
        old, new = request.form.get('old%d' % i, ''), request.form.get('new%d' % i, '')
        if old and new in found:
            rows = [dict(r, name=new) if r['name'] == old else r for r in rows]
    kept = save(rows, session.get('username', ''))
    flash('Saved: %d Wi-Fi network%s. Reprint any sign whose name changed.' % (len(kept), '' if len(kept) == 1 else 's'),
          'success')
    return _back()


@wifi_signs_bp.route('/manager/wifi-signs/unifi/remove', methods=['POST'])
def unifi_remove_view():
    stop = _admin_only()
    if stop:
        return stop
    import unifi_read
    try:
        os.remove(os.path.join(unifi_read._folder(), unifi_read.FILE))
    except OSError:
        pass
    current_app.logger.warning('wifi signs: UniFi reading removed by %s', session.get('username', ''))
    flash('UniFi reading removed; the saved password or key is gone. The Wi-Fi list is unchanged.', 'success')
    return _back()
