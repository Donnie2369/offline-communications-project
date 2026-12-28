"""netwatch against fakes: no Docker, no network, no UniFi needed.

    python3 tests/test_netwatch.py
"""
import collections
import json
import os
import shutil
import socket
import struct
import sys
import tempfile
import threading
import urllib.error
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import netwatch as nw  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (('  %s' % (detail,)) if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


WORK = tempfile.mkdtemp(prefix='netwatch-test-')
Disk = collections.namedtuple('Disk', 'total used free')
DISK = {'free': 10 ** 12}
CLOCK = {'now': datetime(2026, 10, 16, 3, 0, tzinfo=timezone.utc)}


class FakeDocker:
    def __init__(self):
        self.rows = {}
        self.log_lines = {}

    def available(self):
        return True

    def set(self, name, state='running', restarts=0, oom=False, health='', policy='unless-stopped'):
        self.rows[name] = dict(state=state, restarts=restarts, oom=oom, health=health, policy=policy)

    def containers(self):
        return [{'Id': n, 'Names': ['/' + n], 'Image': 'img-' + n} for n in self.rows]

    def inspect(self, cid):
        r = self.rows[cid]
        return {'RestartCount': r['restarts'], 'HostConfig': {'RestartPolicy': {'Name': r['policy']}},
                'State': {'Status': r['state'], 'ExitCode': 1 if r['state'] != 'running' else 0, 'OOMKilled': r['oom'],
                          'Health': {'Status': r['health']} if r['health'] else None, 'StartedAt': '2026-10-16T02:00:00Z'}}

    def logs(self, cid, tail=60, since=0):
        return self.log_lines.get(cid, ['all quiet'])

    def events(self, since, until):
        return [{'Type': 'container', 'Action': 'restart', 'time': until - 60, 'Actor': {'Attributes': {'name': 'kiwix_server_stackexchange'}}}]


PAGES = {}


class FakeResp:
    def __init__(self, code):
        self.status = code

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener(url, host=''):
    for path, code in PAGES.items():
        if url.endswith(path):
            if isinstance(code, Exception):
                raise code
            if code >= 400:
                raise urllib.error.HTTPError(url, code, 'x', {}, None)
            return FakeResp(code)
    if 'generate_204' in url:
        return FakeResp(204)
    raise urllib.error.URLError('no route')


env = {'NETWATCH_DATA': os.path.join(WORK, 'data'), 'NETWATCH_REPORTS': os.path.join(WORK, 'reports'),
       'NETWATCH_CHECK_PATHS': '/,/forms/login,/resources/stackexchange/', 'NETWATCH_DISK_PATHS': WORK,
       'NETWATCH_IGNORE_HEALTH': 'winlink-forms', 'NETWATCH_CALLING_NETWORKS': 'calling',
       'NETWATCH_STARTUP_GRACE_MIN': '0'}      # the start-up grace period has its own checks at the end
cfg = nw.Config(env)
docker = FakeDocker()
w = nw.Netwatch(cfg, docker=docker, opener=opener, disk=lambda p: Disk(2 * 10 ** 12, 0, DISK['free']), now=lambda: CLOCK['now'])
nw.cert_days_left = lambda *a, **k: 60.0

print('--- small pieces ---')
check('passwords and tokens are taken out of log lines',
      nw.redact('login password=hunter2 token: abc123 ok') == 'login password=[hidden] token: [hidden] ok', nw.redact('login password=hunter2 token: abc123 ok'))
frame = b'\x01\x00\x00\x00' + struct.pack('>I', 6) + b'hello\n' + b'\x02\x00\x00\x00' + struct.pack('>I', 6) + b'oops!\n'
check('Docker log frames are unpacked', nw.demux(frame) == ['hello', 'oops!'], nw.demux(frame))
ex = nw.explain(['2026 nginx: connect() failed (111: Connection refused) while connecting to upstream'])
check('a known nginx error gets a plain cause and fix', ex and '502' in ex[0]['cause'] and 'reload' in ex[0]['fix'], ex)
ex = nw.explain(['Error: bind: address already in use 0.0.0.0:8084'])
check('a port clash is recognised', ex and 'port' in ex[0]['cause'].lower(), ex)
check('the same phone always gets the same scrambled ID, and it is not the address',
      w.scramble('AA:BB:CC:00:11:22') == w.scramble('aa:bb:cc:00:11:22') and 'aa' not in w.scramble('aa:bb:cc:00:11:22')[:2] + 'x')
check('makes are recognised without keeping names',
      nw.make_of({'hostname': 'Galaxy-S24-Johns'})[0] == 'Samsung' and nw.make_of({'name': "Mary's iPhone"})[0] == 'Apple'
      and nw.make_of({'oui': 'Private', 'is_random_mac': True})[0].startswith('Unknown'))

print('\n--- a quiet minute ---')
for n in ('nginx', 'winlink-forms', 'kiwix_server_stackexchange', 'shelter-dns'):
    docker.set(n)
docker.set('kiwix_server', state='exited', policy='no')        # stopped on purpose
docker.set('buildx_buildkit_kj6ttn-arm640', state='exited', restarts=3)   # the Pi build tool, stopped after a build
docker.set('winlink-forms', health='unhealthy')                # known false alarm (no curl)
PAGES.update({'/': 200, '/forms/login': 200, '/resources/stackexchange/': 200})
snap = w.health()
check('nothing to report: a container stopped on purpose, the stopped build tool and a known false alarm are not problems', snap['problems'] == [], snap['problems'])
status = json.load(open(os.path.join(cfg.reports, 'status.json')))
check('status.json is written for the Manager, without container ids', status['containers'] and 'id' not in status['containers'][0]
      and status['internet'] is True and status['cert_days'] == 60.0)

print('\n--- a shelf starts restarting ---')
CLOCK['now'] += timedelta(minutes=1)
docker.set('kiwix_server_stackexchange', state='restarting', restarts=7)
docker.log_lines['kiwix_server_stackexchange'] = ['2026-10-16T03:00:59Z Unable to open zim file /data/math.stackexchange.com_en_all_2024-10.zim',
                                                  '2026-10-16T03:01:00Z exiting']
snap = w.health()
check('it becomes a problem', any(p['key'] == 'restarting:kiwix_server_stackexchange' for p in snap['problems']), snap['problems'])
inc = [json.loads(l) for l in open(os.path.join(cfg.reports, 'incidents.jsonl'))]
check('an incident is opened with the log lines of that moment',
      inc[-1]['event'] == 'opened' and any('Unable to open zim' in l for l in inc[-1]['evidence']['log_tail']), inc[-1].get('evidence', {}).get('log_tail'))
check('with the likely cause (a damaged ZIM) and how to fix it',
      any('ZIM' in e['cause'] for e in inc[-1]['evidence']['explain']), inc[-1]['evidence']['explain'])
check('and recent container events', inc[-1]['evidence']['recent_events'])
CLOCK['now'] += timedelta(minutes=1)
w.health()
check('the same problem a minute later does not open a second incident',
      sum(1 for l in open(os.path.join(cfg.reports, 'incidents.jsonl')) if '"opened"' in l) == 1)
CLOCK['now'] += timedelta(minutes=1)
docker.set('kiwix_server_stackexchange', state='running', restarts=7)
w.health()
inc = [json.loads(l) for l in open(os.path.join(cfg.reports, 'incidents.jsonl'))]
check('once it runs again the incident is closed', inc[-1]['event'] == 'closed', inc[-1])

print('\n--- a page fails ---')
PAGES['/forms/login'] = 502
docker.log_lines['nginx'] = ['2026/10/16 03:04:00 [error] connect() failed (111: Connection refused) while connecting to upstream, upstream: "http://winlink-forms:5000/login"']
CLOCK['now'] += timedelta(minutes=1)
snap = w.health()
check('one failure is not yet a problem (could be a restart)', not any(p['key'].startswith('page:') for p in snap['problems']))
CLOCK['now'] += timedelta(minutes=1)
snap = w.health()
check('two in a row is', any(p['key'] == 'page:/forms/login' for p in snap['problems']), snap['problems'])
inc = [json.loads(l) for l in open(os.path.join(cfg.reports, 'incidents.jsonl'))]
check('nginx\'s own log is taken as evidence, with the cause', any('502' in e['cause'] for e in inc[-1]['evidence']['explain']))
PAGES['/forms/login'] = 200

print('\n--- disk, memory, temperature ---')
DISK['free'] = 10 * 10 ** 9
CLOCK['now'] += timedelta(minutes=1)
snap = w.health()
check('low disk is a problem', any(p['key'].startswith('disk:') for p in snap['problems']))
# 11 Nov 2026: a Pi's 62.4 GB card with 46.4 GB free (St. George) is fine; 4 GB free on it is not (reserve 6.24 GB)
real_disk = w.disk
w.disk = lambda p: Disk(int(62.4 * 10 ** 9), 0, int(46.4 * 10 ** 9))
CLOCK['now'] += timedelta(minutes=1)
snap = w.health()
check('a 62 GB card with 46 GB free is not "nearly full"', not any(p['key'].startswith('disk:') for p in snap['problems']), snap['problems'])
w.disk = lambda p: Disk(int(62.4 * 10 ** 9), 0, 4 * 10 ** 9)
CLOCK['now'] += timedelta(minutes=1)
snap = w.health()
check('the same card with 4 GB free is', any(p['key'].startswith('disk:') for p in snap['problems']))
w.disk = real_disk
DISK['free'] = 10 ** 12
check('memory and temperature are read when the machine offers them', isinstance(snap['memory'], dict) and isinstance(snap['temps'], dict))

print('\n--- the shelter name service ---')
srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
srv.bind(('127.0.0.1', 0))
port = srv.getsockname()[1]


def answer_once():
    data, addr = srv.recvfrom(512)
    reply = data[:2] + b'\x81\x80' + b'\x00\x01\x00\x01\x00\x00\x00\x00' + data[12:] + b'\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x1e\x00\x04\xc0\xa8\x0a\x53'
    srv.sendto(reply, addr)


threading.Thread(target=answer_once, daemon=True).start()
ok, detail = nw.dns_query('127.0.0.1:%d' % port)
check('a DNS question is asked and the answer counted', ok, detail)
ok, detail = nw.dns_query('127.0.0.1:%d' % port, timeout=0.3)
check('no answer is reported as a failure', not ok)

# 11 Nov 2026: the check runs only when this station has a name service (shelter-dns / kit-dns) running.
w.cfg.dns_server = '127.0.0.1:%d' % port          # nobody answers there now
CLOCK['now'] += timedelta(minutes=1)
snap = w.health()
check('shelter-dns running but silent: a problem', any(p['key'] == 'dns' for p in snap['problems']), snap['problems'])
docker.rows.pop('shelter-dns')
CLOCK['now'] += timedelta(minutes=1)
snap = w.health()
check('no name service on this station (plugged into a router): not asked, not a problem',
      not any(p['key'] == 'dns' for p in snap['problems']) and snap.get('dns', {}).get('ok') is None, (snap['problems'], snap.get('dns')))
w.cfg.dns_server = ''

print('\n--- the Wi-Fi monitor ---')


class FakeUniFi:
    def __init__(self):
        self.t = 0

    def get(self, what, body=None):
        if what == 'stat/device':
            return [{'mac': 'ap1', 'name': 'Hall AP', 'model': 'U7PRO', 'type': 'uap', 'num_sta': 14,
                     'radio_table_stats': [{'radio': 'na', 'channel': 36, 'cu_total': 78, 'num_sta': 12, 'satisfaction': 80}]},
                    {'mac': 'ap2', 'name': 'Office AP', 'model': 'U6LR', 'type': 'uap', 'num_sta': 2,
                     'radio_table_stats': [{'radio': 'ng', 'channel': 6, 'cu_total': 20, 'num_sta': 2}]}]
        if what == 'stat/stadpi':
            return [{'mac': 'm1', 'by_cat': [{'cat': 14, 'rx_bytes': 8000000 * (self.t + 1), 'tx_bytes': 0},
                                            {'cat': 6, 'rx_bytes': 1000000, 'tx_bytes': 1000000}]}]
        if what == 'stat/sta':
            self.t += 1
            return [
                {'mac': 'm1', 'hostname': 'Galaxy-A15-Smith', 'essid': 'KJ6TTN WiFi Calling Only', 'ap_mac': 'ap1', 'signal': -60,
                 'rx_bytes': 50000000 * self.t, 'tx_bytes': 1000000 * self.t, 'rx_bytes-r': 300000, 'tx_bytes-r': 20000},
                {'mac': 'm2', 'name': "Ann's iPhone", 'essid': 'KJ6TTN WiFi Calling Only', 'ap_mac': 'ap1', 'signal': -80,
                 'rx_bytes': 1000000 * self.t, 'tx_bytes': 1000000 * self.t, 'rx_bytes-r': 5000, 'tx_bytes-r': 5000},
                {'mac': 'm3', 'oui': 'Private', 'is_random_mac': True, 'essid': 'KJ6TTN Info (no internet)', 'ap_mac': 'ap2', 'signal': -55,
                 'rx_bytes': 10, 'tx_bytes': 10},
                {'mac': 'wired', 'is_wired': True}]
        return []


check('with no UniFi account set, the monitor says how to set one', w.wifi() is None
      and 'set-unifi' in json.load(open(os.path.join(cfg.reports, 'wifi-status.json')))['error'])
fake = FakeUniFi()
w.unifi_client = lambda: fake
day = CLOCK['now'].strftime('%Y-%m-%d')
for _ in range(4):
    CLOCK['now'] += timedelta(minutes=5)
    w.wifi()
raw = open(os.path.join(cfg.data, 'samples', 'wifi-%s.jsonl' % day)).read()
check('stored samples hold no names, host names or addresses',
      'Smith' not in raw and "Ann" not in raw and '"m1"' not in raw and 'Galaxy-A15' not in raw)
check('wired devices are left out', raw.count('"make"') == 12, raw.count('"make"'))
rep = w.network_report(day)
check('the report counts phones per network and by make', 'KJ6TTN WiFi Calling Only**: 2 phones' in rep and 'Samsung 1' in rep and 'Apple 1' in rep, rep[:900])
check('it shows who used the data', 'Samsung' in rep.split('## Data used, by make')[1].split('##')[0])
check('it flags updates eating the calling network', 'software and app updates' in rep, rep)
check('it flags the cap being reached', 'of its speed cap' in rep)
check('and a busy access point and an unbalanced load', 'Hall AP' in rep and 'air was 78% busy' in rep and 'carried 14 phones' in rep)
check('and weak signal', 'weak signal' in rep)
check('the report itself names no phone', 'Smith' not in rep and "Ann" not in rep)

print('\n--- reports ---')
w.daily(day)
check('the daily health and network reports are written',
      os.path.exists(os.path.join(cfg.reports, 'daily', 'health-%s.md' % day)) and os.path.exists(os.path.join(cfg.reports, 'daily', 'network-%s.md' % day)))
name = w.make_bundle()
text = open(os.path.join(cfg.reports, name)).read()
check('"Make a report now" packs the incidents with causes, fixes and log lines, and the Wi-Fi report',
      'Unable to open zim' in text and 'How to fix' in text and 'Wi-Fi report' in text and 'Services' in text, text[:600])
with open(os.path.join(cfg.reports, 'request.json'), 'w') as f:
    json.dump({'by': 'admin'}, f)
check('a request from the Manager is taken once', w.take_request() == {'by': 'admin'} and w.take_request() is None)
old = os.path.join(cfg.data, 'samples', 'wifi-2026-01-01.jsonl')
open(old, 'w').close()
w.prune(CLOCK['now'])
check('raw samples older than 30 days are removed', not os.path.exists(old))

shutil.rmtree(WORK, ignore_errors=True)
print()
print('\n--- start-up grace period and programs never started (11 Nov 2026) ---')
genv = dict(env, NETWATCH_STARTUP_GRACE_MIN='10', NETWATCH_DATA=os.path.join(WORK, 'data-grace'),
            NETWATCH_REPORTS=os.path.join(WORK, 'reports-grace'))
gd = FakeDocker()
for n in ('winlink-forms', 'captive'):
    gd.set(n)
gd.set('nginx', state='created')
gd.set('usb-handoff', state='created')
gd.set('kiwix_shelf_government', state='restarting', restarts=5, policy='always')
gd.set('kiwix_server_programming_unknown', state='created')        # an old leftover
g = nw.Netwatch(nw.Config(genv), docker=gd, opener=opener, disk=lambda p: Disk(2 * 10 ** 12, 0, 10 ** 12),
                now=lambda: CLOCK['now'])
snap = g.health()
check('one minute after start: programs still starting are not problems', snap.get('starting') and not any(
    p['key'].startswith(('down:', 'restarting:', 'page:')) for p in snap['problems']), snap['problems'])
CLOCK['now'] += timedelta(minutes=11)
snap = g.health()
keys = [p['key'] for p in snap['problems']]
check('after start-up: nginx and usb-handoff never started are problems', 'down:nginx' in keys and 'down:usb-handoff' in keys, keys)
check('after start-up: a shelf still restarting is a problem', 'restarting:kiwix_shelf_government' in keys, keys)
check('an old leftover that was never started is still not a problem', 'down:kiwix_server_programming_unknown' not in keys, keys)

# 25 Dec 2026: the drives, each against its own limits, and the highest of the day
heat = {'processor': {'c': 60.0, 'warn': None, 'limit': 105.0}, 'drive nvme0': {'c': 83.0, 'warn': 82.0, 'limit': 85.0}}
nw.sensors.read = lambda: {k: dict(v) for k, v in heat.items()}
snap = g.health()
hot = [p for p in snap['problems'] if p['key'].startswith('temp:')]
check('a drive past its own warning is a problem that names it', [p['key'] for p in hot] == ['temp:drive nvme0'] and hot[0]['what'] == 'Running hot: drive nvme0 83 C', hot)
heat['drive nvme0']['c'] = 86.0
CLOCK['now'] += timedelta(minutes=1)
hot = [p for p in g.health()['problems'] if p['key'].startswith('temp:')]
check('at its limit: said so', 'at its limit of 85 C' in hot[0]['what'], hot)
heat['drive nvme0']['c'] = 45.0
CLOCK['now'] += timedelta(minutes=1)
snap = g.health()
check('cool again: no problem, and the highest of the day is kept', not [p for p in snap['problems'] if p['key'].startswith('temp:')]
      and snap['temp_peaks']['drive nvme0'] == 86.0, snap['temp_peaks'])
CLOCK['now'] += timedelta(days=1)
check('a new day starts again', g.health()['temp_peaks']['drive nvme0'] == 45.0)

if fails:
    print('%d FAILURE(S):' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('all checks passed')
