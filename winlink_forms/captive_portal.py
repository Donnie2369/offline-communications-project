"""Welcome pop-up for the shelter Wi-Fi.

When a phone joins a Wi-Fi network it quietly asks its maker "is there
internet here?" by fetching one small, fixed address (Apple, Google and
Microsoft each have their own).  On the shelter Wi-Fi there is no internet on
purpose, so that check fails, and the phone then treats the Wi-Fi as broken:
it nags, browses slowly, or leaves.

This small program answers those checks itself, from the server:

  1. A phone that has just joined gets the welcome page instead of the
     expected answer.  Phones show that page in a pop-up by themselves.
  2. The person taps the one button on it.
  3. From then on the phone gets the answer it expects, so it marks the
     Wi-Fi as working and stops complaining.

The gateway sends the phones' check addresses here with a few local name
records, and nginx passes them on (see CAPTIVE.md).

It runs from the same image as the forms, as its own service, so the forms
can be rebuilt or restarted without every phone getting the pop-up again.
It needs no internet and keeps no personal information: only the phone's
network address and the time it tapped the button.
"""

import ipaddress
import json
import re
import os
import threading
import time
from datetime import datetime, timezone

from flask import Flask, Response, jsonify, redirect, render_template, request


app = Flask(__name__)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

# Networks that get the welcome page.  Every other network is always told
# "you are connected" and never sees a pop-up.  Comma separated.
DEFAULT_NETWORKS = '192.168.212.0/22'

# How long a tap on the button lasts before the welcome page shows again.
DEFAULT_RELEASE_HOURS = 12.0

# Never remember more phones than this; the oldest are dropped first.
MAX_REMEMBERED = 5000

MODES = ('welcome', 'pass')

TEXT_DEFAULTS = {
    # 'welcome' shows the page; 'pass' tells every phone it is connected
    # straight away, so no pop-up appears at all.
    'mode': 'welcome',
    'title': 'Shelter Information',
    'message': 'This Wi-Fi gives you shelter information and lets you send a '
               'message to family. It does not give internet access.',
    'button': 'Go to the shelter page',   # 22 Nov 2026: one button (was Continue, then a second page)
    'connected_title': 'You are connected',
    'connected_message': 'You can now open the shelter page.',
    'site_label': 'Open the shelter page',
    # Where the button on the second page goes, and where a released phone is
    # sent if it asks for anything else from this program.
    # 2026-10-19: plain http, so old phones and tablets that do not trust the certificate's root (iOS 9,
    # Android 7.0 and older, old Kindle Fire) still open it; newer browsers move to https by themselves.
    'site_url': 'http://kj6ttn.com/',
    # The address people are told to type, shown as plain text.
    'site_name': 'kj6ttn.com',
    # Where a phone that asks the captive portal API (/captive/api, see below)
    # is told to sign in.  Must be a secure address the phone trusts: the
    # site's own name, which the shelter name service answers locally.
    'portal_url': 'https://kj6ttn.com/captive/welcome',
    # Calls + Info Wi-Fi (added 2026-10-17, captivecalls-20261017): extra
    # networks that also get the welcome page, with wording for a Wi-Fi that
    # carries calls and messages.  Empty = no such network.  Comma separated.
    'calls_networks': '',
    # How long a tap on the button lasts on those networks.  Longer than the
    # shelter Wi-Fi, so a phone kept on Wi-Fi calling is not asked again
    # every 12 hours.
    'calls_release_hours': '72',
}


def _state_dir():
    return os.environ.get('CAPTIVE_STATE_DIR', '/app/submissions/manager/captive')


def _settings_path():
    return os.path.join(_state_dir(), 'settings.json')


def _released_path():
    return os.path.join(_state_dir(), 'released.json')


def load_settings():
    """Texts and mode.  Read on every request so an edit needs no restart.

    Order: built-in defaults, then CAPTIVE_* environment values, then
    settings.json in the data folder.  A broken or missing file is ignored.
    """
    settings = dict(TEXT_DEFAULTS)
    for key in TEXT_DEFAULTS:
        value = os.environ.get('CAPTIVE_' + key.upper())
        if value:
            settings[key] = value
    try:
        with open(_settings_path(), 'r', encoding='utf-8') as handle:
            saved = json.load(handle)
        if isinstance(saved, dict):
            for key in TEXT_DEFAULTS:
                value = saved.get(key)
                if isinstance(value, str) and value.strip():
                    settings[key] = value.strip()
    except (OSError, ValueError):
        pass
    if settings['mode'] not in MODES:
        settings['mode'] = TEXT_DEFAULTS['mode']
    if not settings['site_url'].lower().startswith(('http://', 'https://')):
        settings['site_url'] = TEXT_DEFAULTS['site_url']
    if settings['site_url'].rstrip('/').lower() == 'https://kj6ttn.com':   # the old default (before 2026-10-19)
        settings['site_url'] = TEXT_DEFAULTS['site_url']
    # The API standard requires a secure sign-in address.
    if not settings['portal_url'].lower().startswith('https://'):
        settings['portal_url'] = TEXT_DEFAULTS['portal_url']
    return settings


