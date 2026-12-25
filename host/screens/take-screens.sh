#!/usr/bin/env bash
# take-screens - full-size pictures of the website and Manager for the owner (27 Oct 2026).
# Reads pages only; changes nothing on the server. Pictures go to ~/screens-20261027/.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HOME/screens-20261027"; mkdir -p "$OUT"
IMG=mcr.microsoft.com/playwright/python:v1.48.0-jammy
echo "1/3 Getting the screenshot tool."
if docker image inspect "$IMG" >/dev/null 2>&1; then echo "   Already here."
else echo "   First time only: about 2 GB, usually 3 to 6 minutes. Docker shows its own progress lines."
     docker pull "$IMG" || { echo "STOPPED: could not download the tool (internet?). Nothing changed."; exit 1; }
fi
echo "2/3 The Manager sign-in (used once for the two Manager pictures; not shown, not saved)."
read -r -p "   Manager user name: " U
read -r -s -p "   Manager password: " P; echo
echo "3/3 Taking the pictures (about 1 minute; each line appears as a picture is saved)..."
printf '%s\n%s\n' "$U" "$P" | docker run --rm -i --network host --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$OUT":/out -v "$HERE/shoot.py":/shoot.py:ro "$IMG" python3 /shoot.py
unset P
echo ""
ls -l "$OUT"
echo "Pictures are in $OUT. Tell the project team: they copy them to the laptop with WinSCP."
echo "To remove the tool afterwards (frees about 2 GB):  docker image rm $IMG"
