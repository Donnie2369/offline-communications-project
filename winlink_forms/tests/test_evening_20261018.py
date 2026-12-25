"""Evening changes, 2026-10-18 (project note pending-changes-20261018):
served-agency table with columns and sorting, served-agency forms always in
the Winlink outbox (collected at a pickup, withdrawn after a download), Delete
on every waiting message, the ZIM warning on Offline Resources only, and UTC
or local times.

Runs the real app against a temporary data folder and the stand-in for Pat
from test_public_intake.py.

    python3 tests/test_evening_20261018.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import agency_queue   # noqa: E402

GEN = os.path.join(FORMS, 'General Forms')
os.makedirs(GEN, exist_ok=True)
open(os.path.join(GEN, 'ICS213_Initial.html'), 'w').write(
    '<html><body><form id="myform" action="http://{FormServer}:{FormPort}">'
    '<input name="Subjectline"><textarea name="MsgToSend"></textarea>'
    '<input type="submit" id="Submit" value="Submit"></form></body></html>')
open(os.path.join(GEN, 'ICS213.txt'), 'w').write('Form: ICS213_Initial.html\nSubject: <var Subjectline>\nMsg: <var MsgToSend>\n')
SAVED = app.config['SUBMISSIONS_FOLDER']
app.config['PAT_SEND_ON_SAVE'] = True


def flashes():
    with client.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


def pane(html, key):
    start = html.index('id="tab-%s"' % key)
    nxt = html.find('class="tab-pane', start + 10)
    return html[start:nxt if nxt != -1 else len(html)]


def waiting():
    return pane(client.get('/manager?tab=waiting').get_data(as_text=True), 'waiting')


def sign_in(first, last, agency, ident):
    with client.session_transaction() as s:
        s.clear()
    client.post('/agency/signin', data={'first': first, 'last': last, 'agency': agency, 'id': ident})


def operator():
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = 'admin'
        s['username'] = 'tester'


def save(subject, msg='body'):
    return client.post('/save_text', json={
        'content': json.dumps({'Templateversion': 'ICS 213 v1', 'Subjectline': subject, 'MsgToSend': msg}),
        'filename': 'x.txt', 'form_name': '/form/General%20Forms/ICS213_Initial.html'}).get_json()


def queue_pass():
    with app.app_context():
        return agency_queue.run_pass()


def sub(name):
    with app.app_context():
        return agency_queue.sub_log(name)


print('\n--- served-agency forms go into the Winlink outbox, with Pat\'s id kept ---')
sign_in('Pat', 'Lee', 'American Red Cross', 'ARC-1234')
a = save('Water needed')
sign_in('Alex', 'Zimmer', 'Public Health', 'PH-9')
b = save('Cots needed')
check('both saved', a['success'] and b['success'], (a, b))
check('both are in Pat\'s outbox', sorted(pat.subjects('out')) == ['Cots needed', 'Water needed'], pat.subjects('out'))
la, lb = sub(a['filename']), sub(b['filename'])
check('each knows its copy in Pat', la['pat']['ok'] and la['pat']['mid'] and lb['pat']['mid']
      and la['pat']['mid'] != lb['pat']['mid'], (la, lb))
check('a pass finds nothing to do', queue_pass()['posted'] == 0)

print('\n--- the table on Waiting to Send ---')
operator()
html = waiting()
agency = html[:html.index('Messages from Public Health and Welfare Link')]
check('columns: Form, Last name, Agency, ID #, Saved, Winlink outbox', all(
    ('>%s' % h) in agency for h in ('Form', 'Last name', 'Agency', 'ID #', 'Saved', 'Winlink outbox')))
check('the form name comes from the form (ICS-213)', '<strong>ICS-213</strong>' in agency)
check('last name, agency and ID of who filed it', 'Lee' in agency and 'American Red Cross' in agency and 'ARC-1234' in agency
      and 'Zimmer' in agency and 'PH-9' in agency)
check('both say they are in the Winlink outbox', agency.count('In the Winlink outbox') >= 2)
check('the headings sort when clicked', agency.count('class="out-sort"') >= 6 and 'th.out-sort' in html)
check('each has View, Edit, Download and Delete', '/manager/edit/agency/' in agency and '/download/' in agency
      and agency.count('/manager/delete/agency/') == 2)
check('Delete asks first, and asks why', 'confirm(' in html and 'prompt(' in html and 'out-delete' in html)
check('the time is marked for UTC or local', 'class="ktime" data-utc="' in agency)

print('\n--- Pat did not take one: retried every minute, red banner meanwhile ---')
pat.fail = True
sign_in('Kim', 'Ortiz', 'CERT', 'C-7')
c = save('Blankets needed')
pat.fail = False
check('saved even so', c['success'])
check('noted as not in Pat', not sub(c['filename'])['pat']['ok'])
operator()
html = client.get('/manager?tab=waiting').get_data(as_text=True)
check('the red banner says a served-agency form is NOT in the Winlink outbox',
      '1 served-agency form NOT in the Winlink outbox' in html)
check('its row says so too', 'NOT in the Winlink outbox: retrying every minute' in pane(html, 'waiting'))
r = queue_pass()
check('the next pass posts it', r['posted'] == 1 and 'Blankets needed' in pat.subjects('out'), r)
check('and keeps its id', sub(c['filename'])['pat']['mid'])
check('banner gone', 'NOT in the Winlink outbox' not in client.get('/manager?tab=waiting').get_data(as_text=True))
check('the log says it went in', any(e['file'] == c['filename'] for e in log_lines('agency_pat_posted')))
# A copy taken out of Pat by someone else is put back.
mid = sub(c['filename'])['pat']['mid']
os.remove(os.path.join(pat._box('out'), mid + '.b2f'))
queue_pass()
check('a copy that vanished from Pat is posted again', 'Blankets needed' in pat.subjects('out')
      and sub(c['filename'])['pat']['mid'] != mid)

print('\n--- a form saved before this update is posted too ---')
open(os.path.join(SAVED, 'ICS213_Initial-2026-10-18_19:00:00-old.txt'), 'w').write(
    json.dumps({'Templateversion': 'ICS 213 v1', 'Subjectline': 'Older form', 'MsgToSend': 'x'}))
queue_pass()
queue_pass()
check('picked up on the second pass', 'Older form' in pat.subjects('out'), pat.subjects('out'))

print('\n--- download by hand: Pat\'s copy is taken back ---')
mid_b = sub(b['filename'])['pat']['mid']
client.post('/download/' + b['filename'])
r = queue_pass()
check('Pat\'s copy moved to its Archive', mid_b in [m for m, _ in pat.messages('archive')]
      and 'Cots needed' not in pat.subjects('out'), r)
check('logged', any(e['file'] == b['filename'] for e in log_lines('agency_withdrawn')))

print('\n--- a Winlink connection collects them ---')
before = set(n for n in os.listdir(SAVED) if n.endswith('.txt'))
taken = pat.pickup('W6ABC')
r = queue_pass()
check('every waiting form is collected', r['collected'] == len(before) and
      not [n for n in os.listdir(SAVED) if n.endswith('.txt')], (r, before))
check('the log names the station', all(e['who'] == 'W6ABC' for e in log_lines('agency_collected')) and
      len(log_lines('agency_collected')) == len(before))
html = waiting()
check('no longer waiting', 'No served-agency forms waiting' in html)
with app.app_context():
    import message_log as ml
    check('the log line reads plainly', 'collected over Winlink by W6ABC' in ml.describe(log_lines('agency_collected')[-1]))

print('\n--- Delete a served-agency form ---')
sign_in('Dana', 'Price', 'Fire Department', 'F-12')
d = save('Diesel needed')
mid_d = sub(d['filename'])['pat']['mid']
client.get('/agency/signout')
r = client.post('/manager/delete/agency/' + d['filename'], data={'reason': 'duplicate'})
check('an agency sign-in cannot delete', r.status_code == 302 and '/login' in r.headers['Location']
      and os.path.exists(os.path.join(SAVED, d['filename'])))
operator()
client.post('/manager/delete/agency/' + d['filename'], data={'reason': 'duplicate'})
check('deleted: gone from waiting', not os.path.exists(os.path.join(SAVED, d['filename'])), flashes())
check('Pat\'s copy is in its Archive', mid_d in [m for m, _ in pat.messages('archive')])
kept = [n for n in os.listdir(RECORDS) if '_deleted_' in n]
check('the form itself is kept', kept and 'Diesel needed' in open(os.path.join(RECORDS, kept[-1])).read())
de = log_lines('deleted')[-1]
check('the log has who and why', de['by'] == 'tester' and de['reason'] == 'duplicate' and 'Dana Price' in de['sender'], de)
page = client.get('/manager?tab=sent').get_data(as_text=True)
check('Sent Messages shows it deleted, by whom', 'Deleted by tester' in page and 'duplicate' in page)
with app.app_context():
    import ics309
    row = ics309.row_for(de, 'KJ6TTN')
check('the ICS-309 too', 'DELETED by tester' in row['message'], row)
queue_pass()
check('a later pass leaves it alone', 'Diesel needed' not in pat.subjects('out'))

print('\n--- Delete public messages: in the queue, single in Pat, in a batch ---')
set_mode('single')
file_message(name='Single Person')
rec_single = sorted(n for n in os.listdir(RECORDS) if n.startswith('public-message-'))[-1]
check('the single is in Pat', any('Single' in s or 'SINGLE' in s.upper() for s in pat.subjects('out')) or len(pat.waiting()) >= 1)
outs = len(pat.waiting())
html = waiting()
check('public rows have Delete', '/manager/delete/public/' in html)
client.post('/manager/delete/public/' + rec_single, data={'reason': 'test'})
check('the single came back out of Pat', len(pat.waiting()) == outs - 1, flashes())
data = json.load(open(os.path.join(RECORDS, rec_single)))
check('marked deleted, by whom', data['delivery']['status'] == 'deleted' and data['deleted']['by'] == 'tester')
set_mode('batch')
for i in range(3):
    file_message(name='Queued %d' % i)
recs = sorted(n for n in os.listdir(RECORDS) if n.startswith('public-message-'))[-3:]
client.post('/manager/delete/public/' + recs[0], data={'reason': ''})
st = store()
check('a queued message leaves the queue', len(st.list(PENDING)) == 2, flashes())
dl = log_lines('deleted')[-1]
check('the log has its number', dl.get('seq') == json.load(open(os.path.join(RECORDS, recs[0])))['seq'], dl)
with app.app_context():
    import message_numbers
    rows = {r['seq']: r for r in message_numbers.check()['rows']}
check('the numbers check says it was deleted, not missing', rows[dl['seq']]['level'] == 'dropped'
      and 'Deleted by tester' in rows[dl['seq']]['where'], rows.get(dl['seq']))
# The other two packed into a batch file, then one deleted from it.
client.post('/rri/console/build-all')
flashes()
st = store()
packed = [r for r in st.list(BATCHED) if r.get('batch_id') and not r.get('dropped_utc')]
check('two in a batch file', len(packed) == 2, packed)
in_batch = [n for n in recs[1:] if json.load(open(os.path.join(RECORDS, n)))['seq'] == packed[0]['seq']][0]
client.post('/manager/delete/public/' + in_batch, data={'reason': 'sender asked'})
msg = flashes()
st = store()
left = [r for r in st.list(BATCHED) if r.get('batch_id') == packed[0]['batch_id'] and not r.get('dropped_utc')]
check('deleted from the batch file, the other stays in it', len(left) == 1 and any('written again' in m for m in msg), msg)
meta = st.batch_meta(packed[0]['batch_id'])
body = open(st.batch_path(meta), encoding='utf-8').read()
check('the file no longer carries it', ('NR %s' % packed[0]['seq']) not in body.upper().replace('  ', ' ')
      or str(packed[0]['seq']) not in body.split('\n', 3)[0], body[:200])
page = client.get('/manager?tab=sent').get_data(as_text=True)
check('Sent Messages lists the public deletion', ('Message %s' % dl['seq']) in page)
client.post('/manager/delete/public/' + recs[0])
check('deleting twice says so', any('already deleted' in m for m in flashes()))

print('\n--- the ZIM "looks stuck" warning: Offline Resources tab only ---')
with app.app_context():
    import library_manager
    real = library_manager.zim_alert
library_manager.zim_alert = lambda: __import__('markupsafe').Markup('<div class="zim-stuck-test">ZIM STUCK</div>')
app.jinja_env.globals['zim_alert'] = library_manager.zim_alert
page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('shown once on the page, inside the Offline Resources tab', page.count('ZIM STUCK') == 1
      and 'ZIM STUCK' in pane(page, 'wiki'))
check('not in the banner above every tab', 'ZIM STUCK' not in page[:page.index('id="tab-')])
library_manager.zim_alert = real
app.jinja_env.globals['zim_alert'] = real

print('\n--- UTC or local time ---')
page = client.get('/manager?tab=general').get_data(as_text=True)
check('UTC / Local buttons beside the C/F buttons', '/manager/time-display' in page and '>UTC</button>' in page
      and '>Local</button>' in page)
check('UTC to start with, nothing converted', "'utc' !== 'local'" in page)
client.post('/manager/time-display', data={'time_display': 'local'})
page = client.get('/manager?tab=sent').get_data(as_text=True)
check('Local is saved for the station', "'local' !== 'local'" in page)
check('the Sent and log times are marked for the browser to convert', page.count('class="ktime"') > 3
      and 'kj6ttnLocalTimes' in page)
r = client.post('/manager/time-display', data={'time_display': 'mars'})
check('nonsense is refused', any('UTC or local' in m for m in flashes()))
client.post('/manager/time-display', data={'time_display': 'utc'})
with app.app_context():
    import manager_settings as ms
    check('back to UTC', ms.load()['time_display'] == 'utc')
    from agency_queue import ktime
    check('the time mark', str(ktime('2026-10-18T21:05:33Z')) ==
          '<span class="ktime" data-utc="2026-10-18T21:05:00Z">2026-10-18 21:05 UTC</span>')
    check('odd values pass through untouched', str(ktime('<b>')) == '&lt;b&gt;' and str(ktime('')) == '')

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
