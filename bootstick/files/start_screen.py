#!/usr/bin/env python3
"""Boot stick start screen (11 Nov 2026).

The laptop started from the boot stick and runs from memory. Before the message form opens, this screen:

  1. says when the boot stick can come out (the system is in memory by then);
  2. looks on every USB stick for this laptop's own record (KJ6TTN-boot-stick/laptops/<laptop id>.json):
       found     -> "This laptop (SIMI4F) was at <site>, last message 00042. Same site, or new site?"
       not found -> asks the start questions;
  3. puts the answers in place and starts the message form and the USB stick helper;
  4. from then on keeps this laptop's record up to date on every stick this laptop has set up
     (Message Transfer USB and Server Message Backup USB), so a restart carries on where it left off.

The laptop id comes from the laptop's own serial number (read only; nothing is written to the laptop).
Runs as root on 127.0.0.1:5100 behind nginx (/start/). Standard library only.
"""

import hashlib
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

APP = '/app'                                   # the forms program (same layout as in its container)
SUB = os.path.join(APP, 'submissions')
MANAGER = os.path.join(SUB, 'manager')
FORMS_LIVE = os.path.join(APP, 'Standard_Forms')
RUN = '/run/kj6ttn'
USB_TOP = '/media/kj6ttn-usb'
ENV_FILE = '/etc/kj6ttn/forms.env'
FRONT_SRC = '/opt/kj6ttn/bootstick/kit-front.html'
FRONT_OUT = '/var/www/bootstick/kit-front.html'
REC_DIR = os.path.join('KJ6TTN-boot-stick', 'laptops')
HANDOFF_REQ = os.path.join(MANAGER, 'handoff', 'requests')   # the USB helper picks up stick requests here
FORMS_DIR_ON_STICK = 'KJ6TTN-forms'           # a forms zip can also come on any stick, in this folder
TAG = '.kj6ttn-handoff'                        # what the USB helper writes on a stick it has set up
VERSION = open('/opt/kj6ttn/bootstick/VERSION').read().strip() if os.path.exists('/opt/kj6ttn/bootstick/VERSION') else ''

ZONES = [('America/Los_Angeles', 'Pacific'), ('America/Phoenix', 'Arizona (no daylight saving)'),
         ('America/Denver', 'Mountain'), ('America/Chicago', 'Central'), ('America/New_York', 'Eastern'),
         ('America/Anchorage', 'Alaska'), ('Pacific/Honolulu', 'Hawaii'), ('America/Puerto_Rico', 'Puerto Rico'),
         ('UTC', 'UTC')]
FRONTS = [('both', 'Both: "Send a message now" and "Served agency forms"'),
          ('public', 'Messages to family only'),
          ('agency', 'Served agency forms only')]

state = {'ready': False, 'problem': '', 'forms': ''}
lock = threading.Lock()


# --------------------------------------------------------------------------- small helpers

def utc_now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def read_json(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data, mode=0o644) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, mode)
    os.replace(tmp, path)
    try:
        fd = os.open(os.path.dirname(path), os.O_RDONLY)
        os.fsync(fd)
        os.close(fd)
    except OSError:
        pass


def esc(text) -> str:
    return html.escape(str(text if text is not None else ''), quote=True)


def clean_short(text: str) -> str:
    return re.sub(r'[^A-Z0-9]', '', str(text or '').upper())[:6]


def clean_line(text: str, most: int = 60) -> str:
    return re.sub(r'[<>&"\\\x00-\x1f]', '', str(text or '')).strip()[:most]


# --------------------------------------------------------------------------- this laptop

def laptop() -> dict:
    """{'id', 'serial', 'model', 'maker'} read from the laptop's firmware (prepared at start by kj6ttn-prepare)."""
    info = read_json(os.path.join(RUN, 'laptop.json'), {}) or {}
    raw = '|'.join(str(info.get(k) or '') for k in ('maker', 'model', 'serial', 'uuid'))
    info['id'] = hashlib.sha256(raw.encode()).hexdigest()[:16]
    return info


def default_name(lap: dict) -> str:
    """A short laptop name from its serial number: the last 6 letters and digits (e.g. 4F2A9C)."""
    s = re.sub(r'[^A-Z0-9]', '', str(lap.get('serial') or '').upper())
    if len(s) < 4 or len(set(s)) < 3 or s.startswith(('DEFAULT', 'TOBEFILLED', 'SYSTEMSERIAL', 'NONE')):
        s = lap['id'].upper()
    return s[-6:]


# --------------------------------------------------------------------------- sticks

def sticks() -> list:
    """Every open USB stick: [{'uuid', 'mount', 'tag'}]."""
    out = []
    try:
        names = sorted(os.listdir(USB_TOP))
    except OSError:
        return out
    for uuid in names:
        mount = os.path.join(USB_TOP, uuid)
        if uuid.startswith('.') or not os.path.isdir(mount) or not os.path.ismount(mount):
            continue
        out.append({'uuid': uuid, 'mount': mount, 'tag': read_json(os.path.join(mount, TAG), None),
                    'boot': is_boot_stick(mount)})
    return out


def is_boot_stick(mount: str) -> bool:
    """19 Nov 2026: a KJ6TTN boot stick (this one or another), opened like any stick once the laptop runs from memory."""
    return (os.path.isfile(os.path.join(mount, 'casper', 'filesystem.squashfs'))
            or os.path.isfile(os.path.join(mount, 'KJ6TTN-boot-stick', 'stick-record.json')))


def find_record(lap_id: str):
    """This laptop's newest record on any stick, or None."""
    best = None
    for s in sticks():
        rec = read_json(os.path.join(s['mount'], REC_DIR, lap_id + '.json'), None)
        if not isinstance(rec, dict) or rec.get('laptop_id') != lap_id:
            continue
        rec['_from'] = s['uuid']
        if best is None or (int(rec.get('next_number') or 0), str(rec.get('saved_at') or '')) > \
                (int(best.get('next_number') or 0), str(best.get('saved_at') or '')):
            best = rec
    return best


