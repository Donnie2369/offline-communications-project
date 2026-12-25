"""Station Record (17 Nov 2026; plan: project note plan-password-reset-and-station-record-20261117.md).

One printable page per station, the same layout for every station, with every section always there.
The Manager fills in only facts that are not secret (station name, serial, type, date set up, version,
address).  Passwords, codes and Wi-Fi names are never filled in or printed: they are written by hand.
Parts not set up on this station are shaded "Not set up on this station when printed (date)", with the
blank lines kept so they can be filled in later.
"""
import os
from datetime import datetime, timezone

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

record_bp = Blueprint('station_record', __name__)


def _yes(name, default='no'):
    return (os.environ.get(name) or default).strip().lower() in ('yes', 'y', '1', 'on', 'true')


def facts():
    import kit_kind
    import update_view
    f = {'name': '', 'serial': '', 'type': '', 'set_up': '', 'version': update_view.this_version(),
         'address': request.host_url.rstrip('/'), 'printed': datetime.now(timezone.utc).strftime('%d %b %Y')}
    try:
        import site_title
        f['name'] = (site_title.current() or {}).get('title', '')
    except Exception:
        pass
    try:
        import hub_client
        info = hub_client.install_info()
        f['serial'] = info.get('install_id', '')
        f['set_up'] = str(info.get('installed_at') or '')[:10]
    except Exception:
        pass
    if kit_kind.boot_stick():
        f['type'] = 'boot stick'
    elif kit_kind.usb_only():
        f['type'] = 'Raspberry Pi'
    elif _yes('STATION_KIT'):
        f['type'] = 'go box'
    else:
        f['type'] = 'home station'
    # parts this station has (a part not set up is shaded, its lines kept)
    f['has_wifi'] = _yes('STATION_KIT') or not (kit_kind.usb_only() or kit_kind.boot_stick())
    f['has_netadmin'] = not kit_kind.boot_stick()
    f['has_computer_login'] = not kit_kind.boot_stick()
    return f


@record_bp.app_template_global('station_record_card')
def station_record_card():
    return Markup(render_template('station_record/_card.html'))


@record_bp.route('/manager/station-record')
def page():
    if not session.get('logged_in') or session.get('role') != 'admin':
        flash('Only an admin can open the Station Record.', 'error')
        return redirect(url_for('login'))
    return render_template('station_record/page.html', f=facts(), blank=request.args.get('blank') == '1')
