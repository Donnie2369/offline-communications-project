#!/usr/bin/env bash
# setup.sh - the install questions for a new station (built one question at a time, from 2026-10-20).
#
# Run from the folder that holds docker-compose.yml, as your normal user (not with sudo in front):
#     bash setup/setup.sh            ask every question
#     bash setup/setup.sh weather    ask just one (names: internet, timezone, station, name, storage, docker, content, weather,
#                                    start, network, host; also: owners, updatehelper, report)
#
# Order: internet (updates) -> time zone -> station (call sign, place, website title) -> find-by-name -> data drive -> Docker -> content -> weather ->
# start (settings, own certificate and passwords, images, start) -> network (a kit's own network on LAN 2) ->
# host (USB drives, Safely remove, kit clock and time watch on Ubuntu itself).
# Breaks: a restart after updates, and a sign-out/in after Docker; each time setup carries on by itself
# the next time you sign in.
#
# Answers go into .env next to docker-compose.yml (never into the repository) and can be changed by
# running this again; the current answer is offered as the default. Nothing outside this folder is
# changed unless a question says so and you agree (system updates use sudo and ask for your password).
#
# For tests: SETUP_ANSWER_<name>=yes|no answers without asking; SETUP_NO_SUDO=1 skips system commands.
set -uo pipefail

APP="$(pwd)"
ENV_FILE="$APP/.env"
[ -f "$APP/docker-compose.yml" ] || { echo "Run this from the folder that holds docker-compose.yml."; exit 1; }
[ "$(id -u)" != 0 ] || [ -n "${SETUP_ALLOW_ROOT:-}" ] || [ -n "${SETUP_HOST_FOR:-}" ] || { echo "Run this as your normal user, not with sudo in front."; exit 1; }

# 13 Dec 2026 (no typed lines after an update): the station's upkeep helper (host/upkeep) refreshes the helpers on
# Ubuntu itself when an update changed one.  It runs a copy of this program that it has checked against the signed
# release list, as root, on behalf of the station's user, and only the 'host' stage.  The paths written into the
# helpers name the station's real folder (SETUP_REAL_APP); everything else reads the checked copy.
UNIT_APP="$APP"
if [ "$(id -u)" = 0 ] && [ -n "${SETUP_HOST_FOR:-}" ]; then
    [ "$*" = host ] || { echo "Only the host stage runs this way."; exit 1; }
    UNIT_APP="${SETUP_REAL_APP:?}"; ENV_FILE="$UNIT_APP/.env"
    _HF_U="$SETUP_HOST_FOR"; _HF_UID="$(command id -u "$_HF_U")" || exit 1; _HF_GID="$(command id -g "$_HF_U")"
    HOME="$(getent passwd "$_HF_U" | cut -d: -f6)"; export HOME
    id() { case "$*" in -u) echo "$_HF_UID";; -g) echo "$_HF_GID";; -un) echo "$_HF_U";;
                        -gn) command id -gn "$_HF_U";; *) command id "$@";; esac; }
    sudo() { while [ "${1:-}" = -v ] || [ "${1:-}" = -n ]; do [ "$1" = -v ] && return 0; shift; done; env "$@"; }
    export SETUP_ANSWER_host_apply=yes SETUP_ANSWER_mac=no
fi

# Every run keeps a log (2026-10-21): what was shown, the answers (never a password), each step's time and
# result.  In the home folder, not data/: the data folder may not exist yet (stage 'content' links it).
# 'bash setup/setup.sh report' bundles the logs into one file to send to a helper.
LOG_DIR="$HOME/kj6ttn-setup-logs"; [ -n "${_HF_U:-}" ] && LOG_DIR=/var/log/kj6ttn-setup   # root-owned when the upkeep helper runs it
mkdir -p "$LOG_DIR" 2>/dev/null && chmod 700 "$LOG_DIR" 2>/dev/null
SETUP_LOG="$LOG_DIR/setup-$(date +%Y%m%d-%H%M%S).log"
: > "$SETUP_LOG" 2>/dev/null && chmod 600 "$SETUP_LOG" 2>/dev/null || SETUP_LOG=/dev/null
export SETUP_LOG
log()  { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" >> "$SETUP_LOG" 2>/dev/null; }
say()  { printf '\n== %s\n' "$*"; log "== $*"; }
. "$APP/setup/progress.sh"     # busy: a moving "still working" line with an estimate for slow steps
note() { printf '   %s\n' "$*"; log "   $*"; }

# 11 Nov 2026: which system this is.  Tested on Ubuntu 26.04; Debian 13 and Raspberry Pi OS (which also calls itself
# Debian) for a USB-stick kit plugged into a router (a tester's Pi in St. George).  SETUP_OS_RELEASE lets the tests pretend.
os_field() { ( . "${SETUP_OS_RELEASE:-/etc/os-release}" 2>/dev/null; eval "printf '%s' \"\${$1:-}\"" ); }
os_kind() {  # ubuntu | debian | other
    case "$(os_field ID)" in ubuntu) echo ubuntu;; debian|raspbian) echo debian;; *) echo other;; esac
}
os_note() {  # once per run: say which system setup found, and what that means
    local mark="$LOG_DIR/.os-noted.$$"          # stages run in subshells: a file, so it is said once per run
    [ -e "$mark" ] && return 0; : > "$mark" 2>/dev/null
    local name; name="$(os_field PRETTY_NAME)"; name="${name:-unknown system}"
    case "$(os_kind)" in
        ubuntu) log "System: $name";;
        debian) note "System: $name. Tested on Ubuntu 26.04; this system is being tested for a USB-stick kit"
                note "plugged into a router (making this computer the network isn't offered here yet).";;
        *)      note "System: $name. Not tested on this system (Ubuntu 26.04 is). Setup carries on; if something"
                note "goes wrong, 'bash setup/setup.sh report' makes one file to send to the project team.";;
    esac
}

get_env() {  # get_env KEY -> current value in .env, or empty
    [ -f "$ENV_FILE" ] || return 0
    grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2-
}
set_env() {  # set_env KEY VALUE -> replace or add the line; .env stays private (mode 600)
    touch "$ENV_FILE"; chmod 600 "$ENV_FILE"
    if grep -qE "^$1=" "$ENV_FILE"; then
        local tmp; tmp="$(mktemp)"
        awk -v k="$1" -v v="$2" 'BEGIN{FS=OFS="="} $1==k {print k "=" v; next} {print}' "$ENV_FILE" > "$tmp" && cat "$tmp" > "$ENV_FILE"
        rm -f "$tmp"
    else
        printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"
    fi
}
unset_env() {
    [ -f "$ENV_FILE" ] || return 0
    local tmp; tmp="$(mktemp)"; grep -vE "^$1=" "$ENV_FILE" > "$tmp"; cat "$tmp" > "$ENV_FILE"; rm -f "$tmp"
}
# 6 Nov 2026 (the owner, first Pi test): B = back.  Typing B (alone) at a question goes back: to the start of
# this section if it has already asked something, else to the previous section that asks questions.  Every
# section is safe to run again.  The section runs in a subshell (run_stage); B stops it from inside.
BACK_FILE="$(mktemp 2>/dev/null || echo /tmp/kj6ttn-setup-back.$$)"; ASKED_FILE="$BACK_FILE.asked"
went_back() {  # went_back <answer>: B typed -> stop this section and go back
    case "$1" in b|B)
        [ -n "${STAGE_PID:-}" ] || { echo "   (Back isn't available here.)" >/dev/tty; return 1; }
        log "B (back)"; : > "$BACK_FILE"; kill -TERM "$STAGE_PID" 2>/dev/null; exit 97;;
    esac
    [ -n "${ASKED_FILE:-}" ] && : >> "$ASKED_FILE" && echo x >> "$ASKED_FILE"
    return 1
}
ask_yn() {  # ask_yn name "question" default(yes|no) -> echoes yes or no
    local name="$1" q="$2" def="$3" var="SETUP_ANSWER_$1" a
    if [ -n "${!var:-}" ]; then log "Q $name: $q -> ${!var} (given)"; echo "${!var}"; return; fi
    while true; do
        # 30 Oct : every question says what Enter does.
        read -r -p "$q [$( [ "$def" = yes ] && echo 'Y/n' || echo 'y/N' )] (Enter = $def${STAGE_PID:+, B = back}) " a </dev/tty || a=""
        went_back "$a"
        a="$(echo "${a:-$def}" | tr 'A-Z' 'a-z')"
        case "$a" in y|yes) log "Q $name: $q -> yes"; echo yes; return;; n|no) log "Q $name: $q -> no"; echo no; return;; esac
        echo "   Please answer y or n." >/dev/tty
    done
}
ask_text() {  # ask_text name "question" default
    local name="$1" q="$2" def="$3" var="SETUP_ANSWER_$1" a
    if [ -n "${!var:-}" ]; then log "Q $name: $q -> ${!var} (given)"; echo "${!var}"; return; fi
    local h=""; [ -n "$def" ] && h="(Enter = $def${STAGE_PID:+, B = back}) "      # 31 Oct : the same hint on every question
    [ -z "$def" ] && [ -n "${STAGE_PID:-}" ] && h="(B = back) "
    read -r -p "$q [$def] $h" a </dev/tty || a=""; went_back "$a"; log "Q $name: $q -> ${a:-$def}"; echo "${a:-$def}"
}
grav_page_published() {  # grav_page_published <page folder name> true|false
    local dir="$APP/data/grav/user/pages/$1" f
    f="$(ls "$dir"/*.md 2>/dev/null | head -1)"
    if [ -z "$f" ]; then note "(the website is not installed yet; the page is set when it is)"; return 0; fi
    python3 - "$f" "$2" <<'PY'
import sys
path, value = sys.argv[1], sys.argv[2]
text = open(path, encoding='utf-8').read()
if not text.startswith('---'):
    text = '---\n---\n' + text
head, sep, body = text[3:].partition('\n---')
lines = [l for l in head.split('\n') if not l.startswith('published:')]
lines.insert(1, 'published: %s' % value)
open(path, 'w', encoding='utf-8').write('---' + '\n'.join(lines) + sep + body)
PY
    note "website page '$1': published: $2"
}

# --- Question: internet ------------------------------------------------------------------------------
q_internet() {
    say "Internet"
    note "Updates and downloads (system updates, Docker images, library books) can be gigabytes."
    note "Unmetered means no charge or cap per gigabyte (home internet is usually fine; a phone"
    note "hotspot or a capped satellite plan is not)."
    local cur; cur="$(get_env INTERNET_UNMETERED)"
    local a; a="$(ask_yn internet "Is this computer on unmetered internet right now?" "${cur:-yes}")"
    set_env INTERNET_UNMETERED "$a"
    if [ "$a" = yes ]; then
        local up; up="$(ask_yn updates "Install Ubuntu's updates now (a few minutes)?" yes)"
        if [ "$up" = yes ] && [ -z "${SETUP_NO_SUDO:-}" ]; then
            sudo apt-get update && sudo DEBIAN_FRONTEND=noninteractive apt-get -y full-upgrade
            NEED_REBOOT=1
        elif [ "$up" = yes ]; then note "(test run: updates skipped)"; [ -n "${SETUP_TEST_REBOOT:-}" ] && NEED_REBOOT=1; fi
    else
        note "OK: big downloads are skipped. Run 'bash setup/setup.sh internet' when on unmetered internet."
    fi
}

# --- Question: time zone -----------------------------------------------------------------------------
q_timezone() {
    say "Time zone"
    note "Used for the server clock, log times and the times on forms and messages."
    local cur; cur="$(get_env STATION_TIMEZONE)"
    [ -n "$cur" ] || cur="$(timedatectl show -p Timezone --value 2>/dev/null || true)"
    [ -n "$cur" ] && [ "$cur" != "Etc/UTC" ] && [ "$cur" != "UTC" ] || cur=America/Los_Angeles
    # 31 Oct 2026 (clean Pi install): the Pi's first start (sudo setup) already asked; don't ask twice.
    if is_pi && [ -e /var/lib/kj6ttn/pi-first-start.done ] && [ -z "$(get_env STATION_TIMEZONE)" ] && [ -e "/usr/share/zoneinfo/$cur" ]; then
        set_env STATION_TIMEZONE "$cur"; note "Time zone: $cur (set at the Pi's first start; to change it: sudo setup)."; return 0
    fi
    local tz; tz="$(ask_text timezone "Time zone (for example America/Los_Angeles, America/Denver, America/New_York)" "$cur")"
    if [ -e "/usr/share/zoneinfo/$tz" ] || [ -n "${SETUP_NO_SUDO:-}" ]; then
        set_env STATION_TIMEZONE "$tz"
        if [ -z "${SETUP_NO_SUDO:-}" ]; then sudo timedatectl set-timezone "$tz" && note "Clock now: $(date)"; fi
    else
        note "'$tz' is not a known time zone; nothing changed. Run 'bash setup/setup.sh timezone' to try again."
    fi
}

# data_to_drive (24 Dec 2026, Trailer): with a data drive at /srv/data, the data folder lives there
# (data -> /srv/data/auxcomm-data).  An install stick puts several GB into data/ before this stage, so the old
# "link only when there is no data folder yet" skipped silently and the 3 TB library nearly went onto the system
# drive.  Now an existing folder is copied over, checked, and linked; the old copy is kept until setup's health check
# passes, then removed by setup itself (nobody deletes anything by hand).  Never touches the drive's own files.
data_to_drive() {
    mountpoint -q /srv/data 2>/dev/null || [ -n "${SETUP_DATA_DRIVE:-}" ] || return 0
    [ "$(get_env KIT_KIND)" = usb ] && return 0          # a USB-stick-only kit keeps everything on its card
    local drive="${SETUP_DATA_DRIVE:-/srv/data}" tgt
    tgt="$drive/auxcomm-data"
    if [ -L "$APP/data" ]; then
        [ "$(readlink -f "$APP/data")" = "$(readlink -f "$tgt" 2>/dev/null || echo "$tgt")" ] && return 0
        note "The data folder points somewhere else ($(readlink "$APP/data")): left as it is."; return 0
    fi
    if [ ! -e "$APP/data" ]; then
        mkdir -p "$tgt" 2>/dev/null || { sudo mkdir -p "$tgt" && sudo chown "$(id -un):$(id -gn)" "$tgt"; }
        ln -s "$tgt" "$APP/data" && note "The data folder is on the data drive: data -> $tgt"; return 0
    fi
    local S=sudo; [ -n "${SETUP_NO_SUDO:-}" ] && S=
    local need have; need=$($S du -sxb "$APP/data" 2>/dev/null | cut -f1); have=$(df -B1 --output=avail "$drive" | tail -1)
    if [ "${need:-0}" -ge "${have:-0}" ]; then
        note "The data folder ($(numfmt --to=si --suffix=B "${need:-0}")) doesn't fit on the data drive ($(numfmt --to=si --suffix=B "${have:-0}") free): left where it is."
        return 0
    fi
    note "The data folder is on the system drive ($(numfmt --to=si --suffix=B "${need:-0}")). It belongs on the data drive ($tgt)."
    # a new station (an install stick puts a few GB there): moved by itself.  A station already in use with a big data
    # folder (the main station, say): asked first, because its programs stop while it copies.
    if [ "${need:-0}" -gt 50000000000 ]; then
        local mdef=no; [ "$(get_env KIT)" = yes ] && mdef=yes
        note "Moving it stops the server's programs for about $(( ${need:-0} / 150000000 / 60 + 1 )) minutes; nothing is deleted until it checks out."
        [ "$(ask_yn data_move "Move it onto the data drive now?" "$mdef")" = yes ] || { note "Left where it is."; return 0; }
    fi
    local was_running=""; [ -n "$(docker compose ps -q 2>/dev/null)" ] && was_running=1
    [ -n "$was_running" ] && busy "Stopping the programs while the data moves" 120 docker compose stop
    $S mkdir -p "$tgt" && $S chown "$(id -un):$(id -gn)" "$tgt"
    # --ignore-existing: a data drive used before keeps its own copy of anything it already has
    if ! busy "Copying the data folder onto the data drive" $(( ${need:-0} / 150000000 + 10 )) $S rsync -aHAX --numeric-ids --ignore-existing "$APP/data/" "$tgt/" \
       || [ -n "$($S rsync -aHAXn --numeric-ids --ignore-existing --itemize-changes "$APP/data/" "$tgt/" 2>&1 | head -1)" ]; then
        note "The copy didn't check out: nothing was switched; the data folder stays where it is (log: $SETUP_LOG)."
        [ -n "$was_running" ] && docker compose up -d --no-build >/dev/null 2>&1
        return 0
    fi
    local old; old="$APP/data.old-systemdrive-$(date +%Y%m%d%H%M%S)"
    mv "$APP/data" "$old" && ln -s "$tgt" "$APP/data" || { note "Could not switch to the data drive (log: $SETUP_LOG)."; return 0; }
    set_env DATA_OLD_COPY "$old"
    note "Done: data -> $tgt. The old copy is kept as $(basename "$old") until the health check passes, then removed."
    [ -n "$was_running" ] && busy "Starting the programs again" 120 docker compose up -d --no-build
    return 0
}

# data_old_copy_remove: after a health check with no FAIL, the old system-drive copy left by data_to_drive goes.
data_old_copy_remove() {
    local old; old="$(get_env DATA_OLD_COPY)"
    [ -n "$old" ] || return 0
    case "$old" in "$APP"/data.old-systemdrive-*) ;; *) set_env DATA_OLD_COPY ""; return 0;; esac
    [ -d "$old" ] && [ -L "$APP/data" ] || { set_env DATA_OLD_COPY ""; return 0; }
    local S=sudo; [ -n "${SETUP_NO_SUDO:-}" ] && S=
    $S rm -rf -- "$old" && set_env DATA_OLD_COPY "" && note "The old copy of the data folder on the system drive is removed (the data drive's copy checked out)."
}

