#!/usr/bin/env python3
"""check-pat.py - do our messages still reach Pat? Run before every release (26 Dec 2026).

    python3 setup/check-pat.py            the newest Pat, and the one before it (about 1 minute, needs internet)
    python3 setup/check-pat.py 1.1.0      only the versions named

Downloads the real Pat programs from Pat's own releases on GitHub into a temporary folder, starts each one on this
computer only, and hands it a made-up message the way the server does: the form, the built message read back, and
the outbox.  Nothing is sent and nothing here is changed.  Exit code 0 only if every version took the message.

A Pat version is put in docker-compose.yml only after it passes here.
"""
import glob, io, json, os, platform, re, shutil, socket, subprocess, sys, tarfile, tempfile, time, urllib.request

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TOP, 'winlink_forms'))
RELEASES = 'https://github.com/la5nta/pat/releases/download/v%s/pat_%s_linux_%s.tar.gz'
TEMPLATE = 'Check/Check.txt'


def versions():
    out = subprocess.run(['git', 'ls-remote', '--tags', '--refs', 'https://github.com/la5nta/pat.git'],
                         capture_output=True, text=True, timeout=60).stdout
    found = sorted({tuple(map(int, m)) for m in re.findall(r'refs/tags/v(\d+)\.(\d+)\.(\d+)$', out, re.M)})
    return ['.'.join(map(str, v)) for v in found[-2:]]


def fetch(version, folder):
    arch = {'x86_64': 'amd64', 'aarch64': 'arm64'}.get(platform.machine(), platform.machine())
    with urllib.request.urlopen(RELEASES % (version, version, arch), timeout=120) as r:
        data = r.read()
    path = os.path.join(folder, 'pat-' + version)
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        member = next(m for m in t.getmembers() if m.isfile() and os.path.basename(m.name) == 'pat')
        with open(path, 'wb') as f:
            shutil.copyfileobj(t.extractfile(member), f)
    os.chmod(path, 0o755)
    return path


def try_one(program, folder):
    """'' when every step worked, else what went wrong."""
    from flask import Flask
    import direct_rri_welfare as pat
    import pat_check
    work = tempfile.mkdtemp(dir=folder)
    forms = os.path.join(work, 'forms')
    os.makedirs(os.path.join(forms, 'Check'))
    with open(os.path.join(forms, TEMPLATE), 'w') as f:
        f.write('Subject: <var Subjectline>\nTo: <var Mailthisto>\nMsg:\n<var MsgToSend>\n')
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    config = os.path.join(work, 'config.json')
    with open(config, 'w') as f:
        json.dump({'mycall': 'N0CALL', 'http_addr': '127.0.0.1:%d' % port, 'listen': []}, f)
    log = open(os.path.join(work, 'out'), 'w')
    run = subprocess.Popen([program, '--config', config, '--mbox', os.path.join(work, 'mailbox'), '--forms', forms,
                            '--log', os.path.join(work, 'log'), '--event-log', os.path.join(work, 'events'), 'http'],
                           stdout=log, stderr=subprocess.STDOUT)
    try:
        app = Flask('check-pat')
        app.config['PAT_BASE_URL'] = 'http://127.0.0.1:%d' % port
        for _ in range(60):
            try:
                urllib.request.urlopen(app.config['PAT_BASE_URL'] + '/api/status', timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            return 'it did not start'
        ok, why = pat_check.hand_over(app, TEMPLATE)
        if not ok:
            return why
        with app.app_context():
            key = '123456'
            pat._pat_post_form_submission(TEMPLATE, dict(pat_check.FIELDS), key)
            ok, answer = pat._post_to_pat_outbox_from_form('NOBODY', key, 'PAT CHECK', 'PAT CHECK')
        if not ok:
            return 'the outbox refused it: %s' % str(answer)[:200]
        if len(glob.glob(os.path.join(work, 'mailbox', '*', 'out', '*'))) != 1:
            return 'the message is not in the outbox'
        return ''
    finally:
        run.kill()
        run.wait()
        log.close()


def main():
    print('Handing a made-up message to the real Pat programs (about 1 minute, nothing is sent)...', flush=True)
    folder = tempfile.mkdtemp(prefix='check-pat-')
    bad = 0
    try:
        want = sys.argv[1:] or versions()
        if not want:
            print('STOP: could not read the list of Pat versions (internet?).')
            return 2
        for v in want:
            try:
                why = try_one(fetch(v, folder), folder)
            except Exception as e:                       # no internet, no such version
                why = 'could not be tried: %s' % str(e)[:200]
            print('  %s  Pat %s%s' % ('FAIL' if why else 'OK  ', v, ': ' + why if why else ''), flush=True)
            bad += bool(why)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print('STOP: do not release until this is fixed.' if bad else 'PASS: every version tried takes our messages.')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