# --------------------------------------------------------------------------- Winlink forms library

def install_forms() -> str:
    """Put the newest Winlink standard forms zip found (boot stick copy, or a KJ6TTN-forms folder on any stick)
    into the forms program's library. Returns a line for the screen."""
    found = []
    for folder in [os.path.join(RUN, 'forms')] + [os.path.join(s['mount'], FORMS_DIR_ON_STICK) for s in sticks()]:
        try:
            for n in os.listdir(folder):
                if n.lower().endswith('.zip'):
                    p = os.path.join(folder, n)
                    found.append((os.path.getmtime(p), p))
        except OSError:
            pass
    have = ''
    try:
        have = open(os.path.join(FORMS_LIVE, 'Standard_Forms_Version.dat'), encoding='utf-8',
                    errors='ignore').read().strip()
    except OSError:
        pass
    if not found:
        return have and ('Winlink forms %s are in place.' % have) or ''
    sys.path.insert(0, APP)
    import forms_versions
    best_ver, best_root, tmp_roots = '', '', []
    for _, path in sorted(found, reverse=True):
        tmp = '/run/kj6ttn/forms-try-%d' % len(tmp_roots)
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            forms_versions.safe_extract(path, tmp)
            root = forms_versions.library_root(tmp)
            problem = forms_versions.check_library(root)
            if problem:
                continue
            ver = forms_versions.read_version(root)
            tmp_roots.append(tmp)
            if not best_root or _ver(ver) > _ver(best_ver):
                best_ver, best_root = ver, root
        except Exception:
            continue
    if best_root and (not have or _ver(best_ver) > _ver(have)):
        os.makedirs(FORMS_LIVE, exist_ok=True)
        forms_versions.replace_all(FORMS_LIVE, best_root)
        subprocess.run(['chown', '-R', 'kj6ttn:kj6ttn', FORMS_LIVE], check=False)
        have = best_ver
    for t in tmp_roots:
        shutil.rmtree(t, ignore_errors=True)
    return have and ('Winlink forms %s are in place.' % have) or ''


def _ver(v):
    try:
        return [int(x) for x in str(v).split('.')]
    except ValueError:
        return []


# --------------------------------------------------------------------------- putting the answers in place

def unclaimed_backup(tag) -> bool:
    """A backup stick the start screen asked for before this laptop's id reached the USB helper: its tag says
    role keep, set by the start screen, with no server id (test log 14 Nov 2026: such a stick was then not
    offered as the backup and never got this laptop's record)."""
    return (isinstance(tag, dict) and tag.get('role') == 'keep' and tag.get('by') == 'start screen'
            and not tag.get('server_id'))


def claim_backup(stick: dict, lap_id: str) -> dict:
    """Write this laptop's id into an unclaimed backup stick's tag. Returns the tag as it now stands."""
    tag = stick['tag']
    if lap_id and unclaimed_backup(tag):
        tag = dict(tag, server_id=lap_id)
        try:
            write_json(os.path.join(stick['mount'], TAG), tag)
            stick['tag'] = tag
        except OSError as e:
            print('claim backup stick:', e, file=sys.stderr)
    return tag


def backup_candidates(lap: dict) -> list:
    """Sticks that can be this laptop's backup: blank (never set up) or already this laptop's backup.
    A stick set up by another laptop or server, or a Message Transfer stick, is not offered."""
    out = []
    for s in sticks():
        tag = s['tag'] if isinstance(s['tag'], dict) else None
        if tag and not ((tag.get('server_id') == lap.get('id') and tag.get('role') == 'keep') or unclaimed_backup(tag)):
            continue
        try:
            st = os.statvfs(s['mount'])
            b = st.f_blocks * st.f_frsize
            size = ('%.0f GB' % (b / 1e9)) if b >= 1e9 else ('%.0f MB' % (b / 1e6))
        except OSError:
            size = ''
        what = 'already this laptop\'s backup' if tag else 'not set up yet'
        if s.get('boot'):   # 19 Nov 2026: the boot stick can stay in as the backup (offered first)
            out.append({'uuid': s['uuid'], 'boot': True,
                        'text': 'The boot stick %s%s: it stays in (%s)' % (s['uuid'], ', ' + size if size else '', what)})
        else:
            out.append({'uuid': s['uuid'], 'text': 'USB stick %s%s (%s)' % (s['uuid'], ', ' + size if size else '', what)})
    out.sort(key=lambda c: not c.get('boot'))
    return out


def ask_backup(uuid: str) -> None:
    """Ask the USB helper (it starts with the forms program) to make this stick the backup ("keep") stick."""
    try:
        os.makedirs(HANDOFF_REQ, exist_ok=True)
        path = os.path.join(HANDOFF_REQ, 'start-backup-%d.json' % int(time.time()))
        write_json(path, {'action': 'approve', 'uuid': uuid, 'role': 'keep', 'by': 'start screen'})
        try:
            shutil.chown(path, 'kj6ttn', 'kj6ttn')
        except (LookupError, OSError):
            pass
    except OSError as e:
        print('backup stick request:', e, file=sys.stderr)


