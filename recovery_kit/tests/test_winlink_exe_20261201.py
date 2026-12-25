"""Winlink's own programs may come as .zip or .exe (1 Dec 2026).

    python3 recovery_kit/tests/test_winlink_exe_20261201.py

On 16 Nov 2026 Winlink put RMS Relay up as RMS_Relay_install_3-3-6-0.exe (it was a .zip), and the kit said "no
matching files".  The five Winlink items now take either, and the newest by version is kept.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
ok = fail = 0


def t(name, cond, detail=''):
    global ok, fail
    if cond:
        ok += 1
        print('  ok   ' + name)
    else:
        fail += 1
        print('  FAIL ' + name + ('   ' + str(detail) if detail else ''))


items = {i['id']: i for i in json.load(open(os.path.join(KIT, 'manifest.json')))['items']}
# The Sysop Programs folder as it was on 30 Nov 2026, plus an older .zip (a folder can hold both) and an
# example Winlink Express .exe (that one is in User Programs and was still a .zip on 30 Nov).
listing = ['ADIF_Analyzer_install_1-2-0-0.zip', 'RMS_Link_Test_install_2-0-27-0.zip', 'RMS_Packet_install_2-2-4-0.zip',
           'RMS_Relay_install_3-3-6-0.exe', 'RMS_Relay_install_3-3-5-0.zip', 'RMS_Simple_Terminal_install_1-3-2-0.zip',
           'RMS_Trimode_install_1-4-4-0.zip', 'Winlink_Express_install_1-7-30-0.exe']
want = {'rms-relay': ('RMS_Relay_install_3-3-6-0.exe', '3-3-6-0'), 'rms-packet': ('RMS_Packet_install_2-2-4-0.zip', '2-2-4-0'),
        'rms-trimode': ('RMS_Trimode_install_1-4-4-0.zip', '1-4-4-0'),
        'rms-link-test': ('RMS_Link_Test_install_2-0-27-0.zip', '2-0-27-0'),
        'winlink-express': ('Winlink_Express_install_1-7-30-0.exe', '1-7-30-0')}


def key(v):
    return tuple(int(x) for x in re.split(r'[-.]', v))


for iid, (name, ver) in want.items():
    spec = items[iid]
    hits = [f for f in listing if any(re.search(p, f) for p in spec['files'])]
    best = max(hits, key=lambda f: key(re.search(spec['newest_file'], f).group(1))) if hits else None
    t('%s: finds %s' % (iid, name), best == name, hits)
    t('%s: version %s' % (iid, ver), best and re.search(spec['newest_file'], best).group(1) == ver)
    t('%s: nothing else in the folder matches' % iid, all(f.startswith(name.split('_install_')[0] + '_install_') for f in hits), hits)
print('\n%d ok, %d failed' % (ok, fail))
sys.exit(1 if fail else 0)
