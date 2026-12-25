"""USB hand-off helper (2026-10-17): writes waiting messages to approved USB sticks.

Some servers are run by people who are not radio operators.  With the
Manager's "USB hand-off" switch on, every waiting message is written to a USB
stick as Winlink form Save data, exactly what the form's own Save button
writes.  A radio operator opens the same form in Winlink Express, presses
Load, and sends it (PinCoACS, "Express form creation by a non-Express user").

This helper only copies.  The forms program decides what goes on a stick and
puts each file in a spool folder; this helper writes it to the stick and
reports back.  It has no network.

Control folder (HANDOFF_STATE_DIR, shared with the forms program):

  spool/<id>.json      to write: {"id", "name", "content", "send_to", "form",
                       "what", "seq"}                         (forms writes)
  done/<id>.json       written and checked on stick N         (this writes)
  requests/*.json      {"action": "approve", "uuid": ...}      (forms writes)
  status.json          sticks seen, what is waiting, errors   (this writes)
  state.json           stick numbers given out                (this writes)
  info.json            station, forms version, for README     (forms writes)

Never lose a message:

  * A file is written under a temporary name, flushed, renamed, flushed again,
    then READ BACK and compared.  Only then is done/<id>.json written.
  * Before each file the stick must have room for it plus 1 MB or 1% of the
    stick, whichever is larger.  Without room nothing is written.
  * A stick pulled mid-write leaves at most a temporary file; that message is
    not marked done and goes on the next stick.
  * A stick that is a backup drive (KJ6TTN-backup/.auxcomm-backup-drive) is
    never written to, and only sticks an admin approved once (.kj6ttn-handoff
    at the top of the stick) are used.

On the stick:

  KJ6TTN-handoff/README.txt          what the radio operator does, and the count
  KJ6TTN-handoff/handed-off.csv      one line per file
  KJ6TTN-handoff/<session>/<file>.txt

COPY OF EVERY MESSAGE (2026-10-25, on by default; the forms program's usb_copy.py):
while the hand-off is off, every message the station handles is also copied
to every approved stick that is plugged in, as the same form Save data, for
safety.  The forms program keeps copy/manifest.json (what each stick should
hold and in which place) and copy/items/<id>.json (each message's Save data).
This helper:

  * writes what is missing or changed (an edited message: the old file is kept,
    renamed "... - REPLACED hhmmZ.txt"), reading every file back;
  * moves a message's file to Collected/ or Not sent (deleted)/ when the
    server says it was collected (or downloaded by hand) or deleted;
  * starts a new date folder every 1,000 files (FAT32 sticks hold only a few
    thousand long-named files in one folder);
  * CHECKS THE WHOLE STICK each time it is plugged in, and when an operator
    presses Check now: every file is read back; a missing or changed file is
    written again and counted as fixed;
  * works a few hundred files per pass, so status keeps coming and a big stick
    never looks like a stopped helper.

  KJ6TTN-messages/README.txt, messages.csv
  KJ6TTN-messages/Waiting to send/<UTC date>/<00042 - form - time - name>.txt
  KJ6TTN-messages/Collected/<UTC date>/...
  KJ6TTN-messages/Not sent (deleted)/<UTC date>/...

A stick that fails only stops the copying to that stick: this helper runs in
its own container with no network, the server never reads or writes a stick
itself, and sticks are opened noexec/nosuid/nodev by the host.

ONE KIND OF STICK (2026-10-28, usbsticks2): every approved stick goes to the
radio operator, named KJ6TTN-1, KJ6TTN-2 (a KJ6TTN-C1 from before is renamed KJ6TTN-1
the next time it is plugged in).  While sending by Pat it gets the copy of every
message; while sending by USB stick it gets the messages to send, plus the copy only
when the Manager's "also keep a safety copy on this stick" is on (stick-options.json).
The full copy is always kept on the server.  Older KEEP sticks keep working as below.

CARRY AND KEEP STICKS (2026-10-27, usbsticks):

  * When an admin approves a stick, it is a CARRY stick (goes to the radio
    operator: the hand-off writes to it) or a KEEP stick (stays at the site: the
    copy of every message goes to it, also while sending by USB stick is on).
    Sticks approved before this have no role and work as before.
  * Each approved stick gets a name, <short name>-C1 or -K1 (11 characters, the
    most a USB stick's name can hold), written in its tag and asked of the host
    (manager/usb/label.json, kj6ttn-usb-label) so other computers show it too.
    The tag also holds this server's own id: a stick from another server is never
    written to until an admin says to take it over.
  * Each time a carry stick is plugged in is a TRIP (trips/<id>.json).  Its
    folder on the stick gets the HAND-OFF SLIP, the ICS-309 for the Winlink
    standard form's Load button (30 rows a page) and a list with every time
    (stick_files.py).  A keep stick gets the running ICS-309 for the whole event.
  * light.json and busy.json tell the Raspberry Pi's light (kj6ttn-usb-light):
    solid = no carry stick in use, slow blink = OK to pull, fast blink = writing.
  * Which port each stick is in comes from the host (.ports/<UUID>.json under the
    sticks folder, written by kj6ttn-usb-port) and goes into status.json.
"""

import csv
import hashlib
import io
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

import stick_files

TAG = '.kj6ttn-handoff'
COPY_TOP = 'KJ6TTN-messages'
FORMS_ZIP_START = 'Winlink Standard Forms '   # the forms library zip (13 Nov 2026)
PLACE_DIR = {'active': 'Waiting to send', 'collected': 'Collected', 'not_sent': 'Not sent (deleted)'}
PLACE_WORD = {'active': 'Waiting to send', 'collected': 'Collected', 'not_sent': 'Not sent (deleted)'}
PER_FOLDER = int(os.getenv('HANDOFF_COPY_PER_FOLDER', '1000'))
COPY_CHUNK = int(os.getenv('HANDOFF_COPY_CHUNK', '400'))         # writes or moves per stick per pass
CHECK_CHUNK = int(os.getenv('HANDOFF_CHECK_CHUNK', '1500'))      # files read back per stick per pass
INDEX_EVERY = 30                                                # seconds between list rewrites while busy
BACKUP_TAG = os.path.join('KJ6TTN-backup', '.auxcomm-backup-drive')
TOP = 'KJ6TTN-handoff'
BATCH_DIR = 'Batch files'                                       # 9 Nov 2026: RRI batch files, one per Winlink message
MB = 1000 * 1000
SAFE_ID = re.compile(r'^[A-Za-z0-9_.-]{1,80}$')
SAFE_UUID = re.compile(r'^[A-Za-z0-9-]{1,64}$')
BAD_CHARS = re.compile(r'[:/\\*?"<>|\x00-\x1f]')
ROLES = {'carry': 'C', 'keep': 'K'}
SAFE_SHORT = re.compile(r'^[A-Z0-9]{1,6}$')
PORTS = '.ports'
TRIP_KEEP = 200                                                 # trip records kept (newest)


MSG_NAME = re.compile(r'^(\d{3,6})\b')
_HOLDS_CACHE: Dict[str, tuple] = {}


def stick_holds(mount: str, uuid: str = '') -> Dict:
    """22 Nov 2026 (taking messages off a stick, step 4: look only): what message files a stick holds that no server
    has taken yet: how many, and the first and last message number.  Files named by their number under the hand-off
    trips and the backup copy's Waiting to send; a folder named ALREADY-SENT... is left out.  Counted by name only,
    never opened.  Kept a minute per stick (the helper looks every few seconds)."""
    hit = _HOLDS_CACHE.get(uuid or mount)
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    nums, n = [], 0
    for sub in (TOP, os.path.join(COPY_TOP, PLACE_DIR['active'])):
        for root, dirs, files in os.walk(os.path.join(mount, sub)):
            dirs[:] = [d for d in dirs if not d.upper().startswith('ALREADY-SENT') and not d.startswith('.')]
            for f in files:
                m = MSG_NAME.match(f)
                if m:
                    n += 1
                    nums.append(int(m.group(1)))
            if n > 50000:
                break
    out = {'count': n, 'first': min(nums) if nums else None, 'last': max(nums) if nums else None}
    _HOLDS_CACHE[uuid or mount] = (time.time(), out)
    return out


BOOT_RECORD = os.path.join('KJ6TTN-boot-stick', 'stick-record.json')
SAFE_STICK_ID = re.compile(r'^b-[0-9a-f]{8}$')


def is_boot_stick(mount: str) -> bool:
    """19 Nov 2026: a KJ6TTN boot stick (its system file, or the record the station that made it wrote)."""
    return (os.path.isfile(os.path.join(mount, 'casper', 'filesystem.squashfs'))
            or os.path.isfile(os.path.join(mount, BOOT_RECORD)))


def boot_stick_id(mount: str) -> str:
    """The boot stick's ID (b-xxxxxxxx) from its record, or ''."""
    try:
        if os.path.getsize(os.path.join(mount, BOOT_RECORD)) > 20000:
            return ''
        with open(os.path.join(mount, BOOT_RECORD), encoding='utf-8') as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return ''
    sid = str(rec.get('stick_id') or '') if isinstance(rec, dict) else ''
    return sid if SAFE_STICK_ID.match(sid) else ''


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def read_json(path: str, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path: str, data) -> None:
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def safe_name(name: str) -> str:
    """A file name Windows and a FAT stick can hold."""
    name = BAD_CHARS.sub('_', str(name or '')).strip(' .')
    name = re.sub(r'\s+', ' ', name)
    if not name.lower().endswith('.txt'):
        name += '.txt'
    stem = name[:-4][:150].rstrip(' .') or 'message'
    return stem + '.txt'


def _fsync_dir(path: str) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


