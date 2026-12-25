#!/usr/bin/env bash
# youtube-mil-20261026: queue 13 gunsmithing, tactics and special-operations channels in Make a ZIM (QTH server).
#
# What it does (no sudo, changes no program files):
#   1. checks this is the QTH server and the ZIM maker is running with a YouTube key;
#   2. looks up every channel with the server's own YouTube key, so a wrong or old
#      address is caught now instead of failing hours into the queue;
#   3. skips any channel already queued, running or finished in Make a ZIM;
#   4. drops one request per channel into the ZIM maker's queue, exactly like the
#      Manager card does: whole channel, all videos, smaller 360p copies,
#      smallest channels first, the "very large" ones last;
#   5. waits for the ZIM maker to take them in and shows the queue.
# Undo: Manager > Offline Resources > Make a ZIM > Cancel on any copy (see UNDO.txt).
set -u
PKG="$(cd "$(dirname "$0")" && pwd)"
LOG="$HOME/youtube-mil-20261026.log"
exec > >(tee -a "$LOG") 2>&1
STATE="$HOME/docker/auxcomm/data/forms/submissions/manager/library/zim"
KEYFILE="$HOME/docker/auxcomm/data/zim-maker/youtube_api_key"

say()  { printf '%s\n' "$*"; }
fail() { say ""; say "STOPPED: $*"; say "Nothing was queued. Log: $LOG"; exit 1; }

say "=== YouTube channels into Make a ZIM ($(date '+%Y-%m-%d %H:%M')) ==="

# 1. Is this the right box?
docker inspect -f '{{.State.Running}}' zim-maker 2>/dev/null | grep -q true \
  || fail "the zim-maker container is not running on this computer (is this the QTH server?)"
[ -d "$STATE/requests" ] || fail "can't find the Make a ZIM queue folder: $STATE/requests"
docker exec zim-maker sh -c 'test -s /secrets/youtube_api_key' \
  || fail "no YouTube API key is set (docker exec -it zim-maker python zim_maker.py set-youtube-key)"
FREE_GB=$(df -BG --output=avail "$HOME/docker/auxcomm/data/kiwix" | tail -1 | tr -dc 0-9)
say "Library disk free: ${FREE_GB} GB"
say "SERVER OK"

# 2-4. Look up, skip duplicates, queue.
say ""
say "Looking up 13 channels with YouTube (about 30 seconds; one line per channel)..."
KEY="$(docker exec zim-maker cat /secrets/youtube_api_key)" \
STATE="$STATE" CHANNELS="$PKG/channels.json" python3 - <<'PY'
import json, os, re, sys, time, urllib.parse, urllib.request
key, state = os.environ['KEY'].strip(), os.environ['STATE']
chans = json.load(open(os.environ['CHANNELS']))
jobs = (json.load(open(os.path.join(state, 'jobs.json'))) if os.path.exists(os.path.join(state, 'jobs.json')) else {}).get('jobs', [])
have_ids = {j.get('id') for j in jobs}
have_titles = {(j.get('title') or '').lower() for j in jobs if j.get('state') != 'cancelled'}
waiting = {os.path.splitext(n)[0] for n in os.listdir(os.path.join(state, 'requests'))}

def api(params):
    url = 'https://www.googleapis.com/youtube/v3/channels?' + urllib.parse.urlencode(dict(params, part='id,snippet,statistics'))
    req = urllib.request.Request(url, headers={'X-Goog-Api-Key': key})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r).get('items') or []

def lookup(url):
    p = urllib.parse.urlsplit(url); segs = [s for s in p.path.split('/') if s]
    tries = []
    if segs and segs[0].startswith('@'):
        tries.append({'forHandle': segs[0]})
    elif len(segs) >= 2 and segs[0] == 'channel':
        tries.append({'id': segs[1]})
    elif segs:                                   # old-style youtube.com/<name>
        tries += [{'forHandle': '@' + segs[0]}, {'forUsername': segs[0]}]
    for t in tries:
        items = api(t)
        if items:
            return items[0]
    return None

queued, skipped, bad = 0, [], []
for n, c in enumerate(chans, 1):
    tag = '%2d/%d %-38s' % (n, len(chans), c['name'][:38])
    if c['id'] in have_ids or c['id'] in waiting or c['title'].lower() in have_titles:
        skipped.append(c['name']); print(tag, 'already in Make a ZIM - skipped', flush=True); continue
    try:
        item = lookup(c['url'])
    except Exception as e:
        msg = str(e)
        if 'quota' in msg.lower() or '403' in msg:
            print(tag, 'YouTube refused the lookup (%s)' % msg[:60], flush=True); bad.append(c['name']); continue
        print(tag, 'lookup failed (%s)' % msg[:60], flush=True); bad.append(c['name']); continue
    if not item:
        print(tag, 'NOT FOUND on YouTube - skipped', flush=True); bad.append(c['name']); continue
    uc = item['id']; vids = int(item.get('statistics', {}).get('videoCount') or 0)
    req = {'id': c['id'], 'kind': 'youtube', 'url': 'https://www.youtube.com/channel/' + uc,
           'title': c['title'], 'folder': c['folder'], 'since': 'all', 'small': True, 'by': 'admin'}
    tmp = os.path.join(state, 'requests', '.%s.tmp' % c['id'])
    with open(tmp, 'w') as f:
        json.dump(req, f)
    os.chmod(tmp, 0o666)
    os.rename(tmp, os.path.join(state, 'requests', c['id'] + '.json'))
    queued += 1
    print(tag, 'queued  (%s videos, %s)' % (vids, c['folder']), flush=True)
    time.sleep(0.3)
print()
print('QUEUED %d   ALREADY THERE %d   PROBLEMS %d' % (queued, len(skipped), len(bad)))
if bad:
    print('Not queued (check these addresses): ' + '; '.join(bad))
open(os.path.join(os.environ.get('HOME', '.'), 'youtube-mil-20261026.result'), 'w').write(
    json.dumps({'queued': queued, 'skipped': skipped, 'problems': bad}))
PY
[ $? -eq 0 ] || fail "the lookup step stopped with an error (see above)"

# 5. Wait for the ZIM maker to take the requests in (it checks every few seconds).
say ""
printf 'Waiting for Make a ZIM to take them in '
for i in $(seq 1 30); do
  left=$(find "$STATE/requests" -maxdepth 1 -name 'ytm26*.json' | wc -l)
  [ "$left" -eq 0 ] && break
  printf '.'; sleep 2
done
say ""
left=$(find "$STATE/requests" -maxdepth 1 -name 'ytm26*.json' | wc -l)
[ "$left" -eq 0 ] && say "TAKEN IN" || say "Still $left waiting to be taken in (it may be busy; they stay in the folder and go in by themselves)."

say ""
say "Make a ZIM queue now:"
python3 - "$STATE/jobs.json" <<'PY'
import json, sys
jobs = json.load(open(sys.argv[1])).get('jobs', [])
for j in jobs:
    if j.get('state') in ('running', 'queued', 'paused'):
        w = (' - waiting: ' + j['waiting']) if j.get('waiting') else ''
        print('  %-8s %s%s' % (j['state'], j.get('title', ''), w))
print('  (%d running/queued in all)' % sum(j.get('state') in ('running', 'queued', 'paused') for j in jobs))
PY
say ""
say "DONE. One copy runs at a time; watch it on Manager > Offline Resources > Make a ZIM."
say "Each finished channel goes onto its shelf by itself. Log: $LOG"
