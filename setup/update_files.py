#!/usr/bin/env python3
"""The careful parts of a server update (8 Nov 2026, security read H1, H2 and H3).  Used by setup/hub-update-steps.sh.

    python3 update_files.py version NOW NEW
        exit 0: NEW is newer;  3: the same version;  4: NEW is older;  5: NOW not known;  2: NEW not understood
    python3 update_files.py check-download TOP
        refuses links, files that are not in the signed list, anything else under release/, and unsafe names
    python3 update_files.py copy NEW DEST BACKUP INSTALLED_LIST
        copies the changed files in, removes the ones the new release no longer has (each kept in BACKUP first);
        prints one line per file (replaced / added / removed, a tab, the name).  Checks everything before it
        changes anything, so a refusal changes nothing: that includes every folder it must write in being
        writable by this account (1 Dec 2026).
    python3 update_files.py owners DEST
        the project's own files and folders in DEST that belong to another account, one a line (for
        'setup.sh owners'; never data, settings or anything not in the installed release list)
    python3 update_files.py status BASE STATE STEP LABEL FROM TO LOG
    python3 update_files.py installed BASE VERSION COMMIT
        write manager/update/status.json or installed.json under BASE (the shared submissions folder) without
        ever following a link
    python3 update_files.py hub-release HUBDIR
        asks the project hub for the newest release on this station's channel (prints the hub's answer)

Plain Python 3, nothing to install.
"""
import filecmp
import json
import os
import re
import secrets
import shutil
import stat
import sys
import time

# The only hub this station asks for updates (and the only one it sends its key to).  The hub address saved in
# manager/hub/state.json sits in a folder the containers can write, so it is checked against this.
HUB = 'https://hub.hamradiocomms.org'
CHANNELS = ('stable', 'test', 'rd')
OPEN_CHANNELS = ('stable', 'test')            # 26 Dec 2026: no join code needed
RELEASE_FILES = ('release/MANIFEST.txt', 'release/MANIFEST.txt.minisig')
# Never touched: settings and sign-ins beside the code (.env files, .htpasswd, security.yaml) and the data folder.
KEEP_TOP = ('data', '.git', 'release')
KEEP_NAMES = ('.htpasswd', 'security.yaml')
UPDATE_FOLDER = ('manager', 'update')


class Refused(Exception):
    pass


# ---------- versions (the same rule as the Manager's winlink_forms/update_view.py version_key) ----------
def version_key(v):
    """'2026.11.6-test' -> (2026, 11, 6, 0); '2026.11.09.1-test' -> (2026, 11, 9, 1); anything else -> None."""
    m = re.match(r'^\s*(\d{4})\.(\d{1,2})\.(\d{1,4})(?:\.(\d{1,3}))?(?![\d.])', v or '')
    return tuple(int(x or 0) for x in m.groups()) if m else None


def compare(now, new):
    n, w = version_key(now), version_key(new)
    if w is None:
        return 2
    if n is None:
        return 5
    return 0 if w > n else 3 if w == n else 4


# ---------- names ----------
def clean_rel(rel):
    """A name from a release list must be a plain path inside the server folder: no leading /, no '..' or '.'
    parts, no empty parts, no control characters (the file list is one name per line, tab separated)."""
    if not isinstance(rel, str) or not rel or rel.startswith('/') or '\\' in rel:
        return False
    if any(ord(c) < 32 or ord(c) == 127 for c in rel):
        return False
    return all(p not in ('', '.', '..') for p in rel.split('/'))


def link_in_path(base, rel):
    """The first part of base/rel (base itself left out) that is a link, or ''."""
    p = base
    for part in rel.split('/'):
        p = os.path.join(p, part)
        if os.path.islink(p):
            return p
    return ''


def kept(rel):
    name = rel.rsplit('/', 1)[-1]
    return rel.split('/', 1)[0] in KEEP_TOP or name == '.env' or name.endswith('.env') or name in KEEP_NAMES


