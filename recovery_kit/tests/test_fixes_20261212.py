#!/usr/bin/env python3
"""Recovery Kit fixes, 12 Dec 2026 (the go box's card).

    python3 recovery_kit/tests/test_fixes_20261212.py
"""
import importlib.util
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('rh', os.path.join(HERE, '..', 'recovery_helper.py'))
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)
fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   %s' % detail))
    if not ok:
        fails.append(name)


class FakeWeb:
    def __init__(self, pages, data=None):
        self.pages, self.data = pages, data or {}

    def text(self, url, limit=0):
        if url not in self.pages:
            raise rh.Problem('404 %s' % url)
        return self.pages[url]

    def json(self, url):
        return self.data[url]

    def size(self, url):
        return None


manifest = {e['id']: e for e in json.load(open(os.path.join(HERE, '..', 'manifest.json')))['items']}

print('--- T2 kernel: the newest release is the other kind ("-xanmod1") ---')
api = 'https://api.github.com/repos/t2linux/T2-Ubuntu-Kernel/releases?per_page=20'
t2 = manifest['t2-mac-kernel']
web = FakeWeb({}, {api: [
    {'tag_name': 'v7.3.8-xanmod1', 'published_at': '2026-12-10T00:00:00Z',
     'assets': [{'name': 'linux-image-7.3.8-x64v3-xanmod1-t2_7.3.8_amd64.deb', 'browser_download_url': 'https://x/a.deb'}]},
    {'tag_name': 'v7.3.8-1', 'published_at': '2026-12-09T00:00:00Z',
     'assets': [{'name': 'linux-image-7.3.8-1-t2-resolute_7.3.8-1_amd64.deb', 'browser_download_url': 'https://x/i.deb'},
                {'name': 'linux-headers-7.3.8-1-t2-resolute_7.3.8-1_amd64.deb', 'browser_download_url': 'https://x/h.deb'},
                {'name': 'linux-headers-7.3.8-1-t2-jammy_7.3.8-1_amd64.deb', 'browser_download_url': 'https://x/j.deb'}]},
    {'tag_name': 'v7.3.5-1', 'published_at': '2026-11-20T00:00:00Z', 'assets': []}]})
ver, files = rh.Finder(web, rh.Config({})).github(t2)
check('it takes v7.3.8-1, the newest release with our files', ver == 'v7.3.8-1', ver)
check('both resolute files, nothing else', sorted(f['name'] for f in files) ==
      ['linux-headers-7.3.8-1-t2-resolute_7.3.8-1_amd64.deb', 'linux-image-7.3.8-1-t2-resolute_7.3.8-1_amd64.deb'], files)
web = FakeWeb({}, {api: [{'tag_name': 'v9-xanmod1', 'published_at': '2026-12-10T00:00:00Z', 'assets': []}]})
try:
    rh.Finder(web, rh.Config({})).github(t2)
    check('no release with our files is still a problem', False)
except rh.Problem as e:
    check('no release with our files is still a problem, naming the newest', 'v9-xanmod1' in str(e), e)

print('--- T2 kernel: 7 Dec 2026 the makers publish only xanmod releases, with their own resolute builds ---')
web = FakeWeb({}, {api: [
    {'tag_name': 'v7.3.8-xanmod1', 'published_at': '2026-12-07T06:59:36Z', 'assets': [
        {'name': n, 'browser_download_url': 'https://x/' + n} for n in (
            'linux-image-7.3.8-x64v3-t2-resolute-xanmod1_7.3.8-xanmod1_amd64.deb',
            'linux-headers-7.3.8-x64v3-t2-resolute-xanmod1_7.3.8-xanmod1_amd64.deb',
            'linux-image-7.3.8-x64v3-t2-noble-xanmod1_7.3.8-xanmod1_amd64.deb',
            'linux-headers-7.3.8-x64v3-t2-jammy-xanmod1_7.3.8-xanmod1_amd64.deb')]},
    {'tag_name': 'v6.18.67-xanmod1', 'published_at': '2026-12-07T06:54:17Z', 'assets': []}]})
ver, files = rh.Finder(web, rh.Config({})).github(t2)
check('the xanmod release\'s Ubuntu 26.04 (resolute) build is taken', ver == 'v7.3.8-xanmod1' and sorted(f['name'] for f in files) == [
    'linux-headers-7.3.8-x64v3-t2-resolute-xanmod1_7.3.8-xanmod1_amd64.deb',
    'linux-image-7.3.8-x64v3-t2-resolute-xanmod1_7.3.8-xanmod1_amd64.deb'], (ver, files))
check('the boot stick builder\'s file pattern (linux-image-*-t2-*_amd64.deb) still finds it',
      __import__('fnmatch').fnmatch('linux-image-7.3.8-x64v3-t2-resolute-xanmod1_7.3.8-xanmod1_amd64.deb', 'linux-image-*-t2-*_amd64.deb'))

print('--- Ubuntu for ARM: LTS only, and an empty newest folder is skipped ---')
arm = manifest['ubuntu-arm64']
check('27.04 is not an LTS folder', not re.search(arm['dir'], '27.04/'))
check('26.04 and 28.04.1 are', re.search(arm['dir'], '26.04/') and re.search(arm['dir'], '28.04.1/'))
for i in ('ubuntu-server', 'ubuntu-desktop'):
    check('%s is LTS only too' % i, not re.search(manifest[i]['dir'], '27.04/') and re.search(manifest[i]['dir'], '26.04/'))
base = 'https://cdimage.ubuntu.com/ubuntu/releases/'
iso = 'ubuntu-26.04.1-live-server-arm64.iso'
img = 'ubuntu-26.04.1-preinstalled-server-arm64+raspi.img.xz'
web = FakeWeb({base: '<a href="24.04/">a</a><a href="26.04/">b</a><a href="26.04.1/">c</a><a href="28.04/">d</a>',
               base + '28.04/release/': '<a href="SHA256SUMS">s</a>',
               base + '26.04.1/release/': '<a href="%s">i</a><a href="%s">r</a><a href="SHA256SUMS">s</a>' % (iso, img),
               base + '26.04.1/release/SHA256SUMS': '%s *%s\n%s *%s\n' % ('a' * 64, iso, 'b' * 64, img)})
ver, files = rh.Finder(web, rh.Config({})).index(arm)
check('an empty 28.04 folder (made early) is stepped past to 26.04.1', ver.startswith('26.04') and len(files) == 2, (ver, files))
check('and the checksums come from that folder', all(f.get('hash') for f in files), files)
web = FakeWeb({base: '<a href="26.04/">b</a>', base + '26.04/release/': 'nothing'})
try:
    rh.Finder(web, rh.Config({})).index(arm)
    check('no files anywhere is still a problem', False)
except rh.Problem as e:
    check('no files anywhere is still a problem', 'no matching files' in str(e), e)

print('--- FlexRadio: the PDFs moved to /www/offload/ ---')
fx = manifest['manuals-flexradio']
check('files under edge.flexradio.com/www/offload/ are taken',
      any('https://edge.flexradio.com/www/offload/20240306110553/Maestro-User-Guide-v3.x.pdf'.startswith(p) for p in fx['file_prefix']))
check('the old /www/uploads/ still counts', any(p.endswith('/www/uploads/') for p in fx['file_prefix']))

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
raise SystemExit(1 if fails else 0)
