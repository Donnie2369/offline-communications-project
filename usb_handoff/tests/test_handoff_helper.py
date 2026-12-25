"""USB hand-off helper, against fake sticks in a temporary folder.

    python3 tests/test_handoff_helper.py
"""
import json
import os
os.environ.setdefault('HANDOFF_NAMING_WAIT', '0')   # 2026-10-28: no host namer in tests: no wait for the name
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import handoff_helper as hh  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


W = tempfile.mkdtemp(prefix='handoff-test-')
STATE, USB = os.path.join(W, 'state'), os.path.join(W, 'usb')
os.makedirs(USB)
h = hh.Helper(STATE, USB, need_mount=False)
# a station always has its id (usb_sticks.identity) before any stick is approved (22 Nov 2026: tags need it)
os.makedirs(STATE, exist_ok=True)
hh.write_json(os.path.join(STATE, 'info.json'), {'server_id': 'aaaa1111bbbb2222'})


def spool(i, name, content, seq=None, send_to='W6XYZ'):
    hh.write_json(os.path.join(STATE, 'spool', i + '.json'), {
        'id': i, 'name': name, 'content': content, 'seq': seq, 'send_to': send_to, 'form': 'RRI Welfare Radiogram v. 2.7',
        'what': 'test', 'queued': '2026-10-17T15:%s:00Z' % i[-2:]})


print('\n--- no stick ---')
spool('p-41', 'RRI Welfare Radiogram v. 2.7 - No 0041 Sam: Brown - 2026-10-17 15:32', '{"SeqNum": "41"}', 41)
spool('p-42', 'RRI Welfare Radiogram v. 2.7 - No 0042 Ann - 2026-10-17 15_33', '{"SeqNum": "42"}', 42)
h.once()
st = hh.read_json(os.path.join(STATE, 'status.json'))
check('with no stick, both wait', st['waiting'] == 2 and not st['sticks'], st)

print('\n--- a stick that is not approved, and a backup drive ---')
A = os.path.join(USB, 'AAAA-1111'); os.makedirs(A)
B = os.path.join(USB, 'CE3B-6277'); os.makedirs(os.path.join(B, 'KJ6TTN-backup'))
open(os.path.join(B, 'KJ6TTN-backup', '.auxcomm-backup-drive'), 'w').write('{}')
h.once()
check('nothing written to a stick nobody approved', not os.path.exists(os.path.join(A, hh.TOP)))
check('a backup drive cannot be approved', 'backup drive' in h.approve('CE3B-6277'))
hh.write_json(os.path.join(STATE, 'requests', '1.json'), {'action': 'approve', 'uuid': 'AAAA-1111', 'by': 'tester'})
h.once()
tag = hh.read_json(os.path.join(A, hh.TAG))
check('approving writes the tag with stick number 1', tag and tag['number'] == 1, tag)

print('\n--- writing ---')
files = []
for root, _, names in os.walk(os.path.join(A, hh.TOP)):
    files += [os.path.join(root, n) for n in names]
# 2026-10-27: each trip folder also holds the hand-off slip, the ICS-309 pages and the list (not messages)
msgs = [f for f in files if '/20' in f and f.endswith('.txt') and not os.path.basename(f).startswith('ICS-309 page ')]
check('both messages on the stick, in a session folder', len(msgs) == 2, files)
check('no ":" in any file name (FAT/Windows)', all(':' not in os.path.basename(f) for f in msgs))
check('the content is exactly the Save data', sorted(open(f).read() for f in msgs) == ['{"SeqNum": "41"}', '{"SeqNum": "42"}'])
check('no temporary files left', not any(f.endswith('.part') for f in files))
done = sorted(os.listdir(os.path.join(STATE, 'done')))
check('each is marked done only once checked', done == ['p-41.json', 'p-42.json'], done)
readme = open(os.path.join(A, hh.TOP, 'README.txt')).read()
check('README says which numbers are on it', 'messages 41 to 42 (2 messages)' in readme)
check('README tells the operator to LOAD, send to the address listed, and delete', 'LOAD' in readme
      and 'W6XYZ' in readme and 'DELETE' in readme)
csvt = open(os.path.join(A, hh.TOP, 'handed-off.csv')).read()
check('handed-off.csv lists each file with its Send to address', csvt.count('W6XYZ') == 2 and 'Send to' in csvt)
st = hh.read_json(os.path.join(STATE, 'status.json'))
check('status: nothing waiting, stick 1 holds 2', st['waiting'] == 0 and st['sticks'][0]['on_stick'] == 2, st)

