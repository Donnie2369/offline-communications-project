#!/usr/bin/env python3
"""Collect welfare batches from the server and hand them to the local BBS.

This runs on the radio station -- the laptop with the TNC attached, which is on
the network only some of the time.  It polls the always-on server, takes
whatever is waiting, gives it to the BBS, and acknowledges.  Nobody has to be
sitting at it.

The intermittency is handled by never holding state that matters:

  * A batch is acknowledged only after the BBS has taken it.  Lose the link
    halfway through and the batch is still in the server's outbox next time.
  * Re-sending a batch is harmless in folder mode, which rewrites the same
    file.  In telnet mode it feeds every message a second time, and the
    importing hub's own BID assignment is what catches the repeat.
  * Nothing is queued locally.  If this laptop is wiped, the traffic is still on
    the server.

Delivery modes:

  ``folder``  write each batch into a directory (default, and the one to start
              with).  Works with BPQ32's import folder, with any other router,
              or with a human carrying a thumb drive.
  ``telnet``  feed the batch straight into a running BPQ32/LinBPQ BBS.  The
              batch file is already a script of BBS commands, so this is just a
              matter of typing it at the prompt.

Usage:

    python rri_agent.py --config rri_agent.ini
    python rri_agent.py --server https://hub.example.org --token XXXX --once

Windows service: run it with the Task Scheduler at logon, "restart if it
fails", and let the poll loop do the rest.
"""

import argparse
import configparser
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone


DEFAULT_POLL_SECONDS = 120
DEFAULT_TIMEOUT = 30


def log(message: str) -> None:
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')
    print(f'{stamp}  {message}', flush=True)


# --- server ---------------------------------------------------------------

