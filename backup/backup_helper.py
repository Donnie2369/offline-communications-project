"""System backup helper (2026-10-15).

Makes a "system backup" when an admin presses the button on the Manager's
General tab: one .tar.gz with everything needed to rebuild this server on a
fresh computer, except the big data files (library ZIMs, File Browser's files,
the Recovery Kit).  Those are listed by name instead, so they can be copied
back from the data backup drive or downloaded again.

What goes in (see backup-plan.md and restore-inventory-findings.md):
  * the whole Docker folder (compose files, .env files, code, nginx config,
    certificates, every saved record, Pat, Grav, File Browser's settings,
    netwatch, Manager settings, UniFi backup files added by hand);
  * from Ubuntu itself: WeeWX (settings, weather database, web pages), Samba's
    settings, Tailscale's state, SSH settings and keys, Docker's daemon.json,
    the package sources, network and disk settings, time zone, cron jobs and
    the scripts in the home folder;
  * how every container is run (including ones started by hand), the exact
    image versions, and Docker's volumes;
  * lists of the big files and of the installed Ubuntu packages;
  * RESTORE.txt and restore.sh.

The helper only reads the server (every host folder is mounted read only) and
writes into its own folder: <manager data>/backup/.  It keeps the last KEEP
backups it made and removes older ones it made; nothing else is ever removed.

There is no passphrase on the file (the owner's choice, 2026-10-15): it holds
passwords and certificates, so it is offered to admins only and must be kept
somewhere only he can reach.
"""
import gzip
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import socket
import sqlite3
import sys
import tarfile
import tempfile
import time
import threading
import traceback
from typing import Dict, List, Optional, Tuple

import data_copy

STATE_DIR = os.getenv('BACKUP_STATE_DIR', '/app/submissions/manager/backup')
HOME = os.getenv('BACKUP_HOST_HOME', '/host/home')                 # /home/kj6ttn, read only
AUX_REL = os.getenv('BACKUP_AUX_REL', 'docker/auxcomm')             # the Docker folder inside it
HOST = os.getenv('BACKUP_HOST_ROOT', '/host')                       # other host folders, read only
DOCKER_SOCK = os.getenv('BACKUP_DOCKER_SOCK', '/var/run/docker.sock')
KEEP = int(os.getenv('BACKUP_KEEP', '5'))
MAX_BYTES = int(float(os.getenv('BACKUP_MAX_GB', '5')) * 1e9)       # a system backup bigger than this means something big slipped in
POLL = float(os.getenv('BACKUP_POLL_SECONDS', '3'))
SERVER_HOME_ON_HOST = os.getenv('BACKUP_HOME_ON_HOST', '/home/kj6ttn')
HERE = os.path.dirname(os.path.abspath(__file__))
# Data backup to the USB drive (2026-10-16, see data_copy.py); several
# numbered drives, found under BACKUP_DRIVES_ROOT too (2026-10-17, drive_set.py).
DRIVE = os.getenv('BACKUP_DRIVE', '/backup-drive')
DATA_SOURCES = os.getenv('BACKUP_DATA_SOURCES', 'library=docker/auxcomm/data/kiwix,'
                         'filebrowser=docker/auxcomm/data/filebrowser/data,recovery-kit=docker/auxcomm/data/recovery-kit')

# Inside the Docker folder: big data and things that are rebuilt by themselves.
# Paths are relative to the Docker folder; a trailing "/" means a folder.
EXCLUDE = [
    'data/kiwix/',                                  # the library: listed instead
    'data/filebrowser/data/',                       # File Browser's files: listed instead
    'data/recovery-kit/',                           # the Recovery Kit: listed instead
    'data/grav/backup/',                            # Grav's own backups of itself
    'data/forms/submissions/manager/backup/files/', # earlier system backups
    'data/info/data/',                              # the music list, remade every 10 minutes
    # 2026-10-19: big, already-compressed media (they made system backups huge and slow).
    'data/info/media/',                             # finished Shelter Feed videos
    'data/forms/submissions/manager/media/incoming/',  # video uploads still being received (up to 4 GB)
    'data/forms/submissions/manager/media/models/',  # the captions model (downloaded again by itself; was 'media/models/', which never matched)
    # 2026-10-23: the Cloudflare token (it can edit DNS for both domains) stays out of backups, which often
    # sit on exFAT USB drives anyone can read.  After a restore, enter a token again (RESTORE.txt).
    'data/certbot/cloudflare/',
]
EXCLUDE_NAMES = re.compile(r'(^__pycache__$|\.pyc$|\.part$|\.tmp$|\.bak-before-|\.bak-\d{8}|^\.cache$)')

