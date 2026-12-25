"""Mail for served agencies (R&D, 2 Dec 2026).

Return mail is built for served agencies first.  Public replies wait: an evacuee may have moved on, so a
reply could keep arriving at a shelter they have left.  Agency staff stay with their post, so their mail
has somewhere to go.

How mail gets here: the radio operator handles Winlink addresses however suits the event (the station
call, one tactical, several).  Anything the operator's Winlink passes to this station's Pat lands in
Pat's inbox.  This module never needs to know which address it came to.  It only reads Pat's inbox
(read-only, the same folder the pickup log reads) and decides who each message is for:

  1. a reply to a form sent from here: the subject, without "RE:" or "FW:", is the subject of a
     served-agency form this station sent;
  2. the message number of such a form, written in the subject or text ("MSG 123", "message #123");
  3. the name of someone who signed in and filed a form here ("JANE DOE" or "DOE, JANE");
  4. the name of an agency on the agency list ("Red Cross", "County Office of Emergency Services").

The first that finds exactly one answer wins.  Anything else goes on the "not matched" list on the
Manager, where an operator assigns it to an agency (or marks it not agency mail).  An operator's choice
always wins over the automatic one.

Who sees what: a message for a person is also for their agency.  Everyone signed in for that agency sees
all of the agency's mail (shifts change; whoever is on for the Red Cross needs the Red Cross traffic).
Agency staff see mail only once an admin switches it on (Manager, Served Agency Messages tab).  The
agency sign-in has no password, so anyone who chooses an agency can read its mail: the card says so.

Nothing here writes to Pat's folder.  What this module keeps (who a message was given to, who read it)
is in ``<manager data>/agency/mail_state.json``.
"""

import glob
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional, Tuple

from flask import (Blueprint, Response, abort, current_app, flash, redirect,
                   render_template, request, session, url_for)
from markupsafe import Markup

try:
    import fcntl
except ImportError:          # Windows, for development only
    fcntl = None

agency_mail_bp = Blueprint('agency_mail', __name__)

STATE_NAME = 'mail_state.json'
NOT_AGENCY = '-'                    # an operator's "not agency mail"
MAX_FILES = 400                     # newest messages read from the inbox
HEAD_LINES = 40                     # lines of text searched for names
MID_OK = re.compile(r'^[A-Za-z0-9]{1,20}$')
PREFIX = re.compile(r'^\s*((RE|FW|FWD|AW|TR|SV)\s*:\s*)+', re.I)
NUMBER = re.compile(r'\b(?:MSG|MESSAGE|NR|NUMBER|REF)\b\.?\s*(?:NO\.?|NR\.?|NUMBER|#)?\s*[:#]?\s*0*(\d{1,6})\b', re.I)


# --- small helpers --------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def _folder() -> str:
    import manager_settings
    folder = os.path.join(manager_settings.data_folder(), 'agency')
    os.makedirs(folder, exist_ok=True)
    return folder


def _read_json(path: str, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _state_path() -> str:
    return os.path.join(_folder(), STATE_NAME)


def load_state() -> Dict:
    data = _read_json(_state_path(), {})
    if not isinstance(data, dict):
        data = {}
    data.setdefault('agency_reading', False)
    if not isinstance(data.get('messages'), dict):
        data['messages'] = {}
    return data


@contextmanager
def _changing():
    """Read, change and write the state with one worker at a time."""
    lock = open(os.path.join(_folder(), '.mail_state.lock'), 'a')
    try:
        if fcntl:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        data = load_state()
        yield data
        tmp = '%s.%d.tmp' % (_state_path(), os.getpid())
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, _state_path())
    finally:
        lock.close()


def _norm(text: str) -> str:
    """Upper case, punctuation to spaces, one space between words."""
    return ' '.join(re.sub(r"[^0-9A-Za-z']+", ' ', str(text or '')).upper().split())


def same_agency(a: str, b: str) -> bool:
    return bool(a) and _norm(a) == _norm(b)


def agency_reading_on() -> bool:
    return bool(load_state().get('agency_reading'))


# --- Pat's inbox ----------------------------------------------------------------------

def _pat_dir() -> str:
    folder = str(current_app.config.get('PAT_DATA_DIR') or '').strip()
    return folder if folder and os.path.isdir(folder) else ''


