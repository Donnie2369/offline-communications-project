"""Station link (14 Dec 2026): this station's own 169.254 address on its internet port."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.abspath(os.path.join(HERE, '..', 'kj6ttn-stationlink'))
fails = []


def check(label, cond, extra=''):
    print('  %s %s%s' % ('ok  ' if cond else 'FAIL', label, '' if cond else '  [%s]' % str(extra)[:300]))
    if not cond:
        fails.append(label)


W = tempfile.mkdtemp(prefix='stationlink-')
SYS, DATA, APP, LOG = (os.path.join(W, x) for x in ('sys', 'data', 'app', 'ip.log'))
os.makedirs(APP)
open(os.path.join(W, 'machine-id'), 'w').write('0123456789abcdef0123456789abcdef\n')
STATUS = os.path.join(DATA, 'forms', 'submissions', 'manager', 'stationlink', 'status.json')


def port(name, wired=True, wifi=False, carrier='1', lower=None):
    d = os.path.join(SYS, name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'type'), 'w').write('1\n')
    open(os.path.join(d, 'carrier'), 'w').write(carrier + '\n')
    if wired:
        os.makedirs(os.path.join(d, 'device'), exist_ok=True)
    if wifi:
        os.makedirs(os.path.join(d, 'wireless'), exist_ok=True)
    if lower:
        open(os.path.join(d, 'lower_' + lower), 'w').write('')


def reset():
    shutil.rmtree(SYS, ignore_errors=True)
    os.makedirs(SYS)
    for p in (LOG, STATUS):
        if os.path.exists(p):
            os.remove(p)
    open(os.path.join(APP, '.env'), 'w').write('')


def run(addrs, default='', env_text='', scopes=None, dhcp=None):
    if env_text:
        open(os.path.join(APP, '.env'), 'w').write(env_text)
    env = dict(os.environ, KJ6TTN_STATIONLINK_TEST='1', KJ6TTN_SYS_NET=SYS, KJ6TTN_DATA=DATA, KJ6TTN_APP=APP,
               KJ6TTN_MACHINE_ID=os.path.join(W, 'machine-id'), KJ6TTN_STATIONLINK_LOG=LOG,
               KJ6TTN_STATIONLINK_ADDRS=json.dumps(addrs), KJ6TTN_STATIONLINK_DEFAULT=default,
               KJ6TTN_STATIONLINK_SCOPES=json.dumps(scopes or {}), KJ6TTN_STATIONLINK_DHCP=json.dumps(dhcp or {}))
    if os.path.exists(LOG):
        os.remove(LOG)
    r = subprocess.run([sys.executable, HELPER], env=env, capture_output=True, text=True)
    return r, (open(LOG).read() if os.path.exists(LOG) else ''), (json.load(open(STATUS)) if os.path.exists(STATUS) else {})


loader = importlib.machinery.SourceFileLoader('sl', HELPER)
spec = importlib.util.spec_from_loader('sl', loader)
sl = importlib.util.module_from_spec(spec)
loader.exec_module(sl)

print('--- the address ---')
a = sl.link_address('0123456789abcdef0123456789abcdef')
check('169.254.a.b, a and b in 1..254', a.startswith('169.254.') and all(1 <= int(x) <= 254 for x in a.split('.')[2:]), a)
check('the same every time for this computer', a == sl.link_address('0123456789abcdef0123456789abcdef\n'))
seen = {sl.link_address('%032x' % i) for i in range(200)}
check('200 different computers: nearly all different', len(seen) >= 195, len(seen))

print('\n--- a home server (the QTH): one port, the home network ---')
reset(); port('enp3s0'); port('docker0', wired=False); port('veth12', wired=False); port('wlp2s0', wifi=True)
r, log, st = run({'enp3s0': ['192.168.208.83/23'], 'docker0': ['172.17.0.1/16']}, default='enp3s0')
check('ran cleanly', r.returncode == 0, r.stderr)
check('the link goes on the home port (scope global: 24 Dec 2026)', 'ip addr add %s/16 dev enp3s0 scope global noprefixroute' % a in log, log)
check('with its own route to 169.254, from the link address', 'ip route replace 169.254.0.0/16 dev enp3s0 scope link src %s' % a in log, log)
check('status for the cards', st.get('address') == a and st.get('interface') == 'enp3s0' and st.get('cable') is True, st)
r, log, st = run({'enp3s0': ['192.168.208.83/23', a + '/16']}, default='enp3s0')
check('already there (global): only the route is put back', log.strip() == 'ip route replace 169.254.0.0/16 dev enp3s0 scope link src %s metric 2000' % a, log)
r, log, st = run({'enp3s0': ['192.168.208.83/23', a + '/16']}, default='enp3s0', scopes={'enp3s0 %s/16' % a: 'link'})
lines = log.strip().split('\n')
check('an old scope-link address: taken off, put back global, route again (in that order)',
      lines == ['ip addr del %s/16 dev enp3s0' % a, 'ip addr add %s/16 dev enp3s0 scope global noprefixroute' % a,
                'ip route replace 169.254.0.0/16 dev enp3s0 scope link src %s metric 2000' % a], lines)
check('status says so', 'scope global' in st.get('changed', ''), st)

print('\n--- a two-port kit (the go box): LAN 1 internet, LAN 2 the kit with VLANs ---')
reset(); port('enp1s0'); port('enp2s0'); port('enp2s0.10', wired=False, lower='enp2s0'); port('kit-server', wired=False)
kit_env = 'KIT_NETWORK=yes\nKIT_INFO_NET=192.168.210.0/23\nKIT_CALL_NET=192.168.212.0/22\nKIT_OPS_ADDR=192.168.216.1/24\nKIT_DEVICES_ADDR=192.168.223.1/24\nKIT_SERVER_ADDR=192.168.208.83\n'
r, log, st = run({'enp1s0': ['192.168.209.27/23'], 'enp2s0': ['192.168.216.1/24'], 'enp2s0.10': ['192.168.210.1/23'],
                  'kit-server': ['192.168.208.83/32']}, default='enp1s0', env_text=kit_env)
check('the link goes on LAN 1 (internet), never the kit side', 'dev enp1s0' in log and 'enp2s0' not in log, log)
reset(); port('enp1s0', carrier='0'); port('enp2s0'); port('enp2s0.10', wired=False, lower='enp2s0')
r, log, st = run({'enp2s0': ['192.168.216.1/24']}, default='', env_text=kit_env)
check('in the field, no internet, no cable yet in LAN 1: still LAN 1', 'dev enp1s0' in log, log)
check('status says no cable yet', st.get('cable') is False, st)

print('\n--- the cable moves ---')
reset(); port('enp1s0', carrier='0'); port('enp4s0')
r, log, st = run({'enp1s0': [a + '/16'], 'enp4s0': []}, default='')
check('moved to the port with a cable in', 'ip addr del %s/16 dev enp1s0' % a in log and 'ip addr add %s/16 dev enp4s0' % a in log, log)
check('status says it moved', st.get('changed', '').startswith('moved from enp1s0'), st)

print('\n--- a one-port Raspberry Pi kit (its only port carries the kit) ---')
reset(); port('eth0'); port('eth0.10', wired=False, lower='eth0'); port('wlan0', wifi=True)
r, log, st = run({'eth0': ['192.168.216.1/24'], 'eth0.10': ['192.168.210.1/23']}, env_text=kit_env)
check('uses its only wired port', 'dev eth0 ' in log, log)
check('never the Wi-Fi', 'wlan0' not in log, log)

print('\n--- nothing wired at all ---')
reset(); port('wlan0', wifi=True)
r, log, st = run({'wlan0': ['192.168.1.5/24']})
check('adds nothing, says so', log == '' and st.get('interface') == '', (log, st))

print('\n--- 24 Dec 2026: a kit\'s two ports, as setup recorded them (KIT_LAN1, KIT_LAN2) ---')
pins = kit_env + 'KIT_LAN1=enp1s0\nKIT_LAN2=enp2s0\n'
reset(); port('enp1s0'); port('enp2s0'); port('enp2s0.10', wired=False, lower='enp2s0')
r, log, st = run({'enp1s0': ['192.168.1.201/24'], 'enp2s0': ['192.168.223.1/24']}, default='enp1s0', env_text=pins)
check('home router on LAN 1, both ports there: no problem', st['ports']['LAN 1']['there'] and st['ports']['LAN 2']['there']
      and 'clash' not in st and not st['kit_port_router']['servers'], st)
reset(); port('enp1s0'); port('enp2s0.10', wired=False, lower='enp2s0')
r, log, st = run({'enp1s0': []}, env_text=pins)
check('LAN 2 has dropped off the computer: said so', st['ports']['LAN 2']['there'] is False, st)
reset(); port('enp1s0'); port('enp2s0'); port('enp2s0.10', wired=False, lower='enp2s0')
r, log, st = run({'enp1s0': ['192.168.223.57/24'], 'enp2s0': ['192.168.223.1/24']}, env_text=pins)
check('LAN 1 got one of the kit\'s own numbers (another kit, or the QTH): clash', st.get('clash', {}).get('address') == '192.168.223.57/24', st)
check('... and the link still goes on LAN 1, never the kit side', 'dev enp1s0' in log and 'dev enp2s0' not in log, log)
r, log, st = run({'enp1s0': ['192.168.209.40/24'], 'enp2s0': ['192.168.223.1/24']}, env_text=pins)
check('LAN 1 on the QTH\'s Switch network (192.168.209.x): allowed, no clash', 'clash' not in st, st)
r, log, st = run({'enp1s0': ['10.0.0.5/8'], 'enp2s0': ['192.168.223.1/24']}, env_text=pins)
check('any other internet (10.x, an EOC): no clash', 'clash' not in st, st)
r, log, st = run({'enp1s0': [], 'enp2s0': ['192.168.223.1/24']}, env_text=pins, dhcp={'enp2s0': ['192.168.223.1', '192.168.1.1']})
check('a router answering on the kit port (internet cable in the wrong port): found, ours left out',
      st['kit_port_router']['servers'] == ['192.168.1.1'], st)
check('LAN 1 with a cable but no address, nothing answers there: said so', st['lan1_router']['servers'] == [], st)
r, log, st = run({'enp1s0': [], 'enp2s0': ['192.168.223.1/24']}, env_text=pins, dhcp={'enp1s0': ['192.168.1.1']})
check('... a router answers on LAN 1 but LAN 1 got no address: said so', st['lan1_router']['servers'] == ['192.168.1.1'], st)
reset(); port('enp1s0'); port('enp2s0'); port('enp2s0.10', wired=False, lower='enp2s0')
os.makedirs(os.path.dirname(STATUS), exist_ok=True)
open(STATUS, 'w').write(json.dumps({'kit_port_router': 'nonsense', 'lan1_router': {'t': 'x', 'servers': 5}}))
r, log, st = run({'enp1s0': [], 'enp2s0': ['192.168.223.1/24']}, env_text=pins)
check('a damaged status file (the folder is shared with the containers): ignored, status written again',
      r.returncode == 0 and isinstance(st.get('kit_port_router'), dict), (r.stderr[-300:], st))
os.remove(STATUS)
os.symlink(os.path.join(W, 'elsewhere'), STATUS + '.new')
r, log, st = run({'enp1s0': [], 'enp2s0': ['192.168.223.1/24']}, env_text=pins)
check('a link put where the status is written: never written through', not os.path.exists(os.path.join(W, 'elsewhere'))
      and st.get('address'), r.stderr[-300:])
reset(); port('eth0'); port('eth0.10', wired=False, lower='eth0')
r, log, st = run({'eth0': ['192.168.223.1/24']}, env_text=kit_env + 'KIT_LAN1=none\nKIT_LAN2=eth0\n')
check('one-port Pi kit: no LAN 1 checks, link on its only port', 'LAN 1' not in st.get('ports', {}) and 'dev eth0 ' in log, (st, log))

shutil.rmtree(W, ignore_errors=True)
print('\n%s' % ('ALL PASSED' if not fails else '%d FAILURE(S):\n  - ' % len(fails) + '\n  - '.join(fails)))
sys.exit(1 if fails else 0)
