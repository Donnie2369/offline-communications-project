#!/usr/bin/env python3
"""Tests for kj6ttn-fairlog with stand-ins: a lease file, /proc and /sys, a fake docker command, nginx's
fair.log, and a stand-in UniFi controller over https.   python3 host/fairlog/tests/test_fairlog.py"""
import http.server
import importlib.machinery
import importlib.util
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, '..', 'kj6ttn-fairlog')
W = tempfile.mkdtemp(prefix='fairlog-test-')
fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   %s' % detail))
    if not ok:
        fails.append(name)


# --- stand-ins -----------------------------------------------------------------------------------------
DATA = os.path.join(W, 'data')
os.makedirs(os.path.join(DATA, 'info'))
os.makedirs(os.path.join(DATA, 'fairlog', 'nginx'))
os.makedirs(os.path.join(DATA, 'forms', 'submissions', 'manager', 'netwatch'))
json.dump({'problems': [{'key': 'page', 'what': 'The weather page is not answering'}], 'open_incidents': [{}]},
          open(os.path.join(DATA, 'forms', 'submissions', 'manager', 'netwatch', 'status.json'), 'w'))
CONF = os.path.join(W, 'fairlog.conf')
open(CONF, 'w').write('DATA=%s\nLAN1=enp1s0\nLAN2=enp2s0\n' % DATA)
PROC = os.path.join(W, 'proc')
os.makedirs(os.path.join(PROC, 'net'))
os.makedirs(os.path.join(PROC, 'sys', 'net', 'netfilter'))
SYS = os.path.join(W, 'sys')
os.makedirs(os.path.join(SYS, 'class', 'thermal', 'thermal_zone0'))
open(os.path.join(SYS, 'class', 'thermal', 'thermal_zone0', 'temp'), 'w').write('61500\n')


def write_proc(rx_info, tx_info, cpu_busy, cpu_idle):
    open(os.path.join(PROC, 'net', 'dev'), 'w').write(
        'Inter-|   Receive\n face |bytes packets\n'
        '  enp1s0: 5000 0 0 0 0 0 0 0 9000 0 0 0 0 0 0 0\n'
        '  enp2s0: 100 0 0 0 0 0 0 0 200 0 0 0 0 0 0 0\n'
        'kit-info: %d 0 0 0 0 0 0 0 %d 0 0 0 0 0 0 0\n'
        ' kit-ops: 10 0 0 0 0 0 0 0 20 0 0 0 0 0 0 0\n' % (rx_info, tx_info))
    open(os.path.join(PROC, 'stat'), 'w').write('cpu  %d 0 0 %d 0 0 0 0 0 0\n' % (cpu_busy, cpu_idle))
    open(os.path.join(PROC, 'loadavg'), 'w').write('0.50 0.40 0.30 1/200 999\n')
    open(os.path.join(PROC, 'meminfo'), 'w').write('MemTotal: 16000000 kB\nMemAvailable: 12000000 kB\n')
    open(os.path.join(PROC, 'sys', 'net', 'netfilter', 'nf_conntrack_count'), 'w').write('321\n')


LEASES = os.path.join(W, 'leases')


def write_leases(rows):
    exp = int(time.time()) + 3600
    open(LEASES, 'w').write(''.join('%d %s %s %s *\n' % (exp if e else 1000, m, ip, nm) for m, ip, nm, e in rows))


BIN = os.path.join(W, 'bin')
os.makedirs(BIN)
open(os.path.join(BIN, 'docker'), 'w').write('''#!/bin/bash
case "$1" in
  ps) printf 'nginx\\trunning\\tUp 2 hours\\nforms\\trunning\\tUp 2 hours (unhealthy)\\ncaptive\\texited\\tExited (1)\\n';;
  inspect) printf '/nginx\\t0\\n/forms\\t%s\\n/captive\\t0\\n' "$(cat ''' + W + '''/restarts 2>/dev/null || echo 0)";;
  exec) echo reopened >> ''' + W + '''/reopen.log;;
esac
''')
os.chmod(os.path.join(BIN, 'docker'), 0o755)
open(os.path.join(BIN, 'ping'), 'w').write('#!/bin/bash\necho "3 packets transmitted, 3 received, 0% packet loss"\n'
                                           'echo "rtt min/avg/max/mdev = 30.1/42.5/60.0/5.0 ms"\n')
