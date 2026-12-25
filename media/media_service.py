"""Video for the Shelter Feed (2026-10-17).

The owner, 2026-10-16/17: a news conference filmed on a phone should reach the
Shelter Feed with no internet; captions as a tick box (hearing impaired, or a
phone with no sound); and, besides a video file, live pictures from an iPad
or laptop camera or a USB camera with sound plugged into the server.

This service does the heavy work, and nothing else:

  * **Uploaded videos** (``<control>/jobs/<id>.json`` + ``incoming/<id>.upload``,
    written by the Manager): converted to one MP4 every phone plays (H.264 +
    AAC, at most 720 lines, "fast start"), a poster picture, and, if ticked,
    captions and a transcript made on this server by whisper.cpp.  An audio
    file becomes an M4A.
  * **Live** (``<control>/live/<id>.json``): from a browser camera (the
    Manager page sends one-second pieces into ``live/<id>/in.stream``) or a
    USB camera and microphone on the server.  Played to phones as HLS while
    it runs; kept as a recording (then converted and captioned like an
    upload) if the operator chose that.
  * **Captions model**: downloaded once, on request, while there is internet
    (``models/``).  Without it everything else works; captions wait for it.

Everything public goes in ``<out>/<id>/`` (``/info/media/<id>/`` on the
website): ``status.json`` (what the player page shows), ``video.mp4`` or
``audio.m4a``, ``poster.jpg``, ``captions.vtt``, ``transcript.txt``,
``live/index.m3u8``.  The Manager reads ``<control>/status.json`` and
``devices.json``.  Standard library only, plus ffmpeg and whisper-cli.
"""
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from typing import Dict, List, Optional

CONTROL = os.getenv('MEDIA_CONTROL', '/control')
OUT = os.getenv('MEDIA_OUT', '/out')
HOSTDEV = os.getenv('MEDIA_HOSTDEV', '/hostdev')
SYS = os.getenv('MEDIA_SYS', '/sys')
FFMPEG = os.getenv('MEDIA_FFMPEG', 'ffmpeg')
FFPROBE = os.getenv('MEDIA_FFPROBE', 'ffprobe')
WHISPER = os.getenv('MEDIA_WHISPER', 'whisper-cli')
MODEL_NAME = os.getenv('MEDIA_CAPTION_MODEL', 'ggml-base.bin')
MODEL_URL = os.getenv('MEDIA_CAPTION_MODEL_URL',
                      'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/' + MODEL_NAME)
# The larger, more accurate model for the Translate page's listening (2026-10-25), only on request.
BETTER_NAME = os.getenv('MEDIA_BETTER_MODEL', 'ggml-small.bin')
BETTER_URL = os.getenv('MEDIA_BETTER_MODEL_URL',
                       'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/' + BETTER_NAME)
