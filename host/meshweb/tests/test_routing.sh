#!/bin/bash
# The mesh website's routes and firewall in throwaway networks (needs root, iproute2, iptables, python3, curl).
# srv = the station: "eth0" to its gateway (default route), "mesh0" to the node, a bridge with a "container" web
# server behind a port 80 forward, like Docker's.  node = the AREDN node: far = a visitor across the mesh,
# lan = a computer on the node's own LAN.  gw = the station's gateway; the node also reaches the station through it.
#   STRICT=1  strict sender check on every adapter    NODEF=1  no default route (station offline)
D=$(cd "$(dirname "$0")/.." && pwd); F=0
ok() { if eval "$2" >/dev/null 2>&1; then echo "  ok   $1"; else echo "  FAIL $1"; F=1; fi; }
NS="mwsrv mwnode mwfar mwlan mwgw mwct"
clean() { for n in $NS; do ip netns pids $n 2>/dev/null | xargs -r kill 2>/dev/null; ip netns del $n 2>/dev/null; done; }
trap clean EXIT; clean
command -v ping >/dev/null || { echo "SKIPPED: needs ping"; exit 0; }
for n in $NS; do ip netns add $n; ip -n $n link set lo up; done
S="ip netns exec mwsrv"
ln() { ip link add $2 netns $1 type veth peer name $4 netns $3; ip -n $1 link set $2 up; ip -n $3 link set $4 up; }
# node LAN = a bridge in the node
ip -n mwnode link add lan type bridge; ip -n mwnode link set lan up; ip -n mwnode addr add 10.10.69.129/27 dev lan
ln mwsrv mesh0 mwnode l1; ln mwlan e0 mwnode l2; ip -n mwnode link set l1 master lan; ip -n mwnode link set l2 master lan
ip -n mwlan addr add 10.10.69.131/27 dev e0; ip -n mwlan route add default via 10.10.69.129
ln mwfar e0 mwnode rf; ip -n mwnode addr add 10.50.1.1/24 dev rf; ip -n mwfar addr add 10.50.1.7/24 dev e0; ip -n mwfar route add 10.0.0.0/8 via 10.50.1.1
ln mwgw gw0 mwnode wan; ip -n mwgw addr add 192.168.211.1/24 dev gw0; ip -n mwnode addr add 192.168.211.123/24 dev wan; ip -n mwnode route add default via 192.168.211.1
ln mwgw gw1 mwsrv eth0; ip -n mwgw addr add 192.168.208.1/24 dev gw1; ip -n mwsrv addr add 192.168.208.83/24 dev eth0
[ -n "$NODEF" ] && ip -n mwsrv route add 192.168.211.0/24 via 192.168.208.1 || ip -n mwsrv route add default via 192.168.208.1
for n in mwnode mwgw mwsrv; do ip netns exec $n sysctl -qw net.ipv4.ip_forward=1; done
ip netns exec mwnode iptables -t nat -A POSTROUTING -o wan -j MASQUERADE
# container
ip -n mwsrv link add br0 type bridge; ip -n mwsrv link set br0 up; ip -n mwsrv addr add 172.18.0.1/16 dev br0
ln mwct e0 mwsrv v0; ip -n mwsrv link set v0 master br0; ip -n mwct addr add 172.18.0.2/16 dev e0; ip -n mwct route add default via 172.18.0.1
$S iptables -P FORWARD DROP; $S iptables -N DOCKER-USER; $S iptables -A FORWARD -j DOCKER-USER
$S iptables -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT; $S iptables -A FORWARD -o br0 -m conntrack --ctstate DNAT -j ACCEPT; $S iptables -A FORWARD -i br0 -j ACCEPT
for p in 80 443; do $S iptables -t nat -A PREROUTING -m addrtype --dst-type LOCAL ! -i br0 -p tcp --dport $p -j DNAT --to 172.18.0.2:$p; done
$S iptables -t nat -A POSTROUTING -s 172.18.0.0/16 ! -o br0 -j MASQUERADE
cat > /tmp/mw-web.py <<'P'
import http.server,sys
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def do_GET(s):
        b=('from '+s.client_address[0]+' ').encode()+b'x'*300000; s.send_response(200); s.send_header('Content-Length',str(len(b))); s.end_headers()
        try: s.wfile.write(b)
        except OSError: pass
