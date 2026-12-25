#!/usr/bin/env bash
# install.sh on the "Pi offline install stick" (setup/pi-stick-install.sh in the project; made by make-pi-stick.sh).
# Installs the KJ6TTN server on a Raspberry Pi with NO network.  On the Pi, signed in as your own user:
#     sudo mount /dev/sda1 /mnt
#     bash /mnt/KJ6TTN-PI-INSTALL/install.sh
# Six steps, about 20 to 40 minutes; a line always shows what it is doing.  Run it again any time: what is done is
# skipped.  The stick is only read, never changed.  Then it starts the server's own setup questions (setup.sh).
set -uo pipefail
S="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
DEST="$HOME/docker/auxcomm"
IMG_REL=data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images/Raspberry_Pi_arm64
INST_REL=data/recovery-kit/9-rebuild-this-server/Install_a_new_server
LOG="$HOME/kj6ttn-setup-logs/pi-stick-install-$(date +%Y%m%d-%H%M%S).log"
mkdir -p "$HOME/kj6ttn-setup-logs" && chmod 700 "$HOME/kj6ttn-setup-logs"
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
say "== KJ6TTN server: offline install from the stick, $(hostname), $(date '+%Y-%m-%d %H:%M') =="
say "6 steps, about 20 to 40 minutes.  sudo asks for YOUR password once (your typing may show as stars, or not at all: both are normal, the keyboard is working)."

say ""
say "1/6 Checking this Pi (a few seconds)"
[ "$(id -u)" != 0 ] || fail "run it as your own user, without sudo in front:   bash $0"
case "$(uname -m)" in aarch64|arm64) ;; *) fail "this stick is for a Raspberry Pi (arm64); this computer is $(uname -m).  Use the Intel/AMD install.";; esac
. /etc/os-release
want="$(cat "$S/docker-debs/UBUNTU-VERSION" 2>/dev/null)"
[ -n "$want" ] && [ "$VERSION_ID $VERSION_CODENAME" != "$want" ] && \
    say "   NOTE  this Pi has Ubuntu $VERSION_ID; the stick's Docker is for Ubuntu $want.  It will try; if Docker fails, write the card with Ubuntu ${want%% *}."
for f in SHA256SUMS server/server-files.tar.gz server/get-server.sh; do [ -f "$S/$f" ] || fail "the stick is missing $f (make it again on the QTH)"; done
need=$(( $(du -sb "$S/pi-programs" | cut -f1) * 2 + 6000000000 ))   # a copy of the files, the loaded programs, and room to work
have=$(df -B1 --output=avail "$HOME" | tail -1)
[ "$have" -gt "$need" ] || fail "not enough room on this Pi: $((have/1000000000)) GB free, about $((need/1000000000)) GB needed.  Use a bigger card."
say "   ok  Raspberry Pi, Ubuntu $VERSION_ID, $((have/1000000000)) GB free"
# The stick was made at a known time: a Pi clock earlier than that is certainly wrong (no clock battery, no network;
# seen 30 Oct: after a restart the Pi said 27 Jul).  Wrong dates spoil logs, message times and certificates.
made=$(stat -c %Y "$S/SHA256SUMS")
if [ "$(date +%s)" -lt "$made" ]; then
    say "   The clock is wrong: it says $(date '+%d %b %Y %H:%M'), but this stick was made $(date -d "@$made" '+%d %b %Y %H:%M')."
    say "   Set it now (it asks; nothing to remember):   sudo bash $S/server/pi-first-start.sh"
    fail "the clock needs setting first.  Then run this again:   bash $0"
fi

say ""
gb=$(( $(du -sb "$S" | cut -f1) / 1000000000 ))
say "2/6 Checking every file on the stick ($gb GB, nothing is changed yet)"
busy "Checking the stick's fingerprints" $(( gb*20 + 10 )) sh -c "cd '$S' && sha256sum -c --quiet SHA256SUMS && { [ ! -f SHA256SUMS.top ] || sha256sum -c --quiet SHA256SUMS.top; }" \
    || fail "a file on the stick is damaged.  Make the stick again on the QTH (or use the spare)."