# Voices for the Translate page's "Say it out loud" (2026-10-25): one female and one male voice per
# language where they exist, from the Piper voice collection, downloaded once on request.  For each language
# and voice the first name below that the collection has is taken ("#X" = speaker X of a several-speaker voice).
# Languages with no voice here use the phone's own voice (the page does this by itself).
# 5 Nov 2026: only voices free for any use are listed: trained from scratch (not from the "lessac" voice,
# whose recordings are for non-commercial research only) on public-domain recordings.  Checked from each
# voice's MODEL_CARD; see THIRD-PARTY-NOTICES.md.  The voices used before (amy, lessac, ryan, joe, hfc_male,
# and every voice for the other languages) are set aside by retire_voices() and no longer used.
# Add a voice here only after its MODEL_CARD shows a licence that allows any use AND a parent that does too.
VOICES_BASE = os.getenv('MEDIA_VOICES_BASE', 'https://huggingface.co/rhasspy/piper-voices/resolve/main/')
VOICE_CANDIDATES = {
    'en': {'female': ['en_US-kristin-medium', 'en_US-ljspeech-medium'],   # LibriVox / LJ Speech, public domain
           'male': ['en_US-norman-medium', 'en_US-john-medium']},         # LibriVox, public domain (john from kristin)
}
# Not sure from the voice notes which this one is: shown on the Manager as "check by ear".
VOICE_UNSURE = set()
# 2026-10-19: half the cores (was all but one) and a lower priority (nice 10 below), so video work never
# starves the public pages, the library or the forms on the 4-core kit.
THREADS = max(1, int(os.getenv('MEDIA_THREADS', str(max(1, (os.cpu_count() or 2) // 2)))))
POLL = float(os.getenv('MEDIA_POLL', '1'))
MAX_LINES = int(os.getenv('MEDIA_MAX_LINES', '720'))
LIVE_IDLE_PAUSE = float(os.getenv('MEDIA_LIVE_IDLE_PAUSE', '20'))       # seconds with no picture: "waiting"
LIVE_IDLE_STOP = float(os.getenv('MEDIA_LIVE_IDLE_STOP', '600'))        # ...and then the live ends by itself
SAFE_ID = re.compile(r'^[a-z0-9-]{6,64}$')


def utc(t: Optional[float] = None) -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() if t is None else t))


def read_json(path: str) -> Dict:
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path: str, data: Dict, public: bool = False) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = '%s.%d.tmp' % (path, threading.get_ident())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def log(text: str) -> None:
    print('%s %s' % (utc(), text), flush=True)


# --- the public status of one item ---------------------------------------------

class Item:
    """One video, audio or live item: its folder on the website and its status.json."""

    def __init__(self, item_id: str):
        self.id = item_id
        self.dir = os.path.join(OUT, item_id)
        os.makedirs(self.dir, exist_ok=True)
        os.chmod(self.dir, 0o755)

    def status(self) -> Dict:
        return read_json(os.path.join(self.dir, 'status.json'))

    def set(self, **fields) -> Dict:
        st = self.status()
        st.update(fields)
        st['id'] = self.id
        st['updated'] = utc()
        write_json(os.path.join(self.dir, 'status.json'), st)
        return st


# --- probing and converting ------------------------------------------------------

def probe(path: str) -> Dict:
    """{'video': bool, 'audio': bool, 'duration': seconds} or {'error': ...}."""
    try:
        p = subprocess.run([FFPROBE, '-v', 'error', '-show_entries', 'stream=codec_type:format=duration',
                            '-of', 'json', path], capture_output=True, text=True, timeout=120)
        data = json.loads(p.stdout or '{}')
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return {'error': 'could not read the file (%s)' % e}
    kinds = [s.get('codec_type') for s in data.get('streams') or []]
    try:
        duration = float((data.get('format') or {}).get('duration') or 0)
    except ValueError:
        duration = 0.0
    if 'video' not in kinds and 'audio' not in kinds:
        return {'error': 'this file has no video or sound in it that this server can read'}
    return {'video': 'video' in kinds, 'audio': 'audio' in kinds, 'duration': duration}


def run_ffmpeg(args: List[str], item: Optional[Item] = None, duration: float = 0, phase: str = '',
               base: int = 0, share: int = 100) -> None:
    """ffmpeg with progress into the item's status (base..base+share percent)."""
    cmd = [FFMPEG, '-hide_banner', '-nostdin', '-y'] + args
    if item and duration > 0:
        cmd = [FFMPEG, '-hide_banner', '-nostdin', '-y', '-progress', 'pipe:1', '-nostats'] + args
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE if item and duration > 0 else subprocess.DEVNULL,
                         stderr=subprocess.PIPE, text=True)
    last = 0.0
    if item and duration > 0:
        for line in p.stdout:
            if line.startswith('out_time_ms=') or line.startswith('out_time_us='):
                try:
                    done = int(line.split('=', 1)[1]) / 1e6
                except ValueError:
                    continue
                if time.time() - last > 2:
                    last = time.time()
                    pct = base + int(share * min(1.0, done / duration))
                    item.set(phase=phase, progress=pct)
    err = p.stderr.read()
    if p.wait() != 0:
        raise RuntimeError('ffmpeg: ' + (err.strip().splitlines() or ['failed'])[-1][:300])


def convert(src: str, item: Item, info: Dict) -> Dict:
    """The phone-friendly copy and the poster.  Returns the status fields to add."""
    d = item.dir
    if info.get('video'):
        tmp = os.path.join(d, 'video.part.mp4')
        # At most 720 lines on the short side; a portrait phone video stays portrait.
        vf = "scale=w='if(gte(iw,ih),-2,min(%d,iw))':h='if(gte(iw,ih),min(%d,ih),-2)',format=yuv420p" % (MAX_LINES, MAX_LINES)
        args = ['-i', src, '-map', '0:v:0', '-map', '0:a:0?', '-vf', vf, '-c:v', 'libx264', '-preset', 'veryfast',
                '-crf', '23', '-profile:v', 'high', '-level', '4.0', '-c:a', 'aac', '-b:a', '128k', '-ac', '2',
                '-movflags', '+faststart', '-threads', str(THREADS), tmp]
        run_ffmpeg(args, item, info.get('duration') or 0, 'Converting the video', 0, 80)
        os.replace(tmp, os.path.join(d, 'video.mp4'))
        at = '%.2f' % min(3.0, max(0.0, (info.get('duration') or 0) / 3))
        try:
            run_ffmpeg(['-ss', at, '-i', os.path.join(d, 'video.mp4'), '-frames:v', '1', '-vf', 'scale=640:-2',
                        '-q:v', '4', os.path.join(d, 'poster.jpg')])
        except RuntimeError:
            pass
        out = {'kind': 'video', 'file': 'video.mp4'}
        if os.path.exists(os.path.join(d, 'poster.jpg')):
            out['poster'] = 'poster.jpg'
    else:
        tmp = os.path.join(d, 'audio.part.m4a')
        run_ffmpeg(['-i', src, '-map', '0:a:0', '-c:a', 'aac', '-b:a', '128k', '-ac', '2', '-movflags', '+faststart',
                    tmp], item, info.get('duration') or 0, 'Converting the sound', 0, 80)
        os.replace(tmp, os.path.join(d, 'audio.m4a'))
        out = {'kind': 'audio', 'file': 'audio.m4a'}
    for n in os.listdir(d):
        os.chmod(os.path.join(d, n), 0o644)
    out['size'] = os.path.getsize(os.path.join(d, out['file']))
    return out


# --- captions ------------------------------------------------------------------------

def model_path() -> str:
    return os.path.join(CONTROL, 'models', MODEL_NAME)


def captions_ready() -> bool:
    return os.path.isfile(model_path()) and shutil.which(WHISPER) is not None


def make_captions(item: Item, media: str, duration: float) -> Dict:
    """captions.vtt and transcript.txt next to the video, by whisper.cpp, on this server."""
    d = item.dir
    wav = os.path.join(d, '.captions-audio.wav')
    try:
        item.set(phase='Making captions', progress=82, captions='working')
        run_ffmpeg(['-i', media, '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', wav])
        base = os.path.join(d, '.captions')
        p = subprocess.run([WHISPER, '-m', model_path(), '-f', wav, '-l', 'auto', '-t', str(THREADS),
                            '-ovtt', '-otxt', '-of', base, '-np'],
                           capture_output=True, text=True, timeout=max(600, int(duration * 20)))
        if p.returncode != 0 or not os.path.exists(base + '.vtt'):
            raise RuntimeError('whisper: ' + ((p.stderr or p.stdout).strip().splitlines() or ['failed'])[-1][:300])
        os.replace(base + '.vtt', os.path.join(d, 'captions.vtt'))
        text = ''
        if os.path.exists(base + '.txt'):
            with open(base + '.txt', encoding='utf-8', errors='replace') as f:
                text = ' '.join(line.strip() for line in f if line.strip())
            os.remove(base + '.txt')
        with open(os.path.join(d, 'transcript.txt'), 'w', encoding='utf-8') as f:
            f.write(text + '\n')
        for n in ('captions.vtt', 'transcript.txt'):
            os.chmod(os.path.join(d, n), 0o644)
        return {'captions': 'ready', 'captions_file': 'captions.vtt', 'transcript': 'transcript.txt'}
    finally:
        try:
            os.remove(wav)
        except OSError:
            pass


def voices_dir() -> str:
    return os.path.join(CONTROL, 'models', 'voices')


def installed_voices() -> Dict:
    return read_json(os.path.join(voices_dir(), 'index.json')) or {}


def _fetch(url: str, path: str, size: int, md5: str, state: Dict) -> None:
    """One file, checked by size and md5, written under a temporary name first."""
    import hashlib
    part = path + '.part'
    h = hashlib.md5()
    req = urllib.request.Request(url, headers={'User-Agent': 'kj6ttn-media'})
    with urllib.request.urlopen(req, timeout=60) as r, open(part, 'wb') as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            state['voices_done'] = state.get('voices_done', 0) + len(chunk)
            state['voices_changed'] = time.time()
    if size and os.path.getsize(part) != size:
        os.remove(part)
        raise RuntimeError('%s: the download stopped part way' % os.path.basename(path))
    if md5 and h.hexdigest() != md5:
        os.remove(part)
        raise RuntimeError('%s: the file did not check out (md5)' % os.path.basename(path))
    os.replace(part, path)


def _allowed_voice_keys() -> set:
    return {c.partition('#')[0] for kinds in VOICE_CANDIDATES.values() for names in kinds.values() for c in names}


def retire_voices() -> List[str]:
    """Stop using any downloaded voice that is no longer on the list (5 Nov 2026: the voices whose licence
    is for non-commercial use only).  Their files are moved, not deleted, to voices/retired/ (the owner can
    delete that folder), and they come off index.json so the Translate page never uses them again.
    Returns the voice names set aside."""
    idx = installed_voices()
    if not idx:
        return []
    allowed, keep, gone = _allowed_voice_keys(), {}, set()
    for lang, kinds in idx.items():
        for kind, v in (kinds or {}).items():
            if isinstance(v, dict) and v.get('key') in allowed:
                keep.setdefault(lang, {})[kind] = v
            elif isinstance(v, dict) and v.get('key'):
                gone.add(v['key'])
    if not gone:
        return []
    still = {v['key'] for kinds in keep.values() for v in kinds.values()}
    gone -= still
    retired = os.path.join(voices_dir(), 'retired')
    os.makedirs(retired, exist_ok=True)
    for key in sorted(gone):
        for ext in ('.onnx', '.onnx.json'):
            src = os.path.join(voices_dir(), key + ext)
            if os.path.exists(src):
                os.replace(src, os.path.join(retired, key + ext))
    write_json(os.path.join(voices_dir(), 'index.json'), keep)
    log('Voices set aside (licence for non-commercial use only), moved to %s: %s' % (retired, ', '.join(sorted(gone))))
    return sorted(gone)


def download_voices(state: Dict) -> None:
    """Fetch one female and one male voice per language (where they exist), with progress in state."""
    state.update(voices_state='downloading', voices_error='', voices_done=0, voices_total=0,
                 voices_started=time.time(), voices_changed=time.time(),
                 voices_step='getting the list of voices')       # 24 Nov 2026: for the progress line
    try:
        os.makedirs(voices_dir(), exist_ok=True)
        retire_voices()
        req = urllib.request.Request(VOICES_BASE + 'voices.json', headers={'User-Agent': 'kj6ttn-media'})
        with urllib.request.urlopen(req, timeout=60) as r:
            catalog = json.loads(r.read().decode('utf-8'))
        chosen, todo = {}, []
        for lang, kinds in VOICE_CANDIDATES.items():
            for kind, names in kinds.items():
                for cand in names:
                    key, _, speaker = cand.partition('#')
                    entry = catalog.get(key)
                    if not entry:
                        continue
                    sid = None
                    if speaker:
                        sid = (entry.get('speaker_id_map') or {}).get(speaker)
                        if sid is None:
                            continue
                    files = {p: f for p, f in (entry.get('files') or {}).items() if p.endswith('.onnx') or p.endswith('.onnx.json')}
                    if len(files) != 2:
                        continue
                    chosen.setdefault(lang, {})[kind] = {
                        'key': key, 'file': key + '.onnx', 'speaker': sid, 'name': entry.get('name', key),
                        'quality': entry.get('quality', ''), 'unsure': cand in VOICE_UNSURE or key in VOICE_UNSURE}
                    for p, f in files.items():
                        dest = os.path.join(voices_dir(), os.path.basename(p))
                        if not (os.path.exists(dest) and os.path.getsize(dest) == f.get('size_bytes')):
                            todo.append((VOICES_BASE + p, dest, int(f.get('size_bytes') or 0), f.get('md5_digest') or ''))
                    break
        seen, uniq = set(), []
        for t in todo:                              # a several-speaker voice used twice is fetched once
            if t[1] not in seen:
                seen.add(t[1])
                uniq.append(t)
        state['voices_total'] = sum(t[2] for t in uniq)
        state['voices_step'] = '' if uniq else 'all voices already here'
        state['voices_changed'] = time.time()
        for url, dest, size, md5 in uniq:
            _fetch(url, dest, size, md5, state)
        write_json(os.path.join(voices_dir(), 'index.json'), chosen)
        state.update(voices_state='ready', voices=chosen)
        log('Voices downloaded: %s' % ', '.join('%s %s' % (l, '+'.join(sorted(k))) for l, k in sorted(chosen.items())))
    except Exception as e:
        state.update(voices_state='failed', voices_error=str(e)[:300])
        log('Voices download failed: %s' % e)


def download_model(state: Dict, which: str = 'model') -> None:
    """Fetch a speech model once (needs internet), with progress in state.  ``which`` is 'model' (the
    captions model) or 'better' (the larger listening model for the Translate page, 2026-10-25)."""
    if which == 'better':
        path, url, what = os.path.join(CONTROL, 'models', BETTER_NAME), BETTER_URL, 'Better listening model'
    else:
        path, url, what = model_path(), MODEL_URL, 'Captions model'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = path + '.part'
    # 24 Nov 2026: start time, the time the last bytes arrived and the step, for the Manager's progress line.
    state.update({which + '_state': 'downloading', which + '_error': '', which + '_done': 0, which + '_total': 0,
                  which + '_started': time.time(), which + '_changed': time.time(),
                  which + '_step': 'connecting to the download site'})
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'kj6ttn-media'})
        with urllib.request.urlopen(req, timeout=60) as r, open(part, 'wb') as f:
            total = int(r.headers.get('Content-Length') or 0)
            state[which + '_total'] = total
            state[which + '_step'] = ''
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                state[which + '_done'] = state.get(which + '_done', 0) + len(chunk)
                state[which + '_changed'] = time.time()
        if total and os.path.getsize(part) != total:
            raise RuntimeError('the download stopped part way')
        if os.path.getsize(part) < 10_000_000:
            raise RuntimeError('what came back is not the model')
        os.replace(part, path)
        state.update({which + '_state': 'ready'})
        log('%s downloaded (%d MB)' % (what, os.path.getsize(path) // 1_000_000))
    except Exception as e:
        state.update({which + '_state': 'failed', which + '_error': str(e)[:300]})
        try:
            os.remove(part)
        except OSError:
            pass
        log('%s download failed: %s' % (what, e))


# --- devices on the server ------------------------------------------------------------

def devices() -> Dict:
    """USB cameras (/dev/videoN that capture) and sound cards with a microphone."""
    cams, mics = [], []
    for p in sorted(glob.glob(os.path.join(SYS, 'class', 'video4linux', 'video*')),
                    key=lambda x: int(re.sub(r'\D', '', os.path.basename(x)) or 0)):
        n = os.path.basename(p)
        try:
            with open(os.path.join(p, 'index')) as f:
                if f.read().strip() != '0':
                    continue                          # the second node of a camera is metadata
        except OSError:
            pass
        name = ''
        try:
            with open(os.path.join(p, 'name')) as f:
                name = f.read().strip()
        except OSError:
            pass
        if os.path.exists(os.path.join(HOSTDEV, n)):
            cams.append({'id': n, 'name': name or n})
    for p in sorted(glob.glob(os.path.join(SYS, 'class', 'sound', 'card*'))):
        try:
            with open(os.path.join(p, 'id')) as f:
                cid = f.read().strip()
        except OSError:
            continue
        num = re.sub(r'\D', '', os.path.basename(p))
        has_capture = bool(glob.glob(os.path.join(HOSTDEV, 'snd', 'pcmC%sD*c' % num)))
        if has_capture:
            usb = 'usb' in os.path.realpath(os.path.join(p, 'device'))
            mics.append({'id': cid, 'name': cid + (' (USB)' if usb else ''), 'usb': usb})
    return {'cameras': cams, 'mics': mics, 'at': utc()}


# --- live ---------------------------------------------------------------------------------

# Hardware video encoding for lives (2026-10-22): the gobox's Intel N150 (and the QTH's Intel graphics) can
# encode H.264 on the graphics chip (VA-API), a few % of the processor instead of about two cores.  Tried once
# at start with a one-second test; software (libx264) is used whenever it is not there or the test fails.
# MEDIA_HWENC=off forces software.
HW_DEVICE = os.getenv('MEDIA_HW_DEVICE', '/dev/dri/renderD128')
_ENCODER = {'kind': None}


def pick_encoder(run=subprocess.run) -> str:
    """'vaapi' when a hardware H.264 encode works here, else 'software'.  Decided once."""
    if _ENCODER['kind']:
        return _ENCODER['kind']
    kind = 'software'
    if os.getenv('MEDIA_HWENC', 'auto').lower() != 'off' and os.path.exists(HW_DEVICE):
        try:
            r = run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-init_hw_device', 'vaapi=va:%s' % HW_DEVICE,
                     '-filter_hw_device', 'va', '-f', 'lavfi', '-i', 'testsrc=size=1280x720:rate=30', '-t', '1',
                     '-vf', 'format=nv12,hwupload', '-c:v', 'h264_vaapi', '-f', 'null', '-'],
                    capture_output=True, timeout=30)
            if r.returncode == 0:
                kind = 'vaapi'
            else:
                log('hardware video encoding not available (%s); using software' %
                    ((r.stderr or b'').decode('utf-8', 'replace').strip().splitlines() or ['no reason'])[-1][:200])
        except (OSError, subprocess.SubprocessError) as e:
            log('hardware video encoding test failed (%s); using software' % e)
    _ENCODER['kind'] = kind
    log('live video encoding: %s' % ('hardware (VA-API)' if kind == 'vaapi' else 'software (libx264)'))
    return kind


