"""Keep evacuee records owner-only, and message folders not world-writable (security, Dec 2026).

The submission records (public welfare messages and served-agency forms) hold names, addresses and message
text.  They were being written world-readable and world-writable (a 777 umask in the container), which exposes
evacuee details and lets any process on the box alter a message record.  This closes both:

- ``lock_records`` makes the records folder and its files owner-only (dir 700, files 600).  Nothing is served
  from the records folder, and only the forms program (as root) reads it, so locking it affects nothing else.
- ``strip_world_write`` removes group/other WRITE from the submissions tree.  It never touches read or
  traverse bits, so nginx can still serve the few read-only things under it (the shared speech models), and
  nothing that could read a file before loses access — it only stops anyone else from changing it.

Run once at start-up (so an existing install self-heals on upgrade) and when a new record is written.
"""

import os
import stat


def _chmod(path, mode):
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def lock_file(path):
    """One record file: owner read/write only."""
    _chmod(path, 0o600)


def lock_records(records_folder):
    """The records folder and everything in it: owner-only (dir 700, files 600)."""
    if not records_folder or not os.path.isdir(records_folder):
        return
    _chmod(records_folder, 0o700)
    for root, dirs, files in os.walk(records_folder):
        for d in dirs:
            _chmod(os.path.join(root, d), 0o700)
        for f in files:
            _chmod(os.path.join(root, f), 0o600)


def strip_world_write(folder):
    """Remove group/other WRITE from a folder tree.  Keeps read and traverse, so serving and reading are
    unaffected; it only stops anyone but the owner from changing or adding files."""
    if not folder or not os.path.isdir(folder):
        return
    drop = stat.S_IWGRP | stat.S_IWOTH
    paths = [folder]
    for root, dirs, files in os.walk(folder):
        paths += [os.path.join(root, n) for n in dirs + files]
    for p in paths:
        try:
            cur = stat.S_IMODE(os.lstat(p).st_mode)
            if cur & drop:
                os.chmod(p, cur & ~drop)
        except OSError:
            pass


def keep_update_path_open(submissions_folder):
    """24 Dec 2026 (the QTH on 22 Dec, and every station that joins the hub from the Manager): the update helper
    (Install now) runs as the station's own user, not root.  It must be able to pass through submissions, manager and
    manager/hub (pass-through only, o+x: no listing, no reading) and read the hub key.  The forms program runs as root,
    so a key it saved was root's and Install now stopped at once ("can't read this station's hub key").  The key stays
    owner-only (600); its owner becomes the owner of the submissions folder (the station's user, made so by setup)."""
    if not submissions_folder or not os.path.isdir(submissions_folder):
        return
    top = os.stat(submissions_folder)
    for rel in ('', 'manager', os.path.join('manager', 'hub')):
        p = os.path.join(submissions_folder, rel)
        try:
            st = os.lstat(p)
            if stat.S_ISDIR(st.st_mode) and not st.st_mode & stat.S_IXOTH:
                os.chmod(p, stat.S_IMODE(st.st_mode) | stat.S_IXOTH)
        except OSError:
            pass
    give_to_station_user(os.path.join(submissions_folder, 'manager', 'hub', 'station.key'), top)


def give_to_station_user(path, top=None, submissions_folder=None):
    """A root-owned file the station's user must read: owned by the submissions folder's owner (if that isn't root)."""
    try:
        if top is None:
            top = os.stat(submissions_folder)
        st = os.lstat(path)
        if stat.S_ISREG(st.st_mode) and st.st_uid == 0 and top.st_uid != 0 and os.geteuid() == 0:
            os.chown(path, top.st_uid, top.st_gid)
            os.chmod(path, 0o600)
    except OSError:
        pass


def folder_to_station_user(path, submissions_folder):
    """A folder root made that the station's user must write in: owned by the submissions folder's owner.  Never a link."""
    try:
        top = os.stat(submissions_folder)
        st = os.lstat(path)
        if stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and top.st_uid != 0 and os.geteuid() == 0:
            os.chown(path, top.st_uid, top.st_gid, follow_symlinks=False)
    except OSError:
        pass


def harden(submissions_folder, records_folder):
    """Start-up pass: lock the records folder, strip world-write from the whole submissions tree, and keep the
    update helper's path open (24 Dec 2026)."""
    strip_world_write(submissions_folder)
    lock_records(records_folder)
    keep_update_path_open(submissions_folder)
