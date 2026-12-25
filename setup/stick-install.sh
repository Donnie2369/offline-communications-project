#!/usr/bin/env bash
# install.sh on a KJ6TTN offline install stick (setup/stick-install.sh in the project, 31 Oct 2026, branch multiplatform).
# One installer for every kind of stick: the PC stick (KJ6TTN-PC-INSTALL, Intel/AMD computers, also Ubuntu inside
# Windows) made by make-pc-stick.sh, and later the Pi stick.  The file STICK-KIND on the stick says which.
# (The Pi stick of 30-31 Oct still carries its own pi-stick-install.sh; it is unchanged.)
#
# Installs the KJ6TTN server with NO network.  On the computer, signed in as your own user (not root):
#     sudo mount -L KJ6TTN /mnt          (the stick is named KJ6TTN; or: sudo mount /dev/sdb1 /mnt)
#     bash /mnt/KJ6TTN-PC-INSTALL/install.sh
# Seven steps, about 20 to 40 minutes; a line always shows what it is doing.  Run it again any time: what is done
# is skipped.  The stick is only read, never changed.  Then it starts the server's own setup questions (setup.sh).
#
# For tests only: STICK_TEST=1 changes nothing outside STICK_TEST_DEST (no sudo, apt, Docker or tmux);
# STICK_TEST_ARCH pretends to be another processor.
set -uo pipefail
S="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
TEST="${STICK_TEST:-}"
DEST="${STICK_TEST_DEST:-$HOME/docker/auxcomm}"
KIND="$(awk 'NR==1{print $1}' "$S/STICK-KIND" 2>/dev/null)"; KIND="${KIND:-pi}"
case "$KIND" in
    pc) WANT_ARCH=x86_64;  WHAT="an Intel or AMD computer (amd64)"; IMG_SUB="";;
    pi) WANT_ARCH=aarch64; WHAT="a Raspberry Pi or other arm64 computer"; IMG_SUB=/Raspberry_Pi_arm64;;
    *)  echo "STOPPED: this stick's STICK-KIND file says '$KIND' (expected pc or pi).  Make the stick again."; exit 1;;
esac
PROG="$S/programs"; [ -d "$PROG" ] || PROG="$S/pi-programs"
IMG_REL=data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images$IMG_SUB
INST_REL=data/recovery-kit/9-rebuild-this-server/Install_a_new_server
LOGD="$HOME/kj6ttn-setup-logs"; [ -n "$TEST" ] && LOGD="$DEST.logs"
LOG="$LOGD/stick-install-$(date +%Y%m%d-%H%M%S).log"
mkdir -p "$LOGD" && chmod 700 "$LOGD"
say()  { echo "$*" | tee -a "$LOG"; }
fail() { say ""; say "STOPPED: $*"; say "(Nothing after this step was changed.  The log: $LOG)"; exit 1; }
busy() {  # busy "label" EST_SECONDS cmd... : a moving line while it works (the stick is the only help here)
    local label=$1 est=$2; shift 2; local t0=$SECONDS spin='|/-\' i=0 rc out; out="$(mktemp)"
    "$@" >"$out" 2>&1 </dev/null & local pid=$!
    while kill -0 $pid 2>/dev/null; do
        local el=$((SECONDS-t0)) h="usually about $(( (est+59)/60 )) min"; [ "$est" -lt 60 ] && h="usually about $est s"
        [ $el -gt $((est*2+10)) ] && h="taking longer than usual, still working"
        printf '\r\033[K   %s %d:%02d (%s)  %s' "${spin:i++%4:1}" $((el/60)) $((el%60)) "$h" "$label"; sleep 0.25
    done
    wait $pid; rc=$?; printf '\r\033[K'; cat "$out" >>"$LOG"
    if [ $rc = 0 ]; then say "   ok  $label   $(( (SECONDS-t0)/60 )):$(printf %02d $(( (SECONDS-t0)%60 )))"
    else say "   FAILED  $label"; tail -5 "$out" | sed 's/^/      /' | tee -a "$LOG"; fi
    rm -f "$out"; return $rc
}
WSL=no; grep -qi microsoft /proc/sys/kernel/osrelease 2>/dev/null && WSL=yes
# 8 Nov 2026: how this station was installed and the serial of the station that made the stick (MADE-ON), for the
# Hub card and the family tree.  Written only for a new station: one whose data folder was carried over keeps its own.
record_origin() {
    local method=$1 parent odir
    parent="$(sed -n 's/^serial=\(in_[0-9a-f]\{16\}\)$/\1/p' "$S/MADE-ON" 2>/dev/null | head -1)"
    odir="$DEST/data/forms/submissions/manager/hub"
    [ -e "$odir/install.json" ] || [ -e "$odir/origin.json" ] && return 0
    { mkdir -p "$odir" 2>/dev/null || sudo mkdir -p "$odir"; } || return 0
    printf '{"method": "%s", "parent": "%s", "at": "%s"}\n' "$method" "$parent" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$odir/.origin.tmp" 2>/dev/null \
        && mv -f "$odir/.origin.tmp" "$odir/origin.json" 2>/dev/null \
        || { printf '{"method": "%s", "parent": "%s", "at": "%s"}\n' "$method" "$parent" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" | sudo tee "$odir/origin.json" >/dev/null; }
}
say "== KJ6TTN server: offline install from the stick, $(hostname), $(date '+%Y-%m-%d %H:%M')$( [ -n "$TEST" ] && echo ', TEST RUN') =="
say "7 steps, about 20 to 40 minutes.  sudo asks for YOUR password once (your typing may show as stars, or not at all: both are normal, the keyboard is working)."

