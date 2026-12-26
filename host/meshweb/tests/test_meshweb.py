#!/usr/bin/env python3
"""meshweb tests: the generated files, and the REAL nginx with the patched nginx.conf, asked from a mesh
address and from an ops address.

    python3 host/meshweb/tests/test_meshweb.py

The nginx part needs nginx, openssl, curl, and root (it adds two addresses to lo and names to /etc/hosts,
and removes them at the end); without them it is skipped and says so.
"""
import http.server
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
spec = importlib.util.spec_from_file_location('mw', os.path.join(HERE, '..', 'meshweb.py'))
mw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mw)
fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   %s' % (detail,)))
    if not ok:
        fails.append(name)


print('--- finding the adapter (from last night\'s gobox output) ---')
addrs = [
    {'ifname': 'enp1s0', 'address': '78:55:36:0d:6e:19', 'flags': ['UP', 'LOWER_UP'],
     'addr_info': [{'family': 'inet', 'local': '192.168.209.28', 'prefixlen': 24}]},
    {'ifname': 'enx6c6e072d4260', 'address': '6c:6e:07:2d:42:60', 'flags': ['BROADCAST', 'UP', 'LOWER_UP'],
     'addr_info': [{'family': 'inet', 'local': '10.96.137.42', 'prefixlen': 27},
                   {'family': 'inet6', 'local': 'fe80::6e6e:7ff:fe2d:4260', 'prefixlen': 64}]},
]
routes = [
    {'dst': 'default', 'gateway': '192.168.209.1', 'dev': 'enp1s0', 'metric': 100},
    {'dst': 'default', 'gateway': '10.96.137.33', 'dev': 'enx6c6e072d4260', 'metric': 1024},
    {'dst': '10.0.0.0/8', 'gateway': '10.96.137.33', 'dev': 'enx6c6e072d4260', 'metric': 1024},
]
r = mw.find('6C-6E-07-2D-42-60', addrs, routes)
check('found by hardware address (any spelling)', r and r['if'] == 'enx6c6e072d4260', r)
check('its address and the node', r['addr'] == '10.96.137.42/27' and r['gw'] == '10.96.137.33', r)
check('notices the default route through the node (the problem last night)', r['default_via_adapter'] is True)
check('not plugged in: None', mw.find('00:11:22:33:44:55', addrs, routes) is None)

print('--- netplan file ---')
y = mw.netplan('6c:6e:07:2d:42:60', '10.96.137.42/27', '10.96.137.33')
check('matched by hardware address, fixed address', 'macaddress: "6c:6e:07:2d:42:60"' in y
      and 'addresses: [10.96.137.42/32]' in y and 'dhcp4: false' in y, y)
check('only mesh routes, no default, no name service', 'to: 10.0.0.0/8' in y and 'to: 44.32.112.0/20' in y
      and 'default' not in y and 'nameservers' not in y and 'to: 0.0.0.0/0' not in y, y)
check('every route is in the adapter\'s own table (the station\'s routes stay as they are)', y.count('- to: ') == 3 and y.count('table: 142') == 5, y)
check('no IPv6 on it', 'accept-ra: false' in y and 'link-local: []' in y and 'dhcp6: false' in y)
for bad in [('192.168.209.5/24', '192.168.209.1'), ('10.96.137.42/27', '10.96.138.1'),
            ('10.96.137.42/16', '10.96.0.1')]:
    try:
        mw.netplan('6c:6e:07:2d:42:60', *bad)
        check('refuses %s via %s' % bad, False)
    except ValueError:
        check('refuses %s via %s' % bad, True)

print('--- firewall script ---')
fw = mw.firewall('enx6c6e072d4260')
IFN = 'enx6c6e072d4260'
check('ping and established only to the server', '-p icmp --icmp-type echo-request' in fw
      and '-A KJ6TTN-MESH-IN -i %s -j DROP' % IFN in fw)
check('only port 80 passes to the website, from mesh addresses (no 443)', '-s 10.0.0.0/8,44.32.112.0/20 -p tcp '
      '-m conntrack --ctstate DNAT --ctorigdstport 80 -j RETURN' in fw and '443' not in fw)
check('nothing new goes out into the mesh, from containers or the server itself',
      '-A KJ6TTN-MESH-FWD -o %s -j DROP' % IFN in fw and '-A KJ6TTN-MESH-OUT -o %s -j DROP' % IFN in fw)
check('loaded in one go; if that fails the adapter is shut', 'iptables-restore -w --noflush' in fw and '|| shut' in fw)
check('IPv6 refused on it', 'ip6tables -w -I $1 1 $2 $IF -j DROP' in fw)
check('starts before the network', 'Before=network-pre.target' in mw.UNIT and 'DefaultDependencies=no' in mw.UNIT
      and 'docker.service' not in mw.UNIT.split('[Service]')[0].replace('neither', ''))