def _parse_networks(raw):
    networks = []
    for part in (raw or '').split(','):
        part = part.strip()
        if not part:
            continue
        try:
            networks.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            # A mistyped range must not stop the program; it is simply skipped.
            continue
    return networks


def calls_networks(settings=None):
    """The Calls + Info networks (also get the welcome page)."""
    settings = load_settings() if settings is None else settings
    return _parse_networks(settings.get('calls_networks', ''))


def portal_networks(settings=None):
    """The networks that get the welcome page: the shelter Wi-Fi
    (CAPTIVE_NETWORKS) plus any Calls + Info networks."""
    networks = _parse_networks(os.environ.get('CAPTIVE_NETWORKS', DEFAULT_NETWORKS))
    return networks + calls_networks(settings)


def is_calls_address(address, settings=None):
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(parsed in network for network in calls_networks(settings))


def _hours(raw, default):
    try:
        hours = float(raw)
    except (TypeError, ValueError):
        return default
    return hours if hours > 0 else default


def release_seconds(address=None, settings=None):
    """How long a tap on the button lasts: the Calls + Info networks have
    their own (longer) time; everything else uses CAPTIVE_RELEASE_HOURS."""
    hours = _hours(os.environ.get('CAPTIVE_RELEASE_HOURS', DEFAULT_RELEASE_HOURS), DEFAULT_RELEASE_HOURS)
    if address is not None and is_calls_address(address, settings):
        settings = load_settings() if settings is None else settings
        hours = _hours(settings.get('calls_release_hours'), hours)
    return hours * 3600.0


# ---------------------------------------------------------------------------
# Which phones have tapped the button
# ---------------------------------------------------------------------------

_lock = threading.Lock()
_released = {}        # address -> time the button was tapped (seconds)
_loaded = False


def _load_released_locked():
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        with open(_released_path(), 'r', encoding='utf-8') as handle:
            saved = json.load(handle)
    except (OSError, ValueError):
        return
    if isinstance(saved, dict):
        for address, when in saved.items():
            if isinstance(address, str) and isinstance(when, (int, float)):
                _released[address] = float(when)


def _save_released_locked():
    """Best effort.  If the folder cannot be written the list is kept in
    memory only, which costs nothing worse than the welcome page showing again
    after a restart."""
    try:
        os.makedirs(_state_dir(), exist_ok=True)
        temporary = _released_path() + '.tmp'
        with open(temporary, 'w', encoding='utf-8') as handle:
            json.dump(_released, handle)
        os.replace(temporary, _released_path())
    except OSError:
        pass


def _forget_expired_locked(now):
    settings = load_settings()
    for address in [a for a, when in _released.items()
                    if now - when > release_seconds(a, settings) or when > now + 300]:
        del _released[address]
    if len(_released) > MAX_REMEMBERED:
        oldest_first = sorted(_released.items(), key=lambda item: item[1])
        for address, _ in oldest_first[:len(_released) - MAX_REMEMBERED]:
            del _released[address]


def is_released(address, now=None):
    now = time.time() if now is None else now
    with _lock:
        _load_released_locked()
        when = _released.get(address)
        if when is None:
            return False
        if now - when > release_seconds(address) or when > now + 300:
            del _released[address]
            return False
        return True


def release(address, now=None):
    now = time.time() if now is None else now
    with _lock:
        _load_released_locked()
        _released[address] = now
        _forget_expired_locked(now)
        _save_released_locked()


def reset_for_tests():
    global _loaded
    with _lock:
        _released.clear()
        _loaded = False


# ---------------------------------------------------------------------------
# Who is asking, and what for
# ---------------------------------------------------------------------------

def client_address():
    """The phone's address.  nginx passes it in X-Real-IP; this program is not
    reachable except through nginx, so the header can be relied on."""
    raw = (request.headers.get('X-Real-IP') or request.remote_addr or '').strip()
    try:
        return str(ipaddress.ip_address(raw))
    except ValueError:
        return ''


def needs_welcome(address, settings):
    """True if this phone should be shown the welcome page."""
    if settings['mode'] != 'welcome':
        return False
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        # No usable address: let it through rather than trap it on a page it
        # can never get past.
        return False
    if not any(parsed in network for network in portal_networks(settings)):
        return False
    return not is_released(address)


APPLE_SUCCESS = '<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>'


