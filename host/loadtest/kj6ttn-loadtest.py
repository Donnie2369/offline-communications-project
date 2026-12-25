#!/usr/bin/env python3
"""Short, safe load test of the server itself (2026-10-22).

    python3 kj6ttn-loadtest.py            # about 3 minutes; no sudo; changes nothing
    python3 kj6ttn-loadtest.py --quick    # about 1 minute

What it does: pretends to be more and more phones at once (5, 10, 20, 40, 80) reading the home page and
random library articles, the way visitors do.  It only READS public pages, through nginx, from the server
itself, so it measures what the SERVER can do (processor, disk, programs).  The Wi-Fi is not part of it:
see the report for the Wi-Fi side.

It stops by itself:
  * after the last step, or
  * at once if the hottest part reaches 80 C (the Manager warns at 85 C), or
  * if more than 5 % of requests fail, or the slowest pages take over 5 seconds.

At the end it prints a report and saves it in your home folder (loadtest-<date>-<time>.txt and .json).
Run it when the kit is quiet (not during the fair).  Standard library only.
"""
import argparse
import glob
import http.client
import json
import os
import random
import re
import statistics
import sys
import threading
import time
import urllib.parse

HOST_HEADER = '192.168.208.83'
STOP_TEMP_C = 80.0
STOP_FAIL_RATE = 0.05
STOP_P95_S = 5.0


# ---- the server's own figures ---------------------------------------------------------------

def hottest_c(sys_root='/sys'):
    """Highest temperature any sensor reports, in C (None if none can be read)."""
    best = None
    for p in glob.glob(os.path.join(sys_root, 'class/thermal/thermal_zone*/temp')) + \
            glob.glob(os.path.join(sys_root, 'class/hwmon/hwmon*/temp*_input')):
        try:
            v = int(open(p).read().strip()) / 1000.0
        except (OSError, ValueError):
            continue
        if 0 < v < 150 and (best is None or v > best):
            best = v
    return best


def cpu_times(proc_root='/proc'):
    try:
        f = open(os.path.join(proc_root, 'stat')).readline().split()[1:]
        v = [int(x) for x in f]
        idle = v[3] + (v[4] if len(v) > 4 else 0)
        return sum(v), idle
    except (OSError, ValueError, IndexError):
        return None


def cpu_busy(a, b):
    if not a or not b or b[0] <= a[0]:
        return None
    return round(100.0 * (1 - (b[1] - a[1]) / float(b[0] - a[0])), 1)


# ---- requests ---------------------------------------------------------------------------------

class Client:
    """One pretend phone: keeps its connection open like a browser."""

    def __init__(self, host, port, timeout=15):
        self.host, self.port, self.timeout = host, port, timeout
        self.conn = None

    def get(self, path, follow=2):
        start = time.monotonic()
        size = 0
        for _ in range(follow + 1):
            if self.conn is None:
                self.conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
            try:
                self.conn.request('GET', path, headers={'Host': HOST_HEADER, 'Accept-Encoding': 'gzip',
                                                        'User-Agent': 'kj6ttn-loadtest'})
                r = self.conn.getresponse()
                body = r.read()
                size += len(body)
            except (OSError, http.client.HTTPException):
                self.close()
                return False, time.monotonic() - start, size, 0
            if r.status in (301, 302, 303, 307, 308):
                loc = r.getheader('Location') or ''
                u = urllib.parse.urlsplit(loc)
                if u.netloc and u.netloc not in (HOST_HEADER, '%s:%s' % (self.host, self.port)):
                    return True, time.monotonic() - start, size, r.status     # leaves the site: count as done
                path = (u.path or '/') + ('?' + u.query if u.query else '')
                continue
            return r.status < 400, time.monotonic() - start, size, r.status
        return True, time.monotonic() - start, size, 0

    def close(self):
        try:
            if self.conn:
                self.conn.close()
        except OSError:
            pass
        self.conn = None


