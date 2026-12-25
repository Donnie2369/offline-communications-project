"""Copy of every message (2026-10-25), the helper's side, against fake sticks in a temporary folder.

    python3 tests/test_copy_20261025.py
"""
import hashlib
import json
import os
os.environ.setdefault('HANDOFF_NAMING_WAIT', '0')   # 2026-10-28: no host namer in tests: no wait for the name
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import handoff_helper as hh  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


hh.PER_FOLDER = 2          # small, so the "new folder every N files" rule shows with a few messages
W = tempfile.mkdtemp(prefix='copy-test-')
STATE, USB = os.path.join(W, 'state'), os.path.join(W, 'usb')
os.makedirs(USB)
h = hh.Helper(STATE, USB, need_mount=False)
# a station always has its id (usb_sticks.identity) before any stick is approved (22 Nov 2026: tags need it)
os.makedirs(STATE, exist_ok=True)
hh.write_json(os.path.join(STATE, 'info.json'), {'server_id': 'aaaa1111bbbb2222'})
COPY = os.path.join(STATE, 'copy')
os.makedirs(os.path.join(COPY, 'items'), exist_ok=True)
items = {}


def item(i, seq, content, place='active', day='2026-10-25', kind='public', form='RRI Welfare Radiogram v. 2.7',
         who='Jose Gonzalez'):
    name = '%05d - %s - %s 17_%02dZ%s' % (seq, form, day, seq % 60, (' - ' + who) if who else '')
    d = {'id': i, 'kind': kind, 'seq': seq, 'name': name, 'day': day, 'filed': day + 'T17:%02d:00Z' % (seq % 60),
         'form': form, 'digest': hashlib.sha1(content.encode()).hexdigest(), 'place': place, 'where': '',
         'content': content}
    items[i] = d
    hh.write_json(os.path.join(COPY, 'items', i + '.json'), d)


def manifest(on=True):
    hh.write_json(os.path.join(COPY, 'manifest.json'),
                  {'on': on, 'items': [{k: v for k, v in d.items() if k != 'content'} for d in items.values()]})


def stick(uuid, approve=True):
    path = os.path.join(USB, uuid)
    os.makedirs(path, exist_ok=True)
    if approve:
        h.approve(uuid, 'tester')
    return path


def files(root):
    out = []
    for r, _, names in os.walk(root):
        out += [os.path.relpath(os.path.join(r, n), root) for n in names]
    return sorted(out)


def run(n=1):
    for _ in range(n):
        h.once()


def status():
    return hh.read_json(os.path.join(STATE, 'status.json'))


def copy_of(uuid):
    return next((s.get('copy') or {}) for s in status()['sticks'] if s['uuid'] == uuid)


print('\n--- switched off (hand-off on, or an admin turned it off) ---')
item('n000041', 41, '{"SeqNum": "41"}')
manifest(on=False)
A = stick('AAAA-1111')
run()
check('nothing is copied while it is off', not os.path.exists(os.path.join(A, hh.COPY_TOP)))

print('\n--- on: every message, in the form Save data, in date folders ---')
item('n000042', 42, '{"SeqNum": "42"}')
item('n000043', 43, '{"Templateversion": "ICS 213 v.43.8", "Message": "Need cots"}', kind='agency',
     form='ICS 213 v.43.8', who='')
manifest()
run(3)
fa = files(os.path.join(A, hh.COPY_TOP))
msgs = [f for f in fa if f.endswith('Z.txt') or 'Gonzalez.txt' in f]
check('all three messages are on the stick', len(msgs) == 3, fa)
check('in "Waiting to send", a new date folder every 2 files here (1,000 on a real stick)',
      sum(f.startswith('Waiting to send/2026-10-25/') for f in msgs) == 2
      and sum(f.startswith('Waiting to send/2026-10-25 (2)/') for f in msgs) == 1, msgs)
p43 = next(f for f in msgs if f.split('/')[-1].startswith('00043'))
check('file name: number - form - time (UTC); no ":" anywhere', p43.endswith('00043 - ICS 213 v.43.8 - 2026-10-25 17_43Z.txt')
      and all(':' not in f for f in fa), p43)
check('the file is exactly the form Save data', open(os.path.join(A, hh.COPY_TOP, p43)).read()
      == '{"Templateversion": "ICS 213 v.43.8", "Message": "Need cots"}')
check('README.txt and messages.csv are on the stick', 'README.txt' in fa and 'messages.csv' in fa, fa)
readme = open(os.path.join(A, hh.COPY_TOP, 'README.txt'), encoding='utf-8').read()
check('README says what it is and how to Load it in Winlink Express',
      "COPY of every message it handled: 3 messages" in readme and 'press LOAD' in readme and 'Do not delete' in readme, readme[:400])
c = copy_of('AAAA-1111')
check('status: 3 on the stick, none pending', c.get('on_stick') == 3 and c.get('pending') == 0, c)
check('the whole stick was checked when it went in, all OK', c.get('check', {}).get('done')
      and c['check'].get('ok') == 3 and not c['check'].get('fixed'), c)

print('\n--- collected and deleted messages move to their folders ---')
items['n000041']['place'] = 'collected'
items['n000042']['place'] = 'not_sent'
items['n000042']['where'] = 'Deleted by tester: duplicate'
hh.write_json(os.path.join(COPY, 'items', 'n000041.json'), items['n000041'])
manifest()
run()
fa = files(os.path.join(A, hh.COPY_TOP))
check('41 is in Collected, same date folder and name',
      any(f.startswith('Collected/2026-10-25/00041 - ') for f in fa) and not any(f.startswith('Waiting to send/2026-10-25/00041') for f in fa), fa)
