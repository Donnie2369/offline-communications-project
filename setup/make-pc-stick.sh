#!/usr/bin/env bash
# make-pc-stick.sh - make the "PC offline install stick" on the QTH (31 Oct 2026, branch multiplatform).
#
# An Intel or AMD computer (an old laptop or desktop wiped to Ubuntu Server 26.04, a mini PC, or Ubuntu inside
# Windows) with NO network installs the whole server from this one USB stick: Docker for Ubuntu, the server's files,
# the Intel/AMD set of programs, this station's site settings.  The same idea as the Pi stick (make-pi-stick.sh).
#
# Run on the QTH (needs its internet once, for Docker's packages), from the server folder, with a USB stick plugged
# in (32 GB or more, exFAT, named KJ6TTN when it was formatted; the Manager may ask what the stick is for: choose
# "Leave it alone"):
#     bash setup/make-pc-stick.sh                make it (about 10 to 30 minutes; a line shows each step; sudo once)
#     bash setup/make-pc-stick.sh --windows      the same, plus what a Windows PC needs (docs/INSTALL-WINDOWS.md)
#     bash setup/make-pc-stick.sh --check        only check, change nothing
#     bash setup/make-pc-stick.sh --folder DIR   (3 Nov 2026) write KJ6TTN-PC-INSTALL into a folder on this server
#                                                instead of a stick (make-device-folders.sh uses it); add --windows too
#     bash setup/make-pc-stick.sh --kit-images   use the Recovery Kit's copy of the programs this server runs,
#                                                when there was no time to make the PC set (may be older)
# The PC set of programs is made first, once (about 15 to 30 minutes):  bash setup/save-images-arm64.sh --amd64
# Nothing on the stick is deleted: everything goes into one folder KJ6TTN-PC-INSTALL on it (an older copy of that
# folder is replaced file by file).  Nothing on this server changes except a cache in ~/.cache/kj6ttn-pc-stick.
#
# For tests only: MAKE_STICK_TEST=1 MAKE_STICK_TARGET=<folder standing in for the stick> MAKE_STICK_DEBS=<folder>
# skips Docker, sudo and the site settings.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
. setup/progress.sh
CHECK=no; WIN=no; KITIMG=no; FOLDER=""
while [ $# -gt 0 ]; do case "$1" in --check) CHECK=yes;; --windows) WIN=yes;; --kit-images) KITIMG=yes;;
    --folder) FOLDER="${2:?--folder needs a folder}"; shift;; esac; shift; done
TEST="${MAKE_STICK_TEST:-}"
RK=data/recovery-kit/9-rebuild-this-server
INST=$RK/Install_a_new_server
SET="$HOME/.cache/kj6ttn-amd64/out"
[ $KITIMG = yes ] && SET=$RK/This_server_s_Docker_images
WORK="$HOME/.cache/kj6ttn-pc-stick"; [ -n "$TEST" ] && WORK="${MAKE_STICK_TARGET:?}.work"
DEBS="${MAKE_STICK_DEBS:-$WORK/docker-debs}"
TOP=KJ6TTN-PC-INSTALL
mkdir -p "$WORK"; LOG="$WORK/make-pc-stick.log"; export SETUP_LOG="$LOG"
say()  { echo "$*" | tee -a "$LOG"; }
fail() { say "STOPPED: $*"; exit 1; }
say "== PC offline install stick, $(hostname), $(date '+%Y-%m-%d %H:%M')$( [ $CHECK = yes ] && echo ', CHECK ONLY')$( [ $WIN = yes ] && echo ', with the Windows parts')$( [ -n "$TEST" ] && echo ', TEST') =="
say "6 steps.  Steps 3 and 5 take the longest (a line shows each file)."

say "1/6 Checking this server's PC files (a few seconds)"
[ -f docker-compose.yml ] || fail "run this from the server folder (the one with docker-compose.yml)"
[ -n "$TEST" ] || docker info >/dev/null 2>&1 || fail "Docker is not answering for $(whoami)"
for f in server-files.tar.gz get-server.sh; do [ -f "$INST/$f" ] || fail "$INST/$f is missing (the Recovery Kit's Install a new server)"; done
for f in setup/stick-install.sh setup/stick-update.sh setup/stick-commands.sh; do [ -f "$f" ] || fail "$f is missing (old server files?)"; done
# Review 31 Oct: the PC gets the server files from Install a new server; they must already hold the PC pieces.
tar tzf "$INST/server-files.tar.gz" 2>/dev/null | grep -c '/setup/pc-keep-awake.sh$' >/dev/null \
    || fail "the Recovery Kit's Install a new server is older than the PC stick work.  Refresh it first (python3 setup/make-install-kit.py, as the update packages do)."
