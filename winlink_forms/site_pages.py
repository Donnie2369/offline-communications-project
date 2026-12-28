"""The station's own website pages, in the one station look (6 Nov 2026).

These replace the website program (Grav) for visitors: the web server sends the home page and the website's pages
here (/site/...), and they are drawn with the same menu and header as every other public page.  The words still
live where the Manager already keeps them, so nothing moves and the Manager's cards work as before:

  * Current Event (the Shelter Feed): the posts the Manager writes (updates_feed.py), newest first, pinned first;
  * Communication plan, Send a message, Served agency, Weather, Information resources: the pages in the
    website's pages folder (comms_plan.py writes the plan there).

The home page follows the owner's rules (6 Nov 2026):
  1. a station with the Shelter Feed: the Current Event page, always;
  2. no feed, public messages only: straight to the message page;
  3. no feed, served agency forms only: straight to the agency sign-in;
  4. no feed, both: "Welcome to <station name>" and where to find the menu (22 Nov 2026, the owner: the website
     itself sorts visitors with the menu on the left).
A full station can switch the feed off on the Features card (22 Nov 2026); then rules 2 to 4 apply.
"""

import html
import json
import os
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from flask import Blueprint, abort, current_app, redirect, render_template, send_from_directory
from markupsafe import Markup

import kit_kind
import station_look

site_pages_bp = Blueprint('site_pages', __name__)

PAGES = os.environ.get('SITE_GRAV_PAGES', '/app/grav_pages')
SLUG_KEYS = {'public-access-send-a-message': 'send', 'information-recources-test': 'info', 'weather': 'weather',
             'current-aux-comm-communications-plan': 'plan', 'served-agency-ics-message': 'agency',
             'current-events': 'current'}
_FOLDER = re.compile(r'^(\d+\.)?([a-z0-9][a-z0-9-]*)$')
_POST = re.compile(r'^upd-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$')


# --- a small Markdown reader, enough for the website's own pages ------------------------------------------------

def _inline(text: str) -> str:
    """Bold, italics, pictures and links in one line of Markdown.  Raw HTML in the page is kept (the pages are
    written by the station's own admins and by the Manager)."""
    text = re.sub(r'\[!\[([^\]]*)\]\(([^)\s]+)\)\]\(([^)\s]+)\)',
                  lambda m: '<a href="%s"><img src="%s" alt="%s"></a>' % (m.group(3), m.group(2), html.escape(m.group(1))), text)
    text = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)\)', lambda m: '<img src="%s" alt="%s">' % (m.group(2), html.escape(m.group(1))), text)
    text = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', r'<a href="\2">\1</a>', text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])', r'<em>\1</em>', text)
    return text.replace('  \n', '<br>\n')


def markdown(text: str) -> str:
    out: List[str] = []
    for block in re.split(r'\n\s*\n', text.strip()):
        b = block.strip('\n')
        if not b.strip():
            continue
        s = b.lstrip()
        if s.startswith('<'):                                   # an HTML block: as written
            out.append(b)
            continue
        m = re.match(r'^(#{1,6})\s+(.*)$', s)
        if m and '\n' not in s:
            n = len(m.group(1))
            out.append('<h%d>%s</h%d>' % (n, _inline(m.group(2)), n))
            continue
        lines = b.split('\n')
        if all(re.match(r'^\s*[*-]\s+', ln) for ln in lines if ln.strip()):
            out.append('<ul>' + ''.join('<li>%s</li>' % _inline(re.sub(r'^\s*[*-]\s+', '', ln))
                                         for ln in lines if ln.strip()) + '</ul>')
            continue
        out.append('<p>%s</p>' % _inline(b))
    return '\n'.join(out)


# --- reading the pages ------------------------------------------------------------------------------------------

def _front(text: str) -> Tuple[Dict, str]:
    """(header, body) of a page file."""
    if not text.startswith('---'):
        return {}, text
    head, sep, body = text[3:].lstrip('\n').partition('\n---')
    if not sep:
        return {}, text
    header = {}
    for line in head.splitlines():
        key, colon, value = line.partition(':')
        if not colon or line.startswith((' ', '\t')):
            continue
        v = value.strip()
        try:
            header[key.strip()] = json.loads(v)
        except ValueError:
            header[key.strip()] = v.strip('\'"').replace("''", "'")
    return header, body.lstrip('\n')


def _page_file(folder: str) -> str:
    for name in ('default.md', 'item.md', 'modular.md'):
        p = os.path.join(folder, name)
        if os.path.isfile(p):
            return p
    return ''


def find_page(slug: str, sub: str = '') -> Optional[Dict]:
    """The website page with this address ('weather', 'current-aux-comm-communications-plan'...).  With sub, the
    page one level under it ('information-recources-test' + 'software'), as the old website (Grav) served them."""
    top = PAGES
    if sub:
        parent = find_page(slug)
        if parent is None:
            return None
        top, slug = parent['folder'], sub
    if not os.path.isdir(top):
        return None
    for name in sorted(os.listdir(top)):
        m = _FOLDER.match(name)
        if not m or m.group(2) != slug or not os.path.isdir(os.path.join(top, name)):
            continue
        path = _page_file(os.path.join(top, name))
        if not path:
            return None
        header, body = _front(open(path, encoding='utf-8').read())
        if header.get('published') is False or str(header.get('published')).lower() == 'false':
            return None
        return {'title': header.get('title', ''), 'show_title': str(header.get('show_title', '1')) != '0',
                'body': body, 'folder': os.path.join(top, name)}
    return None


