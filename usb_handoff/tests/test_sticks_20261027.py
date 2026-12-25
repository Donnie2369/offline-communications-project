"""CARRY and KEEP sticks (2026-10-27, usbsticks), the helper's side, against fake sticks in a temporary folder.

    python3 tests/test_sticks_20261027.py
"""
import hashlib
import json
import os
os.environ.setdefault('HANDOFF_NAMING_WAIT', '0')   # 2026-10-28: no host namer in tests: no wait for the name
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import handoff_helper as hh  # noqa: E402
import stick_files as sf     # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


W = tempfile.mkdtemp(prefix='sticks-test-')
STATE, USB, CTRL = os.path.join(W, 'state'), os.path.join(W, 'usb'), os.path.join(W, 'ctrl')
os.makedirs(USB)
h = hh.Helper(STATE, USB, need_mount=False, ctrl_dir=CTRL)
hh.write_json(os.path.join(STATE, 'info.json'), {'server_id': 'aaaa1111bbbb2222', 'short': 'KJ6TTN', 'site': 'Simi Valley',
                                                  'task_name': 'Rancho Simi Park shelter', 'from_id': 'KJ6TTN',
                                                  'server_name': 'kj6ttn'})
COPY = os.path.join(STATE, 'copy')
os.makedirs(os.path.join(COPY, 'items'), exist_ok=True)


def stick(uuid):
    os.makedirs(os.path.join(USB, uuid), exist_ok=True)
    return os.path.join(USB, uuid)


def ports(uuid, key, hub=None):
    os.makedirs(os.path.join(USB, '.ports'), exist_ok=True)
    hh.write_json(os.path.join(USB, '.ports', uuid + '.json'), {'uuid': uuid, 'key': key, 'devpath': key.split('|')[-1], 'hub': hub})


def spool(i, seq, sender, kind='public', number=None, send_to='W6XYZ'):
    hh.write_json(os.path.join(STATE, 'spool', i + '.json'), {
        'id': i, 'name': 'msg %s %s' % (i, sender), 'content': '{"SeqNum": "%s"}' % i, 'seq': seq, 'kind': kind,
        'number': number if number is not None else seq, 'sender': sender, 'send_to': send_to,
        'form': 'RRI Welfare Radiogram v. 2.7' if kind == 'public' else 'ICS 213 v.43.8', 'what': 'test',
        'queued': '2026-10-27T18:%02d:00Z' % ((seq or number) % 60)})


def walk(root):
    out = []
    for r, _, names in os.walk(root):
        out += [os.path.relpath(os.path.join(r, n), root) for n in names]
    return sorted(out)


print('\n--- approving a stick as CARRY or KEEP: names, tag, request to the host ---')
A, B = stick('AAAA-1111'), stick('BBBB-2222')
ports('AAAA-1111', 'pci-0000:01:00.0|usb3|2')
check('carry approve works', h.approve('AAAA-1111', 'opuser', 'carry') == '')
check('keep approve works', h.approve('BBBB-2222', 'opuser', 'keep') == '')
ta, tb = hh.read_json(os.path.join(A, hh.TAG)), hh.read_json(os.path.join(B, hh.TAG))
check('the carry stick is named KJ6TTN-1', ta.get('label') == 'KJ6TTN-1' and ta.get('role') == 'carry', ta)
check('the keep stick (Server Message Backup USB, 2026-10-29) is named KJ6TTN-BAK', tb.get('label') == 'KJ6TTN-BAK' and tb.get('role') == 'keep', tb)
check('both carry this server\'s id', ta.get('server_id') == tb.get('server_id') == 'aaaa1111bbbb2222')
req = hh.read_json(os.path.join(CTRL, 'label.json'))
check('the host is asked to name both sticks', [i['label'] for i in req['items']] == ['KJ6TTN-1', 'KJ6TTN-BAK'], req)
check('names fit a stick (11 characters at most)', all(len(i['label']) <= 11 for i in req['items']))
C = stick('CCCC-3333')
h.approve('CCCC-3333', 'opuser', 'carry')
check('the second stick going to the radio operator is KJ6TTN-2 (numbered per kind)', hh.read_json(os.path.join(C, hh.TAG))['label'] == 'KJ6TTN-2')
os.rename(C, os.path.join(W, 'away-C'))      # pulled out for now

