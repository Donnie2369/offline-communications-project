#!/bin/bash
# meshweb: the station's public website over the AREDN mesh, by a USB network adapter of its own.
#   bash install.sh look            reads only: is everything as expected?  Changes nothing.
#   sudo bash install.sh install    the firewall first, then the page rules, then the adapter's address.
#                                   Keep the adapter's cable OUT until this has finished.
#   sudo bash install.sh check      after the cable is in: tests it all.
#   sudo bash install.sh undo       puts everything back.
# station.conf beside this file: ADDR=10.x.x.x/nn (the adapter's address) and GW=10.x.x.x (the node).  MAC= only
# when there is more than one USB adapter.  APP= if the station isn't in ~/docker/auxcomm.
set -u
D=$(cd "$(dirname "$0")" && pwd)
MODE=${1:-look}
ADDR=; GW=; MAC=; APP=
[ -f "$D/station.conf" ] && . "$D/station.conf"
OWNER=${SUDO_USER:-$(id -un)}; HOMEDIR=$(getent passwd "$OWNER" | cut -d: -f6)
APP=${APP:-$HOMEDIR/docker/auxcomm}
CONF=$APP/data/nginx/nginx.conf
FW=/usr/local/sbin/kj6ttn-meshweb-firewall
UNIT=/etc/systemd/system/kj6ttn-meshweb-firewall.service
NP=/etc/netplan/60-kj6ttn-mesh.yaml
SAVE=/var/lib/kj6ttn-meshweb
SYS=${MESHWEB_SYS:-/sys/class/net}          # tests only
IP=${ADDR%/*}; BAD=0
ok() { echo "OK    $*"; }
fail() { echo "FAIL  $*"; BAD=$((BAD+1)); }
info() { echo "      $*"; }
stop() { echo "STOP  $*"; echo "Nothing more was changed."; exit 1; }

# the adapter: a USB network adapter; the one in station.conf, or the only one
IF=; SEEN=
for p in "$SYS"/*; do
  n=${p##*/}
  case "$(readlink -f "$p/device" 2>/dev/null)" in */usb*) ;; *) continue ;; esac
  [ -e "$p/wireless" ] && continue
  m=$(cat "$p/address")
  SEEN="$SEEN $n($m)"
  if [ -n "$MAC" ]; then [ "$m" = "$MAC" ] && IF=$n; else IF=$n; fi
done
COUNT=$(echo $SEEN | wc -w)
[ -z "$MAC" ] && [ "$COUNT" -gt 1 ] && IF=
[ -n "$IF" ] && MAC=$(cat $SYS/$IF/address)
cable() { [ "$(cat $SYS/$IF/carrier 2>/dev/null)" = 1 ]; }
DEFROUTE=$(ip -4 route show default)

common() {
  [ -n "$ADDR" ] && [ -n "$GW" ] && ok "settings: the site will be at $IP, by the node $GW" || fail "station.conf has no ADDR or GW"
  [ -f "$CONF" ] && ok "found the web server's settings" || fail "no $CONF"
  docker exec nginx nginx -t >/dev/null 2>&1 && ok "the web server is running and its settings are good" || fail "the web server isn't running, or its settings don't pass"
  if [ -n "$IF" ]; then ok "USB network adapter: $IF ($MAC)"
  elif [ "$COUNT" = 0 ]; then fail "no USB network adapter found. Plug it into the server (USB end only, no network cable)."
  else fail "more than one USB network adapter:$SEEN. Tell which one with MAC= in station.conf."; fi
  if [ -n "$IF" ] && echo "$DEFROUTE" | grep -q "dev $IF "; then fail "$IF is this server's own way to the network. It can't be used for the mesh."; fi
}
newconf() {  # the patched web server settings, in $T/new.conf
  T=$(mktemp -d); cp "$CONF" "$T/old.conf" 2>/dev/null || return 1
  python3 -I "$D/meshweb.py" nginx "$T/old.conf" "$T/new.conf" > "$T/said" 2>&1
}

