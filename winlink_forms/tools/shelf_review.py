"""Shelf review (2026-10-25): which books on a library shelf overlap, and how each one grades.

Reads only.  Talks to the shelf's own Kiwix server (no internet, no new programs), one request at a time:
  1. the shelf's catalogue: each book's title, description, author, publisher, tags, language, date, size,
     number of articles and of pictures/videos (the metadata every ZIM carries);
  2. a sample of random pages from each book (SAMPLE pages, default 30), turned into plain words.
Then:
  - same book twice / older copies: the same name with a different date;
  - how much two books cover the same ground: the words of their sampled pages compared (TF-IDF cosine,
    0-100%), plus the same page titles found in both;
  - a grade for each book (1-5 each): Useful in a shelter, Unique, Trust, Easy to use, Space, Current;
  - a recommendation: Keep / Keep both (overlap, but they help different people) / Review / Could go.
Nothing is moved or deleted.  Writes an HTML report and a JSON file.

    python3 shelf_review.py --shelf self-reliance --label "Practical Skills" \
        --base http://kiwix_shelf_self_reliance:8080/resources/self-reliance --out /tmp/review
"""
import argparse
import html
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

ATOM = '{http://www.w3.org/2005/Atom}'

# Words that mark a page as useful in a shelter or after a disaster (stems; matched at word start).
SHELTER_WORDS = '''water purif boil filter well pump rain cistern sanit toilet latrine hygien wash soap
food cook bake bread can preserv dry smok salt ferment garden seed plant harvest chicken goat milk honey bee
first aid wound bleed burn fractur splint bandag fever infect medic medicin dose pain poison bite sting
cpr shock hypotherm heat dehydrat diarrh
shelter tent tarp roof insulat stove fire wood chop axe saw knife tool repair fix mend sew rope knot
power solar battery generat charg light lamp candle fuel gas propane engine oil grease bicycl car vehicl tire
radio antenna signal emergenc disast flood earthquak wildfir evacu storm hurrican tornado
child baby infant elder pet animal'''.split()
PROGRAMMING_WORDS = 'function variable compil javascript python java class method syntax api server database'.split()
TRUSTED = {5: ('.gov', '.mil', 'cdc', 'fema', 'usda', 'nih', 'who.int', 'redcross', 'extension'),
           4: ('wikihow', 'ifixit', 'wikipedia', 'wikibooks', 'wikivoyage', 'stackexchange', 'gutenberg',
               'survivorlibrary', 'appropedia', 'hesperian', 'kiwix', 'openzim', 'ted')}
