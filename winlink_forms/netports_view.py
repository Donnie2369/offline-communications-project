"""Network ports card (24 Dec 2026, after the Trailer's first offline build).

On a kit: the two network ports as the computer sees them right now (from the station-link helper, which runs on
the computer itself as root every minute), what is wrong in plain words, and one button: Apply the kit network again
(the same answers as setup's network stage, with nothing typed).  The upkeep helper does it, as root, from a copy of
the program checked against the signed release list.  It is how a kit set up before 2026.12.24 gets LAN 1 asking for
an address, its ports tied to their names, and the Pat firewall rule, after an update."""
import os

from flask import Blueprint, current_app, flash, redirect, render_template, session, url_for
from markupsafe import Markup

netports_bp = Blueprint('netports', __name__)


def _back():
    return redirect(url_for('manager', tab='system') + '#netportsCard')


def state():
    import station_copy
    import system_status
    import upkeep_view
    st = station_copy.link_status()
    up = upkeep_view.status()
    return {'link': st, 'ports': st.get('ports') or {}, 'problems': system_status.network_problems(st),
            'kitnet': up.get('kitnet') or {}, 'helper': up.get('installed'),
            'pending': up.get('pending')}


@netports_bp.app_template_global('netports_card')
def netports_card():
    if session.get('role') not in ('admin', 'operator'):
        return ''
    try:
        s = state()
        if os.environ.get('STATION_KIT', '') != 'yes' and not s['ports']:
            return ''              # a main station (the QTH): its network is the house's, not this card's
        return Markup(render_template('netports/_card.html', s=s, is_admin=session.get('role') == 'admin'))
    except Exception:
        current_app.logger.exception('could not draw the network ports card')
        return ''


@netports_bp.route('/manager/netports/apply', methods=['POST'])
def apply_view():
    if 'logged_in' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can change the kit network.', 'error')
        return _back()
    import upkeep_view
    if not upkeep_view.installed():
        flash('The upkeep helper is not on this station yet (it comes with the helpers: Updates card).', 'error')
        return _back()
    upkeep_view.ask('kitnet', session.get('username', ''))
    flash('Asked. The kit network is applied again within a minute (the same answers as before). The kit\'s Wi-Fi and '
          'switch may drop for a few seconds.', 'info')
    return _back()