# --- Stage: storage (a second drive for the library and data) -------------------------------------------
q_storage() {
    say "Storage: a drive for the library and data"
    if mountpoint -q /srv/data 2>/dev/null; then
        note "Done already: $(df -h --output=source,size,avail /srv/data | tail -1 | awk '{print $1 ", " $2 ", " $3 " free"}') at /srv/data"
        data_to_drive; return 0
    fi
    # A drive already formatted by this setup (label kitdata) is reused, never erased: this is the case
    # after reinstalling Ubuntu on the system drive, when the library is still on the data drive.
    local existing; existing="$(blkid -L kitdata 2>/dev/null || true)"
    if [ -n "$existing" ]; then
        note "Found a data drive set up before: $existing (label kitdata). Reusing it; nothing is erased."
        if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would mount it at /srv/data)"; return 0; fi
        sudo mkdir -p /srv/data && sudo cp -n /etc/fstab /etc/fstab.before-kitdata &&
        { grep -q '^LABEL=kitdata ' /etc/fstab || echo 'LABEL=kitdata /srv/data ext4 defaults,noatime,nofail 0 2' | sudo tee -a /etc/fstab >/dev/null; } &&
        sudo systemctl daemon-reload && sudo mount /srv/data &&
        note "Done: $(df -h --output=size,used,avail /srv/data | tail -1 | awk '{print $1 ", " $2 " used, " $3 " free"}') at /srv/data" &&
        data_to_drive ||
        note "Could not open it; tell the project team what it printed above (the drive was not changed)."
        return 0
    fi
    local sysdisk; sysdisk="$(lsblk -no PKNAME "$(findmnt -no SOURCE /)" 2>/dev/null | tail -1)"
    [ -n "$sysdisk" ] || sysdisk="$(lsblk -no PKNAME "$(findmnt -no SOURCE /boot 2>/dev/null)" 2>/dev/null | tail -1)"
    # Candidates: whole internal disks, not the system disk, not USB, nothing on them mounted.
    local cands=() name size model tran
    while read -r name size tran model; do
        [ "$name" = "$sysdisk" ] && continue
        [ "$tran" = usb ] && continue
        case "$name" in zram*|ram*|loop*|sr*|fd*) continue;; esac
        [ "${size:-0}" -ge 16000000000 ] || continue            # under 16 GB: not a data drive
        lsblk -nro MOUNTPOINT "/dev/$name" | grep -q . && continue
        cands+=("$name|$size|$model")
    done < <(lsblk -dnbo NAME,SIZE,TRAN,MODEL -e 7,11 | awk '{tran=$3; if (tran=="") tran="-"; m=""; for(i=4;i<=NF;i++) m=m" "$i; print $1, $2, tran, m}' | sort -k2 -n -r)
    if [ ${#cands[@]} -eq 0 ]; then
        note "No second internal drive found: the library and data stay on the system drive"
        note "($(df -h --output=avail / | tail -1 | tr -d ' ') free there). That is fine for a small library."
        return 0
    fi
    local pick="${cands[0]}" d="${cands[0]%%|*}"
    note "Drives that could hold the data (largest first):"
    for c in "${cands[@]}"; do IFS='|' read -r n z m <<<"$c"; note "  /dev/$n  $(numfmt --to=si --suffix=B "$z")  $m$( lsblk -nro NAME "/dev/$n" | tail -n +2 | grep -q . && echo '  (has partitions)')"; done
    IFS='|' read -r n z m <<<"$pick"
    note "Suggested: /dev/$n ($(numfmt --to=si --suffix=B "$z")$m), formatted as one ext4 partition labelled kitdata,"
    note "opened at /srv/data at every start."
    if lsblk -nro NAME "/dev/$d" | tail -n +2 | grep -q .; then
        note "WARNING: /dev/$d already has partitions. Everything on it will be erased."
        lsblk -o NAME,SIZE,FSTYPE,LABEL "/dev/$d" | sed 's/^/      /'
    fi
    local var=SETUP_ANSWER_erase a
    if [ -n "${!var:-}" ]; then a="${!var}"; else read -r -p "   Type ERASE to format /dev/$d, or press Enter to skip: " a </dev/tty || a=""; fi
    log "Q erase /dev/$d -> ${a:-(skipped)}"
    [ "$a" = ERASE ] || { note "Skipped; nothing changed. Run 'bash setup/setup.sh storage' later."; return 0; }
    if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would format /dev/$d)"; return 0; fi
    local part="/dev/${d}1"; case "$d" in nvme*|mmcblk*) part="/dev/${d}p1";; esac
    sudo wipefs -a "/dev/$d" >/dev/null &&
    sudo parted -s "/dev/$d" mklabel gpt mkpart kitdata ext4 0% 100% &&
    sudo udevadm settle &&
    sudo mkfs.ext4 -q -F -L kitdata "$part" &&
    sudo mkdir -p /srv/data &&
    sudo cp -n /etc/fstab /etc/fstab.before-kitdata &&
    { grep -q '^LABEL=kitdata ' /etc/fstab || echo 'LABEL=kitdata /srv/data ext4 defaults,noatime,nofail 0 2' | sudo tee -a /etc/fstab >/dev/null; } &&
    sudo systemctl daemon-reload && sudo mount /srv/data && sudo chown "$(id -un):$(id -gn)" /srv/data &&
    note "Done: $(df -h --output=size,avail /srv/data | tail -1 | awk '{print $1 ", " $2 " free"}') at /srv/data" &&
    data_to_drive ||
    note "Formatting did not finish; nothing else was changed. Tell the project team what it printed above."
}

# --- Stage: Docker ------------------------------------------------------------------------------------
q_docker() {
    say "Docker (runs the server's programs)"
    os_note
    if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
        note "Installed: $(docker --version | cut -d, -f1), Compose $(docker compose version --short 2>/dev/null)"
    else
        local src="https://download.docker.com/linux/ubuntu"
        # 11 Nov 2026: Debian 13 and Raspberry Pi OS take Docker's Debian packages (the Ubuntu ones don't know "trixie").
        case "$(os_field ID)" in debian) src="https://download.docker.com/linux/debian";;
                                 raspbian) src="https://download.docker.com/linux/raspbian";; esac
        # 7 Dec 2026: also when Docker's site can't be reached (a field build where "internet" was left at yes).
        if [ "$(get_env INTERNET_UNMETERED)" = no ] || { [ -z "${SETUP_NO_SUDO:-}" ] && ! curl -fsS -m 8 -o /dev/null "$src/gpg" 2>/dev/null; }; then
            note "No internet to Docker's site: Docker and this computer's helpers can come from another station."
            link_up
            note "Type that station's link address (like 169.254.37.120, on its Share card), or a full http:// package address."
            local from; from="$(get_env SHARE_FROM)"; from="${from#*://}"; from="${from%%/*}"
            src="$(ask_text docker_src "Other station's address" "${from:-$src}")"
            if station_debs "$src"; then q_docker_group; return 0; fi
            case "$src" in *://*) ;; *) note "That station could not give the packages (see above). Run 'bash setup/setup.sh docker' to try again."; return 1;; esac
        fi
        if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would install Docker from $src)"; else
            local code; code="$(os_field VERSION_CODENAME)"
            sudo install -m 0755 -d /etc/apt/keyrings
            if [ "${src#https://download.docker.com}" != "$src" ]; then
                sudo curl -fsSL "$src/gpg" -o /etc/apt/keyrings/docker.asc && sudo chmod a+r /etc/apt/keyrings/docker.asc
                echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] $src $code stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
            else
                echo "deb [arch=$(dpkg --print-architecture) trusted=yes] $src $code stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
            fi
            sudo apt-get update -q && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin ||
                { note "Docker did not install. Check the internet or the address, then run 'bash setup/setup.sh docker'."; return 1; }
            note "Installed: $(docker --version | cut -d, -f1)"
        fi
    fi
    q_docker_group
}

q_docker_group() {
    if ! id -nG | tr ' ' '\n' | grep -qx docker; then
        [ -n "${SETUP_NO_SUDO:-}" ] || sudo usermod -aG docker "$(id -un)"
        NEED_RELOGIN=1
        note "Your user was added to the docker group; it takes effect after you sign out and back in."
    fi
}

# 7 Dec 2026 (field build, no internet): Docker AND the helpers (Wi-Fi: hostapd, dnsmasq, iptables; clock: chrony;
# names: avahi) from another station.  Its Recovery Kit already holds them, as the PC or Pi install folder's
# docker-debs package list (made by make-device-folders.sh); nginx serves it at /recovery/.  Only that list is read
# (not this computer's usual package sources, which can't be reached), and only what is missing is installed.
# 14 Dec 2026: the station link - this computer's own 169.254 address on its internet port, so it can reach another
# station with no internet and no router (a cable between the two LAN 1 ports, a switch or the home network).  The
# helper (host/stationlink) keeps it after the host stage; this puts it on now, before setup talks to the other station.
link_up() {
    [ -n "${SETUP_NO_SUDO:-}" ] && return 0
    sudo env KJ6TTN_DATA="$(readlink -f "$APP/data" 2>/dev/null || echo "$APP/data")" KJ6TTN_APP="$APP" \
        python3 "$APP/host/stationlink/kj6ttn-stationlink" >>"$SETUP_LOG" 2>&1 || return 0
    local a; a="$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('address',''))" \
        "$APP/data/forms/submissions/manager/stationlink/status.json" 2>/dev/null)"
    [ -n "$a" ] && note "This computer's link address: $a (the other station is typed by its link address: its Share card shows it)."
}

station_debs() {  # station_debs <address>   (an address with :// is a package address for q_docker instead)
    local a="$1" arch dir url L list want=() p
    case "$a" in *://*|'') return 1;; esac
    arch="$(dpkg --print-architecture 2>/dev/null)"
    case "$arch" in
        amd64) dir="PC or laptop (Intel or AMD)/2 - Add contents to USB drive/KJ6TTN-PC-INSTALL";;
        arm64) dir="Raspberry Pi 5/3 - Add contents to USB drive/KJ6TTN-PI-INSTALL";;
        *) note "This computer's processor ($arch) has no packages on another station."; return 1;;
    esac
    url="http://$a/recovery/9-rebuild-this-server/Install_on_each_device/$(python3 -c 'import sys,urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$dir")/docker-debs"
    if ! list="$(curl -fsS -m 20 "$url/WANTED" 2>/dev/null)"; then
        note "Station $a has no install packages for this computer ($arch)."
        note "That station makes them by itself while it has internet (its Manager: System, Install sticks, Get it now)."
        return 1
    fi
    for p in $list; do dpkg -s "$p" >/dev/null 2>&1 || want+=("$p"); done
    if [ ${#want[@]} -eq 0 ]; then note "Docker and the helpers are installed already."; return 0; fi
    if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would install ${want[*]} from $url)"; return 0; fi
    L="$(mktemp -d)"; mkdir -p "$L/parts" "$L/lists/partial"
    echo "deb [trusted=yes] $url ./" > "$L/station.list"
    local APT=(-o "Dir::Etc::SourceList=$L/station.list" -o "Dir::Etc::SourceParts=$L/parts" -o "Dir::State::Lists=$L/lists"
               -o APT::Get::List-Cleanup=0 -o APT::Sandbox::User=root)
    busy "Reading station $a's package list" 30 sudo apt-get "${APT[@]}" update \
        && busy "Installing from station $a: ${want[*]}" 300 sudo DEBIAN_FRONTEND=noninteractive apt-get "${APT[@]}" install -y --no-install-recommends "${want[@]}"
    local ok=$?; sudo rm -rf "$L"
    [ $ok -eq 0 ] || { note "The packages from station $a did not install (see $SETUP_LOG)."; return 1; }
    sudo systemctl disable --now hostapd >/dev/null 2>&1 || true   # ours runs it (kj6ttn-kit-wifi), not the system's
    note "Installed from station $a: ${want[*]}"
    command -v docker >/dev/null 2>&1
}

# --- Question: content (library, File Browser files, Recovery Kit) --------------------------------------
q_content() {
    say "Content: library, File Browser files, Recovery Kit"
    data_to_drive       # 24 Dec 2026: also moves a data folder an install stick made on the system drive
    # 23 Dec 2026 (owner): the library comes through the Manager. Setup keeps only the seed drive; the copy from
    # another station is the Manager's Copy from another station card (pick what to copy, progress, Stop).
    # Enter always means skip (it used to mean "seed drive" whenever any USB stick was in, the install stick too).
    note "The library, files and Recovery Kit are copied later on the Manager: Offline Resources >"
    note "Copy from another station (choose what to copy, see the progress, stop and carry on)."
    note "  1      now, from a seed drive: a USB drive with another station's Data backup (fastest: 34 minutes"
    note "         for 1.7 TB from a USB 3 SSD on the first kit)"
    note "  Enter  skip for now (the usual choice)"
    local var=SETUP_ANSWER_content from
    if [ -n "${!var:-}" ]; then from="${!var}"
    else read -r -p "   1 or Enter (Enter = skip, B = back): " from </dev/tty || from=""; went_back "$from"; fi
    log "Q content -> ${from:-skip}"
    case "$from" in
        1|yes|seed)
            note "Plug the seed drive in now (any USB port)."
            bash "$APP/setup/import-data.sh" || note "Not finished. Run 'bash setup/import-data.sh' again (it carries on).";;
        2|network)
            note "Copying from another station is now on the Manager: Offline Resources > Copy from another station."
            note "Skipped here.";;
        *) note "Skipped. Copy later on the Manager (Offline Resources > Copy from another station), or run"
           note "'bash setup/setup.sh content' with a seed drive.";;
    esac
}

# --- Check (always): the computer starts from its own drive, not a USB stick left in ---------------------
boot_check() {
    command -v efibootmgr >/dev/null 2>&1 && [ -z "${SETUP_NO_SUDO:-}" ] || return 0
    local out first name
    out="$(sudo efibootmgr 2>/dev/null)" || return 0
    first="$(echo "$out" | awk -F': ' '/^BootOrder/ {split($2,a,","); print a[1]}')"
    name="$(echo "$out" | awk -v b="Boot$first" '$1 ~ "^" b {sub(/^Boot[0-9A-Fa-f]+\*? */, ""); print; exit}')"
    say "Start-up check"
    if is_mac; then   # 22 Nov 2026: a Mac's own start-up menu (Option key) decides; its firmware may ignore this list
        note "A Mac: it should start Ubuntu by itself ('$name' first). If it ever starts macOS or shows a"
        note "folder with a question mark, hold the Option key at power-on and pick 'EFI Boot'."
        return 0
    fi
    case "$name" in
        *[Uu][Ss][Bb]*|*[Rr]emovable*) note "WARNING: it starts from a USB device first ($name)."
            note "Remove the stick, or set the USB boot option to Disabled in the BIOS (Boot tab).";;
        "") note "Could not read the start-up order (fine on computers without UEFI).";;
        *)  note "OK: it starts from '$name' first. A USB stick left in is only used if picked at"
            note "power-on (F7 / Boot Override). To lock it fully, disable USB boot in the BIOS.";;
    esac
}

# --- Connection card (always, at the end): how to reach this server with PuTTY / ssh ------------------
connection_card() {
    local card="$APP/data/connection-card.txt" host user addrs fp
    host="$(hostname)"; user="$(id -un)"
    addrs="$(ip -br -4 addr 2>/dev/null | awk '$1!="lo" {printf "   %-10s %-6s %s\n", $1, $2, ($3==""?"(no address)":$3)}')"
    fp="$(for k in /etc/ssh/ssh_host_ed25519_key.pub /etc/ssh/ssh_host_ecdsa_key.pub; do [ -r "$k" ] && ssh-keygen -lf "$k" 2>/dev/null | awk '{print "   " $4 " " $2}'; done)"
    mkdir -p "$APP/data"
    {
        echo "HOW TO REACH THIS SERVER (PuTTY on Windows, ssh on Mac/Linux)  -  written $(date '+%Y-%m-%d %H:%M %Z')"
        echo
        echo "   Server name:  $host"
        echo "   By name:      $host.local   (works when the 'name' question was answered yes)"
        echo "   Username:     $user          (the password is the one chosen at install; never stored here)"
        echo "   Port:         22"
        echo
        echo "Network ports and addresses right now (an address from a router can change):"
        echo "${addrs:-   (none found)}"
        echo
        echo "SSH key fingerprints (PuTTY shows one the first time: it must match):"
        echo "${fp:-   (OpenSSH not installed)}"
        echo
        echo "Web pages (type into your browser's address bar):"
        echo "   Station:  http://$host.local   or by number: http://$(hostname -I 2>/dev/null | awk '{print $1}')"
        echo "   Manager:  https://$host.local/forms/login   (continue past the certificate warning once)"
        echo "More than one server? Each has its own sign-in. Your browser keeps one sign-in per web address,"
        echo "so two servers reached by the same name look like one. Use this server's address to be sure;"
        echo "the Manager's USB sticks card shows which server you are on (its stick names)."
        echo
        echo "No network at all? Plug a screen and keyboard into the server and sign in there;"
        echo "'ip -br a' shows the addresses."
    } > "$card"
    chmod 644 "$card"
    say "How to reach this server - write this down or print it (also saved in data/connection-card.txt)"
    sed 's/^/ /' "$card"
}