# From Ubuntu itself.  (label, path under HOST, required?)
HOST_ITEMS = [
    ('WeeWX settings', 'etc/weewx', False),
    ('WeeWX weather database', 'var/lib/weewx', False),
    ('WeeWX web pages', 'var/www/html/weewx', False),
    ('Samba settings', 'etc/samba/smb.conf', False),
    ('Tailscale state', 'var/lib/tailscale', False),
    ('Docker daemon settings', 'etc/docker/daemon.json', False),
    ('Package sources', 'etc/apt/sources.list.d', False),
    ('Package sources (main)', 'etc/apt/sources.list', False),
    ('SSH server settings', 'etc/ssh/sshd_config', False),
    ('SSH server settings (extra)', 'etc/ssh/sshd_config.d', False),
    ('Network settings', 'etc/netplan', False),
    ('Disk mounts', 'etc/fstab', False),
    ('Host names', 'etc/hosts', False),
    ('Host name', 'etc/hostname', False),
    ('Time zone', 'etc/timezone', False),
    ('Scheduled jobs', 'etc/cron.d', False),
    ('Firewall (ufw) settings', 'etc/ufw', False),
    ('Kit certificate renewal (timer)', 'etc/systemd/system/kj6ttn-cert-renew.timer', False),
    ('Kit certificate renewal (service)', 'etc/systemd/system/kj6ttn-cert-renew.service', False),
    ('lldpd settings', 'etc/lldpd.conf', False),
    ('lldpd settings (extra)', 'etc/lldpd.d', False),
]
HOME_ITEMS = [
    ('SSH keys allowed to log in', '.ssh/authorized_keys'),
]
HOME_SCRIPT = re.compile(r'\.(sh|py)$')

# Big data, listed by name and size (relative to the Docker folder).
LISTS = [
    ('kiwix-library.tsv', 'data/kiwix'),
    ('filebrowser-files.tsv', 'data/filebrowser/data'),
    ('recovery-kit.tsv', 'data/recovery-kit'),
]


FULL_README = """KJ6TTN FULL BACKUP
==================

This drive holds a full backup of the shelter server, in two parts:

  SYSTEM/        the newest system backup (%(name)s, made %(when)s by %(by)s),
                 plus RESTORE.txt and restore.sh.  Everything needed to rebuild the
                 server on a fresh computer except the big data.  The last 2 are kept.
                 SHA-256 of the backup: %(sha)s
  library/       the ZIM library            } the DATA part: plain folders any
  filebrowser/   File Browser's files       } computer can read
  recovery-kit/  the Recovery Kit           }

To rebuild: install Ubuntu Server and Docker on the new computer, copy the system
backup over and follow SYSTEM/RESTORE.txt; then copy the three data folders back
(RESTORE.txt says where).  With several numbered drives, each drive holds part of
the data: plug them in one after the other (CONTENTS.txt on each drive says what it
holds).

THE SYSTEM BACKUP HOLDS PASSWORDS AND CERTIFICATES IN PLAIN FORM.  Keep this drive
where only the station's admins can get at it.

A whole-disk image (an exact copy of the server's disk) is a different job: shut the
server down and use Clonezilla.
"""


def utc(t: Optional[float] = None) -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t if t is not None else time.time()))


def human(n: float) -> str:
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1000 or unit == 'TB':
            return ('%d %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1000.0
    return '?'


# --- Docker, read only --------------------------------------------------------

class _Unix(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float = 30):
        super().__init__('localhost', timeout=timeout)
        self._path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self._path)
        self.sock = s


def docker_get(path: str, sock: str = None):
    conn = _Unix(sock or DOCKER_SOCK)
    try:
        conn.request('GET', path)
        r = conn.getresponse()
        body = r.read()
        if r.status != 200:
            raise OSError('Docker answered %s for %s' % (r.status, path))
        return json.loads(body.decode('utf-8'))
    finally:
        conn.close()


