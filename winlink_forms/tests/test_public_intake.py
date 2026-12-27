"""The one public form, in each of its three modes, and the manager switch.

Runs the real app against a temporary data folder and a stand-in for Pat, so
it needs no configuration, no radio and no network, and touches no real data.

    python3 tests/test_public_intake.py

Exit status is 0 if everything passed.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import shutil
import os
import re
import urllib.parse
import sys
os.environ.setdefault("BATCHING_TEST", "yes")   # 31 Oct 2026: these tests use Batch (test-only, opt-in on real servers)
# 7 Nov 2026: never report to the real hub from a test (the hub tests set their own stand-in hub).
os.environ.setdefault("HUB_URLS", "http://127.0.0.1:9")
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)


# --- a stand-in for Pat -----------------------------------------------------

class FakePat:
    """Answers the calls the app makes to Pat, and keeps files the way Pat does.

    Real Pat stores each message as ``mailbox/<call>/out/<MID>.b2f`` and moves
    it to ``sent/`` when a station collects it, adding a line to
    ``eventlog.json``.  This does the same in a temporary folder, so the app's
    reading of Pat's record is tested against the real layout.
    """

    MYCALL = 'XXFFDD'

    def __init__(self):
        self.forms = {}       # forminstance cookie -> raw form post
        self.outbox = []      # raw bodies posted to the outbox
        self.fail = False     # when set, every call is refused
        self.no_archive = False   # when set, behaves like a Pat too old to archive
        self.data_dir = tempfile.mkdtemp(prefix='fake-pat-')
        self.counter = 0
        self.form_paths = []      # which template each form submission named
        self.form_fields = []     # and the boxes it filled
        for box in ('out', 'sent', 'in', 'archive'):
            os.makedirs(os.path.join(self.data_dir, 'mailbox', self.MYCALL, box))
        open(os.path.join(self.data_dir, 'eventlog.json'), 'w').close()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _cookie(self):
                # Pat 1.1.0 (6 Dec 2026) reads the key from the address only; the cookie is for older ones.
                m = re.search(r'[?&]forminstance=(\d+)', self.path)
                return m.group(1) if m else ''

            def _reply(self, status, body=b'', ctype='text/plain'):
                self.send_response(status)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path.startswith('/api/status'):
                    return self._reply(200, b'{}', 'application/json')
                if fake.fail:
                    return self._reply(500, b'pat: simulated failure')
                if self.path.startswith('/api/mailbox/out'):
                    listing = [{'MID': mid, 'Subject': subject, 'Body': '', 'Unread': False}
                               for mid, subject in fake.messages('out')]
                    return self._reply(200, json.dumps(listing).encode(), 'application/json')
                if self.path.startswith('/api/form'):
                    if not self._cookie():
                        return self._reply(400, b'missing forminstance key')
                    raw = fake.forms.get(self._cookie(), '')
                    fields = dict(re.findall(r'name="([^"]+)"\r\n\r\n(.*?)\r\n--', raw, re.S))
                    body = json.dumps({'msg_subject': fields.get('Subjectline', ''),
                                       'msg_body': fields.get('MsgToSend', '')}).encode()
                    return self._reply(200, body, 'application/json')
                self._reply(404)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get('Content-Length', 0))).decode('utf-8', 'ignore')
                if fake.fail:
                    return self._reply(500, b'pat: simulated failure')
                if self.path.startswith('/api/form'):
                    if not self._cookie():
                        return self._reply(400, b'missing forminstance key')
                    fake.forms[self._cookie()] = raw
                    from urllib.parse import unquote_plus
                    fake.form_paths.append(unquote_plus(self.path))
                    fake.form_fields.append(dict(re.findall(r'name="([^"]+)"\r\n\r\n(.*?)\r\n--', raw, re.S)))
                    return self._reply(200, b'ok')
                if self.path.startswith('/api/mailbox/out'):
                    fake.outbox.append(raw)
                    fake.store(raw)
                    return self._reply(201, b'Message posted (0.50 kB)')
                if self.path.startswith('/api/mailbox/archive'):
                    # What Pat's own Archive button sends.
                    source = self.headers.get('X-Pat-SourcePath', '')
                    if fake.no_archive or not source:
                        return self._reply(501, b'Not implemented')
                    box, mid = source[len('/api/mailbox/'):].split('/', 1)
                    src = os.path.join(fake._box(box), mid + '.b2f')
                    if not os.path.exists(src):
                        return self._reply(400, b'rename: no such file')
                    os.replace(src, os.path.join(fake._box('archive'), mid + '.b2f'))
                    return self._reply(200, b'"OK"', 'application/json')
                self._reply(404)

        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _box(self, box):
        return os.path.join(self.data_dir, 'mailbox', self.MYCALL, box)

    def write_b2f(self, subject, to, body, files=()):
        """Write one message into the outbox in Pat's file format."""
        self.counter += 1
        mid = 'TESTMID%05d' % self.counter
        head = ['Mid: ' + mid, 'Body: %d' % len(body), 'Content-Transfer-Encoding: 8bit',
                'Content-Type: text/plain; charset=ISO-8859-1', 'Date: 2026/10/11 15:00']
        head += ['File: %d %s' % (len(content), name) for name, content in files]
        head += ['From: ' + self.MYCALL, 'Mbo: ' + self.MYCALL, 'Subject: ' + subject,
                 'To: ' + to, 'Type: Private']
        # Real Pat's stored body starts with a space, from its form template.
        text = '\r\n'.join(head) + '\r\n\r\n ' + body.replace('\n', '\r\n') + ' \r\n'
        for name, content in files:
            text += '\r\n' + content + '\r\n'
        with open(os.path.join(self._box('out'), mid + '.b2f'), 'w', encoding='latin-1', newline='') as f:
            f.write(text)
        return mid

    def store(self, raw):
        field = lambda name: (re.search(r'name="%s"\r\n\r\n(.*?)\r\n--' % name, raw, re.S) or [None, ''])[1]
        files = re.findall(r'name="files"; filename="([^"]+)"\r\nContent-Type: [^\r]*\r\n\r\n(.*?)\r\n--', raw, re.S)
        return self.write_b2f(field('subject'), field('to'), field('body'), files)

    def waiting(self):
        return sorted(n[:-4] for n in os.listdir(self._box('out')))

    def messages(self, box):
        """(MID, subject) of every message in one of the mailbox folders."""
        found = []
        for name in sorted(os.listdir(self._box(box))):
            with open(os.path.join(self._box(box), name), encoding='latin-1', newline='') as f:
                head = f.read().split('\r\n\r\n', 1)[0]
            subject = re.search(r'^Subject: (.*)$', head, re.M)
            found.append((name[:-4], subject.group(1).strip() if subject else ''))
        return found

    def subjects(self, box):
        return [subject for _, subject in self.messages(box)]

    def attached(self, box):
        """Names of the files attached to the messages in one mailbox folder."""
        names = []
        for name in sorted(os.listdir(self._box(box))):
            with open(os.path.join(self._box(box), name), encoding='latin-1', newline='') as f:
                head = f.read().split('\r\n\r\n', 1)[0]
            names += [m.split(' ', 1)[-1].strip() for m in re.findall(r'^File: (.*)$', head, re.M)]
        return names

    def pickup(self, call, finish_line=True):
        """A station connects by Telnet P2P and takes everything waiting."""
        mids = self.waiting()
        for mid in mids:
            os.replace(os.path.join(self._box('out'), mid + '.b2f'),
                       os.path.join(self._box('sent'), mid + '.b2f'))
        entry = {'what': 'exchange', 'success': True, 'master': True, 'mycall': self.MYCALL,
                 'targetcall': call, 'remote_fw': [{'Proto': '', 'Addr': call}, {'Proto': '', 'Addr': 'FORMSERVER'}],
                 'log_time': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.123456789Z'),
                 'sent': mids, 'received': []}
        with open(os.path.join(self.data_dir, 'eventlog.json'), 'a') as f:
            f.write(json.dumps({'what': 'connect', 'operation': 'accept', 'success': True}) + '\n')
            f.write(json.dumps(entry) + ('\n' if finish_line else ''))
        return mids


pat = FakePat()

# --- the app, pointed at temporary folders ---------------------------------

WORK = tempfile.mkdtemp(prefix='public-intake-test-')
FORMS = os.path.join(WORK, 'Standard_Forms')
os.makedirs(FORMS)
# Single messages go out through the RRI Welfare Radiogram template (2026-10-20): its real
# template lines, and a small page with the form's own version box and region table.
os.makedirs(os.path.join(FORMS, 'Radiogram & RRI Forms'))
with open(os.path.join(FORMS, 'Radiogram & RRI Forms', 'RRI Welfare Radiogram.txt'), 'w') as f:
    f.write('Form: RRI Welfare Radiogram.html\nSubject: <var Subjectline>\nTo: <var Mailthisto>\n'
            'Cc: <var ArchiveThis>\nSeqInc:\nMsg: <var MsgToSend> \n------------------------------------\n'
            'Express Sending Station: <MsgSender>\nTemplate Version: <var Templateversion> \n')
with open(os.path.join(FORMS, 'Radiogram & RRI Forms', 'RRI Welfare Radiogram.html'), 'w') as f:
    f.write('<html><body><div id="pop3">'
            + ''.join('<input name="radiobutton" value="RRI-Region%s;" type="radio" /> Region %s &nbsp; %s <br />' % (r, r, st)
                      for r, st in (('1', 'CT, MA, ME, NH, RI, VT'), ('2', 'NJ, NY'), ('3', 'DC, DE, MD, PA'),
                                    ('4', 'FL, GA, NC, SC, VA, VI'), ('5', 'AL, AR, LA, MS, OK, TN, TX'), ('6', 'CA, NV'),
                                    ('7', 'AK, ID, MT, OR, WA, AB, BC'), ('8', 'MI, OH, WV'), ('9', 'IL, IN, KY, WI'),
                                    ('10', 'IA, KS, MN, MO, ND, NE, SD, MB, SK'), ('11', 'NB, NS, ON, PQ'),
                                    ('12', 'AZ, CO, NM, UT, WY'), ('HI', 'Hawaii'), ('PR', 'Puerto Rico'))) +
            'Close this window</div><form action="http://x/" method="post"><input name="To1">'
            '<textarea name="MessageTXT"></textarea>'
            '<select size="2" name="Priority" id="Priority"><option value="R">R</option><option value="EMERGENCY">EMERGENCY</option>'
            '<option value="P">P</option><option value="W">W</option><option value="TEST P">TEST P</option>'
            '<option value="TEST W">TEST W</option></select>'
            + ''.join('<input name="%s">' % b for b in ('SeqNum', 'Callsign', 'check', 'place', 'Time1', 'Date',
                                                        'Address', 'City', 'State', 'ZIP', 'HPhone', 'PhoneExtention', 'Email',
                                                        'Opnote1', 'Sig', 'Mailthisto', 'ArchiveThis', 'Subjectline', 'MsgToSend')) +
            '<input name="Templateversion" type="hidden" id="Templateversion" value="RRI Welfare Radiogram v. 2.7" />'
            '<input type="submit"></form></body></html>')
os.chdir(WORK)   # the app keeps its data in ./submissions

os.environ.update({
    'FLASK_ENV': 'production',
    'SECRET_KEY': 'test-secret',
    'STANDARD_FORMS_PATH': FORMS,
    'ADMIN_PASSWORD': 'admin-test-pw',
    'OPERATOR_PASSWORD': 'operator-test-pw',
    'PAT_BASE_URL': 'http://127.0.0.1:%d' % pat.port,
    'PAT_DEFAULT_TO': 'FORMSERVER',
    # Pat's own data folder, where it records who collected what.
    'PAT_DATA_DIR': pat.data_dir,
    # Quoted on purpose: Compose's list form passes the quotes through.
    'PAT_DEFAULT_SENDER': '"XXFFDD"',
    'RRI_STATION_CALL': 'KJ6TTN',
    'RRI_ORIGIN_PLACE': 'LA CA',
    'RRI_TICK_SECONDS': '0',
    'RRI_BATCH_MAX': '10',
})
for stale in ('BASE_PATH', 'APPLICATION_ROOT', 'RRI_DATA_ROOT', 'RRI_DELIVERY',
              'PUBLIC_MESSAGE_MODE', 'FORMS_CONFIG_PATH', 'SUBMISSION_RECORDS_FOLDER'):
    os.environ.pop(stale, None)

import app as app_module            # noqa: E402
import manager_settings             # noqa: E402
import message_log                  # noqa: E402
import pat_pickup                   # noqa: E402
from rri_store import Store, PENDING, REVIEW, BATCHED   # noqa: E402

app = app_module.app
client = app.test_client()
fails = []
RECORDS = app.config['SUBMISSION_RECORDS_FOLDER']


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


def set_mode(mode):
    with app.app_context():
        manager_settings.save({'public_mode': mode})


def file_message(**overrides):
    data = dict(name='Ann Brown', address='12 Elm St', city='Boston', state='MA', zip='02108',
                phone='617 555 1234', email='', op_note='',
                message_text='I am safe and well. Will contact you when able.',
                signature='Sam Brown')
    data.update(overrides)
    return client.post('/send', data=data)


def records():
    return sorted(n for n in os.listdir(RECORDS) if n.startswith('public-message-'))


def last_record():
    with open(os.path.join(RECORDS, records()[-1]), encoding='utf-8') as f:
        return json.load(f)


def store():
    return Store(app.config['RRI_DATA_ROOT'], app.config['RRI_OUTBOX_DIR'])


def log_lines(event=None):
    with app.app_context():
        lines = message_log.read()
    return [e for e in lines if event is None or e.get('event') == event]


def run_pass():
    """What the background pass does once a minute."""
    with app.app_context():
        return pat_pickup.run_pass()


print('\n--- the form, before anyone has chosen a mode ---')
with app.app_context():
    check('default mode is single, as the website link behaved before',
          manager_settings.load()['public_mode'] == 'single', manager_settings.load())
resp = client.get('/send')
html = resp.get_data(as_text=True)
check('public form loads', resp.status_code == 200 and 'Send a welfare message' in html, resp.status_code)
check('no forms list or submissions menu on the public page',
      'Messages Waiting' not in html and '>Forms<' not in html and 'Submissions' not in html)
