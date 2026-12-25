"""Translator service polish (2026-10-25): better model, the speaker's own words, text through LibreTranslate.

Runs the real service with a stand-in for whisper-cli and for LibreTranslate.   python3 tests/test_translate_20261025.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
W = tempfile.mkdtemp(prefix='translate-test-')
fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


# A stand-in for whisper-cli: says which model and mode it was asked for.
FAKE = os.path.join(W, 'whisper')
open(FAKE, 'w').write('''#!/usr/bin/env python3
import sys, json
a = sys.argv
open(%r, 'a').write(json.dumps({'tr': '-tr' in a, 'lang': a[a.index('-l') + 1], 'model': a[a.index('-m') + 1].split('/')[-1]}) + '\\n')
print('Where is the water station?' if '-tr' in a else '水站在哪里')
print('auto-detected language: zh (p = 0.97)', file=sys.stderr)
''' % os.path.join(W, 'calls.log'))
os.chmod(FAKE, 0o755)
MODELS = os.path.join(W, 'models')
os.makedirs(MODELS)
open(os.path.join(MODELS, 'ggml-base.bin'), 'wb').write(b'0' * 1000)


class LT(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _j(self, o):
        b = json.dumps(o).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._j([{'code': 'en', 'name': 'English'}, {'code': 'es', 'name': 'Spanish'}])

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self._j({'translatedText': '[%s] %s' % (req['target'], req['q'])})


lt = HTTPServer(('127.0.0.1', 0), LT)
threading.Thread(target=lt.serve_forever, daemon=True).start()
os.environ.update(TRANSLATE_WHISPER=FAKE, TRANSLATE_MODEL=os.path.join(MODELS, 'ggml-base.bin'),
                  TRANSLATE_MODEL_BETTER=os.path.join(MODELS, 'ggml-small.bin'),
                  TRANSLATE_LT_URL='http://127.0.0.1:%d' % lt.server_port, TRANSLATE_PORT='0')
sys.path.insert(0, os.path.dirname(HERE))
import translate_service as ts  # noqa: E402

srv = ts.ThreadingHTTPServer(('127.0.0.1', 0), ts.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:%d' % srv.server_port
CLIP = os.path.join(W, 'clip.webm')
subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-f', 'lavfi', '-i', 'sine=frequency=300:duration=3',
                '-c:a', 'libopus', CLIP], check=True)
clip = open(CLIP, 'rb').read()


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=20) as r:
        return json.loads(r.read())


def post(path, data, ctype='audio/webm'):
    req = urllib.request.Request(BASE + path, data=data, headers={'Content-Type': ctype}, method='POST')
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def calls():
    try:
        lines = open(os.path.join(W, 'calls.log')).read().splitlines()
    except OSError:
        return []
    os.remove(os.path.join(W, 'calls.log'))
    return [json.loads(l) for l in lines]


print('\n--- status ---')
s = get('/translate/api/status')
check('listening ready, text translator up, no better model yet', s['listen'] and s['text'] and s['better'] is False, s)

print('\n--- listening ---')
r = post('/translate/api/listen', clip)
c = calls()
check('into English in one pass, the standard model', r['text'] == 'Where is the water station?' and r['heard'] == 'zh'
      and r['model'] == 'standard' and len(c) == 1 and c[0]['tr'] and c[0]['model'] == 'ggml-base.bin', (r, c))
r = post('/translate/api/listen?orig=1&to=es', clip)
c = calls()
check('"their own language too": a second pass in the language heard', r.get('original') == '水站在哪里'
      and len(c) == 2 and not c[1]['tr'] and c[1]['lang'] == 'zh', (r, c))
check('and the English is put into Spanish as well', r.get('translated') == '[es] Where is the water station?', r)
r = post('/translate/api/listen?q=better', clip)
check('"more accurate" without the bigger model falls back to the standard one', r['model'] == 'standard', r)
calls()
open(os.path.join(MODELS, 'ggml-small.bin'), 'wb').write(b'0' * 1000)
check('with the bigger model on the server, status says so', get('/translate/api/status')['better'] is True)
r = post('/translate/api/listen?q=better', clip)
c = calls()
check('"more accurate" uses it', r['model'] == 'better' and c[0]['model'] == 'ggml-small.bin', (r, c))

print('\n--- typed text ---')
r = post('/translate/api/text', json.dumps({'q': 'Hello', 'source': 'en', 'target': 'es'}).encode(), 'application/json')
check('typed text goes through the text translator', r.get('text') == '[es] Hello', r)

print('\n--- the page ---')
PAGE = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'site', 'info', 'translate', 'index.html')
if not os.path.exists(PAGE):
    # Inside the translator on a server the website page is elsewhere (the website folder): skip.
    print('  (page checks skipped: the website page is not inside this container)')
else:
    page = open(PAGE, encoding='utf-8').read()
    check('clips end at a pause, silence is not sent', 'QUIET_MS' in page and 'silence is not sent' in page and 'createAnalyser' in page)
    check('"say it out loud" with the phone\'s own voices', 'speechSynthesis' in page and 'Say it out loud' in page)
    check('the options: their own language, more accurate', 'id="orig"' in page and 'id="quality"' in page and 'q=' in page)
    check('hidden things stay hidden', '[hidden] { display: none !important; }' in page)

srv.shutdown()
lt.shutdown()
print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
