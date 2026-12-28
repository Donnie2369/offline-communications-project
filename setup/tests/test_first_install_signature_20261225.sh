#!/usr/bin/env bash
# test_first_install_signature_20261225.sh - a first install takes only the project's signed release (25 Dec 2026).
# A made-up key signs a small stand-in release; nothing outside throwaway folders.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail=0; check() { local n="$1"; shift; if "$@"; then echo "  ok    $n"; else echo "  FAIL  $n"; fail=1; fi; }
R="$T/offline-communications-project"; mkdir -p "$R/setup" "$R/winlink_forms" "$R/release"
cp "$REPO/setup/release_verify.py" "$R/setup/"; echo 'echo setup' > "$R/setup/setup.sh"; echo 2026.12.25.1 > "$R/winlink_forms/VERSION"
echo "services: {}" > "$R/docker-compose.yml"; git -C "$R" init -q; git -C "$R" add -A; python3 "$R/setup/release_verify.py" make "$R" >/dev/null
python3 - "$T" "$R" <<'PY'
import base64, hashlib, os, sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as s
T, R = sys.argv[1:]
def key(name):
    k, kid = Ed25519PrivateKey.generate(), os.urandom(8)
    open(os.path.join(T, name), 'w').write('untrusted comment: %s\n%s' % (name, base64.b64encode(b'Ed' + kid + k.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)).decode()))
    return k, kid
def sign(k, kid, data):
    sig = k.sign(hashlib.blake2b(data, digest_size=64).digest()); c = 'timestamp:1'
    e = lambda b: base64.b64encode(b).decode()
    return 'untrusted comment: x\n%s\ntrusted comment: %s\n%s\n' % (e(b'ED' + kid + sig), c, e(k.sign(sig + c.encode())))
data = open(os.path.join(R, 'release', 'MANIFEST.txt'), 'rb').read()
good, other = key('good.pub'), key('other.pub')
open(os.path.join(T, 'good.sig'), 'w').write(sign(*good, data)); open(os.path.join(T, 'other.sig'), 'w').write(sign(*other, data))
PY
pack() { tar czf "$T/s.tgz" --exclude=.git -C "$T" offline-communications-project; }
go() { rm -rf "$T/home"; mkdir -p "$T/home"; env HOME="$T/home" SETUP_ALLOW_ROOT=1 GET_SERVER_NO_RUN=1 GET_SERVER_TEST_KEYS="$(cat "$T/good.pub")" "$@" bash "$REPO/setup/get-server.sh" "$T/s.tgz" > "$T/out.txt" 2>&1 < /dev/null; }
D="$T/home/docker/auxcomm"; U="$D/data/forms/submissions/manager/update/unchecked.json"
cp "$T/good.sig" "$R/release/MANIFEST.txt.minisig"; pack; go
check "signed by the project: installed" test -f "$D/setup/setup.sh"
check "and it says so" grep -q "Signed by the project; every file matches" "$T/out.txt"
check "nothing marked unchecked" test ! -e "$U"
go TZ=UTC GET_SERVER_TEST_KEYS="$(cat "$T/other.pub")"
check "signed by another key: refused, nothing installed" bash -c '[ ! -e "$0" ] && grep -q "does not trust" "$1"' "$D" "$T/out.txt"
rm "$R/release/MANIFEST.txt.minisig"; pack; go
check "not signed: refused" bash -c '[ ! -e "$0" ] && grep -q "not signed" "$1"' "$D" "$T/out.txt"
cp "$T/good.sig" "$R/release/MANIFEST.txt.minisig"; echo 'echo bad' >> "$R/setup/setup.sh"; pack; go
check "one file changed: refused, and named" bash -c '[ ! -e "$0" ] && grep -q "setup/setup.sh" "$1"' "$D" "$T/out.txt"
go GET_SERVER_UNCHECKED=yes
check "a plain yes is not enough" test ! -e "$D"
go GET_SERVER_UNCHECKED="INSTALL UNCHECKED"
check "the typed words install it, and it is written down with the reason" bash -c 'python3 -c "import json,sys; d=json.load(open(sys.argv[1])); assert d[\"version\"]==\"2026.12.25.1\" and \"setup.sh\" in d[\"why\"]" "$0"' "$U"
sed -i '$d' "$R/setup/setup.sh"; echo extra > "$R/setup/extra.sh"; pack; go
check "a file added: refused" bash -c '[ ! -e "$0" ] && grep -q "extra.sh" "$1"' "$D" "$T/out.txt"
rm "$R/setup/extra.sh"; echo '# x' >> "$R/setup/release_verify.py"; pack; go
check "the checker itself changed: refused before it runs" bash -c '[ ! -e "$0" ] && grep -q "release_verify.py" "$1"' "$D" "$T/out.txt"
check "the keys in get-server.sh are the project's keys" bash -c 'for k in $(grep "^RW" "$0/setup/release-keys.pub"); do grep -qF "$k" "$0/setup/get-server.sh" || exit 1; done' "$REPO"
[ $fail = 0 ] && echo "ALL PASSED" || echo "FAILED"; exit $fail
