"""A copied card asks for its own join code (8 Nov 2026): the Hub card and a line at the top say the station is a copy,
a short form (never the parent's name or email) sends a sign-up request tied to the copy's own serial (at once, or with
the next check-in when there is no internet), and "I have my join code" joins it as its own station, setting the old
shared key aside.

    python3 tests/test_copy_20261108.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

GOT = []
EXTRA = {}          # what the pretend hub adds to its next check-in or report answers
HUB = {'signup': 'ok', 'register': 'ok', 'state': 'waiting'}


class FakeHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, ans):
        raw = json.dumps(ans).encode()
        self.send_response(code)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0)) or b'{}')
        GOT.append((self.path, body, self.headers.get('Authorization', '')))
        if self.path == '/api/v1/signup-request':
            if HUB['signup'] == 'away':
                return self._send(503, {'ok': False, 'error': 'hub away'})
            if HUB['signup'] == 'refuse':
                return self._send(400, {'ok': False, 'error': 'Type your name.', 'signup_request': {'ref': body.get('ref'), 'state': 'refused'}})
            return self._send(200, {'ok': True, 'signup_request': {'ref': body.get('ref'), 'state': HUB['state']}})
        if self.path == '/api/v1/register':
            if HUB['register'] == 'refuse':
                return self._send(403, {'ok': False, 'error': 'code not valid (used, expired or mistyped)'})
            return self._send(200, {'ok': True, 'station_id': 'st_fedcba9876543210', 'key': 'n' * 64, 'channel': 'stable'})
        ans = {'ok': True, 'next_checkin_hours': 24, 'errors_received': 0, 'notices': []}
        if 'origin' in body:
            ans['origin'] = 'saved'
        for k in ('signup_request', 'signup_check'):
            if k in body:
                ans['signup_request'] = {'ref': body[k]['ref'], 'state': HUB['state']}
        ans.update(EXTRA)
        self._send(200, ans)


hub = ThreadingHTTPServer(('127.0.0.1', 0), FakeHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
os.environ['HUB_URLS'] = 'http://127.0.0.1:%d' % hub.server_port
MID = tempfile.mkdtemp(prefix='machine-id-')
open(os.path.join(MID, 'serial-number'), 'w').write('10000000b2c3d4e5\n')
os.environ['MACHINE_ID_FILES'] = os.path.join(MID, 'serial-number')
import hub_client  # noqa: E402
import copy_station  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


def part(html, ident):
    """The HTML of one form or block, from its id to its closing tag."""
    i = html.find('id="%s"' % ident)
    return html[i:html.find('</form>', i)] if i >= 0 else ''


def sent(path):
    return [b for p, b, _ in GOT if p == path]


def due_now():
    with app.app_context():
        st = hub_client.state()
        st['next_due'] = 0
        hub_client._save(st)


with app.app_context():
    hf = hub_client.folder()
for n in os.listdir(hf):
    p = os.path.join(hf, n)
    __import__("shutil").rmtree(p) if os.path.isdir(p) else os.remove(p)

print('\n--- a joined station whose card was copied: the hub tells it so ---')
open(os.path.join(hf, 'station.key'), 'w').write('k' * 64)
json.dump({'station_id': 'st_0123456789abcdef', 'name': 'Simi Pi', 'kind': 'pi', 'channel': 'test',
           'joined_at': '2026-11-01T00:00:00Z', 'next_due': 0}, open(os.path.join(hf, 'state.json'), 'w'))
json.dump({'name': 'Parent Person', 'email': 'parent@example.org', 'call': 'KJ6AAA', 'affiliation': 'ARES', 'other': '',
           'group': 'Simi ARES', 'state': 'California', 'news': False, 'saved_at': '2026-11-01T00:00:00Z',
           'sent_at': '2026-11-01T00:00:01Z'}, open(os.path.join(hf, 'contact.json'), 'w'))
login()
with app.app_context():
    old = hub_client.install_info()['install_id']
check('not a copy yet: no copy line, no copy form', 'id="copyLine"' not in page() and 'id="hubCopy"' not in page())
EXTRA['install_renew'] = {'old': old, 'reason': 'copied card'}
with app.app_context():
    hub_client.checkin(app)
EXTRA.clear()
with app.app_context():
    info = hub_client.install_info()
new = info['install_id']
check('it made its own serial', new != old and info.get('copied_from') == old)
html = page()
check('a line at the top for admins says it plainly', 'id="copyLine"' in html and 'This station is a copy of Simi Pi (%s).' % old in html
      and 'It needs its own sign-up so it can take updates and be reached on its own.' in html)
check('the Hub card says it too', 'id="hubCopyText"' in html and 'This station is a copy of Simi Pi (serial <code>%s</code>)' % old in html)
form = part(html, 'hubCopyForm')
check('a short form: name, email, call sign, affiliation, group, state, news', all('name="%s"' % n in form for n in
      ('name', 'email', 'call', 'affiliation', 'affiliation_other', 'group', 'state', 'news')) and 'Request a join code' in form)
check('it starts with the parent\'s affiliation and group', '<option selected>ARES</option>' in form and 'value="Simi ARES"' in form)
check('never the parent\'s name or email', 'Parent Person' not in form and 'parent@example.org' not in form and 'KJ6AAA' not in form)
check('affiliation and group only: no state chosen, news not ticked', '<option selected>California</option>' not in form
      and 'checked' not in form[form.find('id="cpNews"'):form.find('id="cpNews"') + 120])
check('the old "Leave the hub and join again" advice is gone', 'Leave the hub</b> and join again' not in html)
login('operator')
html = page()
check('an operator sees the sentence, not the form or the top line', 'id="hubCopyText"' in html and 'id="hubCopyForm"' not in html and 'id="copyLine"' not in html)
login()

print('\n--- the form is checked ---')
r = client.post('/manager/hub/copy-request', data={'name': 'Sam Copy', 'email': 'nope', 'affiliation': 'ARES', 'state': 'California'}, follow_redirects=True)
check('a bad form is refused in plain words', 'Request not sent' in r.get_data(as_text=True) and 'email address' in r.get_data(as_text=True))
with app.app_context():
    check('... and nothing is saved', copy_station.load() == {})

print('\n--- no internet now: saved, and it goes with the next check-in ---')
HUB['signup'] = 'away'
GOT.clear()
FORM = {'name': 'Sam Copy', 'email': 'Sam@Example.org', 'call': 'kj6xyz', 'affiliation': 'ARES', 'group': 'Simi ARES',
        'state': 'California', 'news': 'yes'}
r = client.post('/manager/hub/copy-request', data=FORM, follow_redirects=True)
check('it says it is saved for the next check-in', 'Saved on this server' in r.get_data(as_text=True))
with app.app_context():
    req = copy_station.load()
check('tied to this station\'s own serial, with the parent', req.get('state') == 'waiting_to_send' and req.get('install_id') == new and req.get('parent') == old)
tried = sent('/api/v1/signup-request')
check('it was tried at once with the station key', len(tried) == 1 and GOT[0][2].startswith('Station st_0123456789abcdef:'))
html = page()
check('the card says it waits for the next check-in', 'id="hubCopyState"' in html and 'goes to the project team at the next check-in' in html)
check('the top line says so too', 'Join code request saved: it goes at the next check-in.' in part(html, 'copyLine') or 'Join code request saved' in html)
HUB['signup'] = 'ok'
due_now()
with app.app_context():
    hub_client.checkin(app)
ci = sent('/api/v1/checkin')[-1]
sr = ci.get('signup_request') or {}
check('the check-in carries the request', sr.get('ref') == req['ref'] and sr.get('install_id') == new and sr.get('parent') == old
      and sr.get('email') == 'sam@example.org' and sr.get('call') == 'KJ6XYZ' and sr.get('news') is True)
check('... with the copy\'s serial in install too', ci['install']['id'] == new)
with app.app_context():
    check('the hub\'s answer is kept: waiting for approval', copy_station.load().get('state') == 'waiting')
    check('the check-in result says it went', 'join code request sent' in hub_client.state().get('last_result', ''))
due_now()
with app.app_context():
    hub_client.checkin(app)
ci = sent('/api/v1/checkin')[-1]
check('later check-ins only ask where it is (no details again)', ci.get('signup_check') == {'ref': req['ref']} and 'signup_request' not in ci)
html = page()
check('the request form is replaced by "I have my join code"', 'id="hubCopyForm"' not in html and 'id="hubCopyJoin"' in html and 'I have my join code' in html)
join_form = part(html, 'hubCopyJoin')
check('the code box shows letters as typed, and says so', 'id="cpCode" name="code" type="text"' in join_form and 'The letters show as you type' in join_form)
check('the line at the top says it is waiting', 'waiting for approval' in html)

print('\n--- declined: the form comes back; asked again online, it goes at once ---')
HUB['state'] = 'declined'
due_now()
with app.app_context():
    hub_client.checkin(app)
html = page()
check('declined is shown and the form is back', 'declined by the project team' in html and 'id="hubCopyForm"' in html)
check('the form keeps what was typed for this station', 'value="sam@example.org"' in part(html, 'hubCopyForm'))
HUB['state'] = 'waiting'
GOT.clear()
r = client.post('/manager/hub/copy-request', data=FORM, follow_redirects=True)
check('online: sent at once', 'Sent to the project team' in r.get_data(as_text=True) and 'sam@example.org' in r.get_data(as_text=True))
with app.app_context():
    req2 = copy_station.load()
check('a new request number', req2['ref'] != req['ref'] and req2.get('state') == 'waiting')
HUB['signup'] = 'refuse'
with app.app_context():
    r3 = dict(req2, ref='cs-test-refused', state='waiting_to_send')
    copy_station.send_now(r3)
    check('a refusal from the hub is kept with its reason, not sent again', copy_station.load().get('state') == 'refused'
          and 'Type your name.' in copy_station.load().get('last_error', '') and copy_station.body_extra() == {})
    copy_station._save(req2)
HUB['signup'] = 'ok'

print('\n--- I have my join code ---')
HUB['register'] = 'refuse'
r = client.post('/manager/hub/copy-join', data={'code': 'abcd-efgh-jkmn', 'name': 'Simi Pi 2'}, follow_redirects=True)
check('a wrong code says so plainly', 'Could not join' in r.get_data(as_text=True))
check('... and the shared key is untouched', open(os.path.join(hf, 'station.key')).read() == 'k' * 64
      and not any('.copy-left-' in n for n in os.listdir(hf)))
HUB['register'] = 'ok'
GOT.clear()
r = client.post('/manager/hub/copy-join', data={'code': 'abcd-efgh-jkmn', 'name': 'Simi Pi 2'}, follow_redirects=True)
out = r.get_data(as_text=True)
check('joined as its own station', 'Joined the hub as its own station' in out and 'Simi Pi 2' in out)
reg = sent('/api/v1/register')[-1]
check('the code goes with the request\'s email (the sign-up code is bound to it)', reg.get('code') == 'ABCD-EFGH-JKMN' and reg.get('email') == 'sam@example.org')
check('a new station key', open(os.path.join(hf, 'station.key')).read() == 'n' * 64)
check('the old shared key and state are set aside, kept', any(n.startswith('station.key.copy-left-') for n in os.listdir(hf))
      and any(n.startswith('state.json.copy-left-') for n in os.listdir(hf)))
with app.app_context():
    st = hub_client.state()
    info = hub_client.install_info()
    c = hub_client.contact()
    no_resend = hub_client.contact_payload() is None
check('the new station ID and name', st.get('station_id') == 'st_fedcba9876543210' and st.get('name') == 'Simi Pi 2')
check('the channel the sign-up asked for', st.get('channel') == 'stable')
check('it keeps its serial and its parent record', info['install_id'] == new and info.get('copied_from') == old and info.get('parent') == old)
check('its own contact; the copied one is kept beside it', c.get('email') == 'sam@example.org'
      and any(n.startswith('contact.json.copied-') for n in os.listdir(hf)))
check('the contact is not sent again (the hub has it from the sign-up)', no_resend)
check('the first check-in went with the new key', GOT[-1][0] == '/api/v1/checkin' and GOT[-1][2].startswith('Station st_fedcba9876543210:' + 'n' * 64))
html = page()
check('the copy line and form are gone', 'id="copyLine"' not in html and 'id="hubCopy"' not in html)
check('the yellow note says it joined as its own station', 'It joined as its own station' in html)
r = client.post('/manager/hub/copy-request', data=FORM, follow_redirects=True)
check('no new request once joined', 'not a copy' in r.get_data(as_text=True))

for n in os.listdir(hf):
    p = os.path.join(hf, n)
    __import__("shutil").rmtree(p) if os.path.isdir(p) else os.remove(p)
if fails:
    print('\n%d FAILED' % len(fails))
    sys.exit(1)
print('\nALL PASSED')
