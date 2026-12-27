"""The update pill and the Updates card (7 Nov 2026, review U1).

    python3 tests/test_update_20261107.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import hub_client  # noqa: E402
import update_view  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def page(tab='system'):
    return client.get('/manager?tab=%s' % tab).get_data(as_text=True)


with app.app_context():
    uf = update_view.folder()
    this = update_view.this_version()
    hf = hub_client.folder()
k = update_view.version_key(this)

print('\n--- version numbers ---')
check('2026.11.6-test reads as (2026, 11, 6, 0)', update_view.version_key('2026.11.6-test') == (2026, 11, 6, 0))
check('a dated release: 2026.11.09-test is newer than the count 2026.11.8-test',
      update_view.version_key('2026.11.09-test') > update_view.version_key('2026.11.8-test'))
check('a second release the same day: .1 is newer', update_view.version_key('2026.11.09.1-test') > update_view.version_key('2026.11.09-test'))
check('.2 after .1, and .10 after .9', update_view.version_key('2026.11.09.2') > update_view.version_key('2026.11.09.1')
      and update_view.version_key('2026.11.09.10') > update_view.version_key('2026.11.09.9'))
check('the next day beats any same-day number', update_view.version_key('2026.11.10-test') > update_view.version_key('2026.11.09.5-test'))
check('2026.12.1 is newer than 2026.11.40', update_view.version_key('2026.12.1') > update_view.version_key('2026.11.40'))
check('junk is no version', update_view.version_key('soon') is None)

print('\n--- nothing on offer ---')
login()
html = page()
check('no pill without an update', 'id="updatePill"' not in html)
check('the Updates card is on the System tab', 'id="updateCard"' in html)
newer = '%d.%d.%d-test' % (k[0], k[1], k[2] + 1)
json.dump({'version': this, 'notes': [], 'checked_at': '2026-11-07T10:00:00Z'}, open(os.path.join(uf, 'latest.json'), 'w'))
check('the same version: still no pill', 'id="updatePill"' not in page())

print('\n--- an update on offer ---')
json.dump({'version': newer, 'commit': 'abc1234', 'checked_at': '2026-11-07T10:00:00Z',
           'notes': [{'version': newer, 'items': ['New A', 'Fixed B']}, {'version': this, 'items': ['Already have this']}]},
          open(os.path.join(uf, 'latest.json'), 'w'))
html = page()
check('the pill shows for an admin', 'id="updatePill"' in html and '#updateCard' in html)
check('... on every Manager tab', 'id="updatePill"' in page('general') and 'id="updatePill"' in page('public'))
card = html.split('id="updateCard"')[1].split('</div>\n</div>')[0]
check('the card names the update', 'Update ready: %s' % newer in card)
check("What's new and fixed (2), folded", "What's new and fixed (2)" in card and '<details' in card)
check('only the notes newer than this server', 'New A' in card and 'Already have this' not in card)
check('no helper yet: the line to type, no Install now button', 'hub-update.sh' in card and 'software-update/install' not in card)
login('operator')
check('an operator sees no pill', 'id="updatePill"' not in page('general'))
client.post('/manager/software-update/install')
check('... and cannot start an update', not os.path.isdir(os.path.join(uf, 'requests')) or not os.listdir(os.path.join(uf, 'requests')))

print('\n--- Remind me tomorrow ---')
login()
open(os.path.join(uf, 'helper.txt'), 'w').write('installed')
html = page()
check('helper in: Install now and Remind me tomorrow', 'Install now' in html and 'Remind me tomorrow' in html)
client.post('/manager/software-update/later')
html = page()
check('snoozed: the pill is gone', 'id="updatePill"' not in html)
check('... but the card still offers it', 'Update ready: %s' % newer in html and 'Install now' in html)
os.remove(os.path.join(uf, 'snooze.json'))

print('\n--- Install now ---')
client.post('/manager/software-update/install')
req = os.listdir(os.path.join(uf, 'requests'))
check('one request file for the helper', len(req) == 1 and req[0].endswith('-install.json'), req)
check('the request names the version', json.load(open(os.path.join(uf, 'requests', req[0])))['version'] == newer)
html = page()
check('the pill says Updating', 'Updating...' in html)
check('the card shows the progress', 'id="updateProgress"' in html)
client.post('/manager/software-update/install')
check('a second press does not ask again', len(os.listdir(os.path.join(uf, 'requests'))) == 1)
st = client.get('/manager/software-update/status').get_json()
check('status answer for the page', st.get('running') is True and st.get('to') == newer)
# 8 Nov 2026: before the download the new version is not known yet; the line still names it (from the offer),
# and the step reads once ("step 2 of 5, Downloading"), not "step 2 of 5, step 5: ...".
json.dump({'state': 'running', 'step': 2, 'label': 'Downloading', 'to': '',
           'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, open(os.path.join(uf, 'status.json'), 'w'))
html = page()
check('the progress line names the version before the download', 'Updating to <span id="updateTo">%s</span>' % newer in html)
check('the step reads once', 'id="updateStep">Downloading</p>' in html and "'step ' + s.step + ': '" not in html)
# 13 Nov 2026: the bar and the five steps
check('progress bar and the five steps', 'id="updateBar"' in html and html.count('data-step="') == 5
      and 'Health check' in html)

print('\n--- afterwards ---')
json.dump({'state': 'undone', 'step': 5, 'label': 'the health check failed after the update', 'to': newer,
           'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, open(os.path.join(uf, 'status.json'), 'w'))
check('an undone update is explained plainly', 'old version was put back by itself' in page())
json.dump({'state': 'running', 'step': 2, 'label': 'Downloading', 'to': newer, 'at': '2026-01-01T00:00:00Z'},
          open(os.path.join(uf, 'status.json'), 'w'))
check('a "running" left from a power cut long ago does not stick', 'Updating...' not in page())

print('\n--- restart when the update finishes (13 Nov 2026) ---')
import power_view  # noqa: E402
with app.app_context():
    pf = power_view.folder()
os.makedirs(pf, exist_ok=True)
tf = os.path.join(os.path.dirname(pf), 'time')
os.makedirs(tf, exist_ok=True)
for n in os.listdir(os.path.join(uf, 'requests')):
    os.remove(os.path.join(uf, 'requests', n))
json.dump({'state': 'done', 'step': 5, 'at': '2026-11-01T00:00:00Z'}, open(os.path.join(uf, 'status.json'), 'w'))
open(os.path.join(pf, 'helper.txt'), 'w').write('installed by setup.sh host')
json.dump({'restart_needed': {'needed': True, 'since': '2026-11-13T14:42:00Z'}}, open(os.path.join(tf, 'status.json'), 'w'))
check('an old power helper: no "restart when finished" box', 'id="restartAfterOffer"' not in page())
open(os.path.join(pf, 'helper.txt'), 'w').write('installed by setup.sh host; update-safe')
check('restart needed + an update-safe helper: the box is offered', 'id="restartAfterOffer"' in page())
json.dump({'restart_needed': {'needed': False}}, open(os.path.join(tf, 'status.json'), 'w'))
check('no restart needed: no box', 'id="restartAfterOffer"' not in page())
json.dump({'restart_needed': {'needed': True, 'since': '2026-11-13T14:42:00Z'}}, open(os.path.join(tf, 'status.json'), 'w'))
client.post('/manager/software-update/install', data={'restart_after': '1'})
st = json.load(open(os.path.join(uf, 'status.json')))
check('ticked: the status says restart after, and when it started', st.get('restart_after') is True and st.get('started'))
reqf = os.listdir(os.path.join(uf, 'requests'))
check('... and the request says so too', len(reqf) == 1 and json.load(open(os.path.join(uf, 'requests', reqf[0]))).get('restart_after') is True)
check('the card says it restarts by itself', 'restarts by itself when the update finishes' in page())
os.remove(os.path.join(uf, 'requests', reqf[0]))
now = time.time()
stamp = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))  # noqa: E731
json.dump({'state': 'done', 'step': 5, 'to': newer, 'restart_after': True, 'at': stamp(now)}, open(os.path.join(uf, 'status.json'), 'w'))
import update_view  # noqa: E402
real_boot = update_view.booted_at
update_view.booted_at = lambda: now - 86400
check('done, not restarted yet: the restarting screen', 'id="restartAfter"' in page())
check('... and the status answer says waiting', client.get('/manager/software-update/status').get_json()['after'].get('state') == 'waiting')
update_view.booted_at = lambda: now + 90
# 13 Dec 2026: while another update is still on offer, the green "back up" line gives way to a yellow "Update ready"
check('restarted after it, another update waiting: the green line gives way to a yellow Update ready',
      'id="restartBack"' not in page() and 'alert alert-warning py-2 mb-2 fs-6' in page() and 'badge bg-warning text-dark">Update ready' in page())
json.dump({'state': 'done', 'step': 5, 'to': newer, 'restart_after': True, 'at': stamp(now - 3600)}, open(os.path.join(uf, 'status.json'), 'w'))
update_view.booted_at = lambda: now - 86400
with open(os.path.join(pf, 'log.jsonl'), 'a') as f:
    f.write(json.dumps({'done': 'nothing', 'why': 'the update did not finish cleanly, so no restart after it'}) + '\n')
html = page()
check('no restart within 25 minutes: says so, with the reason', 'id="restartMissed"' in html and 'did not finish cleanly' in html)
keep = open(os.path.join(uf, 'status.json')).read()
json.dump({'state': 'done', 'step': 5, 'to': newer, 'restart_after': True, 'at': stamp(now),
           'restart_failed': 'the update may not write in the restart folder'}, open(os.path.join(uf, 'status.json'), 'w'))
html = page()                                    # 26 Dec 2026 (the QTH, 25 Dec): said nothing for 25 minutes
check('the restart could not be asked for: says so at once, with the reason', 'id="restartMissed"' in html
      and 'may not write in the restart folder' in html and 'id="restartAfter"' not in html)
check('the status answer says how the helpers are', 'helpers' in client.get('/manager/software-update/status').get_json())
open(os.path.join(uf, 'status.json'), 'w').write(keep)
update_view.booted_at = real_boot
json.dump({'state': 'running', 'step': 2, 'to': newer, 'at': stamp(now)}, open(os.path.join(uf, 'status.json'), 'w'))
html = page()
check('while updating, the box is not shown and Restart is greyed out', 'id="restartAfterOffer"' not in html
      and 'id="powerUpdating"' in html)
json.dump({'state': 'done', 'step': 5, 'at': '2026-11-01T00:00:00Z'}, open(os.path.join(uf, 'status.json'), 'w'))
json.dump({'restart_needed': {'needed': False}}, open(os.path.join(tf, 'status.json'), 'w'))

print('\n--- which updates (stable is the default) ---')
login()
# 26 Dec 2026: Stable and Field Test need no join code; R&D does
html = page()
check('not joined: the choice is on the card, R&D greyed out with the reason', 'id="updateChannel"' in html
      and 'id="chanStable" value="stable" checked' in html and 'value="rd"  disabled' in html and 'Needs a join code' in html)
check('... and it says no code is needed', 'No join code is needed' in html)
import hub_client as _hc
with app.app_context():
    _hf = _hc.folder()
client.post('/manager/software-update/channel', data={'channel': 'test'})
with app.app_context():
    check('not joined: Field Test can be chosen', _hc.channel() == 'test' and not _hc.joined())
client.post('/manager/software-update/channel', data={'channel': 'rd'})
with app.app_context():
    check('not joined: R&D can not', _hc.channel() == 'test')
client.post('/manager/software-update/channel', data={'channel': 'stable'})
open(os.path.join(_hf, 'station.key'), 'w').write('k')
json.dump({'station_id': 'st_test', 'channel': 'stable'}, open(os.path.join(_hf, 'state.json'), 'w'))
html = page()
check('joined: the choice shows, stable ticked', 'id="updateChannel"' in html and 'id="chanStable" value="stable" checked' in html)
client.post('/manager/software-update/channel', data={'channel': 'test'})
check('switch to test', json.load(open(os.path.join(_hf, 'state.json')))['channel'] == 'test')
check('... the old offer is dropped', not os.path.exists(os.path.join(uf, 'latest.json')))
client.post('/manager/software-update/channel', data={'channel': 'nonsense'})
check('a made-up channel is refused', json.load(open(os.path.join(_hf, 'state.json')))['channel'] == 'test')
login('operator')
client.post('/manager/software-update/channel', data={'channel': 'stable'})
check('an operator cannot change it', json.load(open(os.path.join(_hf, 'state.json')))['channel'] == 'test')
login()
# 8 Nov 2026: three channels.  Field Test is the yellow bar; R&D the red one, with its warning.
html = page()
check('the choices are named Stable, Field Test and R&D', '<b>Field Test</b>' in html and '<b>R&amp;D</b>' in html and 'id="chanRd"' in html)
check('Field Test station: the yellow bar says FIELD TEST', 'FIELD TEST VERSION' in html)
client.post('/manager/software-update/channel', data={'channel': 'rd'})
check('switch to R&D', json.load(open(os.path.join(_hf, 'state.json')))['channel'] == 'rd')
html = page()
check('R&D station: the red bar warns it may be broken', 'R&amp;D VERSION' in html and 'Not for a real event' in html
      and 'id="chanRd" value="rd" checked' in html)
import notices as _nt
check('an R&D station also takes Field Test notices, not Stable ones',
      _nt._for('rd') == ('all', 'rd', 'test') and 'stable' not in _nt._for('rd') and _nt._for('stable') == ('all', 'stable'))
client.post('/manager/software-update/channel', data={'channel': 'test'})
os.remove(os.path.join(_hf, 'station.key')); os.remove(os.path.join(_hf, 'state.json'))

print('\n--- checking with the hub ---')
with app.app_context():
    _asked = []

    class _Ans:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=0): return b'{"version": "2026.12.1", "commit": "a", "channel": "stable", "notes": []}'

    _real_open = update_view.urllib.request.urlopen
    update_view.urllib.request.urlopen = lambda req, timeout=0: (_asked.append(req), _Ans())[1]
    check('not joined: the hub is asked, with no key and for Stable', update_view.check() == '' and len(_asked) == 1
          and not _asked[0].has_header('Authorization') and _asked[0].full_url.endswith('channel=stable'))

    def _no(req, timeout=0):
        raise OSError('no internet')
    update_view.urllib.request.urlopen = _no
    update_view.check()
    # 22 Nov 2026: every try is noted, so the card can say when the last try failed and why
    check('the try is noted with its problem', 'did not answer (no internet)' in update_view.tried().get('problem')
          and update_view.tried().get('at'))
    update_view.urllib.request.urlopen = _real_open
    import json as _j
    _j.dump({'version': '2099.1.1-test', 'notes': [], 'checked_at': '2026-11-07T10:00:00Z'},
            open(os.path.join(uf, 'latest.json'), 'w'))
    _j.dump({'at': '2026-11-22T10:00:00Z', 'problem': 'hub.example did not answer (timed out)'},
            open(os.path.join(uf, 'tried.json'), 'w'))

_hf2 = os.path.join(os.path.dirname(uf), 'hub')
os.makedirs(_hf2, exist_ok=True)
import hub_client as _hc  # noqa: E402
_orig_joined = _hc.joined
_hc.joined = lambda: True
_h = page()
check('the card says the last try failed, when and why', 'id="updLastTry"' in _h and 'did not answer (timed out)' in _h)
check('an update on offer shows when it was last checked', 'id="updLastChecked"' in _h)
_hc.joined = _orig_joined

if fails:
    print('\n%d FAILED' % len(fails))
    sys.exit(1)
print('\nALL PASSED')
