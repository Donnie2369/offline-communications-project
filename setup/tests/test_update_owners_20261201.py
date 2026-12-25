"""An update checks it can write every folder it must change before it changes anything (1 Dec 2026).

    python3 setup/tests/test_update_owners_20261201.py

The QTH had code folders from its first build that belonged to root.  The updater runs as the server's own user,
and the first release that added a file in one of them (winlink_forms/static/js/csrf.js) stopped there with a bare
"Permission denied".  Now setup/update_files.py checks first and names the fix (setup.sh owners), and
'update_files.py owners' lists the project's own files that belong to another account.

Run as root (the workbench), the checks themselves run as the 'nobody' account so folder permissions count; a
folder owned by root is made by the root part first.  Run as a normal user, the root-owned cases are skipped.
"""
import os
import pwd
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(TOP, 'setup'))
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


def w(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)
    if mode is not None:
        os.chmod(path, mode)


def listing(top, files):
    import hashlib
    lines = ['# test release list', '# version: 2026.12.1-test', '# files: %d' % len(files)]
    for rel in sorted(files):
        with open(os.path.join(top, rel), 'rb') as f:
            lines.append('%s  %s' % (hashlib.sha256(f.read()).hexdigest(), rel))
    os.makedirs(os.path.join(top, 'release'), exist_ok=True)
    with open(os.path.join(top, 'release', 'MANIFEST.txt'), 'w') as f:
        f.write('\n'.join(lines) + '\n')
    with open(os.path.join(top, 'release', 'MANIFEST.txt.minisig'), 'w') as f:
        f.write('untrusted comment: test\n')


OLD = {'winlink_forms/app.py': 'old app\n', 'winlink_forms/static/js/bootstrap.js': 'bootstrap\n',
       'winlink_forms/static/css/site.css': 'css\n', 'setup/x.sh': 'x\n'}


def build(work):
    """work/station (installed, with its list) and work/new (the new release: one changed file, one new file in
    static/js, static/css unchanged)."""
    st, new = os.path.join(work, 'station'), os.path.join(work, 'new')
    for rel, text in OLD.items():
        w(os.path.join(st, rel), text)
    listing(st, list(OLD))
    w(os.path.join(st, 'data', 'forms', 'x.json'), '{}\n')
    w(os.path.join(st, 'docker-compose.yml.backup.old'), 'old\n')
    nf = dict(OLD)
    nf['winlink_forms/app.py'] = 'new app\n'
    nf['winlink_forms/static/js/csrf.js'] = 'csrf\n'
    for rel, text in nf.items():
        w(os.path.join(new, rel), text)
    listing(new, list(nf))
    return st, new


def snapshot(top):
    out = {}
    for root, dirs, files in os.walk(top):
        for n in files:
            p = os.path.join(root, n)
            with open(p, 'rb') as f:
                out[os.path.relpath(p, top)] = f.read()
    return out


