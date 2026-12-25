#!/usr/bin/env bash
# test_setup.sh - walks setup.sh through its stages in a throwaway copy, with no sudo and no real Docker
# (2026-10-21).  Catches the kind of install bug found on the first gobox: a missing folder, a file in
# the wrong place, an unquoted password hash, a question that hangs with no keyboard.
#
#   bash setup/tests/test_setup.sh            from the repository; changes nothing outside a temp folder
#
# A small stand-in for 'docker' records what setup asks of it.  Every stage runs with SETUP_NO_SUDO=1,
# so Ubuntu, the drives and the network are never touched.
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok()  { printf '  ok    %s\n' "$*"; pass=$((pass+1)); }
bad() { printf '  FAIL  %s\n' "$*"; fail=$((fail+1)); }
check() { local what="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$what"; else bad "$what"; fi; }

# a copy of the working tree (not .git), its own home folder, and the docker stand-in
mkdir -p "$T/app" "$T/home" "$T/bin"
(cd "$REPO" && tar --exclude=.git --exclude='*/__pycache__' -cf - .) | (cd "$T/app" && tar -xf -)
cat > "$T/bin/docker" <<'EOF'
#!/usr/bin/env bash
echo "docker $*" >> "$DOCKER_LOG"
case "$1 $2" in
    "info "*) exit 0;;
    "network inspect") exit 1;;
    "compose config") echo forms; exit 0;;
    "compose ps") exit 0;;
    "exec -i") cat >/dev/null; echo '$2y$10$abcdefghijklmnopqrstuuJ1kG0kq0Q0Q0Q0Q0Q0Q0Q0Q0Q0Q0Q0'; exit 0;;
esac
exit 0
EOF
chmod +x "$T/bin/docker"
export DOCKER_LOG="$T/docker.log" HOME="$T/home" PATH="$T/bin:$PATH"
export SETUP_NO_SUDO=1 SETUP_ALLOW_ROOT=1 SETUP_LAN1=enp1s0 SETUP_LAN2=enp2s0
export SETUP_ANSWER_terms="I agree"   # 3 Nov 2026: the terms notice (its own checks at the end)
A="$T/app"
run() { (cd "$A" && timeout 60 bash setup/setup.sh "$@" < /dev/null > "$T/out.txt" 2>&1); }

