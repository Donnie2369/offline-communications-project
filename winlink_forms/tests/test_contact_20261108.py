"""Contact for this station on the Hub card (8 Nov 2026): asked once, saved here, sent with the next check-in.

    python3 tests/test_contact_20261108.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

GOT = []
MOVE = {}          # 8 Nov 2026: set to make the fake hub answer as after "Move station to a new owner"


class FakeHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0)) or b'{}')
        GOT.append((self.path, body))
        ans = {'ok': True, 'next_checkin_hours': 24, 'errors_received': 0, 'notices': []}
        if self.path == '/api/v1/checkin' and MOVE and body.get('contact_taken') == MOVE.get('at'):
            MOVE.clear()
        if self.path == '/api/v1/checkin' and 'contact' in body:
            ans['contact'] = 'moved' if MOVE else 'saved'
        if self.path == '/api/v1/checkin' and MOVE:
            ans['contact_set'] = dict(MOVE)
        raw = json.dumps(ans).encode()
        self.send_response(200)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


hub = ThreadingHTTPServer(('127.0.0.1', 0), FakeHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
os.environ['HUB_URLS'] = 'http://127.0.0.1:%d' % hub.server_port
import hub_client  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


def checkins():
    return [b for p, b in GOT if p == '/api/v1/checkin']


with app.app_context():
    hf = hub_client.folder()

print('\n--- not joined: no contact part ---')
login()
check('not joined: no note, no contact form', 'hubContactNote' not in page() and 'id="hubContact"' not in page())

print('\n--- an existing joined station is asked once ---')
open(os.path.join(hf, 'station.key'), 'w').write('k' * 64)
json.dump({'station_id': 'st_0123456789abcdef', 'name': 'QTH', 'kind': 'qth', 'channel': 'test',
           'joined_at': '2026-11-01T00:00:00Z', 'next_due': 0}, open(os.path.join(hf, 'state.json'), 'w'))
html = page()
check('the note shows', 'Add contact details so the project can reach you about security fixes' in html)
check('the contact form is on the card', 'id="hubContact"' in html and 'Save contact' in html)
check('every affiliation is offered', 'Relief organization (Red Cross, Salvation Army...)' in html and '<option >Other</option>' in html.replace('<option>', '<option >'))
check('nobody is cut off: Check in now still there', 'Check in now' in html)
with app.app_context():
    hub_client.checkin(app)
check('a check-in with no contact sends none', 'contact' not in checkins()[-1])
login('operator')
check('an operator sees no note and no form', 'hubContactNote' not in page() and 'id="hubContact"' not in page())
login()
client.post('/manager/hub/contact-later')
check('"Not now" hides the note', 'hubContactNote' not in page())
check('... the form stays', 'id="hubContact"' in page())

print('\n--- checks ---')
good = {'name': 'Pat Tester', 'email': 'Pat@Example.org', 'call': 'kj6abc', 'affiliation': 'ARES', 'group': 'Simi ARES',
        'state': 'California', 'news': 'yes'}
r = client.post('/manager/hub/contact', data=dict(good, call=''), follow_redirects=True).get_data(as_text=True)
check('ARES needs a call sign', 'A call sign is needed for ARES' in r)
check('... nothing saved', not os.path.exists(os.path.join(hf, 'contact.json')) or not json.load(open(os.path.join(hf, 'contact.json'))).get('email'))
r = client.post('/manager/hub/contact', data=dict(good, email='nope'), follow_redirects=True).get_data(as_text=True)
check('a bad email is refused', 'email address that works' in r)
r = client.post('/manager/hub/contact', data=dict(good, affiliation='CERT', call=''), follow_redirects=True).get_data(as_text=True)
check('CERT needs no call sign', 'Saved. Goes to the project team with the next check-in' in r)
login('operator')
client.post('/manager/hub/contact', data=dict(good, name='Operator'))
check('an operator cannot change it', json.load(open(os.path.join(hf, 'contact.json')))['name'] == 'Pat Tester')
login()

print('\n--- saved here, sent with the next check-in (works offline) ---')
r = client.post('/manager/hub/contact', data=good, follow_redirects=True).get_data(as_text=True)
check('saved', 'Saved. Goes to the project team with the next check-in' in r)
c = json.load(open(os.path.join(hf, 'contact.json')))
check('kept on the station, cleaned', c['email'] == 'pat@example.org' and c['call'] == 'KJ6ABC' and c['news'] is True)
check('file readable only here', (os.stat(os.path.join(hf, 'contact.json')).st_mode & 0o077) == 0)
check('the card says it goes at the next check-in', 'id="hubContactSaved">Saved. Goes to the project team with the next check-in.' in page())
with app.app_context():
    hub_client.checkin(app)
sent = checkins()[-1]
check('the check-in carries the contact', sent.get('contact', {}).get('email') == 'pat@example.org'
      and sent['contact']['affiliation'] == 'ARES' and sent['contact']['news'] is True)
check('... and still no message content in it', 'messages' in sent and 'events' in sent['messages'] and all(
      set(e) <= {'msg', 'stage', 'at', 'form', 'precedence', 'winlink_id', 'detail'} for e in sent['messages']['events']))
check('marked as sent', json.load(open(os.path.join(hf, 'contact.json'))).get('sent_at'))
check('the card says so: Sent', 'id="hubContactSent">Sent.' in page() and 'hubContactSaved' not in page())
with app.app_context():
    hub_client.checkin(app)
check('the next check-in does not send it again', 'contact' not in checkins()[-1])
client.post('/manager/hub/contact', data=dict(good, affiliation='Other', affiliation_other='Church shelter team', call=''))
with app.app_context():
    hub_client.checkin(app)
check('a change is sent once more', checkins()[-1].get('contact', {}).get('affiliation') == 'Other: Church shelter team')

print('\n--- change the contact email after it was sent (8 Nov 2026) ---')
html = page()
check('the card offers Change contact email', 'id="hubContactChange"' in html and 'Change contact email' in html)
check('... and the button says Save changes', 'Save changes' in html)
r = client.post('/manager/hub/contact', data=dict(good, email='pat.new@example.org'), follow_redirects=True).get_data(as_text=True)
check('a new email is saved', json.load(open(os.path.join(hf, 'contact.json')))['email'] == 'pat.new@example.org')
check('the card says Saved, goes with the next check-in', 'hubContactSaved' in page() and 'hubContactSent' not in page())
with app.app_context():
    hub_client.checkin(app)
check('the next check-in carries the new email', checkins()[-1].get('contact', {}).get('email') == 'pat.new@example.org')
check('the card says Sent', 'hubContactSent' in page())
login('operator')
client.post('/manager/hub/contact', data=dict(good, email='op@example.org'))
check('an operator cannot change the email', json.load(open(os.path.join(hf, 'contact.json')))['email'] == 'pat.new@example.org')
login()

print('\n--- moved to a new owner on the hub (8 Nov 2026) ---')
client.post('/manager/hub/contact', data=dict(good, email='typed.before@example.org'))   # an old change not sent yet
MOVE.update(name='Sam New', email='sam@example.org', call='KK6ABC', affiliation='Other: Church shelter team', group='Simi ARES',
            state='California', news=False, at='2026-11-08T12:00:00Z')
with app.app_context():
    hub_client.checkin(app)
c = json.load(open(os.path.join(hf, 'contact.json')))
check('the hub\'s new contact replaces the one here', c['name'] == 'Sam New' and c['email'] == 'sam@example.org' and c['call'] == 'KK6ABC')
check('... with its affiliation read back', c['affiliation'] == 'Other' and c['other'] == 'Church shelter team' and c['news'] is False)
with app.app_context():
    check('... and is not sent back as a change', hub_client.contact_payload() is None)
html = page()
check('the card shows the new owner, Sent', 'Sam New (sam@example.org)' in html and 'hubContactSent' in html)
check('the card says the station was moved', 'id="hubContactMoved"' in html and 'moved this station to a new owner' in html)
with app.app_context():
    hub_client.checkin(app)
check('the next check-in says the new contact was taken', checkins()[-1].get('contact_taken') == '2026-11-08T12:00:00Z' and 'contact' not in checkins()[-1])
check('... and the hub stops sending it', not MOVE)
with app.app_context():
    hub_client.checkin(app)
check('then it stops saying so', 'contact_taken' not in checkins()[-1])
check('the contact stays the new owner\'s', json.load(open(os.path.join(hf, 'contact.json')))['email'] == 'sam@example.org')

os.remove(os.path.join(hf, 'station.key'))
os.remove(os.path.join(hf, 'state.json'))
if fails:
    print('\n%d FAILED' % len(fails))
    sys.exit(1)
print('\nALL PASSED')
