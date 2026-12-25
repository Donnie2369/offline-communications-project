"""Restart / Shut down card and one network devices list per server (31 Oct 2026).

    python3 tests/test_power_netadmin_20261031.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import network_admin  # noqa: E402
import power_view  # noqa: E402


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


print('\n--- power card ---')
login()
with app.app_context():
    pf = power_view.folder()
    req = os.path.join(pf, 'requests')
html = client.get('/manager?tab=system').get_data(as_text=True)
check('no helper yet: the card says so, no buttons', 'id="powerCard"' in html and "isn't installed yet" in html
      and 'action="' not in html.split('id="powerCard"')[1].split('</div>\n</div>')[0])
os.makedirs(pf, exist_ok=True)
open(os.path.join(pf, 'helper.txt'), 'w').write('installed')
html = client.get('/manager?tab=system').get_data(as_text=True)
check('helper in: Restart and Shut down buttons', '/manager/power/restart' in html and '/manager/power/shutdown' in html)
# 8 Nov 2026: Ubuntu updates waiting for a restart (the time watch writes it into manager/time/status.json).
check('no restart needed: no notice', 'id="restartNeeded"' not in html)
tf = os.path.join(os.path.dirname(pf), 'time')
os.makedirs(tf, exist_ok=True)
json.dump({'restart_needed': {'needed': True, 'since': '2026-11-08T23:40:00Z', 'packages': ['linux-image-7.0.0-43-generic', 'systemd']}},
          open(os.path.join(tf, 'status.json'), 'w'))
html = client.get('/manager?tab=system').get_data(as_text=True)
check('restart needed: the card says so, with what was updated', 'id="restartNeeded"' in html and 'A restart is needed' in html
      and 'linux-image-7.0.0-43-generic, systemd' in html and 'Restart needed</span>' in html)
json.dump({'restart_needed': {'needed': False}}, open(os.path.join(tf, 'status.json'), 'w'))
check('after the restart: the notice is gone', 'id="restartNeeded"' not in client.get('/manager?tab=system').get_data(as_text=True))
r = client.post('/manager/power/restart', data={})
check('without the tick: nothing asked', not os.path.isdir(req) or not os.listdir(req))
client.post('/manager/power/reboot-everything', data={'checked': '1'})
check('an unknown action: nothing asked', not os.path.isdir(req) or not os.listdir(req))
login('operator')
client.post('/manager/power/restart', data={'checked': '1'})
check('an operator cannot', not os.path.isdir(req) or not os.listdir(req))
check('... and does not see the card', 'id="powerCard"' not in client.get('/manager?tab=system').get_data(as_text=True))
login()
client.post('/manager/power/shutdown', data={'checked': '1'})
files = os.listdir(req)
check('admin + tick: one request file', len(files) == 1 and files[0].endswith('-shutdown.json'), files)
check('the card says it is waiting for the server to start it', 'Waiting for the server to start it' in client.get('/manager?tab=system').get_data(as_text=True))

# 13 Nov 2026: no restart or shut down while an update is installing
from datetime import datetime, timezone  # noqa: E402
shutil_ok = __import__('shutil')
shutil_ok.rmtree(req, ignore_errors=True)
uf = os.path.join(os.path.dirname(pf), 'update')
os.makedirs(uf, exist_ok=True)
now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
json.dump({'state': 'running', 'at': now}, open(os.path.join(uf, 'status.json'), 'w'))
html = client.get('/manager?tab=system').get_data(as_text=True)
card = html.split('id="powerCard"')[1].split('id="powerForm"')[1].split('</form>')[0]
check('updating: the card says so', 'id="powerUpdating"' in html and 'An update is installing' in html)
check('... and Restart / Shut down are greyed out', card.count(' disabled') >= 3, card)
client.post('/manager/power/restart', data={'checked': '1'})
check('... and a restart asked anyway is refused', not os.path.isdir(req) or not os.listdir(req))
json.dump({'state': 'running', 'at': '2026-11-01T00:00:00Z'}, open(os.path.join(uf, 'status.json'), 'w'))
check('a status left from a power cut (over an hour old) does not block', 'id="powerUpdating"' not in
      client.get('/manager?tab=system').get_data(as_text=True))
json.dump({'state': 'done', 'at': now}, open(os.path.join(uf, 'status.json'), 'w'))
client.post('/manager/power/restart', data={'checked': '1'})
check('update finished: restart works again', os.path.isdir(req) and len(os.listdir(req)) == 1)
open(os.path.join(uf, 'latest.json'), 'w').write(json.dumps({'version': '2099.1.1-test'}))
open(os.path.join(uf, 'helper.txt'), 'w').write('installed')
client.post('/manager/software-update/install')
check('a restart is pending: Install now does not start', not os.path.isdir(os.path.join(uf, 'requests'))
      or not os.listdir(os.path.join(uf, 'requests')))

print('\n--- the server helper (dry run) ---')
import shutil
import tempfile
shutil.rmtree(req)
data_root = tempfile.mkdtemp()
hreq = os.path.join(data_root, 'forms', 'submissions', 'manager', 'power', 'requests')
os.makedirs(hreq)
json.dump({'action': 'shutdown', 'by': 'tester'}, open(os.path.join(hreq, '5-shutdown.json'), 'w'))
helper = os.path.join(HERE, '..', '..', 'host', 'power', 'kj6ttn-power')
env = dict(os.environ, KJ6TTN_DATA=data_root)
out = subprocess.run([sys.executable, helper, '--dry-run'], env=env, capture_output=True, text=True)
check('it would shut down', 'would run: systemctl poweroff' in out.stdout, out.stdout + out.stderr)
check('... and took the request away', not os.listdir(hreq))
old = os.path.join(hreq, '1-restart.json')
json.dump({'action': 'restart', 'by': 'x'}, open(old, 'w'))
os.utime(old, (time.time() - 3600, time.time() - 3600))
json.dump({'action': 'format-disk'}, open(os.path.join(hreq, '2-x.json'), 'w'))
out = subprocess.run([sys.executable, helper, '--dry-run'], env=env, capture_output=True, text=True)
check('an hour-old request or an unknown one: nothing done', 'would run' not in out.stdout and not os.listdir(hreq),
      out.stdout + out.stderr)
log = open(os.path.join(os.path.dirname(hreq), 'log.jsonl')).read()
check('... and both are in the log', 'older than 10 minutes' in log and 'unknown action' in log)

# 13 Nov 2026: the helper itself refuses while an update is installing
import fcntl  # noqa: E402
hupd = os.path.join(data_root, 'forms', 'submissions', 'manager', 'update')
os.makedirs(hupd)
json.dump({'action': 'restart', 'by': 'tester'}, open(os.path.join(hreq, '6-restart.json'), 'w'))
json.dump({'state': 'running', 'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')},
          open(os.path.join(hupd, 'status.json'), 'w'))
out = subprocess.run([sys.executable, helper, '--dry-run'], env=env, capture_output=True, text=True)
check('helper: update running (status): nothing done, request dropped', 'would run' not in out.stdout
      and 'nothing done' in out.stdout and not os.listdir(hreq), out.stdout + out.stderr)
check('... and the log says why', 'an update is installing' in open(os.path.join(os.path.dirname(hreq), 'log.jsonl')).read())
os.remove(os.path.join(hupd, 'status.json'))
lock = os.path.join(data_root, '.update.lock')
lf = open(lock, 'a')
fcntl.flock(lf, fcntl.LOCK_EX)
json.dump({'action': 'restart', 'by': 'tester'}, open(os.path.join(hreq, '7-restart.json'), 'w'))
out = subprocess.run([sys.executable, helper, '--dry-run'], env=dict(env, KJ6TTN_UPDATE_LOCK=lock), capture_output=True, text=True)
check('helper: update lock held (an update typed at the server): nothing done', 'would run' not in out.stdout
      and 'update lock' in out.stdout, out.stdout + out.stderr)
fcntl.flock(lf, fcntl.LOCK_UN)
lf.close()
json.dump({'action': 'restart', 'by': 'tester'}, open(os.path.join(hreq, '8-restart.json'), 'w'))
out = subprocess.run([sys.executable, helper, '--dry-run'], env=dict(env, KJ6TTN_UPDATE_LOCK=lock), capture_output=True, text=True)
check('helper: no update: it would restart', 'would run: systemctl reboot' in out.stdout, out.stdout + out.stderr)

# 13 Nov 2026: "Restart when the update finishes": the update itself asks (update_files.py restart-after); the
# helper waits for the update to end fully, then restarts only if it finished cleanly.
uf_py = os.path.join(HERE, '..', '..', 'setup', 'update_files.py')
sub = os.path.join(data_root, 'forms', 'submissions')
def ufiles(*a):
    return subprocess.run([sys.executable, uf_py] + list(a), capture_output=True, text=True)
for n in os.listdir(hreq):
    os.remove(os.path.join(hreq, n))
json.dump({'state': 'running', 'step': 0, 'restart_after': True, 'started': '2026-11-13T18:00:00Z',
           'at': '2026-11-13T18:00:00Z'}, open(os.path.join(hupd, 'status.json'), 'w'))
ufiles('status', sub, 'running', '3', 'Copying', '1', '2', 'log')
st = json.load(open(os.path.join(hupd, 'status.json')))
check('update steps keep "restart after" and when it started', st.get('restart_after') is True
      and st.get('started') == '2026-11-13T18:00:00Z' and st['step'] == 3)
ufiles('status', sub, 'undone', '5', 'old version back', '1', '2', 'log')
r = ufiles('restart-after', sub)
check('update put back: no restart asked', not os.listdir(hreq) and 'did not finish cleanly' in r.stdout, r.stdout + r.stderr)
json.dump({'state': 'running', 'restart_after': True, 'at': '2026-11-13T18:00:00Z'}, open(os.path.join(hupd, 'status.json'), 'w'))
ufiles('status', sub, 'done', '5', 'Updated', '1', '2', 'log')
r = ufiles('restart-after', sub)
asked = os.listdir(hreq)
check('update done: the restart is asked', len(asked) == 1 and json.load(open(os.path.join(hreq, asked[0]))).get('after_update') is True,
      r.stdout + r.stderr)
lf = open(lock, 'a')
fcntl.flock(lf, fcntl.LOCK_EX)                     # the update is still finishing its last lines
envw = dict(env, KJ6TTN_UPDATE_LOCK=lock, KJ6TTN_WAIT_AFTER_UPDATE='20')
pr = subprocess.Popen([sys.executable, helper, '--dry-run'], env=envw, stdout=subprocess.PIPE, text=True)
time.sleep(3)
check('helper waits while the update holds its lock', pr.poll() is None)
fcntl.flock(lf, fcntl.LOCK_UN)
lf.close()
out = pr.communicate(timeout=30)[0]
check('... then restarts once the update has ended', 'would run: systemctl reboot' in out, out)
json.dump({'action': 'restart', 'by': 'after the update', 'after_update': True}, open(os.path.join(hreq, '9-restart.json'), 'w'))
json.dump({'state': 'undone', 'at': '2026-11-13T18:00:00Z'}, open(os.path.join(hupd, 'status.json'), 'w'))
out = subprocess.run([sys.executable, helper, '--dry-run'], env=envw, capture_output=True, text=True).stdout
check('an after-update restart when the update did not finish: nothing done', 'would run' not in out
      and 'did not finish cleanly' in out, out)
os.remove(os.path.join(hupd, 'status.json'))

print('\n--- network devices: one list per server ---')
html = client.get('/manager?tab=system').get_data(as_text=True)
check('a new server shows none of the QTH devices', 'id="networkAdmin"' in html and '10.10.69.140' not in html
      and 'unifi.ui.com' not in html)
client.post('/manager/network-devices', data={'name[]': ['Access point', ''], 'address[]': ['192.168.223.2', ''],
                                             'reach[]': ['Kit network', ''], 'note': 'Kit side only'})
html = client.get('/manager?tab=system').get_data(as_text=True)
check('an admin adds the access point', 'http://192.168.223.2' in html and 'Kit side only' in html)
client.post('/manager/network-devices', data={'name[]': ['Bad'], 'address[]': ['javascript:alert(1)'], 'reach[]': ['']})
check('a bad address is refused, list unchanged', 'javascript:' not in client.get('/manager?tab=system').get_data(as_text=True)
      and len(network_admin.load(app.config['SUBMISSIONS_FOLDER'])['rows']) == 1)
login('operator')
client.post('/manager/network-devices', data={'name[]': ['X'], 'address[]': ['1.2.3.4'], 'reach[]': ['']})
check('an operator cannot change it', len(network_admin.load(app.config['SUBMISSIONS_FOLDER'])['rows']) == 1)
login()
with app.app_context():
    vers = os.listdir(os.path.join(network_admin._folder(), 'versions'))
check('nothing lost: no earlier list on the first save, then kept', len(vers) == 0)
t = tempfile.mkdtemp()
subprocess.run([sys.executable, os.path.join(HERE, '..', 'network_admin.py'), '--seed-qth', t], capture_output=True)
check('QTH seed: the QTH list goes in once', len(network_admin.load(t)['rows']) == 12)
out = subprocess.run([sys.executable, os.path.join(HERE, '..', 'network_admin.py'), '--seed-qth', t], capture_output=True, text=True)
check('... and never over a list already there', 'nothing changed' in out.stdout)

# 22 Nov 2026: the "Please check" box sent a button's form without the button, so Shut down's own address was lost
# (it saved the Public Messages settings instead).  A button is clicked again; only a form is resubmitted.
_base = open(os.path.join(HERE, '..', 'templates', 'base.html'), encoding='utf-8').read()
check('Please check box: a confirmed button is clicked again (keeps its own address)',
      'if (p.nodeType === 1) p.click();' in _base and 'if (p.form) { if (p.form.requestSubmit)' not in _base)

print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
