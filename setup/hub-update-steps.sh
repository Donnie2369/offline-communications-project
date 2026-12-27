#!/usr/bin/env bash
# The server update itself (7 Nov 2026, review U1; moved here from hub-update.sh on 8 Nov 2026).  Started by
# setup/hub-update.sh: type that one, never this one.  Never --remove-orphans (a running ZIM copy or the stopped
# certbot helper are not in the compose file, and must not be removed).  For a station that joined the hub with a code.
# Brings the server's files up to the newest version on its channel (test or stable) and restarts the programs.
# No questions, no reinstall: your answers, accounts, messages, location and network stay exactly as they are.
#
#     bash ~/docker/auxcomm/setup/hub-update.sh                  (typed on the server; it asks nothing)
#     bash ~/docker/auxcomm/setup/hub-update.sh --from-file F    the same from a release file (a stick, a copy)
#     bash ~/docker/auxcomm/setup/hub-update.sh --allow-older    only typed at the server: go back to an older version
#     Manager > System > Updates > Install now                  (the same thing, started by the Manager's helper)
#     Manager > System > Updates > Update from another station  (24 Dec 2026: no hub, no internet; below)
#
# Five steps, about 5 to 15 minutes.  Only a release signed by the project owner is installed (setup/release_verify.py),
# and only a version newer than the one installed (8 Nov 2026).  A line always shows what it is doing.  Every file it
# replaces is kept first in ~/kj6ttn-updates/<time>/before, with UNDO.txt.  If the server is not healthy afterwards,
# the old files are put back by themselves and the programs restarted, so a bad update never leaves the station broken.
# The Manager shows the progress: <data>/forms/submissions/manager/update/status.json.
#
# 8 Nov 2026 (security read H1 to H3): the careful parts are in setup/update_files.py.  Every file in the download
# must be in the signed list (links and extra files under release/ are refused); every name must stay inside the
# server folder; the list of files to remove is this station's own copy, never one from the download; nothing is
# written through a link in the shared update folder; the hub address must be the project hub.
#
# For tests only: HUB_UPDATE_TEST=1 HUB_UPDATE_DEST=<folder> HUB_UPDATE_FILE=<a .tar.gz> does steps 1 to 3 on that
# folder from that file and stops (no hub, no Docker).
set -uo pipefail
TEST="${HUB_UPDATE_TEST:-}"
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
HELPER="$HERE/update_files.py"
DEST="${HUB_UPDATE_DEST:-$(cd "$HERE/.." && pwd)}"
FROM_MANAGER=; FROM_FILE=; FROM_FILE_ARG=; ALLOW_OLDER=; IMAGES_DIR=; FROM_STATION=
while [ $# -gt 0 ]; do
    case "$1" in
        --from-manager) FROM_MANAGER=1;;
        # 7 Nov 2026: a release .tar.gz copied to the server (a package or a stick) instead of the hub; the file
        # must still carry the owner's signature.
        --from-file) FROM_FILE_ARG="${2:-}"; FROM_FILE="$(readlink -f "${2:-}")"; shift;;
        --allow-older) ALLOW_OLDER=1;;
        *) echo "Not understood: $1   (try: bash $DEST/setup/hub-update.sh   or add --from-file <file>)"; exit 2;;
    esac
    shift
done
# Going back to an older version is for a person at the server's keyboard only, never a request from the Manager.
if [ -n "$ALLOW_OLDER" ] && { [ -n "$FROM_MANAGER" ] || { [ -z "$TEST" ] && [ ! -t 0 ]; }; }; then
    echo "--allow-older only works when typed at the server itself.  Nothing changed."; exit 2
fi
DATA="$(readlink -f "$DEST/data" 2>/dev/null || echo "$DEST/data")"
SUB="$DATA/forms/submissions"
HUBDIR="$SUB/manager/hub"
UPDIR="$SUB/manager/update"
STAMP="$(date +%Y%m%d-%H%M%S)"
UPD="$HOME/kj6ttn-updates"; [ -n "$TEST" ] && UPD="$DEST.updates"
U="$UPD/$STAMP"; BK="$U/before"
mkdir -p "$BK" 2>/dev/null && chmod 700 "$UPD"
LOG="$U/update.log"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
VERSION_NOW="$(cat "$DEST/winlink_forms/VERSION" 2>/dev/null | tr -d '[:space:]')"
VERSION_NEW=""

