#!/usr/bin/env python3
"""Copy from another station: the helper (24 Nov 2026).

Its own small program (the copy-helper container), so a copy that runs for hours survives the Manager restarting.
It takes instructions only as small files the Manager card leaves in <state>/requests/ and reports only by writing
<state>/status.json and catalog.json (station_copy.py says what each file is).

  look    read the other station's lists, group them into items, note what is here already and how much room there is
  copy    copy the ticked items' missing files, each to <name>.from-station.part first and moved into place when its size matches;
          an interrupted copy carries on from what arrived.  It never starts more than the drive has room for
          (keeping the space set aside for messages).
  stop    stop the copy at the end of the current block; what arrived is kept for next time
  forget  drop the other station's address, code and list

It writes only into the five folders it is given (the library, File Browser's files, the Recovery Kit, the programs
inside it, the translator's models), and only files the other station listed, by relative path inside them.
"""

import os
import json
import re
import platform
import shutil
import sys
import threading
import time
import urllib.error
from typing import Dict, List, Optional

import library_shared as shared
import sensors
import station_copy as sc

STATUS_EVERY = 2.0
TEMPS_EVERY = 60.0          # seconds between temperature readings during a copy (25 Dec 2026)


COPY_PART = '.from-station.part'      # what a file is called while it arrives (never the library download's ".part")


def out(msg: str) -> None:
    """A line in the helper's own log (docker logs copy-helper).  17 Dec 2026: it said nothing during a 1.2 TB copy."""
    print('%s %s' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg), flush=True)


def _env(name: str, default: str) -> str:
    return os.environ.get(name) or default


def newer(a: str, b: str) -> bool:
    """Is version a (2026.12.24-test) newer than b?  Numbers compared one by one; the tag after the numbers ignored."""
    def key(v):
        return tuple(int(x) for x in re.findall(r'\d+', v.split('-')[0])[:4])
    try:
        return key(a) > key(b)
    except ValueError:
        return False


