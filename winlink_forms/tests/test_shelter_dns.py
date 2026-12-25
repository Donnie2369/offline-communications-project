"""The shelter Wi-Fi's name service (shelter_dns.py), including the iCloud Private Relay opt-out (2026-10-22).

    python3 tests/test_shelter_dns.py        (from winlink_forms/)
"""
import os
import socket
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shelter_dns  # noqa: E402

fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   %s' % (detail,)))
    if not ok:
        fails.append(name)


def query(name, qtype=1, qid=0x1234):
    q = b''.join(bytes([len(p)]) + p.encode() for p in name.split('.')) + b'\x00'
    return struct.pack('>HHHHHH', qid, 0x0100, 1, 0, 0, 0) + q + struct.pack('>HH', qtype, 1)


def ask(name, qtype=1):
    out, qname, t = shelter_dns.build_answer(query(name, qtype), socket.inet_aton('192.168.208.83'), 30)
    qid, flags, qd, an, ns, ar = struct.unpack('>HHHHHH', out[:12])
    return {'rcode': flags & 0xF, 'answers': an, 'ip': socket.inet_ntoa(out[-4:]) if an else None, 'id': qid}


print('--- every name points at the server ---')
r = ask('captive.apple.com')
check('an IPv4 question gets the server', r['rcode'] == 0 and r['answers'] == 1 and r['ip'] == '192.168.208.83', r)
r = ask('kj6ttn.com', qtype=28)
check('an IPv6 question gets "no such record" (falls back to IPv4 at once)', r['rcode'] == 0 and r['answers'] == 0, r)
check('the question id is kept', ask('x.org')['id'] == 0x1234)

print('--- iCloud Private Relay opt-out ---')
for n in ('mask.icloud.com', 'mask-h2.icloud.com', 'MASK.iCloud.com'):
    for t in (1, 28, 65):
        r = ask(n, t)
        check('%s type %d: no such name (NXDOMAIN)' % (n, t), r['rcode'] == 3 and r['answers'] == 0, r)
check('other iCloud names still point at the server', ask('icloud.com')['ip'] == '192.168.208.83'
      and ask('p1-mask.icloud.com.example')['ip'] == '192.168.208.83')

print('\n%s' % ('ALL PASSED' if not fails else 'FAILED: %d' % len(fails)))
sys.exit(1 if fails else 0)
