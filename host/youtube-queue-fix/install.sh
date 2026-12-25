#!/usr/bin/env bash
# youtube-fix-20261026: the 2 channels whose address had changed (26 Oct: NOT FOUND).
#   How To Make Everything (main list) and Army University Press (Practical Skills list).
# QTH only, no sudo.  Tries a few likely addresses, then asks YouTube's own search.
# A channel is queued only when YouTube's name matches exactly; otherwise the best 3 are
# listed and nothing is queued (tell the project team which one is right).  About 15 seconds.
set -u
PKG="$(cd "$(dirname "$0")" && pwd)"
LOG="$HOME/youtube-fix-20261026.log"
exec > >(tee -a "$LOG") 2>&1
STATE="$HOME/docker/auxcomm/data/forms/submissions/manager/library/zim"
fail() { echo; echo "STOPPED: $*"; echo "Nothing was queued. Log: $LOG"; exit 1; }
echo "=== 2 YouTube channels with new addresses ($(date '+%Y-%m-%d %H:%M')) ==="
case "$(hostname)" in *gobox*) fail "this is the gobox; QTH first";; esac
docker inspect -f '{{.State.Running}}' zim-maker 2>/dev/null | grep -q true || fail "the zim-maker container is not running"
[ -d "$STATE/requests" ] || fail "can't find the Make a ZIM queue folder"
echo "Looking them up with YouTube (about 15 seconds)..."
KEY="$(docker exec zim-maker cat /secrets/youtube_api_key)" STATE="$STATE" CHANNELS="$PKG/channels.json" python3 - <<'PY'
import json, os, urllib.parse, urllib.request
key, state = os.environ['KEY'].strip(), os.environ['STATE']
def api(path, params):
    url = 'https://www.googleapis.com/youtube/v3/%s?%s' % (path, urllib.parse.urlencode(params))
    with urllib.request.urlopen(urllib.request.Request(url, headers={'X-Goog-Api-Key': key}), timeout=20) as r:
        return json.load(r).get('items') or []
jobs = (json.load(open(os.path.join(state, 'jobs.json'))) if os.path.exists(os.path.join(state, 'jobs.json')) else {}).get('jobs', [])
have = {j.get('id') for j in jobs}
for c in json.load(open(os.environ['CHANNELS'])):
    print('  %s' % c['name'], flush=True)
    if c['id'] in have:
        print('      already in Make a ZIM - nothing to do'); continue
    found = None
    for h in c['handles']:
        it = api('channels', {'forHandle': h, 'part': 'id,snippet,statistics'})
        if it and it[0]['snippet']['title'].strip().lower() == c['name'].lower():
            found = it[0]; print('      found at youtube.com/%s' % h); break
    if not found:
        hits = api('search', {'q': c['name'], 'type': 'channel', 'part': 'snippet', 'maxResults': 3})
        ids = [h['snippet']['channelId'] for h in hits]
        full = api('channels', {'id': ','.join(ids), 'part': 'id,snippet,statistics'}) if ids else []
        for it in full:
            if it['snippet']['title'].strip().lower() == c['name'].lower():
                found = it; print('      found by YouTube search'); break
        if not found:
            print('      NOT queued: no exact name match. YouTube suggests:')
            for i, it in enumerate(full, 1):
                print('        %d. %s  (%s, %s videos)  youtube.com/channel/%s' % (i, it['snippet']['title'],
                      it['snippet'].get('customUrl', ''), it.get('statistics', {}).get('videoCount', '?'), it['id']))
            continue
    vids = found.get('statistics', {}).get('videoCount', '?')
    req = {'id': c['id'], 'kind': 'youtube', 'url': 'https://www.youtube.com/channel/' + found['id'],
           'title': c['title'], 'folder': c['folder'], 'since': 'all', 'small': True, 'by': 'admin'}
    tmp = os.path.join(state, 'requests', '.%s.tmp' % c['id'])
    json.dump(req, open(tmp, 'w')); os.chmod(tmp, 0o666)
    os.rename(tmp, os.path.join(state, 'requests', c['id'] + '.json'))
    print('      QUEUED  (%s, %s videos, %s)' % (found['snippet'].get('customUrl', ''), vids, c['folder']))
PY
[ $? -eq 0 ] || fail "the lookup stopped with an error (see above)"
printf 'Waiting for Make a ZIM to take them in '
for i in $(seq 1 20); do
  [ -z "$(find "$STATE/requests" -maxdepth 1 \( -name 'yt102650.json' -o -name 'ytm2608.json' \))" ] && break; printf '.'; sleep 2
done
echo; echo "DONE. They go at the end of the queue. Log: $LOG"
