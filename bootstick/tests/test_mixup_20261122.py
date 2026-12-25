"""A boot stick last used in another laptop: one note on the screen and one log line, never a stop (22 Nov 2026).

    python3 bootstick/tests/test_mixup_20261122.py
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'files'))
import start_screen as s  # noqa: E402

fails = []


def check(name, ok, extra=''):
    print('  %-4s %s%s' % ('ok' if ok else 'FAIL', name, '' if ok else '  %r' % (extra,)))
    if not ok:
        fails.append(name)


mount = tempfile.mkdtemp()
os.makedirs(os.path.join(mount, s.REC_DIR))
json.dump({'laptop_id': 'other-1', 'laptop_name': 'K3DELL', 'site': 'Rancho Simi', 'saved_at': '2026-11-20T10:00:00Z'},
          open(os.path.join(mount, s.REC_DIR, 'other-1.json'), 'w'))
s.sticks = lambda: [{'uuid': 'B340-3565', 'mount': mount, 'tag': None, 'boot': True}]
lap = {'id': 'this-1', 'serial': 'C02VFA5HHV2M'}
line = s.mixup_line(lap)
check('a boot stick from another laptop: a calm note naming it', 'last used in laptop <b>K3DELL</b> at Rancho Simi' in line
      and "works in any laptop" in line, line)
json.dump({'laptop_id': 'this-1', 'laptop_name': '5HHV2M'}, open(os.path.join(mount, s.REC_DIR, 'this-1.json'), 'w'))
check('a boot stick that knows this laptop: no note', s.mixup_line(lap) == '')
s.sticks = lambda: [{'uuid': 'AAAA-0000', 'mount': tempfile.mkdtemp(), 'tag': None, 'boot': False}]
check('no boot stick records: no note', s.mixup_line(lap) == '')
print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
