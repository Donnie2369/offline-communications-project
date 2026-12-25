#!/usr/bin/env bash
# mac-server.sh - an Intel Mac running Ubuntu as a server (22 Nov 2026, being tested).
#     sudo bash setup/mac-server.sh            check this Mac and make the Mac changes (a minute; more with downloads)
#     sudo bash setup/mac-server.sh --check    only say what it finds; change nothing (no sudo needed)
#     sudo bash setup/mac-server.sh --undo     put back what it changed
# What it does, only on a Mac (Apple Inc. in the firmware's system information):
#   - says which Mac it is and whether it is on the tested / expected / untested list (same list as the boot stick);
#   - a MacBook: keeps running with the lid closed and never sleeps (setup/pc-keep-awake.sh);
#   - fans: installs mbpfan, so the fans follow the temperature (Ubuntu leaves a Mac's fans slow and the Mac hot);
#   - a Mac with the T2 chip (2018-2020): installs the T2 kernel from the Recovery Kit, for its keyboard, trackpad and
#     fans (only when the checked file is there);
#   - says whether the Mac's own Wi-Fi works and what the network cable needs (a USB-C adapter on newer MacBooks).
# Nothing else changes.  The undo list is in /var/backups/kj6ttn-mac/UNDO.txt.
# For tests: MAC_ROOT=<folder> reads the Mac's details from <folder>/sys/... and writes under <folder> only;
# commands are written to <folder>/commands.txt, not run.
set -uo pipefail
R="${MAC_ROOT:-}"
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
APP="${MAC_APP:-$(cd "$HERE/.." && pwd)}"
MODE="${1:-apply}"
BK="$R/var/backups/kj6ttn-mac"
STAMP="$R/etc/kj6ttn/mac.txt"

say()  { echo "   $*"; }
run()  { if [ -n "$R" ]; then echo "$*" >> "$R/commands.txt"; return 0; fi; "$@"; }   # a test run writes the commands down
dmi()  { cat "$R/sys/class/dmi/id/$1" 2>/dev/null | tr -d '\0' | head -1; }

vendor="$(dmi sys_vendor)"
model="$(dmi product_name)"
case "$vendor" in
    "Apple Inc."|"Apple Computer, Inc.") ;;
    *) echo "Not a Mac (the firmware says '${vendor:-nothing}'). Nothing to do."; exit 0;;
esac
case "$MODE" in apply|--check|--undo) ;; *) echo "Use: sudo bash $0 [--check|--undo]"; exit 2;; esac
[ "$MODE" = --check ] || [ -n "$R" ] || [ "$(id -u)" = 0 ] || { echo "Run it with sudo:   sudo bash $0"; exit 1; }

# --- which Mac: the same list as the boot stick (docs/BOOT-STICK.md, "Apple Macs") ---------------------------
t2=no; list=untested; note=""
case "$model" in
    MacBookPro14,2) list=tested; note="tested on 22 Nov 2026 (as a boot stick laptop)";;
    MacBookPro15,*|MacBookPro16,*|MacBookAir8,*|MacBookAir9,*|Macmini8,*|iMac20,*|iMacPro1,*|MacPro7,*)
        t2=yes; list=untested; note="a Mac with the T2 chip: needs the T2 kernel";;
    MacBookPro9,*|MacBookPro10,*|MacBookPro11,*|MacBookPro12,*|MacBookPro13,*|MacBookPro14,*|MacBook8,*|MacBook9,*|MacBook10,*|\
    MacBookAir5,*|MacBookAir6,*|MacBookAir7,*|Macmini6,*|Macmini7,*|iMac13,*|iMac14,*|iMac15,*|iMac16,*|iMac17,*|iMac18,*)
        list=expected; note="a 2012-2017 Intel Mac: expected to work";;
    MacBookPro[1-8],*|MacBook[1-7],*|MacBookAir[1-4],*|Macmini[1-5],*|iMac[1-9],*|iMac1[0-2],*)
        list=untested; note="older than 2012: untested, may be too slow or have 32-bit start-up";;
    Mac1[3-9],*|Mac[2-9][0-9],*|MacBookPro17,*|MacBookPro18,*|MacBookAir10,*|iMac21,*)
        echo "This is an Apple-chip Mac ($model). Ubuntu doesn't install on it here: use UTM (Recovery Kit). Nothing to do."
        exit 0;;
esac
laptop=no; case "$model" in MacBook*) laptop=yes;; esac
running_t2=no; case "$(uname -r)" in *t2*) running_t2=yes;; esac

echo "This Mac: $model ($list: $note)"

# --- --undo ------------------------------------------------------------------------------------------------
if [ "$MODE" = --undo ]; then
    echo "Putting the Mac changes back"
    if [ -f "$BK/installed-mbpfan" ]; then run apt-get remove -y mbpfan >/dev/null 2>&1 && say "ok  mbpfan removed"; rm -f "$BK/installed-mbpfan"; fi
    if [ -f "$BK/ran-keep-awake" ]; then
        if [ -n "$R" ]; then say "(test: pc-keep-awake.sh --undo)"; else bash "$APP/setup/pc-keep-awake.sh" --undo; fi
        rm -f "$BK/ran-keep-awake"
    fi
    [ -f "$BK/installed-t2" ] && say "The T2 kernel stays (taking it out would leave the keyboard dead). To remove it: sudo apt remove $(cat "$BK/installed-t2")"
    rm -f "$STAMP"
    echo "Done."
    exit 0