print('\n--- a stick from another server is never written to ---')
F = stick('FFFF-9999')
hh.write_json(os.path.join(F, hh.TAG), {'number': 1, 'role': 'carry', 'label': 'RSP-C1', 'server_id': 'ffff0000ffff0000',
                                         'server': 'RSP', 'site': 'Rancho Simi Park'})
f = next(s for s in h.sticks() if s['uuid'] == 'FFFF-9999')
check('it shows as another server\'s, not approved', f['foreign'] and not f['approved'] and f['foreign_server'] == 'RSP', f)
# 22 Nov 2026 (taking messages off a stick, step 4: look only): what it holds that no server has taken yet
check('it holds nothing yet', f['holds'] == {'count': 0, 'first': None, 'last': None}, f['holds'])
trip = os.path.join(F, hh.TOP, 'RSP 2026-11-19 1800')
os.makedirs(os.path.join(trip, hh.BATCH_DIR)); os.makedirs(os.path.join(F, hh.TOP, 'ALREADY-SENT-VIA-QTH'))
for n in ('00003 - RRI Welfare Radiogram.txt', '00007 - RRI Welfare Radiogram.txt', 'README.txt', 'handed-off.csv'):
    open(os.path.join(trip, n), 'w').write('x')
open(os.path.join(F, hh.TOP, 'ALREADY-SENT-VIA-QTH', '00001 - taken.txt'), 'w').write('x')
hh._HOLDS_CACHE.clear()
f = next(s for s in h.sticks() if s['uuid'] == 'FFFF-9999')
check('it holds 2 message files, 00003 to 00007 (README and already-taken left out)',
      f['holds'] == {'count': 2, 'first': 3, 'last': 7}, f['holds'])
check('our own sticks are not looked through', all(s.get('holds') is None for s in h.sticks() if not s['foreign']))
check('approving it without taking over is refused', 'another server' in h.approve('FFFF-9999', 'opuser', 'carry'))
check('it is not a carry stick here', 'FFFF-9999' not in [s['uuid'] for s in h.carry_sticks()])
check('taking it over works and gives it our name', h.approve('FFFF-9999', 'opuser', 'keep', take=True) == ''
      and hh.read_json(os.path.join(F, hh.TAG))['label'] == 'KJ6TTN-BAK2'
      and hh.read_json(os.path.join(F, hh.TAG))['server_id'] == 'aaaa1111bbbb2222')
os.rename(F, os.path.join(W, 'away-F'))

print('\n--- sending by stick: only the CARRY stick gets the messages, with slip and ICS-309 ---')
hh.write_json(os.path.join(COPY, 'manifest.json'), {'on': True, 'handoff': True, 'items': []})
spool('p-00041', 41, 'Jose Gonzalez')
spool('p-00042', 42, 'Ann Lee')
spool('a-xyz', None, 'Pat Lee (American Red Cross)', kind='agency', number=43, send_to='')
h.once()
st = hh.read_json(os.path.join(STATE, 'status.json'))
check('nothing waits once written', st['waiting'] == 0, st['waiting'])
top_a = walk(os.path.join(A, hh.TOP))
check('the carry stick has the three messages', sum(1 for f in top_a if f.startswith('20') and f.endswith('.txt')
                                                     and 'ICS-309' not in f) == 3, top_a)
check('the keep stick got no hand-off files', not os.path.exists(os.path.join(B, hh.TOP)), walk(B))
trip_dir = [f.split('/')[0] for f in top_a if '/' in f][0]
names = [f.split('/', 1)[1] for f in top_a if f.startswith(trip_dir + '/')]
check('the trip folder has the slip, ICS-309 page 1 of 1 and the list',
      {'HAND-OFF SLIP.html', 'ICS-309 page 1 of 1.txt', 'Message list.csv'} <= set(names), names)
slip = open(os.path.join(A, hh.TOP, trip_dir, 'HAND-OFF SLIP.html'), encoding='utf-8').read()
check('the slip names the stick and the messages', 'KJ6TTN-1' in slip and 'Messages 00041 to 00043 (3 messages)' in slip, '')
check('the slip has lines for the carrier and the ham, and a signature', 'Carried by' in slip and 'Call sign' in slip
      and 'Received by' in slip and 'Signature (radio operator)' in slip)
