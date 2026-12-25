#!/bin/bash
# Put this server back together on a fresh Ubuntu computer from a system backup.
#
#   1. Install Ubuntu Server (26.04 LTS) and make your user (it need not be kj6ttn).
#   2. Copy the system backup file over (WinSCP), then unpack it:
#        tar xzf system-backup-YYYYMMDD-HHMMZ.tar.gz
#   3. Look first (changes nothing):
#        sudo bash system-backup-*/restore.sh
#   4. Then do it (asks before each step):
#        sudo bash system-backup-*/restore.sh --do
#      With the data drive plugged in and mounted (library, File Browser, Recovery Kit):
#        sudo bash system-backup-*/restore.sh --do --data /media/backupdrive/kj6ttn-data
#      With the Recovery Kit's offline Docker packages (no internet):
#        sudo bash system-backup-*/restore.sh --do --debs /path/to/recovery-kit/docker-debs
#
# It never deletes anything.  Files it would overwrite are kept with .before-restore
# at the end of their name.  Settings that belong to the old machine (network,
# disks, host name) are not copied over; they are put in /root/restore-reference
# for you to read.  See RESTORE.txt.
set -uo pipefail

BK="$(cd "$(dirname "$0")" && pwd)"
DO=0; DATA=""; DEBS=""; YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --do) DO=1 ;;
    --yes) YES=1 ;;
    --data) DATA="${2:-}"; shift ;;
    --debs) DEBS="${2:-}"; shift ;;
    -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1 (see --help)"; exit 2 ;;
  esac
  shift
done

