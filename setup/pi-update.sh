#!/usr/bin/env bash
# update.sh on the "Pi offline install stick" (setup/pi-update.sh in the project; made by make-pi-stick.sh, 31 Oct 2026).
# Brings an INSTALLED Raspberry Pi server up to the stick: the server's files and the programs that changed.
# No questions, no reinstall: your answers, accounts, messages, location and network stay exactly as they are.
#     sudo mount /dev/sda1 /mnt
#     bash /mnt/KJ6TTN-PI-INSTALL/update.sh
# Five steps, about 5 to 10 minutes; a line always shows what it is doing.  The stick is only read.
# Every file it replaces is kept first in ~/kj6ttn-updates/<time>/before, with UNDO.txt.
set -uo pipefail
S="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
DEST="$HOME/docker/auxcomm"
IMG_REL=data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images/Raspberry_Pi_arm64
INST_REL=data/recovery-kit/9-rebuild-this-server/Install_a_new_server
STAMP="$(date +%Y%m%d-%H%M%S)"
U="$HOME/kj6ttn-updates/$STAMP"; BK="$U/before"
mkdir -p "$BK" && chmod 700 "$HOME/kj6ttn-updates"
LOG="$U/update.log"
say()  { echo "$*" | tee -a "$LOG"; }
fail() { say ""; say "STOPPED: $*"; say "(The log: $LOG)"; exit 1; }
busy() {  # busy "label" EST_SECONDS cmd... : a moving line while it works
    local label=$1 est=$2; shift 2; local t0=$SECONDS spin='|/-\' i=0 rc out; out="$(mktemp)"
    "$@" >"$out" 2>&1 </dev/null & local pid=$!
    while kill -0 $pid 2>/dev/null; do
        local el=$((SECONDS-t0)) h="usually about $(( (est+59)/60 )) min"; [ "$est" -lt 60 ] && h="usually about $est s"
        [ $el -gt $((est*2+10)) ] && h="taking longer than usual, still working"
        printf '\r\033[K   %s %d:%02d (%s)  %s' "${spin:i++%4:1}" $((el/60)) $((el%60)) "$h" "$label"; sleep 0.25
    done
    wait $pid; rc=$?; printf '\r\033[K'; cat "$out" >>"$LOG"
    if [ $rc = 0 ]; then say "   ok  $label   $(( (SECONDS-t0)/60 )):$(printf %02d $(( (SECONDS-t0)%60 )))"
    else say "   FAILED  $label"; tail -5 "$out" | sed 's/^/      /' | tee -a "$LOG"; fi
    rm -f "$out"; return $rc
}
say "== KJ6TTN server: update from the stick, $(hostname), $(date '+%Y-%m-%d %H:%M') =="
say "5 steps, about 5 to 10 minutes.  Nothing you set up changes; old files are kept in $BK"

say ""
say "1/5 Checking (a few seconds)"
[ "$(id -u)" != 0 ] || fail "run it as your own user, without sudo in front:   bash $0"
case "$(uname -m)" in aarch64|arm64) ;; *) fail "this stick is for a Raspberry Pi (arm64); this computer is $(uname -m).";; esac
[ -f "$DEST/.env" ] && [ -f "$DEST/docker-compose.yml" ] || fail "no installed server in $DEST.  For a new Pi use:   bash $S/install.sh"
for f in SHA256SUMS server/server-files.tar.gz; do [ -f "$S/$f" ] || fail "the stick is missing $f (make it again on the QTH)"; done
docker info >/dev/null 2>&1 || fail "Docker is not answering for $(id -un).  Sign out and in, then run this again."
made=$(stat -c %Y "$S/SHA256SUMS")
if [ "$(date +%s)" -lt "$made" ]; then
    say "   The clock is wrong: it says $(date '+%d %b %Y %H:%M'), but this stick was made $(date -d "@$made" '+%d %b %Y %H:%M')."
    say "   Set it now:   sudo setup     (answer n at the date question and type the time)"
    fail "the clock needs setting first.  Then run this again:   bash $0"
