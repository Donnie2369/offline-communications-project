#!/usr/bin/env bash
# test_multiplatform.sh - checks for the PC offline install stick and the other-device pieces (31 Oct 2026).
#     bash setup/tests/test_multiplatform.sh
# Everything happens in a throwaway folder: a copy of the server files, a pretend QTH Recovery Kit, pretend
# programs (random bytes standing in for Docker images), a folder standing in for the USB stick, and a folder
# standing in for the new computer's home.  No Docker, no sudo, nothing outside the throwaway folder.
# NOT covered here (needs real hardware): Docker's packages really installing, programs really loading, setup's
# questions on a real PC, anything on Windows.
set -uo pipefail
export GET_SERVER_UNCHECKED="INSTALL UNCHECKED"   # 25 Dec 2026: these stand-in releases are not signed (test_first_install_signature has that)
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
T="$(mktemp -d)"; [ -n "${KEEP:-}" ] && echo "kept: $T" || trap 'rm -rf "$T"' EXIT
ok=0; bad=0
pass() { echo "  ok    $*"; ok=$((ok+1)); }
flunk() { echo "  FAIL  $*"; bad=$((bad+1)); }
check() { local what=$1; shift; if "$@" >/dev/null 2>&1; then pass "$what"; else flunk "$what"; fi; }

echo "== shellcheck (warnings and errors)"
SC="setup/make-pc-stick.sh setup/make-pi-stick.sh setup/make-device-folders.sh setup/stick-install.sh setup/stick-update.sh setup/stick-commands.sh setup/pc-keep-awake.sh setup/save-images-arm64.sh setup/pi-first-start.sh"
if command -v shellcheck >/dev/null; then
    for f in $SC; do check "shellcheck $f" shellcheck -S warning "$REPO/$f"; done
else echo "  (shellcheck not installed: pip install shellcheck-py)"; fi
for f in $SC setup/setup.sh; do check "bash -n $f" bash -n "$REPO/$f"; done
check "python: pi-images-fresh.py compiles" python3 -m py_compile "$REPO/setup/pi-images-fresh.py"

