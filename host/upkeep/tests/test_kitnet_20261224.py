"""Upkeep: the kit network written again with the station's own answers (24 Dec 2026, after the Trailer).  A kit set
up before today gets LAN 1 asking for an address, its ports tied to their names and the Pat firewall rule, with
nothing typed: by itself once after the update, or with the Manager's button.  Never with a port missing."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
fails = []


def check(label, cond, extra=''):
    print('  %s %s%s' % ('ok  ' if cond else 'FAIL', label, '' if cond else '  [%s]' % str(extra)[:400]))
    if not cond:
        fails.append(label)


W = tempfile.mkdtemp(prefix='kitnet-')
APP, ROOT, SYSN, STATE = (os.path.join(W, x) for x in ('app', 'root', 'sys', 'state'))
shutil.copytree(os.path.join(REPO, 'setup'), os.path.join(APP, 'setup'))
os.makedirs(os.path.join(APP, 'winlink_forms'))
open(os.path.join(APP, 'winlink_forms', 'VERSION'), 'w').write('2026.12.24-test\n')
SUB = os.path.join(APP, 'data', 'forms', 'submissions')
os.makedirs(os.path.join(SUB, 'manager', 'upkeep', 'requests'))
for d, mac in (('enp1s0', '78:55:36:0d:6f:81'), ('enp2s0', '78:55:36:0d:6f:80')):
    os.makedirs(os.path.join(SYSN, d))
    open(os.path.join(SYSN, d, 'address'), 'w').write(mac + '\n')
os.makedirs(os.path.join(ROOT, 'etc', 'netplan'))
# a kit set up before today: its old file (LAN 1 optional only), no KIT_LAN1/2 in .env, and Ubuntu's offline-install file
sys.path.insert(0, os.path.join(REPO, 'setup'))
import kit_network as k  # noqa: E402
os.environ['KIT_SYSNET'] = '/nonexistent'
old = k.netplan(k.plan('enp1s0', 'enp2s0'))
open(os.path.join(ROOT, 'etc', 'netplan', '60-kj6ttn-kit.yaml'), 'w').write(old.replace('      dhcp4: true\n      dhcp6: true\n', '', 1))
open(os.path.join(ROOT, 'etc', 'netplan', '00-installer-config.yaml'), 'w').write(
    'network:\n  version: 2\n  ethernets:\n    id0:\n      match:\n        macaddress: 78:55:36:0d:6f:81\n      set-name: enp1s0\n')
open(os.path.join(APP, '.env'), 'w').write('KIT=yes\nKIT_NETWORK=yes\nKIT_INFO_NET=192.168.212.0/22\n')
os.environ.update(KJ6TTN_UPKEEP_TEST='1', KJ6TTN_UPKEEP_ROOT=ROOT, KIT_SYSNET=SYSN, KJ6TTN_APP=APP,
                  KJ6TTN_DATA=os.path.join(APP, 'data'), KJ6TTN_UPKEEP_STATE=STATE, KJ6TTN_UPKEEP_OUT=os.path.join(W, 'out'),
                  KJ6TTN_LIB=os.path.join(W, 'lib'))
loader = importlib.machinery.SourceFileLoader('up', os.path.join(REPO, 'host', 'upkeep', 'kj6ttn-upkeep'))
spec = importlib.util.spec_from_loader('up', loader)
up = importlib.util.module_from_spec(spec)
loader.exec_module(up)
os.makedirs(STATE, exist_ok=True)

u = up.Upkeep()
u.apply_kitnet(asked=False)
kn = u.status['kitnet']
new = open(os.path.join(ROOT, 'etc', 'netplan', '60-kj6ttn-kit.yaml')).read()
check('by itself after the update: done', kn.get('state') == 'ok' and kn.get('checked_version') == '2026.12.24-test', kn)
check('LAN 1 now asks for an address, both ports tied by hardware address',
      'dhcp4: true' in new and 'macaddress: 78:55:36:0d:6f:81' in new and 'macaddress: 78:55:36:0d:6f:80' in new, new)
check('the old file is kept beside it', any(n.startswith('60-kj6ttn-kit.yaml.before-kit-') for n in os.listdir(os.path.join(ROOT, 'etc', 'netplan'))))
check('Ubuntu\'s offline-install file naming LAN 1 another way: moved aside, kept',
      not os.path.exists(os.path.join(ROOT, 'etc', 'netplan', '00-installer-config.yaml'))
      and any(n.startswith('00-installer-config.yaml.before-kit-') for n in os.listdir(os.path.join(ROOT, 'etc', 'netplan'))))
fw = open(os.path.join(ROOT, 'usr', 'local', 'sbin', 'kj6ttn-kit-firewall')).read()
check('the firewall has the Pat rule for LAN 1', 'ctorigdstport 8774' in fw and 'L1=enp1s0' in fw)
env = open(os.path.join(APP, '.env')).read()
check('.env now records the ports (and keeps what was there)', 'KIT_LAN1=enp1s0' in env and 'KIT_LAN2=enp2s0' in env and 'KIT=yes' in env, env)
check('.env still private', oct(os.stat(os.path.join(APP, '.env')).st_mode & 0o777) == '0o600')
before = sorted(os.listdir(os.path.join(ROOT, 'etc', 'netplan')))
print('--- the new network doesn\'t come up: everything goes back ---')
NP = os.path.join(ROOT, 'etc', 'netplan', '60-kj6ttn-kit.yaml')
open(NP, 'w').write(old.replace('      dhcp4: true\n      dhcp6: true\n', '', 1))       # as before the update
open(os.path.join(ROOT, 'etc', 'netplan', '00-installer-config.yaml'), 'w').write(
    'network:\n  version: 2\n  ethernets:\n    id0:\n      match:\n        macaddress: 78:55:36:0d:6f:81\n      set-name: enp1s0\n')
was_np = open(NP).read()
os.environ['KJ6TTN_UPKEEP_KITNET_BAD'] = 'enp2s0 has no 192.168.223.1'
ub = up.Upkeep(); ub.apply_kitnet(asked=True)
del os.environ['KJ6TTN_UPKEEP_KITNET_BAD']
check('says it did not come up and the old settings are back', ub.status['kitnet'].get('state') == 'failed'
      and 'old ones are back' in ub.status['kitnet'].get('detail', ''), ub.status['kitnet'])
check('the kit network file is the old one again', open(NP).read() == was_np)
check('Ubuntu\'s own file is back under its name', os.path.exists(os.path.join(ROOT, 'etc', 'netplan', '00-installer-config.yaml')))
ub2 = up.Upkeep(); ub2.apply_kitnet(asked=True)
check('pressed again once things are right: done', ub2.status['kitnet'].get('state') == 'ok' and 'dhcp4: true' in open(NP).read(), ub2.status['kitnet'])
before = sorted(os.listdir(os.path.join(ROOT, 'etc', 'netplan')))
u2 = up.Upkeep(); u2.apply_kitnet(asked=False)
check('by itself, the same version again: nothing done', sorted(os.listdir(os.path.join(ROOT, 'etc', 'netplan'))) == before)
shutil.rmtree(os.path.join(SYSN, 'enp2s0'))
u3 = up.Upkeep(); u3.apply_kitnet(asked=True)
check('the button with LAN 2 missing: refused, says what to do', u3.status['kitnet'].get('state') == 'failed'
      and 'unplug the power' in u3.status['kitnet'].get('detail', ''), u3.status['kitnet'])
check('... and nothing was changed', sorted(os.listdir(os.path.join(ROOT, 'etc', 'netplan'))) == before)
open(os.path.join(APP, '.env'), 'w').write('KIT=yes\nKIT_NETWORK=wifi\n')
u4 = up.Upkeep(); u4.apply_kitnet(asked=True)
check('Wi-Fi-only station: the button says it isn\'t the kit network', 'not the kit network' in u4.status['kitnet'].get('detail', ''))
print('--- a kit\'s web server settings, made again once per version ---')
os.makedirs(os.path.join(APP, 'nginx'))
shutil.copy(os.path.join(REPO, 'nginx', 'nginx.conf'), os.path.join(APP, 'nginx', 'nginx.conf'))
NG = os.path.join(APP, 'data', 'nginx')
os.makedirs(NG)
oldconf = open(os.path.join(REPO, 'nginx', 'nginx.conf')).read().replace('|[a-zA-Z0-9-]+\\.local)$).+$', ')$).+$')   # before 6 Nov
open(os.path.join(NG, 'nginx.conf'), 'w').write(oldconf)
ino = os.stat(os.path.join(NG, 'nginx.conf')).st_ino
open(os.path.join(APP, '.env'), 'w').write('KIT=yes\nKIT_NETWORK=yes\n')
u5 = up.Upkeep(); u5.rebuild_webconf()
live = open(os.path.join(NG, 'nginx.conf')).read()
import socket  # noqa: E402
h = socket.gethostname()
check('an old kit file: made again with this kit\'s own name', u5.status['webconf'].get('state') == 'ok' and '%s.local' % h in live
      and live.startswith('# kj6ttn kit (setup.sh start)'), u5.status['webconf'])
check('in place (same file, so the web server sees it)', os.stat(os.path.join(NG, 'nginx.conf')).st_ino == ino)
check('the old copy is kept', any(n.startswith('nginx.conf.before-rebuild-') for n in os.listdir(NG)))
u6 = up.Upkeep(); u6.rebuild_webconf()
check('once per version', u6.status['webconf'].get('detail', '').startswith('made again'))
open(os.path.join(NG, 'nginx.conf'), 'w').write(oldconf + '\n# --- Website over the AREDN mesh (meshweb)\n')
u7 = up.Upkeep(); u7.status['webconf'] = {}; u7.rebuild_webconf()
check('a file with the mesh website in it: left alone', u7.status['webconf'].get('state') == 'skipped'
      and open(os.path.join(NG, 'nginx.conf')).read().endswith('(meshweb)\n'))
open(os.path.join(APP, '.env'), 'w').write('KIT=no\n')
u8 = up.Upkeep(); u8.status['webconf'] = {}; before = open(os.path.join(NG, 'nginx.conf')).read(); u8.rebuild_webconf()
check('the main station (not a kit): never touched', open(os.path.join(NG, 'nginx.conf')).read() == before)

shutil.rmtree(W, ignore_errors=True)
print('\n%s' % ('ALL PASSED' if not fails else '%d FAILURE(S)' % len(fails)))
sys.exit(1 if fails else 0)
