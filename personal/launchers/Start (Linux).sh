#!/bin/bash
# KJ6TTN offline library, personal edition: start it and open the browser.
#   bash "Start (Linux).sh"        (works even where the drive does not allow running programs directly)
cd "$(dirname "$0")" || exit 1
case "$(uname -m)" in aarch64|arm64) A=arm64;; *) A=amd64;; esac
P="./bin/linux-$A/kj6ttn-personal"
[ -x "$P" ] || chmod +x "$P" kiwix/*/kiwix-serve 2>/dev/null
"$P" "$@"
