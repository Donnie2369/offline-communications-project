#!/usr/bin/env bash
# collect-logs.sh - gather this server's recent logs into one text file for the project team (2026-11-03).
# Reads only; changes nothing.  About 1 minute.
#
#     cd ~/docker/auxcomm && bash setup/collect-logs.sh
#
# Writes ~/server-logs-<name>-<date>.txt and says where.  Asks for your password once (sudo) to read
# the system logs; press Ctrl+C at the password question to skip those parts.
# What it collects: the clock, containers, the health check, the welcome pop-up (captive) service and
# which phones asked it, the kit network's address hand-out settings, the site certificate's dates,
# and the last two days of errors from Docker and the system.  No passwords or message text.

cd "$(dirname "$0")/.." || exit 1
OUT="$HOME/server-logs-$(hostname)-$(date +%Y%m%d-%H%M).txt"
step=0; total=10
say() { step=$((step+1)); printf '  [%d/%d] %s ...\n' "$step" "$total" "$1"; printf '\n===== %s =====\n' "$1" >>"$OUT"; }

echo "Collecting logs (about 1 minute; each step prints a line when it starts)."
echo "Asking for your password once, for the system logs:"
sudo -v || echo "  (no sudo: the system parts will be short)"
: >"$OUT"

say "Clock and uptime"
{ date; date -u; uptime; timedatectl 2>/dev/null | head -8; } >>"$OUT" 2>&1

say "Containers"
docker ps -a --format '{{.Names}}\t{{.Status}}' >>"$OUT" 2>&1

say "Health check (nothing shows until it is done, about 30 s)"
timeout 120 bash setup/health-check.sh >>"$OUT" 2>&1

say "Welcome pop-up service (captive): its own log, last 2 days"
docker logs --since 48h captive 2>&1 | tail -300 >>"$OUT"
f=data/forms/submissions/manager/captive/settings.json
[ -f "$f" ] && { echo "--- $f"; cat "$f"; } >>"$OUT" 2>&1
[ -f data/forms/submissions/manager/captive/released.json ] && \
  echo "--- phones that tapped Continue (count): $(grep -o '"[0-9.]*"' data/forms/submissions/manager/captive/released.json | wc -l)" >>"$OUT"

say "Which phones asked for the pop-up (event recorder, last 2 days, phone checks only)"
if [ -f data/fairlog/nginx/fair.log ]; then
  since=$(( $(date +%s) - 172800 ))
  awk -F'\t' -v s="$since" '$2+0 >= s && ($7 ~ /generate_204|gen_204|hotspot-detect|captive|connecttest|ncsi|success\.txt/)' \
    data/fairlog/nginx/fair.log | tail -400 >>"$OUT"
  echo "--- phone kinds that asked (last 2 days):" >>"$OUT"
  awk -F'\t' -v s="$since" '$2+0 >= s {print $12}' data/fairlog/nginx/fair.log | sort | uniq -c >>"$OUT"
else
  echo "(no event recorder log on this server)" >>"$OUT"
fi

say "Testers' speed test results (one line per finished test, last 2 days)"
if [ -f data/fairlog/nginx/speedtest.log ]; then
  python3 - data/fairlog/nginx/speedtest.log >>"$OUT" 2>&1 <<'PY'
import sys, datetime, urllib.parse
rows = []
for line in open(sys.argv[1], errors='replace'):
    f = line.rstrip('\n').split('\t')
    if len(f) < 4 or f[0] != 'SPEEDTEST':
        continue
    try:
        when = datetime.datetime.fromisoformat(f[1])
    except ValueError:
        continue
    if when < datetime.datetime.now(when.tzinfo) - datetime.timedelta(days=2):
        continue
    q = dict(urllib.parse.parse_qsl(f[3]))
    rows.append([when.strftime('%m-%d %H:%M'), q.get('pair', ''), q.get('spot', ''), q.get('phone', '')[:22],
                 q.get('test', ''), q.get('avg', ''), q.get('low', ''), q.get('high', ''), q.get('mb', ''),
                 q.get('secs', ''), q.get('errors', ''), f[2]])
head = ['time', 'pair', 'spot', 'phone', 'test', 'avg Mb/s', 'low', 'high', 'MB', 'secs', 'errors', 'address']
if not rows:
    print('(no speed tests in the last 2 days)')
else:
    w = [max(len(str(r[i])) for r in rows + [head]) for i in range(len(head))]
    for r in [head] + rows:
        print('  '.join(str(c).ljust(w[i]) for i, c in enumerate(r)))
PY
else
  echo "(no speed tests on this server yet)" >>"$OUT"
fi

say "Kit network: address hand-out settings and its log"
{ [ -f /etc/kj6ttn/dnsmasq-dhcp.conf ] && cat /etc/kj6ttn/dnsmasq-dhcp.conf || echo "(not a kit: no kit address hand-out here)";
  sudo -n journalctl -u kj6ttn-kit-dhcp -u kj6ttn-kit-dns --since "2 days ago" --no-pager 2>/dev/null | tail -150; } >>"$OUT" 2>&1

say "Site certificate dates (phones need it valid for the sign-in notice)"
echo | timeout 10 openssl s_client -connect 127.0.0.1:443 -servername kj6ttn.com 2>/dev/null \
  | openssl x509 -noout -subject -dates >>"$OUT" 2>&1

say "Errors from Docker containers, last 2 days (web server, forms, USB helper)"
for c in nginx winlink-forms usb-handoff kit-dns; do
  docker ps -a --format '{{.Names}}' | grep -qx "$c" || continue
  echo "--- $c" >>"$OUT"
  docker logs --since 48h "$c" 2>&1 | grep -i -E 'error|fail|warn|traceback|crit' | tail -80 >>"$OUT"
done

say "System errors, last 2 days"
sudo -n journalctl -p err --since "2 days ago" --no-pager 2>/dev/null | tail -150 >>"$OUT"

# Never leave passwords in the file, even by accident.
sed -i -E 's/(pass(word)?|token|secret|key)([=: ]+)[^ ,"]+/\1\3<hidden>/Ig' "$OUT"
echo
echo "Done. The file is: $OUT ($(wc -l <"$OUT") lines)"
echo "Next: copy it to the laptop (WinSCP, or a USB stick) and send it to the project team."
