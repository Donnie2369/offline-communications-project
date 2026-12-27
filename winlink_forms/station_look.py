"""The one look for every public page: the menu and the header (6 Nov 2026).

Every public page on a station has the same left menu and the same header (badge, "Communication Center", the
website title), whichever parts were installed.  The look itself is one stylesheet, /info/look/station.css, served
by the web server; this module decides what the MENU holds, in one place:

  * the Flask pages (public message form, agency sign-in, forms list...) draw it with templates/_station_frame.html;
  * the plain information pages (/info/...) fill it in their browser from /forms/look/menu.json (station.js).

The menu follows the home station's website, in the same order, and shows only the parts this station has.
"""

import os
from typing import Dict, List

from flask import Blueprint, jsonify

import kit_kind

station_look_bp = Blueprint('station_look', __name__)

DEFAULT_TITLE = 'Shelter information'


def has_website() -> bool:
    """Does this station have the website pages (Current Event, Communication plan, Weather)?  Not on the
    USB-stick-only kit."""
    return not kit_kind.usb_only()


def title() -> str:
    """The website title, as the Manager's General tab sets it."""
    t = ''
    try:
        import site_title
        info = site_title.current()
        t = info.get('title') or info.get('heading') or ''
    except Exception:
        t = ''
    t = t or (os.environ.get('SITE_TITLE') or '').strip()
    if not t:
        # 22 Nov 2026: a boot stick laptop sets the site's name in the Manager's settings (start screen); use it
        try:
            import manager_settings
            t = (manager_settings.load().get('site_title') or '').strip()
        except Exception:
            t = ''
    return t or DEFAULT_TITLE


def news_on() -> bool:
    """22 Nov 2026: is the shelter news (the Current Event page) on?  A full station can switch it off on the
    Features card; then the home page follows the other rules (public only: the send page; agency only: the
    forms list; both: a welcome line).  On by default; never on the USB-stick-only kit (no website)."""
    return has_website() and kit_kind.news_on()


MESH_CLOSED = ('send', 'agency', 'staff', 'post', 'postoffice', 'mail')


def mesh_visitor() -> bool:
    """26 Dec 2026: reading the pages over the AREDN mesh (by the station's mesh name).  Forms and sign-in are closed
    there (host/meshweb), so the menu doesn't offer them."""
    try:
        from flask import has_request_context, request
        return has_request_context() and request.host.split(':')[0].lower().endswith('.local.mesh')
    except Exception:
        return False


def menu() -> List[Dict]:
    """[{'label', 'href', 'key'}] in the home station's order."""
    web = has_website()
    items = []
    if web and news_on():
        items.append({'key': 'current', 'label': 'Current event', 'href': '/'})
    if kit_kind.welfare_forms():
        items.append({'key': 'send', 'label': 'Send a message now',
                      'href': '/public-access-send-a-message' if web else '/forms/send'})
        # Dec 2026 (R&D): the Post Office, where a sender reads a reply (public_mail.py).  Only where replies can
        # arrive: a USB-stick-only kit and a boot stick have no Pat mailbox, so it would always say "no reply".
        if not (kit_kind.usb_only() or kit_kind.boot_stick()):
            items.append({'key': 'postoffice', 'label': 'Check the Post Office', 'href': '/forms/look/'})
    # the home station's Information Resources page (a list of links, with search).  6 Nov 2026 (the owner, first
    # Pi test): not on the USB-stick-only kit, which offers public messages only ("tabs only for what's installed").
    if web:
        items.append({'key': 'info', 'label': 'Information resources', 'href': '/information-recources-test'})
    if web:
        items.append({'key': 'weather', 'label': 'Weather', 'href': '/weather'})
        items.append({'key': 'plan', 'label': 'Communication plan', 'href': '/current-aux-comm-communications-plan'})
    if kit_kind.agency_forms():
        items.append({'key': 'agency', 'label': 'Served agency forms',
                      'href': '/served-agency-ics-message' if web else '/forms/'})
    items.append({'key': 'staff', 'label': 'Staff sign-in', 'href': '/forms/login'})
    if mesh_visitor():
        items = [i for i in items if i['key'] not in MESH_CLOSED]
    return items


def noaa_ok() -> bool:
    """Is the weather radio there and working right now?  Turned on on the Manager, its program answering (status
    written in the last 30 seconds) and not reporting a problem.  If not, no page offers it (the owner, 6 Nov 2026)."""
    if kit_kind.program_absent('noaa'):
        return False
    try:
        import noaa_view
        st = noaa_view.status()
    except Exception:
        return False
    return bool(st.get('alive') and st.get('enabled') and st.get('state') != 'problem')


def parts() -> Dict:
    """Working parts the pages may offer, beyond the menu."""
    return {'noaa': noaa_ok()}


def frame() -> Dict:
    """What templates/_station_frame.html needs."""
    try:
        import site_logo
        logo, plate, org = site_logo.url(), site_logo.plate(), site_logo.org_name()
    except Exception:
        logo, plate, org = '', 'light', ''
    return {'menu': menu(), 'title': title(), 'logo': logo, 'plate': plate, 'org': org}


@station_look_bp.route('/look/menu.json')
def menu_json():
    """For the plain information pages (station.js).  Public: it holds only menu labels and the website title."""
    f = frame()
    resp = jsonify({'title': f['title'], 'menu': f['menu'], 'parts': parts(), 'logo': f['logo'], 'plate': f['plate'],
                    'org': f['org']})
    resp.headers['Cache-Control'] = 'no-store'
    return resp
