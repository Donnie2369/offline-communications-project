"""USB security finding F (24 Nov 2026, decided by the owner): the server opens FAT and exFAT sticks by itself,
never a Linux ext4 one, except backup drives an admin's setup run listed in a root-owned file.

    python3 host/usb/tests/test_ext4_20261124.py
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
USB = os.path.dirname(HERE)
TOP = os.path.dirname(os.path.dirname(USB))
fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (('  %r' % (detail,)) if not cond else ''))
    if not cond:
        fails.append(label)


W = tempfile.mkdtemp(prefix='ext4-test-')
ETC, MEDIA, BIN = os.path.join(W, 'etc'), os.path.join(W, 'media'), os.path.join(W, 'bin')
for d in (ETC, os.path.join(ETC, 'kj6ttn'), MEDIA, BIN):
    os.makedirs(d, exist_ok=True)
open(os.path.join(ETC, 'fstab'), 'w').write('LABEL=kitdata /srv/data ext4 defaults,noatime,nofail 0 2\n')
CALLS = os.path.join(W, 'calls.txt')


def tool(name, body):
    p = os.path.join(BIN, name)
    open(p, 'w').write('#!/bin/sh\n' + body + '\n')
    os.chmod(p, 0o755)
    return p


tool('logger', 'echo "logger $*" >> %s' % CALLS)
mount = tool('systemd-mount', 'echo "mount $*" >> %s' % CALLS)
blkid = tool('blkid', 'case "$*" in *sdk1*) echo kitdata;; esac')
port = tool('usb-port', 'echo "port $*" >> %s' % CALLS)

src = open(os.path.join(USB, 'kj6ttn-usb-mount')).read()
src = (src.replace('/etc/', ETC + '/').replace('/usr/bin/systemd-mount', mount).replace('/sbin/blkid', blkid)
       .replace('/usr/local/lib/kj6ttn/kj6ttn-usb-port', port).replace('/media/kj6ttn-usb', MEDIA))
script = os.path.join(W, 'kj6ttn-usb-mount')
open(script, 'w').write(src)
os.chmod(script, 0o755)


def plug(dev, uuid, fs):
    open(CALLS, 'w').close()
    subprocess.run(['sh', script, dev, uuid, fs], env=dict(os.environ, PATH=BIN + ':' + os.environ['PATH']),
                   check=False, capture_output=True)
    return open(CALLS).read()


OK = os.path.join(ETC, 'kj6ttn', 'usb-ext4-ok')
print('--- what opens by itself ---')
out = plug('/dev/sdb1', 'CE3B-6277', 'exfat')
check('an exFAT stick opens', 'mount' in out and '-t exfat' in out and 'noexec' in out, out)
out = plug('/dev/sdb1', 'CE3B-6277', 'vfat')
check('a FAT stick opens', 'mount' in out and '-t vfat' in out, out)
out = plug('/dev/sdc1', '1a2b3c4d-0000-1111-2222-333344445555', 'ext4')
check('an ext4 stick is NOT opened', 'mount ' not in out, out)
check('... it says why in the system log', 'Linux ext4 format' in out and 'exFAT' in out, out)
check('... and tells the Manager (refused)', 'port --refused /dev/sdc1 1a2b3c4d-0000-1111-2222-333344445555 ext4' in out, out)
out = plug('/dev/sdc1', 'aaaa-1', 'ext3')
check('ext3 and ext2 the same', 'mount ' not in out and '--refused' in out, out)
out = plug('/dev/sdd1', 'bbbb-2', 'btrfs')
check('any other format is not opened, and the Manager is told', 'mount ' not in out and '--refused' in out, out)

print('\n--- backup drives listed by setup ---')
open(OK, 'w').write('# backup drives\n1a2b3c4d-0000-1111-2222-333344445555\n')
os.chmod(OK, 0o644)
out = plug('/dev/sdc1', '1a2b3c4d-0000-1111-2222-333344445555', 'ext4')
check('a listed backup drive in ext4 opens (noexec, nosuid, nodev)', 'mount' in out and '-t ext4' in out
      and 'noexec' in out and 'nosuid' in out and 'nodev' in out, out)
out = plug('/dev/sdc1', '1a2b3c4d', 'ext4')
check('only the exact UUID (a part of it is not enough)', 'mount ' not in out, out)
os.chmod(OK, 0o666)
out = plug('/dev/sdc1', '1a2b3c4d-0000-1111-2222-333344445555', 'ext4')
check('a list anyone can write is not trusted', 'mount ' not in out, out)
os.chmod(OK, 0o644)
os.rename(OK, OK + '.real')
os.symlink(OK + '.real', OK)
out = plug('/dev/sdc1', '1a2b3c4d-0000-1111-2222-333344445555', 'ext4')
check('a list that is a link is not trusted', 'mount ' not in out, out)
os.remove(OK)
os.rename(OK + '.real', OK)

print('\n--- drives /etc/fstab already opens ---')
out = plug('/dev/sdk1', 'kitd-0001', 'ext4')
check("the kit's data drive (fstab LABEL=kitdata) is left to fstab, silently", out == '', out)

print('\n--- the setup run and the port helper ---')
setup = open(os.path.join(TOP, 'setup', 'setup.sh')).read()
check('setup lists only ext4 drives that carry the backup set tag', '.auxcomm-backup-drive' in setup
      and '/etc/kj6ttn/usb-ext4-ok' in setup and 'chown root:root /etc/kj6ttn/usb-ext4-ok' in setup)
env = dict(os.environ, KJ6TTN_USB_TOP=os.path.join(W, 'top'), KJ6TTN_SYS=os.path.join(W, 'nosys'),
           KJ6TTN_PROC=os.path.join(W, 'noproc'))
subprocess.run([sys.executable, os.path.join(USB, 'kj6ttn-usb-port'), '--refused', '/dev/sdc1', 'abcd-1234', 'ext4'],
               env=env, check=True)
rec = json.load(open(os.path.join(W, 'top', '.ports', 'refused-abcd-1234.json')))
check('the port helper writes refused-<UUID>.json', rec.get('refused') == 'format' and rec.get('fs') == 'ext4', rec)
subprocess.run([sys.executable, os.path.join(USB, 'kj6ttn-usb-port'), '--refused', '/dev/../etc', 'x/y', 'ext4'],
               env=env, check=True)
check('odd names are ignored', sorted(os.listdir(os.path.join(W, 'top', '.ports'))) == ['machine.json', 'refused-abcd-1234.json'],
      os.listdir(os.path.join(W, 'top', '.ports')))

print('\n--- the USB helper and the Manager card ---')
sys.path.insert(0, os.path.join(TOP, 'usb_handoff'))
helper_src = open(os.path.join(TOP, 'usb_handoff', 'handoff_helper.py')).read()
check('the USB helper lists refusals from the last 15 minutes', "'refused': self._refused()" in helper_src
      and '15 * 60' in helper_src)
card = open(os.path.join(TOP, 'winlink_forms', 'templates', 'handoff', '_card.html')).read()
check('the USB card says: Linux format, not opened, format it as exFAT', "which the server doesn't open by itself" in card
      and '<strong>exFAT</strong>' in card)

print()
if fails:
    print('FAILED: %d' % len(fails))
    sys.exit(1)
print('ALL PASSED')
