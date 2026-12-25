"""Checks for the NOAA Weather Radio stream service (2026-10-17).

Needs ffmpeg.  The radio dongle is played by a stand-in rtl_fm that makes a
tone with ffmpeg; internet streams by a small local web server.

Run: python3 tests/test_noaa_stream.py   (exit status 0 if all passed)
"""
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FAILS = []


def check(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        FAILS.append(what)


tmp = tempfile.mkdtemp()
ctl = os.path.join(tmp, 'control')
os.makedirs(ctl)

# Stand-in rtl_fm: raw 16-bit mono tone at 22050 Hz on stdout, endless.
fake = os.path.join(tmp, 'rtl_fm')
with open(fake, 'w') as f:
    f.write('#!/bin/sh\necho "$@" > %s/rtl_args\n'
            'if [ -e %s/no_dongle ]; then echo "No supported devices found." >&2; exit 1; fi\n'
            'exec ffmpeg -loglevel error -re -f lavfi -i sine=frequency=1050:sample_rate=22050 -f s16le -ac 1 -ar 22050 pipe:1\n'
            % (tmp, tmp))
os.chmod(fake, 0o755)

# A pretend internet stream (MP3, sent in real time) and a missing one.
mp3 = os.path.join(tmp, 'tone.mp3')
subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=880:duration=120',
                '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '32k', mp3], check=True)
DATA = open(mp3, 'rb').read()


class Up(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/good':
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', 'audio/mpeg')
        self.end_headers()
        try:
            for i in range(0, len(DATA), 4000):     # 32 kbit/s = 4000 bytes a second
                self.wfile.write(DATA[i:i + 4000])
                time.sleep(1)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *a):
        pass


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


up_port = free_port()
srv = http.server.ThreadingHTTPServer(('127.0.0.1', up_port), Up)
threading.Thread(target=srv.serve_forever, daemon=True).start()
GOOD = 'http://127.0.0.1:%d/good' % up_port
BAD = 'http://127.0.0.1:%d/missing' % up_port

port = free_port()
env = dict(os.environ, NOAA_CONTROL=ctl, NOAA_PORT=str(port), NOAA_RTL_FM=fake, NOAA_LINGER_SECONDS='3',
           NOAA_NO_DATA_SECONDS='6', NOAA_RETRY_SECONDS='2')
svc = subprocess.Popen([sys.executable, os.path.join(ROOT, 'noaa_stream.py')], env=env)
BASE = 'http://127.0.0.1:%d' % port


def settings(**kw):
    s = {'enabled': True, 'source': 'radio',
         'radio': {'freq': '162.550', 'label': 'KWO37 Los Angeles', 'gain': 'auto', 'ppm': 0},
         'internet': {'urls': [{'url': BAD, 'label': 'Missing stream'}, {'url': GOOD, 'label': 'Good stream'}],
                      'choice': BAD, 'fallback': True}}
    s.update(kw)
    with open(os.path.join(ctl, 'settings.json'), 'w') as f:
        json.dump(s, f)
    time.sleep(2.5)


def status():
    return json.load(open(os.path.join(ctl, 'status.json')))


def listen(seconds=6, want=8000):
    got = b''
    kind = None
    try:
        with urllib.request.urlopen(BASE + '/noaa/stream', timeout=seconds + 4) as r:
            kind = r.headers.get('Content-Type')
            end = time.time() + seconds
            while time.time() < end and len(got) < want:
                got += r.read(1000)
    except urllib.error.HTTPError as e:
        return e.code, b''
    except (socket.timeout, TimeoutError):
        pass                       # nothing came (a source that does not work)
    return kind, got


def is_mp3(b):
    return b[:3] == b'ID3' or (len(b) > 2 and b[0] == 0xFF and (b[1] & 0xE0) == 0xE0)


try:
    time.sleep(1.5)
    print('--- off ---')
    settings(enabled=False)
    check('turned off: the stream says so (503)', listen()[0] == 503)
    pub = json.load(urllib.request.urlopen(BASE + '/noaa/status.json'))
    check('public status says off, names no station', pub['enabled'] is False and pub['station'] == '')

    print('--- radio ---')
    settings()
    kind, got = listen(8)
    check('radio: plays MP3 to a listener', kind == 'audio/mpeg' and len(got) >= 8000 and is_mp3(got), (kind, len(got)))
    args = open(os.path.join(tmp, 'rtl_args')).read()
    check('radio: tuned to 162.550 MHz', '-f 162550000' in args and '-M fm' in args, args)
    st = status()
    check('status: names the station', st['station'] == 'KWO37 Los Angeles, 162.550 MHz', st['station'])

    # two at once share one source
    res = []
    ts = [threading.Thread(target=lambda: res.append(listen(6))) for _ in range(2)]
    [t.start() for t in ts]
    time.sleep(3)
    check('two listeners at once are counted', status()['listeners'] == 2, status()['listeners'])
    [t.join() for t in ts]
    check('both got sound', all(k == 'audio/mpeg' and len(g) > 4000 for k, g in res), [(k, len(g)) for k, g in res])
    time.sleep(6)
    check('source stops a little after the last listener leaves', status()['state'] == 'idle', status()['state'])

    print('--- no dongle ---')
    open(os.path.join(tmp, 'no_dongle'), 'w').close()
    settings(radio={'freq': '162.400', 'label': 'KIH34 Santa Barbara', 'gain': '40', 'ppm': 3})
    listen(5)
    st = status()
    check('no dongle: plain-words problem', 'No radio dongle found' in st['problem'], st['problem'])
    os.remove(os.path.join(tmp, 'no_dongle'))
    kind, got = listen(10)
    args = open(os.path.join(tmp, 'rtl_args')).read()
    check('dongle back: plays again, new frequency, gain and ppm used',
          len(got) >= 4000 and '-f 162400000' in args and '-g 40' in args and '-p 3' in args, (len(got), args))

    print('--- internet, first stream missing ---')
    settings(source='internet')
    kind, got = listen(14)
    st = status()
    check('internet: falls back to the next stream and plays', len(got) >= 6000 and is_mp3(got), len(got))
    check('status shows the stream that works', st['active_url'] == GOOD and st['station'] == 'Good stream', st)
    settings(source='internet', internet={'urls': [{'url': BAD, 'label': 'Missing'}], 'choice': BAD, 'fallback': True})
    listen(6)
    check('only a missing stream: a plain-words problem', 'no longer exists' in status()['problem'], status()['problem'])

    print('--- check the streams ---')
    settings(source='internet')
    open(os.path.join(ctl, 'check.json'), 'w').write('{}')
    for _ in range(20):
        time.sleep(1)
        c = status().get('checks') or {}
        if len(c) == 2 and not status().get('checking'):
            break
    c = status().get('checks') or {}
    check('check: the good one works, the missing one does not',
          c.get(GOOD, {}).get('ok') is True and c.get(BAD, {}).get('ok') is False, c)

    print('--- settings it will not act on ---')
    import importlib.util
    spec = importlib.util.spec_from_file_location('noaa_stream', os.path.join(ROOT, 'noaa_stream.py'))
    ns = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ns)
    bad = ns.clean_settings({'enabled': 'yes', 'source': 'shell', 'radio': {'freq': '99.9; rm -rf /', 'gain': 'x', 'ppm': 999},
                             'internet': {'urls': [{'url': 'file:///etc/passwd'}, {'url': 'http://a b'},
                                                   {'url': 'https://ok.example/s'}], 'choice': 'file:///etc/passwd'}})
    check('bad settings are cleaned', bad['enabled'] is False and bad['source'] == 'radio'
          and bad['radio'] == {'freq': '162.550', 'label': 'KWO37 Los Angeles', 'gain': 'auto', 'ppm': 0}
          and [u['url'] for u in bad['internet']['urls']] == ['https://ok.example/s']
          and bad['internet']['choice'] == 'https://ok.example/s', bad)
    cmd = ns.internet_command("http://x/a'b;c")
    check('stream address is quoted for the shell', "'http://x/a'\"'\"'b;c'" in cmd, cmd)
finally:
    svc.terminate()
    svc.wait(5)
    srv.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)

print('\nALL PASSED' if not FAILS else '\n%d FAILED' % len(FAILS))
sys.exit(1 if FAILS else 0)
