#!/usr/bin/env bash
# health-check.sh - is the server healthy?  Reads only; changes nothing (2026-10-21).
#
#     bash setup/health-check.sh          from the folder that holds docker-compose.yml
#
# One line per check: OK, WARN (works, but look at it) or FAIL (broken).  Ends with a count.
# Checks: every container running (and healthy where it says), the main pages through the web server,
# the drives' free space, the processor's temperature, the clock, memory, and (on a kit) the kit network.
set -uo pipefail
APP="$(pwd)"
[ -f "$APP/docker-compose.yml" ] || { echo "Run this from the folder that holds docker-compose.yml."; exit 1; }
ok=0; warn=0; fail=0
OK()   { printf '  OK    %s\n' "$*"; ok=$((ok+1)); }
WARN() { printf '  WARN  %s\n' "$*"; warn=$((warn+1)); }
FAIL() { printf '  FAIL  %s\n' "$*"; fail=$((fail+1)); }
envv() { grep -E "^$1=" "$APP/.env" 2>/dev/null | tail -1 | cut -d= -f2-; }
# 13 Nov 2026: what the station takes: the Manager's Features card first, else setup's answer
offers="$(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('offers',''))" "$APP/data/forms/submissions/manager/settings.json" 2>/dev/null)"
case "$offers" in public|agency|both) ;; *) offers=both; [ "$(envv WELFARE_FORMS)" = no ] && offers=agency; [ "$(envv AGENCY_FORMS)" = no ] && offers=public;; esac
echo "== Health check, $(hostname), $(date '+%Y-%m-%d %H:%M %Z')"

