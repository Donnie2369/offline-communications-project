"""Restart / Shut down card on the Manager's System tab (30 Oct 2026; built 31 Oct).

Admins only.  Pressing a button (after ticking "No one is in the middle of a message") leaves one small request
file in <manager>/power/requests/; the server's own helper (host/power/kj6ttn-power, run by systemd at once)
restarts or shuts down the computer.  This program cannot do it itself (it runs inside Docker).
The helper marks itself installed with <manager>/power/helper.txt (written by setup stage host or a package).
"""

import ipaddress
import json
import os
import time
from datetime import datetime, timezone

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from markupsafe import Markup

import kit_kind

power_bp = Blueprint('power', __name__)

ACTIONS = {
    'restart': 'Restart asked. The server restarts in a few seconds; this page comes back in about 2 to 4 minutes.',
    'shutdown': ('Shut down asked. Wait until the server is off (screen dark; on a Pi the green light stops '
                 'flickering, about 20 seconds), then unplug it.'),
}


def folder() -> str:
    return os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'power')


def _last():
    """The helper's last log line, or None."""
    try:
        with open(os.path.join(folder(), 'log.jsonl'), encoding='utf-8') as f:
            lines = [ln for ln in f.read().splitlines() if ln.strip()]
        return json.loads(lines[-1]) if lines else None
    except (OSError, ValueError):
        return None


def restart_needed() -> dict:
    """8 Nov 2026: Ubuntu updates that wait for a restart to finish (the time watch on the server reads Ubuntu's
    note every minute and puts it in manager/time/status.json).  {} when none, or when that isn't known."""
    p = os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'time', 'status.json')
    try:
        with open(p, encoding='utf-8') as fh:
            rn = (json.load(fh) or {}).get('restart_needed') or {}
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(rn, dict) or rn.get('needed') is not True:
        return {}
    pk = rn.get('packages') if isinstance(rn.get('packages'), list) else []
    return {'since': str(rn.get('since') or ''), 'packages': [str(x)[:80] for x in pk[:20]]}


def memory_only() -> int:
    """12 Nov 2026 (boot stick): messages that are only in this laptop's memory: filed, but not yet written to any
    stick, and no complete backup stick plugged in.  0 when every message is safe on a stick."""
    try:
        import usb_copy
        if any(k.get('role') == 'keep' and k.get('complete') for k in usb_copy.status().get('sticks', [])):
            return 0
    except Exception:
        pass
    try:
        import handoff_view
        spool, done = handoff_view.folder('spool'), handoff_view.folder('done')
        return sum(1 for n in os.listdir(spool) if n.endswith('.json') and not os.path.exists(os.path.join(done, n)))
    except OSError:
        return 0


def updating() -> bool:
    """13 Nov 2026: an update is installing (Manager > System > Updates).  No restart or shut down until it ends;
    the server's helper checks too, since the Manager itself is away for part of an update."""
    try:
        import update_view
        return update_view.running()
    except Exception:
        return False


STUCK_SECONDS = 30   # 22 Nov 2026: a request the helper hasn't taken by then most likely never reached it


def pending_requests():
    """The requests still waiting for the helper: [(action, seconds waiting)], oldest first."""
    d = os.path.join(folder(), 'requests')
    out = []
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith('.json'))
    except OSError:
        return out
    for n in names:
        try:
            age = max(0, int(time.time() - os.path.getmtime(os.path.join(d, n))))
        except OSError:
            continue
        out.append(('restart' if n.endswith('-restart.json') else 'shutdown', age))
    return out


def status():
    f = folder()
    pending = pending_requests()
    return {'helper': os.path.isfile(os.path.join(f, 'helper.txt')), 'pending': bool(pending),
            'pending_action': pending[-1][0] if pending else '', 'pending_age': pending[-1][1] if pending else 0,
            'stuck_seconds': STUCK_SECONDS,
            'last': _last(), 'pi': kit_kind.usb_only() or os.path.exists('/sys/firmware/devicetree/base/model'),
            'restart_needed': restart_needed(), 'boot_stick': kit_kind.boot_stick(), 'updating': updating(),
            'memory_only': memory_only() if kit_kind.boot_stick() else 0,
            # 12 Dec 2026 (restart screen): where the page goes when the server is back, and whether phones on this
            # station's Wi-Fi drop off while it restarts.
            'addresses': station_addresses(request.host or ''),
            'shared': _shared_computer(), 'makes_network': os.environ.get('STATION_KIT', 'no').strip().lower() in ('yes', '1', 'true')}


