#!/usr/bin/env python3
"""pull-data.py - copy the library, File Browser files and Recovery Kit from another station over the
network (2026-10-20).  The network twin of import-data.sh (which copies from a USB seed drive).

An admin on the other station makes a code on its Manager (System tab, "Share with a new server").
This asks the station for its list of files, compares it with this server's data folder, downloads only
what is missing or a different size (an interrupted file carries on where it stopped), then checks that
every file arrived with the same size.  Nothing on the other station is changed.  Run it again any time:
it carries on.

    python3 setup/pull-data.py --from 192.168.208.83            asks for the code
    python3 setup/pull-data.py --from kj6ttn.com --check         only compare, nothing copied
    SHARE_CODE=XXXX-XXXX-XXXX python3 setup/pull-data.py --from ...

Run from the folder that holds docker-compose.yml.  Python's standard library only (Ubuntu has it).
"""

import argparse
import getpass
import json
import os
import shutil
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PARTS = [('library', 'kiwix'), ('filebrowser', 'filebrowser/data'), ('recovery-kit', 'recovery-kit'),
         # the station's programs; setup.sh start loads them from here (2026-10-21)
         ('docker-images', 'recovery-kit/9-rebuild-this-server/This_server_s_Docker_images'),
         # the translator's voices and the listening and caption models (6 Nov 2026), so a new station needs no internet
         ('speech', 'forms/submissions/manager/media/models')]
CHUNK = 1024 * 1024


def human(n):
    n = float(n or 0)
    for unit in ('B', 'kB', 'MB', 'GB', 'TB'):
        if n < 1000 or unit == 'TB':
            return ('%.0f %s' if unit in ('B', 'kB') else '%.1f %s') % (n, unit)
        n /= 1000


