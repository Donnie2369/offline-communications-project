#!/usr/bin/env python3
"""helpers_stamp.py - is this server's set of helpers on Ubuntu itself up to date? (22 Nov 2026)

The helpers (USB sticks, Restart and Shut down, the clock, Install now, Make a boot stick) are copied onto Ubuntu
by `bash setup/setup.sh host`, which needs the password.  Install now runs as the station's user, so it can't
replace them: after an update that changes one of them, the old one kept running and nobody could tell (the
19 Nov QTH run: a boot stick made with no log level).  Now each side leaves a fingerprint of the helper files:

    python3 setup/helpers_stamp.py installed SUB    after setup.sh host put the helpers in
    python3 setup/helpers_stamp.py wanted SUB       after any update (the program's own copy)
    python3 setup/helpers_stamp.py check SUB        one line to say when they differ
    python3 setup/helpers_stamp.py ask-upkeep SUB   after an update: tell upkeep, so it brings new helpers and starts the install files now
    python3 setup/helpers_stamp.py show APP         print this program's fingerprint

SUB is the data folder's forms/submissions.  The Manager compares the two (manager/helpers.json) and, when they
differ, shows the one line to type at the server.  Nothing here changes the computer.
"""
import hashlib
import json
import os
import sys
import time

# the files setup.sh host installs (folders under host/, and two single files); tests and caches left out
FOLDERS = ('usb', 'usb-eject', 'usb-label', 'usb-light', 'timewatch', 'power', 'reset-admin', 'bootstick-writer',
           'clocksave', 'chrony', 'journal', 'update', 'fairlog', 'upkeep', 'stationlink', 'wifi-switch', 'sensors')
FILES = ('setup/release_verify.py', 'winlink_forms/release-keys.pub')


def fingerprint(app):
    h = hashlib.sha256()
    paths = []
    for d in FOLDERS:
        top = os.path.join(app, 'host', d)
        for root, dirs, files in os.walk(top):
            dirs[:] = sorted(x for x in dirs if x not in ('tests', '__pycache__'))
            for f in sorted(files):
                if not f.endswith('.pyc'):
                    paths.append(os.path.join(root, f))
    paths += [os.path.join(app, f) for f in FILES]
    for p in sorted(paths):
        try:
            with open(p, 'rb') as fh:
                data = fh.read()
        except OSError:
            continue
        h.update(os.path.relpath(p, app).encode() + b'\0' + hashlib.sha256(data).digest())
    return h.hexdigest()[:16]


def _record(sub, key, value):
    path = os.path.join(sub, 'manager', 'helpers.json')
    try:
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
        if not isinstance(d, dict):
            d = {}
    except (OSError, ValueError):
        d = {}
    d[key] = value
    d[key + '_at'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'w', encoding='utf-8') as fh:
        json.dump(d, fh)
    os.replace(path + '.tmp', path)


def state(sub):
    """'ok', 'old' (installed differs from wanted), 'never' (no record of setup.sh host yet) or '' (nothing known)."""
    try:
        with open(os.path.join(sub, 'manager', 'helpers.json'), encoding='utf-8') as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return ''
    if not isinstance(d, dict) or not d.get('wanted'):
        return ''
    if not d.get('installed'):
        return 'never'
    return 'ok' if d['installed'] == d['wanted'] else 'old'


def main(argv):
    app = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if len(argv) >= 2 and argv[0] in ('installed', 'wanted'):
        _record(argv[1], argv[0], fingerprint(app))
        return 0
    if len(argv) >= 2 and argv[0] == 'check':
        s = state(argv[1])
        if s in ('old', 'never'):
            print('The helpers on Ubuntu itself (USB sticks, Restart and Shut down, clock, Make a boot stick) are older '
                  'than this version. At the server, type: cd %s && bash setup/setup.sh host' % app)
        return 0
    if len(argv) >= 2 and argv[0] == 'ask-upkeep':
        # 17 Dec 2026: straight after an update, ask the root upkeep helper to bring the new helpers now (its
        # kj6ttn-upkeep.path starts it within seconds) instead of at its next hourly run.  13 Dec: the go box got the
        # station link only an hour after its update, so the first copy timed out.
        # 25 Dec 2026: with the helpers current it still says an update just ended, so the install files for a new server
        # start as soon as the update and the Recovery Kit are done, not at the next hourly run.
        s = state(argv[1])
        if not s:
            return 0
        old = s in ('old', 'never')
        action = 'helpers' if old else 'updated'
        folder = os.path.join(argv[1], 'manager', 'upkeep', 'requests')
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, '%d-%s.json' % (int(time.time() * 1000), action))
            with open(path + '.tmp', 'w', encoding='utf-8') as fh:
                json.dump({'action': action, 'by': 'update'}, fh)
            os.replace(path + '.tmp', path)
            if not old:
                return 0
            print('The helpers on Ubuntu itself are older than this version: the station is bringing them now (a few '
                  'minutes, no typing). If the System tab still says so in an hour, at the server type: '
                  'cd %s && bash setup/setup.sh host' % app)
        except OSError:
            if not old:
                return 0
            print('The helpers on Ubuntu itself (USB sticks, Restart and Shut down, clock, Make a boot stick) are older '
                  'than this version. The station brings them within the hour, or at the server type: '
                  'cd %s && bash setup/setup.sh host' % app)
        return 0
    if argv and argv[0] == 'show':
        print(fingerprint(argv[1] if len(argv) > 1 else app))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
