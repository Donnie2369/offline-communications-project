#!/usr/bin/env python3
"""Tests for timewatch.py with a pretend chronyc / systemctl / journalctl.   python3 test_timewatch.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   ' + str(detail)[:300]))
    if not ok:
        fails.append(name)


FAKE = r'''#!/usr/bin/env python3
import json, os, sys
d = os.environ['FAKE_DIR']
sc = json.load(open(os.path.join(d, 'scenario.json')))
args = sys.argv[1:]
name = os.path.basename(sys.argv[0])
log = open(os.path.join(d, 'calls.log'), 'a'); log.write(name + ' ' + ' '.join(args) + '\n'); log.close()
if name == 'systemctl':
    if args[0] == 'is-active':
        print('active' if sc.get('running', True) else 'inactive')
    sys.exit(0)
if name in ('date', 'hwclock'):
    sys.exit(0)
if name == 'journalctl':
    print(sc.get('journal', ''))
    sys.exit(0)
# chronyc
if args[0] == 'selectopts':
    sc.setdefault('held', {})[args[1]] = args[2] == '+noselect'
    json.dump(sc, open(os.path.join(d, 'scenario.json'), 'w'))
    print('200 OK'); sys.exit(0)
what = args[-1]
if what == 'tracking':
    print(sc['tracking'])
elif what == 'sources':
    print('\n'.join(sc['sources']))
elif what == 'authdata':
    print('\n'.join('%s,%s,1,30,128,10,0,0,%d,64' % (n, 'NTS' if v else '-', 8 if v else 0) for n, v in sc.get('nts', {}).items()))
elif what == 'selectdata':
    rows = []
    for line in sc['sources']:
        n = line.split(',')[2]
        h = sc.get('held', {}).get(n.split()[0] if n.startswith('GPS') else n, False) or sc.get('held', {}).get(n, False)
        rows.append('+,%s,N,%s,-,-,-,-,-,-,-,-,-,0,1.0,0.0,0.0,Normal' % (n, 'N' if h else '-'))
    print('\n'.join(rows))
'''

SYNCED = '7F000001,time.cloudflare.com,3,%d.0,-0.000100,0.0001,0.0002,-2.4,0,0.1,0.020,0.002,64.0,Normal'
UNSYNCED = '00000000,,0,0.0,-0.000000,0,0,-2.4,0,0.1,0.0,3.5,0.0,Not synchronised'
INET = ['^,*,time.cloudflare.com,3,6,377,10,-0.0005,-0.0005,0.02',
        '^,+,nts.netnod.se,1,6,377,12,0.0010,0.0010,0.05',
        '^,+,ptbtime1.ptb.de,1,6,377,9,-0.0020,-0.0020,0.05',
        '^,-,ntppool1.time.nl,1,6,377,8,0.0030,0.0030,0.06']
NTS = {'time.cloudflare.com': True, 'nts.netnod.se': True, 'ptbtime1.ptb.de': True, 'ntppool1.time.nl': True}


def setup():
    root = tempfile.mkdtemp()
    fake = os.path.join(root, 'fake')
    os.makedirs(fake)
    for n in ('chronyc', 'systemctl', 'journalctl', 'date', 'hwclock'):
        p = os.path.join(fake, n)
        with open(p, 'w') as f:
            f.write(FAKE)
        os.chmod(p, 0o755)
    return root, fake


def run(root, fake, sc):
    if sc is not None:
        with open(os.path.join(fake, 'scenario.json'), 'w') as f:
            json.dump(sc, f)
    env = dict(os.environ, FAKE_DIR=fake, TIMEWATCH_DATA=os.path.join(root, 'data'),
               TIMEWATCH_STATE=os.path.join(root, 'state'), TIMEWATCH_CHRONYC=os.path.join(fake, 'chronyc'),
               TIMEWATCH_SYSTEMCTL=os.path.join(fake, 'systemctl'),
               TIMEWATCH_JOURNAL=os.path.join(fake, 'journalctl'),
               TIMEWATCH_DATE=os.path.join(fake, 'date'), TIMEWATCH_HWCLOCK=os.path.join(fake, 'hwclock'),
               TIMEWATCH_REBOOT_FLAG=os.path.join(fake, 'reboot-required'))
    p = subprocess.run([sys.executable, os.path.join(HERE, 'timewatch.py')], env=env, capture_output=True, text=True)
    if p.returncode:
        print(p.stderr)
    mgr = json.load(open(os.path.join(root, 'data/forms/submissions/manager/time/status.json')))
    pub = json.load(open(os.path.join(root, 'data/info/time/status.json')))
    return mgr, pub


def codes(st):
    return [a['code'] for a in st['alarms']]


import time
NOW = int(time.time())

print('\n--- normal: internet, 4 NTS servers ---')
root, fake = setup()
mgr, pub = run(root, fake, {'tracking': SYNCED % NOW, 'sources': INET, 'nts': NTS})
check('synced, source internet, no alarms', mgr['synced'] and mgr['source_kind'] == 'internet' and mgr['level'] == '' and not mgr['alarms'], mgr)
check('4 authenticated, 4 agreeing', mgr['nts_count'] == 4 and mgr['agree_count'] == 3, (mgr['nts_count'], mgr['agree_count']))
check('server clock 0.1 ms fast, estimated error small', abs(mgr['fast_by'] - 0.0001) < 1e-9 and mgr['est_error'] < 0.02, mgr.get('est_error'))
check('public copy has no event log', 'events' not in pub and pub['source_kind'] == 'internet')
check('requests folder made (no chmod 777 any more, 2026-10-19)', os.path.isdir(os.path.join(root, 'data/forms/submissions/manager/time/requests')))
# Security check 2026-10-19: a linked status file or folder is never written through.
os.environ.update(TIMEWATCH_DATA=os.path.join(root, 'data'), TIMEWATCH_STATE=os.path.join(root, 'state'))
sys.path.insert(0, HERE)
import importlib  # noqa: E402
tw = importlib.import_module('timewatch')
_victim = os.path.join(root, 'victim.txt')
open(_victim, 'w').write('keep me')
_tmp = os.path.join(root, 'data/forms/submissions/manager/time/status.json.tmp')
if os.path.exists(_tmp) or os.path.islink(_tmp):
    os.remove(_tmp)
os.symlink(_victim, _tmp)
tw.write_json(os.path.join(root, 'data/forms/submissions/manager/time/status.json'), {'x': 1})
check('a status.json.tmp link is not followed (the file it points to is untouched)', open(_victim).read() == 'keep me')
_ev = os.path.join(root, 'data/forms/submissions/manager/time/events.jsonl')
os.rename(_ev, _ev + '.real') if os.path.exists(_ev) else None
os.symlink(_victim, _ev)
try:
    with tw.safe_open(_ev, 'a') as f:
        f.write('x')
    _ok = False
except OSError:
    _ok = True
check('events.jsonl as a link is refused', _ok and open(_victim).read() == 'keep me')
os.remove(_ev)
_linked = os.path.join(root, 'data/info/time-linked')
os.symlink(root, _linked)
try:
    tw.write_json(os.path.join(_linked, 'status.json'), {'x': 1})
    _ok = False
except OSError:
    _ok = True
check('a linked folder is refused', _ok)

print('\n--- holdover ---')
mgr, pub = run(root, fake, {'tracking': UNSYNCED, 'sources': [s.replace('^,*', '^,?').replace('^,+', '^,?').replace('^,-', '^,?').replace(',377,', ',0,') for s in INET], 'nts': NTS})
check('not synced, own clock', not mgr['synced'] and mgr['source_kind'] == 'own', mgr['source_kind'])
check('holdover alarm, red because estimated error > 2 s', codes(mgr) == ['holdover'] and mgr['level'] == 'red', mgr['alarms'])
check('holdover since is set', bool(mgr['holdover_since']))
check('event logged once', sum(1 for e in mgr['events'] if 'own clock' in e['text']) == 1, mgr['events'])
mgr, pub = run(root, fake, None)
check('a second minute does not log it again', sum(1 for e in mgr['events'] if 'own clock' in e['text']) == 1)
mgr, pub = run(root, fake, {'tracking': SYNCED % NOW, 'sources': INET, 'nts': NTS})
check('source back: holdover ends, logged', mgr['holdover_since'] is None and any('holdover ended' in e['text'] for e in mgr['events']))

print('\n--- few authenticated / a disagreeing server ---')
mgr, _ = run(root, fake, {'tracking': SYNCED % NOW, 'sources': INET[:2] + ['^,x,ptbtime1.ptb.de,1,6,377,9,0.9,0.9,0.05'],
                          'nts': {'time.cloudflare.com': True}})
check('few_nts and falseticker (yellow)', set(codes(mgr)) == {'few_nts', 'falseticker'} and mgr['level'] == 'yellow', mgr['alarms'])

print('\n--- GPS agrees ---')
GPS_OK = '#,+,GPS,0,3,377,1,0.0004,0.0004,0.1'
mgr, _ = run(root, fake, {'tracking': SYNCED % NOW, 'sources': INET + [GPS_OK], 'nts': NTS})
check('GPS present and used, agrees within 0.5 s', mgr['gps']['present'] and mgr['gps']['used'] and abs(mgr['gps']['vs_internet']) < 0.01 and mgr['level'] == '', mgr['gps'])

print('\n--- GPS spoofed: 1.2 s off -> switched off automatically ---')
mgr, _ = run(root, fake, {'tracking': SYNCED % NOW, 'sources': INET + ['#,x,GPS,0,3,377,1,1.2,1.2,0.1'], 'nts': NTS})
calls = open(os.path.join(fake, 'calls.log')).read()
check('selectopts GPS +noselect was sent', 'chronyc selectopts GPS +noselect' in calls, calls[-300:])
check('red gps_held alarm, event logged', 'gps_held' in codes(mgr) and mgr['level'] == 'red' and any('switched off automatically' in e['text'] for e in mgr['events']), mgr['alarms'])
mgr, _ = run(root, fake, None)
check('stays held next minute without sending it again', 'gps_held' in codes(mgr) and open(os.path.join(fake, 'calls.log')).read().count('+noselect') == 1)

print('\n--- "Use GPS again" from the Manager ---')
req = os.path.join(root, 'data/forms/submissions/manager/time/requests')
json.dump({'action': 'gps_on', 'by': 'admin'}, open(os.path.join(req, '1.json'), 'w'))
sc = json.load(open(os.path.join(fake, 'scenario.json')))
sc['sources'] = INET + [GPS_OK]
mgr, _ = run(root, fake, sc)
check('selectopts GPS -noselect sent, alarm cleared', 'chronyc selectopts GPS -noselect' in open(os.path.join(fake, 'calls.log')).read() and 'gps_held' not in codes(mgr), mgr['alarms'])
check('request file removed', os.listdir(req) == [])

print('\n--- refused jump (maxchange) and "Accept the new time" ---')
sc = json.load(open(os.path.join(fake, 'scenario.json')))
sc['journal'] = '2026-10-18T14:00:00-0700 kj6ttn-auxcomm chronyd[1]: Adjustment of 7.341 seconds exceeds the allowed maximum of 5.000 seconds (offset) ignored'
mgr, _ = run(root, fake, sc)
check('red refused_jump alarm with the size', 'refused_jump' in codes(mgr) and '+7.3' in mgr['alarms'][0]['text'] and mgr['level'] == 'red', mgr['alarms'])
mgr, _ = run(root, fake, None)
check('same log line not counted twice', sum(1 for e in mgr['events'] if 'wanted to move' in e['text']) == 1)
json.dump({'action': 'accept', 'by': 'admin'}, open(os.path.join(req, '2.json'), 'w'))
sc = json.load(open(os.path.join(fake, 'scenario.json'))); sc['journal'] = ''
mgr, _ = run(root, fake, sc)
check('accept restarts chrony and clears the alarm', 'systemctl restart chrony' in open(os.path.join(fake, 'calls.log')).read() and 'refused_jump' not in codes(mgr), mgr['alarms'])
check('accept logged', any('Accepted the new time' in e['text'] for e in mgr['events']))

print('\n--- set the clock from a device (30 Oct 2026) ---')
open(os.path.join(fake, 'calls.log'), 'w').close()
json.dump({'action': 'set', 'by': 'admin', 'offset': 8035200.0, 'made_epoch': time.time()}, open(os.path.join(req, '4.json'), 'w'))
mgr, _ = run(root, fake, None)
calls = open(os.path.join(fake, 'calls.log')).read()
check('set: the clock is set by the difference, and saved to the clock chip',
      'date -u -s @' in calls and 'hwclock --systohc' in calls, calls)
_target = float(calls.split('date -u -s @')[1].split()[0])
check('set: the new time is now + the difference (93 days)', abs(_target - (time.time() + 8035200)) < 30, _target)
check('set: logged with who and how far', any('Clock set by admin' in e['text'] and '+8035200' in e['text'] for e in mgr['events']))
json.dump({'action': 'set', 'by': 'admin', 'offset': -120.0, 'made_epoch': time.time(), 'how': 'hand'}, open(os.path.join(req, '4b.json'), 'w'))
mgr, _ = run(root, fake, None)
check('set by hand: logged as typed by hand', any('typed by hand' in e['text'] and '-120' in e['text'] for e in mgr['events']))
open(os.path.join(fake, 'calls.log'), 'w').close()
json.dump({'action': 'set', 'by': 'admin', 'offset': 60.0, 'made_epoch': time.time() - 3600}, open(os.path.join(req, '5.json'), 'w'))
json.dump({'action': 'set', 'by': 'admin', 'offset': 1e12, 'made_epoch': time.time()}, open(os.path.join(req, '6.json'), 'w'))
json.dump({'action': 'set', 'by': 'admin', 'offset': 'soon'}, open(os.path.join(req, '7.json'), 'w'))
mgr, _ = run(root, fake, None)
check('set: an old request, a huge jump and nonsense are all refused', 'date ' not in open(os.path.join(fake, 'calls.log')).read()
      and os.listdir(req) == [])

print('\n--- unknown request ignored; chrony down ---')
json.dump({'action': 'rm -rf /', 'by': 'x'}, open(os.path.join(req, '3.json'), 'w'))
mgr, _ = run(root, fake, {'running': False, 'tracking': '', 'sources': [], 'nts': {}})
check('unknown action ignored and removed', os.listdir(req) == [] and 'rm -rf' not in open(os.path.join(fake, 'calls.log')).read())
check('chrony down is red', codes(mgr)[0] == 'chrony_down' and mgr['level'] == 'red', mgr['alarms'])

print('\n--- Ubuntu updates waiting for a restart (8 Nov 2026) ---')
check('no flag: no restart needed', mgr.get('restart_needed') == {'needed': False}, mgr.get('restart_needed'))
open(os.path.join(fake, 'reboot-required'), 'w').write('*** System restart required ***\n')
open(os.path.join(fake, 'reboot-required.pkgs'), 'w').write('linux-image-7.0.0-43-generic\nsystemd\nsystemd\n')
mgr, pub = run(root, fake, None)
rn = mgr.get('restart_needed') or {}
check('flag: restart needed, with the packages (once each)', rn.get('needed') is True and rn.get('packages') == ['linux-image-7.0.0-43-generic', 'systemd']
      and rn.get('since', '').endswith('Z'), rn)
check('the public time page does not show it', 'restart_needed' not in pub)

shutil.rmtree(root)
print()
if fails:
    print('FAILED: %d' % len(fails)); [print('  - ' + f) for f in fails]; sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if _.lstrip().startswith("check('")))