def _scale() -> str:
    return "scale=w='if(gte(iw,ih),-2,min(%d,iw))':h='if(gte(iw,ih),min(%d,ih),-2)'" % (MAX_LINES, MAX_LINES)


def hls_args(out_dir: str, encoder: Optional[str] = None) -> List[str]:
    encoder = encoder or pick_encoder()
    if encoder == 'vaapi':
        video = ['-init_hw_device', 'vaapi=va:%s' % HW_DEVICE, '-filter_hw_device', 'va',
                 '-vf', _scale() + ',format=nv12,hwupload', '-c:v', 'h264_vaapi', '-bf', '0']
    else:
        video = ['-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'zerolatency', '-pix_fmt', 'yuv420p',
                 '-vf', _scale()]
    return video + [
            '-r', '30', '-g', '60', '-keyint_min', '60', '-sc_threshold', '0',
            '-b:v', '2000k', '-maxrate', '2500k', '-bufsize', '4000k',
            '-c:a', 'aac', '-b:a', '96k', '-ar', '44100', '-ac', '2',
            '-f', 'hls', '-hls_time', '2', '-hls_list_size', '0', '-hls_playlist_type', 'event',
            '-hls_flags', 'independent_segments+temp_file',
            '-hls_segment_filename', os.path.join(out_dir, 'seg%05d.ts'), os.path.join(out_dir, 'index.m3u8')]


