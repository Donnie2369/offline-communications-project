"""Boot stick start questions (12 Nov 2026, Toshiba C655D): a page that loads again part-way keeps the answers."""
import os, sys, threading, tempfile, urllib.request, urllib.parse, http.client
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'files'))
import start_screen as s
d = tempfile.mkdtemp(); s.RUN = d; s.ANSWERS = os.path.join(d, 'answers.json')
open(os.path.join(d, 'prepared'), 'w').close()
s.laptop = lambda: {'id': 'X', 'serial': '05366Q'}
s.default_name = lambda lap: '05366Q'
s.find_record = lambda i: None
s.install_forms = lambda: ''
srv = s.ThreadingHTTPServer(('127.0.0.1', 5199), s.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
def req(m, p, data=None):
    c = http.client.HTTPConnection('127.0.0.1', 5199)
    body = urllib.parse.urlencode(data) if data else None
    c.request(m, p, body, {'Content-Type': 'application/x-www-form-urlencoded'} if body else {})
    r = c.getresponse(); return r.status, r.getheader('Location'), r.read().decode()
fails = []
def check(label, cond):
    print(('ok   ' if cond else 'FAIL ') + label); cond or fails.append(label)
st, loc, body = req('GET', '/start/'); check('first load asks Site name', 'Site name' in body)
st, loc, body = req('GET', '/start/')
check('step header shows the time left for everything, not this page', 'minutes left' in body or 'minute left' in body)
for step, data in [('site', {'v': 'toshiba'}), ('location', {'v': 'simi valley'}), ('front', {'v': 'both'}),
                   ('name', {'v': 'rsp-1'}), ('tz', {'v': 'America/Los_Angeles'}), ('clock', {'ok': '1'})]:
    req('POST', '/start/a/' + step, data)
st, loc, body = req('GET', '/start/a/password')     # the kiosk retrying the password page as a plain load
check('a retried password page goes back to the password question', st in (302,303) and loc and loc.endswith('/start/q/password'))
st, loc, body = req('GET', '/start/')               # a full reload of the start page
check('a reload part-way carries on at Manager password', 'Manager password' in body)
a = s.answers()
check('answers typed so far are kept', a.get('site') == 'toshiba' and a.get('location') == 'simi valley')
check('laptop name rsp-1 becomes RSP1', a.get('laptop_name') == 'RSP1')
req('POST', '/start/a/password', {'pw': 'abcdefgh1', 'pw2': 'abcdefgh1'})
st, loc, body = req('GET', '/start/'); check('after the password a reload shows Last message number', 'Last message number' in body)
req('GET', '/start/q/location')
st, loc, body = req('GET', '/start/'); check('after Back to Location a reload shows Location', '<h1>Location' in body)
print('--- backup stick question ---')
usb = os.path.join(d, 'usb'); os.makedirs(os.path.join(usb, 'AAAA-1111')); os.makedirs(os.path.join(usb, 'BBBB-2222'))
import json as _j
_j.dump({'role': 'carry', 'server_id': 'someone-else'}, open(os.path.join(usb, 'BBBB-2222', s.TAG), 'w'))
s.USB_TOP = usb
s.os.path.ismount = lambda p: p.startswith(usb + '/')
s.HANDOFF_REQ = os.path.join(d, 'requests')
req('POST', '/start/a/number', {'v': ''})
st, loc, body = req('GET', '/start/q/backup')
check('the backup question comes before Check your answers', 'Backup stick (strongly recommended)' in body)
check('a blank stick is offered', 'AAAA-1111' in body)
check('another station\'s Transfer stick is not offered', 'BBBB-2222' not in body)
st, loc, body = req('POST', '/start/a/backup', {'v': 'AAAA-1111'})
check('choosing it goes on to Check your answers', loc == '/start/q/check')
st, loc, body = req('GET', '/start/q/check')
check('the check page shows the backup stick', 'stick AAAA-1111' in body)
s.apply = lambda rec: None
req('POST', '/start/go')
r = [f for f in os.listdir(s.HANDOFF_REQ)] if os.path.isdir(s.HANDOFF_REQ) else []
got = _j.load(open(os.path.join(s.HANDOFF_REQ, r[0]))) if r else {}
check('Start asks the USB helper to make it the backup (keep) stick',
      got.get('action') == 'approve' and got.get('uuid') == 'AAAA-1111' and got.get('role') == 'keep')
print('ALL PASSED' if not fails else 'FAILED %s' % fails)
