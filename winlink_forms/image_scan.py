"""Look inside a saved Docker image (docker save .tar) for anything private (2026-10-21).

"Share with a new server" hands this station's Docker images to a new server (21 Oct 00:49: "the
server should have as part of the folder the docker installs").  Images built from our own code copy the
program folder in; the 19 Oct security check stopped .env files and saved data from being copied, but an
image built before that could still hold them.  So every image file is opened and checked before it is
handed out, and one that fails is never offered.

Checked: every file name in every layer, and the image's settings (ENV lines).  Refused when it finds:
  .env files (not .env.example / sample / template), .htpasswd, private keys of certificates (privkey*.pem, letsencrypt/), File Browser's account
  database, saved messages (submissions/), the certificate robot's token (cloudflare.ini), and ENV values
  named like a password, secret, token or key.

    python3 image_scan.py FILE.tar [...]      prints CLEAN or the reasons, per file
"""

import io
import json
import os
import re
import sys
import tarfile
from typing import List

BAD_NAMES = re.compile(r'(^|/)(\.env(\.(?!example|sample|template|dist)[^/]+)?|\.htpasswd|filebrowser\.db|cloudflare\.ini)$'
                       r'|(^|/)privkey[^/]*\.pem$|(^|/)letsencrypt/(live|archive)/|(^|/)submissions/[^/]+')
BAD_ENV = re.compile(r'(PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|PRIVATE_?KEY)', re.I)
ENV_OK_VALUES = {'', '0', '1', 'false', 'true', 'no', 'yes'}


def _layer_names(fileobj) -> List[str]:
    out = []
    with tarfile.open(fileobj=fileobj, mode='r|*') as layer:
        for m in layer:
            out.append(m.name)
    return out


def scan(path: str) -> List[str]:
    """Reasons this image must not be handed out; [] = clean.  Reads the file once, start to end."""
    problems = []
    try:
        with tarfile.open(path, mode='r|') as outer:
            for m in outer:
                if not m.isfile():
                    continue
                f = outer.extractfile(m)
                if f is None:
                    continue
                head = f.read(512)
                rest = f
                data = io.BufferedReader(_Chain(head, rest)) if head else None
                if head[:1] in (b'{', b'['):
                    body = head + rest.read()
                    try:
                        cfg = json.loads(body.decode('utf-8', 'replace'))
                    except ValueError:
                        continue
                    for env in ((cfg.get('config') or cfg.get('Config') or {}).get('Env') or []) if isinstance(cfg, dict) else []:
                        k, _, v = env.partition('=')
                        if BAD_ENV.search(k) and v.strip().strip('"\'').lower() not in ENV_OK_VALUES:
                            problems.append('setting %s has a value in the image' % k)
                    continue
                if data is None:
                    continue
                try:
                    names = _layer_names(data)
                except (tarfile.ReadError, EOFError, OSError):
                    continue              # not a layer (a small text file)
                for n in names:
                    if BAD_NAMES.search(n.lstrip('./')):
                        problems.append('holds %s' % n.lstrip('./'))
    except (tarfile.ReadError, OSError, EOFError) as e:
        problems.append('could not be read (%s)' % e)
    seen, out = set(), []
    for p in problems:
        if p not in seen:
            seen.add(p); out.append(p)
    return out


class _Chain(io.RawIOBase):
    """The first bytes already read, then the rest of the stream."""
    def __init__(self, head: bytes, rest):
        self.head, self.rest = head, rest

    def readable(self):
        return True

    def readinto(self, b):
        if self.head:
            n = min(len(b), len(self.head))
            b[:n] = self.head[:n]
            self.head = self.head[n:]
            return n
        chunk = self.rest.read(len(b))
        b[:len(chunk)] = chunk
        return len(chunk)


def main(argv):
    bad = 0
    for p in argv:
        r = scan(p)
        print('%s  %s' % ('CLEAN  ' if not r else 'REFUSED', os.path.basename(p)))
        for x in r[:10]:
            print('         - %s' % x)
        bad += bool(r)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
