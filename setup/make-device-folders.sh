#!/usr/bin/env bash
# make-device-folders.sh - one folder per kind of computer in the Recovery Kit, holding exactly what to copy onto
# its SD card and USB sticks (3 Nov 2026: "for every device we have or are thinking of, a folder on the
# server, organized accordingly, part of the full offline library").  Nothing is installed on any device.
#
# Run on the QTH, from the server folder, after both sets of programs are made (save-images-arm64.sh and
# save-images-arm64.sh --amd64):
#     bash setup/make-device-folders.sh          make or refresh them (about 15 to 40 minutes; sudo asked twice)
#   13 Dec 2026: every station runs this by itself while it has internet (host/upkeep, after each update); typing it
#   by hand still works.
#     bash setup/make-device-folders.sh --check  only check, change nothing
#
# It makes, in data/recovery-kit/9-rebuild-this-server/Install_on_each_device:
#   READ ME FIRST.txt
#   Raspberry Pi 5/              1 - Write to SD card / 2 - Add contents to SD card / 3 - Add contents to USB drive
#   PC or laptop (Intel or AMD)/ 1 - Write to USB drive (Ubuntu installer) / 2 - Add contents to USB drive
#   Windows laptop (keeps Windows)/  Add contents to USB drive   (the same files as the PC's, linked: no extra space)
#   Chromebook/                  READ ME FIRST.txt (two ways; the wiped way uses the PC files, linked)
#   Mac/                         READ ME FIRST.txt (not ready)
# The big downloads (Ubuntu, Raspberry Pi Imager, Rufus, balenaEtcher) come from the Recovery Kit's own copies;
# a missing one is listed in that folder's READ ME FIRST, never fetched here.
# Nothing outside Install_on_each_device changes.  Inside it, the linked copies (Windows, Chromebook) are rebuilt
# each time: they hold no file of their own.
#
# For tests only: DEVICE_FOLDERS_TEST=1 DEVICE_FOLDERS_KIT=<pretend recovery kit>  (no stick makers, no sudo)
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
. setup/progress.sh
CHECK=no; [ "${1:-}" = --check ] && CHECK=yes
TEST="${DEVICE_FOLDERS_TEST:-}"
KIT="${DEVICE_FOLDERS_KIT:-data/recovery-kit}"
RK="$KIT/9-rebuild-this-server"
INST="$RK/Install_a_new_server"
OUT="$RK/Install_on_each_device"
WORK="$HOME/.cache/kj6ttn-device-folders"; [ -n "$TEST" ] && WORK="$KIT.work"
mkdir -p "$WORK"; LOG="$WORK/make-device-folders.log"; export SETUP_LOG="$LOG"
say()  { echo "$*" | tee -a "$LOG"; }
fail() { say "STOPPED: $*"; exit 1; }
when="$(date '+%Y-%m-%d %H:%M')"
PI="$OUT/Raspberry Pi 5"
PC="$OUT/PC or laptop (Intel or AMD)"
WIN="$OUT/Windows laptop (keeps Windows)"
CB="$OUT/Chromebook"
MAC="$OUT/Mac"
PI1="$PI/1 - Write to SD card"; PI2="$PI/2 - Add contents to SD card"; PI3="$PI/3 - Add contents to USB drive"
PC1="$PC/1 - Write to USB drive (Ubuntu installer)"; PC2="$PC/2 - Add contents to USB drive"

say "== Device folders in the Recovery Kit, $(hostname), $when$( [ $CHECK = yes ] && echo ', CHECK ONLY') =="
say "7 steps.  Steps 3 and 4 take the longest (they make the Pi and PC install folders; a line shows each file)."

