"""Put every wanted website and YouTube copy on the ZIM maker's list in one go (19 Nov 2026).

The list below is the project's "Downloads still to do" list: the 83 copies saved on 30 Oct
(11 websites, 72 YouTube channels) plus the land navigation and Enphase copies OK'd since.  Each one goes to the ZIM
maker exactly as if it had been typed into Manager > Offline Resources > Make a ZIM.

    dry run (changes nothing; shows what would go on):
        docker exec -i zim-maker python3 - < zim_queue_add.py
    put them on:
        docker exec -i zim-maker python3 - --go < zim_queue_add.py

(The script is fed in from outside, so this works with the program already on the server.)
Run it twice and nothing is added twice: a copy already waiting, running or done (same address and shelf) is
skipped.  Websites saved on 30 Oct keep their saved settings if the saved list is still on the server
(saved-queue-*.json); otherwise they get the defaults below.  Order: the small new ones first, then the 30 Oct list,
then the six very large channels last.  Nothing is ever deleted.  The ZIM maker picks them up within a minute.
"""
import glob
import json
import os
import re
import secrets
import sys
import time

STATE = os.environ.get('ZIM_STATE_DIR', '/app/submissions/manager/library/zim')
YT = 'https://www.youtube.com/channel/'
SITE = {'kind': 'website', 'scope': 'host', 'depth': 3, 'pages': 5000}   # default for a website with no saved settings
VIDEO = {'kind': 'youtube', 'since': 'all', 'small': True}               # all videos, 360p (the small choice)

# (title, address, shelf, settings)
NEW = [   # OK'd 13 Nov (land navigation) and 17 Nov (Enphase): Practical Skills shelf
    ('US National Grid training', 'https://usngcenter.org/', 'self-reliance', dict(SITE, depth=3, pages=3000)),
    ('Celestial Navigation (Vanderbilt AstroNav)', 'https://my.vanderbilt.edu/astronav/', 'self-reliance',
     dict(SITE, scope='prefix', depth=3, pages=2000)),
    ('Video: Wilderness Navigation (Columbia River Orienteering Club)',
     'https://www.youtube.com/playlist?list=PLkYHuimd2BspoT35iDNVnvK6xBsRyhRGA', 'self-reliance', VIDEO),
    ('Video: Celestial Navigation (navigationtraining)', 'https://www.youtube.com/@navigationtraining', 'self-reliance', VIDEO),
    ('Enphase: IQ Battery during a grid outage',
     'https://support.enphase.com/s/article/best-practices-for-using-your-iq-battery-during-a-grid-outage',
     'self-reliance', dict(SITE, scope='page', depth=1, pages=10)),
    ('Enphase Support', 'https://support.enphase.com/', 'self-reliance', dict(SITE, depth=5, pages=20000)),
    ('Enphase', 'https://enphase.com/', 'self-reliance', dict(SITE, depth=5, pages=20000)),
    ('Video: Enphase Energy', YT + 'UC9jAC_zhLNXYjxR9-9ZOVBA', 'self-reliance', VIDEO),
]

OCT30_SITES = [   # the 30 Oct saved list, websites (all wanted)
    ('Hesperian HealthWiki', 'https://en.hesperian.org/', 'medical'),
    ('USA.gov', 'https://www.usa.gov/', 'government'),
    ('United Policyholders', 'https://uphelp.org/', 'government'),
    ('ARRL public service (ARES, NTS)', 'https://www.arrl.org/ares', 'tech'),
    ('CISA SAFECOM and AUXCOMM', 'https://www.cisa.gov/safecom', 'tech'),
    ('Math is Fun', 'https://www.mathsisfun.com/', 'learning'),
    ('Ducksters', 'https://www.ducksters.com/', 'learning'),
    ('Constitution Annotated', 'https://constitution.congress.gov/', 'reference'),
    ('National Constitution Center', 'https://constitutioncenter.org/the-constitution', 'reference'),
    ('Teaching American History', 'https://teachingamericanhistory.org/', 'reference'),
    ('Founders Online', 'https://founders.archives.gov/', 'reference'),
    ('StoryWeaver', 'https://storyweaver.org.in/', 'entertainment'),
]

