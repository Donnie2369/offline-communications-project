#!/usr/bin/env bash
# save-images.sh - refresh the Recovery Kit's copy of this server's Docker images (2026-10-21).
# The copy from 15 Oct held only 7 of the images (none of the ones built here).  This saves every image a
# container here uses, with the Recovery Kit helper's file names, SHA256SUMS and marker, so the helper's
# own weekly run carries on from it.  Reads Docker only; writes only into the images folder.
#   sudo bash setup/save-images.sh     (sudo: the Recovery Kit folder belongs to root)
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
. setup/progress.sh
D=data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images
mkdir -p "$D"
mapfile -t REFS < <(docker ps -a --format '{{.Image}}' | grep -v '^sha256:' | sort -u)
total=0; for r in "${REFS[@]}"; do s=$(docker image inspect -f '{{.Size}}' "$r" 2>/dev/null || echo 0); total=$((total+s)); done
free=$(df -B1 --output=avail "$D" | tail -1)
echo "== ${#REFS[@]} images, about $((total/1000000000)) GB unpacked; free here: $((free/1000000000)) GB"
[ "$free" -gt $((total + 5000000000)) ] || { echo "STOPPED: not enough free space (keeps 5 GB spare)."; exit 1; }
recs=(); k=0; ok=0
for r in "${REFS[@]}"; do
    k=$((k+1))
    n="$(printf '%s' "$r" | sed -E 's/[^A-Za-z0-9._+-]+/_/g; s/^[._]+//; s/[._]+$//' | cut -c1-120).tar"
    mb=$(( $(docker image inspect -f '{{.Size}}' "$r") / 1048576 ))
    if busy "Image $k of ${#REFS[@]}: $r ($mb MB)" $(( mb/80 + 3 )) docker save -o "$D/$n.part" "$r"; then
        mv -f "$D/$n.part" "$D/$n"; chmod 644 "$D/$n"; ok=$((ok+1))   # docker save makes it root-only; nginx must read it
        id=$(docker image inspect -f '{{.Id}}' "$r")
        sha=$(sha256sum "$D/$n" | cut -d' ' -f1); sz=$(stat -c %s "$D/$n")
        recs+=("$sha|$n|$sz|$r|$id")
    else rm -f "$D/$n.part"; fi
done
: > "$D/SHA256SUMS.new"
for x in "${recs[@]}"; do IFS='|' read -r sha n sz r id <<<"$x"; printf '%s  %s\n' "$sha" "$n" >> "$D/SHA256SUMS.new"; done
mv -f "$D/SHA256SUMS.new" "$D/SHA256SUMS"
python3 - "$D" "${recs[@]}" <<'PY'
import json, sys, time
d, recs = sys.argv[1], sys.argv[2:]
files = []
for x in recs:
    sha, n, sz, ref, iid = x.split('|')
    files.append({'name': n, 'size': int(sz), 'sha256': sha, 'check': 'made here from the running image', 'image': ref, 'image_id': iid})
json.dump({'made': time.strftime('%Y-%m-%d %H:%M:%S'), 'files': files}, open(d + '/.made-by-recovery-kit', 'w'), indent=1)
PY
printf 'Load an image back with:  docker load -i <file>.tar\nThese are the images the server was running on %s.\n' "$(date +%F)" > "$D/HOW-TO-USE.txt"
echo "== done: $ok of ${#REFS[@]} saved; folder now $(du -sh "$D" | cut -f1)"
ls -la "$D" | awk 'NR>1{print "   " $5, $9}'
