"""The tactical call, set from the Manager and written to Pat (2026-10-22).

The tactical call (for example SIMISHELTER) is the first of Pat's ``auxiliary_addresses``: the address
Pat collects mail for besides the operator's own call.  Until now the Manager only showed it; to change it
the operator had to edit Pat's settings.  Now an admin types it on the Station on duty card and:

  1. Pat's ``config.json`` is copied to ``config.json.before-tactical-<time>`` (the newest 5 are kept);
  2. only the first auxiliary address changes; every other setting and address stays as it was.  A
     password kept with the old address (``OLD:secret``) is not carried over to a different address;
  3. the file is read back to check;
  4. the certificate helper (which talks to Docker) is asked to restart Pat, which reads its settings
     only when it starts.  It writes ``manager/pat/status.json`` for the card.

The tactical call is never put in a radiogram: its station of origin must be a licensed call sign.
"""
import glob
import json
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional

CONFIG = os.environ.get('PAT_CONFIG_FILE', '/app/pat_config/config.json')
KEEP = 5


def _now():
    return datetime.now(timezone.utc)


def read_config(path: str = None) -> Dict:
    with open(path or CONFIG, encoding='utf-8') as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("Pat's settings file is not what was expected")
    return data


def tactical_of(config: Dict) -> str:
    aux = config.get('auxiliary_addresses') or []
    if isinstance(aux, list) and aux:
        return str(aux[0] or '').split(':', 1)[0].strip().upper()
    return ''


def new_aux(old: List, tactical: str) -> List:
    """Pat's auxiliary addresses with the first one set to ``tactical`` ('' removes it)."""
    old = [a for a in (old if isinstance(old, list) else []) if str(a or '').strip()]
    first = str(old[0]).split(':', 1) if old else []
    rest = old[1:]
    # the new tactical call must not also appear further down the list
    rest = [a for a in rest if str(a).split(':', 1)[0].strip().upper() != tactical]
    if not tactical:
        return rest
    if first and first[0].strip().upper() == tactical:
        return [old[0]] + rest                       # same address: keep its password if it had one
    return [tactical] + rest


def set_tactical(tactical: str, by: str, state_dir: str, path: str = None) -> Dict:
    """Write the tactical call to Pat and ask for Pat to be restarted.  Returns
    {'before', 'after', 'backup', 'restart_asked'}.  Raises OSError or ValueError (nothing changed)."""
    path = path or CONFIG
    raw = open(path, 'rb').read()
    config = json.loads(raw.decode('utf-8'))
    if not isinstance(config, dict):
        raise ValueError("Pat's settings file is not what was expected; nothing changed")
    before = tactical_of(config)
    config['auxiliary_addresses'] = new_aux(config.get('auxiliary_addresses'), tactical)
    stamp = _now().strftime('%Y%m%d-%H%M%S')
    backup = '%s.before-tactical-%s' % (path, stamp)
    with open(backup, 'wb') as f:
        f.write(raw)
    for old in sorted(glob.glob(path + '.before-tactical-*'))[:-KEEP]:
        try:
            os.remove(old)
        except OSError:
            pass
    text = json.dumps(config, indent=2) + '\n'
    with open(path, 'r+', encoding='utf-8') as f:         # same file: Pat's folder is mounted, not copied
        f.seek(0)
        f.write(text)
        f.truncate()
    check = read_config(path)
    if tactical_of(check) != tactical:
        with open(path, 'wb') as f:
            f.write(raw)
        raise ValueError("Pat's settings did not read back as written; the old file is back")
    os.makedirs(state_dir, exist_ok=True)
    req = os.path.join(state_dir, 'request.json')
    with open(req + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'action': 'restart', 'by': by, 'at': _now().strftime('%Y-%m-%dT%H:%M:%SZ'),
                   'why': 'tactical call %s -> %s' % (before or 'none', tactical or 'none')}, f)
    os.replace(req + '.tmp', req)
    return {'before': before, 'after': tactical, 'backup': os.path.basename(backup), 'restart_asked': True}


def restart_status(state_dir: str) -> Optional[Dict]:
    try:
        with open(os.path.join(state_dir, 'status.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# --- Pat's own call sign (2026-10-24, street fair) ---------------------------------------------------
# At the fair the gobox's Pat had "mycall": "" (Pat writes an empty one on first start), so every form
# sent to it failed with "Validation error: Empty From field".  Pat's call sign decides its mailbox folder
# (mailbox/<CALL>/), so it is never changed behind the operator's back: it is only filled in when it is
# EMPTY, from the station call on the General tab (or STATION_CALL in .env).  Changing a call that is
# already set stays a deliberate job, because messages already in the old mailbox would be stranded.

def mycall_of(config: Dict) -> str:
    return str(config.get('mycall') or '').strip().upper()


def fill_mycall_if_empty(call: str, by: str, state_dir: str, path: str = None) -> Optional[Dict]:
    """If Pat has no call sign, write ``call`` and ask for Pat to be restarted.

    Returns None when nothing needed doing (Pat already has a call, or no call was given), otherwise
    {'after', 'backup', 'restart_asked'}.  Raises OSError/ValueError with nothing changed.
    """
    call = str(call or '').strip().upper()
    if not call:
        return None
    path = path or CONFIG
    raw = open(path, 'rb').read()
    config = json.loads(raw.decode('utf-8'))
    if not isinstance(config, dict):
        raise ValueError("Pat's settings file is not what was expected; nothing changed")
    if mycall_of(config):
        return None
    config['mycall'] = call
    stamp = _now().strftime('%Y%m%d-%H%M%S')
    backup = '%s.before-mycall-%s' % (path, stamp)
    with open(backup, 'wb') as f:
        f.write(raw)
    text = json.dumps(config, indent=2) + '\n'
    with open(path, 'r+', encoding='utf-8') as f:         # same file: Pat's folder is mounted, not copied
        f.seek(0)
        f.write(text)
        f.truncate()
    if mycall_of(read_config(path)) != call:
        with open(path, 'wb') as f:
            f.write(raw)
        raise ValueError("Pat's settings did not read back as written; the old file is back")
    os.makedirs(state_dir, exist_ok=True)
    req = os.path.join(state_dir, 'request.json')
    with open(req + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'action': 'restart', 'by': by, 'at': _now().strftime('%Y-%m-%dT%H:%M:%SZ'),
                   'why': "Pat's call sign was empty; set to %s" % call}, f)
    os.replace(req + '.tmp', req)
    return {'after': call, 'backup': os.path.basename(backup), 'restart_asked': True}


def pat_mycall(path: str = None) -> str:
    """Pat's call sign, or '' if it is empty or the settings can't be read."""
    try:
        return mycall_of(read_config(path))
    except (OSError, ValueError):
        return ''
