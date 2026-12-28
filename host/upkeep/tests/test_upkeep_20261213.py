"""Upkeep helper (13 Dec 2026): helpers refreshed from a checked copy, install files made by themselves."""
import base64
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
HELPER = os.path.join(REPO, 'host', 'upkeep', 'kj6ttn-upkeep')
fails = []


def check(label, cond, extra=''):
    print('  %s %s%s' % ('ok  ' if cond else 'FAIL', label, '' if cond else '  [%s]' % str(extra)[:300]))
    if not cond:
        fails.append(label)


from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402

WORK = tempfile.mkdtemp(prefix='upkeep-')
APP, LIB, STATE, OUT = (os.path.join(WORK, x) for x in ('app', 'lib', 'state', 'out'))
DATA = os.path.join(APP, 'data')
SUB = os.path.join(DATA, 'forms', 'submissions')
FOLDER = os.path.join(SUB, 'manager', 'upkeep')
RK = os.path.join(DATA, 'recovery-kit', '9-rebuild-this-server')
TRACE = os.path.join(WORK, 'trace.txt')
os.makedirs(LIB)
sk = Ed25519PrivateKey.generate()
kid = os.urandom(8)
pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
open(os.path.join(LIB, 'release-keys.pub'), 'w').write('untrusted comment: test key\n%s\n' % base64.b64encode(b'Ed' + kid + pk).decode())
shutil.copy(os.path.join(REPO, 'setup', 'release_verify.py'), os.path.join(LIB, 'release_verify.py'))


def sign(blob):
    sig = sk.sign(hashlib.blake2b(blob, digest_size=64).digest())
    trusted = 'timestamp:1\tfile:MANIFEST.txt\thashed'
    glob = sk.sign(sig + trusted.encode())
    return 'untrusted comment: sig\n%s\ntrusted comment: %s\n%s\n' % (
        base64.b64encode(b'ED' + kid + sig).decode(), trusted, base64.b64encode(glob).decode())


READY_PC = os.path.join(RK, 'Install_on_each_device', 'PC or laptop (Intel or AMD)', '2 - Add contents to USB drive', 'KJ6TTN-PC-INSTALL')
READY_PI = os.path.join(RK, 'Install_on_each_device', 'Raspberry Pi 5', '3 - Add contents to USB drive', 'KJ6TTN-PI-INSTALL')
SCRIPTS = {
    # the host stage, as the checked copy runs it: says who it is for, then marks the helpers as installed
    'setup/setup.sh': '''echo "for=$SETUP_HOST_FOR real=$SETUP_REAL_APP stage=$1 cwd=$(pwd)" >> "%(trace)s"
python3 - "$SETUP_REAL_APP/data/forms/submissions/manager/helpers.json" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d['installed'] = d['wanted']; json.dump(d, open(p, 'w'))
PY
''',
    'setup/save-images-arm64.sh': '''echo "images $* $(basename "$(pwd)") kit=${KIT_SETTINGS_FILE:-none}" >> "%(trace)s"
echo "  1 of 9: building ..."
[ -f "%(work)s/fail-images" ] && { echo "STOPPED: less than 40 GB free here; nothing made"; exit 1; }
[ -f "%(work)s/slow" ] && sleep 30
exit 0
''',
    'setup/make-kit-settings.sh': '''echo "settings $1 owner=$KIT_SETTINGS_OWNER cwd=$(basename "$(pwd)")" >> "%(trace)s"
echo settings > "$1"
''',
    'setup/make-device-folders.sh': '''echo "folders kit=$KIT_SETTINGS_FILE" >> "%(trace)s"
mkdir -p "%(pc)s" "%(pi)s" && echo x > "%(pc)s/SHA256SUMS" && echo x > "%(pi)s/SHA256SUMS"
echo "Done."
''',
    'winlink_forms/app.py': 'print("program")\n',
}


