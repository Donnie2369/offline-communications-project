"""One Manager card at a time, for cards that refresh themselves (2026-10-27: "a refresh or some way so
operators don't think it's frozen").

GET /manager/card/<name> returns just that card's HTML, drawn by the same function the Manager page uses, so a
card looks exactly the same after it refreshes.  The page's script (templates/_refresh.html) asks every 10 s
while the card is waiting on a helper and every 30 s for live figures, and never while someone is typing in it.
"""
import importlib

from flask import Blueprint, Response, abort, current_app, session

card_refresh_bp = Blueprint('card_refresh', __name__)

# name -> (module, function that draws the card).  Only these; nothing else can be asked for.
CARDS = {
    'handoff': ('handoff_view', 'handoff_card'),
    'usbcopy': ('handoff_view', 'usb_copy_card'),
    'tamper': ('tamper_view', 'tamper_card'),
    'eventlog': ('eventlog_view', 'eventlog_card'),
    'noaa': ('noaa_view', 'render_card'),
    'bootstick': ('bootstick_view', 'bootstick_card'),
    'speech': ('media_view', 'render_speech_card'),          # 24 Nov 2026: live download progress
    'copyfrom': ('copy_view', 'render_card'),                # 24 Nov 2026: Copy from another station
    'recovery': ('recovery_view', 'render_panel'),           # 13 Dec 2026: live progress (it froze at 10% on the QTH)
    'installstick': ('handoff_view', 'install_stick_card'),  # 13 Dec 2026: the install files being made
}


@card_refresh_bp.route('/manager/card/<name>')
def card(name):
    if not session.get('logged_in'):
        abort(401)
    if name not in CARDS:
        abort(404)
    module, func = CARDS[name]
    try:
        html = getattr(importlib.import_module(module), func)()
    except Exception:
        current_app.logger.exception('could not draw the %s card for its refresh', name)
        abort(500)
    resp = Response(str(html or ''), mimetype='text/html')
    resp.headers['Cache-Control'] = 'no-store'
    return resp
