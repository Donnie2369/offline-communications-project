"""The "Website pages" card (6 Nov 2026): change the words on the website's own pages from the Manager.

Grav, the old website program, had its own editor at /admin.  The website's pages are now drawn by the forms
program (site_pages.py), so the few pages that only had that editor are changed here instead:
Send a Message Now, Information Resources, Weather and Served Agency ICS Message.  (The Current Event page has the
Shelter Feed card; the Communication plan has its own card; the website title is on the General tab.)

Each page is one file in the website's pages folder: a header (title, shown or not) and the text, in simple
Markdown (**bold**, [link text](/address), "* " for a list, a blank line between paragraphs).  Every save keeps the
page as it was beside it (default.md.before-YYYYMMDD-HHMMSSZ), so nothing is lost.  Admins only.
"""

import json
import os
import re
import secrets
from datetime import datetime, timezone
from typing import Dict, List

from flask import Blueprint, current_app, flash, redirect, request, session, url_for

import site_pages
import updates_feed

website_pages_bp = Blueprint('website_pages', __name__)

# (address, what the card calls it)
EDITABLE = (('public-access-send-a-message', 'Send a Message Now'),
            ('information-recources-test', 'Information Resources'),
            ('weather', 'Weather'),
            ('served-agency-ics-message', 'Served Agency ICS Message'))
TITLE_MAX = 80
TEXT_MAX = 20000


def _file(slug: str) -> str:
    root = site_pages.PAGES
    if not os.path.isdir(root):
        return ''
    for name in sorted(os.listdir(root)):
        m = site_pages._FOLDER.match(name)
        if m and m.group(2) == slug:
            return site_pages._page_file(os.path.join(root, name))
    return ''


def _split(text: str):
    """(header lines, body) of a page file."""
    if text.startswith('---'):
        head, sep, body = text[3:].lstrip('\n').partition('\n---')
        if sep:
            return head, body.lstrip('\n')
    return '', text


def pages() -> List[Dict]:
    out = []
    for slug, label in EDITABLE:
        path = _file(slug)
        if not path:
            continue
        head, body = _split(open(path, encoding='utf-8').read())
        header, _ = site_pages._front(open(path, encoding='utf-8').read())
        shown = not (header.get('published') is False or str(header.get('published')).lower() == 'false')
        out.append({'slug': slug, 'label': label, 'title': header.get('title', ''), 'text': body.rstrip('\n'),
                    'shown': shown, 'url': '/' + slug})
    return out


def _set(head: str, key: str, line: str) -> str:
    rx = re.compile(r'^%s:.*$' % re.escape(key), re.M)
    return rx.sub(lambda _m: line, head, count=1) if rx.search(head) else (head.rstrip('\n') + '\n' + line)


def save(slug: str, title: str, text: str, shown: bool) -> bool:
    """Write one page (the old one kept beside it). False if nothing changed."""
    path = _file(slug)
    if not path:
        raise ValueError('that page is not on this station')
    old = open(path, encoding='utf-8').read()
    head, _body = _split(old)
    head = _set(head, 'title', 'title: %s' % json.dumps(title))
    head = _set(head, 'published', 'published: %s' % ('true' if shown else 'false'))
    new = '---\n%s\n---\n\n%s\n' % (head.strip('\n'), text.strip('\n'))
    if new == old:
        return False
    keep = '%s.before-%s' % (path, datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%SZ'))
    with open(keep, 'w', encoding='utf-8') as f:
        f.write(old)
    tmp = path + '.tmp-%s' % secrets.token_hex(4)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    updates_feed._match_owner(tmp, os.path.dirname(path))
    os.replace(tmp, path)
    return True


@website_pages_bp.app_template_global('website_pages')
def _website_pages_global():
    try:
        return pages()
    except Exception:
        current_app.logger.exception('could not read the website pages')
        return []


@website_pages_bp.route('/manager/website-pages', methods=['POST'])
@updates_feed.login_required
def save_route():
    back = redirect(url_for('manager', tab='updates') + '#websitePagesCard')
    if session.get('role') != 'admin':
        flash('Only an admin can change the website pages.', 'error')
        return back
    slug = request.form.get('slug', '')
    if slug not in dict(EDITABLE):
        flash('That page cannot be changed here.', 'error')
        return back
    title = re.sub(r'[<>{}\n\r]', '', (request.form.get('title') or '').strip())[:TITLE_MAX]
    text = (request.form.get('text') or '').replace('\r\n', '\n')[:TEXT_MAX]
    if not title:
        flash('The page needs a title, so nothing was changed.', 'error')
        return back
    try:
        changed = save(slug, title, text, request.form.get('shown') == 'on')
    except (OSError, ValueError) as e:
        current_app.logger.exception('could not save a website page')
        flash('The page was not changed: %s.' % e, 'error')
        return back
    flash(('"%s" saved. The page as it was is kept beside it.' % title) if changed else 'No changes to save.',
          'success' if changed else 'info')
    return back