# --- containers
if docker info >/dev/null 2>&1; then
    want="$(docker compose config --services 2>/dev/null | sort)"
    have="$(docker compose ps -a --format '{{.Service}} {{.State}} {{.Health}}' 2>/dev/null)"
    # 23 Dec 2026 (Trailer, content skipped): a library shelf with no books stops and starts over and over, which
    # showed as ten FAIL lines on a brand-new station.  One WARN says why instead.
    empty_shelves=""
    for s in $want; do
        case "$s" in kiwix-shelf-*)
            ls "$APP/data/kiwix/${s#kiwix-shelf-}"/*.zim >/dev/null 2>&1 || empty_shelves="$empty_shelves $s";;
        esac
    done
    [ -n "$empty_shelves" ] && WARN "library: no books yet on $(echo $empty_shelves | wc -w) shelf(s) (copy them: Manager > Offline Resources > Copy from another station, or a seed drive)"
    for s in $want; do
        case " $empty_shelves " in *" $s "*) continue;; esac
        line="$(echo "$have" | awk -v s="$s" '$1==s')"
        st="$(echo "$line" | awk '{print $2}')"; he="$(echo "$line" | awk '{print $3}')"
        case "$st:$he" in
            running:unhealthy) FAIL "container $s: running but unhealthy (docker logs ${s//_/-} --tail 30)";;
            running:starting)  WARN "container $s: still starting";;
            running:*)         OK "container $s";;
            restarting:*)      FAIL "container $s: keeps restarting (docker compose logs $s --tail 30)";;
            # 8 Nov 2026: certbot only runs to renew the certificate (the nightly job), then stops: that is normal.
            exited:*)          if [ "$s" = certbot ]; then OK "container certbot: runs only to renew the certificate"
                               else WARN "container $s: stopped (docker compose logs $s --tail 30; start: docker compose up -d $s)"; fi;;
            :*)                WARN "container $s: not created (docker compose up -d $s)";;
            *)                 FAIL "container $s: $st";;
        esac
    done
else
    # 24 Dec 2026 (Trailer): right after an install-stick setup the user is in the docker group, but this sign-in isn't yet
    if getent group docker | cut -d: -f4 | tr ',' '\n' | grep -qx "$(id -un)" && ! id -nG | tr ' ' '\n' | grep -qx docker; then
        FAIL "Docker is not answering for this user yet: you were just added to the docker group. Sign out and back in (type exit, then sign in again), then run this again"
    else
    FAIL "Docker is not answering for this user (is it installed and are you in the docker group?)"
    fi
fi

# 27 Dec 2026: a program made again (an update does that) gets a new inside address, and a web server started before it
# may still use the old one: File Browser's page then gave "404".  Have the web server look the addresses up again.
# Here, because an update from an older version runs this file, not its own newer steps.
web_at="$(docker inspect -f '{{.State.StartedAt}}' nginx 2>/dev/null)"
for c in filebrowser pat; do
    at="$(docker inspect -f '{{.State.StartedAt}}' "$c" 2>/dev/null)"
    [ -n "$web_at" ] && [ -n "$at" ] && [[ "$at" > "$web_at" ]] || continue
    docker exec nginx nginx -t >/dev/null 2>&1 && docker exec nginx nginx -s reload >/dev/null 2>&1 && sleep 2
    break
done
# --- pages, through the web server, as a visitor would see them
page() {  # page PATH WANT_CODES LABEL
    local c; c="$(curl -sk -o /dev/null -w '%{http_code}' --max-time 20 --resolve kj6ttn.com:443:127.0.0.1 "https://kj6ttn.com$1" 2>/dev/null)"
    case " $2 " in *" $c "*) OK "page $3 ($1): $c";; *) FAIL "page $3 ($1): ${c:-no answer} (expected $2)";; esac
}
if curl -sk -o /dev/null --max-time 5 https://127.0.0.1/ 2>/dev/null || curl -s -o /dev/null --max-time 5 http://127.0.0.1/ 2>/dev/null; then
    # 6 Nov 2026: with one kind of form and no Shelter Feed, the home page opens that form (a redirect, 302)
    if [ "$(envv KIT_KIND)" = usb ] || [ "$offers" != both ]; then
        page / "200 302" "home"
    else page / "200" "home"; fi
    page /forms/login "200" "Manager sign-in"
    page /forms/send "200 302" "send a message"
    page /info/ "200" "info pages"
    page /recovery/ "200" "Recovery Kit"
    lib=""; for d in "$APP"/data/kiwix/*/; do ls "$d"*.zim >/dev/null 2>&1 && { lib="$d"; break; }; done   # a shelf with a book
    # 30 Oct 2026: the USB-stick-only kit has no library
    [ -n "$lib" ] && [ "$(envv KIT_KIND)" != usb ] && page "/resources/$(basename "$lib")/" "200 302" "library shelf $(basename "$lib")"
    [ "$(envv WEATHER_STATION)" = no ] || page /weather/ "200" "weather"
    # 27 Dec 2026: File Browser's page (only a warning: messages don't depend on it)
    if [ "$(envv KIT_KIND)" != usb ] && docker inspect filebrowser >/dev/null 2>&1; then
        c="$(curl -sk -o /dev/null -w '%{http_code}' --max-time 20 --resolve kj6ttn.com:443:127.0.0.1 https://kj6ttn.com/filebrowser/ 2>/dev/null)"
        [ "$c" = 200 ] && OK "page File Browser (/filebrowser/): 200" ||
            WARN "page File Browser (/filebrowser/): ${c:-no answer} (expected 200; try: docker exec nginx nginx -s reload)"
    fi
else
    FAIL "the web server does not answer on this computer (docker compose ps nginx)"
fi

# --- Winlink hand-off (2026-10-24, street fair: Pat had no call sign and no form templates, so every
#     served-agency form failed; the website was missing its video player page)
pcfg="$APP/data/pat/config.json"
if [ "$(envv KIT_KIND)" = usb ]; then
    OK "Pat: not on this kit (USB stick only: messages leave on a Message Transfer USB)"
elif [ -r "$pcfg" ]; then
    mc="$(python3 -c "import json,sys; print((json.load(open(sys.argv[1])).get('mycall') or '').strip())" "$pcfg" 2>/dev/null)"
    [ -n "$mc" ] && OK "Pat's call sign: $mc" ||
        FAIL "Pat has no call sign: every form sent to it fails (Manager > General > Station on duty, Save)"
else
    WARN "Pat's settings (data/pat/config.json) not readable here"