def read_list(path):
    """{name: sha256} from a release list (MANIFEST.txt).  Refused if any name is unsafe."""
    out = {}
    with open(path, encoding='utf-8') as f:
        for line in f.read().splitlines():
            if not line or line.startswith('#'):
                continue
            digest, sep, rel = line.partition('  ')
            if not sep or not clean_rel(rel):
                raise Refused('the release list has an unsafe name: %r' % line[:120])
            if rel.split('/', 1)[0] == 'release':
                raise Refused('the release list names a file in release/: %s' % rel[:120])
            out[rel] = digest
    return out


# ---------- the download ----------
def check_download(top):
    """'' when the unpacked download holds exactly the signed list (plus the list and its signature), with no
    links and nothing else; otherwise the reason."""
    try:
        if os.path.islink(top) or not os.path.isdir(top):
            return 'the download is not a folder'
        man = os.path.join(top, 'release', 'MANIFEST.txt')
        if os.path.islink(man) or not os.path.isfile(man):
            return 'the download has no release list'
        want = read_list(man)
        have = set()
        for root, dirs, files in os.walk(top):
            rel_root = os.path.relpath(root, top).replace(os.sep, '/')
            for name in dirs + files:
                rel = name if rel_root == '.' else rel_root + '/' + name
                full = os.path.join(root, name)
                if os.path.islink(full):
                    return 'the download holds a link: %s' % rel[:120]
                if name in files:
                    if not stat.S_ISREG(os.lstat(full).st_mode):
                        return 'the download holds something that is not a file: %s' % rel[:120]
                    have.add(rel)
        for rel in sorted(have):
            if rel.split('/', 1)[0] == 'release':
                if rel not in RELEASE_FILES:
                    return 'the download has a file in release/ that is not signed: %s' % rel[:120]
            elif rel not in want:
                return 'the download has a file that is not in the signed list: %s' % rel[:120]
        missing = [r for r in want if r not in have]
        if missing:
            return 'files missing from the download: %s' % ', '.join(missing[:5])
        if RELEASE_FILES[1] not in have:
            return 'the download is not signed'
    except Refused as e:
        return str(e)
    except (OSError, UnicodeDecodeError) as e:
        return 'the download could not be read (%s)' % e
    return ''


# ---------- the copy ----------
def _put(src, dst):
    """Copy src to dst through a new file renamed into place: never writes into the old file (a script that
    is running keeps its own copy), and never through a link."""
    folder = os.path.dirname(dst)
    tmp = os.path.join(folder, '.%s.update-%s' % (os.path.basename(dst)[:80], secrets.token_hex(4)))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        with os.fdopen(fd, 'wb') as out, open(src, 'rb') as inp:
            shutil.copyfileobj(inp, out)
        shutil.copystat(src, tmp)
        os.replace(tmp, dst)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _backup(dst, bk, rel):
    os.makedirs(os.path.dirname(os.path.join(bk, rel)), exist_ok=True)
    shutil.copy2(dst, os.path.join(bk, rel))


def plan(new, dest, installed_list):
    """(files to copy, files to remove).  Refused (nothing changed) when a name is unsafe or a link is in the way."""
    new_list = read_list(os.path.join(new, 'release', 'MANIFEST.txt'))
    old_list = None
    if installed_list and os.path.isfile(installed_list):
        old_list = read_list(installed_list)
    copy = sorted(r for r in new_list if not kept(r)) + list(RELEASE_FILES)
    remove = sorted(r for r in (set(old_list) - set(new_list)) if not kept(r)) if old_list is not None else []
    for rel in copy + remove:
        bad = link_in_path(dest, rel)
        if bad:
            raise Refused('a link is in the way in the server folder: %s' % os.path.relpath(bad, dest))
        full = os.path.join(dest, rel)
        if os.path.lexists(full) and not os.path.isfile(full):
            raise Refused('something that is not a file is in the way: %s' % rel)
    for rel in copy:
        bad = link_in_path(new, rel)
        if bad:
            raise Refused('the download holds a link: %s' % os.path.relpath(bad, new))
    return copy, remove


