#!/usr/bin/env python3
"""check-release.py - make sure nothing that ships names an AI assistant, the tools used to build it,
or the owner (4 Nov 2026).  Run before every push and before making a release:

    python3 setup/check-release.py              checks every file git tracks, less release-exclude.txt
    python3 setup/check-release.py PATH ...     checks just these files or folders (e.g. a new package)

Prints each line that needs changing, then PASS or FAIL.  Changes nothing.  Takes a few seconds.
"""
import fnmatch, os, re, subprocess, sys

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORDS = re.compile(rb'claude|anthropic|chatgpt|openai|co-authored-by|\bcopilot\b|\bLLM\b|donnie(?!2369)', re.I)   # the owner's name stays out too (4 Nov 2026); the GitHub username is kept until the name decision
# Pictures, sound and other binary files: only the long names (short ones turn up by chance in the bytes).
BINARY_WORDS = re.compile(rb'claude|anthropic|chatgpt|openai', re.I)


def excluded_patterns():
    pats = []
    try:
        with open(os.path.join(TOP, 'release-exclude.txt'), encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    pats.append(line)
    except OSError:
        print('NOTE  no release-exclude.txt; checking everything')
    return pats


def is_excluded(path, pats):
    for p in pats:
        if p.endswith('/'):
            if path.startswith(p):
                return True
        elif fnmatch.fnmatch(path, p):
            return True
    return False


def files_to_check(args):
    if args:
        out = []
        for a in args:
            if os.path.isdir(a):
                for root, _, names in os.walk(a):
                    out += [os.path.join(root, n) for n in names]
            else:
                out.append(a)
        return out
    listed = subprocess.run(['git', '-C', TOP, 'ls-files', '-z'], capture_output=True, check=True).stdout
    pats = excluded_patterns()
    return [os.path.join(TOP, p) for p in listed.decode().split('\0') if p and not is_excluded(p, pats)]


# The software version (5 Nov 2026): calendar numbers, year.month.number, shown on every Manager page and sent to
# the hub.  Versions kept "-test" on the end until the project opened to the public (25 Dec 2026); now a plain build date.
TEST_UNTIL_READY = False
VERSION_RE = re.compile(r'^20\d\d\.(1[0-2]|0?[1-9])\.\d+(\.\d+)?(-test)?$')   # 4th number: a same-day release


def version_problems():
    try:
        v = open(os.path.join(TOP, 'winlink_forms', 'VERSION'), encoding='utf-8').read().strip()
    except OSError:
        return ['winlink_forms/VERSION is missing']
    if not VERSION_RE.match(v):
        return ['winlink_forms/VERSION is "%s": it should look like 2026.12.25 (year.month.day)' % v]
    if TEST_UNTIL_READY and not v.endswith('-test'):
        return ['winlink_forms/VERSION is "%s": it keeps "-test" until the owner says the software is ready' % v]
    return []


def home_path_problems():
    """7 Nov 2026 (review R1): the compose files never name one user's home folder.  A station whose user isn't
    kj6ttn would get empty folders made by Docker.  Use ./data/... or ${AUXCOMM_HOST_DIR:-...} instead."""
    import glob
    out = []
    for path in sorted(glob.glob(os.path.join(TOP, 'docker-compose*.yml'))):
        for n, line in enumerate(open(path, encoding='utf-8'), 1):
            s = line.split('#', 1)[0]
            if '/home/kj6ttn' in s.replace(':-/home/kj6ttn', ''):
                out.append('%s:%d names /home/kj6ttn: use ./data/... or ${AUXCOMM_HOST_DIR}' % (os.path.basename(path), n))
    return out


# 13 Dec 2026 (the owner: the guide goes out WITH the update, not after).  When VERSION is new (the release step,
# before `release_verify.py make` rewrites the list), compare with the last signed release list: if screens, setup,
# helpers or the boot stick changed and docs/GUIDE.md did not, the release isn't ready.  The changed files are listed
# for the guide review (what each change does, and the room, sizes and times it needs).  The Manager's copy of the
# guide and the install guide page must also match their sources.
USER_FACING = ('winlink_forms/templates/', 'winlink_forms/static/', 'setup/', 'host/', 'bootstick/', 'recovery_kit/',
               'usb_handoff/', 'docker-compose')


# 26 Dec 2026: the owner's own communications plan, with the station's exact position, went out to every new station.
POSITION = re.compile(rb'\b\d{1,3}\.\d{4,}\s*(?:\xc2\xb0\s*)?[NSEW]\b|\bGPS Position\s+\d')
PLAN_PAGE = 'site/grav-user/pages/05.current-aux-comm-communications-plan/default.md'


def position_problems():
    """No station's exact position, and only a plan that is not filled in, goes out."""
    out = []
    for rel in subprocess.run(['git', '-C', TOP, 'ls-files'], capture_output=True, text=True).stdout.split('\n'):
        if not rel or '/tests/' in rel or rel == 'setup/check-release.py':
            continue
        try:
            data = open(os.path.join(TOP, rel), 'rb').read()
        except OSError:
            continue
        if b'\0' not in data[:8192]:
            out += ['%s:%d has an exact position (GPS): take it out' % (rel, n)
                    for n, line in enumerate(data.split(b'\n'), 1) if POSITION.search(line)]
    try:
        plan = open(os.path.join(TOP, PLAN_PAGE), encoding='utf-8').read()
        if 'has not been filled in yet' not in plan or len(plan) > 500:
            out.append(PLAN_PAGE + ' holds a real plan: a new station must start with one that is not filled in')
    except OSError:
        pass
    return out


def image_problems():
    """26 Dec 2026: every outside program has a fixed version (Pat 1.1.0 came in by itself and refused every message)."""
    import glob
    out = []
    for path in sorted(glob.glob(os.path.join(TOP, 'docker-compose*.yml'))):
        for n, line in enumerate(open(path, encoding='utf-8'), 1):
            m = re.match(r"\s*image:\s*['\"]?([^'\"\s#]+)", line)
            if m and (':' not in m.group(1).rsplit('/', 1)[-1] or m.group(1).endswith(':latest')):
                out.append('%s:%d %s has no fixed version: name the one that ran on one of our stations'
                           % (os.path.basename(path), n, m.group(1)))
    return out


def _sha(path):
    import hashlib
    try:
        with open(path, 'rb') as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def guide_problems():
    out, review = [], []
    man = os.path.join(TOP, 'release', 'MANIFEST.txt')
    try:
        lines = open(man, encoding='utf-8').read().splitlines()
        cur = open(os.path.join(TOP, 'winlink_forms', 'VERSION'), encoding='utf-8').read().strip()
    except OSError:
        lines, cur = [], ''
    prev = next((l.split(':', 1)[1].strip() for l in lines if l.startswith('# version:')), '')
    if prev and cur and prev != cur:
        old = {}
        for l in lines:
            if l and not l.startswith('#'):
                h, _, rel = l.partition('  ')
                old[rel] = h
        import subprocess
        tracked = subprocess.run(['git', '-C', TOP, 'ls-files'], capture_output=True, text=True).stdout.split('\n')
        for rel in tracked:
            if rel.startswith(USER_FACING) and '/tests/' not in rel and old.get(rel) != _sha(os.path.join(TOP, rel)):
                review.append(rel)
        if review and old.get('docs/GUIDE.md') == _sha(os.path.join(TOP, 'docs', 'GUIDE.md')):
            out.append('docs/GUIDE.md has not changed since %s, but %d screen, setup or helper file(s) have: review the '
                       'guide for each (what it does, and the room, sizes and times it needs) before this release'
                       % (prev, len(review)))
    tool = os.path.join(TOP, 'docs', 'tools', 'make-guide-page.py')
    if os.path.isfile(tool):
        import subprocess
        r = subprocess.run([sys.executable, tool, os.path.join(TOP, 'docs', 'GUIDE.md'), 'Server User Guide', '--check',
                            os.path.join(TOP, 'winlink_forms', 'guide')], capture_output=True, text=True)
        if r.returncode != 0:
            out.append("the Manager's copy of the guide doesn't match docs/GUIDE.md: python3 docs/tools/make-guide-page.py "
                       'docs/GUIDE.md "Server User Guide" --folder winlink_forms/guide')
    kit = os.path.join(TOP, 'setup', 'make-install-kit.py')
    page = os.path.join(TOP, 'docs', 'install-guide.html')
    if os.path.isfile(kit) and os.path.isfile(page):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([sys.executable, kit, '--guide', os.path.join(d, 'g.html')], capture_output=True, cwd=TOP)
            if _sha(os.path.join(d, 'g.html')) not in (None, _sha(page)):
                out.append('docs/install-guide.html is older than docs/INSTALL-UBUNTU.md: python3 setup/make-install-kit.py '
                           '--guide docs/install-guide.html')
    return out, review


def main():
    print('Checking shipped files for AI or tool names (a few seconds)...')
    files = files_to_check(sys.argv[1:])
    bad = 0
    if not sys.argv[1:]:
        gp, review = guide_problems()
        for p in version_problems() + home_path_problems() + position_problems() + image_problems() + gp:
            print('  FAIL  ' + p)
            bad += 1
        if review:
            print('  Guide review for this release (%d changed file(s); each needs a matching guide line):' % len(review))
            for rel in review[:60]:
                print('    - ' + rel)
            if len(review) > 60:
                print('    ... and %d more' % (len(review) - 60))
    for path in files:
        if os.path.basename(path) == 'check-release.py':
            continue                                  # this file has to name the words it looks for
        if WORDS.search(os.path.relpath(path, TOP).encode()):
            print('  FAIL  file name: %s' % os.path.relpath(path, TOP)); bad += 1
        try:
            with open(path, 'rb') as f:
                data = f.read()
        except OSError:
            continue
        words = BINARY_WORDS if b'\0' in data[:8192] else WORDS
        for n, line in enumerate(data.split(b'\n'), 1):
            m = words.search(line)
            if m:
                s = line.decode('utf-8', 'replace').strip()
                at = max(0, m.start() - 40)
                print('  FAIL  %s:%d  ...%s...' % (os.path.relpath(path, TOP), n, s[at:at + 110]))
                bad += 1
    print('%d files checked.' % len(files))
    if bad:
        print('FAIL: %d line(s) above need changing (an AI, tool or owner name: use neutral words such as "the project team"; a version, path or the guide: as the line says).' % bad)
        sys.exit(1)
    print('PASS: nothing that ships names an AI, a tool or the owner, and the guide pages match their sources.')


if __name__ == '__main__':
    main()
