#!/usr/bin/env bash
# save-images-arm64.sh - make the Raspberry Pi (arm64) set of programs for the Recovery Kit (2026-10-30:
# "in case a disaster strikes tonight ... the whole point is flexibility").
#
# Run on the QTH (an Intel/AMD server with internet), from the server folder:
#     bash setup/save-images-arm64.sh            (sudo only if the Pi folder is not yet writable by you;
#                                                 the rescuekit package makes it yours, so it needs none)
#     bash setup/save-images-arm64.sh --list     only show what it would make, change nothing
#
# What it does, in this order (about 1 to 2 hours, mostly building; a line shows what it is doing):
#   1. Lets this computer build programs for the Pi's processor (arm64) by emulation (qemu, through Docker's own
#      tonistiigi/binfmt).  That setting lasts until the next restart; nothing else on the server changes.
#   2. Every ready-made program this project uses (nginx, Kiwix, Pat, ...): copies its arm64 version with skopeo,
#      straight into a file.  The images this server runs are NOT touched (no docker pull).
#   3. Every program this project builds itself (forms, USB helper, backups, ...): builds the arm64 version with
#      docker buildx into a file, with the same names setup.sh expects.  Nothing is loaded into this server.
#   4. Puts the files in data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images/Raspberry_Pi_arm64/
#      with SHA256SUMS and a README saying what is there and what has no Pi version.  setup.sh on a Pi loads
#      only this folder; pull-data.py copies it only to a Pi.  The Intel/AMD files beside it are not touched.
# At the end (also after a stop or Ctrl+C) the builder container is stopped (docker buildx stop kj6ttn-arm64), so
# no privileged container is left running; its cache is kept.
# A program with no arm64 version is listed in the README and skipped; the rest carry on.  Run it again any time:
# copies already made are kept (--fresh copies them again); this project's own programs are always rebuilt (the
# builder's cache makes unchanged ones quick).  Each file is checked: arm64 inside, and the names the installer needs.
#
# 31 Oct 2026 (multiplatform):  bash setup/save-images-arm64.sh --amd64   makes the same set for Intel/AMD PCs
# (amd64; no emulation, so quicker) for the PC offline install stick (make-pc-stick.sh).  It is kept in
# ~/.cache/kj6ttn-amd64/out only: the Recovery Kit's own Intel/AMD copy (one folder up from the Pi set) is not touched.
set -uo pipefail
umask 077              # the settings read in step 1 hold password hashes: keep the working files private
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
. setup/progress.sh
SUB=Raspberry_Pi_arm64
DEST=data/recovery-kit/9-rebuild-this-server/This_server_s_Docker_images/$SUB
WORK="$HOME/.cache/kj6ttn-arm64"
LOG="$WORK/save-images-arm64.log"
BUILDER=kj6ttn-arm64
SKOPEO=quay.io/skopeo/stable:v1.17.0
LIST=no; FRESH=no; ARCH=arm64
for a in "$@"; do case "$a" in --list) LIST=yes;; --fresh) FRESH=yes;; --amd64) ARCH=amd64;; esac; done
SETNAME="Raspberry Pi (arm64)"; FOR="the Pi"
if [ "$ARCH" = amd64 ]; then
    SETNAME="PC (Intel/AMD, amd64)"; FOR="Intel/AMD PCs"
    WORK="$HOME/.cache/kj6ttn-amd64"; LOG="$WORK/save-images-amd64.log"
fi
mkdir -p "$WORK"; export SETUP_LOG="$LOG"
say()  { echo "$*" | tee -a "$LOG"; }
fail() { say "STOPPED: $*"; exit 1; }

say "== $SETNAME set of programs, $(hostname), $(date '+%Y-%m-%d %H:%M') =="
if [ "$ARCH" = amd64 ] && [ "$LIST" = no ]; then
    # Review 31 Oct: the PC set is made in place, so mark it unfinished until Done (make-pc-stick.sh refuses it till then).
    mkdir -p "$WORK/out"; rm -f "$WORK/out/SHA256SUMS"; date > "$WORK/out/BUILDING"
