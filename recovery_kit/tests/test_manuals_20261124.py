"""Recovery Kit manuals (24 Nov 2026), two problems seen on a station:

(a) Alinco: a manual's address held the Roman numeral U+2161, and Python can only send plain characters, so
    the whole item failed with "UnicodeEncodeError ... ordinal not in range(128)".  Addresses are now
    percent-encoded, and one bad optional file is skipped and counted, never failing the whole item.
(b) Miklor: the site answers our downloader with code 465 (its protection against automatic downloaders), so
    "0 pages read" was shown as "the website changed".  The real reason is now said, the refusal is respected
    (nothing fetched, the downloader is never disguised), and the item is added by hand.

    python3 tests/test_manuals_20261124.py          (from recovery_kit/)
"""
import collections
import io
import json
import os
import sys
import tempfile
import urllib.error

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import recovery_helper as rk  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (('  %r' % (detail,)) if not cond else ''))
    if not cond:
        fails.append(label)


print('--- (a) addresses with characters outside plain ASCII ---')
u = 'https://www.alinco.com/usa/pdf/DJ-G7Ⅱ manual.pdf'
a = rk.ascii_url(u)
check('the Roman numeral is percent-encoded', a == 'https://www.alinco.com/usa/pdf/DJ-G7%E2%85%A1%20manual.pdf', a)
check('an address that is already plain is unchanged', rk.ascii_url('https://x.org/a%20b.pdf?q=1') == 'https://x.org/a%20b.pdf?q=1')
check('an existing %xx is not encoded twice', rk.ascii_url('https://x.org/%E2%85%A1/Ⅱ.pdf')
      == 'https://x.org/%E2%85%A1/%E2%85%A1.pdf', rk.ascii_url('https://x.org/%E2%85%A1/Ⅱ.pdf'))
check('a query keeps its = and &', rk.ascii_url('https://x.org/f?n=é&t=1') == 'https://x.org/f?n=%C3%A9&t=1')
check('a non-ASCII host becomes its IDNA form', rk.ascii_url('https://bücher.de/a.pdf') == 'https://xn--bcher-kva.de/a.pdf')