def feed_dir() -> str:
    folder = str(current_app.config.get('UPDATES_PAGES_DIR') or '').strip()
    return folder if folder and os.path.isdir(folder) else ''


def has_feed() -> bool:
    return station_look.news_on() and bool(feed_dir())


def posts() -> List[Dict]:
    """The Shelter Feed: pinned first, then newest first, as the website showed them."""
    root = feed_dir()
    out = []
    if not root:
        return out
    for name in os.listdir(root):
        if not _POST.match(name):
            continue
        path = os.path.join(root, name, 'default.md')
        try:
            header, body = _front(open(path, encoding='utf-8').read())
        except OSError:
            continue
        if header.get('updates_feed') is not True or header.get('published') is False:
            continue
        # files in the post are served from /current-events/<post>/<file>
        body = re.sub(r'(\]\(|src=")(?!/|https?:|#)([^)"\s]+)', lambda m: '%s/current-events/%s/%s' % (m.group(1), name, m.group(2)), body)
        out.append({'id': name, 'sort': str(header.get('date', '')), 'html': Markup(markdown(body))})
    out.sort(key=lambda p: (p['sort'], p['id']), reverse=True)
    return out


def shelter_info() -> Markup:
    """The Shelter info box of the Current Event page, as current_event.py wrote it (it escapes what staff typed), or ''.
    25 Dec 2026: since 6 Nov it was read as part of the line above the heading, so visitors saw its code."""
    import current_event as ce
    root = feed_dir()
    path = _page_file(root) if root else ''
    if not path:
        return Markup('')
    with open(path, encoding='utf-8') as fh:
        m = ce.INFO_BLOCK.search(fh.read())
    return Markup(m.group(0).replace(ce.INFO_START, '').replace(ce.INFO_END, '').strip()) if m else Markup('')


def feed_intro() -> Tuple[str, str]:
    """(the line above the heading, the heading) of the Current Event page."""
    import current_event as ce
    root = feed_dir()
    path = _page_file(root) if root else ''
    intro, heading = '', 'Current Event'
    if path:
        header, body = _front(open(path, encoding='utf-8').read())
        body = ce.INFO_BLOCK.sub('', body)
        heading = header.get('title') or heading
        lines = [ln for ln in body.strip().splitlines() if ln.strip()]
        rest = []
        for ln in lines:
            if ln.startswith('# '):
                heading = ln[2:].strip()
            else:
                rest.append(ln)
        intro = ' '.join(rest)
    return intro, heading


# --- the pages ------------------------------------------------------------------------------------------------

@site_pages_bp.route('/site/')
def home():
    if has_feed():
        return current_event()
    welfare, agency = kit_kind.welfare_forms(), kit_kind.agency_forms()
    if welfare and not agency:
        return redirect('/forms/send')
    if agency and not welfare:
        return redirect('/forms/')
    return render_template('site/home.html', welfare=welfare, agency=agency, station=station_look.title())


@site_pages_bp.route('/site/current-events')
@site_pages_bp.route('/site/current-events/')
def current_event():
    import current_event as ce
    if not has_feed():
        return redirect('/')
    intro, heading = feed_intro()
    # 25 Dec 2026: with no event set, a welcome instead of "Current Event - None".  It never says that all is well: staff
    # may simply not have typed the event yet.
    calm = heading.strip() in (ce.PREFIX + ce.NONE, 'Current Event')
    if calm:
        heading, intro = 'Welcome to %s' % station_look.title(), ''
    return render_template('site/feed.html', menu_key='current', intro=Markup(_inline(html.escape(intro))), heading=heading, posts=posts(), calm=calm,
                           info=shelter_info())


@site_pages_bp.route('/site/current-events/<post>/<path:name>')
def post_file(post, name):
    """A photo or PDF in a Shelter Feed post."""
    root = feed_dir()
    if not root or not _POST.match(post) or name.endswith('.md'):
        abort(404)
    return send_from_directory(os.path.join(root, post), name)


@site_pages_bp.route('/site/<slug>')
@site_pages_bp.route('/site/<slug>/')
@site_pages_bp.route('/site/<slug>/<sub>')
@site_pages_bp.route('/site/<slug>/<sub>/')
def page(slug, sub=''):
    # 15 Dec 2026: pages one level down (Information Resources > Software) gave a bare "Not Found" since 6 Nov.
    if not station_look.has_website():
        abort(404)
    p = find_page(slug, sub)
    if p is None:
        return render_template('site/page.html', title='Page not found', show_title=True, menu_key='',
                               body=Markup("<p>This page isn't here. Choose a page from the menu.</p>")), 404
    body = p['body']
    if not station_look.noaa_ok():
        # the weather radio is not working right now: don't offer it (lines linking to it are left out)
        body = '\n'.join(ln for ln in body.split('\n') if '/info/noaa/' not in ln)
    return render_template('site/page.html', title=p['title'], show_title=p['show_title'],
                           body=Markup(markdown(body)), menu_key=SLUG_KEYS.get(slug, ''))