check('no routing jargon shown to the public', 'NTS' not in html and 'Region' not in html and 'Default TO' not in html)
check('no Manager login link on the public form', 'Manager login' not in html and '/manager' not in html)
check('state is a list to choose from', '<select' in html and 'California (CA)' in html)
with app.app_context():
    check('public messages are TEST W until an admin chooses otherwise',
          manager_settings.load()['precedence'] == 'TEST W', manager_settings.load()['precedence'])
    # Most of what follows reads a W radiogram; the precedence setting itself
    # is exercised near the end.
    manager_settings.save({'precedence': 'W'})

print('\n--- single mode: one message to Pat ---')
set_mode('single')
resp = file_message()
html = resp.get_data(as_text=True)
check('sender gets a confirmation page', resp.status_code == 200 and 'has been accepted' in html, resp.status_code)
check('confirmation carries a message number', re.search(r'Message number <strong>\d+</strong>', html) is not None)
check('exactly one message reached Pat', len(pat.outbox) == 1, len(pat.outbox))
if pat.outbox:
    raw = pat.outbox[0]
    print('\n' + '\n'.join('    | ' + l for l in
                           re.search(r'name="body"\r\n\r\n(.*?)\r\n--', raw, re.S).group(1).splitlines()) + '\n')
    body = re.search(r'name="body"\r\n\r\n(.*?)\r\n--', raw, re.S).group(1)
    check('addressed to the configured Winlink address',
          re.search(r'name="to"\r\n\r\nFORMSERVER\r\n', raw) is not None)
    check('subject is a QTC line',
          re.search(r'name="subject"\r\n\r\nQTC 1 W BOSTON MA FROM [A-Z ]+\r\n', raw) is not None,
          re.findall(r'name="subject"\r\n\r\n(.*?)\r\n', raw))
    check('preamble carries number, call, check, place, time and date',
          re.search(r'^\d+ W KJ6TTN \d+ LA CA \d{4}Z [A-Z]{3} \d+$', body, re.M) is not None,
          body.splitlines()[0])
    check('no stray quote marks anywhere in the radiogram', '"' not in body, body)
    check('addressee block present',
          'ANN BROWN' in body and '12 ELM ST' in body and 'BOSTON MA 02108' in body and '617 555 1234' in body)
    check('text is in radiogram form', 'I AM SAFE AND WELL X WILL' in body.replace('\n', ' '), body)
    check('two BT delimiters and ends AR', body.count('BT') == 2 and body.strip().endswith('AR'))
    check('check matches the groups between the BTs',
          int(re.search(r'^\d+ W KJ6TTN (\d+) ', body, re.M).group(1))
          == len(body.split('BT')[1].split()), body)
    check('plain text only: nothing is attached',
          'name="files"' not in raw and 'RMS_Express_Form_Radiogram.xml' not in raw and '<?xml' not in raw)
rec = last_record()
check('record says it went to Pat',
      rec['delivery']['mode'] == 'single' and rec['delivery']['status'] == 'sent', rec['delivery'])
check('nothing was put in the batch queue',
      len(store().list(PENDING)) == 0 and len(store().list(BATCHED)) == 0)

print('\n--- single mode: no ZIP given ---')
before = len(pat.outbox)
resp = file_message(zip='', name='No Zip')
check('accepted without a ZIP', resp.status_code == 200 and len(pat.outbox) == before + 1, resp.status_code)
body = re.search(r'name="body"\r\n\r\n(.*?)\r\n--', pat.outbox[-1], re.S).group(1)
check('the state capital ZIP is not printed as if it were theirs: 00000, as the form asks when unknown',
      re.search(r'^BOSTON MA 00000$', body, re.M) is not None, body)

print('\n--- single mode: Pat is not answering ---')
pat.fail = True
before = len(records())
resp = file_message(name='Unlucky Person', message_text='Evacuating and safe.')
html = resp.get_data(as_text=True)
check('sender is told plainly it did not go', resp.status_code == 502 and 'could not send your message' in html,
      resp.status_code)
check('what they typed is still on the page',
      'value="Unlucky Person"' in html and 'Evacuating and safe.' in html)
check("Pat's own error text is not shown to the public", 'simulated failure' not in html)
check('the failed attempt is recorded for the operator',
      len(records()) == before + 1 and last_record()['delivery']['status'] == 'failed'
      and 'simulated failure' in last_record()['delivery']['detail'], last_record()['delivery'])
pat.fail = False

print('\n--- the same checks apply in every mode ---')
resp = file_message(name='', city='')
html = resp.get_data(as_text=True)
check('missing name and city are refused', resp.status_code == 400 and 'name is required' in html, resp.status_code)
resp = file_message(message_text=' '.join(['word'] * 40))
check('an over-long message is refused', resp.status_code == 400 and b'groups long' in resp.data, resp.status_code)
resp = file_message(phone='', address='', email='')
check('no way to reach the addressee is refused', resp.status_code == 400, resp.status_code)

print('\n--- batch mode: the same form, queued instead ---')
set_mode('batch')
sent_before = len(pat.outbox)
resp = file_message(name='Batch Person')
html = resp.get_data(as_text=True)
check('sender gets the same confirmation page', resp.status_code == 200 and 'has been accepted' in html,
      resp.status_code)
check('nothing went to Pat', len(pat.outbox) == sent_before, len(pat.outbox))
pending = store().list(PENDING)
check('message is in the batch queue', len(pending) == 1 and pending[0]['addressee']['name'] == 'Batch Person',
      len(pending))
check('record says it was queued',
      last_record()['delivery']['mode'] == 'batch' and last_record()['delivery']['status'] == 'queued',
      last_record()['delivery'])

print('\n--- message numbers never repeat across modes ---')
seqs = []
for name in records():
    with open(os.path.join(RECORDS, name), encoding='utf-8') as f:
        seqs.append(json.load(f)['seq'])
check('every filed message has its own number', len(seqs) == len(set(seqs)), seqs)
check('numbers rise in filing order', seqs == sorted(seqs), seqs)

print('\n--- numbers start above the old single-message counter ---')
with open(os.path.join(RECORDS, 'rri_seq_num.txt'), 'w') as f:
    f.write('500')
file_message(name='After Legacy')
check('next number is the old counter value, not a repeat of an earlier one',
      last_record()['seq'] == 500, last_record()['seq'])
file_message(name='After Legacy Two')
check('and carries on from there', last_record()['seq'] == 501, last_record()['seq'])

print('\n--- switching back does not lose the queue ---')
set_mode('single')
check('queued messages are still queued after the switch', len(store().list(PENDING)) == 3,
      len(store().list(PENDING)))

print('\n--- off: the form is closed ---')
set_mode('off')
resp = client.get('/send')
check('public sees a notice, not the form',
      resp.status_code == 200 and b'not being accepted' in resp.data and b'name="message_text"' not in resp.data,
      resp.status_code)
before_records, before_pat = len(records()), len(pat.outbox)
resp = file_message(name='Too Late')
check('a submission is refused', resp.status_code == 503, resp.status_code)
check('and nothing is sent, queued or recorded',
      len(records()) == before_records and len(pat.outbox) == before_pat
      and len(store().list(PENDING)) == 3)

print('\n--- the old addresses lead to the one form ---')
set_mode('single')
resp = client.get('/direct/rri-welfare/welfare-radiogram')
check('old single-form address forwards to /send',
      resp.status_code == 307 and resp.headers['Location'].endswith('/send'),
      (resp.status_code, resp.headers.get('Location')))
resp = client.get('/rri/send')
check('old batch-form address forwards to /send',
      resp.status_code == 307 and resp.headers['Location'].endswith('/send'),
      (resp.status_code, resp.headers.get('Location')))
before = len(pat.outbox)
resp = client.post('/direct/rri-welfare/welfare-radiogram', follow_redirects=True, data=dict(
    name='Old Page', city='Boston', state='MA', zip='02108', phone='6175551234',
    message_text='Household safe and well.', signature='Sam Brown'))
check('a page left open from before the change still files its message',
      resp.status_code == 200 and len(pat.outbox) == before + 1, (resp.status_code, len(pat.outbox)))

print('\n--- the manager page ---')
resp = client.get('/manager')
check('manager needs a login', resp.status_code == 302 and '/login' in resp.headers['Location'],
      resp.status_code)
resp = client.post('/manager', data={'public_mode': 'off'})
with app.app_context():
    check('and cannot be changed without one', manager_settings.load()['public_mode'] == 'single')

client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
resp = client.get('/manager')
html = resp.get_data(as_text=True)
check('operator can see the manager', resp.status_code == 200 and 'Public messages' in html, resp.status_code)
check('operator sees both sections', 'Served agency forms' in html)
client.post('/manager', data={'public_mode': 'off'})
with app.app_context():
    check('operator cannot change the mode', manager_settings.load()['public_mode'] == 'single')
client.get('/logout')

resp = client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
check('after login an admin lands on the manager',
      resp.status_code == 302 and resp.headers['Location'].endswith('/manager'), resp.headers.get('Location'))
html = client.get('/manager').get_data(as_text=True)
check('manager shows Pat answering', 'Pat is answering' in html)
check('manager shows the queue', 'Queued for batch' in html and 'Batch console' in html)
check('Waiting to Send has the two groups, served agency first (2026-10-17)',
      0 < html.index('Messages from Served Agency link') < html.index('Messages from Public Health and Welfare Link')
      and 'Outgoing messages' not in html)
resp = client.post('/manager', data={'public_mode': 'batch'}, follow_redirects=True)
with app.app_context():
    saved = manager_settings.load()
check('admin can switch to batch', saved['public_mode'] == 'batch' and b'Saved' in resp.data, saved)
check('the manager-link setting is gone', 'show_manager_link' not in saved, saved)
resp = client.post('/manager', data={'public_mode': 'nonsense'}, follow_redirects=True)
with app.app_context():
    check('a bad value is refused', manager_settings.load()['public_mode'] == 'batch')
check('the choice is a file in the data folder, so it survives a rebuild',
      os.path.exists(os.path.join(WORK, 'submissions', 'manager', 'settings.json')))

print('\n--- the station on duty: call sign and location ---')
client.get('/logout')
client.post('/manager', data={'section': 'station', 'station_call': 'W6XYZ', 'origin_place': 'Simi Valley, CA'})
with app.app_context():
    check('the station cannot be changed without a login', manager_settings.load()['station_call'] == '')

client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
resp = client.post('/manager', follow_redirects=True,
                   data={'section': 'station', 'station_call': ' w6xyz ', 'origin_place': 'Simi Valley, CA'})
with app.app_context():
    saved = manager_settings.load()
check('an operator can set their own call sign and location',
      saved['station_call'] == 'W6XYZ' and saved['origin_place'] == 'SIMI VALLEY CA', saved)
check('who set it, and when, is kept for the next operator',
      saved['station_changed_by'] == 'operator' and saved['station_changed_at'] != '', saved)
check('setting the station leaves the message mode alone', saved['public_mode'] == 'batch', saved)
html = resp.get_data(as_text=True)
check('the manager says what messages now carry', 'W6XYZ</strong>, <strong>SIMI VALLEY CA' in html)

# The tactical call is read from Pat's settings (auxiliary address), not typed
# on the Manager page (2026-10-14).  Its password never shows.
with open(os.path.join(pat.data_dir, 'config.json'), 'w') as f:
    json.dump({'mycall': 'KJ6TTN', 'auxiliary_addresses': ['simishelter:never-show-this-pw', 'EOCNET']}, f)
resp = client.post('/manager', follow_redirects=True,
                   data={'section': 'station', 'station_call': 'W6XYZ', 'origin_place': 'Simi Valley, CA',
                         'tactical_call': 'TYPEDCALL'})
with app.app_context():
    saved = manager_settings.load()
html = resp.get_data(as_text=True)
check('the tactical call comes from Pat, not from a box on the page',
      'Tactical call <strong>SIMISHELTER' in html and 'name="tactical_call"' not in html
      and 'TYPEDCALL' not in html and saved['tactical_call'] == '', saved)
check('Pat\'s other tactical addresses are listed, and its password never shown',
      'EOCNET' in html and 'never-show-this-pw' not in html)
ics = client.get('/manager/ics309').get_data(as_text=True)
check('the ICS-309 shows the tactical call beside the call sign', 'W6XYZ (SIMISHELTER)' in ics)

file_message(name='New Operator Batch')
pending = store().list(PENDING)
mine = [r for r in pending if r['addressee']['name'] == 'New Operator Batch']
others = [r for r in pending if r['addressee']['name'] != 'New Operator Batch']
check('a batch message filed now carries the new call sign and location',
      len(mine) == 1 and mine[0]['origin'] == {'callsign': 'W6XYZ', 'place': 'SIMI VALLEY CA'},
      mine and mine[0]['origin'])
check('messages already in the queue keep the call sign they were filed under',
      len(others) == 3 and all(r['origin']['callsign'] == 'KJ6TTN' for r in others),
      [r['origin'] for r in others])
import rri_radiogram as rg   # noqa: E402
entry = rg.build_radiogram(mine[0])
check('and it is what goes into the batch file',
      'ST 02108@NTSMA < W6XYZ' in entry
      and re.search(r'^\d+ W W6XYZ \d+ SIMI VALLEY CA \d{4}Z', entry, re.M) is not None, entry)

set_mode('single')
file_message(name='New Operator Single')
raw = pat.outbox[-1]
body = re.search(r'name="body"\r\n\r\n(.*?)\r\n--', raw, re.S).group(1)
check('the tactical call is not put in the radiogram', 'SIMISHELTER' not in body)
check('a single message carries them too',
      re.search(r'^\d+ W W6XYZ \d+ SIMI VALLEY CA \d{4}Z [A-Z]{3} \d+$', body, re.M) is not None,
      body.splitlines()[0])
check('and still nothing attached', 'name="files"' not in raw)
os.environ['PAT_ATTACH_RADIOGRAM_FORM'] = '1'
file_message(name='With Form')
raw = pat.outbox[-1]
check('the form file can be switched back on, and names Pat\'s own account without quote marks',
      'RMS_Express_Form_RRI Welfare Radiogram.xml' in raw and '<senders_callsign>XXFFDD</senders_callsign>' in raw)
