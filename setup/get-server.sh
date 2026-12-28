#!/usr/bin/env bash
# get-server.sh - put the server's files on a fresh Ubuntu computer and start the setup (2026-10-20).
#
# One line on the new server (signed in as your normal user):
#
#   From GitHub: Stable, no code needed; updates then show on the Manager:
#     curl -fsSL https://raw.githubusercontent.com/Donnie2369/Offline-Communications-Project/stable/setup/get-server.sh -o get-server.sh && bash get-server.sh
#
#   The same for Field Test (the next release, before Stable; no code needed):
#     curl -fsSL https://raw.githubusercontent.com/Donnie2369/Offline-Communications-Project/dev/setup/get-server.sh -o get-server.sh && bash get-server.sh --field-test
#
#   From a file you already copied here (WinSCP, USB stick):
#     bash get-server.sh ~/gobox-server-20261020.tar.gz
#
#   With a join code from the project team (5 Nov 2026).
#   The station joins the project hub and downloads from it:
#     curl -fsSL https://hub.hamradiocomms.org/join | bash      (short form, hub 2026.11.8)
#     curl -fsSL "https://hub.hamradiocomms.org/get-server.sh?channel=test" -o get-server.sh && bash get-server.sh --join
#
#   From another station on the same network, no internet needed (2026-10-20); its admin makes a code on
#   the Manager (System tab, "Share with a new server"):
#     curl -kfsSL https://192.168.208.83/recovery/9-rebuild-this-server/Install_a_new_server/get-server.sh -o get-server.sh
#     bash get-server.sh --from 192.168.208.83
#
# It unpacks into ~/docker/auxcomm (an existing copy is kept as auxcomm.before-<time>; your .env and
# data are carried over), then starts setup/setup.sh inside a tmux session called "setup", so a dropped
# PuTTY connection does not stop it. Reconnect with:  tmux attach -t setup
set -uo pipefail

