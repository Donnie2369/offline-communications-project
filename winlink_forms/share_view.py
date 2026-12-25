"""Share with a new server (2026-10-20 23:50).

"a computer connected to our network downloads the system install, installs the package, then pulls the
larger data file".  A new server copies this station's library, File Browser files and Recovery Kit over
the network instead of from a USB seed drive.  An admin makes a code on the Manager (System tab, card
"Share with a new server") and types it into the new server's setup.  Without a valid code nothing is
handed out, so a phone on the shelter Wi-Fi cannot start a 1.5 TB download.

How it fits together:
  - the code: 12 letters and digits (about 60 bits), shown once, kept only as a SHA-256 fingerprint in
    data/forms/submissions/manager/share/codes.json; it stops working when it runs out (1, 3 or 7
    days) or when the admin presses Stop.  Too many wrong codes from one address are refused a while.
  - /forms/auth/share: nginx asks this before every file under /share/ (auth_request); the code comes in
    the X-Share-Code header.  nginx then serves the file itself (fast, resumable, read-only).
  - /forms/share/hello and /forms/share/list/<part>: the station's name and the list of files (path,
    size, time) the new server compares against; the list includes hidden files (".shelter-section").
  - Left out, as on the open website: the Recovery Kit's copies of this server's own Docker images
    (they can hold settings), and half-written files (.part, .tmp ...), the same rule as Data backup.
"""

import hashlib
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Dict, Iterator, List, Optional

from flask import (Blueprint, Response, current_app, flash, jsonify, redirect, render_template, request,
                   session, stream_with_context, url_for)
from markupsafe import Markup

import manager_settings

share_bp = Blueprint('share', __name__)

ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'      # no 0/O, 1/I/L: easy to read out over a radio
DAYS = (1, 3, 7)
MAX_ACTIVE = 5
PARTS = {   # part -> (env name, default folder inside the forms container, title)
    'library': ('SHARE_LIBRARY_DIR', '/share/library', 'Library (Kiwix books)'),
    'filebrowser': ('SHARE_FILEBROWSER_DIR', '/docs', 'File Browser files'),
    'recovery-kit': ('SHARE_RECOVERY_DIR', '/share/recovery-kit', 'Recovery Kit'),
    # This server's programs (21 Oct 00:49), so a new server needs no internet to start.  Each file is
    # opened and checked for private files first (image_scan.py); one that fails is never listed or served.
    'docker-images': ('SHARE_IMAGES_DIR', '/share/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images',
                      "This server's programs (Docker images)"),
    # The translator's voices and the listening and caption models (6 Nov 2026).
    'speech': ('SHARE_SPEECH_DIR', '/app/submissions/manager/media/models', 'Translator voices and listening models'),
}
IMAGES_PART = 'docker-images'
# relative to the part's folder; never handed out (same rule as the open /recovery/ pages)
LEFT_OUT = {'recovery-kit': ('9-rebuild-this-server/This_server_s_Docker_images',),
            'speech': ('voices/retired',)}       # voices set aside for their licence are never handed on
# 6 Dec 2026: a code shares shelter-friendly content only, unless the admin picks "Everything" (our own stations).
# Shelter-friendly = these library shelves (Wikipedia, school learning, Gutenberg books, health, government
# guidance) plus the programs and translator voices a new station needs to run.  Not shared on that setting:
# the other shelves, File Browser files and the Recovery Kit.
SCOPES = ('shelter', 'all')
SHELTER_SHELVES = ('reference', 'learning', 'entertainment', 'medical', 'government')
SHELTER_PARTS = ('docker-images', 'speech')
# 8 Dec 2026: a shelter code may still build a new server over a cable (get-server.sh --from),
# so this one folder of the recovery kit is shared with it; the rest of the kit is not.
SHELTER_KIT = os.path.join('9-rebuild-this-server', 'Install_a_new_server')
SKIP_NAMES = re.compile(r'(\.part$|\.tmp$|\.partial$|\.crdownload$|^\.adding-|^\.~|^~\$|^\.DS_Store$|^Thumbs\.db$|^__pycache__$)')
WRONG_LIMIT, WRONG_WINDOW = 10, 600           # 10 wrong codes in 10 minutes from one address: wait
_lock = threading.Lock()
_wrong: Dict[str, List[float]] = {}
_last_write: Dict[str, float] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.strftime('%Y-%m-%dT%H:%M:%SZ')


def _parse(text: str) -> Optional[datetime]:
    try:
        return datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def folder() -> str:
    path = os.path.join(manager_settings.data_folder(), 'share')
    os.makedirs(path, exist_ok=True)
    return path


