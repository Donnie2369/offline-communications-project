#!/usr/bin/env bash
# install-server / update-server for any KJ6TTN install stick (setup/stick-commands.sh, 31 Oct 2026, multiplatform).
# Installed by the stick's install.sh as /usr/local/bin/install-server (update-server is a link to it).
# Finds the right stick for this computer (KJ6TTN-PC-INSTALL on Intel/AMD, KJ6TTN-PI-INSTALL on a Pi), opens it
# read only at /mnt, and runs its install.sh (a new server) or update.sh (bring an installed server up to the stick).
# Only USB drives are tried, never this computer's own disks.  Inside Windows (WSL) the stick is a drive letter.
#
# For tests: STICK_FIND_ONLY=1 prints what it found and stops; STICK_TEST_ARCH pretends to be another processor;
# STICK_WSL_ROOT is where Windows drive letters appear (default /mnt).
set -uo pipefail
what=install; case "$(basename "$0")" in update-server) what=update;; esac
[ -n "${STICK_FIND_ONLY:-}" ] || [ "$(id -u)" != 0 ] || { echo "Run it as your own user, without sudo:   $(basename "$0")"; exit 1; }
case "${STICK_TEST_ARCH:-$(uname -m)}" in
    aarch64|arm64) tops="KJ6TTN-PI-INSTALL";;
    x86_64)        tops="KJ6TTN-PC-INSTALL";;
    *) echo "This computer ($(uname -m)) can't run the server."; exit 1;;
esac
run() {  # run FOLDER : the stick's script, or just say where it is
    if [ -n "${STICK_FIND_ONLY:-}" ]; then echo "found: $1/$what.sh"; exit 0; fi
    exec bash "$1/$what.sh"
}
# Already open at /mnt?
for t in $tops; do [ -f "/mnt/$t/$what.sh" ] && run "/mnt/$t"; done
# Inside Windows: a stick is a drive letter (E: is /mnt/e).
if grep -qi microsoft /proc/sys/kernel/osrelease 2>/dev/null || [ -n "${STICK_WSL_ROOT:-}" ]; then
    # Review 31 Oct: Windows drive letters are mounted only when Ubuntu starts; a stick plugged in later is mounted here.
    if [ -z "${STICK_WSL_ROOT:-}" ]; then
        for l in d e f g h i j k l m n o p q r s t u v w x y z; do
            mountpoint -q "/mnt/$l" && continue
            [ -e "/mnt/c/Windows" ] || break
            sudo mkdir -p "/mnt/$l" && sudo mount -t drvfs "${l^^}:" "/mnt/$l" 2>/dev/null || sudo rmdir "/mnt/$l" 2>/dev/null
        done
    fi
    for d in "${STICK_WSL_ROOT:-/mnt}"/[c-z]; do
        for t in $tops; do [ -f "$d/$t/$what.sh" ] && { echo "   ok  the install stick is drive ${d##*/}: in Windows"; run "$d/$t"; }; done
    done
    echo "No install stick found.  Plug it in, wait until Windows shows it in File Explorer, then type again:  $(basename "$0")"
    exit 1
fi
echo "Looking for the install stick (a few seconds) ..."
mountpoint -q /mnt && sudo umount /mnt 2>/dev/null
found=""
# Partitions on USB disks only (lsblk's TRAN is on the disk row; PKNAME links a partition to its disk).
while read -r dev type pk; do
    [ "$type" = part ] || continue
    [ "$(lsblk -dno TRAN "/dev/${pk##*/}" 2>/dev/null)" = usb ] || continue
    sudo mount -o ro "$dev" /mnt 2>/dev/null || continue
    for t in $tops; do [ -f "/mnt/$t/$what.sh" ] && { found="/mnt/$t"; break 2; }; done
    sudo umount /mnt 2>/dev/null
done < <(lsblk -lnpo NAME,TYPE,PKNAME)
[ -n "$found" ] || { echo "No install stick found.  Plug it into a USB port (blue if there is one), wait 5 seconds, then type:  $(basename "$0")"; exit 1; }
echo "   ok  the install stick, opened read only at /mnt"
run "$found"
