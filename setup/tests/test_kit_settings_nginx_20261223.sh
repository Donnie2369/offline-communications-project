#!/usr/bin/env bash
# test_kit_settings_nginx_20261223.sh - a new station's web server settings come from the repository, never from
# another station's kit-settings file (23 Dec 2026: the Trailer got an older copy, so its .local name was refused
# and sign-in jumped to kj6ttn.com).  Throwaway folders only.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fails=0
check() { local name="$1"; shift; if "$@"; then echo "ok   $name"; else echo "FAIL $name"; fails=$((fails+1)); fi; }
note() { :; }
eval "$(sed -n '/^start_settings() {/,/^}/p' "$REPO/setup/setup.sh")"

APP="$T/app"; mkdir -p "$APP/nginx" "$APP/site/grav-user" "$APP/site/info"
cp "$REPO/nginx/nginx.conf" "$APP/nginx/nginx.conf"
mkdir -p "$T/kit/nginx/httproot" "$T/kit/info"
echo "# an OLD copy from another station" > "$T/kit/nginx/nginx.conf"
echo "hello" > "$T/kit/info/page.md"; echo "x" > "$T/kit/nginx/httproot/a.html"
tar czf "$T/kit-settings-20261201.tar.gz" -C "$T/kit" nginx info
SETUP_KIT_SETTINGS="$T/kit-settings-20261201.tar.gz" start_settings
check "the other station's info pages are unpacked" test -f "$APP/data/info/page.md"
check "its httproot is unpacked" test -f "$APP/data/nginx/httproot/a.html"
check "its nginx.conf is NOT used" bash -c '! grep -q "OLD copy" "$0"' "$APP/data/nginx/nginx.conf"
check "the repository's nginx.conf is used" cmp -s "$REPO/nginx/nginx.conf" "$APP/data/nginx/nginx.conf"
echo "# this station's own edits" >> "$APP/data/nginx/nginx.conf"
SETUP_KIT_SETTINGS="$T/kit-settings-20261201.tar.gz" start_settings
check "a second run keeps this station's own copy" grep -q "this station's own edits" "$APP/data/nginx/nginx.conf"
check "make-kit-settings no longer packs nginx.conf" bash -c '! grep -E "^for p in .*nginx/nginx.conf" "$0"' "$REPO/setup/make-kit-settings.sh"
[ "$fails" -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
