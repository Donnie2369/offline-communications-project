"""Recovery Kit helper, against a fake internet on 127.0.0.1.

    python3 tests/test_recovery_helper.py

Every maker's site is replaced by a small local web server that serves the
same kinds of pages (GitHub API, directory listings, checksum files,
SourceForge RSS, Ubiquiti's API, Apple's catalogue), so nothing here touches
the real internet.
"""
import collections
import gzip
import hashlib
import json
import os
import plistlib
import shutil
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import recovery_helper as rk  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (('  %s' % (detail,)) if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


# --- the fake internet ---------------------------------------------------------

SITE = {}          # path -> bytes
HITS = collections.Counter()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _body(self):
        path = urllib.parse.unquote(self.path)
        if self.command == 'GET':
            HITS[path] += 1
        return SITE.get(path)

    def do_HEAD(self):
        body = self._body()
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()

    def do_GET(self):
        body = self._body()
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        rng = self.headers.get('Range')
        if rng and rng.startswith('bytes='):
            start = int(rng[6:].split('-')[0])
            if start >= len(body):
                self.send_response(416)
                self.end_headers()
                return
            part = body[start:]
            self.send_response(206)
            self.send_header('Content-Length', str(len(part)))
            self.end_headers()
            self.wfile.write(part)
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
LOCAL = 'http://127.0.0.1:%d' % server.server_port


class LocalWeb(rk.Web):
    """Sends every request to the fake internet, keeping host and path."""

    def _map(self, url):
        p = urllib.parse.urlparse(url)
        return '%s/%s%s%s' % (LOCAL, p.netloc, p.path, ('?' + p.query) if p.query else '')

    def open(self, url, headers=None, method='GET'):
        return super().open(self._map(url), headers, method)


def put(url, data):
    if isinstance(data, str):
        data = data.encode()
    p = urllib.parse.urlparse(url)
    SITE['/%s%s%s' % (p.netloc, urllib.parse.unquote(p.path), ('?' + urllib.parse.unquote(p.query)) if p.query else '')] = data
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def listing(names):
    return '<html><body>' + ''.join('<a href="%s">%s</a><br>' % (n, n) for n in names) + '</body></html>'


Disk = collections.namedtuple('Disk', 'total used free')
DISK = {'free': 10 ** 12, 'total': 2 * 10 ** 12}


def fake_disk(_path):
    return Disk(DISK['total'], DISK['total'] - DISK['free'], DISK['free'])


WORK = tempfile.mkdtemp(prefix='recovery-test-')
KIT = os.path.join(WORK, 'kit')
STATE = os.path.join(WORK, 'state')
MANIFEST = os.path.join(WORK, 'manifest.json')


def helper(items, cats=None, env_extra=None):
    with open(MANIFEST, 'w') as f:
        json.dump({'categories': cats or [{'id': 'cat', 'title': 'Things'}], 'items': items}, f)
    env = {'KIT_ROOT': KIT, 'RECOVERY_STATE_DIR': STATE, 'RECOVERY_MANIFEST': MANIFEST,
           'RECOVERY_RESERVE_GB': '0.001', 'RECOVERY_RESERVE_PCT': '0'}
    env.update(env_extra or {})
    cfg = rk.Config(env)
    return rk.Helper(cfg, web=LocalWeb(cfg), sleep=lambda s: None, disk=fake_disk)


def run(h, item_id):
    item = next(i for i in h.manifest()['items'] if i['id'] == item_id)
    h.run_item(item)
    return h.status['items'][item_id]


print('--- small pieces ---')
check('version order: 1.10 after 1.9', rk.version_key('1.10') > rk.version_key('1.9'))
check('version order: 26.04.1 after 26.04', rk.version_key('26.04.1') > rk.version_key('26.04'))
s = rk.parse_sums('abc\n%s  file.iso\n%s *other.bin\nSHA256 (bsd.img) = %s\n' % ('a' * 64, 'b' * 64, 'c' * 64))
check('checksum files in all three layouts are read',
      s.get('file.iso') == ('sha256', 'a' * 64) and s.get('other.bin') == ('sha256', 'b' * 64)
      and s.get('bsd.img') == ('sha256', 'c' * 64), s)
check('a path in a checksum file is reduced to the file name', rk.parse_sums('%s  ./w64/putty.exe' % ('d' * 64)).get('putty.exe'))

print('\n--- a directory listing with version folders and SHA256SUMS ---')
iso = b'ISO-26.04.1' * 1000
old_iso = b'ISO-24.04' * 1000
put('https://releases.example/', listing(['24.04/', '26.04/', '26.04.1/', '26.10/', 'noble/']))
put('https://releases.example/26.04.1/', listing(['ubuntu-26.04.1-desktop-amd64.iso', 'SHA256SUMS']))
put('https://releases.example/26.04.1/ubuntu-26.04.1-desktop-amd64.iso', iso)
put('https://releases.example/26.04.1/SHA256SUMS', '%s *ubuntu-26.04.1-desktop-amd64.iso\n' % sha(iso))
item = dict(id='ubuntu', name='Ubuntu Desktop', category='cat', method='index', url='https://releases.example/',
            dir=r'^(?P<ver>\d\d\.04(?:\.\d+)*)/$', files=[r'^ubuntu-{ver}-desktop-amd64\.iso$'], sums='SHA256SUMS',
            require_checksum=True)
h = helper([item])
st = run(h, 'ubuntu')
target = os.path.join(KIT, 'cat', 'Ubuntu_Desktop', '26.04.1', 'ubuntu-26.04.1-desktop-amd64.iso')
check('picks the newest LTS folder, not 26.10', st.get('version') == '26.04.1', st)
check('the file is in place and matches', os.path.exists(target) and open(target, 'rb').read() == iso)
check('checked against the maker\'s checksum', st['files'][0]['check'] == 'maker sha256', st['files'])
check('a SHA256SUMS is written beside it', sha(iso) in open(os.path.join(os.path.dirname(target), 'SHA256SUMS')).read())
before = HITS['/releases.example/26.04.1/ubuntu-26.04.1-desktop-amd64.iso']
st = run(h, 'ubuntu')
check('run again: up to date, nothing downloaded', st.get('note') == 'up to date'
      and HITS['/releases.example/26.04.1/ubuntu-26.04.1-desktop-amd64.iso'] == before)

print('\n--- a bad download is thrown away ---')
put('https://releases.example/', listing(['26.04.1/', '26.04.2/']))
put('https://releases.example/26.04.2/', listing(['ubuntu-26.04.2-desktop-amd64.iso', 'SHA256SUMS']))
put('https://releases.example/26.04.2/ubuntu-26.04.2-desktop-amd64.iso', b'tampered' * 100)
put('https://releases.example/26.04.2/SHA256SUMS', '%s  ubuntu-26.04.2-desktop-amd64.iso\n' % ('0' * 64))
st = run(h, 'ubuntu')
bad = os.path.join(KIT, 'cat', 'Ubuntu_Desktop', '26.04.2', 'ubuntu-26.04.2-desktop-amd64.iso')
check('a file that does not match the checksum is refused', st['state'] == 'failed' and 'does not match' in st['error'], st)
check('and nothing of it is kept', not os.path.exists(bad) and not os.path.exists(bad + '.part'))
check('the last good version is still listed', st.get('version') == '26.04.1' and os.path.exists(target))

print('\n--- an item that needs a checksum, without one ---')
put('https://releases.example/26.04.2/SHA256SUMS', 'nothing useful\n')
st = run(h, 'ubuntu')
check('is refused, not stored unchecked', st['state'] == 'failed' and 'no checksum' in st['error'], st)

print('\n--- resuming, and keeping two versions ---')
v2 = b'GOOD-26.04.2' * 5000
put('https://releases.example/26.04.2/ubuntu-26.04.2-desktop-amd64.iso', v2)
put('https://releases.example/26.04.2/SHA256SUMS', '%s  ubuntu-26.04.2-desktop-amd64.iso\n' % sha(v2))
os.makedirs(os.path.dirname(bad), exist_ok=True)
with open(bad + '.part', 'wb') as f:
    f.write(v2[:7000])
st = run(h, 'ubuntu')
check('a half-finished download is resumed and passes the check', st['state'] == 'ok' and open(bad, 'rb').read() == v2, st)
v3 = b'GOOD-26.04.3' * 100
put('https://releases.example/', listing(['26.04.1/', '26.04.2/', '26.04.3/']))
put('https://releases.example/26.04.3/', listing(['ubuntu-26.04.3-desktop-amd64.iso', 'SHA256SUMS']))
put('https://releases.example/26.04.3/ubuntu-26.04.3-desktop-amd64.iso', v3)
put('https://releases.example/26.04.3/SHA256SUMS', '%s  ubuntu-26.04.3-desktop-amd64.iso\n' % sha(v3))
import time as _t
_t.sleep(1.1)
st = run(h, 'ubuntu')
kept = sorted(os.listdir(os.path.join(KIT, 'cat', 'Ubuntu_Desktop')))
check('keeps the new version and one older', kept == ['26.04.2', '26.04.3'], kept)
check('and says what it removed', 'removed older 26.04.1' in st.get('note', ''), st.get('note'))
handmade = os.path.join(KIT, 'cat', 'Ubuntu_Desktop', 'my-notes')
os.makedirs(handmade)
_t.sleep(1.1)
put('https://releases.example/', listing(['26.04.3/', '26.04.4/']))
put('https://releases.example/26.04.4/', listing(['ubuntu-26.04.4-desktop-amd64.iso', 'SHA256SUMS']))
put('https://releases.example/26.04.4/ubuntu-26.04.4-desktop-amd64.iso', b'4' * 10)
put('https://releases.example/26.04.4/SHA256SUMS', '%s  ubuntu-26.04.4-desktop-amd64.iso\n' % sha(b'4' * 10))
st = run(h, 'ubuntu')
check('a folder the helper did not make is never removed', os.path.isdir(handmade))

print('\n--- disk reserve ---')
DISK['free'] = 1000
h2 = helper([dict(item, id='u2', name='U2')])
try:
    run(h2, 'u2')
    held = False
except rk.Hold:
    held = True
check('with no room it stops and waits instead of filling the disk', held and h2.status['items']['u2']['state'] == 'waiting',
      h2.status['items'].get('u2'))
DISK['free'] = 10 ** 12

print('\n--- GitHub releases ---')
asset = b'ventoy-windows' * 300
api = 'https://api.github.com/repos/ventoy/Ventoy/releases?per_page=20'
put(api, json.dumps([
    {'tag_name': 'v1.1.10', 'published_at': '2026-09-01T00:00:00Z', 'prerelease': False, 'draft': False,
     'assets': [{'name': 'ventoy-1.1.10-windows.zip', 'size': len(asset), 'digest': 'sha256:' + sha(asset),
                 'browser_download_url': 'https://github.com/ventoy/Ventoy/releases/download/v1.1.10/ventoy-1.1.10-windows.zip'},
                {'name': 'ventoy-1.1.10-source.tar.gz', 'size': 1, 'browser_download_url': 'https://x/'}]},
    {'tag_name': 'v1.2.0-beta', 'published_at': '2026-10-01T00:00:00Z', 'prerelease': True, 'draft': False, 'assets': []}]))
put('https://github.com/ventoy/Ventoy/releases/download/v1.1.10/ventoy-1.1.10-windows.zip', asset)
h = helper([dict(id='ventoy', name='Ventoy', category='cat', method='github', repo='ventoy/Ventoy', assets=[r'windows\.zip$'])])
st = run(h, 'ventoy')
check('takes the latest full release, not the beta', st.get('version') == 'v1.1.10', st)
check('only the matching file, checked with GitHub\'s digest', len(st['files']) == 1
      and st['files'][0]['check'].startswith('maker sha256'), st.get('files'))

print('\n--- SourceForge ---')
iso = b'clonezilla' * 500
rss = '''<rss><channel>
<item><title><![CDATA[/clonezilla_live_stable/3.2.0-5/clonezilla-live-3.2.0-5-amd64.iso]]></title>
<link>https://sourceforge.net/projects/clonezilla/files/clonezilla_live_stable/3.2.0-5/clonezilla-live-3.2.0-5-amd64.iso/download</link>
<media:content filesize="%d"><media:hash algo="md5">%s</media:hash></media:content></item>
<item><title><![CDATA[/clonezilla_live_stable/3.1.0-1/clonezilla-live-3.1.0-1-amd64.iso]]></title>
<link>https://sourceforge.net/old</link></item>
</channel></rss>''' % (len(iso), hashlib.md5(iso).hexdigest())
put('https://sourceforge.net/projects/clonezilla/rss?path=/clonezilla_live_stable/', rss)
put('https://sourceforge.net/projects/clonezilla/files/clonezilla_live_stable/3.2.0-5/clonezilla-live-3.2.0-5-amd64.iso/download', iso)
h = helper([dict(id='cz', name='Clonezilla', category='cat', method='sourceforge', project='clonezilla',
                 path='/clonezilla_live_stable/', files=[r'^clonezilla-live-(?P<ver>[\d.-]+)-amd64\.iso$'])])
st = run(h, 'cz')
check('the newest file from the RSS feed, checked with its MD5', st.get('version') == '3.2.0-5'
      and st['files'][0]['check'] == 'maker md5', st)

print('\n--- fixed address with optional extras, version from a text file ---')
npk = b'routeros' * 100
put('https://upgrade.mikrotik.example/NEWEST', '7.20.4 1760000000')
put('https://download.mikrotik.example/7.20.4/routeros-7.20.4-arm.npk', npk)
h = helper([dict(id='mt', name='RouterOS', category='cat', method='fixed', version_text='https://upgrade.mikrotik.example/NEWEST',
                 version_re=r'^([\d.]+)', urls=['https://download.mikrotik.example/{ver}/routeros-{ver}-arm.npk'],
                 optional_urls=['https://download.mikrotik.example/{ver}/missing-{ver}.zip'])])
st = run(h, 'mt')
check('downloads the main file and skips a missing optional one', st['state'] == 'ok' and st.get('version') == '7.20.4'
      and [f['name'] for f in st['files']] == ['routeros-7.20.4-arm.npk'], st)
check('says plainly there was no maker checksum', st['files'][0]['check'].startswith('none'), st['files'])

print('\n--- sidecar checksums (VLC style) ---')
exe = b'vlc' * 300
put('https://get.videolan.example/vlc/last/win64/', listing(['vlc-3.0.21-win64.exe', 'vlc-3.0.21-win64.exe.sha256', 'vlc-3.0.21-win32.exe']))
put('https://get.videolan.example/vlc/last/win64/vlc-3.0.21-win64.exe', exe)
put('https://get.videolan.example/vlc/last/win64/vlc-3.0.21-win64.exe.sha256', '%s  vlc-3.0.21-win64.exe\n' % sha(exe))
h = helper([dict(id='vlc', name='VLC', category='cat', method='index', url='https://get.videolan.example/vlc/last/win64/',
                 files=[r'^vlc-[\d.]+-win64\.exe$'], newest_file=r'vlc-([\d.]+)-', sidecar='.sha256')])
st = run(h, 'vlc')
check('version from the file name, checked with the .sha256 beside it', st.get('version') == '3.0.21'
      and st['files'][0]['check'] == 'maker sha256', st)

print('\n--- Mozilla ---')
fx = b'firefox' * 100
put('https://product-details.mozilla.example/firefox_versions.json', json.dumps({'LATEST_FIREFOX_VERSION': '144.0'}))
put('https://ftp.mozilla.example/firefox/releases/144.0/win64/en-US/Firefox Setup 144.0.exe', fx)
put('https://ftp.mozilla.example/firefox/releases/144.0/SHA256SUMS', '%s  win64/en-US/Firefox Setup 144.0.exe\n' % sha(fx))
h = helper([dict(id='fx', name='Firefox', category='cat', method='mozilla', versions='https://product-details.mozilla.example/firefox_versions.json',
                 key='LATEST_FIREFOX_VERSION', base='https://ftp.mozilla.example/firefox/releases/{ver}/',
                 paths=['win64/en-US/Firefox Setup {ver}.exe'])])
st = run(h, 'fx')
check('file names with spaces work, checked against SHA256SUMS', st['state'] == 'ok'
      and st['files'][0]['name'] == 'Firefox Setup 144.0.exe' and st['files'][0]['check'] == 'maker sha256', st)

print('\n--- Alpine ---')
alp = b'alpine' * 100
put('https://dl-cdn.alpine.example/x86_64/latest-releases.yaml',
    '---\n-\n  title: "Standard"\n  flavor: alpine-standard\n  version: 3.22.2\n  iso: alpine-standard-3.22.2-x86_64.iso\n  sha256: %s\n'
    '-\n  flavor: alpine-rpi\n  iso: nope.iso\n' % sha(alp))
put('https://dl-cdn.alpine.example/x86_64/alpine-standard-3.22.2-x86_64.iso', alp)
h = helper([dict(id='alp', name='Alpine', category='cat', method='alpine', url='https://dl-cdn.alpine.example/x86_64/',
                 flavors=['alpine-standard'], require_checksum=True)])
st = run(h, 'alp')
check('Alpine from its release list, checked', st['state'] == 'ok' and st.get('version') == '3.22.2', st)

print('\n--- Ubiquiti ---')
deb = b'unifi' * 100
q = 'https://fw-update.ui.com/api/firmware-latest?filter=eq~~product~~unifi-controller&filter=eq~~platform~~debian'
put(q, json.dumps({'_embedded': {'firmware': [{'version': '9.5.21', 'file_size': len(deb), 'sha256_checksum': sha(deb),
                                                '_links': {'data': {'href': 'https://dl.ui.example/unifi/9.5.21/unifi_sysvinit_all.deb'}}}]}}))
put('https://dl.ui.example/unifi/9.5.21/unifi_sysvinit_all.deb', deb)
h = helper([dict(id='unifi', name='UniFi', category='cat', method='ui', queries=[{'product': 'unifi-controller', 'platform': 'debian'}])])
st = run(h, 'unifi')
check('UniFi controller from Ubiquiti\'s service, checked', st['state'] == 'ok' and st.get('version') == '9.5.21'
      and st['files'][0]['check'] == 'maker sha256', st)

print('\n--- Apple catalogue ---')
pkg = b'macos' * 1000
cat = {'Products': {
    '001': {'ExtendedMetaInfo': {'InstallAssistantPackageIdentifiers': {}}, 'Distributions': {'English': 'https://swdist.example/001.dist'},
            'Packages': [{'URL': 'https://swcdn.example/001/InstallAssistant.pkg', 'Size': len(pkg)}]},
    '002': {'ExtendedMetaInfo': {'InstallAssistantPackageIdentifiers': {}}, 'Distributions': {'English': 'https://swdist.example/002.dist'},
            'Packages': [{'URL': 'https://swcdn.example/002/InstallAssistant.pkg', 'Size': 5}]},
    '003': {'Packages': [{'URL': 'https://swcdn.example/003/Other.pkg'}]}}}
put('https://swscan.example/catalog.sucatalog', gzip.compress(plistlib.dumps(cat)))
put('https://swdist.example/001.dist', '<title>macOS Tahoe</title><key>VERSION</key><string>26.1</string><key>BUILD</key><string>25B78</string>')
put('https://swdist.example/002.dist', '<title>macOS Tahoe</title><key>VERSION</key><string>26.0.1</string>')
put('https://swcdn.example/001/InstallAssistant.pkg', pkg)
h = helper([dict(id='mac', name='macOS', category='cat', method='macos', catalogs=['https://swscan.example/missing', 'https://swscan.example/catalog.sucatalog'], majors=3)])
st = run(h, 'mac')
check('the newest installer of each macOS version, from a gzipped catalogue', st['state'] == 'ok'
      and len(st['files']) == 1 and '26.1' in st['files'][0]['name'] and st['files'][0]['check'] == 'size only', st)

print('\n--- a whole site folder (AREDN) ---')
img1, img2 = b'node-a' * 100, b'node-b' * 100
put('http://aredn.example/releases/', listing(['../', '4/']))
put('http://aredn.example/releases/4/', listing(['../', '26/']))
put('http://aredn.example/releases/4/26/', listing(['../', '4.26.7.0/']))
put('http://aredn.example/releases/4/26/4.26.7.0/', listing(['../', 'targets/', 'packages/']))
put('http://aredn.example/releases/4/26/4.26.7.0/targets/', listing(['../', 'ath79/']))
put('http://aredn.example/releases/4/26/4.26.7.0/targets/ath79/', listing(['../', 'a-factory.bin', 'b-sysupgrade.bin', 'sha256sums']))
put('http://aredn.example/releases/4/26/4.26.7.0/targets/ath79/a-factory.bin', img1)
put('http://aredn.example/releases/4/26/4.26.7.0/targets/ath79/b-sysupgrade.bin', img2)
put('http://aredn.example/releases/4/26/4.26.7.0/targets/ath79/sha256sums', '%s *a-factory.bin\n%s *b-sysupgrade.bin\n' % (sha(img1), sha(img2)))
put('http://aredn.example/releases/4/26/4.26.7.0/packages/', listing(['../', 'huge.ipk']))
put('http://aredn.example/releases/4/26/4.26.7.0/packages/huge.ipk', b'x')
h = helper([dict(id='aredn', name='AREDN', category='cat', method='mirror', url='http://aredn.example/releases/',
                 include=r'/targets/', exclude=r'/packages/')])
st = run(h, 'aredn')
got = os.path.join(KIT, 'cat', 'AREDN', '4', '26', '4.26.7.0', 'targets', 'ath79')
check('copies the firmware folders, keeping the layout', st['state'] == 'ok' and sorted(
    n for n in os.listdir(got)) == ['a-factory.bin', 'b-sysupgrade.bin', 'sha256sums'], st)
check('and leaves out what is excluded', not os.path.exists(os.path.join(KIT, 'cat', 'AREDN', '4', '26', '4.26.7.0', 'packages')))
before = HITS['/aredn.example/releases/4/26/4.26.7.0/targets/ath79/a-factory.bin']
st = run(h, 'aredn')
check('a second run downloads nothing new', 'already here' in st.get('note', '') and
      HITS['/aredn.example/releases/4/26/4.26.7.0/targets/ath79/a-factory.bin'] == before, st.get('note'))
put('http://aredn.example/releases/4/26/4.26.7.0/targets/ath79/sha256sums', '%s *a-factory.bin\n%s *b-sysupgrade.bin\n' % (sha(img1), '1' * 64))
os.remove(os.path.join(got, 'b-sysupgrade.bin'))
st = run(h, 'aredn')
check('a mirrored file that fails its checksum is refused', st['state'] == 'failed'
      and not os.path.exists(os.path.join(got, 'b-sysupgrade.bin')), st)

print('\n--- items added by hand ---')
h = helper([dict(id='win', name='Windows', category='cat', method='manual', about='ISOs', where='microsoft.com')])
st = run(h, 'win')
folder = os.path.join(KIT, 'cat', 'Windows')
check('a hand item gets its folder and a note saying what to put there', st['state'] == 'manual'
      and 'microsoft.com' in open(os.path.join(folder, 'ADD-BY-HAND.txt')).read())
with open(os.path.join(folder, 'Win11.iso'), 'wb') as f:
    f.write(b'w' * 10)
st = run(h, 'win')
check('once a file is added it is listed', st['state'] == 'ok' and st['files'][0]['name'] == 'Win11.iso', st)

print('\n--- one failure does not stop the rest; requests; the front page ---')
items = [dict(id='broken', name='Broken', category='cat', method='index', url='https://nowhere.example/', files=['x']),
         dict(id='win', name='Windows', category='cat', method='manual', where='microsoft.com')]
h = helper(items)
h.pass_once(force=True)
check('a broken item is marked failed and the next one still runs', h.status['items']['broken']['state'] == 'failed'
      and h.status['items']['win']['state'] == 'ok', h.status['items'])
page = open(os.path.join(KIT, 'index.html')).read()
check('the front page lists the items and the problem', 'Broken' in page and 'Not fetched yet' in page and 'Win11.iso' in page)
check('status.json is written for the Manager', json.load(open(os.path.join(STATE, 'status.json')))['items']['win']['state'] == 'ok')
with open(os.path.join(STATE, 'request.json'), 'w') as f:
    json.dump({'item': 'win'}, f)
check('a "check now" request is taken once', h.take_request() == {'item': 'win'} and h.take_request() is None)
now = rk.utc_now()
check('a good item is not due again for 30 days', not h.due(items[1], now)
      and h.due(items[1], now + rk.timedelta(days=31)))
check('a failed item is retried after a day', h.due(items[0], now + rk.timedelta(hours=25)))

print('\n--- package mirrors (debmirror) ---')
fake = os.path.join(WORK, 'fake-debmirror')
with open(fake, 'w') as f:
    f.write('#!/bin/sh\necho "args: $*" > "%s/debmirror-args"\necho "Getting: dists/resolute/Release"\n'
            'mkdir -p "$(eval echo \\${$#})/dists"\nexit ${FAKE_CODE:-0}\n' % WORK)
os.chmod(fake, 0o755)
mir = dict(id='ubu', name='Ubuntu packages', folder='ubuntu', category='cat', method='debmirror', host='archive.ubuntu.com',
           root='ubuntu', dists=['resolute', 'resolute-updates'], sections=['main', 'restricted'], arch=['amd64'],
           keyring='ubuntu-archive-keyring.gpg', expect_gb=0.000001, how='deb http://x/ubuntu resolute main')
h = helper([mir], env_extra={'RECOVERY_DEBMIRROR': fake, 'RECOVERY_KEYRINGS': '/keys'})
st = run(h, 'ubu')
args = open(os.path.join(WORK, 'debmirror-args')).read()
check('debmirror is run with the right host, dists, sections and keyring', st['state'] == 'ok'
      and '--host=archive.ubuntu.com' in args and '--dist=resolute,resolute-updates' in args
      and '--section=main,restricted' in args and '--keyring=/keys/ubuntu-archive-keyring.gpg' in args
      and args.strip().endswith(os.path.join(KIT, 'cat', 'ubuntu')), args)
check('and the how-to is written in the mirror folder', 'deb http://x/ubuntu' in open(os.path.join(KIT, 'cat', 'ubuntu', 'HOW-TO-USE.txt')).read())
os.environ['FAKE_CODE'] = '3'
st = run(h, 'ubu')
os.environ.pop('FAKE_CODE')
check('a failed mirror run is reported with its last lines', st['state'] == 'failed' and 'code 3' in st['error'], st)
DISK['free'] = 10
try:
    run(h, 'ubu')
    held = False
except rk.Hold:
    held = True
DISK['free'] = 10 ** 12
check('a mirror is not started without room for it', held)

print('\n--- saved Docker images ---')
import socketserver
SOCK = os.path.join(WORK, 'docker.sock')


class DockerFake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith('/containers/json'):
            body = json.dumps([{'Image': 'nginx:1.31-alpine', 'ImageID': 'sha256:aaa'},
                               {'Image': 'sha256:deadbeef', 'ImageID': 'sha256:bbb'},
                               {'Image': 'auxcomm-forms', 'ImageID': 'sha256:ccc'}]).encode()
        elif self.path.startswith('/images/'):
            body = ('TAR OF ' + urllib.parse.unquote(self.path.split('/')[2])).encode() * 50
        else:
            body = b''
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def address_string(self):
        return 'docker'


class UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def get_request(self):
        req, _ = super().get_request()
        return req, ('docker', 0)


dsrv = UnixServer(SOCK, DockerFake)
threading.Thread(target=dsrv.serve_forever, daemon=True).start()
h = helper([dict(id='img', name='Images', category='cat', method='docker_save')], env_extra={'RECOVERY_DOCKER_SOCKET': SOCK})
st = run(h, 'img')
names = sorted(f['name'] for f in st.get('files', []))
check('every named image the containers use is saved, unnamed ones skipped', names == ['auxcomm-forms.tar', 'nginx_1.31-alpine.tar'], st)
check('with a checksum file and how to load them', os.path.exists(os.path.join(KIT, 'cat', 'Images', 'SHA256SUMS'))
      and 'docker load' in open(os.path.join(KIT, 'cat', 'Images', 'HOW-TO-USE.txt')).read())
mtime = os.path.getmtime(os.path.join(KIT, 'cat', 'Images', 'nginx_1.31-alpine.tar'))
_t.sleep(1.1)
st = run(h, 'img')
check('an unchanged image is not saved again', os.path.getmtime(os.path.join(KIT, 'cat', 'Images', 'nginx_1.31-alpine.tar')) == mtime)
dsrv.shutdown()

print('\n--- the real manifest ---')
m = json.load(open(os.path.join(HERE, 'manifest.json')))
ids = [i['id'] for i in m['items']]
cats = {c['id'] for c in m['categories']}
check('every item has a unique id and a known category', len(ids) == len(set(ids))
      and all(i['category'] in cats for i in m['items']))
finder = rk.Finder(None, None)
known = {'manual', 'mirror', 'debmirror', 'docker_save', 'local_zip', 'bootstick', 'installkit'}
check('every item uses a method the helper has', all(i['method'] in known or hasattr(finder, i['method']) for i in m['items']),
      [i['id'] for i in m['items'] if not (i['method'] in known or hasattr(finder, i['method']))])
check('every OS image that the maker checksums requires the checksum',
      all(i.get('require_checksum') for i in m['items'] if i['id'] in ('ubuntu-desktop', 'ubuntu-server', 'debian-netinst', 'debian-dvd')))
import re as _re
bad_re = []
for i in m['items']:
    for key in ('files', 'assets'):
        for p in i.get(key, []):
            try:
                _re.compile(p.replace('{ver}', '1'))
            except _re.error as e:
                bad_re.append((i['id'], p, str(e)))
check('every pattern in the manifest is valid', not bad_re, bad_re)

shutil.rmtree(WORK, ignore_errors=True)
server.shutdown()
print()
if fails:
    print('%d FAILURE(S):' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('all checks passed')
