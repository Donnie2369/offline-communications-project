#!/usr/bin/env bash
# make-kit-settings.sh - copy a running station's site settings for a new kit (2026-10-21).
#
# Run on the station that already works (e.g. the QTH), from the folder with docker-compose.yml:
#     bash setup/make-kit-settings.sh            ->  ~/kit-settings-YYYYMMDD.tar.gz
#
# The repository holds the program; the station holds what was built up on it: the website (Grav pages,
# theme and plugins), the info pages, the Winlink forms library, File Browser's
# settings.  This puts those in one file for the new server's "start" question (setup.sh start).
#
# LEFT OUT on purpose (the owner's rule: nothing private goes to a kit):
#   saved messages and records (data/forms*/submissions, evacuee data), the website certificate and its
#   key (data/letsencrypt, data/nginx/certs), passwords (.env files, data/nginx/.htpasswd, Grav's user
#   accounts, File Browser's account database), Pat (holds the Winlink password), this station's current
#   event, Shelter Feed posts and communications plan (a new station starts with none), the certificate
#   robot's token (data/certbot), crash reports (data/netwatch), and the big data (library, File
#   Browser's files, Recovery Kit: those come from a seed drive or "Share with a new server").
# Read only: nothing on this station is changed.  Some Grav files belong to root, so it asks for sudo.
set -uo pipefail

APP="$(pwd)"
[ -f "$APP/docker-compose.yml" ] || { echo "Run this from the folder that holds docker-compose.yml."; exit 1; }
OUT="${1:-$HOME/kit-settings-$(date +%Y%m%d).tar.gz}"
cd "$APP/data" || { echo "No data folder here."; exit 1; }

TAKE=()
# 23 Dec 2026: nginx/nginx.conf is left out: a new station starts from the repository's copy (this station's
# copy carried its own name and older rules to the Trailer, so its .local name and sign-in didn't work).
for p in grav/user info nginx/httproot forms/Standard_Templates \
         forms-public/Standard_Templates filebrowser/settings.json; do
    [ -e "$p" ] && TAKE+=("$p") || echo "   (not here, skipped: data/$p)"
done
[ ${#TAKE[@]} -gt 0 ] || { echo "Nothing to copy."; exit 1; }

EXCL=(--exclude='grav/user/accounts' --exclude='grav/user/data/*/sessions' --exclude='grav/user/config/security.yaml'
      --exclude='*.bak*' --exclude='*.before-*' --exclude='*.part' --exclude='*.tmp'
      --exclude='info/media' --exclude='.git' --exclude='__pycache__'
      --exclude='grav/user/pages/01.current-events/*'      # 25 Dec 2026: this station's event and its posts stay here
      --exclude='grav/user/pages/*communications-plan')   # 26 Dec 2026: and its communications plan (call sign, position, channels)
echo "== Copying the station's site settings (no passwords, certificates or messages)"
. "$(dirname "$(readlink -f "$0")")/progress.sh"   # 13 Dec 2026: its own folder (run as root from a checked copy)
sudo -v || exit 1
busy "Packing the site settings (about 45 MB)" 30 sudo tar czf "$OUT" "${EXCL[@]}" "${TAKE[@]}" || { echo "Could not make $OUT"; exit 1; }
sudo chown "${KIT_SETTINGS_OWNER:-$(id -un):$(id -gn)}" "$OUT"; chmod 600 "$OUT"

# Double check: nothing private slipped in.
bad="$(tar tzf "$OUT" | grep -E '(^|/)(\.env|\.htpasswd|filebrowser\.db|privkey[^/]*\.pem|.*\.key)$|submissions/|letsencrypt/|grav/user/accounts/' || true)"
if [ -n "$bad" ]; then
    rm -f "$OUT"
    echo "STOPPED: these should not be in a kit copy, so nothing was kept:"; echo "$bad" | head -20 | sed 's/^/   /'
    exit 1
fi
echo "   $(tar tzf "$OUT" | grep -vc '/$') files, $(du -h "$OUT" | cut -f1): $OUT"
echo "   Copy it to the new server's home folder (WinSCP), then on the new server: bash setup/setup.sh start"
