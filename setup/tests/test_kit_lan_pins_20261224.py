"""24 Dec 2026 (Trailer, first offline field build): LAN 1 asks for an address itself, each port is tied to its name by
its hardware address, the station records which port is which, setup never rebuilds the kit with a port missing,
another netplan file naming a port another way is found, and a kit answers only its own .local name."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
import kit_network as k  # noqa: E402

fails = []


def check(label, cond, extra=''):
    print('  %s %s%s' % ('ok  ' if cond else 'FAIL', label, '' if cond else '  [%s]' % str(extra)[:400]))
    if not cond:
        fails.append(label)


def sysnet(assign=None, **macs):
    d = tempfile.mkdtemp()
    for dev, mac in macs.items():
        os.makedirs(os.path.join(d, dev))
        with open(os.path.join(d, dev, 'address'), 'w') as f:
            f.write(mac + '\n')
        with open(os.path.join(d, dev, 'addr_assign_type'), 'w') as f:
            f.write('%s\n' % (assign or {}).get(dev, 0))
    os.environ['KIT_SYSNET'] = d
    return d


def block(text, dev):
    lines = text.split('\n')
    i = lines.index('    %s:' % dev)
    out = []
    for ln in lines[i + 1:]:
        if not ln.startswith('      '):
            break
        out.append(ln.strip())
    return out


print('--- the kit network file ---')
sysnet(enp1s0='78:55:36:0D:6F:81', enp2s0='78:55:36:0d:6f:80')
t = k.netplan(k.plan())
l1, l2 = block(t, 'enp1s0'), block(t, 'enp2s0')
check('LAN 1 asks for an address (any internet: home router, Starlink, EOC)', 'dhcp4: true' in l1 and 'dhcp6: true' in l1 and 'optional: true' in l1, l1)
check('LAN 1 tied to its hardware address', 'macaddress: 78:55:36:0d:6f:81' in l1 and 'set-name: enp1s0' in l1, l1)
check('LAN 2 tied to its own, no DHCP from outside', 'dhcp4: false' in l2 and 'macaddress: 78:55:36:0d:6f:80' in l2 and 'set-name: enp2s0' in l2, l2)
sysnet(enp1s0='78:55:36:0d:6f:81')
t = k.netplan(k.plan())
check('a port not there now: not tied (nothing to read)', 'match:' not in '\n'.join(block(t, 'enp2s0')))
sysnet(assign={'enp2s0': 3}, enp1s0='78:55:36:0d:6f:81', enp2s0='aa:bb:cc:dd:ee:ff')
t = k.netplan(k.plan())
check('a changed (not its own) hardware address is not used', 'aa:bb' not in t and 'set-name: enp1s0' in block(t, 'enp1s0'), t)
sysnet(eth0='dc:a6:32:00:00:01')
t = k.netplan(k.plan(lan1='none', lan2='eth0'))
check('one-port Pi kit: no LAN 1, its port tied', 'dhcp4: true' not in t and 'set-name: eth0' in block(t, 'eth0'), t)

print('\n--- what the station records ---')
sysnet(enp1s0='78:55:36:0d:6f:81', enp2s0='78:55:36:0d:6f:80')
e = k.env_lines(k.plan('enp1s0', 'enp2s0'))
check('KIT_LAN1 / KIT_LAN2 and their addresses in .env', 'KIT_LAN1=enp1s0\n' in e and 'KIT_LAN2=enp2s0\n' in e
      and 'KIT_LAN2_MAC=78:55:36:0d:6f:80\n' in e, e)
w = k.env_lines(k.plan('enp1s0', 'enp2s0', wifi='wlo1', mode='wifi'))
check('Wi-Fi only: no ports recorded (the cable stays on the router)', 'KIT_LAN1=\n' in w and 'KIT_LAN2=\n' in w, w)

print('\n--- the ports a kit used before, from its old file (kits set up before today) ---')
sysnet()
check('two-port kit file', k.recorded_ports(k.netplan(k.plan('enp1s0', 'enp2s0'))) == ('enp1s0', 'enp2s0'))
check('one-port kit file', k.recorded_ports(k.netplan(k.plan('none', 'eth0'))) == ('none', 'eth0'))
check('not our file', k.recorded_ports('network: {}') == ('', ''))

print('\n--- another netplan file names a port another way ---')
sysnet(enp1s0='78:55:36:0d:6f:81', enp2s0='78:55:36:0d:6f:80')
p = k.plan('enp1s0', 'enp2s0')
same = 'network:\n  version: 2\n  ethernets:\n    enp1s0:\n      match:\n        macaddress: 78:55:36:0d:6f:81\n      set-name: enp1s0\n'
other = 'network:\n  version: 2\n  ethernets:\n    id0:\n      match:\n        macaddress: 78:55:36:0d:6f:80\n      set-name: enp1s0\n'
mixed = other + '  wifis:\n    wlo1:\n      access-points: {}\n'
check('the installer\'s file under the same name: fine (netplan merges it)', k.netplan_conflicts(p, {'00.yaml': same}) == [])
check('the installer\'s file under another name for our port: found, safe to move aside',
      k.netplan_conflicts(p, {'00.yaml': other}) == [('00.yaml', 'id0', True)], k.netplan_conflicts(p, {'00.yaml': other}))
check('... with other settings in it: found, not safe to move', k.netplan_conflicts(p, {'00.yaml': mixed}) == [('00.yaml', 'id0', False)])

print('\n--- web server settings: a kit answers only its own .local name ---')
repo = os.path.abspath(os.path.join(HERE, '..', '..'))
conf = open(os.path.join(repo, 'nginx', 'nginx.conf')).read()
out = k.nginx(conf, k.plan(), host='kj6ttn-trailer')
check('its own name on the main site', 'kj6ttn-trailer kj6ttn-trailer.local' in out)
check('no more "any .local" on the main site', '"~^[a-z0-9-]+\\.local$";' not in out.split(k.OTHER_LOCAL_MARK)[0], out[:200])
check('https refuses names that aren\'t its own (no "any .local" there either)', '[a-zA-Z0-9-]+\\.local)$' not in out)
check('another station\'s .local name on http gets the "this is not that station" page', k.OTHER_LOCAL_MARK in out and 'This is kj6ttn-trailer, not $host' in out)

print('\n--- setup never rebuilds the kit with a port missing ---')
d = sysnet(enp1s0='78:55:36:0d:6f:81')
fn = subprocess.run(['sed', '-n', '/^kit_port_missing() {/,/^}/p', os.path.join(repo, 'setup', 'setup.sh')], capture_output=True, text=True).stdout
r = subprocess.run(['bash', '-c', fn + '\nkit_port_missing enp1s0 enp2s0; echo "|"; kit_port_missing enp1s0; echo "|"; kit_port_missing none enp1s0'],
                   capture_output=True, text=True, env=dict(os.environ, SETUP_SYSNET=d))
check('LAN 2 gone: named; both there or one-port: nothing', r.stdout.split('|') == ['enp2s0\n', '\n', '\n'], r.stdout)
s = open(os.path.join(repo, 'setup', 'setup.sh')).read()
check('setup stops before choosing ports when one is missing', s.index('gone="$(kit_port_missing') < s.index('read -r lan1 lan2 < <(pick_lans'))

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILURE(S)' % len(fails)))
sys.exit(1 if fails else 0)