# newest file matching a name pattern under a folder (empty if none)
newest() { find "$1" -type f -name "$2" ! -name '*.part' 2>/dev/null | sort -V | tail -1; }
# fingerprints of the files in a folder (not SHA256SUMS itself, not half-copied files)
sums() { ( cd "$1" && find . -maxdepth 1 -type f ! -name SHA256SUMS ! -name '*.part' ! -name '.*' -printf '%f\n' | sort | xargs -r -d '\n' sha256sum > SHA256SUMS ) 2>>"$LOG"; }
# copy or link one file: a hard link when it can (no extra room), else a copy; skip when already the same
put() {  # put SRC DESTDIR
    local src=$1 dst mb
    dst="$2/$(basename "$1")"
    [ -f "$dst" ] && [ "$(stat -c %s "$dst")" = "$(stat -c %s "$src")" ] && cmp -s "$src" "$dst" && return 0
    rm -f "$dst.part"
    ln "$src" "$dst.part" 2>/dev/null && mv -f "$dst.part" "$dst" && return 0
    mb=$(( $(stat -c %s "$src") / 1000000 ))
    busy "$(basename "$src") ($mb MB)" $(( mb/80 + 2 )) sh -c "cp '$src' '$dst.part' && mv -f '$dst.part' '$dst'"
}
crlf() { sed 's/$/\r/'; }   # READ ME files open in Notepad too

say "1/7 Checking what this server has (a few seconds)"
[ -f docker-compose.yml ] || fail "run this from the server folder (the one with docker-compose.yml)"
[ -d "$KIT" ] || fail "no Recovery Kit folder at $KIT"
for f in vendor-data pi-first-start.sh server-files.tar.gz; do
    [ -f "$INST/$f" ] || fail "$INST/$f is missing (the Recovery Kit's Install a new server)"
