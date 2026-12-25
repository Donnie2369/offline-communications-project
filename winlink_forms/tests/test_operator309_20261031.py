"""The radio operator's own ICS-309 read back from a carry stick (31 Oct 2026).

    python3 tests/test_operator309_20261031.py        (from winlink_forms/)
Uses a made-up copy of a real Winlink Express 1.8.6.0 CSV (tests/data/operator309-sample.csv).  When the owner's own
PDF is in OPERATOR309_PDF (not in the repository: it holds his mailbox), the PDF reader is checked on it too.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import shutil
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import operator309 as op  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

LA = ZoneInfo('America/Los_Angeles')
SAMPLE = os.path.join(HERE, 'data', 'operator309-sample.csv')
U = lambda s: datetime.strptime(s, '%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)   # noqa: E731

print('\n--- reading the CSV ---')
log = op.read_file(SAMPLE)
check('read as CSV, every line', log and log['format'] == 'CSV' and len(log['rows']) == 9, log and len(log['rows']))
check('several recipients split', log['rows'][-1]['to'] == ['RRIGW', 'hub@example.net'])
tab = open(SAMPLE).read().replace(',', '\t')
check('tab-separated too', op.parse_csv(tab) and len(op.parse_csv(tab)['rows']) == 9)
check('columns in another order / fewer columns', op.parse_csv('Subject,Time,To\nFW: X,10/11/26 18:38,KY2D\n')['rows'][0]['to'] == ['KY2D'])
check('our own handed-off.csv is not a log', op.parse_csv('Written (UTC),Message number,Form\n2026-10-11 18:00,5,x\n') is None)

print('\n--- dates ---')
oct11 = (U('2026-10-11 00:00'), U('2026-10-14 00:00'))
check('mm/dd/yy found from the trip dates', op.pick_order(['10/11/26 18:38', '10/12/26 21:29'], *oct11, LA)[0] == 'mdy')
check('dd/mm/yy found too', op.pick_order(['11/10/26 18:38', '12/10/26 21:29'], *oct11, LA)[0] == 'dmy')
check('yyyy-mm-dd', op.pick_order(['2026-10-11 18:38'], *oct11, LA)[0] in ('ymd',))
amb = op.pick_order(['03/04/26 10:00'], U('2026-01-01 00:00'), U('2026-12-31 00:00'), LA)
check('a date that reads two ways inside the trip: says so, no guess', amb[0] is None and 'two ways' in amb[1], amb)
check('local time made UTC (PDT +7 h)', op.to_utc('10/11/26 18:38', 'mdy', LA) == U('2026-10-12 01:38'))
check('a time marked UTC kept', op.to_utc('10/11/26 18:38Z', 'mdy', LA) == U('2026-10-11 18:38'))

print('\n--- matching ---')
items = [
    {'id': 'p1', 'number': 41, 'kind': 'public', 'seq': 41, 'at': '2026-10-11T23:00:00Z', 'trip': 'T1'},
    {'id': 'p2', 'number': 42, 'kind': 'public', 'seq': 42, 'at': '2026-10-11T23:00:00Z', 'trip': 'T1'},
    {'id': 'b1', 'number': None, 'kind': 'batch', 'source': 'N0CALL_20261012-0147Z_10msg_45d989.txt', 'at': '2026-10-11T23:00:00Z', 'trip': 'T1'},
    {'id': 'p3', 'number': 43, 'kind': 'public', 'seq': 43, 'at': '2026-10-11T23:00:00Z', 'trip': 'T1'},
    {'id': 'p4', 'number': 44, 'kind': 'public', 'seq': 44, 'at': '2026-10-11T23:00:00Z', 'trip': 'T1'},
    {'id': 'p5', 'number': 45, 'kind': 'public', 'seq': 45, 'at': '2026-10-11T23:00:00Z', 'trip': 'T1'},
    {'id': 'p6', 'number': 46, 'kind': 'public', 'seq': 46, 'at': '2026-10-11T23:00:00Z', 'trip': 'T1'},
]
subjects = {'p1': ['QTC 1 W OWLS HEAD ME FROM ANNA'], 'p2': ['QTC 1 W AUSTIN TX 78701'],
            'b1': ['RRI WELFARE BATCH N0CALL_20261012-0147Z_10msg_45d989'], 'p3': ['QTC 50 1 TEST W'],
            'p4': ['QTC 50 1 TEST W'], 'p5': ['QTC 1 W SALT LAKE CITY UT 84101'], 'p6': ['QTC 1 W SIMI VALLEY CA 93063']}
r = op.match(log, items, subjects, U('2026-10-11 12:00'), U('2026-10-14 00:00'), LA)
got = {m['id']: m for m in r['matched']}
check('FW: line matched (Austin)', 'p2' in got and got['p2']['call'] == 'N0CALL' and got['p2']['sent'] == '2026-10-12T01:38:00Z', got.get('p2'))
check('batch matched by its file name', 'b1' in got)
check('same subject twice: both matched, in order, "probably"', got.get('p3', {}).get('probably') and got.get('p4', {}).get('probably'))
check('sent without FW: (loaded from the stick and posted) matched', 'p5' in got and 'RRIGW' in got['p5']['to'])
check('a different subject is not matched (Owls Head FROM ANNA)', 'p1' not in got)
check('collected FROM our server is not "sent" (Simi Valley)', 'p6' not in got)
check('a line from May (outside the trip) is not used', all(m['sent'] >= '2026-10-11' for m in r['matched']))
check('unmatched listed', {m['id'] for m in r['unmatched']} == {'p1', 'p6'})

print('\n--- the Manager: stick back with the log on it ---')
login = lambda: None   # noqa: E731
with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
with app.app_context():
    import handoff_view
    import message_log
    d = handoff_view.folder()
    os.makedirs(os.path.join(d, 'trips'), exist_ok=True)
    json.dump({'id': 'T1', 'uuid': 'UU1', 'session': 's', 'label': 'KJ6TTN-1', 'started': '2026-10-11T22:00:00Z',
               'ended': '2026-10-11T23:30:00Z'}, open(os.path.join(d, 'trips', 'T1.json'), 'w'))
    for it in items:
        rec = dict(it, uuid='UU1', file='2026-10-11/%s.txt' % it['id'], stick=1)
        json.dump(rec, open(os.path.join(d, 'done', it['id'] + '.json'), 'w'))
    inc = op.folder('incoming')
    shutil.copy(SAMPLE, os.path.join(inc, 'abc123.csv'))
    json.dump({'name': '2026-10-11/my 309.csv', 'copy': 'abc123.csv', 'sha256': 'abc123' * 10, 'uuid': 'UU1',
               'label': 'KJ6TTN-1', 'found': '2026-10-13T16:00:00Z', 'subjects': subjects},
              open(os.path.join(inc, 'abc123.json'), 'w'))
    import updates_feed
    app.config['UPDATES_TIMEZONE'] = 'America/Los_Angeles'
html = client.get('/manager?tab=sent').get_data(as_text=True)
check("Trips card shows the operator's ICS-309", "Radio operator&#39;s ICS-309" in html or "Radio operator's ICS-309" in html)
check('... 5 of 7 sent by N0CALL', '5 of 7 messages shown as sent by radio' in html and 'N0CALL' in html)
check("... none of the operator's other mail shown", 'checkin@example.org' not in html and 'Your Winlink Checkin' not in html)
with app.app_context():
    lines = [e for e in message_log.read() if e.get('event') == 'usb_sent' and e.get('by') == 'ICS-309 read-back']
check('message log: sent by radio for 4 numbered messages + the batch', len(lines) == 5, len(lines))
client.get('/manager?tab=sent')
with app.app_context():
    again = [e for e in message_log.read() if e.get('event') == 'usb_sent' and e.get('by') == 'ICS-309 read-back']
check('read once only', len(again) == 5)
check('the operator file kept as it was', open(os.path.join(inc, 'abc123.csv')).read() == open(SAMPLE).read())

pdf = os.environ.get('OPERATOR309_PDF', '')
if pdf and os.path.exists(pdf):
    print('\n--- The owner\'s real PDF ---')
    p = op.read_file(pdf)
    check('PDF read: 60 lines, header', p and p['format'] == 'PDF' and len(p['rows']) == 60 and p['header'].get('STATION ID') == 'KJ6TTN',
          p and (len(p['rows']), p['header']))
    check('several recipients on one entry', p['rows'][1]['to'][-1] == 'EARTHQUAKE' and len(p['rows'][1]['to']) == 5)
    check('a wrapped subject joined back', p['rows'][5]['subject'] == 'BC SA EDS212-smith, 1413Z, my name is field', p['rows'][5])
    check('last line read', p['rows'][-1]['subject'] == 'FW: QTC 100 1 TEST W' and p['rows'][-1]['to'] == ['RRIGW', 'operator@example.org'])
    check('not a log: a random PDF-less file', op.read_file(os.path.join(HERE, 'test_public_intake.py')) is None)

print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
