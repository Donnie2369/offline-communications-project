"""One-pass offline build (24 Dec 2026, after the Trailer): the Manager says what is wrong with a kit's ports in
plain words (System tab and the Network ports card, with Apply the kit network again), the Copy card brings the
install sticks when both stations run the same version, the share's hello says the version and the time, and a
station made from another one can ask for its own join code on the Hub card.

    python3 tests/test_offline_replication_20261224.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')
_os_csrf.environ['STATION_KIT'] = 'yes'
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import station_copy as sc  # noqa: E402
import system_status  # noqa: E402
import install_set  # noqa: E402

fails2 = []


def ok(label, cond, extra=''):
    print('  %s %s%s' % ('ok  ' if cond else 'FAIL', label, '' if cond else '  [%s]' % str(extra)[:300]))
    if not cond:
        fails2.append(label)


def login(role='admin'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


NOW = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
SL = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'stationlink')
os.makedirs(SL, exist_ok=True)
os.environ['STATIONLINK_STATUS'] = os.path.join(SL, 'status.json')


def link(**st):
    d = {'address': '169.254.55.112', 'interface': 'enp1s0', 'cable': True, 'at': NOW}
    d.update(st)
    json.dump(d, open(os.environ['STATIONLINK_STATUS'], 'w'))


print('--- the System tab, in plain words ---')
P1 = {'dev': 'enp1s0', 'there': True, 'cable': True, 'ipv4': ['192.168.1.201/24']}
P2 = {'dev': 'enp2s0', 'there': True, 'cable': True, 'ipv4': ['192.168.223.1/24']}
ok('all well: nothing to say', system_status.network_problems({'at': NOW, 'ports': {'LAN 1': P1, 'LAN 2': P2}}) == [])
pr = system_status.network_problems({'at': NOW, 'ports': {'LAN 1': P1, 'LAN 2': dict(P2, there=False)}})
ok('a port dropped off: red, with the power-off steps', pr and pr[0][0] == 'red' and 'unplug the power for 30 seconds' in pr[0][2], pr)
pr = system_status.network_problems({'at': NOW, 'ports': {'LAN 1': dict(P1, ipv4=['192.168.223.57/24']), 'LAN 2': P2},
                                     'clash': {'port': 'enp1s0', 'address': '192.168.223.57/24'}})
ok('LAN 1 on another kit or the QTH: red, says plug it into your internet', any('another kit' in t and 'home router' in t for _, _, t in pr), pr)
pr = system_status.network_problems({'at': NOW, 'ports': {'LAN 1': P1, 'LAN 2': P2}, 'kit_port_router': {'servers': ['192.168.1.1']}})
ok('internet cable in the kit port: red, says move it to LAN 1 (enp1s0)', pr and 'wrong port' in pr[0][2] and 'LAN 1 (enp1s0)' in pr[0][2], pr)
pr = system_status.network_problems({'at': NOW, 'ports': {'LAN 1': dict(P1, ipv4=[]), 'LAN 2': P2}, 'lan1_router': {'servers': []}})
ok('LAN 1 cable but nothing answers there: yellow, the kit still works', pr and pr[0][0] == 'yellow' and 'still works' in pr[0][2], pr)
pr = system_status.network_problems({'at': NOW, 'ports': {'LAN 1': dict(P1, ipv4=[]), 'LAN 2': P2}, 'lan1_router': {'servers': ['192.168.1.1']}})
ok('a router answers but LAN 1 has no address: yellow, press Apply the kit network again', pr and 'Apply the kit network again' in pr[0][2], pr)
ok('an old status (helper stopped): nothing shown from it',
   system_status.network_problems({'at': '2026-01-01T00:00:00Z', 'ports': {'LAN 2': dict(P2, there=False)}}) == [])

print('\n--- the Network ports card ---')
link(ports={'LAN 1': P1, 'LAN 2': dict(P2, there=False)})
login()
html = client.get('/manager?tab=system').get_data(as_text=True)
ok('the card is on the System tab of a kit', 'id="netportsCard"' in html)
ok('it shows the missing port', 'id="netportLAN2"' in html and 'missing' in html.split('id="netportLAN2"')[1][:300])
ok('the button is there for an admin', 'Apply the kit network again</button>' in html)
ok('the System tab\'s red list has it too', 'is missing: the computer' in html)
r = client.post('/manager/netports/apply', follow_redirects=False)
reqs = os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'upkeep', 'requests')
ok('without the upkeep helper: says so, asks nothing', not os.path.isdir(reqs) or not os.listdir(reqs))
os.makedirs(os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'upkeep'), exist_ok=True)
open(os.path.join(app.config['SUBMISSIONS_FOLDER'], 'manager', 'upkeep', 'helper.txt'), 'w').write('x')
client.post('/manager/netports/apply')
got = [json.load(open(os.path.join(reqs, n))) for n in os.listdir(reqs)]
ok('with it: one request for the helper ("kitnet")', [g['action'] for g in got] == ['kitnet'], got)
login('operator')
r = client.post('/manager/netports/apply', follow_redirects=True)
ok('an operator sees the card but can\'t press it', 'Only an admin' in r.get_data(as_text=True) and len(os.listdir(reqs)) == 1)
login()

print('\n--- the Copy card: install sticks when the versions match ---')


def items():
    return [{'id': 'recovery-kit:9-rebuild-this-server', 'to_copy': 27_700_000_000, 'size': 30_000_000_000, 'own': True},
            {'id': 'recovery-kit:boot-sticks', 'to_copy': 2_000_000_000, 'size': 2_000_000_000},
            {'id': 'recovery-kit:_files', 'to_copy': 379_279, 'size': 379_279, 'own': True},
            {'id': 'library:reference/wikipedia.zim', 'to_copy': 5, 'size': 5}]


it = items(); sc.mark_own(it, '2026.12.24-test', {'pc': True, 'pi': True}, '2026.12.24-test', {'pc': False, 'pi': False})
ok('same version, the other has a full set, this one has none: brought by "Everything not here yet"',
   not it[0].get('own') and not it[1].get('own') and it[0]['own_why'] == 'same', it)
ok('the Recovery Kit\'s own front page still stays out', it[2].get('own'))
ok('library books untouched', 'own_why' not in it[3])
it = items(); sc.mark_own(it, '2026.12.17-test', {'pc': True, 'pi': True}, '2026.12.24-test', {'pc': False, 'pi': False})
ok('another version: offered, not ticked by itself, with a note', it[0].get('own') and it[0]['own_why'] == 'version')
it = items(); sc.mark_own(it, '2026.12.24-test', {'pc': False, 'pi': False}, '2026.12.24-test', {})
ok('the other has no complete set: not ticked by itself', it[0].get('own') and it[0]['own_why'] == 'none')
it = items(); sc.mark_own(it, '2026.12.24-test', {'pc': True, 'pi': True}, '2026.12.24-test', {'pc': True, 'pi': True})
ok('this station has its own full set: left out, as before', it[0].get('own') and it[0]['own_why'] == 'own')
it = items(); sc.mark_own(it, '', {}, '2026.12.24-test', {})
ok('an older station (no version in its hello): the old rule', it[0].get('own') and 'own_why' not in it[0])

print('\n--- which install sets a station holds ---')
rk = tempfile.mkdtemp()
d = os.path.join(rk, '9-rebuild-this-server', 'Install_on_each_device', install_set.SUBDIRS['pc'])
os.makedirs(d)
open(os.path.join(d, 'SHA256SUMS'), 'w').write('x')
open(os.path.join(d, 'MADE-ON'), 'w').write('serial=in_0011223344556677\nversion=2026.12.24-test\n')
ok('a PC set for this version, no Pi set', install_set.sets(rk, '2026.12.24-test') == {'pc': True, 'pi': False})
ok('not for another version', install_set.sets(rk, '2026.12.17-test')['pc'] is False)

print('\n--- the share\'s hello ---')
src = open(os.path.join(HERE, '..', 'share_view.py')).read()
ok('says the version, the time and the install sets', "'version': version" in src and "'now':" in src and "'install_sets': sticks" in src)

print('\n%s' % ('ALL PASSED' if not fails2 else '%d FAILURE(S)' % len(fails2)))
sys.exit(1 if fails2 else 0)
