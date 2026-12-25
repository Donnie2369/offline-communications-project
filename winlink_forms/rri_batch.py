"""Batched RRI welfare traffic: public intake, batch building, radio pickup.

The flow this replaces is one radiogram per Winlink Express message: open a
message pane, open the Welfare Radiogram form, import a file, post to outbox,
repeat.  Here the public files messages into a queue and the queue is packed
into BPQ batch files, one folder per destination region.  Nobody retypes
anything and nobody has to be present at the moment a message is filed.

What happens to the files next is ``RRI_DELIVERY``:

  ``folder``  they stay in the outbox folder.  Nothing is sent anywhere; a
              person, a thumb drive or a file share takes it from there.
              The default, and the place to start.
  ``batch``   the same files, plus a pickup API for ``tools/rri_agent.py``.
  ``smtp``    no files: each message is handed to a BPQ mail server instead.

Surfaces:

  ``/rri/send``      public intake.  No login.  One message per submission --
                     the person filing it should not have to think about
                     batches, regions or postal routing.
  ``/rri/console``   the duty operator's view of the queue: what is waiting,
                     what could not be routed, what is in the outbox.  Login
                     required.
  ``/rri/api/...``   the radio laptop's pickup API.  ``batch`` mode only.

Batch files are grouped by precedence, never mixing two in one file (Steve,
NTS: regions may be mixed, precedences kept apart; his batch loader reads the
precedence of the whole file from its first message).  Inside a file the
messages are sorted by region, then state, so the file reads in order.

A full batch file (the batch size chosen on the manager page, 10 to 100) is
built as soon as a precedence group reaches it.  A partial file is built only
when an operator presses Build: nothing is built on a timer.  The background
pass every ``RRI_TICK_SECONDS`` still runs, for the outbox bookkeeping and the
Winlink handoff.
"""

import delivery_note
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone, timedelta
from functools import wraps
from typing import Dict, List, Optional, Tuple

from flask import (Blueprint, Response, abort, current_app, flash, jsonify,
                   redirect, render_template, request, session, url_for)

import rri_bpq
import rri_radiogram as rg
import rri_routing as routing
from rri_store import BATCHED, PENDING, REVIEW, OutboxMissing, Store, new_id


rri_batch_bp = Blueprint('rri_batch', __name__)

# Times on the console in UTC or local time (2026-10-18): the filters live in agency_queue.py; registered
# here too so the console also works where only this blueprint is used.
def _register_time_filters(state):
    import agency_queue
    for name, fn in (('ktime', agency_queue.ktime), ('kiso', agency_queue.kiso), ('kplain', agency_queue.kplain)):
        state.app.jinja_env.filters.setdefault(name, fn)


rri_batch_bp.record_once(_register_time_filters)

DELIVERY_MODES = ('folder', 'batch', 'smtp')

DEFAULTS = {
    # How traffic leaves this server; see the module docstring.
    'RRI_DELIVERY': 'folder',
    'RRI_BPQ_SMTP_HOST': '127.0.0.1',
    'RRI_BPQ_SMTP_PORT': 25,
    'RRI_BPQ_SMTP_USER': '',
    'RRI_BPQ_SMTP_PASSWORD': '',
    'RRI_BPQ_FROM': '',
    'RRI_DATA_ROOT': 'submissions/rri',
    # Where batch files are written. It holds nothing else, so it can be handed
    # over or shared as it stands. Defaults to <RRI_DATA_ROOT>/outbox.
    'RRI_OUTBOX_DIR': '',
    'RRI_STATION_CALL': '',
    'RRI_ORIGIN_PLACE': '',
    'RRI_PRECEDENCE': 'W',
    # Messages in a full batch file, unless the manager page says otherwise.
    'RRI_BATCH_MAX': 10,
    # Always split by precedence first. 'region' or 'state' split further.
    'RRI_BATCH_GROUP_BY': 'precedence',   # precedence | region | state
    'RRI_AGENT_TOKEN': '',
    'RRI_MAX_GROUPS': 25,
    # How long the radio station may go without collecting before the console
    # says so. Only raised when there is traffic actually waiting.
    'RRI_CHECKIN_STALE_MIN': 60,
    # Seconds between background passes. 0 turns them off.
    'RRI_TICK_SECONDS': 60,
}


def _unquote(value) -> str:
    """Strip whitespace and one layer of stray quotes.

    Compose passes quotes through literally in the list form of
    ``environment:`` -- ``- RRI_STATION_CALL="KJ6TTN"`` arrives with the quotes
    on -- and a quote is not a legal character anywhere in a radiogram.
    """
    value = str(value or '').strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
        value = value[1:-1].strip()
    return value