fi
nt="$(find "$APP/data/forms/Standard_Templates" -name '*.txt' 2>/dev/null | wc -l)"
if [ "$nt" -gt 0 ]; then OK "forms library: $nt Winlink templates"
elif [ "$offers" = public ]; then OK "forms library: not needed here (served agency forms are off)"
else FAIL "forms library has no Winlink templates (Manager > General tab can download it; data/forms/Standard_Templates)"; fi
if docker info >/dev/null 2>&1 && [ "$(envv KIT_KIND)" != usb ]; then
    if docker inspect pat --format '{{range .Mounts}}{{.Destination}} {{end}}' 2>/dev/null | grep -q '/app/pat/Standard_Forms'; then
        OK "Pat reads the forms library"
    else
        pt="$(find "$APP/data/pat/Standard_Forms" -name '*.txt' 2>/dev/null | wc -l)"
        [ "$pt" -gt 0 ] && WARN "Pat uses its own copy of the templates ($pt): may drift from the library (docker compose up -d pat)" ||
            FAIL "Pat has no form templates: served-agency forms will fail (docker compose up -d pat)"
    fi
fi
# 26 Dec 2026: hand Pat a made-up form the way a real message goes (nothing is queued or sent).  Pat 1.1.0 changed
# this and refused every message, with everything above still OK.
if docker info >/dev/null 2>&1 && [ "$(envv KIT_KIND)" != usb ] && [ "$nt" -gt 0 ]; then
    if pc="$(timeout 60 docker exec winlink-forms python3 pat_check.py 2>&1 | tail -1; exit "${PIPESTATUS[0]}")"; then OK "$pc"
    else FAIL "messages can't reach Pat: ${pc:-no answer} (until fixed: Manager > General > Send messages by > USB stick)"; fi
