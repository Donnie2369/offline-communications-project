#!/usr/bin/env python3
"""nginx speed-ups: the patch, then the REAL nginx with a stand-in Grav that counts requests and sets cookies.

    python3 host/perf/tests/test_nginx_perf.py      (needs nginx, curl, openssl and root; else the nginx part is skipped)
"""
import http.server
import importlib.util
import os
import shutil
import subprocess
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
spec = importlib.util.spec_from_file_location('perf', os.path.join(HERE, '..', 'nginx_perf.py'))
perf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(perf)
spec = importlib.util.spec_from_file_location('mw', os.path.join(REPO, 'host', 'meshweb', 'meshweb.py'))
mw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mw)
fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   %s' % (detail,)))
    if not ok:
        fails.append(name)


# 7 Nov 2026: read this folder's own nginx/nginx.conf.  (It used to be read from the "main" branch, which no
# longer exists: the branches are dev and stable.)  That copy already has the speed-ups in it, and since
# 6 Nov 2026 the website program (Grav) is gone, and the 10-second page cache for it with it.
src = open(os.path.join(REPO, 'nginx', 'nginx.conf'), encoding='utf-8').read()
print('--- the patch ---')
check('the speed-ups are already in nginx/nginx.conf, once', src.count(perf.MARK) == 1, src.count(perf.MARK))
check('TLS sessions remembered, once', src.count('ssl_session_cache shared:SSL:10m;') == 1)
check('patching it again changes nothing', perf.patch(src) == src)
check('works together with the mesh rules', perf.patch(mw.nginx_patch(src)) == mw.nginx_patch(src)
      and mw.nginx_patch(src).count(perf.MARK) == 1 and mw.MARK in mw.nginx_patch(src))
check('the Grav page cache is gone with Grav (6 Nov 2026)', 'proxy_cache grav;' not in src and 'keys_zone=grav' not in src)
try:
    # without the mark, the patch looks for the old Grav website location, which is no longer there
    perf.patch(src.replace(perf.MARK, '# (speed-ups mark removed for this check)'))
    check('stops when the website location is not as expected', False)
except perf.PatchError:
    check('stops when the website location is not as expected', True)

# The real-nginx part below tested the 10-second page cache for Grav pages (Grav builds the home page once,
# no visitor cookie, theme files kept a day).  That cache was removed ON PURPOSE with Grav on 6 Nov 2026, so
# this part no longer applies and is skipped.  It is kept, not deleted, until the owner says it can go.
GRAV_CACHE_REMOVED = True
both = mw.nginx_patch(src)
if GRAV_CACHE_REMOVED:
    print('--- real nginx: SKIPPED (it tested the Grav page cache, removed with Grav on 6 Nov 2026) ---')
elif not (shutil.which('nginx') and shutil.which('curl') and shutil.which('openssl') and os.geteuid() == 0):
    print('--- real nginx: SKIPPED ---')