def docker_facts(sock: str = None) -> Tuple[Dict, List[str]]:
    """How every container is run, image versions and volumes."""
    warnings = []
    out = {'containers': [], 'images': [], 'volumes': []}
    try:
        rows = docker_get('/containers/json?all=1', sock)
    except (OSError, ValueError) as e:
        return out, ['Docker could not be read (%s): container settings are not in this backup.' % e]
    for row in rows:
        try:
            info = docker_get('/containers/%s/json' % row['Id'], sock)
        except (OSError, ValueError) as e:
            warnings.append('Could not read container %s: %s' % (row.get('Names'), e))
            continue
        labels = (info.get('Config') or {}).get('Labels') or {}
        hc = info.get('HostConfig') or {}
        out['containers'].append({
            'name': info.get('Name', '').lstrip('/'),
            'image': (info.get('Config') or {}).get('Image'),
            'image_id': info.get('Image'),
            'state': (info.get('State') or {}).get('Status'),
            'compose_project': labels.get('com.docker.compose.project', ''),
            'compose_service': labels.get('com.docker.compose.service', ''),
            'compose_files': labels.get('com.docker.compose.project.config_files', ''),
            'made_by_hand': not labels.get('com.docker.compose.project'),
            'cmd': (info.get('Config') or {}).get('Cmd'),
            'entrypoint': (info.get('Config') or {}).get('Entrypoint'),
            'env': (info.get('Config') or {}).get('Env'),
            'restart': (hc.get('RestartPolicy') or {}).get('Name'),
            'ports': hc.get('PortBindings'),
            'binds': hc.get('Binds'),
            'mounts': [{'type': m.get('Type'), 'source': m.get('Source'), 'name': m.get('Name'),
                        'destination': m.get('Destination'), 'rw': m.get('RW')} for m in info.get('Mounts') or []],
            'networks': sorted(((info.get('NetworkSettings') or {}).get('Networks') or {}).keys()),
            'network_mode': hc.get('NetworkMode'),
        })
    try:
        for img in docker_get('/images/json', sock):
            out['images'].append({'tags': img.get('RepoTags'), 'digests': img.get('RepoDigests'),
                                  'id': img.get('Id'), 'size': img.get('Size')})
    except (OSError, ValueError) as e:
        warnings.append('Could not list images: %s' % e)
    try:
        vols = docker_get('/volumes', sock).get('Volumes') or []
        used = {}
        for c in out['containers']:
            for m in c['mounts']:
                if m.get('type') == 'volume':
                    used.setdefault(m.get('name'), []).append(c['name'])
        for v in vols:
            out['volumes'].append({'name': v.get('Name'), 'mountpoint': v.get('Mountpoint'),
                                   'used_by': used.get(v.get('Name'), [])})
    except (OSError, ValueError) as e:
        warnings.append('Could not list volumes: %s' % e)
    return out, warnings


def run_commands(facts: Dict) -> str:
    """docker run lines for containers not made by a compose file."""
    lines = ['# Containers started by hand (not by a compose file), as they were set up.',
             '# Read before running: some may be old and no longer needed.', '']
    for c in facts.get('containers', []):
        if not c.get('made_by_hand'):
            continue
        parts = ['docker run -d --name %s' % c['name']]
        if c.get('restart') and c['restart'] != 'no':
            parts.append('--restart %s' % c['restart'])
        for port, binds in sorted((c.get('ports') or {}).items()):
            for b in binds or []:
                hp = b.get('HostPort')
                parts.append('-p %s%s:%s' % ((b.get('HostIp') + ':') if b.get('HostIp') else '', hp, port.replace('/tcp', '')))
        for m in c.get('mounts') or []:
            src = m.get('name') if m.get('type') == 'volume' else m.get('source')
            parts.append("-v '%s:%s%s'" % (src, m.get('destination'), '' if m.get('rw', True) else ':ro'))
        for net in c.get('networks') or []:
            if net not in ('bridge',):
                parts.append('--network %s' % net)
        for e in c.get('env') or []:
            if not e.startswith(('PATH=', 'HOME=', 'LANG=', 'TERM=', 'HOSTNAME=')):
                parts.append("-e '%s'" % e.replace("'", "'\\''"))
        if c.get('entrypoint'):
            parts.append("--entrypoint '%s'" % c['entrypoint'][0])
        parts.append(c.get('image') or '?')
        args = (c.get('entrypoint') or [])[1:] + (c.get('cmd') or [])
        parts.extend("'%s'" % a.replace("'", "'\\''") for a in args)
        lines.append('# %s (was %s)' % (c['name'], c.get('state')))
        lines.append(' \\\n    '.join(parts))
        lines.append('')
    return '\n'.join(lines) + '\n'


# --- lists of big files -----------------------------------------------------

