#!/usr/bin/env bash
# kj6ttn-securitycheck.sh: the server's security baseline, read only (changes nothing).
# Every line is PASS, FAIL, WARN or NOT VERIFIED.  Anything that cannot be read is NOT VERIFIED, never PASS.
# Run at the server:   sudo bash ~/kj6ttn-securitycheck.sh      (report: ~/securitycheck-<date>.txt)
# Added 2026-10-19 after the first security pass missed that the Ubuntu firewall had no rules switched on.
set -u
# 11 Nov 2026: the station's own user and folder, whatever the user is called (was fixed to /home/kj6ttn).
U="${SUDO_USER:-$(id -un)}"; H="$(getent passwd "$U" | cut -d: -f6)"; H="${H:-/home/kj6ttn}"
APP="${APP:-$H/docker/auxcomm}"
OUT=$H/securitycheck-$(date +%Y%m%d-%H%M).txt
P=0; F=0; W=0; N=0
pass() { echo "PASS          $*"; P=$((P+1)); }
fail() { echo "FAIL          $*"; F=$((F+1)); }
warn() { echo "WARN          $*"; W=$((W+1)); }
nv()   { echo "NOT VERIFIED  $*"; N=$((N+1)); }
h()    { printf '\n== %s\n' "$*"; }
main() {
echo "KJ6TTN security check  $(date -u '+%Y-%m-%d %H:%M UTC')  host $(hostname)"
[ "$(id -u)" = 0 ] || echo "(not run with sudo: many checks will say NOT VERIFIED)"

h "Firewall"
if out="$(ufw status verbose 2>/dev/null)"; then
  echo "$out" | grep -q '^Status: active' && pass "ufw is active" || fail "ufw is NOT active (no rules enforced)"
  echo "$out" | grep -q 'Default: deny (incoming)' && pass "incoming traffic denied by default" || fail "incoming not denied by default"
  for net in 192.168.212.0/22 192.168.216.0/22; do
    echo "$out" | grep -E "^22/tcp +DENY IN +$net" >/dev/null && pass "SSH blocked from $net" || fail "SSH not blocked from public Wi-Fi $net"
  done
elif ! command -v ufw >/dev/null 2>&1; then
  # 11 Nov 2026: Debian 13 and Raspberry Pi OS don't come with ufw (Ubuntu does). Docker only works with
  # iptables-style rules, so the station's firewall is ufw on every system; not installed = no firewall.
  fail "no firewall: ufw is not installed (Debian/Raspberry Pi OS: sudo apt install ufw, then the firewall step)"
else nv "ufw status (needs sudo)"; fi

h "SSH"
if s="$(sshd -T 2>/dev/null)"; then
  v() { echo "$s" | awk -v k="$1" '$1==k{print $2}'; }
  [ "$(v permitrootlogin)" = no ] || [ "$(v permitrootlogin)" = prohibit-password ] && pass "root cannot log in with a password ($(v permitrootlogin))" || fail "root login: $(v permitrootlogin)"
  [ "$(v passwordauthentication)" = no ] && pass "SSH keys only" || warn "SSH accepts passwords (fail2ban limits guessing; keys only is stronger)"
  [ "$(v x11forwarding)" = no ] && pass "X11 forwarding off" || warn "X11 forwarding on (not needed on a server)"
  [ "$(v maxauthtries)" -le 4 ] 2>/dev/null && pass "max login tries $(v maxauthtries)" || warn "max login tries per connection $(v maxauthtries) (4 or less is better)"
else nv "sshd settings (needs sudo)"; fi
if command -v fail2ban-client >/dev/null; then
  fail2ban-client status sshd >/dev/null 2>&1 && pass "fail2ban watching SSH" || fail "fail2ban installed but not watching SSH"
else fail "fail2ban not installed"; fi

h "Accounts"
shells="$(awk -F: '$7 !~ /(nologin|false|sync|halt|shutdown)$/ {print $1}' /etc/passwd | tr '\n' ' ')"
[ "$shells" = "root kj6ttn " ] && pass "only root and kj6ttn can log in" || warn "accounts with a login shell: $shells"
if [ -r /etc/shadow ]; then
  empty="$(awk -F: '$2=="" {print $1}' /etc/shadow)"
  [ -z "$empty" ] && pass "no account without a password" || fail "accounts with NO password: $empty"
else nv "/etc/shadow (needs sudo)"; fi
sudoers="$(getent group sudo | cut -d: -f4)"; [ "$sudoers" = kj6ttn ] && pass "sudo: kj6ttn only" || warn "sudo group: $sudoers"
ak=$H/.ssh/authorized_keys; [ -f $ak ] && echo "              SSH keys allowed: $(grep -c . $ak)"
if [ -r /var/log/auth.log ]; then
  echo "              failed SSH logins in the last log: $(grep -c 'Failed password' /var/log/auth.log)"
else nv "auth log (needs sudo)"; fi

h "Updates"
n="$(apt list --upgradable 2>/dev/null | tail -n +2 | wc -l)"; [ "$n" -le 5 ] && pass "$n packages waiting" || warn "$n packages waiting to update"
sec="$(apt list --upgradable 2>/dev/null | grep -c -- '-security')"; [ "$sec" = 0 ] && pass "no security updates waiting" || fail "$sec security updates waiting"
grep -q 'Unattended-Upgrade "1"' /etc/apt/apt.conf.d/20auto-upgrades 2>/dev/null && pass "automatic security updates on" || fail "automatic security updates off"
[ -f /var/run/reboot-required ] && warn "a restart is needed to finish updates" || pass "no restart needed"

h "Open ports (compared with the expected list)"
EXPECT_TCP="22 53 80 139 443 445 8774"
got="$(ss -Htln | awk '{print $4}' | grep -vE '^(127\.|\[::1\]|100\.)' | sed -E 's/.*:([0-9]+)$/\1/' | sort -un | tr '\n' ' ')"
extra=""; for p in $got; do echo " $EXPECT_TCP " | grep -q " $p " || extra="$extra $p"; done
[ -z "$extra" ] && pass "TCP ports open to the network: $got" || fail "unexpected TCP ports open:$extra (expected: $EXPECT_TCP)"
docker ps --format '{{.Names}} {{.Ports}}' 2>/dev/null | grep -E '0\.0\.0\.0|\[::\]' | sed 's/^/              published: /'

h "Programs that run by themselves"
ls /etc/cron.d 2>/dev/null | sed 's/^/              cron.d: /'
crontab -l -u kj6ttn 2>/dev/null | grep -v '^#' | sed 's/^/              kj6ttn cron: /'
crontab -l -u root 2>/dev/null | grep -v '^#' | sed 's/^/              root cron: /'
systemctl list-timers --no-legend 2>/dev/null | awk '{print $(NF-1)}' | grep -E 'kj6ttn' | sed 's/^/              timer: /'
for u in /etc/systemd/system/kj6ttn-timewatch.service; do
  grep -q '^ProtectSystem=strict' $u 2>/dev/null && pass "time watch boxed in" || fail "time watch runs as root without its box"
done
# 2026-11-08 (security read H4): the event day recorder (kits only) runs as root, so it must be boxed in too.
u=/etc/systemd/system/kj6ttn-fairlog.service
if [ -f $u ]; then
  if grep -q '^ProtectSystem=strict' $u && grep -q '^NoNewPrivileges=yes' $u && grep -q '^ReadWritePaths=' $u && ! grep -q '@DATA@' $u; then
    pass "event day recorder boxed in"
  else fail "event day recorder (kj6ttn-fairlog) runs as root without its box (fix: bash setup/setup.sh host)"; fi
else echo "              event day recorder: not installed (kits only)"; fi
# 2026-11-08 (security read H3): the update helper runs as kj6ttn, never as root.
u=/etc/systemd/system/kj6ttn-update.service
[ -f $u ] && { grep -q '^User=kj6ttn' $u && pass "update helper runs as kj6ttn" || warn "update helper: $(grep '^User=' $u || echo 'no User= line (runs as root)')"; }

h "Files"
if [ "$(id -u)" = 0 ]; then
  # Docker image layers (/var/lib/docker) carry their own normal set-uid tools (su, passwd, mount): skip them.
  suid="$(find / -xdev -path /var/lib/docker -prune -o -path /var/lib/containerd -prune -o -perm -4000 -type f -print 2>/dev/null | grep -vE '^/usr/(bin|lib|libexec|sbin)/' | tr '\n' ' ')"
  [ -z "$suid" ] && pass "no unusual set-uid programs" || warn "set-uid programs outside /usr: $suid"
else nv "set-uid search (needs sudo)"; fi
for f in "$APP/winlink_forms/.env" "$APP/winlink_forms_public/.env" "$APP/data/zim-maker/youtube_api_key"; do
  [ -e "$f" ] || continue
  m="$(stat -c %a "$f")"; [ "${m: -1}" = 0 ] && pass "private: ${f#$APP/} ($m)" || fail "readable by everyone: ${f#$APP/} ($m)"
done
ww="$(find "$APP" -maxdepth 3 -path "$APP/data" -prune -o -type f -perm -o+w -print 2>/dev/null | head -5 | tr '\n' ' ')"
[ -z "$ww" ] && pass "no world-writable files in the Docker folder" || warn "world-writable: $ww"
bk="$APP/data/forms/submissions/manager/backup/files"
if [ -d "$bk" ]; then m="$(stat -c %a "$bk")"; [ "$m" = 700 ] && pass "system backups folder private" || fail "system backups folder is $m (should be 700)"; fi
# 2026-11-08 (security read H3): the update helper's folder is shared with the containers: owner only, no links.
upd="$APP/data/forms/submissions/manager/update"
for d in "$upd" "$upd/requests"; do
  if [ -L "$d" ]; then fail "${d#$APP/} is a link (the update helper refuses to run)"
  elif [ -d "$d" ]; then
    m="$(stat -c %a "$d")"; o="$(stat -c %U "$d")"
    [ "$m" = 700 ] && [ "$o" = kj6ttn ] && pass "update folder private: ${d#$APP/} ($m, $o)" ||
      fail "update folder ${d#$APP/} is $m, owned by $o (should be 700, kj6ttn; fix: bash setup/setup.sh updatehelper)"
  fi
done
if [ -d "$upd" ] && [ ! -L "$upd" ]; then
  links="$(find "$upd" -maxdepth 2 -type l 2>/dev/null | head -5 | tr '\n' ' ')"
  [ -z "$links" ] && pass "no links in the update folder" || fail "links in the update folder: $links"
fi

h "Docker"
baked=""
for c in winlink-forms captive zim-maker library-helper cert-helper shelter-dns winlink-forms-public; do
  docker exec "$c" sh -c 'test -f /app/.env' 2>/dev/null && baked="$baked $c"
done
[ -z "$baked" ] && pass "no settings files baked into images (checked 7)" || fail "settings file inside the image of:$baked"
priv="$(docker ps -q 2>/dev/null | xargs -r docker inspect -f '{{.Name}} {{.HostConfig.Privileged}}' | awk '$2=="true"{print $1}')"
[ -z "$priv" ] && pass "no privileged containers" || fail "privileged containers: $priv"
# 8 Nov 2026: the Pi set's builder (save-images-arm64.sh) now stops itself; one left from an older run is stopped by hand
case "$priv" in *buildx_buildkit_*) echo "              (the Pi set builder, left running by an older save-images-arm64.sh: docker buildx stop kj6ttn-arm64; its cache is kept)";; esac
sock="$(docker ps -q | xargs -r docker inspect -f '{{.Name}}{{range .Mounts}}{{if eq .Source "/var/run/docker.sock"}} socket{{end}}{{end}}' | awk '$2=="socket"{print $1}' | tr '\n' ' ')"
warn "containers with Docker control: $sock (known; a socket proxy is planned)"
grep -q '"max-size"' /etc/docker/daemon.json 2>/dev/null && pass "Docker logs are size-limited" || warn "Docker logs not size-limited"