def _same(src, dst):
    """True when dst is already the same file as src (nothing to write); an unreadable dst counts as different."""
    try:
        return os.path.isfile(dst) and filecmp.cmp(src, dst, shallow=False)
    except OSError:
        return False


def _who():
    """'name:group' of the account running this (for the fix line), or the numbers."""
    try:
        import grp
        import pwd
        return '%s:%s' % (pwd.getpwuid(os.getuid()).pw_name, grp.getgrgid(os.getgid()).gr_name)
    except (ImportError, KeyError):
        return '%d:%d' % (os.getuid(), os.getgid())


def blocked(new, dest, files, remove):
    """1 Dec 2026: the places this account can't write that the update must write (sorted, relative to dest;
    '.' is the server folder itself).  Checked before anything changes, so an update never stops half way with a
    bare "Permission denied": the QTH had folders from its first build that belonged to root, and the first
    release that added a file there stopped at that file.  Only places that will really change are checked:
    a root-owned folder whose files are all the same is not in the way."""
    bad = set()

    def folder_ok(folder):
        while not os.path.isdir(folder) and len(folder) > len(dest):   # a new folder is made inside the nearest
            folder = os.path.dirname(folder)                            # one that is there
        if not os.access(folder, os.W_OK | os.X_OK):
            bad.add(os.path.relpath(folder, dest))

    for rel in files:
        src, dst = os.path.join(new, rel), os.path.join(dest, rel)
        if _same(src, dst):
            continue
        folder_ok(os.path.dirname(dst))
        if os.path.lexists(dst) and not os.access(dst, os.R_OK):       # kept in the backup first, so read
            bad.add(rel)
    for rel in remove:
        dst = os.path.join(dest, rel)
        if os.path.isfile(dst):
            folder_ok(os.path.dirname(dst))
            if not os.access(dst, os.R_OK):
                bad.add(rel)
    return sorted(bad)


def blocked_message(bad):
    """One line for the Manager's Updates card: which folders, and the one command that fixes them."""
    names = ['the server folder' if b == '.' else b for b in bad]
    shown = ', '.join(names[:3]) + (' and %d more' % (len(names) - 3) if len(names) > 3 else '')
    many = len(names) != 1
    return ('the update can\'t write in %d of the server\'s %s (%s): %s to another account.  Type  '
            'cd %s && bash setup/setup.sh owners  once at the server, then press Install now again'
            % (len(names), 'folders or files' if many else 'folders', shown, 'they belong' if many else 'it belongs',
               os.environ.get('UPDATE_FILES_APP_HINT') or '~/docker/auxcomm'))


def owners(dest):
    """1 Dec 2026: the project's own files and folders in dest (from the installed release list) that belong to
    another account, relative to dest, parents before children.  Never data, settings, .git or anything not in
    the list (an old backup, the UniFi database), and never through a link.  For 'setup.sh owners'."""
    dest = os.path.realpath(dest)
    me = os.getuid()
    lst = os.path.join(dest, 'release', 'MANIFEST.txt')
    rels = [r for r in read_list(lst) if not kept(r)] if os.path.isfile(lst) else []
    rels += [r for r in RELEASE_FILES if os.path.lexists(os.path.join(dest, r))]
    out = ['.'] if os.lstat(dest).st_uid != me else []
    seen = set()
    for rel in rels:
        parts = rel.split('/')
        for i in range(1, len(parts) + 1):
            sub = '/'.join(parts[:i])
            if sub in seen:
                continue
            seen.add(sub)
            p = os.path.join(dest, sub)
            try:
                st = os.lstat(p)
            except OSError:
                break                                   # not there (yet): nothing below it either
            if stat.S_ISLNK(st.st_mode):
                break                                   # never through a link
            if st.st_uid != me:
                out.append(sub)
    return out


