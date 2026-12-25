"""Boot stick logs and the sync record (19 Nov 2026): a station collects a boot stick's laptop logs, notes them in
the stick's collected.txt, writes one sync line per plug-in (with a check value), reads the lines other stations
wrote, never renames a boot stick, and the forms program sends the logs to the hub (asking first what it has).

    python3 tests/test_sticklogs_20261119.py        (from usb_handoff/)
"""
import base64
import gzip
import hashlib
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'winlink_forms'))
os.environ.setdefault('HANDOFF_NAMING_WAIT', '0')
import handoff_helper as hh  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


W = tempfile.mkdtemp(prefix='sticklogs-test-')
MAN = os.path.join(W, 'manager')
STATE, USB = os.path.join(MAN, 'handoff'), os.path.join(W, 'usb')
os.makedirs(USB)
h = hh.Helper(STATE, USB, need_mount=False, ctrl_dir=os.path.join(MAN, 'usb'))
json.dump({'server_id': 'aaaa1111bbbb2222', 'short': 'QTH', 'server_name': 'KJ6TTN QTH',
           'program_version': '2026.11.19.1-test'}, open(os.path.join(STATE, 'info.json'), 'w'))

mount = os.path.join(USB, 'B00T-0001')
logs = os.path.join(mount, 'KJ6TTN-boot-stick', 'logs')
os.makedirs(logs)
os.makedirs(os.path.join(mount, 'casper'))
open(os.path.join(mount, 'casper', 'filesystem.squashfs'), 'w').write('x')
json.dump({'stick_id': 'b-f2ee4abe', 'version': '2026.11.17.3-test', 'logging': 'full'},
          open(os.path.join(mount, 'KJ6TTN-boot-stick', 'stick-record.json'), 'w'))
open(os.path.join(logs, '2B105366Q-20261119-1312.txt'), 'w').write('KJ6TTN boot stick LOG (full)\nline\n')
open(os.path.join(logs, '2B105366Q-20261119-1500.txt'), 'w').write('KJ6TTN boot stick LOG (full)\nsecond start\n')
open(os.path.join(logs, 'notes from someone.txt'), 'w').write('not a log')
os.makedirs(os.path.join(mount, 'KJ6TTN-messages', 'Waiting to send', '2026-11-19'))
for i in range(3):
    open(os.path.join(mount, 'KJ6TTN-messages', 'Waiting to send', '2026-11-19', '0000%d - x.txt' % i), 'w').write('m')

print('\n--- the helper sees a boot stick ---')
st = next(s for s in h.sticks() if s['uuid'] == 'B00T-0001')
check('it is a boot stick', st['boot'] is True)
check('its stick ID comes from its record', st['stick_id'] == 'b-f2ee4abe', st['stick_id'])
check('an ordinary stick is not a boot stick', hh.is_boot_stick(W) is False)

print('\n--- logs collected, once ---')
check('two logs copied (the odd file left alone)', h.collect_stick_logs(st) == 2)
kept = os.path.join(STATE, 'sticklogs', 'b-f2ee4abe')
check('kept under the stick ID', sorted(f for f in os.listdir(kept) if f.endswith('.txt'))
      == ['2B105366Q-20261119-1312.txt', '2B105366Q-20261119-1500.txt'])
col = open(os.path.join(logs, 'collected.txt')).read()
check('the stick\'s collected.txt lists both', col.count('2B105366Q-20261119-') == 2, col)
check('the same logs are not copied again', h.collect_stick_logs(st) == 0)
open(os.path.join(logs, '2B105366Q-20261119-1500.txt'), 'a').write('more lines\n')
check('a log that grew is copied again', h.collect_stick_logs(st) == 1)

