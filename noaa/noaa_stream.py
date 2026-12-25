"""NOAA Weather Radio for the shelter (2026-10-17).

One small service that plays NOAA Weather Radio to every phone on the
network as an ordinary MP3 stream (works in any browser, no app).

Where the sound comes from is chosen on the Manager's General tab, which
writes ``settings.json`` into the shared control folder:

  * "radio":    an RTL-SDR USB dongle plugged into the server, tuned to a
                NOAA frequency (162.400-162.550 MHz).  Needs no internet.
  * "internet": a volunteer stream on the internet, chosen from a list.  If
                it stops, the next one on the list is tried (when the
                Manager's "try the others" box is ticked).

The sound is only fetched while someone is listening (and for a minute
after the last listener leaves), so an internet stream costs no data when
nobody is using it, and all listeners share one copy.

Files in the control folder (NOAA_CONTROL, default /control):
  settings.json   written by the Manager, read here
  status.json     written here every couple of seconds, read by the Manager
                  and (a safe subset) by the public page via /noaa/status.json
  check.json      the Manager asks for the internet streams to be tested

HTTP (port NOAA_PORT, default 8090; reached only through nginx):
  GET /noaa/stream        the live MP3
  GET /noaa/status.json   on/off, station name, how many are listening

Standard library only; rtl_fm (rtl-sdr) and ffmpeg do the radio work.
"""

import asyncio
import json
import os
import shlex
import signal
import subprocess
import threading
import time
import urllib.request
from datetime import datetime, timezone

CONTROL = os.environ.get('NOAA_CONTROL', '/control')
PORT = int(os.environ.get('NOAA_PORT', '8090'))
MAX_LISTENERS = int(os.environ.get('NOAA_MAX_LISTENERS', '400'))
LINGER = int(os.environ.get('NOAA_LINGER_SECONDS', '60'))     # keep the source open after the last listener
NO_DATA = int(os.environ.get('NOAA_NO_DATA_SECONDS', '20'))   # silence from the source this long = failed
RETRY = int(os.environ.get('NOAA_RETRY_SECONDS', '15'))
BITRATE = os.environ.get('NOAA_BITRATE', '32k')
RATE = '22050'
CHUNK = 4096
QUEUE_MAX = 64                     # about 30 s of audio; a listener further behind is dropped
RTL_FM = os.environ.get('NOAA_RTL_FM', 'rtl_fm')
FFMPEG = os.environ.get('NOAA_FFMPEG', 'ffmpeg')

FREQS = ('162.400', '162.425', '162.450', '162.475', '162.500', '162.525', '162.550')
GAINS = ('auto', '10', '20', '30', '40', '49.6')

DEFAULTS = {
    'enabled': False,
    'source': 'radio',
    'radio': {'freq': '162.550', 'label': 'KWO37 Los Angeles', 'gain': 'auto', 'ppm': 0},
    'internet': {'urls': [], 'choice': '', 'fallback': True},
}


def now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _write_json(name, data):
    path = os.path.join(CONTROL, name)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def clean_settings(raw) -> dict:
    """Whatever is in settings.json, return something safe to act on."""
    s = json.loads(json.dumps(DEFAULTS))
    if not isinstance(raw, dict):
        return s
    s['enabled'] = raw.get('enabled') is True
    if raw.get('source') in ('radio', 'internet'):
        s['source'] = raw['source']
    r = raw.get('radio') if isinstance(raw.get('radio'), dict) else {}
    if str(r.get('freq')) in FREQS:
        s['radio']['freq'] = str(r['freq'])
    if isinstance(r.get('label'), str):
        s['radio']['label'] = r['label'][:60]
    if str(r.get('gain')) in GAINS:
        s['radio']['gain'] = str(r['gain'])
    try:
        ppm = int(r.get('ppm', 0))
        if -100 <= ppm <= 100:
            s['radio']['ppm'] = ppm
    except (TypeError, ValueError):
        pass
    i = raw.get('internet') if isinstance(raw.get('internet'), dict) else {}
    urls = []
    for u in (i.get('urls') or [])[:20]:
        if isinstance(u, dict) and isinstance(u.get('url'), str) and u['url'].startswith(('http://', 'https://')) \
                and len(u['url']) < 300 and not any(c.isspace() for c in u['url']):
            urls.append({'url': u['url'], 'label': str(u.get('label') or u['url'])[:80]})
    s['internet']['urls'] = urls
    choice = i.get('choice')
    s['internet']['choice'] = choice if any(u['url'] == choice for u in urls) else (urls[0]['url'] if urls else '')
    s['internet']['fallback'] = i.get('fallback') is not False
    return s