def apply(rec: dict) -> None:
    """Write the answers where the forms program and the USB helper read them, then start both."""
    os.makedirs(os.path.join(SUB, 'rri'), exist_ok=True)
    os.makedirs(MANAGER, exist_ok=True)
    os.makedirs(os.path.join(POWER, 'requests'), exist_ok=True)       # the Turn off button (power_requests)
    with open(os.path.join(POWER, 'helper.txt'), 'w') as f:
        f.write('boot stick start screen\n')
    # time zone (the laptop's clock is read as local time, the way Windows keeps it)
    tz = rec.get('tz') if rec.get('tz') in dict(ZONES) else 'America/Los_Angeles'
    subprocess.run(['ln', '-sf', '/usr/share/zoneinfo/' + tz, '/etc/localtime'], check=False)
    with open('/etc/timezone', 'w') as f:
        f.write(tz + '\n')
    # the forms program's settings
    front = rec.get('front') if rec.get('front') in dict(FRONTS) else 'both'
    secret = secrets.token_hex(32)
    lines = {
        'SECRET_KEY': secret, 'ADMIN_USERNAME': 'admin', 'ADMIN_PASSWORD_HASH': rec.get('admin_hash', ''),
        'SESSION_COOKIE_SECURE': '0', 'KIT_KIND': 'usb', 'BOOT_STICK': 'yes', 'PAT_SEND_ON_SAVE': '0',
        'AGENCY_FORMS': 'no' if front == 'public' else 'yes',
        'WELFARE_FORMS': 'no' if front == 'agency' else 'yes',
        'STANDARD_FORMS_PATH': FORMS_LIVE, 'APPLICATION_ROOT': '/forms', 'SCRIPT_NAME': '/forms',
        'BATCHING_TEST': 'yes' if os.path.exists(os.path.join(RUN, 'batching-test')) else 'no',
        'RRI_ORIGIN_PLACE': rec.get('location', ''), 'RRI_STATION_CALL': '', 'PAT_DEFAULT_TO': 'FORMSERVER',
        'FLASK_ENV': 'production', 'FLASK_APP': 'app.py', 'TZ': tz, 'UPDATES_TIMEZONE': tz,
        # 22 Nov 2026: the message pages' header showed "Shelter information", not the site typed here
        'SITE_TITLE': clean_line(rec.get('site') or '', 60),
        # 22 Nov 2026 (first Mac test): this laptop's name shows at the foot of every page, with the version
        'LAPTOP_NAME': rec.get('laptop_name', ''),
    }
    os.makedirs(os.path.dirname(ENV_FILE), exist_ok=True)
    with open(ENV_FILE + '.tmp', 'w') as f:
        for k, v in lines.items():
            f.write("%s='%s'\n" % (k, str(v).replace("'", '')))
    os.chmod(ENV_FILE + '.tmp', 0o600)
    os.replace(ENV_FILE + '.tmp', ENV_FILE)
    # Manager settings: this site's name and place (USB stick sending is fixed on this kit)
    path = os.path.join(MANAGER, 'settings.json')
    s = read_json(path, {}) or {}
    s.update({'site_name': rec.get('site', ''), 'origin_place': rec.get('location', ''),
              'site_title': rec.get('site', ''), 'time_display': 'local',
              'station_changed_by': 'start screen', 'station_changed_at': utc_now()})
    write_json(path, s)
    # this laptop's id and short name (stick names, file names, slip and ICS-309)
    write_json(os.path.join(MANAGER, 'usb-identity.json'),
               {'server_id': rec['laptop_id'], 'short': rec['laptop_name'], 'set_by': 'start screen'})
    # message numbers carry on from this laptop's last number
    seq = os.path.join(SUB, 'rri', 'seq.txt')
    try:
        now = int(open(seq).read().strip())
    except (OSError, ValueError):
        now = 0
    want = max(int(rec.get('next_number') or 1), now, 1)
    with open(seq, 'w') as f:
        f.write('%d\n' % want)
    # the front page
    title = clean_line(rec.get('site') or 'Shelter information', 60)
    page = open(FRONT_SRC, encoding='utf-8').read().replace('SITE_TITLE', title)
    ver = ''
    try:
        ver = open(os.path.join(os.path.dirname(FRONT_SRC), 'VERSION'), encoding='utf-8').read().strip()[:40]
    except OSError:
        pass
    ident = ' &middot; '.join(x for x in ('Laptop %s' % esc(rec.get('laptop_name', '')) if rec.get('laptop_name') else '',
                                           'Version %s' % esc(ver) if ver else '') if x)
    page = page.replace('<!-- IDENT -->', (ident + ' &middot; ') if ident else '')
    if front == 'public':
        page = re.sub(r'<!-- AGENCY -->.*?<!-- /AGENCY -->', '', page, flags=re.S)
    elif front == 'agency':
        page = re.sub(r'<!-- WELFARE -->.*?<!-- /WELFARE -->', '', page, flags=re.S)
    # 22 Nov 2026 (first Mac test): one kind of form only opens it straight away, as on a full station
    # (public: the send page; served agency: the forms list).  Both: the welcome and the menu.
    go = {'public': '/forms/send', 'agency': '/forms/'}.get(front, '')
    if go:
        page = re.sub(r'(?m)^<!-- GO:.*$', '<meta http-equiv="refresh" content="0; url=%s"><script>location.replace(%r)'
                      '</script>' % (go, go), page, count=1)
    os.makedirs(os.path.dirname(FRONT_OUT), exist_ok=True)
    with open(FRONT_OUT, 'w', encoding='utf-8') as f:
        f.write(page)
    # this laptop's name on the network-less system (shows on the Manager and the stick files)
    name = 'kj6ttn-' + rec['laptop_name'].lower()
    subprocess.run(['hostname', name], check=False)
    with open('/etc/hostname', 'w') as f:
        f.write(name + '\n')
    os.makedirs(HANDOFF_REQ, exist_ok=True)          # made before the hand-over below (the helper runs as kj6ttn)
    subprocess.run(['chown', '-R', 'kj6ttn:kj6ttn', SUB], check=False)
    with open(os.path.join(RUN, 'record.json'), 'w') as f:
        json.dump({k: v for k, v in rec.items() if not k.startswith('_')}, f)
    subprocess.run(['systemctl', 'start', 'kj6ttn-forms.service', 'kj6ttn-handoff.service'], check=False)
    state['ready'] = True


