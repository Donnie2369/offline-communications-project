#!/usr/bin/env python3
"""Fill a station with made-up TEST welfare messages (18 Nov 2026).

    python3 kj6ttn-test-messages.py --count 50
    python3 kj6ttn-test-messages.py --count 1000 --size long --station http://192.168.137.56
    python3 kj6ttn-test-messages.py --count 200 --parallel 10        # a crowd: 10 "phones" at once

It files messages through the station's own public form (/forms/send), exactly as a phone would, and prints
what happened: how many were accepted, their message numbers, any refused (with the reason the form gave),
and how fast the station answered.  A copy of the results is saved as test-messages-<date>-<time>.csv.

BEFORE YOU RUN IT
  * On the station's Manager, Public Messages tab: set Precedence to "TEST W, test welfare".
  * On a station with Pat (QTH server, go box): the messages go to Pat's outbox. Make sure no operator sends
    them, or clear them afterwards (System tab, "Clear Waiting to Send").
  * Every message is plainly fake: the text starts "THIS IS A TEST", the names are made up, phone numbers
    are in the 555-01xx range kept for fiction, and email addresses end in example.com.

Message sizes (--size):
  short   8 to 10 groups             medium  17 to 18 groups
  long    23 to 25 groups            mixed   a mix of all three (the default)
The form's limit is 25 groups.

Standard library only.  Works on Windows, Mac, Linux and the Raspberry Pi (Python 3.8 or newer).
"""
import argparse
import csv
import http.client
import random
import re
import ssl
import statistics
import sys
import threading
import time
import urllib.parse
from datetime import datetime

# --------------------------------------------------------------------------- made-up content

FIRST = ['Alex', 'Jordan', 'Taylor', 'Morgan', 'Casey', 'Riley', 'Jamie', 'Avery', 'Quinn', 'Parker', 'Rowan',
         'Drew', 'Sam', 'Robin', 'Jesse', 'Kerry', 'Lee', 'Dana', 'Shawn', 'Terry']
LAST = ['Testwell', 'Sampleton', 'Drillman', 'Exampler', 'Practiceby', 'Mockford', 'Trialson', 'Dryrunner',
        'Fieldtest', 'Checkley']
STREETS = ['Test Lane', 'Sample Street', 'Drill Road', 'Practice Avenue', 'Exercise Way', 'Trial Court']
# Real city, state and postal code, so each message routes like a real one.
PLACES = [('ST GEORGE', 'ME', '04860'), ('SIMI VALLEY', 'CA', '93065'), ('SEATTLE', 'WA', '98101'),
          ('SAN JUAN', 'PR', '00901'), ('NEW YORK', 'NY', '10001'), ('CHICAGO', 'IL', '60601'),
          ('HOUSTON', 'TX', '77002'), ('MIAMI', 'FL', '33101'), ('DENVER', 'CO', '80202'),
          ('PHOENIX', 'AZ', '85001'), ('BOSTON', 'MA', '02108'), ('OTTAWA', 'ON', 'K1A0A9')]
AREA = {'ME': '207', 'CA': '805', 'WA': '206', 'PR': '787', 'NY': '212', 'IL': '312', 'TX': '713', 'FL': '305',
        'CO': '303', 'AZ': '602', 'MA': '617', 'ON': '613'}

TEXTS = {
    'short': [
        'THIS IS A TEST. I AM SAFE.',
        'THIS IS A TEST. ALL OK. LOVE YOU.',
        'THIS IS A TEST. SAFE AT SHELTER.',
        'THIS IS A TEST. WE ARE FINE.',
    ],
    'medium': [
        'THIS IS A TEST. I AM SAFE AT THE SHELTER. HOUSE DAMAGED BUT WE ARE OK.',
        'THIS IS A TEST. WE LEFT BEFORE THE FIRE. KIDS AND DOGS ARE WITH ME.',
        'THIS IS A TEST. SAFE AT THE SCHOOL GYM. PHONE IS DEAD. LOVE TO ALL.',
    ],
    'long': [
        'THIS IS A TEST. I AM SAFE AT THE SHELTER WITH MOM AND THE KIDS. OUR STREET WAS EVACUATED. WILL CALL SOON.',
        'THIS IS A TEST. WE ARE SAFE AT THE CHURCH SHELTER. THE CAR IS GONE BUT EVERYONE IS FINE. TELL GRANDMA.',
        'THIS IS A TEST. SAFE AND WELL. POWER IS OUT SO PHONES DO NOT WORK. WE HAVE FOOD AND WATER.',
    ],
}
NOTES = ['', '', '', 'TEXT PREFERRED', 'NO VOICEMAIL', 'ANY HOUSEHOLD MEMBER MAY ACCEPT']


