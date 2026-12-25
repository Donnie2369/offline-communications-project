"""Folder mode: the form writes batch files locally and sends nothing anywhere.

This is the default and the first phase.  Filed messages end up as BPQ batch
files in the outbox folder, one folder per region, and stay there.  Checks the
files themselves; that no route out of the server exists in this mode; that
the clock builds the batches the message count never would; that a file taken
out of the folder leaves the console while a vanished folder does not count as
"collected"; and that concurrent filing -- gunicorn runs several processes with
several threads each -- never repeats a message number or puts a message in
two batches.

    python3 tests/test_rri_folder.py
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)

from flask import Flask

import rri_batch
from rri_store import BATCHED, PENDING, Store

fails = []
TEMP_ROOTS = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail and not cond else ''))
    if not cond:
        fails.append(label)


def make_app(pat_sender='', **env):
    """A minimal app around the blueprint, configured from a clean environment."""
    root = tempfile.mkdtemp(prefix='rri-folder-')
    TEMP_ROOTS.append(root)
    for key in [k for k in os.environ if k.startswith('RRI_')]:
        del os.environ[key]
    os.environ.update({
        'RRI_DATA_ROOT': root, 'RRI_STATION_CALL': 'KJ7ABC',
        'RRI_ORIGIN_PLACE': 'SEATTLE WA', 'RRI_BATCH_MAX': '3',
        'RRI_TICK_SECONDS': '0',
    })
    os.environ.update(env)
    app = Flask(__name__,
                template_folder=os.path.join(APP_ROOT, 'templates'),
                static_folder=os.path.join(APP_ROOT, 'static'))
    app.secret_key = 'test'
    app.config['PAT_DEFAULT_SENDER'] = pat_sender
    app.config['PAT_ORIGIN_PLACE'] = ''
    rri_batch.configure(app)
    app.register_blueprint(rri_batch.rri_batch_bp)
    import guide_view  # base.html links to the user guide (added 28 Oct 2026)
    app.register_blueprint(guide_view.guide_bp)
    for name in ('index', 'login', 'logout', 'list_files', 'list_submissions', 'manage_forms',
                 'manager'):
        app.add_url_rule(f'/{name}', name, lambda: 'stub')
    return app, root


def file_message(client, name, city='BOSTON', state='MA', zipc='02108'):
    return client.post('/rri/send', data=dict(
        name=name, city=city, state=state, zip=zipc, phone='617 555 0101',
        message_text='I am safe and well. Will contact you when able.',
        signature='LEE JONES'))


def outbox_files(outbox):
    found = []
    for dirpath, _dirs, names in os.walk(outbox):
        for name in names:
            found.append(os.path.relpath(os.path.join(dirpath, name), outbox).replace(os.sep, '/'))
    return sorted(found)


def backdate(store, minutes):
    """Make every pending message look as if it was filed `minutes` ago."""
    then = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).replace(microsecond=0)
    for record in store.list(PENDING):
        record['filed_utc'] = then.isoformat()
        store.put(record, PENDING)


def login(client):
    with client.session_transaction() as sess:
        sess['logged_in'] = True
        sess['username'] = 'tester'


# ---------------------------------------------------------------------------
print('\n--- defaults ---')
app, root = make_app(RRI_AGENT_TOKEN='a-token-that-must-not-matter')
client = app.test_client()
outbox = os.path.join(root, 'outbox')
store = Store(root)
check('folder is the default delivery mode', app.config['RRI_DELIVERY'] == 'folder',
      app.config['RRI_DELIVERY'])
check('outbox defaults to <data root>/outbox, created at startup',
      os.path.abspath(app.config['RRI_OUTBOX_DIR']) == os.path.abspath(outbox)
      and os.path.isdir(outbox), app.config['RRI_OUTBOX_DIR'])

# ---------------------------------------------------------------------------
print('\n--- a full batch lands in the outbox folder ---')
for i in range(3):
    file_message(client, f'PERSON {i}')
files = outbox_files(outbox)
check('one batch file written', len(files) == 1, files)
if files:
    rel = files[0]
    check('in its precedence folder, named callsign_time_count_id',
          re.match(r'^W/KJ7ABC_\d{8}-\d{4}Z_3msg_[0-9a-f]{6}\.txt$', rel) is not None, rel)
    with open(os.path.join(outbox, rel), 'rb') as f:
        raw = f.read()
    check('CRLF throughout', b'\r\n' in raw and re.search(rb'(?<!\r)\n', raw) is None)
    text = raw.decode('utf-8')
    check('three radiograms', text.count('/EX') == 3, text.count('/EX'))
    order = [text.index(f'PERSON {i}') for i in range(3)]
    check('in filing order', order == sorted(order), order)
    check('ST line routes to the addressee', text.startswith('ST 02108@NTSMA < KJ7ABC'), text[:30])
check('the outbox holds batch files and nothing else',
      all(f.endswith('.txt') and not os.path.basename(f).startswith('.') for f in files), files)
check('bookkeeping stays out of the outbox',
      not glob.glob(os.path.join(outbox, '**', '*.json'), recursive=True))

# ---------------------------------------------------------------------------
print('\n--- nothing leaves the server ---')
hdr = {'Authorization': 'Bearer a-token-that-must-not-matter'}
batch_id = store.list_outbox()[0]['batch_id']
for label, method, path in (('listing', 'get', '/rri/api/outbox'),
                            ('fetch', 'get', f'/rri/api/outbox/{batch_id}'),
                            ('ack', 'post', f'/rri/api/outbox/{batch_id}/ack')):
    resp = getattr(client, method)(path, headers=hdr)
    check(f'pickup API {label} absent, even with a valid token', resp.status_code == 404,
          resp.status_code)
check('the file is still there afterwards', len(outbox_files(outbox)) == 1, outbox_files(outbox))

# ---------------------------------------------------------------------------
print('\n--- no clock: a part-filled batch waits for an operator ---')
file_message(client, 'LONE PERSON', city='SEATTLE', state='WA', zipc='98101')
check('a lone message waits', len(store.list(PENDING)) == 1, len(store.list(PENDING)))
backdate(store, 31)
with app.app_context():
    result = rri_batch.tick()
check('the background pass does not build it, however long it has waited',
      result['batches_built'] == 0 and len(store.list(PENDING)) == 1, result)
login(client)
resp = client.get('/rri/console')
html = resp.get_data(as_text=True)
check('the console shows how long it has waited, in red after 30 minutes',
      'oldest waiting 31 min' in html and 'bg-danger' in html, re.findall(r'oldest waiting [^<]*', html))
resp = client.post('/rri/console/build', data={'group': 'W'})
check('Build makes the part-filled file',
      resp.status_code == 302 and not store.list(PENDING), resp.status_code)
check('into its precedence folder',
      any(re.match(r'^W/KJ7ABC_.*_1msg_', f) for f in outbox_files(outbox)),
      outbox_files(outbox))

# ---------------------------------------------------------------------------
print('\n--- the console in folder mode ---')
login(client)
resp = client.get('/rri/console')
html = resp.get_data(as_text=True)
check('renders', resp.status_code == 200, resp.status_code)
check('says where the files are', os.path.abspath(outbox) in html)
check('says nothing is sent anywhere', 'nothing is sent anywhere' in html)
check('no radio-station check-in banner: there is no station in this mode',
      'checked in' not in html)
check('no pickup-token warning either', 'RRI_AGENT_TOKEN' not in html)
check('no missing-folder alert while the folder is there', 'folder is missing' not in html)
check('lists both files', html.count('>Download<') == 2, html.count('>Download<'))

meta = store.list_outbox()[0]
resp = client.get(f"/rri/batch/{meta['batch_id']}.txt")
check('download carries the name the file has in the outbox',
      meta['filename'] in resp.headers.get('Content-Disposition', ''),
      resp.headers.get('Content-Disposition'))

# ---------------------------------------------------------------------------
print('\n--- a file taken out of the folder leaves the console ---')
taken = store.list_outbox()[0]
os.remove(os.path.join(outbox, taken['relpath']))
html = client.get('/rri/console').get_data(as_text=True)
check('no longer listed', taken['filename'] not in html and html.count('>Download<') == 1,
      html.count('>Download<'))
sent_meta = os.path.join(root, 'spool', 'sent', f"{taken['batch_id']}.json")
with open(sent_meta, encoding='utf-8') as f:
    note = json.load(f).get('sent_note')
check('recorded as having left the outbox', note == 'removed from the outbox folder', note)

# ---------------------------------------------------------------------------
print('\n--- a vanished outbox is a fault, not "everything was collected" ---')
remaining = store.list_outbox()[0]
moved_away = outbox + '.unmounted'
os.rename(outbox, moved_away)
html = client.get('/rri/console').get_data(as_text=True)
check('console says the folder is missing', 'folder is missing' in html)
check('and does not recreate it', not os.path.exists(outbox))
check('the batch it held is not written off',
      os.path.exists(os.path.join(root, 'spool', 'outbox', f"{remaining['batch_id']}.json")))

for i in range(3):
    resp = file_message(client, f'DURING OUTAGE {i}', city='DENVER', state='CO', zipc='80201')
check('the public form still accepts messages', resp.status_code == 200, resp.status_code)
login(client)
resp = client.post('/rri/console/build-all', follow_redirects=True)
check('"Build everything now" says the folder is missing instead of failing',
      resp.status_code == 200 and 'outbox folder is missing' in resp.get_data(as_text=True),
      resp.status_code)
check('which wait in the queue rather than being lost', len(store.list(PENDING)) == 3,
      len(store.list(PENDING)))

os.makedirs(outbox)          # an empty mount point, as after a failed mount
check('an empty stand-in folder does not write off the batches either',
      store.reconcile_outbox() == []
      and os.path.exists(os.path.join(root, 'spool', 'outbox', f"{remaining['batch_id']}.json")))
os.rmdir(outbox)
os.rename(moved_away, outbox)

with app.app_context():
    result = rri_batch.tick()
def _has(rel, text):
    with open(os.path.join(outbox, rel), encoding='utf-8') as f:
        return text in f.read()
check('once it is back, the next pass builds the full file that waited',
      result['batches_built'] == 1 and not store.list(PENDING)
      and any(f.startswith('W/') and _has(f, 'DURING OUTAGE 2') for f in outbox_files(outbox)), result)
check('and the batch from before the outage is still listed',
      any(m['batch_id'] == remaining['batch_id'] for m in store.list_outbox()))

# ---------------------------------------------------------------------------
print('\n--- a destination with no liaison region ---')
before = set(outbox_files(outbox))
file_message(client, 'YUKON PERSON', city='WHITEHORSE', state='YT', zipc='Y1A1C3')
client.post('/rri/console/build', data={'group': 'W'})
filed = [f for f in outbox_files(outbox) if f not in before]
check('it is batched with the rest of its precedence',
      len(filed) == 1 and filed[0].startswith('W/'), outbox_files(outbox))
if filed:
    with open(os.path.join(outbox, filed[0]), encoding='utf-8') as f:
        text = f.read()
    check('and addressed from the province code, six characters, no space',
          text.startswith('ST Y1A1C3@NTSYT < KJ7ABC'), text[:40])

# ---------------------------------------------------------------------------
print('\n--- thirty people pressing Send at the same moment ---')
app, root = make_app()
store = Store(root)
barrier = threading.Barrier(30)
statuses = []


def press_send(i):
    local = app.test_client()
    barrier.wait()
    statuses.append(file_message(local, f'CONCURRENT {i:02d}').status_code)


threads = [threading.Thread(target=press_send, args=(i,)) for i in range(30)]
for t in threads:
    t.start()
for t in threads:
    t.join()
check('every submission accepted', statuses.count(200) == 30, statuses)

with app.app_context():
    rri_batch.tick()          # anything a busy worker left for the next pass

records = store.list(PENDING) + store.list(BATCHED)
seqs = [r['seq'] for r in records]
check('thirty messages, thirty distinct numbers',
      len(records) == 30 and len(set(seqs)) == 30, sorted(seqs))
in_batches = []
for path in glob.glob(os.path.join(root, 'spool', 'outbox', '*.json')):
    with open(path, encoding='utf-8') as f:
        in_batches += [m['id'] for m in json.load(f)['messages']]
check('every message in exactly one batch',
      sorted(in_batches) == sorted(r['id'] for r in records), (len(in_batches), len(records)))
written = 0
for rel in outbox_files(os.path.join(root, 'outbox')):
    with open(os.path.join(root, 'outbox', rel), encoding='utf-8') as f:
        written += f.read().count('/EX')
check('and written out exactly once', written == 30, written)

# ---------------------------------------------------------------------------
print('\n--- separate processes, as gunicorn runs them ---')
seq_root = tempfile.mkdtemp(prefix='rri-procs-')
TEMP_ROOTS.append(seq_root)
seq_code = ('import sys; sys.path.insert(0, sys.argv[1]); from rri_store import Store; '
            's = Store(sys.argv[2]); print(" ".join(str(s.next_seq()) for _ in range(50)))')
procs = [subprocess.Popen([sys.executable, '-c', seq_code, APP_ROOT, seq_root],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
         for _ in range(4)]
numbers = []
for p in procs:
    out, err = p.communicate(timeout=120)
    numbers += [int(x) for x in out.split()]
check('four processes, two hundred numbers, none repeated',
      sorted(numbers) == list(range(1, 201)), (len(numbers), len(set(numbers))))

app, root = make_app(RRI_BATCH_MAX='100')
client = app.test_client()
for i in range(30):
    file_message(client, f'RACE {i:02d}')
store = Store(root)
# The passes below count a batch as full at 30, so all four find one due.
tick_code = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ.update(RRI_DATA_ROOT=sys.argv[2], RRI_STATION_CALL='KJ7ABC',
                  RRI_ORIGIN_PLACE='SEATTLE WA', RRI_BATCH_MAX='30',
                  RRI_TICK_SECONDS='0')
from flask import Flask
import rri_batch
app = Flask(__name__)
rri_batch.configure(app)
with app.app_context():
    print(rri_batch.tick()['batches_built'])
'''
procs = [subprocess.Popen([sys.executable, '-c', tick_code, APP_ROOT, root],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
         for _ in range(4)]
built = []
for p in procs:
    out, err = p.communicate(timeout=120)
    built.append(int(out.strip() or -1))
check('four background passes racing over one full queue build one batch between them',
      sorted(built) == [0, 0, 0, 1], built)
files = outbox_files(os.path.join(root, 'outbox'))
with open(os.path.join(root, 'outbox', files[0]), encoding='utf-8') as f:
    count = f.read().count('/EX')
check('holding all thirty messages, once each', len(files) == 1 and count == 30, (files, count))

# ---------------------------------------------------------------------------
print('\n--- the background pass runs on its own ---')
app, root = make_app(RRI_BATCH_MAX='100', RRI_TICK_SECONDS='1')
client = app.test_client()
file_message(client, 'NIGHT PERSON', city='SEATTLE', state='WA', zipc='98101')
store = Store(root)
backdate(store, 31)
time.sleep(3.5)
check('three passes later, a lone message is still waiting for an operator, not batched',
      len(store.list(PENDING)) == 1 and not outbox_files(os.path.join(root, 'outbox')),
      len(store.list(PENDING)))

# ---------------------------------------------------------------------------
print('\n--- a station with no place of origin does not originate ---')
app, root = make_app(RRI_ORIGIN_PLACE='')
resp = file_message(app.test_client(), 'NOWHERE PERSON')
check('intake refuses rather than emit a preamble with no place of origin',
      resp.status_code == 400 and b'not configured to originate' in resp.data, resp.status_code)

check('and nothing is queued or written', not Store(root).list(PENDING)
      and not outbox_files(os.path.join(root, 'outbox')))

# ---------------------------------------------------------------------------
print('\n--- the state dropdown ---')
import rri_routing as routing

app, root = make_app()
client = app.test_client()
html = client.get('/rri/send').get_data(as_text=True)
options = re.findall(r'<option value="([A-Z]{2})"\s+data-region="([^"]*)"\s+data-nts="([^"]*)"', html)
check('every state the router knows is offered, and only those',
      sorted(code for code, _, _ in options) == sorted(routing.KNOWN_STATES),
      (len(options), len(routing.KNOWN_STATES)))
check('each option carries the region the router would pick',
      all(region == (routing.STATE_TO_REGION.get(code) or '') for code, region, _ in options))
check('and the NTS address that will go in the ST line',
      all(nts == f'NTS{code}' for code, _, nts in options))
check('grouped United States / Canada', html.count('<optgroup') == 2, html.count('<optgroup'))
check('named for a member of the public, not a traffic handler',
      'Massachusetts (MA)' in html and 'Quebec (QC)' in html)
check('a province with no liaison region still carries an address',
      ('Yukon (YT)' in html) and ('YT', '', 'NTSYT') in options)

resp = client.post('/rri/send', data=dict(
    name='NO SUCH STATE', city='SOMEWHERE', state='XX', zip='12345',
    phone='617 555 0101', message_text='I am safe.', signature='LEE JONES'))
check('a code outside the list is still refused server-side',
      resp.status_code == 400 and b'not a state or province' in resp.data, resp.status_code)

resp = client.post('/rri/send', data=dict(
    name='', city='BOSTON', state='MA', zip='02108',
    phone='617 555 0101', message_text='I am safe.', signature='LEE JONES'))
html = resp.get_data(as_text=True)
check('the chosen state survives a validation error',
      re.search(r'value="MA"\s+data-region="[^"]*"\s+data-nts="[^"]*"\s*selected', html) is not None,
      resp.status_code)

# ---------------------------------------------------------------------------
print('\n--- quotes that compose passes through literally ---')
app, root = make_app(RRI_STATION_CALL='"KJ6TTN"', RRI_ORIGIN_PLACE="'SAN JOSE CA'")
check('stripped from RRI_* settings',
      app.config['RRI_STATION_CALL'] == 'KJ6TTN' and app.config['RRI_ORIGIN_PLACE'] == 'SAN JOSE CA',
      (app.config['RRI_STATION_CALL'], app.config['RRI_ORIGIN_PLACE']))
client = app.test_client()
for i in range(3):
    file_message(client, f'QUOTED {i}')
files = outbox_files(os.path.join(root, 'outbox'))
with open(os.path.join(root, 'outbox', files[0]), encoding='utf-8') as f:
    text = f.read()
check('and never reach a radiogram', '"' not in text and "'" not in text
      and text.startswith('ST 02108@NTSMA < KJ6TTN') and 'KJ6TTN 11 SAN JOSE CA' in text,
      text[:120])

app, root = make_app(pat_sender='"XXFFDD"', RRI_STATION_CALL='')
check('stripped from the PAT_DEFAULT_SENDER fallback too, as the server has it',
      app.config['RRI_STATION_CALL'] == 'XXFFDD', app.config['RRI_STATION_CALL'])

# ---------------------------------------------------------------------------
for path in TEMP_ROOTS:
    shutil.rmtree(path, ignore_errors=True)
    shutil.rmtree(path + '.unmounted', ignore_errors=True)


print('\n--- a station with no call sign files with NOCALL (2026-10-27) ---')
nc_app, _nc_root = make_app(RRI_STATION_CALL='')
with nc_app.app_context():
    check('no call sign: the station of origin is the NOCALL placeholder',
          rri_batch.station_call() == 'NOCALL' and not rri_batch.has_call_sign(), rri_batch.station_call())
nc_resp = file_message(nc_app.test_client(), 'NOCALL PERSON')
check('intake takes the message instead of refusing it', nc_resp.status_code in (200, 302), nc_resp.status_code)

print()
if fails:
    print(f'{len(fails)} FAILURE(S):')
    for f in fails:
        print(f'  - {f}')
else:
    print('all checks passed')
sys.exit(1 if fails else 0)