def inbox_files() -> List[str]:
    folder = _pat_dir()
    if not folder:
        return []
    files = glob.glob(os.path.join(folder, 'mailbox', '*', 'in', '*.b2f'))
    files.sort(key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0)
    return files[-MAX_FILES:]


def _decode(raw: bytes, charset: str = '') -> str:
    for enc in ([charset] if charset else []) + ['utf-8']:
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode('latin-1', 'replace')


def parse_b2f(raw: bytes) -> Optional[Dict]:
    """One of Pat's stored messages: header lines, a blank line, the body, then each attachment."""
    head, sep, rest = raw.partition(b'\r\n\r\n')
    if not sep:
        head, sep, rest = raw.partition(b'\n\n')
        if not sep:
            return None
    msg = {'mid': '', 'subject': '', 'from': '', 'to': [], 'cc': [], 'date': '', 'body': '', 'files': []}
    body_len, charset, files = None, '', []
    for line in head.decode('latin-1', 'replace').replace('\r\n', '\n').split('\n'):
        key, _, value = line.partition(':')
        key, value = key.strip().lower(), value.strip()
        if key == 'mid':
            msg['mid'] = value
        elif key == 'subject':
            msg['subject'] = value
        elif key == 'from':
            msg['from'] = value
        elif key in ('to', 'cc'):
            msg[key].append(value)
        elif key == 'date':
            msg['date'] = value
        elif key == 'body':
            try:
                body_len = int(value)
            except ValueError:
                body_len = None
        elif key == 'file':
            size, _, name = value.partition(' ')
            try:
                files.append((int(size), name.strip()))
            except ValueError:
                pass
        elif key == 'content-type':
            m = re.search(r'charset\s*=\s*"?([A-Za-z0-9_.:-]+)', value)
            charset = m.group(1) if m else ''
    if body_len is None:
        body_len = len(rest)
    msg['body'] = _decode(rest[:body_len], charset).replace('\r\n', '\n')
    pos = len(head) + len(sep) + body_len           # attachment positions are counted from the file's start
    for size, name in files:
        if raw[pos:pos + 2] == b'\r\n':
            pos += 2
        msg['files'].append({'name': os.path.basename(name) or 'attachment', 'size': size, 'start': pos})
        pos += size
    return msg


def read_message(path: str) -> Optional[Dict]:
    try:
        with open(path, 'rb') as f:
            raw = f.read(4 * 1024 * 1024)
    except OSError:
        return None
    msg = parse_b2f(raw)
    if msg:
        if not msg['mid']:
            msg['mid'] = os.path.splitext(os.path.basename(path))[0]
        msg['path'] = path
        msg['at'] = _when(msg.get('date'), path)
    return msg


