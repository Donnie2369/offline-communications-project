"""Network admin pages card (General/System tab), one list per server (30 Oct 2026; built 31 Oct).

Until 31 Oct the card was a fixed list of the QTH's devices, so every server (the gobox, the Pi) showed the QTH's
UniFi, AREDN radios and phones.  Now each server keeps its own list in <manager>/network-devices/devices.json,
which an admin edits on the card (rows: device, address, reach it from).  Each save keeps the list before it in
network-devices/versions/.  A new server starts with an empty list; the QTH's package fills the QTH's list once
from the old card (QTH_LIST below, `python3 network_admin.py --seed-qth <submissions folder>`).
Pat's row is not in the list: it is shown by itself when Pat sends this server's messages.
"""

import json
import os
import re
import secrets
import sys
from datetime import datetime, timezone

from flask import Blueprint, current_app, flash, redirect, request, session, url_for

netadmin_bp = Blueprint('netadmin', __name__)

ROWS_MAX = 40
FIELDS = (('name', 'Device', 100), ('address', 'Address', 200), ('reach', 'Reach it from', 60))
_ADDRESS_OK = re.compile(r'^(https?://)?[A-Za-z0-9.\-\[\]:]+(:\d+)?(/[^\s"<>]*)?$')

QTH_LIST = [
    {'name': 'UniFi gateway, local login (works with no internet)', 'address': 'https://192.168.223.1', 'reach': 'UniFi side'},
    {'name': 'UniFi, cloud login (two-factor)', 'address': 'https://unifi.ui.com', 'reach': 'Internet'},
    {'name': 'Switch #2 (UniFi side, access points, shelter and agency ports)', 'address': 'https://192.168.209.108', 'reach': 'UniFi side'},
    {'name': 'AREDN node (KJ6TTN-QTH-NODE)', 'address': 'http://kj6ttn-qth-node.local.mesh', 'reach': 'AREDN side'},
    {'name': 'AREDN node by number', 'address': 'http://10.10.69.129', 'reach': 'AREDN side'},
    {'name': 'AREDN radio: South Mountain', 'address': 'http://kj6ttn-pointed-to-south-mountain-5g.local.mesh', 'reach': 'AREDN side'},
    {'name': 'AREDN radio: Mellow Lane', 'address': 'http://kj6ttn-pointedtomellowlane-5g.local.mesh', 'reach': 'AREDN side'},
    {'name': 'AREDN radio: Simi North', 'address': 'http://kj6ttn-pointed-to-simi-north-5g.local.mesh', 'reach': 'AREDN side'},
    {'name': 'Switch #1 (AREDN side: phones, PBX, radio power)', 'address': 'https://10.10.69.135', 'reach': 'AREDN side'},
    {'name': 'Phone system (PBX, UCM6304)', 'address': 'https://10.10.69.140:8089', 'reach': 'AREDN side'},
    {'name': 'Main phone (GXP2140)', 'address': 'http://10.10.69.136', 'reach': 'AREDN side'},
    {'name': 'Video phone (GXV3370)', 'address': 'http://10.10.69.141', 'reach': 'AREDN side'},
]
QTH_NOTE = ('UniFi side = KJ6TTN Ops Wi-Fi, the agency port (switch #2 port 2) or the trusted port (port 3). '
            'AREDN side = a laptop cabled to the AREDN node or its dumb switch. '
            'The shelter and Calls + Info Wi-Fi cannot reach any of these, on purpose.')


def _folder(subs: str = None) -> str:
    subs = subs or current_app.config.get('SUBMISSIONS_FOLDER', 'submissions')
    return os.path.join(subs, 'manager', 'network-devices')


def load(subs: str = None) -> dict:
    try:
        with open(os.path.join(_folder(subs), 'devices.json'), encoding='utf-8') as f:
            d = json.load(f)
        rows = [r for r in d.get('rows', []) if isinstance(r, dict)]
        return {'rows': rows, 'note': str(d.get('note', ''))}
    except (OSError, ValueError, AttributeError):
        return {'rows': [], 'note': ''}


def href(address: str) -> str:
    a = (address or '').strip()
    return a if a.startswith(('http://', 'https://')) else 'http://' + a


def save(data: dict, subs: str = None) -> None:
    folder = _folder(subs)
    os.makedirs(os.path.join(folder, 'versions'), exist_ok=True)
    path = os.path.join(folder, 'devices.json')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%SZ')
    if os.path.isfile(path):
        keep = os.path.join(folder, 'versions', stamp + '.json')
        n = 1
        while os.path.exists(keep):
            n += 1
            keep = os.path.join(folder, 'versions', '%s-%d.json' % (stamp, n))
        with open(path, encoding='utf-8') as src, open(keep, 'w', encoding='utf-8') as dst:
            dst.write(src.read())
    tmp = path + '.tmp-' + secrets.token_hex(4)
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


@netadmin_bp.app_template_global('network_devices')
def _devices_global():
    try:
        d = load()
    except Exception:
        current_app.logger.exception('could not read the network devices list')
        d = {'rows': [], 'note': ''}
    for r in d['rows']:
        r['href'] = href(r.get('address', ''))
    d['fields'] = FIELDS
    return d


@netadmin_bp.route('/manager/network-devices', methods=['POST'])
def save_route():
    back = redirect(url_for('manager', tab='system') + '#networkAdmin')
    if 'logged_in' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can change the network devices list.', 'error')
        return back
    cols = {k: request.form.getlist(k + '[]') for k, _l, _n in FIELDS}
    rows, bad = [], []
    for i in range(min(max(len(v) for v in cols.values()) if cols else 0, ROWS_MAX)):
        r = {k: re.sub(r'[<>{}"]', '', (cols[k][i] if i < len(cols[k]) else '').strip())[:n] for k, _l, n in FIELDS}
        if not r['name'] and not r['address']:
            continue
        if r['address'] and not _ADDRESS_OK.match(r['address']):
            bad.append(r['name'] or r['address'])
            continue
        rows.append(r)
    if bad:
        flash('Not saved: these addresses don\'t look like a web address or a number like 192.168.1.1: %s.'
              % ', '.join(bad[:5]), 'error')
        return back
    note = re.sub(r'[<>{}]', '', request.form.get('note', ''))[:600].strip()
    try:
        save({'rows': rows, 'note': note})
    except OSError as e:
        flash('The list was not changed: %s.' % e, 'error')
        return back
    flash('Network devices list saved (%d device%s). The list before it is kept.' % (len(rows), '' if len(rows) == 1 else 's'),
          'success')
    return back


if __name__ == '__main__':
    # --seed-qth <submissions>: fill the QTH's list from the old card, only when the server has no list yet.
    if len(sys.argv) == 3 and sys.argv[1] == '--seed-qth':
        if os.path.isfile(os.path.join(_folder(sys.argv[2]), 'devices.json')):
            print('This server already has its own list; nothing changed.')
        else:
            save({'rows': QTH_LIST, 'note': QTH_NOTE}, sys.argv[2])
            print('The QTH list is in (%d devices).' % len(QTH_LIST))
    else:
        print('usage: python3 network_admin.py --seed-qth <submissions folder>')
        sys.exit(2)