def make_app(version):
    for rel, body in SCRIPTS.items():
        p = os.path.join(APP, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'w').write(body % {'trace': TRACE, 'work': WORK, 'pc': READY_PC, 'pi': READY_PI})
    open(os.path.join(APP, 'docker-compose.yml'), 'w').write('services: {}\n')
    open(os.path.join(APP, 'winlink_forms', 'VERSION'), 'w').write(version + '\n')
    listed = sorted(list(SCRIPTS) + ['docker-compose.yml', 'winlink_forms/VERSION'])
    lines = ['# test manifest', '# version: %s' % version]
    for rel in listed:
        lines.append('%s  %s' % (hashlib.sha256(open(os.path.join(APP, rel), 'rb').read()).hexdigest(), rel))
    blob = ('\n'.join(lines) + '\n').encode()
    os.makedirs(os.path.join(APP, 'release'), exist_ok=True)
    open(os.path.join(APP, 'release', 'MANIFEST.txt'), 'wb').write(blob)
    open(os.path.join(APP, 'release', 'MANIFEST.txt.minisig'), 'w').write(sign(blob))


ENV = dict(os.environ, KJ6TTN_UPKEEP_TEST='1', KJ6TTN_DATA=DATA, KJ6TTN_APP=APP, KJ6TTN_USER=pwd.getpwuid(os.getuid()).pw_name,
           KJ6TTN_LIB=LIB, KJ6TTN_UPKEEP_STATE=STATE, KJ6TTN_UPKEEP_OUT=OUT)


def run(**extra):
    env = dict(ENV, **extra)
    return subprocess.run([sys.executable, HELPER], env=env, capture_output=True, text=True, timeout=120)


def status():
    return json.load(open(os.path.join(FOLDER, 'status.json')))


def trace():
    return open(TRACE).read() if os.path.exists(TRACE) else ''


def ask(action):
    os.makedirs(os.path.join(FOLDER, 'requests'), exist_ok=True)
    json.dump({'action': action}, open(os.path.join(FOLDER, 'requests', '%d-%s.json' % (time.time() * 1000, action)), 'w'))


def helpers(installed, wanted):
    os.makedirs(os.path.join(SUB, 'manager'), exist_ok=True)
    json.dump({'installed': installed, 'wanted': wanted}, open(os.path.join(SUB, 'manager', 'helpers.json'), 'w'))


make_app('2026.12.14-test')
os.makedirs(FOLDER)

print('--- nothing to do: no install-kit yet, helpers current ---')
helpers('aaa', 'aaa')
r = run(KJ6TTN_UPKEEP_INTERNET='1')
check('ran cleanly', r.returncode == 0, r.stderr)
st = status()
check('helpers left alone', not st['helpers'].get('state'), st['helpers'])
check('install files wait for "Install a new server"', st['installfiles'].get('state') == 'waiting'
      and 'Install a new server' in st['installfiles'].get('why', ''), st['installfiles'])
check('no step ran', trace() == '', trace())

print('\n--- an update changed the helpers: a checked copy runs the host stage ---')
helpers('aaa', 'bbb')
r = run(KJ6TTN_UPKEEP_INTERNET='0')
st = status()
check('helpers brought up to date', st['helpers'].get('state') == 'ok', (st['helpers'], r.stderr))
t = trace()
check('run for the station user, naming the real folder, host stage only',
      'for=%s' % ENV['KJ6TTN_USER'] in t and 'real=%s ' % APP in t and 'stage=host' in t, t)
check('run from the root-only checked copy, not the station folder', 'cwd=%s' % os.path.join(STATE, 'app') in t, t)
check('the copy is owner-only', oct(os.stat(STATE).st_mode & 0o777) == '0o700')
check('helpers.json says installed', json.load(open(os.path.join(SUB, 'manager', 'helpers.json')))['installed'] == 'bbb')

print('\n--- a changed program file is refused (signature) ---')
open(TRACE, 'w').close()
shutil.rmtree(os.path.join(STATE, 'app'))
with open(os.path.join(APP, 'setup', 'setup.sh'), 'a') as fh:
    fh.write('echo sneaky >> /tmp/never\n')
helpers('bbb', 'ccc')
run(KJ6TTN_UPKEEP_INTERNET='0')
st = status()
check('refused, with the reason', st['helpers'].get('state') == 'failed' and 'signed release list' in st['helpers'].get('detail', ''), st['helpers'])
check('the host stage did not run', trace() == '', trace())
check('no copy left behind', not os.path.exists(os.path.join(STATE, 'app')) and not os.path.exists(os.path.join(STATE, 'app.new')))
run(KJ6TTN_UPKEEP_INTERNET='0')
check('the same failed change is not retried every hour', trace() == '' and status()['helpers'].get('state') == 'failed')
make_app('2026.12.14-test')       # put the real file back (signed again)
ask('helpers')
run(KJ6TTN_UPKEEP_INTERNET='0')
check('asked on the Manager: tried again, and done', status()['helpers'].get('state') == 'ok', status()['helpers'])