def load_settings() -> dict:
    try:
        with open(os.path.join(CONTROL, 'settings.json'), encoding='utf-8') as f:
            return clean_settings(json.load(f))
    except (OSError, ValueError):
        return clean_settings(None)


def source_key(s: dict) -> str:
    """What decides the sound: a change here restarts the source."""
    if not s['enabled']:
        return 'off'
    if s['source'] == 'radio':
        r = s['radio']
        return 'radio|%s|%s|%s' % (r['freq'], r['gain'], r['ppm'])
    i = s['internet']
    return 'internet|%s|%s|%s' % (i['choice'], i['fallback'], ','.join(u['url'] for u in i['urls']))


def encoder_args() -> list:
    return [FFMPEG, '-nostdin', '-hide_banner', '-loglevel', 'error',
            '-af', 'highpass=f=150,lowpass=f=3800',
            '-ac', '1', '-ar', RATE, '-c:a', 'libmp3lame', '-b:a', BITRATE, '-f', 'mp3', 'pipe:1']


def radio_command(s: dict) -> str:
    r = s['radio']
    hz = int(round(float(r['freq']) * 1e6))
    rtl = [RTL_FM, '-f', str(hz), '-M', 'fm', '-s', RATE, '-E', 'deemp', '-p', str(r['ppm'])]
    if r['gain'] != 'auto':
        rtl += ['-g', r['gain']]
    rtl += ['-']
    enc = encoder_args()
    enc[enc.index('-af'):enc.index('-af')] = ['-f', 's16le', '-ar', RATE, '-ac', '1', '-i', 'pipe:0']
    return ' '.join(shlex.quote(a) for a in rtl) + ' | ' + ' '.join(shlex.quote(a) for a in enc)


def internet_command(url: str) -> str:
    enc = encoder_args()
    inp = ['-reconnect', '1', '-reconnect_streamed', '1', '-reconnect_delay_max', '5',
           '-rw_timeout', '15000000', '-i', url, '-vn']
    enc[enc.index('-af'):enc.index('-af')] = inp
    return ' '.join(shlex.quote(a) for a in enc)


def explain(err: str, source: str) -> str:
    """Turn the last error lines into one plain sentence."""
    e = (err or '').lower()
    if source == 'radio':
        if 'no supported devices' in e or 'no matching devices' in e:
            return 'No radio dongle found. Plug the RTL-SDR into the server.'
        if 'usb_claim_interface' in e or 'kernel driver is active' in e or 'busy' in e:
            return ('The dongle is held by the server\'s TV-tuner driver. Fix once in PuTTY (see the Manager card), '
                    'then press Save.')
        if 'usb_open error' in e or 'access' in e and 'denied' in e:
            return 'The server would not let the radio service open the dongle (USB permission).'
    else:
        if '404' in e or 'not found' in e:
            return 'That stream address no longer exists.'
        if 'name resolution' in e or 'resolve' in e or 'network is unreachable' in e or 'timed out' in e \
                or 'connection refused' in e or 'no route' in e:
            return 'No internet, or the stream site is not answering.'
    lines = [x for x in (err or '').strip().splitlines() if x.strip()]
    return lines[-1][:200] if lines else 'The sound stopped.'


