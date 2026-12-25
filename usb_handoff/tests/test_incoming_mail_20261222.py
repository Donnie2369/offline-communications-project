"""Bringing replies in from a stick into Pat's inbox, add-only (R&D, Dec 2026).

    python3 tests/test_incoming_mail_20261222.py          (from usb_handoff/)
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import incoming_mail

fails = []


def check(label, cond, detail=''):
    print('  %s   %s' % ('ok ' if cond else 'FAIL', label))
    if not cond:
        fails.append('%s  %r' % (label, detail))


def write(path, data=b'x'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def msg(mid=None, body='hello'):
    head = []
    if mid is not None:
        head.append('Mid: ' + mid)
    head += ['Date: 2026/12/22 18:04', 'From: W6FAM', 'To: XXFFDD', 'Subject: Re your message',
             'Body: %d' % len(body)]
    return ('\r\n'.join(head) + '\r\n\r\n' + body).encode('utf-8')


pat = tempfile.mkdtemp(prefix='pat-')
inbox = os.path.join(pat, 'mailbox', 'XXFFDD', 'in')
write(os.path.join(inbox, 'OLD00001.b2f'), msg('OLD00001', 'the original reply'))

stick = tempfile.mkdtemp(prefix='stick-')
src = os.path.join(stick, incoming_mail.TOP)
write(os.path.join(src, 'RE_cots.b2f'), msg('RPLY0001'))        # id from the Mid header
write(os.path.join(src, 'RPLY0002.b2f'), msg(None))             # no header: id from the file name
write(os.path.join(src, 'dupe.b2f'), msg('OLD00001'))          # already in the inbox
write(os.path.join(src, 'empty.b2f'), b'')                      # bad: empty
write(os.path.join(src, 'bad name!.b2f'), msg(None))           # bad: no header and the name is not a valid id

print('\n--- bring replies in ---')
res = incoming_mail.import_stick(stick, pat)
check('two new replies added', res['added'] == 2, res)
check('the one already in Pat is skipped', res['skipped'] == 1, res)
check('the empty file and the unnamed one are refused', res['bad'] == 2, res)
got = sorted(os.listdir(inbox))
check('the inbox now holds the old one and the two new ones',
      got == ['OLD00001.b2f', 'RPLY0001.b2f', 'RPLY0002.b2f'], got)
with open(os.path.join(inbox, 'OLD00001.b2f'), 'rb') as f:
    check('the message already in Pat was not changed', b'the original reply' in f.read())

print('\n--- nothing on the stick is touched ---')
check('the stick still has every file it came with', sorted(os.listdir(src)) ==
      ['RE_cots.b2f', 'RPLY0002.b2f', 'bad name!.b2f', 'dupe.b2f', 'empty.b2f'], sorted(os.listdir(src)))

print('\n--- the same stick again brings nothing in twice ---')
res2 = incoming_mail.import_stick(stick, pat)
check('a second pass adds nothing', res2['added'] == 0, res2)
check('and still shows no stray files in the inbox', len(os.listdir(inbox)) == 3, os.listdir(inbox))

print('\n--- it will not guess which call to file under ---')
two = tempfile.mkdtemp(prefix='pat2-')
os.makedirs(os.path.join(two, 'mailbox', 'AAAA', 'in'))
os.makedirs(os.path.join(two, 'mailbox', 'BBBB', 'in'))
res3 = incoming_mail.import_stick(stick, two)
check('with two call folders and no call given, nothing is added', res3['added'] == 0 and res3['inbox'] == '', res3)
res4 = incoming_mail.import_stick(stick, two, call='AAAA')
# Here the inbox is empty, so the message with Mid OLD00001 is new too: all three good files are added.
check('naming the call lets it file there', res4['added'] == 3
      and sorted(os.listdir(os.path.join(two, 'mailbox', 'AAAA', 'in')))
      == ['OLD00001.b2f', 'RPLY0001.b2f', 'RPLY0002.b2f'], res4)
check('and the other call folder is left empty', os.listdir(os.path.join(two, 'mailbox', 'BBBB', 'in')) == [])

print('\n--- no incoming folder on the stick: nothing happens ---')
plain = tempfile.mkdtemp(prefix='plain-')
res5 = incoming_mail.import_stick(plain, pat)
check('a stick with no KJ6TTN-incoming folder is left alone', res5 == {'added': 0, 'skipped': 0, 'bad': 0, 'inbox': ''})

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if _.lstrip().startswith('check(')))
