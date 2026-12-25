#!/usr/bin/env bash
# pi-first-start.sh - a Raspberry Pi's first start, with no network (30 Oct 2026).
# The easy way (31 Oct design: "the entry should be as short as possible"): on the laptop, right after
# writing the card, copy the one file  vendor-data  (Install_a_new_server) onto the card's "system-boot" drive.
# On the Pi's first start it sets the time zone and name by itself, puts this script in as the command  setup ,
# and the first sign-in starts it: press Enter, type your password.  Nothing to remember.
# Any time later, or on a card without vendor-data:   sudo setup    or   sudo bash /boot/firmware/pi-first-start.sh
# It asks, one question at a time, pressing Enter keeps what is shown in [brackets]:
#   1. time zone   2. date and time (the Pi has no clock battery unless one was added)
#   3. the Pi's name   4. your own user, who can use sudo (you type its password; nothing is saved in any file)
# Every step takes a few seconds.  It can be run again: a step already done just says so.
# The files it changes are kept first in /var/backups/pi-first-start/before, with UNDO.txt.
set -uo pipefail
say()  { echo "$*"; }
fail() { echo "STOPPED: $*"; exit 1; }
[ "$(id -u)" = 0 ] || fail "run it with sudo:   sudo bash $0"
# Every question says what pressing Enter does (30 Oct: say it for future users, on each question).
ask()  { local q="$1" def="$2" a h=""; [ -n "$def" ] && h=" (just press Enter to keep it)"
         read -r -p "$q [$def]$h: " a; echo "${a:-$def}"; }
