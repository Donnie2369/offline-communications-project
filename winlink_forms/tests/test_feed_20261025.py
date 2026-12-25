"""Shelter Feed, 2026-10-25 : each post shows how old it is, an optional "Show until" time
after which the post comes down by itself, and a standing "Shelter info" box on Current Events.

    python3 tests/test_feed_20261025.py          (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import re
import sys
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_updates.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- needs a login ---')")[0], 'test_updates.py (set-up)', 'exec'))

import current_event                                    # noqa: E402

# the Current Events page itself (its heading and sentence), as on the servers
with open(os.path.join(PAGES, 'modular.md'), 'w', encoding='utf-8') as f:
    f.write("---\ntitle: \"Current Event - None\"\nshow_title: '0'\n---\n\n"
            "In the event of an emergency, the latest information available will be added here.\n\n"
            "# Current Event - None\n")
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})


def post(**fields):
    data = {'text': fields.pop('text', '')}
    data.update(fields)
    return client.post('/manager/updates/post', data=data, content_type='multipart/form-data')


def flashes():
    with client.session_transaction() as s:
        out = [m for _c, m in s.get('_flashes', [])]
        s.pop('_flashes', None)
    return out


print('\n--- how old each post is ---')
post(text='Water is safe to drink.')
pid = ours()[-1]
body = page_text(pid)
check('the post carries its time for the age tag', re.search(r'<span class="kj-age" data-t="20\d\d-\d\d-\d\dT[\d:.]+[-+]\d\d:\d\d"', body) is not None, body[:300])
check('and the small script that counts it up ("posted 2 hours ago")', 'posted "+s' in body and 'kjAgeOn' in body)
check('the script is on its own line (so the page formatter leaves it alone)', '\n\n<script>' in body)

print('\n--- Show until ---')
with app.app_context():
    now = updates_feed._now_local()
past = (now - timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M')
soon = (now + timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M')
before = ours()
flashes()
post(text='Old news', expires=past)
check('a time that has passed is refused, nothing posted', ours() == before and any('already passed' in m for m in flashes()))
post(text='Lunch until 1:30', expires=soon)
lunch = [n for n in ours() if n not in before][0]
h = header(lunch)
check('a future time is kept with the post', (h.get('updates_expires') or '').startswith(soon))
page = client.get('/manager?tab=updates').get_data(as_text=True)
check('the Manager shows when it comes down', 'until ' in page and 'Comes down by itself' in page)
check('the post form has the Show until box', 'name="expires"' in page and 'type="datetime-local"' in page)
with app.app_context():
    check('nothing comes down before its time', updates_feed.expire_due() == 0 and lunch in ours())
# make it due, as the clock would
h['updates_expires'] = (now - timedelta(minutes=1)).isoformat()
updates_feed._write_page(os.path.join(PAGES, lunch), h, 'x')
with app.app_context():
    n = updates_feed.expire_due()
check('once due, the once-a-minute pass takes it down', n == 1 and lunch not in ours())
with app.app_context():
    removed = os.path.join(updates_feed.removed_dir(), lunch)
info = json.load(open(os.path.join(removed, 'removed.json')))
check('a copy is kept, marked automatic and why', info.get('removed_by') == 'automatic' and 'Show until' in info.get('why', ''), info)
# editing: set, then clear
client.post('/manager/updates/%s/edit' % pid, data={'text': 'Water is safe to drink.', 'expires': soon})
check('editing can add a Show until time', (header(pid).get('updates_expires') or '').startswith(soon))
client.post('/manager/updates/%s/edit' % pid, data={'text': 'Water is safe to drink.', 'expires': ''})
check('and an empty box takes it away again', 'updates_expires' not in header(pid))
check('the hand-made Grav page is untouched', open(os.path.join(HAND, 'default.md')).read() == HAND_BEFORE)

print('\n--- Shelter info box ---')
flashes()
client.post('/manager/updates/info', data={'info': 'Meals: 7 AM, noon, 5:30 PM\nShowers: gym, 6-9 AM\n<script>x</script>'})
mod = open(os.path.join(PAGES, 'modular.md'), encoding='utf-8').read()
check('the box is on Current Events, under the heading', mod.index('# Current Event - None') < mod.index('kj-shelter-info') , mod)
check('one item per line', 'Meals: 7 AM, noon, 5:30 PM<br>Showers: gym, 6-9 AM' in mod)
check('typed markup is shown as text, not run', '&lt;script&gt;x&lt;/script&gt;' in mod and '<script>x' not in mod)
check('it says when it was last changed', re.search(r'\(changed \d\d \w{3} \d{1,2}:\d\d [AP]M\)', mod) is not None)
page = client.get('/manager?tab=updates').get_data(as_text=True)
check('the Manager box shows the text to edit', 'Meals: 7 AM, noon, 5:30 PM' in page and 'Last changed' in page)
client.post('/manager/updates/info', data={'info': 'Quiet hours: 10 PM to 6 AM'})
mod = open(os.path.join(PAGES, 'modular.md'), encoding='utf-8').read()
check('saving again replaces the box (only one)', mod.count('<!-- kj-shelter-info -->') == 1 and 'Meals' not in mod and 'Quiet hours' in mod)
client.post('/manager/updates/event', data={'event': '6.7 Northridge Earthquake'})
mod = open(os.path.join(PAGES, 'modular.md'), encoding='utf-8').read()
check('changing the event heading keeps the box', '# Current Event - 6.7 Northridge Earthquake' in mod and 'Quiet hours' in mod)
client.post('/manager/updates/info', data={'action': 'clear'})
mod = open(os.path.join(PAGES, 'modular.md'), encoding='utf-8').read()
check('Remove box takes it off', 'kj-shelter-info' not in mod and '# Current Event - 6.7 Northridge Earthquake' in mod)
client.get('/logout')
r = client.post('/manager/updates/info', data={'info': 'x'})
check('only signed-in people can change it', r.status_code == 302 and 'kj-shelter-info' not in open(os.path.join(PAGES, 'modular.md')).read())

print()
if fails:
    print('%d FAILURE(S):' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED')