print('\n--- 13 Nov 2026: the station\'s Winlink forms library goes on the stick beside the messages ---')
os.makedirs(os.path.join(STATE, 'forms'), exist_ok=True)
open(os.path.join(STATE, 'forms', 'Winlink Standard Forms 1.1.22.0.zip'), 'wb').write(b'PK-zip-1.1.22.0' * 100)
hh.write_json(os.path.join(STATE, 'info.json'), {'server_id': 'aaaa1111bbbb2222', 'station': 'W6TST', 'place': 'TEST', 'forms_version': '1.1.22.0',
                                                'forms_zip': 'Winlink Standard Forms 1.1.22.0.zip'})
open(os.path.join(A, hh.TOP, 'Winlink Standard Forms 1.1.20.0.zip'), 'wb').write(b'old')
spool('p-50', 'No 0050', '{"SeqNum": "50"}', 50)
h.once()
z = os.path.join(A, hh.TOP, 'Winlink Standard Forms 1.1.22.0.zip')
check('the forms library zip is on the stick, whole', os.path.isfile(z) and os.path.getsize(z) == 1500)
check('an older forms zip on the stick is removed', not os.path.exists(os.path.join(A, hh.TOP, 'Winlink Standard Forms 1.1.20.0.zip')))
check('the README says the forms are on the stick and how to use them',
      'Winlink Standard Forms 1.1.22.0.zip' in open(os.path.join(A, hh.TOP, 'README.txt')).read())
hh.write_json(os.path.join(STATE, 'info.json'), {'server_id': 'aaaa1111bbbb2222', 'station': 'W6TST', 'place': 'TEST', 'forms_version': '1.1.22.0',
                                                'forms_zip': '../evil.zip'})
h.put_forms(os.path.join(A, hh.TOP))
check('a forms zip name with a folder in it is ignored', not os.path.exists(os.path.join(A, 'evil.zip')))

print('\n--- a gap is pointed out on the stick ---')
spool('p-44', 'No 0044', '{"SeqNum": "44"}', 44)
h.once()
readme = open(os.path.join(A, hh.TOP, 'README.txt')).read()
check('README names the number in the range that is not on the stick', 'NOT on this stick' in readme and '43' in readme)

print('\n--- a full stick: nothing written, it says so ---')
real = os.statvfs
class FakeSt:
    f_bavail, f_frsize, f_blocks = 10, 1000, 1000000
hh.os.statvfs = lambda p: FakeSt()
spool('p-45', 'No 0045', '{"SeqNum": "45"}', 45)
h.once()
hh.os.statvfs = real
st = hh.read_json(os.path.join(STATE, 'status.json'))
check('message 45 waits; error says the stick is full', st['waiting'] == 1 and 'full' in st['errors'][0]['text'], st)
check('it is not marked done', not os.path.exists(os.path.join(STATE, 'done', 'p-45.json')))

print('\n--- a write that does not read back the same ---')
real_same = hh.Helper.__dict__['_same']
hh.Helper._same = staticmethod(lambda p, d: False)
h.once()
hh.Helper._same = real_same
check('not marked done, and said', not os.path.exists(os.path.join(STATE, 'done', 'p-45.json'))
      and 'read back' in hh.read_json(os.path.join(STATE, 'status.json'))['errors'][0]['text'])
h.once()
check('written next time', os.path.exists(os.path.join(STATE, 'done', 'p-45.json')))

print('\n--- stick pulled, next stick ---')
os.rename(A, os.path.join(W, 'pulled'))
spool('p-46', 'No 0046', '{"SeqNum": "46"}', 46)
h.once()
check('waits with no stick', hh.read_json(os.path.join(STATE, 'status.json'))['waiting'] == 1)
C = os.path.join(USB, 'CCCC-3333'); os.makedirs(C)
h.approve('CCCC-3333')
h.once()
check('the second stick gets number 2 and only the new message', hh.read_json(os.path.join(C, hh.TAG))['number'] == 2
      and 'message 46' not in open(os.path.join(C, hh.TOP, 'README.txt')).read()
      and 'messages 46 to 46 (1 message)' in open(os.path.join(C, hh.TOP, 'README.txt')).read())

print()
if fails:
    print('FAILED: %d' % len(fails))
    sys.exit(1)
print('ALL PASSED')