http.server.ThreadingHTTPServer(('',int(sys.argv[1])),H).serve_forever()
P
for p in 80 443; do ip netns exec mwct python3 /tmp/mw-web.py $p & done
for p in 22 8774; do $S python3 /tmp/mw-web.py $p & done
sleep 1
C="curl -s -m 4"; far="ip netns exec mwfar"; lan="ip netns exec mwlan"
MAIN0=$(ip -n mwsrv route show table main)
# --- the package: the firewall first, then the address and routes as netplan writes them
python3 $D/meshweb.py firewall --if mesh0 > /tmp/mw-fw.sh; $S sh /tmp/mw-fw.sh; $S sh /tmp/mw-fw.sh >/dev/null
[ -n "$STRICT" ] && for i in all eth0 br0 mesh0; do $S sysctl -qw net.ipv4.conf.$i.rp_filter=1; done
A=10.10.69.142
ip -n mwsrv addr add $A/32 dev mesh0
ip -n mwsrv route add 10.10.69.128/27 dev mesh0 scope link table 142
for n in 10.0.0.0/8 44.32.112.0/20; do ip -n mwsrv route add $n via 10.10.69.129 dev mesh0 onlink table 142; done
ip -n mwsrv rule add from $A/32 table 142 priority 1420; ip -n mwsrv rule add fwmark 5153 table 142 priority 1421
echo "--- routing (STRICT=${STRICT:-0} NODEF=${NODEF:-0})"
ok "a visitor across the mesh gets the page, whole, seen by their own address" "$far $C http://$A/ | head -c 40 | grep -q 'from 10.50.1.7 '"
ok "the page arrives complete" "[ \$($far $C http://$A/ | wc -c) -gt 300000 ]"
ok "a computer on the node's LAN gets it too" "$lan $C http://$A/ | head -c 40 | grep -q 'from 10.10.69.131 '"
ok "ping from the mesh is answered" "$far ping -c1 -W2 $A"
ok "ping from the node is answered" "ip netns exec mwnode ping -c1 -W2 $A"
ok "https from the mesh: closed" "! $far $C http://$A:443/"
ok "SSH from the mesh: closed" "! $far $C http://$A:22/"
ok "Pat (8774) from the mesh: closed" "! $far $C http://$A:8774/"
ok "SSH from the node's LAN to the mesh address: closed" "! $lan $C http://$A:22/"
ip -n mwfar route add 192.168.208.83 via 10.50.1.1; ip -n mwnode route add 192.168.208.83 via $A dev lan onlink table 7; ip -n mwnode rule add iif rf table 7
ok "the server's own number sent in through the mesh cable: SSH still closed" "! $far $C http://192.168.208.83:22/"
ip -n mwnode rule del iif rf table 7
ok "the server can't be used to reach the station's gateway from the mesh" "ip -n mwfar route add 192.168.208.1 via 10.50.1.1; ip -n mwnode route add 192.168.208.1 via $A dev lan onlink; ! $far ping -c1 -W1 192.168.208.1"
ip -n mwnode route del 192.168.208.1
ok "the node's LAN still reaches the station the old way, as before (web)" "$lan $C http://192.168.208.83/ | head -c 40 | grep -q 'from 192.168.211.123 '"
ok "the node's LAN still reaches Pat the old way" "$lan $C http://192.168.208.83:8774/ | head -c 40 | grep -q 'from 192.168.211.123 '"
ok "the station's own network still works" "ip netns exec mwgw $C http://192.168.208.83/ | head -c 40 | grep -q 'from 192.168.208.1 '"
ok "the station's own routes are unchanged" "[ \"\$(ip -n mwsrv route show table main)\" = \"$MAIN0\" ]"
ok "the station starts nothing into the mesh" "! $S ping -c1 -W1 -I mesh0 10.50.1.7 || true; ! $S curl -s -m2 --interface $A http://10.50.1.7:22/"
$S iptables -t nat -A OUTPUT -m addrtype --dst-type LOCAL ! -d 127.0.0.0/8 -p tcp --dport 80 -j DNAT --to 172.18.0.2:80
ok "the check step: the server asking its own mesh number counts as a mesh visitor" "$S $C --interface $A http://$A/ | head -c 40 | grep -q 'from $A '"
[ $F = 0 ] && echo "ALL PASSED"; exit $F