os.chmod(os.path.join(BIN, 'ping'), 0o755)

FAIR = os.path.join(DATA, 'fairlog', 'nginx', 'fair.log')


def fair_line(ip, srv, uri, status, size, rt, ua, t=None):
    return 'FAIRLOG\t%.3f\t%s\t%s\tkj6ttn.com\tGET\t%s\t%d\t%d\t%.3f\t-\t%s\n' % (
        t or time.time(), ip, srv, uri, status, size, rt, ua)


# --- stand-in UniFi controller (classic API) over https -----------------------------------------------
CERT = os.path.join(W, 'c.pem')
subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', CERT, '-out', CERT,
                '-days', '1', '-subj', '/CN=unifi'], capture_output=True, check=True)


class U(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, cookie=False):
        b = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        if cookie:
            self.send_header('Set-Cookie', 'unifises=abc; Path=/')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(n) or b'{}')
        if self.path == '/api/login' and body.get('username') == 'view' and body.get('password') == 'pw':
            return self._send(200, {'meta': {'rc': 'ok'}}, cookie=True)
        return self._send(400, {'meta': {'rc': 'error'}})

    def do_GET(self):
        if 'unifises=abc' not in (self.headers.get('Cookie') or ''):
            return self._send(401, {'meta': {'rc': 'error', 'msg': 'api.err.LoginRequired'}})
        if self.path == '/api/s/default/stat/device':
            return self._send(200, {'data': [{'name': 'U7 Outdoor', 'state': 1, 'radio_table_stats': [
                {'radio': 'ng', 'channel': 6, 'num_sta': 7, 'cu_total': 35, 'satisfaction': 92, 'tx_retries': 4},
                {'radio': 'na', 'channel': 44, 'num_sta': 12, 'cu_total': 18, 'satisfaction': 97}]}]})
        if self.path == '/api/s/default/stat/sta':
            return self._send(200, {'data': [
                {'essid': 'KJ6TTN GoBox Info (no internet)', 'signal': -60, 'mac': 'aa:bb:cc:00:00:01'},
                {'essid': 'KJ6TTN GoBox Info (no internet)', 'signal': -75, 'mac': 'aa:bb:cc:00:00:02'},
                {'essid': 'KJ6TTN GoBox Ops', 'signal': -50, 'mac': 'aa:bb:cc:00:00:03'},
                {'is_wired': True, 'mac': 'aa:bb:cc:00:00:04'}]})
        return self._send(404, {})


srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), U)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(CERT)
srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
UNIFI_CONF = os.path.join(W, 'unifi.json')

# --- load the program with the stand-ins --------------------------------------------------------------
os.environ.update(FAIRLOG_CONF=CONF, FAIRLOG_UNIFI_CONF=UNIFI_CONF, FAIRLOG_LEASES=LEASES, FAIRLOG_PROC=PROC,
                  FAIRLOG_SYS=SYS, FAIRLOG_DOCKER=os.path.join(BIN, 'docker'), PATH=BIN + ':' + os.environ['PATH'])
loader = importlib.machinery.SourceFileLoader('fairlog', SCRIPT)
spec = importlib.util.spec_from_loader('fairlog', loader)
F = importlib.util.module_from_spec(spec)
loader.exec_module(F)
cfg = F.read_conf()
P = F.paths(cfg)

print('--- not recording ---')
open(FAIR, 'w').write(fair_line('192.168.212.40', 'hamradiocomms.org', '/', 200, 900, 0.01, 'ios'))
check('tick does nothing while off', F.tick(cfg) == 0 and not os.path.exists(os.path.join(P['base'], 'state.json')))
check('nginx lines are emptied while off', os.path.getsize(FAIR) == 0)

print('--- start ---')
F.start(cfg, '23:58')
on = json.load(open(P['on']))
check('start writes ON with an end time', on['until'].endswith('23:58'), on)
check('the key exists, root-only', oct(os.stat(P['key']).st_mode & 0o777) == '0o600')

write_proc(1000, 2000, 1000, 9000)
write_leases([('aa:00:00:00:00:01', '192.168.212.40', 'iPhone', 1), ('aa:00:00:00:00:02', '192.168.212.41',
              'Galaxy-S23', 1), ('aa:00:00:00:00:03', '192.168.216.30', 'DESKTOP-ABC', 1),
              ('aa:00:00:00:00:04', '192.168.210.60', 'HF-Laptop', 1), ('aa:00:00:00:00:05', '192.168.212.99',
              'old', 0), ('aa:00:00:00:00:06', '192.168.223.50', 'U7', 1)])