done
IMG=$(newest "$KIT/1-operating-systems" 'ubuntu-*-preinstalled-server-arm64+raspi.img.xz')
ISO=$(newest "$KIT/1-operating-systems" 'ubuntu-*-live-server-amd64.iso')
mapfile -t IMAGER < <(find "$KIT/1-operating-systems" -path '*Imager*' -type f \( -name '*.exe' -o -name '*.dmg' -o -name '*.AppImage' -o -name '*amd64.deb' \) ! -name '*.part' 2>/dev/null | sort -V)
# 24 Dec 2026: the portable Rufus (rufus-<version>p.exe), as the guides say: it runs straight from the folder with
# nothing to install (a borrowed laptop).  The standard one only when the kit has no portable one.
RUFUS=$(find "$KIT/2-rescue-tools" -path '*Rufus*' -type f -name 'rufus-*p.exe' ! -name '*arm64*' 2>/dev/null | sort -V | tail -1)
[ -n "$RUFUS" ] || RUFUS=$(find "$KIT/2-rescue-tools" -path '*Rufus*' -type f -name 'rufus-*.exe' ! -name '*arm64*' 2>/dev/null | sort -V | tail -1)
mapfile -t ETCHER < <(find "$KIT/2-rescue-tools" -path '*Etcher*' -type f \( -name '*Setup*.exe' -o -name '*x64.dmg' -o -name '*arm64.dmg' -o -name '*_amd64.deb' \) ! -name '*.part' 2>/dev/null | sort -V)
# 3 Nov: the Recovery Kit keeps the last two versions; a device folder takes only the newest
newest_only() { local v; v=$(printf '%s\n' "$@" | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | sort -V | tail -1); [ -n "$v" ] && printf '%s\n' "$@" | grep -F -- "$v" || printf '%s\n' "$@"; }
[ ${#ETCHER[@]} -gt 0 ] && mapfile -t ETCHER < <(newest_only "${ETCHER[@]}")
[ ${#IMAGER[@]} -gt 0 ] && mapfile -t IMAGER < <(newest_only "${IMAGER[@]}")
missing=()
[ -n "$IMG" ]   && say "  OK    Pi system: $(basename "$IMG")"      || missing+=("Ubuntu Server for Raspberry Pi (...+raspi.img.xz)")
[ -n "$ISO" ]   && say "  OK    PC system: $(basename "$ISO")"      || missing+=("Ubuntu Server (...-live-server-amd64.iso)")
[ ${#IMAGER[@]} -gt 0 ] && say "  OK    Raspberry Pi Imager: ${#IMAGER[@]} file(s)" || missing+=("Raspberry Pi Imager")
[ -n "$RUFUS" ] && say "  OK    Rufus: $(basename "$RUFUS")"        || missing+=("Rufus")
[ ${#ETCHER[@]} -gt 0 ] && say "  OK    balenaEtcher: ${#ETCHER[@]} file(s)" || missing+=("balenaEtcher")
for m in "${missing[@]}"; do say "  NOTE  not in the Recovery Kit yet: $m (its folder's READ ME FIRST says so; the rest still works)"; done
if [ $CHECK = yes ]; then
    [ -n "$TEST" ] || { bash setup/make-pi-stick.sh --check >/dev/null 2>&1 </dev/null; } || say "  NOTE  the Pi install folder can't be made yet: bash setup/make-pi-stick.sh --check  says why"
    say ""; say "Check done.  Nothing was changed.  Make them with:  bash setup/make-device-folders.sh"; exit 0
fi
mkdir -p "$PI1" "$PI2" "$PI3" "$PC1" "$PC2" "$WIN" "$CB" "$MAC" || fail "could not write in $OUT"
# 3 Nov 2026: the data backup leaves this folder out (it is made again from the Recovery Kit and the program sets in
# minutes; its links would be counted and copied twice).  See backup/data_copy.py NOT_BACKED_UP.
printf 'Made by setup/make-device-folders.sh; not copied by the data backup (run it again to remake).\n' > "$OUT/.not-backed-up"

# An older Imager/Etcher left by an earlier run is a link to (or copy of) a file the Recovery Kit still keeps, so
# taking it out of the device folder loses nothing.
wanted=" "; for f in "${IMAGER[@]}" "${ETCHER[@]}"; do wanted+="$(basename "$f") "; done
for d in "$PI1" "$PC1"; do for f in "$d"/*; do [ -f "$f" ] || continue
    case "$(basename "$f")" in *[Ii]mager*|*[Ee]tcher*) [[ "$wanted" == *" $(basename "$f") "* ]] || rm -f "$f";; esac
done; done
say "2/7 Raspberry Pi 5: SD card files (a minute or two)"
[ -n "$IMG" ] && { put "$IMG" "$PI1" || fail "could not copy $(basename "$IMG")"; }
for f in "${IMAGER[@]}"; do put "$f" "$PI1" || fail "could not copy $(basename "$f")"; done
# vendor-data keeps its exact name and Linux line ends (the Pi reads it as it is)
cp -p "$INST/vendor-data" "$INST/pi-first-start.sh" "$PI2/" || fail "could not copy the SD card files"
sums "$PI1"
( cd "$PI2" && sha256sum vendor-data pi-first-start.sh > SHA256SUMS )
say "  OK"

say "3/7 Raspberry Pi 5: USB drive files (the Pi install folder; about 10 to 20 minutes, sudo once)"
if [ -n "$TEST" ]; then mkdir -p "$PI3/KJ6TTN-PI-INSTALL"; echo test > "$PI3/KJ6TTN-PI-INSTALL/START-HERE.txt"
else bash setup/make-pi-stick.sh --folder "$PI3" || fail "the Pi install folder was not made (see above); steps 1-2 are done"; fi
say "  OK"

say "4/7 PC or laptop: USB drive files (the PC install folder, with the Windows parts; about 10 to 20 minutes, sudo once)"
[ -n "$ISO" ] && { put "$ISO" "$PC1" || fail "could not copy $(basename "$ISO")"; }
[ -n "$RUFUS" ] && { put "$RUFUS" "$PC1" || fail "could not copy $(basename "$RUFUS")"; }
for f in "${ETCHER[@]}"; do put "$f" "$PC1" || fail "could not copy $(basename "$f")"; done
sums "$PC1"
if [ -n "$TEST" ]; then mkdir -p "$PC2/KJ6TTN-PC-INSTALL/windows"; echo test > "$PC2/KJ6TTN-PC-INSTALL/START-HERE.txt"
else bash setup/make-pc-stick.sh --windows --folder "$PC2" || fail "the PC install folder was not made (see above); steps 1-3 are done"; fi
say "  OK"

say "5/7 Windows laptop and Chromebook: the same PC files, linked (no extra room; a few seconds)"
# These folders hold only links to the PC files, marked with .linked-copy: rebuilt from scratch each time.
relink() {  # relink SRC DEST
    local dst=$2
    if [ -d "$dst" ]; then
        [ -e "$dst/.linked-copy" ] || fail "$dst is not a linked copy made by this script; left alone (nothing changed there)"
        rm -rf "$dst"
    fi
    mkdir -p "$(dirname "$dst")"
    cp -al "$1" "$dst" 2>>"$LOG" || cp -a "$1" "$dst" || fail "could not make $dst"
    echo "Made by setup/make-device-folders.sh $when: links to $1 (same files, no extra room). Rebuilt each run." > "$dst/.linked-copy"
}
relink "$PC2" "$WIN/Add contents to USB drive"
relink "$PC1" "$CB/1 - Write to USB drive (Ubuntu installer)"
relink "$PC2" "$CB/2 - Add contents to USB drive"
say "  OK"

say "6/7 Writing each folder's READ ME FIRST (a few seconds)"
miss_line() { local m; for m in "${missing[@]}"; do case "$m" in *"$1"*) echo "NOT HERE YET: $m.  Get it from the station's Recovery Kit (group 1 or 2) once it has downloaded, or from its own website.";; esac; done; }
{ cat <<T
INSTALL ON EACH DEVICE - made $when on $(hostname)
====================================================
One folder for each kind of computer.  Each holds exactly what goes onto that computer's SD card or USB
drive, in numbered folders, done in order.  Nothing here installs by itself: you copy, then follow the
READ ME FIRST in that computer's folder.

  Raspberry Pi 5 ................... the small messaging kit (USB stick messaging; Pi 4 works too)
  PC or laptop (Intel or AMD) ...... a mini PC or an old laptop, wiped and turned into a server
  Windows laptop (keeps Windows) ... the server inside Windows, beside Winlink Express (NOT TESTED YET)
  Chromebook ....................... wiped to Ubuntu, then like the PC (NOT TESTED YET)
  Mac .............................. not ready

WHAT THE FOLDER NAMES MEAN
  "Write to SD card" / "Write to USB drive"   use a writing program (Raspberry Pi Imager, Rufus or
        balenaEtcher, all included) to WRITE the system file onto the card or drive.  This erases it.
  "Add contents to SD card" / "Add contents to USB drive"   plain COPY: drag the files or folder onto the
        card or drive in File Explorer (Windows) or Finder (Mac).  Nothing is erased.

USB DRIVES: 32 GB or larger.  Format them exFAT (Windows: right-click the drive > Format > exFAT) and
name them KJ6TTN.  Copy the KJ6TTN-... folder itself onto the top of the drive, not just what is inside it.

GETTING THESE FILES OFF THE SERVER
  - File Browser (operators): open the recovery-kit folder, select the folder you need, Download (as zip),
    then unzip it onto the drive.
  - Or plug the USB drive into the station itself and run, from PuTTY:
      bash setup/make-pi-stick.sh      (Pi)        bash setup/make-pc-stick.sh --windows      (PC, Windows)
    Those write the same KJ6TTN-... folder straight onto the drive and check it.
T
} | crlf > "$OUT/READ ME FIRST.txt"

{ cat <<T
RASPBERRY PI 5 - made $when
=======================
You need: a laptop (Windows, Mac or Linux), a microSD card (64 GB or more) and a card reader marked SDXC,
a USB drive (32 GB or more, exFAT, named KJ6TTN), and the official 27 W Raspberry Pi power supply.

1 - WRITE TO SD CARD   (on the laptop; erases the card; about 10 minutes)
    a. Install Raspberry Pi Imager from this folder (Windows .exe, Mac .dmg, Linux .AppImage or .deb).
       Install it to the laptop's own drive (C:), NOT the card.
    b. Imager: Device = Raspberry Pi 5.  Operating system = scroll down to "Use custom", pick the
       ubuntu-...-preinstalled-server-arm64+raspi.img.xz file in this folder.  Storage = the card.
    c. Skip Imager's own settings (no Wi-Fi, no user).  Write, let it verify.  Take the card out, put it back.
$(miss_line Raspberry)
2 - ADD CONTENTS TO SD CARD   (still on the laptop; plain copy)
    Copy the file  vendor-data  onto the card's drive named "system-boot".  Its name must stay exactly
    vendor-data (no .txt).  pi-first-start.sh is the spare: if you forget vendor-data, copy that instead
    and on the Pi type  sudo bash /boot/firmware/pi-first-start.sh
    Eject the card.

3 - ADD CONTENTS TO USB DRIVE   (plain copy)
    Copy the whole folder  KJ6TTN-PI-INSTALL  onto the top of the USB drive.

ON THE PI (no network needed)
    Card in, screen and keyboard on, power on.  Sign in as  ubuntu / ubuntu , set a new password, answer the
    questions (date and time, your own user).  Then plug in the USB drive and type:   install-server
    About 20 to 40 minutes.  Guide: docs/PI-EDITION.md (in the server files) or the Install Guide page.
T
} | crlf > "$PI/READ ME FIRST.txt"

{ cat <<T
PC OR LAPTOP (INTEL OR AMD) - made $when
=================================
For a mini PC, desktop or old laptop that becomes the server.  It is WIPED: everything on it is erased.
You need: two USB drives (8 GB or more for 1; 32 GB or more for 2, exFAT, named KJ6TTN).

1 - WRITE TO USB DRIVE (UBUNTU INSTALLER)   (on any laptop; erases that drive; about 10 minutes)
    Windows: Rufus (in this folder; no install needed).  Mac or Linux: balenaEtcher.
    Pick the ubuntu-...-live-server-amd64.iso file, pick the drive, Start.
$(miss_line "Ubuntu Server (")$(miss_line Rufus)$(miss_line Etcher)
2 - ADD CONTENTS TO USB DRIVE   (plain copy)
    Copy the whole folder  KJ6TTN-PC-INSTALL  onto the top of the second drive.

ON THE COMPUTER
    Start it from drive 1 (boot menu key: F12 on Dell, F7 on Beelink, often F9, F10 or Esc) and install
    Ubuntu Server (guide "Install a new server", parts A to D; with no network: "Continue without network").
    Sign in, plug in drive 2, then type:
        sudo mount -L KJ6TTN /mnt
        bash /mnt/KJ6TTN-PC-INSTALL/install.sh
    About 20 to 40 minutes.  Guide: docs/INSTALL-PC-STICK.md
T
} | crlf > "$PC/READ ME FIRST.txt"

{ cat <<T
WINDOWS LAPTOP (KEEPS WINDOWS) - made $when          NOT TESTED ON A REAL WINDOWS LAPTOP YET
====================================
The server runs inside Windows, so the same laptop can also run Winlink Express.  Windows is kept.
Limits: it can't be the network (a travel router or access point hands out the addresses; no Wi-Fi pop-up,
no kj6ttn.com name: phones open the laptop's own address), and no USB sticks for messages (download them as a
zip from the Manager instead).  Needs: Windows 10 or 11, 64-bit, 8 GB memory best, 40 GB free on C:,
virtualization turned on (the installer checks and says how), an administrator sign-in.

ADD CONTENTS TO USB DRIVE   (plain copy; the same files as the PC folder)
    Copy the whole folder  KJ6TTN-PC-INSTALL  onto a USB drive (exFAT, named KJ6TTN, 32 GB or more).

ON THE LAPTOP
    Open the drive in File Explorer > KJ6TTN-PC-INSTALL > windows.  Right-click INSTALL.cmd >
    Run as administrator > Yes.  Answer with Enter.  If it restarts Windows, run INSTALL.cmd again.
    About 20 to 40 minutes.  Guide: docs/INSTALL-WINDOWS.md.  Undo: C:\KJ6TTN\UNDO.cmd
For an event: turn off sleep and pause Windows updates.
T
} | crlf > "$WIN/READ ME FIRST.txt"

{ cat <<T
CHROMEBOOK - made $when          NOT TESTED YET (first test planned November 2026)
==========
Two ways.  Check the processor first: Settings > About ChromeOS > Diagnostics, or the model name online.

A. WIPE IT TO UBUNTU, THEN IT IS A PC   (Intel or AMD Chromebooks only; erases ChromeOS)
   1. On the Chromebook, with internet: replace its start-up firmware with MrChromebox's "UEFI Full ROM"
      (https://docs.mrchromebox.tech - check the model is listed; write protection must be turned off first,
      usually by unplugging the battery or removing a screw; this is a technician's job, done once).
   2. Then exactly as the PC folder:  "1 - Write to USB drive (Ubuntu installer)" and
      "2 - Add contents to USB drive" here are the same files, and the PC folder's READ ME FIRST has the steps.
   Most Chromebooks have no network port: add a USB network adapter for the kit network.

B. KEEP CHROMEOS, USE ITS BUILT-IN LINUX   (Intel, AMD or ARM; personal Chromebooks only)
   Not ready yet: ChromeOS's Linux is Debian, not Ubuntu, so it needs its own small start script.  Coming
   after the first test.  A Chromebook can't make its own Wi-Fi with no internet: it needs a travel router.
T
} | crlf > "$CB/READ ME FIRST.txt"

{ cat <<T
MAC - made $when          NOT READY
===
A Mac can't be the server yet (plan only: docs/MULTIPLATFORM-PLAN.md, part 4).  A Mac CAN write the cards
and drives for the other computers: Raspberry Pi Imager and balenaEtcher (Mac versions) are in the
Raspberry Pi 5 and PC folders.
T
} | crlf > "$MAC/READ ME FIRST.txt"
say "  OK"

say "7/7 Checks (nothing shows until each is done)"
ok=0; bad=0
# 3 Nov 21:30 (first real run): each check in its own subshell, so one check's "cd" or "exit" can't upset the next
check() { if ( set +o pipefail; eval "$2" ) >>"$LOG" 2>&1; then say "  OK    $1"; ok=$((ok+1)); else say "  FAIL  $1"; bad=$((bad+1)); fi; }
check "Pi SD card files match their fingerprints" "cd '$PI2' && sha256sum -c --quiet SHA256SUMS"
check "Pi write-to-card files match their fingerprints" "cd '$PI1' && { [ ! -s SHA256SUMS ] || sha256sum -c --quiet SHA256SUMS; }"
check "PC write-to-drive files match their fingerprints" "cd '$PC1' && { [ ! -s SHA256SUMS ] || sha256sum -c --quiet SHA256SUMS; }"
check "Pi install folder is there" "[ -f '$PI3/KJ6TTN-PI-INSTALL/START-HERE.txt' ]"
check "PC install folder is there, with the Windows parts" "[ -f '$PC2/KJ6TTN-PC-INSTALL/START-HERE.txt' ] && [ -d '$PC2/KJ6TTN-PC-INSTALL/windows' ]"
check "Windows and Chromebook folders hold the PC files" "[ -f '$WIN/Add contents to USB drive/KJ6TTN-PC-INSTALL/START-HERE.txt' ] && [ -f '$CB/2 - Add contents to USB drive/KJ6TTN-PC-INSTALL/START-HERE.txt' ]"
check "every device folder has its READ ME FIRST" "for d in '$OUT' '$PI' '$PC' '$WIN' '$CB' '$MAC'; do [ -s \"\$d/READ ME FIRST.txt\" ] || exit 1; done"
say ""
say "$ok OK, $bad FAIL.  Folders: $OUT ($(du -sh "$OUT" 2>/dev/null | cut -f1) on disk; linked copies take no extra room)."
[ ${#missing[@]} -gt 0 ] && say "Not in the Recovery Kit yet (listed in the READ ME FIRST files): ${missing[*]}"
say "Log: $LOG"
[ "$bad" = 0 ]
