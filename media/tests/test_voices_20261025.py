"""Voices for "Say it out loud" (2026-10-25; 5 Nov 2026 only voices free for any use): the download, setting aside
old voices, and speaking with the real Piper program.

A stand-in for the Piper voice collection is served from a temporary folder; the voices are tiny test models
(tests/data/fake-voice*.onnx) that make a short tone, so the whole path runs with no internet.
    python3 tests/test_voices_20261025.py        (needs piper-tts, as in the media image)
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import urllib.request
import wave
import io
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
TMP = tempfile.mkdtemp(prefix='voices-test-')
HAVE_DATA = os.path.exists(os.path.join(DATA, 'fake-voice.onnx'))
fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


# --- a stand-in voice collection: a few of the real names, with the tiny test models ---
SITE = os.path.join(TMP, 'site')


def add(key, src, speakers=None):
    lang = key.split('-')[0]
    folder = os.path.join(SITE, lang[:2], lang, key.split('-')[1], key.split('-')[2])
    os.makedirs(folder, exist_ok=True)
    files = {}
    for ext, s in (('.onnx', src + '.onnx'), ('.onnx.json', src + '.onnx.json')):
        dest = os.path.join(folder, key + ext)
        if HAVE_DATA:
            shutil.copy(os.path.join(DATA, s), dest)
        else:                                       # no test models here: stand-in bytes (download checks only)
            open(dest, 'wb').write(('stand-in %s\n' % key).encode() * 50)
        rel = os.path.relpath(dest, SITE)
        files[rel] = {'size_bytes': os.path.getsize(dest), 'md5_digest': hashlib.md5(open(dest, 'rb').read()).hexdigest()}
    return key, {'key': key, 'name': key.split('-')[1], 'quality': key.split('-')[2], 'files': files,
                 'speaker_id_map': speakers or {}}


catalog = dict([
    add('en_US-kristin-medium', 'fake-voice'),
    add('en_US-john-medium', 'fake-voice'),           # norman is missing here: the next name (john) is used
    add('en_US-amy-medium', 'fake-voice'),            # in the collection but not on our list: never fetched
    add('es_ES-sharvard-medium', 'fake-voice-multi', {'M': 0, 'F': 1}),   # likewise (licence, 5 Nov 2026)
])
json.dump(catalog, open(os.path.join(SITE, 'voices.json'), 'w'))
web = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=SITE))
SimpleHTTPRequestHandler.log_message = lambda *a: None
threading.Thread(target=web.serve_forever, daemon=True).start()

os.environ.update({'MEDIA_CONTROL': os.path.join(TMP, 'control'), 'MEDIA_OUT': os.path.join(TMP, 'out'),
                   'MEDIA_VOICES_BASE': 'http://127.0.0.1:%d/' % web.server_port})
os.makedirs(os.path.join(TMP, 'control', 'models'))
sys.path.insert(0, os.path.dirname(HERE))
import media_service as ms  # noqa: E402

print('\n--- setting aside the old voices (5 Nov 2026: licence for non-commercial use only) ---')
vd = ms.voices_dir()
os.makedirs(vd, exist_ok=True)
for k in ('en_US-amy-medium', 'es_ES-sharvard-medium'):
    for ext in ('.onnx', '.onnx.json'):
        open(os.path.join(vd, k + ext), 'wb').write(b'old voice')
json.dump({'en': {'female': {'key': 'en_US-amy-medium', 'file': 'en_US-amy-medium.onnx'}},
           'es': {'female': {'key': 'es_ES-sharvard-medium', 'file': 'es_ES-sharvard-medium.onnx', 'speaker': 1},
                  'male': {'key': 'es_ES-sharvard-medium', 'file': 'es_ES-sharvard-medium.onnx', 'speaker': 0}}},
          open(os.path.join(vd, 'index.json'), 'w'))
gone = ms.retire_voices()
check('old voices are set aside', gone == ['en_US-amy-medium', 'es_ES-sharvard-medium'], gone)
check('...moved to voices/retired, not deleted', sorted(os.listdir(os.path.join(vd, 'retired'))) ==
      ['en_US-amy-medium.onnx', 'en_US-amy-medium.onnx.json', 'es_ES-sharvard-medium.onnx', 'es_ES-sharvard-medium.onnx.json'],
      os.listdir(os.path.join(vd, 'retired')))
check('...and taken off the list the Translate page reads', json.load(open(os.path.join(vd, 'index.json'))) == {})
check('running it again changes nothing', ms.retire_voices() == [])

print('\n--- downloading the voices ---')
state = {}
ms.download_voices(state)
idx = json.load(open(os.path.join(ms.voices_dir(), 'index.json')))
check('download finished', state.get('voices_state') == 'ready', state)
check('English: a female and a male voice, free for any use', idx['en']['female']['key'] == 'en_US-kristin-medium'
      and idx['en']['male']['key'] == 'en_US-john-medium', idx.get('en'))
check('only English has server voices; other languages use the phone\'s own voice', list(idx) == ['en'], list(idx))
files = sorted(f for f in os.listdir(ms.voices_dir()) if f != 'retired')
check('only the listed voices are fetched', files == ['en_US-john-medium.onnx', 'en_US-john-medium.onnx.json', 'index.json',
      'en_US-kristin-medium.onnx', 'en_US-kristin-medium.onnx.json'] or set(files) == {'en_US-john-medium.onnx', 'en_US-john-medium.onnx.json',
      'en_US-kristin-medium.onnx', 'en_US-kristin-medium.onnx.json', 'index.json'}, files)
before = state['voices_done']
state2 = {}
ms.download_voices(state2)
check('downloading again only fetches what is missing (nothing here)', state2.get('voices_done', 0) == 0
      and state2['voices_state'] == 'ready', state2)
os.remove(os.path.join(ms.voices_dir(), 'en_US-kristin-medium.onnx'))
bad = os.path.join(SITE, 'en', 'en_US', 'kristin', 'medium', 'en_US-kristin-medium.onnx')
raw = bytearray(open(bad, 'rb').read()); raw[100] ^= 0xFF
open(bad, 'wb').write(bytes(raw))   # same size, but no longer matches its checksum
state3 = {}
ms.download_voices(state3)
check('a file that does not check out is refused, nothing half-written left', state3['voices_state'] == 'failed'
      and 'did not check out' in state3['voices_error'] and not os.path.exists(os.path.join(ms.voices_dir(), 'en_US-kristin-medium.onnx.part')), state3)
raw[100] ^= 0xFF
open(bad, 'wb').write(bytes(raw))   # put it back
ms.download_voices({})

if not HAVE_DATA:
    web.shutdown()
    shutil.rmtree(TMP, ignore_errors=True)
    print('\n  (speaking checks skipped: the tiny test voices in tests/data are not here)')
    print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
    sys.exit(1 if fails else 0)
print('\n--- speaking (the translator, with the real Piper program) ---')
os.environ.update({'TRANSLATE_VOICES': ms.voices_dir(), 'TRANSLATE_MODEL': os.path.join(TMP, 'none.bin'),
                   'TRANSLATE_LT_URL': 'http://127.0.0.1:9', 'TRANSLATE_PORT': '0'})
import translate_service as ts  # noqa: E402
srv = ts.ThreadingHTTPServer(('127.0.0.1', 0), ts.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:%d' % srv.server_port


def speak(text, lang, voice):
    req = urllib.request.Request(BASE + '/translate/api/speak', method='POST', headers={'Content-Type': 'application/json'},
                                 data=json.dumps({'text': text, 'lang': lang, 'voice': voice}).encode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.headers.get('Content-Type'), r.headers.get('X-Voice'), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get('Content-Type'), None, e.read()


with urllib.request.urlopen(BASE + '/translate/api/status', timeout=20) as r:
    st = json.loads(r.read())
check('status lists the voices on the server', st['voices'] == {'en': ['female', 'male']}, st.get('voices'))
code, ctype, used, body = speak('Where is the water station?', 'en', 'male')
w = wave.open(io.BytesIO(body)) if code == 200 else None
check('English, male: a WAV file comes back', code == 200 and ctype == 'audio/wav' and used == 'male' and w and w.getnframes() > 1000,
      (code, ctype, used, len(body)))
code, ctype, used, body = speak('Hola, ¿dónde está el agua?', 'es', 'female')
check('Spanish: no server voice now, so the page uses the phone\'s own voice', code == 404, code)
code, ctype, used, body = speak('안녕하세요', 'ko', 'female')
check('Korean: no server voice, so the page uses the phone\'s own voice', code == 404, code)
code, ctype, used, body = speak('   ', 'en', 'female')
check('nothing to say: refused', code == 400, code)

print('\n--- the page ---')
PAGE = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'site', 'info', 'translate', 'index.html')
if not os.path.exists(PAGE):
    # Inside the translator on a server the website page is elsewhere (the website folder): skip.
    print('  (page checks skipped: the website page is not inside this container)')
else:
    page = open(PAGE, encoding='utf-8').read()
    check('Female / Male choice, remembered on the phone', 'id="voice"' in page and '>Female<' in page and '>Male<' in page and 'kj-voice' in page)
    check('server voice first, the phone\'s own voice when there is none', '/translate/api/speak' in page and 'phoneSay(' in page)

srv.shutdown()
web.shutdown()
shutil.rmtree(TMP, ignore_errors=True)
print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