# 7 Dec 2026: the stick's own fingerprint, to compare with a sealed kit's printed card (Path 3 in the install guide).
FP=$(cd "$S" && cat SHA256SUMS SHA256SUMS.top 2>/dev/null | sha256sum | cut -c1-16 | tr a-f A-F | sed 's/\(....\)/\1-/g; s/-$//')
say "  This stick's fingerprint: $FP"
say "  From a sealed kit?  It must match the printed card.  If it doesn't, stop: don't use this stick."

say ""
say "3/6 Docker (runs the server's programs) and the Pi's helpers"
EXTRA="avahi-daemon libnss-mdns dnsmasq-base chrony hostapd"   # find-by-name, kit network names/addresses, kit clock, the Pi's own Wi-Fi (21 Nov 2026)
lack=""; for p in $EXTRA; do dpkg -s "$p" >/dev/null 2>&1 || { ls "$S/docker-debs/${p}_"*.deb >/dev/null 2>&1 && lack="$lack $p"; }; done
have_docker=no; command -v docker >/dev/null && docker compose version >/dev/null 2>&1 && have_docker=yes
if [ $have_docker = yes ] && [ -z "$lack" ]; then
    say "   ok  already installed: $(docker --version | cut -d, -f1)"
else
    sudo -v || fail "sudo was not given"
    L="$(mktemp -d)"; mkdir -p "$L/parts" "$L/lists/partial"
    echo "deb [trusted=yes] file:$S/docker-debs ./" > "$L/stick.list"
    # The stick is the ONLY package source here: apt takes from it just what this Pi is missing.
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
    # 30 Oct (rehearsal): setup otherwise tries to download these and fails with no internet.  Not needed to run.
    if [ -n "$lack" ]; then
        # shellcheck disable=SC2086
        busy "Installing the Pi's helpers from the stick:$lack" 60 sudo DEBIAN_FRONTEND=noninteractive apt-get "${APT[@]}" install -y --no-install-recommends $lack \
            && say "   ok $lack" || say "   NOTE  the helpers did not install (log: $LOG); the server works without them"
    fi
    sudo rm -rf "$L"
fi
# "sudo setup": the Pi's own settings (clock, name, user, power supply) with nothing to remember.
if [ -f "$S/server/pi-first-start.sh" ] && ! cmp -s "$S/server/pi-first-start.sh" /usr/local/bin/setup; then
    sudo install -m 755 "$S/server/pi-first-start.sh" /usr/local/bin/setup && say "   ok  sudo setup  (the Pi's clock, name, user and power supply, any time)"
fi
# 31 Oct 2026: update-server (and install-server) find the stick by themselves next time (made by the Pi's first start).
if [ -f "$S/server/install-server.sh" ] && ! cmp -s "$S/server/install-server.sh" /usr/local/bin/install-server 2>/dev/null; then
    sudo install -m 755 "$S/server/install-server.sh" /usr/local/bin/install-server && sudo ln -sf install-server /usr/local/bin/update-server \
        && say "   ok  update-server  (a newer stick later: plug it in and type update-server)"
fi
if ! id -nG "$(id -un)" | tr ' ' '\n' | grep -qx docker; then
    sudo usermod -aG docker "$(id -un)" && say "   ok  your user may use Docker"
fi

say ""
say "4/6 The server's files (into $DEST)"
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
mark="$(sha256sum "$S/server/server-files.tar.gz" | cut -c1-16)"
if [ -f "$DEST/docker-compose.yml" ] && [ "$(cat "$DEST/.pi-stick-files" 2>/dev/null)" = "$mark" ]; then
    say "   ok  already there (from this stick)"