REPO="${GET_SERVER_REPO:-Donnie2369/Offline-Communications-Project}"
BRANCH="${GET_SERVER_BRANCH:-stable}"   # stable = tested; dev = work in progress
DEST="${GET_SERVER_DEST:-$HOME/docker/auxcomm}"
SRC="${1:-}"
FROM=""; CODE=""; JOIN=""
# 8 Nov 2026: how this station is installed and the serial of the station it is made from (the family tree). The
# install sticks set these; otherwise they come from the way get-server.sh was run.
METHOD="${GET_SERVER_METHOD:-}"; PARENT="${GET_SERVER_PARENT:-}"
HUBS="${GET_SERVER_HUBS:-https://hub.hamradiocomms.org}"   # one hub address (5 Nov 2026: no backup address)
if [ "$SRC" = --join ]; then JOIN=yes; SRC=""; fi
OPENCHAN=""
if [ "$SRC" = --field-test ]; then BRANCH="${GET_SERVER_BRANCH:-dev}"; OPENCHAN=test; SRC=""; fi   # 26 Dec 2026: no code needed
if [ "$SRC" = --from ]; then FROM="${2:-}"; SRC=""; [ -n "$FROM" ] || { echo "Usage: bash get-server.sh --from <station address>"; exit 1; }; fi
say()  { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
[ "$(id -u)" != 0 ] || [ -n "${SETUP_ALLOW_ROOT:-}" ] || { echo "Run this as your normal user, not with sudo in front."; exit 1; }

# 25 Dec 2026: is this download the project's own, unchanged release?  Needs no internet and never looks at the clock.
# The two public keys are written here, not read from the download.  First the signature on the release's file list, then
# the list's own line for the checker (setup/release_verify.py), then that checker goes over every file.
TRUSTED_KEYS='untrusted comment: minisign public key A9FAD5A94D5912CD (MAIN release key, 7 Nov 2026)
RWTNEllNqdX6qYl+hI1Eg3K/F7/P5b/5AONZPUMDH8mfBKzZ+zfJPUVu
untrusted comment: minisign public key 92E80D902C6CF2A0 (SPARE release key, 25 Dec 2026; used only if MAIN is lost or exposed)
RWSg8mwskA3okpZasLYPjEtVBES7MBx3H/36q1Rg/t1bnsHtxGo6C3ow'
check_release() {   # check_release <unpacked folder>: silent and 0 when genuine; else says why and returns 1
    command -v python3 >/dev/null || { echo "python3 is not here, so the signature could not be checked"; return 1; }
    printf '%s\n' "${GET_SERVER_TEST_KEYS:-$TRUSTED_KEYS}" > "$WORK/keys.pub"
    python3 -I - "$1" "$WORK/keys.pub" <<'PY' || return 1
import base64, hashlib, os, sys
_P = 2 ** 255 - 19
_Q = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _inv(x):
    return pow(x, _P - 2, _P)


def _recover_x(y, sign):
    if y >= _P:
        return None
    x2 = (y * y - 1) * _inv(_D * y * y + 1)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _I % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


_GY = 4 * _inv(5) % _P
_G = (_recover_x(_GY, 0), _GY, 1, _recover_x(_GY, 0) * _GY % _P)


def _add(a, b):
    A = (a[1] - a[0]) * (b[1] - b[0]) % _P
    B = (a[1] + a[0]) * (b[1] + b[0]) % _P
    C = 2 * a[3] * b[3] * _D % _P
    Dd = 2 * a[2] * b[2] % _P
    E, F, G, H = B - A, Dd - C, Dd + C, B + A
    return (E * F % _P, G * H % _P, F * G % _P, E * H % _P)


def _mul(s, pt):
    q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            q = _add(q, pt)
        pt = _add(pt, pt)
        s >>= 1
    return q


def _equal(a, b):
    return (a[0] * b[2] - b[0] * a[2]) % _P == 0 and (a[1] * b[2] - b[1] * a[2]) % _P == 0


def _decompress(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, 'little')
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    return None if x is None else (x, y, 1, x * y % _P)


def ed25519_verify(public, msg, sig):
    if len(public) != 32 or len(sig) != 64:
        return False
    A = _decompress(public)
    R = _decompress(sig[:32])
    if A is None or R is None:
        return False
    s = int.from_bytes(sig[32:], 'little')
    if s >= _Q:
        return False
    h = int.from_bytes(hashlib.sha512(sig[:32] + public + msg).digest(), 'little') % _Q
    return _equal(_mul(s, _G), _add(R, _mul(h, A)))


def stop(why):
    print(why)
    sys.exit(1)


top, keyfile = sys.argv[1:3]
keys = {}
for line in open(keyfile, encoding='utf-8'):
    if line.strip() and not line.startswith('untrusted comment:'):
        raw = base64.b64decode(line)
        if len(raw) == 42 and raw[:2] == b'Ed':
            keys[raw[2:10]] = raw[10:]
try:
    data = open(os.path.join(top, 'release', 'MANIFEST.txt'), 'rb').read()
    sig = [x for x in open(os.path.join(top, 'release', 'MANIFEST.txt.minisig'), encoding='utf-8').read().splitlines() if x.strip()]
except OSError:
    stop('it is not signed')
try:
    raw = base64.b64decode(sig[1])
except (IndexError, ValueError):
    stop('its signature is damaged')
if len(raw) != 74 or raw[:2] not in (b'ED', b'Ed'):
    stop('its signature is damaged')
key = keys.get(raw[2:10])
if key is None:
    stop('it is signed by a key this installer does not trust (%s)' % raw[2:10][::-1].hex().upper())
signed = hashlib.blake2b(data, digest_size=64).digest() if raw[:2] == b'ED' else data
if not ed25519_verify(key, signed, raw[10:]):
    stop('its signature does not match its file list')
want = [ln[:64] for ln in data.decode('utf-8', 'replace').splitlines() if ln[64:] == '  setup/release_verify.py']
tool = os.path.join(top, 'setup', 'release_verify.py')
if os.path.islink(tool) or not os.path.isfile(tool) or want != [hashlib.sha256(open(tool, 'rb').read()).hexdigest()]:
    stop('a file was changed after signing: setup/release_verify.py')
PY
    python3 -I "$1/setup/release_verify.py" check "$1" --keys "$WORK/keys.pub" >"$WORK/said" 2>&1 && return 0
    tail -1 "$WORK/said"; return 1
}

WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
if [ -n "$FROM" ]; then
    say "Getting the server files from the station at $FROM"
    CODE="${SHARE_CODE:-}"
    if [ -z "$CODE" ]; then   # 7 Nov 2026: a * for each key, so it's clear the keyboard works
        printf '   Code from that station'"'"'s Manager (Share with a new server; a * shows for each letter): ' >/dev/tty
        while IFS= read -r -s -n1 c </dev/tty; do
            case "$c" in
                '') break;;
                $'\177'|$'\b') [ -n "$CODE" ] && { CODE="${CODE%?}"; printf '\b \b' >/dev/tty; };;
                *) CODE+="$c"; printf '*' >/dev/tty;;
            esac
        done; echo >/dev/tty
    fi
    base="$FROM"; case "$base" in *://*) ;; *) base="https://$base";; esac
    url="$base/share/recovery-kit/9-rebuild-this-server/Install_a_new_server/server-files.tar.gz"
    # -k: the certificate is made for the station's web name, not its number; the code proves we may copy.
    code_http="$(curl -k -sS -H "X-Share-Code: $CODE" -o "$WORK/s.tgz" -w '%{http_code}' "$url" || echo 000)"
    case "$code_http" in
        200) ;;
        401) echo "The station refused the code (wrong, run out or stopped). Nothing changed."; exit 1;;
        429) echo "Too many wrong codes from here: wait 10 minutes. Nothing changed."; exit 1;;
        404) echo "That station has no server files to hand out yet (Recovery Kit item 'Install a new server')."; exit 1;;
        *)   echo "Could not reach $FROM (HTTP $code_http). Same network? Nothing changed."; exit 1;;
    esac
    tar xzf "$WORK/s.tgz" -C "$WORK" || { echo "The download could not be unpacked."; exit 1; }
    rm -f "$WORK/s.tgz"
    # 8 Nov 2026: the station's serial, so this one is listed as made from it (its answer to the same code).
    hello="$(curl -k -sS -m 20 -H "X-Share-Code: $CODE" "$base/forms/share/hello" 2>/dev/null || true)"
    [ -n "$PARENT" ] || PARENT="$(printf '%s' "$hello" | grep -o '"serial": *"in_[0-9a-f]*"' | grep -o 'in_[0-9a-f]*' | head -1)"
    METHOD="${METHOD:-station}"