def current_record() -> dict:
    rec = read_json(os.path.join(RUN, 'record.json'), {}) or {}
    try:
        rec['next_number'] = int(open(os.path.join(SUB, 'rri', 'seq.txt')).read().strip())
    except (OSError, ValueError):
        pass
    return rec


POWER = os.path.join(MANAGER, 'power')


def power_requests() -> None:
    """12 Nov 2026: the Manager's Turn off button leaves a request file (power_view.py); this program runs as root,
    so it is the laptop's power helper.  Sticks are flushed first."""
    req = os.path.join(POWER, 'requests')
    try:
        names = sorted(n for n in os.listdir(req) if n.endswith('.json'))
    except OSError:
        return
    for n in names:
        ask = read_json(os.path.join(req, n), {}) or {}
        try:
            os.remove(os.path.join(req, n))
        except OSError:
            pass
        if ask.get('action') == 'shutdown':
            with open(os.path.join(POWER, 'log.jsonl'), 'a', encoding='utf-8') as f:
                f.write(json.dumps({'done': 'shutdown', 'by': ask.get('by', ''), 'at_server': utc_now()}) + '\n')
            subprocess.run(['sync'], check=False)
            subprocess.run(['systemctl', 'poweroff'], check=False)


def keeper() -> None:
    """Every few seconds: this laptop's record onto every stick this laptop has set up (tag with our id)."""
    last = {}
    while True:
        time.sleep(4)
        if not state['ready']:
            continue
        try:
            power_requests()
        except Exception as e:
            print('power helper:', e, file=sys.stderr)
        try:
            rec = current_record()
            if not rec.get('laptop_id'):
                continue
            body = {k: v for k, v in rec.items() if k != 'saved_at'}
            for s in sticks():
                tag = s['tag'] if isinstance(s['tag'], dict) else {}
                tag = claim_backup(s, rec['laptop_id']) or tag
                if tag.get('server_id') != rec['laptop_id']:
                    continue
                if last.get(s['uuid']) == body:
                    continue
                out = dict(body, saved_at=utc_now(), stick_label=tag.get('label', ''))
                write_json(os.path.join(s['mount'], REC_DIR, rec['laptop_id'] + '.json'), out)
                last[s['uuid']] = body
            for u in list(last):
                if not os.path.ismount(os.path.join(USB_TOP, u)):
                    last.pop(u, None)
        except Exception as e:  # a stick pulled mid-write: try again next time
            print('record keeper:', e, file=sys.stderr)


def hash_password(pw: str) -> str:
    salt = secrets.token_hex(8)
    n = 600000
    return 'pbkdf2:sha256:%d$%s$%s' % (n, salt, hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), n).hex())


# --------------------------------------------------------------------------- pages

STYLE = """
body{font-family:'DejaVu Sans',sans-serif;background:#f4f6fa;color:#111;margin:0}
.wrap{max-width:860px;margin:0 auto;padding:28px 28px 60px}
h1{font-size:30px;margin:6px 0 18px;color:#003080}
p,li,label{font-size:20px;line-height:1.45}
.box{background:#fff;border:1px solid #cfd6e4;border-radius:10px;padding:18px 22px;margin:16px 0}
.ok{border-left:8px solid #1a7f37}.warn{border-left:8px solid #c8000c}.info{border-left:8px solid #003080}
input[type=text],input[type=password],input[type=number],select{font-size:22px;padding:8px 10px;width:100%;
 box-sizing:border-box;border:2px solid #8a94a8;border-radius:6px;margin:4px 0 14px}
.btn{display:inline-block;font-size:22px;padding:14px 26px;border-radius:8px;border:0;background:#003080;color:#fff;
 margin:6px 12px 6px 0;cursor:pointer;text-decoration:none}
.btn.alt{background:#5a6478}.small{font-size:16px;color:#444}.big{font-size:26px;font-weight:bold}
.radio label{display:block;margin:6px 0}.radio input{transform:scale(1.5);margin-right:12px}
.step{font-size:17px;color:#003080;font-weight:bold;margin:0}.back{font-size:19px}
table.check{font-size:20px;border-collapse:collapse;margin:10px 0 20px}table.check td{padding:8px 14px;border-bottom:1px solid #ddd}
"""


def page(title: str, body: str, refresh: int = 0) -> bytes:
    meta = '<meta http-equiv="refresh" content="%d">' % refresh if refresh else ''
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">%s<title>%s</title><style>%s</style></head>'
            '<body><div class="wrap">%s<p class="small">Boot stick %s</p></div></body></html>'
            % (meta, esc(title), STYLE, body, esc(VERSION))).encode()


def boot_stick_line() -> str:
    if os.path.exists(os.path.join(RUN, 'bootstick-free')):
        # 19 Nov 2026: the boot stick stays in: it keeps this laptop's log and can be its backup stick
        return ('<div class="box ok"><p class="big">Leave the boot stick in.</p>'
                '<p>Everything is in the laptop\'s memory, so pulling it out does not stop the laptop. Left in, it '
                'keeps this laptop\'s log and can be its backup stick (next questions).</p></div>')
    if os.path.exists(os.path.join(RUN, 'bootstick-stays')):   # 12 Nov 2026: low-memory choice
        return ('<div class="box warn"><p class="big">Leave the boot stick in.</p><p>This laptop has little memory, '
                'so it runs from the stick. Pulling the stick out stops the laptop.</p></div>')
    return '<div class="box info"><p class="big">Getting ready: leave the boot stick in for now.</p></div>'


_MIXUP_LOGGED = set()


