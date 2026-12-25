"""Boot stick (14 Nov 2026 test log): a backup stick made by the start screen before the laptop's id reached the
USB helper has a tag with no server id. It must still be offered as this laptop's backup, and get claimed."""
import os, sys, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'files'))
import start_screen as s
top = tempfile.mkdtemp(); s.USB_TOP = top
def stick(uuid, tag):
    m = os.path.join(top, uuid); os.makedirs(m)
    if tag is not None:
        json.dump(tag, open(os.path.join(m, s.TAG), 'w'))
stick('AAAA-0001', {"role": "keep", "by": "start screen", "server_id": "", "label": "TOSHIB-BAK"})
stick('BBBB-0002', {"role": "keep", "by": "start screen", "server_id": "OTHERLAPTOP"})
stick('CCCC-0003', {"role": "carry", "by": "start screen", "server_id": ""})
stick('DDDD-0004', None)
os.path.ismount = lambda p: os.path.isdir(p)          # test folders stand in for open sticks
fails = []
def check(label, cond):
    print(('ok   ' if cond else 'FAIL ') + label); cond or fails.append(label)
got = {c['uuid'] for c in s.backup_candidates({'id': 'LAP1'})}
check('unclaimed backup stick is offered', 'AAAA-0001' in got)
check('blank stick is offered', 'DDDD-0004' in got)
check("another laptop's backup is not offered", 'BBBB-0002' not in got)
check('a carry stick is not offered', 'CCCC-0003' not in got)
st = [x for x in s.sticks() if x['uuid'] == 'AAAA-0001'][0]
s.claim_backup(st, 'LAP1')
tag = json.load(open(os.path.join(top, 'AAAA-0001', s.TAG)))
check('claiming writes this laptop id', tag.get('server_id') == 'LAP1' and tag.get('label') == 'TOSHIB-BAK')
st2 = [x for x in s.sticks() if x['uuid'] == 'BBBB-0002'][0]
s.claim_backup(st2, 'LAP1')
check("another laptop's stick is never claimed", json.load(open(os.path.join(top, 'BBBB-0002', s.TAG)))['server_id'] == 'OTHERLAPTOP')
# 19 Nov 2026: the boot stick stays in and is offered first as the backup
stick('ZZZZ-0009', None)
os.makedirs(os.path.join(top, 'ZZZZ-0009', 'casper')); open(os.path.join(top, 'ZZZZ-0009', 'casper', 'filesystem.squashfs'), 'w').write('x')
c = s.backup_candidates({'id': 'LAP1'})
check('the boot stick is offered first, as the boot stick', c[0]['uuid'] == 'ZZZZ-0009' and c[0].get('boot') and 'boot stick' in c[0]['text'])
print('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)); sys.exit(1 if fails else 0)