# --- Question: station name, call sign and place (2026-10-22) ---------------------------------------
q_station() {
    say "Station: call sign and website title"
    note "The call sign goes on every message the public sends."
    note "If no ham radio operator is on site, just press Enter: messages say NOCALL, and the operator who"
    note "sends them puts in their own call."
    local call title raw
    call="$(ask_text call "Station call sign (up to 10 letters, numbers and /; e.g. W1AW)" "$(get_env STATION_CALL)")"
    call="$(echo "$call" | tr '[:lower:]' '[:upper:]' | tr -cd 'A-Z0-9/')"
    [ ${#call} -gt 10 ] && { call="${call:0:10}"; note "Shortened to 10 characters: $call"; }
    note "The website title is the big heading on the home page (40 characters fit on a phone)."
    raw="$(ask_text title "Website title (up to 40 characters; e.g. Springfield Shelter Information)" "$(get_env SITE_TITLE || true)")"
    title="$(echo "$raw" | tr -d '<>{}\\' | cut -c1-40)"
    [ "$title" != "$(echo "$raw" | tr -d '<>{}\\')" ] && [ -n "$title" ] && note "Shortened to 40 characters: $title"
    set_env STATION_CALL "$call"
    [ -n "$title" ] && set_env SITE_TITLE "$title"
    [ -n "$call" ] || note "No call sign: messages are filed with NOCALL as the station of origin; the radio operator who sends them puts in their own. Set one later in the Manager."
    site_title_apply
}

features_offers() {  # 13 Nov 2026: read (no argument) or write the Features card's "offers" in the Manager's settings
    local f="$APP/data/forms/submissions/manager/settings.json"
    if [ -z "${1:-}" ]; then
        python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('offers',''))" "$f" 2>/dev/null
        return 0
    fi
    [ -f "$f" ] || return 0              # a new station: the Manager starts from setup's answer (.env)
    python3 - "$f" "$1" <<'PY' 2>>"$SETUP_LOG" || note "(could not note the choice for the Manager; change it on its Features card)"
import json, os, sys
path, want = sys.argv[1], sys.argv[2]
with open(path, encoding='utf-8') as f:
    s = json.load(f)
if s.get('offers') != want:
    s['offers'] = want
    s['offers_changed_by'] = 'setup'
    tmp = path + '.setup-tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(s, f, indent=2)
    st = os.stat(path)
    try:
        os.chown(tmp, st.st_uid, st.st_gid)
    except OSError:
        pass
    os.replace(tmp, path)
PY
}

comms_plan_apply() {  # COMMS_PLAN yes/no -> the website's Communications Plan page shown or hidden (30 Oct 2026)
    local want d; want="$(get_env COMMS_PLAN)"
    [ -n "$want" ] || return 0
    for d in "$APP"/data/grav/user/pages/*communications-plan; do
        [ -d "$d" ] || continue
        grav_page_published "$(basename "$d")" "$( [ "$want" = no ] && echo false || echo true)"
        return 0
    done
    note "(no Communications Plan page on this website; nothing to show or hide)"
}

site_title_apply() {  # put SITE_TITLE on the website files, if they are there yet (stage 'start' copies them)
    local t; t="$(get_env SITE_TITLE)"
    local c="$APP/data/grav/user/config/site.yaml" h="$APP/data/grav/user/pages/08.home/default.md"
    [ -n "$t" ] && [ -f "$c" ] && [ -f "$h" ] || return 0
    if SITE_TITLE="$t" python3 -c "import os,sys; sys.path.insert(0, '$APP/winlink_forms'); import site_title; site_title.apply(os.environ['SITE_TITLE'], '$c', '$h')" 2>>"$SETUP_LOG"; then
        note "Website title: $t"
    else
        note "Could not put the title on the website now; set it later on the Manager's General tab."
    fi
}

# --- Question: find by name --------------------------------------------------------------------------
q_name() {
    say "Find the server by name"
    note "Lets laptops and phones on the same network reach it as $(hostname).local instead of a"
    if dpkg -s avahi-daemon >/dev/null 2>&1; then note "number that can change (its program is already on this computer)."
    else note "number that can change (installs Ubuntu's small 'avahi-daemon'; needs internet once)."; fi
    local cur; cur="$(get_env FIND_BY_NAME)"
    local a; a="$(ask_yn name "Turn on find-by-name?" "${cur:-yes}")"
    set_env FIND_BY_NAME "$a"
    if [ "$a" = yes ] && [ -z "${SETUP_NO_SUDO:-}" ]; then
        if dpkg -s avahi-daemon >/dev/null 2>&1; then note "Already on.";
        else sudo apt-get install -y avahi-daemon && note "On: try  ssh $(id -un)@$(hostname).local" || note "Could not install now (no internet?). Run 'bash setup/setup.sh name' later."; fi
    fi
}

# --- Question: weather station -----------------------------------------------------------------------
q_weather() {
    say "Weather station"
    note "A weather station (for example a Davis Vantage with its USB logger) shows live weather on the"
    note "website through WeeWX. Without one, the Weather page and its checks are left out."
    local cur; cur="$(get_env WEATHER_STATION)"
    local a; a="$(ask_yn weather "Is a weather station connected to this computer?" "${cur:-no}")"
    set_env WEATHER_STATION "$a"
    if [ "$a" = no ]; then
        mkdir -p "$APP/data/weewx-none"
        set_env WEEWX_HTML_DIR ./data/weewx-none
        set_env WEEWX_LIB_DIR ./data/weewx-none
        grav_page_published 04.weather false
        note "Weather station: none. The Weather page is hidden, the health checks skip it, and the"
        note "web server and backups no longer look for WeeWX's folders."
    else
        unset_env WEEWX_HTML_DIR; unset_env WEEWX_LIB_DIR
        # Which station: one small file per type in host/weewx/types (2026-10-21).  A new model = a new file.
        local types=() f n i=0 pick cur_t; cur_t="$(get_env WEATHER_TYPE)"
        for f in "$APP"/host/weewx/types/*.txt; do types+=("$f"); done
        note "Which station is it?"
        for f in "${types[@]}"; do
            i=$((i+1)); n="$(sed -n 's/^name: //p' "$f")"; note "  $i  $n"
            [ "$(basename "$f" .txt | cut -d- -f2-)" = "$cur_t" ] && pick="$i"
        done
        pick="$(ask_text weather_type "   Number" "${pick:-1}")"
        case "$pick" in ''|*[!0-9]*) pick=1;; esac
        [ "$pick" -ge 1 ] && [ "$pick" -le ${#types[@]} ] || pick=1
        f="${types[$((pick-1))]}"
        set_env WEATHER_TYPE "$(basename "$f" .txt | cut -d- -f2-)"
        note "$(sed -n 's/^name: //p' "$f")"
        note "WeeWX driver: $(sed -n 's/^driver: //p' "$f")"
        if grep -qE '^port: (yes|ws23xx)' "$f"; then
            local port; port="$(ask_text weewx_port "   Serial port of the station's logger or cable" "$(get_env WEEWX_PORT || echo /dev/ttyUSB0)")"
            set_env WEEWX_PORT "${port:-/dev/ttyUSB0}"
            [ -e "${port:-/dev/ttyUSB0}" ] || note "(nothing at ${port:-/dev/ttyUSB0} right now: plug the logger in before setting up WeeWX)"
        else unset_env WEEWX_PORT; fi
        grav_page_published 04.weather true
        command -v weectl >/dev/null 2>&1 && note "WeeWX is installed." || note "WeeWX is not installed yet."
        note "Next steps for this station:"
        sed -n 's/^steps: /     /p' "$f" | while IFS= read -r l; do note "$l"; done
        note "It works when: $(sed -n 's/^check: //p' "$f")"
    fi
}

# --- Question: start the server (2026-10-21) -----------------------------------------------------
# Puts the station's site settings in place (from a kit-settings file made on a working station with
# setup/make-kit-settings.sh, else the repository's own copies), makes this server's own private files
# (certificate, Manager password, secret keys: never copied from another station), loads the Docker
# images (from the Recovery Kit copy a seed drive brought, else downloads them), and starts everything.
IMAGES_DIR_REL=data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images
# 2026-10-30 (ready for any device in a disaster): the Raspberry Pi (arm64) set lives in a folder inside it,
# made on the QTH by setup/save-images-arm64.sh.  An Intel/AMD server loads the files at the top; a Pi loads only these.
IMAGES_ARM64_SUB=Raspberry_Pi_arm64
KIT_MARK='# kj6ttn kit (setup.sh start)'

pbkdf2_hash() {  # pbkdf2_hash PASSWORD -> a hash the Manager accepts (werkzeug's pbkdf2 format)
    # The password goes in on stdin, not the command line (where other users could see it).
    printf '%s' "$1" | python3 -c '
import hashlib, secrets, sys
pw = sys.stdin.read(); salt = secrets.token_hex(8); n = 600000
print("pbkdf2:sha256:%d$%s$%s" % (n, salt, hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), n).hex()))'
}

read_stars() {  # read_stars "prompt" -> echoes what was typed; shows * for each key (31 Oct 2026)
    local p="" c
    printf '%s' "$1" >/dev/tty
    while IFS= read -r -s -n1 c </dev/tty; do
        case "$c" in
            '') break;;                                            # Enter
            $'\177'|$'\b') [ -n "$p" ] && { p="${p%?}"; printf '\b \b' >/dev/tty; };;   # Backspace
            *) p+="$c"; printf '*' >/dev/tty;;
        esac
    done || return 1
    echo >/dev/tty
    printf '%s' "$p"
}

ask_password() {  # ask_password name "question" -> echoes the password (asked twice, shown as *)
    local var="SETUP_ANSWER_$1" a b
    log "Q $1: $2 -> (a password: never written here)"
    if [ -n "${!var:-}" ]; then echo "${!var}"; return; fi
    while true; do
        # no keyboard (run from a file manager's console, cron ...): say so and give up, never loop
        { : </dev/tty; } 2>/dev/null || { echo "   No keyboard to ask on: run this in PuTTY or at the server." >&2; return 1; }
        a="$(read_stars "$2${STAGE_PID:+ (B = back)}: ")" || return 1
        went_back "$a"
        b="$(read_stars "   Again: ")" || return 1
        if [ -z "$a" ]; then echo "   It can't be empty." >/dev/tty; continue; fi
        if [ "$a" != "$b" ]; then echo "   They don't match; again." >/dev/tty; continue; fi
        if [ ${#a} -lt 8 ]; then echo "   At least 8 characters, please." >/dev/tty; continue; fi
        echo "$a"; return
    done
}

start_settings() {  # the website, info pages, forms library and web server settings
    local d="$APP/data" f
    f="${SETUP_KIT_SETTINGS:-$(ls -t "$HOME"/kit-settings-*.tar.gz 2>/dev/null | head -1)}"
    if [ -n "$f" ] && [ -f "$f" ]; then
        note "Site settings from $f (files already here are kept)"
        if tar tzf "$f" | grep -qE '(^|/)(\.env|\.htpasswd|filebrowser\.db)$|submissions/|letsencrypt/'; then
            note "That file holds private files (passwords, certificates or messages): not used."
        else
            # 23 Dec 2026: never the web server settings from another station (an older kit-settings file may
            # still hold them); this station starts from the repository's copy, below.
            mkdir -p "$d" && tar xzf "$f" -C "$d" --skip-old-files --exclude=nginx/nginx.conf \
                --exclude='grav/user/pages/01.current-events/*' --exclude='grav/user/pages/*communications-plan' &&
                note "Unpacked."
        fi
    else
        echo
        note "Site settings: the standard pages (no kit-settings file here; that's fine)."
        note "  (Optional, for later: a kit-settings file from a working station brings its look and forms library.)"
        mkdir -p "$d/grav/user" "$d/info" "$d/nginx"
        cp -rn "$APP/site/grav-user/." "$d/grav/user/" 2>/dev/null
        cp -rn "$APP/site/info/." "$d/info/" 2>/dev/null
    fi
    # 25 Dec 2026: another station's event and posts never come along (the Trailer showed the go box's); a new station
    # starts with the standard, empty Current Event page.  A station that has one keeps it.
    if [ -d "$d/grav/user/pages" ] && [ ! -f "$d/grav/user/pages/01.current-events/modular.md" ]; then
        mkdir -p "$d/grav/user/pages/01.current-events"
        cp "$APP/site/grav-user/pages/01.current-events/modular.md" "$d/grav/user/pages/01.current-events/modular.md" 2>/dev/null
    fi
    # 26 Dec 2026: the same for the communications plan: it holds the other station's call sign, position and channels.
    if [ -d "$d/grav/user/pages" ] && ! ls -d "$d"/grav/user/pages/*communications-plan >/dev/null 2>&1; then
        cp -r "$APP/site/grav-user/pages/05.current-aux-comm-communications-plan" "$d/grav/user/pages/" 2>/dev/null
    fi
    mkdir -p "$d/nginx"
    [ -f "$d/nginx/nginx.conf" ] || cp "$APP/nginx/nginx.conf" "$d/nginx/nginx.conf"
    # folders every service expects (a missing one would be made by Docker as root, or as a folder where a
    # file belongs, and that service would fail)
    mkdir -p "$d"/forms/submissions/manager "$d"/forms/Standard_Templates "$d"/forms-public/submissions \
             "$d"/forms-public/Standard_Templates "$d"/grav/user/pages \
             "$d"/netwatch "$d"/zim-maker "$d"/info/media "$d"/info/data "$d"/letsencrypt "$d"/certbot/cloudflare \
             "$d"/nginx/httproot "$d"/nginx/certs "$d"/filebrowser/data "$d"/pat "$d"/kiwix "$d"/recovery-kit
    [ -e "$d/nginx/.htpasswd" ] || { : > "$d/nginx/.htpasswd"; chmod 600 "$d/nginx/.htpasswd"; }
    [ -e "$d/filebrowser/settings.json" ] || printf '{\n  "port": 80,\n  "baseURL": "/filebrowser",\n  "address": "",\n  "log": "stdout",\n  "database": "/config/filebrowser.db",\n  "root": "/data"\n}\n' > "$d/filebrowser/settings.json"
    # 2026-12-22 (security): File Browser's database holds the login hashes; keep it owner-only.
    [ -e "$d/filebrowser/filebrowser.db" ] || : > "$d/filebrowser/filebrowser.db"
    chmod 600 "$d/filebrowser/filebrowser.db" 2>/dev/null || true
    if ls "$d"/forms/Standard_Templates/* >/dev/null 2>&1; then :; else
        echo
        note "Winlink forms: not installed yet. Every message is saved in Winlink's own format, so the station needs"
        note "them: Manager > General > Winlink standard forms > Install (needs internet, about a minute)."
    fi
}

start_certificate() {  # this server's own certificate (the station's is never copied)
    local live="$APP/data/letsencrypt/live/kj6ttn.com" host; host="$(hostname)"
    [ -s "$live/fullchain.pem" ] && return 0
    command -v openssl >/dev/null || { note "openssl missing: no certificate made (https will not start)."; return 0; }
    mkdir -p "$live"
    local san="DNS:kj6ttn.com,DNS:hamradiocomms.org,DNS:$host,DNS:$host.local,IP:192.168.208.83,IP:192.168.210.1,IP:192.168.212.1,IP:192.168.216.1,IP:192.168.223.1"
    # 24 Dec 2026 (Trailer): a certificate made while the clock was hours fast "starts" in the future, and browsers can
    # refuse it once the clock is set right.  Dated 2 days back where this OpenSSL can (3.4 and later: -not_before).
    local back=()
    openssl req -help 2>&1 | grep -q -- '-not_before' && back=(-not_before "$(date -u -d '-2 days' +%Y%m%d%H%M%SZ)" -not_after "$(date -u -d '+3650 days' +%Y%m%d%H%M%SZ)")
    if openssl req -x509 -newkey rsa:2048 -nodes -days 3650 "${back[@]}" -subj "/CN=kj6ttn.com" -addext "subjectAltName=$san" \
            -keyout "$live/privkey.pem" -out "$live/fullchain.pem" >/dev/null 2>&1; then
        chmod 600 "$live/privkey.pem"
        echo
        note "Certificate: made for this server (10 years). Browsers warn once on the Manager's sign-in page:"
        note "  choose Advanced, then Continue. The public pages need no certificate."
    else note "Could not make a certificate (openssl failed)."; fi
}

start_secrets() {  # the Manager's admin account and the programs' secret keys, in winlink_forms/.env
    local f="$APP/winlink_forms/.env" g="$APP/winlink_forms_public/.env" user pw
    if [ ! -s "$f" ]; then
        echo
        say "Manager admin account"
        note "For signing in to the Manager (messages, settings, backups, users). This server's own (Guide A2)."
        user="$(ask_text admin_user "   Manager admin username" admin)"
        pw="$(ask_password admin_pw "   Manager admin password (8 or more characters; write it down)")" ||
            { note "No password given, so the Manager account was not made. Run 'bash setup/setup.sh start' in PuTTY."; return 1; }
        ( umask 077
          # the hash holds "$" signs: in single quotes, or Docker Compose reads them as variables and cuts it short
          printf "SECRET_KEY=%s\nADMIN_USERNAME=%s\nADMIN_PASSWORD_HASH='%s'\nSESSION_COOKIE_SECURE=1\n" \
              "$(python3 -c 'import secrets;print(secrets.token_hex(32))')" "$user" "$(pbkdf2_hash "$pw")" > "$f" )
        note "Saved (as a hash, never the password itself) in winlink_forms/.env."
    fi
    [ -s "$g" ] || ( umask 077; printf 'SECRET_KEY=%s\n' "$(python3 -c 'import secrets;print(secrets.token_hex(32))')" > "$g" )
    # (6 Nov 2026: no website editor account any more: the website's pages are changed on the Manager.)
}

start_kit_nginx() {  # the station's web server settings, with this kit's own name added
    local conf="$APP/data/nginx/nginx.conf"
    [ "$(get_env KIT)" = yes ] && [ -f "$conf" ] || return 0
    # 24 Dec 2026: done only when it was done for THIS station's name (a file from another kit has that kit's name)
    grep -qF "$KIT_MARK" "$conf" && grep -qF "$(hostname).local" "$conf" && return 0
    if grep -qF "$KIT_MARK" "$conf"; then   # another station's kit file: start again from the release's copy
        cp -p "$conf" "$conf.before-kit-other" && cp "$APP/nginx/nginx.conf" "$conf"
    fi
    if python3 "$APP/setup/kit_network.py" nginx "$conf" "$conf.kit" --host "$(hostname)" >/dev/null 2>&1; then
        cp -p "$conf" "$conf.before-kit"
        { echo "$KIT_MARK"; cat "$conf.kit"; } > "$conf"; rm -f "$conf.kit"
        note "Web server settings: this kit's own name added (same addresses as the QTH; old copy: nginx.conf.before-kit)."
    else
        rm -f "$conf.kit"
        note "Web server settings: left as they are (they are not the station layout this knows)."
    fi
}

is_pi() {  # a Raspberry Pi (or any arm64 computer); SETUP_ARCH lets the tests pretend
    case "${SETUP_ARCH:-$(uname -m)}" in aarch64|arm64) return 0;; *) return 1;; esac
}

start_usb_front() {  # USB-only kit (30 Oct 2026): the web server starts without the website, and has a front page
    local conf="$APP/data/nginx/nginx.conf" root="$APP/data/nginx/httproot" t
    if [ -f "$conf" ]; then
        [ -e "$conf.before-usbonly" ] || cp -p "$conf" "$conf.before-usbonly"
        if python3 "$APP/setup/nginx_tolerant.py" "$conf" >/dev/null; then note "Web server: starts without the website, Pat or File Browser (old copy: nginx.conf.before-usbonly)."
        else
            note "STOP: the web server settings are not the layout this knows, so the web server will NOT start"
            note "without the website.  Tell the project team (send: bash setup/setup.sh report).  Nothing else is wrong."
        fi
    fi
    mkdir -p "$root"
    t="$(get_env SITE_TITLE)"; t="${t:-Shelter information}"
    # the title goes into a web page: keep only plain characters (no < > & or quotes)
    t="$(printf '%s' "$t" | tr -d '<>&"\\' | cut -c1-60)"
    # which buttons: health and welfare, served agency forms, or both (31 Oct 2026, "Which forms will this server offer?")
    local cut="" said="Front page menu: Send a message now and Served agency forms."
    if [ "$(get_env AGENCY_FORMS)" = no ]; then cut='/<!-- AGENCY -->/,/<!-- \/AGENCY -->/d'
        said="Front page menu: Send a message now (served agency forms are not offered here)."
    elif [ "$(get_env WELFARE_FORMS)" = no ]; then cut='/<!-- WELFARE -->/,/<!-- \/WELFARE -->/d'
        said="Front page menu: Served agency forms (messages to family are not taken here)."; fi
    # Only one kind of form (6 Nov 2026): the home page opens that form's first page straight away
    # (public: the page before the message form; agency: the sign-in that asks name, agency and ID number).
    local go=""
    if [ "$(get_env AGENCY_FORMS)" = no ]; then go="/forms/send"
    elif [ "$(get_env WELFARE_FORMS)" = no ]; then go="/forms/"; fi
    local goline='<!-- GO -->'
    [ -n "$go" ] && goline="<meta http-equiv=\"refresh\" content=\"0; url=$go\"><script>location.replace('$go')</script>" &&
        said="$said The home page opens $go straight away."
    sed "s|SITE_TITLE|$(printf '%s' "$t" | sed 's/[|&]/\\&/g')|g; s|^<!-- GO:.*|$goline|; $cut" "$APP/setup/kit-front.html" > "$root/kit-front.html" &&
        note "$said"
}

# start_images_from_station (24 Dec 2026): a server built over a cable (get-server.sh --from) takes the programs from
# the station it came from, with the same code.  The content question used to do this; since 23 Dec it doesn't, so a
# cable build with no internet stopped at "No image copies here".  Run again, it fetches only what is missing.
start_images_from_station() {
    local src code; src="$(get_env SHARE_FROM)"
    code="${SHARE_CODE:-}"; [ -z "$code" ] && code="$(cat "$APP/.share-code" 2>/dev/null)"
    [ -n "$src" ] && [ -n "$code" ] || return 0
    note "Copying the server's programs from $src (about 5 GB: a few minutes over a cable; no internet needed)."
    note "The first time, that station checks each program before it sends the list: up to a few minutes with no change here."
    if ! SHARE_CODE="$code" python3 "$APP/setup/pull-data.py" --from "$src" --parts docker-images --yes; then
        note "Not all the programs came from $src. Check the cable and that its code still works, then run"
        note "'bash setup/setup.sh start' again (it carries on)."
    fi
}

start_images() {  # Docker images: the Recovery Kit copy (seed drive / share) first, else download
    local dir="$APP/$IMAGES_DIR_REL" stamp="$APP/data/.images-loaded" n=0 t
    start_images_from_station
    case "$(uname -m)" in aarch64|arm64)
        if ls "$dir/$IMAGES_ARM64_SUB"/*.tar >/dev/null 2>&1; then
            dir="$dir/$IMAGES_ARM64_SUB"; note "This is a Raspberry Pi (arm64): using the Pi set of programs ($IMAGES_ARM64_SUB)."
        elif ls "$dir"/*.tar >/dev/null 2>&1; then
            note "This is a Raspberry Pi (arm64), and the Recovery Kit copy here has no Pi set ($IMAGES_ARM64_SUB):"
            note "the Intel/AMD programs at the top cannot run here, so they are not loaded."
            dir="$dir/$IMAGES_ARM64_SUB"
        fi;;
    esac
    if ls "$dir"/*.tar >/dev/null 2>&1; then
        note "Loading the server's programs (Docker images) from the Recovery Kit copy..."
        touch "$stamp"
        local all; all="$(ls "$dir"/*.tar | wc -l)"; local k=0
        # USB-only kit (30 Oct 2026: "if we don't need these, we shouldn't install it"): skip the files of
        # programs this kit doesn't run.  A file is named after its program (auxcomm-media_latest.tar).
        local skip=""
        if [ "$(get_env KIT_KIND)" = usb ]; then
            local key_of='s#/#_#g; /:/!s#$#:latest#; s#:#_#g; s#$#.tar#'
            local want everything
            want="$(docker compose config --images 2>/dev/null | sed "$key_of" | sort -u)"
            everything="$(docker compose -f docker-compose.yml -f docker-compose.kit.yml --profile '*' config --images 2>/dev/null | sed "$key_of" | sort -u)"
            [ -n "$want" ] && skip="$(comm -23 <(echo "$everything") <(echo "$want"))"
            [ -n "$skip" ] && note "USB stick only: $(echo "$skip" | wc -l) programs this kit doesn't run are left out."
        fi
        for t in "$dir"/*.tar; do
            k=$((k+1))
            if [ -n "$skip" ] && echo "$skip" | grep -qxF "$(basename "$t")"; then continue; fi
            local key; key="$(basename "$t"):$(stat -c %s "$t")"
            grep -qxF "$key" "$stamp" && continue
            local mb=$(( $(stat -c %s "$t") / 1048576 ))
            local nm; nm="$(basename "$t" .tar)"; nm="${nm#docker.io_}"; nm="${nm%_latest}"
            if busy "Image $k of $all: $nm ($mb MB)" $(( mb/60 + 3 )) docker load -q -i "$t"; then echo "$key" >> "$stamp"; n=$((n+1))
            else note "  could not load $(basename "$t")"; fi
        done
        note "$n image(s) loaded ($(wc -l < "$stamp") in all)."
        IMAGES_LOCAL=1
        # 2026-10-30 (review): name any program the settings need that the copy did not bring, before compose
        # tries to download it (with no internet that stops every program from starting).
        local need lack=""
        need="$(docker compose config --images 2>/dev/null | sort -u)"
        for t in $need; do docker image inspect "$t" >/dev/null 2>&1 || lack="$lack $t"; done
        if [ -n "$lack" ]; then
            note "These programs are not in the Recovery Kit copy for this computer:$lack"
            if [ "$(get_env INTERNET_UNMETERED)" = yes ]; then
                note "They are downloaded or built now (internet)."
                local b=no
                for t in $lack; do busy "Downloading $t" 120 docker pull -q "$t" || b=yes; done   # only the missing ones
                [ "$b" = yes ] && busy "Building this project's missing programs" 900 docker compose build -q
            else note "With no internet they cannot start. Get them from a station's Recovery Kit (newer copy), or connect to"
                 note "unmetered internet and run start again."; return 1; fi
        fi
        # Saved images are for one kind of processor.  A QTH or Beelink copy is amd64 (Intel/AMD); a Raspberry Pi
        # is arm64 and cannot run them (2026-10-21).
        local host_arch img_arch
        case "$(uname -m)" in x86_64) host_arch=amd64;; aarch64|arm64) host_arch=arm64;; *) host_arch="$(uname -m)";; esac
        img_arch="$(docker image inspect -f '{{.Architecture}}' nginx:1.31-alpine 2>/dev/null)"
        if [ -n "$img_arch" ] && [ "$img_arch" != "$host_arch" ]; then
            note "WARNING: these saved programs are for $img_arch processors, and this computer is $host_arch."
            note "They will not run here, so start stops now. With internet: remove them (docker image prune -a),"
            note "move the folder $IMAGES_DIR_REL aside, and run start again: it downloads and builds them for this computer."
            return 1
        fi
    else
        IMAGES_LOCAL=
        if [ "$(get_env INTERNET_UNMETERED)" = yes ]; then
            note "No image copies here: downloading and building them (a few GB, 10-30 minutes)..."
            busy "Downloading the programs (Docker images)" 900 docker compose pull --ignore-buildable -q
            busy "Building this project's own programs" 600 docker compose build -q
        else
            note "No image copies here and no unmetered internet: get them first (seed drive, 'Share with a"
            note "new server', or run 'bash setup/setup.sh internet' on unmetered internet)."
            return 1
        fi
    fi
}

start_speech() {  # translator voices and listening/caption models at install (6 Nov 2026, the owner)
    # Only on a NEW install with the translator and video parts (full kit), and only when they are missing.
    # From the station this one was copied from when there is one (no internet needed, like the library),
    # else downloaded now if this server has internet; otherwise the Manager's buttons do it later.
    [ "$(get_env KIT_KIND)" = usb ] && return 0
    local dir="$APP/data/forms/submissions/manager/media/models"
    mkdir -p "$dir"
    if [ -f "$dir/voices/index.json" ] && ls "$dir"/ggml-*.bin >/dev/null 2>&1; then
        note "Translator voices and listening models: already here."; return 0; fi
    local src; src="$(get_env SHARE_FROM)"
    if [ -n "$src" ] && [ -f "$APP/.share-code" -o -n "${SHARE_CODE:-}" ]; then
        local code="${SHARE_CODE:-}"; [ -z "$code" ] && code="$(cat "$APP/.share-code" 2>/dev/null)"
        note "Copying the translator voices and listening models from $src (no internet needed)..."
        if SHARE_CODE="$code" python3 "$APP/setup/pull-data.py" --from "$src" --parts speech; then
            note "Translator voices and listening models copied from $src."; return 0; fi
        note "Could not copy them from $src; trying the internet instead."
    fi
    if curl -fsS -m 10 -o /dev/null https://huggingface.co 2>/dev/null; then
        # The media program fetches them in the background (about 600 MB); the Manager's Translator card shows progress.
        echo '{"by": "setup"}' > "$dir/download-voices.json"
        echo '{"by": "setup"}' > "$dir/download.json"
        echo '{"by": "setup"}' > "$dir/download-better.json"
        note "Downloading the translator voices and the listening and caption models now, in the background"
        note "(about 600 MB; see the Manager, System tab, Translator card). Nothing else waits for it."
    else
        note "No internet: the translator voices and listening models are not here yet. Later: the Manager's"
        note "Translator card (Download buttons) when online, or copy them with the Manager's Copy from another station card."
    fi
}

q_start() {
    say "Start the server"
    os_note
    if ! docker info >/dev/null 2>&1; then note "Docker is not working for this user yet (stage 'docker', then sign out and in)."; return 0; fi
    # 30 Oct (Pi rehearsal): the programs that write files as the user (Pat, File Browser, UniFi) take this server's
    # own user number (on a Pi the image's ubuntu user is 1000 and yours is 1001), and Pat's folder is made first, so
    # Docker does not make it for root ("permission denied").
    # (only on a Pi: the QTH and the gobox keep 1000, the number their files already belong to; review 30 Oct)
    if is_pi; then set_env KJ6TTN_UID "$(id -u)"; set_env KJ6TTN_GID "$(id -g)"; fi
    # 7 Nov 2026 (review R1): this server's own folders, whatever the user is called.  docker-compose.yml uses
    # these for the few settings that need the full path on this computer (everything else is ./data/...).
    set_env AUXCOMM_HOST_DIR "$APP"
    set_env HOST_HOME "$HOME"
    mkdir -p "$APP/data/pat" "$APP/data/forms/submissions" "$APP/data/forms/Standard_Templates" \
             "$APP/data/forms-public/submissions" "$APP/data/forms-public/Standard_Templates" \
             "$APP/data/info/media" 2>/dev/null
    # 31 Oct 2026 : say what each answer does.
    note "Where will this server run?"
    note "  y = a portable kit carried to a shelter or event: it makes its own network and hands out addresses"
    note "  n = the main station (home or EOC): it joins the network that is already there"
    local kit; kit="$(ask_yn kit "Is this a portable kit?" "$(get_env KIT || echo yes)")"
    set_env KIT "$kit"
    # 30 Oct 2026 : a Raspberry Pi kit is USB-stick-only by default: forms and messages, which leave on a
    # Message Transfer USB.  Only the programs that needs run (docker-compose.usbonly.yml); no website editor, Pat,
    # library, File Browser, translator, NOAA or UniFi.  docs/PI-USB-ONLY-PLAN.md.
    local kind=full
    # 31 Oct 2026 (multiplatform): asked on every kit, not only a Pi (an old laptop makes a good USB-only kit).
    # Enter keeps what was chosen before; a new Pi defaults to 1, any other computer to 2 (as before).
    if [ "$kit" = yes ]; then
        local kdef=2; is_pi && kdef=1
        case "$(get_env KIT_KIND)" in full) kdef=2;; usb) kdef=1;; esac
        note "What kind of kit is this?"
        note "  1  USB stick only: forms and messages; messages leave on a Message Transfer USB (no radio here)"
        note "  2  Full kit: everything (library, File Browser, translator, Pat for a radio operator, ...)"
        local k; k="$(ask_text kit_kind "   1 or 2" "$kdef")"
        case "$k" in 2) kind=full;; *) kind=usb;; esac
    fi
    set_env KIT_KIND "$kind"
    # 31 Oct 2026 : one question on every kind of server: which forms it offers to visitors.
    # 13 Nov 2026 (Features card): "What is this station for?" is the only feature question; the Manager's
    # Features card changes it later (and the communications plan, no longer asked here).  Enter keeps the
    # current choice, the Manager's one if it was changed there.
    local cur_f=3 mo; [ "$(get_env WELFARE_FORMS)" = no ] && cur_f=2; [ "$(get_env AGENCY_FORMS)" = no ] && cur_f=1
    mo="$(features_offers)"; case "$mo" in public) cur_f=1;; agency) cur_f=2;; both) cur_f=3;; esac
    note "What is this station for?"
    note "  1  Public messages (people let family know they are safe)"
    note "  2  Served agency (ICS and other Winlink standard forms, for agency staff)"
    note "  3  Both"
    note "  (You can change this later: Manager, System tab, Features.)"
    local fo; fo="$(ask_text forms_offered "   1, 2 or 3" "$cur_f")"
    case "$fo" in 1) set_env WELFARE_FORMS yes; set_env AGENCY_FORMS no; features_offers public;;
                  2) set_env WELFARE_FORMS no;  set_env AGENCY_FORMS yes; features_offers agency;;
                  *) set_env WELFARE_FORMS yes; set_env AGENCY_FORMS yes; features_offers both;; esac
    if [ "$kit" = yes ] && [ "$kind" = usb ]; then
        set_env COMPOSE_FILE docker-compose.yml:docker-compose.kit.yml:docker-compose.usbonly.yml
        echo
        note "USB stick only: just the programs it needs (web server, forms, Manager, USB sticks, backups, Wi-Fi pop-up)."
        # 11 Nov 2026: programs left from a full kit are stopped and kept from starting again.  The old note said they
        # "stop when the server restarts": they don't (restart always / unless-stopped), and it named only two.
        if [ -z "${SETUP_NO_SUDO:-}" ]; then
            local extra; extra="$(docker ps -aq -f name=kiwix -f name=library-helper -f name=zim-maker -f name=filebrowser \
                -f name=translate -f name=media -f name=noaa -f name=pat -f name=cert-helper -f name=certbot 2>/dev/null)"
            if [ -n "$extra" ]; then
                note "Stopping the full kit's programs (library, Pat, File Browser and the like) so they stay off..."
                # shellcheck disable=SC2086
                docker update --restart=no $extra >/dev/null 2>&1; docker stop $extra >/dev/null 2>&1
                note "Stopped. To run everything again, run setup and answer 2 (full kit)."
            fi
        fi
        [ -n "$(get_env WEATHER_STATION)" ] || { set_env WEATHER_STATION no; set_env WEEWX_HTML_DIR ./data/weewx-none; set_env WEEWX_LIB_DIR ./data/weewx-none; mkdir -p "$APP/data/weewx-none"; }
    elif [ "$kit" = yes ]; then
        set_env COMPOSE_FILE docker-compose.yml:docker-compose.kit.yml
        [ -n "$(get_env WEATHER_STATION)" ] || { set_env WEATHER_STATION no; set_env WEEWX_HTML_DIR ./data/weewx-none; set_env WEEWX_LIB_DIR ./data/weewx-none; mkdir -p "$APP/data/weewx-none"; }
    fi
    note "After the admin account, setup installs and starts the server's programs by itself: no more"
    note "questions until it's done (about 4 minutes on a Raspberry Pi 5; longer the first time on a slow line)."
    start_settings
    # comms_plan_apply: 13 Nov 2026, no longer run (the Manager's Features card shows or hides the plan; a re-run
    # of setup must not undo that).
    start_certificate
    start_secrets || return 0
    start_kit_nginx
    [ "$kind" = usb ] && start_usb_front
    [ -n "${SETUP_NO_SUDO:-}" ] && { note "(test run: Docker steps skipped)"; return 0; }
    start_images || return 0
    # docker-compose.yml names the network 'eoc' as made outside it (so the QTH's other projects can share it).
    # A new server has none yet: make it, with the QTH's numbers (found missing on the gobox, 2026-10-21).
    if ! docker network inspect eoc >/dev/null 2>&1; then
        docker network create --subnet 172.21.0.0/16 eoc >/dev/null 2>&1 || docker network create eoc >/dev/null &&
            note "Made the containers' shared network (eoc)."
    fi
    note "Starting everything (docker compose up -d)..."
    if [ -n "$IMAGES_LOCAL" ]; then busy "Starting the containers" 60 docker compose up -d --no-build
    else busy "Starting the containers (builds anything missing)" 300 docker compose up -d; fi   # never --remove-orphans
    busy_wait "Giving the programs time to start" 20
    STARTED=1     # the closing "to apply to the running server" note is not needed after this
    site_title_apply
    docker exec nginx nginx -s reload >/dev/null 2>&1
    start_speech
    rm -f "$APP/.share-code"     # 24 Dec 2026: the code from get-server.sh --from isn't needed any more
    local hc_rc
    { bash "$APP/setup/health-check.sh" 2>&1; echo "rc=$?" > "$APP/.health-rc"; } | tee -a "$SETUP_LOG"
    hc_rc="$(sed -n 's/^rc=//p' "$APP/.health-rc" 2>/dev/null)"; rm -f "$APP/.health-rc"
    [ "$hc_rc" = 0 ] && data_old_copy_remove
    note "Next: sign in to the Manager (https://$(hostname).local/forms/login) with the admin account above,"
    note "and check the call sign, place (This site) and Website title on its General tab."
    if [ "$(get_env KIT_KIND)" != usb ]; then
        note "File Browser: change its admin password at the first sign-in (its first password is in:"
        note "docker logs filebrowser 2>&1 | grep -i password). See Guide A4."
    fi
    note "All the accounts and what each is for: docs/GUIDE.md, 'Accounts and passwords' (A1-A7)."
}

# --- Helpers for the network step (22 Nov 2026, Pi Wi-Fi test) -------------------------------------
find_wifi() {  # this computer's own Wi-Fi interface (wlan0 on a Pi), or nothing
    local n
    [ -n "${SETUP_WIFI_IF:-}" ] && { echo "$SETUP_WIFI_IF"; return; }
    for n in /sys/class/net/wl*; do { [ -d "$n/wireless" ] || [ -d "$n/phy80211" ]; } && { echo "${n##*/}"; return; }; done
}
cable_internet() {  # yes when a network cable (not the Wi-Fi) is this computer's way to the internet right now
    [ -n "${SETUP_CABLE_INTERNET:-}" ] && { echo "$SETUP_CABLE_INTERNET"; return; }
    ip -o route show default 2>/dev/null | awk '{print $5}' | grep -qE '^(en|eth)' && echo yes || echo no
}
cert_trusted() {  # yes when this server's certificate is one phones trust (not one it made for itself)
    [ -n "${SETUP_CERT_TRUSTED:-}" ] && { echo "$SETUP_CERT_TRUSTED"; return; }
    local c="$APP/data/letsencrypt/live/kj6ttn.com/fullchain.pem" s i
    [ -s "$c" ] && command -v openssl >/dev/null || { echo no; return; }
    s="$(openssl x509 -in "$c" -noout -subject 2>/dev/null | sed 's/^subject= *//')"
    i="$(openssl x509 -in "$c" -noout -issuer 2>/dev/null | sed 's/^issuer= *//')"
    [ -n "$i" ] && [ "$s" != "$i" ] && openssl x509 -in "$c" -noout -checkend 604800 >/dev/null 2>&1 && echo yes || echo no
}
image_from_forms() {  # image_from_forms SERVICE: give a service built from the forms' folder the forms' image,
    # so it starts with no internet.  22 Nov 2026 (Pi test): the kit's name service had never been built (it only
    # runs on a kit that is the network); once the Pi was the network it had no internet, the build could not
    # download its base, and the name service never started (phones joined but nothing loaded).
    local svc="$1" proj img
    proj="$(docker inspect winlink-forms --format '{{index .Config.Labels "com.docker.compose.project"}}' 2>/dev/null)"
    img="$(docker inspect winlink-forms --format '{{.Config.Image}}' 2>/dev/null)"
    [ -n "$proj" ] && [ -n "$img" ] || return 0
    docker image inspect "${proj}-${svc}" >/dev/null 2>&1 || docker tag "$img" "${proj}-${svc}" >/dev/null 2>&1
}
start_wifi_programs() {  # the name service, the welcome pop-up and the monitor, with no internet needed
    [ -z "${SETUP_NO_SUDO:-}" ] && docker info >/dev/null 2>&1 || return 0
    image_from_forms kit_dns; image_from_forms captive
    busy "Starting the kit's name service and the welcome pop-up" 30 docker compose up -d --no-build kit_dns captive netwatch
    docker exec nginx nginx -s reload >/dev/null 2>&1
    local c bad=
    for c in kit-dns captive; do
        [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = true ] || { bad=1
            note "NOT RUNNING: $c (phones would join but pages would not load). Look: docker logs $c --tail 20"; }
    done
    [ -z "$bad" ]
}
compose_has() {  # compose_has FILE: the station's COMPOSE_FILE includes it
    case ":$(get_env COMPOSE_FILE):" in *":$1:"*) return 0;; esac; return 1
}