print('\n--- the sync record ---')
sync = os.path.join(mount, 'KJ6TTN-boot-stick', 'sync.txt')
lines = [ln for ln in open(sync).read().splitlines() if not ln.startswith('#')]
check('one line for this plug-in (not one per pass)', len(lines) == 1, lines)
recs = h.read_sync(mount)
check('the line checks out', recs and recs[-1]['ok'], recs)
r = recs[-1]
check('it names the station, version and stick', r.get('station') == 'KJ6TTN QTH' and r.get('version') == '2026.11.19.1-test'
      and r.get('stick') == 'b-f2ee4abe' and r.get('id') == hashlib.sha256(b'aaaa1111bbbb2222').hexdigest()[:8], r)
check('the station\'s own id is never written on the stick (22 Nov 2026)', 'aaaa1111bbbb2222' not in open(os.path.join(mount, 'KJ6TTN-boot-stick', 'sync.txt')).read() if os.path.exists(os.path.join(mount, 'KJ6TTN-boot-stick', 'sync.txt')) else True)
check('it counts the messages on the stick (no contents)', r.get('messages') == '3 on stick', r)
check('the hub has not had them yet', (r.get('hub') or '').startswith('pending'), r)
with open(sync, 'a') as f:
    f.write(lines[0].replace('KJ6TTN QTH', 'KJ6TTN FAKE') + '\n')
check('a changed line shows as damaged', h.read_sync(mount)[-1]['ok'] is False)
h.synced.discard('B00T-0001')             # pulled and plugged in again
h.collect_stick_logs(st)
check('plugged in again: one more line', len([ln for ln in open(sync).read().splitlines() if not ln.startswith('#')]) == 3)
idx = json.load(open(os.path.join(kept, 'index.json')))
check('the index keeps the stick\'s history', len(idx.get('sync') or []) == 3, idx.get('sync'))

print('\n--- another station reads the history ---')
W2 = tempfile.mkdtemp(prefix='sticklogs-test2-')
S2 = os.path.join(W2, 'manager', 'handoff')
h2 = hh.Helper(S2, USB, need_mount=False, ctrl_dir=os.path.join(W2, 'manager', 'usb'))
json.dump({'server_id': 'cccc3333dddd4444', 'server_name': 'EOC PI', 'program_version': '2026.11.19.1-test'},
          open(os.path.join(S2, 'info.json'), 'w'))
os.makedirs(os.path.join(W2, 'manager', 'hub'))
json.dump({'b-f2ee4abe': {}}, open(os.path.join(W2, 'manager', 'hub', 'sticklogs-sent.json'), 'w'))
st2 = next(s for s in h2.sticks() if s['uuid'] == 'B00T-0001')
h2.collect_stick_logs(st2)
idx2 = json.load(open(os.path.join(S2, 'sticklogs', 'b-f2ee4abe', 'index.json')))
earlier = [s for s in idx2['sync'] if s.get('station') == 'KJ6TTN QTH' and s.get('ok')]
check('the second station sees where the stick was before', len(earlier) == 2, idx2['sync'])
check('and adds its own line', idx2['sync'][-1].get('mine') is True and 'EOC PI' in idx2['sync'][-1]['line'])

print('\n--- never renamed, never on a backup drive ---')
os.makedirs(h.ctrl, exist_ok=True)
h.ask_host_label('B00T-0001', 'QTH-K1')
check('no rename asked for a boot stick', not os.path.exists(os.path.join(h.ctrl, 'label.json')))
bk = os.path.join(USB, 'BACK-0001')
os.makedirs(os.path.join(bk, 'KJ6TTN-backup'))
open(os.path.join(bk, 'KJ6TTN-backup', '.auxcomm-backup-drive'), 'w').write('')
os.makedirs(os.path.join(bk, 'KJ6TTN-boot-stick', 'logs'))
open(os.path.join(bk, 'KJ6TTN-boot-stick', 'logs', 'X-20261119-1000.txt'), 'w').write('x')
sb = next(s for s in h.sticks() if s['uuid'] == 'BACK-0001')
check('a backup drive is left alone', h.collect_stick_logs(sb) == 0 and not os.path.exists(os.path.join(bk, 'KJ6TTN-boot-stick', 'sync.txt')))
plain = os.path.join(USB, 'PLAI-0001')
os.makedirs(os.path.join(plain, 'KJ6TTN-boot-stick', 'logs'))
open(os.path.join(plain, 'KJ6TTN-boot-stick', 'logs', 'X-20261119-1000.txt'), 'w').write('x')
sp = next(s for s in h.sticks() if s['uuid'] == 'PLAI-0001')
check('a stick nobody approved (and not a boot stick) is not written to', h.collect_stick_logs(sp) == 0
      and not os.path.exists(os.path.join(plain, 'KJ6TTN-boot-stick', 'sync.txt')))
