#!/usr/bin/env bash
# weewx-20261018: WeeWX reads the Davis Vantage Pro2 console instead of its built-in Simulator
# (found 2026-10-18: station_type = Simulator, so the weather page showed made-up data; the console's
#  WeatherLink USB logger, Silicon Labs CP2102, has been plugged in on /dev/ttyUSB0 since 10-16).
#
#   1. checks (nothing changed): WeeWX installed and on the Simulator, /dev/ttyUSB0 there and free
#   2. stops WeeWX, backs up weewx.conf, switches it to the Vantage driver (serial /dev/ttyUSB0, 19200)
#   3. TALKS TO THE CONSOLE FIRST (weectl device --info). If it does not answer, everything is put back
#      as it was and WeeWX starts again on the Simulator - nothing lost.
#   4. only then moves the Simulator's made-up data aside (database and web pages, kept, not deleted)
#   5. starts WeeWX: it downloads what the console's logger has stored, sets the console's clock from the
#      server (the kit clock), and writes new records every archive interval
# Run as kj6ttn (asks for your sudo password once):   bash ~/weewx-20261018/install.sh
set -euo pipefail

PKG="$(cd "$(dirname "$0")" && pwd)"
CONF=${KJ6TTN_TEST_CONF:-/etc/weewx/weewx.conf}
PORT=${KJ6TTN_TEST_PORT:-/dev/ttyUSB0}
STAMP=simulator-20261018
say()  { printf '\n== %s\n' "$*"; }
fail() { printf '\nSTOPPED: %s\nNothing after this point was changed.\n' "$*"; exit 1; }

say "1. Checks (nothing changed yet)"
[ "$(id -u)" != 0 ] || [ -n "${KJ6TTN_TEST_AS_ROOT:-}" ] || fail "run this as kj6ttn, not with sudo in front"
sudo -v || fail "sudo password needed"
command -v weectl >/dev/null || fail "weectl (WeeWX 5) not found"
sudo test -f "$CONF" || fail "$CONF not found"
ST="$(sudo grep -E '^\s*station_type\s*=' "$CONF" | head -1 | sed 's/.*=\s*//')"
echo "  WeeWX $(weectl --version 2>/dev/null | awk '{print $NF}'), station_type = $ST"
[ "$ST" = "Simulator" ] || fail "station_type is '$ST', not Simulator - already switched? (nothing to do)"
[ -e "$PORT" ] || fail "$PORT not found - is the console's USB cable plugged into the server?"
ls -l /dev/serial/by-id/ 2>/dev/null | grep -q 'CP210' && echo "  console cable: $(ls /dev/serial/by-id/ | grep CP210)" || echo "  WARN: no CP210x entry in /dev/serial/by-id (carrying on with $PORT)"
if command -v fuser >/dev/null && sudo fuser "$PORT" >/dev/null 2>&1; then
  sudo fuser -v "$PORT" 2>&1 | sed 's/^/  /'; fail "something is already using $PORT"
fi
SQL="$(sudo grep -E '^\s*SQLITE_ROOT\s*=' "$CONF" | head -1 | sed 's/.*=\s*//')"; SQL="${SQL:-/var/lib/weewx}"
HTML="$(sudo grep -E '^\s*HTML_ROOT\s*=' "$CONF" | head -1 | sed 's/.*=\s*//')"; HTML="${HTML:-/var/www/html/weewx}"
DB="$SQL/weewx.sdb"
echo "  database: $DB   web pages: $HTML"
WXUSER="$(systemctl show -p User --value weewx 2>/dev/null || true)"; WXUSER="${WXUSER:-root}"
echo "  WeeWX runs as: $WXUSER"
if [ "$WXUSER" != root ] && ! id -nG "$WXUSER" | tr ' ' '\n' | grep -qx dialout; then
  echo "  $WXUSER is not in the dialout group (needed to read $PORT): will add it"; NEED_DIALOUT=1
else NEED_DIALOUT=0; fi
echo "  where the /weather page comes from (for the project team):"
docker exec nginx sh -c "grep -rn -A4 'location /weather' /etc/nginx/ 2>/dev/null | head -12" 2>/dev/null | sed 's/^/    /' || true
docker inspect nginx -f '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{"\n"}}{{end}}' 2>/dev/null | grep -i -E 'weewx|weather|www' | sed 's/^/    mount: /' || true
echo OK

restore() {   # put the Simulator setup back exactly as it was
  echo "  Putting everything back as it was..."
  sudo cp -a "$PKG/weewx.conf.before" "$CONF"
  sudo systemctl start weewx || true
  echo "  WeeWX is back on the Simulator. Nothing else was changed."
}

