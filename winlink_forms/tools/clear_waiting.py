"""Clear Waiting to Send: press every Delete button on the tab, for test clutter (29 Oct 2026).

Does exactly what the Delete button beside each waiting message does: the message is taken back out of Pat or
the batch, recorded as deleted (who, when, reason) on Sent Messages and in the message log, and never sent.
Nothing is removed without a record, and message numbers stay accounted for.

    docker exec winlink-forms python3 tools/clear_waiting.py              # lists what is waiting; deletes nothing
    docker exec winlink-forms python3 tools/clear_waiting.py --yes        # deletes them all ("test clutter")
"""
import os
import re
import sys
import html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

BY = 'opuser'
REASON = 'test clutter cleared 29 Oct 2026'
FORM = re.compile(r'<form method="POST" action="(/[^"]*?/manager/delete/(?:agency|public)/[^"]+|/manager/delete/(?:agency|public)/[^"]+)"[^>]*data-what="([^"]*)"')


def waiting(client):
    page = client.get('/manager?tab=waiting').get_data(as_text=True)
    seen, out = set(), []
    for action, what in FORM.findall(page):
        action = html.unescape(action)
        if action not in seen:
            seen.add(action)
            out.append((action, html.unescape(what)))
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    do_it = '--yes' in argv
    print('Starting the forms program in this window (about 10 seconds)...', flush=True)
    import app as appmod
    client = appmod.app.test_client()
    with client.session_transaction() as s:
        s['logged_in'] = True; s['role'] = 'admin'; s['username'] = BY
    items = waiting(client)
    if not items:
        print('Nothing is waiting to send.'); return 0
    print('%d waiting on Waiting to Send:' % len(items))
    for _action, what in items:
        print('  ' + what)
    if not do_it:
        print('\nNothing deleted. To delete all of these, run the same line with --yes at the end.'); return 0
    print('\nDeleting %d (reason "%s"), one at a time...' % (len(items), REASON), flush=True)
    bad = 0
    for i, (action, what) in enumerate(items, 1):
        r = client.post(action.replace('/forms/manager/', '/manager/', 1) if action.startswith('/forms/') else action,
                        data={'reason': REASON})
        with client.session_transaction() as s:
            flashes = s.pop('_flashes', [])
        msg = '; '.join(m for _c, m in flashes) or ('HTTP %s' % r.status_code)
        ok = any(c == 'success' for c, _m in flashes) or 'already deleted' in msg
        bad += 0 if ok else 1
        print('  %d/%d %s  %s: %s' % (i, len(items), 'OK  ' if ok else 'FAIL', what, msg[:140]), flush=True)
    left = waiting(client)
    print('\nDone: %d deleted, %d not deleted. Still waiting: %d.' % (len(items) - bad, bad, len(left)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
