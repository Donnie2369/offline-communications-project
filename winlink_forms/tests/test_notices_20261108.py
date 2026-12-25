"""Signed notices from the project hub in the Manager, and a stopped release dropping the update pill (8 Nov 2026).

    python3 tests/test_notices_20261108.py        (from winlink_forms/)

Makes throw-away keys (needs the 'cryptography' package only to MAKE test signatures): a minisign-style release key
for security notices and an Ed25519 news key, like the hub's.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import base64
import hashlib
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(os.path.dirname(HERE))
try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
except ImportError:
    print('  skip  (the cryptography package is needed to make test signatures)')
    print('ALL PASSED')
    sys.exit(0)

_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))


def raw_pub(sk):
    return sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def minisign_key():
    sk = Ed25519PrivateKey.generate()
    kid = os.urandom(8)
    return sk, kid, 'untrusted comment: minisign public key %s\n%s\n' % (
        kid[::-1].hex().upper(), base64.b64encode(b'Ed' + kid + raw_pub(sk)).decode())


def minisign(sk, kid, data):
    sig = sk.sign(hashlib.blake2b(data, digest_size=64).digest())
    trusted = 'timestamp:1794087706\tfile:notice.txt\thashed'
    return 'untrusted comment: signature from minisign secret key\n%s\ntrusted comment: %s\n%s\n' % (
        base64.b64encode(b'ED' + kid + sig).decode(), trusted, base64.b64encode(sk.sign(sig + trusted.encode())).decode())


REL_SK, REL_ID, REL_PUB = minisign_key()
OTHER_SK, OTHER_ID, _ = minisign_key()
KEYS = tempfile.mkdtemp(prefix='notice-keys-')
open(os.path.join(KEYS, 'release-keys.pub'), 'w').write(REL_PUB)
os.environ['NOTICE_KEYS_FILE'] = os.path.join(KEYS, 'release-keys.pub')
NEWS1, NEWS2 = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
K1, K2 = base64.b64encode(raw_pub(NEWS1)).decode(), base64.b64encode(raw_pub(NEWS2)).decode()


def news(nid, title, body='Some text.', channel='all', date='2026-11-08', key=NEWS1):
    text = 'Notice: news\nID: %s\nChannel: %s\nDate: %s\nTitle: %s\n\n%s\n' % (nid, channel, date, title, body)
    return {'kind': 'news', 'text': text, 'sig': base64.b64encode(key.sign(text.encode())).decode()}


def security(nid, title, body='Press Install now.', channel='all', extra='', sk=REL_SK, kid=REL_ID):
    text = 'Notice: security\r\nID: %s\r\nChannel: %s\r\nDate: 2026-11-20\r\n%sTitle: %s\r\n\r\n%s\r\n' % (nid, channel, extra, title, body)
    return {'kind': 'security', 'text': text, 'sig': minisign(sk, kid, text.encode())}


ANSWER = {}
LATEST = {'version': '2099.1.1-test', 'commit': 'abc', 'channel': 'test', 'notes': []}


class FakeHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, ans):
        raw = json.dumps(ans).encode()
        self.send_response(200)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        self.rfile.read(int(self.headers.get('content-length') or 0))
        self._send(dict({'ok': True, 'next_checkin_hours': 24, 'errors_received': 0, 'notices': []}, **ANSWER))

    def do_GET(self):
        self._send(dict({'ok': True}, **LATEST))


hub = ThreadingHTTPServer(('127.0.0.1', 0), FakeHub)
threading.Thread(target=hub.serve_forever, daemon=True).start()
os.environ['HUB_URLS'] = 'http://127.0.0.1:%d' % hub.server_port
import hub_client  # noqa: E402
import notices  # noqa: E402
import update_view  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def page(tab='system'):
    return client.get('/manager?tab=%s' % tab).get_data(as_text=True)


def checkin(**ans):
    ANSWER.clear()
    ANSWER.update(ans)
    with app.app_context():
        st = hub_client.state()
        st['next_due'] = 0
        hub_client._save(st)
        hub_client.checkin(app)


def shown():
    with app.app_context():
        return [n['id'] for n in notices.notices()]


def refused():
    with app.app_context():
        return [r['why'] for r in notices.load()['refused']]


print('\n--- the check is the same file as the release check ---')
check('winlink_forms/release_verify.py is setup/release_verify.py', open(os.path.join(TOP, 'setup', 'release_verify.py'), 'rb').read()
      == open(os.path.join(TOP, 'winlink_forms', 'release_verify.py'), 'rb').read())
check('winlink_forms/release-keys.pub is setup/release-keys.pub', open(os.path.join(TOP, 'setup', 'release-keys.pub'), 'rb').read()
      == open(os.path.join(TOP, 'winlink_forms', 'release-keys.pub'), 'rb').read())
with app.app_context():
    os.environ.pop('NOTICE_KEYS_FILE')
    check('by default the station trusts the release keys beside it', notices.keys_file() == os.path.join(TOP, 'winlink_forms', 'release-keys.pub'))
    os.environ['NOTICE_KEYS_FILE'] = os.path.join(KEYS, 'release-keys.pub')

with app.app_context():
    hf = hub_client.folder()
open(os.path.join(hf, 'station.key'), 'w').write('k' * 64)
json.dump({'station_id': 'st_0123456789abcdef', 'name': 'Pi', 'kind': 'pi', 'channel': 'test',
           'joined_at': '2026-11-01T00:00:00Z', 'next_due': 0}, open(os.path.join(hf, 'state.json'), 'w'))
login()

print('\n--- news: the first news key is kept; a notice signed with it is shown ---')
checkin(news_key=K1, signed_notices=[news('n-1', 'Net on <b>Sunday</b>', 'Join the net\nat 9 am.')])
with app.app_context():
    check('the news key is kept from the first answer', notices.load()['news_key'].get('key') == K1)
check('the notice is shown', shown() == ['n-1'])
html = page()
check('the Hub card lists it, escaped', 'id="hubNotices"' in html and 'Net on &lt;b&gt;Sunday&lt;/b&gt;' in html and 'Join the net\nat 9 am.' in html)
check('a line at the top for admins', 'id="noticeLine"' in html and 'News from the project team:' in html)
check('... on the other tabs too', 'id="noticeLine"' in page('outgoing'))
login('operator')
check('an operator sees no line at the top', 'id="noticeLine"' not in page())
check('... but sees the list on the Hub card', 'Net on &lt;b&gt;Sunday&lt;/b&gt;' in page())
r = client.post('/manager/notices/dismiss', data={'id': 'n-1'})
with app.app_context():
    check('an operator cannot dismiss it', 'n-1' not in notices.load()['dismissed'])
login()
r = client.post('/manager/notices/dismiss', data={'id': 'n-1', 'back': '/manager?tab=outgoing'})
check('Dismiss goes back to the page it was on', r.status_code == 302 and r.headers['Location'].endswith('/manager?tab=outgoing'))
html = page()
check('dismissed: the line is gone', 'id="noticeLine"' not in html)
check('... the notice stays on the Hub card', 'Net on &lt;b&gt;Sunday&lt;/b&gt;' in html)
r = client.post('/manager/notices/dismiss', data={'id': 'n-1', 'back': '//evil.example/x'})
check('Dismiss never goes to another site', '//evil.example' not in r.headers['Location'])

print('\n--- anything that fails the check is not shown, and is logged ---')
bad = news('n-2', 'Changed after signing')
bad['text'] = bad['text'].replace('Some text', 'Other text')
unsigned = dict(news('n-3', 'Unsigned'), sig='')
wrongkey = news('n-4', 'Signed by another key', key=NEWS2)
junk = {'kind': 'news', 'text': 'no header here', 'sig': 'x'}
checkin(news_key=K1, signed_notices=[news('n-1', 'Net on <b>Sunday</b>', 'Join the net\nat 9 am.'), bad, unsigned, wrongkey, junk, 'nonsense'])
check('only the good one is shown', shown() == ['n-1'])
check('the others are listed as refused', sum(1 for w in refused() if 'not signed with the hub' in w) >= 2 and any('header lines' in w for w in refused()))
html = page()
check('the Hub card says how many failed the check', 'Not shown (failed the check)' in html)
check('... and never shows their text', 'Changed after signing' not in html and 'Signed by another key' not in html)

print('\n--- security: signed with the release key, offline ---')
checkin(news_key=K1, signed_notices=[news('n-1', 'Net on Sunday'), security('s-1', 'Update now: sign-in fix')])
check('a security notice signed with a trusted key is shown, on top', shown() == ['s-1', 'n-1'])
html = page()
check('the top line shows the security notice in red', 'id="noticeLine"' in html and 'alert-danger' in html.split('id="noticeLine"')[0][-200:]
      and 'Security notice from the project team:' in html and 'Update now: sign-in fix' in html)
checkin(news_key=K1, signed_notices=[security('s-2', 'Signed by a stranger', sk=OTHER_SK, kid=OTHER_ID)])
check('a security notice signed by a key this station does not trust is refused', 's-2' not in shown()
      and any('security notice not signed correctly: signed by a key this station does not trust' in w for w in refused()))
forged = security('s-3', 'Changed text')
forged['text'] = forged['text'].replace('Press', 'Do not press')
checkin(news_key=K1, signed_notices=[forged])
check('a security notice changed after signing is refused', 's-3' not in shown())
fake = security('s-4', 'Pretends to be news')
fake['kind'] = 'news'
checkin(news_key=K1, signed_notices=[fake])
check('a security notice sent as news is refused', 's-4' not in shown())
bom = security('s-bom', 'Saved by Notepad')
bom['text'] = '\ufeff' + bom['text']
bom['sig'] = minisign(REL_SK, REL_ID, bom['text'].encode('utf-8'))
checkin(news_key=K1, signed_notices=[bom])
check('a notice saved with a BOM (Windows Notepad) checks out', 's-bom' in shown())

print('\n--- the news key: a change is refused unless a security notice brings it ---')
checkin(news_key=K2, signed_notices=[news('n-5', 'From the new key', key=NEWS2), news('n-1', 'Net on Sunday')])
with app.app_context():
    check('a different key from the hub is refused', notices.load()['news_key']['key'] == K1)
check('... and said so', any('different news key' in w for w in refused()))
check('news signed with it is not shown; news signed with the kept key still is', shown() == ['n-1'])
checkin(news_key=K2, signed_notices=[news('n-5', 'From the new key', key=NEWS2),
                                     security('s-5', 'New news key', extra='News-key: %s\r\n' % K2)])
with app.app_context():
    nk = notices.load()['news_key']
check('a security notice with a News-key line changes the kept key', nk['key'] == K2 and 's-5' in nk['by'])
check('news signed with the new key is shown in the same check-in', 'n-5' in shown() and 's-5' in shown())

print('\n--- channels, older hubs, withdrawn notices ---')
checkin(news_key=K2, signed_notices=[news('n-6', 'Stable only', channel='stable', key=NEWS2), news('n-7', 'Test only', channel='test', key=NEWS2)])
check('a test station shows test and all notices only', shown() == ['n-7'])
checkin(news_key=K2)
check('an answer with no notices list (an older hub) changes nothing', shown() == ['n-7'])
checkin(news_key=K2, signed_notices=[])
check('a notice the hub no longer hands out goes', shown() == [])
check('the top line goes with it', 'id="noticeLine"' not in page())

print('\n--- not joined: a report brings the notices too ---')
os.remove(os.path.join(hf, 'station.key'))
os.remove(os.path.join(hf, 'state.json'))
ANSWER.clear()
ANSWER.update(news_key=K2, signed_notices=[security('s-9', 'For every station')])
with app.app_context():
    hub_client.report(app)
check('an install that has not joined shows security notices', 's-9' in shown())

print('\n--- a stopped release: the update pill drops at the next check ---')
open(os.path.join(hf, 'station.key'), 'w').write('k' * 64)
json.dump({'station_id': 'st_0123456789abcdef', 'name': 'Pi', 'kind': 'pi', 'channel': 'test',
           'joined_at': '2026-11-01T00:00:00Z', 'next_due': 0}, open(os.path.join(hf, 'state.json'), 'w'))
with app.app_context():
    check('the hub offers a newer version', update_view.check() == '')
check('the update pill shows', 'id="updatePill"' in page())
LATEST.clear()
LATEST.update({'version': '', 'commit': '', 'channel': 'test', 'notes': [], 'none': True})
with app.app_context():
    update_view.check()
check('the hub offers nothing (stopped): the pill is gone', 'id="updatePill"' not in page())

for n in os.listdir(hf):
    p = os.path.join(hf, n)
    __import__('shutil').rmtree(p) if os.path.isdir(p) else os.remove(p)
if fails:
    print('\n%d FAILED' % len(fails))
    sys.exit(1)
print('\nALL PASSED')
