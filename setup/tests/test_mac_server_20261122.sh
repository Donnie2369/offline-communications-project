#!/usr/bin/env bash
# Tests for setup/mac-server.sh (22 Nov 2026): an Intel Mac running Ubuntu as a server, in a pretend Mac.
#     bash setup/tests/test_mac_server_20261122.sh
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
S="$REPO/setup/mac-server.sh"
pass=0; fail=0
ok()  { echo "ok   $1"; pass=$((pass+1)); }
bad() { echo "FAIL $1"; fail=$((fail+1)); }
check() { local what="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$what"; else bad "$what"; fi; }
mac() {  # mac <model> [wifi] [smc] [t2deb]: a pretend Mac in a new folder; echoes the folder
    local r; r="$(mktemp -d)"; mkdir -p "$r/sys/class/dmi/id" "$r/sys/class/net/enx001122"
    echo "Apple Inc." > "$r/sys/class/dmi/id/sys_vendor"; echo "$1" > "$r/sys/class/dmi/id/product_name"
    [ "${2:-}" = wifi ] && mkdir -p "$r/sys/class/net/wlp2s0"
    [ "${2:-}" = broadcom ] && echo "02:00.0 Network controller [0280]: Broadcom Inc. BCM43602 [14e4:43ba]" > "$r/lspci.txt"
    [ "${3:-}" = smc ] && mkdir -p "$r/sys/devices/platform/applesmc.768"
    echo "$r"
}
app_with_t2() { local a; a="$(mktemp -d)"; mkdir -p "$a/data/recovery-kit/9-rebuild-this-server/t2-mac-kernel/7.3.5-1" "$a/setup"
    touch "$a/data/recovery-kit/9-rebuild-this-server/t2-mac-kernel/7.3.5-1/linux-image-7.3.5-1-t2-resolute_7.3.5-1_amd64.deb"; echo "$a"; }

echo "== not a Mac"
r="$(mktemp -d)"; mkdir -p "$r/sys/class/dmi/id"; echo "Dell Inc." > "$r/sys/class/dmi/id/sys_vendor"
out="$(MAC_ROOT=$r bash "$S" 2>&1)"
check "a PC: says so and changes nothing" bash -c '[[ "$0" == *"Not a Mac"* ]] && [ ! -e "$1/etc/kj6ttn/mac.txt" ]' "$out" "$r"

echo "== the tested MacBook Pro 2017 (MacBookPro14,2)"
r="$(mac MacBookPro14,2 broadcom smc)"
out="$(MAC_ROOT=$r bash "$S" --check 2>&1)"
check "check: names the Mac as tested" bash -c '[[ "$0" == *"MacBookPro14,2 (tested"* ]]' "$out"
check "check: Broadcom Wi-Fi not working, use the cable" bash -c '[[ "$0" == *"Broadcom"* && "$0" == *"network cable"* ]]' "$out"
check "check: the network cable adapter is seen" bash -c '[[ "$0" == *"Network cable: enx001122"* ]]' "$out"
check "check: changes nothing" bash -c '[ ! -e "$0/etc/kj6ttn/mac.txt" ] && [ ! -e "$0/var/backups/kj6ttn-mac" ] && [[ "$1" == *"nothing changed"* ]]' "$r" "$out"
out="$(MAC_ROOT=$r bash "$S" 2>&1)"
check "apply: lid kept awake (MacBook)" bash -c '[[ "$0" == *"pc-keep-awake.sh"* ]] && [ -e "$1/var/backups/kj6ttn-mac/ran-keep-awake" ]' "$out" "$r"
check "apply: fans get mbpfan" bash -c 'grep -q "apt-get install -y mbpfan" "$1/commands.txt" && grep -q "enable --now mbpfan" "$1/commands.txt" && [[ "$0" == *"fans follow the temperature"* ]] && [ -e "$1/var/backups/kj6ttn-mac/installed-mbpfan" ]' "$out" "$r"
check "apply: no T2 kernel on a 2017 Mac" bash -c '[[ "$0" != *"T2 kernel"* ]]' "$out"
check "apply: writes what it found and the undo list" bash -c 'grep -qx "model=MacBookPro14,2" "$0/etc/kj6ttn/mac.txt" && grep -qx "list=tested" "$0/etc/kj6ttn/mac.txt" && grep -q "mac-server.sh --undo" "$0/var/backups/kj6ttn-mac/UNDO.txt"' "$r"
out="$(MAC_ROOT=$r bash "$S" --undo 2>&1)"
check "undo: removes mbpfan and the lid setting, and the record" bash -c 'grep -q "apt-get remove -y mbpfan" "$1/commands.txt" && [[ "$0" == *"pc-keep-awake.sh --undo"* ]] && [ ! -e "$1/etc/kj6ttn/mac.txt" ] && [ ! -e "$1/var/backups/kj6ttn-mac/installed-mbpfan" ]' "$out" "$r"

echo "== a Mac mini 2014 with working Wi-Fi and mbpfan already there"
r="$(mac Macmini7,1 wifi smc)"; mkdir -p "$r/var/lib/dpkg"; touch "$r/var/lib/dpkg/mbpfan"
out="$(MAC_ROOT=$r bash "$S" 2>&1)"
check "expected list, a desktop: no lid change, power-cut note" bash -c '[[ "$0" == *"expected"* && "$0" != *"pc-keep-awake"* && "$0" == *"after a power cut"* ]]' "$out"
check "Wi-Fi works; mbpfan already installed is left alone" bash -c '[[ "$0" == *"Wi-Fi: wlp2s0 works"* && "$0" == *"mbpfan already installed"* ]] && ! grep -q "apt-get install" "$1/commands.txt" 2>/dev/null' "$out" "$r"

echo "== a T2 MacBook Pro 2019"
r="$(mac MacBookPro16,1 none smc)"
out="$(MAC_APP=/nonexistent MAC_ROOT=$r bash "$S" 2>&1)"
check "T2 with no kernel in the Recovery Kit: says where to get it" bash -c '[[ "$0" == *"T2 kernel"* && "$0" == *"Recovery Kit"* ]] && ! grep -q "dpkg -i" "$1/commands.txt"' "$out" "$r"
a="$(app_with_t2)"
out="$(MAC_APP=$a MAC_ROOT=$r bash "$S" 2>&1)"
check "T2 with the kernel in the Recovery Kit: installs it" bash -c 'grep -q "dpkg -i .*t2-resolute" "$1/commands.txt" && [[ "$0" == *"T2 kernel installed"* ]] && [ -s "$1/var/backups/kj6ttn-mac/installed-t2" ]' "$out" "$r"
out="$(MAC_APP=$a MAC_ROOT=$r bash "$S" --undo 2>&1)"
check "undo leaves the T2 kernel (the keyboard needs it) and says how to remove it" bash -c '[[ "$0" == *"T2 kernel stays"* ]]' "$out"

echo "== an Apple-chip Mac (should never reach here, but says so)"
r="$(mac Mac14,2)"
out="$(MAC_ROOT=$r bash "$S" 2>&1)"
check "Apple chip: points to UTM, changes nothing" bash -c '[[ "$0" == *"UTM"* ]] && [ ! -e "$1/etc/kj6ttn/mac.txt" ]' "$out" "$r"

echo "== $pass ok, $fail FAIL"
[ "$fail" = 0 ]
