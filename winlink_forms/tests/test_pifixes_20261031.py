"""Fixes from the clean Pi install (30-31 Oct 2026): clock went back, message shown once, disk reserve on a small card.

    python3 tests/test_pifixes_20261031.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import disk_guard  # noqa: E402
import time_view  # noqa: E402


def login():
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = 'admin'
        s['username'] = 'tester'


print('\n--- the clock went back (Pi with no battery, unplugged) ---')
with app.app_context():
    seen = os.path.join(time_view.folder(), 'latest-seen.txt')
    if os.path.exists(seen):
        os.remove(seen)
    now = time.time()
    check('a normal clock: no alarm, and the time is remembered', time_view._went_back(now) is None and os.path.exists(seen))
    check('a few minutes back is not an alarm', time_view._went_back(now - 120) is None)
    a = time_view._went_back(now - 95 * 86400)                       # back to late July
    check('three months back: a red alarm that says what to do', a and a['level'] == 'red' and 'went back' in a['text']
          and 'Set the time by hand' in a['text'], a)
    check('... and the remembered time is not moved back', abs(float(open(seen).read()) - now) < 2)
    code = time_view._code_time()
    os.remove(seen)
    check('a clock earlier than these programs (fresh card) is caught too', time_view._went_back(code - 30 * 86400) is not None)
    time_view._went_back(now)
login()
class _Past:                         # the clock card alone sees a clock three months back
    def __getattr__(self, name):
        return getattr(time, name)

    def time(self):
        return time.time() - 95 * 86400


time_view.time = _Past()
try:
    html = client.get('/manager?tab=general').get_data(as_text=True)
    other = client.get('/manager?tab=waiting').get_data(as_text=True)
finally:
    time_view.time = time
check('the Manager banner shows it in red', 'id="timeBanner"' in html and 'went back' in html and 'alert-danger' in html)
check('... on every tab', 'id="timeBanner"' in other)
check('a right clock: no banner', 'id="timeBanner"' not in client.get('/manager?tab=general').get_data(as_text=True))

print('\n--- one message once ---')
with client.session_transaction() as s:
    s['_flashes'] = [('success', 'Login successful!'), ('success', 'Login successful!')]
html = client.get('/manager?tab=general').get_data(as_text=True)
check('the same message twice shows once', html.count('Login successful!') == 1, html.count('Login successful!'))
check('the sign-in button can only be pressed once', 'b.disabled=true' in open(os.path.join(HERE, '..', 'templates', 'login.html')).read())

print('\n--- disk reserve fits the disk ---')
class U:  # noqa: E701
    pass
real_du = disk_guard.shutil.disk_usage
try:
    for total, want in ((64e9, 6.4e9), (500e9, 50e9), (3.6e12, 180e9)):
        disk_guard.shutil.disk_usage = lambda p, t=total: type('U', (), {'total': int(t), 'free': int(t / 2), 'used': int(t / 2)})()
        got = disk_guard.reserve_for('/x')
        check('%d GB disk keeps %.1f GB' % (total / 1e9, want / 1e9), abs(got - want) < 1e6, got)
    disk_guard.shutil.disk_usage = lambda p: type('U', (), {'total': int(64e9), 'free': int(50.9e9), 'used': int(13e9)})()
    with app.app_context():
        sp = disk_guard.space('/x')
    check('a 64 GB card with 50.9 GB free is not a warning', sp['level'] == '', sp['text'])
finally:
    disk_guard.shutil.disk_usage = real_du

print('\n--- a full station sending by USB stick: Pat down is not red news (31 Oct) ---')
import handoff_view  # noqa: E402
login()
r = client.post('/manager/handoff/settings', data={'enabled': 'on'})
_appmod = sys.modules.get('app')
_real = _appmod._pat_status
_appmod._pat_status = lambda: {'answering': False, 'detail': 'test: Pat down'}
pat.fail = True
try:
    with app.app_context():
        on = handoff_view.enabled()
    g = client.get('/manager?tab=general').get_data(as_text=True)
    w = client.get('/manager?tab=waiting').get_data(as_text=True)
    hist = client.get('/manager?tab=sent').get_data(as_text=True)
finally:
    pat.fail = False
    _appmod._pat_status = _real
check('sending by USB stick is on', on)
check('Pat card: a grey "not used" badge, not red', 'Pat not used (sending by USB stick)' in g and 'badge bg-danger" id="patBadge"' not in g)
check('Waiting to Send: no red Pat badges', 'pat-down' not in w)
check('agency card says the stick takes them', 'each goes on the next Message Transfer USB stick' in w)
check('Sent Messages: no red line about Pat\'s record', "Pat's record of Winlink sessions is not connected" not in hist)
client.post('/manager/handoff/settings', data={'enabled': 'off'})

print('\n--- forms library check with no internet: one plain grey line (31 Oct) ---')
_appmod = sys.modules.get('app')
_real_fetch = _appmod._fetch_latest_forms_info
def _no_net():
    raise OSError('[Errno -3] Temporary failure in name resolution')
_appmod._fetch_latest_forms_info = _no_net
try:
    with app.app_context():
        st = _appmod.check_forms_update(force=True)
finally:
    _appmod._fetch_latest_forms_info = _real_fetch
check('no internet is not an error', st.get('offline') and not st.get('error'), st)
g = client.get('/manager?tab=general').get_data(as_text=True)
check('the card says it plainly, no raw error text', 'No internet here, so no check for a newer forms library' in g
      and 'Temporary failure in name resolution</span>' not in g and 'urlopen error' not in g)

print('\n--- served agency forms only: the welfare form is closed to visitors (31 Oct) ---')
os.environ['WELFARE_FORMS'] = 'no'
with client.session_transaction() as s:
    s.clear()
r = client.get('/send')
b = r.get_data(as_text=True)
check('a visitor is told plainly and pointed to the agency forms', r.status_code == 403 and 'not taken at this station' in b
      and 'Served agency forms' in b, r.status_code)
r = client.post('/send', data={'name': 'x'})
check('nothing can be filed by a visitor', r.status_code == 403)
login()
check('a signed-in operator can still open it', client.get('/send').status_code == 200)
check('Public tab says it is not offered', 'public welfare form is not offered' in client.get('/manager?tab=public').get_data(as_text=True))
os.environ.pop('WELFARE_FORMS', None)
check('back to normal: the public tab has no such note', 'public welfare form is not offered' not in client.get('/manager?tab=public').get_data(as_text=True))

print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