def mixup_line(lap: dict) -> str:
    """22 Nov 2026 (kiosk numbers): a boot stick that was last used in another laptop.  Never stops or slows
    anything (any boot stick works in any laptop): it says so once on the screen and writes one log line, so a
    mix-up of labelled sticks can be found later."""
    for s in sticks():
        if not s.get('boot'):
            continue
        folder = os.path.join(s['mount'], REC_DIR)
        try:
            recs = [read_json(os.path.join(folder, n), None) for n in sorted(os.listdir(folder)) if n.endswith('.json')]
        except OSError:
            continue
        recs = [r for r in recs if isinstance(r, dict) and r.get('laptop_id')]
        if not recs or any(r.get('laptop_id') == lap.get('id') for r in recs):
            continue
        last = max(recs, key=lambda r: str(r.get('saved_at') or ''))
        name = clean_line(str(last.get('laptop_name') or last.get('laptop_id')), 20)
        if s['uuid'] not in _MIXUP_LOGGED:
            _MIXUP_LOGGED.add(s['uuid'])
            print('boot stick %s was last used in laptop %s (%s); now in laptop %s' % (
                s['uuid'], name, last.get('site', ''), default_name(lap)), file=sys.stderr, flush=True)
        return ('<div class="box info"><p>This boot stick was last used in laptop <b>%s</b>%s. That\'s fine: it '
                'works in any laptop. If your sticks are labelled for one laptop, note the swap on the shift sheet.</p></div>'
                % (esc(name), (' at ' + esc(clean_line(str(last.get('site') or ''), 50))) if last.get('site') else ''))
    return ''


def forms_line() -> str:
    if state['forms']:
        return '<div class="box ok"><p>%s</p></div>' % esc(state['forms'])
    return ('<div class="box warn"><p><b>No Winlink forms found.</b> Messages can\'t be saved in Winlink format '
            'without them. Put the Winlink standard forms zip in the <b>forms</b> folder on the boot stick '
            '(or a <b>KJ6TTN-forms</b> folder on any stick), then restart the laptop.</p></div>')


def clock_text(tz: str) -> str:
    try:
        out = subprocess.run(['date', '+%A %-d %B %Y, %-I:%M %p'], env=dict(os.environ, TZ=tz),
                             capture_output=True, text=True, timeout=5).stdout.strip()
        return out
    except Exception:
        return ''


# One question per page, in the project's install style: "Step 2 of 7 - about 2 minutes left", a short line of help,
# "(Enter = ...)" when there is a ready answer, Back on every page, and a "Check your answers" page before Start.

ANSWERS = os.path.join(RUN, 'answers.json')


def answers() -> dict:
    return read_json(ANSWERS, {}) or {}


def save_answers(a: dict) -> None:
    write_json(ANSWERS, a, mode=0o600)


def steps(a: dict) -> list:
    """The pages, in order, for this run (the message number is asked only when no stick knows this laptop)."""
    out = ['site', 'location', 'front', 'name', 'tz', 'clock', 'password']
    if a.get('_ask_number'):
        out.append('number')
    return out + ['backup', 'check']


def nav(a: dict, step: str, back: str) -> str:
    order = steps(a)
    n = order.index(step) + 1 if step in order else 0
    total = len(order)
    return ('<p class="step">Step %d of %d &middot; %s</p>' % (n, total, esc(time_left(order[n - 1:])))
            if n else '') + ('<p><a class="back" href="%s">&larr; Back</a></p>' % esc(back) if back else '')


# Rough seconds each page takes; the header shows the time left for this page and the ones after it.
STEP_SECS = {'site': 10, 'location': 10, 'front': 5, 'name': 5, 'tz': 5, 'clock': 10,
             'password': 20, 'number': 10, 'backup': 20, 'check': 20}


def time_left(rest: list) -> str:
    secs = sum(STEP_SECS.get(s, 10) for s in rest)
    if secs < 60:
        return 'about %d seconds left' % (max(5, round(secs / 5) * 5))
    mins = max(1, round(secs / 60))
    return 'about %d minute%s left' % (mins, '' if mins == 1 else 's')


def prev_step(a: dict, step: str) -> str:
    order = steps(a)
    i = order.index(step) if step in order else 0
    if i == 0:
        return '/start/' if a.get('_from_welcome') else ''
    return '/start/q/' + order[i - 1]


def next_step(a: dict, step: str) -> str:
    order = steps(a)
    i = order.index(step)
    if a.get('_editing') and step != 'check':
        return '/start/q/check'
    return '/start/q/' + order[i + 1]


