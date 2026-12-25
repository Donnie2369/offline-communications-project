"""Fixes after the Simi Valley street fair (2026-10-24).

    python3 tests/test_postfair_20261024.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
import tempfile

os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import delivery_note
import manager_users
import pat_tactical
import rri_radiogram

print('\n--- note for delivery ---')
check('the longest listed note sets the limit (35)', delivery_note.OTHER_MAX == 35
      and max(len(v) for v, _ in delivery_note.OPTIONS) == 35)
check('a listed choice is sent as written', delivery_note.resolve({'op_note': 'TEXT PREFERRED'}) == 'TEXT PREFERRED')
check('no choice, no note', delivery_note.resolve({'op_note': ''}) == '')
check('"Other" is cleaned: capitals, no punctuation',
      delivery_note.resolve({'op_note': 'OTHER', 'op_note_other': 'may be at work, until 5pm!'}) == 'MAY BE AT WORK UNTIL 5PM')
check('"Other" is cut to 35 characters',
      len(delivery_note.resolve({'op_note': 'OTHER', 'op_note_other': 'x' * 80})) == 35)
check('"Other" with nothing typed is no note', delivery_note.resolve({'op_note': 'OTHER', 'op_note_other': ' ,, '}) == '')
check('an older free-text note still works', delivery_note.resolve({'op_note': 'mobile ok'}) == 'mobile ok')
check('no postcard choice (not allowed for Welfare messages)',
      not any('MAIL' in v and 'EMAIL' not in v for v, _ in delivery_note.OPTIONS))
page = client.get('/send').get_data(as_text=True)
if True:
    check('the public form has the drop-down', '<select class="form-select" id="op_note" name="op_note"' in page)
    check('it lists every choice and Other', all(v in page for v, _ in delivery_note.OPTIONS) and 'value="OTHER"' in page)
    check('the Other box shows the 35-character limit', 'maxlength="35"' in page and 'of 35 characters' in page)
lines = rri_radiogram.build_address_block({'name': 'Ann Lee', 'phone': '805 555 1212', 'city': 'Simi Valley',
                                           'state': 'CA', 'zip': '93065',
                                           'op_note': 'HEARING IMPAIRED TEXT OR EMAIL ONLY'})
check('it goes in the address block as OP NOTE', 'OP NOTE HEARING IMPAIRED TEXT OR EMAIL ONLY' in lines, lines)

print('\n--- user names ignore upper/lower case ---')
orig = manager_users.accounts
manager_users.accounts = lambda: {'kj6abc': {'username': 'kj6abc'}}
check('Kj6abc finds kj6abc', manager_users.canonical('Kj6abc') == 'kj6abc')
check('an unknown name finds nothing', manager_users.canonical('nobody') == '')
manager_users.accounts = lambda: {'Ann': {}, 'ann': {}}
check('two names differing only by case: only the exact one', manager_users.canonical('ANN') == ''
      and manager_users.canonical('ann') == 'ann')
manager_users.accounts = orig

print("\n--- Pat's call sign filled in when empty ---")
d = tempfile.mkdtemp(prefix='patcfg-')
cfg = os.path.join(d, 'config.json')
json.dump({'mycall': '', 'auxiliary_addresses': ['SIMISHELTER'], 'other': 1}, open(cfg, 'w'))
done = pat_tactical.fill_mycall_if_empty('kj6ttn', 'test', d, cfg)
after = json.load(open(cfg))
check('an empty call sign is filled in, in capitals', after['mycall'] == 'KJ6TTN' and done and done['restart_asked'])
check('nothing else changes', after['auxiliary_addresses'] == ['SIMISHELTER'] and after['other'] == 1)
check('the old file is kept', any(n.startswith('config.json.before-mycall-') for n in os.listdir(d)))
check('Pat is asked to restart', json.load(open(os.path.join(d, 'request.json')))['action'] == 'restart')
check('a call sign already there is left alone', pat_tactical.fill_mycall_if_empty('W1AW', 'test', d, cfg) is None
      and json.load(open(cfg))['mycall'] == 'KJ6TTN')
check('no call given, nothing done', pat_tactical.fill_mycall_if_empty('', 'test', d, cfg) is None)

print('\n--- form file names in local time ---')
src = open(os.path.join(APP_ROOT, 'app.py'), encoding='utf-8').read()
check('form file names use the local clock', "updates_feed._now_local().strftime('%m-%d-%Y-%I:%M%p')" in src)
check('no "Pat FAILED" wording to form users', 'Pat FAILED' not in src)

print('\n--- pin is not ticked by default ---')
card = open(os.path.join(APP_ROOT, 'templates', 'media', '_card.html'), encoding='utf-8').read()
check('no pin box is ticked on the live/video card', not re.search(r'id="(livePin|vidPin)"[^>]*checked', card))

print()
if fails:
    print('%d FAILURE(S):' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED')
