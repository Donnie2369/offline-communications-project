#!/usr/bin/env bash
# install-server / update-server (KJ6TTN, 31 Oct 2026): find the Pi offline install stick, open it (read only) at
# /mnt, and run its install.sh (a new server) or update.sh (bring an installed server up to the stick).
set -uo pipefail
what=install; case "$(basename "$0")" in update-server) what=update;; esac
[ "$(id -u)" != 0 ] || { echo "Run it as your own user, without sudo:   $(basename "$0")"; exit 1; }
top=KJ6TTN-PI-INSTALL
if [ ! -f "/mnt/$top/$what.sh" ]; then
    echo "Looking for the Pi stick (a few seconds) ..."
    mountpoint -q /mnt && sudo umount /mnt 2>/dev/null
    found=""
    for dev in $(lsblk -lnpo NAME,TYPE | awk '$2=="part"{print $1}'); do
        case "$dev" in /dev/mmcblk*|/dev/nvme*) continue;; esac          # the Pi's own card or drive
        sudo mount -o ro "$dev" /mnt 2>/dev/null || continue
        [ -f "/mnt/$top/$what.sh" ] && { found=$dev; break; }
        sudo umount /mnt 2>/dev/null
    done
    [ -n "$found" ] || { echo "No Pi stick found.  Plug it into a blue USB port, wait 5 seconds, then type:  $(basename "$0")"; exit 1; }
    echo "   ok  the Pi stick ($found), opened read only"
fi
exec bash "/mnt/$top/$what.sh"
