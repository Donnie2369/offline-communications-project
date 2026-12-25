#!/usr/bin/env bash
# import-data.sh - copy the library, File Browser files and Recovery Kit from a seed drive (2026-10-20).
#
# A seed drive is any USB drive that holds a station's Data backup (the Manager's Backups card writes
# KJ6TTN-backup/library, filebrowser and recovery-kit, plus the tag file KJ6TTN-backup/.auxcomm-backup-drive).
# This finds it by itself, opens it READ-ONLY (the drive is never changed), copies into this server's data
# folder, then checks every file arrived with the same size. Run again any time: only what is missing or
# different is copied, so it also carries on after an interruption.
#
#     bash setup/import-data.sh              find the drive, ask, copy, check
#     bash setup/import-data.sh --check      only compare drive and server (nothing copied)
#
# Called by setup.sh (question "content"); can also be run on its own from the folder with docker-compose.yml.
set -uo pipefail

APP="$(pwd)"
DATA="$APP/data"
TOP=KJ6TTN-backup
TAG=.auxcomm-backup-drive
MNT=/mnt/kj6ttn-seed
CHECK_ONLY=; [ "${1:-}" = --check ] && CHECK_ONLY=1
# drive folder -> server folder (under data/)
PARTS=("library:kiwix" "filebrowser:filebrowser/data" "recovery-kit:recovery-kit")

say()  { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
human() { numfmt --to=si --suffix=B "${1:-0}" 2>/dev/null || echo "$1 bytes"; }
[ -f "$APP/docker-compose.yml" ] || { echo "Run this from the folder that holds docker-compose.yml."; exit 1; }

find_seed() {  # prints the folder that holds KJ6TTN-backup, mounting a USB partition read-only if needed
    local dir
    for dir in /media/kj6ttn-usb/* /media/*/* /mnt/* "$MNT" ${SEED_DIR:-}; do
        [ -f "$dir/$TOP/$TAG" ] && { echo "$dir"; return 0; }
    done
    [ -n "${SEED_DIR:-}" ] && return 1
    local dev fs
    while read -r dev fs; do
        case "$fs" in exfat|vfat|ntfs|ntfs3|ext4) ;; *) continue;; esac
        findmnt -rn -S "/dev/$dev" >/dev/null && continue        # already mounted somewhere else
        sudo mkdir -p "$MNT"
        if sudo mount -o ro "/dev/$dev" "$MNT" 2>/dev/null; then
            [ -f "$MNT/$TOP/$TAG" ] && { echo "$MNT"; return 0; }
            sudo umount "$MNT"
        fi
    done < <(lsblk -rno NAME,FSTYPE,TRAN,HOTPLUG | awk '$2!="" && ($3=="usb" || $4=="1") {print $1, $2}'; \
             lsblk -rno NAME,FSTYPE,PKNAME | awk '$2!="" {print $1, $2, $3}' | while read -r n f p; do
                 [ -n "$p" ] && [ "$(lsblk -dno TRAN "/dev/$p" 2>/dev/null)" = usb ] && echo "$n $f"; done)
    return 1
}

compare() {  # compare SRC DST -> prints files missing or a different size on DST; returns their count
    rsync -rn --size-only --out-format='%n' "$1/" "$2/" 2>/dev/null | grep -v '/$'
}

SEED="$(find_seed)" || { echo "No seed drive found. Plug in a drive that holds a Data backup (folder $TOP) and run again."; exit 2; }
say "Seed drive found: $SEED/$TOP"
[ -f "$SEED/$TOP/CONTENTS.txt" ] && sed -n '1,6p' "$SEED/$TOP/CONTENTS.txt" | sed 's/^/   /'
total=0
for p in "${PARTS[@]}"; do
    src="$SEED/$TOP/${p%%:*}"
    if [ -d "$src" ]; then
        b=$(du -sb "$src" 2>/dev/null | cut -f1); n=$(find "$src" -type f | wc -l); total=$((total + b))
        note "$(printf '%-13s %8s  %6d files' "${p%%:*}" "$(human "$b")" "$n")"
    else
        note "$(printf '%-13s (not on this drive)' "${p%%:*}")"
    fi
done
mkdir -p "$DATA"
free=$(df -B1 --output=avail "$DATA" | tail -1)
note "Total $(human "$total"); free on this server's data drive: $(human "$free")"

if [ -z "$CHECK_ONLY" ]; then
    [ "$total" -lt "$free" ] || { echo "Not enough room on $(df --output=target "$DATA" | tail -1). Nothing copied."; exit 3; }
    if [ -z "${SETUP_ANSWER_copy:-}" ]; then
        read -r -p "Copy it onto this server now? (first kit: 1.7 TB in 34 minutes from a USB SSD; a hard disk or stick is slower) [Y/n] " a </dev/tty || a=y
        case "${a:-y}" in [Nn]*) echo "Nothing copied."; exit 0;; esac
    fi
    start=$(date +%s)
    # A long copy outlasts sudo's 15-minute memory of the password; keep it fresh so closing the drive at the
    # end does not ask again (2026-10-21: "the password to unmount was weird").
    if [ "$SEED" = "$MNT" ]; then ( while sleep 240; do sudo -n -v 2>/dev/null || exit; done ) & KEEP=$!; fi
    for p in "${PARTS[@]}"; do
        src="$SEED/$TOP/${p%%:*}"; dst="$DATA/${p##*:}"
        [ -d "$src" ] || continue
        say "Copying ${p%%:*} -> data/${p##*:}"
        mkdir -p "$dst"
        rsync -rt --size-only --info=progress2 --no-inc-recursive "$src/" "$dst/" || note "rsync reported a problem with ${p%%:*}; the check below shows what is missing."
    done
    mins=$(( ($(date +%s) - start) / 60 ))
    note "Copy time: $mins minutes for $(human "$total")"
    COPIED="minutes=$mins bytes=$total"
    [ -n "${KEEP:-}" ] && kill "$KEEP" 2>/dev/null
fi

say "Check: every file on the drive is on this server with the same size"
bad=0
for p in "${PARTS[@]}"; do
    src="$SEED/$TOP/${p%%:*}"; dst="$DATA/${p##*:}"
    [ -d "$src" ] || continue
    miss="$(compare "$src" "$dst")"; c=$(printf '%s' "$miss" | grep -c . || true)
    if [ "$c" -eq 0 ]; then note "OK   ${p%%:*}: $(find "$src" -type f | wc -l) files, all present"
    else bad=$((bad + c)); note "MISSING ${p%%:*}: $c file(s) missing or a different size, for example:"; printf '%s\n' "$miss" | head -5 | sed 's/^/        /'; fi
done
mkdir -p "$DATA/forms/submissions/manager" 2>/dev/null
printf '%s seed=%s missing=%d %s\n' "$(date -Is)" "$SEED" "$bad" "${COPIED:-}" >> "$DATA/import-data.log" 2>/dev/null
if [ "$bad" -eq 0 ]; then say "All files present."; else say "$bad file(s) missing: run 'bash setup/import-data.sh' again to copy them."; fi
if [ "$SEED" = "$MNT" ]; then   # we opened it, so we close it: then it is safe to unplug
    sync; if sudo umount "$MNT" 2>/dev/null; then note "Seed drive closed: you can unplug it now."
    else note "Close the seed drive before unplugging it: sudo umount $MNT  (asks for your password)"; fi
fi
[ "$bad" -eq 0 ]