echo "== a pretend QTH with a PC set of programs (in $T)"
Q="$T/qth"; mkdir -p "$Q"
( cd "$REPO" && tar cf - --exclude=.git --exclude='./data' --exclude='./setup/packages' . ) | tar xf - -C "$Q"
export HOME="$T/home"; mkdir -p "$HOME"
INST="$Q/data/recovery-kit/9-rebuild-this-server/Install_a_new_server"; mkdir -p "$INST"
( cd "$T" && mkdir -p src && cp -a "$Q/." src/auxcomm-test/ 2>/dev/null; rm -rf src/auxcomm-test/data; tar czf "$INST/server-files.tar.gz" -C src auxcomm-test )
cp "$REPO/setup/get-server.sh" "$INST/"
SET="$HOME/.cache/kj6ttn-amd64/out"; mkdir -p "$SET"
for n in auxcomm-forms_latest nginx_1.31-alpine auxcomm-usb_handoff_latest; do head -c 300000 /dev/urandom > "$SET/$n.tar"; done
printf 'auxcomm-forms_latest.tar\twinlink_forms\nauxcomm-usb_handoff_latest.tar\tusb_handoff\n' > "$T/builds.tsv"
( cd "$Q" && python3 setup/pi-images-fresh.py write "$T/builds.tsv" "$SET/BUILT.txt" >/dev/null )
( cd "$SET" && sha256sum ./*.tar > SHA256SUMS )
DEBS="$T/debs"; mkdir -p "$DEBS"; echo fake > "$DEBS/docker-ce_1_amd64.deb"; echo | gzip > "$DEBS/Packages.gz"
echo "26.04 resolute" > "$DEBS/UBUNTU-VERSION"
echo "docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin avahi-daemon libnss-mdns dnsmasq-base chrony tmux" > "$DEBS/WANTED"
STICK="$T/stick"
# 8 Nov 2026: the pretend QTH's serial, which the stick carries as MADE-ON (the family tree).
mkdir -p "$Q/data/forms/submissions/manager/hub"
echo '{"install_id": "in_00112233aabbccdd", "installed_at": "2026-11-01"}' > "$Q/data/forms/submissions/manager/hub/install.json"
mk() { ( cd "$Q" && MAKE_STICK_TEST=1 MAKE_STICK_TARGET="$STICK" MAKE_STICK_DEBS="$DEBS" bash setup/make-pc-stick.sh "$@" ) > "$T/mk.out" 2>&1; }

echo "== make-pc-stick.sh"
mk --check; rc=$?
check "--check says it can be made" grep -q 'Check done: the stick can be made' "$T/mk.out"
[ $rc = 0 ] && pass "--check exit 0" || flunk "--check exit 0 ($rc)"
[ ! -d "$STICK/KJ6TTN-PC-INSTALL" ] && pass "--check wrote nothing to the stick" || flunk "--check wrote nothing to the stick"
mk; rc=$?
[ $rc = 0 ] && pass "made the stick (exit 0)" || { flunk "made the stick (exit $rc)"; tail -20 "$T/mk.out"; }
P="$STICK/KJ6TTN-PC-INSTALL"
for f in install.sh update.sh stick-commands.sh STICK-KIND START-HERE.txt SHA256SUMS SHA256SUMS.top server/server-files.tar.gz server/get-server.sh docker-debs/Packages.gz programs/BUILT.txt programs/auxcomm-forms_latest.tar; do
    check "stick has $f" test -f "$P/$f"
done
check "STICK-KIND says pc" grep -q '^pc amd64' "$P/STICK-KIND"
check "MADE-ON carries the making station's serial" grep -qx 'serial=in_00112233aabbccdd' "$P/MADE-ON"
check "START-HERE has the short mount line" grep -q 'sudo mount -L KJ6TTN /mnt' "$P/START-HERE.txt"
check "every file on the stick matches its fingerprint" sh -c "cd '$P' && sha256sum -c --quiet SHA256SUMS && sha256sum -c --quiet SHA256SUMS.top"
check "install.sh on the stick is stick-install.sh" cmp -s "$P/install.sh" "$REPO/setup/stick-install.sh"
check "no windows folder unless asked" test ! -d "$P/windows"
mk; check "a second run copies nothing again" sh -c "! grep -q 'auxcomm-forms_latest.tar (' '$T/mk.out'"
mk --windows
check "--windows adds the Windows scripts" test -f "$P/windows/Install-KJ6TTN.ps1"
check "--windows: INSTALL.cmd on the stick" test -f "$P/windows/INSTALL.cmd"
check "--windows: fingerprints still all match" sh -c "cd '$P' && sha256sum -c --quiet SHA256SUMS"
# 13 Dec 2026: files an earlier version left behind are taken off (the QTH's folders kept hundreds from November)
echo old > "$P/programs/old-program_2026-11.tar"; echo old > "$P/server/old-install-step.sh"
mk --windows
check "an earlier version's leftover files are taken off" sh -c "test ! -e '$P/programs/old-program_2026-11.tar' && test ! -e '$P/server/old-install-step.sh'"
check "and it says how many" grep -q 'took off 2 file(s) left from an earlier version' "$T/mk.out"
check "this run's files stay" test -f "$P/programs/auxcomm-forms_latest.tar"
check "the fingerprint list doesn't name the old files" sh -c "! grep -q 'old-program_2026-11' '$P/SHA256SUMS'"
check "fingerprints still match after the clean-up" sh -c "cd '$P' && sha256sum -c --quiet SHA256SUMS"
echo "# changed" >> "$Q/winlink_forms/app.py" 2>/dev/null || echo "# changed" >> "$(find "$Q/winlink_forms" -name '*.py' | head -1)"
mk; rc=$?
[ $rc != 0 ] && pass "refuses programs older than the code" || flunk "refuses programs older than the code"
check "says which program is stale" grep -q 'auxcomm-forms_latest.tar (the code in winlink_forms changed' "$T/mk.out"
( cd "$Q" && python3 setup/pi-images-fresh.py write "$T/builds.tsv" "$SET/BUILT.txt" >/dev/null )
touch "$SET/BUILDING"; mk; rc=$?
[ $rc != 0 ] && pass "refuses a PC set that is still being made (BUILDING)" || flunk "refuses a PC set that is still being made"
rm -f "$SET/BUILDING"
cp -a "$INST/server-files.tar.gz" "$T/sf.keep"; ( cd "$T" && mkdir -p old/a/setup && touch old/a/docker-compose.yml && tar czf "$INST/server-files.tar.gz" -C old a )
mk; rc=$?
[ $rc != 0 ] && pass "refuses server files without the PC pieces" || flunk "refuses server files without the PC pieces"
check "and says to refresh Install a new server" grep -q 'older than the PC stick work' "$T/mk.out"
cp -a "$T/sf.keep" "$INST/server-files.tar.gz"
KI="$Q/data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images"; mkdir -p "$KI/Raspberry_Pi_arm64"
head -c 1000 /dev/urandom > "$KI/auxcomm-forms_latest.tar"; head -c 1000 /dev/urandom > "$KI/Raspberry_Pi_arm64/pi-only.tar"
( cd "$Q" && MAKE_STICK_TEST=1 MAKE_STICK_TARGET="$T/stick2" MAKE_STICK_DEBS="$DEBS" bash setup/make-pc-stick.sh --kit-images ) > "$T/mk2.out" 2>&1
check "--kit-images: made from the Recovery Kit copy" cmp -s "$T/stick2/KJ6TTN-PC-INSTALL/programs/auxcomm-forms_latest.tar" "$KI/auxcomm-forms_latest.tar"
check "--kit-images: says it may be older" grep -q 'may be missing' "$T/mk2.out"
check "--kit-images: the Pi set is not copied" test ! -e "$T/stick2/KJ6TTN-PC-INSTALL/programs/pi-only.tar"

# 3 Nov 2026: --folder writes the same install folder into a folder on the server (the Recovery Kit device folders)
( cd "$Q" && MAKE_STICK_TEST=1 MAKE_STICK_TARGET="$T/unused" MAKE_STICK_DEBS="$DEBS" bash setup/make-pc-stick.sh --kit-images --folder "$T/devfolder/2 - Add contents to USB drive" ) > "$T/mk3.out" 2>&1
check "--folder: install folder made in a folder with spaces in its name" test -f "$T/devfolder/2 - Add contents to USB drive/KJ6TTN-PC-INSTALL/START-HERE.txt"
check "--folder: its files read back OK" grep -q 'every file matches' "$T/mk3.out"
check "--folder: says to copy the folder onto a stick named KJ6TTN" grep -q 'named KJ6TTN' "$T/mk3.out"
check "--folder: START-HERE uses the stick's name (mount -L KJ6TTN)" grep -q 'mount -L KJ6TTN' "$T/devfolder/2 - Add contents to USB drive/KJ6TTN-PC-INSTALL/START-HERE.txt"
check "--folder: no stick was looked for" test ! -e "$T/unused"
check "--folder: the programs are links to the saved copy, not second copies" test "$T/devfolder/2 - Add contents to USB drive/KJ6TTN-PC-INSTALL/programs/auxcomm-forms_latest.tar" -ef "$KI/auxcomm-forms_latest.tar"

echo "== make-device-folders.sh (pretend Recovery Kit)"
DK="$T/dkit"; mkdir -p "$DK/9-rebuild-this-server/Install_a_new_server" "$DK/1-operating-systems/Ubuntu_Server_LTS" "$DK/1-operating-systems/Raspberry_Pi_Imager" "$DK/2-rescue-tools/Rufus"
for f in vendor-data pi-first-start.sh server-files.tar.gz; do echo "x $f" > "$DK/9-rebuild-this-server/Install_a_new_server/$f"; done
echo iso > "$DK/1-operating-systems/Ubuntu_Server_LTS/ubuntu-26.04-live-server-amd64.iso"
echo exe > "$DK/1-operating-systems/Raspberry_Pi_Imager/imager_2.0.exe"; echo r > "$DK/2-rescue-tools/Rufus/rufus-4.9.exe"; echo rp > "$DK/2-rescue-tools/Rufus/rufus-4.9p.exe"
( cd "$Q" && DEVICE_FOLDERS_TEST=1 DEVICE_FOLDERS_KIT="$DK" bash setup/make-device-folders.sh ) > "$T/df.out" 2>&1; rc=$?
[ $rc = 0 ] && pass "device folders made (exit 0)" || { flunk "device folders made (exit $rc)"; tail -15 "$T/df.out"; }
DO="$DK/9-rebuild-this-server/Install_on_each_device"
check "Pi: 1 Write to SD card holds the Imager" test -f "$DO/Raspberry Pi 5/1 - Write to SD card/imager_2.0.exe"
check "Pi: 2 Add contents to SD card holds vendor-data" test -f "$DO/Raspberry Pi 5/2 - Add contents to SD card/vendor-data"
check "Pi: missing Pi system named in its READ ME FIRST" grep -q 'NOT HERE YET: Ubuntu Server for Raspberry Pi' "$DO/Raspberry Pi 5/READ ME FIRST.txt"
check "PC: 1 Write to USB drive holds the Ubuntu installer and the portable Rufus (24 Dec 2026: as the guides say)" test -f "$DO/PC or laptop (Intel or AMD)/1 - Write to USB drive (Ubuntu installer)/rufus-4.9p.exe"
check "Windows folder links the PC files (same file, no extra room)" test "$DO/Windows laptop (keeps Windows)/Add contents to USB drive/KJ6TTN-PC-INSTALL/START-HERE.txt" -ef "$DO/PC or laptop (Intel or AMD)/2 - Add contents to USB drive/KJ6TTN-PC-INSTALL/START-HERE.txt"
check "READ ME FIRST files open in Notepad (Windows line ends)" grep -q $'\r$' "$DO/READ ME FIRST.txt"
( cd "$Q" && DEVICE_FOLDERS_TEST=1 DEVICE_FOLDERS_KIT="$DK" bash setup/make-device-folders.sh ) > "$T/df2.out" 2>&1
check "a second run works too" grep -q '7 OK, 0 FAIL' "$T/df2.out"
# 3 Nov (first real run): the Recovery Kit path is relative on a real server; the checks must still pass, and only
# the newest Etcher goes into the device folder
mkdir -p "$Q/data/recovery-kit" && cp -a "$DK/." "$Q/data/recovery-kit/"
mkdir -p "$Q/data/recovery-kit/2-rescue-tools/balenaEtcher" && echo a > "$Q/data/recovery-kit/2-rescue-tools/balenaEtcher/balenaEtcher-2.1.8.Setup.exe" && echo b > "$Q/data/recovery-kit/2-rescue-tools/balenaEtcher/balenaEtcher-2.1.9.Setup.exe"
( cd "$Q" && DEVICE_FOLDERS_TEST=1 bash setup/make-device-folders.sh ) > "$T/df4.out" 2>&1
check "relative Recovery Kit path: all checks pass" grep -q '7 OK, 0 FAIL' "$T/df4.out"
check "only the newest balenaEtcher in the PC folder" sh -c "ls '$Q/data/recovery-kit/9-rebuild-this-server/Install_on_each_device/PC or laptop (Intel or AMD)/1 - Write to USB drive (Ubuntu installer)' | grep -c Etcher | grep -qx 1"
rm -rf "$DO/Chromebook/2 - Add contents to USB drive/.linked-copy"
( cd "$Q" && DEVICE_FOLDERS_TEST=1 DEVICE_FOLDERS_KIT="$DK" bash setup/make-device-folders.sh ) > "$T/df3.out" 2>&1
check "a folder it didn't make is left alone (stops, nothing removed)" grep -q 'is not a linked copy made by this script' "$T/df3.out"
check "... and its files are still there" test -f "$DO/Chromebook/2 - Add contents to USB drive/KJ6TTN-PC-INSTALL/START-HERE.txt"

echo "== stick-install.sh (install.sh on the stick) into a pretend new computer"
D="$T/newpc/docker/auxcomm"
inst() { STICK_TEST=1 STICK_TEST_DEST="$D" "$@" bash "$P/install.sh" > "$T/in.out" 2>&1; }
inst env; rc=$?
[ $rc = 0 ] && pass "install ran to the end (exit 0)" || { flunk "install ran to the end (exit $rc)"; tail -20 "$T/in.out"; }
check "says 7 steps" grep -q '^7/7 ' "$T/in.out"
check "server files unpacked" test -f "$D/docker-compose.yml"
check "setup.sh there" test -f "$D/setup/setup.sh"
check ".env says no internet" grep -qx 'INTERNET_UNMETERED=no' "$D/.env"
check ".env is private (600)" test "$(stat -c %a "$D/.env")" = 600
IMG="$D/data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images"
check "PC programs in the top images folder (where setup.sh looks on Intel/AMD)" cmp -s "$IMG/auxcomm-forms_latest.tar" "$SET/auxcomm-forms_latest.tar"
check "BUILT.txt copied too" test -f "$IMG/BUILT.txt"
check "not in the Pi folder" test ! -d "$IMG/Raspberry_Pi_arm64"
check "Recovery Kit Install a new server filled" test -f "$D/data/recovery-kit/9-rebuild-this-server/Install_a_new_server/server-files.tar.gz"
check "would start setup in tmux" grep -q "would start setup now in tmux" "$T/in.out"
OJ="$D/data/forms/submissions/manager/hub/origin.json"
check "origin.json: installed from a USB stick" python3 -c "import json,sys; o=json.load(open('$OJ')); sys.exit(o['method']!='usb-stick')"
check "origin.json: made from the station that made the stick" python3 -c "import json,sys; o=json.load(open('$OJ')); sys.exit(o['parent']!='in_00112233aabbccdd')"
check "origin.json has a time" python3 -c "import json,sys; o=json.load(open('$OJ')); sys.exit(not o['at'].startswith('20'))"
inst env; check "second run: files already there" grep -q 'already there (from this stick)' "$T/in.out"
check "second run: no program copied again" sh -c "! grep -q 'Program 1 of' '$T/in.out'"
inst env STICK_TEST_ARCH=aarch64; rc=$?
[ $rc != 0 ] && pass "a Pi refuses the PC stick" || flunk "a Pi refuses the PC stick"
check "and says to use the Pi stick" grep -q 'Use the Pi stick' "$T/in.out"
touch -d '+2 days' "$P/SHA256SUMS"
inst env; rc=$?
[ $rc != 0 ] && pass "a clock earlier than the stick stops it" || flunk "a clock earlier than the stick stops it"
check "and says how to set the clock" grep -q 'sudo date -s' "$T/in.out"
touch -d '-1 minute' "$P/SHA256SUMS"
# 24 Dec 2026 (Trailer, 7 h fast): the clock is shown and checked against a phone every time
inst env STICK_TEST_NOW="$(date -d '2026-12-24 04:13 UTC' +%s)" STICK_ANSWER_clock=20:12 TZ_FORCE=1; rc=$?
check "the clock is shown, in the parent station's time zone when this one has none" grep -q 'Clock: .*(' "$T/in.out"
check "the stick carries the parent's version, name, link address and time zone" sh -c "grep -q '^version=' '$P/MADE-ON' && grep -q '^name=' '$P/MADE-ON' && grep -q '^timezone=' '$P/MADE-ON' && grep -q '^link=' '$P/MADE-ON'"
check "a phone time typed (20:12) is set, on the nearest date" grep -q 'would set the clock to ... 2[34] Dec 2026 20:12\|would set the clock to .* 2[34] Dec 2026 20:12' "$T/in.out"
cp -p "$P/MADE-ON" "$T/made-on.keep"; echo "timezone=America/Los_Angeles" >> "$P/MADE-ON"
inst env STICK_TEST_TZ=Etc/UTC STICK_TEST_NOW="$(date -d '2026-12-24 04:13 UTC' +%s)" STICK_ANSWER_clock=20:12
check "a new install on Etc/UTC: the phone's time is read in the parent's zone (the Trailer, California)" grep -q 'would set the clock to .* 23 Dec 2026 20:12 America/Los_Angeles' "$T/in.out"
cp -p "$T/made-on.keep" "$P/MADE-ON"
inst env STICK_ANSWER_clock=soon; check "a time it can't read: the clock is left, and it says where to set it later" grep -q "wasn't a time I could read" "$T/in.out"
cp -a "$P/programs/nginx_1.31-alpine.tar" "$T/keep.tar"; echo x >> "$P/programs/nginx_1.31-alpine.tar"
inst env; rc=$?
[ $rc != 0 ] && pass "a damaged file on the stick stops it" || flunk "a damaged file on the stick stops it"
check "before anything is changed (step 2)" grep -q 'a file on the stick is damaged' "$T/in.out"
cp -a "$T/keep.tar" "$P/programs/nginx_1.31-alpine.tar"

echo "== stick-update.sh (update.sh on the stick)"
echo "MARKER=keep-me" >> "$D/.env"
echo "# a local change" >> "$D/setup/setup.sh"
STICK_TEST=1 STICK_TEST_DEST="$D" bash "$P/update.sh" > "$T/up.out" 2>&1; rc=$?
[ $rc = 0 ] && pass "update ran (exit 0)" || { flunk "update ran (exit $rc)"; tail -20 "$T/up.out"; }
check "the changed file was put back from the stick" sh -c "! grep -q 'a local change' '$D/setup/setup.sh'"
U="$(ls -d "$D.updates"/*/ | tail -1)"
check "the old file kept in before/" grep -q 'a local change' "$U/before/setup/setup.sh"
check "files.txt lists it" grep -qx "$(printf 'replaced\tsetup/setup.sh')" "$U/files.txt"
check ".env left alone" grep -qx 'MARKER=keep-me' "$D/.env"