case $MODE in
look)
  echo "Looking only. Nothing is changed. $(hostname), $(date '+%d %b %Y %H:%M')"
  common
  if [ -n "$IF" ]; then
    if cable && [ ! -f "$FW" ]; then fail "a network cable is in the adapter. Take it out until the install is done."; else ok "the adapter's cable is as it should be"; fi
  fi
  if newconf; then ok "page rules fit this station's web settings: $(cat "$T/said")"; else fail "page rules: $(cat "$T/said" 2>/dev/null)"; fi
  [ -n "${T:-}" ] && rm -rf "$T"
  systemctl is-active --quiet systemd-networkd && ok "the network is run by networkd" || fail "networkd isn't running the network here"
  OTHER=$(ip rule show | grep -E "fwmark 0x1421|lookup 142( |$)|^142[01]:" | grep -v "from $IP lookup 142\|fwmark 0x1421 lookup 142")
  [ -z "$OTHER" ] && ok "the routing table and mark are free" || fail "already in use: $OTHER"
  # do the node's own computers show up with 10.x numbers when they come in through the station's network?
  TEN=$(docker logs --since 720h nginx 2>/dev/null | awk '$1 ~ /^10\./ {print $1}' | sort | uniq -c | sort -rn | head -5)
  [ -z "$TEN" ] && ok "no visitor comes in with a 10.x number today, so nobody loses the Manager" || { fail "visitors already come in with 10.x numbers (they would count as mesh):"; echo "$TEN"; }
  echo "--- for the record"
  info "default route: $DEFROUTE"
  ip -br addr | grep -vE "^(veth|br-|docker|lo)" | sed 's/^/      /'
  info "release: $(cat "$APP/VERSION" "$APP/release/VERSION" 2>/dev/null | head -1)"
  info "sender check: $(sysctl -n net.ipv4.conf.all.rp_filter) all, $(sysctl -n net.ipv4.conf.default.rp_filter) new adapters"
  info "Pat stations at 10.x numbers: $(grep -oE '(@|//)10\.[0-9.]+' "$APP/data/pat/config.json" 2>/dev/null | tr -d '@/' | sort -u | tr '\n' ' ')"
  ;;
