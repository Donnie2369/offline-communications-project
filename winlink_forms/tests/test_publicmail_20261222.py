"""The public Post Office: a sender reads a reply with the message number and the name they signed (R&D, Dec 2026).

Runs the real app against a temporary data folder and the stand-in for Pat from test_public_intake.py, so it
needs no configuration, no radio and no network, and touches no real data.

    python3 tests/test_publicmail_20261222.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # posts bare forms, like the other public tests
import os

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import public_mail  # noqa: E402

INBOX = os.path.join(pat.data_dir, 'mailbox', pat.MYCALL, 'in')
os.makedirs(INBOX, exist_ok=True)


def deliver(mid, subject, body, sender='W6FAM', files=()):
    """A reply the way Pat keeps one in its inbox."""
    body_b = body.replace('\n', '\r\n').encode('utf-8')
    head = ['Mid: ' + mid, 'Date: 2026/12/22 18:04', 'Type: Private', 'From: ' + sender,
            'To: ' + pat.MYCALL, 'Subject: ' + subject, 'Mbo: ' + sender, 'Body: %d' % len(body_b)]
    for name, data in files:
        head.append('File: %d %s' % (len(data), name))
    raw = ('\r\n'.join(head) + '\r\n\r\n').encode('latin-1') + body_b
    for name, data in files:
        raw += b'\r\n' + data
    open(os.path.join(INBOX, mid + '.b2f'), 'wb').write(raw)


def look(number, name):
    return client.post('/look/', data={'number': number, 'name': name}).get_data(as_text=True)


print('\n--- a public message is filed, and a reply comes back ---')
set_mode('single')
file_message(signature='Sam Brown')
rec = last_record()
seq = rec['seq']
subject = rec['delivery'].get('subject') or ''
check('the public message has a number', isinstance(seq, int) and seq > 0, rec)
deliver('BBBB00000001', 'Re your message', 'Message #%s: everyone here is fine. Love, Gran.' % seq)
deliver('BBBB00000002', 'Church picnic', 'Unrelated note to the station about Sunday.')
if subject:
    deliver('BBBB00000003', 'RE: %s' % subject, 'We got your note. All well.')

_r = file_message(signature='Sam Brown')
_h = _r.get_data(as_text=True) if hasattr(_r, 'get_data') else str(_r)
check('the receipt says exactly what to type', 'To check for a reply: message number' in _h and 'name <strong>Sam Brown</strong>' in _h, _h[-1500:])

print('\n--- the right number and name show the reply ---')
page = look(str(seq), 'Sam Brown')
check('the reply that quotes the number is shown', 'everyone here is fine' in page, page[:600])
check('an unrelated message is not shown', 'Church picnic' not in page and 'Sunday' not in page)
if subject:
    check('a reply that quotes the subject is shown too', 'We got your note' in page)
check('the surname alone is not enough (25 Dec 2026)', 'everyone here is fine' not in look(str(seq), 'Brown'))
check('nor the first name alone', 'everyone here is fine' not in look(str(seq), 'Sam'))
for typed in ('sam brown', 'Brown, Sam', 'Sam T. Brown', 'SÁM BRÓWN', 'Sam Brown Jr.'):
    check('"%s" works' % typed, 'everyone here is fine' in look(str(seq), typed))
ok = public_mail._name_ok
check('a middle name left out works', ok('Maria Lopez', 'Maria Elena Lopez') and ok('Maria Garcia', 'Maria Garcia Lopez'))
check('another person of the family does not', not ok('Ana Lopez', 'Maria Elena Lopez') and not ok('Maria Smith', 'Maria Elena Lopez'))
check('the same word twice is not two names', not ok('Brown Brown', 'Sam Brown'))
check('an apostrophe does not matter', ok('Pat OBrien', "Pat O'Brien"))
check('signed with one name: that name works, another does not', ok('gran', 'Gran') and not ok('Sam', 'Gran') and not ok('', 'Gran'))
check('names in other alphabets work', ok('김 민수', '김 민수') and ok('Ольга Иванова', 'Иванова Ольга') and not ok('Ольга Петрова', 'Ольга Иванова'))
check('a zero-padded number works', 'everyone here is fine' in look('%05d' % seq, 'Sam Brown'))

print('\n--- the number alone is not enough (shared-kiosk guard) ---')
wrong = look(str(seq), 'Nosy Neighbor')
check('the right number with the wrong name shows no reply', 'everyone here is fine' not in wrong)
check('and it does not say whether that number exists', 'No reply to show' in wrong and 'Lost your receipt?' in wrong, wrong[-600:])
missing = look('99999', 'Sam Brown')
check('an unknown number shows the same "no reply" answer', 'everyone here is fine' not in missing and 'No reply to show' in missing)
check('a blank form is asked to fill both boxes', 'type your message number' in look('', ''))
check('the page says how to type them', 'First and last name, the way you signed it. Example: John Smith' in missing and 'zeros in front' in missing)

print('\n--- attachments need the number and name too ---')
deliver('BBBB00000004', 'Re your message', 'Message #%s: photo attached.' % seq,
        files=[('photo.txt', b'a safe and well note')])
page = look(str(seq), 'Sam Brown')
check('the attachment is offered on the reply', 'photo.txt' in page, page[:800])
good = client.post('/look/%d/BBBB00000004/file/0' % seq, data={'number': str(seq), 'name': 'Sam Brown'})
check('the right sender downloads the attachment', good.status_code == 200 and good.data == b'a safe and well note'
      and 'attachment' in good.headers.get('Content-Disposition', ''), good.status_code)
bad = client.post('/look/%d/BBBB00000004/file/0' % seq, data={'number': str(seq), 'name': 'Nosy Neighbor'})
check('the wrong name cannot download it', bad.status_code == 404, bad.status_code)
bad_id = client.post('/look/%d/..%%2Fx/file/0' % seq, data={'number': str(seq), 'name': 'Sam Brown'})
check('a bad message id is refused', bad_id.status_code == 404, bad_id.status_code)

print('\n--- Pat\'s inbox is only read ---')
before = sorted(os.listdir(INBOX))
look(str(seq), 'Sam Brown')
check('nothing in Pat\'s inbox was changed or removed', sorted(os.listdir(INBOX)) == before, before)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if _.lstrip().startswith('check(')))