class Helper:
    def __init__(self):
        self.p = sc.Paths(_env('COPY_STATE_DIR', '/app/submissions/manager/copy-from'))
        recovery = _env('COPY_DST_RECOVERY', '/dst/recovery-kit')
        self.dst = {
            'library': _env('COPY_DST_LIBRARY', '/dst/library'),
            'filebrowser': _env('COPY_DST_FILEBROWSER', '/dst/filebrowser'),
            'recovery-kit': recovery,
            'docker-images': os.path.join(recovery, sc.IMAGES_PREFIX),
            'speech': _env('COPY_DST_SPEECH', '/app/submissions/manager/media/models'),
        }
        self.library_requests = os.path.join(_env('LIBRARY_STATE_DIR', '/app/submissions/manager/library'), 'requests')
        self.machine = _env('COPY_MACHINE', platform.machine())
        self.stop = threading.Event()
        self.worker: Optional[threading.Thread] = None
        self.status: Dict = {'state': 'idle'}
        self._last_write = 0.0
        self._last_temps = 0.0
        self.sizes: Dict = {}         # (part, file) -> the size it really has on the other station now
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ status

    def say(self, force: bool = False, **fields) -> None:
        with self._lock:
            self.status.update(fields)
            self.status['updated_at'] = sc.now_iso()
            self.status['beat'] = time.time()
            if force or time.time() - self._last_write >= STATUS_EVERY:
                self._last_write = time.time()
                snap = dict(self.status)
                if isinstance(snap.get('failed'), list):
                    snap['failed'] = snap['failed'][:20]
                shared.write_json(self.p.status, snap)

    def have(self, part: str, rel: str) -> Optional[int]:
        try:
            return os.path.getsize(os.path.join(self.dst[part], rel))
        except OSError:
            return None

    def room(self) -> Dict:
        path = self.dst['library'] if os.path.isdir(self.dst['library']) else self.p.dir
        try:
            free = shutil.disk_usage(path).free
        except OSError:
            free = 0
        try:
            import disk_guard
            reserve = disk_guard.reserve_for(path)
        except Exception:
            reserve = shared.message_reserve(path)
        return {'free': free, 'reserve': reserve, 'room': max(0, free - reserve)}

    def temps(self, start: bool = False) -> None:
        """25 Dec 2026: this station's temperatures during a copy (a long one works the drives hard): at the start, the
        highest since, and now.  A look at most once a minute; a computer that shows no temperatures shows none."""
        if not start and time.time() - self._last_temps < TEMPS_EVERY:
            return
        self._last_temps = time.time()
        try:
            got = sensors.read()
        except Exception:  # noqa: BLE001 - never stops a copy
            return
        if not got:
            return
        if start:
            self.status['temps_start'] = {k: v['c'] for k, v in got.items()}
        self.status['temps_now'] = {k: v['c'] for k, v in got.items()}
        self.status['temps_peak'] = sensors.peak(dict(self.status.get('temps_peak') or {}), got)

    # ------------------------------------------------------------------ requests

    def take_requests(self) -> List[Dict]:
        try:
            names = sorted(n for n in os.listdir(self.p.requests) if n.endswith('.json'))
        except OSError:
            return []
        out = []
        for n in names:
            path = os.path.join(self.p.requests, n)
            body = shared.read_json(path, None)
            try:
                os.remove(path)
            except OSError:
                pass
            if isinstance(body, dict) and body.get('action'):
                out.append(body)
        return out

    def busy(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def handle(self, req: Dict) -> None:
        action = req.get('action')
        if action == 'stop':
            self.stop.set()
        elif action == 'forget':
            if self.busy():
                self.stop.set()
                self.worker.join(timeout=30)
            sc.forget_secret(self.p)
            for f in (self.p.catalog,):
                try:
                    os.remove(f)
                except OSError:
                    pass
            self.status = {'state': 'idle'}
            self.say(force=True)
        elif action in ('look', 'copy', 'update') and not self.busy():
            self.stop.clear()
            target = {'look': self.look, 'copy': self.copy, 'update': self.fetch_update}[action]
            self.worker = threading.Thread(target=target, args=(req,), daemon=True)
            self.worker.start()

    # ------------------------------------------------------------------ look

    def look(self, req: Dict) -> None:
        secret = sc.read_secret(self.p)
        by = req.get('by', '')
        self.status = {'state': 'looking', 'step': 'asking the other station', 'by': by, 'started_at': sc.now_iso()}
        self.say(force=True)
        try:
            base = sc.check_address(secret.get('address', ''))
            st = sc.Station(base, secret.get('code', ''))
            hi = st.hello()
            listings = {}
            for part in sc.PARTS:
                if not (hi.get('parts') or {}).get(part, {}).get('present', True):
                    continue
                self.say(force=True, step='reading the list of %s' % {
                    'library': 'library books', 'filebrowser': "File Browser's files",
                    'recovery-kit': 'the Recovery Kit', 'docker-images': 'programs (it checks each one first; '
                    'this can take a few minutes)', 'speech': 'translator voices'}[part])
                files = st.listing(part)
                if part == 'docker-images':
                    files = sc.for_processor(files, self.machine)
                listings[part] = files
            items = sc.group(listings, self.have)
            # 17 Dec 2026: a book this station already has in a newer edition is not offered (14 Dec, go box: the copy
            # brought Crash Course 2026-05 although 2026-11 was here, 23 GB for nothing)
            newest = self.newer_editions()
            for it in items:
                if it['part'] == 'library' and it.get('kind') == 'book' and it['to_copy']:
                    when = self.newer_here(it['files'][0][0], newest)
                    if when:
                        it.update(to_copy=0, files_to_copy=0, newer_here=when)
            # 24 Dec 2026: bring the install sticks when both stations run the same version (see station_copy.mark_own)
            try:
                import install_set
                this_v = self.this_version()
                sc.mark_own(items, str(hi.get('version') or '')[:40], hi.get('install_sets') or {}, this_v,
                            install_set.sets(self.dst['recovery-kit'], this_v,
                                             os.path.join(os.path.dirname(self.p.dir), 'upkeep', 'status.json')))
            except Exception as e:  # noqa: BLE001 - never stops a Look
                out('install sticks: could not compare versions (%s)' % e)
            room = self.room()
            cat = {'station': str(hi.get('station') or '?')[:60], 'version': str(hi.get('version') or '')[:40],
                   'clock': str(hi.get('now') or '')[:20], 'clock_seen_at': sc.now_iso(), 'place': str(hi.get('place') or '')[:80],
                   'expires': hi.get('expires'), 'serial': str(hi.get('serial') or '')[:40], 'address': base,
                   'looked_at': sc.now_iso(), 'machine': self.machine, 'items': items, 'left_out': st.left_out,
                   'picks': sc.default_picks(items, room['room']), **room}
            shared.write_json(self.p.catalog, cat)
            total = sum(i['to_copy'] for i in items)
            sc.log_line(self.p, event='looked', station=cat['station'], address=base, by=by, offered=total)
            out('looked at %s (%s) by %s: %s not here yet%s' % (cat['station'], base, by or '?', shared.human_size(total),
                ('; %d file(s) kept on that station' % len(st.left_out)) if st.left_out else ''))
            self.status = {'state': 'ready', 'by': by}
            self.say(force=True)
        except Exception as e:  # noqa: BLE001 - every failure becomes one plain line on the card
            self.status = {'state': 'error', 'error': sc.plain_error(e), 'by': by, 'when': 'look'}
            self.say(force=True)
            out('look failed: %s' % sc.plain_error(e))

    @staticmethod
    def this_version() -> str:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'VERSION'), encoding='utf-8') as f:
                return f.read().strip()[:40]
        except OSError:
            return ''

    # ------------------------------------------------------------------ update from the other station

    UPDATE_FILE = os.path.join('9-rebuild-this-server', 'Install_a_new_server', 'server-files.tar.gz')

    def fetch_update(self, req: Dict) -> None:
        """24 Dec 2026 (one-pass offline build): fetch the other station's signed release file and its programs for
        this processor into update/from-station/, then ask this station's update helper to install them (it checks
        the signature with this station's own keys and that the programs were made from those very files).  No hub
        and no internet: the same cable and code as a copy."""
        by = req.get('by', '')
        upd = os.path.join(os.path.dirname(self.p.dir), 'update')
        dst = os.path.join(upd, 'from-station')
        state = os.path.join(upd, 'from-station.json')

        def note(**f):
            d = {'at': sc.now_iso(), 'by': by}
            d.update(f)
            shared.write_json(state, d)

        try:
            secret = sc.read_secret(self.p)
            if not secret.get('code'):
                raise sc.Problem('press Look on the Copy card first, with a code from the other station')
            base = sc.check_address(secret.get('address', ''))
            st = sc.Station(base, secret['code'])
            hi = st.hello()
            want = str(hi.get('version') or '')[:40]
            if not want or not newer(want, self.this_version()):
                raise sc.Problem('the other station runs %s, not newer than this one (%s)' % (want or 'an older program',
                                                                                          self.this_version()))
            # 24 Dec 2026 review: the release file is signed, the programs are not (each station makes its own), so they
            # are taken only from a station whose admin gave an "Everything" code: one of our own stations.
            if hi.get('scope') != 'all':
                raise sc.Problem('an update needs an "Everything" code from the other station (its Share card: '
                                 'Everything, for your own stations), because its programs come from it as they are')
            note(state='fetching', version=want, station=str(hi.get('station') or '')[:60], done=0, total=0)
            files = st.listing('recovery-kit')
            if self.UPDATE_FILE not in files:
                raise sc.Problem('the other station has no release file for %s (its Install sticks card makes it)' % want)
            images = sc.for_processor(st.listing('docker-images'), self.machine)
            images = {r: v for r, v in images.items()
                      if r.endswith('.tar') or os.path.basename(r) in ('BUILT.txt', 'SHA256SUMS')}
            if not any(r.endswith('.tar') for r in images):
                raise sc.Problem('the other station has no programs for this kind of computer')
            if os.path.islink(upd) or os.path.islink(dst):
                raise sc.Problem('the update folder is a link: refused')
            # a second press for the same version carries on from what arrived; another version starts clean
            mark = os.path.join(dst, 'FOR-VERSION')
            try:
                with open(mark, encoding='utf-8') as fh:
                    same = fh.read().strip() == want
            except OSError:
                same = False
            if not same:
                shutil.rmtree(dst, ignore_errors=True)
            os.makedirs(os.path.join(dst, 'images'), mode=0o755, exist_ok=True)
            with open(mark, 'w', encoding='utf-8') as fh:
                fh.write(want + '\n')
            todo = [('recovery-kit', self.UPDATE_FILE, files[self.UPDATE_FILE], 'server-files.tar.gz')]
            todo += [('docker-images', r, v, os.path.join('images', os.path.basename(r))) for r, v in sorted(images.items())]
            total = sum(v[0] for _, _, v, _ in todo)
            self.status = {'state': 'update', 'by': by, 'done': 0, 'total': total, 'changed_at': time.time(),
                           'station': str(hi.get('station') or ''), 'version': want}
            self.say(force=True)
            for part, rel, (size, mtime), local in todo:
                self.dst['_update'] = os.path.dirname(os.path.join(dst, local))
                here = os.path.join(dst, local)
                if os.path.isfile(here) and not os.path.islink(here) and os.path.getsize(here) == size:
                    self.status['done'] += size          # arrived on an earlier press
                    continue
                note(state='fetching', version=want, station=self.status['station'], done=self.status['done'],
                     total=total, current=os.path.basename(local))
                if not self.fetch(st, part, rel, size, mtime, local_root=self.dst['_update'],
                                  local_rel=os.path.basename(local)):
                    raise sc.Problem('%s did not arrive (press Update from another station again; it carries on)'
                                     % os.path.basename(local))
            # each program as the other station listed it in its own SHA256SUMS (nothing changed on the way)
            sums = {}
            try:
                with open(os.path.join(dst, 'images', 'SHA256SUMS'), encoding='utf-8') as fh:
                    for line in fh:
                        h, _, n = line.strip().partition('  ')
                        if n:
                            sums[os.path.basename(n.lstrip('*'))] = h.lower()
            except OSError:
                raise sc.Problem("the other station's programs came without their list of fingerprints (SHA256SUMS)")
            for name in sorted(os.listdir(os.path.join(dst, 'images'))):
                if name.endswith('.tar'):
                    import hashlib
                    h = hashlib.sha256()
                    with open(os.path.join(dst, 'images', name), 'rb') as fh:
                        for block in iter(lambda: fh.read(1 << 20), b''):
                            h.update(block)
                    if sums.get(name) != h.hexdigest():
                        raise sc.Problem('%s does not match the other station\'s fingerprint for it' % name)
            # the request the update helper (this station's own user) takes, as with Install now
            reqs = os.path.join(upd, 'requests')
            os.makedirs(reqs, exist_ok=True)
            path = os.path.join(reqs, '%d-station.json' % int(time.time() * 1000))
            with open(path + '.new', 'w', encoding='utf-8') as fh:
                json.dump({'action': 'install', 'source': 'station', 'version': want, 'by': by,
                           'from': self.status['station']}, fh)
            os.replace(path + '.new', path)
            note(state='installing', version=want, station=self.status['station'], done=total, total=total)
            out('update from %s: fetched %s (%s); the update helper installs it' % (base, want, shared.human_size(total)))
            self.status = {'state': 'idle'}
        except Exception as e:  # noqa: BLE001 - one plain line on the Updates card
            note(state='error', error=sc.plain_error(e) if not isinstance(e, sc.Problem) else str(e))
            out('update fetch failed: %s' % e)
            self.status = {'state': 'idle'}
        self.say(force=True)

    # ------------------------------------------------------------------ copy

    def copy(self, req: Dict) -> None:
        by = req.get('by', '')
        cat = shared.read_json(self.p.catalog, {}) or {}
        secret = sc.read_secret(self.p)
        items = cat.get('items') or []
        ids = [str(i) for i in req.get('ids') or []]
        newest = self.newer_editions()
        todo = [(part, rel, size, mtime) for part, rel, size, mtime in sc.chosen_files(items, ids)
                if part in self.dst and self.have(part, rel) != size
                and not (part == 'library' and self.newer_here(rel, newest))]
        # 17 Dec 2026: a book this station's own library download has on its list (waiting or downloading) is left
        # alone: two programs writing one book damaged it on 14 Dec.  The card says which and what to do.
        downloading = self.library_downloads()
        held = [t for t in todo if t[0] == 'library' and t[1] in downloading]
        todo = [t for t in todo if t not in held]
        total = sum(t[2] for t in todo)
        room = self.room()
        self.status = {'state': 'copying', 'by': by, 'ids': ids, 'station': cat.get('station', ''),
                       'total': total, 'done': 0, 'files_total': len(todo), 'files_done': 0, 'current': '',
                       'started_at': sc.now_iso(), 'changed_at': time.time(), 'failed': [],
                       'held': [t[1] for t in held]}
        if not secret.get('code') or not items:
            self.status = {'state': 'error', 'error': 'press Look again first (with a code from the other station)',
                           'when': 'copy'}
            self.say(force=True)
            return
        if total > room['room']:
            self.status = {'state': 'error', 'when': 'copy', 'error': 'not enough room: %s chosen, %s free after '
                           'keeping %s for messages. Untick some and try again.' % (
                               shared.human_size(total), shared.human_size(room['room']),
                               shared.human_size(room['reserve']))}
            self.say(force=True)
            return
        self.sizes = {}
        self.temps(start=True)
        self.say(force=True)
        sc.log_line(self.p, event='copy started', station=cat.get('station', ''), by=by, total=total, files=len(todo))
        out('copy started from %s by %s: %d file(s), %s%s' % (cat.get('station', '?'), by or '?', len(todo),
            shared.human_size(total), ('; left alone (being downloaded here): %s' % ', '.join(t[1] for t in held))
                                      if held else ''))
        st = sc.Station(cat.get('address') or secret.get('address', ''), secret.get('code', ''))
        shelves_done = set()
        ended = 'done'
        try:
            for part, rel, size, mtime in todo:
                if self.stop.is_set():
                    ended = 'stopped'
                    break
                self.say(current=rel if part != 'docker-images' else os.path.basename(rel))
                t0 = time.time()
                if self.fetch(st, part, rel, size, mtime):
                    self.status['files_done'] += 1
                    out('arrived %s/%s (%s, %ds)' % (part, rel, shared.human_size(size), time.time() - t0))
                    if part == 'library' and os.sep in rel:
                        shelves_done.add(rel.split(os.sep, 1)[0])
                elif self.stop.is_set():
                    ended = 'stopped'
                    break
                else:
                    self.status['failed'].append(rel)
                    out('did NOT arrive %s/%s (%s)' % (part, rel, self.status.get('retry') or 'refused by the other station'))
        except urllib.error.HTTPError as e:
            ended = 'error'
            self.status['error'] = ('the other station stopped the copy: %s Get a new code, press Look again, then '
                                    'Copy; it carries on from what arrived.' % sc.plain_error(e))
        self.restart_shelves(shelves_done, by)
        missing = [t for t in todo if self.have(t[0], t[1]) != self.sizes.get((t[0], t[1]), t[2])]
        self._last_temps = 0.0
        self.temps()
        if held:
            sc.log_line(self.p, event='copy left alone', detail='being downloaded on this station: %s' %
                        ', '.join(t[1] for t in held))
        if ended == 'done' and not missing and not held:
            sc.forget_secret(self.p)                      # the code is not needed any more
        self.status.update(state={'done': 'done' if not missing and not held else 'partly', 'stopped': 'stopped',
                                  'error': 'error'}[ended], missing=len(missing), current='',
                           missing_files=[t[1] for t in missing][:50], finished_at=sc.now_iso())
        self.say(force=True)
        sc.log_line(self.p, event='copy %s' % self.status['state'], station=cat.get('station', ''), by=by,
                    done=self.status['done'], total=total, missing=len(missing),
                    not_arrived=[t[1] for t in missing][:20], held=[t[1] for t in held][:20],
                    temps_start=self.status.get('temps_start'), temps_peak=self.status.get('temps_peak'),
                    temps_end=self.status.get('temps_now'))
        out('copy %s: %s of %s; %d file(s) did not arrive%s' % (
            self.status['state'], shared.human_size(self.status['done']), shared.human_size(total), len(missing),
            (': ' + ', '.join(t[1] for t in missing[:20])) if missing else ''))
        # what is here now
        try:
            cat['items'] = sc.group({part: {f[0]: (self.sizes.get((part, f[0]), f[1]), f[2]) for i in items if i['part'] == part
                                            for f in i['files']} for part in sc.PARTS}, self.have)
            cat.update(self.room())
            shared.write_json(self.p.catalog, cat)
        except Exception:
            pass

    def newer_editions(self) -> Dict[str, str]:
        """Title (stem) -> newest release date of every book on this station's shelves."""
        out: Dict[str, str] = {}
        root = self.dst['library']
        for cur, _, names in os.walk(root) if os.path.isdir(root) else ():
            for n in names:
                info = shared.parse_zim_name(n) if n.endswith('.zim') else None
                if info and info['date'] > out.get(info['stem'], ''):
                    out[info['stem']] = info['date']
        return out

    @staticmethod
    def newer_here(rel: str, newest: Dict[str, str]) -> str:
        """The date of a newer edition of this book that this station already has, or ''."""
        info = shared.parse_zim_name(os.path.basename(rel)) if rel.endswith('.zim') else None
        if info and newest.get(info['stem'], '') > info['date']:
            return newest[info['stem']]
        return ''

    def library_downloads(self) -> set:
        """The books (shelf/file) on this station's library download list, waiting or downloading."""
        q = shared.read_json(os.path.join(os.path.dirname(self.library_requests), 'queue.json'), {}) or {}
        out = set()
        for i in q.get('items') or []:
            if isinstance(i, dict) and i.get('filename'):
                out.add(os.path.join(str(i.get('folder') or ''), str(i['filename'])).lstrip(os.sep))
        return out

    @staticmethod
    def size_now(r, start: int) -> Optional[int]:
        """The whole file's size as the other station's answer gives it, or None when it doesn't say."""
        try:
            if r.status == 206:
                return int((r.headers.get('Content-Range') or '').rsplit('/', 1)[1])
            return int(r.headers['Content-Length'])
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            return None

    def fetch(self, st: sc.Station, part: str, rel: str, size: int, mtime: int, local_root: str = '',
              local_rel: str = '') -> bool:
        root = os.path.realpath(local_root or self.dst[part])
        target = os.path.realpath(os.path.join(root, local_rel or rel))
        if not target.startswith(root + os.sep):
            return False                                  # never outside its folder
        os.makedirs(os.path.dirname(target), mode=0o755, exist_ok=True)
        # 17 Dec 2026: its own name.  "<book>.part" is the library download's; sharing it let both write one file
        # (14 Dec, go box: Gutenberg 22.9 GB too big, its shelf kept restarting).
        part_file = target + COPY_PART
        have = os.path.getsize(part_file) if os.path.exists(part_file) else 0
        if have > size:
            os.remove(part_file)
            have = 0
        self.status['done'] += have
        err = None
        for attempt in range(6):
            try:
                if have < size or size == 0:
                    with st.open('/share/%s/%s' % (part, rel), start=have, timeout=60) as r:
                        # 25 Dec 2026: the file may have changed on the other station since Look (a log, an index, a newer
                        # download).  Its size now is the right one; what arrived of the old one is thrown away.
                        real = self.size_now(r, have)
                        if real is not None and real != size:
                            grew = real - size
                            if grew > 0 and grew > self.room()['room'] - max(0, self.status.get('total', 0) - self.status['done']):
                                self.say(force=True, retry='%s has grown on the other station and does not fit here' % os.path.basename(rel))
                                return False
                            self.status['total'] = max(0, self.status.get('total', 0) + grew)
                            size = real
                            self.sizes[(part, rel)] = real
                            out('%s/%s changed on the other station since Look: now %s' % (part, rel, shared.human_size(real)))
                            if have:
                                self.status['done'] -= have
                                have = 0
                                os.remove(part_file)
                                raise IOError('it changed on the other station; starting it again')
                        if have and r.status != 206:
                            self.status['done'] -= have
                            have = 0
                        with open(part_file, 'ab' if have else 'wb') as f:
                            while True:
                                if self.stop.is_set():
                                    return False
                                block = r.read(sc.CHUNK)
                                if not block:
                                    break
                                f.write(block)
                                have += len(block)
                                self.status['done'] += len(block)
                                self.status['changed_at'] = time.time()
                                self.temps()
                                self.say()
                if have != size:
                    raise IOError('got %d of %d bytes' % (have, size))
                os.chmod(part_file, 0o644)
                os.replace(part_file, target)
                os.utime(target, (mtime, mtime))
                return True
            except urllib.error.HTTPError as e:
                if e.code in (401, 429):
                    raise
                if e.code in (403, 404):
                    return False
                if e.code == 416 and have:       # shorter there now than what arrived of the old one: start it again
                    self.status['done'] -= have
                    have = 0
                    os.remove(part_file)
                    continue
                err = e
            except (urllib.error.URLError, OSError, ConnectionError) as e:
                err = e
            if os.path.exists(part_file):
                now = os.path.getsize(part_file)
                self.status['done'] += now - have
                have = now
            self.say(force=True, retry='trying %s again (%s)' % (os.path.basename(rel), str(err)[:60]))
            out('trying %s/%s again: %s' % (part, rel, str(err)[:120]))
            if self.stop.wait(min(60, 5 * (attempt + 1))):
                return False
        return False

    def restart_shelves(self, folders, by: str) -> None:
        """Ask the library helper to restart each shelf that got new books, so they are on show."""
        names = {s.get('folder'): s.get('container') for s in sc.shelves()}
        for folder in sorted(folders):
            container = names.get(folder)
            if not container:
                continue
            try:
                files = shared.Files(os.path.dirname(self.library_requests))
                shared.write_request(files, 'restart', by=by or 'copy from another station', container=container)
            except OSError:
                pass

    # ------------------------------------------------------------------ main loop

    def run(self) -> None:
        self.p.ensure()
        old = shared.read_json(self.p.status, {}) or {}
        if old.get('state') in ('looking', 'copying'):     # the helper restarted mid-way: say so, keep the rest
            old.update(state='stopped', note='the helper restarted; press Copy to carry on')
        self.status = old or {'state': 'idle'}
        self.say(force=True)
        while True:
            for req in self.take_requests():
                try:
                    self.handle(req)
                except Exception as e:  # noqa: BLE001
                    print('copy helper: could not carry out %s: %s' % (req.get('action'), e), file=sys.stderr)
            self.say(force=not self.busy())
            time.sleep(1)


if __name__ == '__main__':
    Helper().run()