def configure(app) -> None:
    """Fill in this blueprint's config from the environment.

    Callsign and place of origin fall back to the PAT settings the rest of the
    app already uses, so a station that is only running one of the two flows
    does not have to configure both.
    """
    for key, default in DEFAULTS.items():
        raw = _unquote(os.getenv(key, ''))
        if raw == '':
            app.config.setdefault(key, default)
        elif isinstance(default, int):
            app.config[key] = int(raw)
        else:
            app.config[key] = raw

    if app.config['RRI_DELIVERY'] not in DELIVERY_MODES:
        raise RuntimeError(
            f"RRI_DELIVERY must be one of {', '.join(DELIVERY_MODES)}, "
            f"not {app.config['RRI_DELIVERY']!r}")

    if not app.config.get('RRI_OUTBOX_DIR'):
        app.config['RRI_OUTBOX_DIR'] = os.path.join(app.config['RRI_DATA_ROOT'], 'outbox')
    if app.config['RRI_DELIVERY'] != 'smtp':
        # Made here, once, so that a folder which later vanishes is noticed
        # rather than quietly recreated.
        os.makedirs(app.config['RRI_OUTBOX_DIR'], exist_ok=True)

    if not app.config.get('RRI_STATION_CALL'):
        app.config['RRI_STATION_CALL'] = _unquote(app.config.get('PAT_DEFAULT_SENDER', ''))
    if not app.config.get('RRI_ORIGIN_PLACE'):
        app.config['RRI_ORIGIN_PLACE'] = _unquote(app.config.get('PAT_ORIGIN_PLACE', ''))

    if not app.config.get('RRI_STATION_CALL'):
        app.logger.warning(
            'RRI_STATION_CALL is not set: messages are filed with NOCALL as the station of '
            'origin, for the radio operator who sends them to replace. Set RRI_STATION_CALL '
            'or PAT_DEFAULT_SENDER.'
        )
    if not app.config.get('RRI_ORIGIN_PLACE'):
        app.logger.warning(
            'RRI_ORIGIN_PLACE is not set: radiograms need a place of origin in the '
            'preamble, so the intake form refuses messages until it is. Set '
            'RRI_ORIGIN_PLACE (e.g. "SEATTLE WA") or PAT_ORIGIN_PLACE.'
        )
    if not app.config.get('RRI_BPQ_FROM'):
        call = app.config.get('RRI_STATION_CALL', '')
        app.config['RRI_BPQ_FROM'] = f'{call.lower()}@localhost' if call else ''

    if app.config['RRI_DELIVERY'] == 'batch' and not app.config.get('RRI_AGENT_TOKEN'):
        app.logger.warning(
            'RRI_AGENT_TOKEN is not set: the radio station pickup API is disabled. '
            'Generate one with: python3 -c "import secrets; print(secrets.token_urlsafe(32))"'
        )

    _start_ticker(app)


def _store() -> Store:
    return Store(_cfg('RRI_DATA_ROOT'), _cfg('RRI_OUTBOX_DIR') or None)


def _cfg(key: str):
    return current_app.config.get(key, DEFAULTS[key])


def _station_override(name: str) -> str:
    """A call sign or place set on the manager page, or '' if none is.

    The full app registers a function under ``RRI_STATION_OVERRIDES`` that
    returns what the operator on duty has entered.  This module does not know
    where that comes from, and works unchanged without it.
    """
    hook = current_app.config.get('RRI_STATION_OVERRIDES')
    if not hook:
        return ''
    try:
        return str((hook() or {}).get(name) or '').strip()
    except Exception:
        current_app.logger.exception('could not read the station settings; using the defaults')
        return ''


def _notify(name: str, *args):
    """Call a function the full app registered under ``name``, if it did.

    This is how the message log and the Winlink handoff hear about what
    happens here without this module depending on either: the minimal apps the
    tests build register nothing, and nothing is called.  A hook that fails is
    logged and otherwise ignored -- a log line that cannot be written must not
    stop a batch being built.
    """
    hook = current_app.config.get(name)
    if not hook:
        return None
    try:
        return hook(*args)
    except Exception:
        current_app.logger.exception('%s hook failed', name)
        return None


def _batch_override(name: str):
    """Precedence or batch size chosen on the manager page, or None.

    Registered by the full app under ``RRI_BATCH_OVERRIDES``, as the station
    overrides are; the minimal apps in the tests register nothing and use the
    configured defaults.
    """
    hook = current_app.config.get('RRI_BATCH_OVERRIDES')
    if not hook:
        return None
    try:
        return (hook() or {}).get(name)
    except Exception:
        current_app.logger.exception('could not read the batch settings; using the defaults')
        return None


def precedence() -> str:
    """The precedence for a message filed now."""
    return str(_batch_override('precedence') or _cfg('RRI_PRECEDENCE')).strip().upper()


def batch_max() -> int:
    """How many messages make a full batch file."""
    size = _batch_override('batch_size')
    try:
        size = int(size)
    except (TypeError, ValueError):
        size = 0
    return size if size > 0 else int(_cfg('RRI_BATCH_MAX'))


# 2026-10-27 : a station with no licensed operator still takes messages.  The radiogram's
# station of origin is the call sign of the first amateur station that puts the message on the air, so
# a station with no call sign writes this placeholder there, for the operator who loads the USB stick to
# replace with their own.  One word with no digit: it can never be mistaken for a real call sign, and
# hams know NOCALL as "not set".  Still an open question with NTS/RRI (questions doc).
NO_CALL = 'NOCALL'


