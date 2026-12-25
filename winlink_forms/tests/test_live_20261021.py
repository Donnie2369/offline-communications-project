"""A stuck live no longer blocks Go live (2026-10-21).

On the QTH a live from 18 Oct never started and was never stopped; every Go live after it was refused.
Now: a live that can't really be on ends by itself; removing a live's post ends the live; Stop works on a
live in any state; the "already on" message names the live.

    python3 tests/test_live_20261021.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = tempfile.mkdtemp(prefix='info-media-')
PAGES = tempfile.mkdtemp(prefix='current-events-')
os.environ['MEDIA_OUT_IN_FORMS'] = OUTDIR
os.environ['MEDIA_FREE_RESERVE_GB'] = '0'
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
    LIVE = os.path.join(manager_settings.data_folder(), 'media', 'live')
os.makedirs(LIVE, exist_ok=True)


def ago(**kw):
    return (datetime.now(timezone.utc) - timedelta(**kw)).strftime('%Y-%m-%dT%H:%M:%SZ')


def ctl(item_id):
    return json.load(open(os.path.join(LIVE, item_id + '.json')))


def put(item_id, **c):
    json.dump(c, open(os.path.join(LIVE, item_id + '.json'), 'w'))


def go_live(title='Fair test'):
    return client.post('/manager/live/start', data={'source': 'browser', 'title': title, 'pinned': '1'})


def post_text(post_id):
    return open(os.path.join(PAGES, post_id, 'default.md'), encoding='utf-8').read()


print('\n--- the QTH case: a live from 18 Oct that never started ---')
r = go_live('Old live')
old = [n[:-5] for n in os.listdir(LIVE) if n.endswith('.json')][0]
old_post = ctl(old)['post']
c = ctl(old)
c['started'] = '2026-10-18T01:29:00Z'           # 18 Oct 18:29 Pacific
put(old, **c)
with app.test_request_context():
    on = media_view.lives()
check('it is no longer counted as on', on == [], on)
check('it is marked stopped, with the reason', ctl(old)['state'] == 'stopped'
      and 'hours' in ctl(old).get('ended_reason', ''), ctl(old))
check('its post now says it ended', 'ended' in post_text(old_post), post_text(old_post)[:400])
r = go_live('Street fair')
new = [n[:-5] for n in os.listdir(LIVE) if n.endswith('.json') and n[:-5] != old][0]
check('Go live works again', r.status_code == 302 and '/camera' in r.headers['Location'] and
      ctl(new)['state'] == 'start', r.headers.get('Location'))

print('\n--- a second Go live while one is on ---')
r = go_live('Another')
msg = client.get('/manager?tab=updates').get_data(as_text=True)
check('refused, naming the live and who started it', 'A live is already on: &#34;Street fair&#34;' in msg
      and 'started by tester' in msg and 'Stop button' in msg, msg[msg.find('already on') - 50:msg.find('already on') + 200])

print('\n--- a fresh live is left alone ---')
with app.test_request_context():
    check('a live started seconds ago still counts as on', [l['id'] for l in media_view.lives()] == [new])

print('\n--- the video service never picks it up ---')
c = ctl(new)
c['started'] = ago(minutes=4)
put(new, **c)
with app.test_request_context():
    check('after 3 minutes in "start" it ends by itself', media_view.lives() == [] and ctl(new)['state'] == 'stopped'
          and ctl(new)['ended_reason'] == 'the video service never started it', ctl(new))

print('\n--- a phone live whose picture stopped arriving ---')
put('live-aaaaaaaaaaa1', state='running', source='browser', title='Phone', by='op', started=ago(minutes=50))
os.makedirs(os.path.join(LIVE, 'live-aaaaaaaaaaa1'), exist_ok=True)
nxt = os.path.join(LIVE, 'live-aaaaaaaaaaa1', 'next.txt')
open(nxt, 'w').write('10')
with app.test_request_context():
    check('pieces still arriving: still on', [l['id'] for l in media_view.lives()] == ['live-aaaaaaaaaaa1'])
old_t = time.time() - 31 * 60
os.utime(nxt, (old_t, old_t))
with app.test_request_context():
    on = media_view.lives()
check('no picture for 30 minutes: asked to stop, so the recording is saved', ctl('live-aaaaaaaaaaa1')['state'] == 'stop'
      and 'picture' in ctl('live-aaaaaaaaaaa1')['ended_reason'], ctl('live-aaaaaaaaaaa1'))
check('shown as stopping meanwhile', [l['stopping'] for l in on] == [True], on)
c = ctl('live-aaaaaaaaaaa1')
c['stop_at'] = ago(minutes=11)
put('live-aaaaaaaaaaa1', **c)
with app.test_request_context():
    check('the service never finished stopping: marked stopped after 10 minutes', media_view.lives() == []
          and ctl('live-aaaaaaaaaaa1')['state'] == 'stopped', ctl('live-aaaaaaaaaaa1'))

print('\n--- a USB-camera live is not ended for "no picture" ---')
put('live-bbbbbbbbbbb2', state='running', source='usb', title='USB', by='op', started=ago(hours=2))
with app.test_request_context():
    check('a 2-hour USB live is still on', [l['id'] for l in media_view.lives()] == ['live-bbbbbbbbbbb2'])
c = ctl('live-bbbbbbbbbbb2')
c['started'] = ago(hours=13)
put('live-bbbbbbbbbbb2', **c)
with app.test_request_context():
    media_view.lives()
check('but no live runs past 12 hours', ctl('live-bbbbbbbbbbb2')['state'] == 'stop', ctl('live-bbbbbbbbbbb2'))
put('live-bbbbbbbbbbb2', **dict(ctl('live-bbbbbbbbbbb2'), state='stopped'))

print('\n--- Stop works in every state ---')
r = go_live('Stop me')
sid = [i for i in (n[:-5] for n in os.listdir(LIVE) if n.endswith('.json')) if ctl(i).get('title') == 'Stop me'][0]
r = client.post('/manager/live/%s/stop' % sid)
check('Stop on a live the service has not taken yet: stopped at once', ctl(sid)['state'] == 'stopped', ctl(sid))
put('live-ccccccccccc3', state='stop', source='browser', title='Stuck', by='op', started=ago(minutes=5),
    stop_at=ago(minutes=1))
client.post('/manager/live/live-ccccccccccc3/stop')
check('Stop on one stuck "stopping": stopped', ctl('live-ccccccccccc3')['state'] == 'stopped', ctl('live-ccccccccccc3'))
put('live-ddddddddddd4', state='running', source='browser', title='Normal', by='op', started=ago(minutes=1))
client.post('/manager/live/live-ddddddddddd4/stop')
check('Stop on a running live: asked to stop (the recording is saved)', ctl('live-ddddddddddd4')['state'] == 'stop',
      ctl('live-ddddddddddd4'))
put('live-ddddddddddd4', **dict(ctl('live-ddddddddddd4'), state='stopped'))

print('\n--- removing a live post ends the live ---')
r = go_live('Remove my post')
rid = [i for i in (n[:-5] for n in os.listdir(LIVE) if n.endswith('.json')) if ctl(i).get('title') == 'Remove my post'][0]
rpost = ctl(rid)['post']
r = client.post('/manager/updates/%s/remove' % rpost)
check('post removed', not os.path.exists(os.path.join(PAGES, rpost)))
check('and its live ended', ctl(rid)['state'] == 'stopped' and ctl(rid)['ended_reason'] == 'its post was removed',
      ctl(rid))
with app.test_request_context():
    check('nothing blocks Go live now', media_view.lives() == [])
r = go_live('After removal')
check('Go live works', r.status_code == 302 and '/camera' in r.headers['Location'])

print('\n--- Remove all also ends lives ---')
aid = [i for i in (n[:-5] for n in os.listdir(LIVE) if n.endswith('.json')) if ctl(i).get('title') == 'After removal'][0]
client.post('/manager/updates/remove-all', data={'confirm': 'yes'})
check('the live ended with Remove all', ctl(aid)['state'] == 'stopped', ctl(aid))

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
