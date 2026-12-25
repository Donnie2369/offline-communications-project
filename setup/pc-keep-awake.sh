#!/usr/bin/env bash
# pc-keep-awake.sh - a laptop server keeps running with its lid closed and never sleeps (31 Oct 2026, multiplatform).
#     sudo bash setup/pc-keep-awake.sh          turn it on (a few seconds)
#     sudo bash setup/pc-keep-awake.sh --undo   put it back as it was
# What it changes: one settings file /etc/systemd/logind.conf.d/kj6ttn-keep-awake.conf (lid closed = do nothing),
# and Ubuntu's sleep modes are switched off (masked).  Nothing else.  The undo list is in
# /var/backups/kj6ttn-keep-awake/UNDO.txt.  For tests: KEEPAWAKE_ROOT=<folder> writes under that folder only and
# skips systemctl.
set -uo pipefail
R="${KEEPAWAKE_ROOT:-}"
[ -n "$R" ] || [ "$(id -u)" = 0 ] || { echo "Run it with sudo:   sudo bash $0"; exit 1; }
CONF="$R/etc/systemd/logind.conf.d/kj6ttn-keep-awake.conf"
BK="$R/var/backups/kj6ttn-keep-awake"
TARGETS="sleep.target suspend.target hibernate.target hybrid-sleep.target"
sc() { [ -n "$R" ] && { echo "   (test: systemctl $*)"; return 0; }; systemctl "$@"; }
mkdir -p "$BK"
if [ "${1:-}" = --undo ]; then
    echo "Putting the lid and sleep settings back (a few seconds)"
    [ -f "$CONF" ] && mv -f "$CONF" "$BK/kj6ttn-keep-awake.conf.removed-$(date +%Y%m%d-%H%M%S)" && echo "   ok  lid setting removed (a copy is kept in $BK)"
    un=""; for t in $TARGETS; do grep -qx "$t" "$BK/masked-before.txt" 2>/dev/null || un="$un $t"; done
    # shellcheck disable=SC2086
    [ -z "$un" ] || { sc unmask $un >/dev/null 2>&1 && echo "   ok  sleep modes allowed again (as before)"; }
    sc kill -s HUP systemd-logind >/dev/null 2>&1
    echo "Done.  Closing the lid puts the laptop to sleep again (as before)."
    exit 0
fi
echo "Keeping this laptop awake with the lid closed (a few seconds)"
[ -e "$BK/UNDO.txt" ] || cat > "$BK/UNDO.txt" <<U
Undo pc-keep-awake (made $(date '+%Y-%m-%d %H:%M')):
  sudo bash ~/docker/auxcomm/setup/pc-keep-awake.sh --undo
or by hand:
  sudo rm /etc/systemd/logind.conf.d/kj6ttn-keep-awake.conf
  sudo systemctl unmask $TARGETS
  sudo systemctl restart systemd-logind      (or restart the laptop)
U
# Which sleep modes were already off before the first run (so --undo leaves those off).
if [ ! -e "$BK/masked-before.txt" ]; then
    for t in $TARGETS; do [ -n "$R" ] || [ "$(systemctl is-enabled "$t" 2>/dev/null)" != masked ] || echo "$t"; done > "$BK/masked-before.txt"
fi
mkdir -p "$(dirname "$CONF")"
[ -f "$CONF" ] && cp -p "$CONF" "$BK/kj6ttn-keep-awake.conf.before-$(date +%Y%m%d-%H%M%S)"
cat > "$CONF" <<C
# KJ6TTN server (setup/pc-keep-awake.sh): a laptop server keeps running with its lid closed.  Undo: $BK/UNDO.txt
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
HandleSuspendKey=ignore
HandleHibernateKey=ignore
IdleAction=ignore
C
echo "   ok  lid closed = keep running"
# shellcheck disable=SC2086
sc mask $TARGETS >/dev/null 2>&1 && echo "   ok  sleep modes switched off"
# logind reads its settings again on HUP (no sign-out); a restart of the laptop does it too.
sc kill -s HUP systemd-logind >/dev/null 2>&1 && echo "   ok  in effect now"
echo "Done.  To put it back:  sudo bash $(readlink -f "$0") --undo     (the list: $BK/UNDO.txt)"
echo "Keep the laptop plugged in: on battery alone it stops when the battery is flat."