def make_message(i: int, size: str, rng: random.Random) -> dict:
    if size == 'mixed':
        size = rng.choice(['short', 'short', 'medium', 'medium', 'long'])
    city, state, postal = rng.choice(PLACES)
    first, last = rng.choice(FIRST), rng.choice(LAST)
    contact = rng.choice(['phone', 'phone', 'email', 'address', 'all'])
    msg = {
        'name': '%s %s' % (first, last),
        'city': city.title(),
        'state': state,
        'zip': postal,
        'message_text': rng.choice(TEXTS[size]),
        'signature': '%s %s' % (rng.choice(FIRST), rng.choice(LAST)),
        'op_note': rng.choice(NOTES),
        'address': '', 'phone': '', 'email': '',
    }
    if contact in ('phone', 'all'):
        msg['phone'] = '%s 555 01%02d' % (AREA[state], rng.randint(0, 99))   # 555-0100..0199: fiction only
    if contact in ('email', 'all'):
        msg['email'] = '%s.%s%d@example.com' % (first.lower(), last.lower(), i)
    if contact in ('address', 'all'):
        msg['address'] = '%d %s' % (rng.randint(10, 9999), rng.choice(STREETS))
    msg['_size'] = size
    return msg


# --------------------------------------------------------------------------- sending

class Station:
    def __init__(self, url: str, insecure: bool, timeout: float):
        u = urllib.parse.urlsplit(url if '://' in url else 'http://' + url)
        self.scheme, self.host = u.scheme or 'http', u.netloc
        self.insecure, self.timeout = insecure, timeout

    def _conn(self):
        if self.scheme == 'https':
            ctx = ssl.create_default_context()
            if self.insecure:
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            return http.client.HTTPSConnection(self.host, timeout=self.timeout, context=ctx)
        return http.client.HTTPConnection(self.host, timeout=self.timeout)

    def request(self, method: str, path: str, body: bytes = None, hops: int = 3):
        headers = {'User-Agent': 'kj6ttn-test-messages/1.0'}
        if body is not None:
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        c = self._conn()
        try:
            c.request(method, path, body=body, headers=headers)
            r = c.getresponse()
            data = r.read().decode('utf-8', 'replace')
            loc = r.getheader('Location')
        finally:
            c.close()
        if r.status in (301, 302, 307, 308) and loc and hops:
            nu = urllib.parse.urlsplit(urllib.parse.urljoin('%s://%s%s' % (self.scheme, self.host, path), loc))
            self.scheme, self.host = nu.scheme, nu.netloc        # e.g. http -> https: remember it
            return self.request(method, nu.path + (('?' + nu.query) if nu.query else ''), body, hops - 1)
        return r.status, data


def first_alert(page: str) -> str:
    m = re.search(r'class="[^"]*alert[^"]*"[^>]*>(.*?)</div>', page, re.S)
    text = re.sub(r'<[^>]+>', ' ', m.group(1) if m else page[:300])
    return ' '.join(text.split())[:200]


def send_one(st: Station, msg: dict) -> dict:
    fields = {k: v for k, v in msg.items() if not k.startswith('_')}
    body = urllib.parse.urlencode(fields).encode()
    t0 = time.monotonic()
    try:
        status, page = st.request('POST', '/forms/send', body)
    except Exception as e:
        return {'result': 'error', 'seconds': time.monotonic() - t0, 'number': '', 'detail': str(e)[:200]}
    secs = time.monotonic() - t0
    m = re.search(r'Message number\s*<strong>\s*([0-9]+)', page)
    if status == 200 and m:
        return {'result': 'accepted', 'seconds': secs, 'number': m.group(1), 'detail': ''}
    if status == 400:
        return {'result': 'refused', 'seconds': secs, 'number': '', 'detail': first_alert(page)}
    if status == 503:
        return {'result': 'closed', 'seconds': secs, 'number': '',
                'detail': 'the public form is closed (Public Messages set to Off, or no location set yet)'}
    return {'result': 'failed', 'seconds': secs, 'number': m.group(1) if m else '',
            'detail': 'HTTP %d: %s' % (status, first_alert(page))}


