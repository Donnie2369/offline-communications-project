"""The server's batch radiograms match the offline Batch File Creator's (17 Nov 2026).

    python3 tests/test_batch_matches_form_20261117.py

The owner's rule: batch files go out exactly as the RRI Welfare Radiogram Batch File
Creator builds them. This test runs the form's own batch code (through
tests/form_batch_harness.js, with node) and the server's builder (rri_radiogram) on the
same messages, and fails on any difference.

Two differences are known and allowed, waiting on the form's author:
  1. the form keeps a period at the very end of the message text ("CALL SOON."); the
     server drops it (a period is not sent in radiogram text);
  2. for Routine, the form writes "R" at the start of line 2; the server leaves it off,
     as the RRI Radiogram Batch Loader reads a line 2 starting with the city as Routine.
     Public messages are TEST W or W, never Routine.
Anything else that differs fails the test, and the release with it.
"""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import rri_radiogram as rg  # noqa: E402
import rri_routing as routing  # noqa: E402

FORM = os.path.join(ROOT, 'offline', 'RRI Welfare Radiogram Batch File Creator v3.1.html')
HARNESS = os.path.join(HERE, 'form_batch_harness.js')

NAMES = ['John Doe', 'Mary Lee', 'Bob Ray', 'Ann Fox', 'Luis Ortega', 'Kim Nguyen', "Pat O'Brien",
         'Sam Carter-Hill']
PLACES = [('Boston', 'MA', '02108'), ('Regina', 'SK', 'S4P 3Y2'), ('Portland', 'ME', '04101'),
          ('Quebec City', 'PQ', 'G1R2J6'), ('Seattle', 'WA', '98101-1234'), ('Honolulu', 'HI', '96813'),
          ('Toronto', 'ON', 'M5V 3L9'), ('San Juan', 'PR', '00901')]
PHONES = ['617-555-0101', '', '1 (207) 555-0123', '206.555.0199', '555-0101', '8085550100']
TEXTS = ['I am safe and well. Staying at the shelter.',
         'All of us are fine, call soon.',
         'Safe. Love you.',
         'We are safe at Simi Valley shelter and will call when the phones work again.',
         'Need my meds - insulin 2.5 units. Call 555-1234?',
         'Kids are with me! Dog too: all good.',
         'Email me at bob_x@mail.com when you can',
         'Shelter at 146.750 net. Will check in daily']
EMAILS = ['', 'bob_x@mail.com', 'mary.lee@example.ca', '']
NOTES = ['', 'mobile, can text', '', 'landline only']
PRECS = ['TEST W', 'W', 'TEST W', 'W']


def cases():
    out = []
    for i in range(1, 33):
        city, state, zip_ = PLACES[i % len(PLACES)]
        out.append(dict(seq=100 + i, prec=PRECS[i % len(PRECS)], name=NAMES[i % len(NAMES)],
                        address='12 Main St' if i % 3 == 0 else '', city=city, state=state, zip=zip_,
                        phone=PHONES[i % len(PHONES)], ext='22' if i % 7 == 0 else '',
                        email=EMAILS[i % len(EMAILS)], note=NOTES[i % len(NOTES)],
                        text=TEXTS[i % len(TEXTS)], sig=NAMES[(i + 3) % len(NAMES)]))
    out.append(dict(out[0], seq=200, prec="R"))  # one Routine case
    return out


def server_block(c, filed):
    route = routing.resolve(c['zip'], c['state'])
    formatted = rg.format_message_text(c['text'])
    rec = {'seq': c['seq'], 'precedence': c['prec'], 'filed_utc': filed.isoformat(),
           'origin': {'callsign': 'KJ6TTN', 'place': 'SIMI VALLEY CA'}, 'route': route,
           'addressee': {'name': c['name'], 'address': c['address'], 'city': c['city'],
                         'phone': c['phone'], 'phone_ext': c['ext'], 'email': c['email'],
                         'op_note': c['note']},
           'formatted_text': formatted, 'check': rg.count_check(formatted), 'signature': c['sig']}
    return rg.build_radiogram(rec).replace('\n', '\r\n')


def form_fields(c, filed):
    return dict(SeqNum=str(c['seq']), Priority=c['prec'], Callsign='KJ6TTN', place='SIMI VALLEY CA',
                Time1=f'{filed.hour:02d}{filed.minute:02d}Z', Date=f'{rg.MONTHS[filed.month - 1]} {filed.day}',
                To1=c['name'], Address=c['address'], City=c['city'], State=c['state'], ZIP=c['zip'],
                HPhone=c['phone'], PhoneExtention=c['ext'], Email=c['email'], Opnote1=c['note'],
                MessageTXT=c['text'], Sig=c['sig'])


def allow_known(form_block, prec):
    lines = form_block.split('\r\n')
    # (2) Routine: no precedence word on line 2.
    if prec == 'R' and lines[1].startswith('R '):
        lines[1] = lines[1][2:]
    # (1) A period at the very end of the message text (the line before the second BT).
    bts = [n for n, l in enumerate(lines) if l == 'BT']
    if len(bts) >= 2 and lines[bts[1] - 1].endswith('.'):
        lines[bts[1] - 1] = lines[bts[1] - 1][:-1].rstrip()
    return '\r\n'.join(lines)


def main():
    if not shutil.which('node'):
        print('  FAIL node is needed to run the form\'s own code (install nodejs)')
        sys.exit(1)
    filed = datetime(2026, 11, 17, 18, 30)
    cs = cases()
    res = subprocess.run(['node', HARNESS, FORM], input=json.dumps([form_fields(c, filed) for c in cs]),
                         capture_output=True, text=True)
    if res.returncode != 0:
        print('  FAIL the form\'s code did not run:', res.stderr[-400:])
        sys.exit(1)
    out = json.loads(res.stdout)
    fails = 0
    if len(out) != len(cs):
        print('  FAIL the form gave %d results for %d messages' % (len(out), len(cs)))
        sys.exit(1)
    for c, f in zip(cs, out):
        want = server_block(c, filed)
        if 'block' not in f:
            print(f"  FAIL #{c['seq']} the form refused it: {f.get('error')}")
            fails += 1
            continue
        got = allow_known(f['block'], c['prec'])
        if got == want:
            print(f"  ok   #{c['seq']} {c['prec']} to {c['city']} {c['state']}: same as the form")
        else:
            fails += 1
            print(f"  FAIL #{c['seq']} {c['prec']} to {c['city']} {c['state']} differs from the form:")
            for a, b in zip(want.split('\r\n'), got.split('\r\n')):
                if a != b:
                    print(f'         server: {a!r}\n         form:   {b!r}')
            if len(want.split('\r\n')) != len(got.split('\r\n')):
                print('         (different number of lines)')
    print()
    if fails:
        print(f'FAILED: {fails} of {len(cs)}')
        sys.exit(1)
    print(f'ALL PASSED ({len(cs)} radiograms built the same way as the form)')


if __name__ == '__main__':
    main()
