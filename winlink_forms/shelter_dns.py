"""A name service for the shelter Wi-Fi: every name points at the server.

The shelter Wi-Fi has no internet.  When a phone joins, it looks names up in
several ways at once (an IPv4 address, an IPv6 address, an "HTTPS" record) and
its sign-in window uses whichever answer comes back.  If some of those answers
come from the internet and some from here, the window can end up trying a
real Apple or Google address that this Wi-Fi cannot reach, and it times out.

This answers every question itself and never asks anyone else:

  * an IPv4 address question (A, or ANY) for any name gets the server's
    address, so every page a phone tries to open lands on the server;
  * every other kind of question gets "no such record" for that type
    (NOERROR with an empty answer), so the phone falls back to IPv4 at once
    instead of waiting;
  * except Apple's iCloud Private Relay names (mask.icloud.com, mask-h2.icloud.com),
    which get "no such name" (NXDOMAIN): Apple's documented way for a network to say
    "no Private Relay here" (developer.apple.com/support/prepare-your-network-for-icloud-private-relay).
    The iPhone then tells its user to turn Private Relay off for this Wi-Fi and uses this
    Wi-Fi's own names, so it reaches the server instead of the internet copy of the site
    (2026-10-22).

It is meant only for the shelter Wi-Fi: the gateway hands out this server as
the name server on that one network.  Other networks keep the gateway's own.

Runs from the forms image, so it needs nothing downloaded:

    python shelter_dns.py            # settings from the environment

Settings:
    SHELTER_DNS_ANSWER   the address every name resolves to (required)
    SHELTER_DNS_BIND     address to listen on (default 0.0.0.0)
    SHELTER_DNS_PORT     port (default 53)
    SHELTER_DNS_TTL      seconds a phone may keep an answer (default 30)
    SHELTER_DNS_LOG      "1" to print one line per question
"""

import os
import socket
import socketserver
import struct
import sys
import threading

TYPE_A = 1
TYPE_ANY = 255
CLASS_IN = 1

RCODE_OK = 0
RCODE_FORMERR = 1
RCODE_NOTIMP = 4
RCODE_NXDOMAIN = 3

# Names that must not exist on this network (2026-10-22).  iCloud Private Relay: Apple's network opt-out is
# a negative answer (NXDOMAIN) for these two names (developer.apple.com, "Prepare your network or web
# server for iCloud Private Relay").
NO_SUCH_NAMES = ('mask.icloud.com', 'mask-h2.icloud.com')


def parse_question(packet: bytes):
    """(id, flags, question bytes, qname, qtype, qclass) or None if unreadable."""
    if len(packet) < 12:
        return None
    qid, flags, qdcount = struct.unpack('>HHH', packet[:6])
    if qdcount != 1:
        return qid, flags, b'', '', 0, 0
    i, labels = 12, []
    while True:
        if i >= len(packet):
            return None
        length = packet[i]
        if length == 0:
            i += 1
            break
        if length & 0xC0:            # no compression is allowed in a question
            return None
        labels.append(packet[i + 1:i + 1 + length].decode('ascii', 'replace'))
        i += 1 + length
        if i > 12 + 255:
            return None
    if i + 4 > len(packet):
        return None
    qtype, qclass = struct.unpack('>HH', packet[i:i + 4])
    return qid, flags, packet[12:i + 4], '.'.join(labels), qtype, qclass


def build_answer(packet: bytes, answer_ip: bytes, ttl: int):
    """The reply to one question, or None to stay silent."""
    parsed = parse_question(packet)
    if parsed is None:
        return None
    qid, flags, question, qname, qtype, qclass = parsed
    if flags & 0x8000:               # a reply, not a question: ignore it
        return None
    rd = flags & 0x0100
    opcode = (flags >> 11) & 0xF
    if not question:
        return struct.pack('>HHHHHH', qid, 0x8000 | rd | 0x0080 | RCODE_FORMERR, 0, 0, 0, 0), qname, qtype
    if opcode != 0:
        return struct.pack('>HHHHHH', qid, 0x8000 | rd | 0x0080 | RCODE_NOTIMP, 1, 0, 0, 0) + question, qname, qtype

    if qname.lower().rstrip('.') in NO_SUCH_NAMES:
        return struct.pack('>HHHHHH', qid, 0x8000 | 0x0400 | rd | 0x0080 | RCODE_NXDOMAIN, 1, 0, 0, 0) + question, qname, qtype

    answers = b''
    count = 0
    if qclass in (CLASS_IN, TYPE_ANY) and qtype in (TYPE_A, TYPE_ANY):
        # Name: a pointer to the question at offset 12.
        answers = struct.pack('>HHHIH', 0xC00C, TYPE_A, CLASS_IN, ttl, 4) + answer_ip
        count = 1
    # QR, AA, the client's RD, RA; NOERROR whether or not there is an answer.
    out_flags = 0x8000 | 0x0400 | rd | 0x0080 | RCODE_OK
    header = struct.pack('>HHHHHH', qid, out_flags, 1, count, 0, 0)
    return header + question + answers, qname, qtype


class _Settings:
    def __init__(self, answer: str, ttl: int, log: bool):
        self.answer = socket.inet_aton(answer)
        self.ttl = ttl
        self.log = log


def _note(settings, client, result, how):
    if settings.log and result is not None:
        _, qname, qtype = result
        print('%s %s %s type %s' % (how, client, qname, qtype), flush=True)


class _UDP(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        result = build_answer(data, self.server.settings.answer, self.server.settings.ttl)
        _note(self.server.settings, self.client_address[0], result, 'udp')
        if result is not None:
            sock.sendto(result[0], self.client_address)


class _TCP(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(10)
        try:
            while True:
                head = self._read(2)
                if not head:
                    return
                (length,) = struct.unpack('>H', head)
                data = self._read(length)
                if data is None:
                    return
                result = build_answer(data, self.server.settings.answer, self.server.settings.ttl)
                _note(self.server.settings, self.client_address[0], result, 'tcp')
                if result is None:
                    return
                self.request.sendall(struct.pack('>H', len(result[0])) + result[0])
        except (OSError, socket.timeout):
            return

    def _read(self, n):
        buf = b''
        while len(buf) < n:
            chunk = self.request.recv(n - len(buf))
            if not chunk:
                return None if buf or n else b''
            buf += chunk
        return buf


class _ThreadedUDP(socketserver.ThreadingMixIn, socketserver.UDPServer):
    daemon_threads = True
    allow_reuse_address = True


class _ThreadedTCP(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(bind: str, port: int, settings: _Settings):
    udp = _ThreadedUDP((bind, port), _UDP)
    tcp = _ThreadedTCP((bind, port), _TCP)
    udp.settings = tcp.settings = settings
    threading.Thread(target=tcp.serve_forever, daemon=True).start()
    print('shelter name service on %s:%d, every name -> %s'
          % (bind, port, socket.inet_ntoa(settings.answer)), flush=True)
    udp.serve_forever()


def main():
    answer = os.getenv('SHELTER_DNS_ANSWER', '').strip()
    if not answer:
        sys.exit('SHELTER_DNS_ANSWER (the server address every name should point at) is not set')
    socket.inet_aton(answer)
    settings = _Settings(answer, int(os.getenv('SHELTER_DNS_TTL', '30')),
                         os.getenv('SHELTER_DNS_LOG', '') == '1')
    serve(os.getenv('SHELTER_DNS_BIND', '0.0.0.0'), int(os.getenv('SHELTER_DNS_PORT', '53')), settings)


if __name__ == '__main__':
    main()
