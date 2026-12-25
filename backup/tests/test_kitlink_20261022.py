"""A kit's data folder is a link to the big drive (data -> /srv/data/auxcomm-data). 22 Oct 2026: the gobox's
system backup held only the link.  The backup must store what the link points to.
Run: python tests/test_kitlink_20261022.py"""
import json, os, sys, tarfile, tempfile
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
home, host, big = os.path.join(tmp, 'home'), os.path.join(tmp, 'host'), os.path.join(tmp, 'srv/data/auxcomm-data')
aux = os.path.join(home, 'docker/auxcomm')
touch(aux + '/docker-compose.yml', 'services: {}\n')
touch(big + '/nginx/nginx.conf', 'server {}\n')
touch(big + '/grav/user/pages/08.home/default.md', '# Home')
touch(big + '/kiwix/Wiki/w.zim', 'Z' * 500)
touch(big + '/letsencrypt/live/kj6ttn.com/privkey.pem', 'KEY')
os.symlink('privkey.pem', big + '/letsencrypt/live/kj6ttn.com/link.pem')
os.symlink(big, aux + '/data')
state = os.path.join(tmp, 'state'); os.makedirs(state)
os.environ.update({'BACKUP_STATE_DIR': state, 'BACKUP_HOST_HOME': home, 'BACKUP_HOST_ROOT': host})
import backup_helper as bh
h = bh.Helper(state_dir=state, home=home, host=host, sock=os.path.join(tmp, 'nosock'), now=lambda: 1792700000)
path = h.make_system_backup(by='test')
with tarfile.open(path) as t:
    names = t.getnames()
    top = names[0].split('/')[0]
    data = t.getmember(top + '/auxcomm/data')
    check('data is stored as a folder, not a link', data.isdir(), data.type)
    check('the website settings inside it are in the backup', top + '/auxcomm/data/nginx/nginx.conf' in names, names[:20])
    check('the home page is in the backup', top + '/auxcomm/data/grav/user/pages/08.home/default.md' in names)
    check('the library is still left out (listed instead)', not any('/data/kiwix/' in n and n.endswith('.zim') for n in names))
    check('a link inside data stays a link', t.getmember(top + '/auxcomm/data/letsencrypt/live/kj6ttn.com/link.pem').issym())
    lst = t.extractfile(top + '/lists/kiwix-library.tsv').read().decode()
    check('the library list sees the book', 'w.zim' in lst, lst[:200])
# a link the backup cannot see -> a warning, not silence
os.remove(aux + '/data'); os.symlink('/nowhere/at/all', aux + '/data')
path2 = h.make_system_backup(by='test')
with tarfile.open(path2) as t:
    m = json.load(t.extractfile([n for n in t.getnames() if n.endswith('MANIFEST.json')][0]))
check('a data link it cannot follow is reported', any('NOT backed up' in w for w in m.get('warnings', [])), m.get('warnings'))
print('\n%s' % ('ALL PASSED' if not FAILS else '%d FAILED' % len(FAILS)))
sys.exit(1 if FAILS else 0)