def station_call() -> str:
    """The station of origin for a message filed now.

    Whoever is on duty can set it on the manager page; otherwise it is the
    station's configured call sign, or NO_CALL when the station has none.  A
    message keeps the call sign it was filed under, so changing this never
    rewrites traffic already in the queue.
    """
    return _station_override('call') or _cfg('RRI_STATION_CALL') or NO_CALL


def has_call_sign() -> bool:
    """True when a real call sign is set (not the NO_CALL placeholder)."""
    return station_call() != NO_CALL


def origin_place() -> str:
    """The place of origin for a message filed now. See ``station_call``."""
    return _station_override('place') or _cfg('RRI_ORIGIN_PLACE')


def site_name() -> str:
    """This site's name from the Manager's "This site" block (2026-10-28), or ''."""
    return _station_override('site')


def tactical_call() -> str:
    """The shelter's tactical address, or '' if none is set.

    Names the post, not the operator, so it survives a change of shift.  Not
    written into the radiogram preamble: the station of origin stays licensed.
    """
    return _station_override('tactical')


def login_required(f):
    """Same rule as the main app.

    Defined here rather than imported because app.py imports this module, and
    importing back would be circular.
    """
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return wrapper


def agent_required(f):
    """Bearer-token auth for the radio station's pickup agent.

    The agent runs unattended on a laptop, so it gets a token rather than a
    session.  With no token configured the API stays shut rather than open, and
    outside ``batch`` mode it does not exist at all: in ``folder`` mode the
    point is that nothing leaves the server by this route.
    """
    @wraps(f)
    def wrapper(*args, **kwargs):
        if _cfg('RRI_DELIVERY') != 'batch':
            abort(404)
        expected = _cfg('RRI_AGENT_TOKEN')
        if not expected:
            abort(503, description='Radio pickup API is not configured.')
        header = request.headers.get('Authorization', '')
        presented = header[7:] if header.startswith('Bearer ') else ''
        if not secrets.compare_digest(presented, expected):
            abort(401, description='Bad or missing agent token.')
        return f(*args, **kwargs)
    return wrapper


# --- intake ---------------------------------------------------------------

def _validate(form: Dict[str, str]) -> Tuple[List[str], Dict]:
    """Check one filed message. Returns (errors, resolved route)."""
    errors: List[str] = []

    if not (form.get('name') or '').strip():
        errors.append('The addressee\'s name is required.')
    if not (form.get('city') or '').strip():
        errors.append('The addressee\'s city or town is required.')
    if not (form.get('signature') or '').strip():
        errors.append('Your own name is required: every radiogram is signed.')

    text = (form.get('message_text') or '').strip()
    if not text:
        errors.append('The message text is required.')
    else:
        groups = rg.count_check(rg.format_message_text(text))
        limit = _cfg('RRI_MAX_GROUPS')
        if groups > limit:
            errors.append(
                f'The message is {groups} groups long; the limit is {limit}. '
                'Welfare traffic is kept short so the network can move all of it.'
            )

    route = routing.resolve(form.get('zip', ''), form.get('state', ''))
    if not route['state']:
        errors.append('The addressee\'s state or province is required.')
    elif route['state'] not in routing.KNOWN_STATES:
        errors.append(f'"{route["state"]}" is not a state or province code we recognise.')

    # A message with no way to reach the addressee cannot be delivered at the
    # far end, however well it is routed.
    phone = (form.get('phone') or '').strip()
    if not any(((form.get(field) or '').strip() for field in ('phone', 'address', 'email'))):
        errors.append('Give at least one of: street address, phone number, or email. '
                      'The delivering station needs a way to reach the addressee.')

    if phone and not rg.format_phone(phone):
        errors.append('The phone number must be 10 digits (for example 555 555 5555). '
                      'Leave it blank if you are not sure of it.')

    return errors, route


def _build_record(form: Dict[str, str], route: Dict) -> Dict:
    store = _store()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    formatted = rg.format_message_text(form.get('message_text', ''))

    return {
        'id': new_id('wx'),
        'filed_utc': now.isoformat(),
        'seq': store.next_seq(),
        'precedence': precedence(),
        'origin': {
            'callsign': station_call(),
            'place': origin_place(),
        },
        'route': route,
        'addressee': {
            'name': (form.get('name') or '').strip(),
            'address': (form.get('address') or '').strip(),
            'city': (form.get('city') or '').strip(),
            'phone': (form.get('phone') or '').strip(),
            'phone_ext': (form.get('phone_ext') or '').strip(),
            'email': (form.get('email') or '').strip(),
            'op_note': delivery_note.with_site(delivery_note.resolve(form), site_name()),  # 2026-10-24 / 10-28 site
        },
        'message_text': (form.get('message_text') or '').strip(),
        'formatted_text': formatted,
        'check': rg.count_check(formatted),
        'signature': (form.get('signature') or '').strip(),
        'batch_id': None,
    }


# --- what the public form needs from this module ----------------------------
#
# The public files messages through one form (public_intake.py), whichever way
# they then leave.  These are the pieces of the intake that form shares with the
# batch route: the same checks, the same record, the same message numbers.