if ! ls "$SET"/*.tar >/dev/null 2>&1; then
    say "  There is no PC set of programs yet.  Make it first (about 15 to 30 minutes; the QTH keeps working):"
    say "      tmux new -s pc-images 'bash setup/save-images-arm64.sh --amd64; read _'"
    say "  In a hurry: bash setup/make-pc-stick.sh --kit-images  takes the copy of the programs this server runs."
    fail "no PC set of programs in $SET"
fi
if [ $KITIMG = yes ]; then
    say "  NOTE  using the Recovery Kit's copy of the programs this server runs ($(date -r "$SET" '+%d %b')); a kit-only"
    say "        program the QTH doesn't run may be missing (setup then names it).  Better: the PC set (see above)."
else
    if [ -e "$SET/BUILDING" ]; then
        fail "the PC set of programs is being made, or its last run stopped part way (tmux attach -t pc-images).  Run this when it says Done."
    fi
    [ -f "$SET/SHA256SUMS" ] || fail "the PC set has no SHA256SUMS: it did not finish.  Run bash setup/save-images-arm64.sh --amd64 again."
    # Never copy programs older than this server's code (the clean Pi install of 30 Oct ran the morning's forms program).
    if ! KJ6TTN_SET_NAME=PC python3 setup/pi-images-fresh.py check "$SET" | tee -a "$LOG" | sed 's/^/  /'; then
        say "  Make the PC programs again first (the unchanged ones are quick):"
        say "      tmux new -s pc-images 'bash setup/save-images-arm64.sh --amd64; read _'"
        fail "the PC programs are older than the code; the stick is unchanged"
    fi
fi
NPC=$(ls "$SET"/*.tar | wc -l)
say "  OK    $NPC PC programs, $(du -ch "$SET"/*.tar | tail -1 | cut -f1); server files of $(date -r "$INST/server-files.tar.gz" '+%d %b %H:%M')"

sticks=()
if [ -n "$FOLDER" ]; then say "2/6 The folder on this server (in place of a stick): $FOLDER"
    mkdir -p "$FOLDER" || fail "could not make $FOLDER"; sticks=("$FOLDER")
elif [ -n "$TEST" ]; then say "2/6 Finding the USB stick (test folder)"; mkdir -p "$MAKE_STICK_TARGET"; sticks=("$MAKE_STICK_TARGET")
else
    say "2/6 Finding the USB stick (plug it in now if it isn't; waits up to 2 minutes)"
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
    read -r -p "   Which one? (number) " pick </dev/tty
    [[ "$pick" =~ ^[0-9]+$ ]] && [ "$pick" -ge 1 ] && [ "$pick" -le ${#sticks[@]} ] || fail "no stick chosen; nothing changed"
    S="${sticks[$((pick-1))]}"
else S="${sticks[0]}"; fi
# A folder is copied onto a stick later by hand: the guide says to name that stick KJ6TTN (exFAT).
if [ -n "$FOLDER" ]; then FS=exfat; DEV="(folder)"; LABEL=KJ6TTN
elif [ -n "$TEST" ]; then FS=exfat; DEV="(test folder)"; LABEL=KJ6TTN
else FS=$(findmnt -no FSTYPE "$S"); DEV=$(findmnt -no SOURCE "$S"); LABEL=$(lsblk -no LABEL "$DEV" 2>/dev/null); fi
NEED=$(( $(du -cb "$SET"/*.tar | tail -1 | cut -f1) + $(du -sb "$INST" | cut -f1) + 400000000 ))
[ $WIN = yes ] && NEED=$((NEED + 1000000000))
OLD=0; [ -d "$S/$TOP" ] && OLD=$(du -sb "$S/$TOP" | cut -f1)     # an older copy here is replaced, so its room counts
HAVE=$(( $(df -B1 --output=avail "$S" | tail -1) + OLD ))
say "  OK    stick $DEV ($FS, named ${LABEL:-nothing}), $((HAVE/1000000000)) GB free for this, $((NEED/1000000000)) GB needed"
[ "$HAVE" -gt "$NEED" ] || fail "not enough room on the stick (needs $((NEED/1000000000)) GB).  Use a bigger stick; nothing changed."
if [ "$FS" = vfat ]; then
    big=$(find "$SET" "$INST" -type f -size +4000M | head -1)
    [ -z "$big" ] || fail "the stick is FAT32, which can't hold files over 4 GB ($(basename "$big")).  Format it as exFAT on a laptop first."
fi
case "$FS" in exfat|vfat|ntfs|ntfs3) ;;
    ext4|ext3) [ $WIN = yes ] && fail "Windows can't read an ext4 stick.  Format it as exFAT (named KJ6TTN) on a laptop first."
               say "  NOTE  ext4 works on Ubuntu; exFAT also works on Windows and Macs.";;
    *) fail "the stick's file system ($FS) isn't one a fresh PC reads; format it as exFAT";; esac
# 31 Oct: on the PC the stick is opened by its name (sudo mount -L KJ6TTN /mnt): no device names to guess.
[ "$LABEL" = KJ6TTN ] || say "  NOTE  the stick is not named KJ6TTN: on the PC type  sudo mount /dev/sdb1 /mnt  instead (START-HERE says so)"
if [ $CHECK = yes ]; then say ""; say "Check done: the stick can be made.  Nothing was changed.  Make it with:  bash setup/make-pc-stick.sh"; exit 0; fi

say "3/6 Docker for Ubuntu 26.04 (Intel/AMD): downloading the packages (about 5 minutes the first time)"
# In a throw-away Ubuntu 26.04 container, ask apt for Docker and everything it needs that a bare Ubuntu lacks.  The
# PC takes only what it is missing (its installer uses this folder as its only package source).  Kept 7 days.
WANT="docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin avahi-daemon libnss-mdns dnsmasq-base hostapd iptables chrony tmux"
if [ -f "$DEBS/Packages.gz" ] && { [ -n "$TEST" ] || { [ -n "$(find "$DEBS/Packages.gz" -mtime -7)" ] && [ "$(cat "$DEBS/WANTED" 2>/dev/null)" = "$WANT" ]; }; }; then
    say "  OK    from the cache ($(ls "$DEBS"/*.deb 2>/dev/null | wc -l) packages, $(date -r "$DEBS/Packages.gz" '+%d %b'))"
else
    [ -n "$TEST" ] && fail "(test) no packages in $DEBS"
    rm -rf "$DEBS.new"; mkdir -p "$DEBS.new"
    busy "Docker's packages (Ubuntu 26.04, Intel/AMD)" 300 docker run --rm --platform linux/amd64 \
        -e WANT="$WANT" -v "$DEBS.new:/out" ubuntu:26.04 bash -ec '
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -q
        apt-get install -y -q ca-certificates curl >/dev/null
        install -m 0755 -d /etc/apt/keyrings
        curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
        . /etc/os-release
        echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" > /etc/apt/sources.list.d/docker.list
        apt-get update -q
        rm -f /var/cache/apt/archives/*.deb
        apt-get install -y -q --download-only $WANT
        cp /var/cache/apt/archives/*.deb /out/
        apt-get install -y -q dpkg-dev >/dev/null
        cd /out && dpkg-scanpackages --multiversion . /dev/null 2>/dev/null | gzip -9 > Packages.gz
        echo "$VERSION_ID $VERSION_CODENAME" > UBUNTU-VERSION
        echo "$WANT" > WANTED
        chown -R '"$(id -u):$(id -g)"' /out' \
        || fail "Docker's packages could not be downloaded (internet? see $LOG); the stick is unchanged"
    ls "$DEBS.new"/docker-ce_*amd64.deb >/dev/null 2>&1 || fail "no Docker package came down (see $LOG); the stick is unchanged"
    rm -rf "$DEBS"; mv "$DEBS.new" "$DEBS"
    say "  OK    $(ls "$DEBS"/*.deb | wc -l) packages, $(du -sh "$DEBS" | cut -f1)"
fi
WINDIR="$WORK/windows"
if [ $WIN = yes ]; then
    say "   ... and the Windows parts: Windows' own Linux (WSL) and Ubuntu 26.04 for it (about 600 MB the first time)"
    mkdir -p "$WINDIR"
    if [ -z "$TEST" ]; then
        # WSL's installer from Microsoft's own GitHub releases page (the newest x64 .msi).
        if ! ls "$WINDIR"/wsl*.x64.msi >/dev/null 2>&1; then
            url=$(curl -fsSL https://api.github.com/repos/microsoft/WSL/releases/latest | python3 -c 'import json,sys
for a in json.load(sys.stdin).get("assets",[]):
    if a["name"].endswith(".x64.msi"): print(a["browser_download_url"]); break' 2>>"$LOG")
            [ -n "$url" ] && busy "WSL installer ($(basename "$url"))" 120 curl -fsSL -o "$WINDIR/$(basename "$url").part" "$url" \
                && mv -f "$WINDIR/$(basename "$url").part" "$WINDIR/$(basename "$url")" \
                || say "  NOTE  the WSL installer could not be downloaded; put wsl.<version>.x64.msi in $WINDIR by hand"
        fi
        # Ubuntu 26.04 for WSL, from Ubuntu's own site; its fingerprint is checked against Ubuntu's list.
        if ! ls "$WINDIR"/*wsl*amd64* >/dev/null 2>&1; then
            # 5 Nov 2026: Ubuntu publishes the WSL image with the release; the old cloud-images folder answers 404.
            base=https://releases.ubuntu.com/26.04
            f=$(curl -fsSL "$base/" 2>>"$LOG" | grep -oE 'href="[^"]*wsl-amd64\.wsl"' | head -1 | sed 's/^href="//; s/"$//')
            if [ -n "$f" ] && busy "Ubuntu 26.04 for WSL ($f)" 180 curl -fsSL -o "$WINDIR/$f.part" "$base/$f"; then
                sums=$(curl -fsSL "$base/SHA256SUMS" 2>/dev/null | grep -F "$f" | awk '{print $1}' | head -1)
                if [ -n "$sums" ] && [ "$(sha256sum "$WINDIR/$f.part" | cut -d' ' -f1)" != "$sums" ]; then
                    rm -f "$WINDIR/$f.part"; say "  NOTE  Ubuntu for WSL came down damaged (fingerprint); run this again"
                else mv -f "$WINDIR/$f.part" "$WINDIR/$f"; [ -n "$sums" ] && say "  OK    fingerprint matches Ubuntu's list"; fi
            else say "  NOTE  Ubuntu for WSL could not be downloaded; put ubuntu-26.04-wsl-amd64.wsl in $WINDIR by hand"; fi
        fi
    fi
    cp -p windows/*.ps1 windows/*.cmd windows/*.txt "$WINDIR/" 2>/dev/null
    ls "$WINDIR"/*.ps1 >/dev/null 2>&1 || fail "the Windows scripts are missing (windows/ folder of the server files)"
    say "  OK    Windows parts: $(cd "$WINDIR" && ls | tr '\n' ' ')"
    ls "$WINDIR"/*.msi >/dev/null 2>&1 && ls "$WINDIR"/*wsl*amd64* >/dev/null 2>&1 \
        || say "  NOTE  without both downloads the Windows PC must have WSL and Ubuntu already (it says so)"
fi

say "4/6 Writing the instructions"
STAGE="$WORK/stage"; rm -rf "$STAGE"; mkdir -p "$STAGE"
cp setup/stick-install.sh "$STAGE/install.sh"
cp setup/stick-update.sh "$STAGE/update.sh"
cp setup/stick-commands.sh "$STAGE/stick-commands.sh"
echo "pc amd64 (Intel/AMD computers; made $(date '+%Y-%m-%d %H:%M') on $(hostname))" > "$STAGE/STICK-KIND"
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
mnt="sudo mount -L KJ6TTN /mnt"; [ "$LABEL" = KJ6TTN ] || mnt="sudo mount /dev/sdb1 /mnt      (if that says 'does not exist': sudo mount /dev/sdc1 /mnt)"
# 25 Dec 2026: the full guide with pictures, beside START-HERE, so any laptop can open it with no internet
[ -f "$INST/install-guide.html" ] && cp "$INST/install-guide.html" "$STAGE/INSTALL-GUIDE.html"
cat > "$STAGE/START-HERE.txt" <<T
PC OFFLINE INSTALL STICK - made $when on $(hostname)

This stick installs the KJ6TTN server on an Intel or AMD computer with NO network: an old laptop or desktop,
a mini PC, or (with the windows folder) a Windows 10/11 PC.  Not for a Raspberry Pi (that has its own stick).
It holds: Docker for Ubuntu, the server's files, the Intel/AMD programs ($NPC), this station's site settings.

UBUNTU COMPUTER (the computer is wiped and runs only the server; guide: docs/INSTALL-PC-STICK.md)
BEFORE: Ubuntu Server 26.04 is installed on it (guide "Install a new server", parts A to D; with no network
pick "Continue without network").  You can sign in as your own user.  A laptop: keep it plugged in.
  1. Plug this stick in.
  2. Type:   $mnt
  3. Type:   bash /mnt/$TOP/install.sh
It shows the computer's clock and asks if it is right: look at a phone, then press Enter or type the phone's time
(like 20:12).  It checks the stick, installs Docker, puts the server's files in place (docker/auxcomm in your home
folder), copies the programs, asks about the lid on a laptop, then starts the server's setup questions.
About 20 to 40 minutes; a line always shows what it is doing.
Setup's questions: press Enter to keep the answer shown in [brackets].  Internet: n (no).
Content: Enter (skip; the library comes afterwards, below).  Portable kit for a shelter: y.
Kind of kit: 1 messaging only (on screen: USB stick only) on a small or old computer, 2 (full kit) otherwise.
Kit network: y when this computer hands out the addresses (plug laptops or a plain switch and the access point
into LAN 2, or into its only network port; that port NEVER goes into a home router or an EOC network).
With two network ports, LAN 1 is for your internet (a home router, Starlink, an EOC network), when there is any.

WHEN SETUP IS FINISHED, on a laptop: on the kit's own network open http://kj6ttn.com ; on LAN 1's side open
https://<server name>.local/forms/login or its link address (169.254..., in the list setup shows at the end).
Then copy the library and the install sticks from the station that made this stick: both LAN 1 ports and the laptop
on one plain switch; there: Manager > System > Share with a new server > Shares: Everything > Make a code; here:
Manager > Offline Resources > Copy from another station.  (User Guide: Build a new server in the field.)

$( [ $WIN = yes ] && printf '%s\n' 'WINDOWS PC (keeps Windows; guide: docs/INSTALL-WINDOWS.md; NOT TESTED ON WINDOWS YET)' \
  '  Open this stick in File Explorer, open the windows folder, right-click INSTALL.cmd, Run as administrator.' \
  '  It works only as a station that joins a network that is already there (not as a kit).' )

ALREADY INSTALLED? A newer stick: plug it in and type   update-server
(your answers, accounts and messages stay; it keeps the old files and says how to undo)

Run install.sh again any time: steps already done are skipped.
T
( cd "$STAGE" && sha256sum install.sh update.sh stick-commands.sh STICK-KIND MADE-ON START-HERE.txt $(ls INSTALL-GUIDE.html 2>/dev/null) > SHA256SUMS.top )
say "  OK"
KS="$WORK/kit-settings"; rm -rf "$KS"; mkdir -p "$KS"
if [ -n "$TEST" ]; then say "   (test: no site settings)"
else
    say "   ... and this station's site settings (website, info pages, Winlink forms library; no passwords; asks sudo; about 30 s, nothing shows until done)"
    { if [ -n "${KIT_SETTINGS_FILE:-}" ] && [ -s "$KIT_SETTINGS_FILE" ]; then   # 13 Dec 2026: made by the upkeep helper
      cp "$KIT_SETTINGS_FILE" "$KS/kit-settings-$(date +%Y%m%d).tar.gz"
  else bash setup/make-kit-settings.sh "$KS/kit-settings-$(date +%Y%m%d).tar.gz" >>"$LOG" 2>&1 </dev/tty; fi; } \
        && say "  OK    $(du -h "$KS"/*.tar.gz | cut -f1) of site settings" \
        || { rm -f "$KS"/*; say "  NOTE  the site settings could not be made (see $LOG); the stick works without them"; }
fi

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
T="$S/$TOP"; mkdir -p "$T/server" "$T/docker-debs" "$T/programs" "$T/kit-settings" || fail "could not write to the stick"
for f in "$STAGE"/*; do copy "$f" "$T/$(basename "$f")" || fail "copy failed: $f"; done
for f in "$INST"/*; do [ -f "$f" ] && { copy "$f" "$T/server/$(basename "$f")" || fail "copy failed: $f"; }; done
for f in "$DEBS"/*; do [ -f "$f" ] && { copy "$f" "$T/docker-debs/$(basename "$f")" || fail "copy failed: $f"; }; done
for f in "$SET"/*; do
    [ -f "$f" ] || continue
    case "$(basename "$f")" in *.tar|SHA256SUMS|README.txt|BUILT.txt) copy "$f" "$T/programs/$(basename "$f")" || fail "copy failed: $f";; esac
done
rm -f "$T/kit-settings"/*.tar.gz
for f in "$KS"/*; do [ -f "$f" ] && { copy "$f" "$T/kit-settings/$(basename "$f")" || fail "copy failed: $f"; }; done
if [ $WIN = yes ]; then mkdir -p "$T/windows"; for f in "$WINDIR"/*; do [ -f "$f" ] && { copy "$f" "$T/windows/$(basename "$f")" || fail "copy failed: $f"; }; done; fi
# 13 Dec 2026: take off files an earlier run left that this one did not write, so the stick holds exactly this
# version (the QTH's install folders still carried hundreds of November files beside the new ones).
gone=$(find "$T" -type f ! -name SHA256SUMS | grep -vxF -f "$KEEP" || true)
if [ -n "$gone" ]; then
    printf '%s\n' "$gone" | while IFS= read -r f; do rm -f -- "$f"; done
    say "  OK    took off $(printf '%s\n' "$gone" | wc -l) file(s) left from an earlier version"
fi
# One fingerprint list for the whole stick (the computer checks it before it changes anything).
busy "Making the stick's fingerprint list" $(( NEED/150000000 + 5 )) sh -c "cd '$T' && find server docker-debs programs kit-settings \$( [ -d windows ] && echo windows) -type f ! -name '*.part' | sort | xargs -d '\n' sha256sum > SHA256SUMS" \
    || fail "could not make the fingerprint list"
busy "Writing everything out to the stick" 60 sync
say "  OK    $(du -sh "$T" | cut -f1) in $TOP"

say "6/6 Reading it all back from the stick to check it (about $((NEED/80000000/60+1)) minutes)"
[ -n "$TEST$FOLDER" ] || sudo -n sh -c 'echo 1 > /proc/sys/vm/drop_caches' 2>/dev/null || true
if busy "Checking every file on the stick" $(( NEED/80000000 + 5 )) sh -c "cd '$T' && sha256sum -c --quiet SHA256SUMS && sha256sum -c --quiet SHA256SUMS.top"; then
    say "  OK    every file matches"
else fail "a file on the stick does not match (see $LOG).  Run this again; if it repeats, use another stick."; fi
FP=$(cd "$T" && cat SHA256SUMS SHA256SUMS.top 2>/dev/null | sha256sum | cut -c1-16 | tr a-f A-F | sed 's/\(....\)/\1-/g; s/-$//')   # 7 Dec 2026: for a sealed kit's printed card
say "  Fingerprint for the kit card: $FP   (install.sh shows the same; write it on the card)"
say ""
if [ -n "$FOLDER" ]; then
    say "Done.  $TOP is ready in $FOLDER ($(du -sh "$T" | cut -f1)), made $when."
    say "Copy the whole folder $TOP onto the top of a USB stick (exFAT, named KJ6TTN, 32 GB or more)."
    exit 0
fi
say "Done.  The stick is ready: $TOP ($(du -sh "$T" | cut -f1)), made $when."
say "Next: take it out with Safely remove (Manager, USB card), label it \"PC offline install $(date '+%d %b %Y')\"."
say "On the PC (Ubuntu installed, signed in):   $mnt     then    bash /mnt/$TOP/install.sh"
[ $WIN = yes ] && say "On a Windows PC: windows folder > right-click INSTALL.cmd > Run as administrator."
exit 0
