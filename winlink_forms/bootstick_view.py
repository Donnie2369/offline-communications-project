"""Make a boot stick, on the Manager's System tab (17 Nov 2026; plan: project note
plan-boot-stick-make-and-update-20261117.md).

The card first says whether this server is up to date (a boot stick carries only the fixes this server
has), then lists the USB sticks the writer sees.  Message sticks, backup drives, the system disk and
small sticks are greyed out with the problem and the solution.  An admin picks a spare stick, picks
Locked or Unlocked batching (only where batching is unlocked here), and confirms; the host helper
(host/bootstick-writer/kj6ttn-bootstick-writer, as root) checks everything again itself, writes the
signed image from the Recovery Kit (boot-sticks/<version>/), reads it back, and adds the forms and the
stick's own record.  This module only writes requests and reads the helper's files.
"""
import json
import os
import re
import time
from typing import Dict

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

bootstick_bp = Blueprint('bootstick', __name__)


def folder() -> str:
    d = os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'bootstick')
    os.makedirs(os.path.join(d, 'requests'), exist_ok=True)
    return d


def _read(name: str) -> Dict:
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _ask(req: Dict) -> None:
    req['ts'] = time.time()
    name = '%d-%s.json' % (int(time.time() * 1000), req.get('action', 'x'))
    path = os.path.join(folder(), 'requests', name)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(req, f)
    os.replace(path + '.tmp', path)


def pending() -> bool:
    try:
        return any(n.endswith('.json') for n in os.listdir(os.path.join(folder(), 'requests')))
    except OSError:
        return False


def helper_installed() -> bool:
    return os.path.isfile(os.path.join(folder(), 'helper.txt'))


def _forms_zip() -> str:
    """The kept zip of the forms library this server is using now (its id), or ''."""
    try:
        import forms_versions
        import manager_settings
        live_root = os.environ.get('STANDARD_FORMS_PATH', '')
        versions = forms_versions.list_versions(manager_settings.data_folder(), live_root or None)
        live = [v for v in versions if v.get('live')] or versions
        return (live[0]['id'] + '.zip') if live else ''
    except Exception:
        return ''


def _serial() -> str:
    try:
        import hub_client
        return str(hub_client.install_info().get('install_id') or '')
    except Exception:
        return ''


# 19 Nov 2026: how much a boot stick logs onto itself follows this station's channel (logging by channel, decided
# 18 Nov): R&D the fullest log, Field Test a lighter one, Stable none.  Written into the stick's record.
LOG_BY_CHANNEL = {'rd': 'full', 'test': 'light', 'stable': 'off'}


def logging_level() -> str:
    try:
        import hub_client
        return LOG_BY_CHANNEL.get(hub_client.channel(), 'off')
    except Exception:
        return 'off'


def _batching_unlocked() -> bool:
    try:
        import batch_unlock
        return bool(batch_unlock.unlocked())
    except Exception:
        return False


def _sane(s) -> bool:
    """Only entries shaped the way the writer writes them reach the page."""
    return (isinstance(s, dict) and bool(re.match(r'^/dev/sd[a-z]{1,3}$', str(s.get('path') or '')))
            and isinstance(s.get('gb'), (int, float)) and isinstance(s.get('size'), int))


# ---------------------------------------------------------------------------------- the image, kept ready offline
# 17 Nov 2026: the Recovery Kit helper fetches the signed image for this server's own version through the project
# hub (recovery_kit/recovery_helper.py, method "bootstick") into boot-sticks/<version>/.  The Manager tells it the
# version (bootstick-want.json in the helper's folder), wakes it when the version changes, and shows how it went.
IMAGE_ITEM = 'boot-stick-image'
STICK_LIST_FRESH = 30 * 60          # 13 Dec 2026: a stick list older than this is asked for again


def _recovery_folder() -> str:
    import recovery_view
    return recovery_view.folder()