def intake_form_context() -> Dict:
    """What the intake form needs to draw itself."""
    return {
        'short_texts': SHORT_TEXTS,
        'states': routing.state_options(),
        'max_groups': _cfg('RRI_MAX_GROUPS'),
    }


def intake_validate(form: Dict[str, str]) -> Tuple[List[str], Dict]:
    """Check one filed message. Normalises ``form['state']`` in place."""
    form['state'] = routing.normalise_state(form.get('state', ''))
    errors, route = _validate(form)

    if not origin_place():
        errors.append('This station is not configured to originate radiograms yet. '
                      'Please tell the operator on duty.')
    return errors, route


def intake_build_record(form: Dict[str, str], route: Dict) -> Dict:
    """Turn a checked form into a numbered message record."""
    return _build_record(form, route)


def intake_queue(record: Dict, after_put=None) -> bool:
    """Put a record in the batch queue. Returns True if it is held for review.

    ``after_put`` is called once the record is safely in the queue and before
    any batch is built from it, so that whatever it logs comes before the log
    line for the batch the message lands in.
    """
    route = record['route']
    store = _store()
    store.put(record, PENDING if route['routable'] else REVIEW)
    if after_put is not None:
        after_put()

    if route['routable']:
        # Never make a member of the public wait on batching, or see an error
        # for a message that is already safely queued: if another worker is
        # packing the queue, or the outbox cannot be written, the next
        # background pass deals with it.
        try:
            if _drain_pending(store, wait=False):
                _notify('RRI_AFTER_BUILD')
        except OutboxMissing as e:
            current_app.logger.warning('%s; message %s is queued until it is back',
                                       e, record['seq'])
        except Exception:
            current_app.logger.exception(
                'batching after intake failed; message %s is queued and will be '
                'retried', record['seq'])
    return not route['routable']


def queue_counts() -> Dict:
    """How much is waiting where, for the manager page."""
    store = _store()
    return {
        'pending': len(store.list(PENDING)),
        'review': len(store.list(REVIEW)),
        'outbox': len(store.list_outbox()),
        'outbox_dir': os.path.abspath(store.outbox_dir),
        'outbox_missing': (_cfg('RRI_DELIVERY') != 'smtp'
                           and not os.path.isdir(store.outbox_dir)),
        'delivery': _cfg('RRI_DELIVERY'),
    }


def pending_by_group() -> Dict[str, List[Dict]]:
    """Messages not yet in a batch file, by destination group, oldest first."""
    return _grouped_pending(_store())


def outbox_batches() -> List[Dict]:
    """Batch files still waiting in the outbox folder, oldest first."""
    return _store().list_outbox()


def read_batch(batch_id: str) -> Optional[str]:
    """The text of a batch file still in the outbox, or None."""
    return _store().read_batch(batch_id)


def mark_batch_collected(batch_id: str, note: str) -> bool:
    """Take a batch out of the outbox once a station has it.

    The file moves out of the outbox folder, so nobody copying from that
    folder afterwards hands the same batch on a second time.
    """
    store = _store()
    with store.queue_lock():
        return store.mark_batch_sent(batch_id, note=note)


def raise_seq_floor(next_number: int) -> None:
    """Make sure message numbers start no lower than ``next_number``."""
    _store().raise_seq_floor(next_number)


@rri_batch_bp.route('/rri/send', methods=['GET', 'POST'])
def send_message():
    # In the full app the public has one form, and it decides which way a
    # message leaves.  This address then only forwards to it -- 307, so a page
    # left open from before the change still files its message.
    front_door = current_app.config.get('PUBLIC_FRONT_DOOR')
    if front_door:
        return redirect(url_for(front_door), code=307)

    if request.method == 'GET':
        return render_template('rri_batch/intake.html', form_data={}, errors=[],
                               **intake_form_context())

    form = request.form.to_dict()
    errors, route = intake_validate(form)

    if errors:
        return render_template('rri_batch/intake.html', form_data=form, errors=errors,
                               **intake_form_context()), 400

    record = _build_record(form, route)
    intake_queue(record)
    return render_template('rri_batch/sent.html', record=record,
                           needs_review=not route['routable'])


# --- batching -------------------------------------------------------------

def record_precedence(record: Dict) -> str:
    return str(record.get('precedence') or 'W').strip().upper()


def _group_key(record: Dict) -> str:
    """The batch file a message belongs in: its precedence, never mixed.

    With ``RRI_BATCH_GROUP_BY`` set to region or state, files are split
    further, but always inside one precedence.
    """
    # The group names the batch folder, so no spaces: TEST W -> TEST_W.
    prec = record_precedence(record).replace(' ', '_')
    mode = _cfg('RRI_BATCH_GROUP_BY')
    if mode == 'state':
        return f"{prec}_{record['route']['nts'] or 'UNKNOWN'}"
    if mode == 'region':
        # A destination with no liaison region still routes on its own ST line.
        return f"{prec}_{record['route']['region'] or record['route']['nts'] or 'UNKNOWN'}"
    return prec


