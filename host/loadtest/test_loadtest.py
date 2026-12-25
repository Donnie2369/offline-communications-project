#!/usr/bin/env python3
"""Tests for kj6ttn-loadtest.py with a stand-in web server.   python3 host/loadtest/test_loadtest.py"""
import importlib.util
import http.server
import os
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('lt', os.path.join(HERE, 'kj6ttn-loadtest.py'))
lt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lt)
fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   %s' % (detail,)))
    if not ok:
        fails.append(name)


seen_hosts = set()


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def send(self, code, body=b'', headers=()):
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        seen_hosts.add(self.headers.get('Host'))
        if self.path == '/':
            return self.send(200, b'<html>home</html>' * 50)
        if self.path == '/resources/medical/nojs':
            return self.send(200, b'<a href="/resources/medical/content/wikem_en_all">x</a>'
                                  b'<a href="/resources/medical/content/mdwiki_en_all">y</a>')
        if self.path.startswith('/resources/medical/random?content='):
            return self.send(302, headers=[('Location', '/resources/medical/content/wikem_en_all/A/Page')])
        if self.path.startswith('/resources/medical/content/'):
            return self.send(200, b'article' * 300)
        if self.path.startswith('/resources/'):
            return self.send(404, b'no')
        return self.send(404)


srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

print('--- finding library books ---')
books = lt.find_books('127.0.0.1', port, ['medical', 'reference'])
check('books found on the shelf that has them', sorted(books) == [('medical', 'mdwiki_en_all'),
                                                                   ('medical', 'wikem_en_all')], books)
check('sent the server address as the site name', '192.168.208.83' in seen_hosts, seen_hosts)

print('--- one step ---')
s = lt.run_step('127.0.0.1', port, 4, 2, books, 'mixed', think=0.05)
check('pages read', s['requests'] > 20, s)
check('no failures (redirect to the article followed)', s['failed'] == 0, s)
check('speed figures filled in', s['per_second'] > 0 and s['median_s'] is not None and s['p95_s'] is not None, s)

print('--- stop rules ---')
check('hot: stops', 'reached 81' in lt.should_stop(dict(s, temp_max_c=81.0)))
check('failures: stops', 'failed' in lt.should_stop(dict(s, fail_rate=0.2)))
check('slow: stops', 'took 6.0' in lt.should_stop(dict(s, p95_s=6.0)))
check('fine: carries on', lt.should_stop(dict(s, temp_max_c=60.0)) == '')

print('--- temperature from stand-in sensors ---')
root = tempfile.mkdtemp()
os.makedirs(os.path.join(root, 'class/thermal/thermal_zone0'))
os.makedirs(os.path.join(root, 'class/hwmon/hwmon1'))
open(os.path.join(root, 'class/thermal/thermal_zone0/temp'), 'w').write('52000\n')
open(os.path.join(root, 'class/hwmon/hwmon1/temp2_input'), 'w').write('61500\n')
check('hottest sensor', lt.hottest_c(root) == 61.5, lt.hottest_c(root))

print('--- whole run, quick, report saved ---')
out = tempfile.mkdtemp()
rc = lt.main(['--host', '127.0.0.1', '--port', str(port), '--steps', '2,4', '--seconds', '2', '--out', out])
files = os.listdir(out)
check('finished', rc == 0)
check('report saved (text and json)', any(f.endswith('.txt') for f in files) and any(f.endswith('.json') for f in files),
      files)
txt = open(os.path.join(out, [f for f in files if f.endswith('.txt')][0])).read()
check('report says how many phones were comfortable', 'Comfortable up to at least 4' in txt, txt)

print('--- a server that is down ---')
s = lt.run_step('127.0.0.1', 1, 2, 1, [], 'home', think=0.05)
check('failures counted, no crash', s['requests'] > 0 and s['failed'] == s['requests'], s)
check('and that stops the test', 'failed' in lt.should_stop(s))

srv.shutdown()
print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED' % len(fails)))
raise SystemExit(1 if fails else 0)
