#!/bin/bash
# Copy or update the library from a station, with a code from its Manager.
cd "$(dirname "$0")" || exit 1
case "$(uname -m)" in arm64) A=arm64;; *) A=amd64;; esac
"./bin/darwin-$A/kj6ttn-personal" get "$@"
read -r -p "Press Enter to close. "
