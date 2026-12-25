"""A website copy that came out (nearly) empty is not put on a shelf (2026-10-30).

vcemergency.com gave a book of 0 pages, winlink.org and the SBA 1 page each: their cards on the library led
nowhere.  zim_maker now counts the real pages (as Kiwix does) before placing a copy; fewer than ZIM_MIN_PAGES
(3) and it fails with plain words, the file set aside in the work folder, the shelf not restarted."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import zim_maker   # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '  %s' % (detail,)))
    if not cond:
        fails.append(label)


try:
    from libzim.writer import Creator, Item, StringProvider, Hint
except ImportError:
    print('libzim is not installed here; skipped (it is in requirements.txt for the server)')
    sys.exit(0)


class Page(Item):
    def __init__(self, path, html):
        super().__init__()
        self.p, self.h = path, html

    def get_path(self): return self.p
    def get_title(self): return self.p
    def get_mimetype(self): return 'text/html'
    def get_contentprovider(self): return StringProvider(self.h)
    def get_hints(self): return {Hint.FRONT_ARTICLE: True}


class Picture(Item):
    def get_path(self): return 'logo.png'
    def get_title(self): return ''
    def get_mimetype(self): return 'image/png'
    def get_contentprovider(self): return StringProvider('png')
    def get_hints(self): return {Hint.FRONT_ARTICLE: False}


def make_zim(path, pages):
    with Creator(path).config_indexing(False, 'eng') as c:
        c.add_item(Picture())
        for n in range(pages):
            c.add_item(Page('page%d' % n, '<html><body>page %d</body></html>' % n))
        if pages:
            c.set_mainpath('page0')


class FakeDocker:
    def __init__(self):
        self.restarted = []

    def restart(self, name):
        self.restarted.append(name)
        return True, ''


root = tempfile.mkdtemp(prefix='zimthin-')
lib = os.path.join(root, 'library')
os.makedirs(os.path.join(lib, 'government'))
shelves = os.path.join(root, 'shelves.json')
json.dump([{'folder': 'government', 'container': 'kiwix_shelf_government', 'label': 'Government'}], open(shelves, 'w'))
cfg = zim_maker.Config({'ZIM_STATE_DIR': os.path.join(root, 'state'), 'ZIM_LIBRARY': lib,
                        'ZIM_WORK': os.path.join(lib, '.zim-maker'), 'LIBRARY_SHELVES_FILE': shelves})
os.makedirs(cfg.state_dir, exist_ok=True)
docker = FakeDocker()
m = zim_maker.Maker(cfg, docker=docker)


def run(title, pages, scope='prefix', progress_done=None):
    job = {'id': 'job%06d' % (len(m.jobs) + 1), 'title': title, 'url': 'https://www.%s.example/' % title.lower(),
           'folder': 'government', 'state': 'running', 'scope': scope, 'stem': 'local_%s' % title.lower()}
    if progress_done is not None:
        job['progress'] = {'done': progress_done}
    m.jobs.append(job)
    os.makedirs(m._work(job), exist_ok=True)
    made = os.path.join(m._work(job), 'out.zim')
    make_zim(made, pages)
    before = list(docker.restarted)
    m._place(job, made, '')
    return job, docker.restarted[len(before):]


print('\n--- the page count, as Kiwix counts it ---')
for n in (0, 1, 5):
    p = os.path.join(root, 'c%d.zim' % n)
    make_zim(p, n)
    check('a book with %d pages counts %d' % (n, n), (zim_maker.zim_counts(p) or (None,))[0] == n, zim_maker.zim_counts(p))
check('an unreadable file gives None', zim_maker.zim_counts(os.path.join(root, 'nothing.zim')) is None)

print('\n--- empty and one-page copies stay off the shelf ---')
for title, pages in (('Ventura', 0), ('Winlink', 1), ('SBA', 2)):
    job, restarted = run(title, pages)
    check('%s (%d pages) fails' % (title, pages), job['state'] == 'failed', job)
    check('%s: the words say why and what to do' % title,
          ('only %d page' % pages) in job.get('error', '') and 'not put on the shelf' in job['error']
          and 'PDF' in job['error'], job.get('error'))
    check('%s: nothing new on the shelf, shelf not restarted' % title,
          not [f for f in os.listdir(os.path.join(lib, 'government')) if title.lower() in f] and not restarted)
aside = os.path.join(cfg.work, '_too-small')
check('the thin files are kept aside, not deleted', os.path.isdir(aside) and len(os.listdir(aside)) == 3,
      os.listdir(aside) if os.path.isdir(aside) else None)

print('\n--- a real copy goes on as before ---')
job, restarted = run('CalOES', 5)
check('a 5-page copy is done and on the shelf', job['state'] == 'done' and job.get('file') in os.listdir(os.path.join(lib, 'government')), job)
check('its shelf is restarted', restarted == ['kiwix_shelf_government'], restarted)
check('the page count is recorded', job.get('pages_found') == 5, job.get('pages_found'))

print('\n--- a one-page copy asked for on purpose ---')
job, _ = run('Onepage', 1, scope='page')
check('scope "this page only": 1 page is enough', job['state'] == 'done', job)
job, _ = run('Emptypage', 0, scope='page')
check('scope "this page only": 0 pages still fails', job['state'] == 'failed', job)

print('\n--- the minimum can be changed ---')
m.cfg.min_pages = 6
job, _ = run('Five', 5)
check('ZIM_MIN_PAGES=6: a 5-page copy fails', job['state'] == 'failed', job)
m.cfg.min_pages = 3

print('\n--- without libzim, the copier\'s own count is used ---')
real = zim_maker.zim_counts
zim_maker.zim_counts = lambda p: None
job, _ = run('Nolib', 5, progress_done=1)
check('progress says 1 page: fails', job['state'] == 'failed', job)
job, _ = run('Nolib2', 5, progress_done=40)
check('progress says 40 pages: done', job['state'] == 'done', job)
job, _ = run('Nolib3', 5)
check('no count at all: put on the shelf, pages unknown', job['state'] == 'done' and job.get('pages_found') is None, job)
zim_maker.zim_counts = real

print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
