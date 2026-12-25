"""Video and live for the Shelter Feed, on the Manager (2026-10-17).

The owner: a news conference filmed on a phone, put in the feed with no
internet; a captions tick box; and live from an iPad or laptop camera, or a
USB camera with sound on the server.

  * **Add a video**: the phone sends the file in 8 MB pieces, each one
    checked in, so a dropped Wi-Fi connection carries on where it stopped
    instead of starting again.  When the last piece is in, a post goes on
    Current Events at once ("being prepared"), and the media service
    converts it, adds a poster picture and, if ticked, captions.
  * **Go live**: "this device's camera" opens a page that sends the camera
    to the server one second at a time (any phone, iPad or laptop browser);
    "a USB camera on the server" needs nothing but the button.  A pinned
    post plays it; Stop ends it and the recording becomes a normal video
    post (every live is recorded: The owner, 2026-10-17 09:09).  Viewers see
    "LIVE" while it is on and "Recorded earlier" afterwards.

The media service (``media/``) does the converting; this module only takes
files in and writes requests into ``<manager data>/media/``.  The public
player is ``/info/media/player.html?id=...``, shown inside the post.
Any logged-in operator or admin, like other feed posts.
"""

import json
import os
import re
import secrets
import shutil
from datetime import datetime, timezone
from functools import wraps
from typing import Dict, Optional

from markupsafe import Markup
from flask import (Blueprint, abort, flash, jsonify, redirect, render_template, request, session, url_for)

import manager_settings
import updates_feed

media_bp = Blueprint('media', __name__)

CHUNK = 8 * 1024 * 1024
MAX_BYTES = int(float(os.getenv('MEDIA_MAX_GB', '4')) * 1e9)
FREE_RESERVE = int(float(os.getenv('MEDIA_FREE_RESERVE_GB', '50')) * 1e9)     # never fill the disk messages need
LIVE_CHUNK_MAX = 20 * 1024 * 1024
SAFE_ID = re.compile(r'^(vid|aud|live)-[0-9a-f]{12}$')
VIDEO_EXT = ('.mp4', '.mov', '.m4v', '.3gp', '.3g2', '.webm', '.mkv', '.avi', '.wmv', '.mpg', '.mpeg', '.ts',
             '.mts', '.m2ts', '.flv', '.ogv', '.hevc')
AUDIO_EXT = ('.mp3', '.m4a', '.aac', '.wav', '.ogg', '.oga', '.opus', '.amr', '.flac', '.wma', '.caf')
TYPES_LABEL = ('Phone and camera video: MP4, MOV (iPhone), M4V, 3GP, WebM, MKV, AVI, WMV, MPEG, MTS; '
               'or sound only: MP3, M4A, AAC, WAV, OGG, OPUS, AMR, FLAC')
STALE_SECONDS = 30


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            if request.is_json or request.method in ('PUT',) or request.path.endswith(('/chunk', '/state')):
                return jsonify({'error': 'Please log in again.'}), 401
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


def folder(*parts) -> str:
    path = os.path.join(manager_settings.data_folder(), 'media', *parts)
    os.makedirs(path if not os.path.splitext(path)[1] else os.path.dirname(path), exist_ok=True)
    return path


def _read(path: str) -> Dict:
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path: str, data: Dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp-' + secrets.token_hex(3)
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def _now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _back():
    return redirect(url_for('manager', tab='updates') + '#mediaCard')