def _codes_path() -> str:
    return os.path.join(folder(), 'codes.json')


def load() -> List[Dict]:
    try:
        with open(_codes_path(), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save(codes: List[Dict]) -> None:
    path = _codes_path()
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(codes, f, indent=1)
    os.chmod(path + '.tmp', 0o600)
    os.replace(path + '.tmp', path)


def normal(raw: str) -> str:
    return re.sub(r'[^A-Z0-9]', '', (raw or '').upper())


def fingerprint(raw: str) -> str:
    return hashlib.sha256(('kj6ttn-share|' + normal(raw)).encode()).hexdigest()


def state(c: Dict, now: Optional[datetime] = None) -> str:
    if c.get('stopped'):
        return 'stopped'
    exp = _parse(c.get('expires', ''))
    return 'active' if exp and exp > (now or _now()) else 'expired'


def scope_of(c: Optional[Dict]) -> str:
    """What a code shares: 'all', or 'shelter' (also for codes made before the choice existed)."""
    return 'all' if (c or {}).get('scope') == 'all' else 'shelter'


def allowed(scope: str, part: str, rel: str = '') -> bool:
    """May a code with this scope see this part (and this file inside it)?"""
    if scope == 'all':
        return True
    if part in SHELTER_PARTS:
        return True
    if part == 'library':
        if not rel:
            return True
        top = os.path.normpath(rel).split(os.sep)[0]
        return top in SHELTER_SHELVES
    if part == 'recovery-kit' and rel:
        rel = os.path.normpath(rel)
        return rel == SHELTER_KIT or rel.startswith(SHELTER_KIT + os.sep)
    return False


def make(days: int, who: str, note: str = '', scope: str = 'shelter') -> str:
    """A new code; returns it (the only time it is seen)."""
    days = days if days in DAYS else DAYS[0]
    scope = scope if scope in SCOPES else 'shelter'
    code = ''.join(secrets.choice(ALPHABET) for _ in range(12))
    with _lock:
        codes = [c for c in load() if state(c) == 'active' or
                 (_parse(c.get('made', '')) or _now()) > _now() - timedelta(days=30)]   # forget old ones after 30 days
        if sum(1 for c in codes if state(c) == 'active') >= MAX_ACTIVE:
            raise ValueError('There are already %d codes in use. Stop one first.' % MAX_ACTIVE)
        codes.insert(0, {'id': secrets.token_hex(4), 'hash': fingerprint(code), 'hint': code[-4:],
                         'made': _iso(_now()), 'by': who, 'note': note[:60],
                         'expires': _iso(_now() + timedelta(days=days)), 'stopped': '',
                         'used': '', 'used_from': '', 'uses': 0, 'scope': scope})
        _save(codes)
    return '%s-%s-%s' % (code[:4], code[4:8], code[8:])


def stop(code_id: str, who: str) -> bool:
    with _lock:
        codes = load()
        for c in codes:
            if c.get('id') == code_id and not c.get('stopped'):
                c['stopped'] = '%s by %s' % (_iso(_now()), who)
                _save(codes)
                return True
    return False


def _client() -> str:
    return (request.headers.get('X-Real-IP') or request.remote_addr or '?').strip()


def check(raw: str, ip: str, count_use: bool = True) -> Optional[Dict]:
    """The code's record if it is valid now, else None.  Wrong codes are counted per address."""
    t = time.time()
    with _lock:
        hits = [x for x in _wrong.get(ip, []) if x > t - WRONG_WINDOW]
        _wrong[ip] = hits
        if len(hits) >= WRONG_LIMIT:
            return None
    fp = fingerprint(raw) if normal(raw) else ''
    codes = load()
    for c in codes:
        if fp and secrets.compare_digest(c.get('hash', ''), fp) and state(c) == 'active':
            if count_use and t - _last_write.get(c['id'], 0) > 30:   # write at most every 30 s per code
                with _lock:
                    _last_write[c['id']] = t
                    fresh = load()
                    for f in fresh:
                        if f.get('id') == c['id']:
                            f['used'], f['used_from'], f['uses'] = _iso(_now()), ip, int(f.get('uses') or 0) + 1
                    _save(fresh)
            return c
    with _lock:
        _wrong.setdefault(ip, []).append(t)
    return None


def blocked(ip: str) -> bool:
    t = time.time()
    with _lock:
        return len([x for x in _wrong.get(ip, []) if x > t - WRONG_WINDOW]) >= WRONG_LIMIT


def part_dir(part: str) -> str:
    env, default, _ = PARTS[part]
    return os.environ.get(env) or current_app.config.get(env) or default


def _scan_cache_path() -> str:
    return os.path.join(folder(), 'image-scan.json')


def image_problems(root: str, rel: str, cache: Optional[Dict] = None, scan_now: bool = True) -> Optional[List[str]]:
    """Why an image file may not be handed out ([] = clean), from the cache when the file is unchanged.
    None = not checked yet and scan_now is False."""
    import image_scan
    p = os.path.join(root, rel)
    try:
        st = os.stat(p)
    except OSError:
        return ['missing']
    own = cache is None
    if own:
        try:
            with open(_scan_cache_path(), encoding='utf-8') as f:
                cache = json.load(f)
        except (OSError, ValueError):
            cache = {}
    key = '%s|%d|%d' % (rel, st.st_size, int(st.st_mtime))
    if key in cache:
        return cache[key]
    if not scan_now:
        return None
    cache[key] = image_scan.scan(p)
    if own:
        save_scan_cache(cache)
    return cache[key]


def save_scan_cache(cache: Dict) -> None:
    path = _scan_cache_path()
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(cache, f)
    os.replace(path + '.tmp', path)


def walk(part: str, root: Optional[str] = None) -> Iterator[tuple]:
    """(relative path, size, mtime) of every file to hand out, sorted, hidden files included."""
    root = root or part_dir(part)
    left_out = LEFT_OUT.get(part, ())
    if not os.path.isdir(root):
        return
    for cur, dirs, names in os.walk(root):
        rel_dir = os.path.relpath(cur, root)
        rel_dir = '' if rel_dir == '.' else rel_dir
        dirs[:] = sorted(d for d in dirs if not SKIP_NAMES.search(d)
                         and not os.path.islink(os.path.join(cur, d))
                         and os.path.join(rel_dir, d) not in left_out)
        for n in sorted(names):
            if SKIP_NAMES.search(n):
                continue
            if part == 'speech' and n.startswith('download') and n.endswith('.json'):
                continue                      # the media program's own "please download" notes stay here
            p = os.path.join(cur, n)
            if os.path.islink(p) or '\t' in n or '\n' in n:
                continue
            try:
                st = os.stat(p)
            except OSError:
                continue
            yield os.path.join(rel_dir, n), st.st_size, int(st.st_mtime)


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            flash('Only an admin can share with a new server.', 'error')
            return redirect(url_for('manager'))
        return f(*args, **kwargs)
    return wrapper


def _back():
    return redirect(url_for('manager', tab='system') + '#shareCard')


@share_bp.route('/manager/share/make', methods=['POST'])
@admin_required
def make_code():
    try:
        days = int(request.form.get('days', '1'))
    except ValueError:
        days = 1
    try:
        code = make(days, session.get('username', '?'), (request.form.get('note') or '').strip(),
                    request.form.get('scope', 'shelter'))
    except ValueError as e:
        flash(str(e), 'warning')
        return _back()
    session['share_new_code'] = code          # shown once on the card, then forgotten
    return _back()


@share_bp.route('/manager/share/stop/<code_id>', methods=['POST'])
@admin_required
def stop_code(code_id):
    flash('Code stopped: it no longer works.' if stop(code_id, session.get('username', '?'))
          else 'That code was already stopped.', 'info')
    return _back()


@share_bp.route('/auth/share')
def auth():
    """Asked by nginx before every /share/ file: 204 lets it through, 401 refuses, 429 = too many wrong codes."""
    ip = _client()
    if blocked(ip):
        return ('', 429)
    if not check(request.headers.get('X-Share-Code', ''), ip):
        return ('', 401)
    c = check(request.headers.get('X-Share-Code', ''), ip, count_use=False)
    uri = request.headers.get('X-Original-URI', '')
    from urllib.parse import unquote
    path = unquote(uri.split('?', 1)[0])
    if path.startswith('/share/'):
        part, _, rel = path[len('/share/'):].partition('/')
        rel = os.path.normpath(rel) if rel else ''
        if rel.startswith('..') or part not in PARTS or not allowed(scope_of(c), part, rel):
            return ('', 403)                   # 6 Dec 2026: outside what this code shares
    if uri.startswith('/share/%s/' % IMAGES_PART):
        rel = os.path.normpath(unquote(uri.split('?', 1)[0][len('/share/%s/' % IMAGES_PART):]))
        if rel.startswith('..') or (rel.endswith('.tar') and image_problems(part_dir(IMAGES_PART), rel, scan_now=False) != []):
            return ('', 403)                   # not checked, or not clean: never handed out
    return ('', 204)


def _api_check():
    ip = _client()
    if blocked(ip):
        return None, (jsonify({'error': 'Too many wrong codes from this address. Wait 10 minutes.'}), 429)
    c = check(request.headers.get('X-Share-Code', ''), ip)
    if not c:
        return None, (jsonify({'error': 'Code not valid (wrong, run out or stopped). Ask the station admin for a new one.'}), 401)
    return c, None


@share_bp.route('/share/hello')
def hello():
    c, err = _api_check()
    if err:
        return err
    import rri_batch
    # 8 Nov 2026: this station's serial, so the new server can record which station it was made from (family tree).
    try:
        import hub_client
        serial = hub_client.install_info().get('install_id', '')
    except Exception:
        serial = ''
    # 24 Dec 2026 (one-pass offline build): the version, the time and whether this station has a complete set of
    # install sticks for its version, so the new station's Copy card brings the sticks when the versions match, can
    # offer this station's clock, and can offer an update from here.  Added keys: older stations ignore them.
    try:
        import install_set
        import update_view
        version = update_view.this_version()
        sticks = install_set.sets(part_dir('recovery-kit'), version,
                                  os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', '/app/submissions'),
                                               'manager', 'upkeep', 'status.json'))
    except Exception:
        version, sticks = '', {}
    return jsonify({'station': rri_batch.station_call(), 'place': rri_batch.origin_place(),
                    'expires': c.get('expires'), 'format': 1, 'serial': serial,
                    'version': version, 'now': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                    'install_sets': sticks,
                    'scope': scope_of(c),
                    'parts': {p: {'title': t, 'url': '/share/%s/' % p,
                                  'present': os.path.isdir(part_dir(p)) and allowed(scope_of(c), p)}
                              for p, (_, _, t) in PARTS.items()}})