print('\n--- install files: no internet, then internet ---')
os.makedirs(os.path.join(RK, 'Install_a_new_server'))
open(os.path.join(RK, 'Install_a_new_server', 'server-files.tar.gz'), 'w').write('x')
open(TRACE, 'w').close()
run(KJ6TTN_UPKEEP_INTERNET='0')
f = status()['installfiles']
check('waits for internet', f.get('state') == 'waiting' and 'internet' in f.get('why', ''), f)
r = run(KJ6TTN_UPKEEP_INTERNET='1')
f = status()['installfiles']
check('made', f.get('state') == 'ok' and f.get('version') == '2026.12.14-test' and f.get('detail') == 'ready', (f, r.stderr))
lines = [x.split()[0] for x in trace().splitlines()]
check('order on a PC: PC set, Pi set, settings, folders', lines == ['images', 'images', 'settings', 'folders'], lines)
check('the PC set first (--amd64), then the Pi set', trace().splitlines()[0].startswith('images --amd64')
      and not trace().splitlines()[1].startswith('images --amd64'), trace())
check('settings read by the checked copy from the station folder, owned by the user',
      'cwd=app' in trace() and 'owner=%d:%d' % (os.getuid(), os.getgid()) in trace(), trace())
check('the folders step is given the settings file', 'folders kit=%s' % os.path.join(OUT, 'kit-settings.tar.gz') in trace(), trace())
check('the outbox lets the user reach only named files', oct(os.stat(OUT).st_mode & 0o777) == '0o711')
check('a log for the card', 'Install files for a new server' in open(os.path.join(FOLDER, 'installfiles.log')).read())

print('\n--- not again for the same version; again after an update ---')
open(TRACE, 'w').close()
run(KJ6TTN_UPKEEP_INTERNET='1')
check('same version, files there: nothing runs', trace() == '', trace())
make_app('2026.12.15-test')
run(KJ6TTN_UPKEEP_INTERNET='1')
check('a new version: made again', status()['installfiles'].get('version') == '2026.12.15-test' and trace().count('images') == 2, trace())

print('\n--- a step that fails, the retry wait, and Get it now ---')
open(os.path.join(WORK, 'fail-images'), 'w').close()
make_app('2026.12.16-test')
open(TRACE, 'w').close()
run(KJ6TTN_UPKEEP_INTERNET='1')
f = status()['installfiles']
check('failed, with the script\'s own reason', f.get('state') == 'failed' and '40 GB' in f.get('detail', ''), f)
open(TRACE, 'w').close()
run(KJ6TTN_UPKEEP_INTERNET='1')
check('not retried within 6 hours', trace() == '', trace())
os.remove(os.path.join(WORK, 'fail-images'))
ask('installfiles')
run(KJ6TTN_UPKEEP_INTERNET='1')
check('Get it now tries at once, and it finishes', status()['installfiles'].get('state') == 'ok', status()['installfiles'])

print('\n--- Stop on the Manager while a long step runs ---')
open(os.path.join(WORK, 'slow'), 'w').close()
make_app('2026.12.17-test')
p = subprocess.Popen([sys.executable, HELPER], env=dict(ENV, KJ6TTN_UPKEEP_INTERNET='1'))
for _ in range(50):
    time.sleep(0.2)
    try:
        if status()['installfiles'].get('state') == 'running':
            break
    except (OSError, ValueError):
        pass
check('running, with the step named', status()['installfiles'].get('step_name') == 'PC set of programs', status()['installfiles'])
r2 = run(KJ6TTN_UPKEEP_INTERNET='1')
check('a second start while it works does nothing', r2.returncode == 0)
ask('stop')
p.wait(timeout=60)
f = status()['installfiles']
check('stopped, within seconds', f.get('state') == 'stopped' and 'Stopped on the Manager' in f.get('detail', ''), f)
os.remove(os.path.join(WORK, 'slow'))