elif [ -n "$JOIN" ]; then
    command -v python3 >/dev/null || { echo "python3 is needed (it comes with Ubuntu)."; exit 1; }
    say "Joining the project hub (needs the internet; a few seconds)"
    SAVED="$HOME/.offline-comms-join"     # kept until the install is done, so a re-run does not need a new code
    # 6 Nov 2026 (first Pi test): already joined AND downloaded (the hub details were handed to the server folder and
    # the saved join removed)? Then a re-run of the join line just (re)starts the setup: no code asked again.
    if [ ! -f "$SAVED" ] && [ -f "$DEST/data/forms/submissions/manager/hub/station.key" ] && [ -f "$DEST/setup/setup.sh" ]; then
        note "This station has joined the hub and has its server files already: going straight to the setup"
        note "(For a newer version instead: Manager > System > Updates, or type:  bash $DEST/setup/hub-update.sh )"
        [ -n "${GET_SERVER_NO_RUN:-}" ] && exit 0
        cd "$DEST" || exit 1
        if command -v tmux >/dev/null 2>&1 && [ -z "${TMUX:-}" ]; then
            note "Starting the setup in tmux (reconnect any time with: tmux attach -t setup)"
            exec tmux new-session -A -s setup "cd '$DEST' && bash setup/setup.sh; echo; echo '(See the lines above.) Press Enter to close this window.'; read _"
        fi
        exec bash setup/setup.sh
    fi
    if [ -f "$SAVED" ]; then
        . "$SAVED"; note "Already joined as \"$NAME\" ($SID); carrying on with the download"
    else
    note "Type the join code from your email (or the one the project team gave you). It works once, and only for"
    note "a short time: a code from the sign-up email expires after 24 hours. If it has expired, sign up again."
    note "The letters show as you type. Capitals or not, with or without the dashes. Then press Enter."
    CODE="${JOIN_CODE:-}"
    [ -n "$CODE" ] || { read -r -p "   Join code: " CODE </dev/tty; }
    NAME="${JOIN_NAME:-}"
    [ -n "$NAME" ] || { note "Next, a name for this station, so the project team can tell it apart on the hub. Visitors never see it."
    note "Up to 60 characters: where and what, e.g. Simi EOC Pi or Camarillo go box."
    note "Spaces, capitals and dashes are fine; it is shown just as you type it."
    read -r -p "   Station name: " NAME </dev/tty; }
    # What kind of computer this is: worked out, not asked (6 Nov 2026). The station corrects it at its first
    # check-in once setup has asked "Is this a portable kit?".
    KIND="${JOIN_KIND:-}"
    if [ -z "$KIND" ]; then
        if grep -qi 'raspberry pi' /proc/device-tree/model 2>/dev/null || [ "$(uname -m)" = aarch64 ]; then KIND=pi
        elif grep -qi microsoft /proc/version 2>/dev/null; then KIND=laptop
        else KIND=other; fi
    fi
    CHAN="${JOIN_CHANNEL:-test}"
    body="$(CODE="$CODE" NAME="$NAME" KIND="$KIND" python3 -c 'import json,os; print(json.dumps({"code": os.environ["CODE"].strip().upper(), "name": os.environ["NAME"].strip()[:60] or "New station", "kind": os.environ["KIND"], "version": "installing"}))')"
    reg=""; HUB=""
    for h in $HUBS; do
        reg="$(curl -sS -m 30 -H 'Content-Type: application/json' -H 'User-Agent: offline-comms-installer' -d "$body" -w '\n%{http_code}' "$h/api/v1/register" 2>/dev/null)" || continue
        HUB="$h"; break
    done
    [ -n "$HUB" ] || { echo "Could not reach the project hub. Check the internet and try again. Nothing changed."; exit 1; }
    status="${reg##*$'\n'}"; reg="${reg%$'\n'*}"
    [ "$status" = 200 ] || { echo "The hub did not accept the code ($status: $(printf '%s' "$reg" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("error",""))' 2>/dev/null)). An emailed code works once, within 24 hours (one from the project team: 7 days); ask again at https://hub.hamradiocomms.org/signup. Nothing changed."; exit 1; }
    SID="$(printf '%s' "$reg" | python3 -c 'import json,sys; print(json.load(sys.stdin)["station_id"])')"
    SKEY="$(printf '%s' "$reg" | python3 -c 'import json,sys; print(json.load(sys.stdin)["key"])')"
    # 8 Nov 2026: a code from the sign-up email says which updates the person chose (stable or test); use that.
    c="$(printf '%s' "$reg" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("channel",""))' 2>/dev/null)"
    case "$c" in stable|test|rd) CHAN="$c";; esac
    note "Joined as \"$NAME\" ($CHAN station), ID $SID"
    ( umask 077; printf 'HUB=%q\nSID=%q\nSKEY=%q\nNAME=%q\nKIND=%q\nCHAN=%q\n' "$HUB" "$SID" "$SKEY" "$NAME" "$KIND" "$CHAN" > "$SAVED" )
    fi
    say "Downloading the server files from the hub"
    rel="$(curl -fsS -m 30 -H "Authorization: Station $SID:$SKEY" -H 'User-Agent: offline-comms-installer' "$HUB/api/v1/release?channel=$CHAN")" ||
        { echo "The hub could not hand out the download. Try again in a minute with the same command:"; \
          echo "this computer has joined already, so no new code is needed. Nothing else changed."; exit 1; }
    url="$(printf '%s' "$rel" | python3 -c 'import json,sys; print(json.load(sys.stdin)["url"])')"
    note "Version: $(printf '%s' "$rel" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["branch"], d["commit"][:7])')"
    REL_COMMIT="$(printf '%s' "$rel" | python3 -c 'import json,sys; print(json.load(sys.stdin)["commit"])')"
    case "$url" in https://*) ;; *) echo "The download link is not https; refused. Nothing changed."; exit 1;; esac
    curl -fsSL -m 600 "$url" -o "$WORK/s.tgz" || { echo "Download failed (internet?). Nothing changed."; exit 1; }
    gzip -t "$WORK/s.tgz" 2>/dev/null || { echo "The download is damaged. Run the same line again. Nothing changed."; exit 1; }
    tar xzf "$WORK/s.tgz" -C "$WORK" || { echo "The download could not be unpacked."; exit 1; }
    rm -f "$WORK/s.tgz"
    # 7 Nov 2026: GitHub names the folder after the commit; it must be the one the hub offered.
    # 8 Nov 2026: GitHub now names the folder with the whole commit id (it used the first 7); both are accepted.
    compgen -G "$WORK/*-${REL_COMMIT:0:7}" >/dev/null || compgen -G "$WORK/*-$REL_COMMIT" >/dev/null || { echo "The download is not the version the hub offered. Nothing changed."; exit 1; }
    METHOD="${METHOD:-hub}"