STOP = set('''the a an and or of to in on for with is are was were be been it its this that these those as at by from
not no but if then than so such can could will would should may might must do does did done have has had having you
your we our they their he she his her i me my them there here what which who whom when where why how all any each
more most other some into out up down over under again also just only very s t one two use used using page edit
retrieved see also www http https com org'''.split())


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip, self.title = [], 0, ''
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'nav', 'footer', 'header'):
            self.skip += 1
        if tag == 'title':
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'nav', 'footer', 'header') and self.skip:
            self.skip -= 1
        if tag == 'title':
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def get(url, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': 'kj6ttn-shelf-review'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.geturl(), r.read()


def catalogue(base):
    books, start = [], 0
    while True:
        _, raw = get('%s/catalog/v2/entries?count=500&start=%d' % (base, start))
        root = ET.fromstring(raw)
        entries = root.findall(ATOM + 'entry')
        for e in entries:
            def t(tag):
                el = e.find(ATOM + tag)
                return (el.text or '').strip() if el is not None and el.text else ''
            b = {'name': t('name'), 'title': t('title'), 'summary': t('summary'), 'language': t('language'),
                 'issued': t('issued') or t('updated'), 'article_count': int(t('articleCount') or 0),
                 'media_count': int(t('mediaCount') or 0), 'tags': t('tags'), 'size': 0, 'content': ''}
            for tag in ('author', 'publisher'):
                el = e.find(ATOM + tag)
                b[tag] = (el.findtext(ATOM + 'name') or '').strip() if el is not None else ''
            for ln in e.findall(ATOM + 'link'):
                if ln.get('type') == 'text/html' and ln.get('href'):
                    b['content'] = ln.get('href')
                if ln.get('length'):
                    b['size'] = int(ln.get('length'))
            if not b['name'] and b['content']:
                b['name'] = b['content'].rstrip('/').split('/')[-1]
            books.append(b)
        if len(entries) < 500:
            return books
        start += 500


def words(text):
    return [w for w in re.findall(r"[a-z][a-z']{2,}", text.lower()) if w not in STOP]


def sample(base, book, n, pause, tick=None):
    """Plain words of n random pages, their titles, and reading-level numbers."""
    pages, titles, sent_lens, word_lens, fails = [], [], [], [], 0
    root = urllib.parse.urlsplit(base)
    host = '%s://%s' % (root.scheme, root.netloc)
    content = book['content'] or '%s/content/%s' % (root.path, book['name'])
    # kiwix-serve wants the book's own id (the last part of its content link, e.g.
    # wikihow_en_maxi_2025-01), not the catalogue's family name; newer versions also take
    # books.name=.  Try each form once and keep the first that answers (26 Oct fix: every
    # book came back with 0 pages).
    cid = (book['content'] or '').rstrip('/').split('/')[-1] or book['name']
    q = urllib.parse.quote
    forms = ['content=' + q(cid), 'books.name=' + q(book['name']), 'content=' + q(book['name'])]
    forms = list(dict.fromkeys(forms))
    first_err = ''
    for k in range(n):
        if tick:
            tick(k + 1, n)
        url = raw = None
        for f in list(forms):
            try:
                url, raw = get('%s%s/random?%s' % (host, root.path, f))
                forms = [f] + [x for x in forms if x != f]   # remember what works
                break
            except Exception as e:
                first_err = first_err or ('%s -> %s' % (f, e))
        if raw is None:
            fails += 1
            if fails >= 5 and not pages:
                print('      (no pages: %s)' % first_err, flush=True)
                break
            continue
        p = Text()
        try:
            p.feed(raw.decode('utf-8', 'replace'))
        except Exception:
            continue
        body = ' '.join(' '.join(p.parts).split())
        if len(body) < 200:
            continue
        pages.append(body[:20000])
        titles.append(p.title.strip().lower())
        for s in re.split(r'[.!?]+\s', body):
            n_w = len(s.split())
            if 3 <= n_w <= 80:
                sent_lens.append(n_w)
        word_lens.extend(len(w) for w in re.findall(r'[A-Za-z]+', body)[:3000])
        time.sleep(pause)
    return pages, titles, sent_lens, word_lens


def family(name):
    """'wikihow_en_maxi_2025-01' -> 'wikihow_en_maxi' (the same book, any date)."""
    return re.sub(r'_?\d{4}-\d{2}$', '', name or '')


def cosine(a, b):
    num = sum(v * b.get(k, 0.0) for k, v in a.items())
    da = math.sqrt(sum(v * v for v in a.values()))
    db = math.sqrt(sum(v * v for v in b.values()))
    return num / (da * db) if da and db else 0.0


def scale(x, cuts):
    """1-5 from a value and four rising cut points."""
    return 1 + sum(1 for c in cuts if x >= c)


def grade(books, shelf):
    # --- word fingerprints (TF-IDF over the shelf) ---
    df = Counter()
    for b in books:
        b['_tf'] = Counter(w for page in b['_pages'] for w in words(page))
        df.update(set(b['_tf']))
    n = max(1, len(books))
    for b in books:
        tot = sum(b['_tf'].values()) or 1
        b['_vec'] = {w: (1 + math.log(c)) * math.log(1 + n / df[w]) for w, c in b['_tf'].items() if df[w] < n or n == 1}
        top = sorted(b['_vec'].items(), key=lambda kv: -kv[1])[:12]
        b['topics'] = [w for w, _ in top]
        text = ' '.join(b['_pages']).lower()
        hits = sum(text.count(' ' + w) for w in SHELTER_WORDS)
        prog = sum(text.count(' ' + w) for w in PROGRAMMING_WORDS)
        b['shelter_rate'] = round(1000.0 * hits / tot, 1) if tot else 0
        b['_prog_rate'] = 1000.0 * prog / tot if tot else 0
    # --- pairs ---
    pairs = []
    for i in range(len(books)):
        for j in range(i + 1, len(books)):
            a, c = books[i], books[j]
            sim = cosine(a['_vec'], c['_vec']) if a['_vec'] and c['_vec'] else 0.0
            same_titles = len(set(a['_titles']) & set(c['_titles']) - {''})
            same_family = family(a['name']) == family(c['name']) and a['name'] != c['name']
            if sim >= 0.25 or same_titles or same_family:
                pairs.append({'a': a['name'], 'b': c['name'], 'overlap': round(100 * sim), 'same_titles': same_titles,
                              'same_book': same_family})
    best = defaultdict(lambda: (0, ''))
    for p in pairs:
        for x, y in ((p['a'], p['b']), (p['b'], p['a'])):
            v = 100 if p['same_book'] else p['overlap']
            if v > best[x][0]:
                best[x] = (v, y)
    # --- grades ---
    now = datetime.now(timezone.utc)
    for b in books:
        sizes_gb = b['size'] / 1e9
        per_k = sizes_gb / max(1, b['article_count'] / 1000.0)
        try:
            year = int((b['issued'] or b['name'][-7:])[:4])
        except ValueError:
            year = now.year - 5
        age = now.year - year
        src = ' '.join((b['name'], b['publisher'], b['author'], b['title'])).lower()
        trust = 3
        for level in (5, 4):
            if any(k in src for k in TRUSTED[level]):
                trust = level
                break
        sl = sum(b['_sent']) / len(b['_sent']) if b['_sent'] else 20
        wl = sum(b['_wl']) / len(b['_wl']) if b['_wl'] else 5
        easy = 6 - scale(sl * 0.4 + wl * 2.5, [16, 19, 22, 25])          # short sentences, short words = easier
        if b['media_count'] > b['article_count'] * 2 and b['media_count'] > 500:
            easy = max(1, easy - 1)                                       # mostly video: harder on old phones
        useful = scale(b['shelter_rate'], [4, 8, 14, 22])
        if b['_prog_rate'] > b['shelter_rate']:
            useful = max(1, useful - 2)
        overlap, twin = best[b['name']]
        unique = 6 - scale(overlap, [25, 45, 65, 85])
        space = 6 - scale(per_k, [0.05, 0.2, 0.6, 2.0])
        current = 6 - scale(age, [2, 4, 7, 12])
        b['grades'] = {'useful': useful, 'unique': unique, 'trust': trust, 'easy': easy, 'space': space, 'current': current}
        b['overall'] = round((useful * 3 + unique * 2 + trust * 2 + easy + space + current) / 10.0, 1)
        b['twin'], b['twin_overlap'] = twin, overlap
        b['size_gb'] = round(sizes_gb, 2)
        b['sampled'] = len(b['_pages'])
    # --- recommendations ---
    byname = {b['name']: b for b in books}
    for b in books:
        why = []
        rec = 'Keep'
        t = byname.get(b['twin'])
        if not b['sampled']:
            rec, why = 'Review', ['no pages could be read from it (check that it opens)']
        elif t and family(b['name']) == family(t['name']):
            newer = b['name'] > t['name']
            rec = 'Keep' if newer else 'Could go'
            why.append('newer copy of %s' % t['title'] if newer else 'older copy; %s is the same book, newer' % t['title'])
        elif t and b['twin_overlap'] >= 85:
            if b['overall'] < t['overall'] or (b['overall'] == t['overall'] and b['size'] > t['size']):
                rec = 'Could go'
                why.append('covers almost the same ground as %s (%d%%), which grades higher' % (t['title'], b['twin_overlap']))
            else:
                rec = 'Keep'
                why.append('the better of a near-pair with %s' % t['title'])
        elif t and b['twin_overlap'] >= 45:
            rec = 'Keep both'
            why.append('overlaps %s (%d%%) but %s' % (t['title'], b['twin_overlap'],
                       'is easier to read' if b['grades']['easy'] > t['grades']['easy'] else
                       'is harder to read (more detail)' if b['grades']['easy'] < t['grades']['easy'] else
                       'is the smaller of the two' if b['size'] < t['size'] else 'goes deeper'))
        if rec == 'Keep' and b['grades']['useful'] <= 2 and b['size_gb'] >= 5:
            rec = 'Review'
            why.append('large (%.0f GB) for little shelter use' % b['size_gb'])
        elif rec == 'Keep' and b['grades']['useful'] == 1:
            rec = 'Review'
            why.append('little shelter use found in the sample')
        if not why:
            why.append('nothing else on this shelf covers it' if b['grades']['unique'] >= 4 else 'useful and graded well')
        b['recommendation'], b['why'] = rec, '; '.join(why)
    return pairs


STYLE = '''<style>
:root{--bg:#fff;--fg:#2f383e;--muted:#66757a;--line:#d9e2e3;--accent:#1d5c66;--keep:#2e7d4f;--both:#1d5c66;--rev:#a5521a;--go:#b3261e}
@media (prefers-color-scheme:dark){:root{--bg:#141a1c;--fg:#e2eaec;--muted:#9fb0b4;--line:#2c3a3e;--accent:#74bcc7;--keep:#6cc58f;--both:#74bcc7;--rev:#e19a5e;--go:#f08b84}}
body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0;padding:16px}
.wrap{max-width:1100px;margin:0 auto}h1{font-size:1.5rem;margin:0 0 4px}h2{font-size:1.15rem;margin:28px 0 8px}
p,li{max-width:75ch}.muted{color:var(--muted)}table{border-collapse:collapse;width:100%;font-size:.88rem}
.tw{overflow-x:auto}th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{position:sticky;top:0;background:var(--bg)}td.n{font-variant-numeric:tabular-nums;text-align:center}
.rec{font-weight:700;white-space:nowrap}.Keep{color:var(--keep)}.Keep-both{color:var(--both)}.Review{color:var(--rev)}.Could-go{color:var(--go)}
.tops{color:var(--muted);font-size:.8rem}.sum{display:flex;gap:16px;flex-wrap:wrap;margin:12px 0}
.sum div{border:1px solid var(--line);border-radius:8px;padding:8px 14px}.sum b{font-size:1.4rem;display:block}
</style>'''


def report(shelf, label, books, pairs, out, seconds):
    os.makedirs(out, exist_ok=True)
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M')
    clean = [{k: v for k, v in b.items() if not k.startswith('_')} for b in books]
    with open(os.path.join(out, 'shelf-review-%s.json' % shelf), 'w') as f:
        json.dump({'shelf': shelf, 'label': label, 'made': stamp, 'books': clean, 'pairs': pairs}, f, indent=1)
    order = {'Could go': 0, 'Review': 1, 'Keep both': 2, 'Keep': 3}
    counts = Counter(b['recommendation'] for b in books)
    e = html.escape
    rows = []
    for b in sorted(books, key=lambda b: (order[b['recommendation']], -b['size'])):
        g = b['grades']
        rows.append('<tr><td><b>%s</b><div class="tops">%s</div></td><td class="rec %s">%s</td><td>%s</td>%s<td class="n"><b>%s</b></td><td class="n">%s</td><td>%s</td></tr>' % (
            e(b['title'] or b['name']), e(', '.join(b['topics'][:8])), b['recommendation'].replace(' ', '-'),
            b['recommendation'], e(b['why']),
            ''.join('<td class="n">%d</td>' % g[k] for k in ('useful', 'unique', 'trust', 'easy', 'space', 'current')),
            b['overall'], '%.1f' % b['size_gb'], e('%s (%d%%)' % (next((x['title'] for x in books if x['name'] == b['twin']), b['twin']), b['twin_overlap']) if b['twin'] else '')))
    prow = []
    tmap = {b['name']: b['title'] or b['name'] for b in books}
    for p in sorted(pairs, key=lambda p: -(100 if p['same_book'] else p['overlap'])):
        prow.append('<tr><td>%s</td><td>%s</td><td class="n">%s</td><td class="n">%d</td></tr>' % (
            e(tmap[p['a']]), e(tmap[p['b']]), 'same book' if p['same_book'] else '%d%%' % p['overlap'], p['same_titles']))
    page = '''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shelf review: %(label)s</title>%(style)s</head><body><div class="wrap">
<h1>Shelf review: %(label)s</h1><p class="muted">Made %(stamp)s from the shelf itself (%(n)d books, %(secs)d min). Nothing was moved or deleted.</p>
<div class="sum"><div><b>%(keep)d</b>Keep</div><div><b>%(both)d</b>Keep both</div><div><b>%(rev)d</b>Review</div><div><b>%(go)d</b>Could go</div></div>
<h2>Every book, graded</h2><p class="muted">Grades 1-5. <b>Useful</b>: shelter words found in its sampled pages. <b>Unique</b>: how little it overlaps the closest other book.
<b>Trust</b>: who made it (government 5, known projects 4, others 3; a guess from the name). <b>Easy</b>: short sentences and words; mostly-video books lose a point.
<b>Space</b>: gigabytes per thousand pages. <b>Current</b>: age of the copy. <b>Overall</b> weighs Useful x3, Unique x2, Trust x2, the rest x1.</p>
<div class="tw"><table><thead><tr><th>Book (main topics)</th><th>Suggest</th><th>Why</th><th>Useful</th><th>Unique</th><th>Trust</th><th>Easy</th><th>Space</th><th>Current</th><th>Overall</th><th>GB</th><th>Closest other book</th></tr></thead>
<tbody>%(rows)s</tbody></table></div>
<h2>Books that cover the same ground</h2><p class="muted">Overlap compares the words of sampled pages (0-100%%); "same pages" counts page titles found in both samples.</p>
<div class="tw"><table><thead><tr><th>Book</th><th>Book</th><th>Overlap</th><th>Same pages</th></tr></thead><tbody>%(prows)s</tbody></table></div>
<h2>How to use this</h2><ul><li><b>Could go</b> and <b>Review</b> are suggestions only. Nothing changes until the owner says so; then they move to a holding folder first.</li>
<li><b>Keep both</b>: they overlap, but help different readers (simpler or deeper, text or video). Overlap is not a reason to delete in an emergency.</li>
<li>Grades come from a sample of random pages, so a small or odd book can be graded wrongly. Disagree? Say so, and the rule gets fixed.</li></ul>
</div></body></html>''' % {'label': e(label), 'style': STYLE, 'stamp': stamp, 'n': len(books), 'secs': max(1, round(seconds / 60)),
                           'keep': counts['Keep'], 'both': counts['Keep both'], 'rev': counts['Review'], 'go': counts['Could go'],
                           'rows': ''.join(rows), 'prows': ''.join(prow) or '<tr><td colspan="4">No overlaps found.</td></tr>'}
    path = os.path.join(out, 'shelf-review-%s.html' % shelf)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(page)
    return path, counts


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--shelf', required=True)
    ap.add_argument('--label', default='')
    ap.add_argument('--base', required=True, help='the shelf address, e.g. http://kiwix_shelf_self_reliance:8080/resources/self-reliance')
    ap.add_argument('--out', required=True)
    ap.add_argument('--sample', type=int, default=30)
    ap.add_argument('--pause', type=float, default=0.2)
    a = ap.parse_args(argv)
    t0 = time.time()
    books = catalogue(a.base.rstrip('/'))
    print('%d books on %s' % (len(books), a.label or a.shelf), flush=True)
    print('About %d-%d minutes in all (%d pages per book, one at a time). A working line shows below.'
          % (max(1, len(books) // 4), max(2, len(books) // 2), a.sample), flush=True)
    spin = '|/-\\'
    for i, b in enumerate(books, 1):
        name = (b['title'] or b['name'])[:45]
        def tick(k, n, i=i, name=name):
            done = time.time() - t0
            left = done / max(1, i - 1 + (k - 1) / n) * (len(books) - (i - 1 + (k - 1) / n)) if (i > 1 or k > 1) else 0
            eta = ('about %d min left' % max(1, round(left / 60))) if left else 'working out time left'
            sys.stdout.write('\r  %3d/%d  %-45s %s page %d/%d  (%s)   ' % (i, len(books), name, spin[k % 4], k, n, eta))
            sys.stdout.flush()
        b['_pages'], b['_titles'], b['_sent'], b['_wl'] = sample(a.base.rstrip('/'), b, a.sample, a.pause, tick)
        sys.stdout.write('\r' + ' ' * 110 + '\r')
        print('  %3d/%d  %-45s %d pages' % (i, len(books), name, len(b['_pages'])), flush=True)
    print('Comparing the books with each other (about 1 minute, nothing shows until it is done)...', flush=True)
    pairs = grade(books, a.shelf)
    path, counts = report(a.shelf, a.label or a.shelf, books, pairs, a.out, time.time() - t0)
    print('Report: %s' % path)
    print('Keep %d, Keep both %d, Review %d, Could go %d' % (counts['Keep'], counts['Keep both'], counts['Review'], counts['Could go']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