def list_files(root: str) -> Tuple[str, int, int]:
    """'folder<TAB>name<TAB>bytes' for every file under root."""
    rows, total, count = ['folder\tname\tbytes'], 0, 0
    if not os.path.isdir(root):
        return '\n'.join(rows) + '\n', 0, 0
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        rel = os.path.relpath(folder, root)
        for name in sorted(files):
            try:
                size = os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                continue
            rows.append('%s\t%s\t%d' % ('' if rel == '.' else rel, name, size))
            total += size
            count += 1
    return '\n'.join(rows) + '\n', total, count


def installed_packages(status_path: str) -> str:
    """Names of the Ubuntu packages installed by hand or as dependencies."""
    names = []
    try:
        with open(status_path, encoding='utf-8', errors='replace') as f:
            pkg, ok = None, False
            for line in f:
                if line.startswith('Package: '):
                    pkg = line.split(':', 1)[1].strip()
                elif line.startswith('Status: '):
                    ok = line.strip().endswith('install ok installed')
                elif not line.strip():
                    if pkg and ok:
                        names.append(pkg)
                    pkg, ok = None, False
            if pkg and ok:
                names.append(pkg)
    except OSError:
        return ''
    return '\n'.join(sorted(names)) + '\n'


# --- building the file ------------------------------------------------------

class Builder:
    def __init__(self, tar: tarfile.TarFile, top: str):
        self.tar, self.top = tar, top
        self.bytes = 0
        self.files = 0
        self.warnings: List[str] = []
        self.parts: Dict[str, Dict] = {}

    def _count(self, part: str, n: int):
        p = self.parts.setdefault(part, {'files': 0, 'bytes': 0})
        p['files'] += 1
        p['bytes'] += n
        self.files += 1
        self.bytes += n
        if self.bytes > MAX_BYTES:
            raise RuntimeError('The system backup grew past %s, so something big was not left out. '
                               'Stopped; nothing was kept.' % human(MAX_BYTES))

    def add_text(self, arcname: str, text: str, part: str = 'notes', mode: int = 0o644):
        data = text.encode('utf-8')
        info = tarfile.TarInfo('%s/%s' % (self.top, arcname))
        info.size, info.mtime, info.mode = len(data), int(time.time()), mode
        self.tar.addfile(info, io.BytesIO(data))
        self._count(part, len(data))

    def add_path(self, src: str, arcname: str, part: str, exclude=None):
        """Add a file or folder, skipping excluded paths and reporting unreadable ones."""
        if not os.path.lexists(src):
            return False

        def walk(path: str, arc: str, rel: str):
            name = os.path.basename(path)
            if rel and EXCLUDE_NAMES.search(name):
                return
            if exclude and exclude(rel, os.path.isdir(path) and not os.path.islink(path)):
                return
            # A kit keeps its data folder on the big drive and links to it (data -> /srv/data/auxcomm-data,
            # 22 Oct 2026: the gobox backup held only the link).  That one link is followed and stored as the
            # folder it points to; any other link is stored as a link.
            real = path
            if rel == 'data' and os.path.islink(path):
                if not os.path.isdir(path):
                    self.warnings.append('The data folder is a link to %s, which this backup cannot see: '
                                         'the data was NOT backed up' % os.readlink(path))
                else:
                    real = os.path.realpath(path)
            try:
                info = self.tar.gettarinfo(real, arcname='%s/%s' % (self.top, arc))
            except OSError as e:
                self.warnings.append('Could not read %s (%s)' % (arc, e.strerror or e))
                return
            if info is None:            # sockets and the like
                return
            if info.isreg():
                try:
                    with open(path, 'rb') as f:
                        self.tar.addfile(info, f)
                except OSError as e:
                    self.warnings.append('Could not read %s (%s)' % (arc, e.strerror or e))
                    return
                self._count(part, info.size)
            elif info.isdir():
                self.tar.addfile(info)
                try:
                    names = sorted(os.listdir(path))
                except OSError as e:
                    self.warnings.append('Could not open folder %s (%s)' % (arc, e.strerror or e))
                    return
                for n in names:
                    walk(os.path.join(path, n), arc + '/' + n, (rel + '/' + n) if rel else n)
            else:                       # symlinks and the rest, as they are
                self.tar.addfile(info)
                self._count(part, 0)

        walk(src, arcname, '')
        return True


def aux_exclude(rel: str, is_dir: bool) -> bool:
    probe = rel + ('/' if is_dir else '')
    return any(probe == e or probe.startswith(e) for e in EXCLUDE)


