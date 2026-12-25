"""The helper finds the radio operator's ICS-309 on a carry stick, by its content (31 Oct 2026).

    python3 tests/test_operator309_20261031.py      (from usb_handoff/)
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import handoff_helper as hh  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('  %s' % (detail,) if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


T = tempfile.mkdtemp()
STATE, MOUNT = os.path.join(T, 'state'), os.path.join(T, 'stick')
for d in ('done', 'trips'):
    os.makedirs(os.path.join(STATE, d))
top = os.path.join(MOUNT, hh.TOP, '2026-10-31 07_00_00')
os.makedirs(top)
h = hh.Helper(STATE, os.path.join(T, 'usb'), need_mount=False)
stick = {'uuid': 'UU1', 'mount': MOUNT, 'label': 'KJ6TTN-1', 'number': 1, 'approved': True, 'backup': False, 'role': 'carry'}
open(os.path.join(top, '00041 welfare.txt'), 'w').write(json.dumps({'Subjectline': 'QTC 1 W AUSTIN TX FROM ANNA', 'Name': 'x'}))
json.dump({'id': 'p41', 'uuid': 'UU1', 'file': '2026-10-31 07_00_00/00041 welfare.txt', 'at': '2026-10-31T14:00:00Z',
           'trip': 'T1'}, open(os.path.join(STATE, 'done', 'p41.json'), 'w'))
open(os.path.join(MOUNT, hh.TOP, 'handed-off.csv'), 'w').write('Written (UTC),Message number,Subject\n')
open(os.path.join(top, 'ICS-309 page 1 of 1.txt'), 'w').write('Time\tFrom\tTo\tSubject\n')
open(os.path.join(top, 'notes.txt'), 'w').write('just a note from the operator, nothing else here at all')
check('nothing to find yet', h.find_operator_logs(stick) == 0)
csv_text = 'Message ID,Time,From,To,Subject\nAB12,10/31/26 07:40,W6ABC,KY2D,QTC 1 W AUSTIN TX FROM ANNA\n'
open(os.path.join(top, 'my log.csv'), 'w').write(csv_text)
check('the CSV is found (any name), our own files are not', h.find_operator_logs(stick) == 1)
inc = os.path.join(STATE, 'operator309', 'incoming')
metas = [n for n in os.listdir(inc) if n.endswith('.json')]
meta = json.load(open(os.path.join(inc, metas[0])))
check('copied as it was, with its fingerprint', open(os.path.join(inc, meta['copy'])).read() == csv_text and len(meta['sha256']) == 64)
check("each message's own subject noted", meta['subjects'] == {'p41': ['QTC 1 W AUSTIN TX FROM ANNA']}, meta['subjects'])
check('the file on the stick is left there', os.path.exists(os.path.join(top, 'my log.csv')))
check('not copied twice', h.find_operator_logs(stick) == 0)
h.op_seen.clear()
check('... even after a restart', h.find_operator_logs(stick) == 0)
open(os.path.join(top, 'x.pdf'), 'wb').write(b'%PDF-1.4 something longer than twenty bytes')
check('a PDF is found too', h.find_operator_logs(stick) == 1)
readme = hh.readme(stick, [], {})
check('README asks for Generate Form 309 (no typing)', 'Generate Form 309' in readme and 'Generate CSV File' in readme and 'SAVE YOUR ICS-309' in readme)
print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