check('it says this is the first stick of the event', 'first stick of this event' in slip)
save = open(os.path.join(A, hh.TOP, trip_dir, 'ICS-309 page 1 of 1.txt'), encoding='utf-8').read()
lines = save.split('\n')
check('the 309 has 30 rows and a header line, as the Winlink form saves', len(lines) == 32 and lines[-1] == '', len(lines))
row1 = lines[0].split('\t')
check('row 1: time empty for the ham, from us, to the address, subject with number, sender and when it left',
      row1[0] == '' and row1[1] == 'KJ6TTN' and row1[2] == 'W6XYZ' and row1[3].startswith('00041 Welfare radiogram - Jose Gonzalez - left ')
      and row1[3].endswith('Z'), row1)
row3 = lines[2].split('\t')
check('the served-agency form has its number and form name', row3[3].startswith('00043 ICS 213 - Pat Lee (American Red Cross)'), row3)
head = lines[30].split('\t')
check('header: task name and prepared time filled, operator and station id left for the ham',
      head[1] == 'Rancho Simi Park shelter' and head[2].endswith('Z') and head[4] == '' and head[5] == '', head)
check('every From/To fits the form (13), every Subject 90', all(len(c.split('\t')[1]) <= 13 and len(c.split('\t')[3]) <= 90
                                                                 for c in lines[:30]))
lst = open(os.path.join(A, hh.TOP, trip_dir, 'Message list.csv'), encoding='utf-8').read()
check('the list has all four times as columns', 'Filed (UTC)' in lst and 'Left us (UTC)' in lst and 'Sent by ham (UTC)' in lst
      and 'Confirmed (UTC)' in lst and 'Jose Gonzalez' in lst)
trips = os.listdir(os.path.join(STATE, 'trips'))
check('a trip is recorded', len(trips) == 1, trips)
trip = hh.read_json(os.path.join(STATE, 'trips', trips[0]))
check('the trip has the stick name, started, not ended yet', trip['label'] == 'KJ6TTN-1' and trip['started'] and not trip['ended'], trip)
done = [hh.read_json(os.path.join(STATE, 'done', n)) for n in os.listdir(os.path.join(STATE, 'done'))]
check('each done record has its trip, number and sender', all(d.get('trip') == trip['id'] and d.get('number') and d.get('sender')
                                                              for d in done), done)
check('the agency form keeps no seq (the numbers check is unchanged)', [d for d in done if d['kind'] == 'agency'][0].get('seq') is None)
check('busy.json is gone once written', not os.path.exists(os.path.join(STATE, 'busy.json')))
light = hh.read_json(os.path.join(STATE, 'light.json'))
check('the light says OK to pull (slow blink)', light['mode'] == 'slow', light)
sa = next(s for s in st['sticks'] if s['uuid'] == 'AAAA-1111')
check('status has the role, name and port', sa['role'] == 'carry' and sa['label'] == 'KJ6TTN-1'
      and sa['port'].get('key') == 'pci-0000:01:00.0|usb3|2', sa)
check('status has the trip of a plugged-in carry stick', sa['trip'] == trip['id'])

print('\n--- pulled out: the trip ends; the next trip says where the last one ended ---')
os.rename(A, os.path.join(W, 'away-A'))
h.once()
trip = hh.read_json(os.path.join(STATE, 'trips', trips[0]))
check('the trip has its end time', trip['ended'], trip)
light = hh.read_json(os.path.join(STATE, 'light.json'))
check('no carry stick in: the light is solid', light['mode'] == 'solid', light)
spool('p-00044', 44, 'Sam Brown')
h.once()
check('with no carry stick it waits (the keep stick does not take it)', hh.read_json(os.path.join(STATE, 'status.json'))['waiting'] == 1)
light = hh.read_json(os.path.join(STATE, 'light.json'))
check('still solid', light['mode'] == 'solid')
os.rename(os.path.join(W, 'away-C'), C)
h.sessions.clear()
h.once()
cdirs = [f for f in walk(os.path.join(C, hh.TOP)) if f.endswith('HAND-OFF SLIP.html')]
slip2 = open(os.path.join(C, hh.TOP, cdirs[0]), encoding='utf-8').read()
check('the second trip (KJ6TTN-2) says the stick before ended at 00043', 'KJ6TTN-2' in slip2 and 'ended at message 00043' in slip2, '')
check('and holds only 00044', '00044' in slip2 and '00041' not in slip2.split('Messages on this stick')[1])

print('\n--- the busy marker while writing ---')
seen = []
real = h._write_one


def watch(stick_, folder, item):
    seen.append(os.path.exists(os.path.join(STATE, 'busy.json')))
    return real(stick_, folder, item)


