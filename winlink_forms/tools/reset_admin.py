"""Reset a Manager password at the server itself (17 Nov 2026).

Run on the server as:   sudo reset-admin
(that runs this inside the forms container:  docker exec -it winlink-forms python3 tools/reset_admin.py)

It asks which account (Enter = the main admin) and the new password twice, changes only
that account, signs it out everywhere, and notes that a reset happened (never the
password). The next Manager sign-in for that account shows a notice.
"""
import getpass
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from werkzeug.security import generate_password_hash  # noqa: E402

FOLDER = os.environ.get('RESET_ADMIN_FOLDER') or os.path.join('submissions', 'manager', 'users')
MIN_LENGTH = 8


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def load():
    try:
        with open(os.path.join(FOLDER, 'users.json'), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def accounts(stored):
    """name -> role, for every account that can sign in (built in from the settings, and added ones)."""
    out = {}
    for role in ('admin', 'operator'):
        if os.getenv(role.upper() + '_PASSWORD_HASH', '').strip() or os.getenv(role.upper() + '_PASSWORD', '').strip():
            out[os.getenv(role.upper() + '_USERNAME', role).strip() or role] = role
    for name, acc in stored.items():
        if name not in out and isinstance(acc, dict) and acc.get('password_hash') and not acc.get('removed'):
            out[name] = acc.get('role', 'operator')
    return out


def main():
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.makedirs(FOLDER, exist_ok=True)
    stored = load()
    acc = accounts(stored)
    admins = [n for n, r in acc.items() if r == 'admin']
    if not acc:
        print('No Manager accounts were found on this server. Nothing changed.')
        return 1
    print('Reset a Manager password')
    print('Accounts: ' + ', '.join('%s (%s)' % (n, r) for n, r in sorted(acc.items())))
    default = admins[0] if admins else ''
    name = input('Which account? (Enter = %s): ' % default).strip() or default
    match = [n for n in acc if n.lower() == name.lower()]
    if len(match) != 1:
        print('There is no account called "%s". Nothing changed.' % name)
        return 1
    name = match[0]
    for _ in range(3):
        pw = getpass.getpass('New password for %s (at least %d characters, shows nothing as you type): ' % (name, MIN_LENGTH))
        again = getpass.getpass('Type it again: ')
        if len(pw) < MIN_LENGTH:
            print('Too short. Try again.')
            continue
        if pw != again:
            print('The two did not match. Try again.')
            continue
        break
    else:
        print('Nothing changed.')
        return 1
    import fcntl
    with open(os.path.join(FOLDER, '.lock'), 'a') as lock:       # the same lock the Manager uses
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        stored = load()                                           # read again under the lock
        entry = stored.setdefault(name, {})
        entry.update(password_hash=generate_password_hash(pw), pw_set=now(), pw_by='reset-admin at the server',
                     signout_after=now(), pw_gen=int(entry.get('pw_gen') or 0) + 1,
                     reset_notice={'by': '', 'at': now(), 'how': 'at the server (sudo reset-admin)'})
        path = os.path.join(FOLDER, 'users.json')
        tmp = path + '.reset.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(stored, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    with open(os.path.join(FOLDER, 'changes.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(dict(at=now(), by='reset-admin at the server', action='password set', user=name)) + '\n')
    print('Done. The password for %s is changed, and it is signed out everywhere.' % name)
    print('Sign in to the Manager with the new password.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print('\nStopped. Nothing changed.')
        sys.exit(1)
