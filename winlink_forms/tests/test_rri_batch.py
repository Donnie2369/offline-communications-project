"""End-to-end exercise of the batched welfare pipeline.

Runs the whole path -- intake, routing, batching, the pickup API and the
operator console -- against a temporary queue, with a minimal Flask app instead
of the full one so it needs no configuration and touches no real data.

    python3 tests/test_rri_batch.py

Exit status is 0 if everything passed.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import shutil
import sys
import tempfile

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)

from flask import Flask
import rri_batch
import rri_routing as routing
import rri_radiogram as rg
from rri_store import Store, PENDING, REVIEW, BATCHED

ROOT = tempfile.mkdtemp(prefix='rri-test-')
TOKEN = 'test-token-12345'

os.environ['RRI_DATA_ROOT'] = ROOT
os.environ['RRI_STATION_CALL'] = 'KJ7ABC'
os.environ['RRI_ORIGIN_PLACE'] = 'SEATTLE WA'
os.environ['RRI_AGENT_TOKEN'] = TOKEN
os.environ['RRI_BATCH_MAX'] = '3'
os.environ['RRI_BATCH_MAX_AGE_MIN'] = '30'
os.environ['RRI_DELIVERY'] = 'batch'
os.environ['RRI_TICK_SECONDS'] = '0'

app = Flask(__name__,
            template_folder=os.path.join(APP_ROOT, 'templates'),
            static_folder=os.path.join(APP_ROOT, 'static'))
app.secret_key = 'test'
app.config['PAT_DEFAULT_SENDER'] = ''
app.config['PAT_ORIGIN_PLACE'] = ''
rri_batch.configure(app)
app.register_blueprint(rri_batch_bp := rri_batch.rri_batch_bp)
import guide_view  # base.html links to the user guide (added 28 Oct 2026)
app.register_blueprint(guide_view.guide_bp)

# base.html calls url_for('index'), url_for('login') etc.
@app.route('/')
def index(): return 'index'
@app.route('/login')
def login(): return 'login'
@app.route('/logout')
def logout(): return 'logout'
@app.route('/files')
def list_files(): return 'files'
@app.route('/submissions')
def list_submissions(): return 'subs'
@app.route('/admin/manage_forms')
def manage_forms(): return 'manage'
@app.route('/manager')
def manager(): return 'manager'

client = app.test_client()
fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail and not cond else ''))
    if not cond:
        fails.append(label)


print('\n--- routing ---')
r = routing.resolve('98101', 'WA')
check('US zip routes', r['routable'] and r['nts'] == 'NTSWA' and r['region'] == 'RRI-Region7', r)

r = routing.resolve('98101-1234', 'wa')
check('ZIP+4 trimmed to 5', r['zip'] == '98101', r)

r = routing.resolve('S4P3Y2', 'SK')
check('Canadian postcode survives (old form turned this into "432")',
      r['routable'] and r['zip'] == 'S4P3Y2' and r['nts'] == 'NTSSK', r)

r = routing.resolve('K1A 0A9', 'PQ')
check('PQ folded to QC, space stripped', r['zip'] == 'K1A0A9' and r['state'] == 'QC', r)

r = routing.resolve('', 'ME')
check('missing zip falls back to state capital', r['routable'] and r['zip'] == '04330' and r['zip_assumed'], r)

entry = rg.build_radiogram({
    'route': r, 'addressee': {'name': 'Ann Brown', 'address': '12 Elm St', 'city': 'Bangor', 'phone': '207 555 0100'},
    'origin': {'callsign': 'KJ6TTN', 'place': 'VENTURA CA'}, 'precedence': 'W', 'seq': 1, 'check': 4,
    'filed_utc': '2026-10-12T01:47:00+00:00', 'formatted_text': 'I AM SAFE NOW', 'signature': 'Sam Brown'})
check('with no ZIP given, the borrowed capital ZIP routes the message on the ST line',
      entry.splitlines()[0] == 'ST 04330@NTSME < KJ6TTN', entry.splitlines()[0])
check('but is not printed in the address as if it were theirs',
      'BANGOR ME' in entry.splitlines() and '04330' not in entry.split('\n', 1)[1], entry)
entry = rg.build_radiogram({
    'route': routing.resolve('04401', 'ME'), 'addressee': {'name': 'Ann Brown', 'city': 'Bangor', 'phone': '207 555 0100'},
    'origin': {'callsign': 'KJ6TTN', 'place': 'VENTURA CA'}, 'precedence': 'W', 'seq': 1, 'check': 4,
    'filed_utc': '2026-10-12T01:47:00+00:00', 'formatted_text': 'I AM SAFE NOW', 'signature': 'Sam Brown'})
check('a ZIP the person gave is still printed in the address', 'BANGOR ME 04401' in entry.splitlines(), entry)

def line2(prec):
    e = rg.build_radiogram({
        'route': routing.resolve('04401', 'ME'), 'addressee': {'name': 'Ann Brown', 'city': 'Bangor', 'phone': '207 555 0100'},
        'origin': {'callsign': 'KJ6TTN', 'place': 'VENTURA CA'}, 'precedence': prec, 'seq': 7, 'check': 4,
        'filed_utc': '2026-10-12T01:47:00+00:00', 'formatted_text': 'I AM SAFE NOW', 'signature': 'Sam Brown'})
    return e.splitlines()[1], e.splitlines()[2]

# What Steve's batch loader reads from line 2 of the file.
check('line 2, Welfare: W first', line2('W')[0] == 'W BANGOR 207 555', line2('W'))
check('line 2, TEST W written "TEST W"', line2('TEST W')[0] == 'TEST W BANGOR 207 555', line2('TEST W'))
check('line 2, TEST P', line2('TEST P')[0] == 'TEST P BANGOR 207 555', line2('TEST P'))
check('line 2, EMERGENCY spelled out', line2('EMERGENCY')[0] == 'EMERGENCY BANGOR 207 555', line2('EMERGENCY'))
check('line 2, Routine has no precedence word: the city comes first',
      line2('R')[0] == 'BANGOR 207 555', line2('R'))
check('but the preamble still says R', line2('R')[1].startswith('7 R KJ6TTN 4 '), line2('R'))
check('and TEST W in the preamble', line2('TEST W')[1].startswith('7 TEST W KJ6TTN 4 '), line2('TEST W'))

def rec(name, state, zipc, filed, seq):
    return {'route': routing.resolve(zipc, state), 'seq': seq, 'filed_utc': filed, 'name': name}
mixed = [rec('wa', 'WA', '98101', '2026-10-12T01:00:00+00:00', 1),
         rec('me', 'ME', '04101', '2026-10-12T01:05:00+00:00', 2),
         rec('ca', 'CA', '93001', '2026-10-12T01:02:00+00:00', 3),
         rec('ma', 'MA', '02108', '2026-10-12T01:09:00+00:00', 4),
         rec('me2', 'ME', '04101', '2026-10-12T01:01:00+00:00', 5)]
order = [r['name'] for r in rg.batch_order(mixed)]
check('batch order: region (numbered, 1 before 6 before 7), then state, then filing time',
      order == ['ma', 'me2', 'me', 'ca', 'wa'], order)

r = routing.resolve('', 'YT')
check('a province with no liaison region still routes on its province code',
      r['routable'] and r['nts'] == 'NTSYT' and r['region'] is None, r)

r = routing.resolve('12345', 'XX')
check('bogus state -> review', not r['routable'], r)

print('\n--- radiogram formatting ---')
t = rg.format_message_text('We are safe. Call me at 146.750 or bob_x@mail.com!')
check('period->X, decimal->R, @->ATSIGN, _ ->UNDERSCORE',
      'X' in t.split() and '146R750' in t and 'ATSIGN' in t and 'UNDERSCORE' in t, t)
check('message is uppercase', t == t.upper(), t)
check('no trailing X: X separates sentences, it does not end the message',
      not t.endswith(' X'), t)
t2 = rg.format_message_text('I am safe and well. Will contact you when able.')
check('internal period becomes X', t2 == 'I AM SAFE AND WELL X WILL CONTACT YOU WHEN ABLE', t2)

check('10-digit phone formats', rg.format_phone('(206) 555-1234') == '206 555 1234')
check('leading 1 dropped', rg.format_phone('12065551234') == '206 555 1234')
check('short phone rejected', rg.format_phone('20655') == '')
check('check counts groups', rg.count_check('ONE TWO THREE') == 3)
check('5 groups per line', rg.wrap_groups('A B C D E F G') == 'A B C D E\nF G')

print('\n--- intake ---')
resp = client.get('/rri/send')
check('intake form renders', resp.status_code == 200 and b'welfare message' in resp.data.lower(),
      resp.status_code)

def file_message(name, city, state, zipc, text='I am safe and well.', phone='206 555 1234', **kw):
    data = dict(name=name, city=city, state=state, zip=zipc, phone=phone,
                message_text=text, signature='JANE DOE', **kw)
    return client.post('/rri/send', data=data)

resp = file_message('JOHN DOE', 'SEATTLE', 'WA', '98101')
check('valid message accepted', resp.status_code == 200 and b'in the queue' in resp.data, resp.status_code)

resp = client.post('/rri/send', data=dict(name='A', city='B', state='WA', zip='98101',
                                          message_text='hi', signature='C'))
check('no contact method rejected', resp.status_code == 400 and b'at least one of' in resp.data,
      resp.status_code)

resp = file_message('X', 'SEATTLE', 'WA', '98101', text=' '.join(['WORD'] * 40))
check('over-long message rejected', resp.status_code == 400 and b'the limit is 25' in resp.data,
      resp.status_code)

resp = file_message('BAD PHONE', 'SEATTLE', 'WA', '98101', phone='2065')
check('bad phone rejected', resp.status_code == 400 and b'10 digits' in resp.data, resp.status_code)

resp = file_message('YUKON PERSON', 'WHITEHORSE', 'YT', 'Y1A1C3')
check('a province with no liaison region is accepted, not held',
      resp.status_code == 200 and b'in the queue' in resp.data, resp.status_code)

store = Store(ROOT)
yukon = [r for r in store.list(PENDING) if r['addressee']['name'] == 'YUKON PERSON'][0]
check('addressed from its province code, with no region to name a folder',
      yukon['route']['nts'] == 'NTSYT' and yukon['route']['region'] is None, yukon['route'])

# Nothing the form accepts is unroutable now, so the review queue is stocked by
# hand: it is the safety net for a destination the router cannot place, not a
# step that ordinary traffic passes through.
yukon['route'] = routing.resolve('', 'XX')
store.move(yukon, REVIEW)
check('review queue holds a message that cannot be placed',
      len(store.list(REVIEW)) == 1, store.list(REVIEW))

print('\n--- autobatching (RRI_BATCH_MAX=3) ---')
file_message('B TWO', 'TACOMA', 'WA', '98402')
check('2 pending, nothing built yet', len(store.list(PENDING)) == 2 and len(store.list_outbox()) == 0,
      (len(store.list(PENDING)), len(store.list_outbox())))

file_message('C THREE', 'OLYMPIA', 'WA', '98501')
outbox = store.list_outbox()
check('3rd message triggers a batch', len(outbox) == 1 and outbox[0]['count'] == 3, outbox)
check('pending drained', len(store.list(PENDING)) == 0, store.list(PENDING))
check('records marked batched', len(store.list(BATCHED)) == 3, len(store.list(BATCHED)))
check('grouped by precedence', outbox[0]['group'] == 'W' and outbox[0]['precedence'] == 'W',
      outbox[0]['group'])
check('the file lists its regions', outbox[0]['regions'] == ['RRI-Region7 (3)'], outbox[0]['regions'])

print('\n--- batch file format ---')
content = store.read_batch(outbox[0]['batch_id'])
print('\n' + '\n'.join('    | ' + l for l in content.replace('\r\n', '\n').split('\n')[:14]))
check('every LF is preceded by CR', '\r\n' in content and not re.search(r'(?<!\r)\n', content))
check('ST routing line', content.startswith('ST 98101@NTSWA < KJ7ABC'), content[:40])
check('three /EX terminators', content.count('/EX') == 3, content.count('/EX'))
check('BT delimiters', content.count('BT') == 6, content.count('BT'))
check('NO PHONE absent (all had phones)', 'NO PHONE' not in content)

# The check on the preamble must equal the groups actually sent: that is what a
# receiving station uses to tell whether a group was lost in relay.
for block in content.replace('\r\n', '\n').strip().split('\n\n'):
    lines = block.split('\n')
    stated = int(lines[2].split()[3])
    bt = [i for i, l in enumerate(lines) if l == 'BT']
    actual = len(' '.join(lines[bt[0] + 1:bt[1]]).split())
    check(f'check {stated} matches the {actual} groups sent', stated == actual, block)

print('\n--- another region, same precedence: the next full file ---')
for i in range(3):
    file_message(f'MAINE {i}', 'PORTLAND', 'ME', '04101')
outbox = store.list_outbox()
groups = sorted(b['group'] for b in outbox)
check('two batches, both W', groups == ['W', 'W'], groups)
check('the second is Region 1', sorted(b['regions'][0] for b in outbox) == ['RRI-Region1 (3)', 'RRI-Region7 (3)'],
      [b['regions'] for b in outbox])

print('\n--- pickup API ---')
resp = client.get('/rri/api/outbox')
check('no token -> 401', resp.status_code == 401, resp.status_code)

hdr = {'Authorization': f'Bearer {TOKEN}'}
resp = client.get('/rri/api/outbox', headers=hdr)
check('token -> 200', resp.status_code == 200, resp.status_code)
body = resp.get_json()
check('lists both batches', body['pending_batches'] == 2, body['pending_batches'])

bid = body['batches'][0]['batch_id']
resp = client.get(f'/rri/api/outbox/{bid}', headers=hdr)
check('batch downloadable', resp.status_code == 200 and b'/EX' in resp.data, resp.status_code)

resp = client.get(f'/rri/api/outbox/{bid}', headers=hdr)
check('fetch is idempotent (does not consume)', resp.status_code == 200, resp.status_code)

resp = client.post(f'/rri/api/outbox/{bid}/ack', headers=hdr, json={'note': 'fed to bpq'})
check('ack accepted', resp.status_code == 200, resp.status_code)
check('acked batch leaves outbox', len(store.list_outbox()) == 1, len(store.list_outbox()))

resp = client.post(f'/rri/api/outbox/{bid}/ack', headers=hdr, json={})
check('double ack -> 404, not a crash', resp.status_code == 404, resp.status_code)

resp = client.get('/rri/api/outbox/wx-nonexistent-000000', headers=hdr)
check('unknown batch -> 404', resp.status_code == 404, resp.status_code)

print('\n--- the radio station is the end that calls in ---')
# It may appear on a different address every time, so nothing may key off one.
check('server never records the station address',
      'ip' not in json.dumps(store.last_checkin() or {}).lower(), store.last_checkin())

fresh = Store(tempfile.mkdtemp(prefix='rri-checkin-'))
check('never seen, nothing waiting -> not stale',
      fresh.last_checkin() is None and len(fresh.list_outbox()) == 0)

last = store.last_checkin()
check('poll and ack were both recorded', last and last['collected'] == 1, last)
check('check-in has a timestamp', last and last['at'].endswith('+00:00'), last)

# A poll from a completely different client -- as after the laptop's IP changed
# -- is the same check-in as far as the server is concerned.
before = store.last_checkin()['at']
import time as _time; _time.sleep(1.1)
client.get('/rri/api/outbox', headers=hdr)
check('a later poll updates the check-in',
      store.last_checkin()['at'] > before, (before, store.last_checkin()['at']))

print('\n--- console ---')
resp = client.get('/rri/console')
check('console needs login', resp.status_code == 302, resp.status_code)

with client.session_transaction() as sess:
    sess['logged_in'] = True
    sess['username'] = 'tester'
    sess['role'] = 'admin'

resp = client.get('/rri/console')
check('console renders for operator', resp.status_code == 200 and b'Welfare traffic' in resp.data,
      resp.status_code)
check('console shows the review item', b'Yukon' in resp.data or b'YUKON' in resp.data, '')
check('console reports the last check-in', b'last checked in' in resp.data, '')

review_id = store.list(REVIEW)[0]['id']
resp = client.post(f'/rri/console/route/{review_id}', data={'state': 'BC', 'zip': 'V8V1X4'},
                   follow_redirects=True)
check('operator can re-route a review item', resp.status_code == 200 and len(store.list(REVIEW)) == 0,
      len(store.list(REVIEW)))
check('re-routed item is pending', len(store.list(PENDING)) == 1, len(store.list(PENDING)))

resp = client.post('/rri/console/build-all', follow_redirects=True)
check('build-all builds the leftovers', len(store.list_outbox()) == 2, len(store.list_outbox()))

resp = client.get(f'/rri/batch/{store.list_outbox()[0]["batch_id"]}.txt')
check('operator can download a batch', resp.status_code == 200 and b'ST ' in resp.data, resp.status_code)

print('\n--- sequence numbers ---')
seqs = [r['seq'] for r in store.list(BATCHED) + store.list(PENDING)]
check('no duplicate message numbers', len(seqs) == len(set(seqs)), sorted(seqs))

print('\n--- unsafe ids rejected ---')
resp = client.get('/rri/api/outbox/..%2F..%2Fetc%2Fpasswd', headers=hdr)
check('path traversal in batch id refused', resp.status_code in (400, 404), resp.status_code)

print()
if fails:
    print(f'{len(fails)} FAILURE(S):')
    for f in fails:
        print(f'  - {f}')
else:
    print('all checks passed')
shutil.rmtree(ROOT, ignore_errors=True)
sys.exit(1 if fails else 0)
