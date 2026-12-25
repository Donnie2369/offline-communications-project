#!/usr/bin/env python3
"""kj6ttn-tamper: has any program file on this server changed? (the owner's to-do, 26 Oct 2026)

Runs as root from /etc/cron.d/kj6ttn-tamper every 5 minutes.  READS ONLY, except its own files:
  /var/lib/kj6ttn-tamper/baseline.json   the approved fingerprints (root only, so the website can't change them)
  <APP>/data/forms/submissions/manager/tamper/status.json    what the Manager shows (no file contents, only names)
  <APP>/data/forms/submissions/manager/tamper/history.jsonl  every check that found something, and every accept

It fingerprints (SHA-256) the server's programs: the forms program and the helpers, the website settings,
the public Info pages, Grav's theme and plugins, Docker settings, timed jobs, services, SSH and sudo
settings, and which Docker image every running container uses.  Content people add (messages, library,
File Browser, Grav pages, the Manager's own settings) is not watched: it changes all the time.

After a real install: the Manager's "Accept these changes" (admin) writes accept.json; this script sees
it on its next run, takes the new fingerprints as approved and logs who accepted.  Installers may write
the same file themselves.  Usage by hand:  sudo kj6ttn-tamper [--accept "why"] [--print]
"""
import fnmatch, hashlib, json, os, subprocess, sys, time

APP = os.environ.get('AUXCOMM_DIR', '/home/kj6ttn/docker/auxcomm')
STATE = '/var/lib/kj6ttn-tamper'
OUT = os.path.join(APP, 'data/forms/submissions/manager/tamper')

WATCH_DIRS = ['winlink_forms', 'winlink_forms_public', 'backup', 'recovery_kit', 'usb_handoff', 'netwatch',
              'noaa', 'setup', 'host', 'cert_helper', 'zim_maker', 'kiwix-zim-updater',
              'data/info', 'data/grav/user/themes', 'data/grav/user/plugins']
WATCH_FILES = ['data/nginx/nginx.conf', 'data/grav/php/8.2/fpm/php.ini']
WATCH_GLOBS = ['docker-compose*.yml', '*.sh']
SKIP = ['*/__pycache__/*', '*.pyc', '*/.git/*', '*.log', '*/node_modules/*',
        'winlink_forms/forms/*', 'winlink_forms_public/forms/*', 'winlink_forms.back/*',
        'data/info/media/*', 'data/info/reports/*', 'data/info/data/*', '*/cache/*', '*.bak*', '*~']
HOST = ['/etc/cron.d', '/etc/crontab', '/etc/systemd/system', '/etc/sudoers', '/etc/sudoers.d',
        '/etc/ssh/sshd_config', '/etc/ssh/sshd_config.d', '/etc/docker/daemon.json', '/etc/passwd',
        '/etc/group', '/root/.ssh/authorized_keys', '/home/kj6ttn/.ssh/authorized_keys',
        '/usr/local/sbin', '/usr/local/bin', '/etc/apt/sources.list.d', '/etc/netplan']
MAX_FILES = 60000


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def skipped(rel):
    return any(fnmatch.fnmatch(rel, p) for p in SKIP)


def walk(root, label_root, out):
    if os.path.isfile(root):
        out[label_root] = root
        return
    for dp, dns, fns in os.walk(root, followlinks=False):
        dns[:] = [d for d in dns if not skipped(os.path.relpath(os.path.join(dp, d), APP) + '/x')]
        for fn in fns:
            p = os.path.join(dp, fn)
            if os.path.islink(p) or not os.path.isfile(p):
                continue
            rel = os.path.relpath(p, APP) if p.startswith(APP + '/') else p
            if not skipped(rel):
                out[rel] = p
            if len(out) > MAX_FILES:
                return