echo "== setup.sh in a throwaway copy ($T)"
printf 'PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\nID=debian\nVERSION_CODENAME=trixie\n' > "$T/os-debian"
printf 'PRETTY_NAME="Ubuntu 26.04 LTS"\nID=ubuntu\nID_LIKE=debian\nVERSION_CODENAME=resolute\n' > "$T/os-ubuntu"
check "every install script passes bash -n" bash -c 'for f in "$0"/setup/*.sh "$0"/setup/unifi/*.sh; do bash -n "$f" || exit 1; done' "$A"
command -v shellcheck >/dev/null && check "shellcheck finds no warnings in setup/" shellcheck -S warning "$A"/setup/*.sh

SETUP_ANSWER_internet=no SETUP_ANSWER_timezone=America/Los_Angeles SETUP_ANSWER_name=no SETUP_ANSWER_weather=no \
    run internet timezone name weather
check "first stages finish" grep -q 'Saved in' "$T/out.txt"
check ".env holds the answers" grep -q '^INTERNET_UNMETERED=no' "$A/.env"
check "no weather station: the weather folders point at weewx-none" grep -q '^WEEWX_HTML_DIR=./data/weewx-none' "$A/.env"
check ".env is private (600)" test "$(stat -c %a "$A/.env")" = 600

# start, with every question answered
SETUP_ANSWER_kit=yes SETUP_ANSWER_admin_user=admin SETUP_ANSWER_admin_pw=test-pass-123 \
SETUP_ANSWER_grav_user=admin SETUP_ANSWER_grav_pw=test-pass-123 run start
check "start: finishes" grep -q 'Saved in' "$T/out.txt"
check "start: portable kit uses the kit compose file" grep -q '^COMPOSE_FILE=docker-compose.yml:docker-compose.kit.yml' "$A/.env"
check "start: Pat's folder is made first, and a station (not a Pi) keeps user number 1000" bash -c '[ -d "$0/data/pat" ] && ! grep -q "^KJ6TTN_UID=" "$0/.env"' "$A"
check "start: the Manager's .env is made and private" test "$(stat -c %a "$A/winlink_forms/.env")" = 600
check "start: the password hash is in single quotes (Compose would cut it at a \$)" grep -q "^ADMIN_PASSWORD_HASH='pbkdf2:" "$A/winlink_forms/.env"
check "start: the password itself is not stored" bash -c '! grep -rq "test-pass-123" "$0/winlink_forms/.env" "$0/.env"' "$A"
check "start: the website pages folder exists" test -d "$A/data/grav/user/pages"
check "start: folders every service expects exist" bash -c 'for d in forms/submissions/manager nginx/certs pat kiwix recovery-kit info/media; do test -d "$0/data/$d" || exit 1; done' "$A"
check "start: own certificate made, its key private" bash -c 'k=$(find "$0/data/letsencrypt" -name privkey.pem | head -1); [ -n "$k" ] && [ "$(stat -c %a "$k")" = 600 ]' "$A"
check "start: no website editor question any more (6 Nov 2026: Grav removed)" bash -c '! grep -q "website editor (Grav" "$0"' "$T/out.txt"
check "start: says what the account is for (Guide A2)" grep -q "Guide A2" "$T/out.txt"
check "start: communications plan shown by default, and no question about it (13 Nov: Features card)" bash -c 'f=$(ls "$0"/data/grav/user/pages/*communications-plan/*.md | head -1) && grep -q "^published: true" "$f" && ! grep -q "communications plan on the website?" "$1"' "$A" "$T/out.txt"
check "start: one feature question, What is this station for?" grep -q "What is this station for?" "$T/out.txt"
mkdir -p "$A/data/forms/submissions/manager" && echo '{"public_mode": "single"}' > "$A/data/forms/submissions/manager/settings.json"
SETUP_ANSWER_kit=yes SETUP_ANSWER_forms_offered=2 SETUP_ANSWER_admin_pw=test-pass-123 run start
check "start: the answer is noted for the Manager's Features card (other settings kept)" python3 -c "import json,sys; s=json.load(open(sys.argv[1])); assert s['offers']=='agency' and s['public_mode']=='single'" "$A/data/forms/submissions/manager/settings.json"
python3 -c "import json,sys; p=sys.argv[1]; s=json.load(open(p)); s['offers']='public'; json.dump(s,open(p,'w'))" "$A/data/forms/submissions/manager/settings.json"
SETUP_ANSWER_kit=yes SETUP_ANSWER_admin_pw=test-pass-123 run start
check "start: Enter keeps the Manager's choice" bash -c 'grep -q "^AGENCY_FORMS=no$" "$0/.env" && grep -q "^WELFARE_FORMS=yes$" "$0/.env"' "$A"
SETUP_ANSWER_kit=yes SETUP_ANSWER_forms_offered=3 SETUP_ANSWER_admin_pw=test-pass-123 run start

# a password question with no keyboard must give up, not hang (the gobox's WinSCP console, 21 Oct)
rm -f "$A/winlink_forms/.env"
(cd "$A" && SETUP_ANSWER_kit=yes timeout 20 setsid bash setup/setup.sh start < /dev/null > "$T/out2.txt" 2>&1); rc=$?
check "no keyboard: the password question gives up instead of hanging" test "$rc" -ne 124
check "no keyboard: it says to run it in PuTTY" grep -q 'No keyboard' "$T/out2.txt"
check "no keyboard: no Manager account half made" test ! -s "$A/winlink_forms/.env"

# network (kit): files staged, nothing installed in a test run
SETUP_ANSWER_kit=yes SETUP_ANSWER_admin_pw=test-pass-123 run start
SETUP_ANSWER_network_apply=yes SETUP_ANSWER_unifi=yes run network
check "network: finishes" grep -q 'Saved in' "$T/out.txt"
check "network: test run installs nothing" grep -q 'test run: would install them' "$T/out.txt"
check "network: kit settings written" bash -c 'grep -q "^KIT_NETWORK=yes" "$0/.env" && grep -q "^COMPOSE_PROFILES=kitnet,unifi" "$0/.env"' "$A"
check "network: UniFi database passwords made" bash -c 'grep -qE "^UNIFI_DB_PASS=.{16,}" "$0/.env"' "$A"
python3 "$A/setup/kit_network.py" write "$T/kitfiles" >/dev/null 2>&1
check "network: LAN 2 keeps its address with no cable (ignore-carrier)" grep -q 'ignore-carrier: true' "$T/kitfiles/etc/netplan/60-kj6ttn-kit.yaml"
check "network: the name service tolerates a missing address (bind-dynamic)" grep -q '^bind-dynamic' "$T/kitfiles/etc/kj6ttn/dnsmasq-dns.conf"
check "network: netplan file is valid YAML" python3 -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" "$T/kitfiles/etc/netplan/60-kj6ttn-kit.yaml"

# host: helpers staged with this server's real data folder; nothing installed in a test run
mkdir -p "$T/realdata"; cp -a "$A/data/." "$T/realdata/"; rm -rf "$A/data"; ln -s "$T/realdata" "$A/data"   # a kit's data is a link
SETUP_ANSWER_host_apply=no run host
check "host: finishes" grep -q 'Saved in' "$T/out.txt"
# 6 Nov 2026: the screen says how many files; the list itself is in the run's log
check "host: one plain line on screen, the helper files listed in the log" bash -c 'grep -q "small files are added" "$0" && L="$(ls -t "$1"/setup-*.log | head -1)" && grep -q "/etc/udev/rules.d/99-kj6ttn-usb.rules" "$L" && grep -q "kj6ttn-timewatch.service" "$L" && grep -q "/etc/chrony/chrony.conf" "$L"' "$T/out.txt" "$T/home/kj6ttn-setup-logs"
check "host: the saved system log setting is among the files" bash -c 'L="$(ls -t "$0"/setup-*.log | head -1)" && grep -q "/etc/systemd/journald.conf.d/50-kj6ttn-journal.conf" "$L"' "$T/home/kj6ttn-setup-logs"
SETUP_ANSWER_host_apply=yes run host
check "host: test run installs nothing" grep -q 'test run: would install them' "$T/out.txt"
check "host: not a Mac, no Mac question" bash -c '! grep -q "This computer is a Mac" "$0"' "$T/out.txt"
# 22 Nov 2026: an Intel Mac running Ubuntu gets the Mac changes offered (setup/mac-server.sh)
mkdir -p "$T/dmi"; echo "Apple Inc." > "$T/dmi/sys_vendor"
SETUP_DMI="$T/dmi" SETUP_ANSWER_host_apply=no SETUP_ANSWER_mac=yes run host
check "host on a Mac: the Mac changes are offered and run" bash -c 'grep -q "This computer is a Mac" "$0" && grep -q "test: sudo bash setup/mac-server.sh" "$0"' "$T/out.txt"
SETUP_DMI="$T/dmi" SETUP_ANSWER_host_apply=no SETUP_ANSWER_mac=no run host
check "host on a Mac: no leaves it, with the line for later" grep -q 'Later: sudo bash .*mac-server.sh' "$T/out.txt"
# 7 Nov 2026: the update helper on its own (QTH and go box: nothing else on the computer changes)
run updatehelper
check "updatehelper: test run says what it would install, and asks nothing" grep -q 'would install kj6ttn-update.path' "$T/out.txt"
H="$T/hoststage"; mkdir -p "$H"
for f in "$A"/host/usb-eject/systemd/* "$A"/host/timewatch/systemd/*; do sed "s#@DATA@#$T/realdata#g" "$f" > "$H/$(basename "$f")"; done
check "host: unit templates fill in the real data folder (not the link)" bash -c '! grep -rq "@DATA@" "$0" && grep -q "$1/forms/submissions/manager/usb/eject.json" "$0/kj6ttn-usb-eject.path"' "$H" "$T/realdata"
check "host: Safely remove reads its folder from the service" grep -q "KJ6TTN_USB_DIR" "$A/host/usb-eject/kj6ttn-usb-eject"
check "host: the saved system log is capped small" bash -c 'grep -qx "Storage=persistent" "$0" && grep -qx "SystemMaxUse=200M" "$0"' "$A/host/journal/50-kj6ttn-journal.conf"
check "host: the kit clock settings allow the kit's networks" grep -q '^allow 192.168.208.0/20' "$A/host/chrony/chrony.conf"
check "host: Safely remove and time watch parse" bash -c 'python3 -c "import ast,sys; [ast.parse(open(f).read()) for f in sys.argv[1:]]" "$0/host/usb-eject/kj6ttn-usb-eject" "$0/host/timewatch/timewatch.py"' "$A"

# the install log: kept for every run, private, with the answers but never a password
L="$(ls -t "$HOME"/kj6ttn-setup-logs/setup-*.log 2>/dev/null | head -1)"
check "log: every run keeps a log" test -n "$L"
check "log: private (600)" test "$(stat -c %a "$L" 2>/dev/null)" = 600
check "log: holds the questions and answers" bash -c 'cat "$0"/kj6ttn-setup-logs/setup-*.log | grep -q "Q kit: "' "$HOME"
check "log: each slow step's result goes in it (and a failure's last lines)" bash -c '
    export SETUP_LOG="$1/busy.log"; . "$0/setup/progress.sh"
    busy "a quick step" 1 true >/dev/null; busy "a broken step" 1 sh -c "echo why-it-broke; exit 3" >/dev/null
    grep -q "ok  a quick step" "$SETUP_LOG" && grep -q "FAILED(3)  a broken step" "$SETUP_LOG" && grep -q "why-it-broke" "$SETUP_LOG"' "$A" "$T"
check "log: never a password" bash -c '! cat "$0"/kj6ttn-setup-logs/setup-*.log | grep -q "test-pass-123"' "$HOME"

# weather station types (one file each in host/weewx/types)
SETUP_ANSWER_weather=yes SETUP_ANSWER_weather_type=3 run weather
check "weather: a network station (Ecowitt) is recorded, with no serial port" bash -c 'grep -q "^WEATHER_TYPE=ecowitt-gateway" "$0/.env" && ! grep -q "^WEEWX_PORT=" "$0/.env"' "$A"
check "weather: its next steps are shown" grep -q 'Ecowitt gateway driver' "$T/out.txt"
SETUP_ANSWER_weather=yes SETUP_ANSWER_weather_type=1 SETUP_ANSWER_weewx_port=/dev/ttyUSB7 run weather
check "weather: a Davis Vantage asks for its serial port" bash -c 'grep -q "^WEATHER_TYPE=davis-vantage" "$0/.env" && grep -q "^WEEWX_PORT=/dev/ttyUSB7" "$0/.env"' "$A"
check "weather: every type file has a name, driver, steps and check" bash -c 'for f in "$0"/host/weewx/types/*.txt; do for k in name driver steps check; do grep -q "^$k: " "$f" || exit 1; done; done' "$A"
SETUP_ANSWER_weather=no run weather

# access point types (one page each in docs/ap)
SETUP_ANSWER_network_apply=yes SETUP_ANSWER_ap_type=2 SETUP_ANSWER_omada=yes run network
check "ap: Omada runs the Omada controller, not UniFi" bash -c 'grep -q "^AP_TYPE=omada" "$0/.env" && grep -q "^COMPOSE_PROFILES=kitnet,omada$" "$0/.env"' "$A"
SETUP_ANSWER_network_apply=yes SETUP_ANSWER_ap_type=4 run network
check "ap: a basic access point: operators only unless told otherwise, and no controller" bash -c 'grep -q "^COMPOSE_PROFILES=kitnet$" "$0/.env" && grep -q "^AP_BASIC_USE=operators" "$0/.env" && grep -q "Never let the public use it on an ordinary port" "$1"' "$A" "$T/out.txt"
SETUP_ANSWER_network_apply=yes SETUP_ANSWER_ap_type=4 SETUP_ANSWER_ap_basic=2 run network
check "ap: a basic one for the public: the switch port setting is printed" bash -c 'grep -q "^AP_BASIC_USE=public" "$0/.env" && grep -q "untagged VLAN 20 (PVID 20)" "$1"' "$A" "$T/out.txt"
check "ap: what can not work offline is said before the choice" grep -q 'Not for a kit with no internet: eero' "$T/out.txt"
SETUP_ANSWER_network_apply=yes SETUP_ANSWER_ap_type=1 SETUP_ANSWER_unifi=yes run network
check "ap: UniFi is still the default path" bash -c 'grep -q "^AP_TYPE=unifi" "$0/.env" && grep -q "^COMPOSE_PROFILES=kitnet,unifi$" "$0/.env"' "$A"
check "ap: every page has a name line" bash -c 'for f in "$0"/docs/ap/*.md; do grep -q "^name: " "$f" || exit 1; done' "$A"

# 21 Nov 2026: this computer's own Wi-Fi (a Pi's) as the info network, no access point
(cd "$A" && SETUP_WIFI_IF=wlan0 SETUP_OS_RELEASE="$T/os-ubuntu" SETUP_ANSWER_network_mode=2 SETUP_ANSWER_network_apply=yes SETUP_ANSWER_wifi_builtin=yes timeout 60 bash setup/setup.sh network < /dev/null > "$T/out.txt" 2>&1)
check "wifi: offered when the computer has its own Wi-Fi" grep -q 'This computer has its own Wi-Fi (wlan0)' "$T/out.txt"
check "wifi: the default name is shown, no access point question" bash -c 'grep -q "KJ6TTN Pi Info (no internet)" "$0" && ! grep -q "Which Wi-Fi access point" "$0"' "$T/out.txt"
check "wifi: settings say which Wi-Fi; the monitor counts from the address list" bash -c 'grep -q "^KIT_WIFI_IF=wlan0$" "$0/.env" && grep -q "^AP_TYPE=other$" "$0/.env" && grep -q "^WIFI_COUNTRY=US$" "$0/.env" && grep -q "^COMPOSE_PROFILES=kitnet$" "$0/.env"' "$A"
check "wifi: the setup page for it is named" grep -q 'docs/ap/6-builtin.md' "$T/out.txt"
SETUP_ANSWER_network_apply=yes SETUP_ANSWER_ap_type=1 SETUP_ANSWER_unifi=yes run network
check "wifi: answering for an access point again clears it" bash -c 'grep -q "^KIT_WIFI_IF=$" "$0/.env" && grep -q "^AP_TYPE=unifi" "$0/.env"' "$A"
# 23 Dec 2026: Pat P2P on a kit: open to Ops and the devices network, refused from LAN 1
d2="$T/patfw"; python3 "$A/setup/kit_network.py" write "$d2" --lan1 enp1s0 --lan2 enp2s0 >/dev/null 2>&1
check "pat p2p: the kit firewall refuses 8774 from LAN 1" bash -c 'f="$0/usr/local/sbin/kj6ttn-kit-firewall"; sh -n "$f" && grep -q "^L1=enp1s0$" "$f" && grep -q "KJ6TTN-FWD -i \$L1 -p tcp -m conntrack --ctstate DNAT --ctorigdstport 8774 -j DROP" "$f"' "$d2"
check "pat p2p: on a kit 8774 is on the network only with the kit firewall (KIT_PAT_P2P), localhost otherwise and on the main station" bash -c 'grep -q "PAT_P2P_BIND:-\${KIT_PAT_P2P:-127.0.0.1}}:8774:8774" "$0/docker-compose.kit.yml" && grep -q "PAT_P2P_BIND:-127.0.0.1}:8774:8774" "$0/docker-compose.yml" && python3 "$0/setup/kit_network.py" env | grep -qx KIT_PAT_P2P=0.0.0.0 && python3 "$0/setup/kit_network.py" env --mode wifi --wifi wlan0 | grep -qx KIT_PAT_P2P=127.0.0.1' "$A"
d="$T/wififiles"; python3 "$A/setup/kit_network.py" write "$d" --lan1 none --lan2 eth0 --wifi wlan0 >/dev/null 2>&1
check "wifi files: hostapd makes an open Wi-Fi with the default name, phones kept apart" bash -c 'f="$0/etc/kj6ttn/hostapd-wifi.conf"; grep -q "^interface=wlan0$" "$f" && grep -q "^ssid=KJ6TTN Pi Info (no internet)$" "$f" && grep -q "^ap_isolate=1$" "$f" && grep -q "^country_code=US$" "$f" && ! grep -q "^wpa=" "$f"' "$d"
check "wifi files: the Wi-Fi gets the info network address" grep -q '^Address=192.168.212.1/22$' "$d/etc/systemd/network/60-kj6ttn-wifi.network"
check "wifi files: no info VLAN (the Wi-Fi has its address), netplan still valid" bash -c '! grep -q "kit-info" "$0/etc/netplan/60-kj6ttn-kit.yaml" && grep -q "kit-ops" "$0/etc/netplan/60-kj6ttn-kit.yaml" && python3 -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" "$0/etc/netplan/60-kj6ttn-kit.yaml"' "$d"
check "wifi files: addresses handed out on the Wi-Fi; no pop-up API hint with the kit's own certificate" bash -c 'f="$0/etc/kj6ttn/dnsmasq-dhcp.conf"; grep -q "^interface=wlan0$" "$f" && grep -q "^dhcp-range=set:info,192.168.212.20,192.168.215.250" "$f" && ! grep -q "^dhcp-option=tag:info,114," "$f" && grep -q "tag:info,option:dns-server,192.168.208.83" "$f"' "$d"
check "wifi files: the firewall keeps the Wi-Fi to the server's pages" bash -c 'f="$0/usr/local/sbin/kj6ttn-kit-firewall"; grep -q "^for IF in wlan0 kit-call; do" "$f" && sh -n "$f"' "$d"
check "wifi files: hostapd runs from our own service, after the pop-up is ready" bash -c 'u="$0/etc/systemd/system/kj6ttn-kit-wifi.service"; grep -q "^ExecStart=/usr/sbin/hostapd /etc/kj6ttn/hostapd-wifi.conf$" "$u" && grep -q "kj6ttn-kit-wifi-wait" "$u" && grep -q "ip addr replace 192.168.212.1/22 dev wlan0" "$u" && ! grep -q "rfkill unblock" "$u" && sh -n "$0/usr/local/sbin/kj6ttn-kit-wifi-wait"' "$d"
check "wifi files: the addresses are set before Docker (no rfkill program needed)" bash -c 'grep -q "^Before=docker.service" "$0/etc/systemd/system/kj6ttn-kit-wifi-addr.service" && f="$0/usr/local/sbin/kj6ttn-kit-wifi-addr" && sh -n "$f" && grep -q "/sys/class/rfkill" "$f" && grep -q "192.168.208.83/32" "$f" && grep -q "192.168.212.1/22" "$f"' "$d"
check "wifi files: with a trusted certificate the pop-up API hint is handed out" bash -c 'd2=$(mktemp -d) && python3 "$0/setup/kit_network.py" write "$d2" --lan1 none --lan2 eth0 --wifi wlan0 --captive-api >/dev/null && grep -q "^dhcp-option=tag:info,114,\"https://kj6ttn.com/captive/api\"" "$d2/etc/kj6ttn/dnsmasq-dhcp.conf"' "$A"
# 22 Nov 2026: Wi-Fi only, the cable stays on the router (Ubuntu, Debian 13, Raspberry Pi OS)
w="$T/wifionly"; python3 "$A/setup/kit_network.py" write "$w" --mode wifi --wifi wlan0 --nm >/dev/null 2>&1
check "wifi only: no netplan, no names service for other networks (the cable is untouched)" bash -c '[ ! -e "$0/etc/netplan/60-kj6ttn-kit.yaml" ] && [ ! -e "$0/etc/kj6ttn/dnsmasq-dns.conf" ] && [ ! -e "$0/etc/systemd/network/60-kj6ttn-wifi.network" ]' "$w"
check "wifi only: addresses on the Wi-Fi only, no access point hints" bash -c 'f="$0/etc/kj6ttn/dnsmasq-dhcp.conf"; [ "$(grep -c "^interface=" "$f")" = 1 ] && grep -q "^interface=wlan0$" "$f" && ! grep -q "tag:devices\|tag:ops\|tag:calling\|ubnt" "$f" && ! grep -q "^dhcp-option=tag:info,114" "$f"' "$w"
check "wifi only: the firewall limits the Wi-Fi only, no NAT, no internet" bash -c 'f="$0/usr/local/sbin/kj6ttn-kit-firewall"; sh -n "$f" && grep -q "^IF=wlan0$" "$f" && grep -q "KJ6TTN-FWD -i \$IF -j DROP" "$f" && ! grep -q "MASQUERADE" "$f"' "$w"
check "wifi only: NetworkManager leaves the Wi-Fi alone (--nm)" grep -q '^unmanaged-devices=interface-name:wlan0$' "$w/etc/NetworkManager/conf.d/60-kj6ttn-wifi.conf"
check "wifi only: .env says Wi-Fi only and the Wi-Fi's name (for the pop-up label)" bash -c 'o=$(python3 "$0/setup/kit_network.py" env --mode wifi --wifi wlan0 --ssid "Shelter Wi-Fi"); echo "$o" | grep -q "^KIT_NETWORK=wifi$" && echo "$o" | grep -q "^KIT_WIFI_NAME=Shelter Wi-Fi$"' "$A"
check "wifi only: needs a Wi-Fi" bash -c '! python3 "$0/setup/kit_network.py" write "$(mktemp -d)" --mode wifi >/dev/null 2>&1' "$A"
cp "$A/.env" "$T/env.wifi"
(cd "$A" && SETUP_WIFI_IF=wlan0 SETUP_CABLE_INTERNET=yes SETUP_OS_RELEASE="$T/os-debian" SETUP_ANSWER_network_mode=1 SETUP_ANSWER_network_apply=yes SETUP_ANSWER_wifi_name="St George Info" timeout 60 bash setup/setup.sh network < /dev/null > "$T/wo.txt" 2>&1)
check "wifi only: offered on Debian / Raspberry Pi OS with the cable on a router" bash -c 'grep -q "the network cable stays on your router" "$0" && grep -q "The network cable stays as it is" "$0" && grep -q "test run: would install them" "$0"' "$T/wo.txt"
check "wifi only: setting saved (Wi-Fi only, its name, kitnet profile, no controller)" bash -c 'grep -q "^KIT_NETWORK=wifi$" "$0/.env" && grep -q "^KIT_WIFI_NAME=St George Info$" "$0/.env" && grep -q "^AP_TYPE=other$" "$0/.env" && grep -q "kitnet" "$0/.env"' "$A"
check "wifi only: the default answer is 1 when the cable has internet" bash -c '(cd "$0" && SETUP_WIFI_IF=wlan0 SETUP_CABLE_INTERNET=yes SETUP_OS_RELEASE="$1" SETUP_ANSWER_network_apply=no timeout 60 bash setup/setup.sh network < /dev/null 2>&1) | grep -q "The network cable stays as it is"' "$A" "$T/os-ubuntu"
(cd "$A" && SETUP_WIFI_IF=wlan0 SETUP_OS_RELEASE="$T/os-debian" SETUP_ANSWER_network_mode=3 timeout 60 bash setup/setup.sh network < /dev/null > "$T/wo3.txt" 2>&1)
check "wifi only: answer 3 turns it off again" bash -c 'grep -q "phones. Wi-Fi is off" "$0" && grep -q "^KIT_NETWORK=$" "$1/.env"' "$T/wo3.txt" "$A"
sed -i -e 's/^KIT=.*/KIT=no/' -e '/^COMPOSE_FILE=/d' -e '/^COMPOSE_PROFILES=/d' "$A/.env"
(cd "$A" && SETUP_WIFI_IF=wlan0 SETUP_CABLE_INTERNET=yes SETUP_OS_RELEASE="$T/os-debian" SETUP_ANSWER_network_mode=1 SETUP_ANSWER_network_apply=yes timeout 60 bash setup/setup.sh network < /dev/null > "$T/wo4.txt" 2>&1)
check "wifi only: a station that is not a kit gets it too (its own name service file)" bash -c 'grep -q "^COMPOSE_FILE=docker-compose.yml:docker-compose.wifi.yml$" "$0/.env" && grep -q "^COMPOSE_PROFILES=kitnet$" "$0/.env"' "$A"
check "wifi only: the name service file is valid and uses the kitnet profile" python3 -c "import yaml,sys; d=yaml.safe_load(open(sys.argv[1])); assert d['services']['kit_dns']['profiles']==['kitnet'] and d['services']['kit_dns']['network_mode']=='host'" "$A/docker-compose.wifi.yml"
cp "$T/env.wifi" "$A/.env"
check "wifi files: without --wifi, no Wi-Fi files (access point path unchanged)" bash -c 'd2=$(mktemp -d) && python3 "$0/setup/kit_network.py" write "$d2" --lan1 none --lan2 eth0 >/dev/null && [ ! -e "$d2/etc/kj6ttn/hostapd-wifi.conf" ] && grep -q "kit-info" "$d2/etc/netplan/60-kj6ttn-kit.yaml"' "$A"
check "wifi files: a name over 32 characters is refused" bash -c '! python3 "$0/setup/kit_network.py" write "$(mktemp -d)" --lan1 none --lan2 eth0 --wifi wlan0 --ssid "This name is far too long for any Wi-Fi" >/dev/null 2>&1' "$A"
check "wifi: the Pi install stick carries hostapd" bash -c 'grep -q "chrony hostapd\"" "$0/setup/make-pi-stick.sh" && grep -q "chrony hostapd\"" "$0/setup/pi-stick-install.sh"' "$A"
check "ap: the Omada controller is in the kit compose file" python3 -c "import yaml,sys; yaml.SafeLoader.add_constructor('!override', lambda l, n: l.construct_sequence(n)); d=yaml.safe_load(open(sys.argv[1])); assert d['services']['omada']['profiles']==['omada']" "$A/docker-compose.kit.yml"
check "ap: Omada access points are told where the controller is (DHCP 138)" grep -q '^dhcp-option=tag:devices,138,' "$T/kitfiles/etc/kj6ttn/dnsmasq-dhcp.conf"
check "kit: no pop-up API hint with the kit's own certificate (22 Nov 2026: iPhones showed no pop-up)" bash -c '! grep -q "^dhcp-option=tag:[a-z]*,114," "$0"' "$T/kitfiles/etc/kj6ttn/dnsmasq-dhcp.conf"
check "kit: with a trusted certificate public Wi-Fi phones are told where the pop-up is (info + calling)" bash -c 'd=$(mktemp -d) && python3 "$1/setup/kit_network.py" write "$d" --captive-api >/dev/null && f="$d/etc/kj6ttn/dnsmasq-dhcp.conf" && grep -q "^dhcp-option=tag:info,114,\"https://kj6ttn.com/captive/api\"" "$f" && grep -q "^dhcp-option=tag:calling,114," "$f" && ! grep -q "tag:ops,114\|tag:devices,114" "$f"' x "$A"

