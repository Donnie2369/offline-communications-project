#!/usr/bin/env bash
# test_data_to_drive_20261224.sh - the data folder goes onto the data drive by itself (24 Dec 2026, Trailer: an install
# stick had already made data/ with several GB in it, so setup never linked it and the library nearly filled the
# system drive).  Throwaway copy, no sudo, a stand-in docker; a temp folder plays the data drive.
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok()  { printf '  ok    %s\n' "$*"; pass=$((pass+1)); }
bad() { printf '  FAIL  %s\n' "$*"; fail=$((fail+1)); }
check() { local what="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$what"; else bad "$what"; fi; }
mkdir -p "$T/app" "$T/home" "$T/bin" "$T/drive"
(cd "$REPO" && tar --exclude=.git --exclude='*/__pycache__' --exclude='./data' -cf - .) | (cd "$T/app" && tar -xf -)
printf '#!/usr/bin/env bash\necho "docker $*" >> "$DOCKER_LOG"\nexit 0\n' > "$T/bin/docker"; chmod +x "$T/bin/docker"
export DOCKER_LOG="$T/docker.log" HOME="$T/home" PATH="$T/bin:$PATH" SETUP_NO_SUDO=1 SETUP_ALLOW_ROOT=1
export SETUP_ANSWER_terms="I agree" SETUP_ANSWER_content=skip SETUP_DATA_DRIVE="$T/drive"
A="$T/app"; run() { (cd "$A" && timeout 60 bash setup/setup.sh "$@" < /dev/null > "$T/out.txt" 2>&1); }

echo "== a stick build: data/ already holds the programs before setup"
mkdir -p "$A/data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images" "$A/data/forms/submissions/manager/hub" "$A/data/pat"
head -c 300000 /dev/urandom > "$A/data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images/forms.tar"
echo '{"method": "usb-stick"}' > "$A/data/forms/submissions/manager/hub/origin.json"
run content
check "data is now a link to the data drive" test "$(readlink -f "$A/data")" = "$(readlink -f "$T/drive/auxcomm-data")"
check "every file arrived, the same" cmp "$T/drive/auxcomm-data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images/forms.tar" \
    "$(ls -d "$A"/data.old-systemdrive-*)/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images/forms.tar"
check "the old copy is kept until the health check passes" bash -c 'ls -d "$0"/data.old-systemdrive-* && grep -q "^DATA_OLD_COPY=$0/data.old-systemdrive-" "$0/.env"' "$A"
check "setup says what it did" grep -q 'It belongs on the data drive' "$T/out.txt"
echo "== run again: nothing more to do"
run content
check "still the link, no second old copy" bash -c '[ -L "$0/data" ] && [ "$(ls -d "$0"/data.old-systemdrive-* | wc -l)" = 1 ]' "$A"
echo "== after a good health check, setup removes the old copy by itself"
( cd "$A" && eval "$(sed -n '/^data_old_copy_remove() {/,/^}/p; /^get_env() {/,/^}/p; /^set_env() {/,/^}/p; /^note() {/,/^}/p; /^log() {/,/^}/p' setup/setup.sh)"
  ENV_FILE="$A/.env" APP="$A" SETUP_LOG="$T/log"; data_old_copy_remove > "$T/out2.txt" 2>&1 )
check "the old copy is gone, the data drive's copy stays" bash -c '! ls -d "$0"/data.old-systemdrive-* && [ -f "$0/data/forms/submissions/manager/hub/origin.json" ]' "$A"
check "a path that isn't one of ours is never removed" bash -c 'grep -q "case \"\$old\" in \"\$APP\"/data.old-systemdrive-\*" "$0/setup/setup.sh"' "$A"
echo "== a data drive used before keeps its own copy"
rm -f "$A/data"; mkdir -p "$A/data/kiwix" "$T/drive/auxcomm-data/kiwix"; echo new > "$A/data/kiwix/a.zim"; echo old > "$T/drive/auxcomm-data/kiwix/a.zim"
run content
check "the drive's own file is kept" test "$(cat "$T/drive/auxcomm-data/kiwix/a.zim")" = old
echo "== $pass ok, $fail FAIL"
[ "$fail" -eq 0 ]