class FakeResp(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data)
        self.status = status
        self.headers = {'Content-Length': str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class FakeWeb:
    """Pages by address; an address in REFUSE answers with that HTTP code; BREAK raises any error."""

    def __init__(self):
        self.pages, self.refuse, self.breaks, self.asked = {}, {}, {}, collections.Counter()

    def _answer(self, url):
        self.asked[url] += 1
        if url in self.breaks:
            raise self.breaks[url]
        if url in self.refuse:
            raise urllib.error.HTTPError(url, self.refuse[url], 'refused', {}, None)
        if url not in self.pages:
            raise urllib.error.HTTPError(url, 404, 'Not Found', {}, None)
        return self.pages[url]

    def open(self, url, headers=None, method='GET'):
        rk.ascii_url(url).encode('ascii')          # what the real opener needs
        return FakeResp(self._answer(url))

    def text(self, url, limit=0):
        return self._answer(url).decode('utf-8')

    def size(self, url):
        try:
            return len(self._answer(url))
        except Exception:
            return None


WORK = tempfile.mkdtemp(prefix='manuals-test-')
Disk = collections.namedtuple('Disk', 'total used free')


def helper(web, items):
    man = os.path.join(WORK, 'manifest.json')
    with open(man, 'w') as f:
        json.dump({'categories': [{'id': '7-manuals', 'title': 'Manuals'}], 'items': items}, f)
    cfg = rk.Config({'KIT_ROOT': os.path.join(WORK, 'kit'), 'RECOVERY_STATE_DIR': os.path.join(WORK, 'state'),
                     'RECOVERY_MANIFEST': man, 'RECOVERY_RESERVE_GB': '0.001', 'RECOVERY_RESERVE_PCT': '0'})
    return rk.Helper(cfg, web=web, sleep=lambda s: None, disk=lambda p: Disk(10 ** 12, 0, 10 ** 12))


print('\n--- (a) one bad file is skipped, not the whole maker ---')
web = FakeWeb()
web.pages['https://alinco.test/robots.txt'] = b''
web.pages['https://alinco.test/manuals/'] = (
    '<a href="/pdf/DJ-500.pdf">a</a> <a href="/pdf/DJ-G7Ⅱ.pdf">b</a> <a href="/pdf/DR-735.pdf">c</a>').encode()
web.pages['https://alinco.test/pdf/DJ-500.pdf'] = b'%PDF one'
web.pages['https://alinco.test/pdf/DR-735.pdf'] = b'%PDF three'
web.breaks['https://alinco.test/pdf/DJ-G7Ⅱ.pdf'] = UnicodeEncodeError('ascii', 'x', 0, 1, 'ordinal not in range(128)')
item = {'id': 'manuals-alinco', 'name': 'Radio manuals: Alinco', 'category': '7-manuals', 'method': 'crawl',
        'start': ['https://alinco.test/manuals/'], 'follow_prefix': [], 'file_prefix': ['https://alinco.test/pdf/'],
        'depth': 0, 'pause': 0}
h = helper(web, [item])
version, files = h.find.crawl(item)
check('all three manuals found', len(files) == 3, files)
st = {}
h.store(item, st, version, files)
check('the two good ones are kept', len(st.get('files') or []) == 2, st)
check('the bad one is counted as skipped, in plain words', st.get('skipped') == 1 and '1 file skipped' in st.get('note', ''), st)

print('\n--- (b) a site that refuses automatic downloaders ---')
web = FakeWeb()
web.refuse['https://www.miklor.test/robots.txt'] = 465
web.refuse['https://www.miklor.test/UV5R/UV5R-Manuals.html'] = 465
item = {'id': 'manuals-uv5r', 'name': 'Radio manuals: UV-5R', 'category': '7-manuals', 'method': 'crawl',
        'start': ['https://www.miklor.test/UV5R/UV5R-Manuals.html'], 'follow_prefix': [],
        'file_prefix': ['https://www.miklor.test/UV5R/pdf/'], 'depth': 0, 'pause': 0}
h = helper(web, [item])
try:
    h.find.crawl(item)
    err = ''
except rk.Problem as e:
    err = str(e)
check("says the site doesn't allow automatic downloads, with its code", "doesn't allow automatic downloads (code 465)" in err, err)
check('never "no files found" (the website did not change)', 'no files found' not in err, err)
check('the refusal is respected: the page itself is never asked for', web.asked['https://www.miklor.test/UV5R/UV5R-Manuals.html'] == 0, dict(web.asked))
check('the downloader is never disguised (one honest name)', rk.USER_AGENT.startswith('KJ6TTN-recovery-kit'), rk.USER_AGENT)

web = FakeWeb()
web.pages['https://slow.test/robots.txt'] = b''
web.breaks['https://slow.test/m.html'] = urllib.error.URLError('timed out')
item2 = dict(item, start=['https://slow.test/m.html'], file_prefix=['https://slow.test/pdf/'])
try:
    helper(web, [item2]).find.crawl(item2)
    err = ''
except rk.Problem as e:
    err = str(e)
check("a page that can't be opened says why (timed out)", "couldn't open the maker's page (timed out)" in err, err)

web = FakeWeb()
web.refuse['https://flaky.test/robots.txt'] = 503
web.pages['https://flaky.test/m.html'] = b'<a href="/pdf/a.pdf">a</a>'
item3 = dict(item, start=['https://flaky.test/m.html'], file_prefix=['https://flaky.test/pdf/'])
h3 = helper(web, [item3])
_, files = h3.find.crawl(item3)
log = open(os.path.join(WORK, 'state', 'status.json')).read() if os.path.exists(os.path.join(WORK, 'state', 'status.json')) else ''
check('a robots.txt that answers 503 is logged, and the copy carries on', len(files) == 1
      and any('robots.txt could not be read (503)' in line for line in h3.status.get('log', [])), h3.status.get('log'))

web = FakeWeb()
web.pages['https://changed.test/robots.txt'] = b''
web.pages['https://changed.test/m.html'] = b'<a href="/elsewhere/a.pdf">a</a>'
item4 = dict(item, start=['https://changed.test/m.html'], file_prefix=['https://changed.test/pdf/'])
try:
    helper(web, [item4]).find.crawl(item4)
    err = ''
except rk.Problem as e:
    err = str(e)
check('"no files found" only when pages were read', 'no files found' in err and '(1 pages read)' in err, err)

print('\n--- the manifest ---')
man = json.load(open(os.path.join(HERE, 'manifest.json'), encoding='utf-8'))
uv = next(i for i in man['items'] if i['id'] == 'manuals-uv5r')
check('Miklor is added by hand now', uv['method'] == 'manual', uv)
check('... with the three files by name and link', all(n in uv['where'] for n in
      ('UV5R_Manual.pdf', 'UV5R_v1.0.pdf', 'UV5R_v1.0-annotated_by_KC9HI.pdf', 'https://www.miklor.com/UV5R/pdf/')), uv['where'])

print('\n--- the card ---')
sys.path.insert(0, os.path.join(HERE, '..', 'winlink_forms'))
import recovery_view  # noqa: E402
check("Miklor's refusal in plain words", recovery_view.explain(
    "the maker's site doesn't allow automatic downloads (code 465): https://www.miklor.com/x").startswith(
    "The maker's site doesn't allow automatic downloads"))
check('an unknown error never shows as raw program text alone',
      recovery_view.explain("UnicodeEncodeError: 'ascii' codec can't encode") == recovery_view.UNKNOWN)
tpl = open(os.path.join(HERE, '..', 'winlink_forms', 'templates', 'recovery', '_panel.html'), encoding='utf-8').read()
check('the raw message is behind "more"', '<summary>more</summary>Message: {{ it.error }}' in tpl)

print()
if fails:
    print('FAILED: %d' % len(fails))
    sys.exit(1)
print('ALL PASSED')