def checks(work, root_made):
    st, new = os.path.join(work, 'station'), os.path.join(work, 'new')
    bk = os.path.join(work, 'bk')
    os.makedirs(bk, exist_ok=True)
    installed = os.path.join(st, 'release', 'MANIFEST.txt')

    print('--- a folder the update must write in that this account can\'t ---')
    js = os.path.join(st, 'winlink_forms', 'static', 'js')
    if not root_made:
        os.chmod(js, 0o555)                   # as a normal user: not writable stands in for root-owned
    before = snapshot(st)
    files, remove = uf.plan(new, st, installed)
    bad = uf.blocked(new, st, files, remove)
    t('static/js is found before anything is copied', bad == ['winlink_forms/static/js'], bad)
    try:
        uf.copy(new, st, bk, installed, out=open(os.devnull, 'w'))
        t('copy refuses', False, 'it copied')
    except uf.Refused as e:
        msg = str(e)
        t('copy refuses with the plain line', msg.startswith("the update can't write in 1 of the server's folders"), msg)
        t('the line names the folder', 'winlink_forms/static/js' in msg, msg)
        t('the line gives the fix', 'bash setup/setup.sh owners' in msg and 'Install now again' in msg, msg)
        t('the line says it belongs to another account', 'it belongs to another account' in msg, msg)
    t('nothing changed in the server folder', snapshot(st) == before)
    t('nothing was put in the backup', not os.listdir(bk), os.listdir(bk))

    print('--- a folder this account can\'t write, with nothing in it changing, is not in the way ---')
    if not root_made:
        os.chmod(os.path.join(st, 'winlink_forms', 'static', 'css'), 0o555)
        bad = uf.blocked(new, st, files, remove)
        os.chmod(os.path.join(st, 'winlink_forms', 'static', 'css'), 0o755)
    t('static/css (all files the same) is not named', 'winlink_forms/static/css' not in bad, bad)

    print('--- the server folder itself not writable is named as such ---')
    msg2 = uf.blocked_message(['.', 'a/b', 'c', 'd'])
    t('"the server folder" and "and 1 more"', 'the server folder, a/b, c and 1 more' in msg2 and 'they belong' in msg2, msg2)
    os.environ['UPDATE_FILES_APP_HINT'] = '/home/n0call/docker/auxcomm'
    t('the fix line uses the real server folder', 'cd /home/n0call/docker/auxcomm && bash setup/setup.sh owners'
      in uf.blocked_message(['x']))
    del os.environ['UPDATE_FILES_APP_HINT']

    if root_made:
        print('--- owners: the project\'s own files that belong to another account ---')
        got = uf.owners(st)
        t('static/js and the file in it are listed', 'winlink_forms/static/js' in got
          and 'winlink_forms/static/js/bootstrap.js' in got, got)
        t('parents come before their files', got.index('winlink_forms/static/js') < got.index('winlink_forms/static/js/bootstrap.js'), got)
        t('root-owned static/css is listed too (setup gives it back)', 'winlink_forms/static/css' in got, got)
        t('the data folder is never listed', not any(g.startswith('data') for g in got), got)
        t('an old backup not in the list is never listed', 'docker-compose.yml.backup.old' not in got, got)
        t('files that are this account\'s are not listed', 'winlink_forms/app.py' not in got and 'setup' not in got, got)
        out = subprocess.run([sys.executable, os.path.join(TOP, 'setup', 'update_files.py'), 'owners', st],
                             capture_output=True, text=True)
        t('the command prints the same, one a line', out.returncode == 0 and out.stdout.split() == got, out)
    else:
        os.chmod(js, 0o755)
        print('  (skipped: owners with root-owned files needs the test run as root)')

    print('--- after the fix the update goes through ---')
    if root_made:
        return 'fix-needed'
    os.chmod(js, 0o755)
    uf.copy(new, st, bk, installed, out=open(os.devnull, 'w'))
    t('the new file is in', os.path.isfile(os.path.join(js, 'csrf.js')))
    return ''


def after_fix(work):
    st, new = os.path.join(work, 'station'), os.path.join(work, 'new')
    bk = os.path.join(work, 'bk')
    installed = os.path.join(st, 'release', 'MANIFEST.txt')
    t('owners lists nothing once given back', uf.owners(st) == [], uf.owners(st))
    uf.copy(new, st, bk, installed, out=open(os.devnull, 'w'))
    t('the update goes through', open(os.path.join(st, 'winlink_forms', 'static', 'js', 'csrf.js')).read() == 'csrf\n'
      and open(os.path.join(st, 'winlink_forms', 'app.py')).read() == 'new app\n')


def as_nobody(fn_name, work):
    """Run this file's `fn_name` as the nobody account; returns its (ok, fail) counts."""
    nb = pwd.getpwnam('nobody')
    p = subprocess.run([sys.executable, __file__, '--child', fn_name, work], capture_output=True, text=True,
                       preexec_fn=lambda: (os.setgid(nb.pw_gid), os.setuid(nb.pw_uid)))
    sys.stdout.write(p.stdout)
    if p.returncode not in (0, 1):
        sys.stdout.write(p.stderr)
    last = [ln for ln in p.stdout.splitlines() if ln.startswith('COUNTS ')]
    if not last:
        return 0, 1
    a, b = last[-1].split()[1:3]
    return int(a), int(b)


