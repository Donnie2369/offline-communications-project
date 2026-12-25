#!/usr/bin/env python3
"""check-upstream.py - is everything we depend on still there, current and under the same licence? (5 Nov 2026)

Run on the QTH (it needs the open internet) before every weekly push to `stable`:

    python3 setup/check-upstream.py                 the whole check (about 3-6 minutes)
    python3 setup/check-upstream.py --quick         no web links, no YouTube (about 1 minute)
    python3 setup/check-upstream.py --out FILE.json also save the results (the Manager reads them)

It checks, and says in plain words what needs doing:
  1. Web links in the files we ship: dead, moved for good, or blocked our check (open those by hand).
  2. YouTube videos we list: removed or made private.
  3. Docker images: the tag still exists; newer versions of pinned ones; ":latest" ones noted.
  4. Python packages we pin: newer versions, and known security problems in the version we use.
  5. Versions past end of life (Python, MongoDB, nginx and others), from endoflife.date.
  6. Licences: any part whose licence is not what setup/upstream-baseline.json recorded.
  7. Translate page voices: still in the Piper collection.

Addresses that are placeholders, on our own networks, or known to block checks are skipped
(setup/upstream-ignore.txt, one pattern per line).  Changes nothing.  Exit code 1 if something is DEAD or
MISSING, has a SECURITY problem, or a LICENCE changed (a weekly push waits for those); 0 otherwise.
The first run on the QTH may flag licence names written differently: check, then fix setup/upstream-baseline.json.
"""
import argparse, concurrent.futures, fnmatch, json, os, re, subprocess, sys, time
import urllib.error, urllib.parse, urllib.request

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = 'offline-comms-upstream-check/1 (link checker)'
TIMEOUT = 20
URL_RE = re.compile(rb'https?://[A-Za-z0-9._~:/?#@!$&*+,;=%-]+')
SKIP_FILES = ('setup/packages/', 'site/info/games/', '/tests/', 'kiwix-zim-updater/', '.git')
BINARY_EXT = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.ico', '.woff', '.woff2', '.ttf', '.onnx', '.pdf', '.zip',
              '.gz', '.flac', '.mp3', '.mp4', '.svg', '.bin', '.zim')

found = {'dead': [], 'moved': [], 'blocked': [], 'notice': [], 'security': [], 'licence': [], 'ok': 0}


def say(msg=''):
    print(msg, flush=True)


def get(url, method='GET', headers=None, data=None):
    """(status, final_url, body bytes or b'') - never raises."""
    req = urllib.request.Request(url, method=method, data=data, headers=dict({'User-Agent': UA}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.geturl(), (r.read(2_000_000) if method != 'HEAD' else b'')
    except urllib.error.HTTPError as e:
        return e.code, url, b''
    except Exception as e:                       # DNS, refused, timeout, certificate
        return 0, url, str(e).encode()[:200]


def get_json(url, headers=None):
    st, _, body = get(url, headers=headers)
    if st != 200:
        return None
    try:
        return json.loads(body)
    except ValueError:
        return None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def first_hop(url):
    """Status of the address itself, without following redirects, and where it points."""
    opener = urllib.request.build_opener(NoRedirect)
    for method in ('HEAD', 'GET'):
        req = urllib.request.Request(url, method=method, headers={'User-Agent': UA})
        try:
            with opener.open(req, timeout=TIMEOUT) as r:
                return r.status, ''
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308):
                return e.code, urllib.parse.urljoin(url, e.headers.get('Location', ''))
            if method == 'HEAD' and e.code in (400, 403, 404, 405, 429, 500, 501):
                continue                         # many sites refuse HEAD: try a real GET
            return e.code, ''
        except Exception as e:
            if method == 'HEAD':
                continue
            return 0, str(e)[:120]
    return 0, ''


# --- 1 and 2: links -------------------------------------------------------------------------------

def ignore_patterns():
    pats = []
    try:
        with open(os.path.join(TOP, 'setup', 'upstream-ignore.txt'), encoding='utf-8') as f:
            pats = [l.strip() for l in f if l.strip() and not l.startswith('#')]
    except OSError:
        pass
    return pats


SKIP_DIRS = {'.git', 'data', 'before', 'packages', 'node_modules', '__pycache__', 'backups', 'logs'}
# Old copies kept by installs on a server ("winlink_forms.bak-before-...", "updates-20261012", "x.json.bak-..."):
# not what runs, so not checked (5 Nov 2026).
OLD_COPY = re.compile(r'\.bak|\.back$|-20\d{6}[a-z]?$|^before$|\.orig$|~$')


def _walk_files():
    """A server folder is not a git copy (5 Nov 2026): walk it instead, leaving out the data and backups."""
    for root, dirs, names in os.walk(TOP):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith('.') and not OLD_COPY.search(d)]
        for n in names:
            if n.startswith('.') or OLD_COPY.search(n):  # .env and other hidden files: never read; old copies: skipped
                continue
            path = os.path.join(root, n)
            try:
                if os.path.getsize(path) > 2_000_000:
                    continue
            except OSError:
                continue
            yield os.path.relpath(path, TOP)