fi
[ -f docker-compose.yml ] || fail "run this from the server folder (the one with docker-compose.yml)"
docker info >/dev/null 2>&1 || fail "Docker is not answering for $(whoami)"

say "1/5 Reading which programs this project uses (a few seconds)"
# Every compose file and every profile, so the Pi set can run any kind of install (station, kit, USB-only).
FILES=(-f docker-compose.yml)
for f in docker-compose.kit.yml docker-compose.captive.yml docker-compose.shelterdns.yml; do [ -f "$f" ] && FILES+=(-f "$f"); done
PROF=(); for pr in translator qth kitnet unifi omada; do PROF+=(--profile "$pr"); done
# A test copy of .env is not needed: config only reads the settings, it starts nothing.
docker compose "${FILES[@]}" "${PROF[@]}" config --format json > "$WORK/config.json" 2>>"$LOG" \
    || fail "docker compose could not read the settings (see $LOG)"
python3 - "$WORK/config.json" "$WORK" <<'PY' || fail "could not make the list (see $LOG)"
import json, os, re, sys
cfg = json.load(open(sys.argv[1])); work = sys.argv[2]
project = cfg.get('name') or os.path.basename(os.getcwd())
builds, pulls = {}, set()
for name, s in sorted((cfg.get('services') or {}).items()):
    b = s.get('build')
    if b:
        ctx = b.get('context'); df = b.get('dockerfile') or 'Dockerfile'
        key = (ctx, df, b.get('target') or '')
        tag = s.get('image') or '%s-%s' % (project, name)
        builds.setdefault(key, []).append(tag if ':' in tag.split('/')[-1] else tag + ':latest')
    elif s.get('image'):
        ref = s['image']
        if '@' not in ref and ':' not in ref.split('/')[-1]:
            ref += ':latest'          # skopeo and docker load want a tag
        pulls.add(ref)
safe = lambda r: re.sub(r'[^A-Za-z0-9._+-]+', '_', r).strip('._')[:120]
with open(os.path.join(work, 'builds.tsv'), 'w') as f:
    for (ctx, df, target), tags in sorted(builds.items()):
        # '-' for "no target": bash's read joins two tabs in a row, which shifted the columns (review, 30 Oct)
        f.write('%s\t%s\t%s\t%s\t%s\n' % (safe(tags[0]) + '.tar', ctx, df, target or '-', ' '.join(sorted(set(tags)))))
with open(os.path.join(work, 'pulls.tsv'), 'w') as f:
    for ref in sorted(pulls):
        f.write('%s\t%s\n' % (safe(ref) + '.tar', ref))
PY
rm -f "$WORK/config.json"
NB=$(wc -l < "$WORK/builds.tsv"); NP=$(wc -l < "$WORK/pulls.tsv")
# Every build must name its images (the 30 Oct review found a list that named none)
awk -F'\t' '$5 == "" {bad=1} END {exit bad}' "$WORK/builds.tsv" || fail "the build list has a program with no name (send this to the project team)"
say "  $NP ready-made programs to copy, $NB of this project's own to build:"
cut -f2 "$WORK/pulls.tsv" | sed 's/^/     copy   /' | tee -a "$LOG"
cut -f5 "$WORK/builds.tsv" | sed 's/^/     build  /' | tee -a "$LOG"
[ "$LIST" = yes ] && { say "(--list: nothing made)"; exit 0; }
FREE=$(df -B1 --output=avail "$WORK" | tail -1)
[ "$FREE" -gt 40000000000 ] || fail "less than 40 GB free here; nothing made"