def main():
    global ok, fail
    if len(sys.argv) == 4 and sys.argv[1] == '--child':
        work = sys.argv[3]
        if sys.argv[2] == 'checks':
            r = checks(work, root_made=True)
            print('RESULT ' + r)
        else:
            after_fix(work)
        print('COUNTS %d %d' % (ok, fail))
        sys.exit(1 if fail else 0)

    print('--- the shell and setup carry the fix ---')
    steps = open(os.path.join(TOP, 'setup', 'hub-update-steps.sh')).read()
    t('hub-update-steps passes the server folder for the fix line', 'UPDATE_FILES_APP_HINT="$DEST"' in steps)
    t('hub-update-steps shows the line whole', '"the update can\'t write in "*) fail "$why"' in steps)
    setup = open(os.path.join(TOP, 'setup', 'setup.sh')).read()
    t('setup.sh has the owners stage', 'owners)   q_owners; exit $?;;' in setup and 'q_owners() {' in setup)
    t('setup.sh host fixes owners after the password', 'sudo -v || { rm -rf "$stage"; return 1; }\n    fix_owners' in setup)
    t('the fix changes one by one (no -R) and never follows links', "sudo chown -h \"$(id -u):$(id -g)\" --" in setup
      and 'chown -R' not in setup.split('fix_owners() {', 1)[1].split('\n}', 1)[0])
    t('bash -n setup.sh', subprocess.run(['bash', '-n', os.path.join(TOP, 'setup', 'setup.sh')]).returncode == 0)
    t('bash -n hub-update-steps.sh', subprocess.run(['bash', '-n', os.path.join(TOP, 'setup', 'hub-update-steps.sh')]).returncode == 0)
    guide = open(os.path.join(TOP, 'docs', 'GUIDE.md')).read()
    t('the guide has the fix', 'bash setup/setup.sh owners' in guide and "An update says it can't write in the server's folders" in guide)

    work = tempfile.mkdtemp(prefix='update-owners-test-')
    try:
        build(work)
        if os.getuid() == 0:
            try:
                nb = pwd.getpwnam('nobody')
            except KeyError:
                nb = None
            if nb is None:
                print('  (skipped: no nobody account)')
            else:
                os.chmod(work, 0o755)
                for root, dirs, files in os.walk(work):
                    for n in dirs + files:
                        os.lchown(os.path.join(root, n), nb.pw_uid, nb.pw_gid)
                os.lchown(work, nb.pw_uid, nb.pw_gid)
                js = os.path.join(work, 'station', 'winlink_forms', 'static', 'js')
                os.lchown(js, 0, 0)                                  # as the QTH's first build left it
                os.lchown(os.path.join(js, 'bootstrap.js'), 0, 0)
                css = os.path.join(work, 'station', 'winlink_forms', 'static', 'css')
                os.lchown(css, 0, 0)                                 # root-owned too, but nothing in it changes
                os.lchown(os.path.join(css, 'site.css'), 0, 0)
                os.lchown(os.path.join(work, 'station', 'docker-compose.yml.backup.old'), 0, 0)
                os.lchown(os.path.join(work, 'station', 'data', 'forms', 'x.json'), 0, 0)
                a, b = as_nobody('checks', work)
                ok += a
                fail += b
                # what 'setup.sh owners' does: chown -h each listed path, as root
                for rel in ('winlink_forms/static/js', 'winlink_forms/static/js/bootstrap.js',
                            'winlink_forms/static/css', 'winlink_forms/static/css/site.css'):
                    os.lchown(os.path.join(work, 'station', rel), nb.pw_uid, nb.pw_gid)
                a, b = as_nobody('after', work)
                ok += a
                fail += b
        else:
            checks(work, root_made=False)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print('\n%d ok, %d failed' % (ok, fail))
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    main()