print('\n--- the server restarted part way ---')
st = status(); st['installfiles'].update(state='running', heartbeat='2026-12-13T01:00:00Z'); json.dump(st, open(os.path.join(FOLDER, 'status.json'), 'w'))
run(KJ6TTN_UPKEEP_INTERNET='0')
check('not shown as still running; waits for internet, the restart noted', status()['installfiles'].get('state') == 'waiting'
      and 'restarted' in status()['installfiles'].get('detail', ''), status()['installfiles'])
run(KJ6TTN_UPKEEP_INTERNET='1')
check('and starts again by itself', status()['installfiles'].get('state') == 'ok', status()['installfiles'])

print('\n--- straight after an update: wait for the Recovery Kit, then start (25 Dec 2026) ---')
KIT_VER = os.path.join(RK, 'Install_a_new_server', 'VERSION.txt')
make_app('2026.12.25')
open(KIT_VER, 'w').write('2026.12.17-test\nMade on this station\n')
open(TRACE, 'w').close()
run(KJ6TTN_UPKEEP_INTERNET='1')
f = status()['installfiles']
check('the old version\'s server files: not made from them', trace() == '' and f.get('state') == 'waiting' and 'Recovery Kit' in f.get('why', ''), (f, trace()))
ask('updated')
p = subprocess.Popen([sys.executable, HELPER], env=dict(ENV, KJ6TTN_UPKEEP_INTERNET='1', KJ6TTN_UPKEEP_WAIT='30'))
time.sleep(1.5)
check('it waits, and nothing is made yet', p.poll() is None and trace() == '', trace())
open(KIT_VER, 'w').write('2026.12.25\nMade on this station\n')
p.wait(timeout=60)
f = status()['installfiles']
check('starts as soon as the Recovery Kit is ready', f.get('state') == 'ok' and f.get('version') == '2026.12.25', f)
make_app('2026.12.26')
ask('updated')
t0 = time.time()
run(KJ6TTN_UPKEEP_INTERNET='1', KJ6TTN_UPKEEP_WAIT='1')
check('never waits for ever: the hourly run carries on', time.time() - t0 < 20 and status()['installfiles'].get('state') == 'waiting', status()['installfiles'])
ask('updated')
p = subprocess.Popen([sys.executable, HELPER], env=dict(ENV, KJ6TTN_UPKEEP_INTERNET='1', KJ6TTN_UPKEEP_WAIT='30'))
time.sleep(1.5)
ask('stop')
p.wait(timeout=20)
check('Stop works while it waits', status()['installfiles'].get('state') == 'stopped', status()['installfiles'])
open(KIT_VER, 'w').write('2026.12.26\nMade on this station\n')
ask('installfiles')
run(KJ6TTN_UPKEEP_INTERNET='1')
check('Get it now after that: made', status()['installfiles'].get('state') == 'ok', status()['installfiles'])

print('\n--- a Raspberry Pi makes its own set first ---')
loader = importlib.machinery.SourceFileLoader('upkeep_mod', HELPER)
spec = importlib.util.spec_from_loader('upkeep_mod', loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
mod.Upkeep.arch = staticmethod(lambda: 'arm64')
check('Pi: Pi set, then the PC set', [s[0] for s in mod.Upkeep().steps()] == ['pi', 'pc', 'settings', 'folders'])
mod.Upkeep.arch = staticmethod(lambda: 'amd64')
check('PC: PC set, then the Pi set', [s[0] for s in mod.Upkeep().steps()] == ['pc', 'pi', 'settings', 'folders'])

print('\n--- a station not installed from a signed release ---')
os.remove(os.path.join(APP, 'release', 'MANIFEST.txt.minisig'))
shutil.rmtree(os.path.join(STATE, 'app'))
helpers('x', 'y')
run(KJ6TTN_UPKEEP_INTERNET='0')
check('helpers: refused, saying why', 'no signed release list' in status()['helpers'].get('detail', ''), status()['helpers'])

shutil.rmtree(WORK, ignore_errors=True)
print('\n%s' % ('ALL PASSED' if not fails else '%d FAILURE(S):\n  - ' % len(fails) + '\n  - '.join(fails)))
sys.exit(1 if fails else 0)