def _readable_by_web_server(path: str) -> bool:
    """The web server hands the files out as a user of its own, so a file must be readable by everyone."""
    try:
        return bool(os.stat(path).st_mode & 0o004)
    except OSError:
        return False


@share_bp.route('/share/list/<part>')
def file_list(part):
    if part not in PARTS:
        return jsonify({'error': 'unknown part'}), 404
    c, err = _api_check()
    if err:
        return err

    # The folder is looked up now: the list is sent while it is being made, after the request has
    # finished (found on the QTH 21 Oct: the lists came back empty).
    root = part_dir(part)
    scope = scope_of(c)

    @stream_with_context
    def lines():
        yield '# kj6ttn share list 1\t%s\tsize\tmtime\tpath\n' % part
        if not allowed(scope, part):
            yield '# end\t0\n'                 # 6 Dec 2026: not shared with this code
            return
        n = 0
        cache = None
        if part == IMAGES_PART:
            try:
                with open(_scan_cache_path(), encoding='utf-8') as f:
                    cache = json.load(f)
            except (OSError, ValueError):
                cache = {}
        for rel, size, mtime in walk(part, root):
            if not allowed(scope, part, rel):
                continue
            if part == IMAGES_PART and rel.endswith('.tar'):
                yield '# checking %s\n' % rel        # keeps the connection busy while a big file is read
                bad = image_problems(root, rel, cache)
                if bad:
                    yield '# left out %s: %s\n' % (rel, '; '.join(bad[:3]))
                    continue
            elif part == IMAGES_PART and rel == 'SHA256SUMS':
                continue                                # it names left-out files too; each file is checked by size
            if not _readable_by_web_server(os.path.join(root, rel)):
                # 17 Dec 2026: files only their owner may read (the station's own program images and settings in
                # 9-rebuild-this-server, kept that way since the 19 Oct security check) can't be sent: say so here
                # instead of listing them and failing in the middle of the copy.
                yield '# left out %s: kept on the station that made it (only its owner may read it)\n' % rel
                continue
            n += 1
            yield '%d\t%d\t%s\n' % (size, mtime, rel)
        if cache is not None:
            save_scan_cache(cache)
        yield '# end\t%d\n' % n                 # a list without this line was cut off
    return Response(lines(), mimetype='text/plain; charset=utf-8', headers={'X-Accel-Buffering': 'no'})


def render_card() -> Markup:
    is_admin = session.get('role') == 'admin'
    now = _now()
    codes = load() if is_admin else []
    for c in codes:
        c['state'] = state(c, now)
    new_code = session.pop('share_new_code', None) if is_admin else None
    import station_copy
    return Markup(render_template('share/_card.html', is_admin=is_admin, codes=codes[:10], new_code=new_code,
                                  days=DAYS, active=sum(1 for c in codes if c['state'] == 'active'),
                                  host=request.host.split(':')[0], link=station_copy.link_status()))