def human(n) -> str:
    n = float(n or 0)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1000 or unit == 'TB':
            return ('%d %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1000.0
    return '?'


# --- the service's state, for the card ------------------------------------------------

def service_status() -> Dict:
    st = _read(os.path.join(folder(), 'status.json'))
    alive = False
    try:
        when = datetime.strptime(st.get('updated', ''), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        alive = (datetime.now(timezone.utc) - when).total_seconds() < STALE_SECONDS
    except ValueError:
        pass
    st['alive'] = alive
    if st.get('model_state') == 'downloading' and st.get('model_total'):
        st['model_pct'] = int(100 * (st.get('model_done') or 0) / st['model_total'])
    if st.get('better_state') == 'downloading' and st.get('better_total'):
        st['better_pct'] = int(100 * (st.get('better_done') or 0) / st['better_total'])
    if st.get('voices_state') == 'downloading' and st.get('voices_total'):
        st['voices_pct'] = int(100 * (st.get('voices_done') or 0) / st['voices_total'])
    # 24 Nov 2026: one progress line for each download (bar, numbers, speed, time left, last activity).
    import progress_line
    for which in ('model', 'better', 'voices'):
        if st.get(which + '_state') == 'downloading':
            st[which + '_progress'] = progress_line.measure(
                'speech:' + which, st.get(which + '_done'), st.get(which + '_total'),
                started_at=st.get(which + '_started'), changed_at=st.get(which + '_changed'),
                step=st.get(which + '_step') or '')
    names = {'en': 'English', 'es': 'Spanish', 'zh': 'Chinese', 'ru': 'Russian', 'fr': 'French', 'ar': 'Arabic',
             'fa': 'Farsi', 'vi': 'Vietnamese'}
    st['voice_rows'] = [{'lang': names.get(l, l), 'female': (k or {}).get('female'), 'male': (k or {}).get('male')}
                        for l, k in sorted((st.get('voices') or {}).items(), key=lambda x: names.get(x[0], x[0]))]
    return st


def _item_status(item_id: str) -> Dict:
    root = current_out()
    return _read(os.path.join(root, item_id, 'status.json')) if root else {}


def current_out() -> str:
    """Where the media service writes (data/info/media), as this container sees it, if mounted."""
    return os.getenv('MEDIA_OUT_IN_FORMS', '/app/info_media')


def recent_items(limit: int = 8):
    out = []
    jobs = folder('jobs')
    names = sorted((n for n in os.listdir(jobs) if n.endswith('.json')), reverse=True)
    for n in names[:limit * 2]:
        j = _read(os.path.join(jobs, n))
        if not SAFE_ID.match(j.get('id', '')):
            continue
        st = _item_status(j['id'])
        out.append({'id': j['id'], 'title': j.get('title', ''), 'queued': (j.get('queued') or '')[:16].replace('T', ' '),
                    'state': st.get('state') or j.get('state', ''), 'phase': st.get('phase', ''),
                    'progress': st.get('progress', 0), 'captions': st.get('captions', ''),
                    'error': st.get('error') or j.get('error', '')})
    return out[:limit]


# A live that can no longer be on the air ends by itself (2026-10-21).  On the QTH a live from 18 Oct never
# started and was never stopped, and every Go live after it was refused ("A live is already on").
LIVE_START_TIMEOUT = 3 * 60          # the video service never picked it up
LIVE_IDLE_END = 30 * 60              # a phone/iPad live with no picture arriving for this long
LIVE_STOP_TIMEOUT = 10 * 60          # asked to stop, but the service never finished saving it
LIVE_MAX = 12 * 3600                 # no live runs longer than this


def _age(stamp: str) -> Optional[float]:
    try:
        when = datetime.strptime(stamp or '', '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - when).total_seconds()


def _last_piece_age(item_id: str) -> Optional[float]:
    d = os.path.join(manager_settings.data_folder(), 'media', 'live', item_id)
    times = []
    for n in ('next.txt', 'in.stream'):
        try:
            times.append(os.path.getmtime(os.path.join(d, n)))
        except OSError:
            pass
    return (datetime.now(timezone.utc).timestamp() - max(times)) if times else None


def stale_reason(item_id: str, c: Dict) -> str:
    """Why this live can't really still be on (plain words), or '' if it may be."""
    state, age = c.get('state'), _age(c.get('started', ''))
    if age is None:
        return 'it has no start time'
    if age > LIVE_MAX:
        return 'it had been on for more than %d hours' % (LIVE_MAX // 3600)
    if state == 'start' and age > LIVE_START_TIMEOUT:
        return 'the video service never started it'
    if state == 'stop':
        stop_age = _age(c.get('stop_at', '')) or age
        if stop_age > LIVE_STOP_TIMEOUT:
            return 'it was stopped but never finished saving'
    if state == 'running' and c.get('source') != 'usb':
        idle = _last_piece_age(item_id)
        if (idle if idle is not None else age) > LIVE_IDLE_END:
            return 'no picture had arrived for %d minutes' % (LIVE_IDLE_END // 60)
    return ''


def _end_post(ctl: Dict) -> None:
    """The live's post now says "Recorded earlier", with when it was live."""
    if not ctl.get('post'):
        return
    folder_ = updates_feed._folder(ctl['post'])
    if not folder_:
        return
    header = updates_feed._read_page(folder_)
    att = dict(header.get('updates_attachment') or {})
    if att.get('kind') == 'live' and not att.get('ended'):
        att['ended'] = updates_feed._now_local().isoformat()
        att['started'] = att.get('started') or header.get('updates_posted', '')
        header['updates_attachment'] = att
        updates_feed._render(folder_, header)


def end_live(item_id: str, by: str, reason: str = '') -> bool:
    """End one live: a running one is asked to stop (the video service saves the recording); one the service
    never took, or that never finished stopping, is marked stopped.  True if anything changed."""
    if not SAFE_ID.match(item_id or ''):
        return False
    path = _live_ctl(item_id)
    ctl = _read(path)
    if not ctl:
        return False
    state = ctl.get('state')
    if state == 'running' and not reason.startswith(('the video service', 'it was stopped')):
        ctl.update(state='stop', stop_by=by, stop_at=_now())
    elif state in ('start', 'running', 'stop'):
        ctl.update(state='stopped', stopped=_now(), stop_by=ctl.get('stop_by') or by)
    else:
        return False
    if reason:
        ctl['ended_reason'] = reason
    _write(path, ctl)
    _end_post(ctl)
    return True


def lives():
    out = []
    root = folder('live')
    for n in sorted(os.listdir(root), reverse=True):
        if not n.endswith('.json'):
            continue
        item_id = n[:-5]
        if not SAFE_ID.match(item_id):
            continue
        c = _read(os.path.join(root, n))
        if c.get('state') in ('start', 'running', 'stop'):
            why = stale_reason(item_id, c)
            if why:
                end_live(item_id, 'automatic', why)
                c = _read(os.path.join(root, n))
                if c.get('state') not in ('start', 'running', 'stop'):
                    continue
            st = _item_status(item_id)
            out.append({'id': item_id, 'title': c.get('title', ''), 'source': c.get('source', ''),
                        'state': st.get('state') or c.get('state'), 'by': c.get('by', ''),
                        'started': (c.get('started') or '')[:16].replace('T', ' '), 'stopping': c.get('state') == 'stop'})
    return out


def _back_speech():
    return redirect(url_for('manager', tab='wiki') + '#speechCard')


def render_speech_card() -> Markup:
    """Translator: listening and voices, on Offline Resources (2026-10-29, note 33)."""
    try:
        return Markup(render_template('media/_speech.html', svc=service_status()))
    except Exception:
        current_app.logger.exception('could not draw the translator files card')
        return Markup('')


def render_card() -> Markup:
    dev = _read(os.path.join(folder(), 'devices.json'))
    return Markup(render_template('media/_card.html', svc=service_status(), items=recent_items(), lives=lives(),
                                  devices=dev, types_label=TYPES_LABEL, max_label=human(MAX_BYTES),
                                  accept=','.join(('video/*', 'audio/*') + VIDEO_EXT + AUDIO_EXT),
                                  is_admin=session.get('role') == 'admin'))


# --- the feed post ---------------------------------------------------------------------

def make_post(text_raw: str, item_id: str, kind: str, label: str, pinned: bool) -> str:
    """A Current Events post that plays the item.  Returns its id, or '' if posting is not possible."""
    root = updates_feed.pages_dir()
    if not root:
        return ''
    posted = updates_feed._now_local()
    post_id = '%s%s-%s' % (updates_feed.FOLDER_PREFIX, posted.strftime('%Y%m%d-%H%M%S'), secrets.token_hex(3))
    path = os.path.join(root, post_id)
    os.mkdir(path)
    updates_feed._match_owner(path, root)
    header = {
        'title': '%s %s' % ('Live' if kind == 'live' else 'Video', posted.strftime('%d %b %Y %H:%M')),
        'date': '',
        'published': True,
        'updates_feed': True,
        'updates_posted': posted.isoformat(),
        'updates_pinned': pinned,
        'updates_by': session.get('username', ''),
        'updates_text': (text_raw or '').replace('\r\n', '\n').strip(),
        'updates_text_html': updates_feed._clean_text(text_raw),
        'updates_attachment': {'kind': kind, 'media': item_id, 'name': item_id, 'label': label[:80]},
    }
    updates_feed._render(path, header)
    return post_id


# --- uploading a video -------------------------------------------------------------------

def _meta_path(item_id: str) -> str:
    return os.path.join(folder('incoming'), item_id + '.meta.json')


def _upload_path(item_id: str) -> str:
    return os.path.join(folder('incoming'), item_id + '.upload')


@media_bp.route('/manager/media/upload/start', methods=['POST'])
@login_required
def upload_start():
    data = request.get_json(silent=True) or {}
    name = os.path.basename(str(data.get('name') or ''))[:120]
    try:
        size = int(data.get('size') or 0)
    except (TypeError, ValueError):
        size = 0
    ext = os.path.splitext(name.lower())[1]
    if ext not in VIDEO_EXT + AUDIO_EXT and not str(data.get('type', '')).startswith(('video/', 'audio/')):
        return jsonify({'error': 'That is not a video or sound file this server takes. %s.' % TYPES_LABEL}), 400
    if size <= 0:
        return jsonify({'error': 'The file is empty.'}), 400
    if size > MAX_BYTES:
        return jsonify({'error': 'The file is %s; the most is %s. Trim it on the phone first, or film in 1080p '
                                 'instead of 4K.' % (human(size), human(MAX_BYTES))}), 400
    free = shutil.disk_usage(folder('incoming')).free
    import disk_guard
    if free - 3 * size < max(FREE_RESERVE, disk_guard.reserve_for(folder('incoming'))):
        return jsonify({'error': 'Not enough room on the server for this video (%s free; room is kept for '
                                 'messages). Free some space first.' % human(free)}), 507
    kind = 'aud' if ext in AUDIO_EXT or str(data.get('type', '')).startswith('audio/') else 'vid'
    item_id = '%s-%s' % (kind, secrets.token_hex(6))
    open(_upload_path(item_id), 'wb').close()
    _write(_meta_path(item_id), {'id': item_id, 'name': name, 'size': size, 'type': str(data.get('type', ''))[:60],
                                 'by': session.get('username', ''), 'started': _now()})
    return jsonify({'id': item_id, 'chunk': CHUNK, 'have': 0})


@media_bp.route('/manager/media/upload/<item_id>', methods=['GET', 'PUT'])
@login_required
def upload_piece(item_id):
    if not SAFE_ID.match(item_id):
        abort(404)
    meta = _read(_meta_path(item_id))
    path = _upload_path(item_id)
    if not meta or not os.path.exists(path):
        return jsonify({'error': 'This upload is no longer on the server. Start it again.'}), 404
    have = os.path.getsize(path)
    if request.method == 'GET':
        return jsonify({'have': have, 'size': meta['size']})
    try:
        offset = int(request.args.get('offset', '-1'))
    except ValueError:
        offset = -1
    if offset != have:
        return jsonify({'have': have, 'size': meta['size']}), 409     # the phone carries on from here
    body = request.get_data(cache=False)
    if len(body) > CHUNK or have + len(body) > meta['size']:
        return jsonify({'error': 'Too much data for this file.'}), 400
    with open(path, 'ab') as f:
        f.write(body)
    return jsonify({'have': have + len(body), 'size': meta['size']})


@media_bp.route('/manager/media/upload/<item_id>/finish', methods=['POST'])
@login_required
def upload_finish(item_id):
    if not SAFE_ID.match(item_id):
        abort(404)
    meta = _read(_meta_path(item_id))
    path = _upload_path(item_id)
    if not meta or not os.path.exists(path) or os.path.getsize(path) != meta.get('size'):
        return jsonify({'error': 'The file has not all arrived yet.'}), 409
    data = request.get_json(silent=True) or {}
    text = str(data.get('text') or '')[:updates_feed.TEXT_MAX]
    captions = bool(data.get('captions'))
    pinned = bool(data.get('pinned'))
    title = (text.strip().splitlines() or [meta.get('name', '')])[0][:80]
    post_id = make_post(text, item_id, 'audio' if item_id.startswith('aud-') else 'video', title, pinned)
    _write(os.path.join(folder('jobs'), item_id + '.json'),
           {'id': item_id, 'state': 'queued', 'captions': captions, 'title': title, 'post': post_id,
            'name': meta.get('name', ''), 'by': session.get('username', ''), 'queued': _now()})
    os.remove(_meta_path(item_id))
    return jsonify({'ok': True, 'post': post_id,
                    'message': 'Video received. It is on Current Events now and plays as soon as it is ready '
                               '(about as long as the video itself%s).' % (', captions a little after' if captions else '')})


# --- the captions model ----------------------------------------------------------------------

@media_bp.route('/manager/media/captions-model', methods=['POST'])
@login_required
def captions_model():
    _write(os.path.join(folder('models'), 'download.json'), {'by': session.get('username', ''), 'at': _now()})
    flash('Downloading the captions model (about 150 MB; needs internet once). Reload in a minute.', 'info')
    return _back()


@media_bp.route('/manager/media/voices', methods=['POST'])
@login_required
def voices():
    """Voices for "Say it out loud" on the Translate page (2026-10-25): a female and a male one (English only since 5 Nov 2026)."""
    _write(os.path.join(folder('models'), 'download-voices.json'), {'by': session.get('username', ''), 'at': _now()})
    flash('Downloading the voices for the Translate page (about 130 MB; needs internet once). Reload in a few minutes.',
          'info')
    return _back_speech()


@media_bp.route('/manager/media/better-model', methods=['POST'])
@login_required
def better_model():
    """The larger listening model for the Translate page (2026-10-25): more accurate on radio audio, slower."""
    _write(os.path.join(folder('models'), 'download-better.json'), {'by': session.get('username', ''), 'at': _now()})
    flash('Downloading the better listening model for the Translate page (about 470 MB; needs internet once). '
          'Reload in a few minutes.', 'info')
    return _back_speech()


# --- live -----------------------------------------------------------------------------------------

def _live_ctl(item_id: str) -> str:
    return os.path.join(folder('live'), item_id + '.json')


@media_bp.route('/manager/live/start', methods=['POST'])
@login_required
def live_start():
    source = request.form.get('source', 'browser')
    title = (request.form.get('title') or '').strip()[:120]
    keep = True                       # every live is recorded (2026-10-17)
    captions = request.form.get('captions') == '1'
    pinned = request.form.get('pinned', '0') == '1'  # 2026-10-24: not pinned unless ticked
    on = lives()
    if on:
        l = on[0]
        flash('A live is already on%s%s. Stop it with its Stop button on the Video and live card below, then go '
              'live again.' % ((': "%s"' % l['title']) if l['title'] else '', (' (started by %s)' % l['by'])
                               if l['by'] else ''), 'warning')
        return _back()
    ctl = {'state': 'start', 'source': 'usb' if source == 'usb' else 'browser', 'title': title, 'keep': keep,
           'captions': captions, 'by': session.get('username', ''), 'started': _now()}
    if source == 'usb':
        dev = _read(os.path.join(folder(), 'devices.json'))
        cam = request.form.get('camera', '')
        if cam not in [c.get('id') for c in dev.get('cameras') or []]:
            flash('Choose the USB camera (plug it into the server first; it shows here within 10 seconds).', 'warning')
            return _back()
        mic = request.form.get('mic', '')
        ctl.update(camera=cam, mic=mic if mic in [m.get('id') for m in dev.get('mics') or []] else '')
    item_id = 'live-' + secrets.token_hex(6)
    ctl['post'] = make_post(title or 'Live now', item_id, 'live', title or 'Live', pinned)
    _write(_live_ctl(item_id), ctl)
    if source == 'usb':
        flash('Going live from the USB camera. It shows on Current Events in about 10 seconds.', 'success')
        return _back()
    return redirect(url_for('media.live_camera', item_id=item_id))


@media_bp.route('/manager/live/<item_id>/camera')
@login_required
def live_camera(item_id):
    if not SAFE_ID.match(item_id):
        abort(404)
    ctl = _read(_live_ctl(item_id))
    if not ctl:
        abort(404)
    return render_template('media/camera.html', item_id=item_id, ctl=ctl,
                           chunk_url=url_for('media.live_chunk', item_id=item_id),
                           stop_url=url_for('media.live_stop', item_id=item_id),
                           state_url=url_for('media.live_state', item_id=item_id),
                           back_url=url_for('manager', tab='updates'))


@media_bp.route('/manager/live/<item_id>/chunk', methods=['POST'])
@login_required
def live_chunk(item_id):
    if not SAFE_ID.match(item_id):
        abort(404)
    ctl = _read(_live_ctl(item_id))
    if ctl.get('state') not in ('start', 'running') or ctl.get('source') != 'browser':
        return jsonify({'error': 'This live has ended.', 'ended': True}), 410
    try:
        n = int(request.args.get('n', '-1'))
    except ValueError:
        n = -1
    body = request.get_data(cache=False)
    if len(body) > LIVE_CHUNK_MAX:
        return jsonify({'error': 'piece too big'}), 400
    d = folder('live', item_id)
    counter = os.path.join(d, 'next.txt')
    try:
        expected = int(open(counter).read().strip())
    except (OSError, ValueError):
        expected = 0
    if n < expected:
        return jsonify({'ok': True, 'next': expected})          # already have it (a retry)
    if n > expected:
        return jsonify({'error': 'missing piece', 'next': expected}), 409
    with open(os.path.join(d, 'in.stream'), 'ab') as f:
        f.write(body)
    with open(counter + '.tmp', 'w') as f:
        f.write(str(n + 1))
    os.replace(counter + '.tmp', counter)
    return jsonify({'ok': True, 'next': n + 1})


@media_bp.route('/manager/live/<item_id>/state')
@login_required
def live_state(item_id):
    if not SAFE_ID.match(item_id):
        abort(404)
    ctl = _read(_live_ctl(item_id))
    st = _item_status(item_id)
    return jsonify({'control': ctl.get('state', ''), 'state': st.get('state', ''), 'error': st.get('error', '')})


@media_bp.route('/manager/live/<item_id>/stop', methods=['POST'])
@login_required
def live_stop(item_id):
    if not SAFE_ID.match(item_id):
        abort(404)
    path = _live_ctl(item_id)
    ctl = _read(path)
    if not ctl:
        abort(404)
    if ctl.get('state') in ('start', 'running', 'stop'):
        # 'start' (never picked up) and a stuck 'stop' are marked stopped at once; 'running' is asked to stop
        end_live(item_id, session.get('username', ''),
                 '' if ctl.get('state') == 'running' else 'the video service never started it'
                 if ctl.get('state') == 'start' else 'it was stopped but never finished saving')
    else:
        _end_post(ctl)
    msg = 'Live stopped. The recording is being saved; the post plays it, marked "Recorded earlier", when it is ready.'
    if request.headers.get('Accept', '').startswith('application/json'):
        return jsonify({'ok': True, 'message': msg})
    flash(msg, 'success')
    return _back()