def find_books(host, port, shelves):
    """Library books to read random articles from: [(shelf, book), ...]."""
    found = []
    c = Client(host, port)
    for shelf in shelves:
        c.conn = None
        try:
            c.conn = http.client.HTTPConnection(host, port, timeout=10)
            c.conn.request('GET', '/resources/%s/nojs' % shelf, headers={'Host': HOST_HEADER})
            r = c.conn.getresponse()
            html = r.read().decode('utf-8', 'replace')
        except (OSError, http.client.HTTPException):
            continue
        finally:
            c.close()
        for book in re.findall(r'/resources/%s/(?:content|viewer#)/?([A-Za-z0-9_.\-]+)' % re.escape(shelf), html):
            if (shelf, book) not in found:
                found.append((shelf, book))
    return found


def pick_path(books, mix):
    if mix == 'home' or not books:
        return '/'
    shelf, book = random.choice(books)
    return '/resources/%s/random?content=%s' % (shelf, urllib.parse.quote(book))


# ---- one step ----------------------------------------------------------------------------------

def run_step(host, port, users, seconds, books, mix, think=0.5):
    """`users` pretend phones for `seconds`.  Each waits `think` s between pages (people read)."""
    results = []
    lock = threading.Lock()
    end = time.monotonic() + seconds

    def phone():
        c = Client(host, port)
        while time.monotonic() < end:
            m = mix if mix != 'mixed' else random.choice(['home', 'library', 'library'])
            ok, t, size, status = c.get(pick_path(books, m))
            with lock:
                results.append((ok, t, size))
            time.sleep(random.uniform(0, think * 2))
        c.close()

    c0, t0 = cpu_times(), time.monotonic()
    threads = [threading.Thread(target=phone, daemon=True) for _ in range(users)]
    for th in threads:
        th.start()
    temps = []
    while any(th.is_alive() for th in threads):
        h = hottest_c()
        if h is not None:
            temps.append(h)
        if h is not None and h >= STOP_TEMP_C:
            end = time.monotonic()          # noqa: F841  (phones stop at their next page)
            break
        time.sleep(1)
    for th in threads:
        th.join(timeout=20)
    c1, t1 = cpu_times(), time.monotonic()
    return summarise(users, mix, results, t1 - t0, cpu_busy(c0, c1), temps)


def summarise(users, mix, results, elapsed, cpu, temps):
    n = len(results)
    ok = [r for r in results if r[0]]
    times = sorted(r[1] for r in ok)
    fails = n - len(ok)
    total_bytes = sum(r[2] for r in results)

    def pct(p):
        if not times:
            return None
        return round(times[min(len(times) - 1, int(p / 100.0 * len(times)))], 3)

    return {
        'users': users, 'mix': mix, 'requests': n, 'failed': fails,
        'fail_rate': round(fails / float(n), 4) if n else 0.0,
        'per_second': round(n / elapsed, 1) if elapsed > 0 else 0.0,
        'median_s': round(statistics.median(times), 3) if times else None,
        'p95_s': pct(95), 'mbit_s': round(total_bytes * 8 / elapsed / 1e6, 1) if elapsed > 0 else 0.0,
        'cpu_busy_pct': cpu, 'temp_max_c': round(max(temps), 1) if temps else None,
        'temp_start_c': round(temps[0], 1) if temps else None,
    }


def should_stop(step):
    if step['temp_max_c'] is not None and step['temp_max_c'] >= STOP_TEMP_C:
        return 'the hottest part reached %.0f C' % step['temp_max_c']
    if step['requests'] and step['fail_rate'] > STOP_FAIL_RATE:
        return '%.0f%% of pages failed' % (100 * step['fail_rate'])
    if step['p95_s'] is not None and step['p95_s'] > STOP_P95_S:
        return 'the slowest pages took %.1f s' % step['p95_s']
    return ''