fi
say "   ok  server in $DEST, stick made $(date -d "@$made" '+%d %b %H:%M')"

say ""
gb=$(( $(du -sb "$S" | cut -f1) / 1000000000 ))
say "2/5 Checking every file on the stick ($gb GB; nothing is changed yet)"
busy "Checking the stick's fingerprints" $(( gb*20 + 10 )) sh -c "cd '$S' && sha256sum -c --quiet SHA256SUMS" \
    || fail "a file on the stick is damaged.  Make the stick again on the QTH (or use the spare).  Nothing changed."

say ""
say "3/5 The server's files (only the ones that changed; settings, accounts and data are never touched)"
NEW="$(mktemp -d)"
tar xzf "$S/server/server-files.tar.gz" -C "$NEW" || fail "the server's files could not be unpacked; nothing changed"
top="$(find "$NEW" -mindepth 1 -maxdepth 2 -name docker-compose.yml -printf '%h\n' | head -1)"
[ -n "$top" ] && [ -f "$top/setup/setup.sh" ] || fail "the stick's server files look wrong; nothing changed"
python3 - "$top" "$DEST" "$BK" > "$U/files.txt" <<'PY' || fail "could not compare the server's files; nothing changed"
import filecmp, os, shutil, sys
new, dest, bk = sys.argv[1:4]
# Never touched: settings (.env files), data, logs, anything Docker or setup made on this Pi.
KEEP_TOP = {'.env', 'data'}
changed = added = 0
for root, dirs, files in os.walk(new):
    rel_root = os.path.relpath(root, new)
    if rel_root == '.':
        dirs[:] = [d for d in dirs if d not in KEEP_TOP]
    dirs[:] = [d for d in dirs if d not in ('__pycache__',)]
    for name in files:
        if name == '.env' or name.startswith('.env.'):
            continue
        rel = os.path.normpath(os.path.join(rel_root, name))
        src, dst = os.path.join(new, rel), os.path.join(dest, rel)
        if os.path.isfile(dst) and filecmp.cmp(src, dst, shallow=False):
            continue
        if os.path.isfile(dst):
            os.makedirs(os.path.dirname(os.path.join(bk, rel)), exist_ok=True)
            shutil.copy2(dst, os.path.join(bk, rel))
            print('replaced\t' + rel); changed += 1
        else:
            print('added\t' + rel); added += 1
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
sys.stderr.write('%d replaced, %d new\n' % (changed, added))
PY
nrep=$(grep -c '^replaced' "$U/files.txt"); nadd=$(grep -c '^added' "$U/files.txt")
say "   ok  $nrep replaced, $nadd new (list: $U/files.txt)"
mkdir -p "$DEST/$INST_REL" && cp -p "$S/server"/* "$DEST/$INST_REL/" 2>/dev/null
sha256sum "$S/server/server-files.tar.gz" | cut -c1-16 > "$DEST/.pi-stick-files"   # install.sh then knows it is current
# 31 Oct 2026: the one-word commands install-server / update-server and the newest "sudo setup" (asks sudo once).
if ! cmp -s "$DEST/setup/install-server.sh" /usr/local/bin/install-server 2>/dev/null || ! cmp -s "$DEST/setup/pi-first-start.sh" /usr/local/bin/setup 2>/dev/null; then
    say "   The Pi's own commands (setup, install-server, update-server) need sudo once:"
    if sudo install -m 755 "$DEST/setup/install-server.sh" /usr/local/bin/install-server && sudo ln -sf install-server /usr/local/bin/update-server \
       && sudo install -m 755 "$DEST/setup/pi-first-start.sh" /usr/local/bin/setup; then
        say "   ok  next time a newer stick only needs:   update-server"
    else say "   NOTE  not done (no sudo); the server still updates"; fi
fi
# 31 Oct 2026: the Restart / Shut down card's helper (host/power), with the same sudo.
if [ -f "$DEST/host/power/kj6ttn-power" ] && ! cmp -s "$DEST/host/power/kj6ttn-power" /usr/local/lib/kj6ttn/kj6ttn-power 2>/dev/null; then
    say "   The Restart / Shut down helper needs sudo once:"
    pdata="$(readlink -f "$DEST/data")"
    if sudo install -D -m 755 "$DEST/host/power/kj6ttn-power" /usr/local/lib/kj6ttn/kj6ttn-power \
       && ( for u in "$DEST"/host/power/systemd/*; do sed "s#@DATA@#$pdata#g" "$u" | sudo tee "/etc/systemd/system/$(basename "$u")" >/dev/null || exit 1; done ) \
       && sudo mkdir -p "$pdata/forms/submissions/manager/power/requests" \
       && echo "installed $(date -u +%Y-%m-%dT%H:%M:%SZ) by update.sh" | sudo tee "$pdata/forms/submissions/manager/power/helper.txt" >/dev/null \
       && sudo systemctl daemon-reload && sudo systemctl enable --now kj6ttn-power.path kj6ttn-power.timer >/dev/null 2>&1; then
        say "   ok  Restart / Shut down card ready (System tab, admins)"
    else say "   NOTE  the Restart / Shut down helper was not installed; the server still updates"; fi
fi
# 3 Nov 2026: save the time to disk every 5 minutes, so an unplugged Pi (no clock battery) doesn't wake at 27 Jul.
if [ -f "$DEST/host/clocksave/kj6ttn-clocksave" ] && ! cmp -s "$DEST/host/clocksave/kj6ttn-clocksave" /usr/local/lib/kj6ttn/kj6ttn-clocksave 2>/dev/null; then
    say "   The clock saver needs sudo once:"
    if sudo install -D -m 755 "$DEST/host/clocksave/kj6ttn-clocksave" /usr/local/lib/kj6ttn/kj6ttn-clocksave \
       && ( for u in "$DEST"/host/clocksave/systemd/*; do sudo install -m 644 "$u" "/etc/systemd/system/$(basename "$u")" || exit 1; done ) \
       && sudo systemctl daemon-reload && sudo /usr/local/lib/kj6ttn/kj6ttn-clocksave save \
       && sudo systemctl enable kj6ttn-clockrestore.service >/dev/null 2>&1 && sudo systemctl start kj6ttn-clockrestore.service \
       && sudo systemctl enable --now kj6ttn-clocksave.timer >/dev/null 2>&1; then
        say "   ok  the time is saved every 5 minutes; after an unplug the clock comes back near the right date"
    else say "   NOTE  the clock saver was not installed; the server still updates"; fi
fi
# 3 Nov 2026: tell Samsung (Android 11+) phones where the welcome pop-up is (DHCP option 114), as setup now does.
DHCPC=/etc/kj6ttn/dnsmasq-dhcp.conf
if [ -f "$DHCPC" ] && ! grep -q ',114,' "$DHCPC"; then
    say "   The Wi-Fi sign-in hint for phones needs sudo once:"
    sudo cp -a "$DHCPC" "$DHCPC.before-20261103" 2>/dev/null
    if sudo sed -i '/^dhcp-option=tag:info,option:domain-search,kit$/a dhcp-option=tag:info,114,"https://kj6ttn.com/captive/api"\ndhcp-option=tag:calling,114,"https://kj6ttn.com/captive/api"' "$DHCPC" \
       && grep -q 'tag:calling,114' "$DHCPC" && sudo systemctl restart kj6ttn-kit-dhcp; then
        say "   ok  phones are told where the sign-in page is (old setting kept as $DHCPC.before-20261103)"
    else sudo cp -a "$DHCPC.before-20261103" "$DHCPC" 2>/dev/null; say "   NOTE  the Wi-Fi hint was not added; the server still updates"; fi
fi
rm -rf "$NEW"

say ""
cd "$DEST" || fail "no $DEST"
used="$(docker compose config --images 2>/dev/null | sed 's#/#_#g; /:/!s#$#:latest#; s#:#_#g; s#$#.tar#' | sort -u)"
mkdir -p "$DEST/$IMG_REL"
todo=()
for f in "$S/pi-programs"/*.tar; do
    [ -f "$f" ] || continue; b=$(basename "$f")
    echo "$used" | grep -qxF "$b" || continue                    # a program this kit doesn't run
    t="$DEST/$IMG_REL/$b"
    [ -f "$t" ] && cmp -s "$f" "$t" && continue                   # the same program as before
    todo+=("$b")
done
say "4/5 The programs: ${#todo[@]} changed (of the ones this kit runs)"
: > "$U/images-before.txt"
for t in $(docker compose config --images 2>/dev/null | sort -u); do
    id=$(docker image inspect -f '{{.Id}}' "$t" 2>/dev/null) && printf '%s\t%s\n' "$t" "$id" >> "$U/images-before.txt"
done
k=0
for b in "${todo[@]}"; do
    k=$((k+1)); f="$S/pi-programs/$b"; t="$DEST/$IMG_REL/$b"; mb=$(( $(stat -c %s "$f") / 1000000 ))
    busy "Program $k of ${#todo[@]}: ${b%.tar} ($mb MB): copying" $(( mb/30 + 2 )) sh -c "cp '$f' '$t.part' && mv -f '$t.part' '$t'" \
        || fail "could not copy $b (card full?).  Programs already loaded stay; run this again."
    busy "Program $k of ${#todo[@]}: ${b%.tar}: loading" $(( mb/40 + 5 )) docker load -q -i "$t" \
        || fail "could not load $b.  Run this again; if it repeats, send the log to the project team."
    key="$b:$(stat -c %s "$t")"; grep -qxF "$key" data/.images-loaded 2>/dev/null || echo "$key" >> data/.images-loaded
done
cp -p "$S/pi-programs"/SHA256SUMS "$S/pi-programs"/README.txt "$S/pi-programs"/BUILT.txt "$DEST/$IMG_REL/" 2>/dev/null
cat > "$U/UNDO.txt" <<UNDO
Undo this update ($STAMP), on the Pi, one line at a time:
  cd $DEST
  while IFS=\$'\\t' read -r what f; do [ "\$what" = replaced ] && cp -p "$BK/\$f" "\$f"; [ "\$what" = added ] && rm -f "\$f"; done < "$U/files.txt"
  while IFS=\$'\\t' read -r name id; do docker tag "\$id" "\$name"; done < "$U/images-before.txt"
  docker compose up -d
(The older programs stay on this Pi until "docker image prune" is run, so the second line puts them back.)
UNDO

say ""
say "5/5 Restarting with the new programs and checking (about 2 minutes)"
SETUP_NO_SUDO=1 bash setup/setup.sh usbfront >>"$LOG" 2>&1 || true
busy "Starting the server's programs" 90 docker compose up -d --remove-orphans \
    || fail "the programs did not all start (log: $LOG).  To go back: $U/UNDO.txt"
sleep 10
if busy "Health check" 60 bash setup/health-check.sh; then hc="all OK"; else hc="some checks failed (see the log)"; fi
grep '^== ' "$LOG" | tail -1 | sed 's/^/   /'
# 22 Nov 2026: say when the other helpers on Ubuntu itself are older than this version
pd="$(readlink -f "$PWD/data")"
python3 setup/helpers_stamp.py wanted "$pd/forms/submissions" 2>/dev/null
hs="$(python3 setup/helpers_stamp.py ask-upkeep "$pd/forms/submissions" 2>/dev/null)"; [ -n "$hs" ] && say "$hs"
say ""
say "Done: updated from the stick made $(date -d "@$made" '+%d %b %H:%M').  Health: $hc."
say "Kept: the old files in $BK, and how to undo: $U/UNDO.txt"
say "Next: on a laptop, open the Manager (http://kj6ttn.com/forms/login) and look it over.  The stick can come out:"
say "      sudo umount /mnt"
