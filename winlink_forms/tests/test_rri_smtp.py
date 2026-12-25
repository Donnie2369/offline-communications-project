"""Exercise the SMTP delivery route: intake straight into a BPQ mail server.

Runs against a throwaway SMTP server standing in for BPQMail, so it checks what
we actually put on the wire -- the NTS envelope address, the subject a traffic
handler sees, and the radiogram body -- without needing BPQ installed.

    python3 tests/test_rri_smtp.py
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)

import os
import re
import shutil
import socket
import sys
import tempfile
import threading

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP_ROOT)


# --- a minimal SMTP server -------------------------------------------------

class FakeBPQ(threading.Thread):
    """Just enough SMTP to accept a message and remember it.

    Can be told to refuse everything, which is how the "BPQ is down" case is
    tested: the message must stay queued rather than be marked as sent.
    """

    daemon = True

    def __init__(self, refuse=False):
        super().__init__()
        self.refuse = refuse
        self.received = []
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self._stop = False

    def run(self):
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        f = conn.makefile('rwb')

        def say(line):
            f.write((line + '\r\n').encode()); f.flush()

        say('220 fake-bpq ESMTP')
        envelope = {'to': [], 'from': None, 'data': ''}
        while True:
            line = f.readline().decode('utf-8', 'replace').strip()
            if not line:
                break
            upper = line.upper()
            if upper.startswith(('HELO', 'EHLO')):
                say('250 fake-bpq')
            elif upper.startswith('MAIL FROM'):
                if self.refuse:
                    say('550 no mail accepted'); continue
                envelope['from'] = re.search(r'<(.*)>', line).group(1)
                say('250 OK')
            elif upper.startswith('RCPT TO'):
                if self.refuse:
                    say('550 no mail accepted'); continue
                envelope['to'].append(re.search(r'<(.*)>', line).group(1))
                say('250 OK')
            elif upper == 'DATA':
                say('354 go ahead')
                body = []
                while True:
                    dline = f.readline().decode('utf-8', 'replace')
                    if dline.rstrip('\r\n') == '.':
                        break
                    body.append(dline)
                envelope['data'] = ''.join(body)
                self.received.append(dict(envelope))
                envelope = {'to': [], 'from': None, 'data': ''}
                say('250 queued')
            elif upper == 'QUIT':
                say('221 bye'); break
            elif upper == 'RSET':
                say('250 OK')
            else:
                say('250 OK')
        conn.close()

    def stop(self):
        self._stop = True
        # On Linux a plain close() leaves a listener that is blocked in accept() still
        # taking connections, so "BPQ down" was not really down.  shutdown() first.
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


# --- harness ---------------------------------------------------------------

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail and not cond else ''))
    if not cond:
        fails.append(label)


def make_app(root, smtp_port, delivery='smtp'):
    os.environ.update(
        RRI_DATA_ROOT=root, RRI_STATION_CALL='KJ7ABC', RRI_ORIGIN_PLACE='SEATTLE WA',
        RRI_DELIVERY=delivery, RRI_BPQ_SMTP_HOST='127.0.0.1',
        RRI_BPQ_SMTP_PORT=str(smtp_port), RRI_BPQ_FROM='kj7abc@localhost',
        RRI_TICK_SECONDS='0',
    )
    for module in ('rri_batch', 'rri_bpq', 'rri_radiogram', 'rri_routing', 'rri_store'):
        sys.modules.pop(module, None)
    from flask import Flask
    import rri_batch

    app = Flask(__name__,
                template_folder=os.path.join(APP_ROOT, 'templates'),
                static_folder=os.path.join(APP_ROOT, 'static'))
    app.secret_key = 'test'
    app.config['PAT_DEFAULT_SENDER'] = ''
    app.config['PAT_ORIGIN_PLACE'] = ''
    rri_batch.configure(app)
    app.register_blueprint(rri_batch.rri_batch_bp)
    import guide_view  # base.html links to the user guide (added 28 Oct 2026)
    app.register_blueprint(guide_view.guide_bp)
    for name in ('index', 'login', 'logout', 'list_files', 'list_submissions', 'manage_forms',
                 'manager'):
        app.add_url_rule(f'/{name}', name, lambda: name)
    return app


def file_message(client, **kw):
    data = dict(name='ANN BROWN', city='BOSTON', state='MA', zip='02108',
                phone='617 555 0101',
                message_text='I am safe and well. Will contact you when able.',
                signature='LEE JONES')
    data.update(kw)
    return client.post('/rri/send', data=data)


ROOT = tempfile.mkdtemp(prefix='rri-smtp-')

print('\n--- a message filed with BPQ up ---')
bpq = FakeBPQ()
bpq.start()
app = make_app(ROOT, bpq.port)
client = app.test_client()

resp = file_message(client)
check('intake accepted', resp.status_code == 200, resp.status_code)
check('BPQ received exactly one message', len(bpq.received) == 1, len(bpq.received))

if bpq.received:
    env = bpq.received[0]
    # SMTP is CRLF on the wire; compare against LF so the patterns below read
    # normally.
    env['data'] = env['data'].replace('\r\n', '\n')
    print('\n' + '\n'.join('    | ' + l for l in env['data'].strip().splitlines()) + '\n')
    check('envelope recipient is the NTS mailbox', env['to'] == ['02108@ntsma.nts'], env['to'])
    check('envelope sender is the station', env['from'] == 'kj7abc@localhost', env['from'])
    check('subject is a QTC line',
          re.search(r'^Subject: QTC 1 W BOSTON MA 02108$', env['data'], re.M) is not None,
          [l for l in env['data'].splitlines() if l.startswith('Subject')])
    body = env['data'].split('\n\n', 1)[1]
    check('preamble carries call, check, place and date',
          re.search(r'^1 W KJ7ABC \d+ SEATTLE WA \d{4}Z [A-Z]{3} \d+', body, re.M) is not None,
          body.splitlines()[0])
    check('addressee block present', 'ANN BROWN' in body and 'BOSTON MA 02108' in body)
    check('two BT delimiters', body.count('BT') == 2, body.count('BT'))
    check('ends AR', body.strip().endswith('AR'), body.strip()[-20:])
    check('no ST/EX: those are BBS terminal commands, not message text',
          'ST ' not in body and '/EX' not in body, body)
    check('check matches the groups between the BTs',
          int(re.search(r'^1 W KJ7ABC (\d+) ', body, re.M).group(1))
          == len(' '.join(body.split('BT')[1].split()).split()),
          body)

from rri_store import BATCHED, PENDING, REVIEW, Store
store = Store(ROOT)
check('nothing left pending', len(store.list(PENDING)) == 0, len(store.list(PENDING)))
check('record marked delivered', len(store.list(BATCHED)) == 1
      and store.list(BATCHED)[0].get('delivered', {}).get('via') == 'smtp',
      store.list(BATCHED))
check('no batch files built on this route', len(store.list_outbox()) == 0, len(store.list_outbox()))

print('\n--- BPQ down ---')
bpq.stop()
resp = file_message(client, name='SAM LEE')
check('sender is still told the message is queued',
      resp.status_code == 200 and b'in the queue' in resp.data, resp.status_code)
check('message stays pending rather than being marked sent',
      len(store.list(PENDING)) == 1, len(store.list(PENDING)))

print('\n--- BPQ refuses the message ---')
refusing = FakeBPQ(refuse=True)
refusing.start()
ROOT2 = tempfile.mkdtemp(prefix='rri-smtp2-')
app2 = make_app(ROOT2, refusing.port)
client2 = app2.test_client()
file_message(client2, name='REFUSED PERSON')
store2 = Store(ROOT2)
check('a refused message is not marked delivered',
      len(store2.list(PENDING)) == 1 and len(store2.list(BATCHED)) == 0,
      (len(store2.list(PENDING)), len(store2.list(BATCHED))))
refusing.stop()

print('\n--- retry once BPQ is back ---')
recovered = FakeBPQ()
recovered.start()
app3 = make_app(ROOT, recovered.port)
client3 = app3.test_client()
with client3.session_transaction() as sess:
    sess['logged_in'] = True
    sess['username'] = 'tester'
resp = client3.post('/rri/console/deliver', follow_redirects=True)
check('operator can push the stuck queue', len(recovered.received) == 1, len(recovered.received))
check('queue drains on retry', len(store.list(PENDING)) == 0, len(store.list(PENDING)))
check('recovered message is the one that failed',
      recovered.received and 'SAM LEE' in recovered.received[0]['data'],
      recovered.received)

print('\n--- a province with no liaison region ---')
before = len(recovered.received)
file_message(client3, name='PAT SMITH', city='WHITEHORSE', state='YT', zip='Y1A1C3')
check('goes out rather than waiting for an operator',
      len(recovered.received) == before + 1 and not store.list(REVIEW),
      (len(recovered.received) - before, len(store.list(REVIEW))))
check('addressed from the province code, six characters, no space',
      recovered.received[-1]['to'] == ['y1a1c3@ntsyt.nts'], recovered.received[-1]['to'])

print('\n--- console reflects the route ---')
resp = client3.get('/rri/console')
check('console renders in smtp mode', resp.status_code == 200, resp.status_code)
check('console names BPQ as the destination', b'handing messages to BPQ' in resp.data)
check('no batch outbox section on this route', b'waiting for the radio station' not in resp.data)

print('\n--- bad configuration is refused at startup ---')
try:
    make_app(ROOT, recovered.port, delivery='nonsense')
    check('invalid RRI_DELIVERY rejected', False, 'app started anyway')
except RuntimeError as e:
    check('invalid RRI_DELIVERY rejected', 'RRI_DELIVERY' in str(e), str(e))

recovered.stop()
shutil.rmtree(ROOT, ignore_errors=True)
shutil.rmtree(ROOT2, ignore_errors=True)

print()
if fails:
    print(f'{len(fails)} FAILURE(S):')
    for f in fails:
        print(f'  - {f}')
else:
    print('all checks passed')
sys.exit(1 if fails else 0)
