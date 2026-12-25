"""Make a PC or Pi install stick from the Manager (7 Dec 2026).

A field build with no internet: the new server comes from a stick.  The QTH makes the stick's files once
(setup/make-device-folders.sh puts them in the Recovery Kit, 9-rebuild-this-server/Install_on_each_device/
PC or laptop (Intel or AMD)/2 - Add contents to USB drive/KJ6TTN-PC-INSTALL), and the Recovery Kit goes
with every go box.  Here an admin plugs a spare stick into the server and presses one button: this copies
that folder onto it and checks every file against the stick's own fingerprint lists.

Rules:
  * only a spare stick: never a message stick (approved), a backup drive or a boot stick;
  * FAT32 can't hold a file over 4 GB: such a stick is refused with what to do;
  * room for everything first, or nothing is written;
  * the stick is named KJ6TTN first (the steps on the stick use that name);
  * a little per pass (CHUNK), so the hand-off keeps working while a big copy runs;
  * pulled out part way: what is on it stays; Start again carries on where it stopped;
  * written files are dropped from memory, so the check reads them back from the stick itself.
"""
import hashlib
import os
import time
from typing import Dict, List, Optional

TOP = 'KJ6TTN-PC-INSTALL'
# 7 Dec 2026: the Pi install stick too.  kind -> (folder under Install_on_each_device, top folder on the stick)
KINDS = {'pc': ('PC or laptop (Intel or AMD)/2 - Add contents to USB drive', 'KJ6TTN-PC-INSTALL'),
         'pi': ('Raspberry Pi 5/3 - Add contents to USB drive', 'KJ6TTN-PI-INSTALL')}
LABEL = 'KJ6TTN'
CHUNK = int(os.getenv('INSTALL_STICK_CHUNK', str(256 * 1024 * 1024)))   # bytes per pass
SUMS = ('SHA256SUMS', 'SHA256SUMS.top')
FAT_MAX = 4 * 1024 ** 3 - 1


def utc_now() -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def fs_type(mount: str, mountinfo: str = '/proc/self/mountinfo') -> str:
    try:
        with open(mountinfo, encoding='utf-8') as f:
            for line in f:
                left, _, right = line.partition(' - ')
                parts = left.split()
                if len(parts) > 4 and parts[4].replace('\\040', ' ') == mount and right:
                    return right.split()[0]
    except OSError:
        pass
    return ''


def _drop(fd: int) -> None:
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    except (AttributeError, OSError):
        pass