OCT30_VIDEOS = [   # the 30 Oct saved list, YouTube channels (in saved order)
    ('Primitive Technology', 'UCAL3JXZSzSm8AlZyD3nQdBA', 'self-reliance'),
    ('Dry Stone Walling Association', 'UCUMW87gyE0J0smW8ZHzE9Sw', 'self-reliance'),
    ('KM4ACK', 'UCSQhXfGo_68Ta8-2wStAWkw', 'tech'),
    ('Dave Casler (KE0OG)', 'UCaBtYooQdmNzq63eID8RaLQ', 'tech'),
    ('OH8STN', 'UC3xxr5EeFDtxnuHTWsDu2rA', 'tech'),
    ('W2AEW', 'UCiqd3GLTluk2s_IBt7p_LjA', 'tech'),
    ('Pasta Grannies', 'UCedsqpl7jaIb8BiaUFuC9KQ', 'self-reliance'),
    ('Living Traditions Homestead', 'UC_PgChfO-fgSIpIYWD3Ka-g', 'self-reliance'),
    ('RoseRed Homestead', 'UCNXnzorI5nuqem74vPa31gw', 'self-reliance'),
    ('Essential Craftsman', 'UCzr30osBdTmuFUS8IfXtXmg', 'self-reliance'),
    ('PrepMedic', 'UCVhScPcuVSTlxwpsq1H_KKw', 'self-reliance'),
    ('Will Prowse', 'UCoj6RxIAQq8kmJme-5dnN0Q', 'self-reliance'),
    ('Humble Mechanic', 'UC2gRQKQgI3CsrcnMuHPyYsQ', 'self-reliance'),
    ('Rex Krueger', 'UCj4SLNED1DiNPHComZTCbzw', 'self-reliance'),
    ('Wood By Wright', 'UCQNFJVAUF-qWtK0dawxcOaQ', 'self-reliance'),
    ('My Self Reliance (Shawn James)', 'UCoHM0Pk9AODJdsaPb16_f9g', 'self-reliance'),
    ('Tillers International', 'UCZ8yygdiX0kskvfLgL2DY7w', 'self-reliance'),
    ('Guédelon Castle', 'UCy9Kti8oDm_wmbU7-yLRfog', 'self-reliance'),
    ('SPAB', 'UC5yTb3yuUXWwVT3WMSCd9_A', 'self-reliance'),
    ('Timber Framers Guild', 'UC--OYxgy_9mmrsEuD2fLC6w', 'self-reliance'),
    ('The Samurai Carpenter', 'UC06fO6LNH_AUgjbmqaZRV5Q', 'self-reliance'),
    ('Practical Engineering', 'UCMOqf8ab-42UUQIdVoKwjlQ', 'self-reliance'),
    ('Andrew Millison', 'UCgb_TbreMgfDdLKkr4yYJHw', 'self-reliance'),
    ('Geoff Lawton (Discover Permaculture)', 'UCL_r1ELEvAuN0peKUxI0Umw', 'self-reliance'),
    ('NileRed', 'UCFhXFikryT4aFcLkLw2LBLA', 'self-reliance'),
    ('Applied Science', 'UCivA7_KLKWo43tFcCkFvydw', 'self-reliance'),
    ('NightHawkInLight', 'UCFtc3XdXgLFwhlDajMGK69w', 'self-reliance'),
    ('Tech Ingredients', 'UCVSHXNNBitaPd5lYz48--yg', 'self-reliance'),
    ('toldinstone', 'UCqBiWcuTF8IaLH7wBqnihsQ', 'reference'),
    ('Ham Radio Crash Course', 'UChAu6Cof9KlfFxSbL9ytosQ', 'tech'),
    ('Ham Radio 2.0', 'UCKpVMjRE0m60lKCBWhIlo0A', 'tech'),
    ('Townsends', 'UCxr2d4As312LulcajAkKJYw', 'self-reliance'),
    ('Roots and Refuge Farm', 'UCTZN3HhejW1tOiRdLGUCGGA', 'self-reliance'),
    ('Frederick Dunn', 'UCVmPauAlOLKR9QZzFKn-uFw', 'self-reliance'),
    ('Paul Sellers', 'UCc3EpWncNq5QL0QhwUNQb7w', 'self-reliance'),
    ('Dave Canterbury (Pathfinder School)', 'UCfa-XVztQrDlf-2v1UUdkwg', 'self-reliance'),
    ('City Prepping', 'UCmb2QRAjdnkse21CtxAQ-cA', 'self-reliance'),
    ('ChrisFix', 'UCes1EvRjcKU4sY_UEavndBw', 'self-reliance'),
    ('South Main Auto', 'UCtAGzm9e_liY7ko1PBhzTHA', 'self-reliance'),
    ('Steve Ramsey', 'UCBB7sYb14uBtk8UqSQYc9-w', 'self-reliance'),
    ('Pure Living for Life', 'UChhBsM9K_Bc9a_YTK7UUlnQ', 'self-reliance'),
    ('Mike Haduck (masonry)', 'UC1By4oBZiv9u8qnkcdCgdqw', 'self-reliance'),
    ('Roger Wakefield', 'UCGIMKh92vaL0_Yc0u4GYhHA', 'self-reliance'),
    ('Electrician U', 'UCB3jUEyCLRbCw7QED0vnXYg', 'self-reliance'),
    ('Welding Tips and Tricks', 'UCqq70AnPkj4-UApS_m_6mPw', 'self-reliance'),
    ('Black Bear Forge', 'UCdOM6Qc53TcWuExrnDLVjXg', 'self-reliance'),
    ("Buckin' Billy Ray Smith", 'UCsIFvStf9Oz99GMitW4vD_g', 'self-reliance'),
    ('Historic England', 'UChsbpRsD0SiZNsvwdZAR4zQ', 'self-reliance'),
    ("Cody'sLab", 'UCu6mSoMNzHQiBIOCkHUa2Aw', 'self-reliance'),
    ('Project Farm', 'UC2rzsm1Qi6N1X-wuOg_p0Ng', 'self-reliance'),
    ('RJ The Bike Guy', 'UCaAK2FaxQ2xiBbAUVZsvDYQ', 'self-reliance'),
    ('Fall of Civilizations', 'UCT6Y5JJPKe_JDMivpKgVXew', 'reference'),
    ('Battle Order', 'UCn6_Kza6erL9GCAhOpQLfBg', 'self-reliance'),
    ('Viking Tactics', 'UCs5iRZoqlgf2YPtvjHfDdXw', 'self-reliance'),
    ('Mark Novak (Anvil Gunsmithing)', 'UCM86hA7E1y3vOJuzdqCXh1Q', 'self-reliance'),
    ('Brownells', 'UC4TK23MF2naNyx0R6Gy6WLA', 'self-reliance'),
    ('MidwayUSA', 'UCVYkbbrXEVCGiwOQ3iCC1Gw', 'self-reliance'),
    ('Brent0331', 'UCl1a1FOUwxh5pOsGOZw37Cg', 'self-reliance'),
    ('Pat McNamara', 'UCOZdThjffqiGL6xWETXEAuw', 'self-reliance'),
    ('Vickers Tactical', 'UC0zNoCMMiPEAst0JrwUht0w', 'self-reliance'),
    ('Tactical Rifleman', 'UCj70Q3DUTZVqB51SfdrYpeg', 'self-reliance'),
    ('Fieldcraft Survival', 'UCcj3FycZBXIPNj7QIBKTIDw', 'self-reliance'),
    ('C&Rsenal', 'UClq1dvO44aNovUUy0SiSDOQ', 'self-reliance'),
    ('Forgotten Weapons', 'UCrfKGpvbEQXcbe68dzXgJuA', 'self-reliance'),
    ('How To Make Everything', 'UCfIqCzQJXvYj9ssCoHq327g', 'self-reliance'),
    # the six very large channels go last (watch free space)
    ('This Old House', 'UCUtWNBWbFL9We-cdXkiAuJA', 'self-reliance'),
    ('1A Auto', 'UCVvE8kQTuZEykvMFZBVzftg', 'self-reliance'),
    ('EricTheCarGuy', 'UC_q-UNDJeEBSHqKzAP_8x_A', 'self-reliance'),
    ('Scotty Kilmer', 'UCuxpxCCevIlF-k-K5YU8XPA', 'self-reliance'),
    ('Donyboy73', 'UC6MEb54vwjicHs7L39sS4hA', 'self-reliance'),
    ('Gresham College', 'UC1t6kKXoBvjdr8m9KJ2Fx7A', 'self-reliance'),
]