# station: call sign, place and the website title (2026-10-22); the website files exist after 'start'
SETUP_ANSWER_call="w1aw" SETUP_ANSWER_place="Springfield, IL" SETUP_ANSWER_title="Springfield's <b>Shelter</b> Info" run station
# (28 Oct the place stopped being asked here: an admin sets it on the Manager's General tab.)
check "station: call sign in .env, tidied" bash -c 'grep -q "^STATION_CALL=W1AW$" "$0/.env"' "$A"
check "station: website title saved without angle brackets" grep -q "^SITE_TITLE=Springfield's bShelter/b Info" "$A/.env"
check "station: the title is on the home page and browser tab" bash -c 'grep -q "^title: '"'"'Springfield'"''"'s bShelter/b Info'"'"'" "$0/data/grav/user/pages/08.home/default.md" && grep -q "^title: '"'"'Springfield" "$0/data/grav/user/config/site.yaml"' "$A"
check "station: compose reads the call and place from .env" bash -c 'grep -q "RRI_STATION_CALL=\${STATION_CALL:-}" "$0/docker-compose.yml"' "$A"

# host stage on a kit: the event day recorder is among the files (2026-10-22)
SETUP_ANSWER_host_apply=no run host
check "host: a kit gets the event day recorder" bash -c 'L="$(ls -t "$0"/setup-*.log | head -1)" && grep -q "/usr/local/sbin/kj6ttn-fairlog" "$L" && grep -q "kj6ttn-fairlog.timer" "$L" && grep -q "/etc/kj6ttn/fairlog.conf" "$L"' "$T/home/kj6ttn-setup-logs"