F.tick(cfg)                      # first minute: rotates the nginx file (new day), sets baselines
time.sleep(0.05)
with open(FAIR, 'a') as f:
    f.write(fair_line('192.168.212.40', '_', '/hotspot-detect.html', 200, 1800, 0.004, 'apple-check'))
    f.write(fair_line('192.168.212.40', 'hamradiocomms.org', '/captive/welcome', 200, 3000, 0.01, 'ios'))
    f.write(fair_line('192.168.212.40', 'hamradiocomms.org', '/captive/release', 200, 900, 0.01, 'ios'))
    f.write(fair_line('192.168.212.41', '_', '/generate_204', 204, 0, 0.002, 'android'))
    f.write(fair_line('192.168.212.40', 'hamradiocomms.org', '/', 200, 20000, 0.120, 'ios'))
    f.write(fair_line('192.168.212.41', 'hamradiocomms.org', '/resources/medical/content/x', 200, 50000, 0.300,
                      'android'))
    f.write(fair_line('192.168.216.30', 'hamradiocomms.org', '/forms/send', 502, 150, 2.0, 'windows'))
    f.write(fair_line('192.168.210.60', 'hamradiocomms.org', '/forms/login', 200, 4000, 0.05, 'windows'))
    f.write('FAIRLOG\tpartial line with no end')
write_proc(4000, 9000, 1600, 9400)
open(os.path.join(W, 'restarts'), 'w').write('1')
json.dump({'url': 'https://127.0.0.1:%d' % srv.server_address[1], 'user': 'view', 'password': 'pw'},
          open(UNIFI_CONF, 'w'))
F.tick(cfg)

day = time.strftime('%Y-%m-%d')
recs = [json.loads(l) for l in open(os.path.join(P['base'], day + '.jsonl'))]
r = recs[-1]
print('--- one minute ---')
check('devices per network from active leases',
      r['devices'] == {'devices': 1, 'ops': 1, 'info': 2, 'calling': 1}, r.get('devices'))
check('device kinds counted, names not kept',
      r['device_kinds'].get('apple') == 1 and r['device_kinds'].get('android') == 1
      and 'iPhone' not in json.dumps(recs), r.get('device_kinds'))
check('new devices only counted once', recs[0]['devices_seen_today'] == 5 and r['devices_new'] == {}, (
    recs[0].get('devices_seen_today'), r.get('devices_new')))
v = r['visits']
check('page requests (pop-up checks apart)', v['requests'] == 6 and v['popup']['asked'] == 2, v)
check('pop-up shown (welcome page + big check answer) and tapped',
      v['popup']['shown'] == 2 and v['popup']['tapped'] == 1, v['popup'])
check('areas', v['by_area'] == {'popup': 2, 'site': 1, 'library': 1, 'forms': 2}, v['by_area'])
check('server errors counted', v['status']['5xx'] == 1, v['status'])
check('response times (errors left out)', v['rt_median_ms'] == 120 and v['rt_p95_ms'] >= 250, v)
check('different visitors (scrambled, not written)', v['visitors'] == 4 and 'visitor_ids' not in v, v)
check('the partial line waits for the next minute', open(FAIR).read().endswith('no end'))
check('bytes per network from the interfaces', r['bytes']['info'] == {'in': 3000, 'out': 7000}, r.get('bytes'))
check('processor %', r['system']['cpu_pct'] == 60.0, r['system'])
check('temperature, memory, connections', r['system']['temp_max_c'] == 61.5 and
      r['system']['mem_avail_mb'] == 11718 and r['system']['conntrack'] == 321, r['system'])
check('internet up and delay', r['internet'] == {'up': True, 'loss_pct': 0, 'ms': 42.5}, r['internet'])
w = r['wifi']
check('access point radios read (classic API)', w['state'] == 'ok' and len(w['radios']) == 2 and
      w['radios'][0]['band'] == '2.4' and w['radios'][0]['busy_pct'] == 35, w)
check('clients per Wi-Fi name, wired left out', w['clients_by_wifi'] == {
    'KJ6TTN GoBox Info (no internet)': 2, 'KJ6TTN GoBox Ops': 1} and w['signal_worst_dbm'] == -75, w)