fi
# every website file shipped in site/info must be in the live website (data/info)
if [ -d "$APP/site/info" ] && [ -d "$APP/data/info" ]; then
    # 3 Nov 2026: a USB-stick-only kit has no video player (media/), so its page is not expected there
    skip='^$'; [ "$(envv KIT_KIND)" = usb ] && skip='^media/'
    miss="$(cd "$APP/site/info" && find . -type f | while read -r f; do [ -e "$APP/data/info/$f" ] || echo "${f#./}"; done | grep -v -E "$skip")"
    # 17 Nov 2026: a page new in this release (speedtest/ in 2026.11.17) is not in the live website yet after an
    # update, because updates never touch data/.  Add the missing files only; nothing already there is replaced.
    added=0
    if [ -n "$miss" ]; then
        while IFS= read -r f; do
            [ -n "$f" ] || continue
            mkdir -p "$APP/data/info/$(dirname "$f")" 2>/dev/null &&
                cp -n "$APP/site/info/$f" "$APP/data/info/$f" 2>/dev/null && [ -e "$APP/data/info/$f" ] && added=$((added+1))
        done <<< "$miss"
        miss="$(cd "$APP/site/info" && find . -type f | while read -r f; do [ -e "$APP/data/info/$f" ] || echo "${f#./}"; done | grep -v -E "$skip")"
    fi
    if [ -z "$miss" ] && [ "$added" -gt 0 ]; then OK "website files: all present ($added new from this version added)"
    elif [ -z "$miss" ]; then OK "website files: all present"
    else FAIL "website files missing: $(echo "$miss" | head -3 | tr '\n' ' ')(fix: cp -rn site/info/. data/info/)"; fi
fi

# 17 Nov 2026: the boot stick image kept ready offline (Recovery Kit helper).  A warning only, never a
# failure: a missing image must never undo an update.
bsimg="$(python3 -c "import json,sys; i=(json.load(open(sys.argv[1])).get('items') or {}).get('boot-stick-image') or {}; print(i.get('error','') if i.get('state')=='failed' else '')" "$APP/data/forms/submissions/manager/recovery/status.json" 2>/dev/null)"
[ -n "$bsimg" ] && WARN "boot stick image not downloaded: $bsimg (Manager, System, Boot sticks: Get it now)"
# --- drives
for m in / /srv/data; do
    # (3 Nov 2026: a USB-stick-only kit keeps everything on its card; no data drive is expected there)
    mountpoint -q "$m" 2>/dev/null || { [ "$m" = /srv/data ] && [ -e /srv/data ] && [ "$(envv KIT_KIND)" != usb ] && WARN "/srv/data is not mounted (data drive missing?)"; continue; }
    pct="$(df --output=pcent "$m" | tail -1 | tr -dc 0-9)"; free="$(df -h --output=avail "$m" | tail -1 | tr -d ' ')"
    if [ "$pct" -ge 95 ]; then FAIL "drive $m: ${pct}% full ($free free)"
    elif [ "$pct" -ge 85 ]; then WARN "drive $m: ${pct}% full ($free free)"
    else OK "drive $m: ${pct}% used, $free free"; fi
done
if [ -L "$APP/data" ] && ! [ -d "$APP/data/kiwix" ]; then FAIL "data folder link points nowhere (is the data drive mounted?)"; fi
# 24 Dec 2026 (Trailer): the data folder belongs on the data drive when there is one
if mountpoint -q /srv/data 2>/dev/null && [ "$(envv KIT_KIND)" != usb ]; then
    dm="$(findmnt -no TARGET -T "$APP/data" 2>/dev/null)"
    if [ "$dm" = /srv/data ]; then OK "data folder on the data drive ($(readlink -f "$APP/data"))"
    else WARN "data folder is on the system drive ($dm), not the data drive: run setup's storage stage (bash setup/setup.sh storage) to move it"; fi
fi
[ -n "$(envv DATA_OLD_COPY)" ] && [ -d "$(envv DATA_OLD_COPY)" ] && \
    WARN "an old copy of the data folder is still on the system drive ($(basename "$(envv DATA_OLD_COPY)"), $(du -sh "$(envv DATA_OLD_COPY)" 2>/dev/null | cut -f1)): setup removes it after its next good health check"

# --- temperature (the processor package; see docs/HEAT-AND-PERFORMANCE.md for what is normal)
# 8 Nov 2026: the processor package first; acpitz (a board sensor, often far cooler) only when nothing else reads.
t=""
for want in x86_pkg_temp 'TCPU*' 'cpu*' sensors acpitz; do
    if [ "$want" = sensors ]; then
        command -v sensors >/dev/null && t="$(sensors 2>/dev/null | awk '/Package id 0:|Tctl:/{gsub(/[^0-9.]/,"",$4); print int($4); exit}')"
    else
        for z in /sys/class/thermal/thermal_zone*; do
            [ -r "$z/type" ] || continue
            # shellcheck disable=SC2254
            case "$(cat "$z/type")" in $want) v="$(cat "$z/temp" 2>/dev/null)"; [ -n "$v" ] && { t=$((v/1000)); break; };; esac
        done
    fi
    [ -n "$t" ] && break
done
if [ -z "$t" ]; then WARN "temperature: not readable here"
elif [ "$t" -ge 95 ]; then FAIL "processor temperature ${t} C: at its limit, it is slowing itself down"
elif [ "$t" -ge 85 ]; then WARN "processor temperature ${t} C: hot (check the fan and air flow)"
else OK "processor temperature ${t} C"; fi
# 25 Dec 2026: the drives, each against its own limits
while read -r lvl txt; do [ -n "$lvl" ] && "$lvl" "$txt"; done < <(python3 - "$APP/winlink_forms" 2>/dev/null <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import sensors
for name, r in sorted(sensors.read().items()):
    if name == 'processor':
        continue
    lim = ' (limit %.0f C)' % r['limit'] if r['limit'] else ''
    if r['limit'] and r['c'] >= r['limit']:
        print('FAIL %s temperature %.0f C: at its limit%s, check the fan and air flow' % (name, r['c'], lim))
    elif r['c'] >= sensors.warn_at(r):
        print('WARN %s temperature %.0f C: hot%s, check the fan and air flow' % (name, r['c'], lim))
    else:
        print('OK %s temperature %.0f C%s' % (name, r['c'], lim))
PY
)
load="$(cut -d' ' -f1 /proc/loadavg)"; cores="$(nproc)"
awk -v l="$load" -v c="$cores" 'BEGIN{exit !(l > c)}' && WARN "load $load on $cores cores (busy)" || OK "load $load on $cores cores"

# --- memory
avail="$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)"; total="$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo)"
if [ "$avail" -lt 500 ]; then FAIL "memory: only ${avail} MB free of ${total} MB"
elif [ "$avail" -lt 1500 ]; then WARN "memory: ${avail} MB free of ${total} MB"
else OK "memory: ${avail} MB free of ${total} MB"; fi

# --- clock
if timedatectl show -p NTPSynchronized --value 2>/dev/null | grep -qx yes; then OK "clock: set from a time server ($(date +%H:%M))"
else WARN "clock: not confirmed by a time server (normal with no internet; the Manager's Kit clock card shows it)"; fi

# 3 Nov 2026: the clock saver (a Pi with no clock battery otherwise wakes at 27 Jul after an unplug)
if [ -f /etc/systemd/system/kj6ttn-clocksave.timer ]; then
    systemctl is-active -q kj6ttn-clocksave.timer && OK "clock saver: the time is saved every 5 minutes" ||
        WARN "clock saver is installed but not running (sudo systemctl enable --now kj6ttn-clocksave.timer)"
fi

# 12 Nov 2026: the system's own log kept on the drive, so a drop-out leaves a record (setup.sh host installs it)
JDIR="${HC_JOURNAL_DIR:-/var/log/journal}"
if [ -d "$JDIR" ] && [ -n "$(ls -A "$JDIR" 2>/dev/null)" ]; then
    OK "system log: kept on the drive ($(du -sm "$JDIR" 2>/dev/null | cut -f1) MB; the oldest is deleted first)"
else
    WARN "system log: kept in memory only, so a power cut loses it (bash setup/setup.sh host)"
fi

# 23 Dec 2026: the radios check was here twice (two lines in slightly different words); the one below is kept.
# 14 Nov 2026: the computer's own radios.  A station with its Wi-Fi/Bluetooth card taken out (the go-box build
# removes it, so no radio can be turned back on by an attacker) says so; a radio that appears later is flagged.
SYSC="${HC_SYSCLASS:-/sys/class}"
radios=""
for d in "$SYSC"/ieee80211/*; do [ -e "$d" ] && radios="Wi-Fi" && break; done
for d in "$SYSC"/bluetooth/hci*; do [ -e "$d" ] && radios="${radios:+$radios and }Bluetooth" && break; done
RSTATE="${HC_RADIO_STATE:-$APP/data/health/radios.txt}"
before="$(cat "$RSTATE" 2>/dev/null)"
if [ -z "$radios" ]; then
    OK "radios: no Wi-Fi or Bluetooth hardware in this computer"
    now=none
elif [ "$before" = none ]; then
    WARN "radios: $radios hardware found, but there was none before: was a card fitted? If not, check the computer (fitted on purpose: rm data/health/radios.txt)"
    now=none
else
    OK "radios: $radios hardware in this computer (for no radios at all, take the card out; see the build guide)"
    now=present
fi
mkdir -p "$(dirname "$RSTATE")" 2>/dev/null && echo "$now" > "$RSTATE" 2>/dev/null || true

# 8 Nov 2026: Ubuntu's own updates.  A restart left waiting, and (found on a Pi) Ubuntu's regular updates switched off.
if [ -f "${HC_REBOOT_FLAG:-/var/run/reboot-required}" ]; then
    WARN "Ubuntu updates are waiting for a restart (Manager > System > Restart, or: sudo reboot)"
else OK "no restart waiting for Ubuntu updates"; fi
SRC="${HC_UBUNTU_SOURCES:-/etc/apt/sources.list.d/ubuntu.sources}"
if [ -f "$SRC" ] && grep -q '^Suites:' "$SRC" && ! grep -Eq '^Suites:.*-updates' "$SRC"; then
    WARN "Ubuntu's regular updates are off (only security fixes come). To turn them on: sudo sed -i 's/^Suites: \([a-z]*\)\$/Suites: \1 \1-updates \1-backports/' $SRC"
fi

# --- kit network
# 22 Nov 2026: Wi-Fi only (the cable stays on the router): the Wi-Fi, its addresses, firewall and name service
if [ "$(envv KIT_NETWORK)" = wifi ]; then
    wl="$(envv KIT_WIFI_IF)"
    if systemctl is-active -q kj6ttn-kit-wifi && ip -br -4 addr show "$wl" 2>/dev/null | grep -q '192\.168\.212\.1/'; then
        nm="$(sed -n 's/^ssid=//p' /etc/kj6ttn/hostapd-wifi.conf 2>/dev/null)"
        ns="$(hostapd_cli -p /run/hostapd -i "$wl" list_sta 2>/dev/null | grep -c ':')"
        OK "Wi-Fi \"${nm:-?}\" on $wl: on, ${ns:-0} phone(s) joined now (the cable stays on the router)"
    else FAIL "Wi-Fi on ${wl:-?} is off (systemctl status kj6ttn-kit-wifi; journalctl -u kj6ttn-kit-wifi -n 20)"; fi
    for u in kj6ttn-kit-wifi-addr kj6ttn-kit-dhcp kj6ttn-kit-firewall; do
        systemctl is-active -q "$u" && OK "service $u" || FAIL "service $u is not running (systemctl status $u)"
    done
fi
if [ "$(envv KIT_NETWORK)" = yes ] || [ "$(envv KIT_NETWORK)" = wifi ]; then
    # 22 Nov 2026 (Pi test): the name service had never started, so phones joined but nothing loaded
    if command -v docker >/dev/null 2>&1; then
        if [ "$(docker inspect -f '{{.State.Running}}' kit-dns 2>/dev/null)" = true ]; then OK "name service for phones (kit-dns)"
        else FAIL "name service for phones (kit-dns) is not running: phones join but pages don't load (cd ~/docker/auxcomm && bash setup/setup.sh network)"; fi
    fi
fi
if [ "$(envv KIT_NETWORK)" = yes ]; then
    wl="$(envv KIT_WIFI_IF)"
    # 21 Nov 2026: with this computer's own Wi-Fi as the info network there is no kit-info VLAN: check the Wi-Fi
    if [ -n "$wl" ]; then
        if systemctl is-active -q kj6ttn-kit-wifi && ip -br -4 addr show "$wl" 2>/dev/null | grep -q '192\.168\.212\.1/'; then
            nm="$(sed -n 's/^ssid=//p' /etc/kj6ttn/hostapd-wifi.conf 2>/dev/null)"
            ns="$(hostapd_cli -p /run/hostapd -i "$wl" list_sta 2>/dev/null | grep -c ':')"
            OK "Wi-Fi \"${nm:-?}\" on $wl: on, ${ns:-0} phone(s) joined now"
        else FAIL "Wi-Fi on $wl is off (systemctl status kj6ttn-kit-wifi; journalctl -u kj6ttn-kit-wifi -n 20)"; fi
    fi
    # 24 Dec 2026 (Trailer): one network port dropped off the computer (lspci showed one), so the kit network never
    # started.  A full power-off with the power unplugged brought it back.
    for side in "LAN1:your internet" "LAN2:the kit"; do
        pt="$(envv "KIT_${side%%:*}")"; [ -n "$pt" ] && [ "$pt" != none ] || continue
        if [ -e "/sys/class/net/$pt" ]; then OK "${side%%:*} port $pt (${side#*:}) is there"
        else FAIL "${side%%:*} port $pt (${side#*:}) is missing: the computer doesn't see it. Shut down, unplug the power for 30 seconds, start again. If it stays missing, the port has failed."; fi
    done
    l1="$(envv KIT_LAN1)"
    if [ -n "$l1" ] && [ "$l1" != none ] && [ -e "/sys/class/net/$l1" ]; then
        l1a="$(ip -4 -o addr show "$l1" scope global 2>/dev/null | awk '{print $4}' | grep -v '^169\.254\.')"
        if [ -z "$l1a" ] && [ "$(cat "/sys/class/net/$l1/carrier" 2>/dev/null)" = 1 ]; then
            WARN "LAN 1 ($l1) has a cable but no internet address: the router at the other end gave none (is it on?), or this kit was set up before 2026.12.24 (Manager > System > Apply the kit network again)"
        fi
        # LAN 1 given one of the kit's own numbers: it is on the QTH's network or another kit's switch
        for a in $l1a; do
            if python3 -c 'import ipaddress,sys; a=ipaddress.ip_interface(sys.argv[1]).ip; sys.exit(0 if any(a in ipaddress.ip_network(n) for n in ("192.168.208.0/24","192.168.210.0/24","192.168.212.0/22","192.168.216.0/22","192.168.223.0/24")) else 1)' "$a"; then
                FAIL "LAN 1 ($l1) got $a: one of this kit's own numbers. LAN 1 is plugged into the QTH's network or another kit's switch, and the kit's own devices stop answering. Plug LAN 1 into your internet (home router, Starlink, EOC) instead."
            fi
        done
    fi
    # the station-link helper asks now and then whether a router answers on the kit's port (internet cable in the wrong port)
    rt="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(" ".join((d.get("kit_port_router") or {}).get("servers") or []))' "$APP/data/forms/submissions/manager/stationlink/status.json" 2>/dev/null)"
    case " $rt" in
        *" 192.168.223."*) FAIL "another kit is handing out addresses on this kit's switch: the two kits' networks are joined (same numbers). Unplug the cable that joins them.";;
        " ") ;;
        *) FAIL "a router ($rt) is handing out addresses on the kit's port ($(envv KIT_LAN2)): the internet cable is in the wrong port. Move it to LAN 1 ($l1).";;
    esac
    for i in kit-ops kit-info kit-call; do
        [ -n "$wl" ] && [ "$i" = kit-info ] && continue
        if ip -br addr show "$i" 2>/dev/null | grep -q UP; then OK "kit network $i: $(ip -br -4 addr show "$i" | awk '{print $3}')"
        # 3 Nov 2026: on a USB-stick-only kit (a Pi with laptops on a plain switch) the Wi-Fi networks are unused
        # until an access point is plugged in: not a warning.
        elif [ "$(envv KIT_KIND)" = usb ]; then OK "kit network $i: not in use (only with an access point plugged in)"
        else WARN "kit network $i: down (no cable on LAN 2, or the switch is off)"; fi
    done
    for u in kj6ttn-kit-dhcp kj6ttn-kit-dns kj6ttn-kit-firewall; do
        systemctl is-active -q "$u" && OK "service $u" || FAIL "service $u is not running (systemctl status $u)"
    done
    n="$(grep -c . /var/lib/misc/kj6ttn-kit.leases 2>/dev/null || echo 0)"; OK "devices with a kit address right now: $n"
    # 23 Dec 2026: Pat P2P is open to Ops and the devices network on a kit; the firewall must refuse it from LAN 1.
fi
# 23-24 Dec 2026: on a kit, Pat P2P (8774, no login) is on the network only behind the full kit firewall
if [ "$(envv KIT)" = yes ]; then
    pb="$(envv PAT_P2P_BIND)"; pb="${pb:-$(envv KIT_PAT_P2P)}"; pb="${pb:-127.0.0.1}"
    if [ "$pb" != 127.0.0.1 ] && { [ "$(envv KIT_NETWORK)" != yes ] || ! grep -q 'ctorigdstport 8774' /usr/local/sbin/kj6ttn-kit-firewall 2>/dev/null; }; then
        WARN "Pat P2P (8774, no password) answers on the network, but this kit's firewall doesn't limit it: Manager > System > Network ports > Apply the kit network again (or set PAT_P2P_BIND=127.0.0.1 in .env)"
    fi
fi

echo "== $ok OK, $warn WARN, $fail FAIL"
[ "$fail" -eq 0 ]
