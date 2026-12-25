"""Single messages from the Manager (17 Nov 2026): the file to LOAD in Winlink Express, from the
Waiting and Sent tabs and the View page, named like the stick's files; the text copy named so it
can't be mistaken for it, with its whole name kept.

    python3 tests/test_winlink_file_20261117.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import sys
import tempfile
from urllib.parse import unquote

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import form_view  # noqa: E402


def login(user='admin', pw='admin-test-pw'):
    with client.session_transaction() as s:
        s.clear()
    client.post('/login', data={'username': user, 'password': pw})


def disposition_name(resp):
    cd = resp.headers.get('Content-Disposition', '')
    if "filename*=UTF-8''" in cd:
        return unquote(cd.split("filename*=UTF-8''", 1)[1].split(';')[0])
    return cd.split('filename="', 1)[1].split('"', 1)[0] if 'filename="' in cd else ''


login()
print('\n--- the file name helper keeps the whole name ---')
cd = form_view.attachment('00025 - Radiogram text - read or paste - not for LOAD.txt')
check('plain name and the RFC 5987 name are both given', 'filename="00025 - Radiogram text' in cd and "filename*=UTF-8''" in cd, cd)
cd = form_view.attachment('00007 - RRI Welfare Radiogram v. 2.7 - 2026-11-03 03_12Z - JOSÉ.txt')
check('a name with an accent keeps it in filename* and has a plain fallback', 'JOS%C3%89' in cd and 'filename="00007' in cd, cd)
check('slashes, colons and quotes can\'t get into a name', '/' not in form_view.attachment('a/b:c"d.txt').split('filename*')[0])

print('\n--- single mode: Waiting to Send, View and Sent all offer the Winlink Express file ---')
set_mode('single')
file_message(name='Ann Brown')
rec = last_record()
seq = rec['seq']
files = sorted(f for f in os.listdir(app.config['SUBMISSION_RECORDS_FOLDER']) if f.endswith('.json'))
fname = [f for f in files if str(seq) in f][-1] if [f for f in files if str(seq) in f] else files[-1]
r = client.get('/manager/winlink/public/%s' % fname)
name = disposition_name(r)
check('the Winlink Express file downloads', r.status_code == 200, r.status_code)
check('named number - form - time - signature (like the stick)', name.startswith('%05d - RRI Welfare Radiogram' % seq)
      and name.endswith('.txt'), name)
body = r.get_data(as_text=True)
check('it is the form\'s own Save data (boxes to LOAD), not the radiogram text', 'MsgToSend' in body or 'To1' in body, body[:200])
t = client.get('/manager/download/public/%s' % fname)
tname = disposition_name(t)
check('the text copy is named so nobody LOADs it, with the same number',
      tname == '%05d - Radiogram text - read or paste - not for LOAD.txt' % seq, tname)
check('the text copy is the radiogram itself (ends AR)', t.get_data(as_text=True).strip().endswith('AR'))
view = client.get('/manager/view/public/%s' % fname).get_data(as_text=True)
check('the View page offers Download for Winlink Express and the radiogram text',
      'Download for Winlink Express (LOAD)' in view and 'Radiogram text (read or paste)' in view)
sent = client.get('/manager?tab=sent').get_data(as_text=True)
check('the Sent tab row has For Winlink Express and Text', 'For Winlink Express' in sent and '>Text</a>' in sent)

print('\n--- batch mode: a queued message still gives its Winlink Express file ---')
set_mode('batch')
file_message(name='Carl Dee')
b = last_record()
files = sorted(f for f in os.listdir(app.config['SUBMISSION_RECORDS_FOLDER']) if f.endswith('.json'))
bf = [f for f in files if str(b['seq']) in f]
waiting = client.get('/manager?tab=waiting').get_data(as_text=True)
check('the Waiting tab has a Winlink file link on queued messages', 'Winlink file' in waiting)
if bf:
    r = client.get('/manager/winlink/public/%s' % bf[-1])
    check('a queued batch message downloads its Winlink Express file', r.status_code == 200
          and disposition_name(r).startswith('%05d - RRI Welfare Radiogram' % b['seq']), (r.status_code, disposition_name(r)))

print('\n--- switching Batch to Single says what happens to the queued messages ---')
with client.session_transaction() as sess:
    sess.pop('_flashes', None)
r = client.post('/manager', data={'public_mode': 'single'})
with client.session_transaction() as sess:
    msgs = [m for _c, m in sess.get('_flashes', [])]
    sess.pop('_flashes', None)
check('a warning names the queued messages and Build now', any('still queued for a batch file' in m and 'Build now' in m
                                                               for m in msgs), msgs)
r = client.post('/manager', data={'public_mode': 'single'})
with client.session_transaction() as sess:
    msgs = [m for _c, m in sess.get('_flashes', [])]
check('saving Single again (already Single) does not repeat it', not any('still queued' in m for m in msgs), msgs)

print('\n--- only signed-in operators ---')
with client.session_transaction() as s:
    s.clear()
r = client.get('/manager/winlink/public/%s' % fname)
check('not signed in: no file', r.status_code in (302, 401, 403), r.status_code)

print()
if fails:
    print('%d FAILURE(S):' % len(fails))
    for f in fails:
        print('  - %s' % f)
    sys.exit(1)
print('ALL PASSED')