say "2. Stop WeeWX, back up the settings, switch to the Vantage driver"
sudo systemctl stop weewx
sudo cp -a "$CONF" "$PKG/weewx.conf.before"
sudo chown "$(id -un)" "$PKG/weewx.conf.before"
[ "$NEED_DIALOUT" = 1 ] && sudo usermod -aG dialout "$WXUSER"
if ! sudo weectl station reconfigure --config="$CONF" --driver=weewx.drivers.vantage --no-prompt >"$PKG/reconfigure.log" 2>&1; then
  tail -5 "$PKG/reconfigure.log"; restore; fail "weectl could not switch the driver"
fi
sudo grep -nE '^\s*(station_type|type|port|baudrate)\s*=' "$CONF" | head -4 | sed 's/^/  /'
sudo grep -qE '^\s*port\s*=\s*/dev/ttyUSB0' "$CONF" || { restore; fail "the Vantage section does not use $PORT"; }

say "3. Talking to the console (up to a minute)"
if sudo timeout 90 weectl device --config="$CONF" --info >"$PKG/console-info.txt" 2>&1 && grep -qiE 'firmware|archive interval|Davis' "$PKG/console-info.txt"; then
  grep -iE 'firmware|hardware|archive interval|console|station type|time' "$PKG/console-info.txt" | head -12 | sed 's/^/  /'
  echo "  CONSOLE_OK"
else
  tail -8 "$PKG/console-info.txt" | sed 's/^/  /'
  restore
  fail "the console did not answer on $PORT (see ~/weewx-20261018/console-info.txt). Check the console is on and its USB cable is in; then run this again."
fi

say "4. Moving the Simulator's made-up data aside (kept, not deleted)"
if sudo test -f "$DB"; then sudo mv "$DB" "$DB.$STAMP"; echo "  $DB -> $DB.$STAMP"; fi
if sudo test -d "$HTML"; then
  OWN="$(sudo stat -c '%U:%G' "$HTML")"
  sudo mv "$HTML" "$HTML.$STAMP"; sudo install -d -o "${OWN%%:*}" -g "${OWN##*:}" -m 755 "$HTML"
  echo "  $HTML -> $HTML.$STAMP (new empty folder, owner $OWN)"
fi

say "5. Starting WeeWX on the console"
sudo systemctl start weewx
echo "  waiting for the first records (up to 3 minutes; the first start also downloads the console's stored history)..."
okrec=0
for i in $(seq 1 36); do
  sleep 5
  if sudo journalctl -u weewx --since "-4min" --no-pager 2>/dev/null | grep -qE 'Added record|LOOP|Using Vantage'; then
    sudo journalctl -u weewx --since "-4min" --no-pager | grep -qE 'Added record' && { okrec=1; break; }
  fi
done

cat > "$PKG/UNDO.txt" <<EOF
Undo weewx-20261018 (back to the Simulator, run as kj6ttn):
  sudo systemctl stop weewx
  sudo cp -a ~/weewx-20261018/weewx.conf.before $CONF
  sudo rm -f $DB && sudo mv $DB.$STAMP $DB
  sudo rm -rf $HTML && sudo mv $HTML.$STAMP $HTML
  sudo systemctl start weewx
EOF

say "6. Checks"
PASS=1
systemctl is-active --quiet weewx && echo "  OK   WeeWX running" || { echo "  FAIL WeeWX not running"; PASS=0; }
sudo grep -E '^\s*station_type\s*=' "$CONF" | grep -q Vantage && echo "  OK   station_type = Vantage" || { echo "  FAIL station_type not Vantage"; PASS=0; }
if [ "$okrec" = 1 ]; then echo "  OK   records arriving from the console"; else echo "  WARN no 'Added record' yet (the first archive record can take one archive interval - check again in 5-10 min)"; fi
echo "  Last WeeWX log lines:"
sudo journalctl -u weewx -n 12 --no-pager 2>/dev/null | cut -c1-180 | sed 's/^/    /'
if sudo test -f "$DB"; then
  sudo python3 - "$DB" <<'PYEOF' || true
import sqlite3, sys, datetime
c = sqlite3.connect(sys.argv[1])
try:
    n = c.execute('select count(*) from archive').fetchone()[0]
    r = c.execute('select dateTime, outTemp, outHumidity, barometer, windSpeed, rain from archive order by dateTime desc limit 1').fetchone()
    print('  records in the new database: %d' % n)
    if r:
        print('  latest: %s  outside %s F, humidity %s %%, barometer %s inHg, wind %s mph, rain %s in'
              % (datetime.datetime.fromtimestamp(r[0]).strftime('%Y-%m-%d %H:%M'), r[1], r[2], r[3], r[4], r[5]))
except Exception as e:
    print('  (database not readable yet: %s)' % e)
PYEOF
fi
if [ "$PASS" = 1 ]; then say "DONE - WeeWX is reading the Vantage Pro2"; else say "DONE WITH PROBLEMS - see FAIL lines (undo: ~/weewx-20261018/UNDO.txt)"; fi
echo "Then open the weather page and compare it with the console's display (temperature, barometer, wind)."