h._write_one = watch
spool('p-00045', 45, 'Lee Park')
h.once()
h._write_one = real
check('busy.json is there while a file is written (fast blink)', seen and all(seen), seen)
check('and gone after', not os.path.exists(os.path.join(STATE, 'busy.json')))

print('\n--- review fixes: a stick closed between two files ---')
calls = {'n': 0}
real_open = h.still_open


def closes_after_one(stick_, path=''):
    calls['n'] += 1
    return calls['n'] <= 3 and real_open(stick_, path)      # 1st file: before + after; then the stick "closes"


spool('p-00046', 46, 'Kim Ho')
spool('p-00047', 47, 'Lou Diaz')
before_done = set(os.listdir(os.path.join(STATE, 'done')))
h.still_open = closes_after_one
h.once()
h.still_open = real_open
new_done = set(os.listdir(os.path.join(STATE, 'done'))) - before_done
check('the message written before the stick closed counts; the next one is NOT marked done', len(new_done) == 1, new_done)
check('the other one still waits for a stick', hh.read_json(os.path.join(STATE, 'status.json'))['waiting'] >= 1)
check('the card is told why', any('closed or pulled out' in e['text'] for e in hh.read_json(os.path.join(STATE, 'status.json'))['errors']))
st0 = next(x for x in h.sticks() if x['uuid'] == 'CCCC-3333')
check('a file that landed somewhere other than the stick is not counted', h._write_one(dict(st0, dev=-1), os.path.join(C, hh.TOP), {
    'id': 'zz', 'name': 'zz', 'content': 'x'}) is None)
h.once()
check('the next pass writes the rest', hh.read_json(os.path.join(STATE, 'status.json'))['waiting'] == 0)
fd = h.hold(st0)
check('the stick is held open while writing (so it cannot be closed for its name mid-batch)', fd is not None)
h.release(fd)
lights = []
real_light = h._light
h._light = lambda mode: (lights.append(mode), real_light(mode))
spool('p-00048', 48, 'Ida Fox')
h.once()
h._light = real_light
check('the light goes solid before a batch, slow after', lights[:1] == ['solid'] and lights[-1] == 'slow', lights)

print('\n--- review fixes: our own id unknown, open trips after a restart ---')
info = hh.read_json(os.path.join(STATE, 'info.json'))
hh.write_json(os.path.join(STATE, 'info.json'), dict(info, server_id=''))
st1 = next(x for x in h.sticks() if x['uuid'] == 'CCCC-3333')
check('with our id unknown, a stick tagged by a server is not used (fails closed)', st1['foreign'] and not st1['approved'], st1)
hh.write_json(os.path.join(STATE, 'info.json'), info)
h2 = hh.Helper(STATE, USB, need_mount=False, ctrl_dir=CTRL)      # a restarted helper
os.rename(C, os.path.join(W, 'away-C2'))
h2.once()
open_trips = [t for t in (hh.read_json(os.path.join(STATE, 'trips', n)) for n in os.listdir(os.path.join(STATE, 'trips')))
              if t.get('uuid') == 'CCCC-3333' and not t.get('ended')]
check('a trip open before a restart gets its end time once its stick is gone', not open_trips, open_trips)
os.rename(os.path.join(W, 'away-C2'), C)
check('public text that looks like a formula stays text in the spreadsheet', "'=HYPERLINK" in sf.list_csv([{'sender': '=HYPERLINK(1)'}]))

print('\n--- the KEEP stick: the copy, also while sending by stick, with the running ICS-309 ---')
items = []
for seq, who in ((41, 'Jose Gonzalez'), (42, 'Ann Lee')):
    content = '{"n": %d}' % seq
    d = {'id': 'n%06d' % seq, 'kind': 'public', 'seq': seq, 'name': '%05d - RRI Welfare Radiogram v. 2.7 - 2026-10-27 18_%02dZ - %s' % (seq, seq, who),
         'day': '2026-10-27', 'filed': '2026-10-27T18:%02d:00Z' % seq, 'form': 'RRI Welfare Radiogram v. 2.7',
         'digest': hashlib.sha1(content.encode()).hexdigest(), 'place': 'active', 'where': ''}
    hh.write_json(os.path.join(COPY, 'items', d['id'] + '.json'), dict(d, content=content))
    items.append(d)
hh.write_json(os.path.join(COPY, 'manifest.json'), {'on': True, 'handoff': True, 'items': items, 'times': {
    'n000041': {'left': '2026-10-27T19:05:00Z', 'sent': '2026-10-27T19:40:00Z', 'sent_by': 'W6ABC', 'sender': 'Jose Gonzalez'},
    'n000042': {'left': '2026-10-27T19:05:00Z', 'sender': 'Ann Lee'}}})