check('no device addresses in the record', 'aa:bb:cc' not in json.dumps(recs) and
      '192.168.212.40' not in json.dumps(recs))
check('containers: stopped, unhealthy, restarted', r['containers'] == {
    'not_running': ['captive'], 'unhealthy': ['forms'], 'restarted': ['forms']}, r.get('containers'))
check('netwatch problems carried', r['netwatch']['open_incidents'] == 1, r.get('netwatch'))
latest = json.load(open(os.path.join(P['pub'], 'latest.json')))
check('summary for the laptop', latest['recording'] and latest['today']['popup_tapped'] == 1 and
      latest['today']['devices_peak'] == 5, latest.get('today'))
check('summary readable by nginx (644)', oct(os.stat(os.path.join(P['pub'], 'latest.json')).st_mode & 0o777)
      == '0o644')
check('the nginx file was started again on the first minute', os.path.exists(os.path.join(W, 'reopen.log')))

print('--- wrong controller password ---')
json.dump({'url': 'https://127.0.0.1:%d' % srv.server_address[1], 'user': 'view', 'password': 'bad'},
          open(UNIFI_CONF, 'w'))
F.tick(cfg)
r = [json.loads(l) for l in open(os.path.join(P['base'], day + '.jsonl'))][-1]
check('a controller failure is reported, the minute still written', r['wifi']['state'].startswith('error'),
      r['wifi'])

print('--- note, report, stop ---')
F.note(cfg, ['12.8', 'V', '3.1', 'A'])
check('note stored', 'V 3.1 A' in open(P['notes']).read())
check('report written', F.report(cfg, day) == 0 and os.path.exists(os.path.join(P['pub'], 'report.html')))
rep = open(os.path.join(P['base'], 'report-%s.html' % day)).read()
check('report has charts, tables and the note', rep.count('<svg') >= 8 and 'Page requests by area' in rep
      and '12.8 V 3.1 A' in rep and 'Access point: clients per radio' in rep)
check('report has no addresses', '192.168.212.40' not in rep and 'aa:bb' not in rep)
F.stop(cfg)
check('stop deletes ON, the key and the nginx lines', not os.path.exists(P['on']) and not os.path.exists(P['key'])
      and os.path.getsize(FAIR) == 0)
check('stop forgets the scrambled IDs', json.load(open(P['state']))['seen'] == {})
check('summary says stopped', json.load(open(os.path.join(P['pub'], 'latest.json')))['recording'] is False)

print('--- ends by itself ---')
F.start(cfg)
json.dump({'started': 'x', 'until': '2000-01-01 00:00'}, open(P['on'], 'w'))
F.tick(cfg)
check('past the end time it stops itself', not os.path.exists(P['on']))

print('--- from the Manager card (2026-10-27) ---')
MGR = P['mgr']
json.dump({'url': 'https://127.0.0.1:%d' % srv.server_address[1], 'user': 'view', 'password': 'pw'},
          open(UNIFI_CONF, 'w'))


def ask(**req):
    os.makedirs(MGR, exist_ok=True)
    json.dump(req, open(os.path.join(MGR, 'request.json'), 'w'))
    F.tick(cfg)
    return [json.loads(l) for l in open(os.path.join(MGR, 'history.jsonl'))][-1]


def mstatus():
    return json.load(open(os.path.join(MGR, 'status.json')))


later = (F.now() + F.timedelta(hours=2)).strftime('%H:%M')
h = ask(action='start', until=later, by='opuser; rm -rf /')
check('start from the Manager', h['result'] == 'started' and os.path.exists(P['on']), h)
check('who started it is kept (cleaned)', json.load(open(P['on'])).get('by') == 'opuser rm -rf', json.load(open(P['on'])))
check('the request is used once', not os.path.exists(os.path.join(MGR, 'request.json')))
F.tick(cfg)
st = mstatus()
check('status for the card: recording, last minute', st['recording'] and st['until'].endswith(later)
      and st['last']['devices'] == 5, st)
check('status readable by the Manager (644)', oct(os.stat(os.path.join(MGR, 'status.json')).st_mode & 0o777) == '0o644')
check('note from the Manager', ask(action='note', text='Generator on, 13.1 V', by='op1')['result'] == 'noted'
      and '"by":"op1"' in open(P['notes']).read())
