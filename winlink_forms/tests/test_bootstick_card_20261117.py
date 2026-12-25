"""Make a boot stick card on the System tab (17 Nov 2026): bootstick_view.py.

    python3 tests/test_bootstick_card_20261117.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile
import time

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import update_view  # noqa: E402
UPD = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'update')
os.makedirs(UPD, exist_ok=True)

BS = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'bootstick')
os.makedirs(os.path.join(BS, 'requests'), exist_ok=True)
for f in os.listdir(os.path.join(BS, 'requests')):
    os.remove(os.path.join(BS, 'requests', f))
for f in ('helper.txt', 'devices.json', 'status.json', 'log.jsonl'):
    if os.path.exists(os.path.join(BS, f)):
        os.remove(os.path.join(BS, f))
HEREVER = update_view.this_version()


def flashes():
    with client.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


def login(user, pw):
    with client.session_transaction() as s:
        s.clear()
    r = client.post('/login', data={'username': user, 'password': pw, 'shared': 'no'})
    flashes()
    return r.status_code == 302


def card():
    html = client.get('/manager/card/bootstick').get_data(as_text=True)
    return html


def reqs():
    return [json.load(open(os.path.join(BS, 'requests', f))) for f in sorted(os.listdir(os.path.join(BS, 'requests')))]


def clear_reqs():
    for f in os.listdir(os.path.join(BS, 'requests')):
        os.remove(os.path.join(BS, 'requests', f))


print('\n--- the card ---')
check('admin signs in', login('admin', 'admin-test-pw'))
page = client.get('/manager?tab=system').get_data(as_text=True)
check('the System tab has the Boot sticks card for an admin', 'id="bootstickCard"' in page)
check('not installed yet: it says to run setup.sh host', 'setup.sh host' in card() and 'Not installed' in card())
open(os.path.join(BS, 'helper.txt'), 'w').write('installed')
check('no update check yet: it says so', "hasn't checked for updates yet" in card())
json.dump({'version': '2099.1.1-test', 'checked_at': '2026-11-17T20:00:00Z'}, open(os.path.join(UPD, 'latest.json'), 'w'))
html = card()
check('a newer release: recommends updating first, says why and where', 'A newer release is ready: 2099.1.1-test' in html
      and 'frozen at the version it is made from' in html and 'Update this server first' in html and '#updateCard' in html)
json.dump({'version': HEREVER, 'checked_at': '2026-11-17T20:00:00Z'}, open(os.path.join(UPD, 'latest.json'), 'w'))
check('up to date: says so', 'the newest release on its channel' in card())
check('no image yet: says where it goes', 'boot-sticks/%s/' % HEREVER in card())

print('\n--- looking for sticks ---')
client.post('/manager/bootstick/look')
r = reqs()
check('Look for sticks leaves a list request for the helper', len(r) == 1 and r[0]['action'] == 'list' and r[0]['ts'] > time.time() - 60)
check('while it waits the card refreshes itself', 'data-refresh-every="10"' in card())
clear_reqs()
GB = 1_000_000_000
json.dump({'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'images': [{'version': HEREVER, 'size': 3 * GB, 'signed': True, 'problem': ''}],
           'sticks': [
               {'path': '/dev/sdb', 'serial': 'SPARE1', 'size': 32 * GB, 'gb': 32.0, 'name': 'SanDisk Ultra', 'labels': [],
                'kind': 'spare', 'problem': '', 'solution': ''},
               {'path': '/dev/sdc', 'serial': 'MSG1', 'size': 32 * GB, 'gb': 32.0, 'name': 'Kingston', 'labels': ['AUXCOM-1'],
                'kind': 'message-stick', 'messages': 3, 'problem': 'This is a message stick (AUXCOM-1). It holds 3 message files no server has taken yet.',
                'solution': 'Use a different, spare stick. To use this one anyway, tick the box.'}]},
          open(os.path.join(BS, 'devices.json'), 'w'))
import batch_unlock  # noqa: E402
_orig = batch_unlock.unlocked
batch_unlock.unlocked = lambda: False
html = card()
check('the signed image is shown', 'server and signed' in html)
check('a spare stick has Use this stick, with an erase warning', 'Use this stick' in html and 'Everything on this stick will be erased' in html)
check('a message stick is greyed with the problem and the solution', "Can't use this one" in html and '3 message files' in html)
check('... and an override that names the stick and its 3 messages (22 Nov 2026)', 'name="override"' in html
      and 'AUXCOM-1</b>' in html and '3 message files</b>' in html and 'name="ack_messages" value="3"' in html)
check('no batching choice on a locked station', 'Batching: Unlocked' not in html)

print('\n--- making one ---')
client.post('/manager/bootstick/write', data={'path': '/dev/sdc'})
check('a message stick is refused here too', not reqs() and any("can't be used" in m for m in flashes()))
client.post('/manager/bootstick/write', data={'path': '/dev/sdc', 'override': 'yes', 'ack_messages': '2'})
check('an override with the wrong count is refused', not reqs() and any('tick the box' in m for m in flashes()))
client.post('/manager/bootstick/write', data={'path': '/dev/sdc', 'override': 'yes', 'ack_messages': '3'})
r = reqs()
check('with the box ticked: a write request that carries the override and the count',
      len(r) == 1 and r[0]['path'] == '/dev/sdc' and r[0].get('override') == 'yes' and r[0].get('ack_messages') == 3)
clear_reqs()
client.post('/manager/bootstick/write', data={'path': '/dev/sdb', 'batching': 'unlocked'})
r = reqs()
check('a spare stick: a write request with the stick, version and maker', len(r) == 1 and r[0]['action'] == 'write'
      and r[0]['path'] == '/dev/sdb' and r[0]['serial'] == 'SPARE1' and r[0]['version'] == HEREVER and r[0]['by'] == 'admin')
check('a locked station always asks for Locked, whatever the form says', r and r[0]['batching'] == 'locked')
client.post('/manager/bootstick/write', data={'path': '/dev/sdb'})
check('a second write while one waits is refused', len(reqs()) == 1 and any('already being made' in m for m in flashes()))
clear_reqs()
batch_unlock.unlocked = lambda: True
check('an unlocked station offers Locked / Unlocked', 'Batching: Unlocked (test group only)' in card())
client.post('/manager/bootstick/write', data={'path': '/dev/sdb', 'batching': 'unlocked'})
check('and Unlocked is passed on', reqs() and reqs()[0]['batching'] == 'unlocked')
batch_unlock.unlocked = _orig
clear_reqs()
json.dump({'state': 'running', 'step': "Writing the stick. Don't pull it.", 'pct': 42, 'left_s': 300,
           'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}, open(os.path.join(BS, 'status.json'), 'w'))
html = card()
check('progress shows with time left and Don\'t pull', '42%' in html and 'About 5 min left' in html and "Don't pull" in html)
json.dump({'state': 'failed', 'problem': 'The stick did not read back the same as the image.', 'solution': 'Try a different stick.',
           'at': '2026-11-17T20:05:00Z'}, open(os.path.join(BS, 'status.json'), 'w'))
check('the Please check box names the batching choice (17 Nov 2026)', "'\\n\\nBatching: ' +" in card() or 'Batching: \' +' in card())
json.dump({'state': 'done', 'message': 'Done: boot stick %s, batching locked, checked. OK to pull.' % HEREVER,
           'added': ['the Winlink forms'], 'stick_id': 'b-1234', 'at': '2026-11-17T20:05:00Z', 'ended': time.time() - 30},
          open(os.path.join(BS, 'status.json'), 'w'))
check('done says plainly the stick can be pulled, no Safely remove', 'You can pull the stick out now' in card()
      and 'no' in card() and 'Safely remove needed' in card())
# 22 Nov 2026: an old result is a plain line with its time, not "pull it out now" beside a fresh list
json.dump({'state': 'done', 'message': 'Done.', 'stick_id': 'b-1234', 'at': '2026-11-17T20:05:00Z', 'ended': 1763409900},
          open(os.path.join(BS, 'status.json'), 'w'))
check('an old Done is a plain line with its time (22 Nov 2026)', 'You can pull the stick out now' not in card()
      and 'id="bootstickLast"' in card() and 'b-1234' in card())
json.dump({'state': 'failed', 'problem': 'The stick did not read back the same as the image.', 'solution': 'Try a different stick.',
           'at': '2026-11-17T20:05:00Z'}, open(os.path.join(BS, 'status.json'), 'w'))
check('a stopped one shows the problem and what to do', 'did not read back' in card() and 'Try a different stick.' in card())

print('\n--- operators ---')
client.post('/manager/users/add', data={'username': 'op1', 'role': 'operator', 'password': 'oppass1234', 'password2': 'oppass1234'})
check('an operator signs in', login('op1', 'oppass1234'))
page = client.get('/manager?tab=system').get_data(as_text=True)
check('an operator does not see the card', 'id="bootstickCard"' not in page)
client.post('/manager/bootstick/write', data={'path': '/dev/sdb'})
check('and cannot make one', not reqs())

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED')
