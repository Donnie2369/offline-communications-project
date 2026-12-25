"""Boot-stick laptops riding on sticks (12 Nov 2026): the helper keeps each laptop's record (no password hash)
when a stick carrying one is plugged in, and the forms program turns them into a short hub check-in summary.

    python3 tests/test_laptops_20261112.py        (from usb_handoff/)
"""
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


W = tempfile.mkdtemp(prefix='laptops-test-')
STATE, USB = os.path.join(W, 'state'), os.path.join(W, 'usb')
os.makedirs(USB)
h = hh.Helper(STATE, USB, need_mount=False, ctrl_dir=os.path.join(W, 'ctrl'))
mount = os.path.join(USB, 'AAAA-1111')
recs = os.path.join(mount, 'KJ6TTN-boot-stick', 'laptops')
os.makedirs(recs)
lid = '0123456789abcdef'
rec = {'laptop_id': lid, 'laptop_name': 'RSP1', 'laptop_model': 'TOSHIBA Satellite C655D', 'site': 'simi park',
       'location': 'Rancho Simi Park', 'admin_hash': 'pbkdf2:sha256:600000$salt$secret', 'tz': 'America/Los_Angeles',
       'next_number': 3, 'bootstick_version': '2026.11.11.1-test', 'saved_at': '2026-11-12T04:40:00Z'}
json.dump(rec, open(os.path.join(recs, lid + '.json'), 'w'))
json.dump({'laptop_id': 'zzz'}, open(os.path.join(recs, 'not-a-record.json'), 'w'))
stick = {'uuid': 'AAAA-1111', 'mount': mount}

print('\n--- the helper keeps the record ---')
check('one record kept', h.collect_laptops(stick) == 1)
kept = json.load(open(os.path.join(STATE, 'laptops', lid + '.json')))
check('the password hash is left out', 'admin_hash' not in kept and 'tz' not in kept, kept)
check('name, model, version and number are kept',
      kept.get('laptop_name') == 'RSP1' and kept.get('bootstick_version') == '2026.11.11.1-test' and kept.get('next_number') == 3)
check('the same record again is not rewritten', h.collect_laptops(stick) == 0)
rec.update(next_number=9, saved_at='2026-11-13T01:00:00Z')
json.dump(rec, open(os.path.join(recs, lid + '.json'), 'w'))
check('a newer record replaces it', h.collect_laptops(stick) == 1)
check('nothing on the stick was changed', sorted(os.listdir(recs)) == sorted([lid + '.json', 'not-a-record.json']))
check('a stick with no laptop records is fine', h.collect_laptops({'uuid': 'B', 'mount': W}) == 0)

print('\n--- the hub check-in summary ---')
try:
    import handoff_view
    import hub_client
    handoff_view.folder = lambda *p: os.path.join(STATE, *p)
    import datetime as dt
    fresh = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    k = json.load(open(os.path.join(STATE, 'laptops', lid + '.json')))
    k['saved_at'] = fresh
    json.dump(k, open(os.path.join(STATE, 'laptops', lid + '.json'), 'w'))
    s = hub_client.bootstick_laptops()
    check('one laptop counted', s.get('bootstick_laptops') == 1, s)
    line = s.get('bootstick_1', '')
    check('the line has name, model, version, site, last number and date',
          all(x in line for x in ('RSP1', 'Satellite C655D', 'v2026.11.11.1-test', 'simi park', 'last msg 00008', fresh[:10])), line)
    check('no password hash in the summary', 'pbkdf2' not in json.dumps(s))
    k['saved_at'] = '2025-01-01T00:00:00Z'
    json.dump(k, open(os.path.join(STATE, 'laptops', lid + '.json'), 'w'))
    check('a laptop not seen for 60 days is left out', hub_client.bootstick_laptops() == {})
except ImportError as e:
    print('  (forms program not importable here: %s; summary checks skipped)' % e)

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED: %s' % (len(fails), fails)))
sys.exit(1 if fails else 0)