say "2/5 Letting this computer build for $FOR (emulation for the Pi; lasts until the next restart)"
# 13 Dec 2026: every station makes both sets by itself, so a Pi makes the PC set by emulation too.
HOSTARCH=$(dpkg --print-architecture 2>/dev/null || uname -m)
case "$HOSTARCH" in aarch64) HOSTARCH=arm64;; x86_64) HOSTARCH=amd64;; esac
QEMU=qemu-aarch64; [ "$ARCH" = amd64 ] && QEMU=qemu-x86_64
if [ "$ARCH" = "$HOSTARCH" ]; then say "  OK    not needed: this computer is $ARCH itself"
elif [ -e /proc/sys/fs/binfmt_misc/$QEMU ]; then say "  OK    already on"
else
    busy "Turning on $ARCH emulation (downloads a small helper the first time)" 60 \
        docker run --privileged --rm tonistiigi/binfmt --install "$ARCH" || fail "emulation could not be turned on (see $LOG)"
    [ -e /proc/sys/fs/binfmt_misc/$QEMU ] || fail "emulation did not turn on"
    say "  OK"
fi
if ! docker buildx inspect "$BUILDER" >/dev/null 2>&1; then
    busy "Making the builder (downloads BuildKit the first time)" 90 \
        sh -c "docker buildx create --name $BUILDER --driver docker-container >/dev/null && docker buildx inspect --bootstrap $BUILDER" \
        || fail "the builder could not be made (see $LOG)"
fi
say "  OK    builder $BUILDER ready"
# 8 Nov 2026: the builder runs as a privileged container (BuildKit needs that); left running, the security check
# lists it.  It is stopped whenever this ends (done, stopped, or Ctrl+C).  Its cache is kept, and the next run
# starts it again by itself.
stop_builder() {
    docker buildx stop "$BUILDER" >/dev/null 2>&1 &&
        echo "Builder $BUILDER stopped (its cache is kept; the next run starts it again by itself)." | tee -a "$LOG"
}
trap stop_builder EXIT

busy "Getting the copying tool (skopeo)" 60 docker pull -q "$SKOPEO" || fail "the copying tool $SKOPEO could not be downloaded (internet? see $LOG)"

# Each file must hold programs for the Pi (arm64) under the expected names: skopeo copies a one-processor image
# as it is, so an Intel-only program would otherwise be saved as the "Pi version" (review, 30 Oct).
verify() {  # verify FILE.tar "name1 name2 ..."
    python3 - "$1" "$2" "$ARCH" <<'PY'
import json, sys, tarfile
path, want, want_arch = sys.argv[1], set(sys.argv[2].split()), sys.argv[3]
with tarfile.open(path) as t:
    man = json.load(t.extractfile('manifest.json'))
    for m in man:
        cfg = json.load(t.extractfile(m['Config']))
        if cfg.get('architecture') != want_arch:
            sys.exit('built for %s, not %s' % (cfg.get('architecture'), want_arch))
    def norm(n):           # docker.io/library/nginx:x, docker.io/nginx:x and nginx:x are one name
        for pre in ('docker.io/', 'library/'):
            if n.startswith(pre):
                n = n[len(pre):]
        return n
    tags = {norm(tg) for m in man for tg in (m.get('RepoTags') or [])}
    lost = [w for w in want if norm(w) not in tags]
    if lost:
        sys.exit('names missing: %s (has %s)' % (' '.join(lost), ' '.join(sorted(tags))))
PY
}

mkdir -p "$WORK/out"
[ "$FRESH" = yes ] && rm -f "$WORK/out/"*.tar
ok=0; missing=(); failed_files=(); i=0
say "3/5 Copying the ready-made programs' versions for $FOR ($NP, about 1 minute each; nothing here changes)"
while IFS=$'\t' read -r file ref; do
    i=$((i+1)); [ -s "$WORK/out/$file" ] && { say "  OK    $ref (already made)"; ok=$((ok+1)); continue; }
    rm -f "$WORK/out/$file.part"
    if busy "$i of $NP: $ref" 90 docker run --rm --user "$(id -u):$(id -g)" -v "$WORK/out:/out" "$SKOPEO" copy --retry-times 3 \
            --override-os linux --override-arch "$ARCH" "docker://$ref" "docker-archive:/out/$file.part:$ref" \
       && why=$(verify "$WORK/out/$file.part" "$ref" 2>&1); then
        mv -f "$WORK/out/$file.part" "$WORK/out/$file"; ok=$((ok+1))
    else
        rm -f "$WORK/out/$file.part"; missing+=("$ref (${why:-could not be copied; see the log})")
        say "  SKIP  $ref: ${why:-could not be copied (see $LOG)}"
    fi
    why=""
