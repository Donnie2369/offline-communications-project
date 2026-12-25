"""Check the time page: the date and time can be typed any usual way (22 Nov 2026, first Mac test: "1956" was refused).

    python3 bootstick/tests/test_clock_entry_20261122.py
"""
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'files'))
import start_screen as s  # noqa: E402

fails = []
want = datetime(2026, 11, 22, 19, 56)
for t in ('1956', '19:56', '19.56', '7:56 PM', '7:56pm', '7:56 p.m.', '7:56 P.M.', '756 pm', ' 7:56  PM '):
    got = s.parse_time('11/22/2026', t)
    print('  %-4s %-14r -> %s' % ('ok' if got == want else 'FAIL', t, got))
    if got != want:
        fails.append(t)
for d in ('11/22/26', '11-22-2026', '11.22.2026', ' 11/22/2026 '):
    got = s.parse_time(d, '19:56')
    print('  %-4s date %-14r -> %s' % ('ok' if got == want else 'FAIL', d, got))
    if got != want:
        fails.append(d)
for t, w in (('12:05 am', datetime(2026, 11, 22, 0, 5)), ('12 pm', datetime(2026, 11, 22, 12, 0)),
             ('7pm', datetime(2026, 11, 22, 19, 0)), ('0705', datetime(2026, 11, 22, 7, 5))):
    got = s.parse_time('11/22/2026', t)
    print('  %-4s %-14r -> %s' % ('ok' if got == w else 'FAIL', t, got))
    if got != w:
        fails.append(t)
for d, t in (('11/22/2026', '7'), ('11/22/2026', '1956pm'), ('11/22/2026', '25:00'), ('13/22/2026', '7:00 PM'),
             ('11/22/2026', '7:60 pm'), ('11/22/2026', ''), ('', '7:00 PM'), ('22/11', '19:56')):
    got = s.parse_time(d, t)
    print('  %-4s refused %r %r' % ('ok' if got is None else 'FAIL', d, t))
    if got is not None:
        fails.append((d, t))
print('\nALL PASSED' if not fails else '\nFAILED: %r' % fails)
sys.exit(1 if fails else 0)