elif [ -n "$SRC" ]; then
    [ -f "$SRC" ] || { echo "File not found: $SRC"; exit 1; }
    say "Unpacking $SRC"
    tar xzf "$SRC" -C "$WORK" || { echo "That file could not be unpacked."; exit 1; }
    METHOD="${METHOD:-file}"
else
    say "Downloading the server files from GitHub ($REPO, $BRANCH)"
    url="https://codeload.github.com/$REPO/tar.gz/refs/heads/$BRANCH"
    if ! curl -fsSL "$url" -o "$WORK/s.tgz" 2>/dev/null; then
        echo "Download failed: check the internet, then run the same line again. Nothing changed."; exit 1
    fi
    tar xzf "$WORK/s.tgz" -C "$WORK" || { echo "The download could not be unpacked."; exit 1; }
    rm -f "$WORK/s.tgz"
    METHOD="${METHOD:-github}"
fi
top="$(find "$WORK" -mindepth 1 -maxdepth 2 -name docker-compose.yml -printf '%h\n' | head -1)"
[ -n "$top" ] && [ -f "$top/setup/setup.sh" ] || { echo "These are not the server's files (no setup/setup.sh)."; exit 1; }

UNCHECKED=""
say "Checking that these are the project's own files, unchanged (a few seconds, no internet needed)"
if why="$(check_release "$top")"; then note "Signed by the project; every file matches."
else
    echo "   NOT the project's signed release: ${why:-it could not be checked}."
    echo "   Nothing was installed. Get a fresh copy: download again, or make the stick again on a station you trust."
    # A real emergency with nothing else to install from: never silent, never by a single key press.
    ans="${GET_SERVER_UNCHECKED:-}"
    if [ -z "$ans" ] && [ -t 1 ] && [ -r /dev/tty ]; then
        echo "   To install it anyway, knowing it may have been changed by someone, type INSTALL UNCHECKED. Or press Enter to stop."
        read -r -p "   > " ans </dev/tty || ans=""
    fi
    [ "$ans" = "INSTALL UNCHECKED" ] || exit 1
    UNCHECKED="${why:-it could not be checked}"
    note "Installing an UNCHECKED copy. The Manager shows a red line until this station is updated from a signed release."