def _want() -> Dict:
    try:
        with open(os.path.join(_recovery_folder(), 'bootstick-want.json'), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _put_want(d: Dict) -> None:
    path = os.path.join(_recovery_folder(), 'bootstick-want.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f)
    os.replace(path + '.tmp', path)


def _wake_helper() -> None:
    """Ask the Recovery Kit helper to look at the image now: its own request file, so it is never lost behind
    another Recovery Kit request (and a cancelled or failed download starts again)."""
    path = os.path.join(_recovery_folder(), 'bootstick-now.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'item': IMAGE_ITEM, 'by': 'boot sticks card', 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, f)
    os.replace(path + '.tmp', path)


def ensure_image_wanted() -> None:
    """Called once a minute: the helper is told this server's version; told again (and woken) after an update."""
    import update_view
    here = update_view.this_version()
    w = _want()
    if here and w.get('version') != here:
        _put_want({'version': here, 'off': bool(w.get('off'))})
        if not w.get('off'):
            _wake_helper()


def image_download() -> Dict:
    """How the helper is getting on with this version's image, for the card."""
    import update_view
    here = update_view.this_version()
    w = _want()
    try:
        with open(os.path.join(_recovery_folder(), 'status.json'), encoding='utf-8') as f:
            rs = json.load(f)
    except (OSError, ValueError):
        rs = {}
    item = ((rs.get('items') or {}).get(IMAGE_ITEM) or {}) if isinstance(rs, dict) else {}
    out = {'off': bool(w.get('off')), 'state': item.get('state', ''), 'note': item.get('note', ''),
           'error': item.get('error', ''), 'checked_at': item.get('checked_at', ''), 'pct': None,
           'running': isinstance(rs, dict) and rs.get('running') == IMAGE_ITEM,
           'helper': bool(rs), 'version': item.get('version', ''), 'ok_at': item.get('ok_at', '')}
    # 24 Nov 2026: the real size and progress come from the helper (the release's own file size), shown with the
    # shared progress line.  An older helper that doesn't report it: the part file against a rough size, as before.
    fx = (rs.get('fetching') or {}) if isinstance(rs, dict) else {}
    out['progress'], out['size_text'] = None, ''
    if out['running'] and fx.get('item') == IMAGE_ITEM and fx.get('total'):
        import progress_line
        out['progress'] = progress_line.measure('bootstick:image', fx.get('done'), fx.get('total'),
                                                started_at=fx.get('started_at'), changed_at=fx.get('changed_at'))
        out['pct'] = out['progress']['percent']
        out['size_text'] = out['progress']['total_text']
        return out
    kit = os.environ.get('RECOVERY_KIT_READONLY', '/share/recovery-kit')
    part = os.path.join(kit, 'boot-sticks', here, 'kj6ttn-bootstick-%s.img.xz.part' % here)
    try:
        out['pct'] = min(99, int(os.path.getsize(part) * 100 / 1.6e9))
        out['size_text'] = 'about 1.6 GB'
    except OSError:
        pass
    return out


def state() -> Dict:
    import update_view
    here = update_view.this_version()
    newer = update_view.available()
    lt = update_view.latest()
    dev = _read('devices.json')
    images = [i for i in dev.get('images') or [] if isinstance(i, dict)]
    image = next((i for i in images if i.get('version') == here), None)
    st = _read('status.json')
    # running while the writer's heartbeat is fresh (it beats every few seconds, also during the long steps)
    running = st.get('state') == 'running' and time.time() - float(st.get('beat') or _epoch(st.get('at'))) < 120
    just_ended = st.get('state') in ('done', 'failed') and time.time() - float(st.get('ended') or 0) < 90
    # 22 Nov 2026 (review of the 19 Nov run): a result from earlier says when it was, so nobody takes an old "Done"
    # for the stick in their hand
    try:
        st['ended_at'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(float(st.get('ended')))) if st.get('ended') else ''
        st['recent'] = time.time() - float(st.get('ended') or 0) < 600
    except (TypeError, ValueError):
        st['ended_at'], st['recent'] = '', False
    download = image_download()
    # 13 Dec 2026 (QTH): the image arrived, but the card reads the writer helper's list of sticks and images, last
    # made when someone pressed Look for sticks (19 Nov there), so it still said "no image".  When the Recovery Kit
    # has this version's image and the list is older than its arrival, ask the writer to look again by itself.
    if image is None and download.get('version') == here and download.get('ok_at') and not pending() \
            and helper_installed() and _epoch(dev.get('at')) < _epoch(download.get('ok_at')):
        try:
            _ask({'action': 'list', 'why': 'the boot stick image for this version has just arrived'})
        except OSError:
            pass
    # 13 Dec 2026: a stick list from weeks ago (the QTH showed one from 19 Nov) is not shown as if it were now.
    listed_age = time.time() - _epoch(dev.get('at')) if dev.get('at') else None
    stale = listed_age is not None and listed_age > STICK_LIST_FRESH
    return {'installed': helper_installed(), 'here': here, 'newer': newer, 'checked_at': lt.get('checked_at', ''),
            'listed_at': dev.get('at', ''), 'list_stale': stale,
            'sticks': [] if stale else [s for s in dev.get('sticks') or [] if _sane(s)],
            'waiting_image': image is None and not download.get('off'),
            'images': images, 'image': image, 'status': st, 'running': running, 'pending': pending(),
            'just_ended': just_ended,
            'batching_choice': _batching_unlocked(), 'log': _log_tail(), 'download': download,
            'logging': logging_level(), 'sticklogs': _sticklogs()}


def _sticklogs() -> Dict:
    try:
        import stick_logs
        return stick_logs.summary()
    except Exception:
        return {'sticks': [], 'waiting': 0}


def _epoch(stamp) -> float:
    import calendar
    try:
        return float(calendar.timegm(time.strptime(str(stamp or ''), '%Y-%m-%dT%H:%M:%SZ')))
    except ValueError:
        return 0.0


def _log_tail(n: int = 5):
    out = []
    try:
        with open(os.path.join(folder(), 'log.jsonl'), encoding='utf-8') as f:
            lines = f.readlines()[-n:]
        for line in reversed(lines):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


@bootstick_bp.app_template_global('bootstick_card')
def bootstick_card():
    try:
        return Markup(render_template('bootstick/_card.html', b=state()))
    except Exception:
        current_app.logger.exception('could not draw the Boot sticks card')
        return Markup('<div class="alert alert-danger">The Boot sticks card could not be drawn.</div>')


def _back():
    return redirect(url_for('manager', tab='system') + '#bootstickCard')


def _admin() -> bool:
    return bool(session.get('logged_in')) and session.get('role') == 'admin'


@bootstick_bp.route('/manager/bootstick/look', methods=['POST'])
def look():
    if not _admin():
        flash('Only an admin can make boot sticks.', 'error')
        return _back() if session.get('logged_in') else redirect(url_for('login'))
    _ask({'action': 'list'})
    flash('Looking for USB sticks: the list fills in within a few seconds.', 'info')
    return _back()


@bootstick_bp.route('/manager/bootstick/write', methods=['POST'])
def write():
    if not _admin():
        flash('Only an admin can make boot sticks.', 'error')
        return _back() if session.get('logged_in') else redirect(url_for('login'))
    st = state()
    quiet = time.time() - float(st['status'].get('beat') or 0)
    if st['running'] or st['pending'] or (st['status'].get('state') == 'running' and quiet < 1800):
        flash('A boot stick is already being made. Wait for it to finish.', 'error')
        return _back()
    path = request.form.get('path', '')
    if not re.match(r'^/dev/[a-z]{2,8}$', path):
        flash('Choose a stick from the list.', 'error')
        return _back()
    chosen = next((s for s in st['sticks'] if s.get('path') == path), None)
    # 22 Nov 2026: a message stick only with the box ticked that names it and its message count (the writer checks
    # the count again on the stick itself, and logs the override)
    override = bool(chosen) and chosen.get('kind') == 'message-stick' and request.form.get('override') == 'yes' \
        and request.form.get('ack_messages') == str(int(chosen.get('messages') or 0))
    if chosen and chosen.get('kind') == 'message-stick' and request.form.get('override') and not override:
        flash('Not done: tick the box that names this stick and its messages first.', 'warning')
        return _back()
    if not chosen or (chosen.get('kind') not in ('spare', 'boot-stick') and not override):
        flash('That stick can\'t be used. Press Look for sticks and choose again.', 'error')
        return _back()
    if not st['image'] or not st['image'].get('signed'):
        flash('There is no signed boot stick image for %s on this server yet.' % st['here'], 'error')
        return _back()
    batching = request.form.get('batching') if st['batching_choice'] else 'locked'
    _ask({'action': 'write', 'path': path, 'serial': chosen.get('serial', ''), 'size': chosen.get('size', 0),
          'version': st['here'], 'batching': 'unlocked' if batching == 'unlocked' else 'locked',
          'forms_zip': _forms_zip(), 'parent': _serial(), 'by': session.get('username', ''),
          'logging': logging_level(),
          **({'override': 'yes', 'ack_messages': int(chosen.get('messages') or 0)} if override else {})})
    flash('Making the boot stick. It takes about 5 to 15 minutes; this card shows the progress. Don\'t pull the stick.',
          'info')
    return _back()


@bootstick_bp.route('/manager/bootstick/image', methods=['POST'])
def image_action():
    """17 Nov 2026: the image kept ready offline: get it now, or switch the download off / on again."""
    if not _admin():
        flash('Only an admin can change this.', 'error')
        return _back() if session.get('logged_in') else redirect(url_for('login'))
    import update_view
    what = request.form.get('do', '')
    w = _want()
    here = update_view.this_version()
    if what == 'off':
        _put_want({'version': here, 'off': True})
        flash('The boot stick image will not be downloaded on this station until you switch it back on. Boot sticks '
              'can still be made from an image copied in by hand.', 'info')
    elif what in ('on', 'now'):
        _put_want({'version': here, 'off': False})
        _wake_helper()           # (if another Recovery Kit check is already waiting, the image follows it)
        flash('Getting the boot stick image for %s: the line on this card shows how it goes (about 1.3 GB; it '
              'carries on where it stopped if the internet drops).' % here, 'info')
    else:
        flash('Not understood.', 'error')
    current_app.logger.info('boot stick image download: %s by %s', what, session.get('username', ''))
    return _back()
