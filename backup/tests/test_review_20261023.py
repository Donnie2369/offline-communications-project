"""23 Oct 2026 review fixes: the Cloudflare token stays out of backups, the captions-model exclude now
matches, the kit's renewal timer is in the system backup, and restore.sh stops when the data link's drive
is missing (instead of printing "Copied." over nothing).   Run: python tests/test_review_20261023.py"""
import os, re, subprocess, sys, tarfile, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
FAILS = []
def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        FAILS.append(label); print('       ', str(detail)[:600])
def touch(p, d='x'):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(d)
tmp = tempfile.mkdtemp()
home, host = os.path.join(tmp, 'home'), os.path.join(tmp, 'host')
aux = os.path.join(home, 'docker/auxcomm')
touch(aux + '/docker-compose.yml', 'services: {}\n')
touch(aux + '/data/certbot/cloudflare/credentials.ini', 'dns_cloudflare_api_token = SECRET')
touch(aux + '/data/forms/submissions/manager/media/models/big.bin', 'M' * 1000)
touch(aux + '/data/forms/submissions/manager/media/clip.txt', 'keep')
touch(host + '/etc/systemd/system/kj6ttn-cert-renew.timer', '[Timer]\n')
touch(host + '/etc/systemd/system/kj6ttn-cert-renew.service', '[Service]\n')
state = os.path.join(tmp, 'state'); os.makedirs(state)
os.environ.update({'BACKUP_STATE_DIR': state, 'BACKUP_HOST_HOME': home, 'BACKUP_HOST_ROOT': host})
import backup_helper as bh
h = bh.Helper(state_dir=state, home=home, host=host, sock=os.path.join(tmp, 'nosock'), now=lambda: 1792700000)
path = h.make_system_backup(by='test')
with tarfile.open(path) as t:
    names = t.getnames()
check('the Cloudflare token is NOT in the backup', not any('credentials.ini' in n for n in names))
check('the captions model is left out', not any('/models/big.bin' in n for n in names))
check('other Manager media is kept', any(n.endswith('/media/clip.txt') for n in names))
check('the renewal timer is in the backup', any(n.endswith('kj6ttn-cert-renew.timer') for n in names), names[-20:])
check('the renewal service is in the backup', any(n.endswith('kj6ttn-cert-renew.service') for n in names))

# restore.sh copy step, run on its own
src = open(os.path.join(os.path.dirname(HERE), 'restore.sh')).read()
seg = src[src.index('  copy_ok=1\n'):src.index('  if [ "$copy_ok" = 1 ]')]
seg += '  if [ "$copy_ok" = 1 ]; then note "Copied."; else echo STOPPED; exit 1; fi\n'
def run(newf, bk):
    sh = 'note(){ echo "$*"; }\nNEW_FOLDER=%s; BK=%s; USER_T=$(id -un); HOME_T=%s\n%s' % (newf, bk, os.path.dirname(os.path.dirname(newf)), seg)
    return subprocess.run(['bash', '-c', sh], capture_output=True, text=True)
bk = os.path.join(tmp, 'bk'); touch(bk + '/auxcomm/docker-compose.yml', 'x'); touch(bk + '/auxcomm/data/nginx/nginx.conf', 'n')
nf = os.path.join(tmp, 'r1/docker/auxcomm'); os.makedirs(nf); os.symlink('/no/such/drive', nf + '/data')
r = run(nf, bk)
check('missing drive: restore stops', r.returncode == 1 and 'STOPPED' in r.stdout and 'Copied.' not in r.stdout, r.stdout + r.stderr)
check('missing drive: it says to mount the drive', 'mount' in r.stdout)
big = os.path.join(tmp, 'big2'); os.makedirs(big)
nf2 = os.path.join(tmp, 'r2/docker/auxcomm'); os.makedirs(nf2); os.symlink(big, nf2 + '/data')
r = run(nf2, bk)
check('drive present: copied through the link', r.returncode == 0 and os.path.exists(big + '/nginx/nginx.conf'), r.stdout + r.stderr)
check('drive present: the link is still a link', os.path.islink(nf2 + '/data'))
nf3 = os.path.join(tmp, 'r3/docker/auxcomm'); os.makedirs(nf3)
r = run(nf3, bk)
check('plain folder: copied as before', r.returncode == 0 and os.path.exists(nf3 + '/data/nginx/nginx.conf'), r.stdout + r.stderr)
print('\n%s' % ('ALL PASSED' if not FAILS else '%d FAILED' % len(FAILS)))
sys.exit(1 if FAILS else 0)