def shipped_files():
    r = subprocess.run(['git', '-C', TOP, 'ls-files', '-z'], capture_output=True)
    out = r.stdout.decode() if r.returncode == 0 else '\0'.join(_walk_files())
    ex = []
    try:
        with open(os.path.join(TOP, 'release-exclude.txt'), encoding='utf-8') as f:
            ex = [l.strip() for l in f if l.strip() and not l.startswith('#')]
    except OSError:
        pass
    for p in out.split('\0'):
        if not p or p.lower().endswith(BINARY_EXT) or any(s in '/' + p for s in SKIP_FILES):
            continue
        if any(p.startswith(e) if e.endswith('/') else fnmatch.fnmatch(p, e) for e in ex):
            continue
        yield p


def collect_links():
    pats, links = ignore_patterns(), {}
    for p in shipped_files():
        if os.path.basename(p) == 'check-upstream.py':
            continue                                     # this file's own addresses are templates
        try:
            data = open(os.path.join(TOP, p), 'rb').read()
        except OSError:
            continue
        for m in URL_RE.finditer(data):
            u = m.group().decode('ascii', 'ignore').rstrip('.,;:)\'"`]>')
            host = urllib.parse.urlsplit(u).hostname or ''
            if (re.search(r'(-|=|/v|/download/v)$', u)       # the start of an address the program completes
                    or not host or '.' not in host or host.endswith(('.example', '.local', '.lan', '.internal'))
                    or re.match(r'^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.)', host)
                    or any(c in u for c in '{}<>%$') or '&lt;' in u
                    or any(fnmatch.fnmatch(u, pat) or fnmatch.fnmatch(host, pat) for pat in pats)):
                continue
            links.setdefault(u, set()).add(p)
    return links


def youtube_id(u):
    m = re.search(r'(?:youtube\.com/(?:watch\?v=|shorts/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})', u)
    return m.group(1) if m else None


def check_link(u):
    vid = youtube_id(u)
    if vid:
        st, _, _ = get('https://www.youtube.com/oembed?format=json&url=' +
                       urllib.parse.quote('https://www.youtube.com/watch?v=' + vid))
        if st == 200:
            return 'ok', ''
        if st in (401, 403):
            return 'dead', 'video is private or can no longer be embedded'
        if st in (400, 404):
            return 'dead', 'video removed'
        return 'blocked', 'YouTube did not answer (%s)' % (st or 'no answer')
    st, where = first_hop(u)
    if st in (301, 308):
        a, b = urllib.parse.urlsplit(u), urllib.parse.urlsplit(where)
        trivial = (a.netloc.lower() == b.netloc.lower() and a.path.rstrip('/').lower() == b.path.rstrip('/').lower()) or \
                  (a.netloc.lower() == b.netloc.lower() and re.sub(r'^/[a-z]{2}(-[a-z]{2})?/', '/', b.path).rstrip('/').lower() == a.path.rstrip('/').lower()) or \
                  (b.netloc.lower() == 'www.' + a.netloc.lower() and a.path == b.path) or \
                  (a.scheme == 'http' and b.scheme == 'https' and a.netloc == b.netloc)
        if trivial:
            return 'ok', ''
        st2, _, _ = get(where, method='HEAD')
        return 'moved', 'now at %s' % where + ('' if st2 in (200, 0) or st2 < 400 else ' (and that answers %d)' % st2)
    if st and st < 400:
        return 'ok', ''
    folder = urllib.parse.urlsplit(u).path not in ('', '/') and urllib.parse.urlsplit(u).path.endswith('/')
    if folder and st in (403, 404, 410):
        return 'blocked', 'a folder address (%d): the Recovery Kit adds the file name; check that its downloads work' % st
    if st in (404, 410):
        return 'dead', 'not found (%d)' % st
    if st in (401, 403, 406, 429, 451, 503, 999):
        return 'blocked', 'the site refused our check (%d): open it by hand' % st
    if st == 0:
        return 'blocked', 'no answer (%s): try again, or open it by hand' % (where or 'timed out')
    return 'blocked', 'the site answered %d: open it by hand' % st