class Radio:
    def __init__(self):
        self.listeners = set()
        self.proc = None
        self.key = None
        self.settings = load_settings()
        self.started = None
        self.last_data = 0.0
        self.last_listener = 0.0
        self.err_lines = []
        self.problem = ''
        self.problem_at = ''
        self.state = 'off'
        self.active_url = ''
        self.failed_urls = {}           # url -> time it failed (skipped for RETRY*4 s)
        self.retry_after = 0.0
        self.bytes_sent = 0
        self.checks = {}
        self._check_mtime = 0.0
        self._checking = False
        self.loop = None

    # ---------------------------------------------------------------- source
    def pick_url(self) -> str:
        i = self.settings['internet']
        urls = [u['url'] for u in i['urls']]
        if not urls:
            return ''
        order = [i['choice']] + [u for u in urls if u != i['choice']] if i['fallback'] else [i['choice']]
        fresh = [u for u in order if time.time() - self.failed_urls.get(u, 0) > RETRY * 4]
        return (fresh or order)[0]

    def start(self):
        s = self.settings
        if s['source'] == 'radio':
            cmd, self.active_url = radio_command(s), ''
        else:
            self.active_url = self.pick_url()
            if not self.active_url:
                self.set_problem('No internet stream is chosen.')
                self.retry_after = time.time() + RETRY
                return
            cmd = internet_command(self.active_url)
        self.err_lines = []
        self.proc = subprocess.Popen(['/bin/sh', '-c', cmd],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        self.key = source_key(s)
        self.started = time.time()
        self.last_data = time.time()
        threading.Thread(target=self._read_err, args=(self.proc,), daemon=True).start()
        threading.Thread(target=self._read_out, args=(self.proc,), daemon=True).start()

    def stop(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait(timeout=5)
            except (ProcessLookupError, subprocess.TimeoutExpired, PermissionError):
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
        self.started = None

    def _read_err(self, p):
        for raw in iter(p.stderr.readline, b''):
            line = raw.decode('utf-8', 'replace').rstrip()
            if line:
                self.err_lines = (self.err_lines + [line])[-12:]

    def _read_out(self, p):
        while True:
            data = p.stdout.read1(CHUNK) if hasattr(p.stdout, 'read1') else p.stdout.read(CHUNK)
            if not data:
                break
            self.last_data = time.time()
            self.bytes_sent += len(data)
            if self.loop:
                self.loop.call_soon_threadsafe(self._fan_out, data)

    def _fan_out(self, data):
        for q in list(self.listeners):
            try:
                q.put_nowait(data)
            except asyncio.QueueFull:
                self.listeners.discard(q)
                try:
                    q.put_nowait(None)
                except asyncio.QueueFull:
                    pass

    def set_problem(self, text):
        self.problem, self.problem_at = text, now()

    def failed(self, why):
        src = self.settings['source']
        self.set_problem(explain('\n'.join(self.err_lines) + '\n' + why, src))
        if src == 'internet' and self.active_url:
            self.failed_urls[self.active_url] = time.time()
        self.stop()
        # Internet with "try the others": go straight to the next one.
        nxt = self.pick_url() if src == 'internet' else ''
        self.retry_after = time.time() + (1 if nxt and nxt != self.active_url else RETRY)

    # ------------------------------------------------------------------ loop
    def tick(self):
        new = load_settings()
        if source_key(new) != source_key(self.settings):
            self.failed_urls = {}
            self.problem = ''
            self.retry_after = 0
        self.settings = new
        want = new['enabled'] and (self.listeners or time.time() - self.last_listener < LINGER)
        if self.proc and (not want or self.key != source_key(new)):
            self.stop()
        if want and not self.proc and time.time() >= self.retry_after:
            self.start()
        if self.proc:
            if self.proc.poll() is not None:
                self.failed('The sound source stopped (exit %s).' % self.proc.returncode)
            elif time.time() - self.last_data > NO_DATA:
                self.failed('No sound for %d seconds.' % NO_DATA)
            elif time.time() - self.started > 30 and self.problem:
                self.problem = ''          # playing fine for 30 s: clear the old problem
        if self.listeners:
            self.last_listener = time.time()
        self.state = ('off' if not new['enabled'] else
                      'playing' if self.proc and self.last_data > (self.started or 0) + 0.5 and self.listeners else
                      'starting' if self.proc else
                      'problem' if self.problem and want else 'idle')
        self.maybe_check()
        self.write_status()

    def station(self) -> str:
        s = self.settings
        if s['source'] == 'radio':
            return '%s, %s MHz' % (s['radio']['label'], s['radio']['freq'])
        url = self.active_url or s['internet']['choice']
        for u in s['internet']['urls']:
            if u['url'] == url:
                return u['label']
        return url

    def public_status(self) -> dict:
        s = self.settings
        return {'enabled': s['enabled'], 'state': self.state, 'source': s['source'],
                'station': self.station() if s['enabled'] else '', 'listeners': len(self.listeners)}

    def write_status(self):
        st = dict(self.public_status())
        st.update({'at': now(), 'problem': self.problem, 'problem_at': self.problem_at,
                   'active_url': self.active_url if self.proc else '',
                   'since': datetime.fromtimestamp(self.started, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
                   if self.started else '',
                   'mb_sent': round(self.bytes_sent / 1e6, 1), 'checks': self.checks,
                   'checking': self._checking})
        try:
            _write_json('status.json', st)
        except OSError:
            pass

    # ------------------------------------------------------- stream checking
    def maybe_check(self):
        path = os.path.join(CONTROL, 'check.json')
        try:
            m = os.path.getmtime(path)
        except OSError:
            return
        if m == self._check_mtime or self._checking:
            return
        self._check_mtime = m
        self._checking = True
        urls = [u['url'] for u in self.settings['internet']['urls']]
        threading.Thread(target=self._check_all, args=(urls, path), daemon=True).start()

    def _check_all(self, urls, path):
        results = {}
        for url in urls:
            results[url] = check_url(url)
        self.checks = results
        self._checking = False
        try:
            os.remove(path)
        except OSError:
            pass


def check_url(url, timeout=8) -> dict:
    """Open the stream and read a little: does it answer with sound?"""
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'KJ6TTN-shelter-noaa/1.0', 'Icy-MetaData': '0'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            kind = r.headers.get('Content-Type', '')
            got = len(r.read(8192))
        ok = got > 1000 and ('audio' in kind or 'ogg' in kind or 'mpeg' in kind or not kind)
        return {'ok': ok, 'at': now(), 'detail': 'answering (%s)' % (kind or 'sound') if ok else 'answers but sends no sound'}
    except Exception as e:  # noqa: BLE001 - any failure is "not working", reported in words
        text = str(e)
        return {'ok': False, 'at': now(), 'detail': ('not found (404)' if '404' in text else
                                                    'no internet or no answer' if 'timed out' in text or 'urlopen' in text
                                                    else text[:120])}


# ------------------------------------------------------------------- HTTP
RADIO = Radio()


async def handle(reader, writer):
    try:
        head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), timeout=10)
    except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
        writer.close()
        return
    line = head.split(b'\r\n', 1)[0].decode('latin-1', 'replace').split()
    method, path = (line[0], line[1].split('?', 1)[0]) if len(line) >= 2 else ('', '')
    if method not in ('GET', 'HEAD'):
        await reply(writer, 405, 'text/plain', b'Only GET.\n')
    elif path == '/noaa/status.json':
        body = json.dumps(RADIO.public_status()).encode()
        await reply(writer, 200, 'application/json', body, method == 'HEAD')
    elif path in ('/noaa/stream', '/noaa/stream.mp3'):
        if not RADIO.settings['enabled']:
            await reply(writer, 503, 'text/plain', b'NOAA Weather Radio is turned off right now.\n')
        elif len(RADIO.listeners) >= MAX_LISTENERS:
            await reply(writer, 503, 'text/plain', b'Too many listeners right now. Try again in a minute.\n')
        elif method == 'HEAD':
            await reply(writer, 200, 'audio/mpeg', b'', True)
        else:
            await stream(writer)
    else:
        await reply(writer, 404, 'text/plain', b'Not here.\n')


async def reply(writer, code, kind, body, head_only=False):
    text = {200: 'OK', 404: 'Not Found', 405: 'Method Not Allowed', 503: 'Service Unavailable'}[code]
    hdr = ('HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nCache-Control: no-store\r\n'
           'Connection: close\r\n\r\n' % (code, text, kind, len(body))).encode()
    try:
        writer.write(hdr + (b'' if head_only else body))
        await writer.drain()
    except ConnectionError:
        pass
    writer.close()


async def stream(writer):
    q = asyncio.Queue(maxsize=QUEUE_MAX)
    RADIO.listeners.add(q)
    RADIO.last_listener = time.time()
    RADIO.tick()                      # start the source now, not on the next tick
    try:
        writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: audio/mpeg\r\nCache-Control: no-store\r\n'
                     b'X-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n')
        await writer.drain()
        while True:
            data = await q.get()
            if data is None:
                break
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        RADIO.listeners.discard(q)
        RADIO.last_listener = time.time()
        try:
            writer.close()
        except Exception:  # noqa: BLE001
            pass


async def ticker():
    while True:
        try:
            RADIO.tick()
        except Exception as e:  # noqa: BLE001 - keep serving; report it
            RADIO.set_problem('Internal error: %s' % e)
        await asyncio.sleep(2)


async def main():
    os.makedirs(CONTROL, exist_ok=True)
    RADIO.loop = asyncio.get_running_loop()
    server = await asyncio.start_server(handle, '0.0.0.0', PORT, limit=16384)
    asyncio.create_task(ticker())
    async with server:
        await server.serve_forever()


if __name__ == '__main__':
    asyncio.run(main())