say ""
say "1/7 Checking this computer (a few seconds)"
[ -n "$TEST" ] || [ "$(id -u)" != 0 ] || fail "run it as your own user, without sudo in front:   bash $0"
arch="${STICK_TEST_ARCH:-$(uname -m)}"
case "$arch" in aarch64|arm64) arch=aarch64;; esac
if [ "$arch" != "$WANT_ARCH" ]; then
    case "$arch" in
        aarch64) fail "this stick is for $WHAT, and this computer is a Raspberry Pi or other arm64 computer.  Use the Pi stick.";;
        x86_64)  fail "this stick is for $WHAT, and this computer is Intel/AMD.  Use the PC stick (KJ6TTN-PC-INSTALL).";;
        *)       fail "this stick is for $WHAT; this computer is $arch, which the server can't run on.";;
    esac
fi
. /etc/os-release
want="$(cat "$S/docker-debs/UBUNTU-VERSION" 2>/dev/null)"
[ -n "$want" ] && [ "$VERSION_ID $VERSION_CODENAME" != "$want" ] && \
    say "   NOTE  this computer has Ubuntu $VERSION_ID; the stick's Docker is for Ubuntu $want.  It will try; if Docker fails, install Ubuntu ${want%% *}."
for f in SHA256SUMS server/server-files.tar.gz server/get-server.sh; do [ -f "$S/$f" ] || fail "the stick is missing $f (make it again on the QTH)"; done
ls "$PROG"/*.tar >/dev/null 2>&1 || fail "the stick has no programs (make it again on the QTH)"
need=$(( $(du -sb "$PROG" | cut -f1) * 2 + 6000000000 ))   # a copy of the files, the loaded programs, and room to work
mkdir -p "$(dirname "$DEST")"
have=$(df -B1 --output=avail "$(dirname "$DEST")" | tail -1)
[ "$have" -gt "$need" ] || fail "not enough room here: $((have/1000000000)) GB free, about $((need/1000000000)) GB needed.  Use a bigger disk."
mem=$(awk '/MemTotal/{print int($2/1000000+0.5)}' /proc/meminfo)
say "   ok  $( [ "$WSL" = yes ] && echo "Ubuntu inside Windows" || echo "this computer"), Ubuntu $VERSION_ID, $((have/1000000000)) GB free, $mem GB memory"
[ "${mem:-0}" -lt 6 ] && say "   NOTE  under 6 GB of memory: at setup's 'What kind of kit?' choose 1 (messaging only; on screen: USB stick only)."
# The stick was made at a known time: a clock earlier than that is certainly wrong (no clock battery, or a flat one).
made=$(stat -c %Y "$S/SHA256SUMS")
if [ "$(date +%s)" -lt "$made" ]; then
    say "   The clock is wrong: it says $(date '+%d %b %Y %H:%M'), but this stick was made $(date -d "@$made" '+%d %b %Y %H:%M')."
    say "   Set it now, then run this again.  Type (with today's date and time, 24-hour):"
    say "      sudo date -s 2026-11-02T14:30"
    fail "the clock needs setting first"
fi
# 24 Dec 2026 (Trailer): a clock can also be hours AHEAD (the Trailer's was 7 h fast after its offline install, most
# likely the factory Windows keeping the hardware clock in local time).  Nothing above catches that, and a wrong clock
# stamps the certificate, the files and the messages.  So the clock is shown and checked against a phone, every time.
TZ_STICK="$(sed -n 's/^timezone=\(..*\)$/\1/p' "$S/MADE-ON" 2>/dev/null | head -1)"
TZ_NOW="${STICK_TEST_TZ:-$(timedatectl show -p Timezone --value 2>/dev/null)}"; TZ_USE="${TZ_NOW:-UTC}"
# a new install is on UTC (Ubuntu says Etc/UTC): use the parent station's zone, so the phone's local time is read right
case "$TZ_USE" in ""|UTC|Etc/UTC|Etc/Universal|Universal|Zulu|Etc/Zulu) [ -n "$TZ_STICK" ] && TZ_USE="$TZ_STICK";; esac
NOW_EPOCH="${STICK_TEST_NOW:-$(date +%s)}"
say "   Clock: $(TZ="$TZ_USE" date -d "@$NOW_EPOCH" '+%a %d %b %Y %H:%M') ($TZ_USE).  Check it against a phone."
if [ -n "${STICK_ANSWER_clock+x}" ]; then ans="$STICK_ANSWER_clock"
else read -r -p "   Is that the time now? Enter = yes, or type your phone's time (like 20:12, or 2026-12-23 20:12): " ans </dev/tty || ans=""; fi
if [ -n "$ans" ]; then
    want="$(python3 - "$ans" "$TZ_USE" "$NOW_EPOCH" <<'PY'
import datetime as dt, sys
from zoneinfo import ZoneInfo
a, tz, now = sys.argv[1].strip(), ZoneInfo(sys.argv[2]), int(sys.argv[3])
here = dt.datetime.fromtimestamp(now, tz)
try:
    if len(a) <= 5:                       # a time only: the date nearest to what the clock says (+/- 12 h)
        h, m = (int(x) for x in a.split(':'))
        best = None
        for d in (-1, 0, 1):
            c = (here + dt.timedelta(days=d)).replace(hour=h, minute=m, second=0, microsecond=0)
            if best is None or abs((c - here).total_seconds()) < abs((best - here).total_seconds()):
                best = c
    else:
        best = dt.datetime.strptime(a, '%Y-%m-%d %H:%M').replace(tzinfo=tz)
except (ValueError, TypeError):
    sys.exit(1)
print(int(best.timestamp()))
PY
)" || want=""
    if [ -z "$want" ]; then
        say "   That wasn't a time I could read (like 20:12).  The clock is left as it is; set it later on the Manager (Kit clock card)."
    elif [ -n "$TEST" ]; then
        say "   (test run: would set the clock to $(TZ="$TZ_USE" date -d "@$want" '+%a %d %b %Y %H:%M') $TZ_USE)"
    else
        { [ "$TZ_USE" = "$TZ_NOW" ] || sudo timedatectl set-timezone "$TZ_USE"; } 2>>"$LOG"
        if sudo date -s "@$want" >/dev/null; then
            sudo hwclock --systohc --utc >>"$LOG" 2>&1 || true     # a Raspberry Pi has no clock chip: that's fine
            say "   ok  clock set: $(date '+%a %d %b %Y %H:%M %Z')"
        else say "   NOTE  the clock could not be set here; set it on the Manager later (Kit clock card)"; fi
    fi
fi
if [ "$WSL" = yes ] && [ "$(ps -p 1 -o comm= 2>/dev/null)" != systemd ] && [ -z "$TEST" ]; then
    fail "Ubuntu inside Windows is running without systemd (Docker needs it).  Run the Windows installer (INSTALL.cmd) again: it turns it on."
fi

say ""
gb=$(( $(du -sb "$S" | cut -f1) / 1000000000 ))
say "2/7 Checking every file on the stick ($gb GB, nothing is changed yet)"
busy "Checking the stick's fingerprints" $(( gb*20 + 10 )) sh -c "cd '$S' && sha256sum -c --quiet SHA256SUMS && { [ ! -f SHA256SUMS.top ] || sha256sum -c --quiet SHA256SUMS.top; }" \
    || fail "a file on the stick is damaged.  Make the stick again on the QTH (or use the spare)."
# 7 Dec 2026: the stick's own fingerprint, to compare with a sealed kit's printed card (Path 3 in the install guide).
FP=$(cd "$S" && cat SHA256SUMS SHA256SUMS.top 2>/dev/null | sha256sum | cut -c1-16 | tr a-f A-F | sed 's/\(....\)/\1-/g; s/-$//')
say "  This stick's fingerprint: $FP"
say "  From a sealed kit?  It must match the printed card.  If it doesn't, stop: don't use this stick."

say ""
say "3/7 Docker (runs the server's programs) and this computer's helpers"
# The helpers are whatever the stick maker put beside Docker (avahi, mdns, dnsmasq, hostapd, iptables, chrony, tmux).  Ubuntu inside
# Windows takes only tmux: Windows keeps the network and the clock.
HELPERS="$(tr ' ' '\n' < "$S/docker-debs/WANTED" 2>/dev/null | grep -vE '^(docker-|containerd)' | tr '\n' ' ')"
[ "$WSL" = yes ] && HELPERS="tmux"
lack=""; for p in $HELPERS; do dpkg -s "$p" >/dev/null 2>&1 || { ls "$S/docker-debs/${p}_"*.deb >/dev/null 2>&1 && lack="$lack $p"; }; done
have_docker=no; command -v docker >/dev/null && docker compose version >/dev/null 2>&1 && have_docker=yes
if [ -n "$TEST" ]; then
    say "   (test run: would install$( [ $have_docker = no ] && echo " Docker and") the helpers:${lack:- none missing})"
elif [ $have_docker = yes ] && [ -z "$lack" ]; then
    say "   ok  already installed: $(docker --version | cut -d, -f1)"
else
    sudo -v || fail "sudo was not given"
    L="$(mktemp -d)"; mkdir -p "$L/parts" "$L/lists/partial"
    echo "deb [trusted=yes] file:$S/docker-debs ./" > "$L/stick.list"
    # The stick is the ONLY package source here: apt takes from it just what this computer is missing.
    APT=(-o "Dir::Etc::SourceList=$L/stick.list" -o "Dir::Etc::SourceParts=$L/parts" -o "Dir::State::Lists=$L/lists"
         -o APT::Get::List-Cleanup=0 -o APT::Sandbox::User=root)
    busy "Reading the stick's package list" 20 sudo apt-get "${APT[@]}" update || fail "the stick's Docker packages could not be read"
    if [ $have_docker = no ]; then
        busy "Installing Docker from the stick" 180 sudo DEBIAN_FRONTEND=noninteractive apt-get "${APT[@]}" install -y --no-install-recommends \
            docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin \
            || fail "Docker did not install (log: $LOG).  Send the log to the project team."
        busy "Starting Docker" 15 sudo systemctl enable --now docker || fail "Docker installed but did not start"
        say "   ok  $(docker --version | cut -d, -f1)"
    else say "   ok  Docker already installed"; fi
    if [ -n "$lack" ]; then
        # shellcheck disable=SC2086
        busy "Installing the helpers from the stick:$lack" 60 sudo DEBIAN_FRONTEND=noninteractive apt-get "${APT[@]}" install -y --no-install-recommends $lack \
            && say "   ok $lack" || say "   NOTE  the helpers did not install (log: $LOG); the server works without them"
    fi
    sudo rm -rf "$L"
fi
if [ -z "$TEST" ]; then
    # install-server / update-server: next time a newer stick only needs one word.
    if [ -f "$S/stick-commands.sh" ] && ! cmp -s "$S/stick-commands.sh" /usr/local/bin/install-server 2>/dev/null; then
        sudo install -m 755 "$S/stick-commands.sh" /usr/local/bin/install-server && sudo ln -sf install-server /usr/local/bin/update-server \
            && say "   ok  update-server  (a newer stick later: plug it in and type update-server)"
    fi
    if [ "$KIND" = pi ] && [ -f "$S/server/pi-first-start.sh" ] && ! cmp -s "$S/server/pi-first-start.sh" /usr/local/bin/setup; then
        sudo install -m 755 "$S/server/pi-first-start.sh" /usr/local/bin/setup && say "   ok  sudo setup  (the Pi's clock, name, user and power supply, any time)"
    fi
    if ! id -nG "$(id -un)" | tr ' ' '\n' | grep -qx docker; then
        sudo usermod -aG docker "$(id -un)" && say "   ok  your user may use Docker"
    fi
fi

say ""
say "4/7 The server's files (into $DEST)"
mark="$(sha256sum "$S/server/server-files.tar.gz" | cut -c1-16)"
if [ -f "$DEST/docker-compose.yml" ] && [ "$(cat "$DEST/.stick-files" 2>/dev/null)" = "$mark" ]; then
    say "   ok  already there (from this stick)"
else
    METHOD=usb-stick; [ "$KIND" = pi ] && METHOD=pi-stick
    busy "Unpacking the server's files" 20 env ${TEST:+SETUP_ALLOW_ROOT=1} GET_SERVER_NO_RUN=1 GET_SERVER_DEST="$DEST" \
        GET_SERVER_METHOD="$METHOD" GET_SERVER_PARENT="$(sed -n 's/^serial=//p' "$S/MADE-ON" 2>/dev/null | head -1)" \
        bash "$S/server/get-server.sh" "$S/server/server-files.tar.gz" \
        || fail "the server's files could not be unpacked"
    record_origin "$METHOD"     # also when the stick's get-server.sh is older and did not write it
    echo "$mark" > "$DEST/.stick-files"
    # No internet here: setup's first question then offers "no" (it can still be changed there).
    grep -q '^INTERNET_UNMETERED=' "$DEST/.env" 2>/dev/null || { echo "INTERNET_UNMETERED=no" >> "$DEST/.env"; chmod 600 "$DEST/.env"; }
    say "   ok  $DEST"
fi
# This station's site settings (website, info pages, Winlink forms library): setup's start question finds them in
# the home folder (made on the QTH by make-kit-settings.sh; no passwords, no messages).
for k in "$S/kit-settings"/kit-settings-*.tar.gz; do
    [ -f "$k" ] || continue
    t="$HOME/$(basename "$k")"; [ -n "$TEST" ] && t="$DEST.home-$(basename "$k")"
    cmp -s "$k" "$t" || cp "$k" "$t"; say "   ok  site settings: $(basename "$k")"
done
# Pat's folder made by us first (otherwise Docker makes it for root: "permission denied", Pi rehearsal 30 Oct).
mkdir -p "$DEST/data/pat" 2>/dev/null

say ""
n=$(ls "$PROG"/*.tar 2>/dev/null | wc -l)
say "5/7 Copying the $n programs onto this computer (about $(( $(du -sb "$PROG" | cut -f1) / 30000000 / 60 + 1 )) minutes; setup loads them next)"
mkdir -p "$DEST/$IMG_REL" "$DEST/$INST_REL" || fail "could not make $DEST/$IMG_REL"
k=0
for f in "$PROG"/*; do
    [ -f "$f" ] || continue; b=$(basename "$f"); t="$DEST/$IMG_REL/$b"
    [ -f "$t" ] && cmp -s "$f" "$t" && { case "$b" in *.tar) k=$((k+1));; esac; continue; }   # same size is not the same: compare all
    case "$b" in *.tar) k=$((k+1));; *) cp "$f" "$t" || fail "could not copy $b (disk full?)"; continue;; esac   # lists: small
    mb=$(( $(stat -c %s "$f") / 1000000 ))
    busy "Program $k of $n: ${b%.tar} ($mb MB)" $(( mb/30 + 2 )) sh -c "cp '$f' '$t.part' && mv -f '$t.part' '$t'" \
        || fail "could not copy $b (disk full?)"
done
# This computer's own Recovery Kit gets the install files too, so it can pass the server on.
cp -p "$S/server"/* "$DEST/$INST_REL/" 2>/dev/null
busy "Writing it all to the disk" 30 sync
say "   ok  $n programs"

say ""
say "6/7 This computer's power settings"
LAPTOP=no; ls -d /sys/class/power_supply/BAT* >/dev/null 2>&1 && LAPTOP=yes
if [ "$WSL" = yes ]; then
    say "   ok  inside Windows: the Windows installer already set never sleep and lid closed = keep running"
elif [ "$LAPTOP" = yes ] && [ -f "$DEST/setup/pc-keep-awake.sh" ]; then
    say "   This is a laptop.  Closing the lid would put it to sleep and stop the server."
    if [ -n "$TEST" ]; then say "   (test run: would ask, then run setup/pc-keep-awake.sh)"
    else
        read -r -p "   Keep it running with the lid closed? [Y/n] (Enter = yes) " a </dev/tty || a=""
        case "${a:-y}" in [nN]*) say "   Left as it is.  Later:  sudo bash $DEST/setup/pc-keep-awake.sh";;
                          *) sudo bash "$DEST/setup/pc-keep-awake.sh" 2>&1 | tee -a "$LOG";; esac
    fi
elif [ "$LAPTOP" = yes ]; then
    say "   NOTE  a laptop, but these server files have no lid helper: don't close the lid while it runs"
else
    say "   ok  a desktop: nothing to change (Ubuntu Server does not sleep by itself)"
fi

say ""
say "7/7 Starting the server's setup questions"
say "   Answers: press Enter to keep the answer shown in [brackets].  Internet: n (no).  Content: Enter (skip)."
if [ "$WSL" = yes ]; then
    say "   Inside Windows: 'Is this a portable kit?' n (Windows keeps its own network)."
else
    say "   Portable kit carried to a shelter: y.  The main station that joins a network already there: n."
    say "   Kind of kit: 1 messaging only (on screen: USB stick only) for a small or old computer; 2 (full kit) otherwise."
    say "   Kit network: y when this computer should hand out the addresses (not plugged into a home router)."
fi
say "   It loads the programs (a line shows each one) and starts the server.  Leave the stick in until setup says Done."
say "   If this screen is closed: sign in again and type   tmux attach -t setup"
say ""
cd "$DEST" || fail "no $DEST"
if [ -n "$TEST" ]; then say "(test run: would start setup now in tmux session 'setup')"; exit 0; fi
run='bash setup/setup.sh; echo; echo "(See the lines above.) Press Enter to close this window."; read _'
if id -nG | tr ' ' '\n' | grep -qx docker; then inner="$run"; else inner="sg docker -c 'bash setup/setup.sh'; echo; echo '(See the lines above.) Press Enter to close this window.'; read _"; fi
if command -v tmux >/dev/null 2>&1 && [ -z "${TMUX:-}" ]; then
    exec tmux new-session -A -s setup "cd '$DEST' && $inner"
else
    exec bash -c "$inner"
fi