def check_links(quick):
    links = collect_links()
    if quick:
        links = {u: f for u, f in links.items() if not youtube_id(u)}
    say('\n1-2. Web links and YouTube videos in the files we ship: %d addresses (a few minutes)...' % len(links))
    done = 0
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        futs = {pool.submit(check_link, u): u for u in sorted(links)}
        for f in concurrent.futures.as_completed(futs):
            u = futs[f]
            kind, why = f.result()
            done += 1
            if done % 50 == 0:
                say('   %d/%d checked' % (done, len(links)))
            if kind == 'ok':
                found['ok'] += 1
            else:
                found[kind].append({'what': u, 'why': why, 'in': sorted(links[u])[:3]})


# --- 3: Docker images ------------------------------------------------------------------------------

def compose_images():
    imgs = {}
    for rel in shipped_files():
        n = os.path.basename(rel)
        path = os.path.join(TOP, rel)
        try:
            text = open(path, encoding='utf-8').read()
        except (OSError, UnicodeDecodeError):
            continue
        if n.startswith('docker-compose') and n.endswith('.yml') and '/' not in rel:
            for line in text.splitlines():
                m = re.match(r"\s*image:\s*['\"]?([^'\"\s#]+)", line)
                if m and '$' not in m.group(1):
                    imgs.setdefault(m.group(1), set()).add(rel)
        elif n.startswith('Dockerfile'):
            for line in text.splitlines():
                m = re.match(r'\s*FROM\s+(\S+)', line, re.I)
                if m and m.group(1).lower() != 'scratch' and '$' not in m.group(1):
                    imgs.setdefault(m.group(1), set()).add(rel)
    return imgs


def split_image(ref):
    name, _, tag = ref.partition(':') if '@' not in ref else (ref, '', '')
    if '/' in tag:                                # a registry port, not a tag
        name, tag = ref, ''
    tag = tag or 'latest'
    parts = name.split('/')
    if '.' in parts[0] or ':' in parts[0]:
        registry, repo = parts[0], '/'.join(parts[1:])
    else:
        registry, repo = 'docker.io', name if '/' in name else 'library/' + name
    if registry == 'docker.io' and repo.count('/') == 0:
        repo = 'library/' + repo
    return registry, repo, tag


def hub_tags(repo, prefix):
    data = get_json('https://hub.docker.com/v2/repositories/%s/tags?page_size=100&name=%s' % (repo, urllib.parse.quote(prefix)))
    return [t['name'] for t in (data or {}).get('results', [])]


def registry_has_tag(registry, repo, tag):
    """True / False / None (could not tell)."""
    if registry == 'docker.io':
        st, _, _ = get('https://hub.docker.com/v2/repositories/%s/tags/%s' % (repo, tag))
        return True if st == 200 else False if st == 404 else None
    token = get_json('https://%s/token?scope=repository:%s:pull' % (registry, repo)) or {}
    hdr = {'Accept': 'application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, '
                     'application/vnd.docker.distribution.manifest.v2+json'}
    if token.get('token'):
        hdr['Authorization'] = 'Bearer ' + token['token']
    st, _, _ = get('https://%s/v2/%s/manifests/%s' % (registry, repo, tag), method='HEAD', headers=hdr)
    return True if st == 200 else False if st == 404 else None