say()  { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
TODO=()
todo() { TODO+=("$*"); }
ask() {
  # ask "question": yes only when --do, and the person says y (or --yes was given)
  [ "$DO" = 1 ] || { note "(check only: would $1)"; return 1; }
  [ "$YES" = 1 ] && return 0
  local a; read -r -p "   $1? [y/N] " a; [[ "$a" =~ ^[Yy] ]]
}
keep_old() { [ -e "$1" ] && [ ! -e "$1.before-restore" ] && cp -a "$1" "$1.before-restore"; return 0; }

[ "$(id -u)" = 0 ] || { echo "Run it with sudo: sudo bash $0 $*"; exit 1; }
[ -f "$BK/MANIFEST.json" ] && [ -d "$BK/auxcomm" ] || { echo "This does not look like an unpacked system backup ($BK)."; exit 1; }
command -v python3 >/dev/null || { echo "python3 is needed (it comes with Ubuntu)."; exit 1; }

mf() { python3 -c "import json,sys; d=json.load(open('$BK/MANIFEST.json')); v=d.get('$1'); print(' '.join(v) if isinstance(v,list) else (v or ''))"; }
OLD_FOLDER="$(mf server_folder)"; OLD_HOME="$(mf server_home)"
USER_T="${SUDO_USER:-}"
[ -n "$USER_T" ] && [ "$USER_T" != root ] || { echo "Run it with sudo from your own user, not as root directly."; exit 1; }
HOME_T="$(getent passwd "$USER_T" | cut -d: -f6)"
NEW_FOLDER="$HOME_T/docker/auxcomm"
OLD_IP="$(grep -rhoE '192\.168\.[0-9]+\.[0-9]+' "$BK/auxcomm/docker-compose.shelterdns.yml" 2>/dev/null | head -1)"
[ -n "$OLD_IP" ] || OLD_IP=192.168.208.83
IFACE="$(ip route show default 2>/dev/null | awk '{print $5; exit}')"
NEW_IP="$(ip -4 -o addr show "$IFACE" 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | head -1)"
MAC="$(cat /sys/class/net/"$IFACE"/address 2>/dev/null)"

say "What this backup is"
note "Made:        $(mf made)  by $(mf by)"
note "Old folder:  $OLD_FOLDER"
note "New folder:  $NEW_FOLDER   (user $USER_T)"
note "Old address: $OLD_IP"
note "This computer: $NEW_IP on $IFACE (network card $MAC)"
[ "$DO" = 1 ] || note "CHECK ONLY: nothing will be changed.  Run again with --do to do it."

# --- 1. Docker -------------------------------------------------------------------
say "1. Docker"
if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
  note "Docker is already installed: $(docker --version)"
else
  if [ -n "$DEBS" ]; then
    note "Will install Docker from the offline packages in $DEBS"
    if ask "install Docker from $DEBS"; then apt-get install -y "$DEBS"/*.deb || { echo "Docker install failed."; exit 1; }; fi
  else
    note "Will install Docker from Ubuntu's own packages (docker.io, docker-compose-v2); needs internet or a local mirror."
    if ask "install Docker with apt"; then apt-get update && apt-get install -y docker.io docker-compose-v2 || { echo "Docker install failed; try --debs with the Recovery Kit's packages."; exit 1; }; fi
  fi
  [ "$DO" = 1 ] && usermod -aG docker "$USER_T" && note "Added $USER_T to the docker group (log out and in again to use docker without sudo)."
fi

# --- 2. The Docker folder ---------------------------------------------------------
say "2. The Docker folder (settings, records, code) -> $NEW_FOLDER"
if [ -e "$NEW_FOLDER/docker-compose.yml" ]; then
  note "$NEW_FOLDER already has a docker-compose.yml: files there will be kept as *.before-restore where replaced."
fi
if ask "copy the Docker folder into $NEW_FOLDER"; then
  mkdir -p "$NEW_FOLDER"
  [ -e "$NEW_FOLDER/docker-compose.yml" ] && keep_old "$NEW_FOLDER/docker-compose.yml"
  # a kit links data to its big drive (data -> /srv/data/auxcomm-data): keep the link, fill what it points to
  copy_ok=1
  if [ -L "$NEW_FOLDER/data" ] && [ -d "$BK/auxcomm/data" ]; then
    if [ ! -d "$NEW_FOLDER/data" ]; then
      # 2026-10-23 review: a link to a drive that isn't mounted would be silently skipped
      echo "  STOPPED: $NEW_FOLDER/data points to $(readlink "$NEW_FOLDER/data"), which isn't there."
      echo "  Plug in / mount the big drive (see /etc/fstab, label kitdata), then run restore.sh again."
      exit 1
    fi
    ( cd "$BK/auxcomm" && for n in .[!.]* * ; do [ -e "$n" ] && [ "$n" != data ] && { cp -a "$n" "$NEW_FOLDER/" || exit 1; }; done ) || copy_ok=0
    cp -a "$BK/auxcomm/data/." "$NEW_FOLDER/data/" || copy_ok=0
    chown -R "$USER_T": "$NEW_FOLDER/data/" 2>/dev/null
  else
    cp -a "$BK/auxcomm/." "$NEW_FOLDER/" || copy_ok=0
  fi
  mkdir -p "$NEW_FOLDER/data/kiwix" "$NEW_FOLDER/data/filebrowser/data" "$NEW_FOLDER/data/recovery-kit" "$NEW_FOLDER/data/info/data" || copy_ok=0
  chown -R "$USER_T": "$HOME_T/docker"
  [ -d "$NEW_FOLDER/data/letsencrypt" ] && chown -R root: "$NEW_FOLDER/data/letsencrypt" 2>/dev/null
  if [ "$copy_ok" = 1 ]; then note "Copied."; else
    echo "  STOPPED: some files could not be copied (see the messages above); the server was not started."; exit 1; fi
fi

# Paths written into the compose files point at the old folder.
if [ "$OLD_FOLDER" != "$NEW_FOLDER" ]; then
  n=$(grep -rl --include='*.yml' --include='.env' -F "$OLD_FOLDER" "$BK/auxcomm" 2>/dev/null | wc -l)
  note "The old folder name appears in $n settings file(s); they will be changed to $NEW_FOLDER."
  if ask "change $OLD_FOLDER to $NEW_FOLDER in those files"; then
    grep -rl --include='*.yml' --include='.env' -F "$OLD_FOLDER" "$NEW_FOLDER" 2>/dev/null | while read -r f; do
      keep_old "$f"; sed -i "s#$OLD_FOLDER#$NEW_FOLDER#g" "$f"; note "changed: ${f#$NEW_FOLDER/}"
    done
  fi
fi

# --- 3. The address -----------------------------------------------------------------
say "3. The server's address"
if [ "$NEW_IP" = "$OLD_IP" ]; then
  note "This computer already has $OLD_IP: nothing to change."
else
  note "Easiest: give this computer the old address $OLD_IP, so UniFi, the signs and phones need no changes."
  note "  In UniFi: Client Devices -> this computer ($MAC) -> Fixed IP $OLD_IP, then restart this computer."
  # Never changed by --yes: only when the person answers y here.
  a=n; [ "$DO" = 1 ] && [ -n "$NEW_IP" ] && read -r -p "   Use this computer's address $NEW_IP in the settings files instead (only if it will keep $NEW_IP)? [y/N] " a
  if [[ ! "$a" =~ ^[Yy] ]]; then
    todo "UniFi: give this computer (network card $MAC) the fixed address $OLD_IP, then restart it."
  else
    for f in "$NEW_FOLDER"/docker-compose*.yml "$NEW_FOLDER/data/nginx/nginx.conf"; do
      [ -f "$f" ] && grep -qF "$OLD_IP" "$f" && { keep_old "$f"; sed -i "s/${OLD_IP//./\\.}/$NEW_IP/g" "$f"; note "changed: ${f#$NEW_FOLDER/}"; }
    done
    todo "UniFi: point the local DNS record kj6ttn.com at $NEW_IP, fix the firewall rules aimed at $OLD_IP, and change the shelter signs."
  fi
fi

# --- 4. Ubuntu settings and programs outside Docker ---------------------------------------
say "4. Programs outside Docker (WeeWX, Samba, Tailscale, lldpd) and their settings"
H="$BK/host"
if [ -d "$H/etc/apt/sources.list.d" ] && ask "add the package sources the old server had (WeeWX, Tailscale, Docker)"; then
  for f in "$H"/etc/apt/sources.list.d/*; do [ -e "$f" ] || continue; t=/etc/apt/sources.list.d/$(basename "$f"); keep_old "$t"; cp -a "$f" "$t"; done
  # keyrings they refer to are not in the backup; apt says which are missing
  apt-get update || todo "apt could not read every package source: the keys for WeeWX or Tailscale may need adding (see their install pages in the Recovery Kit)."
fi
PKGS=""
[ -d "$H/etc/weewx" ] && PKGS="$PKGS weewx"
[ -f "$H/etc/samba/smb.conf" ] && PKGS="$PKGS samba"
[ -d "$H/var/lib/tailscale" ] && PKGS="$PKGS tailscale"
PKGS="$PKGS lldpd"
note "Programs to install:$PKGS"
if [ -n "$PKGS" ] && ask "install$PKGS"; then
  DEBIAN_FRONTEND=noninteractive apt-get install -y $PKGS || todo "Some of$PKGS did not install; install them by hand, then run restore.sh --do again."
fi
put() {  # put <path in backup host/> <target> : copy over, keeping the old one
  local src="$H/$1" dst="$2"
  [ -e "$src" ] || return 0
  if ask "put back $dst"; then
    mkdir -p "$(dirname "$dst")"; keep_old "$dst"
    if [ -d "$src" ]; then cp -a "$src/." "$dst/"; else cp -a "$src" "$dst"; fi
    note "put back: $dst"
  fi
}
command -v systemctl >/dev/null && [ "$DO" = 1 ] && systemctl stop weewx tailscaled 2>/dev/null
put etc/weewx /etc/weewx
put var/lib/weewx /var/lib/weewx
put var/www/html/weewx /var/www/html/weewx
put etc/samba/smb.conf /etc/samba/smb.conf
put var/lib/tailscale /var/lib/tailscale
put etc/docker/daemon.json /etc/docker/daemon.json
put etc/ssh/sshd_config.d /etc/ssh/sshd_config.d
put etc/cron.d /etc/cron.d
put etc/timezone /etc/timezone
put etc/systemd/system/kj6ttn-cert-renew.timer /etc/systemd/system/kj6ttn-cert-renew.timer
put etc/systemd/system/kj6ttn-cert-renew.service /etc/systemd/system/kj6ttn-cert-renew.service
if [ "$DO" = 1 ] && [ -f /etc/systemd/system/kj6ttn-cert-renew.timer ]; then
  systemctl daemon-reload && systemctl enable --now kj6ttn-cert-renew.timer 2>/dev/null && note "kit certificate renewal timer on"
  todo "Kit certificate: the Cloudflare token is not in backups. Put a token back with: bash ~/kitcert-20261022/install.sh --token-only"
fi
if [ -f "$H/home/.ssh/authorized_keys" ] && ask "put back the SSH keys allowed to log in as $USER_T"; then
  install -d -m 700 -o "$USER_T" -g "$USER_T" "$HOME_T/.ssh"
  keep_old "$HOME_T/.ssh/authorized_keys"
  cat "$H/home/.ssh/authorized_keys" >> "$HOME_T/.ssh/authorized_keys"
  sort -u -o "$HOME_T/.ssh/authorized_keys" "$HOME_T/.ssh/authorized_keys"
  chown "$USER_T": "$HOME_T/.ssh/authorized_keys"; chmod 600 "$HOME_T/.ssh/authorized_keys"
fi
if ls "$H"/home/*.sh "$H"/home/*.py >/dev/null 2>&1 && ask "put back the scripts from the old home folder into $HOME_T/old-home-scripts"; then
  mkdir -p "$HOME_T/old-home-scripts"; cp -a "$H"/home/*.sh "$H"/home/*.py "$HOME_T/old-home-scripts/" 2>/dev/null
  chown -R "$USER_T": "$HOME_T/old-home-scripts"
fi
if [ "$DO" = 1 ]; then
  mkdir -p /root/restore-reference && cp -a "$H/etc" /root/restore-reference/ 2>/dev/null
  note "The old network, disk, host name and SSH settings are in /root/restore-reference/etc for reading (not applied)."
  if [ -f /etc/timezone ] && command -v timedatectl >/dev/null; then timedatectl set-timezone "$(cat /etc/timezone)" 2>/dev/null; fi
  systemctl daemon-reload 2>/dev/null
  for s in weewx smbd nmbd tailscaled lldpd docker; do systemctl is-enabled "$s" >/dev/null 2>&1 && systemctl restart "$s" 2>/dev/null; done
fi
[ -f "$H/etc/samba/smb.conf" ] && todo "Samba: add each Samba user again with: sudo smbpasswd -a <name>   (passwords are not in the backup)."
[ -d "$H/var/lib/tailscale" ] && todo "Tailscale: check with 'tailscale status'; if it is not logged in, run 'sudo tailscale up' and log in."

# --- 5. The big data ---------------------------------------------------------------------
say "5. The library, File Browser's files and the Recovery Kit"
for l in kiwix-library filebrowser-files recovery-kit; do
  f="$BK/lists/$l.tsv"; [ -f "$f" ] && note "$l: $(($(wc -l < "$f") - 1)) files in the old server ($(awk -F'\t' 'NR>1{s+=$3} END{printf "%.1f GB", s/1e9}' "$f"))"
done
if [ -n "$DATA" ]; then
  [ -d "$DATA" ] || { echo "The data folder $DATA is not there."; exit 1; }
  for pair in "kiwix:data/kiwix" "filebrowser:data/filebrowser/data" "recovery-kit:data/recovery-kit"; do
    s="$DATA/${pair%%:*}"; d="$NEW_FOLDER/${pair#*:}"
    [ -d "$s" ] || { note "not on the drive: ${pair%%:*}"; continue; }
    if ask "copy $s into $d (can take hours)"; then
      mkdir -p "$d"
      if command -v rsync >/dev/null; then rsync -a --info=progress2 "$s/" "$d/"; else cp -a "$s/." "$d/"; fi
      chown -R "$USER_T": "$d"
    fi
  done
else
  note "No data drive given (--data).  The lists above are in $BK/lists/: the library can be"
  note "downloaded again from the Manager (Offline Resources), and the Recovery Kit fills itself."
  todo "Library, File Browser files and Recovery Kit: copy them from the data backup drive (restore.sh --do --data <folder>) or download again."
fi

# --- 6. Start everything -------------------------------------------------------------------
say "6. Start the services"
cd "$NEW_FOLDER" 2>/dev/null || { note "(the Docker folder is not in place yet)"; }
COMPOSE_FILES="$(mf compose_files)"
note "Compose files: $COMPOSE_FILES"
if ask "build and start every service (first time: 5-20 minutes, needs internet or saved images)"; then
  if [ -d "$NEW_FOLDER/data/recovery-kit/docker-images" ]; then
    for t in "$NEW_FOLDER"/data/recovery-kit/docker-images/*.tar; do [ -f "$t" ] && docker load -i "$t"; done
  fi
  for f in $COMPOSE_FILES; do
    note "starting $f"
    sudo -u "$USER_T" docker compose -f "$f" up -d --build || sudo docker compose -f "$f" up -d --build || todo "Could not start $f; run: docker compose -f $f up -d --build   and read the error."
  done
fi
if grep -q '^docker run' "$BK/docker/run-by-hand.sh" 2>/dev/null; then
  note "Containers the old server had that were started by hand are in docker/run-by-hand.sh."
  todo "Read $BK/docker/run-by-hand.sh: run any of those containers that are still wanted (several were old leftovers)."
fi

# --- 7. Check -----------------------------------------------------------------------------
say "7. Self-test"
if [ "$DO" = 1 ] && command -v curl >/dev/null; then
  sleep 20
  for u in /forms/login /info/entertainment/ /recovery/ /resources/wiki/ /captive/api /pat/ /weather/; do
    code=$(curl -sk -o /dev/null -m 15 -w '%{http_code}' --resolve "kj6ttn.com:443:127.0.0.1" "https://kj6ttn.com$u")
    printf '   %s %s\n' "$code" "$u"
    [[ "$code" =~ ^(200|301|302|401)$ ]] || todo "Page $u answered $code: check 'docker ps' and that service's log."
  done
  docker ps --format '   {{.Names}}\t{{.Status}}' | sort
else
  note "(check only)"
fi

say "Left to do by hand"
todo "Certificate: if https warns, run the certbot container again (see the Manager's notes) once kj6ttn.com points here."
todo "Change any password you think was exposed; the system backup file has them in plain form.  Keep the file safe."
todo "BIOS: set 'power on after power loss' so the server starts again by itself after an outage."
i=1; for t in "${TODO[@]}"; do printf '   %d. %s\n' "$i" "$t"; i=$((i+1)); done
[ "$DO" = 1 ] || printf '\n   Nothing was changed.  When this looks right: sudo bash %s --do\n' "$0"