def copy(new, dest, bk, installed_list, out=sys.stdout):
    dest = os.path.realpath(dest)
    new = os.path.realpath(new)
    why = check_download(new)
    if why:
        raise Refused(why)
    files, remove = plan(new, dest, installed_list)
    bad = blocked(new, dest, files, remove)
    if bad:
        for b in bad:
            sys.stderr.write('cannot write: %s\n' % b)
        raise Refused(blocked_message(bad))
    # Tests only (24 Nov 2026, security read M7): stop with a write error after N files, as a full disk would.
    fail_after = int(os.environ.get('UPDATE_FILES_TEST_FAIL_AFTER') or 0) if os.environ.get('HUB_UPDATE_TEST') else 0
    written = 0
    for rel in files:
        src, dst = os.path.join(new, rel), os.path.join(dest, rel)
        if link_in_path(dest, rel):                       # checked again just before each write
            raise Refused('a link appeared in the server folder: %s' % rel)
        if os.path.isfile(dst) and filecmp.cmp(src, dst, shallow=False):
            continue
        if os.path.isfile(dst):
            _backup(dst, bk, rel)
            what = 'replaced'
        else:
            what = 'added'
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if link_in_path(dest, rel):
            raise Refused('a link appeared in the server folder: %s' % rel)
        if fail_after and written >= fail_after:
            raise OSError(28, 'No space left on device (test)')
        _put(src, dst)
        out.write('%s\t%s\n' % (what, rel))
        out.flush()
        written += 1
    # 7 Nov 2026: files the new signed release no longer has (in the installed list, not in the new one) are
    # removed, kept first in the backup like any replaced file.  Only files a release put there.
    for rel in remove:
        dst = os.path.join(dest, rel)
        if link_in_path(dest, rel):
            raise Refused('a link appeared in the server folder: %s' % rel)
        if os.path.isfile(dst):
            _backup(dst, bk, rel)
            os.remove(dst)
            out.write('removed\t%s\n' % rel)
            out.flush()


# ---------- writing into the shared update folder ----------
def _open_folder(base, parts):
    """An open handle on base/parts..., each part checked not to be a link (the last one made if missing, owner
    only)."""
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for i, part in enumerate(parts):
            try:
                nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=fd)
            except FileNotFoundError:
                if i < len(parts) - 1:
                    raise
                os.mkdir(part, 0o700, dir_fd=fd)
                nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=fd)
            os.close(fd)
            fd = nfd
    except BaseException:
        os.close(fd)
        raise
    return fd


def write_json(base, name, data):
    """base/manager/update/<name>, written whole and renamed into place, never through a link."""
    fd = _open_folder(base, UPDATE_FOLDER)
    try:
        tmp = '.%s.%s.tmp' % (name, secrets.token_hex(6))
        f = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o644, dir_fd=fd)
        try:
            os.write(f, json.dumps(data).encode('utf-8'))
            os.fchmod(f, 0o644)
        finally:
            os.close(f)
        os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
    finally:
        os.close(fd)


def _stamp():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def _status(base):
    try:
        d = json.loads(_read_nofollow(os.path.join(base, *UPDATE_FOLDER), 'status.json'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, Refused):
        return {}


def restart_after(base):
    """13 Nov 2026: the admin ticked "Restart when the update finishes" and the update finished cleanly: ask the
    server's power helper for a restart.  The helper waits until this update has fully ended before it restarts.
    Prints a plain-words line; exit 0 when asked (or nothing to do)."""
    st = _status(base)
    if st.get('restart_after') is not True:
        return 0
    if st.get('state') != 'done':
        print('no restart: the update did not finish cleanly')
        return 0
    try:
        return _ask_restart(base)
    except (OSError, Refused) as e:
        why = 'the update may not write in the restart folder' if isinstance(e, PermissionError) else str(e)[:120]
        st['restart_failed'] = why
        write_json(base, 'status.json', st)
        print(why)
        return 1


def _ask_restart(base):
    fd = _open_folder(base, ('manager', 'power', 'requests'))
    try:
        name = '%d-restart.json' % int(time.time() * 1000)
        tmp = '.%s.%s.tmp' % (name, secrets.token_hex(6))
        f = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o644, dir_fd=fd)
        try:
            os.write(f, json.dumps({'action': 'restart', 'by': 'after the update', 'after_update': True,
                                    'at': _stamp()}).encode('utf-8'))
        finally:
            os.close(f)
        os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
    finally:
        os.close(fd)
    print('restart asked: the server restarts in a minute, once this update has fully ended')
    return 0


