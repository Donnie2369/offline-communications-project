#!/usr/bin/env python3
"""Are the Raspberry Pi programs made from this server's code as it is now? (31 Oct 2026)

The clean Pi install (30 Oct) ran the MORNING's forms program: the Pi set of programs was built at 11:00 and the code
changed all afternoon, but make-pi-stick.sh copied the old set without a word.  Now:

  * save-images-arm64.sh writes BUILT.txt beside the Pi programs: for each program this project builds, the
    fingerprint of its code folder at build time.
        python3 setup/pi-images-fresh.py write BUILDS.TSV OUT/BUILT.txt
  * make-pi-stick.sh checks it before it copies anything; a program whose code changed since, or a Pi set with no
    BUILT.txt (made before this check), stops it with the command that fixes it.
        python3 setup/pi-images-fresh.py check PI_FOLDER        (exit 0 = fresh, 1 = stale, with plain lines)

A code folder's fingerprint covers every file Docker would copy into the program, except caches, tests, and the
.env files (accounts change those, not the code).
"""
import hashlib
import os
import sys

# 31 Oct 2026 (multiplatform): the same check for the PC set (make-pc-stick.sh sets KJ6TTN_SET_NAME=PC).
SET = os.environ.get('KJ6TTN_SET_NAME', 'Pi')
SKIP_DIRS = {'__pycache__', '.git', 'tests', '.pytest_cache', 'node_modules'}
SKIP_FILES = ('.pyc', '.pyo', '.part', '.swp')


def fingerprint(folder: str) -> str:
    h = hashlib.sha256()
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if name.endswith(SKIP_FILES) or name == '.env' or name.startswith('.env.'):
                continue
            path = os.path.join(root, name)
            if os.path.islink(path):
                continue
            rel = os.path.relpath(path, folder).replace(os.sep, '/')
            h.update(rel.encode() + b'\0')
            try:
                with open(path, 'rb') as f:
                    for chunk in iter(lambda: f.read(1 << 20), b''):
                        h.update(chunk)
            except OSError:
                h.update(b'?')
            h.update(b'\0')
    return h.hexdigest()[:32]


def _rel(ctx: str) -> str:
    here = os.getcwd()
    a = os.path.abspath(ctx)
    return os.path.relpath(a, here) if a.startswith(here + os.sep) or a == here else a


def write(builds_tsv: str, out: str) -> int:
    lines = []
    with open(builds_tsv, encoding='utf-8') as f:
        for row in f:
            parts = row.rstrip('\n').split('\t')
            if len(parts) < 2 or not parts[0]:
                continue
            tar, ctx = parts[0], parts[1]
            lines.append('%s\t%s\t%s' % (tar, _rel(ctx), fingerprint(ctx)))
    with open(out, 'w', encoding='utf-8') as f:
        f.write('# file\tcode folder\tfingerprint (setup/pi-images-fresh.py)\n')
        f.write('\n'.join(lines) + '\n')
    print('BUILT.txt: %d programs' % len(lines))
    return 0


def check(pi_folder: str) -> int:
    built = os.path.join(pi_folder, 'BUILT.txt')
    if not os.path.isfile(built):
        print('The %s programs were made before this check existed (no BUILT.txt), so they may be older than the code.' % SET)
        return 1
    stale, n = [], 0
    with open(built, encoding='utf-8') as f:
        for row in f:
            if row.startswith('#') or not row.strip():
                continue
            tar, ctx, fp = row.rstrip('\n').split('\t')[:3]
            n += 1
            if not os.path.isfile(os.path.join(pi_folder, tar)):
                stale.append('%s (its file is missing)' % tar)
            elif not os.path.isdir(ctx):
                stale.append('%s (its code folder %s is not here)' % (tar, ctx))
            elif fingerprint(ctx) != fp:
                stale.append('%s (the code in %s changed since it was made)' % (tar, ctx))
    if stale:
        print('%d of %d %s programs are older than this server\'s code:' % (len(stale), n, SET))
        for s in stale:
            print('  - ' + s)
        return 1
    print('All %d %s programs this project builds match the code here.' % (n, SET))
    return 0


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'write':
        sys.exit(write(sys.argv[2], sys.argv[3]))
    if len(sys.argv) == 3 and sys.argv[1] == 'check':
        sys.exit(check(sys.argv[2]))
    print(__doc__)
    sys.exit(2)