# --- Question: phones on this computer's own Wi-Fi, the cable stays on the router (22 Nov 2026) ----
# For most people: the Pi (or any computer with Wi-Fi) stays plugged into the home, EOC or club router for internet,
# updates and check-ins, and only its Wi-Fi becomes the shelter's open Wi-Fi with the welcome pop-up.  Works on
# Ubuntu and on Debian 13 / Raspberry Pi OS (no netplan needed): NetworkManager is told to leave the Wi-Fi alone.
q_network_wifi_only() {
    local wl="$1" ssid country nm=no args=() stage f
    if [ "$(cable_internet)" != yes ] && ip route show default 2>/dev/null | grep -q " dev $wl"; then
        note "STOP: right now the Wi-Fi ($wl) is how this computer reaches the internet. Once it is the phones' Wi-Fi"
        note "it can't be. Plug a network cable from this computer into your router first, check the internet works,"
        note "then run 'cd $APP && bash setup/setup.sh network' again. Nothing changed."
        return 0
    fi
    local np; np="$(grep -l "^[[:space:]]*$wl:" /etc/netplan/*.yaml 2>/dev/null | grep -v 60-kj6ttn-kit | head -1)"
    if [ -n "$np" ] && grep -q 'wifis:' "$np"; then
        note "STOP: $np sets $wl up to join a Wi-Fi. Take $wl out of that file first (or move the file aside),"
        note "then run 'bash setup/setup.sh network' again. Nothing changed."
        return 0
    fi
    { [ -n "${SETUP_NM:-}" ] && [ "$SETUP_NM" = yes ]; } || { [ -z "${SETUP_NM:-}" ] && systemctl is-active -q NetworkManager 2>/dev/null; } && nm=yes
    if [ -z "${SETUP_NO_SUDO:-}" ]; then
        local need=(); command -v hostapd >/dev/null 2>&1 || need+=(hostapd)
        command -v dnsmasq >/dev/null 2>&1 || need+=(dnsmasq-base)
        command -v iptables >/dev/null 2>&1 || need+=(iptables)
        if [ ${#need[@]} -gt 0 ]; then
            note "The Wi-Fi needs ${need[*]} (small). Installing (needs the internet once, about 30 seconds)..."
            local deb; deb="$(ls "$APP"/setup/packages/hostapd_*_"$(dpkg --print-architecture 2>/dev/null)".deb 2>/dev/null | head -1)"
            if ! sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q "${need[@]}" >>"$SETUP_LOG" 2>&1; then
                { [ -n "$deb" ] && sudo dpkg -i "$deb" >>"$SETUP_LOG" 2>&1; } ||
                { local st; st="$(get_env SHARE_FROM)"; st="${st#*://}"; st="${st%%/*}"    # 7 Dec 2026: the station it came from
                  [ -n "$st" ] && station_debs "$st" && command -v hostapd >/dev/null 2>&1; } || {
                note "Could not install them: no internet? Check the cable to your router, then run"
                note "'cd $APP && bash setup/setup.sh network' again. Nothing changed."; return 0; }
            fi
        fi
        sudo systemctl disable --now hostapd >/dev/null 2>&1 || true   # ours runs it (kj6ttn-kit-wifi), not the system's
    fi
    local cur; cur="$(sed -n 's/^ssid=//p' /etc/kj6ttn/hostapd-wifi.conf 2>/dev/null)"
    ssid="$(ask_text wifi_name "   Wi-Fi name (up to 32 characters)" "${SETUP_WIFI_NAME:-${cur:-Shelter Info (no internet)}}")"
    while ! python3 -c 'import sys; s=sys.argv[1]; sys.exit(0 if 0 < len(s.encode()) <= 32 else 1)' "$ssid"; do
        note "That name is $(printf '%s' "$ssid" | wc -c) characters; the most is 32."
        ssid="$(ask_text wifi_name_again "   Wi-Fi name (up to 32 characters)" "Shelter Info (no internet)")"
    done
    country="${SETUP_WIFI_COUNTRY:-$(get_env WIFI_COUNTRY)}"; country="${country:-US}"
    args=(--mode wifi --wifi "$wl" --ssid "$ssid" --country "$country")
    [ "$nm" = yes ] && args+=(--nm)
    [ "$(cert_trusted)" = yes ] && args+=(--captive-api)
    note "The network cable stays as it is (internet, updates and check-ins keep working). Only the Wi-Fi changes:"
    python3 "$APP/setup/kit_network.py" show "${args[@]}" | sed 's/^/     /'
    note "Phones join \"$ssid\" (open, no password), get the welcome page and reach only this server's pages."
    [ "$nm" = yes ] && note "NetworkManager is told to leave $wl alone (undo: delete /etc/NetworkManager/conf.d/60-kj6ttn-wifi.conf)."
    stage="$(mktemp -d)"
    python3 "$APP/setup/kit_network.py" write "$stage" "${args[@]}" >/dev/null
    note "It installs $(cd "$stage" && find . -type f | wc -l) small settings files (listed in this run's log)."
    { echo "Files the Wi-Fi would install:"; (cd "$stage" && find . -type f | sed 's#^\./#      /#'); } >> "$SETUP_LOG" 2>/dev/null
    local full=no; [ -e /etc/netplan/60-kj6ttn-kit.yaml ] && full=yes
    [ "$full" = yes ] && note "This computer is the whole network now: its cable goes back to normal (an address from your router)."
    local a; a="$(ask_yn network_apply "Turn the Wi-Fi for phones on now?" yes)"
    [ "$a" = yes ] || { note "Nothing changed. Run 'cd $APP && bash setup/setup.sh network' when ready."; rm -rf "$stage"; return 0; }
    if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would install them)"; else
        for f in $(cd "$stage" && find . -type f | sed 's#^\./##'); do
            [ -e "/$f" ] && sudo cp -p "/$f" "/$f.before-wifi-$(date +%Y%m%d%H%M)"
            sudo install -D -m "$(stat -c %a "$stage/$f")" "$stage/$f" "/$f"
        done
        if [ "$full" = yes ]; then
            sudo systemctl disable --now kj6ttn-kit-dns >/dev/null 2>&1
            sudo mv /etc/netplan/60-kj6ttn-kit.yaml "/etc/netplan/60-kj6ttn-kit.yaml.off-$(date +%Y%m%d%H%M)"
            sudo netplan apply 2>>"$SETUP_LOG"
            note "The cable is back to normal. If it is not plugged into your router yet, plug it in now."
        fi
        [ "$nm" = yes ] && { sudo systemctl reload NetworkManager 2>/dev/null || sudo nmcli general reload 2>/dev/null
                             sudo nmcli device set "$wl" managed no 2>/dev/null; }
        sudo systemctl daemon-reload
        sudo systemctl enable kj6ttn-kit-wifi-addr kj6ttn-kit-wifi kj6ttn-kit-dhcp kj6ttn-kit-firewall >/dev/null 2>&1
        sudo systemctl restart kj6ttn-kit-wifi-addr 2>>"$SETUP_LOG"
    fi
    python3 "$APP/setup/kit_network.py" env "${args[@]}" | while IFS='=' read -r k v; do set_env "$k" "$v"; done
    set_env WIFI_COUNTRY "$country"; set_env AP_TYPE other; set_env KIT_CONTROLLER_URL ""
    # the name service lives in the kit's file; a station that isn't a kit gets just that one (docker-compose.wifi.yml)
    if ! compose_has docker-compose.kit.yml && ! compose_has docker-compose.wifi.yml; then
        local cf; cf="$(get_env COMPOSE_FILE)"; set_env COMPOSE_FILE "${cf:-docker-compose.yml}:docker-compose.wifi.yml"
    fi
    case ",$(get_env COMPOSE_PROFILES)," in *,kitnet,*) ;; *) local cp; cp="$(get_env COMPOSE_PROFILES)"; set_env COMPOSE_PROFILES "${cp:+$cp,}kitnet";; esac
    if [ -z "${SETUP_NO_SUDO:-}" ]; then
        start_wifi_programs
        sudo systemctl restart kj6ttn-kit-firewall kj6ttn-kit-dhcp >/dev/null 2>&1
        busy "Switching the Wi-Fi on (it waits for the welcome pop-up)" 20 sudo systemctl restart kj6ttn-kit-wifi
        local svc bad=
        for svc in kj6ttn-kit-wifi-addr kj6ttn-kit-wifi kj6ttn-kit-dhcp kj6ttn-kit-firewall; do
            systemctl is-active -q "$svc" || { bad=1; note "NOT RUNNING: $svc"; journalctl -u "$svc" -n 3 --no-pager 2>/dev/null | sed 's/^/        /'; }
        done
        ip -br addr show "$wl" 2>/dev/null | grep -q '192\.168\.212\.1/' || { bad=1; note "The Wi-Fi ($wl) has no 192.168.212.1 yet."; }
        [ "$(docker inspect -f '{{.State.Running}}' kit-dns 2>/dev/null)" = true ] || bad=1
        if [ -z "$bad" ]; then note "Wi-Fi \"$ssid\" is on: join it with a phone; the welcome page should pop up."
        else note "Something did not start (above). See: systemctl status 'kj6ttn-kit-*'  and docs/ap/6-builtin.md"; fi
    fi
    note "Setting it up and checking it: docs/ap/6-builtin.md"
    rm -rf "$stage"
}
q_network_wifi_off() {  # turn the Wi-Fi-only mode off again: the Wi-Fi goes back to the system
    local wl; wl="$(get_env KIT_WIFI_IF)"
    if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would turn the phones' Wi-Fi off)"; else
        sudo systemctl disable --now kj6ttn-kit-wifi kj6ttn-kit-wifi-addr kj6ttn-kit-dhcp >/dev/null 2>&1
        sudo systemctl restart kj6ttn-kit-firewall >/dev/null 2>&1; sudo systemctl disable kj6ttn-kit-firewall >/dev/null 2>&1
        [ -n "$wl" ] && sudo ip addr flush dev "$wl" 2>/dev/null
        if [ -e /etc/NetworkManager/conf.d/60-kj6ttn-wifi.conf ]; then
            sudo mv /etc/NetworkManager/conf.d/60-kj6ttn-wifi.conf "/etc/NetworkManager/conf.d/60-kj6ttn-wifi.conf.off-$(date +%Y%m%d%H%M)"
            sudo systemctl reload NetworkManager 2>/dev/null; [ -n "$wl" ] && sudo nmcli device set "$wl" managed yes 2>/dev/null
        fi
    fi
    set_env KIT_NETWORK ""; set_env KIT_WIFI_IF ""; set_env KIT_WIFI_NAME ""
    note "The phones' Wi-Fi is off; the Wi-Fi is the system's again. (The settings files are kept, for next time.)"
}