os.environ['HANDOFF_COLLECT_LOGS'] = '0'
hh.Helper.COLLECT_LOGS = False
check('switched off (the laptop itself): nothing collected', h.collect_stick_logs(st) == 0)
hh.Helper.COLLECT_LOGS = True

print('\n--- the forms program sends them to the hub ---')
try:
    import handoff_view
    import hub_client
    import stick_logs
    handoff_view.folder = lambda *p: os.path.join(STATE, *p)
    hub_client.folder = lambda: os.path.join(MAN, 'hub')
    os.makedirs(os.path.join(MAN, 'hub'), exist_ok=True)
    w = stick_logs.waiting()
    check('two logs wait for the hub', len(w) == 2, w)
    calls = []

    def post(path, body, auth='', timeout=20):
        calls.append((path, body))
        if path.endswith('/have'):
            return {'have': [{'stick': 'b-f2ee4abe', 'file': '2B105366Q-20261119-1312.txt',
                              'sha256': body['items'][0]['sha256']}]}
        return {'ok': True}
    words = stick_logs.send_waiting(post, 'Station x:y', 'rd')
    check('asked first, then sent only what the hub lacked', [c[0] for c in calls]
          == ['/api/v1/stick-log/have', '/api/v1/stick-log'], [c[0] for c in calls])
    sent_body = calls[1][1]
    text = gzip.decompress(base64.b64decode(sent_body['gz'])).decode()
    check('the whole log goes from an R&D station', 'more lines' in text and sent_body['summary'] is False)
    check('with the sync history', len(sent_body['sync']) >= 3)
    check('nothing left waiting', stick_logs.waiting() == [] and '2 boot stick logs sent' in words, words)
    h.synced.discard('B00T-0001')
    h.collect_stick_logs(st)
    check('the helper now writes "hub sent"', h.read_sync(mount)[-1].get('hub') == 'sent', h.read_sync(mount)[-1])
    # Stable: only a summary
    open(os.path.join(logs, '2B105366Q-20261119-1700.txt'), 'w').write('top\nERROR one\nwarning two\n')
    h.collect_stick_logs(st)
    calls.clear()
    stick_logs.send_waiting(lambda p, b, a='', timeout=20: (calls.append((p, b)) or ({'have': []} if p.endswith('have') else {'ok': True})), 'a', 'stable')
    t2 = gzip.decompress(base64.b64decode(calls[-1][1]['gz'])).decode()
    check('a Stable station sends only a summary', calls[-1][1]['summary'] is True and 'summary only' in t2 and '1 with errors' in t2, t2)
    calls.clear()
    open(os.path.join(logs, '2B105366Q-20261119-1800.txt'), 'w').write('x\n')
    h.collect_stick_logs(st)

    def old_hub(p, b, a='', timeout=20):
        raise RuntimeError('the hub said no (404)')
    check('an older hub: kept waiting, said plainly', 'does not take them yet' in stick_logs.send_waiting(old_hub, 'a', 'rd')
          and len(stick_logs.waiting()) == 1)
    summ = stick_logs.summary()
    check('the card summary lists the stick', summ['sticks'] and summ['sticks'][0]['stick'] == 'b-f2ee4abe', summ)
except ImportError as e:
    print('  skip the forms program part (%s)' % e)

print('\n%d problem(s)' % len(fails))
sys.exit(1 if fails else 0)
