"""Note 28 (2026-10-29): operators may be allowed into the "Admin Only - Not Shelter Friendly" File Browser
folder, off by default; admins always can."""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_users_20261018.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the Users tab ---')")[0], 'test_users_20261018.py (set-up)', 'exec'))
import manager_users  # noqa: E402

fails5 = []


def check5(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '  %s' % (detail,)))
    if not cond:
        fails5.append(label)


login('admin', 'admin-test-pw')
u = users_pane()
check5('the Users tab has a Not Shelter Friendly column and the tick box on Add a person, unticked',
       'Not Shelter Friendly</th>' in u and 'id="nsfNew"' in u and 'id="nsfNew" checked' not in u)
client.post('/manager/users/add', data={'username': 'op1', 'role': 'operator', 'password': 'longenough1', 'password2': 'longenough1'})
client.post('/manager/users/add', data={'username': 'op2', 'role': 'operator', 'password': 'longenough1', 'password2': 'longenough1',
                                        'nsf': 'on'})
with app.app_context():
    check5('a new operator cannot open it unless ticked', not manager_users.can_open_nsf('op1') and manager_users.can_open_nsf('op2'))
    check5('the admin always can', manager_users.can_open_nsf('admin'))
client.post('/manager/users/op1/details', data={'name': '', 'call': '', 'note': '', 'role': 'operator', 'nsf': 'on'})
with app.app_context():
    check5('an admin can tick it for an operator later', manager_users.can_open_nsf('op1'))
client.post('/manager/users/op1/details', data={'name': '', 'call': '', 'note': '', 'role': 'operator'})
with app.app_context():
    check5('and take it away again', not manager_users.can_open_nsf('op1'))
with app.app_context():
    changes = open(os.path.join(manager_users._folder(), 'changes.jsonl'), encoding='utf-8').read()
check5('each change is written down with who did it', 'Not Shelter Friendly folder allowed' in changes
       and 'Not Shelter Friendly folder taken away' in changes)
print('\nFAILED: %d' % len(fails5) if fails5 else '\nall passed')
sys.exit(1 if fails5 else 0)