def report_text(steps, stopped, books, started):
    lines = ['KJ6TTN server load test, %s' % started, '',
             'Pretend phones reading public pages through nginx on this server (Wi-Fi not included).',
             'Library books used: %d' % len(books), '',
             '%-7s %-8s %9s %8s %8s %8s %7s %6s %6s' % ('phones', 'pages', 'pages/s', 'median', 'slowest5',
                                                       'failed', 'Mbit/s', 'cpu%', 'max C'),
             '-' * 78]
    for s in steps:
        lines.append('%-7d %-8s %9.1f %7ss %7ss %8d %7.1f %6s %6s' % (
            s['users'], s['mix'], s['per_second'], s['median_s'] if s['median_s'] is not None else '-',
            s['p95_s'] if s['p95_s'] is not None else '-', s['failed'], s['mbit_s'],
            s['cpu_busy_pct'] if s['cpu_busy_pct'] is not None else '-',
            s['temp_max_c'] if s['temp_max_c'] is not None else '-'))
    lines += ['', 'Stopped early: %s' % stopped if stopped else 'Finished all steps.', '']
    good = [s for s in steps if s['fail_rate'] <= 0.01 and (s['p95_s'] or 0) <= 2.0]
    if good:
        best = max(good, key=lambda s: s['users'])
        lines.append('Comfortable up to at least %d pretend phones at once (pages under 2 s for 95 of 100, '
                     'no failures).' % best['users'])
        lines.append('Each pretend phone reads a page about every half second, much busier than a real '
                     'visitor (about one page every 20-60 s),')
        lines.append('so real people at once ~= pretend phones x 40 (rough rule of thumb).')
    lines.append('Send this file to the project team: it goes into the capacity report.')
    return '\n'.join(lines) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=80)
    ap.add_argument('--quick', action='store_true', help='fewer, shorter steps (about 1 minute)')
    ap.add_argument('--steps', default='', help='e.g. 5,10,20')
    ap.add_argument('--seconds', type=int, default=0)
    ap.add_argument('--out', default=os.path.expanduser('~'))
    a = ap.parse_args(argv)
    steps_users = [int(x) for x in (a.steps or ('5,20,40' if a.quick else '5,10,20,40,80')).split(',')]
    secs = a.seconds or (15 if a.quick else 25)
    started = time.strftime('%Y-%m-%d %H:%M')
    t = hottest_c()
    print('Load test starting (%d steps of %d s). Hottest part now: %s' % (
        len(steps_users), secs, '%.0f C' % t if t else 'unknown'))
    if t is not None and t >= STOP_TEMP_C - 10:
        print('Already at %.0f C: not starting. Let it cool first.' % t)
        return 2
    shelves = ['medical', 'reference', 'government', 'self-reliance', 'learning', 'tech']
    books = find_books(a.host, a.port, shelves)
    print('Library books found: %d' % len(books))
    steps, stopped = [], ''
    for u in steps_users:
        mix = 'mixed' if books else 'home'
        print('  %d pretend phones...' % u, end=' ', flush=True)
        s = run_step(a.host, a.port, u, secs, books, mix)
        steps.append(s)
        print('%.1f pages/s, median %ss, %d failed, %s C' % (s['per_second'], s['median_s'], s['failed'],
                                                             s['temp_max_c']))
        stopped = should_stop(s)
        if stopped:
            break
        time.sleep(5)                      # let it breathe between steps
    text = report_text(steps, stopped, books, started)
    print('\n' + text)
    stamp = time.strftime('%Y%m%d-%H%M')
    try:
        open(os.path.join(a.out, 'loadtest-%s.txt' % stamp), 'w').write(text)
        json.dump({'started': started, 'steps': steps, 'stopped': stopped, 'books': len(books)},
                  open(os.path.join(a.out, 'loadtest-%s.json' % stamp), 'w'), indent=1)
        print('Saved: %s' % os.path.join(a.out, 'loadtest-%s.txt' % stamp))
    except OSError as e:
        print('Could not save the report: %s' % e)
    return 0


if __name__ == '__main__':
    sys.exit(main())