check('42 is in "Not sent (deleted)"', any(f.startswith('Not sent (deleted)/2026-10-25/00042 - ') for f in fa), fa)
csv_text = open(os.path.join(A, hh.COPY_TOP, 'messages.csv'), encoding='utf-8').read()
check('messages.csv gives each status and the reason', 'Collected' in csv_text and 'Deleted by tester: duplicate' in csv_text, csv_text)

print('\n--- an edited message: new version written, old one kept ---')
item('n000043', 43, '{"Templateversion": "ICS 213 v.43.8", "Message": "Need 40 cots"}', kind='agency',
     form='ICS 213 v.43.8', who='')
manifest()
run()
fa = files(os.path.join(A, hh.COPY_TOP))
now43 = [f for f in fa if '00043' in f]
check('the new version has the usual name, the old one ends "REPLACED hhmmZ"',
      len(now43) == 2 and any('REPLACED' in f for f in now43), now43)
cur = next(f for f in now43 if 'REPLACED' not in f)
check('and the usual name holds the new content', 'Need 40 cots' in open(os.path.join(A, hh.COPY_TOP, cur)).read())

print('\n--- a file deleted or changed on the stick is put back when the stick goes in again ---')
os.remove(os.path.join(A, hh.COPY_TOP, cur))
other = next(f for f in fa if f.startswith('Collected/'))
open(os.path.join(A, hh.COPY_TOP, other), 'w').write('changed on another computer')
shutil.move(A, os.path.join(W, 'pulled'))
run()
shutil.move(os.path.join(W, 'pulled'), A)
run(2)
c = copy_of('AAAA-1111')
check('the check on going in found both and wrote them again', c.get('check', {}).get('fixed') == 2
      and c['check'].get('ok') == 1 and c['check'].get('done'), c)
check('both read back right now', 'Need 40 cots' in open(os.path.join(A, hh.COPY_TOP, cur)).read()
      and open(os.path.join(A, hh.COPY_TOP, other)).read() == items['n000041']['content'])
readme = open(os.path.join(A, hh.COPY_TOP, 'README.txt'), encoding='utf-8').read()
check('README shows the last full check', 'Last full check' in readme and '2 written again' in readme, readme)

print('\n--- Check now ---')
hh.write_json(os.path.join(STATE, 'requests', '9-check.json'), {'action': 'check', 'uuid': 'AAAA-1111'})
run(2)
c = copy_of('AAAA-1111')
check('Check now reads every file back: all OK', c['check'].get('done') and c['check'].get('ok') == 3
      and not c['check'].get('fixed'), c)

print('\n--- a second stick gets the full copy; backup drives and unapproved sticks never ---')
B = stick('BBBB-2222')
U = stick('CCCC-3333', approve=False)
K = os.path.join(USB, 'DDDD-4444')
os.makedirs(os.path.join(K, 'KJ6TTN-backup'))
open(os.path.join(K, 'KJ6TTN-backup', '.auxcomm-backup-drive'), 'w').write('{}')
run(3)
fb = files(os.path.join(B, hh.COPY_TOP))
check('stick 2 has all three messages', len([f for f in fb if f.split('/')[-1][:5].isdigit()]) == 3, fb)
check('the unapproved stick and the backup drive are untouched',
      not os.path.exists(os.path.join(U, hh.COPY_TOP)) and not os.path.exists(os.path.join(K, hh.COPY_TOP)))

print('\n--- many messages: a few hundred per pass, status keeps coming ---')
hh.COPY_CHUNK = 2
for n in range(50, 57):
    item('n%06d' % n, n, '{"SeqNum": "%d"}' % n)
manifest()
run()
c = copy_of('AAAA-1111')
check('after one pass some are still to write, and status says how many', c.get('pending', 0) > 0, c)
run(6)
c = copy_of('AAAA-1111')
check('later passes finish them', c.get('pending') == 0 and c.get('on_stick') == 10, c)
hh.COPY_CHUNK = 400

print('\n--- a stick that fails never stops the helper ---')
real = h._write_one


def broken(*a, **k):
    raise OSError(5, 'Input/output error')


h._write_one = broken
item('n000060', 60, '{"SeqNum": "60"}')
manifest()
run()
st = status()
check('the helper keeps running and says what happened',
      any('server is not affected' in e['text'] for e in st['errors']), st['errors'])
h._write_one = real
run(2)
check('when the stick works again, the message is written', any('00060' in f for f in files(os.path.join(A, hh.COPY_TOP))))

real_sticks = h.sticks
h.sticks = lambda: [dict(s, writable=False) for s in real_sticks()]
run()
check('a read-only (locked or damaged) stick is reported, not written',
      any('cannot be written' in e['text'] for e in status()['errors']))
h.sticks = real_sticks

print('\n--- the hand-off is unchanged and does not mix with the copy ---')
check('nothing went into the hand-off folder', not os.path.exists(os.path.join(A, hh.TOP)))

shutil.rmtree(W, ignore_errors=True)
print('\nALL PASSED' if not fails else '\n%d FAILURE(S):\n  ' % len(fails) + '\n  '.join(fails))
sys.exit(1 if fails else 0)