def question_page(lap: dict, step: str, note: str = '') -> bytes:
    a = answers()
    back = prev_step(a, step)
    warn = ('<div class="box warn"><p>%s</p></div>' % esc(note)) if note else ''
    hint = lambda v: (' <span class="small">(Enter = %s)</span>' % esc(v)) if v else ''
    if step == 'site':
        body = ('<h1>Site name</h1><p>The shelter or place this laptop is at. It goes at the top of the front page, '
                'on the hand-off slip and as the ICS-309 task name.</p>'
                '<form method="post" action="/start/a/site"><input type="text" name="v" maxlength="50" autofocus '
                'value="%s" placeholder="for example: Rancho Simi Park Shelter">%s<br>'
                '<button class="btn" type="submit">Next</button></form>' % (esc(a.get('site', '')), hint(a.get('site'))))
    elif step == 'location':
        body = ('<h1>Location</h1><p>City or area. It is the place of origin on every radiogram.</p>'
                '<form method="post" action="/start/a/location"><input type="text" name="v" maxlength="50" autofocus '
                'value="%s" placeholder="for example: Simi Valley CA">%s<br>'
                '<button class="btn" type="submit">Next</button></form>' % (esc(a.get('location', '')), hint(a.get('location'))))
    elif step == 'front':
        cur = a.get('front') or 'both'
        opts = ''.join('<label><input type="radio" name="v" value="%s"%s> %d. %s</label>'
                       % (esc(v), ' checked' if v == cur else '', i + 1, esc(t)) for i, (v, t) in enumerate(FRONTS))
        body = ('<h1>What should the front page offer?</h1><p>What people see when they walk up to this laptop.</p>'
                '<form method="post" action="/start/a/front"><div class="radio">%s</div>%s<br>'
                '<button class="btn" type="submit" autofocus>Next</button></form>' % (opts, hint(dict(FRONTS)[cur].split(':')[0])))
    elif step == 'name':
        v = a.get('laptop_name') or default_name(lap)
        body = ('<h1>Laptop name</h1><p>Up to 6 letters or numbers. It is on every message file and on the stick '
                'names (for example %s-1), so two laptops at one site never mix up their messages. Made from this '
                'laptop\'s serial number; change it if you like. Only letters and numbers are kept: a dash or space '
                'is left out (rsp-1 becomes RSP1).</p>'
                '<form method="post" action="/start/a/name"><input type="text" name="v" maxlength="8" autofocus '
                'value="%s">%s<br><button class="btn" type="submit">Next</button></form>' % (esc(v), esc(v), hint(v)))
    elif step == 'tz':
        cur = a.get('tz') or 'America/Los_Angeles'
        zones = ''.join('<option value="%s"%s>%s</option>' % (esc(z), ' selected' if z == cur else '', esc(n))
                        for z, n in ZONES)
        body = ('<h1>Time zone</h1><p>Times on screen are shown in this zone; message times are kept in UTC as '
                'usual.</p><form method="post" action="/start/a/tz"><select name="v">%s</select>%s<br>'
                '<button class="btn" type="submit" autofocus>Next</button></form>' % (zones, hint(dict(ZONES)[cur])))
    elif step == 'clock':
        tz = a.get('tz') or 'America/Los_Angeles'
        body = ('<h1>Check the time</h1><p>Message times and the ICS-309 depend on it. The laptop says it is now:</p>'
                '<p class="big">%s</p>'
                '<form method="post" action="/start/a/clock" style="display:inline"><input type="hidden" name="ok" '
                'value="1"><button class="btn" type="submit" autofocus>Yes, that\'s right</button></form>'
                '<form method="post" action="/start/a/clock" class="box"><p>If it\'s wrong, type the right date and '
                'time and press Fix. Only this session\'s clock changes; the laptop\'s own clock is left alone.</p>'
                '<label>Date (month/day/year)<input type="text" name="d" placeholder="for example 3/14/2026"></label>'
                '<label>Time (7:45 PM, or 24-hour: 19:45 or 1945)<input type="text" name="t" placeholder="for example 7:45 PM"></label>'
                '<button class="btn alt" type="submit">Fix</button></form>' % esc(clock_text(tz)))
    elif step == 'password':
        keep = bool(a.get('admin_hash'))
        body = ('<h1>Manager password</h1><p>Volunteers sign in to the Manager with user name <b>admin</b> and this '
                'password (new sticks, hand-off slips, Mark sent). 8 or more characters; write it down.%s</p>'
                '<form method="post" action="/start/a/password" onsubmit="var b=this.querySelector(\'button\');'
                'b.disabled=true;b.textContent=\'Saving... a few seconds on an older laptop\'">'
                '<label>Password<input type="password" name="pw" id="pw" autocomplete="new-password" autofocus></label>'
                '<label>Again<input type="password" name="pw2" id="pw2" autocomplete="new-password"></label>'
                '<label class="small"><input type="checkbox" onclick="for(const i of [pw,pw2])i.type=this.checked?'
                '\'text\':\'password\'"> Show what I typed</label><br>'
                '<button class="btn" type="submit">Next</button></form>'
                % (' Leave both blank to keep the password this laptop already has. (Enter = keep it)' if keep else ''))
    elif step == 'number':
        body = ('<h1>Last message number</h1><p>No stick here has a record of this laptop. If it has sent messages '
                'before, type the last message number on its hand-off slip, so numbers carry on and never repeat. '
                'If it never has, leave it blank. <span class="small">(Enter = start at 00001)</span></p>'
                '<form method="post" action="/start/a/number"><input type="number" name="v" min="0" max="99999" '
                'autofocus value="%s"><br><button class="btn" type="submit">Next</button></form>'
                % esc(a.get('last', '')))
    elif step == 'backup':
        found = backup_candidates(lap)
        chosen = a.get('backup_uuid', '')
        if found:
            opts = ''.join('<label><input type="radio" name="v" value="%s"%s> %s</label><br>'
                           % (esc(c['uuid']), ' checked' if c['uuid'] == chosen or (not chosen and i == 0) else '',
                              esc(c['text'])) for i, c in enumerate(found))
            pick = ('<form method="post" action="/start/a/backup">%s<br><button class="btn" type="submit" autofocus>'
                    'Use this stick as the backup</button></form>' % opts)
        else:
            pick = ('<div class="box info"><p>No spare stick found. Plug one in (any size; it does not need to be '
                    'empty), wait a few seconds, then press <b>Look again</b>.</p></div>'
                    '<p><a class="btn" href="/start/q/backup">Look again</a></p>')
        body = ('<h1>Backup stick (strongly recommended)</h1>'
                '<p>This laptop keeps messages in its memory. If the battery dies or the plug is pulled, any message '
                'not yet on a stick is lost. A <b>backup stick</b> stays plugged into this laptop and gets a copy of '
                'every message a few seconds after it is filed.</p>'
                # 22 Nov 2026 (19 Nov QTH run): choosing the boot stick itself is fine, but say what it means
                '<p class="small">If you choose the boot stick itself, it will also hold messages. A server can take '
                'them off it (Manager, USB sticks); a station asks before making it into a boot stick again.</p>%s'
                '<form method="post" action="/start/a/backup"><input type="hidden" name="v" value="skip">'
                '<button class="btn alt" type="submit">Skip for now (not recommended)</button></form>'
                '<p class="small">You can also set one up later: Manager, General, USB sticks and message copies.</p>'
                % pick)
    else:   # check
        rows = [('Site name', a.get('site'), 'site'), ('Location', a.get('location'), 'location'),
                ('Front page', dict(FRONTS).get(a.get('front') or 'both'), 'front'),
                ('Laptop name', a.get('laptop_name'), 'name'), ('Time zone', dict(ZONES).get(a.get('tz')), 'tz'),
                ('Manager password', 'set (hidden)' if a.get('admin_hash') else 'NOT SET', 'password')]
        if a.get('_ask_number'):
            rows.append(('Next message number', '%05d' % int(a.get('next_number') or 1), 'number'))
        rows.append(('Backup stick', ('stick ' + a['backup_uuid']) if a.get('backup_uuid') else
                     'NONE (messages only in memory until a stick is in)', 'backup'))
        table = ''.join('<tr><td>%s</td><td><b>%s</b></td><td><a href="/start/edit/%s">Change</a></td></tr>'
                        % (esc(k), esc(v), esc(s)) for k, v, s in rows)
        body = ('<h1>Check your answers</h1><table class="check">%s</table>'
                '<form method="post" action="/start/go"><button class="btn" type="submit" autofocus>Start '
                '(about 20 seconds)</button></form>' % table)
    return page('Set up this laptop', boot_stick_line() + mixup_line(lap) + forms_line() + nav(a, step, back) + warn + body)


