"""Tamper check card (2026-10-26): shows the host check's status, lists changes, admin Accept writes accept.json,
and the System problems list says so.

    python3 tests/test_tamper_20261026.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import tamper_view  # noqa: E402

# 2026-10-29: the tamper check is off in the Manager ; its code is kept. Check that, then switch it
# on for the rest of these checks, which test the code that is kept.
check('the tamper check is off by default (2026-10-29): no card, no System problem',
      tamper_view.SHOWN is False and tamper_view.problem() is None)
tamper_view.SHOWN = True

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
with app.app_context():
    T = tamper_view.folder()
os.makedirs(T, exist_ok=True)


def page():
    return client.get('/manager?tab=system').get_data(as_text=True)


def put(**kw):
    st = {'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'baseline_at': '2026-10-26T22:00:00Z',
          'baseline_why': 'first fingerprints', 'watched': 1234, 'containers': 31, 'changed': [], 'added': [],
          'removed': [], 'images_changed': [], 'images_new': [], 'count': 0, 'unread': []}
    st.update(kw)
    json.dump(st, open(os.path.join(T, 'status.json'), 'w'))


print('--- before the check runs ---')
h = page()
check('card shows "Not running yet"', 'id="tamperCard"' in h and 'Not running yet' in h)
check('no system problem yet', 'Tamper check:' not in h.split('id="tamperCard"')[0])

print('--- all quiet ---')
put()
h = page()
check('card says no changes', 'No changes' in h and '1234 files' in h)
check('no system problem', 'Tamper check:</strong>' not in h)

print('--- a changed file ---')
put(changed=['winlink_forms/app.py'], added=['winlink_forms/evil.py'], images_changed=['grav'], count=3, level='red')
h = page()
check('badge shows 3 changed', '3 changed' in h)
check('lists the files and the image', 'winlink_forms/app.py' in h and 'winlink_forms/evil.py' in h and 'different Docker image' in h)
check('System problems list has it in red', 'Tamper check:</strong>' in h and 'alert-danger' in h.split('id="systemProblems"')[0] + h.split('id="systemProblems"')[1][:50] if 'id="systemProblems"' in h else False)
check('admin sees Accept', 'Accept these changes' in h)

print('--- accept ---')
r = client.post('/manager/tamper/accept', data={'why': 'searchbar-20261026'})
a = json.load(open(os.path.join(T, 'accept.json')))
check('accept writes accept.json with who and why', r.status_code == 302 and a['by'] == 'tester' and a['why'] == 'searchbar-20261026', a)
check('button shows Accepting while waiting', 'Accepting' in page())

print('--- an operator cannot accept ---')
os.remove(os.path.join(T, 'accept.json'))
with client.session_transaction() as s:
    s['role'] = 'operator'
client.post('/manager/tamper/accept', data={'why': 'x'})
check('no accept.json from an operator', not os.path.exists(os.path.join(T, 'accept.json')))
check('operator sees no Accept button', 'Accept these changes' not in page())

print('--- the check stopped ---')
with client.session_transaction() as s:
    s['role'] = 'admin'
put(updated=(datetime.now(timezone.utc) - timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M:%SZ'))
h = page()
check('stale check shows "Not reporting" and a yellow problem', 'Not reporting' in h and 'has not reported' in h)

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
