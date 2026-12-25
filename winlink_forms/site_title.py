"""The website's title, set from the Manager's General tab (2026-10-22).

The title lives in two Grav files, which the forms program sees through two small mounts:

  * ``config/site.yaml``: ``title:`` (the browser tab, after each page's own title) and
    ``metadata: description:`` (what search and link previews show);
  * the home page, ``pages/08.home/default.md``: its ``title:`` is the big heading with the red line.

Only those lines change; every other line of both files stays exactly as it was.  Each file is copied to
``<name>.before-title`` the first time (so the original is always there), then written in place (same file:
the mounts are of folders, but Grav and the backups see one file).  Grav notices the change by itself.
"""
import os
import re
from typing import Dict, List

CONFIG = os.environ.get('SITE_GRAV_CONFIG', '/app/grav_config/site.yaml')
HOME = os.environ.get('SITE_GRAV_HOME', '/app/grav_home/default.md')
DEFAULT = "Shelter Information"

_TOP_TITLE = re.compile(r"(?m)^title:[ \t]*(.*)$")
_META_DESC = re.compile(r"(?m)^(metadata:[ \t]*\n(?:[ \t]+.*\n)*?)([ \t]+description:[ \t]*)(.*)$")


def _yaml_value(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1].replace("''", "'")
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        return raw[1:-1].replace('\\"', '"')
    return raw


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _front_matter(text: str):
    """(start, end) of the YAML between the first two '---' lines, or None."""
    m = re.match(r'---[ \t]*\n(.*?\n)---[ \t]*\n', text, re.S)
    return (m.start(1), m.end(1)) if m else None


def current(config: str = None, home: str = None) -> Dict:
    """What the website shows now: {'title', 'heading', 'readable'}."""
    config, home = config or CONFIG, home or HOME
    out = {'title': '', 'heading': '', 'readable': True}
    try:
        m = _TOP_TITLE.search(open(config, encoding='utf-8').read())
        out['title'] = _yaml_value(m.group(1)) if m else ''
    except OSError:
        out['readable'] = False
    try:
        text = open(home, encoding='utf-8').read()
        fm = _front_matter(text)
        if fm:
            m = _TOP_TITLE.search(text[fm[0]:fm[1]])
            out['heading'] = _yaml_value(m.group(1)) if m else ''
    except OSError:
        out['readable'] = False
    return out


def _write_in_place(path: str, text: str) -> None:
    keep = path + '.before-title'
    if not os.path.exists(keep):
        with open(path, 'rb') as src, open(keep, 'wb') as dst:
            dst.write(src.read())
    with open(path, 'r+', encoding='utf-8') as f:
        f.seek(0)
        f.write(text)
        f.truncate()


def apply(title: str, config: str = None, home: str = None) -> List[str]:
    """Put ``title`` on the website.  Returns what changed (plain words).  Raises OSError/ValueError."""
    config, home = config or CONFIG, home or HOME
    q = _quote(title)
    changed = []

    text = open(config, encoding='utf-8').read()
    new = text
    if _TOP_TITLE.search(new):
        new = _TOP_TITLE.sub(lambda m: 'title: ' + q, new, count=1)
    else:
        new = 'title: %s\n' % q + new
    if _META_DESC.search(new):
        new = _META_DESC.sub(lambda m: m.group(1) + m.group(2) + q, new, count=1)
    if new != text:
        _write_in_place(config, new)
        changed.append('browser tab and search description')

    text = open(home, encoding='utf-8').read()
    fm = _front_matter(text)
    if not fm:
        raise ValueError('the home page has no settings block (front matter); its heading was not changed')
    head = text[fm[0]:fm[1]]
    if _TOP_TITLE.search(head):
        head2 = _TOP_TITLE.sub(lambda m: 'title: ' + q, head, count=1)
    else:
        head2 = 'title: %s\n' % q + head
    new = text[:fm[0]] + head2 + text[fm[1]:]
    if new != text:
        _write_in_place(home, new)
        changed.append('home page heading')

    now = current(config, home)
    if now['title'] != title or now['heading'] != title:
        raise ValueError('the title did not read back as written (website files may be read-only)')
    return changed