fi

# --- what it finds (also --check) ----------------------------------------------------------------------------
wifi=""; for n in "$R"/sys/class/net/wl*; do [ -e "$n" ] && { wifi="${n##*/}"; break; }; done
cable=""; for n in "$R"/sys/class/net/e*; do [ -e "$n" ] && { cable="${n##*/}"; break; }; done
broadcom=no
if [ -n "$R" ]; then [ -f "$R/lspci.txt" ] && grep -qi 'network controller.*broadcom\|14e4:43' "$R/lspci.txt" && broadcom=yes
else lspci -nn 2>/dev/null | grep -i 'network controller' | grep -qi 'broadcom\|14e4' && broadcom=yes; fi
smc=no; [ -d "$R/sys/devices/platform/applesmc.768" ] && smc=yes
has_mbpfan=no
if [ -n "$R" ]; then [ -f "$R/var/lib/dpkg/mbpfan" ] && has_mbpfan=yes; else dpkg -s mbpfan >/dev/null 2>&1 && has_mbpfan=yes; fi
t2deb="$(ls "$APP"/data/recovery-kit/9-rebuild-this-server/t2-mac-kernel/*/linux-image-*-t2-*_amd64.deb 2>/dev/null | head -1)"

say "Network cable: ${cable:-none found (newer MacBooks need a USB-C or Thunderbolt network adapter; plug it in and run this again)}"
if [ -n "$wifi" ]; then say "Wi-Fi: $wifi works"
elif [ "$broadcom" = yes ]; then say "Wi-Fi: not working (a Broadcom chip). Use the network cable. With internet, 'sudo apt install bcmwl-kernel-source' may bring it up (untested)."
else say "Wi-Fi: none found. Use the network cable."; fi
[ "$laptop" = yes ] && say "A MacBook: its battery carries it through a short power cut. Keep it plugged in."
[ "$laptop" = no ]  && say "A desktop Mac: after a power cut it may stay off. Test it: pull the plug, put it back, see if it starts."
say "Start-up: hold the Option key at power-on to choose what it starts from (Ubuntu shows as 'EFI Boot')."
if [ "$t2" = yes ] && [ "$running_t2" = no ]; then
    say "T2 kernel: needed and not running yet.$([ -n "$t2deb" ] && echo " The Recovery Kit has it." || echo " Not in the Recovery Kit yet (Offline Resources > Recovery Kit > T2 Mac kernel).")"
fi
[ "$MODE" = --check ] && { echo "(Check only: nothing changed.)"; exit 0; }

# --- the changes ---------------------------------------------------------------------------------------------
mkdir -p "$BK" "$(dirname "$STAMP")"
[ -e "$BK/UNDO.txt" ] || cat > "$BK/UNDO.txt" <<U
Undo the Mac changes (made $(date '+%Y-%m-%d %H:%M')):
  sudo bash ~/docker/auxcomm/setup/mac-server.sh --undo
It removes mbpfan (if this script installed it) and lets the lid put a MacBook to sleep again.
A T2 kernel it installed is left in place (taking it out would leave the keyboard dead).
U
bad=0
if [ "$laptop" = yes ]; then
    if [ -n "$R" ]; then say "(test: pc-keep-awake.sh)"; touch "$BK/ran-keep-awake"
    elif bash "$APP/setup/pc-keep-awake.sh" | sed 's/^/   /'; then touch "$BK/ran-keep-awake"
    else say "PROBLEM: the lid setting was not made"; bad=1; fi
fi
if [ "$smc" = yes ] && [ "$has_mbpfan" = no ]; then
    if run apt-get install -y mbpfan >/dev/null 2>&1; then
        run systemctl enable --now mbpfan >/dev/null 2>&1; touch "$BK/installed-mbpfan"; say "ok  fans follow the temperature (mbpfan)"
    else say "NOTE  mbpfan could not be installed (no internet?). The Mac may run hot. Later: sudo apt install mbpfan"; bad=1; fi
elif [ "$has_mbpfan" = yes ]; then say "ok  fans: mbpfan already installed"
else say "NOTE  the Mac's fan controller (applesmc) isn't showing; fans are left to the firmware"; fi
if [ "$t2" = yes ] && [ "$running_t2" = no ]; then
    if [ -n "$t2deb" ]; then
        if run dpkg -i "$t2deb" >/dev/null 2>&1; then
            dpkg-deb -f "$t2deb" Package > "$BK/installed-t2" 2>/dev/null || basename "$t2deb" > "$BK/installed-t2"
            say "ok  T2 kernel installed: restart, and choose it if the start-up menu asks"
        else say "PROBLEM: the T2 kernel did not install"; bad=1; fi
    else say "NOTE  T2 kernel not here: get it in the Recovery Kit, then run this again"; bad=1; fi
fi
{ echo "model=$model"; echo "list=$list"; echo "t2=$t2"; echo "at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"; } > "$STAMP"
[ "$bad" = 0 ] && echo "Done. Undo: sudo bash $APP/setup/mac-server.sh --undo" || echo "Done, with the notes above."
exit 0