del os.environ['PAT_ATTACH_RADIOGRAM_FORM']
file_message(name='Without Form')
check('and off again', 'name="files"' not in pat.outbox[-1])

resp = client.post('/manager', follow_redirects=True,
                   data={'section': 'station', 'station_call': 'not a call!', 'origin_place': 'Ventura CA'})
with app.app_context():
    saved = manager_settings.load()
check('something that is not a call sign is refused, and nothing is half-saved',
      saved['station_call'] == 'W6XYZ' and saved['origin_place'] == 'SIMI VALLEY CA'
      and b'does not look like a call sign' in resp.data, saved)

client.post('/manager', data={'section': 'station', 'station_call': '', 'origin_place': ''})
file_message(name='Back To Default')
body = re.search(r'name="body"\r\n\r\n(.*?)\r\n--', pat.outbox[-1], re.S).group(1)
check('emptying the boxes goes back to the station default',
      re.search(r'^\d+ W KJ6TTN \d+ LA CA \d{4}Z', body, re.M) is not None, body.splitlines()[0])
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})

print('\n--- the message log: every step is written down ---')
filed = log_lines('filed')
check('every message filed so far has a "filed" line', len(filed) == len(records()), (len(filed), len(records())))
check('with who it was from, who it was for, and the station on duty',
      filed[0]['from_name'] == 'Sam Brown' and filed[0]['to_name'] == 'Ann Brown'
      and filed[0]['to_place'] == 'Boston MA' and filed[0]['station'] == 'KJ6TTN', filed[0])
check('a message under another operator carries that operator\'s call sign',
      any(e['station'] == 'W6XYZ' for e in filed))
check('single messages are logged as placed in the Winlink outbox',
      len(log_lines('pat_posted')) == len(pat.outbox), (len(log_lines('pat_posted')), len(pat.outbox)))
check('the one Pat refused is logged as refused', len(log_lines('pat_failed')) == 1, len(log_lines('pat_failed')))
check('batch messages are logged as queued', len(log_lines('queued')) == 4, len(log_lines('queued')))
check('the log is a file in the data folder',
      os.path.exists(os.path.join(WORK, 'submissions', 'manager', 'message_log.jsonl')))
check('nothing has been collected yet', len(log_lines('picked_up')) == 0)

print('\n--- who picked it up: single messages over Winlink ---')
waiting = pat.waiting()
check("every single message is waiting in Pat's outbox", len(waiting) == len(pat.outbox), (len(waiting), len(pat.outbox)))
foreign = pat.write_b2f('ICS-213 General Message', 'FORMSERVER', 'An agency form, not public traffic')
collected = pat.pickup('W6OPR')
result = run_pass()
picked = log_lines('picked_up')
check('each collected message is logged against its own number',
      result['picked_up'] == len(waiting) and len(picked) == len(waiting)
      and sorted(e['seq'] for e in picked) == sorted(e['seq'] for e in log_lines('pat_posted')),
      (result, len(picked), len(waiting)))
check('with the call sign that connected', all(e['who'] == 'W6OPR' for e in picked), [e.get('who') for e in picked])
check('and the time of the session, not the time it was read', all(e['at'].endswith('Z') for e in picked))
check("a served agency's form in the same session is not public traffic, and is ignored",
      foreign in collected and all(e.get('mid') != foreign for e in picked))
run_pass()
check('reading the log again does not write the pickups twice', len(log_lines('picked_up')) == len(waiting),
      len(log_lines('picked_up')))
html = client.get('/manager').get_data(as_text=True)
check('Sent Messages shows who collected each message',
      'Message history' in html and 'Sent to W6OPR over Winlink' in html)
with app.app_context():
    taken = message_log.handoffs_by_seq(message_log.read())
check('every collected message number maps to the station that took it',
      sorted(taken) == sorted(e['seq'] for e in picked) and all(t['who'] == 'W6OPR' for t in taken.values()),
      taken)
check("and does not say Pat's record is missing", 'pickups over Winlink are not being logged' not in html)

print('\n--- batches delivered like single messages ---')
with app.app_context():
    manager_settings.save({'public_mode': 'batch', 'batch_via_pat': True})
file_message(name='Batch One')
file_message(name='Batch Two', zip='')
posts_before = len(pat.outbox)
client.post('/rri/console/build-all')
built = log_lines('batched')
check('building a batch file is logged with the messages in it',
      len(built) >= 1 and all(e['seqs'] and e['batch'].endswith('.txt') for e in built), built)
check('nothing is posted to Pat inside the build itself', len(pat.outbox) == posts_before)
order = [(e['event'], e.get('seq'), tuple(e.get('seqs') or ())) for e in log_lines()]
last_built = max(i for i, e in enumerate(order) if e[0] == 'batched')
check('a message is logged as queued before the batch file it lands in',
      all(order.index(('queued', seq, ())) < last_built for seq in order[last_built][2]), order[-8:])
html = client.get('/rri/console').get_data(as_text=True)
check('the console says batch files also go to the Winlink outbox',
      'also placed in the Winlink outbox' in html and 'nothing is sent anywhere' not in html)
result = run_pass()
check('the next pass places each batch file in the Winlink outbox',
      result['posted'] == len(built) and len(pat.outbox) == posts_before + len(built), (result, len(built)))
raw = pat.outbox[-1]
check('as a message to the Winlink pickup address',
      re.search(r'name="to"\r\n\r\nFORMSERVER\r\n', raw) is not None)
check("whose subject is the one Steve's batch loader writes: QTC <count> 1 <precedence>",
      re.search(r'name="subject"\r\n\r\nQTC \d+ 1 W\r\n', raw) is not None,
      re.findall(r'name="subject"\r\n\r\n(.*?)\r\n', raw))
attachment = re.search(r'name="files"; filename="(KJ6TTN_[^"]+\.txt)"\r\nContent-Type: text/plain\r\n\r\n(.*?)\r\n--', raw, re.S)
check('with the batch file attached', attachment is not None)
check('and the attachment is the batch itself, CRLF and all',
      attachment is not None and 'ST 02108@NTSMA < ' in attachment.group(2)
      and '/EX' in attachment.group(2) and '\r\n' in attachment.group(2)
      and '\n' not in attachment.group(2).replace('\r\n', ''))
batch_body = re.search(r'name="body"\r\n\r\n(.*?)\r\n--', raw, re.S).group(1)
check("and whose body is the loader's: count, file name, blank line, precedence",
      attachment is not None and batch_body ==
      '%d radiogram(s) attached in batch file: %s\r\n\r\nPrecedence: W' % (   # 9 Nov 2026: word for word the loader's
          attachment.group(2).count('/EX'), attachment.group(1)), batch_body)
check('the file is .txt and every radiogram in it ends with /EX',
      attachment is not None and attachment.group(1).endswith('.txt')
      and attachment.group(2).count('/EX') == attachment.group(2).count('\r\nST ') + 1)
check('the log records it', len(log_lines('batch_pat_posted')) == len(built))
run_pass()
check('a batch is never posted twice', len(pat.outbox) == posts_before + len(built), len(pat.outbox))

outbox_before = len(store().list_outbox())
pat.pickup('K6BAT')
run_pass()
batch_pickups = [e for e in log_lines('picked_up') if e.get('batch')]
check('a collected batch is logged with the call sign and every message in it',
      len(batch_pickups) == len(built) and all(e['who'] == 'K6BAT' and e['seqs'] for e in batch_pickups),
      batch_pickups)
check('and leaves the outbox folder, so it is not handed on twice',
      outbox_before == len(built) and len(store().list_outbox()) == 0, (outbox_before, len(store().list_outbox())))
html = client.get('/manager').get_data(as_text=True)
check('the manager shows the batch pickup against its messages', 'Sent to K6BAT over Winlink' in html)

print('\n--- Pat is down when a batch is built ---')
pat.fail = True
file_message(name='Batch Three')
client.post('/rri/console/build-all')
posts_before = len(pat.outbox)
result = run_pass()
check('the batch waits, and is not marked as handed over',
      result['posted'] == 0 and result['waiting'] == 1 and len(pat.outbox) == posts_before, result)
html = client.get('/manager').get_data(as_text=True)
check('the manager says a batch file is not yet in the Winlink outbox', 'not yet in the Winlink outbox' in html)
pat.fail = False
result = run_pass()
check('and goes as soon as Pat is back', result['posted'] == 1 and len(pat.outbox) == posts_before + 1, result)

print('\n--- download by hand, as a backup ---')
waiting_batch = store().list_outbox()[0]
url = '/rri/batch/%s.txt' % waiting_batch['batch_id']
resp = client.get(url)
check('a download without a call sign is refused',
      resp.status_code == 302 and len(log_lines('downloaded')) == 0, resp.status_code)
resp = client.get(url + '?callsign=not+a+call!')
check('and so is something that is not a call sign',
      resp.status_code == 302 and len(log_lines('downloaded')) == 0, resp.status_code)
resp = client.get(url + '?callsign=k6dl')
downloads = log_lines('downloaded')
check('with a call sign the file downloads',
      resp.status_code == 200 and b'ST 02108@NTSMA' in resp.data
      and waiting_batch['filename'] in resp.headers.get('Content-Disposition', ''), resp.status_code)
check('and the log says who took it, and under which login',
      len(downloads) == 1 and downloads[0]['who'] == 'K6DL' and downloads[0]['by'] == 'admin'
      and downloads[0]['batch'] == waiting_batch['filename'] and downloads[0]['seqs'], downloads)
html = client.get('/rri/console').get_data(as_text=True)
check('the console asks for a call sign beside each download', 'name="callsign"' in html)

print('\n--- a downloaded batch is not handed over twice ---')
batch_id = waiting_batch['batch_id']
batch_file = waiting_batch['filename']
check('once downloaded, it has left the outbox',
      all(b['batch_id'] != batch_id for b in store().list_outbox()), len(store().list_outbox()))
kept = [b for b in store().list_sent() if b['batch_id'] == batch_id]
check('and is kept in the collected list, with who took it',
      len(kept) == 1 and kept[0]['has_file'] and kept[0]['sent_note'] == 'downloaded by K6DL (login: admin)', kept)
check("its Winlink copy has been taken back out of Pat's outbox (found by its file name)",
      batch_file not in pat.attached('out') and batch_file in pat.attached('archive'),
      (pat.attached('out'), pat.attached('archive')))
check('and the log says so', len(log_lines('pat_withdrawn')) == 1
      and log_lines('pat_withdrawn')[0]['batch'] == waiting_batch['filename'], log_lines('pat_withdrawn'))
pat.pickup('K6LATE')
run_pass()
check('so a station that connects by Winlink afterwards is not given it',
      not any(e.get('batch_id') == batch_id for e in log_lines('picked_up')))
resp = client.get(url + '?callsign=k6dl')
check('the old download link no longer hands it out',
      resp.status_code == 302 and len(log_lines('downloaded')) == 1, resp.status_code)
html = client.get('/rri/console').get_data(as_text=True)
check('the console says it was already collected, and by whom',
      'already been collected (downloaded by K6DL' in html)
check('and lists it under Collected batch files, with a way to get it again',
      'Collected batch files' in html and waiting_batch['filename'] in html and 'Download again' in html)

again = '/rri/collected/%s.txt' % batch_id
resp = client.get(again)
check('a second copy needs a call sign', resp.status_code == 302 and len(log_lines('downloaded_again')) == 0)
resp = client.get(again + '?callsign=k6two')
check('and a tick to say it is meant', resp.status_code == 302 and len(log_lines('downloaded_again')) == 0)
resp = client.get(again + '?callsign=k6two&confirm=1')
second = log_lines('downloaded_again')
check('with both, the same file downloads again',
      resp.status_code == 200 and b'ST 02108@NTSMA' in resp.data
      and waiting_batch['filename'] in resp.headers.get('Content-Disposition', ''), resp.status_code)
check('and it is logged as a second copy, with who took it',
      len(second) == 1 and second[0]['who'] == 'K6TWO' and second[0]['by'] == 'admin'
      and second[0]['batch'] == waiting_batch['filename'], second)
check('the first taking is still the one on record',
      len(log_lines('downloaded')) == 1 and log_lines('downloaded')[0]['who'] == 'K6DL')
check('a batch that does not exist is not found',
      client.get('/rri/collected/batch-nope.txt?callsign=k6two&confirm=1').status_code == 404)
by_winlink = [b for b in store().list_sent() if 'over Winlink' in (b.get('sent_note') or '')]
resp = client.get('/rri/collected/%s.txt?callsign=k6two&confirm=1' % by_winlink[0]['batch_id'])
check('a batch collected over Winlink can be downloaded again too',
      len(by_winlink) >= 1 and resp.status_code == 200 and b'/EX' in resp.data, resp.status_code)

print('\n--- when the Winlink copy cannot be taken back ---')
pat.no_archive = True
file_message(name='Old Pat')
client.post('/rri/console/build-all')
run_pass()
stuck = store().list_outbox()[0]
resp = client.get('/rri/batch/%s.txt?callsign=k6dl' % stuck['batch_id'])
check('the download still goes ahead', resp.status_code == 200 and b'/EX' in resp.data, resp.status_code)
failed = log_lines('pat_withdraw_failed')
check('the log records that the Winlink copy is still out',
      len(failed) == 1 and failed[0]['batch'] == stuck['filename'], failed)
html = client.get('/rri/console').get_data(as_text=True)
check('and the operator is told, so the others can be warned', 'could not be withdrawn' in html)
pat.no_archive = False
pat.pickup('K6DUP')
run_pass()
check('if Winlink then hands it over as well, that is in the log too',
      any(e.get('batch_id') == stuck['batch_id'] and e['who'] == 'K6DUP' for e in log_lines('picked_up')))

file_message(name='Just Collected')
client.post('/rri/console/build-all')
run_pass()
raced = store().list_outbox()[0]
pat.pickup('K6FAST')          # collected over Winlink, but the log has not been read yet
resp = client.get('/rri/batch/%s.txt?callsign=k6dl' % raced['batch_id'])
failed = log_lines('pat_withdraw_failed')
check('a copy Winlink took a moment before the download is reported as possibly in two hands',
      resp.status_code == 200 and len(failed) == 2 and 'already have been collected' in failed[-1]['detail'], failed)