def welcome(lap: dict) -> bytes:
    rec = find_record(lap['id'])
    # 12 Nov 2026 (Toshiba C655D): a page that loads again part-way through (the kiosk retries a slow page,
    # or a reload) used to land here and wipe the answers, so the questions started over at Site name.
    # Answers already typed this run are kept and the person carries on where they were.
    a = answers()
    if a.get('_step') in steps(a):
        return question_page(lap, a['_step'])
    if not rec:
        a = {'_ask_number': True, 'laptop_name': default_name(lap), '_step': 'site'}
        save_answers(a)
        return question_page(lap, 'site')
    last = max(int(rec.get('next_number') or 1) - 1, 0)
    body = (boot_stick_line() + forms_line() +
            '<h1>Welcome back</h1><div class="box info"><p class="big">This laptop (%s) was set up for:</p>'
            '<p><b>%s</b><br>%s</p><p>Last message number: <b>%05d</b></p>'
            '<p class="small">Saved %s on stick %s.</p></div>'
            '<p>1. <b>Same site</b>: carry on as before (check the time, then start; about 30 seconds).<br>'
            '2. <b>New site</b>: answer the start questions again (about 2 minutes). Message numbers carry on.</p>'
            '<form method="post" action="/start/same" style="display:inline">'
            '<button class="btn" type="submit" autofocus>1. Same site</button></form>'
            '<form method="post" action="/start/new" style="display:inline">'
            '<button class="btn alt" type="submit">2. New site</button></form>'
            % (esc(rec.get('laptop_name')), esc(rec.get('site')), esc(rec.get('location')), last,
               esc(rec.get('saved_at')), esc(rec.get('stick_label') or rec.get('_from'))))
    return page('Welcome back', body)


def parse_time(d: str, t: str):
    """The date and time typed on the Check the time page, in any usual way (22 Nov 2026, first Mac test: "1956"
    was refused).  Date: 11/22/2026, 11/22/26, 11-22-2026 or 11.22.2026.  Time: 7:56 PM, 7:56pm, 7:56 p.m., 7pm,
    756 pm, 19:56, 1956 (24-hour), 19.56.  None if it can't be read for sure."""
    m = re.fullmatch(r'\s*(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{2}|\d{4})\s*', d or '')
    if not m:
        return None
    mon, day, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if year < 100:
        year += 2000
    tt = re.sub(r'\s+', '', (t or '').lower())
    tt = re.sub(r'([ap])\.?m\.?$', r'\1m', tt).replace('.', ':')     # 7:56 p.m. -> 7:56pm; 19.56 -> 19:56
    m = re.fullmatch(r'(\d{1,2}?)(?::?(\d{2}))?(am|pm|a|p)?', tt)
    if not m:
        return None
    hour, minute, half = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or '')[:1]
    if m.group(2) is None and not half and len(m.group(1)) <= 2:
        return None                      # a bare "7" or "19": too easy to get wrong
    if half:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half == 'p' else 0)
    try:
        return datetime(year, mon, day, hour, minute)
    except ValueError:
        return None


def record_from(a: dict, lap: dict) -> dict:
    return {'laptop_id': lap['id'], 'laptop_name': a.get('laptop_name') or default_name(lap),
            'site': a.get('site', ''), 'location': a.get('location', ''), 'front': a.get('front') or 'both',
            'tz': a.get('tz') or 'America/Los_Angeles', 'admin_hash': a.get('admin_hash', ''),
            'next_number': int(a.get('next_number') or 1),
            'laptop_model': ' '.join(x for x in (lap.get('maker'), lap.get('model')) if x), 'set_up_at': utc_now(),
            'bootstick_version': VERSION}


# --------------------------------------------------------------------------- web handler