r = subprocess.run(['sh', '-n'], input=fw, text=True, capture_output=True)
check('script is valid shell', r.returncode == 0, r.stderr)
if os.geteuid() == 0 and shutil.which('unshare'):
    fwp = os.path.join(tempfile.mkdtemp(), 'fw.sh')
    open(fwp, 'w').write(fw)
    r = subprocess.run(['unshare', '-n', 'sh', '-c', 'sh %s && sh %s && iptables -S && ip6tables -S' % (fwp, fwp)],
                       capture_output=True, text=True)
    out = r.stdout
    check('runs (twice) in a throwaway network: chains in, jumps once each', r.returncode == 0
          and out.count('-A INPUT -j KJ6TTN-MESH-IN') == 1 and out.count('-A FORWARD -j KJ6TTN-MESH-FWD') == 1
          and out.count('-A OUTPUT -j KJ6TTN-MESH-OUT') == 1 and out.count('-A DOCKER-USER -j KJ6TTN-MESH-FWD') == 1,
          r.stderr + out[-800:])
    bad = fw.replace('--connlimit-above 16', '--connlimit-above-nonsense 16')
    open(fwp, 'w').write(bad)
    r = subprocess.run(['unshare', '-n', 'sh', '-c', 'sh %s; iptables -S' % fwp], capture_output=True, text=True)
    check('a rule that cannot load: the adapter is shut, not left open', '-A INPUT -i %s -j DROP' % IFN in r.stdout
          and '-A FORWARD -i %s -j DROP' % IFN in r.stdout and '-A OUTPUT -o %s -j DROP' % IFN in r.stdout, r.stdout[-600:])
try:
    mw.firewall('eth0; rm -rf /')
    check('refuses a strange interface name', False)
except ValueError:
    check('refuses a strange interface name', True)

print('--- nginx.conf patch ---')
# 7 Nov 2026: the patch is tried on this folder's own nginx/nginx.conf.  (It used to be read from the "main"
# branch, which no longer exists: the branches are dev and stable.)  That copy is the unpatched one the
# install starts from; if it ever carries the mesh rules itself there is nothing to patch, so the test says so.
src = open(os.path.join(REPO, 'nginx', 'nginx.conf'), encoding='utf-8').read()
if mw.MARK in src:
    raise SystemExit('nginx/nginx.conf already has the mesh rules in it, so there is no unpatched copy to try '
                     'the patch on.')
p = mw.nginx_patch(src)
check('patched once', p.count(mw.MARK) == 1)
check('patching again changes nothing', mw.nginx_patch(p) == p)
check('mesh names on the main site', '.mesh$' in p and r'~^10\.\d+' in p)
check('https redirect skips the mesh', '$https_target' in p and 'if ($https_host != "")' not in p)
# The main site's server_name line, whatever names follow the station's own (more were added 6 Nov 2026).
MAIN_LINE = re.compile(r'(?m)^    server_name hamradiocomms\.org kj6ttn\.com 192\.168\.208\.83 [^;\n]*;')
gobox = src.replace('server_name hamradiocomms.org kj6ttn.com 192.168.208.83',
                    'server_name hamradiocomms.org kj6ttn.com 192.168.208.83 kj6ttn-gobox kj6ttn-gobox.local', 1)
pg = mw.nginx_patch(gobox)
_line = MAIN_LINE.search(pg)
check('gobox names kept', _line is not None and 'kj6ttn-gobox kj6ttn-gobox.local ' in _line.group(0)
      and '.mesh$' in _line.group(0), _line and _line.group(0))
ks = importlib.util.spec_from_file_location('kn', os.path.join(REPO, 'setup', 'kit_network.py'))
kn = importlib.util.module_from_spec(ks)
ks.loader.exec_module(kn)
try:
    kp = kn.nginx(p, kn.plan(), host='kj6ttn-gobox')
    _line = MAIN_LINE.search(kp)
    check('a new kit can still add its own name to the patched file (review finding 1)',
          _line is not None and 'kj6ttn-gobox kj6ttn-gobox.local ' in _line.group(0) and '.mesh$' in _line.group(0),
          _line and _line.group(0))
except ValueError as e:
    check('a new kit can still add its own name to the patched file (review finding 1)', False, e)
check('netplan entry sorts first and uses networkd for this adapter only', '    00-kj6ttn-mesh:' in y
      and '      renderer: networkd' in y and '\n  renderer' not in y)
try:
    mw.nginx_patch(src.replace('server_name hamradiocomms.org kj6ttn.com 192.168.208.83', 'server_name x'))
    check('stops if the main site block is not found', False)
