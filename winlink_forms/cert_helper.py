"""Certificate helper (2026-10-18 22:34): "Renew now" for the website certificate.

The certificate (Let's Encrypt, kj6ttn.com and hamradiocomms.org, proved through
Cloudflare DNS) already renews by itself: a nightly job on the server at 03:00
runs certbot, which renews once fewer than 30 days are left.  This helper lets
an admin renew it early from the Manager while there is internet, so a fresh
certificate (about 90 days) is on hand before an outage.

It runs exactly what the nightly job runs, plus --force-renewal:

    certbot renew --force-renewal --dns-cloudflare
            --dns-cloudflare-credentials /cloudflare/credentials.ini

in a throwaway certbot container (the same image and folders as the nightly
job), then reloads nginx so the new certificate is used at once.

How it talks to the Manager: the forms app writes ``request.json`` into
``<submissions>/manager/cert``; this writes ``status.json`` there.  No network
of its own; it only talks to Docker (like the ZIM maker).
"""

import json
import os
import sys
import time
from datetime import datetime, timezone

from zim_maker import Docker, DockerError

STATE = os.environ.get('CERT_STATE_DIR', '/app/submissions/manager/cert')
IMAGE = os.environ.get('CERTBOT_IMAGE', 'certbot/dns-cloudflare:v5.11.0')
LE_HOST = os.environ.get('CERT_LE_HOST', '/home/kj6ttn/docker/auxcomm/data/letsencrypt')
CF_HOST = os.environ.get('CERT_CF_HOST', '/home/kj6ttn/docker/auxcomm/data/certbot/cloudflare')
NGINX = os.environ.get('CERT_NGINX', 'nginx')
SOCKET = os.environ.get('CERT_DOCKER_SOCKET', '/var/run/docker.sock')
POLL = float(os.environ.get('CERT_POLL_SECONDS', '5'))
# Pat restarts (2026-10-22): after the Manager writes a new tactical call into Pat's settings, Pat must be
# restarted to read them.  The forms program asks in <submissions>/manager/pat/request.json.
PAT_STATE = os.environ.get('PAT_STATE_DIR', '/app/submissions/manager/pat')
PAT = os.environ.get('PAT_CONTAINER', 'pat')
LIMIT = float(os.environ.get('CERT_RUN_MINUTES', '15')) * 60
CMD = ['renew', '--force-renewal', '--non-interactive', '--dns-cloudflare',
       '--dns-cloudflare-credentials', '/cloudflare/credentials.ini']


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def _read(name, default=None):
    try:
        with open(os.path.join(STATE, name), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(name, data) -> None:
    os.makedirs(STATE, exist_ok=True)
    path = os.path.join(STATE, name)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def _history(entry) -> None:
    try:
        with open(os.path.join(STATE, 'history.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps(entry) + '\n')
    except OSError:
        pass


def reload_nginx(docker: Docker):
    """nginx -s reload inside the nginx container. Returns (ok, detail)."""
    status, data = docker._call('POST', '/containers/%s/exec' % NGINX,
                                {'Cmd': ['nginx', '-s', 'reload'], 'AttachStdout': True, 'AttachStderr': True})
    if status != 201:
        return False, 'Docker would not run the nginx reload (%s)' % status
    eid = json.loads(data.decode('utf-8'))['Id']
    docker._call('POST', '/exec/%s/start' % eid, {'Detach': False, 'Tty': False}, timeout=60)
    status, data = docker._call('GET', '/exec/%s/json' % eid)
    code = json.loads(data.decode('utf-8')).get('ExitCode') if status == 200 else None
    return code == 0, '' if code == 0 else 'nginx reload ended with code %s' % code


def renew(docker: Docker, request: dict, clock=time.time, sleep=time.sleep) -> dict:
    """One forced renewal. Returns the status written for the Manager."""
    started = now()
    _write('status.json', {'state': 'running', 'by': request.get('by', ''), 'asked_at': request.get('at', ''),
                           'started_at': started, 'text': 'Asking Let\'s Encrypt for a new certificate…'})
    name = 'kj6ttn-cert-renew-%d' % int(clock())
    cid, code, log, text, ok = '', None, '', '', False
    try:
        if not docker.image_present(IMAGE):
            raise DockerError('the certbot image (%s) is not on the server' % IMAGE)
        cid = docker.create(name, {
            'Image': IMAGE, 'Cmd': CMD,
            'HostConfig': {'Binds': ['%s:/etc/letsencrypt' % LE_HOST, '%s:/cloudflare:ro' % CF_HOST],
                           'NetworkMode': 'bridge'},
            'Labels': {'kj6ttn.role': 'cert-renew'},
        })
        docker.start(cid)
        deadline = clock() + LIMIT
        while True:
            info = docker.inspect(cid) or {}
            st = info.get('State') or {}
            if not st.get('Running'):
                code = st.get('ExitCode')
                break
            if clock() > deadline:
                docker.stop(cid)
                code = 'timeout'
                break
            sleep(POLL)
        log = docker.logs(cid, tail=60)
    except DockerError as e:
        text = 'Not renewed: %s.' % e
    finally:
        if cid:
            try:
                docker.remove(cid)
            except DockerError:
                pass
    if code == 0:
        reloaded, detail = reload_nginx(docker)
        ok = True
        text = ('Renewed. nginx reloaded: the new certificate is in use.' if reloaded else
                'Renewed, but nginx did not reload (%s): the new certificate is used after the next '
                'restart or the nightly job.' % detail)
    elif code == 'timeout':
        text = 'Not renewed: certbot took longer than %d minutes and was stopped.' % (LIMIT // 60)
    elif code is not None:
        low = log.lower()
        why = ('Let\'s Encrypt\'s weekly limit was reached (5 certificates a week for the same names); try again in a few days'
               if 'too many certificates' in low or 'ratelimit' in low.replace(' ', '') else
               'no internet, or Let\'s Encrypt / Cloudflare could not be reached' if ('connection' in low or 'resolve' in low or 'timed out' in low) else
               'see the certbot output below')
        text = 'Not renewed (certbot ended with code %s): %s.' % (code, why)
    status = {'state': 'done', 'ok': ok, 'by': request.get('by', ''), 'asked_at': request.get('at', ''),
              'started_at': started, 'finished_at': now(), 'text': text, 'log': log[-4000:]}
    _write('status.json', status)
    _history({k: status[k] for k in ('ok', 'by', 'started_at', 'finished_at', 'text')})
    return status


def _pat_write(data) -> None:
    os.makedirs(PAT_STATE, exist_ok=True)
    path = os.path.join(PAT_STATE, 'status.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    os.replace(path + '.tmp', path)


def restart_pat(docker: Docker, request: dict, sleep=time.sleep) -> dict:
    """Restart Pat so it reads its settings again; check it is still running 8 s later."""
    base = {'by': request.get('by', ''), 'asked_at': request.get('at', ''), 'why': request.get('why', '')}
    _pat_write(dict(base, state='running', text='Restarting Pat...'))
    try:
        status, _ = docker._call('POST', '/containers/%s/restart?t=10' % PAT, None, timeout=60)
        if status not in (204, 304):
            raise DockerError('Docker answered %s' % status)
        sleep(8)
        st = (docker.inspect(PAT) or {}).get('State') or {}
        if st.get('Running') and not st.get('Restarting'):
            out = dict(base, state='done', ok=True, finished_at=now(), text='Pat restarted with the new settings.')
        else:
            out = dict(base, state='done', ok=False, finished_at=now(),
                       text='Pat did not stay running after the restart. Its last lines are below; the settings '
                            'from before are kept next to config.json (config.json.before-tactical-...).',
                       log=docker.logs(PAT, tail=30)[-3000:])
    except DockerError as e:
        out = dict(base, state='done', ok=False, finished_at=now(), text='Pat was not restarted: %s.' % e)
    _pat_write(out)
    return out


def main() -> None:
    docker = Docker(SOCKET)
    os.makedirs(STATE, exist_ok=True)
    print('cert helper: waiting for "Renew now" in %s' % STATE, flush=True)
    while True:
        try:
            _write('alive.json', {'at': now(), 'docker': docker.available()})
            req_path = os.path.join(STATE, 'request.json')
            if os.path.exists(req_path):
                request = _read('request.json', {}) or {}
                os.remove(req_path)
                if not docker.available():
                    _write('status.json', {'state': 'done', 'ok': False, 'by': request.get('by', ''), 'finished_at': now(),
                                           'text': 'Not renewed: the helper cannot reach Docker.'})
                else:
                    print('cert helper: renewing for %s' % request.get('by', '?'), flush=True)
                    print('cert helper: %s' % renew(docker, request)['text'], flush=True)
            pat_req = os.path.join(PAT_STATE, 'request.json')
            if os.path.exists(pat_req):
                try:
                    request = json.load(open(pat_req, encoding='utf-8'))
                except (OSError, ValueError):
                    request = {}
                os.remove(pat_req)
                if request.get('action') == 'restart':
                    print('cert helper: %s' % restart_pat(docker, request)['text'], flush=True)
        except Exception as e:                       # keep going whatever happens
            print('cert helper: %s' % e, file=sys.stderr, flush=True)
        time.sleep(POLL)


if __name__ == '__main__':
    main()
