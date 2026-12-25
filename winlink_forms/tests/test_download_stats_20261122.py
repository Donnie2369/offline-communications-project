"""Library download stats (22 Nov 2026): how long a book took and how fast it came, in the Manager's log line and
sent to the hub once each.

    python3 tests/test_download_stats_20261122.py        (from winlink_forms/)
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp()
os.environ.setdefault('DATA_DIR', TMP)

import library_helper  # noqa: E402
import library_manager  # noqa: E402
import hub_client  # noqa: E402

FAILS = []


def check(what, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        FAILS.append(what)


print('--- the numbers ---')
st = library_helper.download_stats({'started_at': '2026-11-21T00:00:00Z', 'active_seconds': 1000, 'got_bytes': 5000000,
                                    'tries': 2}, now=1763683200 + 3600 * 24 * 365)
check('average speed is bytes over downloading time', st['avg_bps'] == 5000, st)
check('tries are kept', st['tries'] == 2, st)
st = library_helper.download_stats({'active_seconds': 30})
check('no start time: the time taken is the downloading time', st['seconds'] == 30 and st['avg_bps'] == 0, st)

print('\n--- the Manager log line ---')
check('durations read plainly', library_manager.duration_text(59) == '59 s' and library_manager.duration_text(3700) == '1 h 1 min',
      (library_manager.duration_text(59), library_manager.duration_text(3700)))
line = library_manager.download_stats_text({'seconds': 114000, 'active_seconds': 101100, 'avg_bps': 1800000, 'tries': 4})
check('a finished book says how long, how fast and how many retries',
      'took' in line and '1.8 MB/s' in line and '4 retries' in line, line)
check('an old entry with no numbers adds nothing', library_manager.download_stats_text({}) == '',
      library_manager.download_stats_text({}))

print('\n--- sent to the hub once each ---')
status_path = os.path.join(TMP, 'lib-status.json')


class F:
    status = status_path


library_manager.files = lambda: F
saved = {}
hub_client.state = lambda: dict(saved)
hub_client._save = lambda s: (saved.clear(), saved.update(s))
hist = [{'at': '2026-11-20T10:00:00Z', 'filename': 'old.zim', 'folder': 'x', 'size': 1, 'ok': True},
        {'at': '2026-11-21T10:00:00Z', 'filename': 'bad.zim', 'folder': 'x', 'ok': False, 'seconds': 5},
        {'at': '2026-11-22T10:00:00Z', 'filename': 'wiki.zim', 'folder': 'wikipedia', 'size': 9, 'ok': True,
         'seconds': 100, 'active_seconds': 80, 'avg_bps': 3, 'tries': 1, 'started_at': '2026-11-22T09:58:20Z'}]
json.dump({'history': hist}, open(status_path, 'w'))
got = hub_client.downloads_report()
check('only finished books with numbers are sent', [d['file'] for d in got] == ['wiki.zim'], got)
check('with what the hub needs and nothing else',
      set(got[0]) == {'file', 'folder', 'size', 'seconds', 'active_seconds', 'avg_bps', 'tries', 'at', 'started_at'}, got)
hub_client._downloads_sent(got)
check('after it is sent, it is not sent again', hub_client.downloads_report() == [], hub_client.downloads_report())
hist.append(dict(hist[-1], at='2026-11-23T01:00:00Z', filename='gutenberg.zim'))
json.dump({'history': hist}, open(status_path, 'w'))
check('a newer one is sent', [d['file'] for d in hub_client.downloads_report()] == ['gutenberg.zim'])

print()
if FAILS:
    print('%d FAILED' % len(FAILS))
    sys.exit(1)
print('all ok')