echo "== stick-commands.sh (install-server / update-server)"
W="$T/wslmnt"; mkdir -p "$W/e"; ln -s "$P" "$W/e/KJ6TTN-PC-INSTALL"
check "finds the PC stick as a Windows drive letter" sh -c "STICK_FIND_ONLY=1 STICK_WSL_ROOT='$W' bash '$REPO/setup/stick-commands.sh' | grep -q 'found: $W/e/KJ6TTN-PC-INSTALL/install.sh'"
mkdir -p "$T/upd"; ln -sf "$REPO/setup/stick-commands.sh" "$T/upd/update-server"
check "update-server looks for update.sh" sh -c "STICK_FIND_ONLY=1 STICK_WSL_ROOT='$W' bash '$T/upd/update-server' | grep -q 'update.sh'"
check "a Pi does not take the PC stick" sh -c "! STICK_FIND_ONLY=1 STICK_TEST_ARCH=aarch64 STICK_WSL_ROOT='$W' bash '$REPO/setup/stick-commands.sh' >/dev/null"

echo "== pc-keep-awake.sh"
K="$T/root"
KEEPAWAKE_ROOT="$K" bash "$REPO/setup/pc-keep-awake.sh" > "$T/ka.out" 2>&1
check "lid setting written" grep -qx 'HandleLidSwitch=ignore' "$K/etc/systemd/logind.conf.d/kj6ttn-keep-awake.conf"
check "UNDO.txt written" test -f "$K/var/backups/kj6ttn-keep-awake/UNDO.txt"
check "sleep modes switched off (test)" grep -q 'sleep modes switched off' "$T/ka.out"
KEEPAWAKE_ROOT="$K" bash "$REPO/setup/pc-keep-awake.sh" --undo > "$T/ka.out" 2>&1
check "--undo removes the lid setting" test ! -f "$K/etc/systemd/logind.conf.d/kj6ttn-keep-awake.conf"
check "--undo keeps a copy" sh -c "ls '$K/var/backups/kj6ttn-keep-awake/' | grep -q removed"

echo "== Windows files (read only: there is no PowerShell here)"
for f in INSTALL.cmd UNDO.cmd Install-KJ6TTN.ps1 Start-KJ6TTN.ps1 Undo-KJ6TTN.ps1 START-HERE-WINDOWS.txt; do check "windows/$f exists" test -f "$REPO/windows/$f"; done
check ".cmd files have Windows line ends" grep -q $'\r$' "$REPO/windows/INSTALL.cmd"
check "no password is written to a file by the Windows scripts" sh -c "! grep -niE 'password *=|ConvertFrom-SecureString|Set-Content.*pass' '$REPO'/windows/*.ps1"

echo "== $ok ok, $bad FAIL"
[ $bad = 0 ]