class InstallStick:
    def __init__(self, devices_root: str, mountinfo: str = '/proc/self/mountinfo'):
        self.root = devices_root                 # the Recovery Kit's Install_on_each_device
        self.kind = 'pc'
        self.mountinfo = mountinfo
        self.job: Optional[Dict] = None
        self.last: Dict = {}                 # the last finished job, for the Manager

    # --- what there is to copy ----------------------------------------------------------------

    @property
    def top(self) -> str:
        return KINDS[self.kind][1]

    @property
    def src(self) -> str:
        return os.path.join(self.root, KINDS[self.kind][0], self.top)

    def use(self, kind: str) -> None:
        if kind in KINDS:
            self.kind = kind

    def files(self) -> List[Dict]:
        out = []
        for d, dirs, names in os.walk(self.src):
            dirs.sort()
            for n in sorted(names):
                if n.endswith('.part') or n.startswith('.'):
                    continue
                p = os.path.join(d, n)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out.append({'rel': os.path.relpath(p, self.src), 'size': st.st_size, 'mtime': int(st.st_mtime)})
        return out

    def source(self) -> Dict:
        if not os.path.isfile(os.path.join(self.src, 'install.sh')) or not os.path.isfile(os.path.join(self.src, 'SHA256SUMS')):
            return {'ok': False, 'detail': 'This server has no %s install files yet.' % ('Pi' if self.kind == 'pi' else 'PC')}
        fl = self.files()
        made = ''
        try:
            made = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(os.stat(os.path.join(self.src, 'SHA256SUMS')).st_mtime))
        except OSError:
            pass
        kind = ''
        try:
            with open(os.path.join(self.src, 'STICK-KIND'), encoding='utf-8') as f:
                kind = f.read().strip()[:80]
        except OSError:
            pass
        return {'ok': True, 'bytes': sum(f['size'] for f in fl), 'files': len(fl), 'made': made, 'kind': kind,
                'windows': os.path.isdir(os.path.join(self.src, 'windows')), 'fingerprint': self.fingerprint()}

    def fingerprint(self) -> str:
        """7 Dec 2026: the same short fingerprint install.sh shows (sha256 of SHA256SUMS then SHA256SUMS.top, first
        16 characters, in fours), for a sealed kit's printed card."""
        h = hashlib.sha256()
        for name in SUMS:
            try:
                with open(os.path.join(self.src, name), 'rb') as f:
                    h.update(f.read())
            except OSError:
                pass
        x = h.hexdigest()[:16].upper()
        return '-'.join(x[i:i + 4] for i in range(0, 16, 4))

    # --- starting --------------------------------------------------------------------------

    def start(self, stick: Optional[Dict], by: str = '', kind: str = 'pc') -> str:
        """Returns a problem in plain words, or '' when the copy has started."""
        if self.job:
            return 'a stick is being made already; wait for it to finish'
        if kind not in KINDS:
            return 'not a kind of install stick'
        self.use(kind)
        if stick is None:
            return 'that stick is not plugged in'
        if stick.get('backup'):
            return 'that is a backup drive: use a spare stick'
        if stick.get('boot'):
            return 'that is a boot stick: use a spare stick'
        if stick.get('approved') or stick.get('foreign'):
            return 'that stick is used for messages: use a spare stick'
        if not stick.get('writable'):
            return 'that stick is locked (read-only): use another, or unlock it'
        src = self.source()
        if not src['ok']:
            return src['detail']
        fl = self.files()
        fs = fs_type(stick['mount'], self.mountinfo)
        if fs == 'vfat' and any(f['size'] > FAT_MAX for f in fl):
            return ('that stick is FAT32, which cannot hold files over 4 GB: format it as exFAT '
                    '(on Windows: right-click it, Format, exFAT), then plug it in again')
        dest = os.path.join(stick['mount'], self.top)
        need = sum(f['size'] for f in fl if not self._same(dest, f))
        room = need + max(1024 ** 2, stick.get('total', 0) // 100)
        if stick.get('free', 0) < room:
            return 'not enough room: it needs %.1f GB free, the stick has %.1f GB' % (room / 1e9, stick.get('free', 0) / 1e9)
        self.job = {'uuid': stick['uuid'], 'by': by, 'kind': kind, 'started': utc_now(), 'phase': 'naming', 'files': fl,
                    'i': 0, 'off': 0, 'copied': 0, 'need': need, 'total': sum(f['size'] for f in fl),
                    'checked': 0, 'check': [], 'ci': 0, 'hash': None, 'bad': [], 'fs': fs}
        return ''

    def stop(self) -> None:
        if self.job:
            self._finish(False, 'stopped by an admin; what is on the stick stays, and Start carries on from there')

    @staticmethod
    def _same(dest: str, f: Dict) -> bool:
        try:
            st = os.stat(os.path.join(dest, f['rel']))
        except OSError:
            return False
        return st.st_size == f['size'] and int(st.st_mtime) == f['mtime']

    def _finish(self, ok: bool, detail: str) -> None:
        j = self.job or {}
        self.last = {'uuid': j.get('uuid', ''), 'kind': j.get('kind', 'pc'), 'ok': ok, 'detail': detail, 'at': utc_now(), 'by': j.get('by', ''),
                     'bytes': j.get('total', 0), 'bad': list(j.get('bad') or [])[:5]}
        self.job = None

    # --- one pass --------------------------------------------------------------------------

    def step(self, sticks: List[Dict], naming, still_open) -> None:
        j = self.job
        if not j:
            return
        stick = next((s for s in sticks if s['uuid'] == j['uuid']), None)
        if j['phase'] == 'naming':
            if j['uuid'] in naming:
                return                                   # the host is giving it its name: it closes and opens again
            if stick is None:
                return self._finish(False, 'the stick was pulled out; plug it in and press Start again')
            j['phase'] = 'copy'
        if stick is None or not still_open(stick):
            return self._finish(False, 'the stick was pulled out part way; plug it in and press Start again '
                                       '(it carries on where it stopped)')
        self.use(j.get('kind', 'pc'))
        dest = os.path.join(stick['mount'], self.top)
        try:
            if j['phase'] == 'copy':
                self._copy(dest, stick, still_open)
            if j and j['phase'] == 'check':
                self._check(dest)
        except OSError as e:
            self._finish(False, 'the stick could not be written (%s); try another stick' % (e.strerror or e))

    def _copy(self, dest: str, stick: Dict, still_open) -> None:
        j = self.job
        budget = CHUNK
        while j['i'] < len(j['files']) and budget > 0:
            f = j['files'][j['i']]
            out = os.path.join(dest, f['rel'])
            if j['off'] == 0 and self._same(dest, f):
                j['i'] += 1
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            part = out + '.part'
            with open(os.path.join(self.src, f['rel']), 'rb') as r, open(part, 'r+b' if j['off'] else 'wb') as w:
                r.seek(j['off'])
                w.seek(j['off'])
                w.truncate()
                while budget > 0:
                    data = r.read(min(8 * 1024 ** 2, budget))
                    if not data:
                        break
                    w.write(data)
                    j['off'] += len(data)
                    j['copied'] += len(data)
                    budget -= len(data)
                w.flush()
                os.fsync(w.fileno())
                _drop(w.fileno())
                _drop(r.fileno())
            if not still_open(stick, os.path.dirname(part)):
                raise OSError(0, 'the stick closed while writing')
            if j['off'] >= f['size']:
                if j['off'] != f['size']:
                    raise OSError(0, '%s changed while it was copied' % f['rel'])
                os.replace(part, out)
                os.utime(out, (f['mtime'], f['mtime']))
                j['i'] += 1
                j['off'] = 0
        if j['i'] >= len(j['files']):
            j['phase'] = 'check'
            j['check'] = self._sum_list(dest)
            sizes = {f['rel']: f['size'] for f in j['files']}
            j['check_total'] = sum(sizes.get(rel, 0) for _, rel in j['check'])
            if not j['check']:
                self._finish(False, 'the copy has no fingerprint lists to check against; make the PC install '
                                    'files again on the QTH')

    @staticmethod
    def _sum_list(dest: str) -> List[List[str]]:
        rows = []
        for name in SUMS:
            try:
                with open(os.path.join(dest, name), encoding='utf-8') as f:
                    for line in f:
                        want, _, rel = line.rstrip('\n').partition('  ')
                        rel = rel.lstrip('*')
                        rel = rel[2:] if rel.startswith('./') else rel
                        if len(want) == 64 and rel and '..' not in rel.split('/'):
                            rows.append([want.lower(), rel])
            except OSError:
                continue
        return rows

    def _check(self, dest: str) -> None:
        j = self.job
        budget = CHUNK
        while j['ci'] < len(j['check']) and budget > 0:
            want, rel = j['check'][j['ci']]
            path = os.path.join(dest, rel)
            if j['hash'] is None:
                j['hash'] = [hashlib.sha256(), 0]
            h, off = j['hash']
            try:
                with open(path, 'rb') as r:
                    r.seek(off)
                    while budget > 0:
                        data = r.read(min(8 * 1024 ** 2, budget))
                        if not data:
                            break
                        h.update(data)
                        off += len(data)
                        j['checked'] += len(data)
                        budget -= len(data)
                    _drop(r.fileno())
                    done = not r.read(1)
            except OSError:
                j['bad'].append(rel)
                j['hash'] = None
                j['ci'] += 1
                continue
            if done:
                if h.hexdigest() != want:
                    j['bad'].append(rel)
                j['hash'] = None
                j['ci'] += 1
            else:
                j['hash'] = [h, off]
        if j['ci'] >= len(j['check']):
            if j['bad']:
                self._finish(False, '%d file%s did not read back right: this stick may be failing; use another' % (
                    len(j['bad']), '' if len(j['bad']) == 1 else 's'))
            else:
                self._finish(True, 'every file was read back from the stick and matches')

    # --- for the Manager -------------------------------------------------------------------

    def status(self) -> Dict:
        keep = self.kind
        out = {'sources': {}, 'last': self.last}
        for k in KINDS:
            self.use(k)
            out['sources'][k] = self.source()
        self.use(keep)
        out['source'] = out['sources']['pc']         # the first version's name, for an older Manager
        j = self.job
        if j:
            out['job'] = {k: j[k] for k in ('uuid', 'by', 'kind', 'started', 'phase', 'copied', 'need', 'total', 'checked')}
            out['job']['file'] = j['files'][j['i']]['rel'] if j['phase'] == 'copy' and j['i'] < len(j['files']) else ''
            out['job']['check_total'] = j.get('check_total', 0)
        return out
