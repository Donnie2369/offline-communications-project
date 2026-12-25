#!/bin/sh
# uos-firewall.sh - UniFi OS Server's ports only from the kit's devices and ops networks (2026-10-22).
# NOT YET TRIED ON HARDWARE.   sudo bash setup/unifi/uos-firewall.sh        on
#                              sudo bash setup/unifi/uos-firewall.sh off    remove it
# UniFi OS Server runs on the host (Podman) and listens on every address; this keeps LAN 1 (Starlink / EOC)
# and the public Wi-Fi away from it.  Its own chain only; the kit firewall and Docker are left alone.
set -e
ipt() { iptables -w "$@"; }
if [ "${1:-on}" = off ]; then
    ipt -D INPUT -j KJ6TTN-UOS 2>/dev/null || true
    ipt -D FORWARD -j KJ6TTN-UOS-FWD 2>/dev/null || true
    for c in KJ6TTN-UOS KJ6TTN-UOS-FWD; do ipt -F $c 2>/dev/null || true; ipt -X $c 2>/dev/null || true; done
    echo "UniFi OS Server firewall chains removed"; exit 0
fi
ipt -N KJ6TTN-UOS 2>/dev/null || ipt -F KJ6TTN-UOS
ipt -C INPUT -j KJ6TTN-UOS 2>/dev/null || ipt -I INPUT 1 -j KJ6TTN-UOS
for net in 192.168.223.0/24 192.168.210.0/24 127.0.0.0/8; do
    ipt -A KJ6TTN-UOS -s $net -j RETURN
done
ipt -A KJ6TTN-UOS -p tcp -m multiport --dports 11443,8080,8443,8880,8843 -j DROP
ipt -A KJ6TTN-UOS -p udp -m multiport --dports 3478,10001,1900 -j DROP
ipt -A KJ6TTN-UOS -j RETURN
# If Podman publishes the ports by forwarding (netavark), they pass FORWARD instead of INPUT: same rule there.
ipt -N KJ6TTN-UOS-FWD 2>/dev/null || ipt -F KJ6TTN-UOS-FWD
ipt -C FORWARD -j KJ6TTN-UOS-FWD 2>/dev/null || ipt -I FORWARD 1 -j KJ6TTN-UOS-FWD
for net in 192.168.223.0/24 192.168.210.0/24 127.0.0.0/8; do
    ipt -A KJ6TTN-UOS-FWD -s $net -j RETURN
done
for p in 11443 8080 8443 8880 8843; do
    ipt -A KJ6TTN-UOS-FWD -p tcp -m conntrack --ctstate DNAT --ctorigdstport $p -j DROP
done
for p in 3478 10001 1900; do
    ipt -A KJ6TTN-UOS-FWD -p udp -m conntrack --ctstate DNAT --ctorigdstport $p -j DROP
done
ipt -A KJ6TTN-UOS-FWD -j RETURN
echo "UniFi OS Server ports: devices and ops networks only (on)"