done < "$WORK/pulls.tsv"

# 31 Oct 2026: note each program's code fingerprint now (before building), so make-pi-stick.sh can refuse a Pi set
# that is older than the code (the clean Pi install of 30 Oct ran the morning's forms program).
python3 setup/pi-images-fresh.py write "$WORK/builds.tsv" "$WORK/out/BUILT.txt" >>"$LOG" 2>&1 || fail "could not note the code fingerprints (see $LOG)"
say "4/5 Building this project's own programs for $FOR ($NB; on the Pi: 3 to 15 minutes each by emulation, the video one about 45; PC: a few minutes each)"
i=0
while IFS=$'\t' read -r file ctx df target tags; do
    i=$((i+1))      # always built: the builder's cache makes an unchanged one quick, and a changed one is never stale
    targs=(); for t in $tags; do targs+=(-t "$t"); done
    tgt=(); [ "$target" != - ] && tgt=(--target "$target")
    est=600; case "$ctx" in */media) est=2700;; esac
    rm -f "$WORK/out/$file.part"
    if busy "$i of $NB: $tags" "$est" docker buildx build --builder "$BUILDER" --platform "linux/$ARCH" \
            -f "$ctx/$df" "${tgt[@]}" "${targs[@]}" --output "type=docker,dest=$WORK/out/$file.part" "$ctx" \
       && why=$(verify "$WORK/out/$file.part" "$tags" 2>&1); then
        mv -f "$WORK/out/$file.part" "$WORK/out/$file"; ok=$((ok+1))
    else
        rm -f "$WORK/out/$file.part"; missing+=("$tags (${why:-did not build for $FOR; see the log})"); failed_files+=("$file")
        say "  SKIP  $tags: ${why:-did not build (see $LOG)}"
    fi
    why=""
done < "$WORK/builds.tsv"

