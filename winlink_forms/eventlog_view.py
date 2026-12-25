"""Event recorder on the System tab (27 Oct 2026).

The recorder itself (kj6ttn-fairlog, built for the 24 Oct street fair) runs as root on the server, from a
timer once a minute, and writes counts only.  This card lets admins and operators start it, stop it and add
notes without a terminal, and download the report it makes when a recording ends.

How it talks to the recorder (no shell, no root in the website):
  * the card writes eventlog/request.json  {"action": "start"|"stop"|"note", ...}; the recorder's next
    minute carries it out and removes it;
  * the recorder writes eventlog/status.json for the card, and the reports into eventlog/reports/
    (the newest 2 are kept: The owner, 27 Oct).
"""
import json
import os
import re
import time
from datetime import datetime, timedelta

from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory,
                   session, url_for)
from markupsafe import Markup

eventlog_bp = Blueprint('eventlog', __name__)
STALE_MINUTES = 5          # the recorder writes its status every minute, recording or not
REPORT_NAME = re.compile(r'^event-\d{8}-\d{4}\.html$')
ROLES = ('admin', 'operator')


def folder() -> str:
    import manager_settings
    return os.path.join(manager_settings.data_folder(), 'eventlog')


def _read(name, default=None):
    try:
        with open(os.path.join(folder(), name), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _history(n=6):
    out = []
    try:
        with open(os.path.join(folder(), 'history.jsonl'), encoding='utf-8') as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return list(reversed(out[-n:]))


def status() -> dict:
    st = _read('status.json', {}) or {}
    # The recorder writes the server's own local time; the website may run in UTC, so compare by the clock count.
    try:
        alive = abs(time.time() - float(st.get('updated_epoch') or 0)) < STALE_MINUTES * 60
    except (TypeError, ValueError):
        alive = False
    pending = _read('request.json', None)
    reports = [r for r in (st.get('reports') or []) if REPORT_NAME.match(str(r.get('name', '')))]
    return dict(st, installed=bool(st), alive=alive, pending=pending, reports=reports, history=_history())


def _allowed() -> bool:
    return bool(session.get('logged_in')) and session.get('role') in ROLES


@eventlog_bp.app_template_global('eventlog_card')
def eventlog_card():
    try:
        if not _allowed():
            return ''
        e = status()
        try:                    # 8 hours from now, in the server's own time (the recorder's clock)
            base = datetime.strptime(e.get('updated', ''), '%Y-%m-%dT%H:%M:%S')
        except ValueError:
            base = datetime.now()
        default_until = (base + timedelta(hours=8)).strftime('%H:%M')
        return Markup(render_template('eventlog/_card.html', e=e, default_until=default_until))
    except Exception:
        current_app.logger.exception('could not draw the event recorder card')
        return ''


def _back():
    return redirect(url_for('manager', tab='system') + '#eventlogCard')


def _ask(req: dict) -> None:
    os.makedirs(folder(), exist_ok=True)
    req.update(by=session.get('username', ''), asked=datetime.now().strftime('%Y-%m-%dT%H:%M:%S'))
    tmp = os.path.join(folder(), 'request.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(req, f)
    os.replace(tmp, os.path.join(folder(), 'request.json'))


def _guard():
    if not session.get('logged_in'):
        return redirect(url_for('login', next=request.url))
    if session.get('role') not in ROLES:
        flash('Only admins and operators can use the event recorder.', 'error')
        return _back()
    if _read('request.json', None):
        flash('The recorder has not picked up the last request yet. Wait a minute and reload.', 'error')
        return _back()
    return None


@eventlog_bp.route('/manager/eventlog/start', methods=['POST'])
def start():
    g = _guard()
    if g:
        return g
    until = (request.form.get('until') or '').strip()
    if until and not re.match(r'^\d\d:\d\d$', until):
        flash('End time not understood. Use the clock box, for example 18:00.', 'error')
        return _back()
    req = {'action': 'start'}
    if until:
        req['until'] = until
    _ask(req)
    flash('Starting. The recorder picks it up within a minute (reload to see it).', 'success')
    return _back()


@eventlog_bp.route('/manager/eventlog/stop', methods=['POST'])
def stop():
    g = _guard()
    if g:
        return g
    _ask({'action': 'stop'})
    flash('Stopping. Within a minute it stops and makes the report, ready to download here (reload to see it).',
          'success')
    return _back()


@eventlog_bp.route('/manager/eventlog/note', methods=['POST'])
def note():
    g = _guard()
    if g:
        return g
    text = ' '.join((request.form.get('text') or '').split())[:300]
    if not text:
        flash('Type a note first.', 'error')
        return _back()
    _ask({'action': 'note', 'text': text})
    flash('Note saved within a minute.', 'success')
    return _back()


@eventlog_bp.route('/manager/eventlog/report/<name>')
def report(name):
    if not session.get('logged_in'):
        return redirect(url_for('login', next=request.url))
    if session.get('role') not in ROLES or not REPORT_NAME.match(name):
        abort(404)
    path = os.path.abspath(os.path.join(folder(), 'reports'))
    if not os.path.isfile(os.path.join(path, name)):
        abort(404)
    return send_from_directory(path, name, as_attachment=request.args.get('view') != '1', mimetype='text/html')