def station_addresses(host: str = '') -> list:
    """25 Dec 2026: this station's numbers for the restart screen, read before it goes away: the one this page was
    opened by, the kit's own address, and the link address.  At most three; never raises."""
    out = []
    try:
        import station_copy
        found = [host.rsplit(':', 1)[0].strip('[]'), os.environ.get('KIT_SERVER_ADDR', ''), station_copy.link_status().get('address', '')]
    except Exception:
        found = [host.rsplit(':', 1)[0]]
    for a in found:
        try:
            a = str(ipaddress.IPv4Address(str(a).split('/')[0].strip()))
        except ValueError:
            continue
        if a not in out and not a.startswith('127.'):
            out.append(a)
    return out[:3]


def _shared_computer() -> bool:
    try:
        import signin_limits
        return signin_limits.computer_kind() == signin_limits.SHARED or session.get('computer') == signin_limits.SHARED
    except Exception:
        return True                        # unsure: treat it as shared (signed out after a restart)


@power_bp.route('/manager/power/<action>', methods=['POST'])
def power_action(action):
    # 12 Dec 2026: the card sends the request itself (X-KJ-Ajax) and stays on the page, so nothing reloads while
    # the server is going away (a reload then came back without its styling).  A plain form post still works.
    ajax = request.headers.get('X-KJ-Ajax') == '1'
    page = redirect(url_for('manager', tab='system') + '#powerCard')

    def back_with(msg='', category='warning'):
        if ajax:
            return jsonify({'ok': False, 'why': msg or 'not done'})
        if msg:
            flash(msg, category)
        return page
    back = back_with()
    if 'logged_in' not in session:
        return jsonify({'ok': False, 'why': 'signed out: sign in again'}) if ajax else redirect(url_for('login'))
    if session.get('role') != 'admin':
        return back_with('Only an admin can restart or shut down the server.', 'error')
    if action not in ACTIONS:
        return back
    if request.form.get('checked') != '1':
        return back_with('Not done: first tick "No one is in the middle of a message or a backup".')
    st = status()
    if st['updating']:
        return back_with('Not done: an update is installing. Restart and Shut down come back when it finishes (Updates card).')
    if st['boot_stick'] and action == 'restart':
        return back            # a boot-stick laptop only turns off (a restart would forget everything in memory)
    if st['boot_stick'] and st['memory_only'] and request.form.get('anyway') != '1':
        return back_with('Not done: %d message%s only in this laptop\'s memory. Plug in the Message Transfer USB or the backup '
                         'stick and wait a few seconds, or tick "Turn off anyway".' % (st['memory_only'],
                         ' is' if st['memory_only'] == 1 else 's are'))
    if not st['helper']:
        return back_with("Not done: this server's helper for restarting isn't installed yet (setup stage host).", 'error')
    req_dir = os.path.join(folder(), 'requests')
    os.makedirs(req_dir, exist_ok=True)
    name = '%d-%s.json' % (int(time.time() * 1000), action)
    tmp = os.path.join(req_dir, '.' + name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump({'action': action, 'by': session.get('username', ''),
                   'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, fh)
    os.replace(tmp, os.path.join(req_dir, name))
    current_app.logger.warning('power: %s asked by %s', action, session.get('username', ''))
    if ajax:
        return jsonify({'ok': True, 'action': action})
    flash('Turning off. When the screen goes dark, take out the sticks.' if st['boot_stick'] else ACTIONS[action], 'info')
    return back


@power_bp.route('/manager/power/status')
def power_status():
    """22 Nov 2026 (field test: the first Shut down press never reached the helper, and nothing on the page said so):
    the card asks every few seconds whether the request is still waiting.  Once the server goes away, the card
    takes that as the sign it is turning off."""
    if session.get('role') != 'admin':
        return jsonify({'error': 'admins only'}), 403
    pending = pending_requests()
    last = _last() or {}
    return jsonify({'pending': bool(pending), 'action': pending[0][0] if pending else '',
                    'age': pending[0][1] if pending else 0, 'stuck': bool(pending) and pending[0][1] >= STUCK_SECONDS,
                    'last_done': str(last.get('done') or ''), 'last_why': str(last.get('why') or '')[:200],
                    'last_at': str(last.get('at_server') or '')})


@power_bp.app_template_global('power_card')
def power_card():
    if session.get('role') != 'admin':
        return ''
    try:
        return Markup(render_template('power/_card.html', p=status()))
    except Exception:
        current_app.logger.exception('could not draw the power card')
        return ''