if [ "$ARCH" = amd64 ]; then
    say "5/5 Checksums (a minute or two); the PC set stays in $WORK/out for the PC install stick"
    ( cd "$WORK/out" && busy "Checksums" 120 sh -c 'sha256sum *.tar > SHA256SUMS' ) || fail "checksums failed"
    awk -F'\t' -v OFS='\t' 'NR==FNR {if ($1 != "") bad[$1]=1; next} ($1 in bad) {$3="FAILED-TO-BUILD"} {print}' <(printf '%s\n' "${failed_files[@]}") "$WORK/out/BUILT.txt" > "$WORK/out/BUILT.txt.new" 2>/dev/null \
        && mv -f "$WORK/out/BUILT.txt.new" "$WORK/out/BUILT.txt"
    { echo "PC (Intel/AMD, amd64) PROGRAMS - made $(date '+%Y-%m-%d %H:%M') on $(hostname) by setup/save-images-arm64.sh --amd64"
      echo; echo "For the PC offline install stick (setup/make-pc-stick.sh).  By hand: docker load -i <file>.tar"
      echo "In this folder: $(ls "$WORK/out"/*.tar 2>/dev/null | wc -l) programs."
      if [ ${#missing[@]} -gt 0 ]; then echo; echo "NOT here:"; for m in "${missing[@]}"; do echo "  - $m"; done; fi
    } > "$WORK/out/README.txt"
    say ""
    rm -f "$WORK/out/BUILDING"
    say "Done: $ok programs in the PC set, ${#missing[@]} missing.  Folder: $WORK/out"
    [ ${#missing[@]} -gt 0 ] && { say "NOT COMPLETE. Missing:"; for m in "${missing[@]}"; do say "  - $m"; done; }
    say "Next: plug in a stick and run   bash setup/make-pc-stick.sh"
    exit 0
fi
say "5/5 Putting the Pi set into the Recovery Kit (a minute or two for the checksums)"
SUDO=""
if ! { mkdir -p "$DEST" 2>/dev/null && [ -w "$DEST" ]; }; then
    SUDO=sudo; sudo -v || fail "no sudo given; the files are made and kept in $WORK/out (run again to put them in place)"
fi
( cd "$WORK/out" && busy "Checksums" 120 sh -c 'sha256sum *.tar > SHA256SUMS' ) || fail "checksums failed"
# A program that failed to build keeps its older file: mark it in BUILT.txt so the stick maker calls it stale.
awk -F'\t' -v OFS='\t' 'NR==FNR {if ($1 != "") bad[$1]=1; next} ($1 in bad) {$3="FAILED-TO-BUILD"} {print}' <(printf '%s\n' "${failed_files[@]}") "$WORK/out/BUILT.txt" > "$WORK/out/BUILT.txt.new" 2>/dev/null \
    && mv -f "$WORK/out/BUILT.txt.new" "$WORK/out/BUILT.txt"
{
  echo "RASPBERRY PI (arm64) PROGRAMS - made $(date '+%Y-%m-%d %H:%M') on $(hostname) by setup/save-images-arm64.sh"
  echo
  echo "These are the Pi versions of every program the server uses. A Raspberry Pi installing from this"
  echo "station's Recovery Kit (setup.sh, or pull-data.py) takes these instead of the Intel/AMD files one folder up."
  echo "It needs no internet for them. By hand: docker load -i <file>.tar"
  echo "The server folder on the Pi must be called auxcomm (~/docker/auxcomm, as the installer makes it): the"
  echo "programs are named after it (auxcomm-forms and so on)."
  echo
  echo "In this folder: $(ls "$WORK/out"/*.tar 2>/dev/null | wc -l) programs."
  if [ ${#missing[@]} -gt 0 ]; then
      echo; echo "NOT here. A Pi install that needs one of these must download it (internet), or leave that part out:"
      for m in "${missing[@]}"; do echo "  - $m"; done
  fi
} > "$WORK/out/README.txt"
$SUDO mkdir -p "$DEST" || fail "could not make $DEST"
n=0
for f in "$WORK/out"/*.tar "$WORK/out/SHA256SUMS" "$WORK/out/README.txt" "$WORK/out/BUILT.txt"; do
    [ -f "$f" ] || continue
    b=$(basename "$f")
    if [ -f "$DEST/$b" ] && [ "$(stat -c %s "$DEST/$b")" = "$(stat -c %s "$f")" ] && cmp -s "$DEST/$b" "$f"; then continue; fi
    busy "Putting $b in place" $(( $(stat -c %s "$f") / 200000000 + 3 )) sh -c "$SUDO install -m 644 '$f' '$DEST/$b.part' && $SUDO mv -f '$DEST/$b.part' '$DEST/$b'" && n=$((n+1))
done
say ""
say "Done: $ok programs in the Pi set, ${#missing[@]} without a Pi version. $n file(s) put in place."
say "Folder: $DEST"
[ ${#missing[@]} -gt 0 ] && { say "NOT COMPLETE. Without a Pi version:"; for m in "${missing[@]}"; do say "  - $m"; done; }
old=$(cd "$DEST" && for t in *.tar; do [ -e "$WORK/out/$t" ] || echo "$t"; done)
[ -n "$old" ] && { say "Older files in the Pi folder that this run did not make (left as they are; ask the project team):"; echo "$old" | sed 's/^/  - /' | tee -a "$LOG"; }
say "The builder's cache (several GB) can be freed later with: docker buildx prune --builder $BUILDER -f"
say "The working copy in $WORK/out can be deleted after a check (it is a copy of the folder above)."
