"""Host side of usbsticks-20261027: which port (kj6ttn-usb-port), the Pi light (kj6ttn-usb-light), and stick
names (kj6ttn-usb-label), against a fake /sys and stand-in commands.  Runs as an ordinary user.

    python3 host/usb/tests/test_sticks_host_20261027.py
"""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = os.path.dirname(os.path.dirname(HERE))
fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)


W = tempfile.mkdtemp(prefix='sticks-host-')
SYS, PROC, TOP = os.path.join(W, 'sys'), os.path.join(W, 'proc'), os.path.join(W, 'media')
os.environ.update(KJ6TTN_SYS=SYS, KJ6TTN_PROC=PROC, KJ6TTN_USB_TOP=TOP)

print('\n--- which port: a stick in a USB hub on a Raspberry Pi 4 ---')
ctrl = os.path.join(SYS, 'devices', 'platform', 'scb', '0000:01:00.0')
root = os.path.join(ctrl, 'usb2')
put(os.path.join(root, 'busnum'), '2\n'); put(os.path.join(root, 'devpath'), '0\n'); put(os.path.join(root, 'version'), ' 3.00\n')
hub = os.path.join(root, '2-1')
for k, v in (('busnum', '2'), ('devpath', '1'), ('maxchild', '4'), ('product', 'USB3.0 Hub'), ('manufacturer', 'Anker')):
    put(os.path.join(hub, k), v + '\n')
dev = os.path.join(hub, '2-1.3')
for k, v in (('busnum', '2'), ('devpath', '1.3'), ('speed', '5000')):
    put(os.path.join(dev, k), v + '\n')
blk = os.path.join(dev, '2-1.3:1.0', 'host0', 'target0:0:0', '0:0:0:0', 'block', 'sdb', 'sdb1')
os.makedirs(blk)
os.makedirs(os.path.join(SYS, 'class', 'block'))
os.symlink(blk, os.path.join(SYS, 'class', 'block', 'sdb1'))
os.makedirs(os.path.join(SYS, 'bus', 'usb', 'devices'))
os.symlink(root, os.path.join(SYS, 'bus', 'usb', 'devices', 'usb2'))
put(os.path.join(PROC, 'device-tree', 'model'), 'Raspberry Pi 4 Model B Rev 1.4\x00')
put(os.path.join(SYS, 'class', 'leds', 'ACT', 'brightness'), '0\n')
port = load('kj6ttn_usb_port', os.path.join(HOST, 'usb', 'kj6ttn-usb-port'))
check('runs', port.main(['x', '/dev/sdb1', 'CE3B-6277']) == 0)
info = json.load(open(os.path.join(TOP, '.ports', 'CE3B-6277.json')))
check('the port key: controller, USB 3 bus, port chain', info['key'] == '0000:01:00.0|usb3|1.3', info)
check('it knows the stick is in a hub with 4 ports', info['hub'] and info['hub']['key'] == '0000:01:00.0|usb3|1'
      and info['hub']['ports'] == 4 and info['hub']['product'] == 'USB3.0 Hub', info)
m = json.load(open(os.path.join(TOP, '.ports', 'machine.json')))
check('the machine is a Raspberry Pi 4 with the ACT light', m['kind'] == 'pi4' and m['light'] == 'ACT' and m['model'].startswith('Raspberry Pi 4'), m)
check('a bad device name or id is ignored', port.main(['x', '/etc/passwd', 'CE3B-6277']) == 0 and port.main(['x', '/dev/sdb1', '../x']) == 0
      and not os.path.exists(os.path.join(TOP, 'x.json')))
os.remove(os.path.join(TOP, '.ports', 'CE3B-6277.json'))
os.rename(os.path.join(TOP, '.ports'), os.path.join(TOP, 'real-ports'))
os.symlink(os.path.join(TOP, 'real-ports'), os.path.join(TOP, '.ports'))
port.main(['x', '/dev/sdb1', 'CE3B-6277'])
check('a .ports folder that is a link is never written through', not os.path.exists(os.path.join(TOP, 'real-ports', 'CE3B-6277.json')))
os.remove(os.path.join(TOP, '.ports'))
os.rename(os.path.join(TOP, 'real-ports'), os.path.join(TOP, '.ports'))
os.symlink('/etc/hostname-not-here', os.path.join(TOP, '.ports', 'CE3B-6277.json'))
port.main(['x', '/dev/sdb1', 'CE3B-6277'])
check('a planted link in place of the file is replaced, not followed', not os.path.islink(os.path.join(TOP, '.ports', 'CE3B-6277.json')))
os.remove(os.path.join(TOP, '.ports', 'machine.json'))
check('--machine writes only machine.json (the installer, no stick in)', port.main(['x', '--machine']) == 0
      and os.path.exists(os.path.join(TOP, '.ports', 'machine.json')) and not os.path.exists(os.path.join(TOP, '.ports', '--machine.json')))