h "Platform"
command -v aa-status >/dev/null && { aa-status --enabled 2>/dev/null && pass "AppArmor on" || warn "AppArmor off"; } || nv "AppArmor"
[ "$(sysctl -n net.ipv4.conf.all.accept_redirects 2>/dev/null)" = 0 ] && pass "ICMP redirects ignored" || warn "ICMP redirects accepted"
chronyc tracking >/dev/null 2>&1 && pass "clock synced by chrony" || warn "chrony not answering"
use="$(df --output=pcent "$APP" | tail -1 | tr -dc 0-9)"; [ "$use" -lt 85 ] && pass "disk ${use}% used" || warn "disk ${use}% used"
command -v tailscale >/dev/null && warn "Tailscale is installed again" || pass "Tailscale not installed"

h "Certificate and backups"
end="$(echo | openssl s_client -connect 127.0.0.1:443 -servername kj6ttn.com 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2)"
if [ -n "$end" ]; then days=$(( ($(date -d "$end" +%s) - $(date +%s)) / 86400 )); [ $days -ge 21 ] && pass "certificate: $days days left" || warn "certificate: only $days days left"; else nv "certificate"; fi
newest="$(ls -t "$bk"/system-backup-*.tar.gz 2>/dev/null | head -1)"
if [ -n "$newest" ]; then age=$(( ($(date +%s) - $(stat -c %Y "$newest")) / 86400 )); [ $age -le 7 ] && pass "newest system backup $age days old" || warn "newest system backup is $age days old"; else nv "system backups (needs sudo or none yet)"; fi

h "Summary"
echo "PASS $P   FAIL $F   WARN $W   NOT VERIFIED $N"
}
main 2>&1 | tee "$OUT"
chown kj6ttn:kj6ttn "$OUT" 2>/dev/null
echo; echo "Report saved: $OUT"
