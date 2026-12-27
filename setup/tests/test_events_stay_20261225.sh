#!/usr/bin/env bash
# test_events_stay_20261225.sh - a new station never starts with another station's event (25 Dec 2026: the Trailer showed
# the go box's), and an empty library shelf waits instead of stopping.      bash setup/tests/test_events_stay_20261225.sh
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail=0; check() { local n="$1"; shift; if "$@"; then echo "  ok    $n"; else echo "  FAIL  $n"; fail=1; fi; }
# an older kit-settings file that still holds an event
mkdir -p "$T/kit/grav/user/pages/01.current-events/upd-20261220-100000-aaaaaa" "$T/kit/grav/user/pages/04.weather" "$T/kit/info"
echo 'title: "Current Event - Flying Flags"' > "$T/kit/grav/user/pages/01.current-events/modular.md"
echo post > "$T/kit/grav/user/pages/01.current-events/upd-20261220-100000-aaaaaa/default.md"
echo w > "$T/kit/grav/user/pages/04.weather/default.md"
mkdir -p "$T/kit/grav/user/pages/05.current-aux-comm-communications-plan"
echo "Call Sign W1OTHER GPS Position" > "$T/kit/grav/user/pages/05.current-aux-comm-communications-plan/default.md"
tar czf "$T/kit-settings-20261220.tar.gz" -C "$T/kit" grav info
fn="$(sed -n '/^start_settings() {/,/^}/p' "$REPO/setup/setup.sh")"
check "start_settings found" test -n "$fn"
APP="$T/app"; HOME="$T"; mkdir -p "$APP/site" "$APP/nginx"; cp -r "$REPO/site/grav-user" "$REPO/site/info" "$APP/site/"; cp "$REPO/nginx/nginx.conf" "$APP/nginx/"
note() { :; }; say() { :; }; sudo() { "$@"; }
eval "$fn"
SETUP_KIT_SETTINGS="$T/kit-settings-20261220.tar.gz" start_settings >/dev/null 2>&1
P="$APP/data/grav/user/pages/01.current-events"
check "the other station's posts did not come" test ! -e "$P/upd-20261220-100000-aaaaaa"
check "the standard Current Event page is there" grep -q 'Current Event - None' "$P/modular.md"
check "the other pages came" test -f "$APP/data/grav/user/pages/04.weather/default.md"
echo 'title: "Current Event - Ours"' > "$P/modular.md"
SETUP_KIT_SETTINGS="$T/kit-settings-20261220.tar.gz" start_settings >/dev/null 2>&1
check "a station's own event is kept when setup runs again" grep -q Ours "$P/modular.md"
CP="$APP/data/grav/user/pages/05.current-aux-comm-communications-plan/default.md"   # 26 Dec 2026
check "the other station's communications plan did not come" bash -c '! grep -rq W1OTHER "$1"' _ "$APP/data"
check "the plan page is there, not filled in" grep -q "has not been filled in yet" "$CP"
echo ours > "$CP"; SETUP_KIT_SETTINGS="$T/kit-settings-20261220.tar.gz" start_settings >/dev/null 2>&1
check "a station's own plan is kept when setup runs again" grep -qx ours "$CP"
check "make-kit-settings.sh leaves the plan out" grep -q "exclude='grav/user/pages/\*communications-plan'" "$REPO/setup/make-kit-settings.sh"
check "make-kit-settings.sh leaves the event out" grep -q "exclude='grav/user/pages/01.current-events/\*'" "$REPO/setup/make-kit-settings.sh"
# every shelf waits for its first book, then runs the image's own start script with the same words
python3 - "$REPO/docker-compose.yml" "$T" <<'PY' || fail=1
import os, subprocess, sys, time, yaml
d = yaml.safe_load(open(sys.argv[1]))['services']
sh = [v for k, v in d.items() if k.startswith('kiwix-shelf-')]
ok = len(sh) == 10 and all(v['entrypoint'] == sh[0]['entrypoint'] and v['command'][-1] == '*.zim' for v in sh)
print('  %s  all ten shelves have the wait' % ('ok  ' if ok else 'FAIL'))
data = os.path.join(sys.argv[2], 'shelf'); os.makedirs(data)
start = os.path.join(sys.argv[2], 'start.sh'); open(start, 'w').write('#!/bin/sh\necho "[$1] [$2]"\n'); os.chmod(start, 0o755)
script = sh[0]['entrypoint'][4].replace('$$', '$').replace('/data', data).replace('/usr/local/bin/start.sh', start).replace('sleep 20', 'sleep 0.2')
p = subprocess.Popen(['/bin/sh', '-c', script, 'shelf'] + sh[0]['command'], stdout=subprocess.PIPE, text=True)
time.sleep(1); waiting = p.poll() is None
open(os.path.join(data, 'a.zim'), 'w').close()
out = p.communicate(timeout=10)[0].strip()
good = waiting and out == '[%s] [*.zim]' % sh[0]['command'][0]
print('  %s  waits with no book, then starts with the same words' % ('ok  ' if good else 'FAIL'), '' if good else out)
sys.exit(0 if ok and good else 1)
PY
[ $fail = 0 ] && echo "ALL PASSED" || echo "FAILED"; exit $fail
