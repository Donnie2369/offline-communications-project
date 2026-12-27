"""Software updates from the project hub: the update pill and the Updates card (7 Nov 2026, review U1).

The owner's decisions (7 Nov 2026):
  - one small pill at the top right of every Manager page, admins only, one colour while testing; nothing shows when
    there is no update;
  - the pill goes to the Updates card on the System tab: the update by its version name, "What's new and fixed (N)"
    folded until tapped, Install now / Remind me tomorrow;
  - nothing installs by itself: only an admin's Install now starts it (28 Oct rule).

How it works:
  - At each hub check-in (and Check now) the station asks the hub for the newest version on its channel
    (GET /api/v1/latest) and keeps the answer in <manager>/update/latest.json.  Joined stations only.
  - An update is offered when that version is newer than this one (year.month.number; "-test" doesn't count).
  - Install now leaves one small request file in <manager>/update/requests/; the server's own helper
    (setup/hub-update.sh, started at once by systemd: host/update/systemd) does the update and writes its progress to
    <manager>/update/status.json, which this card shows.  The helper backs up first, checks after, and puts the old
    version back by itself if the server is not healthy.  It marks itself installed with <manager>/update/helper.txt.
  - Without the helper (setup stage host not run), the card shows the one line to type on the server instead.
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from markupsafe import Markup

swupdate_bp = Blueprint('swupdate', __name__)

SNOOZE_SECONDS = 24 * 3600
TIMEOUT = 20


def folder() -> str:
    d = os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'update')
    os.makedirs(d, exist_ok=True)
    return d


def _read(name: str) -> dict:
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(name: str, d: dict) -> None:
    path = os.path.join(folder(), name)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)
    os.replace(path + '.tmp', path)


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def version_key(v: str):
    """'2026.11.6-test' -> (2026, 11, 6, 0); '2026.11.09.1-test' -> (2026, 11, 9, 1); anything else -> None.
    A fourth number is a second (third ...) release on the same day; none counts as 0."""
    m = re.match(r'^\s*(\d{4})\.(\d{1,2})\.(\d{1,4})(?:\.(\d{1,3}))?(?![\d.])', v or '')
    return tuple(int(x or 0) for x in m.groups()) if m else None


def this_version() -> str:
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'VERSION'), encoding='utf-8') as f:
            return f.read().strip()[:40]
    except OSError:
        return ''


def latest() -> dict:
    return _read('latest.json')


def progress() -> dict:
    return _read('status.json')


def _epoch(stamp) -> float:
    try:
        return datetime.strptime(str(stamp or ''), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return 0.0


def booted_at() -> float:
    """13 Nov 2026: when the computer last started (a container sees the computer's own uptime)."""
    try:
        with open('/proc/uptime', encoding='ascii') as f:
            return time.time() - float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


def restart_offer() -> bool:
    """13 Nov 2026: offer "Restart when the update finishes": Ubuntu updates are waiting for a restart, and this
    server's power helper is the one that waits for an update to end (helper.txt says update-safe)."""
    try:
        import power_view
        if not power_view.restart_needed():
            return False
        with open(os.path.join(power_view.folder(), 'helper.txt'), encoding='utf-8') as f:
            return 'update-safe' in f.read(400)
    except Exception:
        return False


def after_restart() -> dict:
    """13 Nov 2026: the restart asked for after the last update: {} when none was asked, else
    {'state': 'waiting'|'back'|'missed', 'why': ...}."""
    p = progress()
    if p.get('state') != 'done' or p.get('restart_after') is not True:
        return {}
    done_at = _epoch(p.get('at'))
    if not done_at:
        return {}
    failed = str(p.get('restart_failed') or '')[:160]     # 26 Dec 2026: the update could not ask for it
    boot = booted_at()
    if boot and boot > done_at - 5:
        return {'state': 'back', 'boot': boot, 'took': int(max(0, boot - done_at))}
    if failed:
        return {'state': 'missed', 'why': failed}
    if time.time() - done_at < 25 * 60:
        return {'state': 'waiting', 'done_at': done_at}
    why = ''
    try:
        import power_view
        last = power_view._last() or {}
        if last.get('done') == 'nothing':
            why = str(last.get('why', ''))[:160]
    except Exception:
        pass
    return {'state': 'missed', 'why': why}


def helper_installed() -> bool:
    return os.path.isfile(os.path.join(folder(), 'helper.txt'))


def available() -> dict:
    """The update on offer, or {} when there is none (or the hub hasn't been asked yet)."""
    lt = latest()
    new, cur = version_key(lt.get('version', '')), version_key(this_version())
    if not new or not cur or new <= cur:
        return {}
    notes = []
    for sec in lt.get('notes') or []:          # every version newer than this one, newest first
        k = version_key(sec.get('version', ''))
        if k and cur < k <= new:
            notes.extend(str(i) for i in sec.get('items') or [])
    return {'version': lt.get('version'), 'commit': lt.get('commit', ''), 'notes': notes,
            'checked_at': lt.get('checked_at', ''), 'channel': lt.get('channel', '')}


def snoozed() -> bool:
    return time.time() < float(_read('snooze.json').get('until') or 0)


def running() -> bool:
    p = progress()
    if p.get('state') != 'running':
        return False
    try:                                         # a status left from a power cut mid-update doesn't count forever
        at = datetime.strptime(p.get('at', ''), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return False
    return time.time() - at < 3600


def check(app=None) -> str:
    """Ask the hub for the newest version on this station's channel.  Returns '' or a plain-words problem.
    22 Nov 2026: every try is noted (tried.json: when, and the problem or ''), so the card can say when it last
    tried and why that didn't reach the hub, not only when it last succeeded."""
    why = _check()
    try:
        _write('tried.json', {'at': _now(), 'problem': why})
    except Exception:
        pass
    return why


def tried() -> dict:
    return _read('tried.json')


def _check() -> str:
    import hub_client
    st = hub_client.state()
    headers = {'User-Agent': hub_client.UA}
    if hub_client.joined():                      # 26 Dec 2026: Stable and Field Test need no join code
        headers['Authorization'] = 'Station %s:%s' % (st.get('station_id'), hub_client._key())
    last = 'no hub address'
    for base in ([st.get('hub_url')] if st.get('hub_url') else []) + hub_client.hub_urls():
        req = urllib.request.Request('%s/api/v1/latest?channel=%s' % (base, hub_client.channel()),
                                     headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                ans = json.loads(r.read(256 * 1024).decode('utf-8') or '{}')
            ans = {k: ans.get(k) for k in ('version', 'commit', 'channel', 'notes')}
            ans['checked_at'] = _now()
            _write('latest.json', ans)
            return ''
        except urllib.error.HTTPError as e:
            return 'the hub said no (%d)' % e.code
        except Exception as e:
            last = '%s did not answer (%s)' % (base, str(e)[:80])
    return last


# --- the pill and the card --------------------------------------------------------------------------

@swupdate_bp.app_template_global('update_pill')
def update_pill() -> dict:
    """What the pill shows (admins only), or {}."""
    try:
        if session.get('role') != 'admin':
            return {}
        if running():
            st = progress().get('step') or 0          # 13 Nov 2026: the step too, on every page
            return {'label': 'Updating %d/5...' % st if 1 <= st <= 5 else 'Updating...',
                    'title': 'The server is updating: see System > Updates. Please don\'t restart it.'}
        a = available()
        if not a or snoozed():
            return {}
        return {'label': 'Update', 'title': 'Update ready: %s. Open System > Updates' % a['version']}
    except Exception:
        return {}


def helpers_state() -> str:
    """22 Nov 2026: 'old' or 'never' when the helpers on Ubuntu itself are older than this version (setup.sh host
    has to be run once at the server); 'ok' or '' otherwise.  setup/helpers_stamp.py writes manager/helpers.json."""
    p = os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'helpers.json')
    try:
        with open(p, encoding='utf-8') as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return ''
    if not isinstance(d, dict) or not d.get('wanted'):
        return ''
    if not d.get('installed'):
        return 'never'
    return 'ok' if d['installed'] == d['wanted'] else 'old'


def station_offer() -> dict:
    """24 Dec 2026 (one-pass offline build): an update from the station the Copy card last looked at, when it runs a
    newer version: no hub, no internet, the same cable and code as a copy.  {} when there is none to offer."""
    try:
        import copy_view
        import library_shared as shared
        import station_copy as sc
        p = copy_view.paths()
        cat = shared.read_json(p.catalog, {}) or {}
        fs = _read('from-station.json')
        here = version_key(this_version())
        there = version_key(str(cat.get('version') or ''))
        # once installed (or undone), the fetched files are not needed: they go (the forms program is root, they're its)
        st = progress()
        dst = os.path.join(folder(), 'from-station')
        if fs.get('state') == 'installing' and st.get('state') in ('done', 'undone', 'failed') \
                and _epoch(st.get('updated_at') or st.get('at')) >= _epoch(fs.get('at')) and os.path.isdir(dst) \
                and not os.path.islink(dst):
            import shutil
            shutil.rmtree(dst, ignore_errors=True)
            fs['state'] = 'finished'
            _write('from-station.json', fs)
        offer = bool(here and there and there > here)
        if not offer and fs.get('state') not in ('fetching', 'error', 'installing'):
            return {}
        return {'offer': offer, 'version': cat.get('version'), 'station': cat.get('station'),
                'address': cat.get('address'), 'has_code': bool(sc.read_secret(p).get('code')), 'fetch': fs,
                'human': shared.human_size}
    except Exception:
        current_app.logger.exception('could not work out an update from another station')
        return {}


@swupdate_bp.app_template_global('update_card')
def update_card():
    if session.get('role') != 'admin':
        return ''
    try:
        import hub_client
        import upkeep_view
        app_dir = os.environ.get('AUXCOMM_HOST_DIR') or '~/docker/auxcomm'
        return Markup(render_template('swupdate/_card.html', a=available(), p=progress(), running=running(),
                                      snoozed=snoozed(), joined=hub_client.joined(), helper=helper_installed(),
                                      this=this_version(), lt=latest(), tried=tried(), channel=hub_client.channel(),
                                      typed='bash %s/setup/hub-update.sh' % app_dir,
                                      offer=restart_offer(), after=after_restart(), helpers=helpers_state(),
                                      upkeep=upkeep_view.status(),
                                      host_cmd='cd %s && bash setup/setup.sh host' % app_dir,
                                      station=station_offer()))
    except Exception:
        current_app.logger.exception('could not draw the updates card')
        return ''


def _back():
    return redirect(url_for('manager', tab='system') + '#updateCard')


def _admin():
    if 'logged_in' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can update the server.', 'error')
        return _back()
    return None


@swupdate_bp.route('/manager/software-update/check', methods=['POST'])
def check_view():
    no = _admin()
    if no:
        return no
    why = check()
    if why:
        flash('Could not check for an update: %s.' % why, 'warning')
    elif available():
        flash('Update ready: %s.' % available()['version'], 'info')
    else:
        flash('This server is up to date (%s).' % this_version(), 'success')
    return _back()


@swupdate_bp.route('/manager/software-update/from-station', methods=['POST'])
def from_station_view():
    """24 Dec 2026: Update from another station (the one the Copy card looked at), with no hub and no internet."""
    no = _admin()
    if no:
        return no
    so = station_offer()
    if not so.get('offer'):
        flash('No newer version on the other station to update from. Look at it again on the Copy card first.', 'warning')
        return _back()
    if not so.get('has_code'):
        flash('The other station\'s code has run out or was used up: ask its admin for a new one (Share with a new '
              'server), press Look on the Copy card, then come back here.', 'warning')
        return _back()
    if running():
        flash('An update is already running.', 'warning')
        return _back()
    import copy_view
    import station_copy as sc
    sc.write_request(copy_view.paths(), 'update', session.get('username', ''))
    _write('from-station.json', {'state': 'fetching', 'at': _now(), 'version': so.get('version'),
                                 'station': so.get('station'), 'by': session.get('username', '')})
    flash('Fetching %s from %s. It is checked against the project owner\'s signature here, then installed by '
          'itself; the Manager is away a few minutes near the end.' % (so.get('version'), so.get('station')), 'info')
    return _back()


@swupdate_bp.route('/manager/software-update/later', methods=['POST'])
def later_view():
    no = _admin()
    if no:
        return no
    _write('snooze.json', {'until': time.time() + SNOOZE_SECONDS, 'by': session.get('username', ''), 'at': _now()})
    flash('OK: the update will be offered again tomorrow. It stays on this card in the meantime.', 'info')
    return _back()


@swupdate_bp.route('/manager/software-update/install', methods=['POST'])
def install_view():
    no = _admin()
    if no:
        return no
    a = available()
    if not a:
        flash('There is no update to install.', 'info')
        return _back()
    if running():
        flash('An update is already running.', 'info')
        return _back()
    try:                                         # 13 Nov 2026: not while a restart or shut down is starting
        pend = [n for n in os.listdir(os.path.join(os.path.dirname(folder()), 'power', 'requests')) if n.endswith('.json')]
    except OSError:
        pend = []
    if pend:
        flash('Not started: a restart or shut down was just asked. Try again when the server is back.', 'warning')
        return _back()
    if not helper_installed():
        flash("Not started: this server's update helper isn't installed (setup stage host). "
              'On the server, type the line shown on the Updates card instead.', 'warning')
        return _back()
    req = os.path.join(folder(), 'requests')
    os.makedirs(req, exist_ok=True)
    name = '%d-install.json' % int(time.time() * 1000)
    tmp = os.path.join(req, '.' + name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'version': a['version'], 'by': session.get('username', ''), 'at': _now(),
                   'restart_after': request.form.get('restart_after') == '1'}, f)
    os.replace(tmp, os.path.join(req, name))
    st = {'state': 'running', 'step': 0, 'of': 5, 'label': 'Starting', 'from': this_version(),
          'to': a['version'], 'at': _now()}
    st['started'] = st['at']
    if request.form.get('restart_after') == '1' and restart_offer():
        import records_perms                      # 26 Dec 2026: the update (the station's user) asks for it in here
        records_perms.folder_to_station_user(os.path.join(os.path.dirname(folder()), 'power', 'requests'),
                                             current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'))
        st['restart_after'] = True               # 13 Nov 2026: the update asks for the restart once it is done
    _write('status.json', st)
    current_app.logger.warning('update to %s asked by %s', a['version'], session.get('username', ''))
    flash('Update to %s started. The Manager goes away for a few minutes while it restarts; this page comes back '
          'by itself.' % a['version'], 'info')
    return _back()


@swupdate_bp.route('/manager/software-update/channel', methods=['POST'])
def channel_choice_view():
    """7 Nov 2026 (the owner): which releases this station takes.  Stable is the default and the recommended one;
    Test gets the newest changes first, to help the project test them (and sends the project a fuller daily log)."""
    no = _admin()
    if no:
        return no
    import hub_client
    chan = request.form.get('channel')
    if chan not in hub_client.CHANNELS:
        return _back()
    if not hub_client.joined() and chan not in hub_client.OPEN_CHANNELS:
        flash('R&D needs a join code. Ask for one on the Hub card, below, and join with it. '
              'Stable and Field Test need no code.', 'warning')
        return _back()
    st = hub_client.state()
    if hub_client.channel() != chan:
        if hub_client.joined():
            st['channel'] = chan
            st['next_due'] = 0                               # tell the hub at the next minute
            hub_client._save(st)
        else:
            hub_client.set_open_channel(chan)
        try:
            os.remove(os.path.join(folder(), 'latest.json'))  # the other channel's offer no longer applies
        except OSError:
            pass
        current_app.logger.warning('update channel set to %s by %s', chan, session.get('username', ''))
    flash('This station now takes %s.' % {'stable': 'Stable releases (recommended)', 'test': 'Field Test releases: the '
          'next one, before it is Stable'}.get(chan, 'R&D releases: new ideas that may be broken. Not for a real event'), 'success')
    return _back()


@swupdate_bp.route('/manager/software-update/status')
def status_view():
    if session.get('role') != 'admin':
        return jsonify({}), 403
    return jsonify({**progress(), 'running': running(), 'now': _now(), 'boot': int(booted_at()),
                    'after': after_restart(), 'helpers': helpers_state()})