# --- Question: the kit's own network on LAN 2 (2026-10-21) ---------------------------------------
# pick_lans <default-route device> <wired port>...: print "LAN1 LAN2" ("-" for no LAN 2).  LAN 1 is the wired port
# with the internet (default route); with none (no cable, or only Wi-Fi internet) the first wired port.  LAN 2 is
# the first other wired port, never the same as LAN 1.  SETUP_LAN1 / SETUP_LAN2 override either (23 Dec 2026).
pick_lans() {
    local def="$1"; shift; local l1="" l2="" p
    case "$def" in en*|eth*) for p in "$@"; do [ "$p" = "$def" ] && l1="$def"; done;; esac
    [ -n "$l1" ] || l1="${1:-enp1s0}"
    l1="${SETUP_LAN1:-$l1}"
    l2="${SETUP_LAN2:-}"
    if [ -z "$l2" ]; then for p in "$@"; do [ "$p" != "$l1" ] && { l2="$p"; break; }; done; fi
    echo "$l1 ${l2:--}"
}

# kit_port_missing <port>...: print the first port (of those this kit used before) that the computer doesn't see now.
# 24 Dec 2026 (Trailer): an Intel port dropped off the computer; the network stage must not go on without it.
kit_port_missing() {
    local p; for p in "$@"; do
        [ -z "$p" ] || [ "$p" = none ] || [ -e "${SETUP_SYSNET:-/sys/class/net}/$p" ] || { echo "$p"; return 0; }
    done
}

q_network() {
    say "Network (the kit's own network, or Wi-Fi for phones)"
    # 31 Oct 2026 (multiplatform review): Ubuntu inside Windows can't be the network (Windows owns the network card).
    if grep -qi microsoft /proc/sys/kernel/osrelease 2>/dev/null; then
        note "Inside Windows: Windows keeps the network, so this server can't hand out addresses. Skipped."; return 0; fi
    # 22 Nov 2026: Wi-Fi for phones with the cable left on the router, on any station and on Debian / Raspberry Pi OS too.
    local wl0 mode mdef full_ok=yes kitq; wl0="$(find_wifi)"
    { [ "$(os_kind)" != ubuntu ] || { [ -z "${SETUP_NO_SUDO:-}" ] && ! command -v netplan >/dev/null 2>&1; }; } && full_ok=no
    [ "$(get_env KIT)" = yes ] || full_ok=no
    if [ -n "$wl0" ]; then
        case "$(get_env KIT_NETWORK)" in wifi) mdef=1;; yes) mdef=2;;
            *) if [ "$(cable_internet)" = yes ] || [ "$full_ok" = no ]; then mdef=1; else mdef=2; fi;; esac
        note "This computer has its own Wi-Fi ($wl0). How should it be used?"
        note "  1  Wi-Fi for phones; the network cable stays on your router (home, EOC or club network: internet,"
        note "     updates and check-ins keep working). Open Wi-Fi with the welcome pop-up, about 8 phones at once."
        if [ "$full_ok" = yes ]; then
        note "  2  This computer is the whole network: no router; laptops and an access point plug into its port."
        else
        note "  2  (This computer as the whole network: only on a kit with Ubuntu 26.04; not here.)"
        fi
        note "  3  Neither: leave the network as it is$( [ "$(get_env KIT_NETWORK)" = wifi ] && echo " (turns the phones' Wi-Fi off)")."
        mode="$(ask_text network_mode "   1, 2 or 3" "$mdef")"
        case "$mode" in
            1) q_network_wifi_only "$wl0"; return 0;;
            2) [ "$full_ok" = yes ] || { note "Not available here. Nothing changed."; return 0; };;
            *) if [ "$(get_env KIT_NETWORK)" = wifi ]; then q_network_wifi_off; else note "Nothing changed."; fi; return 0;;
        esac
    fi
    if [ "$(get_env KIT)" != yes ]; then note "Only for a portable kit (stage 'start' answers that). Skipped."; return 0; fi
    # 11 Nov 2026: the kit network is written for Ubuntu's netplan.  Debian and Raspberry Pi OS set up their network
    # another way, so it isn't offered there yet: plug the computer into a router or switch that hands out addresses.
    if [ "$(os_kind)" != ubuntu ] || { [ -z "${SETUP_NO_SUDO:-}" ] && ! command -v netplan >/dev/null 2>&1; }; then
        note "On $(os_field PRETTY_NAME), making this computer the network isn't available yet (it is on Ubuntu 26.04)."
        note "Plug it into a router or switch that hands out addresses. Skipped."; return 0; fi
    local lan1 lan2 n wired=()
    # 24 Dec 2026 (Trailer): a network port can drop off the computer.  Then only one port shows, and this would have
    # rebuilt the kit as a one-port kit (with Enter = yes).  The ports this kit used before must all be there.
    local was_ports gone
    was_ports="$(get_env KIT_LAN1) $(get_env KIT_LAN2)"
    [ -n "${was_ports// /}" ] || was_ports="$(python3 "$APP/setup/kit_network.py" ports /etc/netplan/60-kj6ttn-kit.yaml 2>/dev/null)"
    gone="$(kit_port_missing $was_ports)"
    if [ -n "$gone" ] && [ -z "${SETUP_LAN1:-}${SETUP_LAN2:-}" ]; then
        note "This kit used the ports $was_ports, but $gone isn't there now: the computer doesn't see that port."
        note "Usually it comes back: shut down, unplug the power for 30 seconds, start again, then run this again."
        note "Only if that port was replaced (a new USB network adapter) or has failed for good, answer y below."
        if [ "$(ask_yn ports_changed "Use the ports this computer has now instead? (Enter = no, nothing changes)" no)" != yes ]; then
            note "Nothing was changed."; return 0
        fi
        note "Going on with the ports this computer has now."
    fi
    # 23 Dec 2026 (first offline Trailer build): with no internet cable there is no default route, and LAN 1 and
    # LAN 2 both came out as enp1s0.  pick_lans never gives the same port twice and only counts wired ports.
    for n in /sys/class/net/en* /sys/class/net/eth*; do [ -e "$n" ] && wired+=("${n##*/}"); done
    read -r lan1 lan2 < <(pick_lans "$(ip -o route show default 2>/dev/null | awk '{print $5; exit}')" "${wired[@]}")
    [ "$lan2" = - ] && lan2=""
    # 30 Oct (Pi rehearsal): with no internet there is no default route, so LAN 1 was guessed (enp1s0, not there) and
    # a Pi's only port was offered as LAN 2.  Count the real ports instead.
    local nports=0 pp; for pp in /sys/class/net/en* /sys/class/net/eth*; do [ -e "$pp" ] && nports=$((nports+1)); done
    local apply_def=no
    if [ -z "${SETUP_LAN2:-}" ] && [ "${nports:-0}" -lt 2 ]; then
        lan2=""
        # 30 Oct 2026 : "the Pi is the network, period."  Its only port becomes the kit's network: it hands
        # out addresses to laptops (straight in or on a plain switch) and to the access point.  No internet port.
        # 31 Oct 2026 (multiplatform): the same for a laptop or small PC with one network port (or a USB one).
        if [ "${nports:-0}" -eq 1 ]; then
            for n in /sys/class/net/en* /sys/class/net/eth*; do [ -e "$n" ] && lan2="${n##*/}"; done
            lan1=none; apply_def=yes
            if is_pi; then
            note "The Pi is the network: its only port ($lan2) hands out addresses to laptops, a plain switch and the"
            note "access point. Don't plug it into a home router or an EOC network while it runs as the kit."
            else
            note "This computer is the network: its only port ($lan2) hands out addresses to laptops, a plain switch"
            note "and the access point. Don't plug it into a home router or an EOC network while it runs as the kit."
            ip route show default 2>/dev/null | grep -q ' dev wl' && note "(Its Wi-Fi internet is left as it is, for this computer only; the kit's devices get no internet through it.)"
            fi
            # Review 30 Oct: plugged into a router right now, it would become a second address-giver on that network.
            if ip route show default dev "$lan2" 2>/dev/null | grep -q .; then
                apply_def=no
                note "Right now $lan2 is plugged into a router (it has a way to the internet). Unplug it from the router"
                note "first, then answer y (or run 'bash setup/setup.sh network' later)."
            fi
        fi
    fi
    [ -n "$lan2" ] || { note "Only one network port found: the kit network needs a second one. Skipped."; return 0; }
    if [ "$lan1" = "$lan2" ]; then
        note "LAN 1 and LAN 2 came out as the same port ($lan1). Nothing was changed."
        note "Say which is which: SETUP_LAN1=<internet port> SETUP_LAN2=<kit port> bash setup/setup.sh network"
        note "('ip -br link' lists the ports; the one that says UP has a cable in it.)"; return 0
    fi
    if [ "$lan1" != none ] && ! ip -o route show default 2>/dev/null | grep -q " dev $lan1 "; then
        note "No internet cable found right now. LAN 1 = $lan1 (put the internet cable here when there is one);"
        note "LAN 2 = $lan2 (the kit's switch or access point)."
    fi
    # 24 Dec 2026: LAN 1 holding one of the kit's own numbers means it is on the QTH's network or another kit's switch.
    local clash1; clash1="$(ip -4 -o addr show "$lan1" 2>/dev/null | awk '{print $4}' | python3 -c '