check('start again is refused', ask(action='start', by='x')['result'] == 'already recording')
check('unknown request refused', ask(action='delete-everything')['result'] == 'not understood')
h = ask(action='stop', by='opuser')
st = mstatus()
check('stop from the Manager makes the report', h['result'] == 'stopped' and not st['recording']
      and len(st['reports']) == 1 and 'by opuser' in (st['stop_reason'] or ''), st)
rpt = open(os.path.join(MGR, 'reports', st['reports'][0]['name'])).read()
check('the report covers this recording, with the note and who', 'Event report,' in rpt and 'Generator on' in rpt
      and '(op1)' in rpt and 'Started by opuser rm -rf' in rpt, rpt[:300])
for hh in ('06', '07', '08'):                     # three more recordings: only the newest 2 are kept
    F.start(cfg, later, 'op1')
    on = json.load(open(P['on']))
    # 7 Nov 2026: yesterday's date, so the start is never in the future (failed before 06:00 UTC)
    on['started'] = (F.now() - __import__('datetime').timedelta(days=1)).strftime('%Y-%m-%d ') + hh + ':00'
    json.dump(on, open(P['on'], 'w'))
    F.tick(cfg)
    F.stop(cfg)
names = [x['name'] for x in F.list_reports(P)]
check('only the newest 2 reports are kept', len(names) == 2 and names[0] > names[1], names)
check('bad end time refused, not started', ask(action='start', until='99:99')['result'] == 'end time not understood'
      and not os.path.exists(P['on']))
check('end time more than 3 days ahead refused', F.parse_until('2099-01-01 10:00') is None
      and F.parse_until(later) is not None)
check('stop when not recording', ask(action='stop')['result'] == 'was not recording')

print('--- a station without a lease file (the QTH) ---')
os.remove(LEASES)
os.remove(UNIFI_CONF)
os.makedirs(os.path.join(DATA, 'netwatch'), exist_ok=True)
json.dump({'user': 'view', 'password': 'pw'}, open(os.path.join(DATA, 'netwatch', 'unifi.json'), 'w'))
cfg['UNIFI_URL'] = 'https://127.0.0.1:%d' % srv.server_address[1]
cfg['NETS'] = 'info:192.168.212.0/22,calling:192.168.216.0/22,ops:192.168.208.0/24,bad name:x'
F.CFG.update(cfg)
F.apply_nets(cfg)
check('networks from the settings', F.net_of('192.168.208.5') == 'ops' and F.net_of('192.168.223.9') == 'other'
      and len(F.NETS) == 3, F.NETS)
F.start(cfg, later)
F.tick(cfg)
r = [json.loads(l) for l in open(os.path.join(P['base'], day + '.jsonl'))][-1]
check("netwatch's view-only account used", r['wifi']['state'] == 'ok', r['wifi'])
check('devices per Wi-Fi name from the controller', r['devices'] == {
    'KJ6TTN GoBox Info (no internet)': 2, 'KJ6TTN GoBox Ops': 1} and r['devices_seen_today'] == 3, r)
check('no client addresses kept', 'aa:bb:cc' not in open(os.path.join(P['base'], day + '.jsonl')).read())
F.stop(cfg)
rpt = open(os.path.join(MGR, 'reports', F.list_reports(P)[0]['name'])).read()
check('report draws the Wi-Fi names', 'KJ6TTN GoBox Ops' in rpt)

print('--- links in the shared folders are never followed (security read 8 Nov 2026, H4) ---')
VICTIM = os.path.join(W, 'victim.txt')
open(VICTIM, 'w').write('keep me\n')
os.remove(FAIR)
os.symlink(VICTIM, FAIR)
F.tick(cfg)                                       # not recording: it would empty fair.log
check('a link at fair.log: its target is not emptied', open(VICTIM).read() == 'keep me\n')
F.start(cfg, later)
F.tick(cfg)
check('... nor read while recording', open(VICTIM).read() == 'keep me\n')
F.stop(cfg)
check('... nor emptied at stop', open(VICTIM).read() == 'keep me\n')
os.remove(FAIR)
NG = os.path.join(P['base'], 'nginx')
os.rename(NG, NG + '.real')
OUT = os.path.join(W, 'outside')
os.makedirs(OUT)
open(os.path.join(OUT, 'fair.log'), 'w').write('outside\n')
os.symlink(OUT, NG)
F.tick(cfg)
check('a linked nginx folder: nothing in it is emptied', open(os.path.join(OUT, 'fair.log')).read() == 'outside\n')
os.remove(NG)
os.rename(NG + '.real', NG)
open(FAIR, 'w').close()
os.symlink(VICTIM, os.path.join(MGR, 'status.json.tmp'))
F.tick(cfg)
check('a link at status.json.tmp: its target untouched, status written',
      open(VICTIM).read() == 'keep me\n' and not os.path.islink(os.path.join(MGR, 'status.json'))
      and 'recording' in mstatus())
