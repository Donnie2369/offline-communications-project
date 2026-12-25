"""Clear Waiting to Send on the Clear out old records card (2026-10-29 20:14).

Only messages waiting to send; a second step lists exactly what goes; deletions are logged (Sent Messages and a
DELETED line in the ICS-309, with the reason); a message filed after the list was shown is kept; admin only."""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = [os.path.join(HERE, 'test_usbhandoff_20261017.py')]
__file__ = os.path.join(HERE, 'test_usbhandoff_20261017.py')
_src = open(os.path.join(HERE, 'test_usbhandoff_20261017.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the card, and switching it on ---')")[0], 'set-up', 'exec'))

import manager_settings   # noqa: E402
import message_log        # noqa: E402

fails9 = []


def check9(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '  %s' % (detail,)))
    if not cond:
        fails9.append(label)


app.config['RRI_ORIGIN_PLACE'] = ''
with app.app_context():
    manager_settings.save({'origin_place': 'Simi Valley CA', 'station_call': 'KJ6TTN', 'changed_by': 'opuser'})
for name, city in (('Maria Gonzalez', 'Ventura'), ('Linda Park', 'Oxnard'), ('Tom Reyes', 'Camarillo')):
    file_message(name=name, city=city, message_text='Safe at the shelter.', signature='Test Sender')
client.post('/save_text', json={'content': json.dumps({'Templateversion': 'ICS 213 vers 43.8', 'To': 'Incident Commander',
                                                       'Subjectline': 'Need 40 cots'}),
                                'filename': 'x.txt', 'form_name': '/form/ICS%20USA%20Forms/ICS213_Initial.html'})


def as_role(role, name):
    with client.session_transaction() as s:
        s['logged_in'] = True; s['role'] = role; s['username'] = name


def page(url):
    return client.get(url).get_data(as_text=True)


print('\n--- the card ---')
as_role('admin', 'opuser')
html = page('/manager?tab=system')
check9('Clear Waiting to Send is on the Clear out old records card',
       html.index('id="purgeCard"') < html.index('id="clearWaiting"') < html.index('id="tab-users"'))
check9('it says only messages waiting to send, and that deletions go in the ICS-309',
       'Only Waiting to Send' in html and 'DELETED</strong> line in the ICS-309' in html)
check9('the reason box comes filled in', 'value="Test messages cleared"' in html)

print('\n--- first press: the list, nothing deleted ---')
r = client.post('/manager', data={'section': 'clearwaiting', 'reason': 'Drill over'})
check9('the first press goes to the list', r.status_code == 302 and 'clear_preview=1' in r.headers.get('Location', ''))
html = page('/manager?tab=system&clear_preview=1')
items = re.findall(r'name="key" value="([^"]+)"', html)
check9('the list has the 3 public messages and the served-agency form', len(items) == 4, items)
check9('the second confirmation says what confirming does', all(t in html for t in (
    'Confirming deletes these 4 messages', 'not be sent', 'DELETED by opuser (Drill over): will not be sent',
    'cannot be undone', 'Yes, delete these 4')), re.findall(r'id="clearPreview".{0,400}', html, re.S)[:1])
waiting_before = page('/manager?tab=waiting')
check9('nothing was deleted by the first press', waiting_before.count('/manager/delete/') >= 4)
token = re.search(r'name="token" value="([^"]+)"', html).group(1)

print('\n--- a new message arrives, then the confirm ---')
file_message(name='Kim Lee', city='Moorpark', message_text='Arrived after the list.', signature='Test Sender')
r = client.post('/manager', data={'section': 'clearwaiting', 'action': 'confirm', 'token': 'wrong', 'key': items})
check9('a wrong confirmation deletes nothing', page('/manager?tab=waiting').count('/manager/delete/') >= 5)
r = client.post('/manager', data={'section': 'clearwaiting', 'action': 'confirm', 'token': token, 'key': items})
with client.session_transaction() as s:
    msgs = [m for _c, m in s.pop('_flashes', [])]
check9('it reports 4 deleted and 1 kept', any('4 deleted' in m and '1 that arrived after' in m for m in msgs), msgs)
left = page('/manager?tab=waiting')
check9('only the late message is still waiting', left.count('/manager/delete/') == 1 and 'Kim Lee' in left,
       left.count('/manager/delete/'))
with app.app_context():
    log = message_log.read()
dels = [e for e in log if e.get('event') == 'deleted']
check9('each deletion is logged with the name and reason', len(dels) == 4 and all(
    e.get('by') == 'opuser' and e.get('reason') == 'Drill over' for e in dels), dels)
src309 = open(os.path.join(os.path.dirname(HERE), 'ics309.py'), encoding='utf-8').read()
check9('the ICS-309 shows a deleted message as "DELETED by ... (reason)"', "'DELETED by %s%s: will not be sent." in src309)

print('\n--- operators cannot ---')
as_role('operator', 'steve')
r = client.post('/manager', data={'section': 'clearwaiting', 'action': 'confirm', 'token': token, 'key': items})
check9('an operator cannot clear Waiting to Send', page('/manager?tab=waiting').count('/manager/delete/') == 1)
as_role('admin', 'opuser')

print('\n--- the Delete buttons still work on their own ---')
f = re.search(r'action="([^"]*/manager/delete/public/[^"]+)"', left).group(1)
r = client.post(f, data={'reason': 'one by hand'})
with client.session_transaction() as s:
    msgs = [m for c, m in s.pop('_flashes', []) if c == 'success']
check9('the single Delete button deletes and says so', any('deleted (one by hand)' in m for m in msgs), msgs)
print('\nFAILED: %d' % len(fails9) if fails9 else '\nall passed')
sys.exit(1 if fails9 else 0)