fi

mkdir -p "$(dirname "$DEST")"
if [ -e "$DEST" ]; then
    old="$DEST.before-$(date +%Y%m%d-%H%M%S)"
    mv "$DEST" "$old"
    note "The existing copy was kept as $old"
    # Settings and sign-ins that live beside the code, never in the repository: carry every one over.
    # 31 Oct 2026: winlink_forms/.env (the Manager's accounts; without it a re-run lost every sign-in).
    # 7 Nov 2026 (review G1): also winlink_forms_public/.env, nginx/.htpasswd and any other .env file.
    while IFS= read -r f; do
        rel="${f#"$old"/}"
        mkdir -p "$top/$(dirname "$rel")" && cp -p "$f" "$top/$rel" && note "Carried over: $rel"
    done < <(find "$old" -path "$old/data" -prune -o -path "$old/.git" -prune -o -type f \
                  \( -name .env -o -name '*.env' -o -name .htpasswd -o -name security.yaml \) -print 2>/dev/null)
    [ -e "$old/data" ] && mv "$old/data" "$top/data" && note "Data folder carried over"
fi
mv "$top" "$DEST"
say "Server files are in $DEST"
# 8 Nov 2026: how this station was installed, and the serial of the station it was made from, for the Manager's Hub card
# and the project's family tree (sent at the first check-in, even weeks later).  A station that already has a serial
# (its data folder was carried over) keeps its own record.
odir="$DEST/data/forms/submissions/manager/hub"
[[ "$PARENT" =~ ^in_[0-9a-f]{16}$ ]] || PARENT=""
case "$METHOD" in hub|station|usb-stick|pi-stick|github|file) ;; *) METHOD=unknown;; esac
if [ ! -e "$odir/install.json" ] && [ ! -e "$odir/origin.json" ]; then
    printf '{"method": "%s", "parent": "%s", "at": "%s"}\n' "$METHOD" "$PARENT" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$WORK/origin.json"
    { mkdir -p "$odir" 2>/dev/null || sudo mkdir -p "$odir"; } && { cp "$WORK/origin.json" "$odir/" 2>/dev/null || sudo cp "$WORK/origin.json" "$odir/"; } \
        && note "Recorded how this station was installed ($METHOD${PARENT:+, made from the station with serial $PARENT})"