def expected_answer(path):
    """The answer a phone's "is there internet?" check is looking for, or
    None if the address asked for is not one of those checks."""
    name = path.strip('/').lower()

    # Apple (iPhone, iPad, Mac)
    if name in ('hotspot-detect.html', 'library/test/success.html'):
        return Response(APPLE_SUCCESS, status=200, mimetype='text/html')

    # Android and Chrome
    if name in ('generate_204', 'gen_204'):
        return Response('', status=204)

    # Windows
    if name == 'connecttest.txt':
        return Response('Microsoft Connect Test', status=200, mimetype='text/plain')
    if name == 'ncsi.txt':
        return Response('Microsoft NCSI', status=200, mimetype='text/plain')

    # Firefox
    if name == 'success.txt':
        return Response('success\n', status=200, mimetype='text/plain')
    if name == 'canonical.html':
        return Response(
            '<meta http-equiv="refresh" content="0;url=https://support.mozilla.org/kb/captive-portal"/>',
            status=200, mimetype='text/html')

    return None


def station_label():
    """The station's call sign for the Wi-Fi label on the pop-up (2026-10-22): the call set on the Manager's
    Station on duty card, else the configured default, else nothing (was always "KJ6TTN")."""
    call = ''
    try:
        with open(os.path.join(os.path.dirname(_state_dir()), 'settings.json'), encoding='utf-8') as f:
            call = str(json.load(f).get('station_call') or '')
    except (OSError, ValueError, AttributeError):
        pass
    call = call or os.environ.get('RRI_STATION_CALL', '')
    return re.sub(r'[^A-Z0-9/]', '', call.upper())[:13]


# 22 Nov 2026: the project's name, the first line of the pop-up on every station (one place, so a rename is one line).
from project_info import PROJECT_NAME  # noqa: E402  (the one place it is written)
STATION_NAME_MAX = 40


def station_name(settings):
    """22 Nov 2026: the station's own name for the pop-up's big heading: the website title the Manager's General
    tab saves, else the one setup asked for (SITE_TITLE), else nothing (the heading is then just the pop-up's
    title).  A heading set by hand (CAPTIVE_TITLE or the pop-up's own settings file) means: leave it as it is."""
    if settings.get('title') != TEXT_DEFAULTS['title']:
        return ''
    name = ''
    try:
        with open(os.path.join(os.path.dirname(_state_dir()), 'settings.json'), encoding='utf-8') as f:
            name = str(json.load(f).get('site_title') or '')
    except (OSError, ValueError, AttributeError):
        pass
    name = name.strip() or os.environ.get('SITE_TITLE', '').strip()
    name = re.sub(r'[\x00-\x1f<>{}\\]', '', name)[:STATION_NAME_MAX].strip()
    if name.lower() in ('shelter information', TEXT_DEFAULTS['title'].lower()):
        return ''
    return name


def wifi_label(calls: bool) -> str:
    """22 Nov 2026: the Wi-Fi name the phone joined, for the line under the station's name.  Phones don't say which
    Wi-Fi they are on, so it is worked out: the Pi's own Wi-Fi (setup's name); else the matching kind on the
    Manager's Wi-Fi signs list (public information or Calls + Info).  Nothing known: empty."""
    if not calls:
        own = re.sub(r'[\x00-\x1f]', '', os.environ.get('CAPTIVE_WIFI_NAME', '')).strip()[:32]
        if own:
            return own
    try:
        path = os.path.join(os.path.dirname(_state_dir()), 'wifi-signs.json')
        if os.path.islink(path):
            return ''
        with open(path, encoding='utf-8') as f:
            saved = json.load(f)
        want = 'calls' if calls else 'info'
        for n in saved.get('networks') or []:
            if n.get('kind') == want:
                return re.sub(r'[\x00-\x1f]', '', str(n.get('name') or '')).strip()[:32]
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return ''


def _library_has_books() -> bool:
    """22 Nov 2026: the library line only when at least one book is installed (the library helper's own list,
    manager/library/installed.json); a station whose library is empty or never checked doesn't promise one."""
    try:
        path = os.path.join(os.path.dirname(_state_dir()), 'library', 'installed.json')
        if os.path.islink(path):
            return False
        with open(path, encoding='utf-8') as f:
            saved = json.load(f)
        return bool(saved.get('items')) or (saved.get('total_bytes') or 0) > 0
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def what_works():
    """22 Nov 2026: the "here is what works" list, only what this station really has: a USB-stick-only kit has
    no news pages and no library; a station for served agencies only has no public message form."""
    items = []
    try:
        # the Manager's settings (its Features card) sit beside this program's own folder
        app.config['MANAGER_DATA_FOLDER'] = os.path.dirname(_state_dir())
        import kit_kind
        usb_only, welfare, news = kit_kind.usb_only(), kit_kind.welfare_forms(), kit_kind.news_on()
    except Exception:
        usb_only, welfare, news = False, True, True
    if welfare:
        items.append(('message', 'Send a short message to family, by ham radio'))
    if not usb_only:
        if news:      # 22 Nov 2026: a full station can switch its news off (Features card)
            items.append(('news', 'Get current news and updates'))
        if _library_has_books():
            items.append(('library', 'Use the offline library, maps and guides'))
    if not items:
        items.append(('news', 'Shelter information from the volunteer radio operators'))
    return items[:3]   # at most 3 short lines: the full list is on the home page's menu