class Live:
    """One live session, in its own thread."""

    def __init__(self, svc: 'Service', item_id: str, ctl: Dict):
        self.svc, self.id, self.ctl = svc, item_id, ctl
        self.item = Item(item_id)
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.proc: Optional[subprocess.Popen] = None
        self.stop_flag = False

    def ctl_path(self) -> str:
        return os.path.join(CONTROL, 'live', self.id + '.json')

    def stream_path(self) -> str:
        return os.path.join(CONTROL, 'live', self.id, 'in.stream')

    def want_stop(self) -> bool:
        c = read_json(self.ctl_path())
        return self.stop_flag or c.get('state') in ('stop', 'stopped') or not c

    def run(self):
        out_dir = os.path.join(self.item.dir, 'live')
        os.makedirs(out_dir, exist_ok=True)
        os.chmod(out_dir, 0o755)
        source = self.ctl.get('source')
        started = time.time()
        self.item.set(state='starting', kind='live', title=self.ctl.get('title', ''), started=utc(), phase='',
                      progress=0, source=source)
        try:
            try:
                if source == 'usb':
                    self._usb(out_dir)
                else:
                    self._browser(out_dir)
            except Exception as e:
                # Hardware encoding passed its test but this live failed at once: software from now on, try again.
                if _ENCODER['kind'] != 'vaapi' or time.time() - started > 15 or self.want_stop():
                    raise
                log('live %s: hardware encoding failed (%s); trying again in software' % (self.id, e))
                _ENCODER['kind'] = 'software'
                shutil.rmtree(out_dir, ignore_errors=True)
                os.makedirs(out_dir, exist_ok=True)
                if source == 'usb':
                    self._usb(out_dir)
                else:
                    self._browser(out_dir)
        except Exception as e:
            log('live %s: %s' % (self.id, e))
            self.item.set(state='error', error=str(e)[:300])
        finally:
            c = read_json(self.ctl_path())
            c.update(state='stopped', stopped=utc())
            write_json(self.ctl_path(), c)
        if os.path.exists(os.path.join(out_dir, 'index.m3u8')) and self.ctl.get('keep', True):
            self.item.set(state='processing', phase='Saving the recording', progress=0, live_ended=utc(),
                          seconds=int(time.time() - started))
            self.svc.queue_recording(self.id, self.ctl)
        else:
            shutil.rmtree(out_dir, ignore_errors=True)
            if self.item.status().get('state') != 'error':
                self.item.set(state='ended', live_ended=utc())

    def _watch(self, out_dir: str, fed=None):
        """While ffmpeg runs: show "live" once there is a picture; stop when asked."""
        while self.proc.poll() is None:
            if os.path.exists(os.path.join(out_dir, 'index.m3u8')):
                st = self.item.status()
                waiting = fed is not None and time.time() - fed() > LIVE_IDLE_PAUSE
                want = 'waiting' if waiting else 'live'
                if st.get('state') != want:
                    self.item.set(state=want, hls='live/index.m3u8')
            if self.want_stop():
                return True
            time.sleep(1)
        return False

    def _usb(self, out_dir: str):
        cam = self.ctl.get('camera', '')
        if not re.match(r'^video\d+$', cam or ''):
            raise RuntimeError('no camera chosen')
        args = [FFMPEG, '-hide_banner', '-loglevel', 'error', '-f', 'v4l2', '-thread_queue_size', '512',
                '-framerate', '30', '-video_size', '1280x720', '-i', os.path.join(HOSTDEV, cam)]
        mic = self.ctl.get('mic', '')
        if mic and re.match(r'^[A-Za-z0-9_-]+$', mic):
            args += ['-f', 'alsa', '-thread_queue_size', '1024', '-i', 'plughw:CARD=%s' % mic, '-map', '0:v', '-map', '1:a']
        else:
            args += ['-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo', '-map', '0:v', '-map', '1:a', '-shortest']
        args += hls_args(out_dir)
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        asked = self._watch(out_dir)
        if asked and self.proc.poll() is None:
            try:
                self.proc.stdin.write(b'q')
                self.proc.stdin.flush()
            except OSError:
                pass
            try:
                self.proc.wait(15)
            except subprocess.TimeoutExpired:
                self.proc.send_signal(signal.SIGINT)
                self.proc.wait(15)
        if self.proc.returncode not in (0, 255) and not asked:
            err = (self.proc.stderr.read() or b'').decode('utf-8', 'replace').strip().splitlines()
            raise RuntimeError('the camera stopped: ' + (err[-1] if err else 'unknown')[:300])

    def _browser(self, out_dir: str):
        path = self.stream_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'ab').close()
        args = [FFMPEG, '-hide_banner', '-loglevel', 'error', '-fflags', '+genpts', '-i', 'pipe:0'] + hls_args(out_dir)
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        last = {'t': time.time()}

        def feed():
            pos = 0
            try:
                with open(path, 'rb') as f:
                    while True:
                        chunk = f.read(1 << 16)
                        if chunk:
                            pos += len(chunk)
                            last['t'] = time.time()
                            self.proc.stdin.write(chunk)
                            self.proc.stdin.flush()
                            continue
                        if self.want_stop():
                            break
                        if time.time() - last['t'] > LIVE_IDLE_STOP:
                            log('live %s: no picture for %d s, ending' % (self.id, LIVE_IDLE_STOP))
                            break
                        time.sleep(0.2)
            except (OSError, ValueError):
                pass
            finally:
                try:
                    self.proc.stdin.close()
                except OSError:
                    pass

        t = threading.Thread(target=feed, daemon=True)
        t.start()
        self._watch(out_dir, fed=lambda: last['t'])
        t.join(30)
        try:
            self.proc.wait(60)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        try:
            os.remove(path)
        except OSError:
            pass