def copy_sqlite(src: str, dst: str) -> bool:
    """A consistent copy of a database that is being written to."""
    try:
        con = sqlite3.connect('file:%s?mode=ro' % src, uri=True, timeout=10)
        out = sqlite3.connect(dst)
        with out:
            con.backup(out)
        con.close()
        out.close()
        return True
    except sqlite3.Error:
        return False


class Helper:
    def __init__(self, state_dir: str = STATE_DIR, home: str = HOME, host: str = HOST, sock: str = DOCKER_SOCK,
                 now=time.time):
        self.state_dir, self.home, self.host, self.sock, self.now = state_dir, home, host, sock, now
        self.files_dir = os.path.join(state_dir, 'files')
        os.makedirs(self.files_dir, exist_ok=True)
        self.status = self._load_status()
        self.status.update({'state': 'idle', 'step': ''})
        # Data backup (2026-10-16): its own status file, written from its thread.
        self._data_lock = threading.Lock()
        self.data_status = self._load_json('data_status.json')
        if self.data_status.get('state') == 'working':
            self.data_status['error'] = 'The helper restarted during the copy; press Data backup to carry on.'
        self.data_status.update({'state': 'idle', 'phase': '', 'current': ''})
        self.data = data_copy.DataCopy(data_copy.parse_sources(DATA_SOURCES, home), DRIVE, home, state_dir,
                                       self.write_data_status, self.data_status, self.log)

    def _load_json(self, name: str) -> Dict:
        try:
            with open(os.path.join(self.state_dir, name), encoding='utf-8') as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def write_data_status(self):
        with self._data_lock:
            self.data_status['drive'] = data_copy.drive_info(DRIVE, self.home)
            self.data_status['updated'] = utc(self.now())
            fd, tmp = tempfile.mkstemp(dir=self.state_dir, suffix='.tmp')
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(self.data_status, f, indent=1)
            os.chmod(tmp, 0o644)
            os.replace(tmp, os.path.join(self.state_dir, 'data_status.json'))

    # --- status -------------------------------------------------------------

    def _load_status(self) -> Dict:
        try:
            with open(os.path.join(self.state_dir, 'status.json'), encoding='utf-8') as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def write_status(self):
        self.status['updated'] = utc(self.now())
        self.status['backups'] = self.backups()
        try:
            st = os.statvfs(self.files_dir)
            self.status['free'] = st.f_bavail * st.f_frsize
        except OSError:
            pass
        fd, tmp = tempfile.mkstemp(dir=self.state_dir, suffix='.tmp')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(self.status, f, indent=1)
        os.chmod(tmp, 0o644)
        os.replace(tmp, os.path.join(self.state_dir, 'status.json'))

    def log(self, text: str):
        lines = self.status.setdefault('log', [])
        lines.append('%s %s' % (utc(self.now()), text))
        del lines[:-30]
        print(lines[-1], flush=True)

    def backups(self) -> List[Dict]:
        made = self.status.get('made') or {}
        out = []
        for name in sorted(os.listdir(self.files_dir), reverse=True):
            if not re.match(r'^system-backup-\d{8}-\d{4}Z\.tar\.gz$', name):
                continue
            path = os.path.join(self.files_dir, name)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            info = dict(made.get(name) or {})
            info.update({'name': name, 'bytes': size})
            out.append(info)
        return out

    # --- requests -----------------------------------------------------------

    def take_request(self) -> Optional[Dict]:
        path = os.path.join(self.state_dir, 'request.json')
        try:
            with open(path, encoding='utf-8') as f:
                req = json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            req = {}
        try:
            os.remove(path)
        except OSError:
            pass
        return req if isinstance(req, dict) else {}

    # --- the backup -----------------------------------------------------------

    def make_system_backup(self, by: str = '') -> str:
        stamp = time.strftime('%Y%m%d-%H%MZ', time.gmtime(self.now()))
        name = 'system-backup-%s.tar.gz' % stamp
        final = os.path.join(self.files_dir, name)
        part = final + '.part'
        top = 'system-backup-%s' % stamp
        aux = os.path.join(self.home, AUX_REL)
        if not os.path.isdir(aux):
            raise RuntimeError('The Docker folder is not where it should be (%s).' % aux)
        self.status.update({'state': 'working', 'step': 'Starting', 'started': utc(self.now()), 'error': ''})
        self.write_status()
        tmpdir = tempfile.mkdtemp(dir=self.state_dir)
        try:
            with open(part, 'wb') as raw:
                os.chmod(part, 0o600)
                with gzip.GzipFile(filename='', mode='wb', fileobj=raw, compresslevel=6, mtime=0) as gz, \
                        tarfile.open(fileobj=gz, mode='w', format=tarfile.PAX_FORMAT) as tar:
                    b = Builder(tar, top)

                    self._step('The Docker folder (settings, records, code)')
                    b.add_path(aux, 'auxcomm', 'docker-folder', exclude=aux_exclude)

                    self._step('Settings from Ubuntu (WeeWX, Samba, Tailscale, SSH, network)')
                    found, missing = [], []
                    for label, rel, _req in HOST_ITEMS:
                        src = os.path.join(self.host, rel)
                        if not os.path.lexists(src):
                            missing.append(label)
                            continue
                        if rel == 'var/lib/weewx':
                            self._add_weewx(b, src, tmpdir)
                        else:
                            b.add_path(src, 'host/' + rel, 'ubuntu')
                        found.append(label)
                    for label, rel in HOME_ITEMS:
                        if b.add_path(os.path.join(self.home, rel), 'host/home/' + rel, 'ubuntu'):
                            found.append(label)
                        else:
                            missing.append(label)
                    for n in sorted(os.listdir(self.home)):
                        p = os.path.join(self.home, n)
                        if HOME_SCRIPT.search(n) and os.path.isfile(p):
                            b.add_path(p, 'host/home/' + n, 'ubuntu')

                    self._step('How each container is run')
                    facts, warn = docker_facts(self.sock)
                    b.warnings.extend(warn)
                    b.add_text('docker/containers.json', json.dumps(facts, indent=1), 'docker')
                    b.add_text('docker/run-by-hand.sh', run_commands(facts), 'docker', 0o755)
                    images = sorted('%s  %s' % (','.join(i.get('tags') or ['<none>']), ','.join(i.get('digests') or []))
                                    for i in facts['images'])
                    b.add_text('docker/images.txt', '\n'.join(images) + '\n', 'docker')

                    self._step('Lists of the big files')
                    lists = {}
                    for fname, rel in LISTS:
                        text, total, count = list_files(os.path.join(aux, rel))
                        b.add_text('lists/' + fname, text, 'lists')
                        lists[fname] = {'files': count, 'bytes': total}
                    pk = installed_packages(os.path.join(self.host, 'var/lib/dpkg/status'))
                    if pk:
                        b.add_text('lists/ubuntu-packages.txt', pk, 'lists')

                    self._step('Restore instructions')
                    for fname, mode in (('RESTORE.txt', 0o644), ('restore.sh', 0o755)):
                        with open(os.path.join(HERE, fname), encoding='utf-8') as f:
                            b.add_text(fname, f.read(), 'notes', mode)
                    manifest = {
                        'made': utc(self.now()), 'by': by, 'server_folder': SERVER_HOME_ON_HOST + '/' + AUX_REL,
                        'server_home': SERVER_HOME_ON_HOST,
                        'ubuntu_items_found': found, 'ubuntu_items_missing': missing,
                        'containers_by_hand': [c['name'] for c in facts['containers'] if c['made_by_hand']],
                        'compose_files': sorted(n for n in os.listdir(aux) if re.match(r'^docker-compose(\.[\w-]+)?\.yml$', n)),
                        'big_files_listed': lists, 'parts': b.parts, 'warnings': b.warnings,
                        'left_out': EXCLUDE,
                    }
                    b.add_text('MANIFEST.json', json.dumps(manifest, indent=1), 'notes')
            self._step('Checking the file')
            sha = hashlib.sha256()
            with open(part, 'rb') as f:
                for chunk in iter(lambda: f.read(1 << 20), b''):
                    sha.update(chunk)
            with tarfile.open(part, 'r:gz') as t:      # reads it all back: a damaged file fails here
                count = sum(1 for _ in t)
            os.replace(part, final)
        except BaseException:
            try:
                os.remove(part)
            except OSError:
                pass
            raise
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        made = self.status.setdefault('made', {})
        made[name] = {'made': utc(self.now()), 'by': by, 'sha256': sha.hexdigest(), 'entries': count,
                      'content_bytes': b.bytes, 'warnings': b.warnings, 'missing': missing}
        self._keep_last()
        self.status.update({'state': 'idle', 'step': '', 'last_ok': name})
        self.log('System backup made: %s (%s, %d warnings)' % (name, human(os.path.getsize(final)), len(b.warnings)))
        self.write_status()
        return final

    def _add_weewx(self, b: Builder, src: str, tmpdir: str):
        """WeeWX's folder, with its databases copied safely while WeeWX writes to them."""
        def skip_db(rel, is_dir):
            return rel.endswith('.sdb')
        b.add_path(src, 'host/var/lib/weewx', 'ubuntu', exclude=skip_db)
        for folder, _dirs, files in os.walk(src):
            for n in files:
                if not n.endswith('.sdb'):
                    continue
                path = os.path.join(folder, n)
                rel = os.path.relpath(path, src)
                copy = os.path.join(tmpdir, 'db-' + re.sub(r'\W', '_', rel))
                if not copy_sqlite(path, copy):
                    b.warnings.append('WeeWX database %s was copied as a plain file (it may be mid-write).' % rel)
                    copy = path
                b.add_path(copy, 'host/var/lib/weewx/' + rel, 'ubuntu')

    def _step(self, text: str):
        self.status['step'] = text
        self.write_status()

    def _keep_last(self):
        names = [b['name'] for b in self.backups()]
        made = self.status.get('made') or {}
        for old in names[KEEP:]:
            try:
                os.remove(os.path.join(self.files_dir, old))
                made.pop(old, None)
                self.log('Removed the older backup %s (the last %d are kept)' % (old, KEEP))
            except OSError:
                pass

    # --- full backup (2026-10-19) -------------------------------------------------

    SYSTEM_DIR = 'SYSTEM'
    SYSTEM_KEEP = int(os.getenv('BACKUP_FULL_SYSTEM_KEEP', '2'))

    def full_backup(self, by: str = '') -> None:
        """One button: a new system backup, copied into KJ6TTN-backup/SYSTEM/ on every backup drive of the
        set that is plugged in (with RESTORE.txt and restore.sh beside it), then the data backup (library,
        File Browser, Recovery Kit), which only copies what changed.  The data keeps its folders
        (KJ6TTN-backup/library, filebrowser, recovery-kit) so drives already filled are not copied again."""
        data = self.data.load_set()
        mine, _others = self.data.scan(data)
        if not mine:
            raise RuntimeError('Full backup: none of the backup drives is plugged in.')
        if self.data.running():
            raise RuntimeError('Full backup: a data backup is already running; wait for it to finish.')
        self.status['full'] = {'state': 'working', 'by': by, 'started': utc(self.now()), 'error': ''}
        self.log('Full backup started by %s: step 1 of 3, a new system backup' % (by or '?'))
        final = self.make_system_backup(by=by)
        size = os.path.getsize(final)
        name = os.path.basename(final)
        done, notes = [], []
        self.status.update({'state': 'working', 'step': 'Full backup: copying the system backup to the drive(s)'})
        self.write_status()
        for number, p in sorted(mine.items()):
            dest = os.path.join(p['path'], data_copy.TOP, self.SYSTEM_DIR)
            try:
                os.makedirs(dest, exist_ok=True)
                have = os.path.getsize(os.path.join(dest, name)) if os.path.exists(os.path.join(dest, name)) else -1
                if have != size:
                    st = os.statvfs(p['path'])
                    if st.f_bavail * st.f_frsize < size + data_copy.RESERVE:
                        notes.append('drive %s: not enough room for the system backup (%s)' % (number, human(size)))
                        continue
                    self._copy_file(final, os.path.join(dest, name))
                for extra in ('RESTORE.txt', 'restore.sh'):
                    src = os.path.join(HERE, extra)
                    if os.path.exists(src):
                        self._copy_file(src, os.path.join(dest, extra))
                with open(os.path.join(p['path'], data_copy.TOP, 'README-FULL-BACKUP.txt'), 'w', encoding='utf-8') as f:
                    f.write(FULL_README % {'name': name, 'when': utc(self.now()), 'by': by or '?',
                                           'sha': (self.status.get('made', {}).get(name) or {}).get('sha256', '')})
                old = sorted((n for n in os.listdir(dest) if re.match(r'^system-backup-\d{8}-\d{4}Z\.tar\.gz$', n)),
                             reverse=True)
                for n in old[self.SYSTEM_KEEP:]:
                    os.remove(os.path.join(dest, n))
                done.append(number)
            except OSError as e:
                notes.append('drive %s: %s' % (number, e.strerror or e))
        self.status.update({'state': 'idle', 'step': ''})
        if not done:
            self.status['full'].update({'state': 'idle', 'error': '; '.join(notes) or 'nothing copied'})
            self.log('Full backup stopped: the system backup could not be copied (%s)' % '; '.join(notes))
            self.write_status()
            return
        self.log('Full backup step 2 of 3: %s copied to SYSTEM/ on drive%s %s%s' % (
            name, 's' if len(done) != 1 else '', ', '.join(done), (' (%s)' % '; '.join(notes)) if notes else ''))
        self.log('Full backup step 3 of 3: data backup (only what changed)')
        self.status['full'].update({'state': 'data', 'system': name, 'drives': done, 'notes': notes,
                                    'system_done': utc(self.now())})
        self.write_status()
        self.data.start(by=by)

    def _copy_file(self, src: str, dst: str) -> None:
        part = dst + '.part'
        with open(src, 'rb') as a, open(part, 'wb') as b:
            shutil.copyfileobj(a, b, data_copy.CHUNK)
            b.flush()
            os.fsync(b.fileno())
        os.replace(part, dst)

    def full_finished(self) -> None:
        """Mark the full backup done once its data step has ended."""
        full = self.status.get('full') or {}
        if full.get('state') != 'data' or self.data.running():
            return
        err = self.data_status.get('error') or ('stopped' if (self.data_status.get('stopped') or '') >
                                                (full.get('system_done') or '') else '')
        full.update({'state': 'idle', 'finished': utc(self.now()), 'error': err})
        if not err:
            self.status['full_last'] = {'at': full['finished'], 'by': full.get('by', ''), 'system': full.get('system'),
                                        'drives': full.get('drives', [])}
            self.log('Full backup finished')
        else:
            self.log('Full backup: the data step did not finish (%s); press Full backup or Data backup to carry on' % err)
        self.write_status()

    # --- the loop ----------------------------------------------------------------

    def take_data_request(self) -> Optional[Dict]:
        path = os.path.join(self.state_dir, 'data_request.json')
        if not os.path.exists(path):
            return None
        req = self._load_json('data_request.json')
        try:
            os.remove(path)
        except OSError:
            pass
        return req

    def run_once(self):
        dreq = self.take_data_request()
        if dreq is not None:
            action, by = dreq.get('action', 'data'), str(dreq.get('by', ''))[:40]
            if action == 'prepare':
                # Several drives (2026-10-17): add a plugged-in drive to the set.
                self.data_status['message'] = self.data.prepare(str(dreq.get('drive', ''))[:64], by,
                                                                str(dreq.get('label', ''))[:40])
            elif action == 'forget':
                self.data_status['message'] = self.data.forget(str(dreq.get('number', ''))[:4], by)
            elif action == 'plan':
                self.data.refresh_plan(force=True)
            elif self.data.start(by=by):
                self.log('Data backup started by %s' % (by or '?'))
            else:
                self.log('Data backup already running')
            if action != 'data':
                self.data_status['message_at'] = utc(self.now())
                self.write_data_status()
        req = self.take_request()
        if req is None:
            return dreq is not None
        if req.get('action') == 'full':
            try:
                self.full_backup(by=str(req.get('by', ''))[:40])
            except Exception as e:
                self.status.update({'state': 'idle', 'step': '', 'error': str(e)})
                self.status.setdefault('full', {}).update({'state': 'idle', 'error': str(e)})
                self.log('Full backup failed: %s' % e)
                traceback.print_exc()
                self.write_status()
            return True
        if req.get('action') == 'system':
            try:
                self.make_system_backup(by=str(req.get('by', ''))[:40])
            except Exception as e:
                self.status.update({'state': 'idle', 'step': '', 'error': str(e)})
                self.log('System backup failed: %s' % e)
                traceback.print_exc()
                self.write_status()
        return True

    def run_forever(self):
        for n in os.listdir(self.files_dir):            # a backup cut short by a restart
            if n.endswith('.part'):
                try:
                    os.remove(os.path.join(self.files_dir, n))
                except OSError:
                    pass
        self.log('Backup helper started')
        self.write_status()
        self.write_data_status()
        self.data.refresh_plan(force=True)               # what each drive of the set is waiting for
        last = time.time()
        while True:
            try:
                did = self.run_once()
                self.full_finished()
                if did or time.time() - last > 60:
                    self.write_status()
                    if not self.data.running():
                        self.write_data_status()       # is the drive plugged in?
                        self.data.refresh_plan()       # every 15 minutes
                    last = time.time()
            except Exception as e:                      # never die
                print('error: %s' % e, file=sys.stderr, flush=True)
            time.sleep(POLL)


if __name__ == '__main__':
    Helper().run_forever()