def wanted():
    rows = [dict(s, title=t, url=u, folder=f) for t, u, f, s in NEW]
    rows += [dict(SITE, title=t, url=u, folder=f) for t, u, f in OCT30_SITES]
    rows += [dict(VIDEO, title='Video: ' + t, url=YT + c, folder=f) for t, c, f in OCT30_VIDEOS]
    return rows


def read_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def saved_settings(state):
    """Settings of the copies saved on 30 Oct (saved-queue-*.json), by (address, shelf)."""
    out = {}
    for path in sorted(glob.glob(os.path.join(state, 'saved-queue-*.json'))):
        for j in (read_json(path, {}) or {}).get('jobs', []):
            if isinstance(j, dict) and j.get('url'):
                out[(j['url'], j.get('folder'))] = j
    return out


def shelves():
    for path in (os.environ.get('LIBRARY_SHELVES_FILE', ''), '/app/library_shelves.json'):
        data = read_json(path, None) if path else None
        if isinstance(data, list):
            return {s.get('folder') for s in data if isinstance(s, dict)}
    return None


LIBRARY = os.environ.get('ZIM_LIBRARY', '/library')


def slug(text, limit=40):          # the ZIM maker's own rule for a finished copy's name (zim_maker.slug)
    s = re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')
    return s[:limit].strip('-') or 'website'


