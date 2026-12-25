"""Checks for the media service (2026-10-17), with real ffmpeg and a stand-in for whisper.

Run: python tests/test_media.py   (needs ffmpeg and ffprobe)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp()
os.environ.update({'MEDIA_CONTROL': os.path.join(TMP, 'control'), 'MEDIA_OUT': os.path.join(TMP, 'out'),
                   'MEDIA_HOSTDEV': os.path.join(TMP, 'dev'), 'MEDIA_SYS': os.path.join(TMP, 'sys'),
                   'MEDIA_POLL': '0.2', 'MEDIA_LIVE_IDLE_PAUSE': '3', 'MEDIA_LIVE_IDLE_STOP': '600',
                   'MEDIA_WHISPER': os.path.join(TMP, 'fake-whisper')})
# A stand-in for whisper-cli: writes a caption file and a transcript.
with open(os.environ['MEDIA_WHISPER'], 'w') as f:
    f.write('#!/bin/sh\nwhile [ $# -gt 0 ]; do [ "$1" = -of ] && OF="$2"; shift; done\n'
            'printf "WEBVTT\\n\\n00:00:00.000 --> 00:00:02.000\\nThe shelter opens at noon.\\n" > "$OF.vtt"\n'
            'printf "The shelter opens at noon.\\n" > "$OF.txt"\n')
os.chmod(os.environ['MEDIA_WHISPER'], 0o755)
sys.path.insert(0, os.path.dirname(HERE))
import media_service as ms  # noqa: E402

FAILS = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        FAILS.append(label)
        print('       ', str(detail)[:1500])


def ff(*args):
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y'] + list(args), check=True)


def wait_for(fn, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.3)
    return fn()


svc = ms.Service()
stop = {'v': False}


def loop():
    while not stop['v']:
        svc.tick()
        time.sleep(0.2)


threading.Thread(target=loop, daemon=True).start()
C, O = os.environ['MEDIA_CONTROL'], os.environ['MEDIA_OUT']


def submit(item_id, src, captions=True):
    shutil.copy(src, os.path.join(C, 'incoming', item_id + '.upload'))
    ms.write_json(os.path.join(C, 'jobs', item_id + '.json'),
                  {'id': item_id, 'state': 'queued', 'captions': captions, 'title': 'Test', 'queued': ms.utc()})


def status(item_id):
    return ms.read_json(os.path.join(O, item_id, 'status.json'))


print('--- a phone video (portrait, .mov, 1080x1920) ---')
src = os.path.join(TMP, 'phone.mov')
ff('-f', 'lavfi', '-i', 'testsrc2=size=1080x1920:rate=30', '-f', 'lavfi', '-i', 'sine=frequency=440',
   '-t', '6', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', src)
submit('vid-aaaaaa', src, captions=False)
st = wait_for(lambda: status('vid-aaaaaa') if status('vid-aaaaaa').get('state') in ('ready', 'error') else None)
check('it is converted and ready', st and st['state'] == 'ready' and st['kind'] == 'video', st)
info = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json',
                                  os.path.join(O, 'vid-aaaaaa', 'video.mp4')], capture_output=True, text=True).stdout)
v = [s for s in info['streams'] if s['codec_type'] == 'video'][0]
check('H.264 with sound, every phone plays it', v['codec_name'] == 'h264'
      and any(s['codec_type'] == 'audio' and s['codec_name'] == 'aac' for s in info['streams']), info)
check('portrait stays portrait, at most 720 across the short side', v['width'] == 720 and v['height'] == 1280, (v['width'], v['height']))
check('a poster picture is made', os.path.exists(os.path.join(O, 'vid-aaaaaa', 'poster.jpg')))
with open(os.path.join(O, 'vid-aaaaaa', 'video.mp4'), 'rb') as f:
    head = f.read(200)
check('"fast start": it plays before it has all downloaded', head.find(b'moov') != -1 and head.find(b'moov') < head.find(b'mdat') if b'mdat' in head else b'moov' in head)
check('the uploaded original is removed', not os.path.exists(os.path.join(C, 'incoming', 'vid-aaaaaa.upload')))
check('no captions asked, none made', not os.path.exists(os.path.join(O, 'vid-aaaaaa', 'captions.vtt')))

print('\n--- captions ticked, before the model is downloaded ---')
src2 = os.path.join(TMP, 'news.webm')
ff('-f', 'lavfi', '-i', 'testsrc2=size=1920x1080:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=300',
   '-t', '4', '-c:v', 'libvpx', '-b:v', '1M', '-c:a', 'libopus', src2)
submit('vid-bbbbbb', src2, captions=True)
st = wait_for(lambda: status('vid-bbbbbb') if status('vid-bbbbbb').get('state') in ('ready', 'error') else None)
check('the video is ready at once; captions wait for the model', st and st['state'] == 'ready' and st.get('captions') == 'waiting', st)
v = [s for s in json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json',
                                           os.path.join(O, 'vid-bbbbbb', 'video.mp4')], capture_output=True, text=True).stdout)['streams'] if s['codec_type'] == 'video'][0]
check('a 1080p WebM becomes 1280x720 MP4', (v['width'], v['height']) == (1280, 720), (v['width'], v['height']))
os.makedirs(os.path.join(C, 'models'), exist_ok=True)
with open(os.path.join(C, 'models', ms.MODEL_NAME), 'wb') as f:
    f.write(b'model')
st = wait_for(lambda: status('vid-bbbbbb') if status('vid-bbbbbb').get('captions') in ('ready', 'failed') else None, 60)
check('once the model is there, the waiting captions are made', st and st.get('captions') == 'ready'
      and open(os.path.join(O, 'vid-bbbbbb', 'captions.vtt')).read().startswith('WEBVTT')
      and 'noon' in open(os.path.join(O, 'vid-bbbbbb', 'transcript.txt')).read(), st)

print('\n--- an audio-only file ---')
src3 = os.path.join(TMP, 'voice.m4a')
ff('-f', 'lavfi', '-i', 'sine=frequency=500', '-t', '3', '-c:a', 'aac', src3)
submit('aud-cccccc', src3, captions=True)
st = wait_for(lambda: status('aud-cccccc') if status('aud-cccccc').get('state') in ('ready', 'error') and status('aud-cccccc').get('captions') != 'working' else None)
check('sound only becomes an M4A, with captions', st and st['kind'] == 'audio' and st['file'] == 'audio.m4a'
      and st.get('captions') == 'ready', st)

print('\n--- something that is not a video ---')
bad = os.path.join(TMP, 'notes.txt')
open(bad, 'w').write('hello')
submit('bad-dddddd', bad)
st = wait_for(lambda: status('bad-dddddd') if status('bad-dddddd').get('state') in ('ready', 'error') else None)
check('it is refused with a plain reason', st and st['state'] == 'error' and st.get('error'), st)

print('\n--- live from a browser camera (one-second pieces) ---')
whole = os.path.join(TMP, 'cam.webm')
ff('-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=30', '-f', 'lavfi', '-i', 'sine=frequency=600',
   '-t', '12', '-c:v', 'libvpx', '-deadline', 'realtime', '-b:v', '1500k', '-c:a', 'libopus', '-f', 'webm', whole)
data = open(whole, 'rb').read()
ms.write_json(os.path.join(C, 'live', 'live-eeeeee.json'), {'state': 'start', 'source': 'browser', 'title': 'Briefing',
                                                            'keep': True, 'captions': True})
stream = os.path.join(C, 'live', 'live-eeeeee', 'in.stream')
wait_for(lambda: os.path.exists(stream), 20)
piece = len(data) // 12
for i in range(12):
    with open(stream, 'ab') as f:
        f.write(data[i * piece:(i + 1) * piece] if i < 11 else data[i * piece:])
    time.sleep(0.5)
st = wait_for(lambda: status('live-eeeeee') if status('live-eeeeee').get('state') in ('live', 'waiting') else None, 60)
check('the live shows as live, with a playlist phones can play', st and st.get('hls') == 'live/index.m3u8'
      and os.path.exists(os.path.join(O, 'live-eeeeee', 'live', 'index.m3u8')), status('live-eeeeee'))
st = wait_for(lambda: status('live-eeeeee') if status('live-eeeeee').get('state') == 'waiting' else None, 20)
check('when the camera stops sending, viewers see "waiting"', st and st['state'] == 'waiting', status('live-eeeeee'))
ctl = ms.read_json(os.path.join(C, 'live', 'live-eeeeee.json'))
ctl['state'] = 'stop'
ms.write_json(os.path.join(C, 'live', 'live-eeeeee.json'), ctl)
st = wait_for(lambda: status('live-eeeeee') if status('live-eeeeee').get('state') == 'ready'
              and status('live-eeeeee').get('captions') in ('ready', 'failed') else None, 120)
check('Stop: the recording is kept as a video, with captions', st and st['kind'] == 'video'
      and os.path.exists(os.path.join(O, 'live-eeeeee', 'video.mp4')) and st.get('captions') == 'ready', status('live-eeeeee'))
d = float(json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json',
                                     os.path.join(O, 'live-eeeeee', 'video.mp4')], capture_output=True, text=True).stdout)['format']['duration'])
check('the recording holds the whole live (about 12 s)', 10 <= d <= 14, d)
check('the live pieces are tidied away', not os.path.exists(os.path.join(O, 'live-eeeeee', 'live'))
      and not os.path.exists(stream))
check('the control file says stopped', ms.read_json(os.path.join(C, 'live', 'live-eeeeee.json')).get('state') == 'stopped')

print('\n--- a live not kept ---')
ms.write_json(os.path.join(C, 'live', 'live-ffffff.json'), {'state': 'start', 'source': 'browser', 'keep': False})
stream = os.path.join(C, 'live', 'live-ffffff', 'in.stream')
wait_for(lambda: os.path.exists(stream), 20)
with open(stream, 'ab') as f:
    f.write(data)
wait_for(lambda: status('live-ffffff').get('state') in ('live', 'waiting'), 60)
ms.write_json(os.path.join(C, 'live', 'live-ffffff.json'), {'state': 'stop', 'source': 'browser', 'keep': False})
st = wait_for(lambda: status('live-ffffff') if status('live-ffffff').get('state') == 'ended' else None, 60)
check('it ends and leaves nothing behind', st and not os.path.exists(os.path.join(O, 'live-ffffff', 'live'))
      and not os.path.exists(os.path.join(O, 'live-ffffff', 'video.mp4')), status('live-ffffff'))

print('\n--- devices on the server ---')
os.makedirs(os.path.join(TMP, 'sys/class/video4linux/video0'))
os.makedirs(os.path.join(TMP, 'sys/class/video4linux/video1'))
open(os.path.join(TMP, 'sys/class/video4linux/video0/name'), 'w').write('Logitech C920\n')
open(os.path.join(TMP, 'sys/class/video4linux/video0/index'), 'w').write('0\n')
open(os.path.join(TMP, 'sys/class/video4linux/video1/index'), 'w').write('1\n')
os.makedirs(os.path.join(TMP, 'sys/class/sound/card1'))
open(os.path.join(TMP, 'sys/class/sound/card1/id'), 'w').write('C920\n')
os.makedirs(os.path.join(TMP, 'dev/snd'))
for n in ('video0', 'video1', 'snd/pcmC1D0c'):
    open(os.path.join(TMP, 'dev', n), 'w').close()
dv = ms.devices()
check('a USB camera and its microphone are listed (not the metadata node)',
      dv['cameras'] == [{'id': 'video0', 'name': 'Logitech C920'}] and dv['mics'][0]['id'] == 'C920', dv)

stop['v'] = True
print('\n' + ('all checks passed' if not FAILS else '%d FAILED: %s' % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