class Server:
    def __init__(self, base_url: str, token: str, timeout: int = DEFAULT_TIMEOUT):
        self.base = base_url.rstrip('/')
        self.token = token
        self.timeout = timeout

    def _request(self, path: str, method: str = 'GET', body: bytes = None):
        req = urllib.request.Request(
            f'{self.base}{path}',
            data=body,
            method=method,
            headers={
                'Authorization': f'Bearer {self.token}',
                'User-Agent': 'rri_agent/1.0',
                **({'Content-Type': 'application/json'} if body else {}),
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return resp.read()

    def outbox(self):
        return json.loads(self._request('/rri/api/outbox'))

    def fetch(self, batch_id: str) -> str:
        return self._request(f'/rri/api/outbox/{batch_id}').decode('utf-8')

    def ack(self, batch_id: str, note: str) -> None:
        self._request(f'/rri/api/outbox/{batch_id}/ack', method='POST',
                      body=json.dumps({'note': note}).encode('utf-8'))


# --- delivery -------------------------------------------------------------

def deliver_to_folder(batch: dict, content: str, folder: str) -> str:
    os.makedirs(folder, exist_ok=True)
    name = batch.get('filename') or f"{batch['batch_id']}.txt"
    path = os.path.join(folder, name)
    tmp = f'{path}.part'
    # Write aside and rename, so a folder-watching router never picks up a
    # partly written batch.
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        f.write(content)
    os.replace(tmp, path)
    return f'written to {path}'


def deliver_to_bpq(batch: dict, content: str, cfg: dict) -> str:
    """Type the batch at a BPQ BBS prompt over Telnet.

    The batch file is a sequence of ``ST ... /EX`` commands, which is exactly
    what a BBS expects to be typed at it, so there is no format conversion --
    only pacing, because a BBS answers each line and will drop input that
    arrives faster than it can parse.
    """
    host = cfg['bpq_host']
    port = int(cfg['bpq_port'])
    lines_sent = 0

    with socket.create_connection((host, port), timeout=DEFAULT_TIMEOUT) as sock:
        sock.settimeout(DEFAULT_TIMEOUT)

        def read_until(marker: str, limit: float = 15.0) -> str:
            """Read until the BBS says the marker, or we run out of patience."""
            buffer = ''
            deadline = time.time() + limit
            while time.time() < deadline:
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    break
                if not chunk:
                    break
                buffer += chunk.decode('utf-8', errors='replace')
                if marker.lower() in buffer.lower():
                    return buffer
            return buffer

        def send(line: str) -> None:
            nonlocal lines_sent
            sock.sendall((line + '\r\n').encode('utf-8'))
            lines_sent += 1
            time.sleep(float(cfg.get('bpq_line_delay', 0.1)))

        read_until('user', 10)
        send(cfg['bpq_user'])
        read_until('password', 10)
        send(cfg['bpq_password'])
        read_until('>', 10)

        if cfg.get('bpq_enter_bbs', 'yes').lower() in ('1', 'yes', 'true'):
            send('BBS')
            read_until('>', 10)

        for line in content.replace('\r\n', '\n').split('\n'):
            send(line)

        send('B')   # bye: flush and disconnect cleanly
        read_until('logged out', 5)

    return f'{lines_sent} lines fed to {host}:{port}'


# --- main loop ------------------------------------------------------------

def run_once(server: Server, cfg: dict) -> int:
    """One pass: take everything waiting. Returns how many batches went out."""
    try:
        outbox = server.outbox()
    except urllib.error.HTTPError as e:
        log(f'server refused the poll: {e.code} {e.reason}')
        return 0
    except (urllib.error.URLError, OSError, socket.timeout) as e:
        # The normal case for a laptop that has just lost its link. Not an error.
        log(f'server unreachable ({e}); will try again')
        return 0

    batches = outbox.get('batches', [])
    if not batches:
        return 0

    log(f'{len(batches)} batch(es) waiting')
    delivered = 0

    for batch in batches:
        batch_id = batch['batch_id']
        try:
            content = server.fetch(batch_id)
        except Exception as e:
            log(f'  {batch_id}: could not fetch ({e}); leaving it for next time')
            continue

        try:
            if cfg['mode'] == 'telnet':
                note = deliver_to_bpq(batch, content, cfg)
            else:
                note = deliver_to_folder(batch, content, cfg['folder'])
        except Exception as e:
            # The batch stays in the server's outbox: nothing is acknowledged
            # that was not actually delivered.
            log(f'  {batch_id}: delivery failed ({e}); leaving it for next time')
            continue

        try:
            server.ack(batch_id, note)
        except Exception as e:
            # Delivered but not acknowledged: it will arrive again next poll.
            # In folder mode that rewrites the same file; in telnet mode it
            # files the messages a second time. Still preferable to
            # acknowledging something that never made it.
            log(f'  {batch_id}: delivered but ack failed ({e}); it will be re-sent')
            continue

        log(f'  {batch_id}: {batch["count"]} message(s) for {batch["group"]} -- {note}')
        delivered += 1

    return delivered


def load_config(path: str) -> dict:
    parser = configparser.ConfigParser()
    if path and os.path.exists(path):
        parser.read(path)
    section = parser['agent'] if parser.has_section('agent') else {}
    return dict(section)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', default='rri_agent.ini')
    ap.add_argument('--server', help='base URL of the forms server')
    ap.add_argument('--token', help='RRI_AGENT_TOKEN from the server')
    ap.add_argument('--mode', choices=['folder', 'telnet'])
    ap.add_argument('--folder', help='where to drop batch files in folder mode')
    ap.add_argument('--poll', type=int, help=f'seconds between polls (default {DEFAULT_POLL_SECONDS})')
    ap.add_argument('--once', action='store_true', help='one pass, then exit')
    args = ap.parse_args()

    cfg = load_config(args.config)
    for key in ('server', 'token', 'mode', 'folder'):
        if getattr(args, key):
            cfg[key] = getattr(args, key)
    cfg.setdefault('mode', 'folder')
    cfg.setdefault('folder', 'batches')
    poll = args.poll or int(cfg.get('poll', DEFAULT_POLL_SECONDS))

    missing = [k for k in ('server', 'token') if not cfg.get(k)]
    if missing:
        ap.error(f'missing required setting(s): {", ".join(missing)} '
                 f'(pass --{missing[0]} or put it in {args.config})')

    if cfg['mode'] == 'telnet':
        missing = [k for k in ('bpq_host', 'bpq_port', 'bpq_user', 'bpq_password')
                   if not cfg.get(k)]
        if missing:
            ap.error(f'telnet mode needs: {", ".join(missing)}')

    server = Server(cfg['server'], cfg['token'])
    log(f'polling {cfg["server"]} every {poll}s, delivering by {cfg["mode"]}')

    if args.once:
        return 0 if run_once(server, cfg) >= 0 else 1

    while True:
        try:
            run_once(server, cfg)
        except KeyboardInterrupt:
            log('stopped')
            return 0
        except Exception as e:
            # Never let one bad pass end the loop: this is meant to survive a
            # week on a shelf without anyone watching it.
            log(f'unexpected error: {e}')
        time.sleep(poll)


if __name__ == '__main__':
    sys.exit(main())