def fingerprints():
    files = {}
    for d in WATCH_DIRS:
        p = os.path.join(APP, d)
        if os.path.isdir(p):
            walk(p, d, files)
    for f in WATCH_FILES:
        p = os.path.join(APP, f)
        if os.path.isfile(p):
            files[f] = p
    for g in WATCH_GLOBS:
        for name in sorted(os.listdir(APP)):
            if fnmatch.fnmatch(name, g) and os.path.isfile(os.path.join(APP, name)):
                files[name] = os.path.join(APP, name)
    for h in HOST:
        if os.path.exists(h):
            walk(h, h, files)
    fp, unread = {}, []
    for rel, p in files.items():
        try:
            fp[rel] = sha(p)
        except OSError:
            unread.append(rel)
    images = {}
    try:
        names = subprocess.run(['docker', 'ps', '--format', '{{.Names}}'], capture_output=True, text=True,
                               timeout=30).stdout.split()
        for n in names:
            img = subprocess.run(['docker', 'inspect', '-f', '{{.Image}}', n], capture_output=True, text=True,
                                 timeout=30).stdout.strip()
            if img:
                images[n] = img
    except Exception as e:
        unread.append('docker: %s' % e)
    return fp, images, unread


def load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write(path, data, mode=0o644, owner_like=None):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1)
    os.chmod(tmp, mode)
    if owner_like:
        try:
            st = os.stat(owner_like)
            os.chown(tmp, st.st_uid, st.st_gid)
        except OSError:
            pass
    os.replace(tmp, path)


def history(entry):
    p = os.path.join(OUT, 'history.jsonl')
    with open(p, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry) + '\n')
    try:
        st = os.stat(OUT); os.chown(p, st.st_uid, st.st_gid); os.chmod(p, 0o644)
    except OSError:
        pass


def main(argv):
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    try:
        st = os.stat(os.path.dirname(OUT)); os.chown(OUT, st.st_uid, st.st_gid)
    except OSError:
        pass
    base_path = os.path.join(STATE, 'baseline.json')
    base = load(base_path, None)
    fp, images, unread = fingerprints()
    accept_file = os.path.join(OUT, 'accept.json')
    req = load(accept_file, None) if os.path.exists(accept_file) else None
    by_hand = '--accept' in argv
    if base is None or req is not None or by_hand:
        if base is None:
            why = 'first fingerprints'
        elif by_hand:
            i = argv.index('--accept')
            why = 'accepted by hand' + ((': ' + argv[i + 1]) if len(argv) > i + 1 else '')
        else:
            why = 'accepted by %s%s' % (req.get('by') or 'an admin', (': ' + req['why']) if req.get('why') else '')
        old = base or {}
        changed = sorted(k for k in fp if k in old.get('files', {}) and old['files'][k] != fp[k])
        base = {'at': now(), 'why': why, 'files': fp, 'images': images}
        write(base_path, base, 0o600)
        if req is not None:
            try:
                os.remove(accept_file)
            except OSError:
                pass
        history({'at': now(), 'event': 'accepted', 'why': why, 'files': len(fp), 'changed_before': len(changed)})
    bf, bi = base.get('files', {}), base.get('images', {})
    changed = sorted(k for k in fp if k in bf and bf[k] != fp[k])
    added = sorted(k for k in fp if k not in bf)
    removed = sorted(k for k in bf if k not in fp)
    img_changed = sorted(n for n in images if n in bi and bi[n] != images[n])
    img_new = sorted(n for n in images if n not in bi)
    n = len(changed) + len(added) + len(removed) + len(img_changed) + len(img_new)
    status = {'updated': now(), 'baseline_at': base.get('at'), 'baseline_why': base.get('why'),
              'watched': len(fp), 'containers': len(images), 'unread': unread[:20],
              'changed': changed[:200], 'added': added[:200], 'removed': removed[:200],
              'images_changed': img_changed, 'images_new': img_new, 'count': n,
              'level': 'red' if n else ''}
    prev = load(os.path.join(OUT, 'status.json'), {})
    write(os.path.join(OUT, 'status.json'), status, 0o644, owner_like=os.path.dirname(OUT))
    if n and n != prev.get('count'):
        history({'at': now(), 'event': 'found', 'count': n, 'changed': changed[:20], 'added': added[:20],
                 'removed': removed[:20], 'images_changed': img_changed, 'images_new': img_new})
    if '--print' in argv:
        print(json.dumps(status, indent=1)[:4000])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