run_pass()
check('and the Winlink pickup is logged when the record is next read',
      any(e.get('batch_id') == raced['batch_id'] and e['who'] == 'K6FAST' for e in log_lines('picked_up')))

print('\n--- things that must not be posted ---')
with app.app_context():
    manager_settings.save({'batch_via_pat': False})
file_message(name='Folder Only')
client.post('/rri/console/build-all')
posts_before = len(pat.outbox)
run_pass()
# The switch is gone: batch files always go to Winlink (2026-10-14).
check('an old "off" setting is ignored: the batch still goes into the Winlink outbox',
      len(pat.outbox) == posts_before + 1, len(pat.outbox))
with app.app_context():
    manager_settings.save({'batch_via_pat': True})
run_pass()
check('and is not posted twice', len(pat.outbox) == posts_before + 1, len(pat.outbox))

hook = app.config.pop('RRI_ON_BATCH_BUILT')
file_message(name='Before The Log')
client.post('/rri/console/build-all')
app.config['RRI_ON_BATCH_BUILT'] = hook
posts_before = len(pat.outbox)
run_pass()
check('a batch file the log never saw being built is left alone', len(pat.outbox) == posts_before, len(pat.outbox))

print("\n--- Pat's record, read carefully ---")
file_message(name='Half Line')
client.post('/rri/console/build-all')
run_pass()
before = len(log_lines('picked_up'))
pat.pickup('N6HALF', finish_line=False)
result = run_pass()
check('a line Pat is still writing is left for the next pass',
      result['picked_up'] == 0 and len(log_lines('picked_up')) == before, result)
with open(os.path.join(pat.data_dir, 'eventlog.json'), 'a') as f:
    f.write('\n')
result = run_pass()
check('and read once it is complete', result['picked_up'] >= 1
      and any(e['who'] == 'N6HALF' for e in log_lines('picked_up')), result)

saved_dir = app.config['PAT_DATA_DIR']
app.config['PAT_DATA_DIR'] = ''
result = run_pass()
html = client.get('/manager').get_data(as_text=True)
check("without Pat's data folder nothing breaks", result['ran'] and client.get('/send').status_code == 200, result)
check('and the manager says pickups are not being logged', 'not connected' in html)
app.config['PAT_DATA_DIR'] = saved_dir

print('\n--- ICS-309 ---')
resp = client.get('/manager/ics309?incident=Test+Fire&operator=Pat+Smith&prepared_by=Pat+Smith+W6XYZ')
html = resp.get_data(as_text=True)
check('the ICS-309 page loads', resp.status_code == 200 and 'COMMUNICATIONS LOG' in html and 'ICS 309' in html,
      resp.status_code)
check('headed with the incident, the operator and the station on duty',
      'Test Fire' in html and 'Pat Smith, KJ6TTN' in html and 'LA CA' in html and 'Pat Smith W6XYZ' in html)
check('it lists filing, queueing, pickup and download',
      'Received on the public form' in html and 'Queued for a batch file' in html
      and 'Collected over Winlink' in html and 'downloaded by hand (login: admin)' in html)
check('pickups name the call sign in the To column', '<td>W6OPR</td>' in html and '<td>K6BAT</td>' in html)
check('one row per log line', html.count('<td class="nowrap">') == len(log_lines()),
      (html.count('<td class="nowrap">'), len(log_lines())))
short = client.get('/manager/ics309?detail=handoff').get_data(as_text=True)
check('the short form keeps only the handoffs',
      'Received on the public form' in short and 'Collected over Winlink' in short
      and 'Queued for a batch file' not in short and 'Placed in the Winlink outbox' not in short)
later = client.get('/manager/ics309?start=2099-01-01T00:00&end=2099-01-02T00:00').get_data(as_text=True)
check('a period with nothing in it says so', 'Nothing was logged in this period' in later)
resp = client.get('/manager/ics309.csv?incident=Test+Fire')
text = resp.get_data(as_text=True)
check('it can be saved as a spreadsheet',
      resp.status_code == 200 and resp.mimetype == 'text/csv' and 'COMMUNICATIONS LOG (ICS 309)' in text
      and 'Incident name,Test Fire' in text and 'Date,Time (UTC),From,From msg #,To,To msg #,Message' in text
      and 'ICS309_KJ6TTN_' in resp.headers.get('Content-Disposition', ''), resp.status_code)
check('with the tactical call from Pat in the heading', 'Tactical call,SIMISHELTER' in text)
check('with a row for every log line', text.count('\r\n') == 11 + len(log_lines()),
      (text.count('\r\n'), len(log_lines())))
client.get('/logout')
check('the ICS-309 needs a login',
      client.get('/manager/ics309').status_code == 302 and client.get('/manager/ics309.csv').status_code == 302)
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
check('an operator can open it', client.get('/manager/ics309').status_code == 200)
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
with app.app_context():
    manager_settings.save({'public_mode': 'single'})

print('\n--- the rest of the app still works ---')
resp = client.get('/')
# 3 Nov 2026: the public welfare message is no longer on the served agency forms list (the public has its
# own "Send a message to family" link), so the list just has to load, without the old Radiogram 2.
check('forms list loads, without the public welfare message (3 Nov) or the old Radiogram 2',
      resp.status_code == 200 and b'Welfare message' not in resp.data and b'Radiogram 2' not in resp.data,
      resp.status_code)
resp = client.get('/rri/console')
check('batch console loads', resp.status_code == 200, resp.status_code)
resp = client.get('/submissions')
check('submissions list includes public messages', resp.status_code == 200 and b'public-message-' in resp.data,
      resp.status_code)
resp = client.get('/submission/' + records()[0])
check('a public message opens in the submission view', resp.status_code == 200 and b'Ann Brown' in resp.data,
      resp.status_code)
check('an empty field there reads "(empty)", not as raw page code',
      b'<em class="text-muted">(empty)</em>' in resp.data and b'&lt;em' not in resp.data)

print('\n--- the manager\'s tabs ---')
def lit_tab(page):
    """The label of the tab drawn as chosen in the tab bar, or '' with no bar."""
    # 28 Nov 2026: the label can now be followed by "New" and problem badges, so read only the words before them
    found = re.search(r'<a class="nav-link active"[^>]*>\s*<i class="bi [^"]*"></i>\s*([^<]+?)\s*(?:<span|</a>)', page)
    return found.group(1) if found else ''

def shown_pane(page):
    return re.findall(r'<div class="tab-pane show active" id="tab-([a-z]+)">', page)

html = client.get('/manager').get_data(as_text=True)
check('the manager has seven tabs: General, Shelter Feed, Public, Served Agency, Waiting, Sent, Offline Resources',
      all(('tab=%s"' % key) in html for key in ('general', 'updates', 'public', 'agency', 'waiting', 'sent', 'wiki'))
      and all(label in html for label in ('General', 'Shelter Feed', 'Public Messages', 'Served Agency Messages',
                                          'Waiting to Send', 'Sent Messages', 'Offline Resources')))
check('tab order (2026-10-29): General, Public, Agency, Waiting, Sent, Shelter Feed, System, Offline Resources, Users',
      [html.index('tab=%s"' % k) for k in ('general', 'public', 'agency', 'waiting', 'sent', 'updates', 'system', 'wiki', 'users')]
      == sorted(html.index('tab=%s"' % k) for k in ('general', 'public', 'agency', 'waiting', 'sent', 'updates', 'system', 'wiki', 'users')))
check('it opens on General', lit_tab(html) == 'General' and shown_pane(html) == ['general'],
      (lit_tab(html), shown_pane(html)))
check('all nine tabs are in the page (System and Users added 2026-10-18), one shown', html.count('<div class="tab-pane') == 9 and len(shown_pane(html)) == 1)
general = html[html.index('id="tab-general"'):html.index('id="tab-updates"')]
public = html[html.index('id="tab-public"'):html.index('id="tab-agency"')]
agency = html[html.index('id="tab-agency"'):html.index('id="tab-waiting"')]
wiki = html[html.index('id="tab-wiki"'):]
check('General holds the station on duty, Winlink status and replies, and no manager-link setting (clearing out is on System, 2026-10-18)',
      'This site' in general and 'Winlink (Pat)' in general and 'name="show_manager_link"' not in general
      and 'Other settings' not in general and 'Replies' in general and 'Clear out old records' not in general
      and 'Clear out old records' in html[html.index('id="tab-system"'):])
# 2026-10-22: admins type the tactical call on the card and it is written to Pat (test_manager_20261022.py).
check('Station on duty: an admin gets a tactical call box (written to Pat, 2026-10-22)', 'name="tactical_call"' in general)
waiting_tab = html[html.index('id="tab-waiting"'):html.index('id="tab-sent"')]
sent_tab = html[html.index('id="tab-sent"'):html.index('id="tab-wiki"')]
check('Public Messages holds only the settings: precedence and filing, no message list, no log',
      'name="public_mode"' in public and 'name="precedence"' in public
      and 'Public Health and Welfare Forms' in public
      and 'Latest public messages' not in public and 'Message log' not in public)
check('and the batch_via_pat switch is gone', 'name="batch_via_pat"' not in html)
check('Waiting to Send is two groups of outgoing messages', 'Messages from Served Agency link' in waiting_tab
      and 'Messages from Public Health and Welfare Link' in waiting_tab and 'out-toggle' not in waiting_tab)
check('Sent Messages holds the message log and the ICS-309', 'Message history' in sent_tab and 'ICS-309' in sent_tab)
check('Served Agency Messages holds the form chooser inline',
      'Served agency forms' in agency and 'Choose which forms are shown' in agency
      and 'action="/admin/manage_forms"' in agency and 'name="back" value="manager"' in agency)
check('and no longer the counts, the All submissions link or the forms-list button',
      'submissions on record' not in agency and 'Open the forms list' not in agency
      and 'messages waiting to be sent' not in agency.lower())
check('Offline Resources holds the whole offline library, not just a button to it',
      'Offline Resources' in wiki and 'Kiwix ZIMs installed' in wiki and 'Check for updates' in wiki)
check('with the four storage tiles and no "not checked yet" tile',
      all(t in wiki for t in ('Hard Drive Size', 'in Zim Files', 'in File Browser', 'free on the disk')))
check('and the ZIM maker card, marked Planned', 'ZIM maker' in wiki or 'Make a ZIM' in wiki)
check('General has the Winlink standard forms, with the installed version, update and Check now',
      'Winlink standard forms' in general and 'Installed version' in general
      and 'action="/admin/check_standard_forms"' in general)
def _no_internet():
    raise app_module.urllib.error.URLError('no route to host')
_saved_fetch = app_module._fetch_latest_forms_info
app_module._fetch_latest_forms_info = _no_internet
resp = client.post('/admin/update_standard_forms', data={'back': 'manager'})
check('updating from General comes back to General', resp.status_code == 302
      and resp.headers['Location'].endswith('/manager?tab=general'), resp.headers.get('Location'))
page = client.get(resp.headers['Location']).get_data(as_text=True)
check('and says plainly when there is no internet', 'Failed to download Standard Forms' in page)
resp = client.post('/admin/update_standard_forms')
check('from the forms list it still returns to the forms list', resp.headers['Location'].endswith('/'),
      resp.headers.get('Location'))
client.get('/')
app_module._fetch_latest_forms_info = _saved_fetch
for key, label in (('public', 'Public Messages'), ('agency', 'Served Agency Messages'),
                   ('waiting', 'Waiting to Send'), ('sent', 'Sent Messages'), ('wiki', 'Offline Resources'),
                   ('updates', 'Shelter Feed')):
    page = client.get('/manager?tab=' + key).get_data(as_text=True)
    check('?tab=%s opens on %s' % (key, label), lit_tab(page) == label and shown_pane(page) == [key],
          (lit_tab(page), shown_pane(page)))
page = client.get('/manager?tab=nonsense').get_data(as_text=True)
check('an unknown tab falls back to General', lit_tab(page) == 'General' and shown_pane(page) == ['general'])
resp = client.post('/manager', data={'section': 'public', 'public_mode': 'single'})
check('saving the mode comes back to the Public Messages tab',
      resp.status_code == 302 and resp.headers['Location'].endswith('/manager?tab=public'),
      resp.headers.get('Location'))
for path, label in (('/rri/console', 'Public Messages'), ('/manager/ics309', 'Public Messages'),
                    ('/files', 'Waiting to Send'), ('/submissions', 'Served Agency Messages'),
                    ('/admin/manage_forms', 'Served Agency Messages'), ('/manager/library', 'Offline Resources')):
    page = client.get(path).get_data(as_text=True)
    check('%s carries the tab bar with %s lit' % (path, label), lit_tab(page) == label, lit_tab(page))
page = client.get('/').get_data(as_text=True)
check('the forms list, which the public also sees, has no manager tab bar', 'id="managerTabs"' not in page)
check('the top menu is down to Forms and Manager',
      '>Forms<' in page and 'Manager' in page and 'Messages Waiting to be sent' not in page
      and 'Manage Forms' not in page and '>Submissions<' not in page)

print('\n--- "Back" from a message ---')
public_view = re.search(r'href="([^"]*/manager/view/public/[^"]+)"[^>]*>View</a>', waiting_tab)
check('View on the Waiting to Send tab opens the real form and remembers where it was opened',
      public_view is not None and urllib.parse.unquote(public_view.group(1).split('back=')[-1]) == '/manager?tab=waiting',   # Werkzeug 3 leaves '/' unescaped (5 Nov 2026)
      public_view and public_view.group(1))
page = client.get('/submission/' + records()[0] + '?from=waiting').get_data(as_text=True)
check('from there, Back returns to the Waiting to Send tab, not the old list',
      'Back to Waiting to Send' in page and 'href="/manager?tab=waiting"' in page
      and lit_tab(page) == 'Waiting to Send' and 'Back to List' not in page, lit_tab(page))
page = client.get('/submission/' + records()[0] + '?from=public').get_data(as_text=True)
check('an old link from the Public Messages tab also goes back to Waiting to Send',
      'Back to Waiting to Send' in page)
