"""Batch test: file made-up TEST messages and pack them into ONE batch (the owner's promise to Jim and Steve, 29 Oct 2026).

Every message is fictitious, precedence TEST W, and its text says NOT FOR INJECTING INTO NTS TRAFFIC.
All of them go into one batch file, whatever the batch size setting (Jim: "a batch takes the same time whatever
its size"), so it can be timed.  The batch then waits in the Winlink outbox (or goes to the USB stick) like any
other batch: nothing leaves the server until a radio operator collects it.

On the QTH (in PuTTY):
    docker exec winlink-forms python3 tools/batch_test.py --dry         # shows 3 sample messages, files nothing
    docker exec winlink-forms python3 tools/batch_test.py               # 100 messages, one batch
    docker exec winlink-forms python3 tools/batch_test.py --count 25    # another size
    docker exec winlink-forms python3 tools/batch_test.py --count 250 --batch-size   # batches of the Manager's size
    docker exec winlink-forms python3 tools/batch_test.py --repair      # saved copies for messages filed before 29 Oct 21:15

Before sending: email Jim and Steve, subject "Batch test coming, test only".
The messages use real message numbers (the next 100), like any TEST traffic.
"""
import argparse
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

MARK = 'NOT FOR INJECTING INTO NTS TRAFFIC'
FIRST = ('Alex', 'Jordan', 'Casey', 'Riley', 'Morgan', 'Taylor', 'Jamie', 'Avery', 'Quinn', 'Drew',
         'Robin', 'Sky', 'Reese', 'Parker', 'Rowan', 'Emery', 'Blake', 'Hayden', 'Kendall', 'Logan')
LAST = ('Testman', 'Sampleton', 'Mockley', 'Dryrun', 'Practis', 'Exampleby', 'Drillford', 'Trialson',
        'Checkley', 'Pretendo')
# Real towns (so each message routes), made-up people, streets and 555-01xx phone numbers (never assigned).
PLACES = (('Boise', 'ID', '83702'), ('Denver', 'CO', '80202'), ('Austin', 'TX', '78701'), ('Tucson', 'AZ', '85701'),
          ('Spokane', 'WA', '99201'), ('Omaha', 'NE', '68102'), ('Albany', 'NY', '12207'), ('Macon', 'GA', '31201'),
          ('Dayton', 'OH', '45402'), ('Reno', 'NV', '89501'), ('Fresno', 'CA', '93721'), ('Eugene', 'OR', '97401'),
          ('Billings', 'MT', '59101'), ('Wichita', 'KS', '67202'), ('Madison', 'WI', '53703'), ('Tulsa', 'OK', '74103'))
TEXTS = ('ALL WELL AT SHELTER', 'SAFE AND STAYING AT SHELTER', 'FAMILY OK WILL CALL WHEN PHONES WORK',
         'SAFE WITH NEIGHBORS NO NEED TO WORRY', 'AT SHELTER WITH THE KIDS ALL FINE')


def make_form(n: int, rnd: random.Random) -> dict:
    city, state, zipc = PLACES[n % len(PLACES)]
    return {
        'name': '%s %s' % (rnd.choice(FIRST), rnd.choice(LAST)),
        'address': '%d TEST STREET' % (100 + n),
        'city': city, 'state': state, 'zip': zipc,
        'phone': '555 555 01%02d' % (n % 100),
        'message_text': 'TEST ONLY X %s X %s' % (MARK, TEXTS[n % len(TEXTS)]),
        'signature': '%s %s' % (rnd.choice(FIRST), rnd.choice(LAST)),
    }


def like_the_form(r, f, before_put):
    """What the public form does around putting a message in the queue (29 Oct 21:10): a 'filed' log line, then
    'queued' and the saved copy, so the message shows on Waiting to Send with its columns, View and Delete, and
    counts on the Message numbers card."""
    import public_intake
    route = r.get('route') or {}
    if before_put:
        public_intake._log('filed', seq=r['seq'], mode='batch', station=r['origin']['callsign'],
                           place=r['origin']['place'], precedence=r['precedence'], from_name=r['signature'],
                           to_name=r['addressee']['name'],
                           to_place=' '.join(x for x in [r['addressee']['city'], route.get('state') or ''] if x),
                           to_region=route.get('region') or '', from_device={'note': 'batch test tool'})
    else:
        public_intake._log('queued', seq=r['seq'], station=r['origin']['callsign'], detail='')
        public_intake._save_record(r, f, 'batch', 'queued')


def _form_from(r):
    a, route = r.get('addressee') or {}, r.get('route') or {}
    return {'name': a.get('name', ''), 'address': a.get('address', ''), 'city': a.get('city', ''),
            'state': route.get('state', ''), 'zip': route.get('zip', ''), 'phone': a.get('phone', ''),
            'message_text': r.get('message_text', ''), 'signature': r.get('signature', '')}


