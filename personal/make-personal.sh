#!/usr/bin/env bash
# make-personal.sh - builds the personal edition folder and its zip (2026-10-21).
#
#   bash personal/make-personal.sh [--kiwix-from DIR] [--out DIR]      from the repository
#
# Needs Go (https://go.dev) on the building computer; the result needs nothing installed.
#   --kiwix-from DIR   a folder holding kiwix-tools_<platform>-<version>.tar.gz/.zip archives (for example
#                      a station's Recovery Kit: data/recovery-kit/5-utilities/kiwix-tools...).  Without it,
#                      the first 'get' brings kiwix-serve from the station instead.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$PWD"; KIWIX=""
while [ $# -gt 0 ]; do
    case "$1" in --kiwix-from) KIWIX="$2"; shift 2;; --out) OUT="$2"; shift 2;; *) echo "unknown: $1"; exit 2;; esac
done
command -v go >/dev/null || { echo "Go is needed to build (https://go.dev/dl)."; exit 1; }
NAME="KJ6TTN-Personal-$(date +%Y%m%d)"
STAGE="$(mktemp -d)"; trap 'rm -rf "$STAGE"' EXIT
D="$STAGE/$NAME"; mkdir -p "$D/bin" "$D/site"
echo "== Building the program for 6 systems"
for t in windows/amd64 windows/arm64 darwin/amd64 darwin/arm64 linux/amd64 linux/arm64; do
    os="${t%/*}"; arch="${t#*/}"; ext=""; [ "$os" = windows ] && ext=.exe
    (cd "$REPO/personal/src" && GOOS="$os" GOARCH="$arch" CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" \
        -o "$D/bin/$os-$arch/kj6ttn-personal$ext" .)
    echo "   $os-$arch"
done
cp -r "$REPO/site/info" "$D/site/info"
cp "$REPO/personal/launchers/"* "$REPO/personal/START-HERE.txt" "$D/"
if [ -n "$KIWIX" ]; then
    echo "== kiwix-serve from $KIWIX"
    declare -A PLAT=([linux-amd64]='linux-x86_64' [linux-arm64]='linux-aarch64' [windows-amd64]='win-(x86_64|amd64|x64)'
                     [windows-arm64]='win-(arm64|aarch64)' [darwin-amd64]='macos-x86_64' [darwin-arm64]='macos-(arm64|aarch64)')
    for k in "${!PLAT[@]}"; do
        a="$(find "$KIWIX" -type f -regextype posix-extended -regex ".*/kiwix-tools_${PLAT[$k]}-[0-9.]+\.(tar\.gz|zip)" | sort -V | tail -1)"
        [ -n "$a" ] || { echo "   $k: none in that folder"; continue; }
        mkdir -p "$D/kiwix/$k"; t="$(mktemp -d)"
        case "$a" in *.zip) (cd "$t" && python3 -m zipfile -e "$a" .);; *) tar -xzf "$a" -C "$t";; esac
        f="$(find "$t" -type f \( -name kiwix-serve -o -name kiwix-serve.exe \) | head -1)"
        [ -n "$f" ] && install -m 755 "$f" "$D/kiwix/$k/" && echo "   $k: $(basename "$a")"
        rm -rf "$t"
    done
fi
mkdir -p "$OUT"
(cd "$STAGE" && python3 - "$NAME" "$OUT/$NAME.zip" <<'PY'
import os, sys, zipfile
name, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk(name):
        for f in files:
            p = os.path.join(root, f)
            z.write(p)          # keeps the run permission for Mac and Linux
PY
)
echo "== $OUT/$NAME.zip ($(du -h "$OUT/$NAME.zip" | cut -f1))"
echo "   Unzip it onto a USB drive or into any folder, then read START-HERE.txt."
