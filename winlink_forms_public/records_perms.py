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


def harden(submissions_folder, records_folder):
    """Start-up pass: lock the records folder, and strip world-write from the whole submissions tree."""
    strip_world_write(submissions_folder)
    lock_records(records_folder)
