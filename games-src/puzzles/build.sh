#!/usr/bin/env bash
# Rebuild the puzzle collection for the offline website (2026-10-25).
# Needs: git, perl, python3, emscripten (Ubuntu: sudo apt install emscripten; tested with 3.1.6).
#   bash games-src/puzzles/build.sh            -> writes site/info/games/puzzles/
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "$HERE/../.." && pwd)"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
echo "Getting Simon Tatham's puzzles 1.3.2 (MIT) ..."
git clone -q https://github.com/ghewgill/puzzles "$WORK/sgt"
cd "$WORK/sgt" && git checkout -q 01c3e382d9c7013f0bb4eb9f1ff2d19bb05d4241
git apply "$HERE/sgt-puzzles-1.3.2-kj6ttn.patch"
perl mkfiles.pl >/dev/null
sed -i 's/^CFLAGS = -DSLOW_SYSTEM/CFLAGS = -O2 -DSLOW_SYSTEM/' Makefile.emcc
sed -i 's/-s ASM_JS=1/-s WASM=0 --memory-init-file 0 -s EXPORTED_RUNTIME_METHODS=["cwrap"] -s ALLOW_MEMORY_GROWTH=1/g' Makefile.emcc
mkdir -p out
echo "Compiling 39 puzzles (a few minutes) ..."
make -j"$(nproc)" -f Makefile.emcc OUTPREFIX=out/ >/dev/null
OUT="$REPO/site/info/games/puzzles"; rm -rf "$OUT"
python3 "$HERE/make_puzzles.py" "$WORK/sgt" "$WORK/sgt/out" "$OUT"
cp "$HERE/phone.js" "$HERE/puzzles.css" "$OUT/"
echo "Done: $OUT"
