#!/usr/bin/env python3
"""KJ6TTN time watch (2026-10-18, phase 2 of project note time-plan-20261018.md).

Runs on the server itself (not in Docker) as root, every minute (systemd timer) and whenever the
Manager leaves a request (systemd path unit).  It only reads chrony, except for three actions an
admin can ask for on the Manager:

    accept   "Accept the new time": restart chrony, so its first update may correct a big error
             that the 5-second guard rail (maxchange) is refusing.
    gps_off  "Stop using GPS":  chronyc selectopts GPS +noselect
    gps_on   "Use GPS again":   chronyc selectopts GPS -noselect
    check    look again now (no change)

It writes the same status file to two places:
    <data>/forms/submissions/manager/time/status.json   (the Manager's Kit clock card and banner)
    <data>/info/time/status.json                         (the public World Clock page)
and keeps a short event log (<manager>/time/events.jsonl) and its own memory
(/var/lib/kj6ttn-timewatch/state.json).

Alarms (level: '' ok, 'yellow', 'red'):
    chrony_down     chrony is not running                                        red
    refused_jump    chrony refused a correction over the 5 s limit (last hour)   red
    gps_held        GPS disagreed with the internet servers, so it was switched
                    off automatically (until "Use GPS again")                     red
    gps_disagree    GPS and the internet servers differ by more than 0.5 s       red (and auto hold)
    holdover        no time source; running on its own clock since ...           yellow (red if the
                                                                                  estimated error > 2 s)
    few_nts         internet servers reachable but fewer than 2 authenticated    yellow
    falseticker     a source disagrees with the others and is being ignored     yellow
Every check is wrapped so one failure never stops the status file being written.
"""

import glob
import json
import os
import re
import shlex
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

DATA = os.environ.get('TIMEWATCH_DATA', '/home/kj6ttn/docker/auxcomm/data')
MANAGER_DIR = os.path.join(DATA, 'forms', 'submissions', 'manager', 'time')
PUBLIC_DIR = os.path.join(DATA, 'info', 'time')
STATE_DIR = os.environ.get('TIMEWATCH_STATE', '/var/lib/kj6ttn-timewatch')
# 8 Nov 2026: Ubuntu leaves this file when installed updates need a restart to finish (a new kernel, systemd...).
REBOOT_FLAG = os.environ.get('TIMEWATCH_REBOOT_FLAG', '/var/run/reboot-required')


def restart_needed() -> dict:
    """{'needed': bool, 'since': iso, 'packages': [...]} for the Manager's Restart card (read only; nothing changes)."""
    try:
        since = now_iso(os.path.getmtime(REBOOT_FLAG))
    except OSError:
        return {'needed': False}
    pkgs = []
    try:
        with open(REBOOT_FLAG + '.pkgs', encoding='utf-8', errors='replace') as f:
            pkgs = sorted({ln.strip() for ln in f if ln.strip()})[:20]
    except OSError:
        pass
    return {'needed': True, 'since': since, 'packages': pkgs}
CHRONYC = shlex.split(os.environ.get('TIMEWATCH_CHRONYC', 'chronyc'))
JOURNAL = shlex.split(os.environ.get('TIMEWATCH_JOURNAL', 'journalctl -u chrony -o short-iso --no-pager'))
SYSTEMCTL = shlex.split(os.environ.get('TIMEWATCH_SYSTEMCTL', 'systemctl'))
DATE = shlex.split(os.environ.get('TIMEWATCH_DATE', 'date'))
HWCLOCK = shlex.split(os.environ.get('TIMEWATCH_HWCLOCK', 'hwclock'))

GPS_REFID = 'GPS'
GPS_LIMIT = 0.5            # seconds GPS may differ from the internet servers
REFUSED_HOLD = 3600        # keep the "refused a jump" alarm this long after the last one
HOLDOVER_RED = 2.0         # estimated error (s) that turns holdover red
EVENTS_KEEP = 200
ACTIONS = ('accept', 'gps_off', 'gps_on', 'check', 'set')
SET_MAX_SECONDS = 20 * 366 * 86400   # the Manager refuses more; checked again here
SET_MAX_AGE = 600                    # a request older than 10 minutes is dropped (the admin may have left)