# --------------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description='File made-up TEST welfare messages on a station.')
    ap.add_argument('--count', type=int, required=True, help='how many messages to file (1 to 10000)')
    ap.add_argument('--size', choices=['short', 'medium', 'long', 'mixed'], default='mixed')
    ap.add_argument('--station', default='http://simi-eoc-pi.local',
                    help='the station address, as typed in a browser (default http://simi-eoc-pi.local)')
    ap.add_argument('--parallel', type=int, default=1, help='how many "phones" send at once (default 1)')
    ap.add_argument('--pause', type=float, default=0.0, help='seconds each phone waits between messages')
    ap.add_argument('--insecure', action='store_true', help="accept the station's own (self-signed) certificate")
    ap.add_argument('--seed', type=int, help='same seed = the same messages again')
    ap.add_argument('--yes', action='store_true', help='skip the "type TEST" question')
    a = ap.parse_args()
    if not 1 <= a.count <= 10000:
        ap.error('--count must be 1 to 10000')
    a.parallel = max(1, min(a.parallel, 100))

    st = Station(a.station, a.insecure, timeout=60)
    try:
        status, page = st.request('GET', '/forms/send')
    except ssl.SSLError:
        print('The station uses its own certificate. Run again with --insecure.')
        return 2
    except Exception as e:
        print('Could not reach %s: %s' % (a.station, e))
        return 2
    if status != 200 or 'message_text' not in page:
        print('The public form did not open (HTTP %d): %s' % (status, first_alert(page)))
        return 2

    print('Station: %s://%s   messages: %d (%s)   phones at once: %d'
          % (st.scheme, st.host, a.count, a.size, a.parallel))
    print('Set Public Messages > Precedence to "TEST W, test welfare" on this station first.')
    if not a.yes and input('Type TEST to file the messages: ').strip().upper() != 'TEST':
        print('Nothing sent.')
        return 1

    rng = random.Random(a.seed)
    msgs = [make_message(i + 1, a.size, rng) for i in range(a.count)]
    results = [None] * a.count
    nxt = [0]
    lock = threading.Lock()
    started = time.monotonic()

    def worker():
        while True:
            with lock:
                i = nxt[0]
                if i >= a.count:
                    return
                nxt[0] += 1
            r = send_one(st, msgs[i])
            r['size'] = msgs[i]['_size']
            results[i] = r
            with lock:
                done = sum(1 for x in results if x)
                if done % 10 == 0 or done == a.count:
                    ok = sum(1 for x in results if x and x['result'] == 'accepted')
                    print('  %d/%d sent, %d accepted' % (done, a.count, ok), flush=True)
            if a.pause:
                time.sleep(a.pause)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(a.parallel)]
    for t in threads:
        t.start()
    try:
        for t in threads:
            t.join()
    except KeyboardInterrupt:
        print('\nStopped. The messages already accepted stay on the station.')
    elapsed = time.monotonic() - started

    done = [r for r in results if r]
    acc = [r for r in done if r['result'] == 'accepted']
    nums = sorted(int(r['number']) for r in acc)
    times = sorted(r['seconds'] for r in done)
    print('\nRESULTS')
    print('  filed %d of %d in %.0f s (%.1f per minute)' % (len(done), a.count, elapsed,
                                                          len(done) / elapsed * 60 if elapsed else 0))
    print('  accepted %d' % len(acc) + ('   message numbers %d to %d' % (nums[0], nums[-1]) if nums else ''))
    if nums and len(set(nums)) != len(nums):
        print('  WARNING: a message number was given twice')
    for kind in ('refused', 'closed', 'failed', 'error'):
        bad = [r for r in done if r['result'] == kind]
        if bad:
            print('  %s %d   e.g. %s' % (kind, len(bad), bad[0]['detail']))
    if times:
        p95 = times[min(len(times) - 1, int(len(times) * 0.95))]
        print('  answer time: typical %.2f s, 95%% within %.2f s, slowest %.2f s'
              % (statistics.median(times), p95, times[-1]))

    name = 'test-messages-%s.csv' % datetime.now().strftime('%Y%m%d-%H%M%S')
    with open(name, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['#', 'size', 'result', 'message number', 'seconds', 'detail'])
        for i, r in enumerate(results, 1):
            if r:
                w.writerow([i, r['size'], r['result'], r['number'], '%.3f' % r['seconds'], r['detail']])
    print('  saved %s' % name)
    return 0 if len(acc) == len(done) == a.count else 1


if __name__ == '__main__':
    sys.exit(main())
