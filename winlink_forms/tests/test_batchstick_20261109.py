"""Batch files on the Message Transfer USB stick (9 Nov 2026).

The owner, 9 Nov: on a station that sends by USB stick (the Raspberry Pi USB-stick-only kit, or any server
with "Send messages by: USB stick"), Batch mode used to put each message on the stick on its own; the batch
was never built.  Now:

  * in Batch mode the public message joins the batch queue as on a Pat station;
  * each batch file built goes on the stick unchanged, in the trip's "Batch files" folder, never to Pat;
  * the stick's README gives the To / Subject / body to attach it to one Winlink message (Steve's loader also works);
  * every message in the batch is logged "copied to USB stick", the batch leaves the batch outbox;
  * the hand-off slip, ICS-309 and Mark sent count every message in the batch;
  * the operator's own ICS-309 line for the batch (its QTC subject) marks every message in it sent;
  * Single mode is as before (one file per message).

    python3 tests/test_batchstick_20261109.py      (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('HANDOFF_NAMING_WAIT', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
os.environ.pop('KIT_KIND', None)
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import handoff_view   # noqa: E402
import operator309    # noqa: E402
import rri_batch      # noqa: E402
import usb_sticks     # noqa: E402

HELPER_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'usb_handoff')
sys.path.insert(0, HELPER_DIR)
import handoff_helper  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'

os.environ['KIT_KIND'] = 'usb'          # the Raspberry Pi USB-stick-only kit
os.environ['BATCHING_TEST'] = 'yes'
set_mode('batch')


def hf(*p):
    with app.app_context():
        return handoff_view.folder(*p)


def process():
    with app.app_context():
        handoff_view.process()


STICKS = tempfile.mkdtemp(prefix='sticks-')
helper = handoff_helper.Helper(hf(), STICKS, need_mount=False)
UUID = 'AAAA-1111'

print('\n--- Batch mode on a USB-stick-only kit: messages are queued for a batch, not put on the stick one by one ---')
for i, name in enumerate(('Ann Brown', 'Bob Green', 'Cy White')):
    r = file_message(name=name, signature='Sender %d' % i)
    check('message %d accepted' % (i + 1), r.status_code == 200, r.status_code)
rec = last_record()
check('the record says queued for a batch (not waiting for a USB stick)',
      (rec.get('delivery') or {}).get('status') in ('queued', 'held') or rec.get('status') == 'queued', rec.get('delivery'))
check('nothing logged handoff_queued', not log_lines('handoff_queued'))
check('three logged queued', len(log_lines('queued')) == 3, len(log_lines('queued')))
seqs = [e['seq'] for e in log_lines('queued')]
process()
check('nothing spooled for the stick before a batch is built', not os.listdir(hf('spool')), os.listdir(hf('spool')))

print('\n--- the operator builds the batch: it goes to the stick, not to Pat ---')
client.post('/rri/console/build-all')
check('one batch built', len(log_lines('batched')) == 1, log_lines('batched'))
with app.app_context():
    r = pat_pickup.run_pass()
check('not posted to Pat', not log_lines('batch_pat_posted') and r.get('posted', 0) == 0, r)
with app.app_context():
    check('Pat hand-off reported off while sending by stick', not pat_pickup.handoff_active())
    check('no "waiting for Pat" count', pat_pickup.unposted_batch_count() == 0)
process()
spooled = [json.load(open(hf('spool', n))) for n in os.listdir(hf('spool'))]
check('one batch file spooled', len(spooled) == 1 and spooled[0]['kind'] == 'batch', [s.get('kind') for s in spooled])
item = spooled[0]
check('it carries its message numbers', item['numbers'] == sorted(seqs), (item['numbers'], seqs))
check("subject is the loader's (QTC 3 1 <prec>)", item['subject'].startswith('QTC 3 1 '), item['subject'])
check('body names the file and the precedence', item['name'] in item['body'] and 'Precedence:' in item['body'], item['body'])
check('content has CRLF line ends and every radiogram ends /EX',
      '\r\n' in item['content'] and '\n' not in item['content'].replace('\r\n', '')
      and item['content'].count('/EX') == 3, item['content'][:200])
with app.app_context():
    check('the USB card counts it waiting', handoff_view.status()['waiting'] == 1, handoff_view.status()['waiting'])

print('\n--- the helper writes it to the stick ---')
os.makedirs(os.path.join(STICKS, UUID), exist_ok=True)
helper.approve(UUID, role='carry')
helper.once()
helper.once()
top = os.path.join(STICKS, UUID, handoff_helper.TOP)
trips = [d for d in os.listdir(top) if os.path.isdir(os.path.join(top, d))]
check('one trip folder', len(trips) == 1, os.listdir(top))
bdir = os.path.join(top, trips[0], handoff_helper.BATCH_DIR)
check('a "Batch files" folder in the trip', os.path.isdir(bdir), os.listdir(os.path.join(top, trips[0])))
files = os.listdir(bdir) if os.path.isdir(bdir) else []
check('the batch file is in it, named as built', files == [item['name']], files)
if files:
    with open(os.path.join(bdir, files[0]), 'rb') as f:
        check('written exactly as built', f.read() == item['content'].encode('utf-8'))
check('no single message files in the trip folder',
      not [n for n in os.listdir(os.path.join(top, trips[0])) if n.startswith('RRI Welfare')])
readme = open(os.path.join(top, 'README.txt'), encoding='utf-8').read()
check('README explains batch files', 'BATCH FILES' in readme and 'Do NOT open it in a form' in readme)
check('README gives that file\'s subject and body', item['subject'] in readme and item['name'] in readme)
check('README lists the message numbers', ('%05d' % min(seqs)) in readme, readme[-600:])
slip = open(os.path.join(top, trips[0], 'HAND-OFF SLIP.html'), encoding='utf-8').read()
check('slip counts 3 messages in 1 batch file', '3 messages' in slip and '1 RRI batch file' in slip, slip[slip.find('On this stick'):][:300])
p309 = open(os.path.join(top, trips[0], 'ICS-309 page 1 of 1.txt'), encoding='utf-8').read()
check('ICS-309 has one line for the batch, with its subject and numbers',
      p309.count('QTC 3 1') == 1 and ('%05d' % min(seqs)) in p309, p309.splitlines()[0])
csvlist = open(os.path.join(top, 'handed-off.csv'), encoding='utf-8').read()
check('handed-off.csv shows the numbers', ('%05d' % min(seqs)) in csvlist, csvlist)

print('\n--- the server accounts for it ---')
process()
copied = log_lines('usb_copied')
check('every message in the batch logged copied to the stick', sorted(e['seq'] for e in copied) == sorted(seqs),
      [e.get('seq') for e in copied])
check('each names the batch file', all(e.get('batch') == item['name'] for e in copied), copied[:1])
with app.app_context():
    check('the batch left the batch outbox', not rri_batch.outbox_batches())
process()
check('nothing spooled twice', len(os.listdir(hf('spool'))) == 1 and len(log_lines('usb_copied')) == 3)
helper.once()
check('not written to the stick a second time', os.listdir(bdir) == [item['name']], os.listdir(bdir))
import message_numbers  # noqa: E402
with app.app_context():
    rows = {r['seq']: r for r in message_numbers.check()['rows']}
check('message numbers check: all three accounted for (on the stick)',
      all(rows.get(s, {}).get('level') == 'gone' for s in seqs), [rows.get(s, {}).get('where') for s in seqs])

print('\n--- Manager: Mark sent counts each message in the batch ---')
with app.app_context():
    trip_rows = usb_sticks.trips()
check('one trip on Sent Messages', len(trip_rows) == 1, trip_rows)
tid = trip_rows[0]['id']
check('trip facts: 3 messages, 1 batch file', trip_rows[0]['facts']['count'] == 3 and trip_rows[0]['facts']['batches'] == 1,
      trip_rows[0]['facts'])
client.post('/manager/usb/trip/%s/sent' % tid, data={'call': 'KJ6TTN', 'name': 'Test Operator', 'sent': ''})
sent = log_lines('usb_sent')
check('usb_sent names every message number in the batch', sent and sorted(sent[-1].get('seqs') or []) == sorted(seqs), sent)
check('no usb_sent for a "file" (the batch is not a served-agency form)', not [e for e in sent if e.get('file')], sent)
client.post('/manager/usb/trip/%s/confirmed' % tid, data={'numbers': str(seqs[1])})
conf = log_lines('usb_confirmed')
check('confirming one typed number picks it out of the batch', conf and conf[-1].get('seqs') == [seqs[1]], conf)
page = client.get('/manager/usb/trip/%s/slip' % tid).get_data(as_text=True)
check("Manager's slip shows the batch numbers", ('%05d' % min(seqs)) in page and 'Batch file' in page)

print("\n--- the operator's ICS-309: one line for the batch marks all three sent ---")
done = [json.load(open(hf('done', n))) for n in os.listdir(hf('done'))]
log = {'rows': [{'time': '2026-11-09 18:30', 'from': 'KJ6TTN', 'to': ['RRIGW'], 'subject': item['subject']}],
       'format': 'csv', 'header': {}}
from datetime import datetime, timedelta, timezone  # noqa: E402
now = datetime(2026, 11, 9, 18, 0, tzinfo=timezone.utc)
for d in done:
    d['at'] = '2026-11-09T18:00:00Z'
res = operator309.match(log, done, {d['id']: [d['subject']] for d in done}, now - timedelta(hours=1),
                        now + timedelta(hours=2), timezone.utc, utc_file=True)
check('the batch line is matched', len(res['matched']) == 1 and res['matched'][0]['kind'] == 'batch', res)
check('... carrying every number', res['matched'] and sorted(res['matched'][0]['numbers']) == sorted(seqs), res['matched'])

print('\n--- Build with a stick in: never "OK to pull" until the new batch file is written (9 Nov field test) ---')
for name in ('Gil Moss', 'Hal Reed'):
    file_message(name=name)
with app.app_context():
    check('stick card: nothing waiting before Build', usb_sticks.writing_now() == 0, usb_sticks.writing_now())
before = set(os.listdir(hf('spool')))
client.post('/rri/console/build-all')
new = [n for n in os.listdir(hf('spool')) if n not in before]
check('Build puts the new batch file in line for the stick at once (not at the next pass)',
      len(new) == 1 and new[0].startswith('b-'), new)
with app.app_context():
    check('... and the card says writing, not OK to pull', usb_sticks.writing_now() == 1, usb_sticks.writing_now())
helper.once()
with app.app_context():
    check('written and read back: OK to pull again (before the next pass accounts for it)',
          usb_sticks.writing_now() == 0, usb_sticks.writing_now())
process()

print('\n--- downloaded by hand in the seconds before the stick was written: said loudly ---')
import disk_guard  # noqa: E402
for name in ('Eve Gold', 'Fay Rose'):
    file_message(name=name)
client.post('/rri/console/build-all')
process()                                   # spooled for the stick
with app.app_context():
    left = rri_batch.outbox_batches()
check('second batch waiting in the outbox', len(left) == 1, left)
r = client.get('/rri/batch/%s.txt?callsign=KJ6TTN' % left[0]['batch_id'])
check('downloaded by hand', r.status_code == 200 and '/EX' in r.get_data(as_text=True), r.status_code)
helper.once()                               # the helper had already picked it up: it is written too
process()
with app.app_context():
    notes = [f.get('detail', '') for f in disk_guard.failures(include_seen=True)]
check('a warning says it is on the stick AND was downloaded: send only once',
      any('Make sure it is sent only once' in n for n in notes), notes)

print('\n--- Single mode on the same kit: one file per message, as before ---')
set_mode('single')
r = file_message(name='Dee Black', signature='Solo Sender')
check('single message accepted', r.status_code == 200, r.status_code)
check('logged handoff_queued', len(log_lines('handoff_queued')) == 1)
process()
singles = [json.load(open(hf('spool', n))) for n in os.listdir(hf('spool'))]
check('spooled as a public message file', [s['kind'] for s in singles if s['kind'] != 'batch'] == ['public'],
      [s['kind'] for s in singles])

print('\n--- wording on a stick station (9 Nov field test) ---')
check("body is word for word the loader's: 'radiogram(s)'", '3 radiogram(s) attached in batch file:' in item['body'], item['body'])
sent_page = client.get('/manager?tab=sent').get_data(as_text=True)
import re as _re  # noqa: E402
check('trip line counts messages and batch files, not files as messages',
      _re.search(r'\d+ messages \([^)]*\) in \d+ batch files?', sent_page) is not None,
      _re.findall(r'KJ6TTN-1</strong>[^<]{0,120}', sent_page)[:1])
with app.app_context():
    words = handoff_view._waiting_words(3)
check('red line words: batch files named as files', words in ('3 messages', '3 batch files') or 'batch file' in words or 'message' in words, words)
with app.app_context():
    import unittest.mock as _mock  # noqa: E402
    with _mock.patch.object(handoff_view, '_batches_waiting', return_value=2):
        w = handoff_view._waiting_words(5)
check('"3 messages and 2 batch files"', w == '3 messages and 2 batch files', w)
wait_page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('Waiting to Send: no "Winlink outbox" column on a stick station', '>Winlink outbox<' not in wait_page)
cons = client.get('/rri/console').get_data(as_text=True)
check('Batch console says batch files go on the USB stick', 'goes on the next Message Transfer USB stick' in cons)

print('\n--- no forms library: offered to install, said once ---')
import app as _app_mod  # noqa: E402
empty = tempfile.mkdtemp(prefix='noforms-')
old_path = app.config['STANDARD_FORMS_PATH']
app.config['STANDARD_FORMS_PATH'] = empty
with app.app_context():
    CHECK_PATH = _app_mod._forms_check_path()
with open(CHECK_PATH, 'w') as f:
    json.dump({'latest': '1.1.22.0', 'checked_at': '2026-11-10T04:26:00Z'}, f)
with app.app_context():
    st = _app_mod.forms_update_status()
check('missing library: install offered (not "Up to date")', st['not_installed'] and st['update_available'], st)
gen = client.get('/manager?tab=general').get_data(as_text=True)
check('card: "none yet" and an Install button', 'none yet' in gen and 'Install 1.1.22.0' in gen and 'Up to date.' not in gen)
with app.app_context():
    try:
        handoff_view.radiogram_save_data({'seq': 1, 'record': {}})
        raised = None
    except handoff_view.FormsMissing:
        raised = 'FormsMissing'
check('no form: a plain FormsMissing, not a crash', raised == 'FormsMissing', raised)
import logging  # noqa: E402
class _Grab(logging.Handler):
    def __init__(self):
        super().__init__(); self.lines = []
    def emit(self, r):
        self.lines.append((r.levelname, r.getMessage(), bool(r.exc_info)))
grab = _Grab(); app.logger.addHandler(grab)
handoff_view._forms_missing_said['at'] = 0.0
set_mode('batch')
for i in range(4):
    file_message(name='Quiet %d' % i)
app.logger.removeHandler(grab)
dumps = [l for l in grab.lines if l[2]]
said = [l for l in grab.lines if 'No Winlink forms library' in l[1]]
check('filing 4 messages with no forms: no error dumps', not dumps, dumps[:1])
check('... and the plain warning said once', len(said) == 1, said)
app.config['STANDARD_FORMS_PATH'] = old_path
os.remove(CHECK_PATH)
client.post('/rri/console/build-all'); process(); helper.once(); process()

print('\n--- Manager wording ---')
set_mode('batch')
html = client.get('/manager?tab=public').get_data(as_text=True)
check('Public tab says batch files go on the stick, in a Batch files folder', '"Batch files"' in html and 'attaches it to one Winlink message' in html)
check('the old wording ("Single message and Batch both put each message on the stick") is gone',
      'both put each message on the stick' not in html)
set_mode('single')

os.environ.pop('KIT_KIND', None)
os.environ.pop('BATCHING_TEST', None)
print('\nFAILED: %d' % len(fails) if fails else '\nALL PASSED')
sys.exit(1 if fails else 0)
