"""Checks for the website-to-ZIM worker (zim_maker.py), with a pretend Docker.

Run: python tests/test_zim_maker.py
"""
import json
import time
import re
import os
import shutil
import sys
import tempfile

# The space kept for messages (50 GB or 5%, added later) would hold every copy below on a small
# test disk; the low-room case is still checked with ZIM_MIN_FREE_GB further down.
os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import zim_maker  # noqa: E402
import library_shared as shared  # noqa: E402

FAILS = []


def check(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        FAILS.append(what)


class FakeDocker:
    def __init__(self):
        self.ok = True
        self.image = True
        self.created, self.started, self.stopped, self.removed, self.restarted = [], [], [], [], []
        self.running = {}
        self.exit = {}
        self.log_text = 'crawl done\n'
        self.cpu = None
        self.on_create = None

    def available(self):
        return self.ok

    def image_present(self, image):
        return self.image

    def create(self, name, config):
        cid = 'c%d' % (len(self.created) + 1)
        self.created.append((name, config))
        if self.on_create:
            self.on_create(cid, config)
        return cid

    def start(self, cid):
        self.started.append(cid)
        self.running[cid] = True

    def inspect(self, cid):
        if cid in self.removed:
            return None
        return {'State': {'Running': self.running.get(cid, False), 'ExitCode': self.exit.get(cid, 0)}}

    def logs(self, cid, tail=40):
        return self.log_text

    def cpu_seconds(self, cid):
        return self.cpu

    def stop(self, cid):
        self.stopped.append(cid)
        self.running[cid] = False

    def remove(self, cid):
        self.removed.append(cid)

    def restart(self, name):
        self.restarted.append(name)
        return True, ''


tmp = tempfile.mkdtemp()
lib = os.path.join(tmp, 'library')
for f in ('government', 'medical'):
    os.makedirs(os.path.join(lib, f))
shelves = os.path.join(tmp, 'shelves.json')
json.dump([{'folder': 'government', 'container': 'kiwix_shelf_government', 'label': 'Government'},
           {'folder': 'medical', 'container': 'kiwix_shelf_medical', 'label': 'Health & Medicine'}], open(shelves, 'w'))
state = os.path.join(tmp, 'manager', 'library', 'zim')
env = {'ZIM_STATE_DIR': state, 'ZIM_LIBRARY': lib, 'ZIM_WORK': os.path.join(lib, '.zim-maker'),
       'ZIM_WORK_HOST': '/home/kj6ttn/docker/auxcomm/data/kiwix/.zim-maker', 'ZIMIT_IMAGE': 'ghcr.io/openzim/zimit:3.1.3',
       'LIBRARY_SHELVES_FILE': shelves, 'ZIM_MIN_FREE_GB': '0.000001',
       'ZIM_YT_SPACING_HOURS': '0'}   # 28 Nov 2026: the one-a-day YouTube limit is tested in test_yt_notabot_20261128
docker = FakeDocker()
m = zim_maker.Maker(zim_maker.Config(env), docker=docker)


def ask(**kw):
    req = {'id': kw.pop('id', 'abc123'), 'url': 'https://www.ready.gov/hurricanes', 'title': 'Ready.gov hurricanes',
           'folder': 'government', 'scope': 'prefix', 'depth': 2, 'pages': 500, 'by': 'admin'}
    req.update(kw)
    shared.write_json(os.path.join(state, 'requests', req['id'] + '.json'), req)
    return req


def job_m(mk, jid):
    return next((j for j in mk.jobs if j['id'] == jid), None)


def job(jid):
    return next((j for j in m.jobs if j['id'] == jid), None)


print('--- checking addresses ---')
check('an ordinary website is fine', zim_maker.check_url('https://www.ready.gov/hurricanes') == '')
for bad in ('ftp://x.org/', 'http://localhost/', 'http://192.168.10.1/', 'http://unifi/', 'https://kj6ttn.com/info/',
            'https://user:pw@example.com/', 'javascript:alert(1)', 'http://[::1]/', 'http://printer.local/'):
    check('refused: %s' % bad, zim_maker.check_url(bad) != '', bad)
sh = m.shelves()
check('a request for a shelf that does not exist is refused',
      zim_maker.check_request({'id': 'abc123', 'url': 'https://a.org/', 'title': 'x', 'folder': 'secret', 'scope': 'prefix',
                               'depth': 2, 'pages': 100}, sh) != '')
check('too deep or too many pages is refused',
      zim_maker.check_request({'id': 'abc123', 'url': 'https://a.org/', 'title': 'x', 'folder': 'medical', 'scope': 'prefix',
                               'depth': 9, 'pages': 100}, sh) != ''
      and zim_maker.check_request({'id': 'abc123', 'url': 'https://a.org/', 'title': 'x', 'folder': 'medical', 'scope': 'prefix',
                                   'depth': 2, 'pages': 999999}, sh) != '')

print('\n--- a copy that works ---')
ask()
def made_zim(cid, config):
    out = os.path.join(lib, '.zim-maker', config['Labels']['auxcomm.zim-maker'])
    with open(os.path.join(out, 'progress.json'), 'w') as f:
        json.dump({'done': 12, 'total': 80}, f)
docker.on_create = made_zim
m.tick()
j = job('abc123')
name, config = docker.created[0]
cmd = config['Cmd']
check('it starts Zimit in its own container, named for the job', name == 'zim-maker-job-abc123' and j['state'] == 'running')
check('with the chosen image, output folder and limits',
      config['Image'] == 'ghcr.io/openzim/zimit:3.1.3'
      and config['HostConfig']['Binds'] == ['/home/kj6ttn/docker/auxcomm/data/kiwix/.zim-maker/abc123:/output']
      and config['HostConfig']['NanoCpus'] == 2 * 10 ** 9 and config['HostConfig']['ShmSize'] == 1024 ** 3, config)
check('and the right Zimit options',
      cmd[:3] == ['zimit', '--seeds', 'https://www.ready.gov/hurricanes'] and cmd[cmd.index('--scopeType') + 1] == 'prefix'
      and cmd[cmd.index('--depth') + 1] == '2' and cmd[cmd.index('--pageLimit') + 1] == '500'
      and cmd[cmd.index('--name') + 1] == 'local_ready-gov-hurricanes' and len(cmd[cmd.index('--title') + 1]) <= 30, cmd)
m.tick()
check('progress is read while it runs', job('abc123')['progress'].get('done') == 12 and job('abc123')['progress'].get('total') == 80)
ask(id='def456', url='https://www.cdc.gov/disasters/', title='CDC disasters', folder='medical', scope='page')
m.tick()
check('a second copy waits its turn', job('def456')['state'] == 'queued' and len(docker.created) == 1)
# Zimit finishes.
with open(os.path.join(lib, '.zim-maker', 'abc123', 'local_ready-gov-hurricanes_2026-10.zim'), 'wb') as f:
    f.write(b'ZIM' * 1000)
docker.running['c1'] = False
docker.exit['c1'] = 0
m.tick()
j = job('abc123')
placed = [n for n in os.listdir(os.path.join(lib, 'government')) if n.endswith('.zim')]
check('when Zimit finishes, the book goes on the chosen shelf',
      j['state'] == 'done' and len(placed) == 1 and placed[0].startswith('local_ready-gov-hurricanes_'), (j, placed))
check('its shelf is restarted so it shows', docker.restarted == ['kiwix_shelf_government'])
check('the work folder and the container are cleaned up',
      not os.path.exists(os.path.join(lib, '.zim-maker', 'abc123')) and 'c1' in docker.removed)
check('and the next copy starts', job('def456')['state'] == 'running' and '--depth' not in docker.created[1][1]['Cmd'])
check('the library scan does not see the work area or count it as a shelf',
      not any('.zim-maker' in (i['folder'] or '') for i in shared.scan_library(lib))
      and not any(f.startswith('.') for f in shared.list_folders(lib)))
inst = shared.compare(shared.scan_library(lib), [{'stem': 'wikipedia_en_all', 'date': '2026-01', 'size': 1, 'filename': 'x'}])
check('the new book is listed as made here, not as dropped by Kiwix',
      [i['status'] for i in inst if i['filename'] == placed[0]] == ['local'])

print('\n--- a copy that fails, and one that is stopped ---')
docker.log_text = 'Error: page load timeout\nCrawl incomplete, not creating ZIM\n'
docker.running['c2'] = False
docker.exit['c2'] = 2
m.tick()
j = job('def456')
check('a failed copy says so, with what Zimit said, and adds nothing',
      j['state'] == 'failed' and 'code 2' in j['error'] and 'page load timeout' in j['log_tail']
      and os.listdir(os.path.join(lib, 'medical')) == [], j)
ask(id='ghi789', title='Ready again')
m.tick()
check('the same title again gets its own file name later', job('ghi789')['state'] == 'running')
open(os.path.join(state, 'cancel', 'ghi789'), 'w').close()
m.tick()
check('Stop stops and removes its container and adds nothing',
      job('ghi789')['state'] == 'cancelled' and docker.created[-1][0] == 'zim-maker-job-ghi789'
      and 'c3' in docker.stopped and 'c3' in docker.removed and len(os.listdir(os.path.join(lib, 'government'))) == 1)
ask(id='jkl012', title='Ready again')
os.makedirs(os.path.join(lib, '.zim-maker', 'x'), exist_ok=True)
docker.on_create = None
m.tick()
with open(os.path.join(lib, '.zim-maker', 'jkl012', 'local_ready-again_2026-10.zim'), 'wb') as f:
    f.write(b'Z')
existing = os.path.join(lib, 'government', placed[0].replace('ready-gov-hurricanes', 'ready-again'))
open(existing, 'wb').close()
docker.running['c4'] = False
m.tick()
names = sorted(os.listdir(os.path.join(lib, 'government')))
check('a name already on the shelf is never overwritten (the new one gets a letter)',
      job('jkl012')['state'] == 'done' and job('jkl012')['file'] != os.path.basename(existing)
      and os.path.getsize(existing) == 0 and len(names) == 3, names)

print('\n--- waiting rather than starting ---')
docker.image = False
m._images.clear()
ask(id='mno345', title='Later')
m.tick()
check('without the Zimit image it waits, and says why', job('mno345')['state'] == 'queued'
      and 'not on this server' in job('mno345')['waiting'])
st = shared.read_json(os.path.join(state, 'status.json'))
check('and its status says the image is missing', st['image_ready'] is False and st['docker'] is True)
docker.image = True
m._images.clear()
m.cfg.min_free = 10 ** 18
m.tick()
check('with too little disk it waits, and says why', 'free on the library disk' in job('mno345')['waiting'])
m.cfg.min_free = 0
m.tick()
check('and starts once there is room', job('mno345')['state'] == 'running')

print('\n--- after a restart of this program ---')
m2 = zim_maker.Maker(zim_maker.Config(env), docker=docker)
m2.resume()
check('a copy still running in Docker is picked up again, not started twice',
      next(j for j in m2.jobs if j['id'] == 'mno345')['state'] == 'running')
bad = {'id': 'zzz999', 'url': 'http://192.168.10.1/', 'title': 'gateway', 'folder': 'government', 'scope': 'host',
       'depth': 2, 'pages': 100}
shared.write_json(os.path.join(state, 'requests', 'zzz999.json'), bad)
m2.tick()
check('a request for a local address is refused and logged', not any(j['id'] == 'zzz999' for j in m2.jobs)
      and 'refused' in open(os.path.join(tmp, 'manager', 'library', 'library_log.jsonl')).read())

print('\n--- YouTube channels and playlists (2026-10-16) ---')
for text, want in (('@CanadianPrepper', 'CanadianPrepper'), ('https://www.youtube.com/@CanadianPrepper/videos', 'CanadianPrepper'),
                   ('youtube.com/@ReadyGov', 'ReadyGov'), ('https://www.youtube.com/channel/UCabcdefghijklmnop1234', 'UCabcdefghijklmnop1234'),
                   ('https://www.youtube.com/playlist?list=PL3rEvTTL-Jm8cBdskZoQaDTlDT4t7F6kp', 'PL3rEvTTL-Jm8cBdskZoQaDTlDT4t7F6kp'),
                   ('https://www.youtube.com/watch?v=abc&list=PLxyz12345', 'PLxyz12345'), ('Vsauce', 'Vsauce')):
    check('channel or playlist understood: %s' % text, zim_maker.youtube_id(text) == (want, ''), zim_maker.youtube_id(text))
for bad in ('https://evil.example.com/@x', 'https://www.youtube.com/watch?v=abc', 'two words', ''):
    check('refused: %r' % bad, zim_maker.youtube_id(bad)[1] != '')
yt = {'id': 'yt0001', 'kind': 'youtube', 'url': '@ReadyGov', 'title': 'Ready.gov videos', 'folder': 'government',
      'since': '2y', 'small': True, 'by': 'admin'}
check('a YouTube request needs no depth or page limit', zim_maker.check_request(dict(yt), m2.shelves()) == '')
check('and an unknown "since" is refused', zim_maker.check_request(dict(yt, since='10y'), m2.shelves()) != '')
# Let the website copy that is running finish first.
m = m2
docker.running[next(j['container'] for j in m.jobs if j['id'] == 'mno345')] = False
docker.exit[next(j['container'] for j in m.jobs if j['id'] == 'mno345')] = 1
m.tick()
key_dir = os.path.join(tmp, 'secrets')
m.cfg.secrets = key_dir
shared.write_json(os.path.join(state, 'requests', 'yt0001.json'), yt)
m.tick()
check('without an API key it waits, and says so', job_m(m, 'yt0001')['state'] == 'queued'
      and 'YouTube API key' in job_m(m, 'yt0001')['waiting'])
st = shared.read_json(os.path.join(state, 'status.json'))
check('and the status says no key is set', st['youtube_key_set'] is False and st['youtube_ready'] is True)
os.makedirs(key_dir)
with open(os.path.join(key_dir, 'youtube_api_key'), 'w') as f:
    f.write('AIzaSyTESTKEY0123456789abcdefghij\n')
m.tick()
name, config = docker.created[-1]
cmd = config['Cmd']
check('with a key it runs youtube2zim from its own image (after the format change)',
      job_m(m, 'yt0001')['state'] == 'running' and config['Image'] == 'ghcr.io/openzim/youtube:latest'
      and cmd[:2] == ['sh', '-c'] and cmd[3:5] == ['sh', 'youtube2zim'], config)
check('2026-10-19: small H.264 MP4 straight from YouTube, no re-encoding; 28 Nov 2026: one video at a time',
      cmd[cmd.index('--format') + 1] == 'mp4' and '--skip-reencoding' in cmd and cmd[cmd.index('--concurrency') + 1] == '1'
      and 'Y2Z_FORMAT=' + zim_maker.yt_format(360) in config['Env'] and 'height<=360][vcodec^=avc1]' in zim_maker.yt_format(360), config)
check('for that channel, smaller videos, the last 2 years, progress to stats.json',
      cmd[cmd.index('--id') + 1] == 'ReadyGov' and '--low-quality' in cmd and cmd[cmd.index('--dateafter') + 1] == 'today-2years'
      and cmd[cmd.index('--stats-filename') + 1] == '/output/stats.json' and cmd[cmd.index('--name') + 1] == 'local_ready-gov-videos', cmd)
cid = docker.created[-1][0].replace('zim-maker-job-', '')
with open(os.path.join(lib, '.zim-maker', 'yt0001', 'stats.json'), 'w') as f:
    json.dump({'done': 3, 'total': 40}, f)
m.tick()
check('its progress is read from stats.json', job_m(m, 'yt0001')['progress'].get('done') == 3)
cont = job_m(m, 'yt0001')['container']
docker.log_text = 'ERROR: Unable to connect to Youtube API v3. check `API_KEY` AIzaSyTESTKEY0123456789abcdefghij\n'
docker.running[cont] = False
docker.exit[cont] = 1
m.tick()
j = job_m(m, 'yt0001')
check('a bad key is reported as such, and the key itself is never kept in the log',
      j['state'] == 'failed' and 'API key' in j['error'] and 'AIzaSy' not in j['log_tail'] and 'AIzaSy' not in json.dumps(m.jobs), j)

print('\n--- health check: a running copy that is not really downloading (2026-10-18) ---')
clock = [1000.0]
mh = zim_maker.Maker(zim_maker.Config(dict(env, ZIM_HEALTH_SECONDS='60', ZIM_STALL_MINUTES='30')), docker=docker,
                     clock=lambda: clock[0])
mh.cfg.secrets = key_dir
for j in list(mh.jobs):
    if j['state'] in ('queued', 'running'):
        j['state'] = 'cancelled'
shared.write_json(os.path.join(state, 'requests', 'hl0001.json'),
                  {'id': 'hl0001', 'kind': 'youtube', 'url': 'https://www.youtube.com/@AmericanGunsmith', 'title': 'American Gunsmith Institute',
                   'folder': 'government', 'since': 'all', 'small': True, 'by': 'admin'})
os.makedirs(os.path.join(tmp, 'secrets'), exist_ok=True)
docker.log_text = '[download] 10% of 1.20GiB\n'
mh.tick(); mh.tick()
hj = job_m(mh, 'hl0001')
check('a healthy running copy has no warning', hj['state'] == 'running' and not (hj.get('health') or {}).get('level'), hj.get('health'))
work = os.path.join(lib, '.zim-maker', 'hl0001')
dns = "WARNING: [youtube] <urllib3.connection.HTTPSConnection object>: Failed to resolve 'www.youtube.com' ([Errno -3] Temporary failure in name resolution)\n"
docker.log_text = dns * 4 + 'ERROR:youtube2zim::Video file for w3naOrCDEK0 could not be downloaded\n'
clock[0] += 61
mh.tick()
hj = job_m(mh, 'hl0001')
check('DNS failures in the log: the copy is called stuck, in plain words',
      (hj.get('health') or {}).get('level') == 'stuck' and hj['health']['code'] == 'dns'
      and 'cannot look up internet addresses' in hj['health']['text'] and 'every video is failing' in hj['health']['text'], hj.get('health'))
since1 = job_m(mh, 'hl0001')['health']['since']
clock[0] += 61
mh.tick()
check('the same problem keeps its first time (logged once, not every minute)', job_m(mh, 'hl0001')['health']['since'] == since1)
docker.log_text = '[download] 55% of 1.20GiB\n'
with open(os.path.join(work, 'grow.bin'), 'wb') as f:
    f.write(b'x' * 1000)
clock[0] += 61
mh.tick()
check('when it downloads again, the warning clears', not (job_m(mh, 'hl0001').get('health') or {}).get('level'), job_m(mh, 'hl0001').get('health'))
docker.log_text = 'HTTP Error 429: Too Many Requests\n' * 3
clock[0] += 61
mh.tick()
check('YouTube throttling is a warning, not stuck', (job_m(mh, 'hl0001').get('health') or {}).get('level') == 'warn'
      and job_m(mh, 'hl0001')['health']['code'] == 'blocked')
docker.log_text = '[youtube] still listing\n'
clock[0] += 31 * 60
mh.tick()
hj = job_m(mh, 'hl0001')
check('nothing downloaded for 30 minutes: stuck, with what to do', (hj.get('health') or {}).get('code') == 'stalled'
      and re.search(r'nothing has been downloaded for 3[0-9] minutes', hj['health']['text']) and 'Cancel and start the copy again' in hj['health']['text'], hj.get('health'))
hj['paused'] = True
docker.running[hj['container']] = True
orig_inspect = docker.inspect
docker.inspect = lambda cid: {'State': {'Running': True, 'Paused': True, 'ExitCode': 0}}
clock[0] += 61
mh.tick()
check('a paused copy is never called stuck', not (job_m(mh, 'hl0001').get('health') or {}).get('level'))
docker.inspect = orig_inspect
docker.running[hj['container']] = False
docker.exit[hj['container']] = 0
os.makedirs(work, exist_ok=True)
open(os.path.join(work, 'local_x.zim'), 'w').write('zim')
mh.tick()
check('a finished copy keeps no health notes', 'health' not in job_m(mh, 'hl0001') and 'health_track' not in job_m(mh, 'hl0001'), job_m(mh, 'hl0001').keys())


print('\n--- step 2 of a website copy: building the book downloads nothing (2026-11-20) ---')
for j in list(mh.jobs):
    if j['state'] in ('queued', 'running'):
        j['state'] = 'cancelled'
shared.write_json(os.path.join(state, 'requests', 'bk0001.json'),
                  {'id': 'bk0001', 'url': 'https://teachingamericanhistory.org/', 'title': 'Teaching American History',
                   'folder': 'government', 'scope': 'prefix', 'depth': 3, 'pages': 5000, 'by': 'admin'})
docker.log_text = 'Crawl statistics\n'
docker.cpu = 100.0
mh.tick(); mh.tick()
bj = job_m(mh, 'bk0001')
check('the copy asks Zimit for the book-building count', '--warc2zim-progress-file' in json.dumps(docker.created[-1][1]))
bwork = os.path.join(lib, '.zim-maker', 'bk0001')
os.makedirs(bwork, exist_ok=True)
json.dump({'crawled': 4048, 'total': 4048}, open(os.path.join(bwork, 'progress.json'), 'w'))
mh.tick()
check('step 1: copying pages', job_m(mh, 'bk0001').get('stage') == 'copying', job_m(mh, 'bk0001').get('stage'))
json.dump({'written': 1000, 'total': 4048}, open(os.path.join(bwork, 'build-progress.json'), 'w'))
open(os.path.join(bwork, 'local_tah.zim.tmp'), 'w').write('z' * 2048)
clock[0] += 61
mh.tick()
bj = job_m(mh, 'bk0001')
check('step 2: building, counted in entries, with the book file size',
      bj.get('stage') == 'building' and bj['progress']['done'] == 1000 and bj['progress']['unit'] == 'entries'
      and 'building the book' in bj.get('activity', '') and 'so far' in bj.get('activity', '') and ' 0 B' not in bj.get('activity', ''),
      (bj.get('stage'), bj.get('progress'), bj.get('activity')))
json.dump({'written': 4048, 'total': 4048}, open(os.path.join(bwork, 'build-progress.json'), 'w'))
clock[0] += 61
mh.tick()
check('every entry written: finishing, no count', job_m(mh, 'bk0001').get('stage') == 'finishing'
      and 'finishing the book' in job_m(mh, 'bk0001')['activity'], job_m(mh, 'bk0001').get('activity'))
for _ in range(40):                       # 40 minutes, nothing new on disk, processor busy
    clock[0] += 61
    docker.cpu += 30.0
    mh.tick()
bj = job_m(mh, 'bk0001')
check('a busy processor while finishing is working, not stuck', not (bj.get('health') or {}).get('level')
      and 'the processor is busy' in bj['activity'], (bj.get('health'), bj.get('activity')))
for _ in range(31):                       # then the processor goes quiet for over 30 minutes
    clock[0] += 61
    mh.tick()
bj = job_m(mh, 'bk0001')
check('nothing written and the processor idle: stopped working, in its own words',
      (bj.get('health') or {}).get('code') == 'build_stalled' and 'building the book has stopped' in bj['health']['text']
      and 'last sign of work' in bj['activity'], (bj.get('health'), bj.get('activity')))
docker.cpu = None
for j in list(mh.jobs):
    if j['state'] in ('queued', 'running'):
        j['state'] = 'cancelled'

print('\n--- Docker log framing ---')
framed = b'\x01\x00\x00\x00\x00\x00\x00\x06hello\n' + b'\x02\x00\x00\x00\x00\x00\x00\x04err\n'
check('Docker\'s framed log is read as text', zim_maker.demux(framed) == 'hello\nerr\n')

print('\n--- 22 Nov 2026: two YouTube copies fail in a row: YouTube copies wait, website copies carry on ---')
state2 = os.path.join(tmp, 'manager2', 'library', 'zim')
docker2 = FakeDocker()
my = zim_maker.Maker(zim_maker.Config(dict(env, ZIM_STATE_DIR=state2)), docker=docker2)
my.cfg.secrets = key_dir
for n in ('ys0001', 'ys0002', 'ys0003'):
    shared.write_json(os.path.join(state2, 'requests', n + '.json'),
                      {'id': n, 'kind': 'youtube', 'url': '@Chan' + n, 'title': 'Channel ' + n, 'folder': 'government',
                       'since': 'all', 'small': True, 'by': 'admin'})
docker2.log_text = '2026-11-21 23:36:01 ERROR More than half of videos failed. exiting\n'
for n in ('ys0001', 'ys0002'):
    my.tick()
    c = job_m(my, n)['container']
    docker2.running[c] = False
    docker2.exit[c] = 1
    my.tick()
j1 = job_m(my, 'ys0001')
check('the failure says the copier\'s own reason, not only the code',
      j1['state'] == 'failed' and 'More than half of videos failed' in j1['error'], j1.get('error'))
check('after two in a row, YouTube copies are paused, with why', my.yt_pause and '2 YouTube copies failed in a row' in my.yt_pause['why'],
      my.yt_pause)
my.tick()
check('the third YouTube copy waits', job_m(my, 'ys0003')['state'] == 'queued')
shared.write_json(os.path.join(state2, 'requests', 'web001.json'),
                  {'id': 'web001', 'url': 'https://www.ready.gov/kit', 'title': 'Ready kit', 'folder': 'government',
                   'scope': 'prefix', 'depth': 2, 'pages': 100, 'by': 'admin'})
my.tick()
check('a website copy still starts', job_m(my, 'web001')['state'] == 'running')
shared.write_json(os.path.join(state2, 'requests', 'web002.json'),
                  {'id': 'web002', 'url': 'https://www.ready.gov/flood', 'title': 'Ready flood', 'folder': 'government',
                   'scope': 'prefix', 'depth': 2, 'pages': 100, 'by': 'admin'})
my.tick()
check('only one website copy at a time: the second waits', job_m(my, 'web002')['state'] == 'queued')
st2 = shared.read_json(os.path.join(state2, 'status.json'))
check('the status carries the YouTube pause for the card', bool(st2.get('yt_pause')))
docker2.running[job_m(my, 'web001')['container']] = False
docker2.exit[job_m(my, 'web001')['container']] = 1
my.tick()
shared.write_json(os.path.join(state2, 'requests', 'ys0009.json'),
                  {'id': 'ys0009', 'kind': 'youtube', 'url': '@Chanys0001', 'title': 'Channel ys0001', 'folder': 'government',
                   'since': 'all', 'small': True, 'by': 'admin', 'retry_of': 'ys0001'})
my.tick()
check('Retry pressed on one: the pause ends and YouTube copies start again', not my.yt_pause
      and any(job_m(my, n)['state'] == 'running' for n in ('ys0003', 'ys0009')))
check('one YouTube copy and one website copy run side by side',
      sorted(zim_maker.kind_of(j) for j in my.jobs if j['state'] == 'running') == ['website', 'youtube'],
      [(j['id'], j['state']) for j in my.jobs])
check('never two YouTube copies at once', sum(1 for j in my.jobs if j['state'] == 'running' and j.get('kind') == 'youtube') == 1)
docker2.pause = docker2.unpause = lambda cid: None
my._hold(True, 'admin')
check('Pause all downloads pauses both running copies', all(j.get('paused') for j in my.jobs if j['state'] == 'running'))
my._hold(False, 'admin')
check('and carries both on', not any(j.get('paused') for j in my.jobs if j['state'] == 'running'))
my.yt_pause = {'until': time.time() - 1, 'why': 'x', 'until_text': ''}
check('the pause ends by itself after its time', my.youtube_paused() is False and my.yt_pause is None)

shutil.rmtree(tmp, ignore_errors=True)
print()
if FAILS:
    print('%d FAILURE(S):' % len(FAILS))
    for f in FAILS:
        print('  -', f)
    sys.exit(1)
print('all checks passed')
