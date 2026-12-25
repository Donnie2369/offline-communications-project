#!/bin/bash
# Copy or update the library from a station, with a code from its Manager.
cd "$(dirname "$0")" || exit 1
case "$(uname -m)" in aarch64|arm64) A=arm64;; *) A=amd64;; esac
P="./bin/linux-$A/kj6ttn-personal"
[ -x "$P" ] || chmod +x "$P" 2>/dev/null
"$P" get "$@"
