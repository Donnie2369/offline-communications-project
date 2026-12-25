#!/usr/bin/env bash
# Check nginx/nginx.conf with a real nginx, without Docker (6 Nov 2026).  Needs nginx installed (apt install nginx)
# and root (it adds the container names to /etc/hosts and makes nginx's folders).
#   bash docs/tools/nginx-check.sh            syntax check (nginx -t)
#   bash docs/tools/nginx-check.sh run        also starts it on this machine and prints what a few addresses answer
set -u
TOP="$(cd "$(dirname "$0")/../.." && pwd)"; S="$(mktemp -d)"; mkdir -p "$S/logs" /var/cache/nginx /var/log/nginx-fair
grep -q ' winlink-forms' /etc/hosts || echo "127.0.0.1 filebrowser pat winlink-forms captive noaa" >> /etc/hosts
[ -f /etc/letsencrypt/live/kj6ttn.com/fullchain.pem ] || { mkdir -p /etc/letsencrypt/live/kj6ttn.com
  openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=kj6ttn.com -keyout /etc/letsencrypt/live/kj6ttn.com/privkey.pem \
    -out /etc/letsencrypt/live/kj6ttn.com/fullchain.pem >/dev/null 2>&1; }
printf 'pid %s/n.pid; error_log %s/logs/e.log; events{} http{ include %s/nginx/nginx.conf; }\n' "$S" "$S" "$TOP" > "$S/top.conf"
nginx -t -c "$S/top.conf" -p "$S" || exit 1
[ "${1:-}" = run ] || exit 0
nginx -c "$S/top.conf" -p "$S"; sleep 1
for h in 192.168.209.125 simi-eoc-pi.local 192.168.208.83 kj6ttn.com captive.apple.com; do
  for u in / /forms/login; do printf '%-20s %-14s ' "$h" "$u"
    curl --noproxy '*' -s -o /dev/null -m 5 -w '%{http_code} %{redirect_url}\n' -H "Host: $h" "http://127.0.0.1$u"; done; done
nginx -c "$S/top.conf" -p "$S" -s stop