def in_library(row, library=LIBRARY):
    """A finished copy already on its shelf (local_<title>_<yyyy-mm>.zim), even if it was cleared off the list."""
    stem = 'local_%s_' % slug(row['title'])
    try:
        return next((n for n in os.listdir(os.path.join(library, row['folder'])) if n.startswith(stem) and n.endswith('.zim')), '')
    except OSError:
        return ''


def main(argv, state=STATE, library=LIBRARY):
    go = '--go' in argv
    data = read_json(os.path.join(state, 'jobs.json'), {}) or {}
    jobs = data.get('jobs', []) if isinstance(data, dict) else []
    have = {(j.get('url'), j.get('folder')): j.get('state') for j in jobs if j.get('state') in ('queued', 'running', 'done')}
    for path in glob.glob(os.path.join(state, 'requests', '*.json')):     # sent but not picked up yet
        r = read_json(path, {}) or {}
        if isinstance(r, dict) and r.get('url'):
            have.setdefault((r['url'], r.get('folder')), 'sent, not picked up yet')
    saved = saved_settings(state)
    known = shelves()
    todo, skipped = [], []
    for row in wanted():
        key = (row['url'], row['folder'])
        if key in have:
            skipped.append((row, have[key]))
            continue
        done = in_library(row, library)
        if done:
            skipped.append((row, 'on the shelf: ' + done))
            continue
        if known is not None and row['folder'] not in known:
            print('  NOT ADDED (no shelf %s on this server): %s' % (row['folder'], row['title']))
            continue
        old = saved.get(key)
        if old and row['kind'] == 'website':      # keep the 30 Oct settings for a saved website
            for k in ('scope', 'depth', 'pages'):
                if old.get(k) is not None:
                    row[k] = old[k]
        todo.append(row)
    try:
        st = os.statvfs(state)
        free = st.f_bavail * st.f_frsize / 1e9
    except OSError:
        free = 0
    status = read_json(os.path.join(state, 'status.json'), {}) or {}
    for row, why in skipped:
        if why.startswith('on the shelf'):
            print('  skip  %-62s %s' % (row['title'][:62], why))
    print('%d wanted: %d already waiting, running, done or on the shelf; %d to add%s.' % (
        len(todo) + len(skipped), len(skipped), len(todo), '' if go else ' (DRY RUN: nothing changed; add --go to add them)'))
    print('Free space where the state lives: %.0f GB.  Queue on hold: %s.  YouTube key set: %s.' % (
        free, 'YES (press Release on the Make a ZIM card)' if data.get('hold') else 'no',
        {True: 'yes', False: 'NO (videos will wait until it is set)'}.get(status.get('youtube_key_set'), 'unknown')))
    for n, r in enumerate(todo, 1):
        how = ('%s, depth %s, up to %s pages' % (r['scope'], r['depth'], r['pages'])) if r['kind'] == 'website' else 'all videos, 360p'
        print('%3d  %-13s %-62s %s' % (n, r['folder'], r['title'][:62], how))
    if not go:
        return todo
    folder = os.path.join(state, 'requests')
    os.makedirs(folder, exist_ok=True)
    stamp = time.strftime('%Y%m%d%H%M%S')
    for n, r in enumerate(todo):
        req = {k: r[k] for k in ('kind', 'url', 'title', 'folder', 'scope', 'depth', 'pages', 'since', 'small') if k in r}
        req.update({'id': 'q%s%03d' % (secrets.token_hex(5), n), 'by': 'zim_queue_add'})
        name = os.path.join(folder, '%s-%03d.json' % (stamp, n))      # sorted = same order
        with open(name + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(req, f)
        os.replace(name + '.tmp', name)
    print('\nAdded %d. They show on Manager > Offline Resources > Make a ZIM within a minute.' % len(todo))
    return todo


if __name__ == '__main__':
    main(sys.argv[1:])