# 8 Nov 2026 (security read H3): the update folder is shared with the containers.  A link anywhere on the way is
# refused; the folder and its requests/ are kept to this user (the Manager writes there as root, so it still can).
for d in "$SUB/manager" "$UPDIR" "$UPDIR/requests"; do
    if [ -L "$d" ]; then echo "STOPPED: $d is a link, so the update was refused.  Nothing changed."; exit 1; fi
done
if [ -d "$SUB/manager" ]; then
    mkdir -p -m 700 "$UPDIR" "$UPDIR/requests" 2>/dev/null
    for d in "$UPDIR" "$UPDIR/requests"; do [ -O "$d" ] && chmod 700 "$d" 2>/dev/null; done
fi

status() {  # status STATE STEP "label": for the Manager's Updates card (written whole, never through a link)
    python3 "$HELPER" status "$SUB" "$1" "$2" "$3" "$VERSION_NOW" "$VERSION_NEW" "$LOG" 2>/dev/null || true
}
say()  { echo "$*" | tee -a "$LOG"; }
fail() { say ""; say "STOPPED: $*"; say "(The log: $LOG)"; status failed 0 "$*"; exit 1; }
busy() {  # busy "label" EST_SECONDS cmd... : a moving line while it works
    local label=$1 est=$2; shift 2; local t0=$SECONDS spin='|/-\' i=0 rc out; out="$(mktemp)"
    "$@" >"$out" 2>&1 </dev/null & local pid=$!
    while kill -0 $pid 2>/dev/null; do
        local el=$((SECONDS-t0)) h="usually about $(( (est+59)/60 )) min"; [ "$est" -lt 60 ] && h="usually about $est s"
        [ $el -gt $((est*2+10)) ] && h="taking longer than usual, still working"
        [ -t 1 ] && printf '\r\033[K   %s %d:%02d (%s)  %s' "${spin:i++%4:1}" $((el/60)) $((el%60)) "$h" "$label"
        sleep 0.5
    done
    wait $pid; rc=$?; [ -t 1 ] && printf '\r\033[K'; cat "$out" >>"$LOG"
    if [ $rc = 0 ]; then say "   ok  $label   $(( (SECONDS-t0)/60 )):$(printf %02d $(( (SECONDS-t0)%60 )))"
    else say "   FAILED  $label"; tail -5 "$out" | sed 's/^/      /' | tee -a "$LOG"; fi
    rm -f "$out"; return $rc
}
[ -f "$HELPER" ] || fail "setup/update_files.py is missing from this server.  Nothing changed."

# Only one update at a time (the Manager's button and a typed command could meet).  The lock is in this user's
# own updates folder, never in the shared one.
exec 9>>"$UPD/.update.lock" 2>/dev/null || exec 9>"$WORK/.lock"
flock -n 9 || { echo "An update is already running.  Watch it on the Manager (System > Updates)."; exit 1; }

