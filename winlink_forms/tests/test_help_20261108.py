"""Get help on the System tab (8 Nov 2026): a help request to the project team, with the station's report if ticked.
Sent at once by a joined station; otherwise saved and sent at the next check-in; Download for a USB stick.

    python3 tests/test_help_20261108.py        (from winlink_forms/)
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
HUB = {'help_status': 200, 'states': []}


class FakeHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('content-length') or 0)) or b'{}')
        GOT.append((self.path, body, self.headers.get('Authorization')))
        status, ans = 200, {'ok': True, 'next_checkin_hours': 24, 'errors_received': 0, 'notices': []}
        if self.path == '/api/v1/help':
            status = HUB['help_status']
            ans = {'ok': True, 'id': 7, 'state': 'new'} if status == 200 else {'ok': False, 'error': 'hub away'}
        if self.path == '/api/v1/checkin' and HUB['states']:
            ans['help'] = HUB['states']
        raw = json.dumps(ans).encode()
        self.send_response(status)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


hub = ThreadingHTTPServer(('127.0.0.1', 0), FakeHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
os.environ['HUB_URLS'] = 'http://127.0.0.1:%d' % hub.server_port
import hub_client  # noqa: E402
import help_request  # noqa: E402
import netwatch_view  # noqa: E402


def login(role='admin', refs=None):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'
        if refs is not None:
            s['help_refs'] = refs


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


def card(html):
    return html.split('id="helpCard"')[1].split('<div class="card mb-4"')[0] if 'id="helpCard"' in html else ''


def hstate():
    with app.app_context():
        return hub_client.state()


def saved_list():
    with app.app_context():
        return help_request.all_requests()


def helps():
    return [(b, a) for p, b, a in GOT if p == '/api/v1/help']


def send(msg, report=True):
    data = {'message': msg}
    if report:
        data['include_report'] = 'yes'
    return client.post('/manager/help/send', data=data, follow_redirects=True).get_data(as_text=True)


with app.app_context():
    hf = hub_client.folder()
    nf = netwatch_view.folder()
# A "Make a Report" file from the system monitor with things that must not leave the station.
open(os.path.join(nf, 'report-20261108-100000.md'), 'w').write(
    '# Report\nPat said: call 805-555-1234 or mail pat@example.org\npassword=hunter2 token: abc123\n'
    'key 0123456789abcdef0123456789abcdef0123\njoin code ABCD-EFGH-JKMN\nmonitor log line kept\n')

print('\n--- the card ---')
check('not signed in: no card, nothing to send', 'id="helpCard"' not in client.get('/manager?tab=system').get_data(as_text=True))
login()
html = page()
check('the Get help card is on the System tab', 'id="helpCard"' in html and 'Send to the project team' in html)
c = card(html)
check('a box to say what is wrong, the report ticked', 'name="message"' in c and 'id="helpReport" name="include_report" value="yes" checked' in c)
check('the tick says what the report leaves out', "Include the station's report (no passwords; phone numbers and emails blanked)" in c)
check('not joined: it says the request waits and to use Download', 'id="helpNotJoined"' in c)
check('the "?" opens the Get help part of the guide', "helpCard: 'get-help'" in html)
login('operator')
check('an operator sees the card too', 'id="helpCard"' in page())

print('\n--- not joined: saved, goes at the next check-in, Download ---')
r = send('x', report=False)
check('a message is needed', 'Type what is wrong in the box first' in r)
r = send('The pop-up does not show on iPhones.')
check('saved, with the plain words', 'Saved: it goes at the next check-in' in r)
check('nothing went to the hub', not helps())
with app.app_context():
    saved = help_request.all_requests()
check('one request saved, waiting', len(saved) == 1 and saved[0]['state'] == 'waiting' and saved[0]['role'] == 'operator')
path = os.path.join(hf, 'help', saved[0]['ref'] + '.json')
check('the file is readable only here', (os.stat(path).st_mode & 0o077) == 0)
c = card(page())
check('the operator sees it: Waiting to send, with Download', 'Waiting to send' in c and 'Download' in c and 'The pop-up does not show' in c)
dl = client.get('/manager/help/%s/download' % saved[0]['ref'])
txt = dl.get_data(as_text=True)
check('Download gives a text file', dl.status_code == 200 and 'attachment; filename="help-request-' in dl.headers.get('Content-Disposition', ''))
check('... with the message and the state', 'The pop-up does not show on iPhones.' in txt and 'State: Waiting to send' in txt)
check('... and the station report', '# Station report for the project team' in txt and 'Installation ID:' in txt)
check("the report includes the newest Make a Report file", 'monitor log line kept' in txt)
check('no phone number, email, password, key or join code in it',
      '805-555-1234' not in txt and 'pat@example.org' not in txt and 'hunter2' not in txt and 'abc123' not in txt
      and '0123456789abcdef0123456789abcdef' not in txt and 'ABCD-EFGH-JKMN' not in txt)
check('... blanked the same way as the daily log', '[number]' in txt and '[email]' in txt and '(removed)' in txt)
login('operator', refs=[])
check('another operator does not see it', 'The pop-up does not show' not in card(page()))
r = client.get('/manager/help/%s/download' % saved[0]['ref'], follow_redirects=True).get_data(as_text=True)
check('... and cannot download it', 'No such help request' in r)
login()
c = card(page())
check('an admin sees every request, who wrote it', 'The pop-up does not show' in c and 'by an operator' in c)
r = send('No report this time please.', report=False)
with app.app_context():
    plain = [x for x in help_request.all_requests() if x['message'].startswith('No report')][0]
check('unticked: no report kept', plain['with_report'] is False and plain['report'] == '')
txt = client.get('/manager/help/%s/download' % plain['ref']).get_data(as_text=True)
check('... the file says so', 'No report included.' in txt and '# Station report' not in txt)

print('\n--- joining: the waiting ones go at the next check-in ---')
open(os.path.join(hf, 'station.key'), 'w').write('k' * 64)
json.dump({'station_id': 'st_0123456789abcdef', 'name': 'QTH', 'kind': 'qth', 'channel': 'test',
           'joined_at': '2026-11-01T00:00:00Z', 'next_due': 0}, open(os.path.join(hf, 'state.json'), 'w'))
check('joined: no "not joined" note', 'id="helpNotJoined"' not in card(page()))
with app.app_context():
    hub_client.checkin(app)
check('the check-in sent both waiting requests', len(helps()) == 2)
body, auth = helps()[0]
check('... with the station key', auth == 'Station st_0123456789abcdef:' + 'k' * 64)
check('... oldest first, with what the hub needs', body['message'].startswith('The pop-up') and body['role'] == 'operator'
      and body['ref'].startswith('h-') and body['install_id'].startswith('in_') and body.get('version'))
check('... and never the user name', 'tester' not in json.dumps(body) and 'by' not in body)
check('the report went with the first, none with the second', 'monitor log line kept' in body['report'] and helps()[1][0]['report'] == '')
check('the check-in result says so', '2 help requests sent' in hstate().get('last_result', ''))
c = card(page())
check('the card says Sent', c.count('>Sent</span>') == 2 and 'Waiting to send' not in c)

print('\n--- joined: sent at once; offline: saved for the next check-in ---')
n = len(helps())
r = send('Printer offline.')
check('sent at once', 'Sent. The project team replies by email' in r and len(helps()) == n + 1)
HUB['help_status'] = 503
st = hstate()
st['next_due'] = 9e12
json.dump(st, open(os.path.join(hf, 'state.json'), 'w'))
r = send('Radio not keying.')
check('no hub: saved, with the plain words', 'Saved: it goes at the next check-in' in r)
check('... and the next try is within the hour, not tomorrow', hstate()['next_due'] < 9e12)
c = card(page())
check('the card: Waiting to send, the badge on top', 'Waiting to send' in c and '1 waiting to send' in c)
HUB['help_status'] = 200
HUB['states'] = [{'ref': saved_list()[-1]['ref'], 'state': 'seen'}]
with app.app_context():
    hub_client.checkin(app)
check('the next check-in sends it', helps()[-1][0]['message'] == 'Radio not keying.')
check('the hub says the first one was seen; the card shows it', 'seen by the project team' in card(page()))
HUB['help_status'] = 413
r = send('Huge one.')
check('refused for good: says to download and email it', 'Not sent: the project hub refused it' in r)
with app.app_context():
    check('... marked so, not retried', [x for x in help_request.all_requests() if x['message'] == 'Huge one.'][0]['state'] == 'refused')
HUB['help_status'] = 200

print('\n--- the checks ---')
check('a ref from outside cannot reach other files', client.get('/manager/help/..%2Fstate/download', follow_redirects=True).status_code in (200, 404))
with app.app_context():
    check('load refuses a made-up name', help_request.load('../state') is None)
check('errors in a check-in carry red or yellow', all(e.get('level') in ('red', 'yellow') for p, b, a in GOT if p == '/api/v1/checkin' for e in b.get('errors', [])))

os.remove(os.path.join(hf, 'station.key'))
os.remove(os.path.join(hf, 'state.json'))
if fails:
    print('\n%d FAILED' % len(fails))
    sys.exit(1)
print('\nALL PASSED')