page = client.get('/submission/' + records()[0]).get_data(as_text=True)
check('opened from All submissions, Back returns to that list',
      'Back to All Submissions' in page and 'href="/submissions"' in page
      and lit_tab(page) == 'Served Agency Messages', lit_tab(page))
page = client.get('/submission/' + records()[0] + '?from=http://evil.example/').get_data(as_text=True)
check('Back never points anywhere but those two pages', 'evil.example' not in page and 'href="/submissions"' in page)

client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
page = client.get('/manager?tab=agency').get_data(as_text=True)
agency = page[page.index('id="tab-agency"'):page.index('id="tab-waiting"')]
check('an operator sees the tabs, without the admin-only links',
      lit_tab(page) == 'Served Agency Messages' and 'Served agency forms' in agency
      and '/admin/manage_forms' not in agency and '/submissions"' not in agency)
client.get('/logout')
page = client.get('/').get_data(as_text=True)
check('logged out, there is no tab bar and no Manager menu', 'id="managerTabs"' not in page and 'bi-sliders' not in page)
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})

print('\n--- Waiting to Send and Sent Messages ---')
def pane(page, key):
    start = page.index('id="tab-%s"' % key)
    end = page.find('<div class="tab-pane', start + 10)
    return page[start:end if end != -1 else len(page)]

with open(os.path.join(pat.data_dir, 'config.json'), 'w') as f:
    json.dump({'mycall': 'XXFFDD', 'secure_login_password': 'never-show-this-pw'}, f)
for mid in pat.waiting():           # start from an empty outbox
    os.replace(os.path.join(pat._box('out'), mid + '.b2f'), os.path.join(pat._box('archive'), mid + '.b2f'))
set_mode('single')
file_message(name='Waiting Single', city='Concord', state='NH', zip='03301')
single_seq = last_record()['seq']
mid_agency = pat.write_b2f('ICS-213 test from the EOC', 'FORMSERVER', 'Served agency test')
set_mode('batch')
file_message(name='Queue One')
file_message(name='Queue Two')
queued = [r['seq'] for r in store().list(PENDING)]
page = client.get('/manager?tab=waiting').get_data(as_text=True)
waiting_html = pane(page, 'waiting')
agency_part = waiting_html[:waiting_html.index('Messages from Public Health and Welfare Link')]
public_part = waiting_html[waiting_html.index('Messages from Public Health and Welfare Link'):]
check('Waiting to Send lists the single message in the Winlink outbox, by number and addressee',
      'In the Winlink outbox, one at a time (1)' in public_part
      and re.search(r'<td data-sort="%d">%d</td>(?:(?!</tr>).)*Waiting Single' % (single_seq, single_seq), public_part, re.S) is not None,   # one shared layout since 2026-10-29
      public_part[:3000])
check('and the served-agency form waiting in Pat, in the served-agency group', 'ICS-213 test from the EOC' in agency_part
      and 'not from a waiting form (1)' in agency_part)
check('and the public messages still waiting for a batch file, with their numbers',
      'Queued for batch: W' in public_part and '2 of ' in public_part
      and all(('<td data-sort="%d">%d</td>' % (n, n)) in public_part for n in queued) and len(queued) == 2, queued)
check('with a way to the Batch console', '/rri/console' in waiting_html)
check('with nothing saved, the served-agency group says so', 'No served-agency forms waiting to download' in agency_part)
SAVED = app.config['SUBMISSIONS_FOLDER']
with open(os.path.join(SAVED, 'ICS213_shelter_A.txt'), 'w') as f:
    f.write('To: FORMSERVER\nSubject: ICS-213 Water needed at Shelter A\n\nTest body\n')
page = client.get('/manager?tab=waiting').get_data(as_text=True)
waiting_html = pane(page, 'waiting')
check('a served-agency message saved for download is listed on Waiting to Send, by its subject',
      'ICS-213 Water needed at Shelter A' in waiting_html and 'ICS213_shelter_A.txt' in waiting_html
      and '/download/ICS213_shelter_A.txt' in waiting_html and '/download_all' in waiting_html)
resp = client.get('/download/ICS213_shelter_A.txt')
check('24 Nov: a plain link only asks first (nothing moves on a GET)', resp.status_code == 200
      and b'method="POST"' in resp.data and b'Water needed' not in resp.data
      and 'ICS213_shelter_A.txt' in pane(client.get('/manager?tab=waiting').get_data(as_text=True), 'waiting'))
check('24 Nov: the Download buttons are POST forms, not links',
      'href="/download/' not in waiting_html and 'href="/download_all' not in waiting_html)
resp = client.get('/download/..')
check('24 Nov: an odd file name is refused', resp.status_code in (302, 404))
resp = client.post('/download/ICS213_shelter_A.txt')
check('downloading it hands over the file', resp.status_code == 200 and b'Water needed' in resp.data)
page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('and it leaves Waiting to Send', 'ICS213_shelter_A.txt' not in pane(page, 'waiting'))
page = client.get('/manager?tab=sent').get_data(as_text=True)
check('for Sent Messages, as downloaded by hand with the login that took it',
      re.search(r'ICS213_shelter_A[\s\S]{0,1500}Downloaded by hand by admin', pane(page, 'sent')) is not None)
general = pane(page, 'general')
check("General shows the call sign Pat itself sends as, read from Pat's settings", 'Pat sends as <code>XXFFDD</code>' in general)
check("and nothing else from that file ever reaches the page", 'never-show-this-pw' not in page)

os.makedirs(os.path.join(pat.data_dir, 'mailbox', 'OLDCALL', 'out'), exist_ok=True)
with open(os.path.join(pat.data_dir, 'mailbox', 'OLDCALL', 'out', 'STRANDED0001.b2f'), 'w') as f:
    f.write('Mid: STRANDED0001\r\nSubject: left behind\r\n\r\nold')
page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('a message left under an old call sign is pointed out', 'OLDCALL, a call sign Pat no longer uses' in page)
shutil.rmtree(os.path.join(pat.data_dir, 'mailbox', 'OLDCALL'))

pat.fail = True
page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('with Pat down, the page still loads and both cards say so in their header (note 30, 2026-10-29)',
      'Pat is not answering, so what is in the Winlink outbox cannot be listed' in page
      and pane(page, 'waiting').count('pat-down') == 2 and 'alert alert-danger py-2 small"><i class="bi bi-exclamation-triangle"></i>\n  Pat is not answering' not in page)
pat.fail = False

taken = pat.pickup('W6SNT')
run_pass()
page = client.get('/manager?tab=sent').get_data(as_text=True)
sent_html = pane(page, 'sent')
check('Sent Messages lists what W6SNT collected, newest first',
      sent_html.index('W6SNT') < sent_html.index('W6OPR') if 'W6OPR' in sent_html else 'W6SNT' in sent_html)
check('the single message by number and addressee',
      ('<strong>Message %d</strong> <span class="small text-muted">for Waiting Single (Concord NH)' % single_seq) in sent_html)
check('the served-agency form as other traffic', 'ICS-213 test from the EOC' in sent_html)
check('batch files collected over Winlink, with their message numbers',
      re.search(r'batch file KJ6TTN_\S+', sent_html, re.I) is not None and 'Sent to W6SNT over Winlink' in sent_html)
check('and batch files downloaded by hand, with who took them', 'Downloaded by hand' in sent_html)
check('it says how many there are', re.search(r'Showing \d+ of \d+ messages', sent_html) is not None)
page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('once collected, they are no longer waiting',
      ('Message %d for Waiting Single' % single_seq) not in pane(page, 'waiting'))
saved_dir = app.config['PAT_DATA_DIR']
app.config['PAT_DATA_DIR'] = ''
page = client.get('/manager?tab=sent').get_data(as_text=True)
check("without Pat's data folder, Sent Messages says why it is empty", 'pickups over Winlink are not being logged' in page)
app.config['PAT_DATA_DIR'] = saved_dir
with app.app_context():
    import rri_batch as _rb
    store_obj = store()
    with store_obj.queue_lock():
        for r in store_obj.list(PENDING):
            store_obj.move(r, REVIEW)
    for r in store_obj.list(REVIEW):
        os.remove(store_obj._queue_path(REVIEW, r['id']))
set_mode('single')


print('\n--- precedence and batch size on the General tab ---')
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
html = client.get('/manager').get_data(as_text=True)
check('an operator sees the precedence, greyed out',
      'id="precedence" name="precedence" disabled' in html, re.findall(r'<select[^>]*id="precedence"[^>]*>', html))
client.post('/manager', data={'section': 'precedence', 'precedence': 'EMERGENCY', 'batch_size': '50'})
with app.app_context():
    check('and cannot change it', manager_settings.load()['precedence'] == 'W'
          and manager_settings.load()['batch_size'] == 10, manager_settings.load())
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
html = client.get('/manager').get_data(as_text=True)
options = re.findall(r'<option value="([^"]+)" data-help', html)
check("the choices, most used first: only the ones the RRI Welfare Radiogram offers (no C)",
      options == ['TEST W', 'TEST P', 'W', 'P', 'EMERGENCY', 'R'], options)
check('no TEST R or TEST EMERGENCY', 'TEST R' not in html and 'TEST EMERGENCY' not in html)
check('C (Certified) is not offered: the form does not have it', '<option value="C"' not in html)
check('one help line, for the choice selected', 'id="precedenceHelp">Real event. &#34;I am safe&#34;' in html
      or 'id="precedenceHelp">Real event. "I am safe"' in html, re.findall(r'id="precedenceHelp">[^<]*', html))
check('and a "What do these mean?" list', 'What do these mean?' in html and 'Drills and exercises' in html)
resp = client.post('/manager', data={'section': 'precedence', 'precedence': 'C', 'batch_size': '10'},
                   follow_redirects=True)
with app.app_context():
    check('the server refuses C, even though the page would not offer it',
          manager_settings.load()['precedence'] == 'W' and b'switched off' in resp.data, manager_settings.load())
resp = client.post('/manager', data={'section': 'precedence', 'precedence': 'TEST R', 'batch_size': '10'},
                   follow_redirects=True)
with app.app_context():
    check('and anything not on the list', manager_settings.load()['precedence'] == 'W')
resp = client.post('/manager', data={'section': 'precedence', 'precedence': 'W', 'batch_size': '150'},
                   follow_redirects=True)
with app.app_context():
    check('a batch size outside 5 to 100 is refused', manager_settings.load()['batch_size'] == 10
      and b'whole number from 5 to 100' in resp.data, manager_settings.load())
for bad in ('4', '101', 'ten', '7.5', ''):
    client.post('/manager', data={'section': 'precedence', 'precedence': 'W', 'batch_size': 'other',
                                  'batch_size_other': bad})
    with app.app_context():
        check('"Other" refuses %r' % bad, manager_settings.load()['batch_size'] == 10, manager_settings.load())
resp = client.post('/manager', data={'section': 'precedence', 'precedence': 'W', 'batch_size': 'other',
                                     'batch_size_other': '35'}, follow_redirects=True)
html = resp.get_data(as_text=True)
with app.app_context():
    check('"Other" takes a number from 5 to 100', manager_settings.load()['batch_size'] == 35, manager_settings.load())
check('and the page then shows Other selected with 35 in the box',
      re.search(r'<option value="other" selected>', html) is not None and 'name="batch_size_other"' in html
      and re.search(r'name="batch_size_other"[^>]*value="35"', html, re.S) is not None)
client.post('/manager', data={'section': 'precedence', 'precedence': 'W', 'batch_size': 'other', 'batch_size_other': '5'})
with app.app_context():
    check('5 is allowed', manager_settings.load()['batch_size'] == 5)
    manager_settings.save({'batch_size': 10})
resp = client.post('/manager', data={'section': 'precedence', 'precedence': 'TEST P', 'batch_size': '25'},
                   follow_redirects=True)
html = resp.get_data(as_text=True)
with app.app_context():
    saved = manager_settings.load()
check('an admin sets TEST P and 25', saved['precedence'] == 'TEST P' and saved['batch_size'] == 25, saved)
check('who set it and when are recorded and shown',
      saved['precedence_changed_by'] == 'admin' and saved['precedence_changed_at']
      and 'Last set by admin' in pane(html, 'public'), saved)
check('no test banner (removed 2026-10-13); Waiting to Send shows the setting in the public card header, amber for TEST (2026-10-29)',
      'testPrecedenceBanner' not in html and 'messages go out marked TEST' not in html
      and '>Testing</span>' not in html and 'id="newPrecedence"' in pane(html, 'waiting')
      and 'TEST P, test priority</span>' in pane(html, 'waiting') and 'Change on Public Messages' not in html)   # note 24: indicator only
set_mode('single')
pat_before = len(pat.outbox)
file_message(name='Test Prec')
check('a single message filed now goes out TEST P',
      len(pat.outbox) == pat_before + 1
      and re.search(r'name="subject"\r\n\r\nQTC 1 TEST P BOSTON MA FROM [A-Z ]+\r\n', pat.outbox[-1]) is not None
      and re.search(r'^\d+ TEST P KJ6TTN \d+ LA CA ', re.search(r'name="body"\r\n\r\n(.*?)\r\n--',
                                                               pat.outbox[-1], re.S).group(1), re.M) is not None,
      re.findall(r'name="subject"\r\n\r\n(.*?)\r\n', pat.outbox[-1]))
check('the log records its precedence', log_lines('filed')[-1].get('precedence') == 'TEST P', log_lines('filed')[-1])
resp = client.post('/manager', data={'section': 'precedence', 'precedence': 'W', 'batch_size': '25'},
                   follow_redirects=True)
html = resp.get_data(as_text=True)
check('going from TEST to real reminds the operator to send the Activation Request Message',
      'Activation Request Message' in html, re.findall(r'alert-[a-z]+">[^<]*', html))
resp = client.post('/manager', data={'section': 'precedence', 'precedence': 'P', 'batch_size': '25'},
                   follow_redirects=True)
check('real to real: no reminder', 'Activation Request Message' not in resp.get_data(as_text=True))
with app.app_context():
    allow = manager_settings.load()
    path = os.path.join(manager_settings.data_folder(), 'settings.json')
with open(path, encoding='utf-8') as f:
    raw_settings = json.load(f)
raw_settings['allow_certified'] = True
with open(path, 'w', encoding='utf-8') as f:
    json.dump(raw_settings, f)
