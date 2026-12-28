"""Updates refuse doctored releases, older versions and links (8 Nov 2026, security read H1, H2 and H3).

    python3 setup/tests/test_hub_update_20261108.py

Runs setup/hub-update.sh in its test mode (steps 1 to 3 on a throw-away folder; no hub, no Docker) with releases
signed by a throw-away key, and checks setup/update_files.py on its own.  Needs the 'cryptography' package only to
MAKE test signatures; the parts that need it are skipped without it.
"""
import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(TOP, 'setup'))
import release_verify as rv  # noqa: E402
import update_files as uf  # noqa: E402

ok = fail = 0


def t(name, cond, detail=''):
    global ok, fail
    if cond:
        ok += 1
        print('  ok   ' + name)
    else:
        fail += 1
        print('  FAIL ' + name + ('   ' + str(detail)[:600] if detail else ''))


work = tempfile.mkdtemp(prefix='hub-update-test-')


def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)


def r(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


print('--- version numbers (the same rule as the Manager) ---')
t('newer', uf.compare('2026.11.07.1-test', '2026.11.8-test') == 0)
t('same, -test does not count', uf.compare('2026.11.8-test', '2026.11.08') == 3)
t('older', uf.compare('2026.11.8-test', '2026.11.07.1-test') == 4)
t('a missing fourth number is 0', uf.compare('2026.11.7', '2026.11.7.0') == 3 and uf.compare('2026.11.7', '2026.11.7.1') == 0)
t('new version not understood', uf.compare('2026.11.7', 'banana') == 2)
t('installed version not known', uf.compare('', '2026.11.7') == 5)
uv = r(os.path.join(TOP, 'winlink_forms', 'update_view.py')) or ''
t('the pattern matches the Manager\'s version_key', "r'^\\s*(\\d{4})\\.(\\d{1,2})\\.(\\d{1,4})(?:\\.(\\d{1,3}))?(?![\\d.])'" in uv)

print('--- names in a release list ---')
for bad in ('../../x', '/etc/passwd', 'a/../b', 'a//b', './a', 'a/./b', 'a\nb', 'a\tb', 'a\\b', ''):
    t('refused: %r' % bad, not uf.clean_rel(bad) and not rv.safe_name(bad))
t('a normal name is fine', uf.clean_rel('winlink_forms/templates/a.html') and rv.safe_name('winlink_forms/x.py'))

print('--- the shared update folder: never through a link ---')
base = os.path.join(work, 'sub')
os.makedirs(os.path.join(base, 'manager', 'update'))
victim = os.path.join(work, 'victim.txt')
w(victim, 'keep me\n')
os.symlink(victim, os.path.join(base, 'manager', 'update', 'status.json'))
uf.write_json(base, 'status.json', {'state': 'running'})
p = os.path.join(base, 'manager', 'update', 'status.json')
t('a link at status.json is replaced, its target untouched', r(victim) == 'keep me\n' and not os.path.islink(p)
  and json.load(open(p))['state'] == 'running')
shutil.rmtree(os.path.join(base, 'manager', 'update'))
elsewhere = os.path.join(work, 'elsewhere')
os.makedirs(elsewhere)
os.symlink(elsewhere, os.path.join(base, 'manager', 'update'))
try:
    uf.write_json(base, 'installed.json', {'version': 'x'})
    linked = 'written'
except OSError:
    linked = 'refused'
t('a linked update folder is refused', linked == 'refused' and os.listdir(elsewhere) == [], linked)
os.remove(os.path.join(base, 'manager', 'update'))
uf.write_json(base, 'installed.json', {'version': 'x'})
t('a missing update folder is made, owner only',
  oct(os.stat(os.path.join(base, 'manager', 'update')).st_mode & 0o777) == '0o700')

print('--- the hub address ---')
hub = os.path.join(work, 'hub')
os.makedirs(hub)
w(os.path.join(hub, 'station.key'), 'abcDEF123_-\n')


def hubreq(**st):
    w(os.path.join(hub, 'state.json'), json.dumps(dict({'station_id': 'st_0123abcd', 'channel': 'test'}, **st)))
    try:
        return uf.hub_request(hub)
    except uf.Refused as e:
        return 'REFUSED ' + str(e)
    except OSError as e:
        return 'OSERROR ' + str(e)


url, hdr = hubreq(hub_url='https://hub.hamradiocomms.org/')
t('the project hub is used', url == 'https://hub.hamradiocomms.org/api/v1/release?channel=test'
  and hdr['Authorization'] == 'Station st_0123abcd:abcDEF123_-', url)
t('no saved address: the project hub', hubreq()[0].startswith('https://hub.hamradiocomms.org/'))
t('another address is refused (the key is never sent there)', 'not the project hub' in str(hubreq(hub_url='https://evil.example')))
t('plain http is refused', 'not the project hub' in str(hubreq(hub_url='http://hub.hamradiocomms.org')))
t('a look-alike is refused', 'not the project hub' in str(hubreq(hub_url='https://hub.hamradiocomms.org.evil.example')))
t('an unknown channel is refused', 'REFUSED' in str(hubreq(channel='stable&x=1')))
t('a damaged station id is refused', 'REFUSED' in str(hubreq(station_id='st_1\r\nX: y')))
# 26 Dec 2026: a station that has not joined: Stable or Field Test with no key; never R&D
os.rename(os.path.join(hub, 'station.key'), os.path.join(hub, 'k'))
w(os.path.join(hub, 'state.json'), json.dumps({'last_report': 'x', 'open_channel': 'test'}))
t('not joined: Field Test, no key sent', uf.hub_request(hub) == ('https://hub.hamradiocomms.org/api/v1/release?channel=test', {'User-Agent': 'offline-comms-station'}))
w(os.path.join(hub, 'state.json'), json.dumps({'open_channel': 'rd'}))
try:
    res = uf.hub_request(hub)
except uf.Refused as e:
    res = str(e)
t('not joined: R&D is refused', 'needs a join code' in str(res), res)
os.remove(os.path.join(hub, 'state.json'))
t('never been online: Stable', uf.hub_request(hub)[0].endswith('channel=stable'))
os.rename(os.path.join(hub, 'k'), os.path.join(hub, 'station.key'))
os.symlink(os.path.join(work, 'victim.txt'), os.path.join(hub, 'state.json'))
try:
    uf.hub_request(hub)
    res = 'read'
except (OSError, uf.Refused, ValueError):
    res = 'refused'
t('a linked state.json is not read', res == 'refused', res)

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
except ImportError:
    print('  skip  the update runs (the cryptography package is needed to make test signatures)')
    shutil.rmtree(work, ignore_errors=True)
    print('== %d ok, %d FAIL' % (ok, fail))
    sys.exit(1 if fail else 0)


def newkey():
    sk = Ed25519PrivateKey.generate()
    pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    kid = os.urandom(8)
    return sk, kid, 'untrusted comment: test key\n%s\n' % base64.b64encode(b'Ed' + kid + pk).decode()


def sign(sk, kid, data, trusted='timestamp:1794087706\tfile:MANIFEST.txt\thashed'):
    sig = sk.sign(hashlib.blake2b(data, digest_size=64).digest())
    glob = sk.sign(sig + trusted.encode())
    return 'untrusted comment: signature\n%s\ntrusted comment: %s\n%s\n' % (
        base64.b64encode(b'ED' + kid + sig).decode(), trusted, base64.b64encode(glob).decode())


SK, KID, PUB = newkey()
KEYS = os.path.join(work, 'keys.pub')
w(KEYS, PUB)


def release(name, version, files, extra=None, links=None, before_sign=None):
    """A signed release folder (like GitHub's) at work/name/Owner-Repo-abc1234; returns the .tar.gz."""
    root = os.path.join(work, name)
    shutil.rmtree(root, ignore_errors=True)
    top = os.path.join(root, 'Owner-Repo-abc1234')
    base = {'docker-compose.yml': 'services: {}\n', 'setup/setup.sh': 'echo setup\n',
            'winlink_forms/VERSION': version + '\n', 'setup/release_verify.py': r(os.path.join(TOP, 'setup', 'release_verify.py'))}
    base.update(files)
    for rel, text in base.items():
        w(os.path.join(top, rel), text)
    for rel, target in (links or {}).items():
        os.makedirs(os.path.dirname(os.path.join(top, rel)), exist_ok=True)
        os.symlink(target, os.path.join(top, rel))
    if before_sign:
        before_sign(top)
    subprocess.run(['git', 'init', '-q', top], check=True)
    subprocess.run(['git', '-C', top, 'add', '-A'], check=True)
    rv.make(top)
    shutil.rmtree(os.path.join(top, '.git'))
    man = os.path.join(top, 'release', 'MANIFEST.txt')
    w(man + '.minisig', sign(SK, KID, open(man, 'rb').read()))
    for rel, text in (extra or {}).items():            # added after signing: a doctored release
        w(os.path.join(top, rel), text)
    tgz = os.path.join(work, name + '.tar.gz')
    with tarfile.open(tgz, 'w:gz') as tf:
        tf.add(top, arcname='Owner-Repo-abc1234')
    return tgz


def station(version='2026.11.07.1-test', files=None, listed=None):
    """An installed server in a throw-away folder: work/box/srv (two levels below work/box)."""
    box = os.path.join(work, 'box')
    shutil.rmtree(box, ignore_errors=True)
    dest = os.path.join(box, 'a', 'srv')
    for rel, text in dict({'.env': 'KIT=no\n', 'docker-compose.yml': 'services: {}\n',
                           'winlink_forms/VERSION': version + '\n', 'old-only.txt': 'from the old release\n',
                           'setup/release_verify.py': r(os.path.join(TOP, 'setup', 'release_verify.py'))},
                          **(files or {})).items():
        w(os.path.join(dest, rel), text)
    names = listed if listed is not None else ['docker-compose.yml', 'winlink_forms/VERSION', 'old-only.txt',
                                               'setup/release_verify.py']
    w(os.path.join(dest, 'release', 'MANIFEST.txt'), '# installed\n' + ''.join('%s  %s\n' % ('0' * 64, n) for n in names))
    os.makedirs(os.path.join(dest, 'data', 'forms', 'submissions', 'manager'))
    w(os.path.join(box, 'x'), 'two levels above the server folder\n')
    return dest


def run(dest, tgz, *args, script=None, env=None):
    e = dict(os.environ, HUB_UPDATE_TEST='1', HUB_UPDATE_DEST=dest, HUB_UPDATE_FILE=tgz, HUB_UPDATE_KEYS=KEYS,
             HOME=os.path.join(work, 'home'))
    e.update(env or {})
    os.makedirs(e['HOME'], exist_ok=True)
    p = subprocess.run(['bash', script or os.path.join(TOP, 'setup', 'hub-update.sh')] + list(args), env=e,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    return p.returncode, p.stdout + p.stderr


def snapshot(dest):
    """Every file of the server folder (the data folder left out: the Manager card's status goes there)."""
    out = {}
    for root, dirs, files in os.walk(dest):
        if root == dest:
            dirs[:] = [d for d in dirs if d != 'data']
        for n in files:
            out[os.path.relpath(os.path.join(root, n), dest)] = r(os.path.join(root, n))
    return out


NEW = {'winlink_forms/a.py': 'print(1)\n', 'docker-compose.yml': 'services: {new: {}}\n'}

print('--- a good newer release ---')
dest = station()
rc, out = run(dest, release('good', '2026.11.8-test', NEW))
t('accepted', rc == 0 and 'test run: stopped after step 3' in out, out)
t('new and changed files copied', r(os.path.join(dest, 'winlink_forms', 'a.py')) == 'print(1)\n'
  and 'new' in r(os.path.join(dest, 'docker-compose.yml')))
t('a file the new release no longer has is removed (kept in the backup)', not os.path.exists(os.path.join(dest, 'old-only.txt')))
t('settings never touched', r(os.path.join(dest, '.env')) == 'KIT=no\n')
t('the new signed list is installed', 'winlink_forms/a.py' in r(os.path.join(dest, 'release', 'MANIFEST.txt')))
t('no copy of the list left in the server folder', not os.path.exists(os.path.join(dest, 'release', 'MANIFEST.txt.before-update')))
t('the update folder is owner only', oct(os.stat(os.path.join(dest, 'data', 'forms', 'submissions', 'manager', 'update')).st_mode & 0o777) == '0o700')

print('--- the security read proof: a doctored list of files to remove ---')
dest = station()
before = snapshot(dest)
tgz = release('doctored', '2026.11.8-test', NEW, extra={'release/MANIFEST.txt.before-update':
                                                       '# doctored\n%s  ../../x\n' % ('0' * 64)})
rc, out = run(dest, tgz)
t('refused', rc != 0 and 'MANIFEST.txt.before-update' in out and 'Nothing changed' in out, out)
t('nothing deleted outside the server folder', r(os.path.join(work, 'box', 'x')) is not None)
t('nothing changed in the server folder', snapshot(dest) == before)
unpacked = os.path.join(work, 'doctored', 'Owner-Repo-abc1234')
t('the download check refuses it by itself too', 'release/ that is not signed' in uf.check_download(unpacked))
old_verify = subprocess.run(['git', '-C', TOP, 'show', '782f53b:setup/release_verify.py'], capture_output=True)
if old_verify.returncode == 0:
    # A station still on the 7 Nov signature checker (which left release/ out): the new update still refuses.
    dest = station(files={'setup/release_verify.py': old_verify.stdout.decode()})
    before = snapshot(dest)
    rc, out = run(dest, tgz)
    t('with the older signature checker installed: still refused, nothing deleted', rc != 0
      and 'release/ that is not signed' in out and snapshot(dest) == before
      and r(os.path.join(work, 'box', 'x')) is not None, out)

print('--- other doctored downloads ---')
for label, kw, want in [
        ('an unsigned file under release/', {'extra': {'release/run-me.sh': 'x\n'}}, 'release/run-me.sh'),
        ('an unsigned file elsewhere', {'extra': {'setup/evil.sh': 'x\n'}}, 'not in the signed list')]:
    dest = station()
    before = snapshot(dest)
    rc, out = run(dest, release('d', '2026.11.8-test', NEW, **kw))
    t('%s: refused, nothing changed' % label, rc != 0 and want in out and snapshot(dest) == before, out)

dest = station()
before = snapshot(dest)
rc, out = run(dest, release('lnk', '2026.11.8-test', NEW, links={'setup/keys': '/home'}))
t('a link in the signed release: refused, nothing changed', rc != 0 and 'link' in out and snapshot(dest) == before, out)


tgz = release('lnk2', '2026.11.8-test', NEW)
tmpx = os.path.join(work, 'lnk2x')
shutil.rmtree(tmpx, ignore_errors=True)
os.makedirs(tmpx)
with tarfile.open(tgz) as tf:
    tf.extractall(tmpx, filter='tar') if hasattr(tarfile, 'data_filter') else tf.extractall(tmpx)
os.symlink('/etc/passwd', os.path.join(tmpx, 'Owner-Repo-abc1234', 'winlink_forms', 'p'))
with tarfile.open(tgz, 'w:gz') as tf:
    tf.add(os.path.join(tmpx, 'Owner-Repo-abc1234'), arcname='Owner-Repo-abc1234')
dest = station()
before = snapshot(dest)
rc, out = run(dest, tgz)
t('a link added after signing: refused, nothing changed', rc != 0 and snapshot(dest) == before, out)
t('... the download check says why', 'link' in uf.check_download(os.path.join(tmpx, 'Owner-Repo-abc1234')))


# A signed list with a name that leaves the folder (as if the signing key were misused): refused before copying.
top = os.path.join(work, 'badname', 'Owner-Repo-abc1234')
tgz = release('badname', '2026.11.8-test', NEW)
shutil.rmtree(os.path.join(work, 'badname'))
with tarfile.open(tgz) as tf:
    tf.extractall(os.path.join(work, 'badname'), filter='tar') if hasattr(tarfile, 'data_filter') else tf.extractall(os.path.join(work, 'badname'))
man = os.path.join(top, 'release', 'MANIFEST.txt')
w(man, r(man) + '%s  ../../x\n' % hashlib.sha256(b'').hexdigest())
w(man + '.minisig', sign(SK, KID, open(man, 'rb').read()))
with tarfile.open(tgz, 'w:gz') as tf:
    tf.add(top, arcname='Owner-Repo-abc1234')
dest = station()
before = snapshot(dest)
rc, out = run(dest, tgz)
t('a signed name with ../ in it: refused, nothing changed', rc != 0 and 'not allowed' in out and snapshot(dest) == before
  and r(os.path.join(work, 'box', 'x')) is not None, out)

dest = station(listed=['docker-compose.yml', 'winlink_forms/VERSION', '../../x'])
before = snapshot(dest)
rc, out = run(dest, release('good2', '2026.11.8-test', NEW))
t("the station's own list with ../ in it: refused, nothing deleted", rc != 0 and 'unsafe name' in out
  and snapshot(dest) == before and r(os.path.join(work, 'box', 'x')) is not None, out)

print('--- links in the server folder ---')
dest = station()
outside = os.path.join(work, 'outside')
shutil.rmtree(outside, ignore_errors=True)
os.makedirs(outside)
shutil.rmtree(os.path.join(dest, 'winlink_forms'))
os.symlink(outside, os.path.join(dest, 'winlink_forms'))
rc, out = run(dest, release('good3', '2026.11.8-test', NEW))
t('a linked folder in the way: refused, nothing written through it', rc != 0 and 'link is in the way' in out
  and os.listdir(outside) == [], out)
dest = station()
os.remove(os.path.join(dest, 'old-only.txt'))
os.symlink(os.path.join(work, 'box', 'x'), os.path.join(dest, 'old-only.txt'))
rc, out = run(dest, release('good4', '2026.11.8-test', NEW))
t('a link where a dropped file was: refused, its target kept', rc != 0 and r(os.path.join(work, 'box', 'x')) is not None, out)
dest = station()
upd = os.path.join(dest, 'data', 'forms', 'submissions', 'manager', 'update')
os.symlink(outside, upd)
rc, out = run(dest, release('good5', '2026.11.8-test', NEW))
t('a linked update folder: refused before anything', rc != 0 and 'is a link' in out and os.listdir(outside) == [], out)

print('--- older and the same version (H2) ---')
dest = station(version='2026.11.9-test')
before = snapshot(dest)
old = release('older', '2026.11.8-test', NEW)
rc, out = run(dest, old)
t('an older version is refused, nothing changed', rc != 0 and 'older than the version installed' in out
  and snapshot(dest) == before, out)
rc, out = run(dest, old, '--allow-older', '--from-manager')
t('--allow-older is refused from the Manager', rc != 0 and 'only works when typed' in out and snapshot(dest) == before, out)
rc, out = run(dest, old, '--allow-older', env={'HUB_UPDATE_TEST': ''})
t('--allow-older is refused when not typed at a keyboard', rc != 0 and 'only works when typed' in out, out)
rc, out = run(dest, old, '--allow-older')
t('--allow-older typed at the server: it goes back', rc == 0 and 'as asked' in out
  and r(os.path.join(dest, 'winlink_forms', 'VERSION')) == '2026.11.8-test\n', out)
dest = station(version='2026.11.08')
before = snapshot(dest)
rc, out = run(dest, release('same', '2026.11.8-test', NEW))
t('the same version: "already on this version", stops cleanly', rc == 0 and 'Already on this version' in out
  and snapshot(dest) == before, out)
t('... the Manager card is told', json.load(open(os.path.join(dest, 'data', 'forms', 'submissions', 'manager',
                                                              'update', 'status.json')))['state'] == 'done')

print('--- a request from the Manager ---')
dest = station()
req = os.path.join(dest, 'data', 'forms', 'submissions', 'manager', 'update', 'requests')
os.makedirs(req)
w(os.path.join(work, 'fresh-target.json'), '{}')
os.symlink(os.path.join(work, 'fresh-target.json'), os.path.join(req, '1-install.json'))
rc, out = run(dest, release('good6', '2026.11.8-test', NEW), '--from-manager')
t('a linked request does not start an update (and its target is kept)', rc == 0 and 'Server update' not in out
  and not os.path.lexists(os.path.join(req, '1-install.json')) and os.path.exists(os.path.join(work, 'fresh-target.json')), out)
t('the requests folder is owner only', oct(os.stat(req).st_mode & 0o777) == '0o700')
w(os.path.join(req, '2-install.json'), '{}')
rc, out = run(dest, release('good7', '2026.11.8-test', NEW), '--from-manager')
t('a real request starts it', rc == 0 and 'test run: stopped after step 3' in out, out)

print('--- an update started by the older script (7-8 Nov 2026) still finishes ---')
stub = open(os.path.join(TOP, 'setup', 'hub-update.sh'), 'rb').read()
t('the old update goes on at byte 12322: its own last steps are there', stub[12322:].startswith(
  b'rm -f "$DEST/release/MANIFEST.txt.before-update"\nnrep=$(grep -c'))
t('older copies (bytes 9070 to 12322) land on # lines only', set(stub[9000:12322]) <= set(b'#\n')
  and stub[12321:12322] == b'\n')
t('the new update never reaches them (exec first)', b'\nexec bash ' in stub[:9000])
old_script = subprocess.run(['git', '-C', TOP, 'show', '782f53b:setup/hub-update.sh'], capture_output=True)
if old_script.returncode == 0:
    dest = station()
    w(os.path.join(dest, 'setup', 'hub-update.sh'), old_script.stdout.decode())
    files = dict(NEW)
    for rel in ('setup/hub-update.sh', 'setup/hub-update-steps.sh', 'setup/update_files.py'):
        files[rel] = r(os.path.join(TOP, rel))
    rc, out = run(dest, release('moving', '2026.11.8-test', files), script=os.path.join(dest, 'setup', 'hub-update.sh'))
    t('the old script, its own file replaced under it, still ends cleanly', rc == 0
      and 'test run: stopped after step 3' in out and 'command not found' not in out and 'syntax' not in out, out)
    t('... and the new script is in place', r(os.path.join(dest, 'setup', 'hub-update.sh')) == files['setup/hub-update.sh'])
else:
    print('  skip  (no git history here for the old script)')

print("--- today's signed release (782f53b) is still accepted ---")
arch = subprocess.run(['git', '-C', TOP, 'archive', '--format=tar.gz', '--prefix=Owner-Repo-782f53b/', '782f53b'],
                      capture_output=True)
if arch.returncode == 0:
    tgz = os.path.join(work, 'real.tar.gz')
    open(tgz, 'wb').write(arch.stdout)
    dest = station(version='2026.11.07.0-test')
    rc, out = run(dest, tgz, env={'HUB_UPDATE_KEYS': os.path.join(TOP, 'setup', 'release-keys.pub')})
    t('the real signed release installs (signature, files, version)', rc == 0 and 'signed by the project owner' in out
      and 'test run: stopped after step 3' in out, out[-800:])
else:
    print('  skip  (no git history here for 782f53b)')

print('--- M7 (24 Nov 2026): the copy stops halfway ---')
# A write error (a full disk) stops the copy after two files were already replaced.  Those are put back, and the message says so: never "nothing changed".
dest = station()
before = snapshot(dest)
rc, out = run(dest, release('halfway', '2026.11.8-test', NEW), env={'UPDATE_FILES_TEST_FAIL_AFTER': '2'})
t('it stops with an error', rc != 0, out)
t('the message says the old files were put back, not "nothing changed"',
  'the old ones were put back' in out and 'Nothing changed' not in out, out[-1500:])
t('every file is as it was before', snapshot(dest) == before,
  sorted(set(snapshot(dest).items()) ^ set(before.items()))[:6])

shutil.rmtree(work, ignore_errors=True)
print('== %d ok, %d FAIL' % (ok, fail))
sys.exit(1 if fail else 0)