else
    busy "Unpacking the server's files" 20 env GET_SERVER_NO_RUN=1 GET_SERVER_DEST="$DEST" GET_SERVER_METHOD=pi-stick \
        GET_SERVER_PARENT="$(sed -n 's/^serial=//p' "$S/MADE-ON" 2>/dev/null | head -1)" bash "$S/server/get-server.sh" "$S/server/server-files.tar.gz" \
        || fail "the server's files could not be unpacked"
    record_origin pi-stick      # also when the stick's get-server.sh is older and did not write it
    echo "$mark" > "$DEST/.pi-stick-files"
    # No internet here: setup's first question then offers "no" (it can still be changed there).
    grep -q '^INTERNET_UNMETERED=' "$DEST/.env" 2>/dev/null || { echo "INTERNET_UNMETERED=no" >> "$DEST/.env"; chmod 600 "$DEST/.env"; }
    say "   ok  $DEST"
fi
# This station's site settings (website, info pages, Winlink forms library): setup's start question finds them in
# the home folder (made on the QTH by make-kit-settings.sh; no passwords, no messages).
for k in "$S/kit-settings"/kit-settings-*.tar.gz; do
    [ -f "$k" ] || continue
    cmp -s "$k" "$HOME/$(basename "$k")" || cp "$k" "$HOME/" && say "   ok  site settings: $(basename "$k")"
done
# 30 Oct (rehearsal): Pat could not open its settings: Docker had made data/pat for root.  Make it ours first.
mkdir -p "$DEST/data/pat" 2>/dev/null && sudo chown "$(id -u):$(id -g)" "$DEST/data/pat"

say ""
n=$(ls "$S/pi-programs"/*.tar 2>/dev/null | wc -l)
say "5/6 Copying the $n programs onto this Pi (about $(( $(du -sb "$S/pi-programs" | cut -f1) / 30000000 / 60 + 1 )) minutes; setup loads them next)"
mkdir -p "$DEST/$IMG_REL" "$DEST/$INST_REL" || fail "could not make $DEST/$IMG_REL"
k=0
for f in "$S/pi-programs"/*; do
    [ -f "$f" ] || continue; b=$(basename "$f"); t="$DEST/$IMG_REL/$b"
    case "$b" in *.tar) k=$((k+1));; esac
    [ -f "$t" ] && cmp -s "$f" "$t" && continue      # 31 Oct: the same size is not the same program
    mb=$(( $(stat -c %s "$f") / 1000000 ))
    busy "Program $k of $n: ${b%.tar} ($mb MB)" $(( mb/30 + 2 )) sh -c "cp '$f' '$t.part' && mv -f '$t.part' '$t'" \
        || fail "could not copy $b (card full?)"
done
# The Pi's own Recovery Kit gets the install files too, so it can pass the server on.
cp -p "$S/server"/* "$DEST/$INST_REL/" 2>/dev/null
busy "Writing it all to the card" 30 sync
say "   ok  $n programs"

say ""
say "6/6 Starting the server's setup questions"
say "   Answers: press Enter to keep the answer shown in [brackets].  Internet: n (no).  Content: Enter (skip).  Kit: y."
say "   Kind of kit: 1 messaging only (on screen: USB stick only).  Kit network (the Pi becomes the network): y."
say "   It loads the programs (a line shows each one) and starts the server.  The stick can come out after"
say "   'loaded'; to be safe leave it in until setup says Done."
say "   If this screen is closed: sign in again and type   tmux attach -t setup"
say ""
cd "$DEST" || fail "no $DEST"
run='bash setup/setup.sh; echo; echo "(See the lines above.) Press Enter to close this window."; read _'
if id -nG | tr ' ' '\n' | grep -qx docker; then inner="$run"; else inner="sg docker -c 'bash setup/setup.sh'; echo; echo '(See the lines above.) Press Enter to close this window.'; read _"; fi
if command -v tmux >/dev/null 2>&1 && [ -z "${TMUX:-}" ]; then
    exec tmux new-session -A -s setup "cd '$DEST' && $inner"
else
    exec bash -c "$inner"
fi
