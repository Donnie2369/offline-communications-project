"""Checks for the system backup helper and restore.sh (2026-10-15).

Run: python tests/test_backup_helper.py   (restore.sh check mode needs root)
"""
import http.server
import json
import os
import socketserver
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
FAILS = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label)
    if not cond:
        FAILS.append(label)
        print('       ', str(detail)[:900])


def touch(path, data=b'x', mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    if mode is not None:
        os.chmod(path, mode)


tmp = tempfile.mkdtemp()
home, host = os.path.join(tmp, 'home'), os.path.join(tmp, 'host')
aux = os.path.join(home, 'docker/auxcomm')
state = os.path.join(aux, 'data/forms/submissions/manager/backup')
os.environ.update({'BACKUP_STATE_DIR': state, 'BACKUP_HOST_HOME': home, 'BACKUP_HOST_ROOT': host})

# --- a fake server ----------------------------------------------------------
touch(aux + '/docker-compose.yml', 'services:\n  forms:\n    volumes:\n      - /home/kj6ttn/docker/auxcomm/data/forms:/x\n')
touch(aux + '/docker-compose.shelterdns.yml', 'services:\n  dns:\n    command: ["--answer", "192.168.10.83"]\n')
touch(aux + '/docker-compose.captive.yml', 'services: {}\n')
touch(aux + '/winlink_forms/.env', 'ADMIN_PASSWORD=secret\n')
touch(aux + '/winlink_forms/app.py', 'print(1)\n')
touch(aux + '/winlink_forms/__pycache__/app.cpython-39.pyc', 'junk')
touch(aux + '/winlink_forms.bak-before-tonight-20261015/app.py', 'old')
touch(aux + '/docker-compose.yml.bak-before-ent-20261015', 'old compose')
touch(aux + '/data/nginx/nginx.conf', 'server { server_name 192.168.10.83; }\n')
touch(aux + '/data/forms/submissions/message_log.jsonl', '{"a":1}\n')
touch(aux + '/data/forms/submissions/manager/backup/unifi/unifi-20261016-050000.unf', 'UNF')
touch(aux + '/data/pat/mailbox/KJ6TTN/out/abc.b2f', 'msg')
touch(aux + '/data/grav/user/pages/01.home/default.md', '# Home')
touch(aux + '/data/grav/backup/huge.zip', b'Z' * 5000)
touch(aux + '/data/kiwix/Wiki/wikipedia_en_all.zim', b'Z' * 7000)
touch(aux + '/data/kiwix/Stack Exchange/ham.stackexchange.com_en_all_2026-08.zim', b'Z' * 3000)
touch(aux + '/data/kiwix/Wiki/x.zim.part', b'Z' * 10)
touch(aux + '/data/filebrowser/data/Music/Roy Orbison/Unknown Album/01 - Crying.mp3', b'M' * 4000)
touch(aux + '/data/filebrowser/filebrowser.db', 'db')
touch(aux + '/data/recovery-kit/os/ubuntu.iso', b'I' * 6000)
touch(aux + '/data/info/data/music-index.json', '{}')
touch(aux + '/data/letsencrypt/live/kj6ttn.com/privkey.pem', 'KEY', 0o600)
os.symlink('privkey.pem', aux + '/data/letsencrypt/live/kj6ttn.com/key-link.pem')
touch(home + '/.ssh/authorized_keys', 'ssh-ed25519 AAAA opuser\n')
touch(home + '/.bash_history', 'secret commands')
touch(home + '/restore-inventory.sh', '#!/bin/bash\n')
touch(home + '/library_check.py', 'print(1)\n')
touch(host + '/etc/weewx/weewx.conf', 'station_type = Vantage\n')
os.makedirs(host + '/var/lib/weewx')
db = sqlite3.connect(host + '/var/lib/weewx/weewx.sdb')
db.execute('create table archive (dateTime int, outTemp real)')
db.executemany('insert into archive values (?, ?)', [(i, 60.0 + i) for i in range(500)])
db.commit()
db.close()
touch(host + '/var/www/html/weewx/index.html', '<html>weather</html>')
touch(host + '/etc/samba/smb.conf', '[share]\n')
touch(host + '/var/lib/tailscale/tailscaled.state', '{}')
touch(host + '/etc/docker/daemon.json', '{"log-opts": {"max-size": "10m"}}')
touch(host + '/etc/ssh/sshd_config', 'Port 22\n')
touch(host + '/etc/netplan/01-myconfig.yaml', 'network: {}\n')
touch(host + '/etc/fstab', '/ ext4\n')
touch(host + '/etc/hosts', '127.0.0.1 localhost\n')
touch(host + '/etc/cron.d/certbot', '0 */12 * * * root certbot -q renew\n')
touch(host + '/etc/shadow', 'root:$6$secret')       # must never be taken
touch(host + '/var/lib/dpkg/status', 'Package: weewx\nStatus: install ok installed\n\nPackage: gone\nStatus: deinstall ok config-files\n\nPackage: samba\nStatus: install ok installed\n')

# --- a fake Docker ----------------------------------------------------------
CONTAINERS = {
    'c1': {'Name': '/nginx', 'Image': 'sha256:n', 'Config': {'Image': 'nginx:1.31-alpine', 'Labels': {
        'com.docker.compose.project': 'auxcomm', 'com.docker.compose.service': 'nginx'}, 'Cmd': None, 'Env': ['PATH=/x']},
        'HostConfig': {'RestartPolicy': {'Name': 'always'}, 'PortBindings': {'443/tcp': [{'HostIp': '', 'HostPort': '443'}]}},
        'State': {'Status': 'running'}, 'Mounts': [], 'NetworkSettings': {'Networks': {'auxcomm_eoc': {}}}},
    'c2': {'Name': '/kiwix_server_leisure_reading', 'Image': 'sha256:k', 'Config': {
        'Image': 'ghcr.io/kiwix/kiwix-serve:latest', 'Labels': {}, 'Cmd': ['--urlRootLocation', 'resources/leisure-reading', '*.zim'],
        'Entrypoint': ['/usr/local/bin/start.sh'], 'Env': ['PATH=/x', "TITLE=Don't panic"]},
        'HostConfig': {'RestartPolicy': {'Name': 'unless-stopped'}, 'PortBindings': {}},
        'State': {'Status': 'running'},
        'Mounts': [{'Type': 'bind', 'Source': '/home/kj6ttn/docker/auxcomm/data/kiwix/Leisure/Reading', 'Destination': '/data', 'RW': False}],
        'NetworkSettings': {'Networks': {'auxcomm_eoc': {}}}},
    'c3': {'Name': '/unifi-controller', 'Image': 'sha256:u', 'Config': {'Image': 'lscr.io/linuxserver/unifi-network-application', 'Labels': {}},
           'HostConfig': {'RestartPolicy': {'Name': 'no'}, 'PortBindings': {'8080/tcp': [{'HostIp': '', 'HostPort': '8180'}]}},
           'State': {'Status': 'exited'}, 'Mounts': [{'Type': 'volume', 'Name': '84ad83f7efc3', 'Destination': '/config', 'RW': True}],
           'NetworkSettings': {'Networks': {'bridge': {}}}},
}


class DockerAPI(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        p = self.path
        if p.startswith('/containers/json'):
            body = [{'Id': k} for k in CONTAINERS]
        elif p.startswith('/containers/'):
            body = CONTAINERS.get(p.split('/')[2])
        elif p.startswith('/images/json'):
            body = [{'RepoTags': ['nginx:1.31-alpine'], 'RepoDigests': ['nginx@sha256:4a73'], 'Id': 'sha256:n', 'Size': 5}]
        elif p.startswith('/volumes'):
            body = {'Volumes': [{'Name': '84ad83f7efc3', 'Mountpoint': '/var/lib/docker/volumes/84ad'},
                                {'Name': 'f5addc21', 'Mountpoint': '/var/lib/docker/volumes/f5ad'}]}
        else:
            body = None
        data = json.dumps(body).encode()
        self.send_response(200 if body is not None else 404)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def get_request(self):
        req, _ = super().get_request()
        return req, ('local', 0)


sock = os.path.join(tmp, 'docker.sock')
srv = UnixServer(sock, DockerAPI)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ['BACKUP_DOCKER_SOCK'] = sock

import backup_helper as bh  # noqa: E402

print('--- making a system backup ---')
clock = [time.mktime((2026, 10, 16, 5, 0, 0, 0, 0, 0)) - time.timezone]
h = bh.Helper(state_dir=state, home=home, host=host, sock=sock, now=lambda: clock[0])
check('nothing happens without a request', h.run_once() is False)
with open(os.path.join(state, 'request.json'), 'w') as f:
    json.dump({'action': 'system', 'by': 'admin'}, f)
check('a request is taken and removed', h.run_once() is True and not os.path.exists(os.path.join(state, 'request.json')))
st = json.load(open(os.path.join(state, 'status.json')))
check('status says it is done, with no error', st['state'] == 'idle' and not st.get('error') and len(st['backups']) == 1, st)
b = st['backups'][0]
path = os.path.join(state, 'files', b['name'])
check('the file is named by the time, readable by the owner only', b['name'] == 'system-backup-20261016-0500Z.tar.gz'
      and oct(os.stat(path).st_mode)[-3:] == '600' and b['by'] == 'admin' and len(b['sha256']) == 64, (b, oct(os.stat(path).st_mode)))

with tarfile.open(path) as t:
    names = t.getnames()
    top = 'system-backup-20261016-0500Z/'
    has = lambda n: (top + n) in names           # noqa: E731
    read = lambda n: t.extractfile(top + n).read().decode()  # noqa: E731
    check('compose files, .env, code, nginx, records, Pat, Grav pages, File Browser settings, UniFi file are in',
          all(has(n) for n in ['auxcomm/docker-compose.yml', 'auxcomm/docker-compose.shelterdns.yml', 'auxcomm/docker-compose.captive.yml',
                               'auxcomm/winlink_forms/.env', 'auxcomm/winlink_forms/app.py', 'auxcomm/data/nginx/nginx.conf',
                               'auxcomm/data/forms/submissions/message_log.jsonl', 'auxcomm/data/pat/mailbox/KJ6TTN/out/abc.b2f',
                               'auxcomm/data/grav/user/pages/01.home/default.md', 'auxcomm/data/filebrowser/filebrowser.db',
                               'auxcomm/data/forms/submissions/manager/backup/unifi/unifi-20261016-050000.unf',
                               'auxcomm/data/letsencrypt/live/kj6ttn.com/privkey.pem']), [n for n in names if 'auxcomm' in n][:80])
    link = t.getmember(top + 'auxcomm/data/letsencrypt/live/kj6ttn.com/key-link.pem')
    check('links stay links', link.issym() and link.linkname == 'privkey.pem')
    check('the big data, old backups, Grav backups, caches and earlier system backups are left out',
          not any(('data/kiwix/' in n or 'data/filebrowser/data/' in n or 'data/recovery-kit/' in n or 'grav/backup/' in n
                   or '__pycache__' in n or '.bak-before-' in n or 'backup/files/' in n or 'info/data/' in n) for n in names),
          [n for n in names if 'kiwix' in n or 'bak' in n or 'files/' in n])
    check('WeeWX settings, weather database, web pages; Samba, Tailscale, daemon.json, SSH, netplan, fstab, cron are in',
          all(has(n) for n in ['host/etc/weewx/weewx.conf', 'host/var/lib/weewx/weewx.sdb', 'host/var/www/html/weewx/index.html',
                               'host/etc/samba/smb.conf', 'host/var/lib/tailscale/tailscaled.state', 'host/etc/docker/daemon.json',
                               'host/etc/ssh/sshd_config', 'host/etc/netplan/01-myconfig.yaml', 'host/etc/fstab',
                               'host/etc/cron.d/certbot', 'host/home/.ssh/authorized_keys', 'host/home/restore-inventory.sh',
                               'host/home/library_check.py']))
    check('nothing else from /etc or the home folder (no shadow, no shell history)',
          not any(n.endswith('/shadow') or n.endswith('.bash_history') for n in names))
    dbf = os.path.join(tmp, 'w.sdb')
    with open(dbf, 'wb') as f:
        f.write(t.extractfile(top + 'host/var/lib/weewx/weewx.sdb').read())
    rows = sqlite3.connect(dbf).execute('select count(*) from archive').fetchone()[0]
    check('the weather database is a working copy with every reading', rows == 500, rows)
    facts = json.loads(read('docker/containers.json'))
    byhand = sorted(c['name'] for c in facts['containers'] if c['made_by_hand'])
    check('every container is described, and the hand-made ones are marked',
          byhand == ['kiwix_server_leisure_reading', 'unifi-controller'] and len(facts['containers']) == 3, byhand)
    vols = {v['name']: v['used_by'] for v in facts['volumes']}
    check('volumes say which container uses them; leftovers have none', vols == {'84ad83f7efc3': ['unifi-controller'], 'f5addc21': []}, vols)
    run = read('docker/run-by-hand.sh')
    check('run-by-hand.sh has a docker run line for each hand-made container, with mounts, ports and arguments',
          "docker run -d --name kiwix_server_leisure_reading" in run and "--restart unless-stopped" in run
          and "-v '/home/kj6ttn/docker/auxcomm/data/kiwix/Leisure/Reading:/data:ro'" in run and "'resources/leisure-reading'" in run
          and "-e 'TITLE=Don'\\''t panic'" in run and '-p 8180:8080' in run and 'nginx' not in run.split('kiwix')[0].replace('nginx', '', 0)
          and '--name nginx' not in run, run)
    check('image versions are recorded', 'nginx@sha256:4a73' in read('docker/images.txt'))
    lib = read('lists/kiwix-library.tsv')
    check('the library is listed by folder, name and size (half-done downloads too)',
          'Wiki\twikipedia_en_all.zim\t7000' in lib and 'Stack Exchange\tham.stackexchange.com_en_all_2026-08.zim\t3000' in lib, lib)
    check('File Browser files and the Recovery Kit are listed', 'Roy Orbison/Unknown Album\t01 - Crying.mp3\t4000' in read('lists/filebrowser-files.tsv')
          and 'os\tubuntu.iso\t6000' in read('lists/recovery-kit.tsv'))
    check('installed Ubuntu packages are listed (removed ones are not)', read('lists/ubuntu-packages.txt') == 'samba\nweewx\n')
    m = json.loads(read('MANIFEST.json'))
    check('the manifest records the old folder, compose files, what was missing and the list sizes',
          m['server_folder'] == '/home/kj6ttn/docker/auxcomm' and m['compose_files'] == [
              'docker-compose.captive.yml', 'docker-compose.shelterdns.yml', 'docker-compose.yml']
          and 'Tailscale state' in m['ubuntu_items_found'] and 'Samba settings' in m['ubuntu_items_found']
          and 'lldpd settings' in m['ubuntu_items_missing'] and m['big_files_listed']['kiwix-library.tsv']['bytes'] == 10010, m)
    check('RESTORE.txt and an executable restore.sh are inside', has('RESTORE.txt') and t.getmember(top + 'restore.sh').mode & 0o111)

print('\n--- keeping the last 5, and failures ---')
for i in range(1, 7):
    clock[0] += 3600
    with open(os.path.join(state, 'request.json'), 'w') as f:
        json.dump({'action': 'system', 'by': 'admin'}, f)
    h.run_once()
names = sorted(os.listdir(os.path.join(state, 'files')))
check('only the last 5 are kept', len(names) == 5 and names[0] == 'system-backup-20261016-0200Z.tar.gz'.replace('0200', '0700')
      or (len(names) == 5 and names[-1].startswith('system-backup-20261016-1100Z')), names)
keep = set(json.load(open(os.path.join(state, 'status.json')))['made'])
check('and their notes with them', keep == set(names), (keep, names))
touch(os.path.join(state, 'files', 'my-own-file.txt'), 'mine')
clock[0] += 3600
with open(os.path.join(state, 'request.json'), 'w') as f:
    json.dump({'action': 'system'}, f)
h.run_once()
check('a file the helper did not make is never removed', os.path.exists(os.path.join(state, 'files', 'my-own-file.txt')))

old_max = bh.MAX_BYTES
bh.MAX_BYTES = 2000
clock[0] += 3600
with open(os.path.join(state, 'request.json'), 'w') as f:
    json.dump({'action': 'system'}, f)
h.run_once()
st = json.load(open(os.path.join(state, 'status.json')))
check('a backup that grows too big is stopped, nothing half-made is kept, and the reason is shown',
      'grew past' in st.get('error', '') and not any(n.endswith('.part') for n in os.listdir(os.path.join(state, 'files')))
      and len([n for n in os.listdir(os.path.join(state, 'files')) if n.startswith('system-backup-')]) == 5, st.get('error'))
bh.MAX_BYTES = old_max

os.chmod(host + '/var/lib/tailscale/tailscaled.state', 0o000)
clock[0] += 3600
with open(os.path.join(state, 'request.json'), 'w') as f:
    json.dump({'action': 'system'}, f)
h.run_once()
st = json.load(open(os.path.join(state, 'status.json')))
if os.geteuid() != 0:
    check('an unreadable file is a warning, not a failure', not st.get('error') and any('tailscaled.state' in w for w in st['backups'][0]['warnings']), st['backups'][0])
os.chmod(host + '/var/lib/tailscale/tailscaled.state', 0o644)

print('\n--- restore.sh, check only (changes nothing) ---')
newest = os.path.join(state, 'files', sorted(n for n in os.listdir(os.path.join(state, 'files')) if n.startswith('system-'))[-1])
out_dir = os.path.join(tmp, 'restore')
os.makedirs(out_dir)
with tarfile.open(newest) as t:
    t.extractall(out_dir)
top = [d for d in os.listdir(out_dir)][0]
if os.geteuid() == 0:
    before = subprocess.run(['find', '/etc', '-newer', newest], capture_output=True, text=True).stdout
    r = subprocess.run(['bash', os.path.join(out_dir, top, 'restore.sh')], capture_output=True, text=True,
                       env=dict(os.environ, SUDO_USER='nobody'), timeout=60)
    out = r.stdout + r.stderr
    check('it runs to the end, says nothing was changed, and lists what it would do',
          r.returncode == 0 and 'Nothing was changed' in out and 'CHECK ONLY' in out and 'would copy the Docker folder' in out, out[-3000:])
    check('it notices the folder will move and the address differs',
          'Old folder:  /home/kj6ttn/docker/auxcomm' in out and 'Old address: 192.168.10.83' in out
          and 'old folder name appears in' in out, out[:2000])
    check('it lists the big data from the backup', 'kiwix-library: 3 files' in out, out)
    check('and the by-hand steps', 'smbpasswd' in out and 'run-by-hand.sh' in out and 'power on after power loss' in out)
    after = subprocess.run(['find', '/etc', '-newer', newest], capture_output=True, text=True).stdout
    check('nothing in /etc was touched', before == after)
else:
    print('  (skipped: needs root)')

print()
if FAILS:
    print('%d FAILURE(S):' % len(FAILS))
    for f in FAILS:
        print('  -', f)
    sys.exit(1)
print('all checks passed')