install)
  [ "$(id -u)" = 0 ] || stop "run it with sudo"
  common; [ $BAD = 0 ] || stop "fix the FAIL lines first"
  if cable && ! iptables -S KJ6TTN-MESH-IN >/dev/null 2>&1; then stop "take the network cable out of the adapter first"; fi
  newconf || stop "page rules: $(cat "$T/said")"
  OUT=$T/netplan.yaml
  python3 -I "$D/meshweb.py" netplan --mac "$MAC" --addr "$ADDR" --gw "$GW" > "$OUT" || stop "the adapter's settings could not be made"
  python3 -I "$D/meshweb.py" firewall --if "$IF" > "$T/fw" || stop "the firewall could not be made"
  # would remaking the network files change anything but our adapter?  Try it in a copy.
  mkdir -p "$T/root/etc" "$T/root2/etc"; cp -a /etc/netplan "$T/root/etc/"; rm -f "$T/root$NP"
  netplan generate --root-dir "$T/root" >/dev/null 2>&1
  for f in "$T"/root/run/systemd/network/*; do [ -e "$f" ] || continue
    cmp -s "$f" "/run/systemd/network/${f##*/}" || stop "this server's saved network settings differ from the ones in use (${f##*/}). They need a look first."
  done
  mkdir -p "$SAVE"; chmod 700 "$SAVE"
  # 1. the firewall
  install -m 755 "$T/fw" "$FW"
  python3 -I -c "import sys; sys.path.insert(0, sys.argv[1]); import meshweb; print(meshweb.UNIT, end='')" "$D" > "$UNIT"
  systemctl daemon-reload; systemctl enable kj6ttn-meshweb-firewall >/dev/null 2>&1; systemctl restart kj6ttn-meshweb-firewall
  if systemctl is-active --quiet kj6ttn-meshweb-firewall && iptables -C INPUT -j KJ6TTN-MESH-IN 2>/dev/null; then ok "firewall on, before anything else"
  else stop "the firewall did not start. Keep the cable out."; fi
  # 2. the page rules, written in place (the web server holds on to this very file)
  if ! cmp -s "$T/old.conf" "$T/new.conf"; then
    KEEP=$CONF.before-meshweb-$(date +%Y%m%d%H%M); cp -a "$CONF" "$KEEP"; [ -f "$SAVE/nginx.before" ] || echo "$KEEP" > "$SAVE/nginx.before"
    cat "$T/new.conf" > "$CONF"; md5sum < "$CONF" > "$SAVE/nginx.md5"
    if docker exec nginx nginx -t >"$T/t" 2>&1 && docker exec nginx nginx -s reload >/dev/null 2>&1; then ok "page rules in"
    else cat "$KEEP" > "$CONF"; grep emerg "$T/t"; stop "the web server refused the page rules. The old ones are back and in use."; fi
  else ok "page rules were already in"; fi
  # 3. the adapter's address
  install -m 600 "$OUT" "$NP"
  if netplan generate >"$T/g" 2>&1; then networkctl reload; networkctl reconfigure "$IF" 2>/dev/null; sleep 3; ok "adapter set to $IP"
  else rm -f "$NP"; netplan generate; cat "$T/g"; stop "the adapter's settings were refused and taken out again."; fi
  rm -rf "$T"
  [ "$(ip -4 route show default)" = "$DEFROUTE" ] && ok "the server's own network is unchanged" || fail "the server's default route changed: $(ip -4 route show default)"
  H=$(curl -s -o /dev/null -m 10 -w '%{http_code}' -H "Host: kj6ttn.com" http://127.0.0.1/); case $H in 200|30[1278]) ok "the website still answers here";; *) fail "the website answered $H here";; esac
  echo; [ $BAD = 0 ] && echo "INSTALLED. Now plug the cable in, wait 30 seconds, and run:  sudo bash $D/install.sh check" || echo "$BAD FAIL. Keep the cable out and send this screen."
  ;;
check)
  [ "$(id -u)" = 0 ] || stop "run it with sudo"
  [ -n "$IF" ] || stop "the USB adapter isn't there"
  systemctl is-active --quiet kj6ttn-meshweb-firewall && iptables -C INPUT -j KJ6TTN-MESH-IN 2>/dev/null && iptables -C DOCKER-USER -j KJ6TTN-MESH-FWD 2>/dev/null && ok "firewall on" || fail "firewall NOT on: take the cable out"
  cable && ok "the cable is in" || fail "no signal on the cable"
  ip -4 addr show dev "$IF" | grep -q "inet $IP/32" && ok "address $IP" || fail "address: $(ip -4 -br addr show dev "$IF")"
  [ "$(ip -4 addr show dev "$IF" | grep -c inet)" = 1 ] || fail "the adapter has other addresses as well"
  ip rule show | grep -q "from $IP lookup 142" && ip rule show | grep -q "fwmark 0x1421 lookup 142" && ok "answers go back by the mesh cable" || fail "the adapter's routing rules are missing"
  ip -4 route show | grep -q "dev $IF" && fail "the adapter is in the station's own routes" || ok "the station's own routes don't use it"
  if ping -c 3 -W 2 -I "$IP" "$GW" >/dev/null 2>&1; then ok "the node answers"; else fail "the node $GW doesn't answer"; fi
  if command -v arping >/dev/null; then arping -D -q -c 2 -I "$IF" "$IP" >/dev/null 2>&1 || info "note: something else may be using $IP (arping)"; fi
  # as a mesh visitor (our own mesh number counts as one)
  say() { curl -s -o /dev/null -m 10 -w '%{http_code}' --interface "$IP" "http://$IP$1" ; }
  c=$(say /); [ "$c" = 200 ] && ok "home page opens for a mesh visitor" || fail "home page: $c"
  c=$(say /info/); [ "$c" = 200 ] && ok "information page opens" || fail "information page: $c"
  for u in /forms/login /forms/manager /forms/send /pat/ /filebrowser/ /recovery/; do c=$(say $u); [ "$c" = 403 ] && ok "$u refused" || fail "$u answered $c: TAKE THE CABLE OUT"; done
  c=$(curl -s -o /dev/null -m 10 -w '%{http_code}' --interface "$IP" -X POST "http://$IP/"); [ "$c" = 405 ] && ok "sending refused" || fail "sending answered $c"
  echo; [ $BAD = 0 ] && echo "ALL OK. The site is at http://$IP/ on the mesh." || echo "$BAD FAIL"
  ;;
undo)
  [ "$(id -u)" = 0 ] || stop "run it with sudo"
  [ -n "$IF" ] && cable && stop "take the network cable out of the adapter first"
  if [ -f "$SAVE/nginx.before" ]; then K=$(cat "$SAVE/nginx.before")
    if [ -f "$K" ] && [ "$(md5sum < "$CONF")" = "$(cat "$SAVE/nginx.md5")" ]; then cat "$K" > "$CONF"; docker exec nginx nginx -t >/dev/null 2>&1 && docker exec nginx nginx -s reload >/dev/null 2>&1 && ok "page rules out" || fail "the web server's settings need a look"
    else info "the web settings have changed since: page rules left in (they only act on 10.x visitors)"; fi; rm -f "$SAVE/nginx.before"; fi
  rm -f "$NP"; netplan generate; networkctl reload
  ip rule del priority 1420 2>/dev/null; ip rule del priority 1421 2>/dev/null; ip route flush table 142 2>/dev/null
  ok "adapter's address out"
  # the firewall stays on: an adapter left in the server would otherwise be open if a cable went in
  info "The firewall stays on, so the adapter is safe if it's plugged in. Once the adapter is OUT of the server:"
  info "  sudo systemctl disable --now kj6ttn-meshweb-firewall; sudo rm $FW $UNIT; then restart the server"
  ;;
*) sed -n 2,10p "$0"; exit 1 ;;
esac
[ $BAD = 0 ]