except mw.PatchError:
    check('stops if the main site block is not found', True)


# ---- the real nginx ----------------------------------------------------------------------------------
def have(cmd):
    return shutil.which(cmd) is not None


MESH_IP, OPS_IP = '10.96.137.99', '192.168.210.77'
if not (have('nginx') and have('openssl') and have('curl') and os.geteuid() == 0):
    print('--- real nginx: SKIPPED (needs nginx, openssl, curl and root) ---')
else:
    print('--- real nginx with the patched file ---')
    tmp = tempfile.mkdtemp(prefix='meshweb-nginx-')
    subprocess.run(['openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048', '-days', '1', '-subj', '/CN=kj6ttn.com',
                    '-keyout', os.path.join(tmp, 'key.pem'), '-out', os.path.join(tmp, 'cert.pem')],
                   capture_output=True, check=True)
    open(os.path.join(tmp, 'htpasswd'), 'w').write('x:y\n')
    os.makedirs(os.path.join(tmp, 'fair'))
    conf = (p.replace('/etc/letsencrypt/live/kj6ttn.com/fullchain.pem', os.path.join(tmp, 'cert.pem'))
             .replace('/etc/letsencrypt/live/kj6ttn.com/privkey.pem', os.path.join(tmp, 'key.pem'))
             .replace('/var/log/nginx-fair/fair.log', os.path.join(tmp, 'fair', 'fair.log'))
             .replace('/var/log/nginx-fair/speedtest.log', os.path.join(tmp, 'fair', 'speedtest.log'))
             .replace('/etc/nginx/.htpasswd', os.path.join(tmp, 'htpasswd'))
             .replace('http://winlink-forms:5000', 'http://127.0.0.2:8080')
             .replace('listen 80 default_server;', 'listen 18080 default_server;')
             .replace('listen 80;', 'listen 18080;')
             .replace('listen 443 ssl http2 default_server;', 'listen 18443 ssl http2 default_server;')
             .replace('listen 443 ssl;', 'listen 18443 ssl;'))
    main = ('worker_processes 1; pid %s/nginx.pid; error_log %s/error.log;\n'
            'events { worker_connections 256; }\n'
            'http { include /etc/nginx/mime.types; access_log %s/access.log;\n'
            'client_body_temp_path %s; proxy_temp_path %s; fastcgi_temp_path %s; uwsgi_temp_path %s; scgi_temp_path %s;\n'
            '%s\n}\n') % ((tmp,) * 8 + (conf,))
    open(os.path.join(tmp, 'nginx.conf'), 'w').write(main)

    # stand-in Grav / Pat / File Browser on 127.0.0.2:80 and :8080
    class Stub(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self):
            body = ('stub %s %s' % (self.command, self.path)).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        do_GET = do_POST = do_HEAD = reply

    stubs = []
    hosts_orig = open('/etc/hosts').read()
    added_ips = []
    try:
        for ip in (MESH_IP, OPS_IP):
            if subprocess.run(['ip', 'addr', 'add', ip + '/32', 'dev', 'lo'], capture_output=True).returncode == 0:
                added_ips.append(ip)
        subprocess.run(['ip', 'addr', 'add', '127.0.0.2/32', 'dev', 'lo'], capture_output=True)
        open('/etc/hosts', 'a').write('\n127.0.0.2 grav pat filebrowser  # meshweb test\n')
        for port in (80, 8080):
            s = http.server.ThreadingHTTPServer(('127.0.0.2', port), Stub)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            stubs.append(s)
        t = subprocess.run(['nginx', '-t', '-c', os.path.join(tmp, 'nginx.conf')], capture_output=True, text=True)
        check('nginx -t accepts the patched file', t.returncode == 0, t.stderr[-800:])
        subprocess.run(['nginx', '-c', os.path.join(tmp, 'nginx.conf')], check=True)
        time.sleep(0.5)

        def ask(src, path, host='192.168.208.83', method='GET', scheme='http'):
            port = 18443 if scheme == 'https' else 18080
            r = subprocess.run(['curl', '-sk', '-o', '/dev/null', '-w', '%{http_code} %{redirect_url}',
                                '--interface', src, '-X', method, '-H', 'Host: ' + host,
                                '%s://127.0.0.1:%d%s' % (scheme, port, path)], capture_output=True, text=True)
            code, _, loc = r.stdout.partition(' ')
            return int(code or 0), loc

        def body(src, path, host='192.168.208.83'):
            return subprocess.run(['curl', '-s', '--interface', src, '-H', 'Host: ' + host,
                                   'http://127.0.0.1:18080' + path], capture_output=True, text=True).stdout

        if MESH_IP not in added_ips:
            print('  (could not add test addresses to lo: request checks skipped)')
        else:
            check('mesh: home page served (from Grav)', ask(MESH_IP, '/') == (200, '') and 'stub GET /' in body(MESH_IP, '/'))
            check('mesh: by its .local.mesh name, main site (not the pop-up)',
                  'stub GET /' in body(MESH_IP, '/', host='kj6ttn-gobox-web.local.mesh'))
            check('mesh: by its 10.x number, main site', 'stub GET /' in body(MESH_IP, '/', host='10.96.137.42'))
            check('mesh: by kj6ttn.com over http, NOT sent to https', ask(MESH_IP, '/', host='kj6ttn.com')[0] == 200)
            for path in ('/forms/login', '/forms/send', '/forms/', '/manager', '/pat/', '/filebrowser/',
                         '/admin', '/recovery/', '/share/library/', '/fairlog/latest.json', '/info/.fairlog/x',
                         '/forms-public/', '/translate/text', '/media/music/a.mp3', '/Media/Music/a.mp3',
                         '/forms/staticx', '/forms/look/../login', '/forms/static/%2e%2e/login'):
                check('mesh: %s refused (403)' % path, ask(MESH_IP, path)[0] == 403, ask(MESH_IP, path))
            for path in ('/forms/static/x.css', '/forms/look/menu.json'):
                check('mesh: %s served (the public pages need it)' % path, ask(MESH_IP, path)[0] == 200, ask(MESH_IP, path))
            check('mesh: the refusal says why', 'operators at the station' in body(MESH_IP, '/forms/login'))
            check('mesh: POST refused (405)', ask(MESH_IP, '/', method='POST')[0] == 405)
            check('mesh: PUT refused (405)', ask(MESH_IP, '/info/', method='PUT')[0] == 405)
            for path in ('/noaa/live', '/info/media/tv/live/index.m3u8', '/info/speedtest/data.bin'):
                check('mesh: %s passes the mesh rules' % path, ask(MESH_IP, path)[0] not in (403, 405), ask(MESH_IP, path))
            check('mesh: speed test upload passes', ask(MESH_IP, '/info/speedtest/up', method='POST')[0] == 204, ask(MESH_IP, '/info/speedtest/up', method='POST'))
            check('mesh: POST beside it refused', ask(MESH_IP, '/info/speedtest/result', method='POST')[0] == 405)
            check('mesh: HEAD allowed', ask(MESH_IP, '/', method='HEAD')[0] == 200)
            for path in ('/ADMIN', '/Forms/login', '/index.php/admin', '/captive/status', '/%66orms/login'):
                check('mesh: %s refused too (any capitals, encoded)' % path, ask(MESH_IP, path)[0] == 403, ask(MESH_IP, path))
            hdr = subprocess.run(['curl', '-s', '-D', '-', '-o', '/dev/null', '--interface', MESH_IP, '-H',
                                  'Host: 192.168.208.83', 'http://127.0.0.1:18080/forms/login'], capture_output=True, text=True).stdout
            check('mesh: the refusal is plain text (shown, not downloaded)', 'Content-Type: text/plain' in hdr, hdr)
            check('mesh: by a bare -web name, main site', 'stub GET /' in body(MESH_IP, '/', host='kj6ttn-gobox-web'))
            b = body(MESH_IP, '/', host='some-other-name.example')
            check('mesh: any other name gets a short note, not the welcome pop-up', 'services list' in b, b[:200])
            code = ask(MESH_IP, '/resources/medical/')[0]
            check('mesh: library address passes the mesh rules (502 here: no library in the test)', code == 502, code)
        if OPS_IP in added_ips:
            check('ops: home page as before', ask(OPS_IP, '/')[0] == 200)
            c, loc = ask(OPS_IP, '/forms/login')
            check('ops: Manager by number over http still goes to https (unchanged)', c == 302 and loc.startswith('https://kj6ttn.com/forms/login'), (c, loc))
            check('ops: kj6ttn.com over http still goes to https', ask(OPS_IP, '/', host='kj6ttn.com')[0] == 302)
            check('ops: POST passes (forms work)', ask(OPS_IP, '/', method='POST')[0] == 200)
            check('ops: unknown name still gets the pop-up server, not the site',
                  'stub' not in body(OPS_IP, '/', host='captive.apple.com'))
    finally:
        subprocess.run(['nginx', '-c', os.path.join(tmp, 'nginx.conf'), '-s', 'stop'], capture_output=True)
        for s in stubs:
            s.shutdown()
        open('/etc/hosts', 'w').write(hosts_orig)
        for ip in added_ips + ['127.0.0.2']:
            subprocess.run(['ip', 'addr', 'del', ip + '/32', 'dev', 'lo'], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED' % len(fails)))
raise SystemExit(1 if fails else 0)
