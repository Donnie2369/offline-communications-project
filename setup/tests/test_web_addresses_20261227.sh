#!/usr/bin/env bash
# The web server looks up File Browser and Pat for each visit (27 Dec 2026).  An update that made them again left the
# web server on their old inside addresses: File Browser's page gave 404 on the first station that took it.
set -u
cd "$(dirname "$0")/../.."; bad=0
ok() { printf '  ok   %s\n' "$1"; }; no() { printf '  FAIL %s\n' "$1"; bad=$((bad+1)); }
if grep -nE '^\s*proxy_pass\s+http://' nginx/nginx.conf; then no "a program is named directly in nginx.conf (use: set \$x_upstream ...; proxy_pass \$x_upstream;)"
else ok "every program in nginx.conf is looked up per request"; fi
pat="$(sed -n '/location \/pat\/ {/,/^   }/p' nginx/nginx.conf)"
for w in "proxy_redirect / /pat/;" "'\"/api/' '\"/pat/api/'" "'\"/ws\"'  '\"/pat/ws\"'"; do
    case "$pat" in *"$w"*) ok "Pat's page is told where it lives: $w";; *) no "Pat's page: missing $w";; esac
done
T="$(mktemp -d)"; mkdir "$T/bin"
cat > "$T/bin/docker" <<'D'
#!/usr/bin/env bash
case "$*" in
    "inspect -f {{.State.StartedAt}} nginx") echo "2026-12-27T10:00:00.5Z";;
    "inspect -f {{.State.StartedAt}} filebrowser") echo "$FB_AT";;
    "inspect -f {{.State.StartedAt}} pat") echo "2026-12-27T09:00:00Z";;
    "exec nginx nginx -s reload") echo reload >> "$CALLS";;
esac
exit 0
D
chmod +x "$T/bin/docker"
part="$(sed -n '/^web_at=/,/^done$/p' setup/health-check.sh)"
[ -n "$part" ] || no "health-check.sh has no such step"
try() { : > "$T/calls"; FB_AT="$1" CALLS="$T/calls" PATH="$T/bin:$PATH" bash -c "$part"; grep -c reload "$T/calls"; }
[ "$(try 2026-12-27T13:50:00Z)" = 1 ] && ok "a program made after the web server: addresses looked up again" || no "no reload after a program was made again"
[ "$(try 2026-12-27T09:59:00Z)" = 0 ] && ok "nothing newer: left alone" || no "reloaded for nothing"
rm -rf "$T"
[ "$bad" = 0 ] && echo "ALL PASSED" || { echo "$bad FAILED"; exit 1; }
