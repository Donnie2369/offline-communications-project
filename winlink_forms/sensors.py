"""Temperatures of the computer's parts, each with its own limits (25 Dec 2026).  Reads only /sys; changes nothing.

    read()  ->  {'processor': {'c': 61.0, 'warn': None, 'limit': 105.0}, 'drive nvme0': {'c': 48.9, 'warn': 82.0, 'limit': 85.0}}

The processor and the drives (NVMe, and SATA when the kernel offers it).  Names stay the same between restarts and between
two computers of one model, so two stations can be compared line by line.  warn and limit are what the part itself says;
None when it says nothing sensible.  The system monitor is its own container with its own copy: netwatch/sensors.py is this same
file (a test compares them).
"""
import os
import re

HWMON = '/sys/class/hwmon'


def _num(path):
    try:
        with open(path, encoding='ascii', errors='replace') as fh:
            return int(fh.read().strip()) / 1000.0
    except (OSError, ValueError):
        return None


def _text(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            return fh.read().strip()
    except OSError:
        return ''


def _limit(v):
    return v if v is not None and 40 < v < 130 else None      # some drives answer 65261 C for "no limit"


def _drive(top):
    dev = os.path.realpath(os.path.join(top, 'device'))
    base = os.path.basename(dev)
    if re.match(r'nvme\d+$', base):
        return base
    try:
        return sorted(os.listdir(os.path.join(dev, 'block')))[0]
    except (OSError, IndexError):
        return base or os.path.basename(top)


def read(root=HWMON):
    out = {}
    try:
        tops = sorted(os.listdir(root))
    except OSError:
        return out
    for n in tops:
        top = os.path.join(root, n)
        kind = _text(os.path.join(top, 'name'))
        if kind in ('coretemp', 'k10temp', 'zenpower', 'cpu_thermal'):
            want, name = ('Package id 0', 'Tctl', 'Tdie', ''), 'processor'
        elif kind in ('nvme', 'drivetemp'):
            want, name = ('Composite', ''), 'drive ' + _drive(top)
        else:
            continue
        best = None
        try:
            files = sorted(f for f in os.listdir(top) if re.match(r'temp\d+_input$', f))
        except OSError:
            continue
        for f in files:
            pre = os.path.join(top, f[:-len('_input')])
            label = _text(pre + '_label')
            c = _num(pre + '_input')
            if label not in want or c is None or not 0 < c < 150:
                continue
            row = {'c': round(c, 1), 'warn': _limit(_num(pre + '_max')), 'limit': _limit(_num(pre + '_crit'))}
            if best is None or want.index(label) < best[0]:
                best = (want.index(label), row)
        if best:
            out[name] = best[1]
    return out


def warn_at(row, default=85.0):
    """The temperature this part starts to be too hot at: its own warning, else 10 below its limit, else the default."""
    if row.get('warn') and not (row.get('limit') and row['warn'] >= row['limit']):
        return row['warn']
    if row.get('limit'):
        return row['limit'] - 10
    return default


def peak(into, now_):
    """Keep the highest temperature of each part in into ({part: C}); returns it."""
    for k, v in now_.items():
        if v['c'] > into.get(k, 0):
            into[k] = v['c']
    return into