# --- the service ----------------------------------------------------------------------------

class Service:
    def __init__(self):
        for d in ('jobs', 'incoming', 'live', 'models'):
            os.makedirs(os.path.join(CONTROL, d), exist_ok=True)
        os.makedirs(OUT, exist_ok=True)
        try:
            retire_voices()                     # 5 Nov 2026: voices whose licence no longer fits
        except Exception as e:
            log('could not set aside old voices: %s' % e)
        self.state: Dict = {'started': utc(), 'model_state': 'ready' if os.path.isfile(model_path()) else 'missing',
                            'better_state': 'ready' if os.path.isfile(os.path.join(CONTROL, 'models', BETTER_NAME))
                            else 'missing',
                            'voices_state': 'ready' if installed_voices() else 'missing', 'voices': installed_voices()}
        self.lives: Dict[str, Live] = {}
        self.work = threading.Lock()
        self.worker: Optional[threading.Thread] = None
        self._recordings: List = []
        self._last_devices = 0.0

    # --- jobs -------------------------------------------------------------------------------
    def job_path(self, item_id: str) -> str:
        return os.path.join(CONTROL, 'jobs', item_id + '.json')

    def queue_recording(self, item_id: str, ctl: Dict) -> None:
        write_json(self.job_path(item_id), {'id': item_id, 'state': 'queued', 'source': 'live',
                                            'captions': bool(ctl.get('captions')), 'title': ctl.get('title', ''),
                                            'queued': utc()})

    def next_job(self) -> Optional[Dict]:
        jobs = []
        for p in glob.glob(os.path.join(CONTROL, 'jobs', '*.json')):
            j = read_json(p)
            if j.get('state') == 'queued' and SAFE_ID.match(j.get('id', '')):
                jobs.append(j)
            elif j.get('state') == 'captions-waiting' and captions_ready():
                jobs.append(j)
        jobs.sort(key=lambda j: j.get('queued', ''))
        return jobs[0] if jobs else None

    def do_job(self, job: Dict) -> None:
        item = Item(job['id'])
        jp = self.job_path(job['id'])
        job.update(state='working', began=utc())
        write_json(jp, job)
        try:
            if job.get('state_before') == 'captions-waiting' or job.get('only_captions'):
                st = item.status()
                media = os.path.join(item.dir, st.get('file', 'video.mp4'))
                fields = make_captions(item, media, st.get('duration') or 0)
                item.set(state='ready', phase='', progress=100, **fields)
                job.update(state='done', finished=utc())
                write_json(jp, job)
                return
            if job.get('source') == 'live':
                src = os.path.join(item.dir, 'live', 'index.m3u8')
                joined = os.path.join(item.dir, 'recording.part.mp4')
                item.set(state='processing', phase='Saving the recording', progress=5)
                run_ffmpeg(['-i', src, '-c', 'copy', '-bsf:a', 'aac_adtstoasc', '-movflags', '+faststart', joined])
                os.replace(joined, os.path.join(item.dir, 'video.mp4'))
                shutil.rmtree(os.path.join(item.dir, 'live'), ignore_errors=True)
                info = probe(os.path.join(item.dir, 'video.mp4'))
                if info.get('error'):
                    raise RuntimeError(info['error'])
                try:
                    run_ffmpeg(['-ss', '%.2f' % min(3.0, info['duration'] / 3), '-i', os.path.join(item.dir, 'video.mp4'),
                                '-frames:v', '1', '-vf', 'scale=640:-2', '-q:v', '4', os.path.join(item.dir, 'poster.jpg')])
                except RuntimeError:
                    pass
                out = {'kind': 'video', 'file': 'video.mp4', 'size': os.path.getsize(os.path.join(item.dir, 'video.mp4'))}
                if os.path.exists(os.path.join(item.dir, 'poster.jpg')):
                    out['poster'] = 'poster.jpg'
                for n in os.listdir(item.dir):
                    os.chmod(os.path.join(item.dir, n), 0o644 if os.path.isfile(os.path.join(item.dir, n)) else 0o755)
                src_for_captions = os.path.join(item.dir, 'video.mp4')
            else:
                src = os.path.join(CONTROL, 'incoming', job['id'] + '.upload')
                item.set(state='processing', phase='Reading the file', progress=0, kind='', title=job.get('title', ''))
                info = probe(src)
                if info.get('error'):
                    raise RuntimeError(info['error'])
                out = convert(src, item, info)
                src_for_captions = os.path.join(item.dir, out['file'])
            out['duration'] = info.get('duration') or 0
            item.set(**out)
            if job.get('captions') and info.get('audio', True):
                if captions_ready():
                    try:
                        out.update(make_captions(item, src_for_captions, out['duration']))
                    except Exception as e:
                        log('captions for %s failed: %s' % (job['id'], e))
                        out.update(captions='failed', captions_error=str(e)[:200])
                    job_state = 'done'
                else:
                    out['captions'] = 'waiting'          # made when the captions model is downloaded
                    job_state = 'captions-waiting'
            else:
                job_state = 'done'
            item.set(state='ready', phase='', progress=100, ready=utc(), **out)
            if job.get('source') != 'live':
                try:
                    os.remove(os.path.join(CONTROL, 'incoming', job['id'] + '.upload'))
                except OSError:
                    pass
            job.update(state=job_state, finished=utc())
            if job_state == 'captions-waiting':
                job['state_before'] = 'captions-waiting'
        except Exception as e:
            log('job %s failed: %s' % (job.get('id'), e))
            item.set(state='error', error=str(e)[:300], phase='')
            job.update(state='failed', error=str(e)[:300], finished=utc())
        write_json(jp, job)

    def worker_loop(self):
        while True:
            job = self.next_job()
            if job is None:
                return
            if job.get('state') == 'captions-waiting':
                job['state_before'] = 'captions-waiting'
            self.do_job(job)

    # --- the loop -------------------------------------------------------------------------
    def tick(self):
        # Captions model download, when the Manager asks.
        req = os.path.join(CONTROL, 'models', 'download.json')
        if os.path.exists(req) and self.state.get('model_state') != 'downloading':
            try:
                os.remove(req)
            except OSError:
                pass
            threading.Thread(target=download_model, args=(self.state,), daemon=True).start()
        # The better listening model for the Translate page (2026-10-25), when the Manager asks.
        req = os.path.join(CONTROL, 'models', 'download-better.json')
        if os.path.exists(req) and self.state.get('better_state') != 'downloading':
            try:
                os.remove(req)
            except OSError:
                pass
            threading.Thread(target=download_model, args=(self.state, 'better'), daemon=True).start()
        # Voices for "Say it out loud" on the Translate page (2026-10-25), when the Manager asks.
        req = os.path.join(CONTROL, 'models', 'download-voices.json')
        if os.path.exists(req) and self.state.get('voices_state') != 'downloading':
            try:
                os.remove(req)
            except OSError:
                pass
            threading.Thread(target=download_voices, args=(self.state,), daemon=True).start()
        # Live sessions.
        for p in glob.glob(os.path.join(CONTROL, 'live', '*.json')):
            item_id = os.path.basename(p)[:-5]
            if not SAFE_ID.match(item_id):
                continue
            ctl = read_json(p)
            live = self.lives.get(item_id)
            if ctl.get('state') == 'start' and (live is None or not live.thread.is_alive()):
                ctl['state'] = 'running'
                write_json(p, ctl)
                live = self.lives[item_id] = Live(self, item_id, ctl)
                live.thread.start()
                log('live %s started (%s)' % (item_id, ctl.get('source')))
            elif ctl.get('state') == 'running' and (live is None or not live.thread.is_alive()):
                # The service restarted during a live: it cannot be picked up again.
                ctl['state'] = 'stopped'
                write_json(p, ctl)
                if os.path.exists(os.path.join(OUT, item_id, 'live', 'index.m3u8')) and ctl.get('keep', True):
                    Item(item_id).set(state='processing', phase='Saving the recording')
                    self.queue_recording(item_id, ctl)
                else:
                    Item(item_id).set(state='ended')
        # Converting and captions, one at a time.
        if (self.worker is None or not self.worker.is_alive()) and self.next_job() is not None:
            self.worker = threading.Thread(target=self.worker_loop, daemon=True)
            self.worker.start()
        # Status for the Manager.
        if time.time() - self._last_devices > 10:
            self._last_devices = time.time()
            try:
                write_json(os.path.join(CONTROL, 'devices.json'), devices())
            except Exception as e:
                log('device list failed: %s' % e)
        self.state.update(updated=utc(), captions_tool=shutil.which(WHISPER) is not None,
                          model_state=self.state.get('model_state') if self.state.get('model_state') in
                          ('downloading', 'failed') else ('ready' if os.path.isfile(model_path()) else 'missing'),
                          busy=bool(self.worker and self.worker.is_alive()),
                          lives=[k for k, v in self.lives.items() if v.thread.is_alive()])
        write_json(os.path.join(CONTROL, 'status.json'), self.state)

    def run_forever(self):
        # Sound cards: ALSA only looks in /dev/snd, so point it at the server's (seen at /hostdev).
        if os.path.isdir(os.path.join(HOSTDEV, 'snd')) and not os.path.exists('/dev/snd'):
            try:
                os.symlink(os.path.join(HOSTDEV, 'snd'), '/dev/snd')
            except OSError as e:
                log('sound cards not reachable: %s' % e)
        log('Media service started (threads %d, captions tool %s, model %s)'
            % (THREADS, 'yes' if shutil.which(WHISPER) else 'no', self.state['model_state']))
        for p in glob.glob(os.path.join(CONTROL, 'jobs', '*.json')):     # cut short by a restart
            j = read_json(p)
            if j.get('state') == 'working':
                j['state'] = 'captions-waiting' if j.get('state_before') == 'captions-waiting' else 'queued'
                write_json(p, j)
        while True:
            try:
                self.tick()
            except Exception as e:
                print('error: %s' % e, file=sys.stderr, flush=True)
            time.sleep(POLL)


if __name__ == '__main__':
    try:
        os.nice(int(os.getenv('MEDIA_NICE', '10')))   # ffmpeg and whisper inherit it
    except (OSError, ValueError):
        pass
    pick_encoder()                                    # decide hardware or software video once, and log it
    Service().run_forever()