# Raspberry Pi, USB stick only (30 Oct 2026): only the programs it needs, a web server that starts without the
# website, a front page with two buttons.  SETUP_ARCH pretends to be a Pi.
mkdir -p "$A/data/nginx" && cp "$A/nginx/nginx.conf" "$A/data/nginx/nginx.conf"
SETUP_ARCH=aarch64 SETUP_ANSWER_kit=yes SETUP_ANSWER_kit_kind=1 SETUP_ANSWER_admin_user=admin SETUP_ANSWER_admin_pw=test-pass-123 \
SETUP_ANSWER_grav_user=admin SETUP_ANSWER_grav_pw=test-pass-123 run start
check "usb-only: a Pi kit is USB stick only by default, with its own compose file" bash -c 'grep -q "^KIT_KIND=usb$" "$0/.env" && grep -q "^COMPOSE_FILE=docker-compose.yml:docker-compose.kit.yml:docker-compose.usbonly.yml$" "$0/.env"' "$A"
check "usb-only: on a Pi the programs take the installing user's number (Pat on a Pi, 30 Oct)" bash -c 'grep -q "^KJ6TTN_UID=$(id -u)$" "$0/.env"' "$A"
check "usb-only: the old web server settings are kept" test -f "$A/data/nginx/nginx.conf.before-usbonly"
check "usb-only: the web server no longer names the website, Pat or File Browser directly" bash -c '! grep -qE "proxy_pass http://(grav|pat|filebrowser):" "$0/data/nginx/nginx.conf" && grep -q "@kit_front" "$0/data/nginx/nginx.conf"' "$A"
check "usb-only: front page with both buttons and the website title" bash -c 'f="$0/data/nginx/httproot/kit-front.html"; grep -q "Send a message now" "$f" && grep -q "Served agency forms" "$f" && ! grep -q SITE_TITLE "$f"' "$A"
check "usb-only, both kinds of form: the home page stays (no jump), no stray GO text" bash -c 'f="$0/data/nginx/httproot/kit-front.html"; ! grep -q "url=/forms" "$f" && ! grep -q "setup.sh puts" "$f"' "$A"
check "usb-only: compose file leaves out the website, Pat, library and controller" python3 -c "
import re,sys; t=open(sys.argv[1]).read()
need=['pat','filebrowser','library_helper','zim_maker','libretranslate','translate','media','noaa','unifi','unifi-db','omada','certbot','cert_helper']
assert all(re.search(r'^  %s: \{profiles: !override \[\"full\"\]\}' % re.escape(n), t, re.M) for n in need), 'missing'
assert not re.search(r'^  (nginx|forms|forms_public|usb_handoff|backup_helper|captive|netwatch|recovery_helper|kit_dns): \{profiles', t, re.M)" "$A/docker-compose.usbonly.yml"
check "usb-only: served agency forms are offered by default" bash -c 'grep -q "^AGENCY_FORMS=yes$" "$0/.env"' "$A"
SETUP_ARCH=aarch64 SETUP_ANSWER_kit=yes SETUP_ANSWER_kit_kind=1 SETUP_ANSWER_forms_offered=1 SETUP_ANSWER_admin_user=admin SETUP_ANSWER_admin_pw=test-pass-123 \
SETUP_ANSWER_grav_user=admin SETUP_ANSWER_grav_pw=test-pass-123 run start
check "usb-only: no communications plan question (no website on that kit)" bash -c '! grep -q "communications plan on the website" "$0"' "$T/out.txt"
check "usb-only, public only: no agency forms, front page has only the family button" bash -c 'f="$0/data/nginx/httproot/kit-front.html"; grep -q "^AGENCY_FORMS=no$" "$0/.env" && grep -q "Send a message now" "$f" && ! grep -q "Served agency forms" "$f" && ! grep -q AGENCY "$f"' "$A"
check "usb-only, public only: the home page opens the message page straight away" grep -q "url=/forms/send" "$A/data/nginx/httproot/kit-front.html"
SETUP_ARCH=aarch64 SETUP_ANSWER_kit=yes SETUP_ANSWER_kit_kind=1 SETUP_ANSWER_forms_offered=2 SETUP_ANSWER_admin_user=admin SETUP_ANSWER_admin_pw=test-pass-123 \
SETUP_ANSWER_grav_user=admin SETUP_ANSWER_grav_pw=test-pass-123 run start
check "forms 2 (served agency only): no welfare form, front page has only the agency button" bash -c 'f="$0/data/nginx/httproot/kit-front.html"; grep -q "^WELFARE_FORMS=no$" "$0/.env" && grep -q "^AGENCY_FORMS=yes$" "$0/.env" && grep -q "Served agency forms" "$f" && ! grep -q "Send a message" "$f" && ! grep -q WELFARE "$f"' "$A"
check "forms 2 (served agency only): the home page opens the agency sign-in straight away" grep -q "url=/forms/\"" "$A/data/nginx/httproot/kit-front.html"
check "the station question says what each choice is" bash -c 'grep -q "What is this station for?" "$0" && grep -q "Public messages (people let family know" "$0"' "$T/out.txt"
rm -f "$A/data/nginx/httproot/kit-front.html"; run usbfront
check "usbfront (the Pi update): front page made again, no questions, web server settings still tolerant" bash -c 'test -f "$0/data/nginx/httproot/kit-front.html" && grep -q "@kit_front" "$0/data/nginx/nginx.conf"' "$A"
SETUP_ARCH=aarch64 SETUP_ANSWER_kit=yes SETUP_ANSWER_kit_kind=2 SETUP_ANSWER_admin_user=admin SETUP_ANSWER_admin_pw=test-pass-123 \
SETUP_ANSWER_grav_user=admin SETUP_ANSWER_grav_pw=test-pass-123 run start
check "usb-only: answering 2 (full kit) goes back to everything" bash -c 'grep -q "^KIT_KIND=full$" "$0/.env" && grep -q "^AGENCY_FORMS=yes$" "$0/.env" && grep -q "^COMPOSE_FILE=docker-compose.yml:docker-compose.kit.yml$" "$0/.env"' "$A"
check "the Pi's kit network: one port, no internet port (files for a one-port Pi)" bash -c 'd=$(mktemp -d) && python3 "$0/setup/kit_network.py" write "$d" --lan1 none --lan2 eth0 >/dev/null && grep -q "addresses: \[192.168.223.1/24\]" "$d/etc/netplan/60-kj6ttn-kit.yaml" && ! grep -q "^    none:" "$d/etc/netplan/60-kj6ttn-kit.yaml"' "$A"

