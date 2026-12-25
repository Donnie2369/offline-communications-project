#!/usr/bin/env python3
"""Wi-Fi monitor readers for each access point type, against stand-in controllers (2026-10-22).

    python3 netwatch/tests/test_ap_readers.py
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
import ap_readers  # noqa: E402
import netwatch  # noqa: E402

fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   %s' % (detail,)))
    if not ok:
        fails.append(name)


STA = [{'mac': 'aa:01', 'essid': 'KJ6TTN GoBox Info (no internet)', 'ap_mac': 'ap1', 'signal': -61}]
DEV = [{'mac': 'ap1', 'name': 'U7 Pro Outdoor', 'type': 'uap', 'num_sta': 1,
        'radio_table_stats': [{'radio': 'na', 'channel': 44, 'cu_total': 12, 'num_sta': 1}]}]


def serve(handler):
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'http://127.0.0.1:%d' % srv.server_address[1]


class Base(http.server.BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def send_json(self, code, obj, headers=()):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        for k, v in headers:
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return json.loads(self.rfile.read(n) or b'{}')


class UniFiOS(Base):
    def do_POST(self):
        Base.seen.append(('os', self.path))
        if self.path == '/api/auth/login':
            b = self.body()
            if b.get('password') != 'pw':
                return self.send_json(401, {})
            return self.send_json(200, {}, [('Set-Cookie', 'TOKEN=abc; Path=/'), ('X-CSRF-Token', 'csrf1')])
        if self.path.startswith('/proxy/network/api/s/default/stat/stadpi'):
            return self.send_json(200, {'data': []})
        self.send_json(404, {})

    def do_GET(self):
        Base.seen.append(('os', self.path))
        if 'TOKEN=abc' not in (self.headers.get('Cookie') or ''):
            return self.send_json(401, {})
        if self.path == '/proxy/network/api/s/default/stat/sta':
            return self.send_json(200, {'data': STA})
        if self.path == '/proxy/network/api/s/default/stat/device':
            return self.send_json(200, {'data': DEV})
        self.send_json(404, {})


class Classic(Base):
    def do_POST(self):
        Base.seen.append(('classic', self.path))
        if self.path == '/api/auth/login':
            return self.send_json(404, {})          # the classic controller has no UniFi OS log-in
        if self.path == '/api/login':
            return self.send_json(200, {'meta': {'rc': 'ok'}}, [('Set-Cookie', 'unifises=xyz; Path=/')])
        if self.path == '/api/s/default/stat/stadpi':
            return self.send_json(200, {'data': []})
        self.send_json(404, {})

    def do_GET(self):
        Base.seen.append(('classic', self.path))
        if 'unifises=xyz' not in (self.headers.get('Cookie') or ''):
            return self.send_json(401, {})
        if self.path == '/api/s/default/stat/sta':
            return self.send_json(200, {'data': STA * 2})
        if self.path == '/api/s/default/stat/device':
            return self.send_json(200, {'data': DEV})
        self.send_json(404, {})


class Omada(Base):
    def do_GET(self):
        if self.path == '/api/info':
            return self.send_json(200, {'errorCode': 0, 'result': {'omadacId': 'cid1', 'controllerVer': '5.15'}})
        if self.headers.get('Csrf-Token') != 'tok':
            return self.send_json(200, {'errorCode': -1200, 'msg': 'not logged in'})
        if self.path.startswith('/cid1/api/v2/sites?'):
            return self.send_json(200, {'errorCode': 0, 'result': {'data': [{'id': 's1', 'name': 'Default'}]}})
        if self.path.startswith('/cid1/api/v2/sites/s1/clients?'):
            return self.send_json(200, {'errorCode': 0, 'result': {'data': [
                {'mac': 'BB-01', 'ssid': 'Shelter Info', 'apMac': 'AP-1', 'rssi': -58, 'wireless': True,
                 'trafficDown': 1000, 'trafficUp': 50, 'name': 'Pixel-7'},
                {'mac': 'BB-02', 'wireless': False, 'name': 'printer'}]}})
        if self.path == '/cid1/api/v2/sites/s1/devices':
            return self.send_json(200, {'errorCode': 0, 'result': [{'type': 'ap', 'mac': 'AP-1', 'name': 'EAP650',
                                                                    'model': 'EAP650', 'clientNum': 1, 'status': 14}]})
        self.send_json(404, {})

    def do_POST(self):
        if self.path == '/cid1/api/v2/login':
            b = self.body()
            if b.get('password') != 'pw':
                return self.send_json(200, {'errorCode': -30109, 'msg': 'Invalid username or password'})
            return self.send_json(200, {'errorCode': 0, 'result': {'token': 'tok'}})
        self.send_json(404, {})


print('--- UniFi OS (the QTH\'s gateway) ---')
srv, url = serve(UniFiOS)
r = ap_readers.UniFiReader(url, 'default', 'netwatch', 'pw', 5)
clients, devices, dpi, note = r.fetch()
check('reads clients and access points', clients == STA and devices == DEV, (clients, devices))
check('found the UniFi OS way by itself', r.flavour == 'UniFi OS' and r.prefix == '/proxy/network')
try:
    ap_readers.UniFiReader(url, 'default', 'netwatch', 'wrong', 5).login()
    check('a wrong password is a clear message', False)
except ap_readers.ReaderError as e:
    check('a wrong password is a clear message', 'refused the view-only account' in str(e), e)
srv.shutdown()

print('--- classic UniFi Network Application (the gobox\'s controller) ---')
srv, url = serve(Classic)
r = ap_readers.UniFiReader(url, 'default', 'netwatch', 'pw', 5)
clients, devices, dpi, note = r.fetch()
check('reads clients and access points', len(clients) == 2 and devices == DEV)
check('fell back to the classic log-in', r.flavour == 'UniFi Network Application' and r.prefix == '')
srv.shutdown()
r = ap_readers.UniFiReader('http://127.0.0.1:1', 'default', 'u', 'p', 2)
try:
    r.login()
    check('controller off: a clear message', False)
except ap_readers.ReaderError as e:
    check('controller off: a clear message', 'not answering' in str(e), e)

print('--- Omada (stand-in; not yet tried on hardware) ---')
srv, url = serve(Omada)
r = ap_readers.OmadaReader(url, 'Default', 'viewer', 'pw', 5)
clients, devices, dpi, note = r.fetch()
check('clients in the shared shape', clients[0]['essid'] == 'Shelter Info' and clients[0]['signal'] == -58
      and clients[0]['rx_bytes'] == 1000 and clients[1]['is_wired'] is True, clients)
check('access points in the shared shape', devices == [{'type': 'uap', 'mac': 'AP-1', 'name': 'EAP650', 'model': 'EAP650',
                                                        'num_sta': 1, 'state': 1, 'radio_table_stats': []}], devices)
check('says what it cannot read yet', 'not read yet' in note)
try:
    ap_readers.OmadaReader(url, 'Default', 'viewer', 'bad', 5).fetch()
    check('a wrong password is a clear message', False)
except ap_readers.ReaderError as e:
    check('a wrong password is a clear message', 'Invalid username or password' in str(e), e)
srv.shutdown()

print('--- other / basic: the kit\'s own address list ---')
leases = os.path.join(tempfile.mkdtemp(), 'kj6ttn-kit.leases')
now = time.time()
open(leases, 'w').write('%d 11:22:33:44:55:01 192.168.212.40 iPhone *\n%d 11:22:33:44:55:02 192.168.216.25 * *\n'
                        '%d 11:22:33:44:55:03 192.168.223.50 U7-Pro *\n%d 11:22:33:44:55:04 192.168.212.41 old *\n'
                        % (now + 3600, now + 3600, now + 3600, now - 60))
r = ap_readers.LeasesReader(leases, ap_readers.KIT_NETWORKS, 'basic', clock=lambda: now)
clients, devices, dpi, note = r.fetch()
check('one entry per live address, by network', sorted(c['essid'] for c in clients) == ['calling', 'devices', 'info'], clients)
check('expired addresses left out', not any(c['mac'].endswith(':04') for c in clients))
check('the access point line counts the public and ops devices', devices[0]['num_sta'] == 2 and 'basic' in devices[0]['name'])
check('says per-radio figures need a controller', 'need a supported controller' in note)

print('--- choosing the reader ---')


class Cfg:
    unifi_url, unifi_site, timeout, leases_path, kit_networks = 'https://192.168.223.1:8443', 'default', 5, leases, ''


check('unifi + account: the UniFi reader', isinstance(ap_readers.make_reader('unifi', Cfg, {'user': 'u'})[0], ap_readers.UniFiReader))
check('unifi, no account: says how to set one', 'set-unifi' in ap_readers.make_reader('unifi', Cfg, {})[1])
check('omada: the Omada reader', isinstance(ap_readers.make_reader('omada', Cfg, {'user': 'u'})[0], ap_readers.OmadaReader))
check('basic: leases, no account needed', isinstance(ap_readers.make_reader('basic', Cfg, {})[0], ap_readers.LeasesReader))
check('none: no monitor, said plainly', ap_readers.make_reader('none', Cfg, {})[0] is None)
check('unknown type: said plainly', 'unknown' in ap_readers.make_reader('cisco', Cfg, {})[1])

print('--- netwatch uses it (a basic kit) ---')
d = tempfile.mkdtemp()
cfg = netwatch.Config({'NETWATCH_DATA': os.path.join(d, 'data'), 'NETWATCH_REPORTS': os.path.join(d, 'rep'),
                       'NETWATCH_AP_TYPE': 'basic', 'NETWATCH_LEASES': leases, 'NETWATCH_UNIFI_URL': ''})
os.makedirs(cfg.data)
os.makedirs(cfg.reports)
w = netwatch.Netwatch(cfg)
w.now = lambda: netwatch.utc_now()
sample = w.wifi()
status = json.load(open(os.path.join(cfg.reports, 'wifi-status.json')))
check('a basic kit gets a Wi-Fi sample from its leases', sample and len(sample['clients']) == 3 and status['ok'], status)
check('the card is told why there are no radio figures', 'need a supported controller' in status.get('note', ''))
raw = json.dumps(sample)
check('no addresses or names kept', '11:22:33' not in raw and 'iPhone' not in raw)

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED' % len(fails)))
sys.exit(1 if fails else 0)
