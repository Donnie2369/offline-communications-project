#!/usr/bin/env bash
# test_cable_programs_20261224.sh - a server built over a cable (get-server.sh --from) gets its programs from the
# station it came from, with no internet (24 Dec 2026: the content question stopped copying them on 23 Dec).
# A real pull-data.py against a small stand-in station; throwaway folders, no sudo, a stand-in docker.
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
T="$(mktemp -d)"; PID=; trap '[ -n "$PID" ] && kill $PID 2>/dev/null; rm -rf "$T"' EXIT
pass=0; fail=0
check() { local what="$1"; shift; if "$@" >/dev/null 2>&1; then printf '  ok    %s\n' "$what"; pass=$((pass+1)); else printf '  FAIL  %s\n' "$what"; fail=$((fail+1)); fi; }
A="$T/app"; mkdir -p "$A/setup" "$A/data"; cp "$REPO/setup/pull-data.py" "$A/setup/"; touch "$A/docker-compose.yml"
eval "$(sed -n '/^start_images_from_station() {/,/^}/p; /^get_env() {/,/^}/p' "$REPO/setup/setup.sh")"
APP="$A"; ENV_FILE="$A/.env"; note() { echo "   $*"; }; touch "$ENV_FILE"; cd "$A"
D="$A/data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images"

cat > "$T/station.py" <<'P'
import http.server, json, sys, urllib.parse
FILES = {'nginx.tar': b'n' * 4000, 'auxcomm-forms_latest.tar': b'f' * 9000}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        open(sys.argv[2], 'a').write(self.path + '\n')
        if self.headers.get('X-Share-Code') != 'GOOD-CODE-1234': return self.out(401, b'{"error": "wrong code"}')
        path = urllib.parse.unquote(self.path.split('?')[0])
        if path.endswith('/hello'): return self.out(200, json.dumps({'station': 'parent', 'scope': 'shelter', 'expires': 'x', 'parts': {'docker-images': {'present': True}}}).encode())
        if '/share/list/' in path: return self.out(200, (''.join('%d\t1700000000\t%s\n' % (len(b), n) for n, b in FILES.items()) + '# end\n').encode())
        name = path.rsplit('/', 1)[-1]
        return self.out(200, FILES[name]) if name in FILES else self.out(404, b'{}')
    def out(self, code, body):
        self.send_response(code); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
s = http.server.HTTPServer(('127.0.0.1', 0), H); open(sys.argv[1], 'w').write(str(s.server_port)); s.serve_forever()
P
python3 "$T/station.py" "$T/port" "$T/asked" & PID=$!
for _ in $(seq 50); do [ -s "$T/port" ] && break; sleep 0.1; done
S="http://127.0.0.1:$(cat "$T/port")"

echo "== an install stick, a seed drive or a join code: no station to ask"
start_images_from_station > "$T/o1" 2>&1
check "nothing is said or asked" bash -c '[ ! -s "$0" ] && [ ! -e "$1" ]' "$T/o1" "$T/asked"
echo "== built over a cable"
echo "SHARE_FROM=$S" > "$ENV_FILE"; printf 'GOOD-CODE-1234' > "$A/.share-code"
start_images_from_station > "$T/o2" 2>&1 </dev/null || true
check "both programs arrived" bash -c '[ "$(stat -c %s "$0/nginx.tar")" = 4000 ] && [ "$(stat -c %s "$0/auxcomm-forms_latest.tar")" = 9000 ]' "$D"
check "it says what it is doing, with a time" grep -q "a few minutes over a cable" "$T/o2"
rm -f "$D/nginx.tar"; : > "$T/asked"; start_images_from_station > "$T/o3" 2>&1 </dev/null || true
check "run again: only what is missing is fetched" bash -c 'grep -q nginx.tar "$0" && ! grep -q auxcomm-forms_latest.tar "$0"' "$T/asked"
echo "== a code that ran out"
printf 'OLD' > "$A/.share-code"; start_images_from_station > "$T/o4" 2>&1 </dev/null || true
check "it says what to do" grep -q "setup.sh start" "$T/o4"
echo "== in setup"
check "the programs are fetched before setup looks for them" bash -c 'awk "/^start_images\(\)/{f=1} f&&/start_images_from_station/{print NR; exit}" "$0" | grep -q .' "$REPO/setup/setup.sh"
check "the code is removed once the server runs" grep -q 'rm -f "$APP/.share-code"' "$REPO/setup/setup.sh"
echo "== $pass ok, $fail FAIL"
[ "$fail" -eq 0 ]