def regions_of(records: List[Dict]) -> List[str]:
    """The regions in a group, with how many messages each, for the console."""
    counts: Dict[str, int] = {}
    for r in records:
        name = (r.get('route') or {}).get('region') or (r.get('route') or {}).get('nts') or 'UNKNOWN'
        counts[name] = counts.get(name, 0) + 1
    return [f'{name} ({n})' for name, n in sorted(counts.items())]


def oldest_filed(records: List[Dict]) -> Optional[datetime]:
    times = []
    for r in records:
        try:
            times.append(datetime.fromisoformat(r['filed_utc']))
        except (KeyError, TypeError, ValueError):
            continue
    return min(times) if times else None


def _grouped_pending(store: Store) -> Dict[str, List[Dict]]:
    groups: Dict[str, List[Dict]] = {}
    for record in store.list(PENDING):
        groups.setdefault(_group_key(record), []).append(record)
    return groups


def _batch_filename(batch_id: str, count: int, built: datetime) -> str:
    """Name a batch file the way an operator will look for it.

    Callsign and time first, as the RRI batch file creator names its files,
    then how many messages are inside, then a short id that keeps two batches
    built in the same minute apart:

        KJ7ABC_20260913-1502Z_3msg_276782.txt
    """
    call = re.sub(r'[^A-Z0-9-]', '', (station_call() or '').upper()) or 'NOCALL'
    return f"{call}_{built.strftime('%Y%m%d-%H%MZ')}_{count}msg_{batch_id[-6:]}.txt"


def build_batch(store: Store, records: List[Dict], group: str,
                reason: str = 'manual') -> Dict:
    """Pack records into one batch file and mark them batched.

    Call with the queue lock held.  The file is written before the records are
    moved: a crash in between leaves the messages pending and a batch file that
    duplicates them, which an operator can see and discard -- rather than
    messages marked as batched that were never written anywhere.
    """
    batch_id = new_id('batch')
    built = datetime.now(timezone.utc).replace(microsecond=0)
    content = rg.build_batch(records)
    meta = {
        'batch_id': batch_id,
        'group': group,
        'precedence': record_precedence(records[0]) if records else '',
        'regions': regions_of(records),
        'group_by': _cfg('RRI_BATCH_GROUP_BY'),
        'built_utc': built.isoformat(),
        'reason': reason,
        'count': len(records),
        'filename': _batch_filename(batch_id, len(records), built),
        'messages': [
            {
                'id': r['id'],
                'seq': r['seq'],
                'to': r['addressee']['name'],
                'dest': f"{r['addressee']['city']} {r['route']['state']} {r['route']['zip']}",
                'nts': r['route']['nts'],
                'check': r['check'],
            }
            for r in rg.batch_order(records)
        ],
    }
    store.write_batch(batch_id, content, meta)

    for record in records:
        record['batch_id'] = batch_id
        store.move(record, BATCHED)
    _notify('RRI_ON_BATCH_BUILT', meta)
    return meta


def _smtp_cfg() -> Dict:
    return {
        'host': _cfg('RRI_BPQ_SMTP_HOST'),
        'port': _cfg('RRI_BPQ_SMTP_PORT'),
        'user': _cfg('RRI_BPQ_SMTP_USER'),
        'password': _cfg('RRI_BPQ_SMTP_PASSWORD'),
        'from_addr': _cfg('RRI_BPQ_FROM'),
        # Short, because this can run inside the public form's request. BPQ is
        # expected to be on this machine; if it is not answering promptly the
        # message simply stays queued.
        'timeout': 10,
    }


def _deliver_pending(store: Store) -> List[Dict]:
    """Hand every pending message to the BPQ mail server.

    Call with the queue lock held.  A message that will not go stays pending
    and is tried again on the next pass.  Nothing is marked as handed off that
    was not accepted.
    """
    cfg = _smtp_cfg()
    delivered = []
    for record in store.list(PENDING):
        ok, detail = rri_bpq.submit(record, cfg)
        if not ok:
            current_app.logger.warning(
                'message %s not accepted by BPQ (%s); left in the queue',
                record['seq'], detail)
            continue
        record['delivered'] = {
            'via': 'smtp',
            'at': datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            'detail': detail,
        }
        store.move(record, BATCHED)
        delivered.append(record)
    return delivered


def _autobatch(store: Store) -> List[Dict]:
    """Build every full batch file there is.  Partial files are left alone.

    Call with the queue lock held.  A part-filled group waits for an operator
    to press Build; how long it has waited shows on the Waiting to Send tab
    and the Batch console (yellow at 15 minutes, red at 30).
    """
    limit = batch_max()
    built = []
    for group, records in _grouped_pending(store).items():
        while len(records) >= limit:
            built.append(build_batch(store, records[:limit], group, reason='full'))
            records = records[limit:]
    return built


def _drain_pending(store: Store, wait: bool = True) -> List[Dict]:
    """Move pending traffic onward by whichever route is configured.

    Takes the queue lock.  With ``wait=False`` it gives up at once if another
    worker holds it; whatever this pass would have done, that worker or the
    next background pass does instead.
    """
    with store.queue_lock(blocking=wait) as got:
        if not got:
            return []
        if _cfg('RRI_DELIVERY') == 'smtp':
            return _deliver_pending(store)
        return _autobatch(store)