def _when(date: str, path: str) -> str:
    """The message's date in the station's UTC form ("2026-12-02T18:04:00Z")."""
    for fmt in ('%Y/%m/%d %H:%M', '%Y/%m/%d %H:%M:%S'):
        try:
            return datetime.strptime(date, fmt).strftime('%Y-%m-%dT%H:%M:00Z')
        except (TypeError, ValueError):
            pass
    try:
        return parsedate_to_datetime(date).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except (TypeError, ValueError, IndexError):
        pass
    try:
        return datetime.fromtimestamp(os.path.getmtime(path), timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except OSError:
        return ''


def find(mid: str) -> Optional[Dict]:
    if not MID_OK.match(mid or ''):
        return None
    folder = _pat_dir()
    if not folder:
        return None
    for path in glob.glob(os.path.join(folder, 'mailbox', '*', 'in', mid + '.b2f')):
        return read_message(path)
    return None


# --- what this station sent, and who it knows -----------------------------------------

def sent_forms() -> List[Dict]:
    """Served-agency forms filed here: their message number, subject and who filed them."""
    out = []
    folder = current_app.config.get('SUBMISSION_RECORDS_FOLDER') or ''
    for path in glob.glob(os.path.join(folder, 'submission_log_*.json')):
        log = _read_json(path, {})
        if not isinstance(log, dict):
            continue
        sender = log.get('sender') if isinstance(log.get('sender'), dict) else {}
        if not sender.get('agency'):
            continue
        subjects = [str((log.get('pat') or {}).get('subject') or '')]
        subjects += _form_subjects(str(log.get('filename') or ''))
        out.append({'seq': log.get('seq'), 'subjects': [x for x in dict.fromkeys(subjects) if x.strip()],
                    'subject': next((x for x in subjects if x.strip()), ''),
                    'first': str(sender.get('first') or ''), 'last': str(sender.get('last') or ''),
                    'agency': str(sender.get('agency') or ''), 'file': str(log.get('filename') or '')})
    return out


def _form_subjects(name: str) -> List[str]:
    """The subject line typed into a saved form (Winlink forms call it Subjectline, Subject or Subj)."""
    if not name or os.sep in name or name.startswith('.'):
        return []
    data = _read_json(os.path.join(current_app.config.get('SUBMISSIONS_FOLDER') or '', name), {})
    if not isinstance(data, dict):
        return []
    out = []
    for key, value in data.items():
        if str(key).lower() in ('subjectline', 'subject', 'subj', 'msgsubject') and str(value).strip():
            out.append(' '.join(str(value).split())[:200])
    return out


def known_people(forms: List[Dict]) -> List[Dict]:
    """Everyone who filed a form here, plus everyone who signed in (newest agency for each name)."""
    people = {}
    path = os.path.join(_folder(), 'signins.jsonl')
    try:
        with open(path, encoding='utf-8') as f:
            lines = f.readlines()[-2000:]
    except OSError:
        lines = []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('event') == 'signin' and e.get('first') and e.get('last') and e.get('agency'):
            people[(_norm(e['first']), _norm(e['last']))] = {'first': e['first'], 'last': e['last'],
                                                            'agency': e['agency']}
    for f in forms:
        if f['first'] and f['last']:
            people[(_norm(f['first']), _norm(f['last']))] = {'first': f['first'], 'last': f['last'],
                                                            'agency': f['agency']}
    return list(people.values())


def agency_names() -> List[str]:
    import agency_login
    names = list(agency_login.agencies())
    path = os.path.join(_folder(), 'signins.jsonl')
    try:
        with open(path, encoding='utf-8') as f:
            for line in f.readlines()[-2000:]:
                try:
                    a = json.loads(line).get('agency') or ''
                except ValueError:
                    continue
                if a and not any(same_agency(a, n) for n in names):
                    names.append(a)
    except OSError:
        pass
    return names


def _aliases(name: str) -> List[str]:
    """The ways an agency's name may be written: whole, without the part in brackets, the part in brackets,
    and without a leading "American" (so "Red Cross")."""
    out = [_norm(name)]
    m = re.match(r'^(.*?)\s*\((.*?)\)\s*$', name)
    if m:
        out += [_norm(m.group(1)), _norm(m.group(2))]
    for a in list(out):
        if a.startswith('AMERICAN ') and len(a) > 9:
            out.append(a[9:])
    return [a for a in dict.fromkeys(out) if len(a) >= 3]


def _has(text: str, words: str) -> bool:
    return bool(words) and (' %s ' % words) in (' %s ' % text)


# --- who a message is for ----------------------------------------------------------

def match(msg: Dict, forms: List[Dict], people: List[Dict], agencies: List[str]) -> Dict:
    """{'agency', 'person', 'how'}; agency '' when nothing matched for certain."""
    subject = PREFIX.sub('', msg.get('subject') or '').strip()
    if subject:
        want = _norm(subject)
        hits = [f for f in forms if any(_norm(x) == want for x in (f.get('subjects') or [f.get('subject', '')]) if x)]
        if len({(f['agency'], f['first'], f['last']) for f in hits}) == 1:
            f = hits[0]
            return {'agency': f['agency'], 'person': ('%s %s' % (f['first'], f['last'])).strip(),
                    'how': 'a reply to form %s' % (('message %s' % f['seq']) if f['seq'] is not None else f['subject'])}
    head = '\n'.join((msg.get('body') or '').split('\n')[:HEAD_LINES])
    text = '%s\n%s' % (msg.get('subject') or '', head)
    numbers = {int(n) for n in NUMBER.findall(text)}
    if numbers:
        hits = [f for f in forms if f['seq'] is not None and str(f['seq']).isdigit() and int(f['seq']) in numbers]
        if len({(f['agency'], f['first'], f['last']) for f in hits}) == 1:
            f = hits[0]
            return {'agency': f['agency'], 'person': ('%s %s' % (f['first'], f['last'])).strip(),
                    'how': 'message number %s' % f['seq']}
    flat = _norm(text)
    hits = []
    for p in people:
        first, last = _norm(p['first']), _norm(p['last'])
        if _has(flat, '%s %s' % (first, last)) or _has(flat, '%s %s' % (last, first)):
            hits.append(p)
    if len(hits) == 1:
        p = hits[0]
        return {'agency': p['agency'], 'person': '%s %s' % (p['first'], p['last']), 'how': 'the name %s %s' % (
            p['first'], p['last'])}
    if len(hits) > 1 and len({_norm(p['agency']) for p in hits}) == 1:
        return {'agency': hits[0]['agency'], 'person': '', 'how': 'names of more than one %s person' % hits[0]['agency']}
    found = [a for a in agencies if any(_has(flat, alias) for alias in _aliases(a))]
    if len(found) == 1:
        return {'agency': found[0], 'person': '', 'how': 'the agency name'}
    return {'agency': '', 'person': '', 'how': 'more than one agency named' if found else ''}


def messages() -> List[Dict]:
    """Every message in Pat's inbox, newest first, with who it is for (an operator's choice first)."""
    files = inbox_files()
    if not files:
        return []
    forms = sent_forms()
    people = known_people(forms)
    agencies = agency_names()
    state = load_state()['messages']
    out = []
    for path in files:
        msg = read_message(path)
        if not msg:
            continue
        auto = match(msg, forms, people, agencies)
        kept = state.get(msg['mid']) or {}
        chosen = kept.get('assign') if isinstance(kept.get('assign'), dict) else None
        if chosen:
            msg.update(agency=chosen.get('agency', ''), person=chosen.get('person', ''),
                       how='given by %s' % (chosen.get('by') or 'an operator'), by_hand=True)
        else:
            msg.update(auto, by_hand=False)
        msg['auto'] = auto
        msg['read'] = kept.get('read') or []
        msg['hidden'] = msg['agency'] == NOT_AGENCY
        out.append(msg)
    out.sort(key=lambda m: m.get('at') or '', reverse=True)
    return out


def for_agency(agency: str) -> List[Dict]:
    return [m for m in messages() if not m['hidden'] and same_agency(m['agency'], agency)]


def unread_count(who: Dict) -> int:
    if not who or not agency_reading_on():
        return 0
    n = 0
    for m in for_agency(who.get('agency', '')):
        if not any(same_agency(r.get('agency', ''), who.get('agency', '')) for r in m['read']):
            n += 1
    return n


def _note_read(mid: str, who: str, agency: str) -> None:
    with _changing() as data:
        entry = data['messages'].setdefault(mid, {})
        reads = entry.setdefault('read', [])
        if not any(r.get('who') == who for r in reads):
            reads.append({'who': who, 'agency': agency, 'at': _now()})
            del reads[:-50]


# --- who may look ------------------------------------------------------------------

def _operator() -> bool:
    return bool(session.get('logged_in'))


def _agency_user() -> Optional[Dict]:
    import agency_login
    return agency_login.current()


def _may_see(msg: Dict) -> bool:
    if _operator():
        return True
    who = _agency_user()
    return bool(who and agency_reading_on() and not msg.get('hidden')
                and same_agency(msg.get('agency', ''), who.get('agency', '')))


def _with_match(mid: str) -> Optional[Dict]:
    for m in messages():
        if m['mid'] == mid:
            return m
    return None


# --- pages for agency staff -----------------------------------------------------------

@agency_mail_bp.route('/agency/mail')
def inbox():
    who = _agency_user()
    if not who and not _operator():
        return redirect(url_for('agency.signin', next=request.path))
    if _operator() and not who:
        return redirect(url_for('manager', tab='agency') + '#agencyMailCard')
    if not agency_reading_on():
        return render_template('agency/mail.html', who=who, off=True, items=[]), 200
    items = for_agency(who.get('agency', ''))
    me = '%s %s' % (who.get('first', ''), who.get('last', ''))
    for m in items:
        m['new'] = not any(same_agency(r.get('agency', ''), who.get('agency', '')) for r in m['read'])
        m['mine'] = bool(m.get('person')) and _norm(m['person']) == _norm(me)
    return render_template('agency/mail.html', who=who, off=False, items=items)


@agency_mail_bp.route('/agency/mail/<mid>')
def show(mid):
    msg = _with_match(mid) if MID_OK.match(mid or '') else None
    if not msg:
        abort(404)
    if not _may_see(msg):
        if not _agency_user() and not _operator():
            return redirect(url_for('agency.signin', next=request.path))
        abort(404)                  # not theirs: the same answer as "no such message"
    who = _agency_user()
    if who and not _operator():
        _note_read(mid, '%s %s (ID %s)' % (who.get('first', ''), who.get('last', ''), who.get('id', '')),
                   who.get('agency', ''))
    elif _operator():
        _note_read(mid, 'operator %s' % (session.get('username') or ''), '')
    return render_template('agency/mail_message.html', m=msg, who=who, operator=_operator(),
                           agencies=agency_names(), not_agency=NOT_AGENCY)


@agency_mail_bp.route('/agency/mail/<mid>/file/<int:n>')
def attachment(mid, n):
    msg = _with_match(mid) if MID_OK.match(mid or '') else None
    if not msg or not _may_see(msg) or not (0 <= n < len(msg['files'])):
        abort(404)
    f = msg['files'][n]
    try:
        with open(msg['path'], 'rb') as fh:
            raw = fh.read(4 * 1024 * 1024)
    except OSError:
        abort(404)
    data = raw[f['start']:f['start'] + f['size']]
    name = re.sub(r'[^A-Za-z0-9._ -]', '_', f['name'])[:120] or 'attachment'
    return Response(data, mimetype='application/octet-stream',
                    headers={'Content-Disposition': 'attachment; filename="%s"' % name,
                             'X-Content-Type-Options': 'nosniff'})


# --- the Manager -----------------------------------------------------------------------

@agency_mail_bp.app_template_global('agency_mail_card')
def agency_mail_card():
    try:
        items = messages()
        return Markup(render_template(
            'agency/_mail_card.html', items=items, pat_seen=bool(_pat_dir()), on=agency_reading_on(),
            agencies=agency_names(), not_agency=NOT_AGENCY,
            unmatched=sum(1 for m in items if not m['agency']),
            matched=sum(1 for m in items if m['agency'] and not m['hidden'])))
    except Exception:
        current_app.logger.exception('could not draw the agency mail card')
        return ''


@agency_mail_bp.app_template_global('agency_mail_unread')
def agency_mail_unread():
    try:
        return unread_count(_agency_user())
    except Exception:
        current_app.logger.exception('could not count agency mail')
        return 0


def _back():
    return redirect(url_for('manager', tab='agency') + '#agencyMailCard')


@agency_mail_bp.route('/manager/agency-mail/<mid>/assign', methods=['POST'])
def assign(mid):
    if not _operator():
        return redirect(url_for('login'))
    if not MID_OK.match(mid or ''):
        abort(404)
    agency = ' '.join((request.form.get('agency') or '').split())[:80]
    person = ' '.join((request.form.get('person') or '').split())[:80]
    if agency and agency != NOT_AGENCY and not any(same_agency(agency, a) for a in agency_names()):
        flash('Choose an agency from the list.', 'error')
        return _back()
    by = session.get('username') or 'an operator'
    with _changing() as data:
        entry = data['messages'].setdefault(mid, {})
        if agency:
            entry['assign'] = {'agency': agency, 'person': '' if agency == NOT_AGENCY else person,
                               'by': by, 'at': _now()}
        else:
            entry.pop('assign', None)
    try:
        import message_log
        message_log.append('agency_mail_assigned', mid=mid, by=by,
                           agency='not agency mail' if agency == NOT_AGENCY else (agency or 'automatic'),
                           person=person if agency and agency != NOT_AGENCY else '')
    except Exception:
        current_app.logger.exception('could not log the agency mail choice for %s', mid)
    if not agency:
        flash('Message %s: back to the automatic choice.' % mid, 'success')
    elif agency == NOT_AGENCY:
        flash('Message %s: marked not agency mail. Agency staff do not see it.' % mid, 'success')
    else:
        flash('Message %s given to %s%s.' % (mid, agency, (' (%s)' % person) if person else ''), 'success')
    return _back()


@agency_mail_bp.route('/manager/agency-mail/switch', methods=['POST'])
def switch():
    if not _operator() or session.get('role') != 'admin':
        flash('Only an admin can change who reads agency mail.', 'error')
        return _back()
    on = request.form.get('on') == '1'
    with _changing() as data:
        data['agency_reading'] = on
        data['switched'] = {'on': on, 'by': session.get('username') or '', 'at': _now()}
    flash('Agency staff %s read their agency\'s mail.' % ('can now' if on else 'can no longer'), 'success')
    return _back()