def vkey(s):
    return [int(x) for x in re.findall(r'\d+', s)]


def check_images():
    imgs = compose_images()
    say('\n3. Docker images: %d (about a minute)...' % len(imgs))
    for ref, where in sorted(imgs.items()):
        registry, repo, tag = split_image(ref)
        has = registry_has_tag(registry, repo, tag)
        if has is False:
            found['dead'].append({'what': 'Docker image ' + ref, 'why': 'this version is no longer published', 'in': sorted(where)})
            continue
        if has is None:
            found['blocked'].append({'what': 'Docker image ' + ref, 'why': 'could not ask %s' % registry, 'in': sorted(where)})
            continue
        found['ok'] += 1
        if tag == 'latest' or not re.search(r'\d', tag):
            found['notice'].append({'what': 'Docker image ' + ref, 'why': 'not pinned to a version: a new release can '
                                    'change it without notice (fine if the weekly test on the QTH passes)', 'in': sorted(where)})
            continue
        if registry == 'docker.io':
            m = re.match(r'^(\d+)(?:\.(\d+))?(.*)$', tag)       # e.g. 1.31-alpine, 7.0, 3.12-slim, 5.15
            if m:
                suffix = m.group(3)
                newer = [t for t in hub_tags(repo, m.group(1).split('.')[0])
                         if re.match(r'^\d+(\.\d+)?' + re.escape(suffix) + '$', t) and vkey(t) > vkey(tag)]
                majors = [t for t in hub_tags(repo, str(int(m.group(1)) + 1))
                          if re.match(r'^\d+(\.\d+)?' + re.escape(suffix) + '$', t)]
                newer = sorted(set(newer + majors), key=vkey)
                if newer:
                    found['notice'].append({'what': 'Docker image ' + ref, 'why': 'newer version available: %s'
                                            % ', '.join(newer[-3:]), 'in': sorted(where)})


# --- 4: Python packages ----------------------------------------------------------------------------

def pinned_packages():
    pins = {}
    for rel in shipped_files():
        n = os.path.basename(rel)
        if not ((n.startswith('requirements') and n.endswith('.txt')) or n.startswith('Dockerfile')):
            continue
        try:
            text = open(os.path.join(TOP, rel), encoding='utf-8').read()
        except (OSError, UnicodeDecodeError):
            continue
        if n.startswith('Dockerfile'):
            lines = [w for l in re.findall(r'pip install[^\n&;]*', text) for w in l.split()]
        else:
            lines = text.splitlines()
        for l in lines:
            m = re.match(r'^\s*([A-Za-z0-9_.-]+)==([A-Za-z0-9_.-]+)\s*(#.*)?$', l)
            if m:
                pins.setdefault((m.group(1), m.group(2)), set()).add(rel)
    return pins


def check_packages():
    pins = pinned_packages()
    say('\n4. Python packages we pin: %d...' % len(pins))
    for (name, ver), where in sorted(pins.items()):
        data = get_json('https://pypi.org/pypi/%s/%s/json' % (name, ver))
        latest = get_json('https://pypi.org/pypi/%s/json' % name)
        if data is None:
            found['dead'].append({'what': 'Python package %s %s' % (name, ver), 'why': 'not found on PyPI', 'in': sorted(where)})
            continue
        found['ok'] += 1
        vulns, seen_ids = [], set()
        for v in data.get('vulnerabilities') or []:          # one problem can be listed under several names
            ids = {v.get('id')} | set(v.get('aliases') or [])
            if v.get('withdrawn') or ids & seen_ids:
                continue
            seen_ids |= ids
            vulns.append(v)
        if vulns:
            # the lowest version that fixes every one of them
            need = [min((f for f in v.get('fixed_in') or [] if vkey(f) > vkey(ver)), key=vkey, default='')
                    for v in vulns]
            need = max((n for n in need if n), key=vkey, default='')
            found['security'].append({'what': 'Python package %s %s' % (name, ver), 'why': '%d known security problem(s) '
                                      '(%s%s); all fixed by %s' % (len(vulns), ', '.join(v.get('id', '?') for v in vulns[:3]),
                                                                  ' ...' if len(vulns) > 3 else '',
                                                                  need or 'no fixed version listed yet'), 'in': sorted(where)})
        newest = ((latest or {}).get('info') or {}).get('version')
        if newest and vkey(newest) > vkey(ver):
            found['notice'].append({'what': 'Python package %s %s' % (name, ver), 'why': 'newest is %s' % newest, 'in': sorted(where)})