else:
    print('--- real nginx ---')
    tmp = tempfile.mkdtemp(prefix='perf-nginx-')
    subprocess.run(['openssl', 'req', '-x509', '-nodes', '-newkey', 'rsa:2048', '-days', '1', '-subj', '/CN=kj6ttn.com',
                    '-keyout', tmp + '/key.pem', '-out', tmp + '/cert.pem'], capture_output=True, check=True)
    open(tmp + '/htpasswd', 'w').write('x:y\n')
    os.makedirs(tmp + '/fair')
    conf = (both.replace('/etc/letsencrypt/live/kj6ttn.com/fullchain.pem', tmp + '/cert.pem')
                .replace('/etc/letsencrypt/live/kj6ttn.com/privkey.pem', tmp + '/key.pem')
                .replace('/var/log/nginx-fair/fair.log', tmp + '/fair/fair.log')
                .replace('/etc/nginx/.htpasswd', tmp + '/htpasswd')
                .replace('/var/cache/nginx/grav', tmp + '/cache')
                .replace('http://grav:80', 'http://127.0.0.3:80').replace('http://pat:8080', 'http://127.0.0.3:8080')
                .replace('http://filebrowser:8080', 'http://127.0.0.3:8080')
                .replace('listen 80 default_server;', 'listen 18081 default_server;').replace('listen 80;', 'listen 18081;')
                .replace('listen 443 ssl http2 default_server;', 'listen 18444 ssl http2 default_server;')
                .replace('listen 443 ssl;', 'listen 18444 ssl;'))
    main = ('worker_processes 1; pid %s/nginx.pid; error_log %s/error.log;\nevents { worker_connections 256; }\n'
            'http { include /etc/nginx/mime.types; access_log %s/access.log;\n'
            'client_body_temp_path %s; proxy_temp_path %s; fastcgi_temp_path %s; uwsgi_temp_path %s; scgi_temp_path %s;\n'
            '%s\n}\n') % ((tmp,) * 8 + (conf,))
    open(tmp + '/nginx.conf', 'w').write(main)
    hits = []

    class Grav(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self):
            hits.append((self.command, self.path, self.headers.get('Cookie') or ''))
            body = ('grav %s %s %d' % (self.command, self.path, len(hits))).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/css' if self.path.endswith('.css') else 'text/html')
            self.send_header('Set-Cookie', 'grav-site=sess%d; path=/' % len(hits))
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        do_GET = do_POST = do_HEAD = reply

    stubs = []
    try:
        subprocess.run(['ip', 'addr', 'add', '127.0.0.3/32', 'dev', 'lo'], capture_output=True)
        for port in (80, 8080):
            s = http.server.ThreadingHTTPServer(('127.0.0.3', port), Grav)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            stubs.append(s)
        t = subprocess.run(['nginx', '-t', '-c', tmp + '/nginx.conf'], capture_output=True, text=True)
        check('nginx -t accepts it (with the mesh rules too)', t.returncode == 0, t.stderr[-600:])
        subprocess.run(['nginx', '-c', tmp + '/nginx.conf'], check=True)
        time.sleep(0.5)

        def get(path, cookie='', method='GET', host='192.168.208.83', https=False):
            args = ['curl', '-sk', '--noproxy', '*', '-D', '-', '-o', '/dev/null', '-X', method, '-H', 'Host: ' + host]
            if cookie:
                args += ['-H', 'Cookie: ' + cookie]
            url = ('https://127.0.0.1:18444' if https else 'http://127.0.0.1:18081') + path
            if https:
                args += ['--resolve', '%s:18444:127.0.0.1' % host]
                url = 'https://%s:18444%s' % (host, path)
            return subprocess.run(args + [url], capture_output=True, text=True).stdout

        hits.clear()
        h1 = get('/')
        h2 = get('/')
        check('two visitors to the home page: Grav builds it once', len(hits) == 1, hits)
        check('the visitor session cookie is not handed out', 'Set-Cookie' not in h1 and 'Set-Cookie' not in h2, h1)
        hits.clear()
        get('/', cookie='grav-site=abc')
        check('with a cookie: never from the cache', len(hits) == 1 and hits[0][2] == 'grav-site=abc')
        hits.clear()
        get('/', method='POST')
        check('a POST is never cached', len(hits) == 1 and hits[0][0] == 'POST')
        hits.clear()
        h = get('/admin', host='kj6ttn.com', https=True)
        get('/admin', host='kj6ttn.com', https=True)
        check('admin page: never cached, its cookie passed on', len(hits) == 2 and 'set-cookie: grav-site=' in h.lower(), h)
        hits.clear()
        get('/', host='10.96.137.42')
        get('/', host='kj6ttn-gobox-web.local.mesh')
        check('the cache is kept per site name (no page built for one name served to another)', len(hits) == 2, hits)
        h = get('/user/themes/quark/css/site.css')
        check('theme files: kept a day by phones, no cookie', 'max-age=86400' in h and 'Set-Cookie' not in h
              and 'no-cache' not in h, h)
        h = get('/user/accounts/admin.yaml')
        check('user accounts folder still refused', ' 403 ' in h.splitlines()[0], h.splitlines()[0] if h else h)
        time.sleep(11)
        hits.clear()
        get('/')
        check('after 10 seconds the page is built fresh', len(hits) == 1)
    finally:
        subprocess.run(['nginx', '-c', tmp + '/nginx.conf', '-s', 'stop'], capture_output=True)
        for s in stubs:
            s.shutdown()
        subprocess.run(['ip', 'addr', 'del', '127.0.0.3/32', 'dev', 'lo'], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED' % len(fails)))
raise SystemExit(1 if fails else 0)