import ipaddress, sys
own = [ipaddress.ip_network(n) for n in ("192.168.208.0/24", "192.168.210.0/24", "192.168.212.0/22", "192.168.216.0/22", "192.168.223.0/24")]
for a in sys.stdin.read().split():
    if any(ipaddress.ip_interface(a).ip in n for n in own):
        print(a); break' 2>/dev/null)"
    if [ -n "$clash1" ] && [ "$lan1" != none ]; then
        note "LAN 1 ($lan1) has the address $clash1: that is one of the kit's own numbers. LAN 1 is plugged into the"
        note "QTH's network or another kit's switch. Plug LAN 1 into your internet instead (a home router, Starlink, an"
        note "EOC network; a QTH Switch-network port is fine), or leave it empty, then run this again."
        apply_def=no
    fi
    hw_summary
    # 21 Nov 2026 (being tested): this computer's own Wi-Fi as the open info network, for a small shelter with no
    # access point.  Same addresses, names, welcome pop-up and firewall as the access point's info network.
    local wifi="" wifi_args=() wl ssid country
    wl="${SETUP_WIFI_IF:-}"
    if [ -z "$wl" ]; then for n in /sys/class/net/wl*; do { [ -d "$n/wireless" ] || [ -d "$n/phy80211" ]; } && { wl="${n##*/}"; break; }; done; fi
    if [ -n "$wl" ]; then
        local wdef=no; [ -n "$(get_env KIT_WIFI_IF)" ] && wdef=yes
        note "This computer has its own Wi-Fi ($wl). It can be the shelter's Wi-Fi for phones, with no access point:"
        note "an open Wi-Fi with the welcome pop-up, about 8 phones at once (being tested). Bigger shelters: an access point."
        if [ "$(ask_yn wifi_builtin "Use this computer's own Wi-Fi for phones?" "$wdef")" = yes ]; then
            # The Wi-Fi can't be the phones' Wi-Fi and this computer's way to the internet at the same time.
            if ip route show default 2>/dev/null | grep -q " dev $wl"; then
                note "Right now $wl is how this computer reaches the internet. Once it is the phones' Wi-Fi it can't be,"
                note "so this computer has no internet then (fine at a shelter; for updates, plug in a network cable)."
            fi
            local np; np="$(grep -l "^[[:space:]]*$wl:" /etc/netplan/*.yaml 2>/dev/null | grep -v 60-kj6ttn-kit | head -1)"
            if [ -n "$np" ] && grep -q 'wifis:' "$np"; then
                note "STOP: $np sets $wl up to join a Wi-Fi (for internet). Take $wl out of that file first"
                note "(or move the file aside), then run 'bash setup/setup.sh network' again. Nothing changed."
                return 0
            fi
            if ! command -v hostapd >/dev/null 2>&1 && [ -z "${SETUP_NO_SUDO:-}" ]; then
                note "The Wi-Fi needs one small program (hostapd). Installing it (needs internet once)..."
                if ! sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q hostapd >>"$SETUP_LOG" 2>&1; then
                    note "Could not install hostapd: no internet? Plug a network cable into your router and run"
                    note "'bash setup/setup.sh network' again (then unplug it if this computer is the network). Nothing changed."
                    return 0
                fi
                sudo systemctl disable --now hostapd >/dev/null 2>&1 || true   # ours runs it (kj6ttn-kit-wifi), not Ubuntu's
            fi
            local cur; cur="$(sed -n 's/^ssid=//p' /etc/kj6ttn/hostapd-wifi.conf 2>/dev/null)"   # 26 Dec 2026: a name already set is kept
            ssid="$(ask_text wifi_name "   Wi-Fi name (up to 32 characters)" "${SETUP_WIFI_NAME:-${cur:-Shelter Info (no internet)}}")"
            while ! python3 -c 'import sys; s=sys.argv[1]; sys.exit(0 if 0 < len(s.encode()) <= 32 else 1)' "$ssid"; do
                note "That name is $(printf '%s' "$ssid" | wc -c) characters; the most is 32."
                ssid="$(ask_text wifi_name_again "   Wi-Fi name (up to 32 characters)" "Shelter Info (no internet)")"
            done
            country="${SETUP_WIFI_COUNTRY:-$(get_env WIFI_COUNTRY)}"; country="${country:-US}"
            wifi="$wl"; wifi_args=(--wifi "$wl" --ssid "$ssid" --country "$country")
            systemctl is-active -q NetworkManager 2>/dev/null && wifi_args+=(--nm)
            set_env WIFI_COUNTRY "$country"
            # the Wi-Fi monitor counts phones from this computer's own address list ("other": no controller to read)
            set_env AP_TYPE other
        fi
    fi
    [ "$lan1" = none ] || note "LAN 1 ($lan1): your internet, when there is any (a home router, Starlink, an EOC network): the internet cable always goes in this port. LAN 2 ($lan2): the kit."
    note "The kit hands out its own addresses and names, so it works with nothing on LAN 1:"
    python3 "$APP/setup/kit_network.py" show --lan1 "$lan1" --lan2 "$lan2" "${wifi_args[@]}" | sed 's/^/     /'
    if [ -n "$wifi" ]; then note "Phones join the Wi-Fi \"$ssid\" (open, no password) and get the welcome page."
    else note "Wi-Fi names go on VLANs 10/20/30 (set in the access point; see docs/KIT-NETWORK.md)."; fi
    local stage; stage="$(mktemp -d)"
    # 22 Nov 2026: the pop-up API hint only with a certificate phones trust (see kit_network.py, plan)
    [ "$(cert_trusted)" = yes ] && wifi_args+=(--captive-api)
    python3 "$APP/setup/kit_network.py" write "$stage" --lan1 "$lan1" --lan2 "$lan2" --host "$(hostname)" "${wifi_args[@]}" >/dev/null
    # 6 Nov 2026 (first Pi test): one plain line; the full list goes to this run's log
    note "It installs $(cd "$stage" && find . -type f | wc -l) small settings files (listed in this run's log; to look first: $stage)."
    { echo "Files the kit network would install:"; (cd "$stage" && find . -type f | sed 's#^\./#      /#'); } >> "$SETUP_LOG" 2>/dev/null
    local a
    # 31 Oct 2026 : plain words.
    note "Laptops and the access point plugged into $( [ "$lan1" = none ] && echo "its port" || echo "LAN 2") get their addresses from this server."
    note "(Ubuntu's network settings change; the old ones are kept beside them.)"
    if [ "$lan1" = none ]; then a="$(ask_yn network_apply "Make this the network now?" "$apply_def")"
    else a="$(ask_yn network_apply "Make this the network now? (your LAN 1 connection stays)" "$apply_def")"; fi
    [ "$a" = yes ] || { note "Nothing changed. Run 'bash setup/setup.sh network' when ready."; return 0; }
    if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would install them)"; else
        command -v dnsmasq >/dev/null || sudo apt-get install -y -q dnsmasq-base >/dev/null || { note "Could not install dnsmasq (needs internet or a mirror). Nothing changed."; return 0; }
        # 24 Dec 2026: Ubuntu's installer may name a port in its own file under another name (an offline install names
        # LAN 1 by its hardware address).  Two names for one port would leave it to chance which one wins.  Checked
        # before anything is written: a file with other settings in it stops here with nothing changed; files with
        # only wired ports in them are moved aside (kept beside), since the kit's file covers both ports.
        local path key only clash_files=() stop_file=""
        while IFS=$'\t' read -r path key only; do
            [ -n "$path" ] || continue
            if [ "$only" = yes ]; then clash_files+=("$path|$key"); else stop_file="$path ($key)"; fi
        done < <(sudo python3 "$APP/setup/kit_network.py" conflicts --lan1 "$lan1" --lan2 "$lan2" \
                 $(ls /etc/netplan/*.yaml 2>/dev/null | grep -v 60-kj6ttn-kit) 2>/dev/null)
        if [ -n "$stop_file" ]; then
            note "STOP: $stop_file also names one of these ports, with other settings in it. Nothing was changed."
            note "Move that part out of it (keep a copy), then run 'bash setup/setup.sh network' again."
            rm -rf "$stage"; return 0
        fi
        local cfk
        for cfk in "${clash_files[@]}"; do
            sudo mv "${cfk%%|*}" "${cfk%%|*}.before-kit-$(date +%Y%m%d%H%M)" &&
                note "$(basename "${cfk%%|*}") named a port another way (${cfk#*|}); moved aside (kept beside it): the kit's file covers both ports."
        done
        local f
        for f in $(cd "$stage" && find . -type f | sed 's#^\./##'); do
            [ -e "/$f" ] && sudo cp -p "/$f" "/$f.before-kit-$(date +%Y%m%d%H%M)"
            sudo install -D -m "$(stat -c %a "$stage/$f")" "$stage/$f" "/$f"
        done
        local kitsvcs=(kj6ttn-kit-firewall kj6ttn-kit-dhcp kj6ttn-kit-dns)
        if [ -n "$wifi" ]; then
            kitsvcs=(kj6ttn-kit-wifi-addr kj6ttn-kit-wifi "${kitsvcs[@]}")
            # 21 Nov 2026: netplan apply leaves an old VLAN behind; the access point's info network (kit-info) has
            # the same address as the Wi-Fi now, so take it away.
            ip link show kit-info >/dev/null 2>&1 && sudo ip link delete kit-info 2>>"$SETUP_LOG"
        elif [ -e /etc/systemd/network/60-kj6ttn-wifi.network ]; then
            # the Wi-Fi was the info network before; now an access point is: turn the Wi-Fi's part off
            sudo systemctl disable --now kj6ttn-kit-wifi >/dev/null 2>&1
            sudo mv /etc/systemd/network/60-kj6ttn-wifi.network "/etc/systemd/network/60-kj6ttn-wifi.network.off-$(date +%Y%m%d%H%M)"
            sudo networkctl reload 2>/dev/null
            note "This computer's own Wi-Fi is no longer the phones' Wi-Fi."
        fi
        # 23 Dec 2026 (Trailer): the screen sat blank for minutes here with no word; say what is happening first
        note "Applying the network settings now. The screen can stay still for up to 2 minutes: don't press any keys"
        note "(a stray Enter answers the next question). If the window drops, wait a minute, sign in again and run"
        note "'bash setup/setup.sh network' again: it's safe to run twice."
        sudo netplan apply 2>>"$SETUP_LOG" && sudo systemctl daemon-reload &&     # its "connection refused" lines are normal: log only
            sudo systemctl enable "${kitsvcs[@]}" >/dev/null 2>&1
        [ -n "$wifi" ] && sudo networkctl reload 2>>"$SETUP_LOG"
        # the Wi-Fi waits for the welcome pop-up (started further down): don't hold setup up for it
        local s; for s in "${kitsvcs[@]}"; do
            if [ "$s" = kj6ttn-kit-wifi ]; then sudo systemctl restart --no-block "$s" >/dev/null 2>&1
            else sudo systemctl restart "$s" >/dev/null 2>&1; fi
        done
        busy_wait "Letting the kit's services settle" "$( [ -n "$wifi" ] && echo 10 || echo 5)"
        # "enable --now" says yes even when a service stops a second later: ask each one (gobox, 2026-10-21)
        local svc bad=
        for svc in "${kitsvcs[@]}"; do
            [ "$svc" = kj6ttn-kit-wifi ] && continue     # comes on once the welcome pop-up runs (checked below)
            systemctl is-active -q "$svc" || { bad=1; note "NOT RUNNING: $svc"; journalctl -u "$svc" -n 3 --no-pager 2>/dev/null | sed 's/^/        /'; }
        done
        ip -br addr show "$lan2" 2>/dev/null | grep -q '192\.168\.223\.1' || { bad=1; note "LAN 2 ($lan2) has no 192.168.223.1 yet."; }
        if [ -n "$wifi" ]; then
            ip -br addr show "$wifi" 2>/dev/null | grep -q '192\.168\.212\.1/' || { bad=1; note "The Wi-Fi ($wifi) has no 192.168.212.1 yet."; }
            [ -z "$bad" ] && note "Wi-Fi \"$ssid\": comes on once the welcome pop-up runs (a minute); then join it with a phone."
        fi
        if [ -z "$bad" ]; then note "Kit network on: $(ip -br a | awk '/kit-|'"$lan2"'/{print $1" "$3}' | tr '\n' ' ')"
        else note "Something did not start (above). See: systemctl status 'kj6ttn-kit-*'"; fi
    fi
    python3 "$APP/setup/kit_network.py" env --lan1 "$lan1" --lan2 "$lan2" "${wifi_args[@]}" | while IFS='=' read -r k v; do set_env "$k" "$v"; done
    # Which access point: one short page per type in docs/ap (2026-10-21).  A new make = a new page.
    local profiles=kitnet u=no aps=() f i=0 pick ap cur_ap; cur_ap="$(get_env AP_TYPE)"
    if [ -n "$wifi" ]; then   # 21 Nov 2026: this computer's own Wi-Fi; no access point, no controller
        set_env KIT_CONTROLLER_URL ""; set_env COMPOSE_PROFILES "$profiles"; start_kit_nginx
        start_wifi_programs
        note "Setting it up and checking it: docs/ap/6-builtin.md"
        rm -rf "$stage"; return 0
    fi
    for f in "$APP"/docs/ap/*.md; do [ "$(basename "$f")" = 6-builtin.md ] || aps+=("$f"); done
    note "Which Wi-Fi access point will the kit use?"
    for f in "${aps[@]}"; do
        i=$((i+1)); note "  $i  $(sed -n 's/^name: //p' "$f")"
        [ "$(basename "$f" .md | cut -d- -f2-)" = "$cur_ap" ] && pick="$i"
    done
    # 25 Dec 2026: what can't work, said before the choice (docs/ap/3-other-vlan.md has the list and why)
    note "Not for a kit with no internet: eero, Google/Nest, TP-Link Deco, Aruba Instant On, Meraki, EnGenius Cloud."
    note "Never plug a 24 V device (some older or outdoor access points and antennas) into the kit's PoE switch."
    pick="$(ask_text ap_type "   Number" "${pick:-1}")"
    case "$pick" in ''|*[!0-9]*) pick=1;; esac
    [ "$pick" -ge 1 ] && [ "$pick" -le ${#aps[@]} ] || pick=1
    ap="$(basename "${aps[$((pick-1))]}" .md | cut -d- -f2-)"
    set_env AP_TYPE "$ap"
    # where the Wi-Fi monitor reads the access points (2026-10-22): the kit's own controller, if any
    case "$ap" in
        unifi) set_env KIT_CONTROLLER_URL https://192.168.223.1:8443;;
        omada) set_env KIT_CONTROLLER_URL https://192.168.223.1:8043;;
        *)     set_env KIT_CONTROLLER_URL "";;
    esac
    note "Setting it up: docs/ap/$(basename "${aps[$((pick-1))]}")"
    # 30 Oct 2026: a USB-only kit runs no controller (docker-compose.usbonly.yml); set the access point up with its own
    # app, or adopt it once on the QTH's or the gobox's controller.
    [ "$(get_env KIT_KIND)" = usb ] && { case "$ap" in unifi|omada) ap="usb-$ap"
                                             note "USB stick only: no controller runs on this kit; set the access point up with its own app.";; esac
                                         set_env KIT_CONTROLLER_URL ""; }
    case "$ap" in
        unifi) u="$(ask_yn unifi "Run the UniFi controller here for the kit's UniFi access point?" yes)";;
        omada) if [ "$(ask_yn omada "Run the Omada controller here (not yet tried on hardware)?" yes)" = yes ]; then
                   profiles=kitnet,omada; mkdir -p "$APP/data/omada6/data" "$APP/data/omada6/logs"
                   # its database needs AVX (Intel, AMD) or armv8.2 (a Pi 5; not a Pi 4)
                   grep -qwE 'avx|asimdhp' /proc/cpuinfo 2>/dev/null ||
                       note "WARNING: this computer's processor is too old for the Omada controller. Set the access point up in its own web page instead (docs/ap/2-omada.md)."
                   note "Omada controller: https://192.168.223.1:8043 from a laptop on the kit switch, once started (2-5 minutes)."
               fi;;
        none)  note "No Wi-Fi: laptops plug into $( [ "$lan1" = none ] && echo "its one port" || echo "LAN 2"), or a plain switch on it.";;
        basic) note "One Wi-Fi name can serve one kind of user. Which one is set by the switch port it is plugged into:"
               note "  1  Operators only, with a password: any ordinary port on the kit switch (the devices network)."
               note "  2  The public: a managed switch port set to VLAN 20 only (untagged). Not tried on a kit yet."
               note "Never let the public use it on an ordinary port: they could reach the whole server."
               if [ "$(ask_text ap_basic "   Number" "$( [ "$(get_env AP_BASIC_USE)" = public ] && echo 2 || echo 1)")" = 2 ]; then
                   set_env AP_BASIC_USE public
                   note "Set the access point's switch port to: untagged VLAN 20 (PVID 20), no other VLANs."
                   note "In the access point: one open name, access point (bridge) mode, its own DHCP off, a strong admin password."
               else
                   set_env AP_BASIC_USE operators
                   note "In the access point: a WPA2/WPA3 password, access point (bridge) mode, its own DHCP off."
               fi
               note "Steps and checks: docs/ap/4-basic.md.";;
        *)     note "No controller needed: set the 3 Wi-Fi names and VLANs in the access point's own app.";;
    esac
    if [ "$u" = yes ]; then
        profiles=kitnet,unifi
        [ -n "$(get_env UNIFI_DB_PASS)" ] || set_env UNIFI_DB_PASS "$(python3 -c 'import secrets;print(secrets.token_hex(16))')"
        [ -n "$(get_env UNIFI_DB_ROOT_PASS)" ] || set_env UNIFI_DB_ROOT_PASS "$(python3 -c 'import secrets;print(secrets.token_hex(16))')"
        mkdir -p "$APP/data/unifi/db" "$APP/data/unifi/config"
        note "UniFi controller: https://192.168.223.1:8443 (from the ops or devices network) once it has started."
        note "Its admin account is made on that first visit (skip the cloud sign-in). See Guide A5."
        note "(first start takes 2-3 minutes). Then follow docs/KIT-NETWORK.md to adopt the access point."
    fi
    set_env COMPOSE_PROFILES "$profiles"
    start_kit_nginx
    if [ -z "${SETUP_NO_SUDO:-}" ] && docker info >/dev/null 2>&1; then
        image_from_forms kit_dns; image_from_forms captive     # 22 Nov 2026: no internet needed for these two
        local svcs=(kit_dns captive netwatch) what="the kit's name service" est=30
        [ "$u" = yes ] && { svcs+=(unifi-db unifi); what="$what and the UniFi controller"; est=120; }
        [ "$profiles" = kitnet,omada ] && { svcs+=(omada); what="$what and the Omada controller"; est=180; }
        busy "Starting $what" "$est" docker compose up -d "${svcs[@]}"
        docker exec nginx nginx -s reload >/dev/null 2>&1
        if [ "$u" = yes ] && [ "$(docker inspect -f '{{.State.Running}}' unifi 2>/dev/null)" != true ]; then
            note "The UniFi controller did not start: $(docker inspect -f '{{.State.Error}}' unifi 2>/dev/null | cut -c1-140)"
            note "(Usually LAN 2 has no 192.168.223.1. Then: docker compose up -d unifi)"
        fi
    fi
    rm -rf "$stage"
}

# --- Run -----------------------------------------------------------------------------------------
# Order matters: system first (updates may need a restart), then the data drive, then Docker (needs a
# fresh sign-in), then content and the station questions. A restart or sign-in break leaves a note in your
# home folder; the next time you sign in, setup carries on with what is left.
repo_version() {  # which version of the server files this is
    if [ -d "$APP/.git" ] && command -v git >/dev/null; then git -C "$APP" log -1 --format='%h %cs %s' 2>/dev/null | cut -c1-80
    else local v; v="$(ls -t "$HOME"/*/VERSION 2>/dev/null | head -1)"; [ -n "$v" ] && echo "$(cat "$v") (from $(basename "$(dirname "$v")"))" || echo unknown; fi
}

hw_summary() {  # what this computer has, for the log and the report; kept in .env (HW_*) unless "nosave"
    local arch ports ups dongle gps
    arch="$(uname -m)"
    ports="$(for n in /sys/class/net/en* /sys/class/net/eth*; do [ -e "$n" ] && basename "$n"; done | tr '\n' ' ')"
    ups="$(ip -o route show default 2>/dev/null | awk '{print $5; exit}')"
    dongle=no; command -v lsusb >/dev/null && lsusb 2>/dev/null | grep -qiE '0bda:2838|0bda:2832|RTL28' && dongle=yes
    gps=no; local d; for d in /dev/serial/by-id/*; do case "${d,,}" in *u-blox*|*gps*|*gnss*|*prolific*) gps=maybe;; esac; done
    note "Processor: $arch ($(nproc) cores), memory $(awk '/MemTotal/{printf "%.0f GB", $2/1048576}' /proc/meminfo)"
    note "Network ports: ${ports:-none}  (internet now through: ${ups:-none})"
    note "Radio dongle for NOAA (RTL-SDR): $dongle   GPS receiver: $gps"
    [ "${1:-}" = nosave ] || { set_env HW_ARCH "$arch"; set_env HW_SDR "$dongle"; set_env HW_GPS "$gps"; }
}

q_report() {  # one file to send to a helper: logs, health, versions, hardware; no passwords, codes or messages
    say "Report for a helper"
    local out; out="$LOG_DIR/report-$(hostname)-$(date +%Y%m%d-%H%M).txt"
    {
        echo "KJ6TTN server report - $(hostname) - $(date '+%Y-%m-%d %H:%M %Z')"
        echo "Server files: $(repo_version)"
        echo "Ubuntu: $(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-?}"), kernel $(uname -r), up since $(uptime -s 2>/dev/null)"
        echo "Docker: $(docker --version 2>/dev/null | cut -d, -f1), Compose $(docker compose version --short 2>/dev/null)"
        echo; echo "== Hardware"; hw_summary nosave 2>&1 | sed 's/^ *//'
        lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINT 2>/dev/null
        echo; echo "== Settings (names only, never the values)"
        for f in .env winlink_forms/.env; do [ -f "$APP/$f" ] && echo "$f: $(cut -d= -f1 "$APP/$f" | grep -v '^#' | tr '\n' ' ')"; done
        echo "Answers that are safe to show: $(grep -E '^(KIT|KIT_NETWORK|COMPOSE_PROFILES|WEATHER_STATION|WEATHER_TYPE|AP_TYPE|INTERNET_UNMETERED|STATION_TIMEZONE|FIND_BY_NAME|HW_[A-Z]*)=' "$APP/.env" 2>/dev/null | tr '\n' ' ')"
        echo; echo "== Health check"; (cd "$APP" && bash setup/health-check.sh 2>&1)
        echo; echo "== Containers"; (cd "$APP" && docker compose ps -a --format '{{.Service}}  {{.State}}  {{.Status}}' 2>&1)
        for c in $(cd "$APP" && docker compose ps -a --format '{{.Service}} {{.State}}' 2>/dev/null | awk '$2!="running"{print $1}'); do
            echo "-- last lines of $c"; (cd "$APP" && docker compose logs "$c" --tail 20 2>&1)
        done
        echo; echo "== Kit and helper services"
        for u in kj6ttn-kit-firewall kj6ttn-kit-dhcp kj6ttn-kit-dns chrony kj6ttn-timewatch.timer kj6ttn-usb-eject.path; do
            systemctl list-unit-files "$u*" >/dev/null 2>&1 && echo "$u: $(systemctl is-active "$u" 2>/dev/null)"
        done
        ip -br addr 2>/dev/null
        echo; echo "== Setup logs (newest 5)"
        for f in $(ls -t "$LOG_DIR"/setup-*.log 2>/dev/null | head -5); do echo "-------- $(basename "$f")"; cat "$f"; done
    } 2>&1 | sed -E \
        -e 's/(pbkdf2:[^ '"'"'"]*|scrypt:[^ '"'"'"]*|\$2[aby]\$[^ '"'"'"]*)/(hash removed)/g' \
        -e 's/[0-9a-fA-F]{32,}/(key removed)/g' \
        -e 's/\b[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}\b/(code removed)/g' \
        -e 's/((password|passwd|secret|token|api_key)[^=:]{0,20}[=:]).*/\1 (removed)/I' > "$out"
    chmod 600 "$out"
    note "Saved: $out  ($(du -h "$out" | cut -f1))"
    note "Read it first if you like (less $out). It has no passwords, codes or messages."
    note "Send it to the project team by email or a USB stick (WinSCP can copy it to your computer)."
}