put(os.path.join(SYS, 'class', 'dmi', 'id', 'sys_vendor'), 'AZW\n'); put(os.path.join(SYS, 'class', 'dmi', 'id', 'product_name'), 'SER\n')
os.remove(os.path.join(PROC, 'device-tree', 'model'))
check('a mini PC is a "pc" with its maker and model', port.machine()['kind'] == 'pc' and port.machine()['model'] == 'AZW SER')

print('\n--- the Pi light ---')
H = os.path.join(W, 'handoff')
os.makedirs(H)
os.environ['KJ6TTN_HANDOFF_DIR'] = H
light = load('kj6ttn_usb_light', os.path.join(HOST, 'usb-light', 'kj6ttn-usb-light'))
now = time.time()
stamp = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now))
check('no helper files: solid', light.mode_now(now) == 'solid')
put(os.path.join(H, 'light.json'), json.dumps({'mode': 'slow', 'at': stamp}))
check('carry stick in, all on it: slow blink', light.mode_now(now) == 'slow')
put(os.path.join(H, 'busy.json'), json.dumps({'uuid': 'X', 'at': stamp}))
check('writing: fast blink', light.mode_now(now) == 'fast')
check('an old busy file (helper stopped mid-write) does not keep it fast', light.mode_now(now + 120) == 'solid')
os.remove(os.path.join(H, 'busy.json'))
check('an old light file counts as no helper: solid, never "OK to pull" by mistake', light.mode_now(now + 120) == 'solid')
check('a light file from the future (clock stepped back) is old too', light.mode_now(now - 120) == 'solid')
os.mkfifo(os.path.join(H, 'busy.json'))
t0 = time.time()
check('a pipe put in place of a file never freezes the light', light.mode_now(now) == 'slow' and time.time() - t0 < 2)
os.remove(os.path.join(H, 'busy.json'))
check('slow is 1 s on, 1 s off', [light.is_on('slow', t) for t in (0.5, 1.5, 2.5)] == [True, False, True])
check('fast is 0.1 s on, 0.1 s off', [light.is_on('fast', t) for t in (0.05, 0.15, 0.25)] == [True, False, True])
check('solid is always on', all(light.is_on('solid', t) for t in (0.1, 1.1, 2.7)))
put(os.path.join(SYS, 'class', 'leds', 'ACT', 'trigger'), 'none [mmc0] timer heartbeat\n')
check('it notes the light\'s normal job to put back', light.current_trigger(os.path.join(SYS, 'class', 'leds', 'ACT')) == 'mmc0')
os.environ['KJ6TTN_LEDS'] = os.path.join(W, 'no-leds')
light2 = load('kj6ttn_usb_light2', os.path.join(HOST, 'usb-light', 'kj6ttn-usb-light'))
check('no light on this computer: it stops at once', light2.main() == 0)

print('\n--- naming a stick ---')
U = os.path.join(W, 'usbctl')
os.makedirs(U)
os.environ.update(KJ6TTN_USB_DIR=U, KJ6TTN_UID=str(os.getuid()))
label = load('kj6ttn_usb_label', os.path.join(HOST, 'usb-label', 'kj6ttn-usb-label'))
mounted = {os.path.join(TOP, 'CE3B-6277')}
os.makedirs(os.path.join(TOP, 'CE3B-6277'), exist_ok=True)
calls = []
busy = {'on': False}


swap = {'on': False}


def fake_run(cmd, timeout=120):
    calls.append(cmd)
    if cmd[0] == 'findmnt' and '--source' in cmd:
        return 0, ('/media/x' if os.path.join(TOP, 'CE3B-6277') in mounted else '')
    if cmd[0] == 'findmnt':
        return 0, '/dev/sdb1 vfat'
    if cmd[0] == 'blkid':
        return 0, 'OTHER-1' if swap['on'] else 'CE3B-6277'
    if cmd[0] == 'systemd-umount' and not busy['on']:
        mounted.discard(cmd[1])
    if cmd[0] == label.MOUNT and not swap.get('noopen'):
        mounted.add(os.path.join(TOP, cmd[2]))
    return 0, ''


label.run = fake_run
label.os.path.ismount = lambda p: p in mounted
label.which = lambda tool: '/usr/sbin/' + tool if tool in ('fatlabel', 'exfatlabel') else ''
label.time.sleep = lambda s: None
put(os.path.join(U, 'label.json'), json.dumps({'items': [{'uuid': 'CE3B-6277', 'label': 'kj6ttn-c1'},
                                                         {'uuid': '../../etc', 'label': 'X'}, {'uuid': 'AB-1', 'label': 'BAD LABEL!'}]}))
label.main()
res = json.load(open(os.path.join(U, 'label-result.json')))['results']
check('only the good request is done', len(res) == 1 and res[0]['uuid'] == 'CE3B-6277' and res[0]['ok'], res)
order = [c[0] for c in calls]
check('order: find, boot stick?, sync, close, same stick?, rename, open again',
      order == ['findmnt', 'blkid', 'sync', 'systemd-umount', 'blkid', 'findmnt', '/usr/sbin/fatlabel', label.MOUNT], order)
