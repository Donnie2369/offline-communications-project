"""One card for every copy of the messages, and "Leave it alone" (2026-10-30).

    * The copy of every message (full copy, zip, whole-event ICS-309) is the top part of the USB sticks card again;
      the separate "Copy of every message" card is gone.  The header shows "On this server: N".
    * With no stick in, the card updates itself every 10 s (a plugged-in stick showed only on the next page load).
    * A new stick, or one from another server, can be "left alone" (not for messages): one grey line with Use it and
      Safely remove; nothing is ever written to it.  Approving it later clears "left alone".
    python3 tests/test_usbmerge_20261030.py     (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_usbhandoff_20261017.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the card, and switching it on ---')")[0],
             'test_usbhandoff_20261017.py (set-up)', 'exec'))
import usb_sticks   # noqa: E402

fails2 = []


def chk(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '  %s' % (str(detail)[:300],)))
    if not cond:
        fails2.append(label)


def general():
    return client.get('/manager?tab=general').get_data(as_text=True)


def card_of(html):
    i = html.index('id="handoff"')
    return html[i:html.index('id="siteTitleCard"', i)]


print('\n--- one card ---')
helper.once() if helper else None
html = general()
chk('no separate "Copy of every message" card', 'id="copyCard"' not in html)
c = card_of(html)
chk('the USB sticks card holds the full copy, the zip and the whole-event ICS-309, above the sticks',
    'id="copyPart"' in c and 'Download the full copy (zip)' in c and 'Whole event ICS-309' in c
    and c.index('id="copyPart"') < c.index('id="usbsticks"'))
chk('its title says both', 'USB sticks and message copies' in c)
chk('the header shows how many are kept on this server', 'On this server: ' in c[:3000])
m = re.search(r'data-refresh-every="(\d+)"', c)
chk('no stick in: it updates itself every 10 s', m and m.group(1) == '10', m and m.group(1))

print('\n--- a new stick: three choices ---')
stick_in('NEW0-0001', approve=False)
c = card_of(general())
chk('it asks what the stick is for, with Leave it alone as a third choice',
    'Stick found: <code>NEW0-0001</code>' in c and 'Message Transfer USB: goes to the radio operator' in c
    and 'Leave it alone' in c, c[c.find('NEW0-0001') - 200:c.find('NEW0-0001') + 1500])
m = re.search(r'data-refresh-every="(\d+)"', c)
chk('a stick in: every 30 s', m and m.group(1) == '30', m and m.group(1))

r = client.post('/manager/usb/leave', data={'uuid': 'NEW0-0001', 'leave': 'on'})
chk('Leave it alone goes back to the card', r.status_code in (302, 303) and '#usbsticks' in r.headers.get('Location', ''),
    (r.status_code, r.headers.get('Location')))
with app.app_context():
    chk('it is remembered for that stick, with who and when', 'NEW0-0001' in usb_sticks.leave_map()
        and usb_sticks.leave_map()['NEW0-0001'].get('at'))
c = card_of(general())
chk('the stick is now one grey line: left alone, Use it, Safely remove', 'id="left-NEW0-0001"' in c and 'left alone' in c
    and '>Use it<' in c and 'Stick found: <code>NEW0-0001</code>' not in c)
if helper:
    helper.once()
    chk('nothing is written to it', not [f for f in os.listdir(os.path.join(STICKS, 'NEW0-0001')) if not f.startswith('.')],
        os.listdir(os.path.join(STICKS, 'NEW0-0001')))

client.post('/manager/usb/leave', data={'uuid': 'NEW0-0001', 'leave': 'off'})
c = card_of(general())
chk('Use it: it asks again what the stick is for', 'Stick found: <code>NEW0-0001</code>' in c and 'id="left-NEW0-0001"' not in c)

client.post('/manager/usb/leave', data={'uuid': 'NEW0-0001', 'leave': 'on'})
client.post('/manager/handoff/approve', data={'uuid': 'NEW0-0001', 'role': 'carry'})
with app.app_context():
    chk('approving it after all clears "left alone"', 'NEW0-0001' not in usb_sticks.leave_map())

r = client.post('/manager/usb/leave', data={'uuid': '../../etc', 'leave': 'on'})
with app.app_context():
    chk('a made-up stick id is refused', '../../etc' not in usb_sticks.leave_map())

print('\nFAILED: %d' % len(fails2) if fails2 else '\nall passed')
sys.exit(1 if fails2 else 0)