for _ in range(3):
    h.once()
kb = walk(os.path.join(B, hh.COPY_TOP))
check('the keep stick has both messages while sending by stick is on', sum(1 for f in kb if f.startswith('Waiting to send/')) == 2, kb)
check('the carry sticks did not get the copy', not os.path.exists(os.path.join(C, hh.COPY_TOP)))
check('the keep stick has ICS-309/ICS-309 page 1 of 1.txt and Message times.csv',
      'ICS-309/ICS-309 page 1 of 1.txt' in kb and 'Message times.csv' in kb, kb)
k309 = open(os.path.join(B, hh.COPY_TOP, 'ICS-309', 'ICS-309 page 1 of 1.txt'), encoding='utf-8').read().split('\n')
r1, r2 = k309[0].split('\t'), k309[1].split('\t')
check('a sent message has its sent time in the Time column', r1[0] == '2026-10-27 19:40Z' and '00041' in r1[3] and 'left 1905Z' in r1[3], r1)
check('one not sent yet has no time', r2[0] == '' and r2[3].startswith('00042 Welfare radiogram - Ann Lee'), r2)
times = open(os.path.join(B, hh.COPY_TOP, 'Message times.csv'), encoding='utf-8').read()
check('the times list has who sent it', 'W6ABC' in times and '2026-10-27 19:40Z' in times)

print('\n--- sticks approved before carry/keep work as before ---')
O = stick('OOOO-0000')
hh.write_json(os.path.join(O, hh.TAG), {'number': 9, 'approved': '2026-10-20T10:00:00Z', 'by': 'old'})
o = next(s for s in h.sticks() if s['uuid'] == 'OOOO-0000')
# 22 Nov 2026 (USB security check, finding B): a tag without this server's id is never approved by itself;
# an admin chooses what the stick is for (it keeps its number).
check('an old stick without this server\'s id is not used until an admin chooses', not o['approved'] and not o['foreign'], o)
check('nothing is written to it', 'OOOO-0000' not in [s['uuid'] for s in h.carry_sticks()]
      and 'OOOO-0000' not in [s['uuid'] for s in h.copy_sticks()])
hh.write_json(os.path.join(os.path.join(USB, 'EEEE-0000'), hh.TAG) if os.makedirs(os.path.join(USB, 'EEEE-0000'), exist_ok=True) is None else '', {})
check('an empty tag is never approved', not next(s for s in h.sticks() if s['uuid'] == 'EEEE-0000')['approved'])
check('giving an old stick a role keeps its number', h.approve('OOOO-0000', 'opuser', 'keep') == ''
      and hh.read_json(os.path.join(O, hh.TAG))['number'] == 9 and hh.read_json(os.path.join(O, hh.TAG))['label'] == 'KJ6TTN-BAK3')

print('\n--- the stick files on their own ---')
check('ranges', sf.ranges([41, 42, 43, 50, 52, 53]) == '41 to 43, 50, 52 to 53')
p = sf.pages([{'subject': str(i)} for i in range(61)])
check('61 rows make 3 pages of 30, 30, 1', [len(x) for x in p] == [30, 30, 1])
save = sf.ics309_save([{'time': 'x' * 40, 'from': 'F' * 20, 'to': 'T\tO', 'subject': 's' * 120}], {'task_name': 'n' * 80})
c = save.split('\n')[0].split('\t')
check('long values are cut to the form\'s sizes and tabs never break a row', len(c[0]) == 23 and len(c[1]) == 13 and c[2] == 'T O'
      and len(c[3]) == 90, c)
check('the header task name is cut to 50', len(save.split('\n')[30].split('\t')[1]) == 50)
html = sf.slip_html({'label': '<b>X</b>'}, [{'number': 1, 'kind': 'public', 'sender': '<script>'}], {'site': 'A&B'})
check('the slip escapes what it shows', '<script>' not in html and '&lt;script&gt;' in html and '&lt;b&gt;' in html)