# Started by the Manager: take its request (only one that is fresh: a request left from before a power cut is
# ignored, so the server never updates itself later by surprise).  Links are removed, never followed.
if [ -n "$FROM_MANAGER" ]; then
    fresh=; now=$(date +%s)
    for r in "$UPDIR"/requests/*.json; do
        [ -e "$r" ] || [ -L "$r" ] || continue
        if [ ! -L "$r" ] && [ -f "$r" ] && [ $(( now - $(stat -c %Y "$r") )) -lt 600 ]; then
            if grep -q '"source": *"station"' "$r" 2>/dev/null; then fresh=station; else [ "$fresh" = station ] || fresh=1; fi
        fi
        rm -f "$r"
    done
    [ -n "$fresh" ] || exit 0
    # 24 Dec 2026 (one-pass offline build): "Update from another station".  The copy helper has fetched that
    # station's signed release file and its programs (Docker images) into update/from-station/; the release file
    # is checked against this station's own keys exactly like one from the hub, and the programs are loaded in
    # place of a build (an offline station can't build: it has no internet for the programs' packages).
    if [ "$fresh" = station ]; then
        FROM_STATION=1; FROM_FILE="$UPDIR/from-station/server-files.tar.gz"; FROM_FILE_ARG="$FROM_FILE"
        IMAGES_DIR="$UPDIR/from-station/images"
        for x in "$UPDIR/from-station" "$FROM_FILE" "$IMAGES_DIR"; do
            [ -L "$x" ] && { echo "STOPPED: $x is a link, so the update was refused.  Nothing changed."; exit 1; }
        done
    fi
fi

if [ -n "$FROM_STATION" ]; then say "== Server update from another station (no hub, no internet), $(hostname), $(date '+%Y-%m-%d %H:%M') =="
else say "== Server update from the project hub, $(hostname), $(date '+%Y-%m-%d %H:%M') =="; fi
say "5 steps, about 5 to 15 minutes.  Nothing you set up changes; old files are kept in $BK"
status running 1 "Checking"

say ""
say "1/5 Checking (a few seconds)"
[ -n "$TEST" ] || [ "$(id -u)" != 0 ] || fail "run it as your own user, without sudo in front:   bash $DEST/setup/hub-update.sh"
[ -f "$DEST/.env" ] && [ -f "$DEST/docker-compose.yml" ] || fail "no installed server in $DEST"
if [ -z "$TEST" ] && [ -n "$FROM_FILE" ]; then
    [ -f "$FROM_FILE" ] || fail "no such file: ${FROM_FILE_ARG:-?}"
    docker info >/dev/null 2>&1 || fail "Docker is not answering for $(id -un).  Sign out and in, then run this again."
elif [ -z "$TEST" ]; then
    [ -f "$HUBDIR/station.key" ] && [ -f "$HUBDIR/state.json" ] ||
        fail "this station has not joined the project hub (Manager > System > Hub).  A stick update needs:  update-server"
    [ -r "$HUBDIR/station.key" ] || fail "can't read this station's hub key.  Type once:  sudo chown $(id -un) $HUBDIR/station.key"
    docker info >/dev/null 2>&1 || fail "Docker is not answering for $(id -un).  Sign out and in, then run this again."
fi
free_mb=$(( $(df -Pk "$HOME" | awk 'NR==2{print $4}') / 1024 ))
[ "$free_mb" -gt 500 ] || fail "only $free_mb MB free on this computer; an update needs about 500 MB.  Nothing changed."
say "   ok  server in $DEST, version ${VERSION_NOW:-unknown}"

say ""
say "2/5 Getting the new version and checking its signature (needs the internet; about 35 MB)"
status running 2 "Downloading"
COMMIT=""
if [ -n "$TEST" ]; then
    cp "${HUB_UPDATE_FILE:?}" "$WORK/s.tgz"
elif [ -n "$FROM_FILE" ]; then
    cp "$FROM_FILE" "$WORK/s.tgz" || fail "could not read $FROM_FILE.  Nothing changed."
    say "   ok  from the file $(basename "$FROM_FILE")"
else
    # 8 Nov 2026 (H3): only the project hub is asked (the address saved in the shared hub folder must match).
    why="$(python3 "$HELPER" hub-release "$HUBDIR" 2>&1 >"$WORK/release.json")" || {
        echo "$why" >> "$LOG"
        case "$why" in
            *REFUSED:*) fail "refused: $(echo "$why" | sed -n 's/.*REFUSED: //p' | head -1).  Nothing changed.";;
            *) fail "the project hub did not answer (no internet?).  Nothing changed.";;
        esac; }
    COMMIT="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["commit"])' "$WORK/release.json" 2>/dev/null)"
    link="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["url"])' "$WORK/release.json" 2>/dev/null)"
    [ -n "$COMMIT" ] && [ -n "$link" ] || fail "the project hub's answer was not understood.  Nothing changed."
    [[ "$COMMIT" =~ ^[0-9a-f]{7,40}$ ]] || fail "the project hub's answer was not understood.  Nothing changed."
    case "$link" in https://*) ;; *) fail "the download link is not https; refused.  Nothing changed.";; esac
    busy "Downloading" 120 curl -fsSL --retry 3 -o "$WORK/s.tgz" "$link" || fail "the download did not finish.  Nothing changed; try again later."
fi
busy "Checking the download is whole" 10 gzip -t "$WORK/s.tgz" || fail "the download is damaged.  Nothing changed; try again."
mkdir "$WORK/x" && tar xzf "$WORK/s.tgz" -C "$WORK/x" || fail "the download could not be unpacked.  Nothing changed."
top="$(find "$WORK/x" -mindepth 1 -maxdepth 2 -name docker-compose.yml -printf '%h\n' | head -1)"
[ -n "$top" ] && [ -f "$top/setup/setup.sh" ] && [ -f "$top/winlink_forms/VERSION" ] || fail "these are not the server's files.  Nothing changed."
# GitHub names the folder after the commit: it must be the one the hub said.
if [ -n "$COMMIT" ]; then
    # 8 Nov 2026: GitHub now names the folder with the whole commit id (it used the first 7); both are accepted.
    case "$(basename "$top")" in *-"${COMMIT:0:7}"|*-"$COMMIT") ;; *) fail "the download is not the version the hub offered.  Nothing changed.";; esac
fi
# 7 Nov 2026 (review S1): the project owner's signature.  Checked with the keys THIS station already has (never the
# download's own), so a break-in at GitHub or the hub can't slip in a changed update.
KEYS="${HUB_UPDATE_KEYS:-$DEST/setup/release-keys.pub}"
if [ ! -f "$KEYS" ] && [ -n "$FROM_FILE" ]; then
    # A station from before signed releases has no keys yet: the first signed release (a file its owner copied to
    # it by hand) brings them.  From then on only those keys count.
    KEYS="$top/setup/release-keys.pub"
    say "   (first signed release on this station: it brings the trusted keys with it)"
fi
VERIFY="$DEST/setup/release_verify.py"
[ -f "$VERIFY" ] || { [ -n "$FROM_FILE" ] && VERIFY="$top/setup/release_verify.py"; }
why="$(python3 "$VERIFY" check "$top" --keys "$KEYS" 2>&1)" ||
    { [ -f "$VERIFY" ] || why="this station can't check signatures yet"; \
      fail "refused, $(echo "$why" | sed 's/^NOT SIGNED CORRECTLY: //').  Nothing changed."; }
# 8 Nov 2026 (H1): nothing in the download that the signature does not cover: no links, no extra files.
why="$(python3 "$HELPER" check-download "$top" 2>&1)" || fail "refused, $why.  Nothing changed."
say "   ok  signed by the project owner; every file matches"
VERSION_NEW="$(tr -d '[:space:]' < "$top/winlink_forms/VERSION")"
say "   ok  version $VERSION_NEW${COMMIT:+ (${COMMIT:0:7})}"
# 8 Nov 2026 (H2): never back to an older version (an old one may have holes since fixed), unless a person at
# the server asked for it in so many words.  The same version: nothing to do.
python3 "$HELPER" version "$VERSION_NOW" "$VERSION_NEW"; vc=$?
case $vc in
    0) ;;
    5) say "   (the installed version is not known, so it can't be compared; carrying on)";;
    3) say ""; say "Already on this version ($VERSION_NOW).  Nothing to do; nothing changed."
       status done 0 "Already on this version"; exit 0;;
    4) [ -n "$ALLOW_OLDER" ] || fail "$VERSION_NEW is older than the version installed ($VERSION_NOW), so it was refused.  Nothing changed.  To go back on purpose, type at the server:  bash $DEST/setup/hub-update.sh --allow-older${FROM_FILE:+ --from-file $FROM_FILE}"
       say "   going back to the older version $VERSION_NEW, as asked (--allow-older)";;
    *) fail "the new version number ($VERSION_NEW) is not understood; refused.  Nothing changed.";;
esac

if [ -n "$IMAGES_DIR" ]; then
    # the other station's programs must be the ones made from these very files (BUILT.txt fingerprints)
    [ -d "$IMAGES_DIR" ] && ls "$IMAGES_DIR"/*.tar >/dev/null 2>&1 || fail "the other station's programs did not arrive.  Nothing changed."
    set_name=PC; case "$(uname -m)" in aarch64|arm64) set_name=Pi;; esac
    ( cd "$top" && KJ6TTN_SET_NAME=$set_name python3 setup/pi-images-fresh.py check "$IMAGES_DIR" ) >>"$LOG" 2>&1 \
        || fail "the other station's programs were not made from version $VERSION_NEW (its Install sticks card makes them).  Nothing changed."
    say "   ok  the other station's programs match version $VERSION_NEW"
fi

say ""
say "3/5 The server's files (only the ones that changed; settings, accounts and data are never touched)"
status running 3 "Copying the new files"
# 8 Nov 2026 (H1): the list of files the installed release put here is this station's own, copied out of the
# server folder first (never a list from the download).
OLDLIST="$WORK/installed-MANIFEST.txt"
{ [ -L "$DEST/release" ] || [ -L "$DEST/release/MANIFEST.txt" ]; } && fail "the server's release list is a link; refused.  Nothing changed."
[ -f "$DEST/release/MANIFEST.txt" ] && { cp "$DEST/release/MANIFEST.txt" "$OLDLIST" || fail "could not read the server's release list.  Nothing changed."; }
rm -f "$DEST/release/MANIFEST.txt.before-update"   # left by an older copy of this script
: > "$U/files.txt"
cat > "$U/UNDO.txt" <<UNDO
Undo this update ($STAMP, ${VERSION_NOW:-?} -> $VERSION_NEW), on this computer, one line at a time:
  cd $DEST
  while IFS=\$'\\t' read -r what f; do case "\$what" in replaced|removed) mkdir -p "\$(dirname "\$f")"; cp -p "$BK/\$f" "\$f";; added) rm -f "\$f";; esac; done < "$U/files.txt"
  docker compose up -d --build
UNDO
images_back() {  # 24 Dec 2026: the programs that ran before an update from another station, back under their names
    [ -f "$U/images-kept.txt" ] || return 0
    while IFS=$'\t' read -r img keep; do docker tag "$keep" "$img" 2>/dev/null; done < "$U/images-kept.txt"
}
files_back() {  # the old files back, from the list of what changed
    while IFS=$'\t' read -r what f; do
        case "$what" in
            replaced|removed) mkdir -p "$(dirname "$DEST/$f")"; cp -p "$BK/$f" "$DEST/$f";;
            added) rm -f "$DEST/$f";;
        esac
    done < "$U/files.txt"
}
if ! UPDATE_FILES_APP_HINT="$DEST" python3 "$HELPER" copy "$top" "$DEST" "$BK" "$OLDLIST" > "$U/files.txt" 2>"$WORK/copy.err"; then
    cat "$WORK/copy.err" >> "$LOG"
    why="$(sed -n 's/^REFUSED: //p; s/^could not finish: //p' "$WORK/copy.err" | head -1)"
    if [ -s "$U/files.txt" ]; then files_back; fail "could not copy the new files (${why:-see the log}); the old ones were put back"; fi
    # 1 Dec 2026: folders this account can't write (found before anything changed): the line says how to fix it
    case "$why" in "the update can't write in "*) fail "$why";; esac
    fail "refused, ${why:-could not copy the new files}.  Nothing changed."
fi
nrep=$(grep -c '^replaced' "$U/files.txt"); nadd=$(grep -c '^added' "$U/files.txt"); nrem=$(grep -c '^removed' "$U/files.txt")
say "   ok  $nrep replaced, $nadd new, $nrem no longer needed (kept in the backup) (list: $U/files.txt)"
if [ -n "$TEST" ]; then say ""; say "(test run: stopped after step 3; the list: $U/files.txt)"; status done 3 "test run"; exit 0; fi

put_back() {  # the automatic undo: the old files back, then the old programs
    say ""
    say "Putting the old version back by itself ..."
    status running 5 "Putting the old version back"
    files_back
    if [ -n "$IMAGES_DIR" ]; then
        images_back
        busy "Restarting the old version" 600 docker compose up -d --no-build
    else
        busy "Restarting the old version" 600 docker compose up -d --build
    fi
    say "The old version (${VERSION_NOW:-?}) is back.  Nothing was lost.  The log: $LOG"
    status undone 5 "$1: the old version is back"
    exit 1
}

say ""
say "4/5 Restarting with the new version (the Manager is away a few minutes)"
status running 4 "Restarting (the Manager is away a few minutes)"
cd "$DEST" || put_back "the server folder could not be opened"
if [ -n "$IMAGES_DIR" ]; then
    # 24 Dec 2026 review: the programs are not signed (each station makes its own), so only programs this version's own
    # settings name may be loaded: a file carrying any other name (a base image, anything extra) stops the update.
    allowed="$WORK/allowed-images.txt"; docker compose --profile '*' config --images 2>/dev/null | sort -u > "$allowed"
    [ -s "$allowed" ] || { files_back; fail "the new version's program list could not be read; the old files are back"; }
    bad="$(python3 - "$IMAGES_DIR" "$allowed" <<'PY'
import json, os, sys, tarfile
folder, allowed = sys.argv[1], set(open(sys.argv[2]).read().split())
def norm(t):
    t = t.split('@')[0]
    for p in ('docker.io/library/', 'docker.io/'):
        if t.startswith(p):
            t = t[len(p):]
    return t if ':' in t.rsplit('/', 1)[-1] else t + ':latest'
ok = {norm(a) for a in allowed}
for n in sorted(os.listdir(folder)):
    if not n.endswith('.tar'):
        continue
    try:
        with tarfile.open(os.path.join(folder, n)) as t:
            m = json.load(t.extractfile('manifest.json'))
        tags = [x for e in m for x in (e.get('RepoTags') or [])]
    except Exception:
        tags = []
    if not tags or any(norm(x) not in ok for x in tags):
        print(n)
PY
)"
    [ -z "$bad" ] || { files_back; fail "these programs from the other station are not ones this version uses: $(echo $bad); the old files are back"; }
    # keep the programs running now under a second name, so the automatic undo can put them back
    : > "$U/images-kept.txt"
    for img in $(docker compose config --images 2>/dev/null | sort -u); do
        keep="kj6ttn-before-update/$(echo "$img" | tr '/:@' '___'):$STAMP"
        docker image inspect "$img" >/dev/null 2>&1 && docker tag "$img" "$keep" && printf '%s\t%s\n' "$img" "$keep" >> "$U/images-kept.txt"
    done
    n=0; for t in "$IMAGES_DIR"/*.tar; do n=$((n+1)); done; i=0
    for t in "$IMAGES_DIR"/*.tar; do
        i=$((i+1))
        busy "Loading program $i of $n: $(basename "$t" .tar)" 120 docker load -i "$t" || { images_back; files_back; fail "a program from the other station could not be loaded; the old files and programs are back"; }
    done
    busy "Starting the programs" 600 docker compose up -d --no-build ||
        put_back "the new version did not start"
else
busy "Building and starting the programs" 600 docker compose up -d --build ||
    put_back "the new version did not start"
fi

say ""
say "5/5 Checking the server is healthy (about 2 minutes)"
status running 5 "Checking the server is healthy"
sleep 20
busy "Health check" 90 bash setup/health-check.sh || put_back "the health check failed after the update"
python3 "$HELPER" installed "$SUB" "$VERSION_NEW" "$COMMIT" 2>/dev/null
# 22 Nov 2026: the helpers on Ubuntu itself can't be replaced from here (no password); note which ones this version
# wants, so the Manager can say when they are out of date and give the one line to type
python3 "$DEST/setup/helpers_stamp.py" wanted "$SUB" 2>/dev/null
hs="$(python3 "$DEST/setup/helpers_stamp.py" ask-upkeep "$SUB" 2>/dev/null)"; [ -n "$hs" ] && say "$hs"
# the second names kept for the undo are not needed any more (only the names go; the programs in use stay)
[ -f "$U/images-kept.txt" ] && cut -f2 "$U/images-kept.txt" | xargs -r docker rmi >/dev/null 2>&1
status done 5 "Updated to $VERSION_NEW"
say ""
say "Done: updated from ${VERSION_NOW:-?} to $VERSION_NEW.  Health: all OK."
# 13 Nov 2026: "Restart when the update finishes" ticked on Install now: the power helper restarts once this ends
# 26 Dec 2026: when it can't be asked for, say so here and on the Updates card (it failed without a word on the QTH)
if [ -z "$TEST" ]; then
    if r=$(python3 "$HELPER" restart-after "$SUB" 2>&1); then [ -n "$r" ] && say "$r"
    else say "The restart after this update could not be asked for: ${r##*$'\n'}"; say "Restart from the Manager (System > Restart)."; fi
fi
say "Kept: the old files in $BK, and how to undo: $U/UNDO.txt"
