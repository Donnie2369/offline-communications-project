#!/usr/bin/env bash
# firewall-20261019.sh: switch the Ubuntu firewall (ufw) on with rules that match this server.
# It was installed but INACTIVE (no rules enforced).  Run at the server:   sudo bash ~/firewall-20261019.sh
#   - SSH (22) and Samba (139/445) only from the Ops/UniFi side and the AREDN node, never from the
#     shelter Wi-Fi (192.168.212.0/22) or the Calls + Info Wi-Fi (192.168.216.0/22)
#   - shelter DNS (53) and time (123) from the networks that use them
#   - website (80/443) from everywhere (Docker serves it; Docker's own ports are not changed by ufw)
#   - Docker's internal networks may reach the server
# Safety: it stops before switching on if anyone is connected over SSH from an address the rules would
# shut out.  Undo at any time:   sudo ufw disable
# Also: removes the last Tailscale leftover (its key package) and installs fail2ban for SSH.
set -uo pipefail
[ "$(id -u)" = 0 ] || { echo "Run it with sudo:  sudo bash $0"; exit 1; }
say() { printf '\n== %s\n' "$*"; }
in_net() { python3 -c "import ipaddress,sys; a=ipaddress.ip_address(sys.argv[1]); print(any(a in ipaddress.ip_network(n) for n in sys.argv[2:]))" "$@"; }
ALLOW_ADMIN="192.168.208.0/20 192.168.211.0/24 10.10.69.0/24 127.0.0.0/8"
PUBLIC="192.168.212.0/22 192.168.216.0/22"

say "1. Who is connected over SSH right now"
BAD=0
for ip in $(ss -Htn state established '( sport = :22 )' | awk '{print $4}' | sed -E 's/^\[?(::ffff:)?//; s/\]?:[0-9]+$//' | sort -u); do
  pub="$(in_net "$ip" $PUBLIC)"; adm="$(in_net "$ip" $ALLOW_ADMIN)"
  if [ "$pub" = True ] || [ "$adm" != True ]; then echo "  $ip  -> would be SHUT OUT"; BAD=1; else echo "  $ip  -> allowed"; fi
done
[ "$BAD" = 0 ] || { echo "STOPPED: a current SSH connection would be cut. Tell the project team the address above."; exit 1; }

say "2. Rules"
# 11 Nov 2026: Debian 13 and Raspberry Pi OS don't come with ufw (Ubuntu does): install it first.
if ! command -v ufw >/dev/null 2>&1; then
  DEBIAN_FRONTEND=noninteractive apt-get install -y ufw >/dev/null 2>&1 && echo "  ufw installed" ||
    { echo "  ufw could not be installed (needs internet); nothing changed"; exit 1; }
fi
ufw --force reset >/dev/null
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
for n in $PUBLIC; do ufw deny from "$n" to any port 22 proto tcp >/dev/null; ufw deny from "$n" to any port 139,445 proto tcp >/dev/null; done
for n in $ALLOW_ADMIN; do
  ufw allow from "$n" to any port 22 proto tcp comment 'SSH (Ops side, AREDN node)' >/dev/null
  ufw allow from "$n" to any port 139,445 proto tcp comment 'Samba (read-only shares)' >/dev/null
  ufw allow from "$n" to any port 137,138 proto udp comment 'Samba names' >/dev/null
done
ufw allow from 192.168.208.0/20 to any port 53 comment 'shelter DNS' >/dev/null
ufw allow from 192.168.211.0/24 to any port 53 comment 'shelter DNS' >/dev/null
for n in 192.168.208.0/20 192.168.211.0/24 10.10.69.128/27; do ufw allow from "$n" to any port 123 proto udp comment 'kit clock' >/dev/null; done
ufw allow 80,443/tcp comment 'website (nginx)' >/dev/null
ufw allow from 172.16.0.0/12 comment 'Docker networks' >/dev/null
ufw allow in on lo >/dev/null
echo "  rules set"

say "3. Switching the firewall on"
ufw --force enable
sleep 2
ufw status numbered | sed 's/^/  /'
code="$(curl -sk -o /dev/null -m 10 -w '%{http_code}' --resolve kj6ttn.com:443:127.0.0.1 https://kj6ttn.com/info/ || true)"
echo "  website check: $code (200 = fine)"

say "4. Tailscale leftover and fail2ban"
DEBIAN_FRONTEND=noninteractive apt-get purge -y tailscale-archive-keyring >/dev/null 2>&1 && echo "  Tailscale key package removed"
if ! command -v fail2ban-client >/dev/null 2>&1; then
  DEBIAN_FRONTEND=noninteractive apt-get install -y fail2ban >/dev/null 2>&1 && echo "  fail2ban installed" || echo "  fail2ban install failed (needs internet)"
fi
systemctl enable --now fail2ban >/dev/null 2>&1; sleep 3
fail2ban-client status sshd >/dev/null 2>&1 && echo "  fail2ban watching SSH (5 wrong passwords = 10 minute block)" || echo "  fail2ban: no SSH watch yet"

say "DONE. If anything that worked before stops working:  sudo ufw disable   (and tell the project team)"
