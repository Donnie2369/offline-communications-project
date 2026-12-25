"""Evacuee records go owner-only; submission folders lose world-write (security, Dec 2026).

    python3 tests/test_records_perms_20261222.py          (from winlink_forms/)
"""
import os
import stat
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import records_perms

fails = []


def check(label, cond, detail=''):
    print('  %s   %s' % ('ok ' if cond else 'FAIL', label))
    if not cond:
        fails.append('%s  %r' % (label, detail))


def mode(p):
    return stat.S_IMODE(os.lstat(p).st_mode)


root = tempfile.mkdtemp(prefix='subs-')
# a submissions tree like the live one: a served models folder, and a world-writable message folder
models = os.path.join(root, 'manager', 'media', 'models')
os.makedirs(models)
open(os.path.join(models, 'voice.bin'), 'w').write('x')
os.chmod(os.path.join(models, 'voice.bin'), 0o644)        # nginx (non-root) must still read this
os.chmod(models, 0o777)
msgdir = os.path.join(root, 'public')
os.makedirs(msgdir)
os.chmod(msgdir, 0o777)                                    # world-writable (the bug)
records = os.path.join(root, 'records')
os.makedirs(records)
rec = os.path.join(records, 'public-message-20261222_1200-00001.json')
open(rec, 'w').write('{"name": "evacuee"}')
os.chmod(rec, 0o666)                                       # world-readable PII (the bug)
os.chmod(records, 0o777)

records_perms.harden(root, records)

print('\n--- records locked to owner-only ---')
check('the records folder is 700', mode(records) == 0o700, oct(mode(records)))
check('the record file is 600', mode(rec) == 0o600, oct(mode(rec)))

print('\n--- world-write stripped from the submissions tree ---')
check('the message folder is no longer world-writable', not (mode(msgdir) & (stat.S_IWGRP | stat.S_IWOTH)), oct(mode(msgdir)))
check('the models folder lost world-write too', not (mode(models) & (stat.S_IWGRP | stat.S_IWOTH)), oct(mode(models)))

print('\n--- but serving still works: read + traverse kept ---')
check('the models folder is still world-traversable and readable', (mode(models) & stat.S_IROTH) and (mode(models) & stat.S_IXOTH), oct(mode(models)))
check('the served voice file is still world-readable (nginx can serve it)', mode(os.path.join(models, 'voice.bin')) & stat.S_IROTH, oct(mode(os.path.join(models, 'voice.bin'))))

print('\n--- lock_file on a single new record ---')
rec2 = os.path.join(records, 'public-message-20261222_1300-00002.json')
open(rec2, 'w').write('{}')
os.chmod(rec2, 0o644)
records_perms.lock_file(rec2)
check('a freshly written record is 600', mode(rec2) == 0o600, oct(mode(rec2)))

print('\n--- missing folders are handled quietly ---')
records_perms.harden('/no/such/subs', '/no/such/records')
check('no crash on missing folders', True)

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if _.lstrip().startswith('check(')))