# --- 5: end of life --------------------------------------------------------------------------------

EOL_PRODUCTS = {   # image or package name -> endoflife.date product, and how to get the version "cycle"
    'python': 'python', 'mongo': 'mongodb', 'nginx': 'nginx', 'alpine': 'alpine', 'flask': 'flask',
}


def check_eol():
    say('\n5. Versions past end of life...')
    seen = set()
    today = time.strftime('%Y-%m-%d')
    pairs = []
    for ref, where in compose_images().items():
        _, repo, tag = split_image(ref)
        base = repo.split('/')[-1]
        m = re.match(r'^(\d+\.\d+)', tag)
        if base in EOL_PRODUCTS and m:
            pairs.append((EOL_PRODUCTS[base], m.group(1), 'Docker image ' + ref, where))
    for (name, ver), where in pinned_packages().items():
        if name.lower() in EOL_PRODUCTS:
            pairs.append((EOL_PRODUCTS[name.lower()], '.'.join(ver.split('.')[:2]), 'Python package %s %s' % (name, ver), where))
    for product, cycle, what, where in pairs:
        if (product, cycle, what) in seen:
            continue
        seen.add((product, cycle, what))
        data = get_json('https://endoflife.date/api/%s/%s.json' % (product, cycle))
        if not data:
            continue
        eol = data.get('eol')
        if eol is True or (isinstance(eol, str) and eol <= today):
            found['security'].append({'what': what, 'why': 'version %s reached end of life%s: no more security fixes'
                                      % (cycle, '' if eol is True else ' on ' + eol), 'in': sorted(where)})
        elif isinstance(eol, str) and eol <= time.strftime('%Y-%m-%d', time.gmtime(time.time() + 180 * 86400)):
            found['notice'].append({'what': what, 'why': 'version %s reaches end of life on %s' % (cycle, eol), 'in': sorted(where)})


# --- 6: licences -----------------------------------------------------------------------------------

def check_licences():
    try:
        base = json.load(open(os.path.join(TOP, 'setup', 'upstream-baseline.json'), encoding='utf-8'))
    except (OSError, ValueError):
        say('\n6. Licences: no setup/upstream-baseline.json, skipped')
        return
    say('\n6. Licences: %d parts...' % (len(base.get('pypi', {})) + len(base.get('github', {}))))
    for name, want in sorted(base.get('pypi', {}).items()):
        info = ((get_json('https://pypi.org/pypi/%s/json' % name) or {}).get('info') or {})
        got = info.get('license_expression') or info.get('license') or ''
        if not got:
            got = '; '.join(c.split(' :: ')[-1] for c in info.get('classifiers') or [] if c.startswith('License ::'))
        got = got.strip().splitlines()[0][:80] if got.strip() else ''
        if not info:
            found['blocked'].append({'what': 'licence of %s' % name, 'why': 'PyPI did not answer', 'in': []})
        elif not lic_same(got, want):
            found['licence'].append({'what': name, 'why': 'licence now says "%s" (we recorded "%s"): check, then update '
                                     'THIRD-PARTY-NOTICES.md and setup/upstream-baseline.json' % (got, want), 'in': []})
        else:
            found['ok'] += 1
    for repo, want in sorted(base.get('github', {}).items()):
        data = get_json('https://api.github.com/repos/%s/license' % repo, headers={'Accept': 'application/vnd.github+json'})
        if not data:
            found['blocked'].append({'what': 'licence of %s' % repo, 'why': 'GitHub did not answer (it allows 60 checks an hour)', 'in': []})
            continue
        got = (data.get('license') or {}).get('spdx_id') or ''
        if not lic_same(got, want):
            found['licence'].append({'what': repo, 'why': 'licence now says "%s" (we recorded "%s"): check, then update '
                                     'THIRD-PARTY-NOTICES.md and setup/upstream-baseline.json' % (got, want), 'in': []})
        else:
            found['ok'] += 1


