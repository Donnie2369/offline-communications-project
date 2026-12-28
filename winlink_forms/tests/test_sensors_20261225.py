"""Temperatures of each part, with its own limits (25 Dec 2026), against a pretend /sys.

    python3 tests/test_sensors_20261225.py        (from winlink_forms/)
"""
import filecmp
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import sensors  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('  ok   ' if cond else '  FAIL ') + name + ('' if cond else '  [%s]' % str(extra)[:300]))
    if not cond:
        fails.append(name)


T = tempfile.mkdtemp()


def chip(n, name, device, **files):
    top = os.path.join(T, 'hwmon', 'hwmon%d' % n)
    dev = os.path.join(T, 'devices', device)
    os.makedirs(top)
    os.makedirs(dev, exist_ok=True)
    os.symlink(dev, os.path.join(top, 'device'))
    for k, v in dict(files, name=name).items():
        open(os.path.join(top, k), 'w').write(str(v) + '\n')


chip(0, 'acpitz', 'x', temp1_input=27800)
chip(3, 'coretemp', 'coretemp.0', temp1_label='Package id 0', temp1_input=61000, temp1_max=105000, temp1_crit=105000,
     temp2_label='Core 0', temp2_input=66000)
chip(1, 'nvme', 'nvme0', temp1_label='Composite', temp1_input=48850, temp1_max=81850, temp1_crit=84850,
     temp2_label='Sensor 1', temp2_input=70000)
chip(2, 'nvme', 'nvme1', temp1_label='Composite', temp1_input=40000, temp1_max=65261850)
chip(4, 'drivetemp', '0:0:0:0', temp1_input=35000, temp1_crit=70000)
os.makedirs(os.path.join(T, 'devices', '0:0:0:0', 'block', 'sda'))
chip(5, 'nvme', 'nvme2', temp1_label='Composite', temp1_input=0)
r = sensors.read(os.path.join(T, 'hwmon'))
check('the processor package and each drive, by names that stay the same', sorted(r) == ['drive nvme0', 'drive nvme1', 'drive sda', 'processor'], r)
check('a drive with its own limits', r['drive nvme0'] == {'c': 48.9, 'warn': 81.8, 'limit': 84.8} or
      abs(r['drive nvme0']['warn'] - 81.85) < .01 and abs(r['drive nvme0']['limit'] - 84.85) < .01, r)
check('a nonsense limit is left out', r['drive nvme1']['warn'] is None and r['drive nvme1']['limit'] is None, r)
check('hot starts at its own warning', abs(sensors.warn_at(r['drive nvme0']) - 81.85) < .01)
check('no warning of its own: 10 below its limit', sensors.warn_at(r['drive sda']) == 60.0)
check('nothing at all: the usual 85', sensors.warn_at(r['drive nvme1']) == 85.0)
check('the highest is kept', sensors.peak({'processor': 80.0}, r)['processor'] == 80.0 and sensors.peak({}, r)['processor'] == 61.0)
check('no such folder: nothing, no error', sensors.read('/nowhere') == {})
check('the monitor has the same file', filecmp.cmp(sensors.__file__, os.path.join(HERE, '..', '..', 'netwatch', 'sensors.py'), shallow=False))
print('\nALL PASSED' if not fails else '\n%d FAILURE(S)' % len(fails))
sys.exit(1 if fails else 0)
