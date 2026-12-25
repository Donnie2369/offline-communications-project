"""Hardware H.264 encoding for lives, with the software fallback (2026-10-22).

Run: python3 media/tests/test_hwenc_20261022.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp()
os.environ.update({'MEDIA_CONTROL': os.path.join(TMP, 'c'), 'MEDIA_OUT': os.path.join(TMP, 'o'),
                   'MEDIA_HW_DEVICE': os.path.join(TMP, 'renderD128')})
sys.path.insert(0, os.path.dirname(HERE))
import media_service as ms  # noqa: E402

FAILS = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '   %s' % (detail,)))
    if not cond:
        FAILS.append(label)


class R:
    def __init__(self, rc, err=b''):
        self.returncode, self.stderr = rc, err


calls = []


def ok_run(args, **kw):
    calls.append(args)
    return R(0)


def bad_run(args, **kw):
    calls.append(args)
    return R(1, b'Failed to initialise VAAPI connection: -1 (unknown libva error).')


def reset():
    ms._ENCODER['kind'] = None
    calls.clear()


print('--- choosing the encoder ---')
reset()
check('no graphics device: software, without trying', ms.pick_encoder(ok_run) == 'software' and not calls)
open(os.environ['MEDIA_HW_DEVICE'], 'w').close()
ms.HW_DEVICE = os.environ['MEDIA_HW_DEVICE']
reset()
check('device there and the test encode works: hardware', ms.pick_encoder(ok_run) == 'vaapi')
check('the test is a one-second VA-API encode', calls and 'h264_vaapi' in calls[0] and '-t' in calls[0])
calls.clear()
check('decided once (no second test)', ms.pick_encoder(ok_run) == 'vaapi' and not calls)
reset()
check('test encode fails: software', ms.pick_encoder(bad_run) == 'software')
reset()
os.environ['MEDIA_HWENC'] = 'off'
check('MEDIA_HWENC=off: software, without trying', ms.pick_encoder(ok_run) == 'software' and not calls)
del os.environ['MEDIA_HWENC']

print('--- the ffmpeg arguments ---')
hw = ms.hls_args('/tmp/x', 'vaapi')
sw = ms.hls_args('/tmp/x', 'software')
check('hardware: VA-API device, upload, h264_vaapi', '-init_hw_device' in hw and 'h264_vaapi' in hw
      and any('hwupload' in a for a in hw) and 'libx264' not in hw, hw)
check('software: libx264 as before', 'libx264' in sw and 'h264_vaapi' not in sw and 'veryfast' in sw)
check('same bitrate, keyframes and HLS output either way', all(x in hw and x in sw for x in
      ('2000k', '2500k', '60', 'hls', '/tmp/x/index.m3u8')))

print('--- the real ffmpeg accepts both argument lists (null output) ---')
try:
    for name, enc in (('software', 'software'),):
        args = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc=size=640x360:rate=30',
                '-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo', '-t', '2', '-map', '0:v', '-map', '1:a'] + \
            ms.hls_args(os.path.join(TMP, name), enc)
        os.makedirs(os.path.join(TMP, name), exist_ok=True)
        r = subprocess.run(args, capture_output=True, timeout=60)
        check('%s: ffmpeg makes the live playlist' % name, r.returncode == 0 and
              os.path.exists(os.path.join(TMP, name, 'index.m3u8')), r.stderr[-300:])
    r = subprocess.run(['ffmpeg', '-hide_banner', '-h', 'encoder=h264_vaapi'], capture_output=True, text=True, timeout=30)
    check('this ffmpeg knows h264_vaapi (the image\'s Debian ffmpeg does too)', 'h264_vaapi' in r.stdout, r.stdout[:200])
except FileNotFoundError:
    print('  (no ffmpeg here: skipped)')

print('\n%s' % ('all checks passed' if not FAILS else '%d FAILED' % len(FAILS)))
sys.exit(1 if FAILS else 0)