def lic_same(got, want):
    """want may list several accepted answers: "GPL-3.0|NOASSERTION" (GitHub sometimes cannot read a licence file)."""
    norm = lambda s: re.sub(r'[^a-z0-9]', '', s.lower().replace('license', '').replace('only', '').replace('orlater', 'plus'))
    return any(norm(got) == norm(w) or (w and norm(w) in norm(got)) for w in want.split('|'))


# --- 7: voices --------------------------------------------------------------------------------------

def check_voices():
    sys.path.insert(0, os.path.join(TOP, 'media'))
    try:
        src = open(os.path.join(TOP, 'media', 'media_service.py'), encoding='utf-8').read()
        block = src[src.index('VOICE_CANDIDATES = {'):src.index('VOICE_UNSURE')]
        names = sorted(set(re.findall(r"'([a-z]{2}_[A-Z]{2}-[a-z0-9_]+-[a-z_]+)", block)))
    except (OSError, ValueError):
        return
    say('\n7. Translate page voices: %d...' % len(names))
    cat = get_json('https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json')
    if cat is None:
        found['blocked'].append({'what': 'Piper voice collection', 'why': 'could not read voices.json', 'in': ['media/media_service.py']})
        return
    for n in names:
        if n in cat:
            found['ok'] += 1
        else:
            found['dead'].append({'what': 'voice ' + n, 'why': 'no longer in the Piper collection', 'in': ['media/media_service.py']})


# --- report ----------------------------------------------------------------------------------------

HEADINGS = [('dead', 'DEAD or MISSING: fix before the weekly push'),
            ('security', 'SECURITY: old versions with known problems, or past end of life'),
            ('licence', 'LICENCE CHANGED: check before the weekly push'),
            ('moved', 'MOVED for good: change our link to the new address'),
            ('blocked', 'COULD NOT CHECK: open these by hand (sites that refuse checkers, or did not answer)'),
            ('notice', 'GOOD TO KNOW: newer versions, unpinned images, end of life coming')]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--quick', action='store_true', help='skip web links and YouTube')
    ap.add_argument('--out', help='also save the results as JSON here')
    a = ap.parse_args()
    start = time.time()
    say('Checking what this project depends on (needs the internet; about %s).' % ('1 minute' if a.quick else '3-6 minutes'))
    ok = [get('https://www.google.com/generate_204', method='HEAD')[0], get('https://pypi.org/simple/', method='HEAD')[0],
          get('https://hub.docker.com/v2/', method='HEAD')[0]]
    if sum(1 for s in ok if s and s < 500) < 2:
        say('STOP: this computer cannot reach the open internet (only %s of 3 test sites answered).\n'
            'Run this on the QTH, which has internet.' % sum(1 for s in ok if s and s < 500))
        sys.exit(2)
    if not a.quick:
        check_links(False)
    check_images()
    check_packages()
    check_eol()
    check_licences()
    check_voices()
    say('\n' + '=' * 70)
    for key, title in HEADINGS:
        items = found[key]
        if not items:
            continue
        say('\n%s (%d)' % (title, len(items)))
        for it in sorted(items, key=lambda i: i['what']):
            say('  - %s\n      %s%s' % (it['what'], it['why'], ('\n      in: ' + ', '.join(it['in'])) if it['in'] else ''))
    bad = len(found['dead']) + len(found['security'])
    say('\n%d things checked OK in %d min.' % (found['ok'], round((time.time() - start) / 60) or 1))
    if bad or found['licence']:
        say('ATTENTION: %d dead or missing, %d security, %d licence change(s). The weekly push to stable waits for these.'
            % (len(found['dead']), len(found['security']), len(found['licence'])))
    else:
        say('PASS: nothing dead, missing, unsafe or relicensed. (Read "could not check" and "good to know" when you have time.)')
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(dict(found, checked_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), quick=a.quick), f, indent=1)
    sys.exit(1 if bad or found['licence'] else 0)


if __name__ == '__main__':
    main()