fi
# 25 Dec 2026: an unchecked copy is written down; the Manager says so until the version changes (system_status.py)
udir="$DEST/data/forms/submissions/manager/update"
if [ -n "$UNCHECKED" ]; then
    printf '{"version": "%s", "why": "%s", "at": "%s"}\n' "$(tr -d '[:space:]' < "$DEST/winlink_forms/VERSION" 2>/dev/null)" \
        "$(printf '%s' "$UNCHECKED" | tr -d '"\\' | cut -c1-200)" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$WORK/unchecked.json"
    { mkdir -p "$udir" 2>/dev/null || sudo mkdir -p "$udir"; } && { cp "$WORK/unchecked.json" "$udir/" 2>/dev/null || sudo cp "$WORK/unchecked.json" "$udir/"; }
elif [ -e "$udir/unchecked.json" ]; then rm -f "$udir/unchecked.json" 2>/dev/null || sudo rm -f "$udir/unchecked.json"
fi
if [ -n "$OPENCHAN" ] && [ ! -e "$DEST/data/forms/submissions/manager/hub/state.json" ]; then   # which updates it takes
    hubdir="$DEST/data/forms/submissions/manager/hub"
    printf '{"open_channel": "%s"}\n' "$OPENCHAN" > "$WORK/state.json"
    { mkdir -p "$hubdir" 2>/dev/null || sudo mkdir -p "$hubdir"; } && { cp "$WORK/state.json" "$hubdir/" 2>/dev/null || sudo cp "$WORK/state.json" "$hubdir/"; } \
        && note "This station takes Field Test updates (change it on the Manager's Updates card)"
fi
if [ -n "$JOIN" ]; then   # the Manager finds these and checks in once it is running (System > Hub card)
    hubdir="$DEST/data/forms/submissions/manager/hub"
    mkdir -p "$hubdir" 2>/dev/null || sudo mkdir -p "$hubdir"
    ( umask 077; printf '%s' "$SKEY" > "$WORK/station.key" )
    HUB="$HUB" SID="$SID" NAME="$NAME" KIND="$KIND" CHAN="$CHAN" python3 -c 'import json,os,time
print(json.dumps({"hub_url": os.environ["HUB"], "station_id": os.environ["SID"], "name": os.environ["NAME"][:60], "kind": os.environ["KIND"],
  "channel": os.environ["CHAN"], "joined_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "next_due": 0}, indent=1))' > "$WORK/state.json"
    { cp "$WORK/station.key" "$WORK/state.json" "$hubdir/" 2>/dev/null || sudo cp "$WORK/station.key" "$WORK/state.json" "$hubdir/"; } &&
        { chmod 600 "$hubdir/station.key" 2>/dev/null || sudo chmod 600 "$hubdir/station.key"; } &&
        { [ -r "$hubdir/station.key" ] || sudo chown "$(id -u):$(id -g)" "$hubdir/station.key" "$hubdir/state.json"; } &&
        note "Hub details saved; the Manager checks in by itself once the setup is done" && rm -f "$SAVED"
    unset SKEY
    # 7 Nov 2026: which version this is, so the Manager's Updates card can tell when a newer one is out
    if [ -n "${REL_COMMIT:-}" ]; then
        updir="$DEST/data/forms/submissions/manager/update"
        mkdir -p "$updir" 2>/dev/null || { sudo mkdir -p "$updir" && sudo chown "$(id -u):$(id -g)" "$updir"; }
        printf '{"version": "%s", "commit": "%s", "at": "%s"}\n' "$(tr -d '[:space:]' < "$DEST/winlink_forms/VERSION")" \
            "$REL_COMMIT" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$updir/installed.json" 2>/dev/null
    fi
fi
if [ -n "$FROM" ]; then   # the content question offers the same station and code (kept private, removed after the copy)
    grep -q '^SHARE_FROM=' "$DEST/.env" 2>/dev/null || { printf 'SHARE_FROM=%s\n' "$FROM" >> "$DEST/.env"; chmod 600 "$DEST/.env"; }
    ( umask 077; printf '%s' "$CODE" > "$DEST/.share-code" )
fi

[ -n "${GET_SERVER_NO_RUN:-}" ] && exit 0
cd "$DEST" || exit 1
if command -v tmux >/dev/null 2>&1 && [ -z "${TMUX:-}" ]; then
    note "Starting the setup in tmux (reconnect any time with: tmux attach -t setup)"
    exec tmux new-session -A -s setup "cd '$DEST' && bash setup/setup.sh; echo; echo '(See the lines above.) Press Enter to close this window.'; read _"
else
    exec bash setup/setup.sh
fi