html = client.get('/manager').get_data(as_text=True)
check('even with allow_certified, C is not offered while the form does not have it', '<option value="C"' not in html)
client.post('/manager', data={'section': 'precedence', 'precedence': 'C', 'batch_size': '25'})
with app.app_context():
    check('and a posted C is refused', manager_settings.load()['precedence'] != 'C')
raw_settings = json.load(open(path, encoding='utf-8'))
raw_settings['allow_certified'] = False
json.dump(raw_settings, open(path, 'w', encoding='utf-8'))
with app.app_context():
    raw_settings = json.load(open(path, encoding='utf-8')); raw_settings['precedence'] = 'C'
    json.dump(raw_settings, open(path, 'w', encoding='utf-8'))
    check('a C saved earlier by hand falls back to TEST W rather than being used',
          manager_settings.batch_overrides()['precedence'] == 'TEST W', manager_settings.batch_overrides())
    manager_settings.save({'precedence': 'W', 'batch_size': 10})

print('\n--- batch files by precedence, waiting colours ---')
set_mode('batch')
with app.app_context():
    manager_settings.save({'precedence': 'W', 'batch_size': 10})
file_message(name='Prec W Maine', city='Portland', state='ME', zip='04101')
file_message(name='Prec W Wash', city='Seattle', state='WA', zip='98101')
file_message(name='Prec W Mass', city='Boston', state='MA', zip='02108')
with app.app_context():
    manager_settings.save({'precedence': 'TEST W'})
file_message(name='Prec TW One')
s_obj = store()
groups = sorted({r['precedence'] for r in s_obj.list(PENDING)})
check('two precedences waiting', groups == ['TEST W', 'W'], groups)
page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('Waiting to Send lists public messages by precedence',
      'Queued for batch: W</strong>' in page and 'Queued for batch: TEST W</strong>' in page)
check('with the regions in each group', 'RRI-Region1 (2)' in page and 'RRI-Region7 (1)' in page,
      re.findall(r'RRI-Region\d+ \(\d+\)', page))
check('nothing is coloured yet', 'table-warning' not in pane(page, 'waiting') and 'table-danger' not in pane(page, 'waiting'))
badge = client.get('/manager/waiting.json').get_json()
check('the tab badge counts public messages, not yet coloured', badge['count'] >= 4 and badge['level'] == '', badge)
for r in s_obj.list(PENDING):
    if r['addressee']['name'] == 'PREC W MAINE' or r['addressee']['name'] == 'Prec W Maine':
        r['filed_utc'] = (datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=16)).isoformat()
        s_obj.put(r, PENDING)
page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('15 minutes: yellow', 'table-warning' in pane(page, 'waiting'))
badge = client.get('/manager/waiting.json').get_json()
check('the badge goes yellow too', badge['level'] == 'yellow' and badge['oldest'] == '16 min', badge)
for r in s_obj.list(PENDING):
    if r['addressee']['name'] in ('PREC W MAINE', 'Prec W Maine'):
        r['filed_utc'] = (datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=45)).isoformat()
        s_obj.put(r, PENDING)
page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('30 minutes: red', 'table-danger' in pane(page, 'waiting'))
check('the badge goes red', client.get('/manager/waiting.json').get_json()['level'] == 'red')
check('the badge is refreshed by the page itself', "setInterval(refresh, 60000)" in page and 'waitingBadge' in page)
with app.app_context():
    import rri_batch as _rb2
    result = _rb2.tick()
check('and nothing is built because of it', result['batches_built'] == 0 and len(store().list(PENDING)) >= 4, result)
html = client.get('/rri/console').get_data(as_text=True)
check('the Batch console shows the wait in red too', 'oldest waiting 45 min' in html and 'bg-danger' in html,
      re.findall(r'oldest waiting [^<]*', html))
client.post('/rri/console/build', data={'group': 'W'})
built = [b for b in store().list_outbox() if b.get('precedence') == 'W'][-1]
check('Build makes one file for W only', built['precedence'] == 'W' and built['count'] == 3, built)
text = store().read_batch(built['batch_id'])
order = [text.index(n) for n in ('PREC W MASS', 'PREC W MAINE', 'PREC W WASH')]
check('inside the file: by region, then state (MA, ME in Region 1; then WA in Region 7)',
      order == sorted(order), order)
check('line 2 starts with the precedence', all(block.split('\r\n')[1].startswith('W ')
                                              for block in text.strip().split('\r\n\r\n')), text[:200])
client.post('/rri/console/build', data={'group': 'TEST_W'})
built = [b for b in store().list_outbox() if b.get('precedence') == 'TEST W'][-1]
text = store().read_batch(built['batch_id'])
check('TEST W in its own file, line 2 "TEST W"', built['precedence'] == 'TEST W'
      and text.split('\r\n')[1].startswith('TEST W '), text[:120])
with app.app_context():
    manager_settings.save({'precedence': 'W'})
set_mode('single')

resp = client.post('/admin/manage_forms', data={'enabled_forms': []}, follow_redirects=True)
check('visible-forms choice is saved in the data folder too',
      os.path.exists(os.path.join(WORK, 'submissions', 'manager', 'forms_config.json')), resp.status_code)


print('\n--- Manager notes, 2026-10-14: View, Download again, Preview, Print ---')
import glob as _glob
import purge                         # noqa: E402
STD = '/tmp/stdforms-test/x'
for sub, names in (('Radiogram & RRI Forms', ('RRI Welfare Radiogram.html', 'RRI Welfare Radiogram.txt')),
                   ('ICS USA Forms', ('ICS213_Initial.html', 'ICS213_Initial_Viewer.html', 'ICS213 General Message.txt'))):
    os.makedirs(os.path.join(FORMS, sub), exist_ok=True)
    for n in names:
        src = os.path.join(STD, sub, n)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(FORMS, sub, n))
        else:   # a small stand-in, for a machine without the forms library
            with open(os.path.join(FORMS, sub, n), 'w') as f:
                if n.endswith('.txt'):
                    f.write('Form:%s\n' % ','.join(x for x in names if x.endswith('.html')))
                elif 'Viewer' in n:
                    f.write('<html><head></head><body><p>{var Message}</p></body></html>')
                else:
                    f.write('<html><head></head><body><form action="http://x/" method="post">'
                            '<input name="To1"><textarea name="MessageTXT"></textarea>'
                            '<input type="submit"></form></body></html>')
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
set_mode('single')
file_message(name='Viewed Person', city='Reno', state='NV', zip='89501', message_text='All fine here.')
rec_name = records()[-1]
with open(os.path.join(RECORDS, rec_name)) as f:
    check('the public record keeps the whole filed message for View later', 'record' in json.load(f))
page = client.get('/manager/view/public/%s?back=/manager?tab=sent' % rec_name).get_data(as_text=True)
check('View opens the real RRI Welfare Radiogram form', 'RRI Welfare Radiogram' in page or 'MessageTXT' in page)
check('filled in with the message, view only', 'VIEWED PERSON' in page.upper() and 'view only' in page)
check('with Back to where it was opened, Download for Winlink Express and Print',
      'href="/manager?tab=sent"' in page and 'Download for Winlink Express' in page and 'window.print()' in page)
check('and nothing in it can send', not re.search(r'<form[^>]*action="http', page, re.I))
page = client.get('/manager/view/public/%s?back=javascript:alert(1)' % rec_name).get_data(as_text=True)
check('Back never goes to a script or another site', 'javascript:alert' not in page)
page = client.get('/manager/view/public/%s?back=//evil.example/' % rec_name).get_data(as_text=True)
check('nor to another site', 'evil.example' not in page)
resp = client.get('/manager/download/public/' + rec_name)
check('Download again gives the radiogram file to resend', resp.status_code == 200
      and 'attachment' in resp.headers.get('Content-Disposition', '') and b'VIEWED PERSON' in resp.data.upper(),
      resp.status_code)
check('a made-up file name is refused', client.get('/manager/view/public/..%2Fsecret.json').status_code == 404
      and client.get('/manager/view/public/other.json').status_code == 404)

SAVED = app.config['SUBMISSIONS_FOLDER']
agency_name = 'ICS213_Initial-2026-10-15T10-11-12.txt'  # as the form page names it
with open(os.path.join(SAVED, agency_name), 'w') as f:
    json.dump({'Message': 'Cots needed at Shelter B', 'Subject': 'Cots'}, f)
page = client.get('/manager/view/agency/' + agency_name).get_data(as_text=True)
check('View on a served-agency message opens its Winlink viewer page, filled in',
      'Cots needed at Shelter B' in page and 'view only' in page, page[:400])
resp = client.get('/manager/download/agency/' + agency_name)
check('and Download again hands over a copy without marking it collected',
      resp.status_code == 200 and b'Cots needed' in resp.data and os.path.exists(os.path.join(SAVED, agency_name)))
os.remove(os.path.join(SAVED, agency_name))

page = client.get('/manager/form-preview?form=ICS USA Forms/ICS213_Initial.html').get_data(as_text=True)
check('Preview Form shows the blank form, which cannot be filled in or sent',
      'cannot be filled in or sent' in page and not re.search(r'<form[^>]*action="http', page, re.I))
page = client.get('/manager/form-print?form=ICS USA Forms/ICS213_Initial.html').get_data(as_text=True)
check('the print icon opens a blank copy that prints', 'window.print()' in page)
check('a path outside the forms library is refused',
      client.get('/manager/form-preview?form=../../etc/passwd').status_code == 404
      and client.get('/manager/form-print?form=/etc/passwd').status_code == 404)
page = client.get('/manager?tab=agency').get_data(as_text=True)
check('the chooser lists each form with Preview Form and a print icon',
      'Preview Form' in page and '/manager/form-print?form=' in page and 'cat-all' in page)
page = client.get('/manager?tab=sent').get_data(as_text=True)
check('Sent Messages and the log have View links to the real form',
      '/manager/view/' in pane(page, 'sent'))

print('\n--- Manager notes: tactical call from Pat ---')
with open(os.path.join(pat.data_dir, 'config.json'), 'w') as f:
    json.dump({'mycall': 'XXFFDD', 'auxiliary_addresses': ['SIMISHELTER:pw-never-shown']}, f)
page = client.get('/manager').get_data(as_text=True)
check('General shows the tactical call from Pat, never its password',
      'SIMISHELTER' in pane(page, 'general') and 'pw-never-shown' not in page)
client.post('/manager', data={'section': 'station', 'station_call': 'KJ6TTN', 'tactical_call': 'HACKED'})
with app.app_context():
    check('a posted tactical call is not kept in the Manager settings (it goes to Pat only)',
          manager_settings.load().get('tactical_call', '') != 'HACKED')

print('\n--- Manager notes: Winlink standard forms update check ---')
_saved_fetch = app_module._fetch_latest_forms_info
app_module._fetch_latest_forms_info = lambda: {'version': '99.0.0.0'}
with open(os.path.join(FORMS, 'Standard_Forms_Version.dat'), 'w') as f:
    f.write('1.1.22.0')
resp = client.post('/admin/check_standard_forms')
check('Check now comes back to General', resp.headers.get('Location', '').endswith('/manager?tab=general'))
page = client.get('/manager').get_data(as_text=True)
check('and shows "Update X available" with an Install button',
      'Update 99.0.0.0 available' in page and 'Install 99.0.0.0' in page and 'Checked for updates' in page)
def _down():
    raise app_module.urllib.error.URLError('no route')
app_module._fetch_latest_forms_info = _down
client.post('/admin/check_standard_forms')
page = client.get('/manager').get_data(as_text=True)
check('with no internet the last answer is kept', 'Update 99.0.0.0 available' in page)
app_module._fetch_latest_forms_info = _saved_fetch
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
check('an operator cannot run the check', client.post('/admin/check_standard_forms').status_code in (302, 403)
      and 'Install 99' not in client.get('/manager').get_data(as_text=True).split('Winlink standard forms')[1][:2500])
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})

print('\n--- Manager notes: Clear out old records (with preview, 2026-10-15) ---')
with app.app_context():
    st = manager_settings.load()
check('off by default, 6 months, not approved', st['purge_on'] is False and st['purge_every'] == 6
      and st['purge_unit'] == 'months' and st['purge_approved'] == '', st)
for bad in ('0', '-3', 'abc', '5000'):
    client.post('/manager', data={'section': 'purge', 'purge_on': '1', 'purge_every': bad, 'purge_unit': 'days'})
    with app.app_context():
        check('refuses %r' % bad, manager_settings.load()['purge_every'] == 6)
resp = client.post('/manager', data={'section': 'purge', 'purge_on': '1', 'purge_every': '10', 'purge_unit': 'days'},
                   follow_redirects=True)
with app.app_context():
    s_ = manager_settings.load()
check('saves 10 days, switched on', s_['purge_every'] == 10 and s_['purge_unit'] == 'days' and s_['purge_on'], s_)
check('but says nothing is cleared until approved', 'Nothing is cleared until you press' in resp.get_data(as_text=True)
      and 'Waiting for your OK' in resp.get_data(as_text=True))

old = (datetime.now(timezone.utc) - timedelta(days=30))
recent_disk_old = (datetime.now(timezone.utc) - timedelta(days=400)).timestamp()
delivered = []
for e in log_lines('picked_up'):
    if e.get('seq') is not None:
        delivered.append(e['seq'])
    delivered += e.get('seqs') or []
old_done = old_waiting = None
downloaded_seqs = [e.get('seq') for e in log_lines('downloaded')]
for n in records():
    with open(os.path.join(RECORDS, n)) as f:
        seq = json.load(f).get('seq')
    if seq in delivered and old_done is None:
        old_done = n
    elif seq not in delivered and seq not in downloaded_seqs and old_waiting is None:
        old_waiting = n
for n in (old_done, old_waiting):       # dated 30 days ago inside the record
    with open(os.path.join(RECORDS, n)) as f:
        data = json.load(f)
    data['filed_utc'] = old.isoformat()
    with open(os.path.join(RECORDS, n), 'w') as f:
        json.dump(data, f)