def hms(sec):
    sec = int(sec)
    return '%dh %02dm' % (sec // 3600, sec % 3600 // 60) if sec >= 3600 else '%dm %02ds' % (sec // 60, sec % 60)


class Station:
    def __init__(self, address, code, insecure=True):
        address = address.strip().rstrip('/')
        if '://' not in address:
            address = 'https://' + address
        self.base = address
        self.code = code
        # The station's certificate is made for its web name (kj6ttn.com), not for its network number, so it is
        # not checked here; the code is what proves this server may copy, and the files are checked by size.
        self.ctx = ssl._create_unverified_context() if insecure else ssl.create_default_context()

    def open(self, path, start=0, timeout=60):
        url = self.base + urllib.parse.quote(path)
        req = urllib.request.Request(url, headers={'X-Share-Code': self.code, 'User-Agent': 'kj6ttn-pull-data/1'})
        if start:
            req.add_header('Range', 'bytes=%d-' % start)
        return urllib.request.urlopen(req, context=self.ctx, timeout=timeout)

    def hello(self):
        with self.open('/forms/share/hello') as r:
            return json.loads(r.read().decode('utf-8'))

    def listing(self, part):
        """{relative path: (size, mtime)}; refuses a list that was cut off."""
        files, done = {}, False
        with self.open('/forms/share/list/%s' % part, timeout=600) as r:
            for raw in r:
                line = raw.decode('utf-8').rstrip('\n')
                if line.startswith('# end'):
                    done = True
                    continue
                if line.startswith('# left out '):
                    print('\n   the station left out %s' % line[len('# left out '):])
                    continue
                if not line or line.startswith('#'):
                    continue
                size, mtime, rel = line.split('\t', 2)
                rel = os.path.normpath(rel)
                if rel.startswith('..') or os.path.isabs(rel):
                    continue                        # never write outside the data folder
                files[rel] = (int(size), int(mtime))
        if not done:
            raise IOError('the list of files from the station was cut off; run again')
        return files


def missing(files, dst):
    """[(rel, size, mtime)] that are not on this server with the same size."""
    out = []
    for rel, (size, mtime) in sorted(files.items()):
        p = os.path.join(dst, rel)
        try:
            if os.path.getsize(p) == size:
                continue
        except OSError:
            pass
        out.append((rel, size, mtime))
    return out


class Progress:
    def __init__(self, total):
        self.total, self.done, self.start, self.last = total, 0, time.time(), 0

    def add(self, n, name=''):
        self.done += n
        t = time.time()
        if t - self.last >= 5 or self.done >= self.total:
            self.last = t
            rate = self.done / max(t - self.start, 0.001)
            left = (self.total - self.done) / rate if rate > 0 else 0
            sys.stdout.write('\r   %s of %s  %5.1f MB/s  about %s left   %-40.40s' % (
                human(self.done), human(self.total), rate / 1e6, hms(left), name))
            sys.stdout.flush()


def fetch(st, part, rel, size, mtime, dst, prog):
    """Download one file to <name>.part (carrying on from what is there), then move it into place."""
    target = os.path.join(dst, rel)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    part_file = target + '.part'
    have = os.path.getsize(part_file) if os.path.exists(part_file) else 0
    if have > size:
        os.remove(part_file)
        have = 0
    if have:
        prog.add(have, rel)
    for attempt in range(6):
        try:
            if have < size or size == 0:
                with st.open('/share/%s/%s' % (part, rel), start=have, timeout=60) as r:
                    if have and r.status != 206:      # the server ignored the range: start again
                        prog.add(-have)
                        have = 0
                        mode = 'wb'
                    else:
                        mode = 'ab' if have else 'wb'
                    with open(part_file, mode) as f:
                        while True:
                            block = r.read(CHUNK)
                            if not block:
                                break
                            f.write(block)
                            have += len(block)
                            prog.add(len(block), rel)
            if have != size:
                raise IOError('got %d of %d bytes' % (have, size))
            os.replace(part_file, target)
            os.utime(target, (mtime, mtime))
            return True
        except urllib.error.HTTPError as e:
            if e.code in (401, 429):
                raise
            if e.code == 404:
                return False                         # gone from the station since the list was made
            if e.code == 403:                        # the station refuses this file: asking again won't help
                print('\n   the station refused %s (403: its web server cannot read it, or it failed the check)' % rel)
                return False
            err = e
        except (urllib.error.URLError, OSError, ConnectionError) as e:
            err = e
        if os.path.exists(part_file):
            prog.add(os.path.getsize(part_file) - have)
            have = os.path.getsize(part_file)
        time.sleep(min(60, 5 * (attempt + 1)))
    print('\n   could not copy %s (%s); run again later' % (rel, err))
    return False


ARM64_SUB = 'Raspberry_Pi_arm64'      # the Pi set inside the images folder (2026-10-30, setup/save-images-arm64.sh)


def for_this_processor(files, machine=None):
    """Only the program images this computer can run: an Intel/AMD server takes the files at the top of the
    images folder, a Raspberry Pi (arm64) only the Pi set inside it (2026-10-30: ready for any device)."""
    import platform
    m = (machine or platform.machine()).lower()
    arm = m in ('aarch64', 'arm64')
    pre = ARM64_SUB + os.sep
    return {rel: v for rel, v in files.items() if rel.startswith(pre) == arm}


def main():
    ap = argparse.ArgumentParser(description='Copy the library, File Browser files and Recovery Kit from another station.')
    ap.add_argument('--from', dest='src', required=True, help="the other station's link address from its Share card (e.g. 169.254.37.120), or its address on a network that hands out addresses")
    ap.add_argument('--code', default=os.environ.get('SHARE_CODE', ''), help='the code from its Manager (or SHARE_CODE)')
    ap.add_argument('--check', action='store_true', help='only compare; copy nothing')
    # 6 Dec 2026: the library is no longer copied here by default.  Books are chosen one by one on the Manager
    # (Offline Resources, "Copy from another station"), where nothing starts ticked.  --parts library,... still works.
    ap.add_argument('--parts', default=','.join(p for p, _ in PARTS if p != 'library'),
                    help='library,filebrowser,recovery-kit,docker-images,speech (default: all but library)')
    ap.add_argument('--data', default='data', help="this server's data folder (default: ./data)")
    ap.add_argument('--yes', action='store_true', help='do not ask before copying')
    ap.add_argument('--all-processors', action='store_true',
                    help='program images for every kind of computer (Intel/AMD and Raspberry Pi), e.g. so a kit can '
                         'hand the Pi set on to a Pi; normally only this computer\'s own are copied')
    a = ap.parse_args()
    if not os.path.isfile('docker-compose.yml') and a.data == 'data':
        sys.exit('Run this from the folder that holds docker-compose.yml.')
    code = a.code or getpass.getpass('   Code from the other station\'s Manager (Share with a new server).\n'
                                     '   Nothing shows while you type: that is normal, the keyboard is working.\n   Code: ')
    st = Station(a.src, code)
    try:
        hi = st.hello()
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'replace')
        try:
            body = json.loads(body).get('error', body)
        except ValueError:
            pass
        sys.exit('The station refused: %s' % (body or e))
    except (urllib.error.URLError, OSError) as e:
        sys.exit('Could not reach %s (%s). Is this server on the same network? A shelter Wi-Fi is not '
                 'allowed to; use the station\'s own network or a cable.' % (st.base, getattr(e, 'reason', e)))
    print('\n== Station %s %s; the code works until %s' % (hi.get('station', '?'), hi.get('place', ''), hi.get('expires', '?')))

    want = [p for p in a.parts.split(',') if p]
    shared = hi.get('parts') or {}
    if hi.get('scope') == 'shelter':
        print('   This code shares shelter-friendly content only.')
    if 'library' not in want:
        print('   The library is chosen later, book by book: Manager, Offline Resources tab, "Copy from another station".')
    plan, total = [], 0
    for part, sub in PARTS:
        if part not in want:
            continue
        if part in shared and not shared[part].get('present', True):
            continue                     # not on that station, or not shared with this code
        dst = os.path.join(a.data, sub)
        print('   reading the list of %s ...' % part, end='', flush=True)
        files = st.listing(part)
        if part == 'docker-images' and not a.all_processors:
            files = for_this_processor(files)
        todo = missing(files, dst)
        need = sum(s for _, s, _ in todo)
        total += need
        print('\r   %-13s %8s in %6d files; to copy: %8s in %d files' % (
            part, human(sum(s for s, _ in files.values())), len(files), human(need), len(todo)))
        plan.append((part, dst, files, todo))

    log = os.path.join(a.data, 'import-data.log')
    if not a.check and total:
        os.makedirs(a.data, exist_ok=True)
        du = shutil.disk_usage(a.data)
        # the space kept for messages, the same rule as the Manager's (disk_guard.reserve_for)
        gb = float(os.environ.get('MESSAGE_RESERVE_GB', '50'))
        pct = float(os.environ.get('MESSAGE_RESERVE_PCT', '5'))
        reserve = int(max(min(gb * 1e9, du.total * 0.10), du.total * pct / 100.0))
        free = max(0, du.free - reserve)
        if os.environ.get('PULL_DATA_TEST_ROOM', '').isdigit():      # tests only: pretend the drive is this small
            free = int(os.environ['PULL_DATA_TEST_ROOM'])
        print('   Room on this server\'s data drive: %s (%s free, %s kept for messages)' % (
            human(free), human(du.free), human(reserve)))
        if total > free:
            # 24 Nov 2026: a smaller drive takes everything but the library, and the library is chosen book by book
            # on the Manager (Offline Resources, Copy from another station).
            rest = [x for x in plan if x[0] != 'library']
            rest_total = sum(sum(sz for _, sz, _ in x[3]) for x in rest)
            if rest and rest_total <= free and rest_total < total:
                print('\n   Not everything fits. Copying everything except the library (%s) now.\n'
                      '   Then choose the library books that fit on the Manager: Offline Resources tab,\n'
                      '   "Copy from another station" (a new code from the other station may be needed).\n'
                      % human(rest_total))
                plan, total = rest, rest_total
            else:
                sys.exit('Not enough room for all of it (%s to copy, %s room). Nothing copied.\n'
                         'Finish the install, then choose what fits on the Manager: Offline Resources tab, '
                         '"Copy from another station".' % (human(total), human(free)))
        if not a.yes and sys.stdin.isatty():
            mb_s = 110e6
            ans = input('Copy %s now? (about %s over a cable; much longer over Wi-Fi) [Y/n] ' % (human(total), hms(total / mb_s)))
            if ans.strip().lower().startswith('n'):
                print('Nothing copied.')
                return 0
        prog, t0 = Progress(total), time.time()
        try:
            for part, dst, files, todo in plan:
                for rel, size, mtime in todo:
                    fetch(st, part, rel, size, mtime, dst, prog)
        except urllib.error.HTTPError as e:
            print('\n   The station stopped the copy (%s): the code ran out, was stopped, or too many tries. '
                  'Get a new code and run again; it carries on.' % e.code)
        except KeyboardInterrupt:
            print('\n   Stopped. Run again to carry on.')
        print('\n   Copy time: %s' % hms(time.time() - t0))

    print('\n== Check: every file on the station is on this server with the same size')
    bad = 0
    for part, dst, files, _ in plan:
        left = missing(files, dst)
        if not left:
            print('   OK   %s: %d files, all present' % (part, len(files)))
        else:
            bad += len(left)
            print('   MISSING %s: %d file(s) missing or a different size, for example:' % (part, len(left)))
            for rel, _, _ in left[:5]:
                print('        %s' % rel)
    try:
        os.makedirs(a.data, exist_ok=True)
        with open(log, 'a', encoding='utf-8') as f:
            f.write('%s from=%s missing=%d\n' % (time.strftime('%Y-%m-%dT%H:%M:%S%z'), st.base, bad))
    except OSError:
        pass
    print('\n== %s' % ('All files present.' if not bad else
                       '%d file(s) missing: run again to copy them.' % bad))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
