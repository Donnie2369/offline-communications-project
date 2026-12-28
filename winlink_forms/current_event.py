"""The event name on Current Events (2026-10-18 22:34).

The website's Current Events page is headed "Current Event - None".  On the
Shelter Feed tab an operator types what has happened ("6.7 Northridge
Earthquake") and the heading becomes "Current Event - 6.7 Northridge
Earthquake".  Clear puts "None" back.

The heading is the ``title`` of the Grav page ``01.current-events/modular.md``
(the folder the Shelter Feed already writes its posts into).  Grav notices the
file changed and shows the new heading.

2026-10-19 : the sentence "In the event of an emergency, ..." goes above
the heading.  So Grav's own title display is turned off (show_title '0') and
the heading is written into the page text as "# Current Event - ...", under the
sentence; the title line is still kept (it is the browser tab's name).
Each change is noted in ``<submissions>/manager/updates-event.jsonl``.
"""

import json
import os
import re
import secrets
from datetime import datetime, timezone

from flask import Blueprint, current_app, flash, request, session

import updates_feed

event_bp = Blueprint('current_event', __name__)

PAGE = 'modular.md'
PREFIX = 'Current Event - '
NONE = 'None'
MAX = 80
TITLE_LINE = re.compile(r'^title:.*$', re.M)
SHOW_TITLE = re.compile(r'^show_title:.*$', re.M)
# 2026-10-22 : the menu on the left always reads just "Current Event", whatever the heading says.
MENU_LINE = re.compile(r'^menu:.*$', re.M)
MENU = "menu: 'Current Event'"
BODY_HEADING = re.compile(r'^# Current Event - .*$', re.M)
SENTENCE = 'In the event of an emergency, the latest information available will be added here.'


def _body_heading(rest: str, title: str) -> str:
    """The page text after the header (starts with the closing '---' line), with the heading
    line set: replaced if there, else put under the sentence, else at the top of the text."""
    heading = '# ' + title.replace('#', '')
    if BODY_HEADING.search(rest):
        return BODY_HEADING.sub(lambda _m: heading, rest, count=1)
    if SENTENCE in rest:
        return rest.replace(SENTENCE, SENTENCE + '\n\n' + heading, 1)
    close_end = rest.find('\n', 1)                     # end of the closing '---' line
    if close_end == -1:
        return rest + '\n\n' + heading + '\n'
    return rest[:close_end + 1] + '\n' + heading + '\n' + rest[close_end + 1:]


def _page_path() -> str:
    root = updates_feed.pages_dir()
    return os.path.join(root, PAGE) if root else ''


def _split(text: str):
    """(front matter, rest) of a Grav page, or (None, text) if it has none."""
    if not text.startswith('---\n'):
        return None, text
    end = text.find('\n---', 4)
    if end == -1:
        return None, text
    return text[:end], text[end:]


def current() -> dict:
    """{'available': bool, 'event': '' or the event name, 'title': the whole heading}."""
    path = _page_path()
    if not path or not os.path.isfile(path):
        return {'available': False, 'event': '', 'title': ''}
    try:
        with open(path, encoding='utf-8') as f:
            head, _rest = _split(f.read())
    except OSError:
        return {'available': False, 'event': '', 'title': ''}
    m = TITLE_LINE.search(head or '')
    title = ''
    if m:
        raw = m.group(0)[len('title:'):].strip()
        try:
            title = json.loads(raw) if raw.startswith('"') else raw.strip("'")
        except ValueError:
            title = raw.strip('\'"')
    event = title[len(PREFIX):].strip() if title.startswith(PREFIX) else title
    if event == NONE:
        event = ''
    return {'available': head is not None, 'event': event, 'title': title}


def _clean(raw: str) -> str:
    text = ' '.join((raw or '').split())
    text = re.sub(r'[\x00-\x1f\x7f<>{}]', '', text)
    return text[:MAX].strip()


def set_event(event: str) -> str:
    """Write the heading. Returns the new heading. Raises OSError/ValueError."""
    path = _page_path()
    if not path or not os.path.isfile(path):
        raise ValueError('the Current Events page was not found')
    with open(path, encoding='utf-8') as f:
        text = f.read()
    head, rest = _split(text)
    if head is None:
        raise ValueError('the Current Events page has no header to change')
    title = PREFIX + (event or NONE)
    line = 'title: %s' % json.dumps(title, ensure_ascii=True)     # a JSON string is valid YAML
    head = TITLE_LINE.sub(lambda _m: line, head, count=1) if TITLE_LINE.search(head) else head + '\n' + line
    head = SHOW_TITLE.sub("show_title: '0'", head, count=1) if SHOW_TITLE.search(head) else head + "\nshow_title: '0'"
    head = MENU_LINE.sub(lambda _m: MENU, head, count=1) if MENU_LINE.search(head) else head + '\n' + MENU
    rest = _body_heading(rest, title)
    tmp = path + '.tmp-%s' % secrets.token_hex(4)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(head + rest)
    updates_feed._match_owner(tmp, os.path.dirname(path))
    os.replace(tmp, path)
    try:
        log = os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'updates-event.jsonl')
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                                'by': session.get('username', ''), 'event': event}) + '\n')
    except OSError:
        pass
    return title


@event_bp.app_template_global('current_event')
def _current_event_global():
    try:
        return current()
    except Exception:
        return {'available': False, 'event': '', 'title': ''}