# station limits (31 Oct 2026): call sign 10, title 40, both said when shortened
SETUP_ANSWER_call=kj6ttn/portable SETUP_ANSWER_title="Rancho Simi Community Park Emergency Shelter Information" run station
check "station: call sign cut to 10 and said so" bash -c 'grep -q "^STATION_CALL=KJ6TTN/POR$" "$0/.env" && grep -q "Shortened to 10 characters" "$1"' "$A" "$T/out.txt"
check "station: title cut to 40 and said so; NOCALL wording" bash -c 'grep -q "^SITE_TITLE=" "$0/.env" && [ "$(grep "^SITE_TITLE=" "$0/.env" | cut -d= -f2- | tr -d "\x27\"" | wc -c)" -le 41 ] && grep -q "Shortened to 40 characters" "$1" && grep -q "messages say NOCALL" "$1"' "$A" "$T/out.txt"
check "every typed question says what Enter does" bash -c '! grep -q "Enter keeps it" "$0/setup/setup.sh"' "$A"

check "install-server: the command in the Pi's first start is the same as setup/install-server.sh" python3 -c "
import sys; s=open(sys.argv[1]).read(); b=s.split(\"cat > /usr/local/bin/install-server <<'CMD'\\n\",1)[1].split('\\nCMD\\n',1)[0]+'\\n'
sys.exit(0 if b==open(sys.argv[2]).read() else 1)" "$A/setup/pi-first-start.sh" "$A/setup/install-server.sh"
check "install-server / update-server refuse root and look for the stick" bash -c 'bash -n "$0/setup/install-server.sh" && grep -q "KJ6TTN-PI-INSTALL" "$0/setup/install-server.sh" && grep -q "update.sh\|what=update" "$0/setup/install-server.sh"' "$A"

# the report for a helper: one file, private, scrubbed
echo "SECRET_TEST=0123456789abcdef0123456789abcdef01" >> "$A/.env"
before="$(md5sum "$A/.env" | cut -d' ' -f1)"
run report
check "report: changes nothing (.env the same)" test "$(md5sum "$A/.env" | cut -d' ' -f1)" = "$before"
R="$(ls -t "$HOME"/kj6ttn-setup-logs/report-*.txt 2>/dev/null | head -1)"
check "report: made" test -n "$R"
check "report: private (600)" test "$(stat -c %a "$R" 2>/dev/null)" = 600
check "report: lists setting names" grep -q 'Settings (names only' "$R"
check "report: no passwords, hashes or keys" bash -c '! grep -qE "test-pass-123|pbkdf2:|0123456789abcdef0123456789abcdef" "$0"' "$R"
check "report: includes the setup logs" grep -q 'Setup logs' "$R"

# 11 Nov 2026: Debian 13 / Raspberry Pi OS (a tester's Pi): Docker from Docker's Debian packages, the system is named,
# and "make this computer the network" is not offered (it is written for Ubuntu's netplan).
printf 'PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\nID=debian\nVERSION_CODENAME=trixie\n' > "$T/os-debian"
printf 'PRETTY_NAME="Ubuntu 26.04 LTS"\nID=ubuntu\nID_LIKE=debian\nVERSION_CODENAME=resolute\n' > "$T/os-ubuntu"
mkdir -p "$T/nodocker" && printf '#!/bin/sh\nexit 1\n' > "$T/nodocker/docker" && chmod +x "$T/nodocker/docker"   # "Docker not installed yet"
(cd "$A" && SETUP_OS_RELEASE="$T/os-debian" PATH="$T/nodocker:$PATH" timeout 60 bash setup/setup.sh docker < /dev/null > "$T/deb.txt" 2>&1)
check "Debian: Docker comes from Docker's Debian packages" grep -q 'would install Docker from https://download.docker.com/linux/debian' "$T/deb.txt"
check "Debian: setup says which system it found" grep -q 'System: Debian GNU/Linux 13 (trixie). Tested on Ubuntu 26.04' "$T/deb.txt"
(cd "$A" && SETUP_OS_RELEASE="$T/os-ubuntu" PATH="$T/nodocker:$PATH" timeout 60 bash setup/setup.sh docker < /dev/null > "$T/ubu.txt" 2>&1)
check "Ubuntu: Docker from Docker's Ubuntu packages, and no system note" bash -c 'grep -q "linux/ubuntu" "$0" && ! grep -q "System: " "$0"' "$T/ubu.txt"
(cd "$A" && SETUP_OS_RELEASE="$T/os-debian" timeout 60 bash setup/setup.sh network < /dev/null > "$T/debnet.txt" 2>&1)
check "Debian: making this computer the network is not offered" bash -c 'grep -q "making this computer the network isn.t available yet" "$0" && ! grep -q "kit network now" "$0"' "$T/debnet.txt"

# the terms notice (3 Nov 2026): asked once, recorded; no answer stops with nothing changed; report never asks
check "terms: the answer is recorded in .env" grep -q '^TERMS_ACCEPTED=.*terms 2026.11.2' "$A/.env"
T2="$T/terms"; mkdir -p "$T2" && (cd "$REPO" && tar --exclude=.git --exclude='*/__pycache__' -cf - setup docs docker-compose*.yml) | (cd "$T2" && tar -xf -)
(cd "$T2" && SETUP_ANSWER_terms= timeout 20 bash setup/setup.sh timezone < /dev/null > "$T/terms.txt" 2>&1); rc=$?
check "terms: no answer stops setup, nothing written" bash -c '[ "$0" != 0 ] && grep -q "Stopped. Nothing was installed" "$1" && ! grep -q TERMS_ACCEPTED "$2/.env" 2>/dev/null && ! grep -q "^TIMEZONE=" "$2/.env" 2>/dev/null' "$rc" "$T/terms.txt" "$T2"
check "terms: the notice shows the testing and as-is lines" bash -c 'grep -q "You are responsible for testing it" "$0" && grep -q "as is" "$0" && ! grep -q "\*\*" "$0"' "$T/terms.txt"
(cd "$T2" && SETUP_ANSWER_terms= timeout 20 bash setup/setup.sh report < /dev/null > "$T/terms2.txt" 2>&1)
check "terms: the read-only report never asks" bash -c '! grep -q "Before you install" "$0"' "$T/terms2.txt"
# 8 Nov 2026: already accepted (this version) -> one line, no notice, even for a single stage with no answer
(cd "$A" && SETUP_ANSWER_terms= timeout 20 bash setup/setup.sh updatehelper < /dev/null > "$T/terms3.txt" 2>&1)
check "terms: already accepted -> one line, no notice (updatehelper)" bash -c 'grep -q "Terms already accepted on [0-9]" "$0" && ! grep -q "Before you install" "$0" && ! grep -q "Stopped. Nothing was installed" "$0"' "$T/terms3.txt"
cp "$A/.env" "$T/env.keep"
sed -i 's/^\(TERMS_ACCEPTED=.*(terms \)[0-9.]*)/\12026.11.0)/' "$A/.env"
(cd "$A" && SETUP_ANSWER_terms= timeout 20 bash setup/setup.sh updatehelper < /dev/null > "$T/terms4.txt" 2>&1); rc=$?
check "terms: a new terms version asks again (no answer stops)" bash -c '[ "$0" != 0 ] && grep -q "terms have changed" "$1" && grep -q "Before you install" "$1" && grep -q "Stopped. Nothing was installed" "$1"' "$rc" "$T/terms4.txt"
cp "$T/env.keep" "$A/.env"

echo "== $pass ok, $fail FAIL"
[ "$fail" -eq 0 ]