def tick() -> Dict[str, int]:
    """One background pass.  Needs an app context.

    Accounts for batch files taken out of the outbox folder, then builds (or,
    in smtp mode, delivers) whatever is due.  Both under one hold of the queue
    lock -- the lock is not re-entrant, so this deliberately does not go
    through ``_drain_pending``.
    """
    store = _store()
    result = {'left_outbox': 0, 'batches_built': 0, 'delivered': 0}
    with store.queue_lock():
        result['left_outbox'] = len(store.reconcile_outbox())
        if _cfg('RRI_DELIVERY') == 'smtp':
            result['delivered'] = len(_deliver_pending(store))
        else:
            result['batches_built'] = len(_autobatch(store))
    # Outside the queue lock: whatever listens here may talk to Pat, and that
    # must never hold up batching.
    _notify('RRI_AFTER_TICK')
    return result


def _start_ticker(app) -> None:
    """Run ``tick()`` in the background every ``RRI_TICK_SECONDS``.

    Every gunicorn worker starts its own; the queue lock makes the extra ones
    harmless.  It is a daemon thread, so it lives and dies with its worker and
    there is nothing extra to deploy, or to forget to restart.
    """
    interval = app.config.get('RRI_TICK_SECONDS', 0)
    if not interval or app.extensions.get('rri_ticker'):
        return

    def loop():
        while True:
            time.sleep(interval)
            try:
                with app.app_context():
                    tick()
            except OutboxMissing as e:
                app.logger.warning('%s; batching waits until it is back', e)
            except Exception:
                app.logger.exception('RRI background pass failed; will try again')

    thread = threading.Thread(target=loop, name='rri-ticker', daemon=True)
    app.extensions['rri_ticker'] = thread
    thread.start()


# --- how long things have waited ----------------------------------------------

WAIT_YELLOW_MIN = 15
WAIT_RED_MIN = 30


def wait_level(minutes: Optional[float]) -> str:
    """'' under 15 minutes, 'yellow' from 15, 'red' from 30."""
    if minutes is None:
        return ''
    if minutes >= WAIT_RED_MIN:
        return 'red'
    if minutes >= WAIT_YELLOW_MIN:
        return 'yellow'
    return ''