def repair() -> int:
    """Test messages filed by the first version of this tool have no saved copy or 'filed' line: add them."""
    print('Starting the forms program in this window (about 10 seconds)...', flush=True)
    import app as appmod
    import outbox_view
    import rri_batch
    from rri_store import BATCHED, PENDING
    with appmod.app.test_request_context():
        store = rri_batch._store()
        have = outbox_view._public_files()
        todo = [r for state in (PENDING, BATCHED) for r in store.list(state)
                if r.get('made_by') == 'batch_test' and r.get('seq') not in have and not r.get('dropped_utc')]
        todo.sort(key=lambda r: r.get('seq') or 0)
        if not todo:
            print('Nothing to repair: every test message already has its saved copy.'); return 0
        print('Adding the saved copy and log lines for %d test messages (numbers %s to %s)...'
              % (len(todo), todo[0]['seq'], todo[-1]['seq']), flush=True)
        for i, r in enumerate(todo, 1):
            f = _form_from(r)
            like_the_form(r, f, before_put=True)
            like_the_form(r, f, before_put=False)
            if i % 50 == 0 or i == len(todo):
                print('  %d/%d' % (i, len(todo)), flush=True)
    print('Done: reload Waiting to Send. Nothing new was filed and no batch was changed.')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--count', type=int, default=100, help='how many messages (1-500, default 100)')
    ap.add_argument('--dry', action='store_true', help='show 3 sample messages; file nothing')
    ap.add_argument('--repair', action='store_true',
                    help='give test messages filed before 29 Oct 21:15 their saved copy and log lines (files nothing new)')
    ap.add_argument('--batch-size', action='store_true',
                    help='follow the batch size set on the Manager: full batches are built, the rest waits')
    a = ap.parse_args()
    if a.repair:
        return repair()
    if not 1 <= a.count <= 500:
        print('The count must be 1 to 500.'); return 2

    print('Starting the forms program in this window (about 10 seconds)...', flush=True)
    import app as appmod
    import rri_batch
    import rri_radiogram as rg
    from rri_store import PENDING
    flask_app = appmod.app
    rnd = random.Random()
    with flask_app.test_request_context():
        forms = [make_form(n, rnd) for n in range(a.count)]
        problems = []
        routes = []
        for i, f in enumerate(forms):
            errors, route = rri_batch.intake_validate(f)
            if errors or not route.get('routable'):
                problems.append((i + 1, errors or ['does not route']))
            routes.append(route)
        if problems:
            print('STOPPED: %d made-up messages would not be accepted; nothing filed. First: %s'
                  % (len(problems), problems[0]))
            return 1
        groups = rg.count_check(rg.format_message_text(forms[0]['message_text']))
        print('Each message: %d groups (limit %s), precedence TEST W, text starts "TEST ONLY X %s"'
              % (groups, rri_batch._cfg('RRI_MAX_GROUPS'), MARK))
        if a.dry:
            for f in forms[:3]:
                print('  to %s, %s, %s %s %s, phone %s: "%s" signed %s'
                      % (f['name'], f['address'], f['city'], f['state'], f['zip'], f['phone'],
                         f['message_text'], f['signature']))
            print('Dry run: nothing filed.'); return 0

        store = rri_batch._store()
        t0 = time.time()
        size_now = rri_batch.batch_max()
        if a.batch_size:
            print('Filing %d TEST messages in batches of %d, the batch size set on the Manager (a few seconds)...'
                  % (a.count, size_now), flush=True)
        else:
            print('Filing %d TEST messages and packing them into one batch (a few seconds)...' % a.count, flush=True)
        with store.queue_lock():           # the background pass can't split them while they are filed
            records = []
            for i, (f, route) in enumerate(zip(forms, routes), 1):
                r = rri_batch.intake_build_record(f, route)
                r['precedence'] = 'TEST W'
                r['made_by'] = 'batch_test'
                like_the_form(r, f, before_put=True)
                store.put(r, PENDING)
                like_the_form(r, f, before_put=False)
                records.append(r)
                if i % 25 == 0 or i == a.count:
                    print('  %d/%d filed' % (i, a.count), flush=True)
            if a.batch_size:
                metas, left = [], records
                while len(left) >= size_now:
                    metas.append(rri_batch.build_batch(store, left[:size_now], 'TEST_W', reason='full'))
                    left = left[size_now:]
            else:
                metas, left = [rri_batch.build_batch(store, records, 'TEST_W', reason='batch test (%d)' % a.count)], []
        sizes = [os.path.getsize(store.batch_path(m)) if os.path.exists(store.batch_path(m)) else 0 for m in metas]
        if metas:
            rri_batch._notify('RRI_AFTER_BUILD')   # 9 Nov 2026: sending by USB stick: onto the stick now
    print('')
    print('Done in %.0f seconds: %d TEST messages filed (numbers %s to %s).'
          % (time.time() - t0, len(records), records[0]['seq'], records[-1]['seq']))
    for m, b in zip(metas, sizes):
        print('  batch %s: %d messages, %d bytes (%.1f KB)' % (m['filename'], m['count'], b, b / 1024.0))
    if left:
        print('  %d messages wait on Waiting to Send for the next batch (press Build to send them now).' % len(left))
    print('It now waits like any batch (Winlink outbox, or the USB stick): nothing leaves until a radio')
    print('operator collects it.  Email Jim and Steve "Batch test coming, test only" before it is sent.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