# The 2026-10-14 surprise: a recent record whose file carries an old date on disk.
young_done = next(n for n in records() if n != old_done and json.load(open(os.path.join(RECORDS, n))).get('seq') in delivered)
os.utime(os.path.join(RECORDS, young_done), (recent_disk_old, recent_disk_old))
SAVED_DIR = app.config['SUBMISSIONS_FOLDER']
old_dl = old.strftime('%Y%m%d_%H%M%S') + '_downloaded_ICS213_old.json'
with open(os.path.join(SAVED_DIR, old_dl), 'w') as f:
    json.dump({'timestamp': old.replace(tzinfo=None).isoformat(), 'original_filename': 'ICS213_old.txt'}, f)
new_dl = datetime.now().strftime('%Y%m%d_%H%M%S') + '_downloaded_ICS213_new.json'
with open(os.path.join(SAVED_DIR, new_dl), 'w') as f:
    json.dump({'timestamp': datetime.now().isoformat(), 'original_filename': 'ICS213_new.txt'}, f)
os.utime(os.path.join(SAVED_DIR, new_dl), (recent_disk_old, recent_disk_old))
nodate_dl = 'mystery_downloaded_x.json'
with open(os.path.join(SAVED_DIR, nodate_dl), 'w') as f:
    json.dump({'original_filename': 'x.txt'}, f)
os.utime(os.path.join(SAVED_DIR, nodate_dl), (recent_disk_old, recent_disk_old))
sent_dir = os.path.join(app.config['RRI_DATA_ROOT'], 'spool', 'sent')
os.makedirs(sent_dir, exist_ok=True)
old_batch = 'KJ6TTN_%s-0447Z_2msg_aaaaaa.txt' % old.strftime('%Y%m%d')
new_batch = 'KJ6TTN_%s-0447Z_2msg_bbbbbb.txt' % datetime.now(timezone.utc).strftime('%Y%m%d')
for n in (old_batch, new_batch):
    with open(os.path.join(sent_dir, n), 'w') as f:
        f.write('batch')
os.utime(os.path.join(sent_dir, new_batch), (recent_disk_old, recent_disk_old))
pending_before = [r['seq'] for r in store().list(PENDING)]
with app.app_context():
    LOG_PATH = message_log.path()
with open(LOG_PATH, 'r') as f:
    lines = f.readlines()
stale = json.loads(lines[0]); stale['at'] = '2020-01-01T00:00:00Z'
with open(LOG_PATH, 'w') as f:
    f.write(json.dumps(stale) + '\n' + ''.join(lines))

with app.app_context():
    check('switched on but not approved, the daily run does nothing', purge.run() is None)
check('so everything is still there', old_done in records() and os.path.exists(os.path.join(SAVED_DIR, old_dl)))

resp = client.post('/manager', data={'section': 'purge', 'purge_on': '1', 'purge_every': '10', 'purge_unit': 'days',
                                     'action': 'preview'})
check('"Show what would be cleared" goes to the list', resp.status_code == 302 and 'purge_preview=1' in resp.headers['Location'])
page = client.get('/manager?tab=general&purge_preview=1').get_data(as_text=True)
check('the list counts what would go, by the date in each record',
      '1 message log lines' in page and '1 public messages already sent' in page
      and '1 served-agency messages already downloaded' in page and '1 batch files already sent' in page, 
      re.findall(r'<li>[^<]*', page)[:6])
box = page[page.index('id="purgePreview"'):]
box = box[:box.index('</form>')]
check('and names them', old_dl in box and old_batch in box and old_done in box)
check('a recent record with an old date on disk is not listed', young_done not in box and new_dl not in box
      and new_batch not in box, box[:1500])
check('a record with no readable date is not listed', nodate_dl not in box)
check('looking deleted nothing', old_done in records() and os.path.exists(os.path.join(SAVED_DIR, old_dl))
      and os.path.exists(os.path.join(sent_dir, old_batch)))

resp = client.post('/manager', data={'section': 'purge', 'action': 'now', 'confirm': '6 months'}, follow_redirects=True)
check('an approval for a different setting is refused', 'the setting changed' in resp.get_data(as_text=True)
      and old_done in records())
count_before = len(log_lines())
resp = client.post('/manager', data={'section': 'purge', 'action': 'now', 'confirm': '10 days'}, follow_redirects=True)
check('"Yes, clear these now" clears them and says what it cleared',
      'Cleared out records from before' in resp.get_data(as_text=True))
check('the old log line is gone', not any(e.get('at', '').startswith('2020-') for e in log_lines()))
check('a purged line notes it', len(log_lines('purged')) == 1)
check('the old delivered public message is cleared', old_done not in records())
check('an old message not yet sent is kept', old_waiting in records())
check('the recent one with an old disk date is kept', young_done in records())
check('the old downloaded agency record is cleared, the recent and the undated kept',
      not os.path.exists(os.path.join(SAVED_DIR, old_dl)) and os.path.exists(os.path.join(SAVED_DIR, new_dl))
      and os.path.exists(os.path.join(SAVED_DIR, nodate_dl)))
check('the old sent batch is cleared, the recent kept',
      not os.path.exists(os.path.join(sent_dir, old_batch)) and os.path.exists(os.path.join(sent_dir, new_batch)))
check('the queue is untouched', [r['seq'] for r in store().list(PENDING)] == pending_before)
with app.app_context():
    st = manager_settings.load()
    check('it is now approved for 10 days', st['purge_approved'] == '10 days' and purge.approved(st))
    check('and the daily run waits 24 hours after that', purge.run() is None)
page = client.get('/manager').get_data(as_text=True)
check('the card says On', '>On</span>' in pane(page, 'system'))
client.post('/manager', data={'section': 'purge', 'purge_on': '1', 'purge_every': '5', 'purge_unit': 'days'})
with app.app_context():
    st = manager_settings.load()
    check('a new "older than" needs a new look', st['purge_approved'] == '' and not purge.approved(st))
    check('so the daily run does nothing', purge.run(now=datetime.now(timezone.utc) + timedelta(days=2)) is None)
    manager_settings.save({'purge_on': False, 'purge_every': 6, 'purge_unit': 'months'})
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
client.post('/manager', data={'section': 'purge', 'purge_on': '1', 'purge_every': '1', 'purge_unit': 'days'})
resp = client.post('/manager', data={'section': 'purge', 'action': 'now', 'confirm': '6 months'})
with app.app_context():
    check('an operator cannot change it or run it', manager_settings.load()['purge_on'] is False
          and manager_settings.load()['purge_every'] == 6 and young_done in records())
page = client.get('/manager?tab=general&purge_preview=1').get_data(as_text=True)
check('nor see the list', 'id="purgePreview"' not in page)
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})

print('\n--- View on an older public record fills station, place and check ---')
with open(os.path.join(RECORDS, young_done)) as f:
    data = json.load(f)
data.pop('record', None)
with open(os.path.join(RECORDS, young_done), 'w') as f:
    json.dump(data, f)
page = client.get('/manager/view/public/' + young_done).get_data(as_text=True)
lock = re.search(r'var data = (\{.*?\});', page, re.S) or re.search(r'(\{"[^<]*"Callsign"[^<]*\})', page)
check('the locked radiogram is given the station and the check', '"Callsign": "KJ6TTN"' in page
      and re.search(r'"check": "\d+"', page) is not None and '"place": "LA CA"' in page,
      re.findall(r'"(?:Callsign|check|place)": "[^"]*"', page))
check('and the time and date it was filed, in the Time1 and Date boxes',
      re.search(r'"Time1": "\d{4}Z"', page) is not None and re.search(r'"Date": "[A-Z]{3} \d{1,2}"', page) is not None,
      re.findall(r'"(?:Time1|Date)": "[^"]*"', page))
page = client.get('/manager/view/public/' + records()[-1]).get_data(as_text=True)
check('a new record gives the time too', re.search(r'"Time1": "\d{4}Z"', page) is not None)


print('\n--- Recovery Kit card (2026-10-15) ---')
with app.app_context():
    RK = os.path.join(manager_settings.data_folder(), 'recovery')
page = client.get('/manager?tab=wiki').get_data(as_text=True)
check('Offline Resources has the Recovery Kit card, saying the helper has not reported',
      'id="recoveryCard"' in page and 'has not reported in yet' in page and 'href="/recovery/"' in page)
os.makedirs(RK, exist_ok=True)
with open(os.path.join(RK, 'status.json'), 'w') as f:
    json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'running': 'ubuntu',
               'disk': {'kit': 5 * 10 ** 9, 'free': 2 * 10 ** 12, 'reserve': 50 * 10 ** 9},
               'items': {'ubuntu': {'name': 'Ubuntu Desktop', 'category': '1-operating-systems', 'state': 'ok', 'version': '26.04.1', 'bytes': 6 * 10 ** 9},
                         'mt': {'name': 'MikroTik RouterOS 7', 'category': '3-network', 'state': 'failed', 'error': 'download failed (404)'},
                         'win': {'name': 'Windows media', 'category': '1-operating-systems', 'state': 'manual'}},
               'log': ['2026-10-15T12:00:00Z started']}, f)
page = client.get('/manager?tab=wiki').get_data(as_text=True)
card = page[page.index('id="recoveryCard"'):]
check('the card counts what is in the kit, problems and hand items',
      re.search(r'>1</div><div class="small text-muted">in the kit', card) is not None
      and 'download failed (404)' in card and 'Add by hand' in card and '5.0 GB' in card, card[:1500])
check('and shows what it is working on', 'Working on</span> Ubuntu Desktop' in card)
resp = client.post('/manager/recovery/check', data={'item': 'mt'})
with open(os.path.join(RK, 'request.json')) as f:
    req = json.load(f)
check('"Check" writes a request for that item and comes back to the card',
      resp.status_code == 302 and '#recoveryCard' in resp.headers['Location'] and req['item'] == 'mt' and req['by'] == 'admin', req)
os.remove(os.path.join(RK, 'request.json'))
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
client.post('/manager/recovery/check', data={})
check('an operator cannot start a check', not os.path.exists(os.path.join(RK, 'request.json')))
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})

print('\n--- System health and Wi-Fi card (2026-10-15) ---')
with app.app_context():
    NW = os.path.join(manager_settings.data_folder(), 'netwatch')
page = client.get('/manager').get_data(as_text=True)
check('System shows the System health card, saying the monitor has not reported',
      'id="netwatchCard"' in pane(page, 'system') and 'Not reporting yet' in page)
os.makedirs(os.path.join(NW, 'daily'), exist_ok=True)
nowz = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
with open(os.path.join(NW, 'status.json'), 'w') as f:
    json.dump({'at': nowz, 'containers': [{'name': 'nginx', 'state': 'running'}, {'name': 'kiwix_server_stackexchange', 'state': 'restarting'}],
               'pages': [{'path': '/', 'ok': True}, {'path': '/forms/login', 'ok': True}], 'internet': True, 'cert_days': 61.2,
               'temps': {'cpu': 71.0}, 'disk': [{'path': '/aux', 'free': 10 ** 12, 'total': 2 * 10 ** 12}],
               'open_incidents': [{'what': 'kiwix_server_stackexchange keeps restarting (7 restarts)', 'opened': nowz}]}, f)
with open(os.path.join(NW, 'wifi-status.json'), 'w') as f:
    json.dump({'ok': True, 'clients': 23, 'aps': 2, 'dpi': False}, f)
with open(os.path.join(NW, 'incidents.jsonl'), 'w') as f:
    f.write(json.dumps({'id': 'x1', 'event': 'opened', 'what': 'kiwix_server_stackexchange keeps restarting', 'opened': nowz,
                        'evidence': {'explain': [{'cause': 'A library (ZIM) file is damaged.', 'fix': 'Move it out.'}]}}) + '\n')
with open(os.path.join(NW, 'daily', 'health-2026-10-15.md'), 'w') as f:
    f.write('# System health for 2026-10-15\n')
with open(os.path.join(NW, 'report-20261015-210000.md'), 'w') as f:
    f.write('# Report for the project team\n')
page = client.get('/manager').get_data(as_text=True)
card = page[page.index('id="netwatchCard"'):]
card = card[:card.index('id="tab-') if 'id="tab-' in card else len(card)]
check('the card shows the problem, counts, temperature, certificate and the Wi-Fi monitor',
      '1 problem' in card and 'keeps restarting' in card and 'containers running 1/2' in card and '71 &deg;C' in card
      and '61 days' in card and '23 phones on 2 access points' in card and 'traffic identification off' in card, card[:2000])
check('with the likely cause of the incident', 'Likely cause: A library (ZIM) file is damaged.' in card)
resp = client.get('/manager/netwatch/files/report-20261015-210000.md')
check('an admin can download the report', resp.status_code == 200 and b'Report for the project team' in resp.data)
check('and a daily report', client.get('/manager/netwatch/daily/health-2026-10-15.md').status_code == 200)
check('but nothing else from that folder', client.get('/manager/netwatch/files/status.json').status_code == 404
      and client.get('/manager/netwatch/daily/..%2Fstatus.json').status_code == 404)
resp = client.post('/manager/netwatch/report')
check('"Make a Report" leaves a request for netwatch', resp.status_code == 302 and os.path.exists(os.path.join(NW, 'request.json')))
os.remove(os.path.join(NW, 'request.json'))
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
check('an operator cannot download reports or ask for one',
      client.get('/manager/netwatch/files/report-20261015-210000.md').status_code == 302
      and client.post('/manager/netwatch/report').status_code == 302 and not os.path.exists(os.path.join(NW, 'request.json')))
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})

print('\n--- Backups card (2026-10-15) ---')
import io as _io
with app.app_context():
    BKD = os.path.join(manager_settings.data_folder(), 'backup')
page = client.get('/manager').get_data(as_text=True)
check('System shows the Backups card, with no backup yet and the passphrase warning',
      'id="backupCard"' in pane(page, 'system') and 'No backup yet' in page and 'no passphrase' in page)
resp = client.post('/manager/backup/system')
req = json.load(open(os.path.join(BKD, 'request.json')))
check('"System backup" leaves a request for the helper, with who asked',
      resp.status_code == 302 and req['action'] == 'system' and req['by'] == 'admin')
page = client.get('/manager').get_data(as_text=True)
check('and the button waits while it is pending', 'Waiting for the helper to start' in page)
os.remove(os.path.join(BKD, 'request.json'))
os.makedirs(os.path.join(BKD, 'files'), exist_ok=True)
with open(os.path.join(BKD, 'files', 'system-backup-20261016-0500Z.tar.gz'), 'wb') as f:
    f.write(b'fake backup')