fix_owners() {  # 1 Dec 2026: the project's own files and folders back to this user, so Install now can update them
    # The QTH's first build left some code folders owned by root; the first update that added a file there
    # stopped ("Permission denied").  Only what the installed release list names (and the folders above it) is
    # changed, one by one, never data, settings, old backups or the UniFi database.  Quiet when all is well.
    local list n
    list="$(python3 "$APP/setup/update_files.py" owners "$UNIT_APP" 2>>"$SETUP_LOG")" || { note "Could not check who owns the server's files (see the log)."; return 1; }
    [ -n "$list" ] || { log "   owners: every project file is $(id -un)'s"; return 0; }
    n="$(printf '%s\n' "$list" | grep -c .)"
    note "$n of the server's own files or folders belong to another account; Install now can't update them."
    printf '%s\n' "$list" | sed 's/^/      /' | head -10
    [ "$n" -gt 10 ] && note "      ... and $((n - 10)) more (all in the log)"
    printf '%s\n' "$list" | sed 's/^/   owners: /' >> "$SETUP_LOG" 2>/dev/null
    if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would give them back to $(id -un))"; return 0; fi
    sudo -v || return 1
    (cd "$UNIT_APP" && printf '%s\n' "$list" | xargs -d '\n' sudo chown -h "$(id -u):$(id -g)" --) &&
        note "OK   Given back to $(id -un): $n (only the server's own files; data and settings left as they are)" ||
        { note "Some could not be changed (see above)."; return 1; }
}

q_owners() {  # 1 Dec 2026: only the owners fix (the Updates card names this when an update can't write)
    say "Who owns the server's files"
    note "Checks that the server's own files belong to $(id -un), so Install now can update them."
    note "Only the server's own program files; data, settings and backups are left as they are."
    fix_owners
}

q_update_helper() {  # 7 Nov 2026: only the update helper (Install now), nothing else on the computer changes
    say "Update helper (Install now on the Manager's Updates card)"
    note "Adds two small files so the Manager can update this server when an admin presses Install now."
    note "Nothing else on this computer changes (the clock, USB and other helpers are left as they are)."
    local data stage f
    data="$(readlink -f "$APP/data")"
    [ -d "$data/forms/submissions" ] || { note "No data folder yet (run the install first). Skipped."; return 1; }
    if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would install kj6ttn-update.path and .service)"; return 0; fi
    stage="$(mktemp -d)"
    for f in "$APP"/host/update/systemd/*; do
        sed "s#@DATA@#$data#g; s#@APP@#$APP#g; s#@USER@#$(id -un)#g; s#@HOME@#$HOME#g" "$f" > "$stage/$(basename "$f")"
    done
    sudo -v || { rm -rf "$stage"; return 1; }
    sudo install -m 644 "$stage"/kj6ttn-update.* /etc/systemd/system/ && rm -rf "$stage"
    fix_owners
    # 8 Nov 2026 (security read H3): owner only.  The Manager writes there as root, so it still can; no other
    # account can, and the helper refuses links there.
    sudo install -d -m 700 -o "$(id -u)" -g "$(id -g)" "$data/forms/submissions/manager/update" "$data/forms/submissions/manager/update/requests"
    echo "installed $(date -u +%Y-%m-%dT%H:%M:%SZ) by setup.sh update-helper" > "$data/forms/submissions/manager/update/helper.txt"
    sudo systemctl daemon-reload && sudo systemctl enable --now kj6ttn-update.path >/dev/null 2>&1
    if systemctl is-active --quiet kj6ttn-update.path; then note "OK   Update helper running: Install now works on the Manager's Updates card"
    else note "The update helper did not start; check with: systemctl status kj6ttn-update.path"; return 1; fi
}

q_host() {  # the pieces that run on Ubuntu itself, outside Docker (2026-10-21; the QTH's were put in by hand)
    # 7 Nov 2026: the owner's wording; yes by default on every server.
    say "Server helpers on Ubuntu itself"
    note "These small helpers let the Manager do things it can't do from inside Docker:"
    note "  - USB sticks open by themselves, with Safely remove, stick names and the green light"
    note "  - Restart and Shut down buttons"
    note "  - Kit clock: keeps good time, even with no internet"
    note "  - Install now: updates from the project hub"
    [ "$(get_env KIT)" = yes ] && note "  - Event day recorder (kits): counts only, off until 'sudo kj6ttn-fairlog start'"
    note ""
    note "What this changes on this computer:"
    note "  - The clock: Ubuntu's basic time program is replaced with chrony, a better one that"
    note "    keeps time on its own when the internet is gone"
    note "  - USB sticks: when you plug in a USB stick, the server opens it by itself, so the Manager"
    note "    can save messages and backups to it. You don't have to type anything. The server never"
    note "    writes to a stick until an admin picks it in the Manager."
    note "  - The system's own log is kept on the drive (at most 200 MB, oldest deleted first), so if the"
    note "    server ever drops off, there is a record of why."
    note "  - A command for a lost Manager password at the server: sudo reset-admin"
    note "  - Make a boot stick (System tab): a helper that writes a signed boot stick image onto a spare USB stick"
    note "  - Upkeep: after an update these helpers bring themselves up to date (checked against the release"
    note "    signature), and the install files for a new server are made by themselves while there is internet"
    note "  - Station link: this station's own address on its internet port, so other stations can reach it with"
    note "    no internet (a cable between the two LAN 1 ports, a switch, or the home network)"
    note "  - About 25 small files are added. Every file it replaces is kept, so it can be put back."
    note ""
    note "It needs your password once."
    note "If you say no, those Manager buttons won't work until you run: bash setup/setup.sh host"
    local data uid gid stage f
    data="$(readlink -f "$UNIT_APP/data")"; uid="$(id -u)"; gid="$(id -g)"
    [ -d "$data/forms/submissions" ] || { note "Run stage 'start' first (no data folder yet). Skipped."; return 0; }
    stage="$(mktemp -d)"
    install -D -m 644 "$APP/host/usb/99-kj6ttn-usb.rules" "$stage/etc/udev/rules.d/99-kj6ttn-usb.rules"
    install -D -m 755 "$APP/host/usb/kj6ttn-usb-mount" "$stage/usr/local/sbin/kj6ttn-usb-mount"
    sed -i "s/uid=1000,gid=1000/uid=$uid,gid=$gid/" "$stage/usr/local/sbin/kj6ttn-usb-mount"
    install -D -m 755 "$APP/host/usb-eject/kj6ttn-usb-eject" "$stage/usr/local/lib/kj6ttn/kj6ttn-usb-eject"
    # 2026-10-27 (usbsticks): which port a stick is in, the stick names (KJ6TTN-1 ...; one kind of stick since 28 Oct), and on a Pi its green light
    install -D -m 755 "$APP/host/usb/kj6ttn-usb-port" "$stage/usr/local/lib/kj6ttn/kj6ttn-usb-port"
    install -D -m 755 "$APP/host/usb-label/kj6ttn-usb-label" "$stage/usr/local/lib/kj6ttn/kj6ttn-usb-label"
    [ -e /sys/class/leds/ACT/brightness ] || [ -e /sys/class/leds/led0/brightness ] &&
        install -D -m 755 "$APP/host/usb-light/kj6ttn-usb-light" "$stage/usr/local/lib/kj6ttn/kj6ttn-usb-light"
    install -D -m 755 "$APP/host/timewatch/timewatch.py" "$stage/usr/local/lib/kj6ttn/timewatch.py"
    # 31 Oct 2026: Restart / Shut down from the Manager's System tab (admins only)
    install -D -m 755 "$APP/host/power/kj6ttn-power" "$stage/usr/local/lib/kj6ttn/kj6ttn-power"
    # 22 Nov 2026: Wi-Fi for phones on or off from the Manager (only does anything on a station with that Wi-Fi)
    install -D -m 755 "$APP/host/wifi-switch/kj6ttn-wifi-switch" "$stage/usr/local/lib/kj6ttn/kj6ttn-wifi-switch"
    # 17 Nov 2026: sudo reset-admin, a new Manager password at the server itself
    install -D -m 755 "$APP/host/reset-admin/reset-admin" "$stage/usr/local/sbin/reset-admin"
    # 17 Nov 2026: Make a boot stick (System tab): the writer, the signature checker and the release keys
    install -D -m 755 "$APP/host/bootstick-writer/kj6ttn-bootstick-writer" "$stage/usr/local/lib/kj6ttn/kj6ttn-bootstick-writer"
    install -D -m 644 "$APP/setup/release_verify.py" "$stage/usr/local/lib/kj6ttn/release_verify.py"
    install -D -m 644 "$APP/winlink_forms/release-keys.pub" "$stage/usr/local/lib/kj6ttn/release-keys.pub"
    # 13 Dec 2026: upkeep - the helpers kept up to date after an update, and the install files made by themselves
    install -D -m 755 "$APP/host/upkeep/kj6ttn-upkeep" "$stage/usr/local/lib/kj6ttn/kj6ttn-upkeep"
    # 14 Dec 2026: station link - this station's own 169.254 address on its internet port (stations reach each other offline)
    install -D -m 755 "$APP/host/stationlink/kj6ttn-stationlink" "$stage/usr/local/lib/kj6ttn/kj6ttn-stationlink"
    # 3 Nov 2026: the time saved to disk every 5 minutes, so an unplugged Pi (no clock battery) doesn't wake at 27 Jul
    install -D -m 755 "$APP/host/clocksave/kj6ttn-clocksave" "$stage/usr/local/lib/kj6ttn/kj6ttn-clocksave"
    install -D -m 644 "$APP/host/chrony/chrony.conf" "$stage/etc/chrony/chrony.conf"
    # 12 Nov 2026: the system's own log kept on the drive (capped at 200 MB), so a drop-out leaves a record
    install -D -m 644 "$APP/host/journal/50-kj6ttn-journal.conf" "$stage/etc/systemd/journald.conf.d/50-kj6ttn-journal.conf"
    # 26 Dec 2026: SATA drives' temperatures on the Manager
    install -D -m 644 "$APP/host/sensors/kj6ttn-drivetemp.conf" "$stage/etc/modules-load.d/kj6ttn-drivetemp.conf"
    local light_units=; [ -f "$stage/usr/local/lib/kj6ttn/kj6ttn-usb-light" ] && light_units="$APP/host/usb-light/systemd/kj6ttn-usb-light.service"
    # 7 Nov 2026: Install now on the Manager's Updates card (setup/hub-update.sh, run as this user)
    for f in "$APP"/host/usb-eject/systemd/* "$APP"/host/usb-label/systemd/* $light_units "$APP"/host/timewatch/systemd/* "$APP"/host/power/systemd/* "$APP"/host/wifi-switch/systemd/* "$APP"/host/clocksave/systemd/* "$APP"/host/update/systemd/* "$APP"/host/bootstick-writer/systemd/* "$APP"/host/upkeep/systemd/* "$APP"/host/stationlink/systemd/*; do
        install -D -m 644 "$f" "$stage/etc/systemd/system/$(basename "$f")"
        # the data folder's real place (a kit's data is a link to the big drive; the units must not go through it)
        sed -i "s#@DATA@#$data#g; s#@APP@#$UNIT_APP#g; s#@USER@#$(id -un)#g; s#@HOME@#$HOME#g" "$stage/etc/systemd/system/$(basename "$f")"
    done
    sed -i "s#^Environment=KJ6TTN_USB_DIR=.*#&\nEnvironment=KJ6TTN_UID=$uid#" "$stage/etc/systemd/system/kj6ttn-usb-eject.service"
    sed -i "s#^Environment=KJ6TTN_USB_DIR=.*#&\nEnvironment=KJ6TTN_UID=$uid#" "$stage/etc/systemd/system/kj6ttn-usb-label.service"
    # the event day recorder (2026-10-22; was only in the fairday package): kits, which have their own DHCP
    if [ "$(get_env KIT)" = yes ]; then
        install -D -m 755 "$APP/host/fairlog/kj6ttn-fairlog" "$stage/usr/local/sbin/kj6ttn-fairlog"
        # 8 Nov 2026 (security read H4): the unit names the folders it may write, so the data folder is filled in
        for f in "$APP"/host/fairlog/systemd/*; do install -D -m 644 "$f" "$stage/etc/systemd/system/$(basename "$f")"
            sed -i "s#@DATA@#$data#g" "$stage/etc/systemd/system/$(basename "$f")"; done
        local l1 l2
        l2="$(ip -o -4 addr show 2>/dev/null | awk '$4 ~ /^192\.168\.223\.1\// {print $2; exit}')"
        l1="$(ip route show default 2>/dev/null | awk '{for(i=1;i<NF;i++) if($i=="dev"){print $(i+1); exit}}')"
        l2="${l2:-${SETUP_LAN2:-enp2s0}}"; l1="${l1:-${SETUP_LAN1:-enp1s0}}"; [ "$l1" = "$l2" ] && l1=enp1s0
        mkdir -p "$stage/etc/kj6ttn"
        printf '# Event day recorder settings (setup.sh host)\nDATA=%s\nLAN1=%s\nLAN2=%s\n' "$data" "$l1" "$l2" \
            > "$stage/etc/kj6ttn/fairlog.conf"
    fi
    log "   It installs $(cd "$stage" && find . -type f | wc -l) small helper files (to look first: $stage)."
    { echo "Files the server helpers would install:"; (cd "$stage" && find . -type f | sort | sed 's#^\./#      /#'); } >> "$SETUP_LOG" 2>/dev/null
    # 7 Nov 2026 (review H2): yes by default on every server (was yes only on USB-stick-only kits).
    local a; a="$(ask_yn host_apply "Install the helpers now?" yes)"
    [ "$a" = yes ] || { note "Nothing changed. Run 'bash setup/setup.sh host' when ready."; rm -rf "$stage"; mac_check; return 0; }
    if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would install them)"; rm -rf "$stage"; mac_check; return 0; fi
    sudo -v || { rm -rf "$stage"; return 1; }
    fix_owners   # 1 Dec 2026: Install now needs the server's own files to be this user's
    if ! dpkg -s chrony >/dev/null 2>&1; then
        busy_sudo "Installing chrony (Ubuntu's time server; removes the basic time client)" 60 \
            sudo DEBIAN_FRONTEND=noninteractive apt-get install -y chrony ||
            note "chrony did not install (no internet?); the kit clock and time watch are left out this time."
    fi
    local stamp; stamp="$(date +%Y%m%d%H%M)"
    for f in $(cd "$stage" && find . -type f | sed 's#^\./##'); do
        case "$f" in etc/chrony/*) dpkg -s chrony >/dev/null 2>&1 || continue;; esac
        [ -e "/$f" ] && ! cmp -s "$stage/$f" "/$f" && sudo cp -p "/$f" "/$f.before-host-$stamp"
        sudo install -D -m "$(stat -c %a "$stage/$f")" "$stage/$f" "/$f"
    done
    sudo udevadm control --reload 2>/dev/null
    sudo modprobe drivetemp 2>/dev/null || true      # now, not only after the next restart
    # 24 Nov 2026 (USB security finding F): USB drives in the Linux ext4 format are no longer opened by themselves.
    # Backup drives already in use in that format are kept working: each one open now (it carries the backup
    # set's tag) goes on a root-owned list the stick opener reads.  Nothing else is added.
    sudo install -d -m 755 /etc/kj6ttn
    [ -f /etc/kj6ttn/usb-ext4-ok ] || printf '# USB drives in a Linux format (ext4) that open by themselves: backup drives only, one UUID a line.\n' |
        sudo tee /etc/kj6ttn/usb-ext4-ok >/dev/null
    sudo chown root:root /etc/kj6ttn/usb-ext4-ok; sudo chmod 644 /etc/kj6ttn/usb-ext4-ok
    local m u t
    for m in /media/kj6ttn-usb/*/; do
        u="$(basename "$m")"; [ -f "$m/KJ6TTN-backup/.auxcomm-backup-drive" ] || continue
        t="$(findmnt -n -o FSTYPE "$m" 2>/dev/null)"
        case "$t" in ext2|ext3|ext4) sudo grep -qx "$u" /etc/kj6ttn/usb-ext4-ok ||
            { echo "$u" | sudo tee -a /etc/kj6ttn/usb-ext4-ok >/dev/null; note "   Backup drive $u ($t) kept opening by itself."; };; esac
    done
    sudo systemctl daemon-reload
    # the saved system log: its folder, then journald picks up the setting (moves today's log onto the drive)
    sudo install -d -m 2755 -g systemd-journal /var/log/journal 2>/dev/null || sudo mkdir -p /var/log/journal
    sudo systemctl restart systemd-journald 2>/dev/null
    # the folders the helpers watch (made only if missing; owners of existing ones are left alone)
    mkdir -p "$data/forms/submissions/manager/usb" "$data/forms/submissions/manager/time/requests" "$data/info/time" 2>/dev/null ||
        sudo mkdir -p "$data/forms/submissions/manager/usb" "$data/forms/submissions/manager/time/requests" "$data/info/time"
    sudo systemctl enable --now kj6ttn-usb-eject.path kj6ttn-usb-label.path >/dev/null 2>&1
    mkdir -p "$data/forms/submissions/manager/power/requests" 2>/dev/null || sudo mkdir -p "$data/forms/submissions/manager/power/requests"
    # 26 Dec 2026: an update asks for its restart here as this user; made by root, it could not (the QTH, 25 Dec)
    [ -O "$data/forms/submissions/manager/power/requests" ] || sudo chown "$(id -u):$(id -g)" "$data/forms/submissions/manager/power/requests"
    echo "installed $(date -u +%Y-%m-%dT%H:%M:%SZ) by setup.sh host; update-safe" | sudo tee "$data/forms/submissions/manager/power/helper.txt" >/dev/null
    sudo systemctl enable --now kj6ttn-power.path kj6ttn-power.timer >/dev/null 2>&1
    mkdir -p "$data/forms/submissions/manager/wifi/requests" 2>/dev/null || sudo mkdir -p "$data/forms/submissions/manager/wifi/requests"
    sudo systemctl enable --now kj6ttn-wifi-switch.path kj6ttn-wifi-switch.timer >/dev/null 2>&1
    # 17 Nov 2026: Make a boot stick; the images it writes are kept in the Recovery Kit (boot-sticks/<version>/)
    mkdir -p "$data/forms/submissions/manager/bootstick/requests" 2>/dev/null || sudo mkdir -p "$data/forms/submissions/manager/bootstick/requests"
    sudo mkdir -p "$data/recovery-kit/boot-sticks" 2>/dev/null
    echo "installed $(date -u +%Y-%m-%dT%H:%M:%SZ) by setup.sh host" | sudo tee "$data/forms/submissions/manager/bootstick/helper.txt" >/dev/null
    sudo systemctl enable --now kj6ttn-bootstick-writer.path >/dev/null 2>&1
    # 13 Dec 2026: upkeep (the Manager asks through its requests folder; root-only working folder of its own)
    mkdir -p "$data/forms/submissions/manager/upkeep/requests" 2>/dev/null || sudo mkdir -p "$data/forms/submissions/manager/upkeep/requests"
    sudo install -d -m 700 /var/lib/kj6ttn/upkeep
    echo "installed $(date -u +%Y-%m-%dT%H:%M:%SZ) by setup.sh host" | sudo tee "$data/forms/submissions/manager/upkeep/helper.txt" >/dev/null
    sudo systemctl enable --now kj6ttn-upkeep.path kj6ttn-upkeep.timer >/dev/null 2>&1
    mkdir -p "$data/forms/submissions/manager/stationlink" 2>/dev/null || sudo mkdir -p "$data/forms/submissions/manager/stationlink"
    sudo systemctl enable --now kj6ttn-stationlink.timer >/dev/null 2>&1
    sudo systemctl start kj6ttn-stationlink.service >/dev/null 2>&1 || true
    # 7 Nov 2026: the update helper runs as this user, so its folders are this user's (the Manager writes as root)
    # 8 Nov 2026 (security read H3): owner only (700); the Manager, as root, can still leave its requests there.
    sudo install -d -m 700 -o "$uid" -g "$gid" "$data/forms/submissions/manager/update" "$data/forms/submissions/manager/update/requests"
    echo "installed $(date -u +%Y-%m-%dT%H:%M:%SZ) by setup.sh host" > "$data/forms/submissions/manager/update/helper.txt"
    sudo systemctl enable --now kj6ttn-update.path >/dev/null 2>&1
    sudo /usr/local/lib/kj6ttn/kj6ttn-clocksave save
    sudo systemctl enable kj6ttn-clockrestore.service >/dev/null 2>&1; sudo systemctl start kj6ttn-clockrestore.service >/dev/null 2>&1
    sudo systemctl enable --now kj6ttn-clocksave.timer >/dev/null 2>&1
    [ -f /etc/systemd/system/kj6ttn-usb-light.service ] && sudo systemctl enable --now kj6ttn-usb-light.service >/dev/null 2>&1
    if [ -f /usr/local/sbin/kj6ttn-fairlog ]; then
        # the Manager's eventlog folder too: the recorder's box only lets it write folders that are already there
        mkdir -p "$data/fairlog/nginx" "$data/info/.fairlog" "$data/forms/submissions/manager/eventlog/reports" 2>/dev/null ||
            sudo mkdir -p "$data/fairlog/nginx" "$data/info/.fairlog" "$data/forms/submissions/manager/eventlog/reports"
        sudo chmod 750 "$data/fairlog"; sudo touch "$data/fairlog/nginx/fair.log"
        sudo systemctl enable --now kj6ttn-fairlog.timer >/dev/null 2>&1
    fi
    if dpkg -s chrony >/dev/null 2>&1; then
        if sudo chronyd -p -f /etc/chrony/chrony.conf >/dev/null 2>&1; then sudo systemctl restart chrony
        else note "The kit clock settings did not parse; Ubuntu's own are back."; sudo cp -p "$(ls -t /etc/chrony/chrony.conf.before-host-* | head -1)" /etc/chrony/chrony.conf; sudo systemctl restart chrony; fi
        sudo systemctl enable --now kj6ttn-timewatch.timer kj6ttn-timewatch.path >/dev/null 2>&1
    fi
    busy_wait "Letting the helpers start" 5
    local bad=
    local units="kj6ttn-usb-eject.path kj6ttn-usb-label.path kj6ttn-power.path kj6ttn-power.timer kj6ttn-wifi-switch.path kj6ttn-wifi-switch.timer kj6ttn-update.path kj6ttn-bootstick-writer.path kj6ttn-upkeep.path kj6ttn-upkeep.timer kj6ttn-stationlink.timer kj6ttn-clocksave.timer chrony kj6ttn-timewatch.timer kj6ttn-timewatch.path"
    [ -f /etc/systemd/system/kj6ttn-usb-light.service ] && units="$units kj6ttn-usb-light.service"
    [ -f /usr/local/sbin/kj6ttn-fairlog ] && units="$units kj6ttn-fairlog.timer"
    for f in $units; do
        if systemctl is-active -q "$f"; then note "OK   $f"; else note "NOT RUNNING: $f"; bad=1; fi
    done
    [ -f /etc/udev/rules.d/99-kj6ttn-usb.rules ] && note "OK   USB drives open by themselves" || { note "NOT INSTALLED: the USB drive rule"; bad=1; }
    [ -z "$bad" ] && note "Done. The kit clock needs a few minutes with internet to agree with its time servers." ||
        note "Something did not start (above). See: systemctl status chrony 'kj6ttn-*'"
    # 22 Nov 2026: the Manager tells when the helpers are older than the program (an update changed one)
    python3 "$APP/setup/helpers_stamp.py" installed "$data/forms/submissions" 2>/dev/null
    python3 "$APP/setup/helpers_stamp.py" wanted "$data/forms/submissions" 2>/dev/null
    rm -rf "$stage"
    mac_check
}