check('the name is in capitals', calls[6] == ['/usr/sbin/fatlabel', '/dev/sdb1', 'KJ6TTN-C1'], calls[6])
check('the request file is removed', not os.path.exists(os.path.join(U, 'label.json')))
check('the stick is open again', os.path.join(TOP, 'CE3B-6277') in mounted)
calls.clear()
busy['on'] = True
put(os.path.join(U, 'label.json'), json.dumps({'items': [{'uuid': 'CE3B-6277', 'label': 'KJ6TTN-C1'}]}))
label.main()
res = json.load(open(os.path.join(U, 'label-result.json')))['results']
check('a busy stick is left alone: tried 10 times, not renamed', not res[0]['ok'] and 'in use' in res[0]['detail']
      and [c[0] for c in calls].count('systemd-umount') == 10 and not any(c[0].endswith('fatlabel') for c in calls), res)
busy['on'] = False
swap['on'] = True
calls.clear()
put(os.path.join(U, 'label.json'), json.dumps({'items': [{'uuid': 'CE3B-6277', 'label': 'KJ6TTN-C1'}]}))
label.main()
res = json.load(open(os.path.join(U, 'label-result.json')))['results']
check('a different stick on the same device (swapped meanwhile) is never renamed', not res[0]['ok']
      and 'changed' in res[0]['detail'] and not any(c[0].endswith('fatlabel') for c in calls), res)
swap['on'] = False
mounted.add(os.path.join(TOP, 'CE3B-6277'))
swap['noopen'] = True
put(os.path.join(U, 'label.json'), json.dumps({'items': [{'uuid': 'CE3B-6277', 'label': 'KJ6TTN-C1'}]}))
label.main()
res = json.load(open(os.path.join(U, 'label-result.json')))['results']
check('named but not open again: says so (pull it out and put it back)', not res[0]['ok'] and 'did not open again' in res[0]['detail'], res)
swap['noopen'] = False
mounted.add(os.path.join(TOP, 'CE3B-6277'))
put(os.path.join(U, 'label.json'), json.dumps({'items': [{'uuid': 'CE3B-6277', 'label': '-V'}]}))
label.main()
check('a name starting with "-" is refused (it would read as an option)', not any(c[-1] == '-V' for c in calls))
os.makedirs(os.path.join(TOP, 'CE3B-6277', 'KJ6TTN-backup'), exist_ok=True)
put(os.path.join(TOP, 'CE3B-6277', 'KJ6TTN-backup', '.auxcomm-backup-drive'), '{}')
put(os.path.join(U, 'label.json'), json.dumps({'items': [{'uuid': 'CE3B-6277', 'label': 'KJ6TTN-C1'}]}))
label.main()
res = json.load(open(os.path.join(U, 'label-result.json')))['results']
check('a backup drive is never renamed', not res[0]['ok'] and 'backup drive' in res[0]['detail'], res)
os.remove(os.path.join(TOP, 'CE3B-6277', 'KJ6TTN-backup', '.auxcomm-backup-drive'))
# 19 Nov 2026: a boot stick is never renamed (laptops find it by the name KJ6TTNBOOT)
os.makedirs(os.path.join(TOP, 'CE3B-6277', 'casper'), exist_ok=True)
put(os.path.join(TOP, 'CE3B-6277', 'casper', 'filesystem.squashfs'), 'x')
calls.clear()
put(os.path.join(U, 'label.json'), json.dumps({'items': [{'uuid': 'CE3B-6277', 'label': 'KJ6TTN-C1'}]}))
label.main()
res = json.load(open(os.path.join(U, 'label-result.json')))['results']
check('a boot stick is never renamed (and not closed)', not res[0]['ok'] and 'boot stick' in res[0]['detail']
      and not any(c[0].endswith('fatlabel') or c[0] == 'systemd-umount' for c in calls), res)
os.remove(os.path.join(TOP, 'CE3B-6277', 'casper', 'filesystem.squashfs'))
_run = label.run
label.run = lambda cmd, timeout=120: (0, 'KJ6TTNBOOT') if cmd[:4] == ['blkid', '-s', 'LABEL', '-o'] else _run(cmd, timeout)
put(os.path.join(U, 'label.json'), json.dumps({'items': [{'uuid': 'CE3B-6277', 'label': 'KJ6TTN-C1'}]}))
label.main()
res = json.load(open(os.path.join(U, 'label-result.json')))['results']
check('a stick named KJ6TTNBOOT is never renamed', not res[0]['ok'] and 'KJ6TTNBOOT' in res[0]['detail'], res)
label.run = _run
label.source_of = lambda where: ('/dev/sdb1', 'ntfs3')
put(os.path.join(U, 'label.json'), json.dumps({'items': [{'uuid': 'CE3B-6277', 'label': 'KJ6TTN-C1'}]}))
label.main()
res = json.load(open(os.path.join(U, 'label-result.json')))['results']
check('no renaming tool: says so, and the stick is not closed', not res[0]['ok'] and 'not on this server' in res[0]['detail'], res)
os.symlink('/tmp', os.path.join(W, 'linked'))
label.D = os.path.join(W, 'linked', 'x')
check('a control folder through a link is refused', label.linked_folder(label.D))

print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails))
sys.exit(1 if fails else 0)
