"""Every full station gets the copier programs by itself (12 Dec 2026): from the Recovery Kit's saved programs
(no internet), else from the internet; the card says which, and copies wait with a plain reason meanwhile.

    python3 tests/test_zim_images_20261212.py          (from winlink_forms/)
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import zim_maker as zm  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (('  %s' % (detail,)) if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


class Docker:
    def __init__(self, have=(), pull_ok=True, load_ok=True):
        self.have = set(have)
        self.pull_ok, self.load_ok = pull_ok, load_ok
        self.pulled, self.loaded = [], []

    def available(self):
        return True

    def image_present(self, image):
        return image in self.have

    def pull(self, image):
        self.pulled.append(image)
        if self.pull_ok:
            self.have.add(image)
            return ''
        return 'Get "https://ghcr.io/v2/": dial tcp: lookup ghcr.io: no such host'

    def load(self, path):
        self.loaded.append(os.path.basename(path))
        if self.load_ok:
            self.have.add({zm.Maker.kit_tar_name(i): i for i in (Z, Y)}[os.path.basename(path)])
            return ''
        return 'bad tar'


Z, Y = 'ghcr.io/openzim/zimit:3.1.3', 'ghcr.io/openzim/youtube:latest'


def maker(docker, kit_files=()):
    work = tempfile.mkdtemp(prefix='zimimg-')
    kit = os.path.join(work, 'kit-images')
    os.makedirs(kit)
    for name in kit_files:
        open(os.path.join(kit, name), 'wb').write(b'tar')
    cfg = zm.Config({'ZIM_STATE_DIR': os.path.join(work, 'state'), 'ZIM_LIBRARY': os.path.join(work, 'lib'),
                     'ZIM_KIT_IMAGES': kit, 'ZIMIT_IMAGE': Z, 'YOUTUBE_IMAGE': Y})
    os.makedirs(cfg.library, exist_ok=True)
    return zm.Maker(cfg, docker=docker)


print('--- names match the Recovery Kit helper\'s saved files ---')
check('zimit', zm.Maker.kit_tar_name(Z) == 'ghcr.io_openzim_zimit_3.1.3.tar', zm.Maker.kit_tar_name(Z))
check('youtube', zm.Maker.kit_tar_name(Y) == 'ghcr.io_openzim_youtube_latest.tar', zm.Maker.kit_tar_name(Y))

print('--- both already here: nothing fetched ---')
d = Docker(have=(Z, Y))
m = maker(d)
m.ensure_images(wait=True)
check('no pull, no load', not d.pulled and not d.loaded)

print('--- offline, but the Recovery Kit has them ---')
d = Docker(pull_ok=False)
m = maker(d, kit_files=(zm.Maker.kit_tar_name(Z), zm.Maker.kit_tar_name(Y)))
m.ensure_images(wait=True)
check('loaded from the kit, no internet tried', sorted(d.loaded) == sorted([zm.Maker.kit_tar_name(Z), zm.Maker.kit_tar_name(Y)])
      and not d.pulled, (d.loaded, d.pulled))
check('the card says where it came from', m.fetch[Z]['state'] == 'ok' and 'Recovery Kit' in m.fetch[Z]['note'], m.fetch)
check('ready now', m.image_ready(Z) and m.image_ready(Y))

print('--- online, nothing in the kit ---')
d = Docker()
m = maker(d)
m.ensure_images(wait=True)
check('fetched from the internet', sorted(d.pulled) == sorted([Z, Y]), d.pulled)
check('the card says so', 'internet' in m.fetch[Y]['note'])

print('--- offline, nothing in the kit ---')
d = Docker(pull_ok=False)
m = maker(d)
m.ensure_images(wait=True)
check('not ready, with a plain reason', m.fetch[Z]['state'] == 'failed' and 'comes by itself when this station has internet'
      in m.fetch[Z]['note'], m.fetch[Z])
m.write_status()
import json
st = json.load(open(m.status_path))
check('the status file carries it for the card', st.get('fetch', {}).get(Z, {}).get('state') == 'failed', st.get('fetch'))
n = len(d.pulled)
m.ensure_images(wait=True)
check('it does not hammer: no second try within a few hours', len(d.pulled) == n, d.pulled)
m.fetch[Z]['t'] -= 7 * 3600
m.fetch[Y]['t'] -= 7 * 3600
m.ensure_images(wait=True)
check('tries again after a few hours', len(d.pulled) == n + 2, d.pulled)
job = {'id': 'j1', 'kind': 'website', 'title': 'Test', 'state': 'queued', 'url': 'https://example.org/'}
m.cfg.work_host = '/x'
m._start(job)
check('a copy waits, saying why in plain words', 'not on this server yet' in job.get('waiting', '')
      and 'internet' in job.get('waiting', ''), job.get('waiting'))

print('--- the Recovery Kit saves the same two programs the copier uses ---')
import json, re
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
items = {i['id']: i for i in json.load(open(os.path.join(ROOT, 'recovery_kit', 'manifest.json')))['items']}
compose = open(os.path.join(ROOT, 'docker-compose.yml')).read()
z = re.search(r'ZIMIT_IMAGE=(\S+)', compose).group(1)
y = re.search(r'YOUTUBE_IMAGE=(\S+)', compose).group(1)
check('docker-images saves Zimit and the YouTube copier, as named in docker-compose.yml',
      sorted(items['docker-images'].get('extra_images', [])) == sorted([z, y]), (items['docker-images'].get('extra_images'), z, y))
check('the copier sees the saved programs', '/kit-images:ro' in compose and 'This_server_s_Docker_images' in compose)

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