is_mac() {  # 22 Nov 2026: an Intel Mac running Ubuntu (the firmware says Apple); SETUP_DMI lets the tests pretend
    case "$(cat "${SETUP_DMI:-/sys/class/dmi/id}/sys_vendor" 2>/dev/null)" in "Apple Inc."*|"Apple Computer"*) return 0;; esac
    return 1
}

mac_check() {  # 22 Nov 2026 (being tested): a Mac gets its own adjustments, from setup/mac-server.sh
    is_mac || return 0
    say "This computer is a Mac"
    note "A Mac needs a few changes to run as a server (being tested):"
    note "  - a MacBook keeps running with the lid closed and never sleeps"
    note "  - its fans follow the temperature (a small program, mbpfan)"
    note "  - a 2018-2020 Mac with the T2 chip gets the T2 kernel (keyboard, trackpad), from the Recovery Kit"
    note "Undo later: sudo bash $APP/setup/mac-server.sh --undo"
    local a; a="$(ask_yn mac "Make the Mac changes now?" yes)"
    went_back "$a" && return 0
    if [ "$a" = yes ]; then
        if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test: sudo bash setup/mac-server.sh)"
        else sudo bash "$APP/setup/mac-server.sh" 2>&1 | tee -a "$SETUP_LOG"; fi
    else note "Left as it is. Later: sudo bash $APP/setup/mac-server.sh"; fi
}

ALL=(internet timezone station name storage docker content weather start network host)
NEED_REBOOT=; NEED_RELOGIN=
RESUME_FILE="$HOME/.kj6ttn-setup-resume"
HOOK_TAG="# kj6ttn-setup-resume"

leave_note() {  # leave_note <questions still to ask...>: setup carries on at the next sign-in
    # The note stays until setup finishes, so a power cut or a dropped connection in the middle of a
    # stage also carries on at the next sign-in (with the stage that was cut off; every stage is safe
    # to run again).
    printf '%s %s\n' "$APP" "$*" > "$RESUME_FILE"
    if grep -qF "$HOOK_TAG (added" "$HOME/.bashrc" 2>/dev/null; then   # first version: replace it
        sed -i "/$HOOK_TAG (added/,/^fi\$/d" "$HOME/.bashrc"
    fi
    if ! grep -qF "$HOOK_TAG v2" "$HOME/.bashrc" 2>/dev/null; then
        cat >> "$HOME/.bashrc" <<HOOK
$HOOK_TAG v2 (added by setup/setup.sh: after a restart, power cut or sign-out it carries on with the setup; harmless otherwise)
if [ -f "\$HOME/.kj6ttn-setup-resume" ] && [ -t 0 ] && [ -z "\${TMUX:-}" ]; then
    read -r _app _qs < "\$HOME/.kj6ttn-setup-resume"
    echo; echo "== Carrying on with the server setup: \$_qs   (to cancel: rm ~/.kj6ttn-setup-resume)"
    if command -v tmux >/dev/null 2>&1; then
        tmux new-session -A -s setup "cd '\$_app' && SETUP_RESUMED=1 bash setup/setup.sh \$_qs; echo; echo '(See the lines above.) Press Enter to close this window.'; read _"
    else (cd "\$_app" && SETUP_RESUMED=1 bash setup/setup.sh \$_qs); fi
fi
HOOK
    fi
}

restart_and_continue() {  # restart_and_continue <questions still to ask...>
    local rest="$*"
    local r; r="$(ask_yn reboot "The updates need a restart. Restart now and carry on when you sign in again?" yes)"
    [ "$r" = yes ] || { note "OK, carrying on without restarting (restart later with: sudo reboot)."; return 0; }
    if [ -n "$rest" ]; then leave_note "$rest"; else rm -f "$RESUME_FILE"; fi
    note "Restarting. Sign in again in 1-2 minutes (at the screen or with PuTTY)${rest:+ and setup carries on with: $rest}."
    if [ -n "${SETUP_TEST_REBOOT:-}" ]; then echo "(test: would restart now)"; exit 0; fi
    sudo reboot; exit 0
}

relogin_and_continue() {  # relogin_and_continue <questions still to ask...>
    local rest="$*"
    [ -n "$rest" ] && leave_note "$rest"
    say "Paused, not finished: sign out and back in"
    note "(A new permission only takes effect at a fresh sign-in.)"
    note "1. Press Enter if asked (it closes this window).  2. Type exit.  3. Sign in again"
    note "   (from the laptop: Up arrow, Enter, your password; at the Pi: at login:)."
    note "Setup then carries on by itself${rest:+ with: $rest}."
    exit 0
}

power_check() {  # repairs what a power cut can leave half done, before asking anything
    [ -z "${SETUP_NO_SUDO:-}" ] || return 0
    local n=0
    # The real update run is /usr/bin/unattended-upgrade.  Not 'unattended-upgr' by name: that also matches
    # unattended-upgrade-shutdown, which runs all the time (it only waits for shutdown) - it made setup
    # wait 20 minutes for nothing (gobox, 2026-10-21).
    while pgrep -x 'apt|apt-get|dpkg' >/dev/null 2>&1 || pgrep -f '^/usr/bin/python3 /usr/bin/unattended-upgrade( |$)' >/dev/null 2>&1; do
        [ $n -eq 0 ] && note "Ubuntu is installing its own updates first (normal on a new computer). Setup carries on when they finish."
        n=$((n+1)); [ $n -gt 120 ] && { note "Still busy after 20 minutes; carrying on."; break; }
        printf '\r   ... waiting %d:%02d (usually 2 to 10 minutes)' $((n*10/60)) $((n*10%60))
        sleep 10
    done
    [ $n -gt 0 ] && echo
    if [ -n "$(dpkg --audit 2>/dev/null)" ]; then
        say "Finishing updates that were cut off (power cut or closed window)"
        sudo dpkg --configure -a && sudo apt-get -y -f install && note "Repaired." ||
            note "Could not finish them; tell the project team what it printed above."
    fi
}

WANT=("$@"); [ ${#WANT[@]} -gt 0 ] || WANT=("${ALL[@]}")

# 3 Nov 2026 : the "before you install" notice, like an alarm company's: not a guaranteed or life-safety
# system, the user tests it on a schedule they set, provided as is.  Asked once per server (TERMS_ACCEPTED in .env);
# the read-only report and the Pi's quiet update never ask.  Same words: docs/INSTALL-UBUNTU.md, docs/TERMS.md, demo.
# 8 Nov 2026 (owner): a station that already accepted these terms is not shown them again on a later run
# (updatehelper or any one stage); it gets one line instead.  A new terms version (the "Terms version" line at the
# top of docs/TERMS.md) asks again.
terms_version() {
    local v; v="$(sed -n 's/^Terms version \([0-9][0-9.]*[0-9]\).*/\1/p' "$APP/docs/TERMS.md" 2>/dev/null | head -1)"
    echo "${v:-2026.11.2}"
}
terms_check() {
    case " ${WANT[*]} " in *" report "*|*" usbfront "*) return 0;; esac
    [ -n "${_HF_U:-}" ] && return 0     # 13 Dec 2026: the upkeep helper's own refresh; nobody is there to read them
    local tv saved sv sd; tv="$(terms_version)"; saved="$(get_env TERMS_ACCEPTED)"
    if [ -n "$saved" ]; then
        sv="$(printf '%s' "$saved" | sed -n 's/.*(terms \([0-9.]*\)).*/\1/p')"
        if [ "$sv" = "$tv" ]; then
            sd="${saved%%T*}"; sd="${sd%% *}"
            sd="$(date -d "$sd" '+%-d %b %Y' 2>/dev/null || echo "$sd")"
            note "Terms already accepted on $sd."
            return 0
        fi
        say "The terms have changed since they were accepted here (now version $tv)"
        note "Please read them again. The old answer stays in the setup log."
    fi
    say "Before you install: please read"
    # 6 Nov 2026 (first Pi test): in a small window the top of the notice scrolled away unseen.  Now it is shown a
    # screenful at a time when it doesn't fit, with "Press Enter for more".
    local text rows i=0
    text="$(sed -n '/^<!-- terms -->$/,/^<!-- end terms -->$/p' "$APP/docs/TERMS.md" | grep -v '^<!--' |
        sed 's/\*\*//g; s/^- /  - /' | fold -s -w 96 | sed 's/^/   /')"
    rows="$(tput lines 2>/dev/null || echo 0)"; [[ "$rows" =~ ^[0-9]+$ ]] || rows=0
    if [ "$rows" -gt 8 ] && [ "$(printf '%s\n' "$text" | wc -l)" -gt $((rows - 4)) ] && [ -t 1 ] && [ -r /dev/tty ]; then
        note "(A long notice: it is shown a screenful at a time. Making this window bigger shows more at once.)"
        while IFS= read -r line; do
            printf '%s\n' "$line"; i=$((i+1))
            if [ $i -ge $((rows - 4)) ]; then read -r -p "   -- Press Enter for more --" _ </dev/tty; i=0; fi
        done <<< "$text"
    else
        printf '%s\n' "$text"
    fi
    local a; a="$(ask_text terms "Type I AGREE to continue, or press Enter to stop (nothing has been installed)" "")"
    if [ "$(echo "$a" | tr 'a-z' 'A-Z' | tr -s ' ' | sed 's/^ *//; s/ *$//')" != "I AGREE" ]; then
        note "Stopped. Nothing was installed or changed. Run setup again when you are ready."; exit 1
    fi
    set_env TERMS_ACCEPTED "$(date -u +%Y-%m-%dT%H:%MZ) by $(id -un) on $(hostname) (terms $tv)"
    note "Thank you. Your answer is saved with this server's settings."
}
terms_check
[ -n "${SETUP_NO_SUDO:-}" ] || note "If it asks for a password, type the one you sign in to this computer with. Your typing may show as stars, or not at all: both are normal, the keyboard is working."
log "setup.sh ${WANT[*]} on $(hostname) as $(id -un); server files: $(repo_version)"
power_check
# Sections B can go back to (they ask questions; the others only do work: updates, drive, Docker).
BACKABLE=" timezone station name content weather start network host "
STATE_FILE="$BACK_FILE.state"
run_stage() {  # run_stage <q_function>: in a subshell, so B can stop it; hands its flags back afterwards
    rm -f "$BACK_FILE" "$ASKED_FILE"
    ( STAGE_PID=$BASHPID; trap 'exit 97' TERM
      "$1"; rc=$?
      printf 'NEED_REBOOT=%q\nNEED_RELOGIN=%q\nSTARTED=%q\nIMAGES_LOCAL=%q\n' "${NEED_REBOOT:-}" "${NEED_RELOGIN:-}" "${STARTED:-}" "${IMAGES_LOCAL:-}" > "$STATE_FILE"
      exit $rc )
    local rc=$?
    [ -f "$STATE_FILE" ] && . "$STATE_FILE" && rm -f "$STATE_FILE"
    return $rc
}
i=0
while [ "$i" -lt "${#WANT[@]}" ]; do
    q="${WANT[$i]}"
    # several stages: keep a note of where we are, so a power cut carries on from this stage
    if [ ${#WANT[@]} -gt 1 ] || [ -n "${SETUP_RESUMED:-}" ]; then leave_note "${WANT[@]:$i}"; fi
    [ -z "${BACK_TOLD:-}" ] && [ ${#WANT[@]} -gt 1 ] && { note "At any question you can type B and press Enter to go back."; BACK_TOLD=1; }
    if [[ "$BACKABLE" == *" $q "* ]]; then
        run_stage "q_$q"
        if [ -f "$BACK_FILE" ]; then
            rm -f "$BACK_FILE"
            if [ -s "$ASKED_FILE" ]; then note "Back: the start of this section."
            else
                j=$((i-1)); while [ "$j" -ge 0 ] && [[ "$BACKABLE" != *" ${WANT[$j]} "* ]]; do j=$((j-1)); done
                if [ "$j" -ge 0 ]; then i=$j; note "Back: the previous section."; else note "Back: this is the first section."; fi
            fi
            echo; continue
        fi
        rest=("${WANT[@]:$((i+1))}")
        if [ -n "$NEED_RELOGIN" ] && [ ${#rest[@]} -gt 0 ]; then relogin_and_continue "${rest[@]}"; fi
        i=$((i+1)); continue
    fi
    case "$q" in
        internet) q_internet;;
        timezone) q_timezone;;
        station)  q_station;;
        name)     q_name;;
        storage)  q_storage;;
        docker)   q_docker;;
        content)  q_content;;
        weather)  q_weather;;
        start)    q_start;;
        network)  q_network;;
        host)     q_host;;
        report)   q_report; exit 0;;     # read-only: none of the closing steps
        updatehelper) q_update_helper; exit $?;;   # 7 Nov 2026: only the Install now helper
        owners)   q_owners; exit $?;;      # 1 Dec 2026: the server's own files back to this user (Updates card)
        usbfront) [ "$(get_env KIT_KIND)" = usb ] && start_usb_front; exit 0;;   # 31 Oct: the Pi update (no questions)
        *) echo "Unknown question '$q'. Questions: ${ALL[*]}"; exit 1;;
    esac
    rest=("${WANT[@]:$((i+1))}")
    if [ "$q" = internet ] && { [ -n "$NEED_REBOOT" ] || [ -f /var/run/reboot-required ]; } && { [ -z "${SETUP_NO_SUDO:-}" ] || [ -n "${SETUP_TEST_REBOOT:-}" ]; }; then
        restart_and_continue "${rest[@]}"; NEED_REBOOT=
    fi
    if [ -n "$NEED_RELOGIN" ] && [ ${#rest[@]} -gt 0 ]; then relogin_and_continue "${rest[@]}"; fi
    i=$((i+1))
done
rm -f "$BACK_FILE" "$ASKED_FILE" "$STATE_FILE"
if [ ${#WANT[@]} -gt 1 ] || [ -n "${SETUP_RESUMED:-}" ]; then rm -f "$RESUME_FILE"; fi   # finished: nothing to carry on with
boot_check
connection_card
say "Saved in $ENV_FILE"
if [ -z "${STARTED:-}" ] && docker compose ps --services --status running 2>/dev/null | grep -c . >/dev/null; then
    # 24 Dec 2026: done here, not printed for the person to type (the Trailer's network stage, 23 Dec)
    if [ -n "${SETUP_NO_SUDO:-}" ]; then note "(test run: would apply the new settings to the running server)"
    elif ! busy "Applying the new settings to the running server" 180 docker compose up -d --no-build nginx netwatch backup_helper forms; then
        note "Not applied yet: Manager > System > Restart applies them (or restart the computer)."
    fi
fi
if [ -f /var/run/reboot-required ] && [ -z "${SETUP_NO_SUDO:-}" ]; then
    r="$(ask_yn reboot_end "Ubuntu still needs a restart to finish its updates. Restart now?" yes)"
    if [ "$r" = yes ]; then sudo reboot; else note "Restart later with: sudo reboot"; fi
fi
note "This run's log: $SETUP_LOG"
note "Trouble? 'bash setup/setup.sh report' makes one file (no passwords) to send to the project team."
# 31 Oct 2026 : one clear box at the very end: finished, how to leave, what next.  Only after a full run.
if [ ${#WANT[@]} -gt 1 ]; then
    # 6 Nov 2026 (first Pi test): kj6ttn.com only answers on the kit's own network.  A kit still on a home or EOC
    # network (kit network not made yet) is reached by its .local name or its number.
    ip1="$(hostname -I 2>/dev/null | awk '{print $1}')"
    if [ "$(get_env KIT)" = yes ] && [ -f /etc/netplan/60-kj6ttn-kit.yaml ]; then addr="http://kj6ttn.com"
    elif command -v avahi-daemon >/dev/null 2>&1; then addr="http://$(hostname).local"
    else addr="http://$ip1"; fi
    echo
    echo "   +--------------------------------------------------------------------------------+"
    echo "     SETUP IS FINISHED.  The server is running and starts by itself at every power-up."
    echo "     To leave: press Enter (if asked), then type  exit  to sign out."
    echo "     Leave the computer at the sign-in prompt: everything keeps working."
    echo "     Next, on a laptop on this network:  $addr"
    [ -n "$ip1" ] && [ "$addr" != "http://$ip1" ] && echo "       (or by its number: http://$ip1)"
    echo "       Manager: $addr/forms/login   (set the site's location: General > This site;"
    echo "       the public form opens after that)"
    echo "   +--------------------------------------------------------------------------------+"
fi