print('\n--- 2026-10-28 review fixes: naming hold, the copy only with the safety copy, busy while copying ---')
W2 = tempfile.mkdtemp(prefix='sticks-test2-')
S2, U2, C2 = os.path.join(W2, 'state'), os.path.join(W2, 'usb'), os.path.join(W2, 'ctrl')
os.makedirs(U2)
clock = [1000.0]
h2 = hh.Helper(S2, U2, need_mount=False, ctrl_dir=C2, now=lambda: clock[0])
h2.NAMING_MAX = 120
hh.write_json(os.path.join(S2, 'info.json'), {'server_id': 'aaaa1111bbbb2222', 'short': 'KJ6TTN'})
os.makedirs(os.path.join(S2, 'copy', 'items'), exist_ok=True)
N = os.path.join(U2, 'NNNN-0001')
os.makedirs(N)
h2.approve('NNNN-0001', 'opuser', 'carry')
check('a stick just approved is being named', 'NNNN-0001' in h2.naming)
hh.write_json(os.path.join(S2, 'spool', 'p1.json'), {'id': 'p1', 'name': 'one', 'content': '{}', 'seq': 1, 'kind': 'public',
                                                     'number': 1, 'queued': '2026-10-28T01:00:00Z'})
h2.handoff_on = True
h2.once()
check('nothing is written to it while it is being named', not os.path.exists(os.path.join(N, hh.TOP)))
st2 = hh.read_json(os.path.join(S2, 'status.json'))
check('status says which stick is being named (for the card\'s "do not pull")', st2.get('naming') == ['NNNN-0001'], st2.get('naming'))
hh.write_json(os.path.join(C2, 'label-result.json'), {'results': [{'uuid': 'NNNN-0001', 'ok': True,
                                                                    'at': '2099-01-01T00:00:00Z'}]})
h2.once()
check('once the host answers, it is written', os.path.exists(os.path.join(N, hh.TOP)) and 'NNNN-0001' not in h2.naming)
tid = h2.trips.get('NNNN-0001')
os.remove(os.path.join(C2, 'label-result.json'))       # the host's earlier answer is gone before it is asked again
h2.ask_host_label('NNNN-0001', 'KJ6TTN-1')
os.rename(N, N + '.away')
clock[0] += 10
h2.once()
check('closed for its name: the trip carries on', h2.trips.get('NNNN-0001') == tid and 'NNNN-0001' in h2.sessions)
os.rename(N + '.away', N)
hh.write_json(os.path.join(C2, 'label-result.json'), {'results': [{'uuid': 'NNNN-0001', 'ok': True, 'at': '2099-01-02T00:00:00Z'}]})
clock[0] += 10
h2.once()
check('back again: same trip, no second folder', h2.trips.get('NNNN-0001') == tid and len(os.listdir(os.path.join(N, hh.TOP))) <= 3,
      os.listdir(os.path.join(N, hh.TOP)))
h2.handoff_on = False
check('sending by Pat: a stick going to the radio operator gets no copy without the safety copy',
      'NNNN-0001' not in [x['uuid'] for x in h2.copy_sticks()])
hh.write_json(os.path.join(S2, 'stick-options.json'), {'NNNN-0001': {'safety': True}})
check('with the safety copy on it does', 'NNNN-0001' in [x['uuid'] for x in h2.copy_sticks()])
for i in range(5):
    hh.write_json(os.path.join(S2, 'copy', 'items', 'n%06d.json' % i), {'content': 'x%d' % i})
hh.write_json(os.path.join(S2, 'copy', 'manifest.json'), {'on': True, 'handoff': True, 'items': [
    {'id': 'n%06d' % i, 'name': 'm%d' % i, 'day': '2026-10-28', 'digest': hashlib.sha1(('x%d' % i).encode()).hexdigest(),
     'place': 'active'} for i in range(5)]})
hh.COPY_CHUNK_SAVE = hh.COPY_CHUNK
hh.COPY_CHUNK = 2
h2.once()
busy = hh.read_json(os.path.join(S2, 'busy.json'), {})
light = hh.read_json(os.path.join(S2, 'light.json'), {})
check('writing the safety copy counts as writing: busy marker on, light not "OK to pull"', busy.get('uuid') == 'NNNN-0001'
      and light.get('mode') == 'solid', (busy, light))
for _ in range(4):
    h2.once()
check('once the copy is all written, the busy marker goes', not os.path.exists(os.path.join(S2, 'busy.json')))
hh.COPY_CHUNK = hh.COPY_CHUNK_SAVE
readme_copy = open(os.path.join(N, hh.COPY_TOP, 'README.txt'), encoding='utf-8').read()
check('its copy README says SAFETY COPY ONLY: do NOT send from this folder', 'SAFETY COPY ONLY: do NOT send' in readme_copy)

print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