os.remove(os.path.join(MGR, 'status.json'))
os.symlink(VICTIM, os.path.join(MGR, 'status.json'))
F.tick(cfg)
check('a link at status.json: replaced, its target untouched', open(VICTIM).read() == 'keep me\n'
      and not os.path.islink(os.path.join(MGR, 'status.json')))
open(os.path.join(W, 'start.json'), 'w').write('{"action": "start"}')
os.symlink(os.path.join(W, 'start.json'), os.path.join(MGR, 'request.json'))
F.tick(cfg)
check('a linked request is not carried out (and removed)', not os.path.exists(P['on'])
      and not os.path.lexists(os.path.join(MGR, 'request.json')) and os.path.exists(os.path.join(W, 'start.json')))
os.remove(os.path.join(MGR, 'history.jsonl'))
os.symlink(VICTIM, os.path.join(MGR, 'history.jsonl'))
json.dump({'action': 'note', 'text': 'x'}, open(os.path.join(MGR, 'request.json'), 'w'))
try:
    F.tick(cfg)
    ran = True
except OSError:
    ran = False
check('a link at history.jsonl: nothing appended to its target', ran and open(VICTIM).read() == 'keep me\n')
os.remove(os.path.join(MGR, 'history.jsonl'))
EV = MGR
os.rename(EV, EV + '.real')
OUT2 = os.path.join(W, 'outside2')
os.makedirs(OUT2)
os.symlink(OUT2, EV)
F.tick(cfg)
F.start(cfg, later)
F.tick(cfg)
F.stop(cfg)
check('a linked eventlog folder: nothing written there (status, history or report)', os.listdir(OUT2) == [],
      os.listdir(OUT2))
os.remove(EV)
os.rename(EV + '.real', EV)
F.start(cfg, later)
F.tick(cfg)
st_name = 'event-%s.html' % __import__('datetime').datetime.strptime(json.load(open(P['on']))['started'],
                                                                     '%Y-%m-%d %H:%M').strftime('%Y%m%d-%H%M')
os.symlink(VICTIM, os.path.join(MGR, 'reports', st_name + '.tmp'))
F.stop(cfg)
check('a link at the report .tmp: its target untouched, the report written', open(VICTIM).read() == 'keep me\n'
      and os.path.isfile(os.path.join(MGR, 'reports', st_name))
      and not os.path.islink(os.path.join(MGR, 'reports', st_name)))
check('the report is readable by the Manager (644)',
      oct(os.stat(os.path.join(MGR, 'reports', st_name)).st_mode & 0o777) == '0o644')

print('--- the systemd unit is boxed in like the time watch ---')
unit = open(os.path.join(HERE, '..', 'systemd', 'kj6ttn-fairlog.service')).read()
for line in ('ProtectSystem=strict', 'ProtectHome=read-only', 'NoNewPrivileges=yes', 'PrivateTmp=yes'):
    check('unit: %s' % line, ('\n%s\n' % line) in unit)
rw = [l for l in unit.splitlines() if l.startswith('ReadWritePaths=')]
check('unit: it can write only its own folders', len(rw) == 1 and sorted(rw[0].split('=', 1)[1].split()) == sorted([
    '-@DATA@/fairlog', '-@DATA@/info/.fairlog', '-@DATA@/forms/submissions/manager/eventlog']), rw)
setup_sh = open(os.path.join(HERE, '..', '..', '..', 'setup', 'setup.sh')).read()
at = setup_sh.find('host/fairlog/systemd/*; do')
check('setup fills in the data folder in the unit', at > 0 and 's#@DATA@#$data#g' in setup_sh[at:at + 300])

srv.shutdown()
shutil.rmtree(W)
print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED: %s' % (len(fails), ', '.join(fails))))
sys.exit(1 if fails else 0)
