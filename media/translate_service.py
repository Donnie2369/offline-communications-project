"""Translator for the shelter (2026-10-19).

A small web service behind nginx at /translate/api/:

  POST /translate/api/listen     a short sound clip (cut at a pause, up to ~12 s) from the page's microphone;
                                 whisper.cpp (the captions program already on the server) turns any language it
                                 hears into English text in one step.  Options (2026-10-25 polish):
                                   ?to=<code>    the English is passed through the text translator as well
                                   ?orig=1       also the words in the speaker's own language (a second pass)
                                   ?q=better     the larger, more accurate model, if it is on the server
  POST /translate/api/text       {"q": "...", "source": "auto"|code, "target": code}: offline text translation
                                 through LibreTranslate (its own container, Argos language packs).
  POST /translate/api/speak      {"text": "...", "lang": code, "voice": "female"|"male"}: the text read aloud by
                                 a Piper voice on the server (2026-10-25), as a WAV file.  One female and one male
                                 voice per language where they exist (Manager > Shelter Feed > Video and live).
  GET  /translate/api/status     what works right now (speech model present, text translator up, languages,
                                 voices on the server).

Nothing is kept: each clip is deleted as soon as it is read.  One clip is worked on at a time (the processor
is small); others wait up to WAIT seconds and are then told "busy, try again".
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WHISPER = os.getenv('TRANSLATE_WHISPER', 'whisper-cli')
MODEL = os.getenv('TRANSLATE_MODEL', '/models/ggml-base.bin')
MODEL_BETTER = os.getenv('TRANSLATE_MODEL_BETTER', '/models/ggml-small.bin')   # optional, ~470 MB (2026-10-25)
LT_URL = os.getenv('TRANSLATE_LT_URL', 'http://libretranslate:5000').rstrip('/')
PORT = int(os.getenv('TRANSLATE_PORT', '8095'))
THREADS = max(1, int(os.getenv('TRANSLATE_THREADS', str(max(1, (os.cpu_count() or 2) // 2)))))
MAX_CLIP = int(os.getenv('TRANSLATE_MAX_CLIP_BYTES', str(3 * 1024 * 1024)))
MAX_TEXT = int(os.getenv('TRANSLATE_MAX_TEXT', '2000'))
WAIT = float(os.getenv('TRANSLATE_WAIT_SECONDS', '25'))
WORK = threading.Semaphore(1)
VOICES = os.getenv('TRANSLATE_VOICES', '/models/voices')
MAX_SPEAK = int(os.getenv('TRANSLATE_MAX_SPEAK', '600'))
SPEAK = threading.Semaphore(1)
_loaded = {}                                      # voice file -> PiperVoice (at most 3 kept in memory)

# whisper.cpp prints these for silence or noise; they are not speech.
NOISE = {'', '[blank_audio]', '[music]', '[silence]', '(music)', '[ music ]', '[noise]', '(silence)'}


def lt(path: str, payload=None, timeout: float = 20.0):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(LT_URL + path, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def lt_languages():
    try:
        return [{'code': l.get('code'), 'name': l.get('name')} for l in lt('/languages', timeout=4)]
    except Exception:
        return []


def translate_text(q: str, source: str, target: str) -> dict:
    out = lt('/translate', {'q': q, 'source': source or 'auto', 'target': target, 'format': 'text'})
    res = {'text': out.get('translatedText', '')}
    det = out.get('detectedLanguage') or {}
    if det.get('language'):
        res['detected'] = det.get('language')
    return res


def _whisper(model: str, wav: str, translate: bool, lang: str = 'auto'):
    args = [WHISPER, '-m', model, '-f', wav, '-l', lang or 'auto', '-nt', '-t', str(THREADS)]
    if translate:
        args.append('-tr')
    p = subprocess.run(args, capture_output=True, text=True, timeout=240)
    if p.returncode:
        raise RuntimeError('the speech program failed: %s' % (p.stderr or '').strip()[-200:])
    lines = [l.strip() for l in p.stdout.splitlines()]
    text = ' '.join(l for l in lines if l and l.lower() not in NOISE).strip()
    heard = ''
    for l in (p.stderr or '').splitlines():           # "auto-detected language: zh (p = 0.97)"
        if 'auto-detected language:' in l:
            heard = l.split('auto-detected language:')[1].split()[0].strip()
    return text, heard


def speech_to_english(blob: bytes, ctype: str, better: bool = False, original: bool = False) -> dict:
    model = MODEL_BETTER if better and os.path.isfile(MODEL_BETTER) else MODEL
    if not os.path.isfile(model) or not shutil.which(WHISPER):
        raise RuntimeError('the speech model is not on the server yet (Manager > Shelter Feed > captions model)')
    tmp = tempfile.mkdtemp(prefix='tr-')
    try:
        src = os.path.join(tmp, 'clip')
        wav = os.path.join(tmp, 'clip.wav')
        with open(src, 'wb') as f:
            f.write(blob)
        p = subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-y', '-i', src, '-ar', '16000', '-ac', '1',
                            '-c:a', 'pcm_s16le', wav], capture_output=True, timeout=60)
        if p.returncode or not os.path.exists(wav):
            raise ValueError('could not read that sound clip')
        text, heard = _whisper(model, wav, translate=True)
        res = {'text': text, 'heard': heard, 'model': 'better' if model == MODEL_BETTER else 'standard'}
        # The words as they were said, in the speaker's own language (only when it is not English already).
        if original and text and heard and heard != 'en':
            res['original'], _ = _whisper(model, wav, translate=False, lang=heard)
        return res
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def voice_index() -> dict:
    try:
        with open(os.path.join(VOICES, 'index.json'), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def voices_status() -> dict:
    """{'zh': ['female'], 'en': ['female', 'male'], ...} for the voices that are really on the server."""
    out = {}
    for lang, kinds in voice_index().items():
        have = sorted(k for k, v in (kinds or {}).items()
                      if isinstance(v, dict) and os.path.isfile(os.path.join(VOICES, os.path.basename(v.get('file', '')))))
        if have:
            out[lang] = have
    return out


def speak(text: str, lang: str, kind: str) -> tuple:
    """WAV bytes of the text, and which voice ('female'/'male') was used."""
    import io
    import wave
    from piper import PiperVoice, SynthesisConfig
    lang = (lang or '').split('-')[0].split('_')[0].lower()
    kinds = voice_index().get(lang) or {}
    pick = kind if kind in kinds else next((k for k in ('female', 'male') if k in kinds), None)
    if not pick:
        raise LookupError('no voice on the server for that language')
    v = kinds[pick]
    path = os.path.join(VOICES, os.path.basename(v['file']))
    if not os.path.isfile(path):
        raise LookupError('that voice is not on the server')
    voice = _loaded.get(path)
    if voice is None:
        voice = PiperVoice.load(path)
        if len(_loaded) >= 3:
            _loaded.pop(next(iter(_loaded)))
        _loaded[path] = voice
    cfg = SynthesisConfig(speaker_id=v.get('speaker')) if v.get('speaker') is not None else None

    def once() -> bytes:
        buf = io.BytesIO()
        with wave.open(buf, 'wb') as w:
            voice.synthesize_wav(text, w, cfg)
        return buf.getvalue()
    try:
        return once(), pick
    except Exception:
        if not getattr(voice, 'use_tashkeel', False):
            raise
        voice.use_tashkeel = False                # Arabic: read without adding vowel marks if that part fails
        return once(), pick


class Handler(BaseHTTPRequestHandler):
    server_version = 'kj6ttn-translate'

    def log_message(self, fmt, *args):         # no clip contents or addresses in the logs
        pass

    def _json(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self, limit: int) -> bytes:
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > limit:
            raise ValueError('too big' if n > limit else 'empty')
        return self.rfile.read(n)

    def do_GET(self):
        if self.path.split('?')[0].rstrip('/') == '/translate/api/status':
            langs = lt_languages()
            return self._json(200, {'listen': os.path.isfile(MODEL) and bool(shutil.which(WHISPER)),
                                    'better': os.path.isfile(MODEL_BETTER) and bool(shutil.which(WHISPER)),
                                    'voices': voices_status(),
                                    'text': bool(langs), 'languages': langs})
        self._json(404, {'error': 'not found'})

    def do_POST(self):
        path, _, query = self.path.partition('?')
        path = path.rstrip('/')
        try:
            if path == '/translate/api/text':
                req = json.loads(self._body(64 * 1024).decode('utf-8'))
                q = str(req.get('q', ''))[:MAX_TEXT]
                if not q.strip():
                    return self._json(400, {'error': 'nothing to translate'})
                try:
                    return self._json(200, translate_text(q, str(req.get('source', 'auto'))[:8], str(req.get('target', 'en'))[:8]))
                except urllib.error.URLError:
                    return self._json(503, {'error': 'the text translator is not running yet'})
            if path == '/translate/api/speak':
                req = json.loads(self._body(16 * 1024).decode('utf-8'))
                text = ' '.join(str(req.get('text', '')).split())[:MAX_SPEAK]
                if not text:
                    return self._json(400, {'error': 'nothing to say'})
                if not SPEAK.acquire(timeout=WAIT):
                    return self._json(503, {'error': 'busy; try again'})
                try:
                    try:
                        audio, used = speak(text, str(req.get('lang', ''))[:10], str(req.get('voice', 'female'))[:8])
                    except LookupError as e:
                        return self._json(404, {'error': str(e)})
                finally:
                    SPEAK.release()
                self.send_response(200)
                self.send_header('Content-Type', 'audio/wav')
                self.send_header('X-Voice', used)
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(audio)))
                self.end_headers()
                self.wfile.write(audio)
                return
            if path == '/translate/api/listen':
                blob = self._body(MAX_CLIP)
                opts = dict(part.split('=', 1) for part in query.split('&') if '=' in part)
                to = opts.get('to', '')[:5]
                if not WORK.acquire(timeout=WAIT):
                    return self._json(503, {'error': 'busy with another phone; trying again'})
                try:
                    res = speech_to_english(blob, self.headers.get('Content-Type', ''),
                                            better=opts.get('q') == 'better', original=opts.get('orig') == '1')
                finally:
                    WORK.release()
                if to and to != 'en' and res.get('text'):
                    try:
                        res['translated'] = translate_text(res['text'], 'en', to)['text']
                    except Exception:
                        res['translated_error'] = 'the text translator is not running yet'
                return self._json(200, res)
        except ValueError as e:
            return self._json(400, {'error': str(e)})
        except Exception as e:
            return self._json(500, {'error': str(e)[:200]})
        self._json(404, {'error': 'not found'})


if __name__ == '__main__':
    try:
        os.nice(10)                              # the website comes first
    except OSError:
        pass
    print('translate: listening on %d (speech model %s, %d threads, text via %s)'
          % (PORT, 'present' if os.path.isfile(MODEL) else 'MISSING', THREADS, LT_URL), flush=True)
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
