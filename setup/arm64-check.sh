#!/usr/bin/env bash
# arm64-check.sh - will every image this station uses run on this computer's processor?  (2026-10-22)
# Read only.  Run on the Pi (or any computer with Docker and internet):   bash setup/arm64-check.sh [arch]
#   arch: arm64 (default on a Pi), amd64, arm  -  asks each registry which processors an image is built for.
# Our own images (forms, media, netwatch, recovery helper...) are built on the Pi from python:3.x-slim,
# which has arm64, so they are checked through their base image.  See docs/PI-EDITION.md.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
want="${1:-}"
[ -n "$want" ] || case "$(uname -m)" in aarch64|arm64) want=arm64;; armv7*|armv6*) want=arm;; *) want=amd64;; esac
command -v docker >/dev/null || { echo "Docker is needed (it asks the registries)."; exit 1; }
images="$(grep -hoE "^[[:space:]]*image: *['\"]?[a-z0-9./_-]+(:[A-Za-z0-9._-]+)?" docker-compose.yml docker-compose.kit.yml 2>/dev/null \
          | sed -E "s/^[[:space:]]*image: *['\"]?//" ; grep -h '^FROM' ./*/Dockerfile | awk '{print $2}')"
echo "Images for $want (from docker-compose.yml, docker-compose.kit.yml and our Dockerfiles):"
bad=0
for img in $(echo "$images" | sort -u); do
    out="$(docker manifest inspect "$img" 2>/dev/null)"
    if [ -z "$out" ]; then printf '  ?     %s (could not ask the registry: no internet, or a private image)\n' "$img"; continue; fi
    archs="$(echo "$out" | python3 -c 'import json,sys
d=json.load(sys.stdin)
m=d.get("manifests")
print(" ".join(sorted({x["platform"]["architecture"]+("/"+x["platform"].get("variant","") if x["platform"].get("variant") else "") for x in m if x.get("platform",{}).get("architecture") not in (None,"unknown")})) if m else "single")')"
    if [ "$archs" = single ]; then printf '  ?     %s (one-processor image; check by pulling it)\n' "$img"
    elif echo " $archs " | grep -qE " $want(/[a-z0-9]+)? "; then printf '  OK    %s\n' "$img"
    else printf '  NO    %s (built for: %s)\n' "$img" "$archs"; bad=$((bad+1)); fi
done
case "$want" in arm64) echo "Note: mongo:7.0 (the UniFi controller's database) needs ARMv8.2: a Raspberry Pi 5 is fine, a Pi 4 is not.";; esac
echo "Done: $bad image(s) not built for $want."
[ "$bad" -eq 0 ]