def minutes_since(when: Optional[datetime], now: Optional[datetime] = None) -> Optional[int]:
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return max(0, int((now - when).total_seconds() // 60))


def describe_wait(minutes: Optional[int]) -> str:
    if minutes is None:
        return ''
    if minutes < 1:
        return 'just now'
    if minutes < 60:
        return f'{minutes} min'
    hours, mins = divmod(minutes, 60)
    return f'{hours} h {mins} min' if mins else f'{hours} h'


def _group_info(store: Store) -> Dict[str, Dict]:
    """Per pending group: precedence, region mix, oldest message and its wait."""
    info = {}
    for group, records in _grouped_pending(store).items():
        minutes = minutes_since(oldest_filed(records))
        info[group] = {
            'precedence': record_precedence(records[0]) if records else '',
            'regions': regions_of(records),
            'minutes': minutes,
            'waited': describe_wait(minutes),
            'level': wait_level(minutes),
        }
    return info


# --- operator console ------------------------------------------------------

def _checkin_status(store: Store) -> Dict:
    """How long since the radio station last collected, and whether to worry.

    The station pulls, which is what makes a laptop on a changing address
    workable -- but it also means silence is ambiguous. This turns it into
    something an operator can read: stale only counts as a problem when there
    is actually traffic sitting in the outbox.
    """
    last = store.last_checkin()
    waiting = len(store.list_outbox())
    if last is None:
        return {'ever': False, 'waiting': waiting,
                'stale': waiting > 0, 'minutes': None, 'at': None}

    age = datetime.now(timezone.utc) - datetime.fromisoformat(last['at'])
    minutes = int(age.total_seconds() // 60)
    return {
        'ever': True,
        'at': last['at'],
        'minutes': minutes,
        'waiting': waiting,
        'collected': last.get('collected', 0),
        'stale': waiting > 0 and minutes >= _cfg('RRI_CHECKIN_STALE_MIN'),
    }


@rri_batch_bp.route('/rri/console')
@login_required
def console():
    store = _store()
    with store.queue_lock():
        store.reconcile_outbox()
    delivery = _cfg('RRI_DELIVERY')
    return render_template(
        'rri_batch/console.html',
        groups=_grouped_pending(store),
        group_info=_group_info(store),
        review=store.list(REVIEW),
        outbox=store.list_outbox(),
        outbox_dir=os.path.abspath(store.outbox_dir),
        outbox_missing=delivery != 'smtp' and not os.path.isdir(store.outbox_dir),
        batch_max=batch_max(),
        precedence=precedence(),
        group_by=_cfg('RRI_BATCH_GROUP_BY'),
        station=station_call(),
        # Whether the full app also hands each batch file to Winlink.
        winlink_handoff=bool(_notify('RRI_HANDOFF_ACTIVE')),
        # In the full app a downloaded batch moves to the collected list.
        tracks_handoffs=bool(current_app.config.get('RRI_ON_BATCH_DOWNLOAD')),
        collected=store.list_sent(20),
        agent_configured=bool(_cfg('RRI_AGENT_TOKEN')),
        delivery=delivery,
        bpq_target=f"{_cfg('RRI_BPQ_SMTP_HOST')}:{_cfg('RRI_BPQ_SMTP_PORT')}",
        checkin=_checkin_status(store) if delivery == 'batch' else None,
    )


def _back():
    """After a console action: back to Waiting to Send if it came from there."""
    if request.form.get('back') == 'waiting' and 'manager' in current_app.view_functions:
        return redirect(url_for('manager', tab='waiting'))
    return redirect(url_for('rri_batch.console'))


@rri_batch_bp.route('/rri/console/deliver', methods=['POST'])
@login_required
def console_deliver():
    """Push the pending queue to BPQ now, rather than waiting for the next pass.

    Useful after BPQ has been restarted: anything that would not go earlier is
    still queued and goes on the first press.
    """
    store = _store()
    with store.queue_lock():
        waiting = len(store.list(PENDING))
        delivered = _deliver_pending(store)
    if not waiting:
        flash('Nothing pending.', 'warning')
    elif not delivered:
        flash(f'BPQ at {_cfg("RRI_BPQ_SMTP_HOST")}:{_cfg("RRI_BPQ_SMTP_PORT")} did not accept '
              f'anything; {waiting} message(s) still queued. Check the log and that BPQMail '
              'is running with an SMTP port configured.', 'danger')
    else:
        flash(f'{len(delivered)} message(s) handed to BPQ.', 'success')
    return _back()


@rri_batch_bp.route('/rri/console/build', methods=['POST'])
@login_required
def console_build():
    """Build one group now, without waiting for it to fill or age."""
    store = _store()
    group = request.form.get('group', '')
    limit = batch_max()
    total = 0
    try:
        with store.queue_lock():
            records = _grouped_pending(store).get(group, [])
            while records:
                meta = build_batch(store, records[:limit], group, reason='operator')
                total += meta['count']
                records = records[limit:]
    except OutboxMissing as e:
        flash(f'{e}. Nothing was built; the messages are still queued.', 'danger')
        return _back()
    if total:
        _notify('RRI_AFTER_BUILD')   # 9 Nov 2026: on a USB-stick station the file goes to the stick now, not next minute
        flash(f'Built {total} message(s) for {group.replace("_", " ")}.', 'success')
    else:
        flash(f'Nothing pending for {group.replace("_", " ")}.', 'warning')
    return _back()


@rri_batch_bp.route('/rri/console/build-all', methods=['POST'])
@login_required
def console_build_all():
    store = _store()
    limit = batch_max()
    total = 0
    try:
        with store.queue_lock():
            for group, records in _grouped_pending(store).items():
                while records:
                    meta = build_batch(store, records[:limit], group, reason='operator')
                    total += meta['count']
                    records = records[limit:]
    except OutboxMissing as e:
        flash(f'{e}. Built {total} message(s) before it failed; the rest are still queued.',
              'danger')
        return _back()
    if total:
        _notify('RRI_AFTER_BUILD')
    flash(f'Built {total} message(s).' if total else 'Nothing pending.',
          'success' if total else 'warning')
    return _back()


@rri_batch_bp.route('/rri/console/route/<record_id>', methods=['POST'])
@login_required
def console_route(record_id: str):
    """Fix the destination on a message that could not be routed automatically."""
    route = routing.resolve(request.form.get('zip', ''), request.form.get('state', ''))
    store = _store()
    with store.queue_lock():
        record = store.get(record_id)
        if not record or record['status'] != REVIEW:
            flash('No such message awaiting review.', 'error')
            return _back()
        if not route['routable']:
            flash(route['reason'] or 'Still not routable.', 'error')
            return _back()
        record['route'] = route
        store.move(record, PENDING)
    flash(f'Message {record["seq"]} routed to {route["nts"]} ({route["region"]}).', 'success')
    return _back()


@rri_batch_bp.route('/rri/console/drop/<record_id>', methods=['POST'])
@login_required
def console_drop(record_id: str):
    """Discard a message that should not be sent (a duplicate, or a test).

    The record is kept, marked batched with no batch, rather than deleted --
    third-party traffic is worth an audit trail.
    """
    store = _store()
    with store.queue_lock():
        record = store.get(record_id)
        if not record or record['status'] == BATCHED:
            flash('No such message waiting to be sent.', 'error')
            return _back()
        record['batch_id'] = None
        record['dropped_utc'] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        record['dropped_by'] = session.get('username', '?')
        store.move(record, BATCHED)
    # Logged, so the message numbers check knows it was dropped on purpose (2026-10-17).
    try:
        import message_log
        message_log.append('dropped', seq=record['seq'], by=record['dropped_by'], station=station_call())
    except Exception:
        current_app.logger.exception('could not log that message %s was dropped', record['seq'])
    flash(f'Message {record["seq"]} dropped.', 'success')
    return _back()


@rri_batch_bp.route('/rri/batch/<batch_id>.txt')
@login_required
def download_batch(batch_id: str):
    """The batch file, for an operator who is moving it by hand or by thumb drive."""
    store = _store()
    content = store.read_batch(batch_id)
    handoff = current_app.config.get('RRI_ON_BATCH_DOWNLOAD')
    if content is None:
        taken = store.sent_meta(batch_id) if handoff else None
        if taken is not None:
            # A page left open: the batch was collected after it was drawn.
            flash('That batch file has already been collected (%s). If you need another copy, '
                  'use "Download again" under Collected batch files.'
                  % (taken.get('sent_note') or 'no details'), 'warning')
            return redirect(url_for('rri_batch.console'))
        abort(404)
    filename = store.batch_filename(batch_id) or f'{batch_id}.txt'

    # In the full app a download is a handoff.  It is logged with the call sign
    # of whoever is taking the file, refused without one, and the batch then
    # leaves the outbox so that it is not handed over a second time by accident.
    # It is kept, and can be downloaded again on purpose.
    if handoff:
        outcome = _notify('RRI_ON_BATCH_DOWNLOAD', store.batch_meta(batch_id),
                          request.args.get('callsign', '')) or {}
        if outcome.get('problem'):
            flash(outcome['problem'], 'danger')
            return redirect(url_for('rri_batch.console'))
        if outcome.get('note'):
            with store.queue_lock():
                store.mark_batch_sent(batch_id, note=outcome['note'])
    return Response(content, mimetype='text/plain; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"'})


@rri_batch_bp.route('/rri/collected/<batch_id>.txt')
@login_required
def download_collected_batch(batch_id: str):
    """A batch file that has already been collected, for whoever needs it again.

    Taking a second copy is allowed but never accidental: it needs a call sign
    and a tick to say it is meant, and it is logged as a second copy.
    """
    store = _store()
    meta = store.sent_meta(batch_id)
    content = store.read_sent_batch(batch_id)
    if meta is None or content is None:
        abort(404)
    if current_app.config.get('RRI_ON_BATCH_REDOWNLOAD'):
        outcome = _notify('RRI_ON_BATCH_REDOWNLOAD', meta, request.args.get('callsign', ''),
                          request.args.get('confirm') == '1') or {}
        if outcome.get('problem'):
            flash(outcome['problem'], 'danger')
            return redirect(url_for('rri_batch.console'))
    filename = meta.get('filename') or f'{batch_id}.txt'
    return Response(content, mimetype='text/plain; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"'})


# --- radio station pickup API (batch mode) ---------------------------------

@rri_batch_bp.route('/rri/api/outbox')
@agent_required
def api_outbox():
    """What is waiting to go out.

    The agent polls this whenever the laptop has a network.  Polling is also
    when batching runs, so a station that comes online after a quiet night
    finds the night's traffic already packed.
    """
    store = _store()
    try:
        _drain_pending(store)
    except OutboxMissing as e:
        current_app.logger.warning('%s; listing what is already built', e)
    batches = store.list_outbox()
    store.record_checkin(waiting=len(batches))
    return jsonify({
        'station': station_call(),
        'server_utc': datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        'pending_batches': len(batches),
        'batches': batches,
    })


@rri_batch_bp.route('/rri/api/outbox/<batch_id>')
@agent_required
def api_get_batch(batch_id: str):
    """The batch file itself. Idempotent: fetching it does not consume it."""
    content = _store().read_batch(batch_id)
    if content is None:
        abort(404, description='No such batch in the outbox.')
    return Response(content, mimetype='text/plain; charset=utf-8')


@rri_batch_bp.route('/rri/api/outbox/<batch_id>/ack', methods=['POST'])
@agent_required
def api_ack_batch(batch_id: str):
    """Confirm the radio station has the file and it can leave the outbox.

    Separate from the fetch on purpose.  A laptop that loses its link
    mid-download never acknowledges, so the batch is simply still there on the
    next poll.  The price is that a batch delivered but not acknowledged is
    delivered again: harmless in the agent's folder mode, which rewrites the
    same file, and in telnet mode it is the importing hub's own BID assignment
    that catches the repeat.
    """
    note = (request.json or {}).get('note', '') if request.is_json else ''
    store = _store()
    with store.queue_lock():
        if not store.mark_batch_sent(batch_id, note):
            abort(404, description='No such batch in the outbox.')
        store.record_checkin(waiting=len(store.list_outbox()), took=batch_id)
    return jsonify({'batch_id': batch_id, 'status': 'sent'})


# --- suggested texts -------------------------------------------------------
#
# Derived from the American Red Cross Safe & Well list, as used by the RRI
# Welfare Radiogram template.  Offering these keeps most messages inside the
# group limit and inside the radiogram character set without the sender having
# to think about either.

SHORT_TEXTS = [
    'I am safe and well.',
    'Household safe and well.',
    'Currently at shelter.',
    'Currently at home.',
    'Currently at family or friends house.',
    'Safe but moving to a safer location.',
    'Evacuating to a shelter.',
    'Evacuating to a family member or friends house.',
    'Evacuating and safe.',
    'At home and plan to remain here.',
    'Will contact you when able.',
    'All communications are down.',
    'Share this message with others.',
]
