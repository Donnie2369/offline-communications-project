"""Never lose a message, and the new Waiting to Send (2026-10-17, to-do items 6-12).

Runs the real app against a temporary data folder and the stand-in for Pat
from test_public_intake.py, so it touches no real data.

    python3 tests/test_msgsafe_20261017.py          (from winlink_forms/)

Exit status is 0 if everything passed.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
from collections import namedtuple

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
import tempfile  # noqa: E402
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import disk_guard          # noqa: E402
import library_shared      # noqa: E402
import message_numbers     # noqa: E402
import rri_batch           # noqa: E402
import public_intake       # noqa: E402

# The radiogram form, with the same boxes as the real one (as in test_msgedit_20261017.py).
FORM_DIR = os.path.join(FORMS, 'Radiogram & RRI Forms')
os.makedirs(FORM_DIR, exist_ok=True)
_boxes = ''.join('<input name="%s" id="%s">' % (n, n) for n in (
    'To1 Address City State ZIP HPhone PhoneExtention Email Opnote1 Sig SeqNum Callsign place '
    'check Date Time1 SVC testCall Subjectline Mailthisto MsgToSend').split())
with open(os.path.join(FORM_DIR, 'RRI Welfare Radiogram.html'), 'w') as f:
    f.write('<html><head></head><body><form action="http://{FormServer}:{FormPort}" method="post" id="myform">'
            + _boxes + '<textarea name="MessageTXT" id="MessageTXT"></textarea>'
            '<input type="submit" id="Submit" value="Submit"></form></body></html>')

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'


def flashes():
    with client.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


def manager(tab='waiting'):
    return client.get('/manager?tab=' + tab).get_data(as_text=True)


def pane(html, key):
    start = html.index('id="tab-%s"' % key)
    nxt = html.find('class="tab-pane', start + 10)
    return html[start:nxt if nxt != -1 else len(html)]


def saved(name):
    with open(os.path.join(RECORDS, name), encoding='utf-8') as f:
        return json.load(f)


def numbers():
    with app.app_context():
        return message_numbers.check()


def row(c, seq):
    return next((r for r in c['rows'] if r['seq'] == seq), None)


with app.app_context():
    manager_settings.save({'precedence': 'W', 'batch_size': 25})

# ------------------------------------------------------------------------------------
print('\n--- 6. message numbers: every number accounted for ---')
set_mode('single')
file_message(name='Single One')
s1 = last_record()['seq']
set_mode('batch')
file_message(name='Queue One')
q1 = last_record()['seq']
file_message(name='Held One')
h1 = last_record()['seq']
_st = store()
for _r in _st.list(PENDING):
    if _r['seq'] == h1:
        _st.move(_r, REVIEW)
c = numbers()
check('the check runs from the first number to the last given out', c['start'] <= s1 and c['end'] == h1, (c['start'], c['end']))
check('a single message in the Winlink outbox is "waiting"', row(c, s1)['level'] == 'waiting'
      and 'Winlink outbox' in row(c, s1)['where'], row(c, s1))
check('a queued message is "waiting", in the queue', row(c, q1)['level'] == 'waiting' and 'queue' in row(c, q1)['where'])
check('a held message needs an operator', row(c, h1)['level'] == 'attention', row(c, h1))
check('nothing missing', c['counts']['missing'] == 0, c['counts'])
pat.pickup('KJ6ABC')
run_pass()
c = numbers()
check('once collected, a message is "gone", with who took it', row(c, s1)['level'] == 'gone'
      and 'KJ6ABC' in row(c, s1)['where'], row(c, s1))

# A number given out and nothing saved: what a full disk or a crash would leave.
with app.app_context():
    gap = message_numbers.next_number()
    rri_batch.raise_seq_floor(gap + 1)
file_message(name='After The Gap')
after = last_record()['seq']
c = numbers()
check('a number given out with nothing saved is red', row(c, gap)['level'] == 'missing'
      and 'nothing about this message was saved' in row(c, gap)['where'], row(c, gap))
check('the numbers either side are fine', row(c, after)['level'] == 'waiting')
html = manager('waiting')
check('Waiting to Send shows the numbers box with the gap in red',
      'Message numbers' in html and '1 unaccounted for' in html and str(gap) in html)
check('the red banner names it on every Manager tab', '1 message number unaccounted for: %d' % gap in manager('general'))
page = client.get('/manager/numbers').get_data(as_text=True)
check('the numbers page lists it in red', 'table-danger' in page and 'nothing about this message was saved' in page)
check('guard.json carries it for the banner refresh',
      client.get('/manager/guard.json').get_json()['numbers_bad'] == 1)
ics = client.get('/manager/ics309').get_data(as_text=True)
check('the ICS-309 lists the numbers in its period, the gap UNACCOUNTED FOR',
      '9. Message numbers' in ics and 'UNACCOUNTED FOR' in ics and ('<td class="nowrap" style="width:10%%">%d</td>' % gap) in ics)

client.post('/manager/numbers/note', data={'seq': str(gap), 'note': 'test gap, nothing was filed'})
c = numbers()
check('an operator can account for a red number, with a note, and it is logged',
      row(c, gap)['level'] == 'dropped' and 'test gap, nothing was filed' in row(c, gap)['where']
      and any(e.get('seq') == gap for e in log_lines('number_noted')), row(c, gap))
flashes()

# Dropped on purpose is not missing.
held_rec = [r for r in store().list(REVIEW) if r['seq'] == h1][0]
client.post('/rri/console/drop/%s' % held_rec['id'], data={'back': 'waiting'})
check('a drop is written to the message log', any(e.get('seq') == h1 for e in log_lines('dropped')))
check('a dropped number shows as dropped on purpose', row(numbers(), h1)['level'] == 'dropped', row(numbers(), h1))

resp = client.post('/manager/numbers/count-from', data={'action': 'new_event'})
c = numbers()
check('"New event" starts counting at the next number', c['count_from'] == after + 1 and c['counts']['missing'] == 0,
      (c['count_from'], c['counts']))
client.post('/manager/numbers/count-from', data={'from': str(after)})
check('"Count from" can be set by hand', numbers()['start'] == after)
flashes()

# ------------------------------------------------------------------------------------
print('\n--- 8. the public form never shows a bare server error ---')
real_queue = rri_batch.intake_queue


def broken_queue(record, after_put=None):
    raise OSError(28, 'No space left on device')


rri_batch.intake_queue = broken_queue
resp = file_message(name='Disk Full Person', message_text='Please call me at the shelter.')
html = resp.get_data(as_text=True)
lost = numbers()['end']
check('the sender sees "not saved yet", show this page to the radio operator', resp.status_code == 507
      and 'not saved yet' in html and 'show this page to the radio operator' in html, resp.status_code)
check('what they wrote is still there, with Try again', 'Please call me at the shelter.' in html and 'Try again' in html)
check('no "Internal Server Error"', 'Internal Server Error' not in html)
rri_batch.intake_queue = real_queue
html = manager('general')
check('the Manager shows a red banner: a public message was NOT accepted',
      'A public welfare message was NOT accepted' in html and 'No space left on device' in html, html[:200])
check('and the number it was given is red in the numbers check', row(numbers(), lost)['level'] == 'missing')
resp = client.post('/manager/guard/ack', data={'back': '/manager?tab=general'})
check('"I have dealt with these" clears the failure from the banner',
      'NOT accepted' not in manager('general'))

real_save = public_intake._save_record


def broken_after(*a, **k):
    raise RuntimeError('something after the queue broke')


public_intake._save_record = broken_after
resp = file_message(name='Safe Anyway')
html = resp.get_data(as_text=True)
public_intake._save_record = real_save
check('if it was already safe, the sender is told it was received, with its number',
      resp.status_code == 200 and 'Your message has been received' in html and 'Message number' in html, resp.status_code)
check('and no failure is raised for a message that is safe', 'NOT accepted' not in manager('general'))

# ------------------------------------------------------------------------------------
print('\n--- 7. room kept for messages ---')
Usage = namedtuple('Usage', 'total used free')
real_usage = disk_guard.shutil.disk_usage
TB = 1000 ** 4


def fake_usage(free):
    return lambda path: Usage(2 * TB, 2 * TB - free, free)


disk_guard.RESERVE_GB, disk_guard.RESERVE_PCT = 50, 5
check('the reserve is the larger of 50 GB or 5% (2 TB disk: 100 GB)',
      (disk_guard.shutil.__setattr__('disk_usage', fake_usage(500 * 10 ** 9)) or disk_guard.reserve_for('.') == 100 * 10 ** 9),
      disk_guard.reserve_for('.'))
disk_guard.shutil.disk_usage = fake_usage(105 * 10 ** 9)
html = manager('general')
check('near the reserve: a yellow banner', 'alert-warning' in html and 'getting close' in html)
disk_guard.shutil.disk_usage = fake_usage(60 * 10 ** 9)
html = manager('wiki')
check('below the reserve: a red banner on every tab saying uploads are stopped and messages still saved',
      'alert-danger' in html and 'Downloads, ZIM copies, uploads and videos are stopped' in html)
big = b'x' * (400 * 1024)
resp = client.post('/manager/documents/add', data=big, content_type='application/octet-stream',
                   headers={'Accept': 'application/json'})
check('an upload on the Manager is refused (507) below the reserve', resp.status_code == 507
      and 'free for messages' in resp.get_json()['error'], resp.status_code)
resp = client.post('/manager/documents/add', data=big, content_type='application/octet-stream',
                   headers={'Accept': 'text/html,application/xhtml+xml'})
check('a page upload goes back with the reason', resp.status_code == 302 and any('free for messages' in m for m in flashes()))
file_message(name='Still Accepted')
check('public messages still go in below the reserve', last_record()['form_data']['name'] == 'Still Accepted')
disk_guard.shutil.disk_usage = fake_usage(500 * 10 ** 6)
check('below 1 GB: "FULL" in the banner', 'The message disk is FULL' in manager('general'))
disk_guard.shutil.disk_usage = real_usage
disk_guard.RESERVE_GB, disk_guard.RESERVE_PCT = 0, 0
os.environ['MESSAGE_RESERVE_GB'], os.environ['MESSAGE_RESERVE_PCT'] = '50', '5'
check('the library helper and ZIM maker use the same rule', library_shared.message_reserve(WORK) >= 50 * 10 ** 9)
os.environ['MESSAGE_RESERVE_GB'], os.environ['MESSAGE_RESERVE_PCT'] = '0', '0'
src = open(os.path.join(APP_ROOT, 'library_helper.py')).read() + open(os.path.join(APP_ROOT, 'zim_maker.py')).read() \
    + open(os.path.join(APP_ROOT, 'media_view.py')).read()
check('downloads, ZIM copies and videos check it', src.count('message_reserve') >= 3 and 'disk_guard.reserve_for' in src)

# ------------------------------------------------------------------------------------
print('\n--- served-agency forms: never saved over another, and a failure said plainly ---')
GEN = os.path.join(FORMS, 'General Forms')
os.makedirs(GEN, exist_ok=True)
with open(os.path.join(GEN, 'ICS213_Initial.html'), 'w') as f:
    f.write('<html><head></head><body><form id="myform" action="http://{FormServer}:{FormPort}" method="post">'
            '<input name="Templateversion" value="ICS 213 v1"><input name="Subjectline" id="Subjectline">'
            '<input name="MsgToSend" id="MsgToSend"><textarea name="Message" id="Message"></textarea>'
            '<input type="hidden" id="parseme" name="parseme"><input type="submit" value="Submit"></form>'
            '<script>function formDataToObject(f){}</script></body></html>')
with open(os.path.join(GEN, 'ICS213.txt'), 'w') as f:
    f.write('Form: ICS213_Initial.html\nSubject: <var Subjectline>\nMsg: <var MsgToSend>\n')
SAVED = app.config['SUBMISSIONS_FOLDER']


def save_form(subject, message):
    content = json.dumps({'Templateversion': 'ICS 213 v1', 'Subjectline': subject, 'MsgToSend': message,
                          'Message': message})
    return client.post('/save_text', json={'content': content, 'filename': 'x.txt',
                                            'form_name': '/form/General%20Forms/ICS213_Initial.html'})


r1 = save_form('Water needed', 'Need 40 cases of water').get_json()
r2 = save_form('Cots needed', 'Need 20 cots').get_json()
check('two forms saved in the same minute are two files', r1['success'] and r2['success']
      and r1['filename'] != r2['filename'] and os.path.exists(os.path.join(SAVED, r1['filename']))
      and os.path.exists(os.path.join(SAVED, r2['filename'])), (r1, r2))
with open(os.path.join(SAVED, r1['filename'])) as f:
    first = json.load(f)
check('and the first was not overwritten', first['Subjectline'] == 'Water needed')
real_open = open


def failing_open(path, mode='r', *a, **k):
    if 'x' in mode:
        raise OSError(28, 'No space left on device')
    return real_open(path, mode, *a, **k)


app_module.open = failing_open
resp = save_form('Lost form', 'x')
del app_module.open
check('a form that cannot be saved says NOT SAVED, tell the radio operator', resp.status_code == 507
      and 'NOT SAVED' in resp.get_json()['error'] and 'radio operator' in resp.get_json()['error'])
check('and the Manager banner shows it', 'A served-agency form was NOT saved' in manager('general'))
client.post('/manager/guard/ack', data={'back': '/manager'})
flashes()

# ------------------------------------------------------------------------------------
print('\n--- 9. Waiting to Send layout ---')
for i in range(12):
    file_message(name='Many %02d' % i)
html = pane(manager('waiting'), 'waiting')
check('no "Outgoing messages" bar, the Times UTC note kept', 'Outgoing messages' not in html and 'Times UTC' in html)
check('no collapse arrows', 'out-toggle' not in html and 'data-bs-toggle="collapse"' not in html)
check('Served Agency link first, then Public Health and Welfare Link',
      0 < html.index('Messages from Served Agency link') < html.index('Messages from Public Health and Welfare Link'))
check('served-agency forms are in their group, by form and subject, with View, Edit and Download',
      'ICS 213 v1 : Water needed' in html[:html.index('Messages from Public Health and Welfare Link')]
      and '/manager/edit/agency/' in html and '/download/' in html)
check('a group of more than 10 scrolls in a box, with find by number or name',
      'out-scroll-capped' in html and 'Find by number or name' in html and 'messages, scroll for more' in html)
check('every message is still on the page (the box scrolls)', all(('Many %02d' % i) in html for i in range(12)))

# ------------------------------------------------------------------------------------
print('\n--- 11. Edit for served-agency forms (Pat copy off) ---')
name = r2['filename']
page = client.get('/manager/edit/agency/' + name).get_data(as_text=True)
check('Edit opens the real form, filled in', 'Cots needed' in page and 'Editing ' + name in page
      and 'action="/manager/edit/agency/%s"' % name in page and '{FormServer}' not in page)
with client.session_transaction() as s:
    tok = s.get('edit_token')
before_mtime = os.stat(os.path.join(SAVED, name)).st_mtime
new = json.dumps({'Templateversion': 'ICS 213 v1', 'Subjectline': 'Cots needed', 'MsgToSend': 'Need 35 cots',
                  'Message': 'Need 35 cots'})
resp = client.post('/manager/edit/agency/' + name, json={'content': new, 'token': tok})
d = resp.get_json()
check('saving says what changed', d['ok'] and 'MsgToSend' in d['message'] and 'Message' in d['message'], d)
with open(os.path.join(SAVED, name)) as f:
    now = json.load(f)
check('the waiting file is rewritten in the same Winlink save-data format', now['Message'] == 'Need 35 cots'
      and now['Templateversion'] == 'ICS 213 v1')
check('it keeps its place in the list (time unchanged)', os.stat(os.path.join(SAVED, name)).st_mtime == before_mtime)
kept = os.path.join(RECORDS, 'agency-edits', name + '.original')
check('the original is kept beside it', os.path.exists(kept) and 'Need 20 cots' in open(kept).read())
ag = log_lines('agency_edited')
check('the message log has the edit, who and each box old and new', ag and ag[-1]['by'] == 'tester'
      and {'box': 'Message', 'old': 'Need 20 cots', 'new': 'Need 35 cots'} in ag[-1]['changes'], ag)
resp = client.post('/manager/edit/agency/' + name, json={'content': new, 'token': tok})
check('saving again unchanged changes nothing', 'Nothing was changed' in resp.get_json()['message']
      and len(log_lines('agency_edited')) == 1)
resp = client.post('/manager/edit/agency/' + name, json={'content': new, 'token': 'wrong'})
check('a stale page is refused', resp.status_code == 403)

# ------------------------------------------------------------------------------------
print('\n--- 10. the edit log you can see ---')
view = client.get('/manager/view/agency/' + name).get_data(as_text=True)
check('the View page lists the edits: who, and each box old -> new', 'Edits (1)' in view and 'tester' in view
      and 'Need 20 cots' in view and 'Need 35 cots' in view and '/manager/edit/agency/' in view)
html = pane(manager('waiting'), 'waiting')
check('Waiting to Send has an Edits list', 'Edits (1)' in html and 'Need 35 cots' in html)
check('Sent Messages has it too', 'Edits (1)' in pane(manager('sent'), 'sent'))
with app.app_context():
    import ics309
    rws = [ics309.row_for(e, 'KJ6TTN') for e in message_log.read() if e.get('event') == 'agency_edited']
check('the ICS-309 lists it', rws and 'changed by tester' in rws[0]['message'])

# ------------------------------------------------------------------------------------
print('\n--- 11. Edit for served-agency forms, with the copy in Pat swapped ---')
app.config['PAT_SEND_ON_SAVE'] = True
r3 = save_form('Generator fuel', 'Need 50 gallons').get_json()
check('the form went to Pat as well', r3['pat'] and r3['pat']['success'], r3)
old = [m for m, s in pat.messages('out') if s == 'Generator fuel']
check('one copy in Pat\'s outbox', len(old) == 1, pat.messages('out'))
client.get('/manager/edit/agency/' + r3['filename'])
with client.session_transaction() as s:
    tok = s.get('edit_token')
new = json.dumps({'Templateversion': 'ICS 213 v1', 'Subjectline': 'Generator fuel', 'MsgToSend': 'Need 80 gallons',
                  'Message': 'Need 80 gallons'})
d = client.post('/manager/edit/agency/' + r3['filename'], json={'content': new, 'token': tok}).get_json()
check('saved, and the corrected copy is in the Winlink outbox', d['ok'] and 'corrected copy is in the Winlink outbox'
      in d['message'], d)
check('the old copy went to Pat\'s Archive, not deleted', old[0] in [m for m, _ in pat.messages('archive')])
out = [m for m, s in pat.messages('out') if s == 'Generator fuel']
check('one corrected copy waiting', len(out) == 1 and out[0] != old[0], out)
body = open(os.path.join(pat._box('out'), out[0] + '.b2f'), encoding='latin-1').read()
check('carrying the change', 'Need 80 gallons' in body)
r4 = save_form('Generator fuel', 'second form, same subject').get_json()
client.get('/manager/edit/agency/' + r4['filename'])
with client.session_transaction() as s:
    tok = s.get('edit_token')
d = client.post('/manager/edit/agency/' + r4['filename'], json={'content': json.dumps(
    {'Templateversion': 'ICS 213 v1', 'Subjectline': 'Generator fuel', 'MsgToSend': 'changed', 'Message': 'changed'}),
    'token': tok}).get_json()
check('two copies with the same subject in Pat: refused, nothing changed', not d['ok'] and 'cannot' in d['message']
      and 'second form' in open(os.path.join(SAVED, r4['filename'])).read(), d)
app.config['PAT_SEND_ON_SAVE'] = False
client.post('/download/' + r3['filename'])
check('a downloaded form can no longer be edited', client.get('/manager/edit/agency/' + r3['filename']).status_code == 302
      and any('no longer waiting' in m for m in flashes()))
view = client.get('/manager/view/agency/' + [n for n in os.listdir(SAVED) if '_downloaded_' in n
                                              and 'Generator' not in n and n.endswith('.json')][-1]).status_code
check('its View still opens', view == 200)

# ------------------------------------------------------------------------------------
print('\n--- 12. edit a message already inside a batch file ---')
with app.app_context():
    manager_settings.save({'batch_size': 5})
for i in range(5):
    file_message(name='Batchy %d' % i)
with app.app_context():
    rri_batch.tick()
run_pass()
batched = [r for r in store().list(BATCHED) if r.get('batch_id') and not r.get('dropped_utc')]
bid = batched[-1]['batch_id']
target = [r for r in batched if r['batch_id'] == bid][0]
fname = [n for n in records() if saved(n)['seq'] == target['seq']][0]
with app.app_context():
    meta = store().batch_meta(bid)
pat_batch = [m for m in pat.waiting() if meta['filename'] in pat.attached('out')]
check('the batch file is in Pat\'s outbox', meta['filename'] in pat.attached('out'), pat.attached('out'))
old_mids = set(pat.waiting())
page = client.get('/manager/edit/public/' + fname).get_data(as_text=True)
check('Edit opens it, saying the file comes back from Pat', 'Save takes the file back from Pat' in page,
      re.findall(r'<strong>([^<]*)</strong>', page)[:2])


def edit_public(name, **boxes):
    client.get('/manager/edit/public/' + name)
    with client.session_transaction() as s:
        tk = s.get('edit_token')
    rec = saved(name)['record']
    a, r = rec['addressee'], rec['route']
    data = {'_edit_token': tk, 'To1': a['name'], 'Address': a['address'], 'City': a['city'], 'State': r['state'],
            'ZIP': '' if r.get('zip_assumed') else r['zip'], 'HPhone': a['phone'], 'Email': a['email'],
            'Opnote1': a['op_note'], 'MessageTXT': rec['message_text'], 'Sig': rec['signature']}
    data.update(boxes)
    return client.post('/manager/edit/public/' + name, data=data)


edit_public(fname, To1='Batch Changed', MessageTXT='ALL WELL HERE X LOVE')
msg = flashes()
check('saved: the batch file written again and put back', any('written again with the same numbers and put back' in m
                                                               for m in msg), msg)
with app.app_context():
    text = store().read_batch(bid)
    meta2 = store().batch_meta(bid)
check('same file name, same message numbers', meta2['filename'] == meta['filename']
      and [m['seq'] for m in meta2['messages']] == [m['seq'] for m in meta['messages']])
check('the file carries the change', 'BATCH CHANGED' in text and 'ALL WELL HERE' in text)
check('the old copy went to Pat\'s Archive', len(old_mids & {m for m, _ in pat.messages('archive')}) == 1)
check('the corrected file is back in Pat\'s outbox', meta['filename'] in pat.attached('out')
      and len(pat.waiting()) == len(old_mids), (pat.attached('out'), pat.waiting()))
check('the log has the edit and the second posting', log_lines('edited')[-1]['seq'] == target['seq']
      and sum(1 for e in log_lines('batch_pat_posted') if e.get('batch_id') == bid) == 2)

# Pat takes the file back but will not take the corrected one: tried again every minute.
import pat_pickup  # noqa: E402
real_post = pat_pickup.post_batch
pat_pickup.post_batch = lambda meta, content: (False, 'simulated refusal', 'QTC')
edit_public(fname, To1='Second Change')
pat_pickup.post_batch = real_post
msg = flashes()
with app.app_context():
    meta3 = store().batch_meta(bid)
check('if Pat will not take the corrected file, the operator is told and it is marked to post again',
      any('tried again every minute' in m for m in msg) and meta3.get('repost') and meta['filename'] not in pat.attached('out'),
      msg)
run_pass()
with app.app_context():
    meta4 = store().batch_meta(bid)
check('the next background pass posts it, and clears the mark', meta['filename'] in pat.attached('out')
      and not meta4.get('repost'))
pat.pickup('KJ6XYZ')
run_pass()
page = client.get('/manager/edit/public/' + fname).get_data(as_text=True)
check('once collected it can no longer be changed', 'cannot be edited' in page and 'already been collected' in page,
      re.findall(r'<strong>([^<]*)</strong>', page)[:2])
c = numbers()
check('and the numbers check shows the batch as gone', row(c, target['seq'])['level'] == 'gone', row(c, target['seq']))

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