def now_iso(t=None) -> str:
    return datetime.fromtimestamp(t if t is not None else time.time(), timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def run(cmd, timeout=10):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)


def chronyc(*args):
    rc, out = run(CHRONYC + list(args))
    return out if rc == 0 else ''


def read_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _no_links(folder) -> None:
    """Security check 2026-10-19: this runs as root and writes into folders that Docker containers can
    write too.  Refuse a folder that is (or sits under) a link, so nothing can steer root's writes onto
    other files of the system."""
    p = os.path.abspath(folder)
    stop = {os.path.abspath(DATA), os.path.abspath(STATE_DIR), '/'}
    while p not in stop:
        if os.path.islink(p):
            raise OSError('refusing a linked folder: %s' % p)
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent


def safe_open(path, mode):
    """Open a file for writing ('w' or 'a') without following links."""
    _no_links(os.path.dirname(path))
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0) | (os.O_APPEND if mode == 'a' else os.O_TRUNC)
    return os.fdopen(os.open(path, flags, 0o644), mode, encoding='utf-8')


def write_json(path, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    try:
        if os.path.islink(tmp):
            os.remove(tmp)
    except OSError:
        pass
    with safe_open(tmp, 'w') as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


# --- reading chrony ----------------------------------------------------------------------

def parse_tracking(text):
    """chronyc -c tracking: refid,refname,stratum,reftime,systime,lastoff,rmsoff,freq,resid,skew,
    rootdelay,rootdisp,interval,leap.  systime < 0 means the system clock is ahead of NTP time."""
    f = (text.strip().splitlines() or [''])[0].split(',')
    if len(f) < 14:
        return None
    try:
        return {'refid': f[0], 'ref': f[1], 'stratum': int(f[2]), 'reftime': float(f[3]),
                'fast_by': -float(f[4]), 'last_offset': float(f[5]), 'rms_offset': float(f[6]),
                'freq_ppm': -float(f[7]), 'skew_ppm': float(f[9]), 'root_delay': float(f[10]),
                'root_disp': float(f[11]), 'leap': f[13]}
    except ValueError:
        return None


def parse_sources(text):
    """chronyc -c -N sources: mode,state,name,stratum,poll,reach(octal),lastrx,adj,measured,error."""
    out = []
    for line in text.strip().splitlines():
        f = line.split(',')
        if len(f) < 10:
            continue
        try:
            reach = int(f[5], 8)
        except ValueError:
            reach = 0
        try:
            lastrx = int(f[6])
        except ValueError:
            lastrx = None
        out.append({'mode': 'refclock' if f[0] == '#' else ('peer' if f[0] == '=' else 'server'),
                    'state': f[1], 'name': f[2], 'stratum': int(f[3]) if f[3].isdigit() else None,
                    'reach_pct': round(100 * bin(reach).count('1') / 8),
                    'last_rx': None if lastrx is None or lastrx >= 4294967295 else lastrx,
                    'offset': float(f[7]), 'error': float(f[9])})
    return out


def parse_authdata(text):
    """chronyc -c -N authdata: name,mode,keyid,type,klen,last,atmp,nak,cook,clen."""
    nts = {}
    for line in text.strip().splitlines():
        f = line.split(',')
        if len(f) >= 9:
            try:
                nts[f[0]] = f[1] == 'NTS' and int(f[8]) > 0
            except ValueError:
                nts[f[0]] = False
    return nts


def parse_selectdata(text):
    """chronyc -c -N selectdata: state,name,type,user options...,  'N' among the option columns =
    noselect (set in the config or by selectopts)."""
    held = {}
    for line in text.strip().splitlines():
        f = line.split(',')
        if len(f) >= 13:
            held[f[1]] = 'N' in f[3:13]
    return held


def chrony_running() -> bool:
    rc, out = run(SYSTEMCTL + ['is-active', 'chrony'])
    return out.strip() == 'active'


def journal_since(seconds):
    rc, out = run(JOURNAL + ['--since=-%ds' % int(seconds)])
    return out if rc == 0 else ''


REFUSED_RE = re.compile(r'Adjustment of ([-+]?[0-9.]+) seconds exceeds the allowed maximum', re.I)
STEPPED_RE = re.compile(r'System clock was stepped by ([-+]?[0-9.]+) seconds', re.I)
WRONG_RE = re.compile(r'System clock wrong by ([-+]?[0-9.]+) seconds', re.I)


# --- the watch ---------------------------------------------------------------------------

class Watch:
    def __init__(self):
        self.state = read_json(os.path.join(STATE_DIR, 'state.json'), {})
        self.new_events = []

    def event(self, level, text):
        row = {'at': now_iso(), 'level': level, 'text': text}
        self.new_events.append(row)
        try:
            os.makedirs(MANAGER_DIR, exist_ok=True)
            with safe_open(os.path.join(MANAGER_DIR, 'events.jsonl'), 'a') as f:
                f.write(json.dumps(row) + '\n')
        except OSError:
            pass

    def recent_events(self, n=20):
        try:
            with open(os.path.join(MANAGER_DIR, 'events.jsonl'), encoding='utf-8') as f:
                lines = f.readlines()
        except OSError:
            return []
        if len(lines) > EVENTS_KEEP:            # keep the file short
            try:
                with safe_open(os.path.join(MANAGER_DIR, 'events.jsonl'), 'w') as f:
                    f.writelines(lines[-EVENTS_KEEP:])
            except OSError:
                pass
        out = []
        for line in lines[-n:]:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return list(reversed(out))

    # requests from the Manager
    def take_requests(self):
        folder = os.path.join(MANAGER_DIR, 'requests')
        for path in sorted(glob.glob(os.path.join(folder, '*.json'))):
            req = read_json(path, {})
            try:
                os.remove(path)
            except OSError:
                pass
            action = req.get('action') if isinstance(req, dict) else None
            by = str(req.get('by', ''))[:40] if isinstance(req, dict) else ''
            if action not in ACTIONS:
                continue
            if action == 'accept':
                rc, _ = run(SYSTEMCTL + ['restart', 'chrony'], timeout=30)
                self.state['refused_last'] = 0
                self.event('info' if rc == 0 else 'red',
                           ('Accepted the new time: chrony restarted (by %s). Its first update may now '
                            'correct the clock.' % by) if rc == 0 else 'Accept the new time: chrony did not restart.')
                time.sleep(3)
            elif action == 'set':
                # 30 Oct 2026: "Set the server clock to this device's time" (admin, after ticking "I checked").
                # The request holds the difference phone - server when it was made, so the wait doesn't matter.
                try:
                    offset = float(req.get('offset'))
                    made = float(req.get('made_epoch'))
                except (TypeError, ValueError):
                    self.event('yellow', 'A request to set the clock was not understood; nothing changed.')
                    continue
                if offset != offset or abs(offset) > SET_MAX_SECONDS or not (0 <= time.time() - made < SET_MAX_AGE):
                    self.event('yellow', 'A request to set the clock (by %s) was out of date or out of range; '
                                         'nothing changed.' % by)
                    continue
                before = time.time()
                target = before + offset
                rc, out = run(DATE + ['-u', '-s', '@%.3f' % target], timeout=10)
                if rc == 0:
                    hrc, _ = run(HWCLOCK + ['--systohc'], timeout=15)   # keep it through a restart (clock chip)
                    self.state['refused_last'] = 0
                    self.event('info' if hrc == 0 else 'yellow',
                               'Clock set by %s %s: moved %+.0f s (from %s to %s UTC).%s'
                               % (by, 'to a time typed by hand' if req.get('how') == 'hand' else 'to the time on their device',
                                  offset, now_iso(before), now_iso(target),
                                  '' if hrc == 0 else ' Not saved to the clock chip: after a restart, check it again.'))
                else:
                    self.event('red', 'Setting the clock (by %s) failed: %s' % (by, (out or '').strip()[:120]))
            elif action in ('gps_off', 'gps_on'):
                ok = bool(chronyc('selectopts', GPS_REFID, '+noselect' if action == 'gps_off' else '-noselect'))
                self.state['gps_held'] = action == 'gps_off'
                self.state['gps_held_auto'] = False
                self.event('info' if ok else 'yellow',
                           ('GPS switched off by %s; the server keeps its own steady clock.' if action == 'gps_off'
                            else 'GPS switched back on by %s.') % by if ok else
                           'Could not change the GPS setting (no GPS source configured?).')

    def check_journal(self, alarms):
        last = self.state.get('journal_at', 0)
        span = max(70, min(3600, time.time() - last + 10)) if last else 3600
        text = journal_since(span)
        self.state['journal_at'] = time.time()
        seen = set(self.state.get('journal_seen', []))
        keep = []
        for line in text.splitlines():
            key = line[:60]
            m = REFUSED_RE.search(line)
            s = STEPPED_RE.search(line) or WRONG_RE.search(line)
            if not (m or s):
                continue
            keep.append(key)
            if key in seen:
                continue
            if m:
                self.state['refused_last'] = time.time()
                self.state['refused_by'] = float(m.group(1))
                self.event('red', 'A time source wanted to move the clock by %+.1f s; refused (limit 5 s).'
                           % float(m.group(1)))
            elif s and STEPPED_RE.search(line):
                self.event('yellow', 'The clock was stepped by %+.3f s.' % float(s.group(1)))
        self.state['journal_seen'] = keep[-50:]
        if time.time() - self.state.get('refused_last', 0) < REFUSED_HOLD:
            alarms.append(('red', 'refused_jump',
                           'A time source wanted to move the clock by %+.1f s and was refused (limit 5 s). '
                           'Check the time against WWV; if the server is wrong, press "Accept the new time".'
                           % self.state.get('refused_by', 0)))

    def build(self):
        alarms = []
        st = {'updated': now_iso(), 'updated_epoch': round(time.time(), 3), 'host_time_ok': True}
        running = chrony_running()
        st['chrony_running'] = running
        if not running:
            alarms.append(('red', 'chrony_down', 'The time service (chrony) is not running: the kit has no clock '
                                                 'server. Restart the server or run: sudo systemctl start chrony'))
        tr = parse_tracking(chronyc('-c', 'tracking')) if running else None
        srcs = parse_sources(chronyc('-c', '-N', 'sources')) if running else []
        nts = parse_authdata(chronyc('-c', '-N', 'authdata')) if running else {}
        held = parse_selectdata(chronyc('-c', '-N', 'selectdata')) if running else {}
        for s in srcs:
            s['nts'] = bool(nts.get(s['name']))
            s['held'] = bool(held.get(s['name']))
            s['selected'] = s['state'] == '*'
            s['kind'] = 'gps' if s['mode'] == 'refclock' and s['name'].upper().startswith(GPS_REFID) else \
                        ('refclock' if s['mode'] == 'refclock' else 'internet')
        st['sources'] = srcs

        synced = bool(tr) and tr['leap'] != 'Not synchronised' and any(s['selected'] for s in srcs)
        st['synced'] = synced
        if tr:
            est = abs(tr['fast_by']) + tr['root_delay'] / 2 + tr['root_disp']
            st.update({'stratum': tr['stratum'], 'ref': tr['ref'], 'leap': tr['leap'],
                       'fast_by': round(tr['fast_by'], 6), 'est_error': round(est, 6),
                       'freq_ppm': round(tr['freq_ppm'], 3),
                       'last_update_ago': round(max(0, time.time() - tr['reftime'])) if tr['reftime'] > 0 else None})
        sel = next((s for s in srcs if s['selected']), None)
        st['source_kind'] = (sel['kind'] if sel else ('own' if running else 'none'))
        st['source_name'] = sel['name'] if sel else ''

        # holdover
        if running and not synced:
            if not self.state.get('holdover_since'):
                self.state['holdover_since'] = time.time()
                self.event('yellow', 'No time source: the server is running on its own clock.')
            since = self.state['holdover_since']
            est = st.get('est_error')
            lvl = 'red' if est is not None and est > HOLDOVER_RED else 'yellow'
            alarms.append((lvl, 'holdover', 'No time source: running on the server\'s own clock since %s UTC%s.'
                           % (now_iso(since)[11:16], (', may be off by about %.1f s' % est) if est is not None else '')))
        elif synced and self.state.get('holdover_since'):
            self.event('info', 'Time source back (%s); holdover ended.' % st['source_name'])
            self.state['holdover_since'] = None
        st['holdover_since'] = now_iso(self.state['holdover_since']) if self.state.get('holdover_since') else None

        # internet sources and authentication
        inet = [s for s in srcs if s['kind'] == 'internet']
        reachable = [s for s in inet if s['reach_pct'] > 0]
        st['nts_count'] = sum(1 for s in reachable if s['nts'])
        st['agree_count'] = sum(1 for s in srcs if s['state'] in ('*', '+'))
        if reachable and st['nts_count'] < 2:
            alarms.append(('yellow', 'few_nts', 'Only %d of the internet time servers is authenticated (NTS); '
                                                'normally several are.' % st['nts_count']))
        bad = [s['name'] for s in srcs if s['state'] == 'x' and s['kind'] != 'gps']
        if bad:
            alarms.append(('yellow', 'falseticker', 'Ignoring %s: disagrees with the other time sources.' % ', '.join(bad)))

        # GPS
        gps = next((s for s in srcs if s['kind'] == 'gps'), None)
        g = {'present': bool(gps)}
        if gps:
            good_inet = [s['offset'] for s in inet if s['state'] in ('*', '+', '-') and s['reach_pct'] > 0]
            diff = (gps['offset'] - statistics.median(good_inet)) if len(good_inet) >= 2 and gps['reach_pct'] > 0 else None
            g.update({'used': gps['state'] in ('*', '+'), 'held': gps['held'], 'reach_pct': gps['reach_pct'],
                      'vs_internet': round(diff, 4) if diff is not None else None})
            if diff is not None and abs(diff) > GPS_LIMIT and not gps['held']:
                if chronyc('selectopts', GPS_REFID, '+noselect'):
                    self.state['gps_held'] = True
                    self.state['gps_held_auto'] = True
                    g['held'] = True
                    self.event('red', 'GPS differed from the internet time servers by %+.2f s: switched off '
                                      'automatically. The server keeps its own steady clock.' % diff)
            if g['held'] or self.state.get('gps_held'):
                alarms.append(('red', 'gps_held',
                               'GPS is switched off%s. Check the time against WWV, then press "Use GPS again" '
                               'when GPS agrees.' % (' (it disagreed with the internet servers)'
                                                     if self.state.get('gps_held_auto') else '')))
        st['gps'] = g

        order = {'red': 2, 'yellow': 1}
        alarms.sort(key=lambda a: -order.get(a[0], 0))
        st['alarms'] = [{'level': l, 'code': c, 'text': t} for l, c, t in alarms]
        st['level'] = alarms[0][0] if alarms else ''
        return st

    def main(self):
        try:
            self.take_requests()
        except Exception as e:          # never stop the status file
            self.event('yellow', 'Time watch: a request failed (%s).' % e)
        try:
            st = self.build()
            alarms = st['alarms']
        except Exception as e:
            st = {'updated': now_iso(), 'updated_epoch': round(time.time(), 3), 'level': 'yellow',
                  'alarms': [{'level': 'yellow', 'code': 'watch_error', 'text': 'Time watch could not read chrony: %s' % e}],
                  'sources': [], 'gps': {'present': False}}
            alarms = st['alarms']
        try:
            extra = []
            self.check_journal(extra)
            if extra:
                st['alarms'] = [{'level': l, 'code': c, 'text': t} for l, c, t in extra] + alarms
                st['level'] = 'red'
        except Exception:
            pass
        st['events'] = self.recent_events(20)
        try:
            st['restart_needed'] = restart_needed()
        except Exception:
            pass
        write_json(os.path.join(MANAGER_DIR, 'status.json'), st)
        public = {k: v for k, v in st.items() if k not in ('events', 'restart_needed')}   # restart info: Manager only
        write_json(os.path.join(PUBLIC_DIR, 'status.json'), public)
        # The Manager (in Docker, as root) drops requests here.  2026-10-19: no chmod any more (a chmod
        # by root inside a folder containers can change could be steered onto system folders).
        if not os.path.islink(os.path.join(MANAGER_DIR, 'requests')):
            os.makedirs(os.path.join(MANAGER_DIR, 'requests'), exist_ok=True)
        write_json(os.path.join(STATE_DIR, 'state.json'), self.state)
        return st


if __name__ == '__main__':
    out = Watch().main()
    if '-v' in sys.argv:
        print(json.dumps(out, indent=1))