class Helper:
    def __init__(self, state_dir: str, usb_root: str, now=time.time, need_mount: bool = True, ctrl_dir: str = ''):
        self.need_mount = need_mount
        self.ctrl = ctrl_dir or os.getenv('HANDOFF_USB_CTRL', os.path.join(os.path.dirname(state_dir), 'usb'))
        self.trips: Dict[str, str] = {}         # stick uuid -> this insertion's trip id (carry sticks)
        self.handoff_on = False
        self.state = state_dir
        self.op_seen: Dict[str, Dict] = {}          # operator ICS-309 files already looked at, per stick
        self.usb = usb_root
        self.now = now
        # Dec 2026 (R&D): bring replies in from an approved stick into Pat's inbox (incoming_mail.py).  Pat's
        # data folder is mounted writable for this helper only; the forms program still sees Pat read-only.
        self.pat_dir = os.getenv('HANDOFF_PAT_DIR', '')
        self.pat_call = os.getenv('HANDOFF_PAT_CALL', '')
        for sub in ('spool', 'done', 'requests', 'trips'):
            os.makedirs(os.path.join(state_dir, sub), exist_ok=True)
        self.errors: List[Dict] = []
        self.sessions: Dict[str, str] = {}      # stick uuid -> session folder for this insertion
        self.last_write: Dict[str, str] = {}
        # copy of every message (2026-10-25)
        self.copy_dir = os.path.join(state_dir, 'copy')
        os.makedirs(os.path.join(self.copy_dir, 'sticks'), exist_ok=True)
        self.manifest: Dict = {}
        self.manifest_mtime = None
        self.cstate: Dict[str, Dict] = {}       # stick uuid -> {'items': {id: rec}, 'subs': {sub: n}}
        self.cpending: Dict[str, int] = {}
        self.ccheck: Dict[str, Dict] = {}       # stick uuid -> check in progress or last result
        self.check_wanted: set = set()
        self.copy_mounted: set = set()
        self.last_index: Dict[str, float] = {}
        self.dirty: set = set()
        # Review 2026-10-28: a stick being named is closed and opened again by the host; nothing is written to it
        # meanwhile, and its insertion (folder, trip) carries on if it comes back within GRACE seconds.
        self.naming: Dict[str, float] = {}      # uuid -> when the name was asked of the host
        self.gone: Dict[str, float] = {}        # uuid -> when it was first seen missing
        self.synced: set = set()                # sticks given their sync line this plug-in (19 Nov 2026)
        # 7 Dec 2026: "Make a PC install stick" (install_stick.py): the Recovery Kit's PC install files onto a spare stick
        from install_stick import InstallStick
        self.install = InstallStick(os.getenv('INSTALL_STICK_SRC', '/kit/9-rebuild-this-server/Install_on_each_device'))

    # --- sticks ------------------------------------------------------------

    def sticks(self) -> List[Dict]:
        found = []
        try:
            names = sorted(os.listdir(self.usb))
        except OSError:
            return found
        for uuid in names:
            mount = os.path.join(self.usb, uuid)
            if not SAFE_UUID.match(uuid) or not os.path.isdir(mount) or (self.need_mount and not os.path.ismount(mount)):
                continue
            try:
                st = os.statvfs(mount)
                total, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
                dev = os.stat(mount).st_dev
            except OSError:
                continue
            tag = read_json(os.path.join(mount, TAG))
            tag = tag if isinstance(tag, dict) else None
            ours = self.info().get('server_id') or ''
            theirs = str((tag or {}).get('server_id') or '')
            # Fails closed (review 2026-10-27): with our own id unknown, a stick tagged by any server is not used.
            foreign = bool(tag and theirs and theirs != ours)
            # 22 Nov 2026 (USB security check, finding B): a tag without this server's id (an empty or hand-made
            # tag) is never approved; the stick shows as a new stick, and an admin chooses what it is for.
            mine = bool(tag is not None and ours and theirs == ours)
            role = (tag or {}).get('role') if (tag or {}).get('role') in ROLES else None
            found.append({'uuid': uuid, 'mount': mount, 'total': total, 'free': free, 'dev': dev,
                          'approved': mine, 'number': (tag or {}).get('number'),
                          'role': role, 'label': str((tag or {}).get('label') or ''),
                          'foreign': foreign, 'foreign_server': str((tag or {}).get('server') or '') if foreign else '',
                          'foreign_site': str((tag or {}).get('site') or '') if foreign else '',
                          'backup': os.path.exists(os.path.join(mount, BACKUP_TAG)),
                          'writable': os.access(mount, os.W_OK),
                          'port': self.port_of(uuid),
                          'boot': is_boot_stick(mount), 'stick_id': boot_stick_id(mount),
                          'holds': stick_holds(mount, uuid) if foreign else None})
        return found

    def info(self) -> Dict:
        return read_json(os.path.join(self.state, 'info.json'), {}) or {}

    def port_of(self, uuid: str) -> Dict:
        p = read_json(os.path.join(self.usb, PORTS, uuid + '.json'), {}) or {}
        return p if isinstance(p, dict) else {}

    @staticmethod
    def name_of(stick: Dict) -> str:
        return stick.get('label') or ('stick %s' % (stick.get('number') or stick.get('uuid')))

    def carry_sticks(self) -> List[Dict]:
        """Where the hand-off writes: carry sticks first, then sticks from before roles."""
        ok = [s for s in self.sticks() if s['approved'] and not s['backup'] and s['writable'] and s['role'] != 'keep']
        return sorted(ok, key=lambda s: (s['role'] != 'carry', s.get('number') or 0))

    def safety(self, uuid: str) -> bool:
        """The Manager's "also keep a safety copy on this stick" (stick-options.json, 2026-10-28)."""
        opts = read_json(os.path.join(self.state, 'stick-options.json'), {}) or {}
        o = opts.get(uuid) if isinstance(opts, dict) else None
        return bool(isinstance(o, dict) and o.get('safety'))

    def copy_sticks(self) -> List[Dict]:
        """Where the copy of every message goes (2026-10-28, one kind of stick): sticks with the safety
        copy switched on (the full copy is always kept on the server too).  Older KEEP sticks still always get it."""
        # Review 2026-10-28: a stick that goes to the radio operator gets the copy ONLY with the safety copy on
        # (in either sending mode), so it never carries a "Waiting to send" copy nobody asked for.  Older KEEP
        # sticks always get it; sticks from before names only while sending by Pat (as before).
        out = []
        for s in self.sticks():
            if not s['approved'] or s['backup'] or s['uuid'] in self.naming:
                continue
            if s['role'] == 'keep' or (s['role'] is None and not self.handoff_on) or \
                    (s['role'] == 'carry' and self.safety(s['uuid'])):
                out.append(s)
        return out

    def _next_number(self, role: str = '') -> tuple:
        path = os.path.join(self.state, 'state.json')
        state = read_json(path, {}) or {}
        n = int(state.get('next_stick', 1))
        state['next_stick'] = n + 1
        r = 0
        if role in ROLES:
            r = int(state.get('next_' + role, 1))
            state['next_' + role] = r + 1
        write_json(path, state)
        return n, r

    def label_for(self, role: str, number: int) -> str:
        """Message Transfer USB: GOBOX-1, GOBOX-2.  Server Message Backup USB (role keep, 2026-10-29):
        GOBOX-BAK, then GOBOX-BAK2.  A stick's name holds 11 characters at most (FAT32 and exFAT)."""
        short = str(self.info().get('short') or 'KJ6TTN').upper()
        short = short if SAFE_SHORT.match(short) else 'KJ6TTN'
        if role == 'carry':
            return ('%s-%d' % (short, number))[:11]
        if role == 'keep':
            return ('%s-BAK%s' % (short, '' if number <= 1 else number))[:11]
        return ('%s-%s%d' % (short, ROLES[role], number))[:11]

    OLD_NUMBER = re.compile(r'-(?:C|K|BAK)?(\d{1,4})$')

    def rename_old(self, stick: Dict) -> None:
        """A stick whose name no longer fits is renamed the next time it is plugged in: KJ6TTN-C1 (before 28 Oct),
        KJ6TTN-K1 (an older KEEP stick, now GOBOX-BAK), or KJ6TTN-1 after the short name changed (2026-10-29)."""
        if stick.get('role') not in ROLES or stick['backup'] or not stick['writable']:
            return
        path = os.path.join(stick['mount'], TAG)
        tag = read_json(path)
        if not isinstance(tag, dict):
            return
        try:
            num = int(tag.get('role_number') or 0)
        except (TypeError, ValueError):
            num = 0
        if not num:
            m = self.OLD_NUMBER.search(stick.get('label') or '')
            num = int(m.group(1)) if m else (1 if stick.get('role') == 'keep' else 0)
        if not num:
            return
        new = self.label_for(stick['role'], num)
        if new == (stick.get('label') or ''):
            return
        tag.update(label=new, renamed_from=stick['label'], renamed=utc_now())
        try:
            with open(path + '.tmp', 'w', encoding='utf-8') as f:
                json.dump(tag, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(path + '.tmp', path)
            _fsync_dir(stick['mount'])
        except OSError as e:
            self._error('Could not rename %s to %s (%s).' % (stick['label'], new, e), stick['uuid'])
            return
        stick['label'] = new
        self.ask_host_label(stick['uuid'], new)

    def ask_host_label(self, uuid: str, label: str) -> None:
        """Ask the host (kj6ttn-usb-label, root) to give the stick its name on other computers too."""
        if is_boot_stick(os.path.join(self.usb, uuid)):
            # 19 Nov 2026: a boot stick keeps its own name, KJ6TTNBOOT: the laptop's start menu finds the stick by
            # that name, so renaming it would stop it starting a laptop.  Its KJ6TTN name is kept in its tag only.
            return
        try:
            os.makedirs(self.ctrl, exist_ok=True)
            path = os.path.join(self.ctrl, 'label.json')
            req = read_json(path, {}) or {}
            items = [i for i in (req.get('items') or []) if isinstance(i, dict) and i.get('uuid') != uuid]
            items.append({'uuid': uuid, 'label': label})
            write_json(path, {'items': items[-20:]})
            self.naming[uuid] = self.now()
        except OSError as e:
            self._error('Could not ask the server to name stick %s (%s); the Manager still shows the name.' % (label, e), uuid)

    NAMING_MAX = int(os.getenv('HANDOFF_NAMING_WAIT', '120'))   # seconds: a host namer that never answers does not hold a stick up longer
    GRACE = 90                # seconds a stick may be away (closed for its name) and keep its folder and trip

    def check_naming(self) -> None:
        """Done naming: the host's label-result.json has an answer for the stick newer than the request."""
        if not self.naming:
            return
        res = read_json(os.path.join(self.ctrl, 'label-result.json'), {}) or {}
        answered = {}
        for r in (res.get('results') or []) if isinstance(res, dict) else []:
            if isinstance(r, dict) and r.get('uuid'):
                answered[str(r['uuid'])] = str(r.get('at') or '')
        now = self.now()
        for uuid, asked in list(self.naming.items()):
            asked_iso = datetime.fromtimestamp(asked, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            if answered.get(uuid, '') >= asked_iso or now - asked >= self.NAMING_MAX:
                self.naming.pop(uuid, None)

    def approve(self, uuid: str, by: str = '', role: str = '', take: bool = False) -> str:
        if not SAFE_UUID.match(uuid or ''):
            return 'not a stick id'
        stick = next((s for s in self.sticks() if s['uuid'] == uuid), None)
        if stick is None:
            return 'that stick is not plugged in'
        if stick['backup']:
            return 'that is a backup drive: it is never used for the hand-off'
        if stick['foreign'] and not take:
            return 'that stick belongs to another server (%s); choose "Take it over" to use it here' % (
                stick['foreign_server'] or 'unknown')
        if stick['approved'] and (stick['role'] or role not in ROLES):
            return ''
        info = self.info()
        number, rnum = self._next_number(role if role in ROLES else '')
        if not stick['foreign'] and stick['number']:
            number = stick['number']                         # a stick from before roles keeps its number
        # 22 Nov 2026 (finding B): every tag carries this server's id, so only this server approves it
        tag = {'number': number, 'approved': utc_now(), 'by': by,
               'server_id': info.get('server_id', ''), 'server': info.get('short', ''), 'site': info.get('site', '')}
        if role in ROLES:
            tag.update(role=role, role_number=rnum, label=self.label_for(role, rnum))
        path = os.path.join(stick['mount'], TAG)
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(tag, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + '.tmp', path)
        _fsync_dir(stick['mount'])
        if tag.get('label'):
            self.ask_host_label(uuid, tag['label'])
        return ''

    def take_requests(self) -> None:
        folder = os.path.join(self.state, 'requests')
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if not name.endswith('.json'):
                continue
            req = read_json(path, {}) or {}
            try:
                os.remove(path)
            except OSError:
                pass
            if req.get('action') == 'check' and SAFE_UUID.match(str(req.get('uuid', ''))):
                self.check_wanted.add(str(req['uuid']))
                continue
            if req.get('action') == 'install-stick':        # 7 Dec 2026
                uuid = str(req.get('uuid', ''))
                stick = next((x for x in self.sticks() if x['uuid'] == uuid), None) if SAFE_UUID.match(uuid) else None
                problem = self.install.start(stick, str(req.get('by', '')), str(req.get('kind', 'pc')))
                if not problem:
                    self.ask_host_label(uuid, 'KJ6TTN')
                    print('%s making a PC install stick on %s' % (utc_now(), uuid), flush=True)
                write_json(os.path.join(self.state, 'install-result.json'),
                           {'at': utc_now(), 'uuid': uuid, 'kind': str(req.get('kind', 'pc')), 'ok': not problem,
                            'detail': problem})
                continue
            if req.get('action') == 'install-stop':
                self.install.stop()
                continue
            if req.get('action') == 'approve':
                problem = self.approve(str(req.get('uuid', '')), str(req.get('by', '')),
                                       str(req.get('role', '')), bool(req.get('take')))
                result = {'at': utc_now(), 'uuid': req.get('uuid'), 'ok': not problem, 'detail': problem,
                          'role': req.get('role', '')}
                write_json(os.path.join(self.state, 'approve-result.json'), result)

    # --- what to write -----------------------------------------------------

    def waiting(self) -> List[Dict]:
        """Spooled files not yet written and checked on any stick, oldest first."""
        out = []
        folder = os.path.join(self.state, 'spool')
        for name in sorted(os.listdir(folder)):
            if not name.endswith('.json') or not SAFE_ID.match(name[:-5]):
                continue
            if os.path.exists(os.path.join(self.state, 'done', name)):
                continue
            item = read_json(os.path.join(folder, name))
            if isinstance(item, dict) and item.get('content') is not None:
                item['id'] = name[:-5]
                out.append(item)
        out.sort(key=lambda i: (str(i.get('queued', '')), i['id']))
        return out

    # --- writing -----------------------------------------------------------

    def _error(self, text: str, uuid: str = '') -> None:
        if self.errors and self.errors[0]['text'] == text[:300] and self.errors[0]['uuid'] == uuid:
            self.errors[0]['at'] = utc_now()          # the same problem again: one line, newest time
            return
        self.errors = ([{'at': utc_now(), 'uuid': uuid, 'text': text[:300]}] + self.errors)[:20]

    def still_open(self, stick: Dict, path: str = '') -> bool:
        """The stick is still open where we write (review 2026-10-27): a stick closed between two files (pulled out,
        or closed by the host to give it its name) leaves an empty folder on the server's own disk, and a file
        written there would read back fine but is NOT on the stick."""
        try:
            if self.need_mount and not os.path.ismount(stick['mount']):
                return False
            if os.stat(stick['mount']).st_dev != stick.get('dev', os.stat(stick['mount']).st_dev):
                return False
            return not path or os.stat(path).st_dev == stick.get('dev', os.stat(stick['mount']).st_dev)
        except OSError:
            return False

    def hold(self, stick: Dict) -> Optional[int]:
        """Keep the stick's folder open while writing, so it cannot be closed (renamed) in the middle."""
        try:
            return os.open(stick['mount'], os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        except OSError:
            return None

    @staticmethod
    def release(fd: Optional[int]) -> None:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass

    def _write_one(self, stick: Dict, folder: str, item: Dict) -> Optional[str]:
        """Write one file and check it. Returns its path on the stick, or None."""
        data = str(item['content']).encode('utf-8')
        if not self.still_open(stick, folder):
            self._error('%s was closed or pulled out while writing: the rest wait for the next stick.' % self.name_of(stick),
                        stick['uuid'])
            return None
        margin = max(MB, stick['total'] // 100)
        try:
            st = os.statvfs(stick['mount'])
            free = st.f_bavail * st.f_frsize
        except OSError:
            return None
        if free < len(data) + margin:
            self._error('Stick %s is full: nothing more written to it.' % (stick['number'] or stick['uuid']),
                        stick['uuid'])
            return None
        name = safe_name(item.get('name') or item['id'])
        final = os.path.join(folder, name)
        stem = name[:-4]
        n = 2
        while os.path.exists(final):
            if self._same(final, data):
                return final                       # already there and correct (a retry)
            final = os.path.join(folder, '%s (%d).txt' % (stem, n))
            n += 1
        tmp = os.path.join(folder, '.%s.part' % item['id'])
        with open(tmp, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, final)
        _fsync_dir(folder)
        if not self.still_open(stick, final):
            try:
                if os.stat(final).st_dev != stick.get('dev'):
                    os.remove(final)               # it landed on the server's disk, not the stick: not left there
            except OSError:
                pass
            self._error('%s was closed or pulled out while writing: the rest wait for the next stick.' % self.name_of(stick),
                        stick['uuid'])
            return None
        if not self._same(final, data):
            self._error('A file on stick %s did not read back the same: it will be written again.'
                        % (stick['number'] or stick['uuid']), stick['uuid'])
            return None
        return final

    @staticmethod
    def _same(path: str, data: bytes) -> bool:
        try:
            with open(path, 'rb') as f:
                return f.read() == data
        except OSError:
            return False

    def _session(self, stick: Dict) -> str:
        if stick['uuid'] not in self.sessions:
            self.sessions[stick['uuid']] = time.strftime('%Y-%m-%d %H_%M_%S', time.localtime(self.now()))
        folder = os.path.join(stick['mount'], TOP, self.sessions[stick['uuid']])
        os.makedirs(folder, exist_ok=True)
        return folder

    # --- trips (each time a carry stick is plugged in) ----------------------

    @staticmethod
    def trip_id(uuid: str, session: str) -> str:
        return re.sub(r'[^A-Za-z0-9_-]', '_', '%s_%s' % (uuid, session))[:80]

    def _trip(self, stick: Dict) -> Dict:
        session = self.sessions[stick['uuid']]
        tid = self.trip_id(stick['uuid'], session)
        path = os.path.join(self.state, 'trips', tid + '.json')
        trip = read_json(path, {}) or {}
        if not trip:
            trip = {'id': tid, 'uuid': stick['uuid'], 'session': session, 'label': self.name_of(stick),
                    'number': stick.get('number'), 'role': stick.get('role'), 'started': utc_now(), 'ended': ''}
        self.trips[stick['uuid']] = tid
        return trip

    def _save_trip(self, trip: Dict) -> None:
        write_json(os.path.join(self.state, 'trips', trip['id'] + '.json'), trip)

    def end_trips(self, mounted: set) -> None:
        """A carry stick that was pulled out: its trip ends now."""
        for uuid in list(self.trips):
            if uuid in mounted:
                continue
            path = os.path.join(self.state, 'trips', self.trips.pop(uuid) + '.json')
            trip = read_json(path)
            if isinstance(trip, dict) and not trip.get('ended'):
                trip['ended'] = utc_now()
                write_json(path, trip)
        folder = os.path.join(self.state, 'trips')
        names = [n for n in os.listdir(folder) if n.endswith('.json')]
        live = set(self.trips.values())
        for n in names:                    # open trips from before a restart, whose stick is gone: ended now
            if n[:-5] in live:
                continue
            path = os.path.join(folder, n)
            trip = read_json(path)
            if isinstance(trip, dict) and not trip.get('ended') and trip.get('uuid') not in mounted:
                trip['ended'] = utc_now()
                write_json(path, trip)
        def _age(n):
            try:
                return os.path.getmtime(os.path.join(folder, n))
            except OSError:
                return 0
        names.sort(key=_age)
        for n in names[:-TRIP_KEEP] if len(names) > TRIP_KEEP else []:
            try:
                os.remove(os.path.join(folder, n))
            except OSError:
                pass

    def _busy(self, uuid: str = '') -> None:
        """busy.json while writing to a carry stick (the Pi's light blinks fast)."""
        path = os.path.join(self.state, 'busy.json')
        try:
            if uuid:
                write_json(path, {'uuid': uuid, 'at': utc_now()})
            elif os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    def write_pending(self) -> int:
        items = self.waiting()
        if not items:
            return 0
        sticks = [s for s in self.carry_sticks() if s['uuid'] not in self.naming]
        if not sticks:
            return 0
        stick = sticks[0]
        written = 0
        self._light('solid')                      # not "OK to pull" while there is something to write
        self._busy(stick['uuid'])
        fd = self.hold(stick)
        try:
            folder = self._session(stick)
            for item in items:
                self._busy(stick['uuid'])         # fresh for each file: a long batch keeps blinking fast
                where = folder
                if item.get('kind') == 'batch':   # 9 Nov 2026: RRI batch files in their own folder of the trip
                    where = os.path.join(folder, BATCH_DIR)
                    os.makedirs(where, exist_ok=True)
                path = self._write_one(stick, where, item)
                if path is None:
                    break
                rel = os.path.relpath(path, os.path.join(stick['mount'], TOP))
                write_json(os.path.join(self.state, 'done', item['id'] + '.json'), {
                    'id': item['id'], 'at': utc_now(), 'stick': stick['number'], 'uuid': stick['uuid'],
                    'label': stick.get('label', ''), 'trip': self.trip_id(stick['uuid'], self.sessions[stick['uuid']]),
                    'file': rel.replace(os.sep, '/'), 'seq': item.get('seq'), 'kind': item.get('kind'),
                    'number': item.get('number', item.get('seq')), 'sender': item.get('sender', ''),
                    'filed': item.get('queued', ''),
                    'source': item.get('source'), 'send_to': item.get('send_to', ''), 'form': item.get('form', ''),
                    'what': item.get('what', ''), 'bytes': len(str(item['content']).encode('utf-8')),
                    # 9 Nov 2026: a batch file: its messages, and the Winlink message to attach it to
                    **({k: item.get(k) for k in ('batch_id', 'numbers', 'count', 'precedence', 'subject', 'body')}
                       if item.get('kind') == 'batch' else {})})
                written += 1
            if written:
                trip = self._trip(stick)
                trip.update(last_write=utc_now(), label=self.name_of(stick))
                self._save_trip(trip)
                self.write_index(stick)
                # 9 Nov 2026 (Pi field test): a stick pulled a moment after a write kept the file names but lost what
                # was in them (exFAT/FAT folder entries can lag behind each file's own flush). Everything is pushed
                # out to the stick before this pass ends, so "OK to pull" is never shown with writes still in memory.
                self._flush_all()
                self.last_write[stick['uuid']] = utc_now()
        except OSError as e:
            self._error('Writing to %s failed (%s). Messages not checked on it stay waiting.'
                        % (self.name_of(stick), e), stick['uuid'])
            self.sessions.pop(stick['uuid'], None)
        finally:
            self.release(fd)
            self._busy('')
        return written

    @staticmethod
    def _flush_all() -> None:
        """Write everything waiting in memory out to the drives (the same as the host's 'sync'). Never raises."""
        try:
            os.sync()
        except (OSError, AttributeError):
            pass

    def _light(self, mode: str) -> None:
        try:
            write_json(os.path.join(self.state, 'light.json'), {'mode': mode, 'at': utc_now()})
        except OSError:
            pass

    # --- README and list on the stick ------------------------------------

    def _on_stick(self, uuid: str) -> List[Dict]:
        rows = []
        folder = os.path.join(self.state, 'done')
        for name in sorted(os.listdir(folder)):
            d = read_json(os.path.join(folder, name))
            if isinstance(d, dict) and d.get('uuid') == uuid:
                rows.append(d)
        rows.sort(key=lambda d: (d.get('at', ''), d.get('file', '')))
        return rows

    def write_index(self, stick: Dict) -> None:
        if not self.still_open(stick):
            return
        rows = self._on_stick(stick['uuid'])
        info = read_json(os.path.join(self.state, 'info.json'), {}) or {}
        top = os.path.join(stick['mount'], TOP)
        os.makedirs(top, exist_ok=True)
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator='\r\n')
        w.writerow(['Written (UTC)', 'Message number', 'Form', 'Send to', 'File', 'What'])
        for d in rows:
            w.writerow([d.get('at', '')[:16].replace('T', ' '), d.get('seq') or stick_files.batch_numbers(d), d.get('form', ''),
                        d.get('send_to', ''), d.get('file', ''), d.get('what', '')])
        self._put(os.path.join(top, 'handed-off.csv'), buf.getvalue())
        self.put_forms(top)
        self._put(os.path.join(top, 'README.txt'), readme(stick, rows, info))
        _fsync_dir(top)
        if stick['uuid'] in self.sessions:
            self.write_trip_files(stick, rows, info)

    def last_before(self, first_number) -> Optional[int]:
        """The highest message number handed off on another trip before this one: 'the stick before ended at'."""
        best = None
        folder = os.path.join(self.state, 'done')
        for name in os.listdir(folder):
            d = read_json(os.path.join(folder, name))
            if not isinstance(d, dict):
                continue
            n = d.get('number', d.get('seq'))
            try:
                n = int(n)
            except (TypeError, ValueError):
                continue
            if first_number is not None and n < first_number and (best is None or n > best):
                best = n
        return best

    def write_trip_files(self, stick: Dict, rows: List[Dict], info: Dict) -> None:
        """In this trip's folder: HAND-OFF SLIP.html, ICS-309 page N of M.txt (Winlink form Load), and the list."""
        tid = self.trip_id(stick['uuid'], self.sessions[stick['uuid']])
        items = stick_files.by_number([d for d in rows if d.get('trip') == tid])
        if not items:
            return
        folder = os.path.join(stick['mount'], TOP, self.sessions[stick['uuid']])
        trip = read_json(os.path.join(self.state, 'trips', tid + '.json'), {}) or {'label': self.name_of(stick)}
        nums = [int(d['number']) for d in items if str(d.get('number', '')).isdigit()]
        before = self.last_before(min(nums)) if nums else None
        self._put(os.path.join(folder, 'HAND-OFF SLIP.html'), stick_files.slip_html(trip, items, info, before))
        header = {'task_name': info.get('task_name') or info.get('site') or '', 'prepared': stick_files.short_time(utc_now())}
        pages = stick_files.pages(stick_files.carry_rows(items, info.get('from_id') or info.get('short') or ''))
        keep = {'ICS-309 page %d of %d.txt' % (n, len(pages)) for n in range(1, len(pages) + 1)}
        for old in os.listdir(folder):
            if old.startswith('ICS-309 page ') and old.endswith('.txt') and old not in keep:
                try:
                    os.remove(os.path.join(folder, old))
                except OSError:
                    pass
        for n, page in enumerate(pages, 1):
            self._put(os.path.join(folder, 'ICS-309 page %d of %d.txt' % (n, len(pages))), stick_files.ics309_save(page, header))
        self._put(os.path.join(folder, 'Message list.csv'), stick_files.list_csv(items))
        _fsync_dir(folder)

    def put_forms(self, top: str) -> None:
        """13 Nov 2026: the station's Winlink forms library (one zip) beside the messages, so the radio
        operator has the exact forms that made the files.  Copied once per forms version; older ones
        removed.  A problem here never stops messages being written."""
        try:
            name = (self.info().get('forms_zip') or '').strip()
            src = os.path.join(self.state, 'forms', name) if name else ''
            if not name or os.sep in name or not os.path.isfile(src):
                return
            dst = os.path.join(top, name)
            if not (os.path.isfile(dst) and os.path.getsize(dst) == os.path.getsize(src)):
                tmp = dst + '.part'
                with open(src, 'rb') as fi, open(tmp, 'wb') as fo:
                    while True:
                        chunk = fi.read(1 << 20)
                        if not chunk:
                            break
                        fo.write(chunk)
                    fo.flush()
                    os.fsync(fo.fileno())
                os.replace(tmp, dst)
            for other in os.listdir(top):
                if other != name and other.startswith(FORMS_ZIP_START) and other.endswith('.zip'):
                    os.remove(os.path.join(top, other))
        except OSError as e:
            print('%s could not put the forms library on the stick: %s' % (utc_now(), e), file=sys.stderr, flush=True)

    @staticmethod
    def _put(path: str, text: str) -> None:
        tmp = path + '.part'
        with open(tmp, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    # --- status ------------------------------------------------------------

    def write_status(self) -> None:
        waiting = self.waiting()
        sticks = []
        all_sticks = self.sticks()
        for s in all_sticks:
            sticks.append({k: s.get(k) for k in ('uuid', 'total', 'free', 'approved', 'number', 'backup', 'writable',
                                                 'role', 'label', 'foreign', 'foreign_server', 'foreign_site', 'port',
                                                 'holds')})
            sticks[-1]['trip'] = self.trips.get(s['uuid'], '')
            sticks[-1]['on_stick'] = len(self._on_stick(s['uuid'])) if s['approved'] else 0
            sticks[-1]['last_write'] = self.last_write.get(s['uuid'], '')
            if s['approved'] and not s['backup'] and s['uuid'] in self.cstate:
                sticks[-1]['copy'] = {'on_stick': len(self.cstate[s['uuid']]['items']),
                                      'pending': self.cpending.get(s['uuid'], 0),
                                      'check': {k: v for k, v in (self.ccheck.get(s['uuid']) or {}).items()
                                                if k != 'ids'},
                                      'checking': bool(self.ccheck.get(s['uuid'])) and not self.ccheck[s['uuid']].get('done'),
                                      'check_total': len((self.ccheck.get(s['uuid']) or {}).get('ids') or [])}
        write_json(os.path.join(self.state, 'status.json'), {
            'at': utc_now(), 'waiting': len(waiting),
            'oldest': min((str(i.get('queued', '')) for i in waiting), default=''),
            'sticks': sticks, 'errors': self.errors[:10], 'naming': sorted(self.naming),
            'refused': self._refused(), 'install': self.install.status(),
            'machine': read_json(os.path.join(self.usb, PORTS, 'machine.json'), {}) or {}})
        # The Pi's light: slow blink = a carry stick is in and has everything (OK to pull); solid = none in use.
        carry = [s for s in all_sticks if s['approved'] and not s['backup'] and s['role'] == 'carry']
        copying = any(self.cpending.get(s['uuid'], 0) for s in carry) or any(s['uuid'] in self.naming for s in carry)
        self._light('slow' if (self.handoff_on and carry and not waiting and not copying) else 'solid')

    def _refused(self) -> List[Dict]:
        """Sticks the server did not open because of their format, plugged in during the last 15 minutes
        (24 Nov 2026: .ports/refused-<UUID>.json, written by the host)."""
        out = []
        try:
            names = [n for n in os.listdir(os.path.join(self.usb, PORTS)) if n.startswith('refused-')
                     and n.endswith('.json')]
        except OSError:
            return out
        now = time.time()
        for n in sorted(names)[:20]:
            r = read_json(os.path.join(self.usb, PORTS, n), {}) or {}
            try:
                import calendar
                age = now - calendar.timegm(time.strptime(str(r.get('at', '')), '%Y-%m-%dT%H:%M:%SZ'))
            except ValueError:
                continue
            uuid = str(r.get('uuid') or '')
            if 0 <= age <= 15 * 60 and not os.path.ismount(os.path.join(self.usb, uuid)):
                out.append({'uuid': uuid[:64], 'fs': str(r.get('fs') or '')[:16], 'at': str(r.get('at'))[:20]})
        return out

    # --- the radio operator's own ICS-309, saved back on a carry stick (31 Oct 2026) ---------------

    LOG_EXT = ('.csv', '.pdf', '.txt', '.tsv')
    OUR_FILES = ('handed-off.csv', 'message times.csv', 'readme.txt')

    @staticmethod
    def _subjects_in(content: str) -> List[str]:
        """The subject line(s) a message file carries (its Save data: Subjectline, Subject, ...)."""
        try:
            data = json.loads(content)
        except ValueError:
            data = None
        out = []
        if isinstance(data, dict):
            for k, v in data.items():
                if str(k).lower() in ('subjectline', 'subject', 'msgsubject', 'subj', 'mailsubject') and str(v).strip():
                    out.append(' '.join(str(v).split())[:200])
        for m in re.finditer(r'(?im)^\s*subject\s*:\s*(.+)$', content if not out else ''):
            out.append(' '.join(m.group(1).split())[:200])
        return out[:3]

    def find_operator_logs(self, stick: Dict) -> int:
        """Copy any Winlink Express log the operator saved on this stick (by its content, any name) into
        <state>/operator309/incoming/, once, with the subject line of each message that went out on the stick.
        The Manager reads it (operator309.py).  The file on the stick is left as it is."""
        top = os.path.join(stick['mount'], TOP)
        if not os.path.isdir(top):
            return 0
        seen = self.op_seen.setdefault(stick['uuid'], {})
        inc = os.path.join(self.state, 'operator309', 'incoming')
        found = 0
        for root, dirs, files in os.walk(top):
            if root[len(top):].count(os.sep) >= 3:
                dirs[:] = []
            if os.path.basename(root) == BATCH_DIR:     # 9 Nov 2026: our own batch files, never an operator's log
                continue
            for name in files:
                low = name.lower()
                if not low.endswith(self.LOG_EXT) or low in self.OUR_FILES or low.startswith('ics-309 page '):
                    continue
                path = os.path.join(root, name)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                sig = (st.st_size, int(st.st_mtime))
                if seen.get(path) == sig or st.st_size > 5 * 1024 * 1024 or st.st_size < 20:
                    continue
                seen[path] = sig
                try:
                    with open(path, 'rb') as f:
                        data = f.read()
                except OSError:
                    continue
                head = data[:4096].decode('latin-1').lower()
                looks = data[:5] == b'%PDF-' or ('time' in head and 'subject' in head and ('from' in head or 'to' in head))
                if not looks:
                    continue
                digest = hashlib.sha256(data).hexdigest()
                key = digest[:16]
                if os.path.exists(os.path.join(inc, key + '.json')):
                    continue
                os.makedirs(inc, exist_ok=True)
                ext = os.path.splitext(low)[1]
                copy = key + ext
                with open(os.path.join(inc, copy + '.tmp'), 'wb') as f:
                    f.write(data)
                os.replace(os.path.join(inc, copy + '.tmp'), os.path.join(inc, copy))
                subjects = {}
                for d in self._on_stick(stick['uuid']):
                    if d.get('kind') == 'batch':           # 9 Nov 2026: sent as one message with its QTC subject
                        if d.get('subject'):
                            subjects[d['id']] = [str(d['subject'])[:200]]
                        continue
                    try:
                        with open(os.path.join(top, d.get('file', '')), encoding='utf-8', errors='replace') as f:
                            subs = self._subjects_in(f.read())
                    except OSError:
                        subs = []
                    if subs:
                        subjects[d['id']] = subs
                write_json(os.path.join(inc, key + '.json'), {
                    'name': os.path.relpath(path, top).replace(os.sep, '/')[:200], 'copy': copy, 'sha256': digest,
                    'bytes': len(data), 'uuid': stick['uuid'], 'label': self.name_of(stick), 'found': utc_now(),
                    'subjects': subjects})
                found += 1
        return found

    def bring_in_replies(self, stick: Dict) -> int:
        """Add any replies the operator left on this stick to Pat's inbox (R&D, Dec 2026).  Add-only: see
        incoming_mail.py.  Returns how many were brought in this pass."""
        if not self.pat_dir:
            return 0
        import incoming_mail
        res = incoming_mail.import_stick(stick['mount'], self.pat_dir, self.pat_call)
        if res['added'] or res['bad']:
            rep = read_json(os.path.join(self.state, 'incoming.json'), {}) or {}
            rep[stick['uuid']] = {'at': utc_now(), 'name': self.name_of(stick), **res}
            write_json(os.path.join(self.state, 'incoming.json'), rep)
        if res['added']:
            print('%s brought in %d repl%s from %s into Pat' % (
                utc_now(), res['added'], 'y' if res['added'] == 1 else 'ies', self.name_of(stick)), flush=True)
        return res['added']

    def once(self) -> None:
        self.take_requests()
        self.check_naming()
        sticks = self.sticks()
        for s in sticks:
            if s['approved']:
                self.rename_old(s)
        mounted = {s['uuid'] for s in sticks}
        now = self.now()
        for uuid in mounted:
            self.gone.pop(uuid, None)
        for uuid in set(self.sessions) | set(self.trips):
            if uuid not in mounted:
                self.gone.setdefault(uuid, now)
        # A stick closed for its name comes back within GRACE seconds: same folder, same trip.
        # (the host writes its answer only after the stick is open again, so "still being named" covers the gap)
        away = {u for u, t in self.gone.items() if now - t < self.GRACE and u in self.naming}
        for uuid in list(self.gone):
            if uuid not in away:
                self.gone.pop(uuid, None)
        for uuid in list(self.sessions):
            if uuid not in mounted and uuid not in away:   # pulled: a new insertion gets a new folder
                self.sessions.pop(uuid, None)
        self.end_trips(mounted | away)
        for s in sticks:                            # 31 Oct: the operator's own ICS-309 coming back
            if s['approved'] and not s['backup'] and s['role'] == 'carry' and s['uuid'] not in self.naming:
                try:
                    if self.find_operator_logs(s):
                        print('%s found the radio operator\'s ICS-309 on %s' % (utc_now(), self.name_of(s)), flush=True)
                except OSError:
                    pass
        if self.pat_dir:                            # Dec 2026 (R&D): replies the operator carried in, into Pat's inbox
            for s in sticks:
                if s['approved'] and not s['backup'] and s['uuid'] not in self.naming:
                    try:
                        self.bring_in_replies(s)
                    except Exception:               # never stops the hand-off
                        pass
        for s in sticks:                            # 12 Nov 2026: boot-stick laptop records riding on the stick
            if s['uuid'] not in self.naming:
                try:
                    self.collect_laptops(s)
                except OSError:
                    pass
        self.synced &= mounted | away               # 19 Nov 2026: a stick pulled and put back is synced again
        for s in sticks:                            # 19 Nov 2026: boot stick logs and sync record
            if s['uuid'] not in self.naming:
                try:
                    if self.collect_stick_logs(s):
                        print('%s collected logs from %s' % (utc_now(), self.name_of(s)), flush=True)
                except OSError:
                    pass
        self.write_pending()
        self.copy_pass()
        try:
            self.install.step(self.sticks(), self.naming, self.still_open)
        except Exception as e:                       # never stops the hand-off
            self.install._finish(False, 'stopped: %s' % e)
        self.write_status()

    # --- boot-stick laptops (12 Nov 2026) ----------------------------------
    # A laptop started from the boot stick never reaches the hub.  It writes a small record of itself
    # (KJ6TTN-boot-stick/laptops/<id>.json) onto every stick it sets up; when one of those sticks is
    # plugged in here, the record is kept (password hash and other settings left out) so the next hub
    # check-in can say which laptops are out there.  Read only: nothing on the stick is changed.

    LAPTOP_FIELDS = ('laptop_id', 'laptop_name', 'laptop_model', 'site', 'location', 'bootstick_version',
                     'next_number', 'set_up_at', 'saved_at', 'stick_label')

    def collect_laptops(self, stick: Dict) -> int:
        src = os.path.join(stick['mount'], 'KJ6TTN-boot-stick', 'laptops')
        if not os.path.isdir(src):
            return 0
        dest = os.path.join(self.state, 'laptops')
        os.makedirs(dest, exist_ok=True)
        kept = 0
        for name in sorted(os.listdir(src))[:200]:
            if not re.match(r'^[0-9a-f]{16}\.json$', name):
                continue
            path = os.path.join(src, name)
            try:
                if os.path.getsize(path) > 20000:
                    continue
            except OSError:
                continue
            rec = read_json(path, {}) or {}
            if not isinstance(rec, dict) or rec.get('laptop_id') != name[:-5]:
                continue
            clean = {}
            for k in self.LAPTOP_FIELDS:
                v = rec.get(k)
                if isinstance(v, bool) or v is None:
                    continue
                if isinstance(v, int):
                    clean[k] = v
                elif isinstance(v, str):
                    clean[k] = re.sub(r'[\x00-\x1f<>]', '', v)[:60]
            old = read_json(os.path.join(dest, name), {}) or {}
            if str(old.get('saved_at', '')) >= str(clean.get('saved_at', '')) and old:
                continue
            write_json(os.path.join(dest, name), clean)
            kept += 1
        return kept

    # --- logs and sync record on boot sticks (19 Nov 2026) --------------------
    # A boot stick stays in its laptop and keeps the laptop's log (KJ6TTN-boot-stick/logs/, written by the boot
    # stick's kj6ttn-sticklog).  Plugged into a station, this copies each new or changed log into
    # sticklogs/<stick>/ (read back and compared), notes it in the stick's logs/collected.txt (so the laptop clears
    # collected logs first when its folder fills), and once per plug-in adds one line to the stick's sync.txt:
    # which station, when, what it took, whether it has gone to the hub.  Earlier lines, from any station, are read
    # (each carries a short check value) and kept for the Manager and the hub, so a stick turning up at another
    # station shows where it has been.  No message contents: logs and counts only.  The forms program sends the
    # collected logs to the hub at its next check-in (hub_client), and records what went in hub/sticklogs-sent.json.

    LOG_DIR = os.path.join('KJ6TTN-boot-stick', 'logs')
    SYNC_FILE = os.path.join('KJ6TTN-boot-stick', 'sync.txt')
    LOG_NAME = re.compile(r'^[A-Za-z0-9_-]{1,40}-\d{8}-\d{4}\.txt$')
    LOG_MAX = int(os.getenv('HANDOFF_LOG_MAX_MB', '25')) * MB          # a bigger file is left on the stick
    LOG_PER_PASS = 50
    COLLECT_LOGS = os.getenv('HANDOFF_COLLECT_LOGS', '1') != '0'     # off on the boot stick laptop itself

    @staticmethod
    def sync_check(text: str) -> str:
        return hashlib.sha256(text.encode('utf-8')).hexdigest()[:8]

    @classmethod
    def read_sync(cls, mount: str) -> List[Dict]:
        """The stick's sync.txt lines, newest last: [{'line', 'ok', 'at', 'station', ...}] (at most the last 500)."""
        try:
            with open(os.path.join(mount, cls.SYNC_FILE), encoding='utf-8', errors='replace') as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                f.seek(max(0, size - 200000))
                lines = f.read().splitlines()[-500:]
        except OSError:
            return []
        out = []
        for raw in lines:
            raw = raw.strip()
            if not raw or raw.startswith('#'):
                continue
            body, _, check = raw.rpartition(' | check ')
            rec = {'line': re.sub(r'[\x00-\x1f<>]', '', raw)[:400], 'ok': bool(body) and cls.sync_check(body) == check.strip()}
            for part in body.split(' | '):
                k, _, v = part.partition(' ')
                if k in ('at', 'station', 'id', 'version', 'logs', 'hub', 'messages', 'stick'):
                    rec[k] = v.strip()[:120]
            out.append(rec)
        return out

    def _hub_sent(self) -> Dict:
        d = read_json(os.path.join(os.path.dirname(self.state), 'hub', 'sticklogs-sent.json'), {}) or {}
        return d if isinstance(d, dict) else {}

    def _stick_key(self, stick: Dict) -> str:
        return stick.get('stick_id') or ('u-' + stick['uuid'])

    def collect_stick_logs(self, stick: Dict) -> int:
        """Copy new logs off a stick; once per plug-in write its sync line.  Returns how many logs were copied."""
        if not self.COLLECT_LOGS or not (stick.get('boot') or stick.get('approved')) or stick.get('backup'):
            return 0
        src = os.path.join(stick['mount'], self.LOG_DIR)
        has_logs = os.path.isdir(src)
        if not has_logs and not os.path.isfile(os.path.join(stick['mount'], self.SYNC_FILE)):
            return 0
        key = self._stick_key(stick)
        dest = os.path.join(self.state, 'sticklogs', key)
        os.makedirs(dest, exist_ok=True)
        index = read_json(os.path.join(dest, 'index.json'), {}) or {}
        files = index.get('files') if isinstance(index.get('files'), dict) else {}
        copied: List[str] = []
        names = sorted(os.listdir(src)) if has_logs else []
        for name in names:
            if len(copied) >= self.LOG_PER_PASS:
                break
            if not self.LOG_NAME.match(name):
                continue
            path = os.path.join(src, name)
            try:
                if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > self.LOG_MAX:
                    continue
                with open(path, 'rb') as f:
                    data = f.read(self.LOG_MAX + 1)
            except OSError:
                continue
            digest = hashlib.sha256(data).hexdigest()
            if (files.get(name) or {}).get('sha256') == digest:
                continue
            out = os.path.join(dest, name)
            try:
                with open(out + '.part', 'wb') as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(out + '.part', out)
                with open(out, 'rb') as f:
                    if hashlib.sha256(f.read()).hexdigest() != digest:
                        continue
            except OSError as e:
                self._error('Could not keep log %s from %s (%s).' % (name, self.name_of(stick), e), stick['uuid'])
                continue
            files[name] = {'sha256': digest, 'bytes': len(data), 'collected': utc_now(), 'uuid': stick['uuid']}
            copied.append(name)
        if copied:
            try:      # the laptop clears collected logs first when its log folder fills up
                with open(os.path.join(src, 'collected.txt'), 'a', encoding='utf-8') as f:
                    for name in copied:
                        f.write('%s %d %s\n' % (name, files[name]['bytes'], files[name]['sha256']))
                    f.flush()
                    os.fsync(f.fileno())
            except OSError:
                pass
        history = self.read_sync(stick['mount'])
        index.update(files=files, stick=key, stick_id=stick.get('stick_id') or '', uuid=stick['uuid'],
                     label=self.name_of(stick), boot=bool(stick.get('boot')), seen=utc_now(), sync=history[-50:])
        if stick['uuid'] not in self.synced:
            self.synced.add(stick['uuid'])
            line = self.write_sync(stick, files, copied)
            if line:
                index['sync'] = (history + [{'line': line, 'ok': True, 'mine': True}])[-50:]
                index['last_sync_here'] = utc_now()
        write_json(os.path.join(dest, 'index.json'), index)
        return len(copied)

    def write_sync(self, stick: Dict, files: Dict, copied: List[str]) -> str:
        """Add this station's line to the stick's sync.txt.  Returns the line, or '' when it could not be written."""
        info = self.info()
        sent = self._hub_sent().get(self._stick_key(stick)) or {}
        waiting = [n for n, r in files.items() if (sent.get(n) or '') != r.get('sha256')]
        messages = 0
        top = os.path.join(stick['mount'], COPY_TOP)
        for folder, _dirs, names in os.walk(top):
            messages += sum(1 for n in names if n.endswith('.txt') and not n.startswith('.'))
            if messages > 100000:
                break
        clean = lambda v: re.sub(r'[|\x00-\x1f]', '', str(v or ''))[:60]
        body = ' | '.join([
            'at %s' % utc_now(),
            'station %s' % (clean(info.get('server_name') or info.get('short')) or 'station'),
            # 22 Nov 2026 (finding B): a short fingerprint of the id, never the id itself (it would let anyone copy a tag)
            'id %s' % (hashlib.sha256(str(info.get('server_id')).encode()).hexdigest()[:8] if info.get('server_id') else '-'),
            'version %s' % (clean(info.get('program_version')) or '-'),
            'stick %s' % (clean(stick.get('stick_id')) or clean(stick['uuid'])),
            'logs %d new, %d kept here' % (len(copied), len(files)),
            'hub %s' % ('pending %d' % len(waiting) if waiting else 'sent'),
            'messages %d on stick' % messages])
        line = '%s | check %s' % (body, self.sync_check(body))
        path = os.path.join(stick['mount'], self.SYNC_FILE)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            new = not os.path.exists(path)
            with open(path, 'a', encoding='utf-8') as f:
                if new:
                    f.write('# KJ6TTN sync record: one line each time a station collected from this stick. '
                            'Lines are only ever added. No message contents.\n')
                f.write(line + '\n')
                f.flush()
                os.fsync(f.fileno())
            return line
        except OSError as e:
            self._error('Could not write the sync record on %s (%s).' % (self.name_of(stick), e), stick['uuid'])
            return ''

    # --- copy of every message (2026-10-25) ---------------------------------

    def _load_manifest(self) -> Dict:
        path = os.path.join(self.copy_dir, 'manifest.json')
        try:
            m = os.path.getmtime(path)
        except OSError:
            self.manifest, self.manifest_mtime = {}, None
            return self.manifest
        if m != self.manifest_mtime:
            data = read_json(path, {})
            if isinstance(data, dict):
                self.manifest, self.manifest_mtime = data, m
                self.handoff_on = bool(data.get('handoff'))
                self.dirty |= set(self.cstate) | self.copy_mounted     # times may have changed: lists written again
        return self.manifest

    def _cstate(self, uuid: str) -> Dict:
        if uuid not in self.cstate:
            st = read_json(os.path.join(self.copy_dir, 'sticks', uuid + '.json'), {}) or {}
            st.setdefault('items', {})
            subs: Dict[str, int] = {}
            for rec in st['items'].values():
                subs[rec.get('sub', '')] = subs.get(rec.get('sub', ''), 0) + 1
            st['subs'] = subs
            self.cstate[uuid] = st
        return self.cstate[uuid]

    def _save_cstate(self, uuid: str) -> None:
        st = self.cstate.get(uuid)
        if st is not None:
            write_json(os.path.join(self.copy_dir, 'sticks', uuid + '.json'), {'items': st['items']})

    def _content(self, item_id: str) -> Optional[str]:
        d = read_json(os.path.join(self.copy_dir, 'items', item_id + '.json'))
        return d.get('content') if isinstance(d, dict) and d.get('content') is not None else None

    @staticmethod
    def _pick_sub(st: Dict, day: str) -> str:
        n = 1
        while True:
            sub = day if n == 1 else '%s (%d)' % (day, n)
            if st['subs'].get(sub, 0) < PER_FOLDER:
                st['subs'][sub] = st['subs'].get(sub, 0) + 1
                return sub
            n += 1

    def _put_file(self, path: str, data: bytes) -> bool:
        tmp = os.path.join(os.path.dirname(path), '.%s.part' % hashlib.sha1(path.encode('utf-8')).hexdigest()[:10])
        with open(tmp, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        _fsync_dir(os.path.dirname(path))
        return self._same(path, data)

    def _copy_write(self, stick: Dict, st: Dict, item: Dict, rec: Optional[Dict]) -> bool:
        content = self._content(item['id'])
        if content is None:
            return False
        data = content.encode('utf-8')
        digest = hashlib.sha1(data).hexdigest()
        place = item.get('place') if item.get('place') in PLACE_DIR else 'active'
        sub = rec['sub'] if rec else self._pick_sub(st, str(item.get('day') or 'undated'))
        folder = os.path.join(stick['mount'], COPY_TOP, PLACE_DIR[place], sub)
        os.makedirs(folder, exist_ok=True)
        if rec:                                   # an edited message: keep the old file, renamed
            old = os.path.join(stick['mount'], rec['file'])
            if os.path.exists(old):
                stem = os.path.basename(old)[:-4]
                n, target = 2, os.path.join(os.path.dirname(old), '%s - REPLACED %s.txt' % (stem, utc_now()[11:16].replace(':', '') + 'Z'))
                while os.path.exists(target):
                    target = os.path.join(os.path.dirname(old), '%s - REPLACED %s (%d).txt' % (stem, utc_now()[11:16].replace(':', '') + 'Z', n))
                    n += 1
                os.replace(old, target)
        path = self._write_one(stick, folder, {'id': 'c-' + item['id'], 'name': item.get('name') or item['id'],
                                               'content': content})
        if path is None:
            return False
        st['items'][item['id']] = {'digest': digest, 'sub': sub, 'place': place,
                                   'file': os.path.relpath(path, stick['mount']).replace(os.sep, '/')}
        return True

    def _copy_move(self, stick: Dict, st: Dict, item: Dict, rec: Dict) -> bool:
        place = item.get('place') if item.get('place') in PLACE_DIR else 'active'
        old = os.path.join(stick['mount'], rec['file'])
        if not os.path.exists(old):
            del st['items'][item['id']]
            st['subs'][rec.get('sub', '')] = max(0, st['subs'].get(rec.get('sub', ''), 1) - 1)
            return self._copy_write(stick, st, item, None)
        folder = os.path.join(stick['mount'], COPY_TOP, PLACE_DIR[place], rec['sub'])
        os.makedirs(folder, exist_ok=True)
        base = os.path.basename(old)
        target, n = os.path.join(folder, base), 2
        while os.path.exists(target):
            target = os.path.join(folder, '%s (%d).txt' % (base[:-4], n))
            n += 1
        os.replace(old, target)
        _fsync_dir(folder)
        _fsync_dir(os.path.dirname(old))
        rec.update(place=place, file=os.path.relpath(target, stick['mount']).replace(os.sep, '/'))
        return True

    def _copy_sync(self, stick: Dict, man: Dict) -> int:
        st = self._cstate(stick['uuid'])
        ops = pending = failed = 0
        for item in man.get('items') or []:
            if not isinstance(item, dict) or not SAFE_ID.match(str(item.get('id', ''))):
                continue
            rec = st['items'].get(item['id'])
            write = rec is None or rec.get('digest') != item.get('digest')
            move = not write and rec.get('place') != item.get('place')
            if not (write or move):
                continue
            if ops >= COPY_CHUNK:
                pending += 1
                continue
            ops += 1
            ok = self._copy_write(stick, st, item, rec) if write else self._copy_move(stick, st, item, rec)
            if not ok:
                failed += 1
                pending += 1
                if failed >= 3:                    # a stick that keeps failing: stop for this pass
                    break
        self.cpending[stick['uuid']] = pending
        if ops:
            self.dirty.add(stick['uuid'])
            self._save_cstate(stick['uuid'])
            self.last_write[stick['uuid']] = utc_now()
        return ops

    def _copy_check(self, stick: Dict) -> None:
        """Read back the next part of the stick; a missing or changed file is written again."""
        uuid = stick['uuid']
        if not self.still_open(stick):
            return
        st = self._cstate(uuid)
        chk = self.ccheck.get(uuid)
        if not chk or chk.get('done'):
            chk = {'started': utc_now(), 'ids': sorted(st['items']), 'pos': 0, 'ok': 0, 'fixed': 0, 'failed': 0,
                   'problems': [], 'done': False}
            self.ccheck[uuid] = chk
        ids = chk['ids']
        end = min(len(ids), chk['pos'] + CHECK_CHUNK)
        changed = False
        for item_id in ids[chk['pos']:end]:
            rec = st['items'].get(item_id)
            if rec is None:
                continue
            path = os.path.join(stick['mount'], rec['file'])
            try:
                with open(path, 'rb') as f:
                    good = hashlib.sha1(f.read()).hexdigest() == rec['digest']
            except OSError:
                good = False
            if good:
                chk['ok'] += 1
                continue
            content = self._content(item_id)
            fixed = False
            if content is not None and hashlib.sha1(content.encode('utf-8')).hexdigest() == rec['digest']:
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    fixed = self._put_file(path, content.encode('utf-8'))
                except OSError:
                    fixed = False
            else:                                  # the server has a newer version: the next pass writes it
                del st['items'][item_id]
                fixed = True
            changed = True
            if fixed:
                chk['fixed'] += 1
                chk['problems'] = (chk['problems'] + ['%s was missing or changed: written again' % rec['file']])[-10:]
            else:
                chk['failed'] += 1
                chk['problems'] = (chk['problems'] + ['%s could not be written again' % rec['file']])[-10:]
        chk['pos'] = end
        if end >= len(ids):
            chk.update(done=True, at=utc_now(), expected=len(ids))
            chk.pop('ids', None)
            self.dirty.add(uuid)
        if changed:
            self._save_cstate(uuid)

    def copy_pass(self) -> None:
        man = self._load_manifest()
        sticks = self.copy_sticks()
        mounted = {s['uuid'] for s in sticks}
        for uuid in list(self.copy_mounted - mounted):        # pulled out: an unfinished check stops
            chk = self.ccheck.get(uuid)
            if chk and not chk.get('done'):
                self.ccheck[uuid] = {'done': True, 'interrupted': True, 'at': utc_now(), 'ok': chk.get('ok', 0),
                                     'fixed': chk.get('fixed', 0), 'failed': chk.get('failed', 0), 'problems': chk.get('problems', [])}
        if not man.get('on'):
            self.copy_mounted &= mounted             # a stick put in while the copy is off counts as new later
            return
        new = mounted - self.copy_mounted
        self.copy_mounted = mounted
        for stick in sticks:
            uuid = stick['uuid']
            if uuid in new:
                self.check_wanted.add(uuid)          # every time a stick goes in, the whole stick is checked
            if not stick['writable']:
                self._error('Copy stick %s cannot be written (locked, read-only, or damaged). Messages are not '
                            'being copied to it.' % (stick['number'] or uuid), uuid)
                continue
            fd = self.hold(stick)
            try:
                if not self.still_open(stick):
                    continue
                ops = self._copy_sync(stick, man)
                if stick.get('role') == 'carry':
                    # Review 2026-10-28: writing the safety copy is writing too: no "OK to pull" meanwhile.
                    self._busy(uuid if (ops or self.cpending.get(uuid, 0)) else '')
                if self.cpending.get(uuid, 0) == 0:
                    chk = self.ccheck.get(uuid)
                    if uuid in self.check_wanted and (not chk or chk.get('done')):
                        self.check_wanted.discard(uuid)
                        self.ccheck[uuid] = {}
                        self._copy_check(stick)
                    elif chk and not chk.get('done'):
                        self._copy_check(stick)
                now = self.now()
                busy = self.cpending.get(uuid, 0) or not (self.ccheck.get(uuid) or {}).get('done', True)
                if uuid in self.dirty and (not busy or now - self.last_index.get(uuid, 0) >= INDEX_EVERY):
                    self.write_copy_index(stick, man)
                    self.dirty.discard(uuid)
                    self.last_index[uuid] = now
            except OSError as e:
                self._error('Copying to stick %s failed (%s). The server is not affected; copying starts again '
                            'by itself once the stick works.' % (stick['number'] or uuid, e), uuid)
            finally:
                self.release(fd)

    def write_copy_index(self, stick: Dict, man: Dict) -> None:
        if not self.still_open(stick):
            return
        st = self._cstate(stick['uuid'])
        top = os.path.join(stick['mount'], COPY_TOP)
        os.makedirs(top, exist_ok=True)
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator='\r\n')
        w.writerow(['Message number', 'Form', 'Filed (UTC)', 'Status', 'Details', 'File'])
        counts = {p: 0 for p in PLACE_DIR}
        nums = []
        for item in man.get('items') or []:
            rec = st['items'].get(item.get('id'))
            if not rec:
                continue
            counts[rec.get('place', 'active')] = counts.get(rec.get('place', 'active'), 0) + 1
            if item.get('seq') is not None:
                nums.append(int(item['seq']))
            w.writerow([item.get('seq') if item.get('seq') is not None else '', item.get('form', ''),
                        str(item.get('filed', ''))[:16].replace('T', ' '), PLACE_WORD.get(rec.get('place'), ''),
                        item.get('where', ''), rec['file'][len(COPY_TOP) + 1:]])
        self._put(os.path.join(top, 'messages.csv'), buf.getvalue())
        self.write_keep_309(stick, man, top)
        self.put_forms(top)
        self._put(os.path.join(top, 'README.txt'), copy_readme(stick, counts, sorted(nums),
                                                                read_json(os.path.join(self.state, 'info.json'), {}) or {},
                                                                self.ccheck.get(stick['uuid']) or {}))
        _fsync_dir(top)


    def write_keep_309(self, stick: Dict, man: Dict, top: str) -> None:
        """The site's running ICS-309 for the whole event, and the list with every time (keep sticks)."""
        info = self.info()
        st = self._cstate(stick['uuid'])
        times = man.get('times') if isinstance(man.get('times'), dict) else {}
        items = []
        for i in man.get('items') or []:
            if isinstance(i, dict) and st['items'].get(i.get('id')):
                t = times.get(i['id']) if isinstance(times.get(i['id']), dict) else {}
                items.append(dict(i, **{k: t.get(k, '') for k in ('left', 'sent', 'sent_by', 'confirmed', 'sender')},
                                  file=st['items'][i['id']].get('file', '')))
        folder = os.path.join(top, 'ICS-309')
        os.makedirs(folder, exist_ok=True)
        header = {'task_name': info.get('task_name') or info.get('site') or '', 'prepared': stick_files.short_time(utc_now())}
        pages = stick_files.pages(stick_files.keep_rows(items, info.get('from_id') or info.get('short') or ''))
        keep = {'ICS-309 page %d of %d.txt' % (n, len(pages)) for n in range(1, len(pages) + 1)}
        for old in os.listdir(folder):
            if old.startswith('ICS-309 page ') and old.endswith('.txt') and old not in keep:
                try:
                    os.remove(os.path.join(folder, old))
                except OSError:
                    pass
        for n, page in enumerate(pages, 1):
            self._put(os.path.join(folder, 'ICS-309 page %d of %d.txt' % (n, len(pages))), stick_files.ics309_save(page, header))
        self._put(os.path.join(top, 'Message times.csv'), stick_files.list_csv(items))
        _fsync_dir(folder)


def readme(stick: Dict, rows: List[Dict], info: Dict) -> str:
    batches = [d for d in rows if d.get('kind') == 'batch']
    seqs = sorted(int(d['seq']) for d in rows if str(d.get('seq') or '').isdigit())
    forms = [d for d in rows if not d.get('seq') and d.get('kind') != 'batch']
    lines = [
        'KJ6TTN HAND-OFF STICK %s' % (stick.get('label') or stick.get('number') or ''),
        '=' * 40,
        'Take this stick to the radio operator with its HAND-OFF SLIP (in each dated folder).'
        if stick.get('role') == 'carry' else '',
        'Station: %s   %s' % (info.get('station', ''), info.get('place', '')),
        'Updated: %s UTC' % utc_now()[:16].replace('T', ' '),
        'Winlink standard forms on the server: version %s' % (info.get('forms_version') or 'unknown'),
        ('The forms that made these files are on this stick too: %s. If a form does not fill when you'
         ' press Load, unzip it into a new folder inside Winlink Express\'s Global Folders\\Templates folder'
         ' and open the form from there.' % info.get('forms_zip')) if info.get('forms_zip') else '',
        '',
    ]
    if seqs:
        lines.append('This stick holds public welfare messages %d to %d (%d message%s).'
                     % (seqs[0], seqs[-1], len(seqs), '' if len(seqs) == 1 else 's'))
        missing = sorted(set(range(seqs[0], seqs[-1] + 1)) - set(seqs))
        if missing:
            lines.append('Numbers in that range NOT on this stick (on another stick, or sent another way): %s'
                         % ', '.join(str(n) for n in missing[:50]))
    lines.append('It also holds %d served-agency form%s.' % (len(forms), '' if len(forms) == 1 else 's'))
    if batches:
        n = sum(len(d.get('numbers') or []) for d in batches)
        lines.append('And %d RRI batch file%s holding %d public welfare radiogram%s (folder "%s"; see BATCH FILES below).'
                     % (len(batches), '' if len(batches) == 1 else 's', n, '' if n == 1 else 's', BATCH_DIR))
    lines += [
        'The full list is in handed-off.csv.',
        ('KJ6TTN-messages (if on this stick) is the station\'s SAFETY COPY: do NOT send from it. Send only'
         ' what is in this KJ6TTN-handoff folder.') if os.path.isdir(os.path.join(stick.get('mount', ''), COPY_TOP)) else '',
        'Each dated folder is one trip: HAND-OFF SLIP.html (open in a web browser, print, sign),',
        'ICS-309 page N of M.txt (Winlink Express: the standard ICS 309 form, press Load, pick the file;',
        'fill in your name and call sign and each Time as you send) and Message list.csv.',
        '',
        'WHAT THE RADIO OPERATOR DOES',
        '1. In Winlink Express: Message > New Message > Select Template > Standard Templates,',
        '   then the form named at the start of the file name (same form, ideally the same',
        '   version as above; the form fills its boxes by name).',
        '2. In the form, press LOAD (load data from file) and pick the .txt file.',
        '   Check the boxes. The date and time keep what was filed.',
        '3. Press SUBMIT and Post to Outbox to the address the message was filled in with:',
        '   public welfare radiograms: the SEND TO shown below (it is also in the radiogram);',
        '   served-agency forms: the address the sender wrote on the form.',
        '   Then send as usual.',
        '4. SAVE YOUR ICS-309 BACK ONTO THIS STICK (please; it tells the shelter what went out).',
        '   No typing: in Winlink Express, Message > Generate Form 309 Communications Log:',
        '     - tick the mailbox(es) you sent from (Sent, or your own folder for this event);',
        '     - tick "Limit start date/time" and "Limit end date/time" around this trip, so your',
        '       other mail stays off the stick;',
        '     - fill in Operator name and Station ID (your call sign);',
        '     - press "Generate CSV File" (best), or "Generate 309 PDF", and save it into this',
        '       stick\'s KJ6TTN-handoff folder (any name).',
        '   When the stick goes back into the shelter\'s server, it reads that file and marks each of',
        '   its messages "sent by radio", with your time. Only the lines for its own messages are used.',
        '   No time for it? That is fine: the shelter marks them sent from the signed slip.',
        '5. When every file is sent, DELETE the message files from this stick: they hold names,',
        '   phone numbers and addresses. Leave your ICS-309 file for the shelter.',
        '',
        'These messages have NOT been sent by radio from the site. Nobody else is sending them.',
        '',
    ]
    if batches:
        lines += batch_readme(batches)
    lines += [
        'FILES (written UTC / message number / send to / file)',
    ]
    for d in rows:
        lines.append('%s  %-6s  %-12s  %s' % (d.get('at', '')[:16].replace('T', ' '), d.get('seq') or stick_files.batch_numbers(d) or '-',
                                              d.get('send_to') or '(on the form)', d.get('file', '')))
    lines += ['']
    return '\r\n'.join(lines)


def batch_readme(batches: List[Dict]) -> List[str]:
    """9 Nov 2026 : how the ham sends an RRI batch file, and the To / Subject / body for each one.

    A batch file is NOT loaded into a form. It goes out as ONE Winlink message with the file attached,
    exactly as RRI's Radiogram Batch Loader builds it (same subject and body), so either way works."""
    lines = [
        'BATCH FILES (folder "%s" in each dated folder)' % BATCH_DIR,
        'Each .txt file in that folder is ONE batch of public welfare radiograms (RRI batch format).',
        'Do NOT open it in a form and do NOT press Load: send each file as it is, attached to one message.',
        'Either way below sends the same thing; check your comm plan for which RRI hub address to use.',
        '',
        'A. Attach it yourself:',
        '   1. Winlink Express: Message > New Message (a plain message, no template).',
        '   2. To: the RRI hub or tactical address for batch traffic in your comm plan.',
        '   3. Subject and body: type them exactly as listed for that file below.',
        '   4. Attachments: add the batch .txt file from this stick. Do not change the file.',
        '   5. Post to Outbox and send as usual. One message per batch file.',
        'B. Or use RRI\'s Radiogram Batch Loader (if your station has it in Global Templates):',
        '   pick the hub address, load the batch file; it fills in the same subject and body.',
        '',
        'Please let the hub know batches are on the way (how many files, the message numbers, the time).',
        'Your ICS-309 (step 4 of WHAT THE RADIO OPERATOR DOES): one line per batch file, one Winlink message each.',
        '',
    ]
    for d in batches:
        body = str(d.get('body') or '').replace('\r\n', '\n').split('\n')
        lines += [
            'File:     %s' % (d.get('file') or ''),
            'Messages: %s (%s radiogram%s, precedence %s)' % (
                stick_files.batch_numbers(d) or '?', d.get('count') or len(d.get('numbers') or []),
                '' if (d.get('count') or len(d.get('numbers') or [])) == 1 else 's', d.get('precedence') or '?'),
            'Subject:  %s' % (d.get('subject') or ''),
            'Body:',
        ] + ['   %s' % b for b in body] + ['']
    return lines


def copy_readme(stick: Dict, counts: Dict, nums: List[int], info: Dict, check: Dict) -> str:
    total = sum(counts.values())
    lines = [
        'KJ6TTN MESSAGE COPY - STICK %s' % (stick.get('label') or stick.get('number') or ''),
        '=' * 40,
        ('SAFETY COPY ONLY: do NOT send from this folder. The messages to send are in KJ6TTN-handoff.'
         if stick.get('role') == 'carry' else ''),
        'Station: %s   %s' % (info.get('station', ''), info.get('place', '')),
        'Updated: %s UTC (all dates and times on this stick are UTC)' % utc_now()[:16].replace('T', ' '),
        'Winlink standard forms on the server: version %s' % (info.get('forms_version') or 'unknown'),
        ('The forms that made these files are on this stick too: %s. If a form does not fill when you'
         ' press Load, unzip it into a new folder inside Winlink Express\'s Global Folders\\Templates folder'
         ' and open the form from there.' % info.get('forms_zip')) if info.get('forms_zip') else '',
        '',
        'This stick is the station\'s COPY of every message it handled: %d message%s.' % (total, '' if total == 1 else 's'),
        '  Waiting to send:      %d   (still at the station, not gone yet)' % counts.get('active', 0),
        '  Collected:            %d   (collected over Winlink, or downloaded by hand)' % counts.get('collected', 0),
        '  Not sent (deleted):   %d   (deleted or dropped by an operator, with the reason in messages.csv)' % counts.get('not_sent', 0),
    ]
    if nums:
        lines.append('Message numbers %d to %d.' % (nums[0], nums[-1]))
    if check.get('done') and check.get('at'):
        lines.append('Last full check: %s UTC, %d file%s read back OK%s.' % (
            str(check['at'])[:16].replace('T', ' '), check.get('ok', 0), '' if check.get('ok', 0) == 1 else 's',
            (', %d written again' % check['fixed']) if check.get('fixed') else ''))
    lines += [
        '',
        'The messages were sent the usual way (Winlink, by the station). This copy is for safety:',
        'if the server is lost, every message can be sent from another computer.',
        '',
        'TO SEND ONE FROM ANOTHER COMPUTER (Winlink Express)',
        '1. Message > New Message > Select Template > Standard Templates, then the form named in the',
        '   file name (same form, ideally the same version as above; the form fills its boxes by name).',
        '2. In the form, press LOAD (load data from file) and pick the .txt file.',
        '3. Check the boxes, press SUBMIT, Post to Outbox, and send as usual.',
        '',
        'File names: message number - form and version - time filed (UTC) - who sent it.',
        'Search by name or number in File Explorer; sorted by name they run oldest to newest.',
        'A file ending "REPLACED hhmmZ" is an older version of a message an operator changed.',
        'messages.csv lists every message, its status and its file. "Message times.csv" adds when each was',
        'filed, left the site, was sent by radio and confirmed. ICS-309/ holds the running ICS-309 for the',
        'whole event (Winlink Express: the standard ICS 309 form, press Load, pick a page).',
        '',
        'Do not delete files from this stick: the station puts back anything missing the next time the',
        'stick is plugged in. It holds names, phone numbers and addresses: keep it safe, and wipe it',
        'only when the event is closed out.',
        '',
    ]
    return '\r\n'.join(lines)


def main():
    state = os.getenv('HANDOFF_STATE_DIR', '/app/submissions/manager/handoff')
    usb = os.getenv('HANDOFF_USB_ROOT', '/usb')
    every = float(os.getenv('HANDOFF_EVERY_SECONDS', '3'))
    helper = Helper(state, usb, ctrl_dir=os.getenv('HANDOFF_USB_CTRL', '/app/submissions/manager/usb'))
    print('%s USB hand-off helper started (sticks under %s)' % (utc_now(), usb), flush=True)
    while True:
        try:
            helper.once()
        except Exception as e:                       # keep going: report, try again
            helper._error('Helper problem: %s' % e)
            print('%s problem: %s' % (utc_now(), e), file=sys.stderr, flush=True)
        time.sleep(every)


if __name__ == '__main__':
    main()
