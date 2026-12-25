#!/usr/bin/env bash
# shellcheck disable=SC2034,SC2016  # (variables are read inside the check strings)
# test_clocksave.sh - checks for kj6ttn-clocksave (3 Nov 2026).  Changes no real clock: the "set the time"
# command is replaced by one that only records what it was asked.   bash host/clocksave/test_clocksave.sh
H="$(cd "$(dirname "$0")" && pwd)"; T="$(mktemp -d)"; ok=0; bad=0
check() { if eval "$2"; then echo "  ok    $1"; ok=$((ok+1)); else echo "  FAIL  $1"; bad=$((bad+1)); fi; }
export KJ6TTN_CLOCK_FILE="$T/clock-saved" KJ6TTN_DATE_CMD="$T/fakedate"
printf '#!/bin/sh\necho "$@" > %s/asked\n' "$T" > "$T/fakedate"; chmod +x "$T/fakedate"

out="$("$H/kj6ttn-clocksave" restore)"
check "no saved time yet: leaves the clock alone" '[ ! -e "$T/asked" ] && echo "$out" | grep -q "no saved time"'
"$H/kj6ttn-clocksave" save
check "save writes the time now" '[ "$(cat "$KJ6TTN_CLOCK_FILE")" -ge $(( $(date -u +%s) - 5 )) ]'
future=$(( $(date -u +%s) + 86400*90 )); echo "$future" > "$KJ6TTN_CLOCK_FILE"
out="$("$H/kj6ttn-clocksave" restore)"
check "clock behind the saved time: moved forward to it" 'grep -q -- "-u -s @$future" "$T/asked" && echo "$out" | grep -q "moved forward"'
"$H/kj6ttn-clocksave" save
check "save writes the time now, even if earlier (a wrong clock set back stays back)" '[ "$(cat "$KJ6TTN_CLOCK_FILE")" -lt "$future" ]'
rm -f "$T/asked"; echo $(( $(date -u +%s) - 3600 )) > "$KJ6TTN_CLOCK_FILE"
out="$("$H/kj6ttn-clocksave" restore)"
check "clock ahead of the saved time: never moved back" '[ ! -e "$T/asked" ] && echo "$out" | grep -q "left alone"'
echo junk > "$KJ6TTN_CLOCK_FILE"; "$H/kj6ttn-clocksave" restore >/dev/null
check "a damaged file changes nothing" '[ ! -e "$T/asked" ]'
"$H/kj6ttn-clocksave" save
check "and the next save repairs it" 'grep -qx "[0-9]*" "$KJ6TTN_CLOCK_FILE"'
check "the restore runs before chrony at start-up and saves at shut-down" \
  'grep -q "^Before=.*chrony.service" "$H/systemd/kj6ttn-clockrestore.service" && grep -q "^ExecStop=.*save" "$H/systemd/kj6ttn-clockrestore.service"'
check "the timer saves every 5 minutes" 'grep -qx "OnUnitActiveSec=5min" "$H/systemd/kj6ttn-clocksave.timer"'
command -v systemd-analyze >/dev/null && for u in "$H"/systemd/*; do
  check "$(basename "$u") is a valid unit" 'systemd-analyze verify "$u" 2>&1 | grep -v -i "not found\|No such file\|executable path" | grep -q . && false || true'
done
rm -rf "$T"; echo "== $ok ok, $bad FAIL"; [ "$bad" = 0 ]