BK=/var/backups/pi-first-start/before
mkdir -p "$BK"
for f in /etc/hostname /etc/hosts /etc/timezone; do [ -f "$f" ] && [ ! -e "$BK${f}" ] && { mkdir -p "$BK/etc"; cp -a "$f" "$BK$f"; }; done
# The undo list is written once (a later run adds to it, never replaces it; review 30 Oct).
[ -e "$BK/../UNDO.txt" ] || cat > "$BK/../UNDO.txt" <<U
Undo pi-first-start (each line on its own, with sudo):
  sudo cp -a $BK/etc/hostname $BK/etc/hosts /etc/      (the Pi's old name)
  sudo timedatectl set-timezone $(timedatectl show -p Timezone --value 2>/dev/null || echo Etc/UTC)
  sudo rm -f /etc/cloud/cloud.cfg.d/99-kj6ttn-keep-name.cfg
  A user made here stays until removed by hand:  sudo deluser <name>   (only with the owner's OK)
U
say ""
say "== First start for this Raspberry Pi: 5 short questions =="
say "   Press Enter to keep what is shown in [brackets]."
say ""

say "1/5 Time zone"
tz=$(ask "    Time zone" "America/Los_Angeles")
if timedatectl list-timezones 2>/dev/null | grep -qx "$tz"; then
    timedatectl set-timezone "$tz" && say "    OK    $tz"
else
    say "    '$tz' is not a time zone name (like America/Los_Angeles, America/Denver, America/New_York); kept $(timedatectl show -p Timezone --value)"
fi

say ""
say "2/5 Date and time"
say "    The Pi thinks it is:  $(date '+%Y-%m-%d %H:%M  (%A %d %B %Y, %I:%M %p)')"
while true; do
    ok=$(ask "    Is that right, within a few minutes? (y/n)" "y")
    case "$ok" in [Yy]*) say "    OK    kept"; break;; esac
    when=$(ask "    Type the date and time now, like 2026-10-30 13:35" "")
    if [ -n "$when" ] && date -d "$when" >/dev/null 2>&1; then
        date -s "$when" >/dev/null && say "    OK    now $(date '+%Y-%m-%d %H:%M')"
        # Keep it across a restart: a Pi 5 with its clock battery holds it; without one, Ubuntu starts from the last saved time.
        hwclock --systohc 2>/dev/null || true
        break
    fi
    say "    That didn't look like a date and time; try again (year-month-day hour:minute)."
done

say ""
say "3/5 This Pi's name (shown on the network and in the prompt)"
cur=$(hostname)
name=$(ask "    Name" "$( [ "$cur" = ubuntu ] && echo kj6ttn-pi || echo "$cur")")
if ! [[ "$name" =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$ ]]; then
    say "    '$name' can't be a name (small letters, numbers and - only); kept $cur"; name=$cur
fi
if [ "$name" = "$cur" ]; then say "    OK    already $name"
else
    hostnamectl set-hostname "$name"
    # Without this line sudo says "unable to resolve host" after a rename.
    if grep -q '^127\.0\.1\.1' /etc/hosts; then sed -i "s/^127\.0\.1\.1.*/127.0.1.1 $name/" /etc/hosts
    else echo "127.0.1.1 $name" >> /etc/hosts; fi
    # Ubuntu's first-start helper could otherwise put the old name back.
    [ -d /etc/cloud/cloud.cfg.d ] && echo "preserve_hostname: true" > /etc/cloud/cloud.cfg.d/99-kj6ttn-keep-name.cfg
    say "    OK    $name"
fi

say ""
say "4/5 Your own user (use it from now on instead of ubuntu)"
user=$(ask "    User name" "kj6ttn")
if ! [[ "$user" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]]; then fail "'$user' can't be a user name (small letters and numbers). Steps 1-3 are done; run this again for step 4."; fi
if id "$user" >/dev/null 2>&1; then
    say "    $user is already here"
else
    say "    Type a password for $user twice (your typing may show as stars, or not at all: both are normal, the keyboard is working).  Write it down somewhere safe."
    # Newer Ubuntu calls the empty "full name" option --comment; older ones --gecos.
    opt=--gecos; adduser --help 2>&1 | grep -q -- '--comment' && opt=--comment
    until adduser "$opt" "" "$user"; do say "    That didn't work (passwords different?); try again, or Ctrl+C to stop."; deluser "$user" >/dev/null 2>&1; done
fi
usermod -aG sudo "$user" && say "    OK    $user can use sudo"
getent group docker >/dev/null && usermod -aG docker "$user" 2>/dev/null

say ""
say "5/5 Power supply"
# 30 Oct (rehearsal): a Pi 5 uses full power only when the supply tells it, over USB-C, that it gives 5 A (the
# official 27 W supply does).  A good 12 V to 5 V 5 A converter can't say so; these two settings make the Pi trust
# it: usb_max_current_enable=1 (config.txt) and PSU_MAX_CURRENT=5000 (the Pi's start-up chip).  Only for a supply
# that really gives 5 A: on a weaker one the Pi could switch off under load instead of limiting its USB ports.
CFG=/boot/firmware/config.txt
# 31 Oct 2026 (multiplatform): only a Pi 5 asks.  A Pi 4 uses its official 15 W (5.1 V 3 A) supply and has no such setting.
model="$(tr -d '\0' < /proc/device-tree/model 2>/dev/null)"
if [ -n "$model" ] && ! echo "$model" | grep -q 'Raspberry Pi 5'; then
    say "    OK    ${model}: use its official supply (a Pi 4: 5.1 V 3 A, 15 W).  Nothing to set."
elif grep -q '^usb_max_current_enable=1' "$CFG" 2>/dev/null; then say "    OK    already set to trust a 5 A supply"
else
    say "    Only for a supply that really gives 5 A (5V 5A), when the Pi says \"not capable of supplying 5A\"."
    say "    The official Raspberry Pi 27 W supply doesn't need it.  If unsure, answer n."
    pw=$(ask "    Is this Pi on a 5 A supply that isn't the official one? (y/n)" "n")
    case "$pw" in
        [Yy]*)
            [ -f "$BK/config.txt" ] || cp -a "$CFG" "$BK/config.txt"
            printf '\n# KJ6TTN pi-first-start: trust this 5 A supply (not the official one)\nusb_max_current_enable=1\n' >> "$CFG"
            if command -v rpi-eeprom-config >/dev/null 2>&1; then
                t=$(mktemp); rpi-eeprom-config > "$t" 2>/dev/null
                rpi-eeprom-config > "$BK/eeprom-before.txt" 2>/dev/null
                sed -i '/^PSU_MAX_CURRENT=/d' "$t"; echo "PSU_MAX_CURRENT=5000" >> "$t"
                if rpi-eeprom-config --apply "$t" >/dev/null 2>&1; then say "    OK    set; it takes effect after a restart (sudo reboot)"
                else say "    Half done: config.txt is set, the start-up chip was not (send this to the project team)"; fi
                rm -f "$t"
            else say "    Half done: config.txt is set; rpi-eeprom-config is missing, so the start-up chip was not"; fi
            echo "  Power: remove the usb_max_current_enable lines from $CFG (copy in $BK/config.txt); start-up chip: sudo rpi-eeprom-config --apply $BK/eeprom-before.txt" >> "$BK/../UNDO.txt";;
        *) say "    OK    left as it is";;
    esac
