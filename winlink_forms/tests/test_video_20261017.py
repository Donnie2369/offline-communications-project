"""Video and live in the Shelter Feed, the Manager side (2026-10-17).

    python3 tests/test_video_20261017.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = tempfile.mkdtemp(prefix='info-media-')
PAGES = tempfile.mkdtemp(prefix='current-events-')
os.environ['MEDIA_OUT_IN_FORMS'] = OUTDIR
os.environ['MEDIA_FREE_RESERVE_GB'] = '0'      # the test machine's disk is small
os.environ['UPDATES_PAGES_DIR'] = PAGES
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
app.config['UPDATES_PAGES_DIR'] = PAGES

import media_view  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'operator'
    s['username'] = 'tester'
with app.app_context():
    MEDIA = os.path.join(manager_settings.data_folder(), 'media')


def posts():
    out = []
    for n in sorted(os.listdir(PAGES)):
        p = os.path.join(PAGES, n, 'default.md')
        if os.path.exists(p):
            out.append((n, open(p, encoding='utf-8').read()))
    return out


print('\n--- the card on the Shelter Feed tab ---')
html = client.get('/manager?tab=updates').get_data(as_text=True)
check('Video and live card is there', 'Video and live' in html and 'Add a video' in html and 'Go live' in html)
check('captions is a tick box, ticked to start with', 'id="vidCaptions" checked' in html)
check('many phone video types are taken, and sound files', 'MOV (iPhone)' in html and '.3gp' in html and '.mkv' in html
      and '.m4a' in html)
check('without the service running, the card says so', 'Video service not running' in html)
check('no USB camera on the server: that choice is greyed', 'id="srcUsb" disabled' in html)

print('\n--- sending a video in pieces ---')
r = client.post('/manager/media/upload/start', json={'name': 'notes.docx', 'size': 100, 'type': 'application/msword'})
check('a document is refused, saying what is taken', r.status_code == 400 and 'MOV' in r.get_json()['error'])
r = client.post('/manager/media/upload/start', json={'name': 'huge.mov', 'size': 10 ** 13, 'type': 'video/quicktime'})
check('a file over the size limit is refused before any of it is sent', r.status_code == 400)
data = os.urandom(media_view.CHUNK + 12345)
r = client.post('/manager/media/upload/start', json={'name': 'IMG_0042.MOV', 'size': len(data), 'type': 'video/quicktime'})
j = r.get_json()
vid = j['id']
check('an iPhone .MOV is taken', r.status_code == 200 and vid.startswith('vid-'), j)
r = client.put('/manager/media/upload/%s?offset=0' % vid, data=data[:media_view.CHUNK])
check('first piece in', r.get_json()['have'] == media_view.CHUNK, r.get_json())
r = client.put('/manager/media/upload/%s?offset=0' % vid, data=data[:media_view.CHUNK])
check('a piece sent twice (Wi-Fi dropped before the answer) is not added twice',
      r.status_code == 409 and r.get_json()['have'] == media_view.CHUNK)
r = client.get('/manager/media/upload/%s' % vid)
check('the phone can ask how much arrived, to carry on', r.get_json()['have'] == media_view.CHUNK)
r = client.post('/manager/media/upload/%s/finish' % vid, json={'text': 'Briefing'})
check('it cannot be finished before all of it is in', r.status_code == 409)
client.put('/manager/media/upload/%s?offset=%d' % (vid, media_view.CHUNK), data=data[media_view.CHUNK:])
r = client.post('/manager/media/upload/%s/finish' % vid, json={'text': 'County briefing, 2 pm', 'captions': True,
                                                                'pinned': True})
j = r.get_json()
check('finished: the operator is told it is on Current Events', j.get('ok') and 'Current Events' in j['message'], j)
job = json.load(open(os.path.join(MEDIA, 'jobs', vid + '.json')))
check('the video service gets the job, with captions asked', job['state'] == 'queued' and job['captions'] is True, job)
check('the file is whole on the server', open(os.path.join(MEDIA, 'incoming', vid + '.upload'), 'rb').read() == data)
name, page = [p for p in posts() if vid in p[1]][0]
check('a post goes on Current Events at once, playing it from /info/media/, marked Recorded earlier',
      'Recorded earlier' in page and 'player.html?id=%s' % vid in page
      and '<iframe' in page and 'County briefing, 2 pm' in page and 'updates_pinned: true' in page, page)
html = client.get('/manager?tab=updates').get_data(as_text=True)
check('the feed list shows it with a video icon', 'bi-camera-video' in html)
check('recent videos list it', 'County briefing' in html and 'waiting to be converted' in html)

print('\n--- going live from this device ---')
r = client.post('/manager/live/start', data={'title': 'Fire update', 'source': 'browser', 'keep': '1', 'captions': '1',
                                             'pinned': '1'})
check('Go live opens the camera page', r.status_code == 302 and '/camera' in r.location, r.location)
live_id = r.location.split('/live/')[1].split('/')[0]
ctl = json.load(open(os.path.join(MEDIA, 'live', live_id + '.json')))
check('the video service is asked to start it', ctl['state'] == 'start' and ctl['source'] == 'browser' and ctl['keep'], ctl)
page = client.get(r.location).get_data(as_text=True)
check('the camera page asks for the camera and sends pieces', 'getUserMedia' in page and 'MediaRecorder' in page
      and '/chunk' in page)
check('a pinned live post is on Current Events, saying LIVE now',
      any(live_id in p and 'updates_pinned: true' in p and 'LIVE now' in p for _n, p in posts()))
r = client.post('/manager/live/start', data={'title': 'Second', 'source': 'browser'})
check('only one live at a time', r.status_code == 302 and len(os.listdir(os.path.join(MEDIA, 'live'))) >= 1
      and sum(1 for n in os.listdir(os.path.join(MEDIA, 'live')) if n.endswith('.json')) == 1)
for i in range(3):
    r = client.post('/manager/live/%s/chunk?n=%d' % (live_id, i), data=b'piece%d' % i)
check('pieces arrive in order', r.get_json()['next'] == 3)
r = client.post('/manager/live/%s/chunk?n=1' % live_id, data=b'piece1')
check('a piece sent again is not added twice', r.status_code == 200 and r.get_json()['next'] == 3)
r = client.post('/manager/live/%s/chunk?n=5' % live_id, data=b'piece5')
check('a piece out of order is refused with the one wanted', r.status_code == 409 and r.get_json()['next'] == 3)
check('the stream holds the pieces once each, in order',
      open(os.path.join(MEDIA, 'live', live_id, 'in.stream'), 'rb').read() == b'piece0piece1piece2')
html = client.get('/manager?tab=updates').get_data(as_text=True)
check('the card shows LIVE with a Stop button', 'LIVE now' in html and 'Fire update' in html and 'Stop' in html)
# The video service picks the live up and marks it running (here by hand: no service runs in this test).
# A live it never picked up is marked stopped at once instead (checked in test_live_20261021.py).
_ctl_path = os.path.join(MEDIA, 'live', live_id + '.json')
_c = json.load(open(_ctl_path))
_c['state'] = 'running'
json.dump(_c, open(_ctl_path, 'w'))
r = client.post('/manager/live/%s/stop' % live_id, headers={'Accept': 'application/json'})
check('Stop asks the service to stop and keeps the post for the recording',
      json.load(open(os.path.join(MEDIA, 'live', live_id + '.json')))['state'] == 'stop'
      and any(live_id in p for _n, p in posts()), r.get_json())
post = [p for _n, p in posts() if live_id in p][0]
check('the post now says "Recorded earlier", with when it was live, and no longer LIVE',
      'Recorded earlier' in post and 'was live until' in post and 'LIVE now' not in post, post)
r = client.post('/manager/live/%s/chunk?n=3' % live_id, data=b'late')
check('after Stop the camera page is told it has ended', r.status_code == 410)

print('\n--- every live is recorded ---')
json.dump({'state': 'stopped'}, open(os.path.join(MEDIA, 'live', live_id + '.json'), 'w'))
r = client.post('/manager/live/start', data={'title': 'Quick look', 'source': 'browser', 'pinned': '1'})
live2 = r.location.split('/live/')[1].split('/')[0]
check('a live is recorded even with no box ticked', json.load(open(os.path.join(MEDIA, 'live', live2 + '.json')))['keep'] is True)
client.post('/manager/live/%s/stop' % live2)
check('and its post stays, marked Recorded earlier', any(live2 in p and 'Recorded earlier' in p for _n, p in posts()))
json.dump({'state': 'stopped'}, open(os.path.join(MEDIA, 'live', live2 + '.json'), 'w'))   # what the video service does

print('\n--- a USB camera on the server ---')
json.dump({'cameras': [{'id': 'video0', 'name': 'Logitech C920'}], 'mics': [{'id': 'C920', 'name': 'C920 (USB)', 'usb': True}]},
          open(os.path.join(MEDIA, 'devices.json'), 'w'))
html = client.get('/manager?tab=updates').get_data(as_text=True)
check('the camera and its microphone are offered', 'Logitech C920' in html and 'C920 (USB)' in html)
r = client.post('/manager/live/start', data={'title': 'Press room', 'source': 'usb', 'camera': 'video0', 'mic': 'C920',
                                             'keep': '1'})
usb = [n[:-5] for n in os.listdir(os.path.join(MEDIA, 'live')) if n.endswith('.json')
       and json.load(open(os.path.join(MEDIA, 'live', n))).get('source') == 'usb'][0]
ctl = json.load(open(os.path.join(MEDIA, 'live', usb + '.json')))
check('USB live starts with the chosen camera and microphone, no camera page', r.status_code == 302 and 'camera' not in r.location
      and ctl['camera'] == 'video0' and ctl['mic'] == 'C920', ctl)
client.post('/manager/live/%s/stop' % usb)
r = client.post('/manager/live/start', data={'source': 'usb', 'camera': '../../dev/sda'})
check('a made-up camera is refused', not any(json.load(open(os.path.join(MEDIA, 'live', n))).get('camera') == '../../dev/sda'
                                              for n in os.listdir(os.path.join(MEDIA, 'live')) if n.endswith('.json')))

print('\n--- the captions model ---')
client.post('/manager/media/captions-model')
check('Download asks the video service for it', os.path.exists(os.path.join(MEDIA, 'models', 'download.json')))

print('\n--- logged out ---')
with client.session_transaction() as s:
    s.clear()
r = client.put('/manager/media/upload/%s?offset=0' % vid, data=b'x')
check('pieces from a logged-out page are refused, with a plain answer', r.status_code == 401 and 'log in' in r.get_json()['error'])

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
