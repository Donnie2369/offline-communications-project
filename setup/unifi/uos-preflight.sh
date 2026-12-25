#!/usr/bin/env bash
# uos-preflight.sh - can this server take UniFi OS Server?  Read only; changes nothing (2026-10-22).
#     bash setup/unifi/uos-preflight.sh
# See docs/UNIFI-OS-SERVER.md.  Port owners are shown as far as this user can see (sudo shows more).
set -uo pipefail
ok() { printf '  OK    %s\n' "$*"; }
no() { printf '  NOTE  %s\n' "$*"; }
echo "UniFi OS Server preflight on $(hostname)"
[ "$(uname -m)" = x86_64 ] && ok "x86-64 processor" || no "processor is $(uname -m) (Ubiquiti also has an ARM64 build)"
mem=$(awk '/MemTotal/ {printf "%d", $2/1048576}' /proc/meminfo)
[ "${mem:-0}" -ge 2 ] && ok "memory ${mem} GB (2 GB needed)" || no "memory ${mem} GB: 2 GB needed"
free_gb=$(df -BG --output=avail / | tail -1 | tr -dc 0-9)
[ "${free_gb:-0}" -ge 10 ] && ok "disk ${free_gb} GB free on / (10 GB needed)" || no "only ${free_gb} GB free on /: 10 GB needed"
. /etc/os-release 2>/dev/null
case "${VERSION_ID:-}" in 2[4-9].*|[3-9][0-9].*) ok "Ubuntu ${VERSION_ID}";; *) no "OS ${PRETTY_NAME:-unknown}: Ubuntu 24.04 or newer is listed";; esac
if command -v podman >/dev/null 2>&1; then
    v=$(podman --version | awk '{print $3}')
    printf '%s\n4.9.3\n' "$v" | sort -V -C 2>/dev/null && no "Podman $v is older than 4.9.3" || ok "Podman $v"
else
    no "Podman not installed yet (step 3: sudo apt-get install -y podman uidmap slirp4netns)"
fi
echo "Ports UniFi OS Server needs, and who holds them now:"
for p in 11443/tcp 8080/tcp 8443/tcp 8880/tcp 8843/tcp 3478/udp 10001/udp 1900/udp; do
    port=${p%/*}; proto=${p#*/}
    if [ "$proto" = tcp ]; then held=$(ss -Hltnp "( sport = :$port )" 2>/dev/null | awk '{print $4, $6}' | tr '\n' ' ')
    else held=$(ss -Hlunp "( sport = :$port )" 2>/dev/null | awk '{print $4, $6}' | tr '\n' ' '); fi
    [ -z "$held" ] && ok "$p free" || no "$p held: $held"
done
docker ps --format '{{.Names}} {{.Ports}}' 2>/dev/null | grep -E ':(8080|8443|3478)->' | sed 's/^/        Docker: /'
echo "Done. Nothing was changed."