@event_bp.route('/manager/updates/event', methods=['POST'])
@updates_feed.login_required
def save():
    event = '' if request.form.get('action') == 'clear' else _clean(request.form.get('event', ''))
    if request.form.get('action') != 'clear' and not event:
        flash('Type what has happened, e.g. "6.7 Northridge Earthquake", or press Clear.', 'error')
        return updates_feed._back()
    try:
        title = set_event(event)
    except (OSError, ValueError) as e:
        current_app.logger.exception('could not set the current event')
        flash('The heading was not changed: %s.' % e, 'error')
        return updates_feed._back()
    flash('Current Events now reads "%s".' % title, 'success')
    return updates_feed._back()


@event_bp.route('/manager/updates/end-event', methods=['POST'])
@updates_feed.login_required
def end_event():
    """25 Dec 2026: End this event: the heading back to none, every post off the website and the Shelter info box taken
    off, in one press.  Copies of the posts are kept on the server, as with Remove; messages are not touched."""
    if request.form.get('confirm') != 'yes':
        flash('Nothing was changed.', 'info')
        return updates_feed._back()
    name = current().get('event') or ''
    try:
        set_event('')
        if info_current().get('text'):
            set_info('')
    except (OSError, ValueError) as e:
        current_app.logger.exception('could not end the event')
        flash('The event was not ended: %s. Nothing was removed.' % e, 'error')
        return updates_feed._back()
    n = updates_feed.take_down_all('the event ended' + (' (%s)' % name if name else ''))
    flash('The event is ended%s. %s taken off the website; a copy of each is kept on the server.' % (
        ': ' + name if name else '', '%d post%s' % (n, '' if n == 1 else 's')), 'success')
    return updates_feed._back()


# ---------------------------------------------------------------- shelter info
# Standing information (meals, showers, quiet hours, where things are), kept apart from the news posts
# (2026-10-25). It shows in a box under the Current Event heading; the operator changes it on
# the Shelter Feed tab. The text is kept in <submissions>/manager/shelter-info.json for the Manager box.
INFO_MAX = 1500
INFO_START, INFO_END = '<!-- kj-shelter-info -->', '<!-- /kj-shelter-info -->'
INFO_BLOCK = re.compile(re.escape(INFO_START) + r'.*?' + re.escape(INFO_END) + r'\n?', re.S)


def _info_file() -> str:
    return os.path.join(current_app.config.get('SUBMISSIONS_FOLDER', 'submissions'), 'manager', 'shelter-info.json')


def info_current() -> dict:
    try:
        with open(_info_file(), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _info_html(text: str, when: datetime) -> str:
    from html import escape
    lines = [escape(line.strip()) for line in text.splitlines() if line.strip()]
    clock = when.strftime('%I:%M %p').lstrip('0')
    return (INFO_START + '\n<div class="kj-shelter-info" style="border:2px solid #1d5c66;border-radius:10px;'
            'padding:10px 14px;margin:12px 0;background:rgba(29,92,102,.07)">'
            '<strong>Shelter info</strong> <small style="color:#667">(changed %s %s)</small><br>%s</div>\n'
            % (when.strftime('%d %b'), clock, '<br>'.join(lines)) + INFO_END + '\n')


def set_info(text: str) -> None:
    """Write (or with empty text, remove) the Shelter info box on Current Events. Raises OSError/ValueError."""
    path = _page_path()
    if not path or not os.path.isfile(path):
        raise ValueError('the Current Events page was not found')
    text = re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', (text or '').replace('\r\n', '\n')).strip()[:INFO_MAX]
    with open(path, encoding='utf-8') as f:
        page = f.read()
    head, rest = _split(page)
    if head is None:
        raise ValueError('the Current Events page has no header')
    rest = INFO_BLOCK.sub('', rest)
    if text:
        when = updates_feed._now_local()
        block = _info_html(text, when)
        m = BODY_HEADING.search(rest)
        if m:
            rest = rest[:m.end()] + '\n\n' + block + rest[m.end():].lstrip('\n')
        elif SENTENCE in rest:
            i = rest.index(SENTENCE) + len(SENTENCE)
            rest = rest[:i] + '\n\n' + block + rest[i:].lstrip('\n')
        else:
            rest = rest.rstrip('\n') + '\n\n' + block
    tmp = path + '.tmp-%s' % secrets.token_hex(4)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(head + rest)
    updates_feed._match_owner(tmp, os.path.dirname(path))
    os.replace(tmp, path)
    info = {'text': text, 'at': updates_feed._now_local().isoformat(), 'by': session.get('username', '')}
    os.makedirs(os.path.dirname(_info_file()), exist_ok=True)
    with open(_info_file() + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(info, f)
    os.replace(_info_file() + '.tmp', _info_file())


@event_bp.app_template_global('shelter_info')
def _shelter_info_global():
    try:
        return info_current()
    except Exception:
        return {}


@event_bp.route('/manager/updates/info', methods=['POST'])
@updates_feed.login_required
def save_info():
    text = '' if request.form.get('action') == 'clear' else request.form.get('info', '')
    try:
        set_info(text)
    except (OSError, ValueError) as e:
        current_app.logger.exception('could not save the shelter info')
        flash('Shelter info was not changed: %s.' % e, 'error')
        return updates_feed._back()
    flash('Shelter info is on Current Events now.' if text.strip() else 'Shelter info box removed from Current Events.', 'success')
    return updates_feed._back()
