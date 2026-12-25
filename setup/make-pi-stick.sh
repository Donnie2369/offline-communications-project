#!/usr/bin/env bash
# make-pi-stick.sh - make the "Pi offline install stick" on the QTH (30 Oct 2026: "lets do the stick").
#
# A Raspberry Pi with NO network installs the whole server from this one USB stick: Docker for the Pi, the
# server's files, and the Pi set of programs.  Run on the QTH (needs its internet once, for Docker's Pi packages),
# from the server folder, with a USB stick plugged in (32 GB or more, exFAT or ext4; the Manager may ask what the
# stick is for: choose "Leave it alone"):
#     bash setup/make-pi-stick.sh            make it (about 15 to 30 minutes; a line shows each step; sudo once)
#     bash setup/make-pi-stick.sh --check    only check, change nothing
#     bash setup/make-pi-stick.sh --folder DIR   (3 Nov 2026) write KJ6TTN-PI-INSTALL into a folder on this server
#                                            instead of a stick (make-device-folders.sh uses it for the Recovery Kit)
# Nothing on the stick is deleted: everything goes into one folder KJ6TTN-PI-INSTALL on it (an older copy of that
# folder is replaced file by file).  Nothing on this server changes except a cache in ~/.cache/kj6ttn-pi-stick.
# On the Pi:  sudo mount /dev/sda1 /mnt     then     bash /mnt/KJ6TTN-PI-INSTALL/install.sh
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
. setup/progress.sh
CHECK=no; FOLDER=""
while [ $# -gt 0 ]; do case "$1" in --check) CHECK=yes;; --folder) FOLDER="${2:?--folder needs a folder}"; shift;; esac; shift; done
RK=data/recovery-kit/9-rebuild-this-server
INST=$RK/Install_a_new_server
PI=$RK/This_server_s_Docker_images/Raspberry_Pi_arm64
WORK="$HOME/.cache/kj6ttn-pi-stick"
DEBS="$WORK/docker-debs"
TOP=KJ6TTN-PI-INSTALL
mkdir -p "$WORK"; LOG="$WORK/make-pi-stick.log"; export SETUP_LOG="$LOG"
say()  { echo "$*" | tee -a "$LOG"; }
fail() { say "STOPPED: $*"; exit 1; }
say "== Pi offline install stick, $(hostname), $(date '+%Y-%m-%d %H:%M')$( [ $CHECK = yes ] && echo ', CHECK ONLY') =="
say "6 steps.  Steps 3 and 5 take the longest (a line shows each file)."

say "1/6 Checking this server's Pi files (a few seconds)"
[ -f docker-compose.yml ] || fail "run this from the server folder (the one with docker-compose.yml)"
docker info >/dev/null 2>&1 || fail "Docker is not answering for $(whoami)"
if tmux has-session -t pi-images 2>/dev/null && ! grep -q '^Done:' "$HOME/.cache/kj6ttn-arm64/save-images-arm64.log" 2>/dev/null; then
    fail "the Pi set of programs is still being made (tmux attach -t pi-images).  Run this when it says Done."
fi
ls "$PI"/*.tar >/dev/null 2>&1 || fail "no Pi set of programs in $PI yet (bash setup/save-images-arm64.sh makes it)"
[ -f "$PI/SHA256SUMS" ] || fail "the Pi set has no SHA256SUMS: it did not finish.  Run bash setup/save-images-arm64.sh again."
for f in server-files.tar.gz get-server.sh; do [ -f "$INST/$f" ] || fail "$INST/$f is missing (the Recovery Kit's Install a new server)"; done
# 31 Oct 2026: never copy Pi programs older than this server's code (the clean Pi install of 30 Oct ran the morning's
# forms program and nobody could tell).  BUILT.txt is written by save-images-arm64.sh.
if ! python3 setup/pi-images-fresh.py check "$PI" | tee -a "$LOG" | sed 's/^/  /'; then
    say "  Make the Pi programs again first (about 15 to 40 minutes; the unchanged ones are quick):"
    say "      tmux new -s pi-images 'bash setup/save-images-arm64.sh; read _'"
    fail "the Pi programs are older than the code; the stick is unchanged"
fi
NPI=$(ls "$PI"/*.tar | wc -l)
grep -q '^NOT here' "$PI/README.txt" 2>/dev/null && say "  NOTE  the Pi set's README lists programs with no Pi version (they are left out on the Pi)"
say "  OK    $NPI Pi programs, $(du -sh "$PI" | cut -f1); server files of $(date -r "$INST/server-files.tar.gz" '+%d %b %H:%M')"

if [ -n "$FOLDER" ]; then
say "2/6 The folder on this server (in place of a stick): $FOLDER"
mkdir -p "$FOLDER" || fail "could not make $FOLDER"; sticks=("$FOLDER")
else
say "2/6 Finding the USB stick (plug it in now if it isn't; waits up to 2 minutes)"
sticks=()
for i in $(seq 1 24); do
    sticks=()
    for m in /media/kj6ttn-usb/*; do mountpoint -q "$m" 2>/dev/null && [ -w "$m" ] && sticks+=("$m"); done
    [ ${#sticks[@]} -gt 0 ] && break
    [ "$i" = 1 ] && printf '   waiting for a stick '
    printf '.'; sleep 5
done
echo
fi
[ ${#sticks[@]} -gt 0 ] || fail "no USB stick found (open, writable) under /media/kj6ttn-usb.  Plug one in and run this again."
if [ ${#sticks[@]} -gt 1 ]; then
    say "  More than one stick is in:"
    k=0; for m in "${sticks[@]}"; do k=$((k+1)); say "   $k) $(df -h --output=size,avail "$m" | tail -1 | awk '{print $1" ("$2" free)"}')  $(findmnt -no SOURCE,FSTYPE "$m")  label: $(lsblk -no LABEL "$(findmnt -no SOURCE "$m")" 2>/dev/null)"; done
    read -r -p "   Which one? (number): " pick </dev/tty
    [[ "$pick" =~ ^[0-9]+$ ]] && [ "$pick" -ge 1 ] && [ "$pick" -le ${#sticks[@]} ] || fail "no stick chosen; nothing changed"
    S="${sticks[$((pick-1))]}"
else S="${sticks[0]}"; fi
if [ -n "$FOLDER" ]; then FS=folder; DEV="(folder)"; else FS=$(findmnt -no FSTYPE "$S"); DEV=$(findmnt -no SOURCE "$S"); fi
NEED=$(( $(du -sb "$PI" | cut -f1) + $(du -sb "$INST" | cut -f1) + 400000000 ))
OLD=0; [ -d "$S/$TOP" ] && OLD=$(du -sb "$S/$TOP" | cut -f1)     # an older copy here is replaced, so its room counts
HAVE=$(( $(df -B1 --output=avail "$S" | tail -1) + OLD ))
say "  OK    stick $DEV ($FS), $((HAVE/1000000000)) GB free for this, $((NEED/1000000000)) GB needed"
[ "$HAVE" -gt "$NEED" ] || fail "not enough room on the stick (needs $((NEED/1000000000)) GB).  Use a bigger stick; nothing changed."
if [ "$FS" = vfat ]; then
    big=$(find "$PI" "$INST" -type f -size +4000M | head -1)
    [ -z "$big" ] || fail "the stick is FAT32, which can't hold files over 4 GB ($(basename "$big")).  Format it as exFAT on a laptop first."
fi
case "$FS" in folder|exfat|vfat|ext4|ext3|ntfs|ntfs3) ;; *) fail "the stick's file system ($FS) isn't one a fresh Pi reads; format it as exFAT";; esac
if [ $CHECK = yes ]; then say ""; say "Check done: the stick can be made.  Nothing was changed.  Make it with:  bash setup/make-pi-stick.sh"; exit 0; fi

say "3/6 Docker for the Pi (Ubuntu 26.04, arm64): downloading the packages (about 5 minutes the first time)"
# In a throw-away arm64 Ubuntu 26.04 (emulated; the Pi set already set that up), ask apt for Docker and everything it
# needs that a bare Ubuntu lacks.  The Pi takes only what it is missing from these (its installer uses this folder
# as its only package source).  Kept 7 days in the cache.
# 30 Oct (Pi rehearsal): also what setup otherwise downloads: find-by-name (avahi-daemon, libnss-mdns), the kit
# network's address and name service (dnsmasq-base), the kit clock (chrony; already on Ubuntu 26.04).
WANT="docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin avahi-daemon libnss-mdns dnsmasq-base chrony hostapd"
if [ -f "$DEBS/Packages.gz" ] && [ -n "$(find "$DEBS/Packages.gz" -mtime -7)" ] && [ "$(cat "$DEBS/WANTED" 2>/dev/null)" = "$WANT" ]; then
    say "  OK    from the cache ($(ls "$DEBS"/*.deb | wc -l) packages, $(date -r "$DEBS/Packages.gz" '+%d %b'))"
else
    docker run --privileged --rm tonistiigi/binfmt --install arm64 >>"$LOG" 2>&1 || true
    rm -rf "$DEBS.new"; mkdir -p "$DEBS.new"
    busy "Docker's Pi packages (emulated arm64 Ubuntu 26.04)" 300 docker run --rm --platform linux/arm64 \
        -e WANT="$WANT" -v "$DEBS.new:/out" ubuntu:26.04 bash -ec '
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -q
        apt-get install -y -q ca-certificates curl >/dev/null
        install -m 0755 -d /etc/apt/keyrings
        curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
        . /etc/os-release
        echo "deb [arch=arm64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" > /etc/apt/sources.list.d/docker.list
        apt-get update -q
        rm -f /var/cache/apt/archives/*.deb
        apt-get install -y -q --download-only $WANT
        cp /var/cache/apt/archives/*.deb /out/
        apt-get install -y -q dpkg-dev >/dev/null
        cd /out && dpkg-scanpackages --multiversion . /dev/null 2>/dev/null | gzip -9 > Packages.gz
        echo "$VERSION_ID $VERSION_CODENAME" > UBUNTU-VERSION
        echo "$WANT" > WANTED
        chown -R '"$(id -u):$(id -g)"' /out' \
        || fail "Docker's Pi packages could not be downloaded (internet? see $LOG); the stick is unchanged"
    ls "$DEBS.new"/docker-ce_*arm64.deb >/dev/null 2>&1 || fail "no Docker package came down (see $LOG); the stick is unchanged"
    rm -rf "$DEBS"; mv "$DEBS.new" "$DEBS"
    say "  OK    $(ls "$DEBS"/*.deb | wc -l) packages, $(du -sh "$DEBS" | cut -f1)"
fi

say "4/6 Writing the instructions"
STAGE="$WORK/stage"; rm -rf "$STAGE"; mkdir -p "$STAGE"
cp setup/pi-stick-install.sh "$STAGE/install.sh"
cp setup/pi-update.sh "$STAGE/update.sh"       # 31 Oct 2026: an installed Pi takes the new files and programs
# 8 Nov 2026: this station's serial (installation ID) goes on the stick as MADE-ON, so a station installed from it is
# listed as made from this one (the Manager's Hub card and the project's family tree).
SERIAL_FILE="${MAKE_STICK_SERIAL_FILE:-data/forms/submissions/manager/hub/install.json}"
SERIAL="$( { cat "$SERIAL_FILE" 2>/dev/null || sudo -n cat "$SERIAL_FILE" 2>/dev/null; } | grep -o '"install_id": *"in_[0-9a-f]*"' | grep -o 'in_[0-9a-f]*' | head -1)"
printf 'serial=%s\n' "$SERIAL" > "$STAGE/MADE-ON"
# 24 Dec 2026 (one-pass offline build): also what the new station needs to find its parent and start right, with
# nothing typed: this program's version (so the parent's Copy card knows the set is for it), the parent's name and link
# address (the new station's Copy card starts filled in), and its time zone (the new station's clock question).
{
    echo "version=$(cat winlink_forms/VERSION 2>/dev/null)"
    echo "name=$(hostname)"
    echo "link=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("address",""))' data/forms/submissions/manager/stationlink/status.json 2>/dev/null)"
    tz="$(grep -E '^STATION_TIMEZONE=' .env 2>/dev/null | tail -1 | cut -d= -f2-)"
    echo "timezone=${tz:-$(timedatectl show -p Timezone --value 2>/dev/null)}"
    echo "made=$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
} >> "$STAGE/MADE-ON"
when="$(date '+%Y-%m-%d %H:%M')"
# 25 Dec 2026: the full guide with pictures, beside START-HERE, so any laptop can open it with no internet
[ -f "$INST/install-guide.html" ] && cp "$INST/install-guide.html" "$STAGE/INSTALL-GUIDE.html"
cat > "$STAGE/START-HERE.txt" <<T
RASPBERRY PI OFFLINE INSTALL STICK - made $when on $(hostname)

This stick installs the KJ6TTN server on a Raspberry Pi 5 with NO network.
It holds: Docker for the Pi, the server's files, and the Pi set of programs ($NPI).

BEFORE: the Pi's card is written (Ubuntu Server 26.04 for Raspberry Pi) and the Pi's own first start is done
(you can sign in as your own user).  Use the official 27 W power supply.

ON THE PI, signed in as your own user (not root):
  1. Plug this stick into a blue USB port.
  2. Type:   install-server
     (a Pi set up before 31 Oct: type  sudo mount /dev/sda1 /mnt  then  bash /mnt/$TOP/install.sh )
It checks the stick, installs Docker, puts the server's files in place (docker/auxcomm in your home folder),
copies the programs and this station's site settings, then starts the server's setup questions.
About 20 to 40 minutes; a line always shows what it is doing.
Setup's questions: press Enter to keep the answer shown in [brackets].  Internet: answer n (no).
Content: Enter (skip).  Kit: y.  Kind of kit: 1 messaging only (on screen: USB stick only).  Kit network (the Pi becomes the network): y.
The Pi then hands out addresses on its network port: plug a laptop straight in, or a plain switch with laptops
and the Wi-Fi access point.  On a laptop plugged in there, open  http://kj6ttn.com  (or http://192.168.208.83).
Don't plug the running Pi kit into a home router or an EOC network.

Afterwards, to set the clock or check the Pi's settings any time, type:   sudo setup

ALREADY INSTALLED? To bring a Pi up to this stick (no questions; your answers, accounts and messages stay):
  1. Plug this stick in.   2. Type:   update-server
     (or:  sudo mount /dev/sda1 /mnt   then   bash /mnt/$TOP/update.sh )
About 5 to 10 minutes.  It keeps the old files and says how to undo.

If it says "No Pi stick found": plug it into a blue port, wait 5 seconds, and type it again.
Run install.sh again any time: steps already done are skipped.
T
( cd "$STAGE" && sha256sum install.sh update.sh MADE-ON START-HERE.txt $(ls INSTALL-GUIDE.html 2>/dev/null) > SHA256SUMS.top )
say "  OK"
# 30 Oct (Pi rehearsal): without this station's site settings the Pi had no Winlink forms library and no website theme
# (Pat stays out: it holds the Winlink password).  make-kit-settings.sh leaves out every password, certificate, message.
KS="$WORK/kit-settings"; rm -rf "$KS"; mkdir -p "$KS"
say "   ... and this station's site settings (website, info pages, Winlink forms library; no passwords; asks sudo; about 30 s, nothing shows until done)"
{ if [ -n "${KIT_SETTINGS_FILE:-}" ] && [ -s "$KIT_SETTINGS_FILE" ]; then   # 13 Dec 2026: made by the upkeep helper
      cp "$KIT_SETTINGS_FILE" "$KS/kit-settings-$(date +%Y%m%d).tar.gz"
  else bash setup/make-kit-settings.sh "$KS/kit-settings-$(date +%Y%m%d).tar.gz" >>"$LOG" 2>&1 </dev/tty; fi; } \
    && say "  OK    $(du -h "$KS"/*.tar.gz | cut -f1) of site settings" \
    || { rm -f "$KS"/*; say "  NOTE  the site settings could not be made (see $LOG); the stick works without them"; }

say "5/6 Copying to the stick (about $((NEED/40000000/60+1)) minutes; a line shows each file)"
copy() {  # copy SRC DEST-ON-STICK : skip if the same size and content, else write .part then rename
    local src=$1 dst=$2 mb
    printf '%s\n' "$dst" >> "$KEEP"    # 13 Dec 2026: what this run put there (anything else is taken off below)
    [ -f "$dst" ] && [ "$(stat -c %s "$dst")" = "$(stat -c %s "$src")" ] && cmp -s "$src" "$dst" && return 0
    # 3 Nov 2026 ("a link so we don't have so many copies"): into a folder on this server, a hard link when
    # it can (same drive: no extra room); a new version is written beside it and renamed, so a link never changes.
    if [ -n "${FOLDER:-}" ]; then rm -f "$dst.part"; ln "$src" "$dst.part" 2>/dev/null && mv -f "$dst.part" "$dst" && return 0; fi
    mb=$(( $(stat -c %s "$src") / 1000000 ))
    busy "$(basename "$src") ($mb MB)" $(( mb/40 + 2 )) sh -c "cp '$src' '$dst.part' && mv -f '$dst.part' '$dst'"
}
KEEP=$(mktemp); trap 'rm -f "$KEEP"' EXIT
T="$S/$TOP"; mkdir -p "$T/server" "$T/docker-debs" "$T/pi-programs" "$T/kit-settings" || fail "could not write to the stick"
for f in "$STAGE"/*; do copy "$f" "$T/$(basename "$f")" || fail "copy failed: $f"; done
for f in "$INST"/*; do [ -f "$f" ] && { copy "$f" "$T/server/$(basename "$f")" || fail "copy failed: $f"; }; done
for f in "$DEBS"/*; do copy "$f" "$T/docker-debs/$(basename "$f")" || fail "copy failed: $f"; done
for f in "$PI"/*; do [ -f "$f" ] && { copy "$f" "$T/pi-programs/$(basename "$f")" || fail "copy failed: $f"; }; done
rm -f "$T/kit-settings"/*.tar.gz
for f in "$KS"/*; do [ -f "$f" ] && { copy "$f" "$T/kit-settings/$(basename "$f")" || fail "copy failed: $f"; }; done
# 13 Dec 2026: take off files an earlier run left that this one did not write, so the stick holds exactly this
# version (the QTH's install folders still carried hundreds of November files beside the new ones).
gone=$(find "$T" -type f ! -name SHA256SUMS | grep -vxF -f "$KEEP" || true)
if [ -n "$gone" ]; then
    printf '%s\n' "$gone" | while IFS= read -r f; do rm -f -- "$f"; done
    say "  OK    took off $(printf '%s\n' "$gone" | wc -l) file(s) left from an earlier version"
fi
# One fingerprint list for the whole stick (the Pi checks it before it changes anything).
busy "Making the stick's fingerprint list" $(( NEED/150000000 + 5 )) sh -c "cd '$T' && find server docker-debs pi-programs kit-settings -type f ! -name '*.part' | sort | xargs -d '\n' sha256sum > SHA256SUMS" \
    || fail "could not make the fingerprint list"
busy "Writing everything out to the stick" 60 sync
say "  OK    $(du -sh "$T" | cut -f1) in $TOP"

say "6/6 Reading it all back from the stick to check it (about $((NEED/80000000/60+1)) minutes)"
# Drop what Linux remembers, so the check really reads the stick (needs sudo; without it the check is still useful).
[ -n "$FOLDER" ] || sudo -n sh -c 'echo 1 > /proc/sys/vm/drop_caches' 2>/dev/null || true
if busy "Checking every file on the stick" $(( NEED/80000000 + 5 )) sh -c "cd '$T' && sha256sum -c --quiet SHA256SUMS && sha256sum -c --quiet SHA256SUMS.top"; then
    say "  OK    every file matches"
else fail "a file on the stick does not match (see $LOG).  Run this again; if it repeats, use another stick."; fi
FP=$(cd "$T" && cat SHA256SUMS SHA256SUMS.top 2>/dev/null | sha256sum | cut -c1-16 | tr a-f A-F | sed 's/\(....\)/\1-/g; s/-$//')   # 7 Dec 2026: for a sealed kit's printed card
say "  Fingerprint for the kit card: $FP   (install.sh shows the same; write it on the card)"
say ""
if [ -n "$FOLDER" ]; then
    say "Done.  $TOP is ready in $FOLDER ($(du -sh "$T" | cut -f1)), made $when."
    say "Copy the whole folder $TOP onto the top of a USB stick (exFAT, 32 GB or more)."
    exit 0
fi
say "Done.  The stick is ready: $TOP ($(du -sh "$T" | cut -f1)), made $when."
say "Next: take it out with Safely remove (Manager, USB card), label it \"Pi offline install $(date '+%d %b %Y')\"."
say "On the Pi:  sudo mount /dev/sda1 /mnt    then    bash /mnt/$TOP/install.sh"
