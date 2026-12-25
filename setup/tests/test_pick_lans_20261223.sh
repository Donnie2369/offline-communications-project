#!/usr/bin/env bash
# test_pick_lans_20261223.sh - setup's choice of LAN 1 and LAN 2 (23 Dec 2026, first offline Trailer build:
# with no internet cable both came out as enp1s0).  Changes nothing; runs the function alone.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
eval "$(sed -n '/^pick_lans() {/,/^}/p' "$REPO/setup/setup.sh")"
fails=0
check() { local want="$1"; shift; local got; got="$("$@")"
    if [ "$got" = "$want" ]; then echo "ok   $want"; else echo "FAIL want '$want' got '$got'  ($*)"; fails=$((fails+1)); fi; }
unset SETUP_LAN1 SETUP_LAN2
check "enp1s0 enp2s0" pick_lans ""        enp1s0 enp2s0     # no internet cable (the Trailer)
check "enp2s0 enp1s0" pick_lans enp2s0    enp1s0 enp2s0     # internet on the second port
check "enp1s0 enp2s0" pick_lans enp1s0    enp1s0 enp2s0     # internet on the first port
check "enp1s0 enp2s0" pick_lans wlp2s0    enp1s0 enp2s0     # only Wi-Fi internet: LAN 1 stays wired
check "eth0 -"        pick_lans ""        eth0              # one port: no LAN 2 (setup's one-port path takes over)
check "enp1s0 -"      pick_lans ""                          # no wired ports listed
SETUP_LAN1=enp2s0 check "enp2s0 enp1s0" pick_lans "" enp1s0 enp2s0   # only LAN 1 named: LAN 2 is the other
SETUP_LAN1=enp1s0 SETUP_LAN2=enp2s0 check "enp1s0 enp2s0" pick_lans enp2s0 enp1s0 enp2s0
SETUP_LAN1=enp1s0 SETUP_LAN2=enp1s0 check "enp1s0 enp1s0" pick_lans "" enp1s0 enp2s0  # both named the same: setup refuses
grep -q 'LAN 1 and LAN 2 came out as the same port' "$REPO/setup/setup.sh" && echo "ok   setup refuses the same port twice" || { echo "FAIL refusal missing"; fails=$((fails+1)); }
[ "$fails" -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