class Handler(BaseHTTPRequestHandler):
    server_version = 'start'

    def log_message(self, fmt, *args):
        pass

    def send(self, body: bytes, code: int = 200):
        self.send_response(code)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def go(self, where: str):
        self.send_response(303)
        self.send_header('Location', where)
        self.send_header('Content-Length', '0')
        self.end_headers()

    def form(self) -> dict:
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(min(n, 20000)).decode('utf-8', 'replace')
        return {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}

    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/start/status.json':
            body = json.dumps({'ready': state['ready'],
                               'free': os.path.exists(os.path.join(RUN, 'bootstick-free'))}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        if state['ready']:
            return self.go('/')
        if not os.path.exists(os.path.join(RUN, 'prepared')):
            return self.send(page('Starting', boot_stick_line() +
                                  '<p class="step">Starting up &middot; about 1 minute</p><p>Please wait...</p>', refresh=2))
        if not state.get('forms_checked'):
            state['forms'] = install_forms()
            state['forms_checked'] = True
        lap = laptop()
        if path.startswith('/start/q/'):
            step = path[len('/start/q/'):]
            a = answers()
            if step in steps(a):
                if a.get('_step') != step:
                    a['_step'] = step        # Back or Change: a reload now comes back to this page
                    save_answers(a)
                return self.send(question_page(lap, step))
        if path.startswith('/start/a/'):
            step = path[len('/start/a/'):]
            if step in steps(answers()):
                return self.go('/start/q/' + step)
        if path.startswith('/start/edit/'):
            step = path[len('/start/edit/'):]
            a = answers()
            if step in steps(a):
                a['_editing'] = True
                save_answers(a)
                return self.send(question_page(lap, step))
        return self.send(welcome(lap))

    def do_POST(self):
        path = self.path.split('?')[0]
        if state['ready']:
            return self.go('/')
        lap = laptop()
        f = self.form()
        with lock:
            a = answers()
            if path == '/start/same':
                rec = find_record(lap['id'])
                if not rec:
                    return self.go('/start/')
                a = {k: v for k, v in rec.items() if not k.startswith('_')}
                a.update({'_same': True, '_from_welcome': True, '_step': 'clock'})
                save_answers(a)
                return self.send(question_page(lap, 'clock'))
            if path == '/start/new':
                rec = find_record(lap['id']) or {}
                a = {k: rec.get(k) for k in ('laptop_name', 'front', 'tz', 'admin_hash', 'next_number') if rec.get(k)}
                a.update({'_from_welcome': True, '_step': 'site'})
                save_answers(a)
                return self.go('/start/q/site')
            if path.startswith('/start/a/'):
                step = path[len('/start/a/'):]
                v = (f.get('v') or '').strip()
                if step == 'site':
                    v = clean_line(v, 50) or a.get('site', '')
                    if not v:
                        return self.send(question_page(lap, step, 'Please type the site name.'))
                    a['site'] = v
                elif step == 'location':
                    v = clean_line(v, 50) or a.get('location', '')
                    if not v:
                        return self.send(question_page(lap, step, 'Please type the location.'))
                    a['location'] = v
                elif step == 'front':
                    a['front'] = v if v in dict(FRONTS) else (a.get('front') or 'both')
                elif step == 'name':
                    a['laptop_name'] = clean_short(v) or a.get('laptop_name') or default_name(lap)
                elif step == 'tz':
                    a['tz'] = v if v in dict(ZONES) else (a.get('tz') or 'America/Los_Angeles')
                elif step == 'clock':
                    if not f.get('ok'):
                        when = parse_time(f.get('d', ''), f.get('t', ''))
                        if not when:
                            return self.send(question_page(lap, step, 'That date or time wasn\'t clear. '
                                                           'Type the date as month/day/year (11/22/2026) and the time as 7:45 PM, 19:45 or 1945.'))
                        subprocess.run(['date', '-s', when.strftime('%Y-%m-%d %H:%M:00')],
                                       env=dict(os.environ, TZ=a.get('tz') or 'America/Los_Angeles'),
                                       check=False, capture_output=True)
                        return self.send(question_page(lap, step))      # show the new time to confirm
                    if a.get('_same'):
                        save_answers(a)
                        return self.start(a, lap)
                elif step == 'password':
                    pw, pw2 = f.get('pw', ''), f.get('pw2', '')
                    if not pw and not pw2 and a.get('admin_hash'):
                        pass
                    elif len(pw) < 8:
                        return self.send(question_page(lap, step, 'The password needs 8 or more characters.'))
                    elif pw != pw2:
                        return self.send(question_page(lap, step, 'The two passwords are not the same. Please type '
                                                       'them again.'))
                    else:
                        a['admin_hash'] = hash_password(pw)
                elif step == 'backup':
                    if v == 'skip' or not v:
                        a.pop('backup_uuid', None)
                    elif any(c['uuid'] == v for c in backup_candidates(lap)):
                        a['backup_uuid'] = v
                    else:
                        return self.send(question_page(lap, step, 'That stick is no longer plugged in. '
                                                       'Please choose again.'))
                elif step == 'number':
                    a['last'] = v if v.isdigit() else ''
                    a['next_number'] = int(v) + 1 if v.isdigit() else 1
                else:
                    return self.go('/start/')
                nxt = next_step(a, step)
                a['_step'] = nxt.rsplit('/', 1)[-1]
                save_answers(a)
                return self.go(nxt)
            if path == '/start/go':
                if not (a.get('site') and a.get('location') and a.get('admin_hash')):
                    return self.send(question_page(lap, 'check', 'Something is missing: press Change beside it.'))
                return self.start(a, lap)
        return self.go('/start/')

    def start(self, a: dict, lap: dict):
        rec = record_from(a, lap)
        apply(rec)
        if a.get('backup_uuid'):
            ask_backup(a['backup_uuid'])
        try:
            os.remove(ANSWERS)
        except OSError:
            pass
        return self.send(page('Starting', '<p class="step">Starting the message form &middot; about 20 seconds</p>'
                              '<h1>Starting...</h1><script>setTimeout(function(){location.href="/"},8000)</script>'))


def main():
    os.makedirs(RUN, exist_ok=True)
    threading.Thread(target=keeper, daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1', 5100), Handler).serve_forever()


if __name__ == '__main__':
    main()