# ---------- the hub ----------
def _read_nofollow(folder, name, limit=64 * 1024):
    if os.path.islink(folder):
        raise Refused('the hub folder is a link')
    fd = os.open(os.path.join(folder, name), os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    with os.fdopen(fd, 'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise Refused('%s is not a file' % name)
        return f.read(limit).decode('utf-8')


def hub_request(hubdir):
    """(url, headers) for the hub's release question, from manager/hub/state.json and station.key, checked."""
    try:
        st = json.loads(_read_nofollow(hubdir, 'state.json'))
    except FileNotFoundError:                 # never been online: a station that has not joined, on Stable
        st = {}
    if not isinstance(st, dict):
        raise Refused("this station's hub details are damaged")
    try:
        key = _read_nofollow(hubdir, 'station.key', 4096).strip()
    except FileNotFoundError:
        key = ''
    url = str(st.get('hub_url') or HUB).rstrip('/')
    if url != HUB:
        raise Refused('the hub address saved on this station (%s) is not the project hub' % url[:80])
    if not st.get('station_id') and not key:      # not joined: only the open channels, and nothing sent about it
        chan = st.get('open_channel') or 'stable'
        if chan not in OPEN_CHANNELS:
            raise Refused('R&D needs a join code (Manager > System > Hub)')
        return HUB + '/api/v1/release?channel=' + chan, {'User-Agent': 'offline-comms-station'}
    chan = st.get('channel') or 'stable'
    if chan not in CHANNELS:
        raise Refused('the channel saved on this station is not stable, test or rd')
    sid = str(st.get('station_id') or '')
    if not re.match(r'^[A-Za-z0-9_-]{1,80}$', sid) or not re.match(r'^[A-Za-z0-9_-]{1,200}$', key):
        raise Refused("this station's hub details are damaged")
    return HUB + '/api/v1/release?channel=' + chan, {'Authorization': 'Station %s:%s' % (sid, key),
                                                     'User-Agent': 'offline-comms-station'}


def main(argv):
    cmd = argv[0] if argv else ''
    try:
        if cmd == 'version' and len(argv) == 3:
            return compare(argv[1], argv[2])
        if cmd == 'check-download' and len(argv) == 2:
            why = check_download(argv[1])
            if why:
                print(why)
                return 1
            return 0
        if cmd == 'copy' and len(argv) == 5:
            copy(argv[1], argv[2], argv[3], argv[4])
            return 0
        if cmd == 'owners' and len(argv) == 2:
            for rel in owners(argv[1]):
                print(rel)
            return 0
        if cmd == 'status' and len(argv) == 8:
            base, state, step, label, old, new, log = argv[1:8]
            st = {'state': state, 'step': int(step or 0), 'of': 5, 'label': label,
                  'from': old, 'to': new, 'log': log, 'at': _stamp()}
            prev = _status(base)                   # 13 Nov 2026: keep when it started and "restart after"
            if prev.get('state') == 'running':
                st['started'] = str(prev.get('started') or prev.get('at') or st['at'])[:25]
                if prev.get('restart_after') is True:
                    st['restart_after'] = True
            else:
                st['started'] = st['at']
            write_json(base, 'status.json', st)
            return 0
        if cmd == 'restart-after' and len(argv) == 2:
            return restart_after(argv[1])
        if cmd == 'installed' and len(argv) == 4:
            write_json(argv[1], 'installed.json', {'version': argv[2], 'commit': argv[3], 'at': _stamp()})
            return 0
        if cmd == 'hub-release' and len(argv) == 2:
            import urllib.request
            url, headers = hub_request(argv[1])
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                print(r.read(64 * 1024).decode())
            return 0
    except Refused as e:
        print('REFUSED: %s' % e, file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print('could not finish: %s' % e, file=sys.stderr)
        return 1
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