fi

# 31 Oct 2026 : find the Pi stick by itself.  Two one-word commands mount it (read only) and run its
# install.sh or update.sh, so nobody types a mount line or a path:   install-server     update-server
cat > /usr/local/bin/install-server <<'CMD'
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
CMD
chmod 755 /usr/local/bin/install-server && ln -sf install-server /usr/local/bin/update-server

# 8 Nov 2026 (found on a Pi): some Pi images list only the release and security updates, so Ubuntu's regular
# fixes never come.  Add -updates and -backports, as a PC has (a copy of the file is kept first).
SRC=/etc/apt/sources.list.d/ubuntu.sources
if [ -f "$SRC" ] && grep -q '^Suites:' "$SRC" && ! grep -Eq '^Suites:.*-updates' "$SRC"; then
    [ -e "$BK$SRC" ] || { mkdir -p "$BK$(dirname "$SRC")"; cp -a "$SRC" "$BK$SRC"; }
    sed -i 's/^Suites: \([a-z]*\)$/Suites: \1 \1-updates \1-backports/' "$SRC" &&
        say "   Ubuntu's regular updates turned on (they were off on this Pi image)"
    grep -q 'ubuntu.sources' "$BK/../UNDO.txt" 2>/dev/null || echo "  sudo cp -a $BK$SRC $SRC      (Ubuntu's update list as it was)" >> "$BK/../UNDO.txt"
fi

say ""
say "== Done =="
say "   Time:  $(date '+%Y-%m-%d %H:%M %Z')    Name: $(hostname)    User: $user"
say "   Next:  1. type  exit , then sign in as $user.  The prompt will read  $user@$(hostname):~\$"
say "          2. Pi stick in a blue USB port, then type:   install-server"
say "             (an installed Pi takes a newer stick with:   update-server )"
say "   Undo:  /var/backups/pi-first-start/UNDO.txt"
mkdir -p /var/lib/kj6ttn && date '+%Y-%m-%d %H:%M' > /var/lib/kj6ttn/pi-first-start.done   # stops the sign-in prompt
# 30 Oct (rehearsal): Ubuntu's first-start helper (cloud-init) printed its last lines over the sign-in prompt at every
# start, so the screen looked stuck.  Its job is done once the Pi is set up; stop it running at each start.
if [ -d /etc/cloud ] && [ ! -e /etc/cloud/cloud-init.disabled ]; then
    touch /etc/cloud/cloud-init.disabled && echo "  Start-up messages: sudo rm /etc/cloud/cloud-init.disabled   (turns Ubuntu's first-start helper back on)" >> "$BK/../UNDO.txt"
fi