def _page(name, settings, address):
    """Render one of the two pages, telling it which Wi-Fi the phone is on."""
    calls = is_calls_address(address, settings)
    try:  # 24 Nov 2026: the station's logo above its name
        import site_logo
        logo, plate = site_logo.url(), site_logo.plate()
    except Exception:
        logo, plate = '', 'light'
    return render_template('captive/' + name, s=settings, logo=logo, plate=plate,
                           calls=calls, station=station_label(), joined=wifi_label(calls),
                           wifi_name=os.environ.get('CAPTIVE_WIFI_NAME', '').strip()[:32],
                           project=PROJECT_NAME, station_name=station_name(settings), works=what_works())


def _no_store(response):
    # A phone must never show a remembered copy of these pages or answers.
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

@app.route('/captive/release', methods=['GET', 'POST'])
def release_page():
    """The button on the welcome page comes here."""
    settings = load_settings()
    address = client_address()
    if address:
        release(address)
    # 22 Nov 2026 (one button): the button releases the phone and opens the station's own home page, whose menu
    # offers everything.  The "you are connected" page stays for a GET (a phone that comes back to the pop-up).
    if request.method == 'POST':
        return _no_store(redirect(settings['site_url'], code=303))
    return _no_store(Response(_page('connected.html', settings, address), status=200))


@app.route('/captive/status')
def status_page():
    """For the operator: what this program makes of the device asking."""
    settings = load_settings()
    address = client_address()
    on_portal_network = False
    try:
        parsed = ipaddress.ip_address(address)
        on_portal_network = any(parsed in network for network in portal_networks(settings))
    except ValueError:
        pass
    with _lock:
        _load_released_locked()
        _forget_expired_locked(time.time())
        remembered = len(_released)
    return _no_store(jsonify({
        'your_address': address,
        'mode': settings['mode'],
        'welcome_networks': [str(network) for network in portal_networks(settings)],
        'calls_networks': [str(network) for network in calls_networks(settings)],
        'on_calls_network': is_calls_address(address, settings),
        'on_welcome_network': on_portal_network,
        'released': bool(address) and is_released(address),
        'would_see_welcome_page': needs_welcome(address, settings),
        'release_lasts_hours': release_seconds(address or None, settings) / 3600.0,
        'phones_remembered': remembered,
        'time_utc': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),
    }))


@app.route('/captive/api')
def captive_api():
    """The captive portal API (RFC 8908), for phones told about it by DHCP
    option 114 (RFC 8910): Android 11 and later, iOS 14 and later.

    Instead of guessing from its maker's internet checks -- which an offline
    shelter Wi-Fi cannot answer for every phone; Samsung phones in particular
    only try a secure check and give up with "no internet" -- the phone asks
    here whether it must sign in, and where.  Not yet tapped Continue: captive,
    sign in at the welcome page.  Tapped: not captive.
    """
    settings = load_settings()
    address = client_address()
    body = {
        'captive': needs_welcome(address, settings),
        'user-portal-url': settings['portal_url'],
        # The captive API wants a secure address; only newer phones (iOS 14+, Android 11+) use it.
        'venue-info-url': re.sub(r'^http://', 'https://', settings['site_url']),
    }
    response = Response(json.dumps(body), status=200, mimetype='application/captive+json')
    return _no_store(response)


@app.route('/captive/welcome', methods=['GET'])
def welcome_page():
    """The sign-in page the API points at: the welcome page, or, for a phone
    that has already tapped the button, the "you are connected" page."""
    settings = load_settings()
    address = client_address()
    if needs_welcome(address, settings):
        return _no_store(Response(_page('welcome.html', settings, address), status=200))
    return _no_store(Response(_page('connected.html', settings, address), status=200))


@app.route('/', defaults={'path': ''}, methods=['GET', 'POST'])
@app.route('/<path:path>', methods=['GET', 'POST'])
def everything_else(path):
    settings = load_settings()
    address = client_address()

    if needs_welcome(address, settings):
        # Whatever was asked for, a phone that has not tapped the button gets
        # the welcome page.  For a phone's own check this is what makes the
        # pop-up appear.
        return _no_store(Response(_page('welcome.html', settings, address), status=200))

    answer = expected_answer(path)
    if answer is not None:
        return _no_store(answer)

    # Not a check, and nothing to welcome: send them to the real site.
    return _no_store(redirect(settings['site_url'], code=302))


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5080)
