"""Keep the website and video copy list safe, and put it back later (2026-10-30).

    save              copy every waiting, running or failed job (with all its settings)
                      to <state>/saved-queue-<date>.json, and print the list
    list FILE         print what a saved file holds
    restore FILE      put back every saved job that is not already on the list
                      (waiting, running or done), as new requests, in the same order
    restore FILE --dry   show what would be put back, change nothing

Run inside the zim-maker container, for example:
    docker exec zim-maker python3 /app/tools/zim_queue_save.py save
Nothing is ever deleted.  The ZIM maker picks restored jobs up within a minute.
"""
import json
import os
import secrets
import sys
import time

STATE = os.environ.get('ZIM_STATE_DIR', '/app/submissions/manager/library/zim')
KEEP = ('kind', 'url', 'title', 'folder', 'scope', 'depth', 'pages', 'since', 'small')
UNFINISHED = ('queued', 'running', 'failed')


def jobs(state=STATE):
    try:
        return json.load(open(os.path.join(state, 'jobs.json'))).get('jobs', [])
    except (OSError, ValueError):
        return []


def show(rows):
    for n, j in enumerate(rows, 1):
        print('%3d  %-8s %-14s %s  (%s)' % (n, j.get('state', ''), j.get('folder', ''), j.get('title', ''), j.get('url', '')))


def save(state=STATE, stamp=None):
    rows = [dict({k: j.get(k) for k in KEEP}, state=j.get('state')) for j in jobs(state) if j.get('state') in UNFINISHED]
    path = os.path.join(state, 'saved-queue-%s.json' % (stamp or time.strftime('%Y%m%d-%H%M')))
    with open(path + '.tmp', 'w') as f:
        json.dump({'saved_at': time.strftime('%Y-%m-%d %H:%M'), 'jobs': rows}, f, indent=1)
    os.replace(path + '.tmp', path)
    show(rows)
    print('\nSaved %d jobs to %s' % (len(rows), path))
    return path, rows


def restore(path, state=STATE, dry=False):
    # A plain copy of jobs.json works too: only the unfinished jobs in it are put back.
    saved = [j for j in json.load(open(path)).get('jobs', []) if j.get('state') in UNFINISHED]
    have = {(j.get('url'), j.get('folder')) for j in jobs(state) if j.get('state') in ('queued', 'running', 'done')}
    todo = [j for j in saved if (j.get('url'), j.get('folder')) not in have]
    print('%d saved, %d already on the list, %d to put back%s' % (len(saved), len(saved) - len(todo), len(todo),
                                                                  ' (dry run, nothing changed)' if dry else ''))
    show(todo)
    if dry:
        return todo
    folder = os.path.join(state, 'requests')
    os.makedirs(folder, exist_ok=True)
    for n, j in enumerate(todo):
        req = {k: j[k] for k in KEEP if j.get(k) is not None}
        req.update({'id': 'r%s%03d' % (secrets.token_hex(5), n), 'by': 'restore'})
        name = os.path.join(folder, '%s-%03d.json' % (time.strftime('%Y%m%d%H%M%S'), n))   # sorted = same order
        with open(name + '.tmp', 'w') as f:
            json.dump(req, f)
        os.replace(name + '.tmp', name)
    print('\nPut back %d. They show on the Manager within a minute.' % len(todo))
    return todo


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['save']:
        save()
    elif a[:1] == ['list'] and len(a) > 1:
        show(json.load(open(a[1])).get('jobs', []))
    elif a[:1] == ['restore'] and len(a) > 1:
        restore(a[1], dry='--dry' in a)
    else:
        print(__doc__)