with open(os.path.join(BKD, 'status.json'), 'w') as f:
    json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'state': 'idle',
               'backups': [{'name': 'system-backup-20261016-0500Z.tar.gz', 'bytes': 183000000, 'made': '2026-10-16T05:00:00Z',
                            'by': 'admin', 'warnings': ['Could not read host/var/lib/tailscale/x (Permission denied)'],
                            'missing': ['lldpd settings']},
                           {'name': '../../etc/passwd', 'bytes': 1}], 'free': 10 ** 12}, f)
page = client.get('/manager').get_data(as_text=True)
card = page[page.index('id="backupCard"'):]
card = card[:card.index('Network device settings')]
check('the card lists the backup with size, who made it and its warnings',
      '2026-10-16 05:00' in card and '183.0 MB' in card and 'by admin' in card and '1 warning' in card
      and 'Not on this server: lldpd settings' in card and 'passwd' not in card, card[:3000])
check('two choices: System backup (small) and Data backup (large, greyed until the helper sees the drive)',
      'System files only' in card and 'Data backup' in card and 'about 1.5 TB' in card
      and 'title="Plug in a backup drive first"' in card and 'Make a system backup now' not in card)
resp = client.get('/manager/backup/files/system-backup-20261016-0500Z.tar.gz')
check('an admin can download it', resp.status_code == 200 and resp.data == b'fake backup')
check('but nothing else from that folder', client.get('/manager/backup/files/status.json').status_code == 404
      and client.get('/manager/backup/files/..%2Fstatus.json').status_code == 404)
resp = client.post('/manager/backup/unifi', data={'unifi': (_io.BytesIO(b'UNF' * 100), 'network_backup_10.0.unf')},
                   content_type='multipart/form-data')
uf = os.listdir(os.path.join(BKD, 'unifi'))
check('a UniFi settings file can be added; it is renamed by date', resp.status_code == 302 and len(uf) == 1
      and re.match(r'^unifi-\d{8}-\d{6}\.unf$', uf[0]), uf)
client.post('/manager/backup/unifi', data={'unifi': (_io.BytesIO(b'x'), 'photo.jpg')}, content_type='multipart/form-data')
check('anything that is not a .unf file is refused', len(os.listdir(os.path.join(BKD, 'unifi'))) == 1)
page = client.get('/manager').get_data(as_text=True)
check('the card shows the old UniFi file on file', 'Wi-Fi access point or controller' in page and '(.unf, added before 2026-10-16)' in page
      and 'No network device settings file yet' not in page)
# Network device settings (2026-10-16): the UCG Fiber's .unifi was refused before.
def dev(data, filename, **form):
    form.update({'file': (_io.BytesIO(data), filename)})
    return client.post('/manager/backup/device', data=form, content_type='multipart/form-data')
r = dev(b'UNIFI' * 50, '811_6a94fead-47f6-40f0-963b-fe29347bbe5c.unifi', kind='unifi', name='gateway')
uni = os.listdir(os.path.join(BKD, 'devices', 'unifi'))
check('a UniFi console backup (.unifi) is now accepted', r.status_code == 302 and len(uni) == 1
      and re.match(r'^\d{8}-\d{6}__gateway\.unifi$', uni[0]), uni)
check('and is readable only by the owner', oct(os.stat(os.path.join(BKD, 'devices', 'unifi', uni[0])).st_mode)[-3:] == '600')
dev(b'x', 'photo.jpg', kind='unifi', name='gateway')
check('a wrong file type for that device is refused', len(os.listdir(os.path.join(BKD, 'devices', 'unifi'))) == 1)
r = dev(b'AREDN' * 20, 'backup-node.tar.gz', kind='aredn')
# With no name given, the file takes the last word of the type's name: "AREDN node or radio" since 17 Oct (was "AREDN node").
check('an AREDN backup (.tar.gz) is kept in its own place', any(n.endswith('__radio.tar.gz') for n in os.listdir(os.path.join(BKD, 'devices', 'aredn'))),
      os.listdir(os.path.join(BKD, 'devices', 'aredn')))
dev(b'MT' * 20, 'hap.backup', kind='mikrotik', name='hap')
check('a MikroTik .backup is accepted', len(os.listdir(os.path.join(BKD, 'devices', 'mikrotik'))) == 1)
dev(b'cfg', 'sw.cfg', kind='other')
check('"Other" needs a name', not os.path.exists(os.path.join(BKD, 'devices', 'other')) or not os.listdir(os.path.join(BKD, 'devices', 'other')))
dev(b'cfg', 'sw.cfg', kind='other', name='Field kit switch #2')
check('"Other" with a name is kept under that name', any('__field-kit-switch-2.cfg' in n for n in os.listdir(os.path.join(BKD, 'devices', 'other'))))
import time as _t
for i in range(6):
    _t.sleep(1.05)
    dev(b'MT%d' % i, 'hap.rsc', kind='mikrotik', name='hap')
check('only the last 3 of a device are kept (2026-10-18: was 5)', len(os.listdir(os.path.join(BKD, 'devices', 'mikrotik'))) == 3)
big = b'U' * (17 * 1000 * 1000)
r = dev(big, 'big.unifi', kind='unifi', name='gateway')
check('a settings file over 16 MB is taken', r.status_code == 302 and len(os.listdir(os.path.join(BKD, 'devices', 'unifi'))) == 2)
dev(b'x', 'n.unifi', kind='nonsense')
check('an unknown device kind is refused', not os.path.exists(os.path.join(BKD, 'devices', 'nonsense')))
page = client.get('/manager').get_data(as_text=True)
check('the card lists the device files', 'AREDN node' in page and 'Router or gateway' in page and 'field kit switch 2' in page)
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
page = client.get('/manager').get_data(as_text=True)
check('an operator sees only that backups are for admins, and cannot make or download one',
      'only an admin can make or download them' in page and 'backup.make_system' not in page and '/manager/backup/system' not in page
      and client.get('/manager/backup/files/system-backup-20261016-0500Z.tar.gz').status_code == 302
      and client.post('/manager/backup/system').status_code == 302 and not os.path.exists(os.path.join(BKD, 'request.json')))
client.get('/logout')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})

print('\n--- Add a document (2026-10-15) ---')
DOCS = tempfile.mkdtemp()
os.makedirs(os.path.join(DOCS, 'Repair Manuals', 'Generators', 'Honda'))
os.makedirs(os.path.join(DOCS, 'Ham Radio'))
os.makedirs(os.path.join(DOCS, 'Disaster Prep'))
with open(os.path.join(DOCS, 'Ham Radio', 'FT-60 Manual.pdf'), 'wb') as f:
    f.write(b'%PDF-1.4 the radio manual')
os.environ.update({'DOCS_ROOT': DOCS, 'INFO_DOCS_FOLDERS': 'Repair Manuals=Repair Manuals,Ham Radio=Radio,Maps=Maps'})
import hashlib as _hl
with app.app_context():
    DST = os.path.join(manager_settings.data_folder(), 'documents')
os.makedirs(DST, exist_ok=True)
with open(os.path.join(DST, 'hashes.json'), 'w') as f:
    json.dump({'files': {'Ham Radio/FT-60 Manual.pdf': {'sha256': _hl.sha256(b'%PDF-1.4 the radio manual').hexdigest()}}}, f)
page = client.get('/manager').get_data(as_text=True)
check('Offline Resources shows the Add a document card with the public folders only',
      'id="documentsCard"' in page and 'Repair Manuals/Generators/Honda' in page and 'Disaster Prep' not in page)
def up(data, name, **form):
    form.update({'file': (_io.BytesIO(data), name)})
    return client.post('/manager/documents/add', data=form, content_type='multipart/form-data')
r = up(b'%PDF-1.7 honda eu2000i', 'scan_0001.pdf', place='Repair Manuals/Generators/Honda', title='EU2000i Owners Manual')
dst = os.path.join(DOCS, 'Repair Manuals', 'Generators', 'Honda', 'EU2000i Owners Manual.pdf')
check('a PDF is added where chosen, under its title', r.status_code == 302 and os.path.exists(dst) and open(dst, 'rb').read() == b'%PDF-1.7 honda eu2000i')
check('no temporary file is left behind', not [n for n in os.listdir(os.path.dirname(dst)) if n.startswith('.adding-')])
# 2026-10-24: up to 4 documents at once, each under its own name; a 5th is refused.
_many = [(_io.BytesIO(b'%PDF-1.7 manual ' + bytes([65 + i])), 'Manual %d.pdf' % i) for i in range(4)]
client.post('/manager/documents/add', data={'place': 'Ham Radio', 'file': _many}, content_type='multipart/form-data')
check('four documents at once are all added', all(os.path.exists(os.path.join(DOCS, 'Ham Radio', 'Manual %d.pdf' % i)) for i in range(4)),
      os.listdir(os.path.join(DOCS, 'Ham Radio')))
_five = [(_io.BytesIO(b'%PDF-1.7 five ' + bytes([65 + i])), 'Five %d.pdf' % i) for i in range(5)]
client.post('/manager/documents/add', data={'place': 'Ham Radio', 'file': _five}, content_type='multipart/form-data')
check('five at once are refused, none added', not any(n.startswith('Five') for n in os.listdir(os.path.join(DOCS, 'Ham Radio'))))
r = up(b'%PDF-1.7 honda eu2000i', 'copy.pdf', place='Ham Radio', title='Renamed copy')
check('the same document under another name is refused, even in another folder',
      not os.path.exists(os.path.join(DOCS, 'Ham Radio', 'Renamed copy.pdf')))
r = up(b'%PDF-1.4 the radio manual', 'ft60.pdf', place='Repair Manuals')
page = client.get('/manager').get_data(as_text=True)
check('and a copy of a document already on the server (from the fingerprint list) is refused, saying where it is',
      not os.path.exists(os.path.join(DOCS, 'Repair Manuals', 'ft60.pdf')) and 'Ham Radio/FT-60 Manual.pdf' in page)
r = up(b'MZ this is a program', 'setup.pdf', place='Repair Manuals')
check('a file that only pretends to be a PDF is refused', not os.path.exists(os.path.join(DOCS, 'Repair Manuals', 'setup.pdf')))
r = up(b'MZ', 'setup.exe', place='Repair Manuals')
check('programs are refused', not os.path.exists(os.path.join(DOCS, 'Repair Manuals', 'setup.exe')))
r = up(b'%PDF-1.7 other', 'x.pdf', place='Disaster Prep')
check('only the public folders can be chosen', not os.path.exists(os.path.join(DOCS, 'Disaster Prep', 'x.pdf')))
r = up(b'%PDF-1.7 other', 'x.pdf', place='Repair Manuals', new_folder='../../Disaster Prep')
check('a new sub-folder name cannot climb out', not os.path.exists(os.path.join(DOCS, 'Disaster Prep', 'x.pdf'))
      and not os.path.exists(os.path.join(DOCS, '..', 'Disaster Prep')))
r = up(b'\x89PNG\r\n map picture', 'map.png', place='Repair Manuals', new_folder='Toyota')
check('a new sub-folder can be made, and a picture added', os.path.exists(os.path.join(DOCS, 'Repair Manuals', 'Toyota', 'map.png')))
r = up(b'%PDF-1.7 yet another', 'EU2000i Owners Manual.pdf', place='Repair Manuals/Generators/Honda')
check('a different file with a name already in that folder is refused, not overwritten',
      open(dst, 'rb').read() == b'%PDF-1.7 honda eu2000i')
big = b'%PDF-1.7 ' + b'x' * (17 * 1000 * 1000)
r = up(big, 'big.pdf', place='Repair Manuals')
check('a 17 MB manual is taken (over the normal 16 MB limit)', r.status_code == 302 and os.path.getsize(os.path.join(DOCS, 'Repair Manuals', 'big.pdf')) == len(big), r.status_code)
page = client.get('/manager').get_data(as_text=True)
card = page.split('id="documentsCard"')[1].split('id="recoveryCard"')[0]
check('the card lists recent additions and refusals, reason first',
      '<strong>Added</strong>' in card and 'EU2000i Owners Manual.pdf' in card
      and 'Not added: File already exists' in card and 'Not added: Wrong file type' in card
      and 'Not added: File is not what its name says' in card and 'Not added: Same name already in that folder' in card)
check('a refusal shows where the copy already is, shortened, with the full path on hover',
      'Already here as' in card and 'title="Ham Radio/FT-60 Manual.pdf"' in card)
check('and says which copy is kept (the (i) button)', 'id="docRules"' in card and 'An exact copy is always refused' in card)
import documents_view as _dv
check('long folders are shortened in the middle',
      _dv.short_path('Ham Radio/Radio Manuals/Kenwood/Kenwood D-710A/Manuals') == 'Ham Radio › … › Kenwood D-710A › Manuals')
old_row = _dv.describe({'at': '2026-10-16T13:55:00Z', 'by': 'admin', 'name': 'TM-D710AE_IDM_R1.pdf', 'ok': False,
                        'why': 'duplicate of Ham Radio/Radio Manuals/Kenwood/Kenwood D-710A/Manuals/TM-D710A In Depth APRS and Echolink Manual.pdf'})
check('rows logged before today read the same way', old_row['reason_text'] == 'File already exists'
      and old_row['where_file'] == 'TM-D710A In Depth APRS and Echolink Manual.pdf'
      and old_row['where_folder'] == 'Ham Radio › … › Kenwood D-710A › Manuals')
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
r = up(b'%PDF-1.7 operator file', 'op.pdf', place='Maps' if os.path.isdir(os.path.join(DOCS, 'Maps')) else 'Repair Manuals')
check('an operator can add a document', os.path.exists(os.path.join(DOCS, 'Repair Manuals', 'op.pdf')))
client.get('/logout')
r = up(b'%PDF-1.7 stranger', 's.pdf', place='Repair Manuals')
check('someone not logged in cannot', r.status_code == 302 and not os.path.exists(os.path.join(DOCS, 'Repair Manuals', 's.pdf')))
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
print()
if fails:
    print(f'{len(fails)} FAILURE(S):')
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('all checks passed')
