#!/usr/bin/env bash
# run-all.sh - runs every test file in one go and says which ones passed (7 Nov 2026).
#
#     bash setup/tests/run-all.sh             from anywhere; changes nothing outside throwaway folders
#     bash setup/tests/run-all.sh -v          also shows each test's own output
#
# It runs: every test in winlink_forms/tests/ (the Manager), backup/tests/, usb_handoff/tests/,
# host/*/tests/, plus setup/tests/test_setup.sh and setup/tests/test_multiplatform.sh.
# One line per file (ok or FAIL), a total at the end. If anything fails it ends with an error code,
# and the last lines of each failed test's output are shown so you can see why.
# Needs: python3 with the Manager's packages (pip install -r winlink_forms/requirements.txt), and node.
# The whole run takes 3 to 5 minutes. Each file's name is printed before it starts.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
VERBOSE=0; [ "${1:-}" = "-v" ] && VERBOSE=1
LOGS="$(mktemp -d)"; trap 'rm -rf "$LOGS"' EXIT
passed=0; failed=0; failed_list=()

# run_one <folder to run from> <file, relative to that folder> <command...>
run_one() {
    local dir=$1 file=$2; shift 2
    local log="$LOGS/$(echo "$dir/$file" | tr '/' '_').log"
    local start=$SECONDS name="${dir#$REPO}/$file"
    name=${name#/}
    printf '  running  %s ... ' "$name"
    if (cd "$dir" && "$@" "$file") >"$log" 2>&1 </dev/null; then
        printf 'ok   (%ss)\n' $((SECONDS - start))
        passed=$((passed + 1))
    else
        printf 'FAIL (%ss)\n' $((SECONDS - start))
        failed=$((failed + 1)); failed_list+=("$name|$log")
    fi
    [ $VERBOSE = 1 ] && sed 's/^/      /' "$log"
    return 0
}

echo "Running every test. This takes 3 to 5 minutes; each file's name shows as it starts."
echo
echo "Manager (winlink_forms/tests):"
for f in "$REPO"/winlink_forms/tests/test_*.py; do run_one "$REPO/winlink_forms" "tests/$(basename "$f")" python3; done
for f in "$REPO"/winlink_forms/tests/test_*.js; do [ -e "$f" ] && run_one "$REPO/winlink_forms" "tests/$(basename "$f")" node; done

echo "Backups (backup/tests):"
for f in "$REPO"/backup/tests/test_*.py; do run_one "$REPO/backup" "tests/$(basename "$f")" python3; done

echo "USB hand-off (usb_handoff/tests):"
for f in "$REPO"/usb_handoff/tests/test_*.py; do run_one "$REPO/usb_handoff" "tests/$(basename "$f")" python3; done

echo "Boot stick (bootstick/tests):"
for f in "$REPO"/bootstick/tests/test_*.py; do run_one "$REPO" "${f#$REPO/}" python3; done

echo "Recovery Kit (recovery_kit/tests):"
for f in "$REPO"/recovery_kit/tests/test_*.py; do run_one "$REPO/recovery_kit" "tests/$(basename "$f")" python3; done

echo "Monitor (netwatch/tests):"
for f in "$REPO"/netwatch/tests/test_*.py; do run_one "$REPO/netwatch" "tests/$(basename "$f")" python3; done

echo "Hub (hub/test, node):"
run_one "$REPO/hub" "test/hub.test.mjs" node --test

echo "Host tools (host/*/tests):"
for f in "$REPO"/host/*/tests/test_*.py; do run_one "$REPO" "${f#$REPO/}" python3; done

echo "Installer (setup/tests):"
run_one "$REPO" setup/tests/test_setup.sh bash
run_one "$REPO" setup/tests/test_multiplatform.sh bash
run_one "$REPO" setup/tests/test_pick_lans_20261223.sh bash
run_one "$REPO" setup/tests/test_kit_lan_pins_20261224.py python3
run_one "$REPO" setup/tests/test_data_to_drive_20261224.sh bash
run_one "$REPO" setup/tests/test_cable_programs_20261224.sh bash
run_one "$REPO" setup/tests/test_kit_settings_nginx_20261223.sh bash
run_one "$REPO" setup/tests/test_web_addresses_20261227.sh bash
run_one "$REPO" setup/tests/test_release_verify_20261107.py python3
run_one "$REPO" setup/tests/test_installed_check_20261215.py python3
run_one "$REPO" setup/tests/test_ask_upkeep_20261217.py python3
run_one "$REPO" setup/tests/test_certbot_profile_20261217.py python3
run_one "$REPO" setup/tests/test_hub_update_20261108.py python3
run_one "$REPO" setup/tests/test_update_owners_20261201.py python3
run_one "$REPO" setup/tests/test_mac_server_20261122.sh bash
run_one "$REPO" setup/tests/test_release_notes_20261123.py python3
run_one "$REPO" setup/tests/test_guide_gate_20261213.py python3
run_one "$REPO" setup/tests/test_events_stay_20261225.sh bash
run_one "$REPO" setup/tests/test_first_install_signature_20261225.sh bash

echo
total=$((passed + failed))
if [ $failed -eq 0 ]; then
    echo "All $total test files passed."
    exit 0
fi
echo "$passed of $total test files passed, $failed failed:"
for item in "${failed_list[@]}"; do
    name=${item%%|*}; log=${item#*|}
    echo
    echo "  FAIL  $name  (last lines of its output):"
    tail -n 15 "$log" | sed 's/^/      /'
done
echo
echo "Fix the failed ones before pushing. Run one by itself to see all its output, e.g."
echo "  cd winlink_forms && python3 tests/<name>.py"
exit 1
