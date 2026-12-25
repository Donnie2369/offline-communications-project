"""Note 30 (2026-10-29): a card that can't do its job says so as a badge in its own header, an item with a
problem says so on its own line, System lists everything.  No big red or yellow boxes inside these cards."""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

fails3 = []


def check3(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '  %s' % (detail,)))
    if not cond:
        fails3.append(label)


def card(page, card_id):
    i = page.find('id="%s"' % card_id)
    if i < 0:
        return ''
    start = page.rfind('<div class="card', 0, i)
    depth, j = 0, start
    for m in re.finditer(r'<div\b|</div>', page[start:]):
        depth += 1 if m.group(0) == '<div' else -1
        if depth == 0:
            j = start + m.end()
            break
    return page[start:j]


with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
pat.fail = True
_appmod = sys.modules.get('app')
_real_status = _appmod._pat_status
_appmod._pat_status = lambda: {'answering': False, 'detail': 'test: Pat down'}   # the stand-in Pat still answers HTTP
pages = {t: client.get('/manager?tab=%s' % t).get_data(as_text=True) for t in ('general', 'updates', 'waiting', 'wiki')}
pat.fail = False
_appmod._pat_status = _real_status
BOX = re.compile(r'class="alert alert-(?:danger|warning)\b(?![^"]*share-notice)')   # the share notice is a notice, not a problem
for tab, cid in (('general', 'patCard'), ('general', 'copyPart'), ('general', 'sendBy'), ('updates', 'mediaCard'),
                 ('wiki', 'documentsCard'), ('wiki', 'speechCard')):
    c = card(pages[tab], cid)
    check3('%s: no big red or yellow box inside it' % cid, c and not BOX.search(c), BOX.findall(c) if c else 'card missing')
feed = pages['updates'][pages['updates'].index('id="tab-updates"'):]
feed = feed[:feed.index('id="feedPosted"') + 2000] if 'id="feedPosted"' in feed else feed[:6000]
check3('Shelter Feed: no big box; when it cannot post, a header badge says so', not BOX.search(feed.split('id="feedPosted"')[0])
       and ('Can\'t post right now' in feed or 'updateText' in feed))
check3('Pat down: the Pat card header says so', 'Pat not running' in card(pages['general'], 'patCard'))
w = pages['waiting']
check3('Pat down: both Waiting to Send cards say so in their header', w.count('pat-down') == 2)
print('\nFAILED: %d' % len(fails3) if fails3 else '\nall passed')
sys.exit(1 if fails3 else 0)
