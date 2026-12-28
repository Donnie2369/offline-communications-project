from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, send_file, Response, jsonify, session, abort
import os
import json
import secrets
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import re
from html import escape as html_escape
from werkzeug.exceptions import MethodNotAllowed, NotFound
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.routing import RequestRedirect
import zipfile
import io
from functools import wraps
import tempfile
import threading
import urllib.request
import urllib.error
import urllib.parse
import uuid
from typing import Optional, Union, Tuple, List, Dict
from direct_rri_welfare import direct_rri_welfare_bp, get_direct_rri_welfare_forms, pat_sender
import manager_settings
import rri_batch
from rri_batch import rri_batch_bp
import public_intake
from public_intake import public_intake_bp
import ics309
import html
import stick_files  # 8 Nov 2026: the real Winlink ICS 309 form's boxes, 30 rows a page
import library_manager
from library_manager import library_bp
import message_log
import history_view  # noqa: E402
import pat_pickup
import outbox_view
import updates_feed
import purge
import form_view
import device_info
import forms_versions
import site_title  # 2026-10-22: the website title on the General tab
import pat_tactical  # 2026-10-22: the tactical call written to Pat
import kit_kind  # 30 Oct 2026 : USB-stick-only Pi kit (KIT_KIND=usb)

app = Flask(__name__)

IS_PRODUCTION = os.getenv('FLASK_ENV', 'production').strip().lower() == 'production'

_secret_key = os.getenv('SECRET_KEY', '').strip()
if not _secret_key:
    if IS_PRODUCTION:
        raise RuntimeError(
            "SECRET_KEY is not set. Generate one with:\n"
            "    python3 -c 'import secrets; print(secrets.token_hex(32))'\n"
            "and set it in the environment (or .env) before starting the app."
        )
    # Development only. Gunicorn runs several worker processes, and each would
    # generate a different ephemeral key, so sessions would break at random --
    # hence the hard failure in production above.
    _secret_key = secrets.token_hex(32)
    app.logger.warning('SECRET_KEY is not set; using an ephemeral key. Sessions will not survive a restart.')
app.secret_key = _secret_key


def _load_account(role: str) -> Optional[Dict[str, str]]:
    """Build the account for `role` from the environment, or None if unconfigured.

    A password may be supplied either pre-hashed (<ROLE>_PASSWORD_HASH, preferred)
    or in plaintext (<ROLE>_PASSWORD), which is hashed here and never stored as-is.
    """
    password_hash = os.getenv(f'{role.upper()}_PASSWORD_HASH', '').strip()
    if not password_hash:
        plaintext = os.getenv(f'{role.upper()}_PASSWORD', '').strip()
        if not plaintext:
            return None
        password_hash = generate_password_hash(plaintext)
    return {
        'username': os.getenv(f'{role.upper()}_USERNAME', role).strip() or role,
        'role': role,
        'password_hash': password_hash,
    }


# Accounts are keyed by username. A role with no password configured simply does
# not exist, so there are no default credentials to forget to change.
USERS: Dict[str, Dict[str, str]] = {}
for _role in ('admin', 'operator'):
    _account = _load_account(_role)
    if _account:
        USERS[_account['username']] = _account

if not USERS:
    app.logger.warning(
        'No accounts configured: set ADMIN_PASSWORD and/or OPERATOR_PASSWORD (or the '
        '*_PASSWORD_HASH equivalents). Login is disabled until one is set.'
    )

# Dummy hash used to keep the failed-login path the same cost as the successful
# one, so response timing does not reveal whether a username exists.
_DUMMY_PASSWORD_HASH = generate_password_hash(secrets.token_hex(16))

# Configuration
STANDARD_FORMS_PATH = os.getenv('STANDARD_FORMS_PATH', '/app/Standard_Forms')
SUBMISSIONS_FOLDER = 'submissions'
SUBMISSION_RECORDS_FOLDER = os.getenv('SUBMISSION_RECORDS_FOLDER', os.path.join(SUBMISSIONS_FOLDER, 'records'))
ALLOWED_EXTENSIONS = {'json'}
SAVE_SUBMISSION_LOG = os.getenv('SAVE_SUBMISSION_LOG', '1').strip().lower() not in {'0', 'false', 'no', 'off'}
PAT_BASE_URL = os.getenv('PAT_BASE_URL', 'http://pat:8080').rstrip('/')
PAT_DEFAULT_TO = os.getenv('PAT_DEFAULT_TO', 'FORMSSERVER').strip() or 'FORMSSERVER'
PAT_SEND_ON_SAVE = os.getenv('PAT_SEND_ON_SAVE', '0').strip().lower() in {'1', 'true', 'yes', 'on'}
PAT_DEFAULT_SENDER = os.getenv('PAT_DEFAULT_SENDER', '').strip()
PAT_ORIGIN_PLACE = os.getenv('PAT_ORIGIN_PLACE', '').strip().upper()

app.config['STANDARD_FORMS_PATH'] = STANDARD_FORMS_PATH
app.config['SUBMISSIONS_FOLDER'] = SUBMISSIONS_FOLDER
app.config['SUBMISSION_RECORDS_FOLDER'] = SUBMISSION_RECORDS_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size


# Manuals can be big: only "Add a document" (staff only) takes up to 200 MB;
# everything else keeps the 16 MB limit above (2026-10-15).
from flask import Request as _Request  # noqa: E402


class _AppRequest(_Request):
    @property
    def form(self):
        """24 Nov 2026 (security read M5): the page's safety code is taken out of the posted fields, so a handler
        that copies every field (a Winlink form, the public message form) never puts it into a message.  Only the
        check itself (csrf_guard) sees it.  Done here, when a handler reads the form, so nothing is read early."""
        raw = self.environ.get('kj6ttn.form_raw')
        if raw is None:
            self._load_form_data()                  # werkzeug's own parsing; it leaves the fields in __dict__
            raw = self.__dict__.get('form')
            if raw is None:
                from werkzeug.datastructures import ImmutableMultiDict
                raw = ImmutableMultiDict()
            self.environ['kj6ttn.form_raw'] = raw
        if self.environ.get('kj6ttn.csrf_reading') or 'csrf_token' not in raw:
            return raw
        cached = self.environ.get('kj6ttn.form_without_token')
        if cached is None:
            from werkzeug.datastructures import ImmutableMultiDict
            cached = ImmutableMultiDict([(k, v) for k, v in raw.items(multi=True) if k != 'csrf_token'])
            self.environ['kj6ttn.form_without_token'] = cached
        return cached

    @property
    def max_content_length(self):
        if self.path.rstrip('/').endswith(('/manager/documents/add', '/manager/backup/device')):
            # Network device backups (2026-10-16) can be big too.
            return 200 * 1000 * 1000 + 1024 * 1024
        if self.path.rstrip('/').endswith('/manager/help/send'):
            # Get help (24 Nov 2026): up to 3 pictures of up to 15 MB each, shrunk here before anything is kept.
            return 3 * 15 * 1000 * 1000 + 1024 * 1024
        if '/manager/updates/' in self.path:
            # Shelter Feed (2026-10-24): up to 4 photos or PDFs of 15 MB each in one post.
            return 4 * 15 * 1024 * 1024 + 1024 * 1024
        return app.config.get('MAX_CONTENT_LENGTH')


app.request_class = _AppRequest
# The login cookie is not sent with a form posted from another website, so a
# page elsewhere cannot act as a logged-in operator (Updates tab review, 2026-10-12).
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
# 2026-10-19 (security check): the login cookie only travels over https, never plain http (the public
# Wi-Fi keeps plain http for old phones; a cookie sent there could be read off the open Wi-Fi).
# SESSION_COOKIE_SECURE=0 only for the tests, which talk plain http.
app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', '1') != '0'
app.config['SESSION_COOKIE_HTTPONLY'] = True
# 24 Nov 2026 (security read M5): a secret token on every Manager button, and requests from other websites
# refused (csrf_guard.py; Flask-WTF's CSRFProtect).
import csrf_guard  # noqa: E402
csrf_guard.init(app)
app.config['SAVE_SUBMISSION_LOG'] = SAVE_SUBMISSION_LOG
app.config['PAT_BASE_URL'] = PAT_BASE_URL
app.config['PAT_DEFAULT_TO'] = PAT_DEFAULT_TO
app.config['PAT_SEND_ON_SAVE'] = PAT_SEND_ON_SAVE
app.config['PAT_DEFAULT_SENDER'] = PAT_DEFAULT_SENDER
app.config['PAT_ORIGIN_PLACE'] = PAT_ORIGIN_PLACE
app.register_blueprint(direct_rri_welfare_bp)

# Batched welfare traffic: public intake queued server-side, packed into BPQ
# batch files by destination, collected by the radio station when it is on the
# network. See RRI_BATCH.md.
rri_batch.configure(app)
app.register_blueprint(rri_batch_bp)

# The public "Send a Message" form. One form and one address, whichever way a
# message then leaves: the manager page chooses between single messages through
# Pat and the batch queue. The two older addresses forward here.
app.register_blueprint(public_intake_bp)
app.config['PUBLIC_FRONT_DOOR'] = 'public_intake.send'

# The call sign and location on public messages can be set on the manager page
# by whoever is on duty. Blank there means the configured defaults above.
def _station_overrides():
    """Call sign and place from the Manager; the tactical call from Pat itself.

    The tactical call is what Pat collects mail for (its auxiliary address), so
    it is read from Pat's settings rather than typed on the Manager page, where
    it could disagree with Pat (2026-10-14).
    """
    overrides = manager_settings.station_overrides()
    tactical = outbox_view.pat_tactical_addresses()
    overrides['tactical'] = tactical[0] if tactical else ''
    return overrides


app.config['RRI_STATION_OVERRIDES'] = _station_overrides
# So are the precedence of public messages and the batch size, by an admin.
app.config['RRI_BATCH_OVERRIDES'] = manager_settings.batch_overrides

# The Updates feed: posts for the website's Current Events page, written from
# the Manager. The Current Events folder of the Grav site is mounted here.
app.config['UPDATES_PAGES_DIR'] = (os.getenv('UPDATES_PAGES_DIR', '').strip().strip('"\'')
                                   or '/app/grav_updates')
app.config['UPDATES_TIMEZONE'] = (os.getenv('UPDATES_TIMEZONE', '').strip().strip('"\'')
                                  or 'America/Los_Angeles')
app.register_blueprint(updates_feed.updates_bp)

# View a message in the real Winlink form it was made with; preview and print forms.
app.register_blueprint(form_view.form_view_bp)

# The offline library pages. They only show what the separate download helper
# (library_helper.py) reports and leave it instructions; see library_manager.py.
app.register_blueprint(library_bp)

# The Recovery Kit card: reads what the separate recovery helper reports (2026-10-15).
import recovery_view  # noqa: E402
app.register_blueprint(recovery_view.recovery_bp)

# The System health and Wi-Fi card: reads what netwatch reports (2026-10-15).
import netwatch_view  # noqa: E402
app.register_blueprint(netwatch_view.netwatch_bp)

# The "Add a document" card (2026-10-15).
import documents_view  # noqa: E402
app.register_blueprint(documents_view.documents_bp)

# The Backups card: asks the backup helper for a system backup (2026-10-15).
import backup_view  # noqa: E402
import backup_drives  # noqa: E402,F401  (backup drives, 2026-10-17: adds routes to backup_view's blueprint)
app.register_blueprint(backup_view.backup_bp)
# Share with a new server (2026-10-20): a code from the Manager lets a new server copy the library,
# File Browser files and Recovery Kit over the network (share_view.py; nginx serves /share/).
import share_view  # noqa: E402
app.register_blueprint(share_view.share_bp)
# 24 Nov 2026: Copy from another station: choose what to copy, by section or one at a time, to fit this drive.
import copy_view  # noqa: E402
app.register_blueprint(copy_view.copy_bp)

# One "Pause all downloads" switch for the library, ZIM copies and the
# Recovery Kit (2026-10-16); see downloads_view.py.
import downloads_view  # noqa: E402
app.register_blueprint(downloads_view.downloads_bp)

# Video and live in the Shelter Feed (2026-10-17); see media_view.py.
import media_view  # noqa: E402
app.register_blueprint(media_view.media_bp)

# Edit a waiting public message in the real radiogram form (2026-10-17); see edit_view.py.
import edit_view  # noqa: E402
app.register_blueprint(edit_view.edit_view_bp)

# NOAA Weather Radio card on General (2026-10-17); see noaa_view.py.
import noaa_view  # noqa: E402
app.register_blueprint(noaa_view.noaa_bp)

# Never lose a message (2026-10-17): room kept for messages and the red banner (disk_guard.py),
# every message number accounted for (message_numbers.py), served-agency Edit and the edit list
# (agency_edit.py).
import disk_guard  # noqa: E402
app.register_blueprint(disk_guard.disk_guard_bp)
import message_numbers  # noqa: E402
app.register_blueprint(message_numbers.message_numbers_bp)
import agency_edit  # noqa: E402
app.register_blueprint(agency_edit.agency_edit_bp)

# USB hand-off for a site with no radio operator (2026-10-17); see handoff_view.py.
import handoff_view  # noqa: E402
app.register_blueprint(handoff_view.handoff_bp)
# A copy of every message on an approved USB stick, on by default (2026-10-25); see usb_copy.py.
import usb_copy  # noqa: E402
app.register_blueprint(usb_copy.usb_copy_bp)
# Cards that refresh themselves (2026-10-28): one card at a time, /manager/card/<name>.
import card_refresh  # noqa: E402
app.register_blueprint(card_refresh.card_refresh_bp)

# Kit clock card and banner line (2026-10-18); the server is the kit's clock, see time_view.py.
import time_view  # noqa: E402
app.register_blueprint(time_view.time_bp)
# Restart / Shut down card on the System tab (30 Oct 2026; built 31 Oct).
import power_view  # noqa: E402
app.register_blueprint(power_view.power_bp)
import wifi_switch_view  # noqa: E402
app.register_blueprint(wifi_switch_view.wifi_switch_bp)
import site_logo  # noqa: E402  (24 Nov 2026: the logo beside the website title)
app.register_blueprint(site_logo.site_logo_bp)
import whats_new  # noqa: E402  (24 Nov 2026: New pills after an update)
app.register_blueprint(whats_new.whats_new_bp)
# Network admin pages: one list per server (31 Oct 2026).
import network_admin  # noqa: E402
app.register_blueprint(network_admin.netadmin_bp)

# Served-agency sign-in, no password (2026-10-18); see agency_login.py.
import agency_login  # noqa: E402
app.register_blueprint(agency_login.agency_bp)

# Served-agency forms out by Winlink, Delete on every waiting message, UTC/local times (2026-10-18);
# see agency_queue.py.
import agency_queue  # noqa: E402
app.register_blueprint(agency_queue.agency_queue_bp)
# 2 Dec 2026 (R&D): mail for served agencies, read from Pat's inbox (agency_mail.py)
import agency_mail  # noqa: E402
app.register_blueprint(agency_mail.agency_mail_bp)
# Dec 2026 (R&D): the public Post Office, replies for the public read from Pat's inbox (public_mail.py)
import public_mail  # noqa: E402
app.register_blueprint(public_mail.public_mail_bp)

# Manager users: the Users tab, accounts added there, password changes (2026-10-18); see manager_users.py.
import manager_users  # noqa: E402
app.register_blueprint(manager_users.users_bp)
# Make a boot stick, on the System tab (17 Nov 2026); see bootstick_view.py.
import bootstick_view  # noqa: E402
app.register_blueprint(bootstick_view.bootstick_bp)
# Station Record, on the System tab (17 Nov 2026); see station_record.py.
import station_record  # noqa: E402
app.register_blueprint(station_record.record_bp)
manager_users.BUILTIN = USERS

# The user guide inside the Manager (2026-10-28): the "?" beside each card; see guide_view.py.
import guide_view  # noqa: E402
app.register_blueprint(guide_view.guide_bp)

# Pat behind the Manager login (2026-10-18); see pat_access.py and nginx /pat/.
import pat_access  # noqa: E402
app.register_blueprint(pat_access.pat_access_bp)

# Website certificate card and Renew now (2026-10-18); see cert_view.py and cert_helper.py.
import cert_view  # noqa: E402
app.register_blueprint(cert_view.cert_bp)
# Tamper check card (2026-10-26); the check itself runs as root on the server (host/tamper/).
import tamper_view  # noqa: E402
app.register_blueprint(tamper_view.tamper_bp)
# The hub (5 Nov 2026): join with a code, daily check-in, TEST or stable station; see hub_client.py.
import hub_client  # noqa: E402
app.register_blueprint(hub_client.hub_bp)
# Get help (8 Nov 2026): a help request to the project team, with the station's report; see help_request.py.
import help_request  # noqa: E402
app.register_blueprint(help_request.help_bp)
# Notices from the project hub (8 Nov 2026): signed news and security notices, shown only when the signature checks out.
import notices  # noqa: E402
app.register_blueprint(notices.notices_bp)
# A copied card asks for its own join code (8 Nov 2026): see copy_station.py.
import copy_station  # noqa: E402
app.register_blueprint(copy_station.copy_bp)
# Updates (7 Nov 2026): the update pill on every page and the Updates card; see update_view.py.
import update_view  # noqa: E402
app.register_blueprint(update_view.swupdate_bp)
# Network ports (24 Dec 2026): a kit's two ports and Apply the kit network again; see netports_view.py.
import netports_view  # noqa: E402
app.register_blueprint(netports_view.netports_bp)
# Sign-in time limits (7 Nov 2026): shared computers sign out when idle; station computers re-check each shift.
import signin_limits  # noqa: E402
app.register_blueprint(signin_limits.signin_bp)


@app.before_request
def _signin_time_limits():
    return signin_limits.check()

# One look for every public page (6 Nov 2026): the shared menu and header; see station_look.py.
import station_look  # noqa: E402
app.register_blueprint(station_look.station_look_bp)
# The station's own website pages (6 Nov 2026): Current Event, Communication plan... in the one look; see site_pages.py.
import site_pages  # noqa: E402
app.register_blueprint(site_pages.site_pages_bp)
# Website pages card (6 Nov 2026): the words on the website's other pages, now that Grav's editor is gone.
import website_pages  # noqa: E402
app.register_blueprint(website_pages.website_pages_bp)
# Batch locked unless unlocked for testing with a code for this station (6 Nov 2026); see batch_unlock.py.
import batch_unlock  # noqa: E402
app.register_blueprint(batch_unlock.batch_unlock_bp)


@app.context_processor
def _batch_status():
    try:
        return {'batch_status': batch_unlock.status()}
    except Exception:
        return {'batch_status': {'unlocked': batch_unlock.by_settings(), 'by_settings': batch_unlock.by_settings(), 'by_code': False}}


@app.context_processor
def _station_look_frame():
    return {'station_frame': station_look.frame}


# Event recorder card (2026-10-27): start/stop/notes/reports for kj6ttn-fairlog (runs as root on the server).
import eventlog_view  # noqa: E402
app.register_blueprint(eventlog_view.eventlog_bp)

# The event name in the Current Events heading (2026-10-18); see current_event.py.
import current_event  # noqa: E402
app.register_blueprint(current_event.event_bp)
# The website's Communications Plan (ICS-205) page, edited on the Shelter Feed tab (30 Oct 2026).
import comms_plan  # noqa: E402
app.register_blueprint(comms_plan.comms_plan_bp)
import features_view  # noqa: E402  (13 Nov 2026: the Features card)
import wifi_signs  # noqa: E402  (22 Nov 2026: Wi-Fi signs with QR codes, System tab)
app.register_blueprint(wifi_signs.wifi_signs_bp)
app.register_blueprint(features_view.features_bp)

# System problems on the System tab, no banners (2026-10-19); see system_status.py.
import system_status  # noqa: E402
app.register_blueprint(system_status.system_bp)

# The message log and the Winlink handoff.
#
# PAT_DATA_DIR is Pat's own data folder, mounted read-only, which is where Pat
# records who connected and what it handed them. With it, pickups are written
# into the message log by call sign. Without it everything else still works.
app.config['PAT_DATA_DIR'] = (os.getenv('PAT_DATA_DIR', '').strip().strip('"\'')
                              or ('/app/pat_data' if os.path.isdir('/app/pat_data') else ''))
app.config['RRI_ON_BATCH_BUILT'] = pat_pickup.on_batch_built
app.config['RRI_ON_BATCH_DOWNLOAD'] = pat_pickup.on_batch_download
app.config['RRI_ON_BATCH_REDOWNLOAD'] = pat_pickup.on_batch_redownload
app.config['RRI_HANDOFF_ACTIVE'] = pat_pickup.handoff_active
# Once a minute, with the background pass: put new batch files in Pat's outbox
# and read what has been collected.
def _after_tick():
    # Pat with an empty call sign rejects every message (street fair, 2026-10-24): fill it in.
    try:
        # 30 Oct 2026 : USB-stick-only Pi kit: no Pat to fill in.
        if not kit_kind.usb_only() and not pat_tactical.pat_mycall():
            pat_tactical.fill_mycall_if_empty(manager_settings.load().get('station_call')
                                              or app.config.get('RRI_STATION_CALL'), 'background pass',
                                              os.path.join(manager_settings.data_folder(), 'pat'))
    except Exception:
        app.logger.exception("could not check Pat's call sign; tried again next minute")
    pat_pickup.run_pass()
    try:
        agency_queue.run_pass()      # served-agency forms: into Pat's outbox, collected, withdrawn
    except Exception:
        app.logger.exception('served-agency pass failed; tried again next minute')
    try:
        handoff_view.process()       # USB hand-off: spool what waits, account for what was written
    except Exception:
        app.logger.exception('USB hand-off pass failed; tried again next minute')
    try:
        usb_copy.run_pass()          # USB copy of every message: what the copy stick should hold, and where
    except Exception:
        app.logger.exception('USB copy pass failed; tried again next minute')
    purge.tick()
    try:
        hub_client.maybe_checkin(app)     # 5 Nov 2026: once a day, in its own thread
    except Exception:
        app.logger.exception('hub check-in could not start; tried again next minute')
    try:
        import bootstick_view        # 17 Nov 2026: keep this server's own boot stick image ready offline
        bootstick_view.ensure_image_wanted()
    except Exception:
        app.logger.exception('could not ask for the boot stick image; tried again next minute')
    try:
        updates_feed.expire_due()    # Shelter Feed posts past their "Show until" time come down (copies kept)
    except Exception:
        app.logger.exception('could not take down expired Shelter Feed posts; tried again next minute')
    try:
        check_forms_update()
    except Exception:
        app.logger.exception('could not check for a forms update')
    try:
        _unifi_daily()               # 24 Nov 2026: read the Wi-Fi names from UniFi again, once a day, in its own thread
    except Exception:
        app.logger.exception('could not start the daily UniFi Wi-Fi names check')


_unifi_thread = {'t': None}


def _unifi_daily():
    import wifi_signs
    import unifi_read
    if not wifi_signs.unifi_shown():
        return
    t = _unifi_thread['t']
    if t is not None and t.is_alive():
        return
    t = threading.Thread(target=unifi_read.daily, args=(app,), name='unifi-daily', daemon=True)
    _unifi_thread['t'] = t
    t.start()


app.config['RRI_AFTER_TICK'] = _after_tick
# 9 Nov 2026: a batch file just built goes to the USB stick at once (sending by stick), not at the next pass, so the
# stick never shows "OK to pull" while a new batch file is still on its way to it.
app.config['RRI_AFTER_BUILD'] = handoff_view.process

# Support deployment behind nginx with subdirectory.
# BASE_PATH (or APPLICATION_ROOT) controls the URL prefix, e.g. "/forms" or "/forms-public".
BASE_PATH = os.getenv('BASE_PATH', os.getenv('APPLICATION_ROOT', '/')).rstrip('/')
app.config['APPLICATION_ROOT'] = BASE_PATH or '/'

# Apply ProxyFix to handle nginx headers.
# x_prefix is disabled — BASE_PATH env var is the single source of truth
# for the URL prefix so that nginx X-Forwarded-Prefix cannot override it.
app.wsgi_app = ProxyFix(
    app.wsgi_app, 
    x_for=1, 
    x_proto=1, 
    x_host=1, 
    x_prefix=0,
    x_port=1
)

# Middleware: always set SCRIPT_NAME from BASE_PATH so that url_for() and
# request.script_root produce correct prefixed URLs.
if BASE_PATH:
    _inner_app = app.wsgi_app
    def _prefix_middleware(environ, start_response):
        environ['SCRIPT_NAME'] = BASE_PATH
        path_info = environ.get('PATH_INFO', '')
        if path_info.startswith(BASE_PATH):
            environ['PATH_INFO'] = path_info[len(BASE_PATH):] or '/'
        return _inner_app(environ, start_response)
    app.wsgi_app = _prefix_middleware

# Form visibility config.
#
# Kept in the data folder beside the other manager settings, so the choice of
# visible forms survives a rebuild of the container. It used to be written next
# to app.py, inside the image, where recreating the container threw it away;
# that copy is still read if no newer one has been saved.
_LEGACY_FORMS_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'forms_config.json')
FORMS_CONFIG_PATH = (os.getenv('FORMS_CONFIG_PATH', '').strip()
                     or os.path.join(SUBMISSIONS_FOLDER, 'manager', 'forms_config.json'))

def _load_forms_config() -> dict:
    """Load forms visibility config from JSON file."""
    for path in (FORMS_CONFIG_PATH, _LEGACY_FORMS_CONFIG_PATH):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            continue
    return {}

def _save_forms_config(config: dict) -> None:
    """Save forms visibility config to JSON file."""
    os.makedirs(os.path.dirname(os.path.abspath(FORMS_CONFIG_PATH)), exist_ok=True)
    with open(FORMS_CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, sort_keys=True)

# Ensure submissions directory exists
os.makedirs(app.config['SUBMISSIONS_FOLDER'], exist_ok=True)
os.makedirs(app.config['SUBMISSION_RECORDS_FOLDER'], exist_ok=True)
# 2026-12-22 (security): keep evacuee records owner-only and the submission folders not world-writable
# (they were written 777).  Self-heals an existing install on upgrade; see records_perms.py.
try:
    import records_perms
    records_perms.harden(app.config['SUBMISSIONS_FOLDER'], app.config['SUBMISSION_RECORDS_FOLDER'])
except Exception:
    app.logger.exception('could not harden submission permissions')

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            flash('Admin access required', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# The Manager's tabs.  The Manager page holds four tabs, and the older pages
# that belong to one of them (the batch console, the ICS-309, the library, the
# served-agency lists) show the same tab bar with their tab lit, so there is
# always one obvious way back.  base.html draws the bar from what is set here.
MANAGER_TABS = (
    # Order (2026-10-29): Shelter Feed after Sent Messages; System before Offline Resources.
    ('general', 'General', 'bi-gear'),
    ('public', 'Public Messages', 'bi-people'),
    ('agency', 'Served Agency Messages', 'bi-building'),
    ('waiting', 'Waiting to Send', 'bi-hourglass-split'),
    ('sent', 'Sent Messages', 'bi-check2-all'),
    ('updates', 'Shelter Feed', 'bi-megaphone'),
    ('system', 'System', 'bi-cpu'),
    ('wiki', 'Offline Resources', 'bi-book'),
    ('users', 'Users', 'bi-person-badge'),
)
_MANAGER_TAB_KEYS = tuple(key for key, _label, _icon in MANAGER_TABS)
# 30 Oct 2026 : USB-stick-only Pi kit: no Shelter Feed there (no website editor), so no tab for it.
USB_ONLY_HIDDEN_TABS = ('updates',)
# 12 Nov 2026: a boot-stick laptop has no library, so no Offline Resources tab either.
BOOT_STICK_HIDDEN_TABS = ('updates', 'wiki')


def manager_tabs() -> tuple:
    """The tabs this kit shows (all of them, except on the USB-stick-only kit)."""
    if kit_kind.boot_stick():
        return tuple(t for t in MANAGER_TABS if t[0] not in BOOT_STICK_HIDDEN_TABS)
    if kit_kind.usb_only():
        return tuple(t for t in MANAGER_TABS if t[0] not in USB_ONLY_HIDDEN_TABS)
    return MANAGER_TABS
_ENDPOINT_TABS = {
    'manager_ics309': 'public',
    'manager_ics309_form': 'public',
    'rri_batch.console': 'public',
    'list_files': 'waiting',
    'list_submissions': 'agency',
    'manage_forms': 'agency',
}


def _manager_tab() -> str:
    """Which Manager tab the page being shown belongs to; '' for none."""
    if not session.get('logged_in'):
        return ''
    endpoint = request.endpoint or ''
    if endpoint == 'manager':
        tab = request.args.get('tab', '')
        return tab if tab in [t[0] for t in manager_tabs()] else 'general'
    if endpoint == 'view_submission':
        # A public message opened from the Waiting to Send tab goes back there
        # ("public" is what older pages sent, when the list was on that tab).
        return 'waiting' if request.args.get('from') in ('waiting', 'public') else 'agency'
    if endpoint.startswith('library.'):
        return 'wiki'
    if endpoint.startswith('updates.'):
        return '' if kit_kind.usb_only() else 'updates'
    return _ENDPOINT_TABS.get(endpoint, '')


def software_version() -> str:
    """The VERSION file next to this program (2026-10-19), e.g. 2026.12.25; '' if missing.
    The build date: year.month.day, then .1, .2 for another the same day. Versions before 2026.12.25 end in -test."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'VERSION'), encoding='utf-8') as f:
            return f.read().strip()[:40]
    except OSError:
        return ''


@app.context_processor
def _inject_version():
    # 22 Nov 2026 (first Mac test): a boot-stick laptop's name (from its start screen) at the foot of every page
    name = re.sub(r'[^A-Za-z0-9-]', '', os.environ.get('LAPTOP_NAME', ''))[:12]
    # 22 Nov 2026 (kiosk number for full servers): a station's short name (the one on its sticks, set in Stick
    # settings), read only; nothing is made here
    short = ''
    if not name:
        try:
            import usb_sticks
            short = re.sub(r'[^A-Za-z0-9-]', '', str((usb_sticks._read(usb_sticks._identity_path(), {}) or {}).get('short') or ''))[:12]
        except Exception:
            short = ''
    return {'software_version': software_version(), 'laptop_name': name, 'station_short': short}


@app.context_processor
def _inject_kit_kind():
    # 30 Oct 2026 : USB-stick-only Pi kit: templates hide Pat and the programs that aren't there.
    # 31 Oct 2026 : Pat is the route only when messages leave by Pat; otherwise "Pat not running" is not red news.
    try:
        pat_route = not kit_kind.usb_only() and not handoff_view.enabled()
    except Exception:
        pat_route = not kit_kind.usb_only()
    return {'usb_only': kit_kind.usb_only(), 'boot_stick': kit_kind.boot_stick(), 'agency_forms_offered': kit_kind.agency_forms(), 'pat_route': pat_route, 'welfare_forms_offered': kit_kind.welfare_forms(), 'batching_offered': kit_kind.batching()}


@app.context_processor
def _inject_delivery_note():
    # 'Note for delivery' drop-down on the public message forms (2026-10-24).
    import delivery_note
    return {'delivery_note_options': delivery_note.OPTIONS, 'delivery_note_max': delivery_note.OTHER_MAX}


@app.context_processor
def _inject_manager_tabs():
    tab = _manager_tab()
    return {
        'manager_tabs': manager_tabs(),
        'manager_tab': tab,
        # On the Manager page itself the tabs switch without loading a new page.
        'manager_tabs_live': request.endpoint == 'manager',
    }


def _count_files(folder: str, wanted) -> int:
    """How many files in ``folder`` pass ``wanted``; 0 if it cannot be read."""
    try:
        return len([name for name in os.listdir(folder) if wanted(name)])
    except OSError:
        return 0


def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def _is_viewer_form_path(form_path: str) -> bool:
    base = os.path.basename(form_path or '')
    b = base.lower()
    return 'viewer.html' in b

def find_supported_forms():
    """Find all HTML forms that have a Standard_Forms .txt template with a Form: header."""

    forms_root = app.config['STANDARD_FORMS_PATH']

    html_by_basename: Dict[str, List[str]] = {}
    for root, _, files in os.walk(forms_root):
        for fn in files:
            if not fn.lower().endswith('.html'):
                continue
            rel = os.path.relpath(os.path.join(root, fn), forms_root)
            html_by_basename.setdefault(fn, []).append(rel)

    supported_html: Dict[str, Dict[str, str]] = {}
    for root, _, files in os.walk(forms_root):
        for fn in files:
            if not fn.lower().endswith('.txt'):
                continue
            template_path = os.path.join(root, fn)
            try:
                with open(template_path, 'r', encoding='utf-8', errors='ignore') as f:
                    first = f.readline().strip()
            except Exception:
                continue
            if not first.lower().startswith('form:'):
                continue

            forms_list = first.split(':', 1)[1]
            refs = [x.strip() for x in forms_list.split(',') if x.strip()]
            template_rel_dir = os.path.relpath(root, forms_root)

            for ref in refs:
                ref_base = os.path.basename(ref)
                if not ref_base.lower().endswith('.html'):
                    continue

                if _is_viewer_form_path(ref_base):
                    continue

                preferred_rel = os.path.normpath(os.path.join(template_rel_dir, ref_base))
                if os.path.exists(os.path.join(forms_root, preferred_rel)):
                    rel_path = preferred_rel
                else:
                    candidates = html_by_basename.get(ref_base, [])
                    if not candidates:
                        continue
                    rel_path = sorted(candidates)[0]

                supported_html[rel_path] = {
                    'name': ref_base,
                    'path': rel_path,
                    'category': rel_path.split(os.sep, 1)[0] if os.sep in rel_path else os.path.dirname(rel_path) or 'Forms',
                }

    forms = list(supported_html.values())
    for f in forms:
        n = f.get('name') or ''
        disp = n
        if disp.lower().endswith('.html'):
            disp = disp[:-5]
        if disp.endswith('_Initial'):
            disp = disp[:-8]
        disp = disp.replace('_', ' ')
        f['display_name'] = disp
    return sorted(forms, key=lambda x: (x.get('category', ''), x.get('display_name', ''), x.get('name', '')))

def _match_visible(saved: str, forms: List[Dict]) -> Optional[Dict]:
    """The installed form a saved "visible" choice means, even after Winlink moved or renamed folders.

    Exact path first; then the same path ignoring capitals (forms 1.1.15 renamed folders such as
    "GENERAL MEDICAL Forms" to "General Medical Forms"); then the same file name in any folder when
    only one form has it (1.1.22 moved "Customizable Form" to General Forms).
    """
    by_path = {f['path']: f for f in forms}
    if saved in by_path:
        return by_path[saved]
    low = saved.replace('\\', '/').lower()
    for f in forms:
        if f['path'].replace('\\', '/').lower() == low:
            return f
    base = os.path.basename(low)
    same = [f for f in forms if os.path.basename(f['path']).lower() == base]
    return same[0] if len(same) == 1 else None


def _visible_set(enabled: Optional[List[str]], forms: List[Dict]) -> Optional[set]:
    """Paths of the installed forms that are ticked as visible (None = all are visible)."""
    if enabled is None:
        return None
    out = set()
    for saved in enabled:
        f = _match_visible(saved, forms)
        if f is not None:
            out.add(f['path'])
    return out


@app.route('/')
def index():
    """List all available supported forms"""
    forms = find_supported_forms()
    # Filter to only enabled forms (if config exists)
    config = _load_forms_config()
    enabled_forms = config.get('enabled_forms')
    if enabled_forms is not None:
        visible = _visible_set(enabled_forms, forms)
        forms = [f for f in forms if f['path'] in visible]
    q = (request.args.get('q') or '').strip()
    if q:
        q_cf = q.casefold()
        forms = [
            f for f in forms
            if q_cf in (f.get('display_name') or '').casefold()
            or q_cf in (f.get('name') or '').casefold()
            or q_cf in (f.get('path') or '').casefold()
        ]
    # 3 Nov 2026 : the public welfare message no longer sits at the top of the served agency forms
    # list.  Agency staff see only agency forms; the public has its own "Send a message to family" link.
    custom_forms = []
    return render_template('index.html', forms=forms, q=q, custom_forms=custom_forms)


@app.route('/admin/manage_forms', methods=['GET', 'POST'])
@admin_required
def manage_forms():
    """Admin page to enable/disable forms shown on the index page."""
    if request.method == 'POST':
        enabled = request.form.getlist('enabled_forms')
        config = _load_forms_config()
        config['enabled_forms'] = sorted(set(enabled))
        _save_forms_config(config)
        flash(f'Form visibility updated — {len(enabled)} form(s) enabled.', 'success')
        if request.form.get('back') == 'manager':
            return redirect(url_for('manager', tab='agency'))
        return redirect(url_for('manage_forms'))

    all_forms = find_supported_forms()
    config = _load_forms_config()
    enabled_forms = config.get('enabled_forms')  # None means "show all"
    visible = _visible_set(enabled_forms, all_forms)
    return render_template('manage_forms.html', forms=all_forms,
                           enabled_forms=None if visible is None else sorted(visible))

@app.route('/admin/reset_forms_config', methods=['POST'])
@admin_required
def reset_forms_config():
    """Reset forms config so all forms are shown (no filter)."""
    config = _load_forms_config()
    config.pop('enabled_forms', None)
    _save_forms_config(config)
    flash('Form visibility reset — all forms are now shown.', 'success')
    return redirect(url_for('manage_forms'))

def _read_standard_forms_version(forms_root: str) -> str:
    version_file = os.path.join(forms_root, 'Standard_Forms_Version.dat')
    try:
        with open(version_file, 'r', encoding='utf-8', errors='ignore') as f:
            return ''.join(f.read().split()) or 'unknown'
    except FileNotFoundError:
        return 'missing'


def _is_newer_version(current: str, newest: str) -> bool:
    def _parts(v: str) -> List[int]:
        try:
            return [int(p) for p in v.split('.') if p != '']
        except ValueError:
            return []

    cv = _parts(current)
    nv = _parts(newest)
    if not cv or not nv:
        return current != newest
    for i in range(max(len(cv), len(nv), 4)):
        cp = cv[i] if i < len(cv) else 0
        np = nv[i] if i < len(nv) else 0
        if cp < np:
            return True
        if cp > np:
            return False
    return False


def _fetch_latest_forms_info() -> Dict:
    req = urllib.request.Request(
        'https://api.getpat.io/v1/forms/standard-templates/latest',
        headers={'User-Agent': 'offline-comms/winlink_forms'},
        method='GET',
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read()
    return json.loads(data.decode('utf-8'))


def _download_zip(url: str) -> bytes:
    req = urllib.request.Request(
        url,
        headers={'User-Agent': 'offline-comms/winlink_forms'},
        method='GET',
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def _extract_zip_bytes(zip_bytes: bytes, dest_dir: str) -> None:
    os.makedirs(dest_dir, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        zf.extractall(dest_dir)


def _encode_multipart_formdata(fields: Dict[str, str], files: List[Tuple[str, str, bytes, str]]) -> Tuple[bytes, str]:
    boundary = '----FormBoundary' + uuid.uuid4().hex
    crlf = '\r\n'
    body = bytearray()

    for name, value in fields.items():
        body.extend(f'--{boundary}{crlf}'.encode('utf-8'))
        body.extend(f'Content-Disposition: form-data; name="{name}"{crlf}{crlf}'.encode('utf-8'))
        body.extend((value or '').encode('utf-8'))
        body.extend(crlf.encode('utf-8'))

    for field_name, filename, content, content_type in files:
        body.extend(f'--{boundary}{crlf}'.encode('utf-8'))
        body.extend(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"{crlf}'.encode('utf-8')
        )
        body.extend(f'Content-Type: {content_type or "application/octet-stream"}{crlf}{crlf}'.encode('utf-8'))
        body.extend(content)
        body.extend(crlf.encode('utf-8'))

    body.extend(f'--{boundary}--{crlf}'.encode('utf-8'))
    return bytes(body), f'multipart/form-data; boundary={boundary}'


def _subject_from_saved_content(content: str) -> str:
    # Prefer the auto-generated subject if this is the JSON snapshot format.
    try:
        data = json.loads(content)
        subj = (data.get('Newsubject') or data.get('msg_subject') or '').strip()
        if subj:
            return subj
    except Exception:
        pass
    # Fallback: no subject provided by template.
    return 'Winlink Forms Submission'


def _find_template_for_form(forms_root: str, form_rel_path: str) -> Optional[str]:
    """Find a Standard_Forms *.txt template that references the given HTML form.

    Returns a path relative to forms_root suitable for pat's template query param.
    """
    form_basename = os.path.basename(form_rel_path)
    if not form_basename:
        return None
    for root, _, files in os.walk(forms_root):
        for fn in files:
            if not fn.lower().endswith('.txt'):
                continue
            p = os.path.join(root, fn)
            try:
                with open(p, 'r', encoding='utf-8', errors='ignore') as f:
                    first = f.readline().strip()
            except Exception:
                continue
            if not first.lower().startswith('form:'):
                continue
            # Form:Winlink_Check_In_Initial.html,Winlink_Check_In_Viewer.html
            forms_list = first.split(':', 1)[1]
            refs = [x.strip() for x in forms_list.split(',') if x.strip()]
            if any(os.path.basename(r) == form_basename for r in refs):
                return os.path.relpath(p, forms_root)
    return None


def _pat_post_form_submission(*, template_rel_path: str, form_fields: dict[str, str], forminstance: str) -> tuple[bool, str]:
    """Submit form fields to pat so it can build message body + XML attachment."""
    # 26 Dec 2026: Pat 1.1.0 (6 Dec 2026) takes the form's key from the address (and, for the outbox, from a
    # form field); Pat 1.0.1 and older take it from the cookie.  Both are sent, so either Pat works.
    qs = urllib.parse.urlencode({'template': template_rel_path, 'forminstance': forminstance})
    url = f"{app.config['PAT_BASE_URL']}/api/form?{qs}"
    payload, content_type = _encode_multipart_formdata(form_fields, files=[])
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            'Content-Type': content_type,
            'User-Agent': 'offline-comms/winlink_forms',
            'Cookie': f'forminstance={forminstance}',
        },
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            txt = resp.read().decode('utf-8', errors='ignore')
            return 200 <= resp.status < 300, txt
    except urllib.error.HTTPError as e:
        try:
            return False, e.read().decode('utf-8', errors='ignore')
        except Exception:
            return False, str(e)
    except Exception as e:
        return False, str(e)


def _pat_get_built_form_message(*, forminstance: str) -> Tuple[bool, Union[dict, str]]:
    qs = urllib.parse.urlencode({'forminstance': forminstance})
    url = f"{app.config['PAT_BASE_URL']}/api/form?{qs}"
    req = urllib.request.Request(
        url,
        headers={
            'User-Agent': 'offline-comms/winlink_forms',
            'Cookie': f'forminstance={forminstance}',
        },
        method='GET',
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = resp.read().decode('utf-8', errors='ignore')
            return True, json.loads(data)
    except urllib.error.HTTPError as e:
        try:
            return False, e.read().decode('utf-8', errors='ignore')
        except Exception:
            return False, str(e)
    except Exception as e:
        return False, str(e)


def _post_to_pat_outbox_from_form(*, to_addr: str, forminstance: str, subject: str, body: str) -> tuple[bool, str]:
    url = f"{app.config['PAT_BASE_URL']}/api/mailbox/out"
    fields = {
        'to': to_addr,
        'subject': subject or '<No subject>',
        'body': body or '<No message body>',
        'date': datetime.utcnow().replace(microsecond=0).isoformat() + 'Z',
        'forminstance': forminstance,
    }
    payload, content_type = _encode_multipart_formdata(fields, files=[])
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            'Content-Type': content_type,
            'User-Agent': 'offline-comms/winlink_forms',
            'Cookie': f'forminstance={forminstance}',
        },
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp_text = resp.read().decode('utf-8', errors='ignore')
            ok = 200 <= resp.status < 300
            return ok, resp_text
    except urllib.error.HTTPError as e:
        try:
            return False, e.read().decode('utf-8', errors='ignore')
        except Exception:
            return False, str(e)
    except Exception as e:
        return False, str(e)


FORMS_CHECK_NAME = 'forms_update_check.json'
FORMS_CHECK_EVERY_HOURS = 24


def _forms_check_path() -> str:
    return os.path.join(manager_settings.data_folder(), FORMS_CHECK_NAME)


def forms_update_status() -> Dict:
    """The last check for a newer Winlink forms library, for the General tab.

    ``latest`` is the newest version found when the server last had internet;
    ``error`` is set when the last try could not reach Winlink, and the last
    good answer is kept beside it.
    """
    try:
        with open(_forms_check_path(), 'r', encoding='utf-8') as f:
            status = json.load(f)
    except (OSError, ValueError):
        status = {}
    if not isinstance(status, dict):
        status = {}
    if str(status.get('error') or '').startswith('Could not check (no internet?)'):   # saved before 31 Oct
        status['offline'], status['detail'], status['error'] = True, status['error'], ''
    current = _read_standard_forms_version(app.config['STANDARD_FORMS_PATH'])
    latest = status.get('latest', '')
    status['installed'] = current
    # 9 Nov 2026 (Pi field test): with no library at all ("missing"), the newest version is offered to install,
    # not "Up to date".
    status['not_installed'] = current == 'missing'
    status['update_available'] = bool(
        latest and latest != 'unknown' and (current == 'missing' or (current != 'unknown'
                                                                     and _is_newer_version(current, latest))))
    return status


def check_forms_update(force: bool = False) -> Dict:
    """Ask Winlink (through Pat's forms service) for the newest forms version.

    At most once a day unless ``force``.  Never raises: with no internet the
    answer is "could not check" and the last good answer is kept.
    """
    previous = forms_update_status()
    if not force and previous.get('checked_at'):
        when = message_log.parse_time(previous['checked_at'])
        if when is not None and (datetime.utcnow() - when.replace(tzinfo=None)).total_seconds() < FORMS_CHECK_EVERY_HOURS * 3600:
            return previous
    state = {'latest': previous.get('latest', ''), 'latest_checked_at': previous.get('latest_checked_at', '')}
    now = datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')
    state['checked_at'] = now
    try:
        info = _fetch_latest_forms_info()
        version = str(info.get('version') or '').strip()
        if version:
            state['latest'] = version
            state['latest_checked_at'] = now
            state['error'] = ''
        else:
            state['error'] = 'Winlink did not give a version number.'
    except OSError as e:
        # 31 Oct 2026 : no internet is normal at a shelter: one plain grey line, the detail kept for a helper.
        state['error'] = ''
        state['offline'] = True
        state['detail'] = str(e)[:160]
    except Exception as e:
        state['error'] = 'Could not check: %s' % str(e)[:120]
    try:
        path = _forms_check_path()
        tmp = path + '.%d.tmp' % os.getpid()
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=2)
        os.replace(tmp, path)
    except OSError:
        app.logger.exception('could not save the forms update check')
    return forms_update_status()


def _visible_forms_lost() -> List[str]:
    """Forms ticked as visible to agencies that the installed library no longer has (moved or renamed)."""
    try:
        enabled = _load_forms_config().get('enabled_forms')
        if not enabled:
            return []
        have = find_supported_forms()
        return sorted(p for p in enabled if _match_visible(p, have) is None)
    except Exception:
        return []


def _rri_precedence_warning() -> str:
    """'' when the Manager's precedence is one the installed RRI Welfare Radiogram offers."""
    try:
        import rri_welfare_form
        offered = rri_welfare_form.priority_options(app.config['STANDARD_FORMS_PATH'])
        current = str(manager_settings.load().get('precedence') or '').strip().upper()
        if offered and current and current not in offered:
            return ('Public messages are still being filed as %s, which the installed RRI Welfare Radiogram no longer '
                    'offers (it offers %s). Choose one of those above. (This setting only applies to the public '
                    'messages; served-agency forms are not affected.)' % (current, ', '.join(offered)))
    except Exception:
        pass
    return ''


def _rri_region_table() -> Dict:
    """The RRI liaison regions from the installed RRI Welfare Radiogram form, for the Public tab."""
    try:
        import rri_regions
        return rri_regions.current(app.config['STANDARD_FORMS_PATH'])
    except Exception:
        app.logger.exception('could not read the RRI region table')
        return {'rows': [], 'source': '', 'form': ''}


def _forms_kept() -> List[Dict]:
    """Kept versions of the forms library for the General tab; never fails the page."""
    try:
        folder, live = manager_settings.data_folder(), app.config['STANDARD_FORMS_PATH']
        kept = forms_versions.list_versions(folder, live)
        if not kept and forms_versions.check_library(live) == '':
            # First look after this feature arrived: keep the library in use as the starting point.
            forms_versions.keep(folder, live, 'in use when kept versions began')
            kept = forms_versions.list_versions(folder, live)
        return kept
    except Exception:
        app.logger.exception('could not list the kept forms versions')
        return []


@app.route('/admin/check_standard_forms', methods=['POST'])
@admin_required
def check_standard_forms():
    status = check_forms_update(force=True)
    if status.get('error'):
        flash(status['error'], 'warning')
    elif status.get('update_available') and status.get('not_installed'):
        flash('No Winlink forms on this server yet: version %s can be installed now.' % status['latest'], 'info')
    elif status.get('update_available'):
        flash('Update %s available for the Winlink forms.' % status['latest'], 'info')
    else:
        flash('The Winlink forms are up to date (%s).' % status.get('installed'), 'success')
    return redirect(url_for('manager', tab='general'))


def _after_forms_update():
    """Back to where the update was asked for: the Manager's General tab or the forms list."""
    if request.form.get('back') == 'manager':
        return redirect(url_for('manager', tab='general'))
    return redirect(url_for('index'))


@app.route('/admin/update_standard_forms', methods=['POST'])
@admin_required
def update_standard_forms():
    try:
        current = _read_standard_forms_version(app.config['STANDARD_FORMS_PATH'])
        latest = _fetch_latest_forms_info()
        newest_version = (latest.get('version') or '').strip() or 'unknown'
        archive_url = (latest.get('archive_url') or '').strip()
        if not archive_url:
            flash('Could not determine forms download URL', 'error')
            return _after_forms_update()

        if current not in {'missing', 'unknown'} and newest_version not in {'unknown'} and not _is_newer_version(current, newest_version):
            flash(f'Standard Forms already up to date (ver {current})', 'success')
            return _after_forms_update()

        zip_bytes = _download_zip(archive_url)

        # The whole library is replaced, never single forms; the live one is kept first so
        # the operator can always go back (forms_versions, 2026-10-20).  Before anything is
        # replaced, the new library is checked for what our single public messages rely on.
        import hashlib
        import rri_welfare_form
        source = {'url': archive_url, 'md5': hashlib.md5(zip_bytes).hexdigest(), 'bytes': len(zip_bytes)}
        with tempfile.TemporaryDirectory(prefix='standard_forms_') as tmpdir:
            forms_versions.safe_extract(zip_bytes, tmpdir)
            record = forms_versions.install(
                manager_settings.data_folder(), app.config['STANDARD_FORMS_PATH'],
                forms_versions.library_root(tmpdir), session.get('username', ''),
                precheck=rri_welfare_form.library_check, force=request.form.get('force') == '1', source=source)
        _flash_forms_change(record)
        return _after_forms_update()
    except forms_versions.Blocked as e:
        flash('Standard Forms %s NOT installed: it would break the public welfare messages (%s). '
              'The forms in use were not changed. Details and "Install anyway" are on the General tab.'
              % (e.version, '; '.join(e.problems)), 'error')
        return _after_forms_update()
    except urllib.error.URLError as e:
        flash(f'Failed to download Standard Forms: {str(e)}', 'error')
        return _after_forms_update()
    except Exception as e:
        flash(f'Error updating Standard Forms: {str(e)} (the forms in use were not changed, '
              'or can be put back from the kept versions)', 'error')
        return _after_forms_update()


def _flash_forms_change(record: Dict) -> None:
    """One line saying what the update or revert did; the full list stays on the General tab."""
    warn = _rri_precedence_warning()
    if warn:
        flash(warn, 'warning')
    verb = 'updated to' if record.get('action') == 'update' else 'put back to'
    parts = []
    for key, label in (('added', 'new'), ('changed', 'changed'), ('removed', 'removed')):
        if record.get(key):
            parts.append('%d %s' % (len(record[key]), label))
    detail = (': ' + ', '.join(parts) + '. Please test those forms (list on the General tab).') if parts \
        else '. No form was added, changed or removed.'
    flash('Standard Forms %s ver %s%s' % (verb, record.get('to'), detail), 'success')


@app.route('/admin/revert_standard_forms', methods=['POST'])
@admin_required
def revert_standard_forms():
    """Put a kept version of the whole forms library back in use."""
    try:
        import rri_welfare_form
        record = forms_versions.revert(manager_settings.data_folder(), app.config['STANDARD_FORMS_PATH'],
                                       request.form.get('version', ''), session.get('username', ''),
                                       precheck=rri_welfare_form.library_check)
        _flash_forms_change(record)
    except Exception as e:
        flash('Could not put that version back: %s' % str(e)[:200], 'error')
    return redirect(url_for('manager', tab='general'))


@app.route('/admin/standard_forms_tested', methods=['POST'])
@login_required
def standard_forms_tested():
    """The operator confirms the new and changed forms were tried."""
    forms_versions.mark_tested(manager_settings.data_folder(), session.get('username', ''))
    flash('Thank you: the forms test is recorded.', 'success')
    return redirect(url_for('manager', tab='general'))

def _can_open(path: str) -> bool:
    """False for an address of this program that only takes a button's press (POST), or that isn't there."""
    root = (request.script_root or '').rstrip('/')
    path = path.split('?', 1)[0].split('#', 1)[0]
    if root:
        if path != root and not path.startswith(root + '/'):
            return True                                     # another program on this website (/pat/)
        path = path[len(root):] or '/'
    try:
        app.url_map.bind('').match(urllib.parse.unquote(path), method='GET')
    except RequestRedirect:
        return True
    except (MethodNotAllowed, NotFound):
        return bool(not root and path.startswith('/pat/'))
    return True


@app.template_global('laptop_backup_there')
def _laptop_backup_there() -> bool:
    return os.path.isfile(os.path.join(app.static_folder, 'backup', 'KJ6TTN-laptop-backup.zip'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    """Handle user login"""
    if request.method == 'POST':
        username = request.form.get('username') or ''
        password = request.form.get('password') or ''

        # The .env accounts plus those added on the Users tab; a turned-off account is refused.
        user = manager_users.lookup(username)
        if user:
            authenticated = check_password_hash(user['password_hash'], password)
        else:
            # Spend the same time hashing as a real check, then fail.
            check_password_hash(_DUMMY_PASSWORD_HASH, password)
            authenticated = False

        if authenticated:
            username = user.get('username') or manager_users.canonical(username) or username
            session['logged_in'] = True
            session['username'] = username
            session['role'] = user['role']
            reset_notice = manager_users.note_login(username)
            if reset_notice:
                flash(reset_notice, 'warning')
            # 7 Nov 2026: is this computer shared with the public or an agency?  Remembered per computer.
            kind = signin_limits.computer_kind()
            if not kind:
                kind = 'station' if request.form.get('shared') == 'no' else 'shared'
            signin_limits.start(kind)
            flash('Login successful!', 'success')
            
            # Redirect to next page if specified, otherwise to the manager
            next_page = request.args.get('next')
            # Our own full address (the login page is reached with next=https://kj6ttn.com/...): keep its path.
            if next_page and next_page.startswith(request.host_url):
                next_page = '/' + next_page[len(request.host_url):]
            # 2026-10-19: only our own pages (no "//other-site" or full addresses).
            if not (next_page and next_page.startswith('/') and not next_page.startswith('//') and '\\' not in next_page):
                next_page = url_for('manager')
            elif not _can_open(next_page):
                # 27 Dec 2026: signed out in between, and the button they pressed can't be opened as a page (it said 405)
                next_page = url_for('manager')
                flash('You had been signed out, so the last button did nothing. Please press it again.', 'warning')
            return signin_limits.remember_kind(redirect(next_page), session['computer'])
        else:
            flash('Invalid username or password', 'error')
    
    return render_template('login.html', computer_kind=signin_limits.computer_kind(),
                           public_network=signin_limits.on_public_network(), computer_question=signin_limits.QUESTION)

def _pat_status() -> Dict:
    """Whether Pat is answering, for the manager page.

    Any HTTP answer counts, whatever its status: the question is only whether
    something is listening where single messages would be posted.
    """
    if kit_kind.usb_only():
        # 30 Oct 2026 : USB-stick-only Pi kit: there is no Pat to ask (and nothing warns about it).
        return {'answering': False, 'detail': 'no Pat on this kit', 'absent': True}
    url = app.config['PAT_BASE_URL'] + '/api/status'
    try:
        with urllib.request.urlopen(url, timeout=3):
            pass
        return {'answering': True, 'detail': ''}
    except urllib.error.HTTPError:
        return {'answering': True, 'detail': ''}
    except Exception as e:
        return {'answering': False, 'detail': str(e)}


def _clear_preview():
    """The second confirmation for Clear Waiting to Send: exactly what would be deleted (2026-10-29)."""
    import clear_waiting_view
    found = clear_waiting_view.items()
    found['token'] = clear_waiting_view.token(found['items'])
    found['reason'] = clear_waiting_view.reason()
    found['by'] = session.get('username', '') or 'admin'
    return found


@app.route('/manager', methods=['GET', 'POST'])
@login_required
def manager():
    """One place to run both doors: the public form and the served-agency forms."""
    is_admin = session.get('role') == 'admin'

    if request.method == 'POST' and request.form.get('section') == 'station':
        # The station on duty is the operator's to set, admin or not.
        try:
            # 2026-10-29 : Location and Site name are on This site; Call sign and Tactical call on the
            # Winlink (Pat) card.  Each card saves only its own boxes, so one never clears the other.
            changes = {'changed_by': session.get('username', '')}
            for key in ('station_call', 'origin_place'):
                if key in request.form:
                    changes[key] = request.form.get(key, '')
            if 'site_name' in request.form:          # 2026-10-28: "This site" name, for the OP NOTE, slip and ICS-309
                changes['site_name'] = request.form.get('site_name', '')
            saved = manager_settings.save(changes)
        except ValueError as e:
            flash(str(e), 'error')
            return redirect(url_for('manager'))
        place_now = saved['origin_place'] or app.config.get('RRI_ORIGIN_PLACE')
        flash('Saved. Public messages will now carry %s, %s%s.' % (
            saved['station_call'] or app.config.get('RRI_STATION_CALL') or 'NOCALL (no call sign)',
            place_now or 'no location: the public form says "Not open yet" until one is set',
            (', OP NOTE "FROM %s"' % saved['site_name']) if saved.get('site_name') else ''), 'success' if place_now else 'warning')
        # Pat's own call sign (2026-10-24): filled in from the station call only if Pat has none, the
        # cause of every "Empty From field" failure at the street fair.
        # 30 Oct 2026 : USB-stick-only Pi kit: no Pat, so neither this nor the tactical call below.
        try:
            filled = None if kit_kind.usb_only() else pat_tactical.fill_mycall_if_empty(
                saved['station_call'] or app.config.get('RRI_STATION_CALL'), session.get('username', ''),
                os.path.join(manager_settings.data_folder(), 'pat'))
            if filled:
                flash('Pat had no call sign; it is now %s. Pat is restarting to read it (about 15 seconds).'
                      % filled['after'], 'success')
        except (OSError, ValueError) as e:
            flash("Pat's call sign could not be checked: %s" % str(e)[:200], 'error')
        # The tactical call (2026-10-22): admins may change it here; it is written to Pat's settings.
        if 'tactical_call' in request.form and not kit_kind.usb_only():
            wanted, problem = manager_settings.clean_tactical(request.form.get('tactical_call', ''))
            current = (outbox_view.pat_tactical_addresses() or [''])[0]
            if problem:
                flash(problem, 'error')
            elif wanted != current:
                if not is_admin:
                    flash('Only an admin can change the tactical call (it changes Pat\'s settings).', 'error')
                else:
                    try:
                        done = pat_tactical.set_tactical(wanted, session.get('username', ''),
                                                         os.path.join(manager_settings.data_folder(), 'pat'))
                        flash('Tactical call %s written to Pat (its old settings are kept as %s). Pat is restarting '
                              'to read it; this takes about 15 seconds.' % (wanted or '(none)', done['backup']),
                              'success')
                    except (OSError, ValueError) as e:
                        flash('The tactical call was not changed: %s' % str(e)[:200], 'error')
        return redirect(url_for('manager') + ((('#callCard' if kit_kind.usb_only() else '#patCard')
                                               if 'station_call' in request.form else '#stationCard')))

    if request.method == 'POST' and request.form.get('section') == 'site_title':
        # The website's title (2026-10-22): admin only, it is the station's public face.
        if not is_admin:
            flash('Only an admin can change the website title.', 'error')
            return redirect(url_for('manager') + '#siteTitleCard')
        title, problem = manager_settings.clean_site_title(request.form.get('site_title', ''))
        if problem:
            flash(problem, 'error')
            return redirect(url_for('manager') + '#siteTitleCard')
        try:
            changed = site_title.apply(title)
        except (OSError, ValueError) as e:
            flash('The website title was not changed: %s' % str(e)[:200], 'error')
            return redirect(url_for('manager') + '#siteTitleCard')
        manager_settings.save({'site_title': title, 'changed_by': session.get('username', '')})
        flash('Website title is now "%s"%s.' % (title, (' (%s)' % ', '.join(changed)) if changed else
                                                ' (it already was)'), 'success')
        return redirect(url_for('manager') + '#siteTitleCard')

    if request.method == 'POST' and request.form.get('section') == 'units':
        # How measurements are shown (2026-10-16); anyone on duty may switch.
        try:
            saved = manager_settings.save({'units': request.form.get('units', '')})
        except ValueError as e:
            flash(str(e), 'error')
            return redirect(url_for('manager', tab='system'))
        flash('Temperatures now show in degrees %s.' % ('F' if saved['units'] == 'imperial' else 'C'), 'success')
        return redirect(url_for('manager', tab='system') + '#netwatchCard')

    if request.method == 'POST' and request.form.get('section') == 'clearwaiting':
        # Clear Waiting to Send (2026-10-29): list first, then delete only what was listed.
        import clear_waiting_view
        back = url_for('manager', tab='system') + '#clearWaiting'
        if not is_admin:
            flash('Only an admin can clear Waiting to Send.', 'error')
            return redirect(back)
        if request.form.get('action') == 'confirm':
            keys = [k for k in request.form.getlist('key') if ':' in k]
            listed = [{'kind': k.split(':', 1)[0], 'key': k.split(':', 1)[1]} for k in keys]
            if not keys or request.form.get('token') != clear_waiting_view.token(listed):
                flash('Nothing was deleted: the list was not confirmed. Press "Clear Waiting to Send" again.', 'warning')
                return redirect(back)
            why = clear_waiting_view.reason()
            r = clear_waiting_view.clear(keys, session.get('username', '') or 'admin', why)
            parts = ['%d deleted ("%s"); each is on Sent Messages and in the ICS-309 as DELETED' % (r['deleted'], why)]
            if r['gone']:
                parts.append('%d had already left or been deleted' % r['gone'])
            if r['kept_new']:
                parts.append('%d that arrived after the list was shown were kept' % r['kept_new'])
            for label, msg in r['failed']:
                parts.append('NOT deleted: %s (%s)' % (label, msg))
            flash('Clear Waiting to Send: ' + '; '.join(parts) + '.', 'error' if r['failed'] else 'success')
            return redirect(back)
        clear_waiting_view.remember_reason(request.form.get('reason', ''))
        return redirect(url_for('manager', tab='system', clear_preview=1) + '#clearWaiting')

    if request.method == 'POST' and request.form.get('section') == 'purge':
        if not is_admin:
            flash('Only an admin can change how old records are cleared out.', 'error')
            return redirect(url_for('manager', tab='system') + '#purgeCard')
        action = request.form.get('action', '')
        if action == 'now':
            current = manager_settings.load()
            if request.form.get('confirm') != manager_settings.purge_label(current):
                flash('Nothing was cleared: the setting changed since the list was shown. Look again first.', 'warning')
                return redirect(url_for('manager', tab='system', purge_preview=1) + '#purgeCard')
            result = purge.run(force=True) or {}
            manager_settings.save({'purge_approved': manager_settings.purge_label(current)})
            flash('Cleared out records from before %s: %d log lines, %d public messages, '
                  '%d served-agency messages, %d batch files.' % (
                      result.get('before', '?'), result.get('log_lines', 0), result.get('public_records', 0),
                      result.get('agency_downloaded', 0), result.get('sent_batches', 0)), 'success')
            return redirect(url_for('manager', tab='system') + '#purgeCard')
        before = manager_settings.load()
        try:
            saved = manager_settings.save({
                'purge_on': request.form.get('purge_on') == '1',
                'purge_every': request.form.get('purge_every', ''),
                'purge_unit': request.form.get('purge_unit', ''),
            })
        except ValueError as e:
            flash(str(e), 'error')
            return redirect(url_for('manager', tab='system') + '#purgeCard')
        if manager_settings.purge_label(saved) != manager_settings.purge_label(before):
            # A new "older than" needs a new look before anything goes.
            saved = manager_settings.save({'purge_approved': ''})
        if action == 'preview':
            # The setting as typed is saved, then the list is shown; nothing is deleted.
            return redirect(url_for('manager', tab='system', purge_preview=1) + '#purgeCard')
        if saved['purge_on'] and not purge.approved(saved):
            flash('Saved. Nothing is cleared until you press "Show what would be cleared" and approve it.', 'info')
        elif saved['purge_on']:
            flash('Saved. Records older than %d %s are cleared out once a day.' % (
                saved['purge_every'], saved['purge_unit']), 'success')
        else:
            flash('Saved. Old records are kept; nothing is cleared out automatically.', 'success')
        return redirect(url_for('manager', tab='system') + '#purgeCard')

    if request.method == 'POST' and request.form.get('section') == 'precedence':
        if not is_admin:
            flash('Only an admin can change the precedence or the batch size.', 'error')
            return redirect(url_for('manager'))
        before = manager_settings.load()
        try:
            saved = manager_settings.save({
                'precedence': request.form.get('precedence', ''),
                # "Other" in the drop-down: the number typed in the box beside it.
                'batch_size': (request.form.get('batch_size_other', '')
                               if request.form.get('batch_size') == 'other'
                               else request.form.get('batch_size', before['batch_size'])),
                'changed_by': session.get('username', ''),
            })
        except ValueError as e:
            flash(str(e), 'error')
            return redirect(url_for('manager'))
        flash('Saved. Public messages filed from now on: %s. Full batch files: %d messages.' % (
            manager_settings.PRECEDENCE_LABELS[saved['precedence']], saved['batch_size']), 'success')
        if (before['precedence'] in manager_settings.TEST_PRECEDENCES
                and saved['precedence'] not in manager_settings.TEST_PRECEDENCES):
            flash('Real traffic from now on. Reminder: send RRI\'s Activation Request Message '
                  'before passing welfare, priority or emergency traffic (RRI I Am Safe program; '
                  'format in RRI\'s National Emergency Communications Response Guidelines).',
                  'warning')
        return redirect(url_for('manager'))

    if request.method == 'POST':
        if not is_admin:
            flash('Only an admin can change these settings.', 'error')
            return redirect(url_for('manager', tab='public'))
        mode = (request.form.get('public_mode') or '').strip()
        if mode not in manager_settings.PUBLIC_MODES:
            flash('Choose how public messages should be handled.', 'error')
            return redirect(url_for('manager', tab='public'))
        before = manager_settings.load()
        # 31 Oct 2026 : batching is test-only; offered only with BATCHING_TEST=yes (or if already in use)
        if mode == 'batch' and not kit_kind.batching() and before.get('public_mode') != 'batch':
            flash('Batch is for testing only and is locked on this station.', 'error')
            return redirect(url_for('manager', tab='public'))
        changes = {'public_mode': mode}
        if request.form.get('precedence'):
            changes['precedence'] = request.form.get('precedence', '')
            changes['changed_by'] = session.get('username', '')
        if request.form.get('batch_size'):
            changes['batch_size'] = (request.form.get('batch_size_other', '')
                                     if request.form.get('batch_size') == 'other'
                                     else request.form.get('batch_size'))
        try:
            saved = manager_settings.save(changes)
        except ValueError as e:
            flash(str(e), 'error')
            return redirect(url_for('manager', tab='public'))
        flash('Saved. Public messages: %s, precedence %s, full batch files of %d.' % (
            manager_settings.PUBLIC_MODE_LABELS[mode], manager_settings.PRECEDENCE_LABELS[saved['precedence']],
            saved['batch_size']), 'success')
        # 17 Nov 2026 (park test): a station switched back from Batch keeps the messages already
        # queued for a batch file there; say so plainly, with what to do, instead of leaving them unseen.
        if mode != 'batch' and before.get('public_mode') == 'batch':
            try:
                queued = rri_batch.queue_counts()
                left = queued['pending'] + queued['review']
            except Exception:
                left = 0
            if left:
                flash('%d message%s filed while this station was set to Batch %s still queued for a batch file: '
                      'switching to %s only changes messages filed from now on. To send %s: Waiting to Send, '
                      'Build now (then the RRI Batch Loader in Winlink Express). Each one\'s Winlink file '
                      '(Waiting to Send, Winlink file) is a copy for your records: sending that as well would send '
                      'it twice.' % (left, '' if left == 1 else 's', 'is' if left == 1 else 'are',
                                     manager_settings.PUBLIC_MODE_LABELS.get(mode, mode),
                                     'it' if left == 1 else 'them'), 'warning')
        if (before['precedence'] in manager_settings.TEST_PRECEDENCES
                and saved['precedence'] not in manager_settings.TEST_PRECEDENCES):
            flash('Real traffic from now on. Reminder: send RRI\'s Activation Request Message '
                  'before passing welfare, priority or emergency traffic (RRI I Am Safe program; '
                  'format in RRI\'s National Emergency Communications Response Guidelines).',
                  'warning')
        return redirect(url_for('manager', tab='public'))

    # Bring the log up to date before showing it: post any batch file that is
    # not in Pat's outbox yet, and read what has been collected since last time.
    pat_pickup.run_pass()

    settings = manager_settings.load()
    forms_config = _load_forms_config()
    enabled_forms = forms_config.get('enabled_forms')
    all_forms = find_supported_forms()
    log = message_log.read()
    taken = message_log.handoffs_by_seq(log)
    # Waiting to Send lists every public message not yet collected, newest
    # first.  Collected ones are on Sent Messages (and in the log).
    pending_public = []
    for row in public_intake.recent_messages(500):
        row['taken'] = taken.get(row.get('seq'))
        if not row['taken']:
            pending_public.append(row)
    pending_public = pending_public[:50]
    waiting_now = outbox_view.waiting()
    public_files = outbox_view._public_files()
    # The form chooser on Served Agency: every form, by section, ticked if shown.
    form_groups = []
    visible_paths = _visible_set(enabled_forms, all_forms)
    for form in all_forms:
        if not form_groups or form_groups[-1]['category'] != form['category']:
            form_groups.append({'category': form['category'], 'forms': []})
        form_groups[-1]['forms'].append(dict(form, enabled=visible_paths is None or form['path'] in visible_paths))
    return render_template(
        'manager.html',
        log_recent=[{'at': e['_when'].strftime('%Y-%m-%d %H:%M'), 'event': e.get('event'),
                     'text': message_log.describe(e), 'seq': e.get('seq'),
                     'file': public_files.get(e.get('seq'), '') if e.get('seq') is not None else '',
                     'batch': e.get('batch', '')} for e in log[-12:]][::-1],
        outgoing=outbox_view.outgoing(waiting_now),
        form_groups=form_groups,
        forms_status=forms_update_status(),
        forms_kept=_forms_kept(),
        rri_region_table=_rri_region_table(),
        forms_change=forms_versions.last_change(manager_settings.data_folder()),
        forms_blocked=forms_versions.last_blocked(manager_settings.data_folder()),
        forms_hidden_lost=_visible_forms_lost(),
        rri_precedence_warning=_rri_precedence_warning(),
        forms_filtered=_load_forms_config().get('enabled_forms') is not None,
        pat_tactical=outbox_view.pat_tactical_addresses(),
        pat_restart=pat_tactical.restart_status(os.path.join(manager_settings.data_folder(), 'pat')),
        site_title_now=site_title.current(),
        site_title_default=site_title.DEFAULT,
        site_title_max=manager_settings.SITE_TITLE_MAX,
        purge_last=purge.last_run(),
        purge_preview=purge.preview() if (is_admin and request.args.get('purge_preview')) else None,
        clear_preview=_clear_preview() if (is_admin and request.args.get('clear_preview')) else None,
        purge_ok=purge.approved(settings),
        purge_units=manager_settings.PURGE_UNITS,
        log_total=len(log),
        pickup_log=pat_pickup.available(),
        library=library_manager.summary(),
        unposted_batches=pat_pickup.unposted_batch_count(),
        settings=settings,
        is_admin=is_admin,
        precedences=manager_settings.form_precedences(),
        precedence_labels={p: manager_settings.precedence_label(p) for p in set(manager_settings.form_precedences())
                           | set(manager_settings.PRECEDENCES) | {rri_batch.precedence()}},
        precedence_help={p: manager_settings.precedence_help(p) for p in set(manager_settings.form_precedences())
                         | set(manager_settings.PRECEDENCES) | {rri_batch.precedence()}},
        test_precedences=manager_settings.TEST_PRECEDENCES,
        batch_sizes=manager_settings.BATCH_SIZES,
        batch_min=manager_settings.BATCH_MIN,
        batch_max=manager_settings.BATCH_MAX,
        current_precedence=rri_batch.precedence(),
        modes=manager_settings.PUBLIC_MODES,
        mode_labels=manager_settings.PUBLIC_MODE_LABELS,
        station={
            'call': rri_batch.station_call(),
            'place': rri_batch.origin_place(),
            'tactical': rri_batch.tactical_call(),
            'default_call': app.config.get('RRI_STATION_CALL', ''),
            'default_place': app.config.get('RRI_ORIGIN_PLACE', ''),
        },
        pat_sender=pat_sender(),
        pat_call=outbox_view.pat_call_sign(),
        waiting=waiting_now,
        forms_version=_read_standard_forms_version(app.config['STANDARD_FORMS_PATH']),
        library_panel=library_manager.render_panel('top'),
        library_bottom=library_manager.render_panel('bottom'),
        downloads_bar=downloads_view.render_bar(),
        recovery_panel=recovery_view.render_panel(),
        documents_card=documents_view.render_card(),
        netwatch_card=netwatch_view.render_card(),
        backup_card=backup_view.render_card(),
        share_card=share_view.render_card(),
        copy_from_card=copy_view.render_card(),
        media_card=media_view.render_card(),
        speech_card=media_view.render_speech_card(),
        noaa_card=noaa_view.render_card(),
        updates=updates_feed.list_posts(),
        updates_status=updates_feed.status(),
        updates_text_max=updates_feed.TEXT_MAX,
        updates_photo_types=updates_feed.PHOTO_TYPES_LABEL,
        updates_pdf_types=updates_feed.PDF_TYPES_LABEL,
        history=history_view.history(),
        pat=_pat_status(),
        pat_to=app.config.get('PAT_DEFAULT_TO', ''),
        queue=rri_batch.queue_counts(),
        pending_public=pending_public,
        files_waiting=_count_files(app.config['SUBMISSIONS_FOLDER'], lambda name: name.endswith('.txt')),
        submissions_total=_count_files(
            app.config['SUBMISSION_RECORDS_FOLDER'],
            lambda name: name.endswith('.json') and not name.startswith('submission_log_')),
        forms_total=len(all_forms),
        forms_visible=(len(all_forms) if enabled_forms is None
                       else len([f for f in all_forms if f['path'] in visible_paths])),
    )


@app.route('/manager/waiting.json')
@login_required
def manager_waiting_badge():
    """The Waiting to Send badge, for Manager pages to refresh without a reload."""
    try:
        return jsonify(outbox_view.badge())
    except Exception:
        app.logger.exception('could not work out what is waiting')
        return jsonify({'count': None, 'level': '', 'oldest': '', 'minutes': None}), 500


def _ics309_request():
    """Read the ICS-309 page's choices and build the log for them."""
    start, end = ics309.period(request.args)
    detail = 'handoff' if request.args.get('detail') == 'handoff' else 'all'
    station = rri_batch.station_call()
    header = {
        'incident': (request.args.get('incident') or '').strip()[:80],
        'net': (request.args.get('net') or '').strip()[:80] or 'Public welfare message intake',
        'operator': (request.args.get('operator') or '').strip()[:80],
        'prepared_by': (request.args.get('prepared_by') or '').strip()[:80],
        'station': station,
        'place': rri_batch.origin_place(),
        'tactical': rri_batch.tactical_call(),
        'start': start.strftime('%Y-%m-%d %H:%M'),
        'end': end.strftime('%Y-%m-%d %H:%M'),
        'start_input': start.strftime(ics309.INPUT_FORMAT),
        'end_input': end.strftime(ics309.INPUT_FORMAT),
        'prepared_at': datetime.utcnow().strftime('%Y-%m-%d %H:%M'),
        'detail': detail,
    }
    return header, ics309.rows(start, end, detail, station)


def _ics309_form() -> Tuple[str, str]:
    """(the Winlink ICS 309 form's place in the forms library, '') or ('', why it cannot be used)."""
    root = app.config.get('STANDARD_FORMS_PATH') or ''
    if not root or not os.path.isdir(root):
        return '', 'The Winlink standard forms library is not installed on this station.'
    try:
        rel = form_view.find_form(ics309.FORM_FILE)
    except Exception:
        app.logger.exception('could not look for the ICS 309 form')
        rel = None
    if not rel:
        return '', 'The Winlink ICS 309 form is not in this station\'s forms library.'
    return rel, ''


def _ics309_query(**changes) -> str:
    """This page's choices as a query string, with some changed (None takes one out)."""
    args = {k: v for k, v in request.args.items() if k not in ('page', 'print')}
    for k, v in changes.items():
        if v is None:
            args.pop(k, None)
        else:
            args[k] = v
    return urllib.parse.urlencode(args)


@app.route('/manager/ics309')
@login_required
def manager_ics309():
    """Choose the period for the ICS-309.  Show opens the real Winlink ICS 309 form, filled in
    (8 Nov 2026); without that form on this station, the log is drawn here as before."""
    pat_pickup.run_pass()
    header, rows = _ics309_request()
    form_rel, why = _ics309_form()
    pages = stick_files.pages(ics309.form_rows(rows))
    return render_template('ics309.html', header=header, rows=rows,
                           csv_query=request.query_string.decode('utf-8', 'ignore'),
                           real_form=bool(form_rel), no_form_why=why, form_pages=len(pages),
                           form_query=_ics309_query())


@app.route('/manager/ics309/form')
@login_required
def manager_ics309_form():
    """The ICS-309 in Winlink's own ICS 309 form, filled in: 30 rows a page, page N of M (8 Nov 2026)."""
    form_rel, _why = _ics309_form()
    if not form_rel:
        return redirect(url_for('manager_ics309') + ('?' + _ics309_query() if _ics309_query() else ''))
    pat_pickup.run_pass()
    header, rows = _ics309_request()
    pages = stick_files.pages(ics309.form_rows(rows))
    try:
        n = int(request.args.get('page', '1'))
    except ValueError:
        n = 1
    n = min(max(n, 1), len(pages))
    data = stick_files.form309_fields(pages[n - 1], ics309.form_header(header), n, len(pages))
    esc = lambda s: html.escape(s, quote=True)   # noqa: E731
    page_url = lambda k, **x: url_for('manager_ics309_form') + '?' + _ics309_query(page=str(k), **x)   # noqa: E731
    acts = ['<a href="%s" style="color:#fff">&larr; Back to the choices</a>'
            % esc(url_for('manager_ics309') + '?' + _ics309_query()),
            '<a href="%s" style="color:#fff">Spreadsheet</a>'
            % esc(url_for('manager_ics309_csv') + '?' + _ics309_query()),
            '<a href="%s" style="color:#fff">Print this page</a>' % esc(page_url(n, print='1'))]
    if len(pages) > 1:
        links = ' '.join(('<strong>%d</strong>' % k) if k == n else
                         '<a href="%s" style="color:#fff">%d</a>' % (esc(page_url(k)), k)
                         for k in range(1, len(pages) + 1))
        acts.append('Page %d of %d: %s' % (n, len(pages), links))
    title = 'ICS 309 Communications Log, %s to %s UTC, %d entr%s, view only' % (
        header['start'], header['end'], len(rows), 'y' if len(rows) == 1 else 'ies')
    return form_view.render_form(form_rel, data, title, ' &middot; '.join(acts),
                                 print_now=request.args.get('print') == '1')


@app.route('/manager/ics309.csv')
@login_required
def manager_ics309_csv():
    """The same ICS-309 as a spreadsheet file."""
    pat_pickup.run_pass()
    header, rows = _ics309_request()
    name = 'ICS309_%s_%s.csv' % (re.sub(r'[^A-Za-z0-9]', '', header['station']) or 'station',
                                 re.sub(r'[^0-9]', '', header['start']))
    return Response(ics309.to_csv(header, rows), mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="%s"' % name})


@app.route('/logout')
def logout():
    """Handle user logout"""
    session.clear()
    flash('You have been logged out', 'info')
    return redirect(url_for('index'))

_FORM_NAV = ('<div id="kj6ttn-form-nav" style="font:15px/1.4 system-ui,-apple-system,Segoe UI,Arial,sans-serif;'
             'background:#1f3a5f;color:#fff;padding:8px 12px;margin:0 0 8px 0;display:flex;gap:18px;'
             'flex-wrap:wrap;align-items:center">'
             '<a href="%s" onclick="return confirm(\'Leave this form? Nothing you have typed is sent yet.\')" '
             'style="color:#fff;text-decoration:underline">&larr; All forms</a>'
             '<a href="%s" onclick="return confirm(\'Leave this form? Nothing you have typed is sent yet.\')" '
             'style="color:#fff;text-decoration:underline">Website</a></div>')


def _add_form_nav(page: str, forms_url: str, site_url: str) -> str:
    """Put the back bar first in the form's <body> (or in front of the page if it has no body tag)."""
    bar = _FORM_NAV % (html_escape(forms_url, quote=True), html_escape(site_url, quote=True))
    if re.search(r'<body[^>]*>', page, flags=re.IGNORECASE):
        return re.sub(r'(<body[^>]*>)', lambda m: m.group(1) + bar, page, count=1, flags=re.IGNORECASE)
    return bar + page


@app.route('/form/<path:form_path>')
def show_form(form_path):
    """Serve an HTML form with action replaced to point to our server"""
    if _is_viewer_form_path(form_path):
        flash('Viewer forms are not supported by this server. Please use the Initial form.', 'error')
        return redirect(url_for('index'))

    # 2026-10-19: only files inside the forms library (no ../ out of it).
    rel = form_view._safe_rel(form_path)
    if not rel:
        abort(404)
    full_path = os.path.join(app.config['STANDARD_FORMS_PATH'], rel)

    try:
        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            html_content = f.read()

        submit_url = url_for('submit_form')
        
        # Replace various form action patterns with our submit endpoint
        # Handle multiple possible action formats
        action_patterns = [
            r'action="http://\{FormServer\}:\{FormPort\}"',
            r'action="http://FormServer:FormPort"',
            r'action="\{FormServer\}:\{FormPort\}"',
            r'action="FormServer:FormPort"'
        ]
        
        for pattern in action_patterns:
            html_content = re.sub(
                pattern,
                f'action="{submit_url}"',
                html_content,
                flags=re.IGNORECASE
            )
        
        # Add action attribute to forms that don't have one
        html_content = re.sub(
            r'<form(?![^>]*action=)([^>]*)>',
            rf'<form\1 action="{submit_url}">',
            html_content,
            flags=re.IGNORECASE
        )
        
        # Ensure method is POST for forms that don't specify method
        html_content = re.sub(
            r'<form(?![^>]*method=)([^>]*)>',
            r'<form method="POST"\1>',
            html_content,
            flags=re.IGNORECASE
        )
        # 24 Nov 2026 (security read M5): the page's safety code inside every form (csrf_guard.py).
        _field = str(csrf_guard.csrf_field())
        html_content = re.sub(r'(<form\b[^>]*>)', lambda m: m.group(1) + _field, html_content, flags=re.IGNORECASE)

        # Replace {MsgSender} placeholder with configured default sender
        # and remove readonly from MsgSender inputs so the operator can edit.
        default_sender = pat_sender()
        html_content = html_content.replace('{MsgSender}', default_sender)
        html_content = re.sub(
            r'(<input[^>]*\bname=["\']MsgSender["\'][^>]*?)\s*readonly(?:=["\']readonly["\'])?\s*',
            r'\1 ',
            html_content,
            flags=re.IGNORECASE,
        )
        html_content = re.sub(
            r'(<input[^>]*\bid=["\']MsgSender["\'][^>]*?)\s*readonly(?:=["\']readonly["\'])?\s*',
            r'\1 ',
            html_content,
            flags=re.IGNORECASE,
        )
        default_to = app.config.get('PAT_DEFAULT_TO', 'FORMSSERVER')
        html_content = html_content.replace('{MsgTo}', default_to)
        html_content = re.sub(
            r'(<input[^>]*\bname=["\']MsgTo["\'][^>]*\bvalue=)["\'][^"\']*["\']',
            rf'\1"{default_to}"',
            html_content,
            flags=re.IGNORECASE,
        )
        html_content = re.sub(
            r'(<input(?=[^>]*\bname=["\']MsgTo["\'])(?![^>]*\bvalue=)[^>]*)(/?>)',
            rf'\1 value="{default_to}"\2',
            html_content,
            flags=re.IGNORECASE,
        )
        
        # Inject JavaScript to intercept saveTextAsFile and form submit, and send to server
        script_root = request.script_root or ''
        inject_script = '''
<script>
const basePath = ''' + json.dumps(script_root) + ''';

function _winlinkReadElementText(el) {
    if (!el) return '';
    if (typeof el.value === 'string') return el.value;
    if (typeof el.textContent === 'string') return el.textContent;
    return '';
}

function _winlinkLooksLikeJson(txt) {
    const t = (txt || '').trim();
    if (!t) return false;
    if (t.startsWith('<var') || t.startsWith('<VAR')) return false;
    return t.startsWith('{') || t.startsWith('[');
}

function _winlinkGetJsonSnapshot(formEl) {
    let content = '';

    // Most Winlink forms populate a hidden field/element called parseme.
    const parseEl = document.getElementById('parseme');
    content = _winlinkReadElementText(parseEl) || '';

    // Some forms require calling createjson() first, and write to attached_text.
    if (!_winlinkLooksLikeJson(content) && typeof window.createjson === 'function') {
        try {
            window.createjson();
        } catch (e) {
            // ignore
        }
        const attachedEl = document.getElementById('attached_text');
        const attached = _winlinkReadElementText(attachedEl) || '';
        if (_winlinkLooksLikeJson(attached)) {
            content = attached;
        }
    }

    // As a last resort, try to build parseme from form fields.
    if (!_winlinkLooksLikeJson(content) && typeof window.formDataToObject === 'function') {
        try {
            const mf = document.getElementById('myform') || formEl;
            window.formDataToObject(mf);
        } catch (e) {
            // ignore
        }
        content = _winlinkReadElementText(parseEl) || content;
    }

    return (content || '').trim();
}

// Override saveTextAsFile to send to server instead of downloading
document.addEventListener('DOMContentLoaded', function() {
    console.log('Winlink Forms: Injecting save override...');
    
    // Function to override saveFunctions
    function overrideSaveFunctions() {
        if (typeof window.saveTextAsFile === 'function') {
            console.log('Winlink Forms: Found saveTextAsFile, overriding...');
            const originalSaveTextAsFile = window.saveTextAsFile;
            window.saveTextAsFile = function(fileNameToSaveAs, textToWrite) {
                console.log('Winlink Forms: saveTextAsFile called, sending to server...');
                // Get the text content that would be saved
                const textContent = (textToWrite && String(textToWrite)) || _winlinkGetJsonSnapshot(document.getElementById('myform') || document.querySelector('form'));
                const fileName = fileNameToSaveAs || prompt("Enter filename:", "form_data_" + new Date().toISOString().slice(0,19).replace(/:/g, '-') + ".txt");
                
                if (!fileName) return;
                
                // Send to server using relative URL
                fetch(basePath + '/save_text', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        filename: fileName,
                        content: textContent,
                        form_name: window.location.pathname
                    })
                })
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        // 2026-10-24 (street fair): plain words for the person filling in the form.  A failed hand-off is
                        // retried every minute and shows on Waiting to Send, so it is not their problem and not a failure.
                        let msg = 'Your form is saved (' + data.filename + ').';
                        if (data.pat) {
                            msg += data.pat.success
                                ? '\\n\\nIt is in the radio outbox (to ' + data.pat.to + '). A radio operator will send it.'
                                : '\\n\\nIt is waiting to go into the radio outbox; the server keeps trying every minute and the radio '
                                  + 'operator can see it. You do not need to send it again.';
                        }
                        alert(msg);
                        // Redirect back to forms list
                        window.location.href = basePath + '/';
                    } else {
                        alert('Error saving form: ' + data.error);
                    }
                })
                .catch(error => {
                    console.error('Error:', error);
                    alert('NOT SAVED: the server did not take this form, and nothing was sent. What you typed is still on this page. Please tell the radio operator.');
                });
            };
        } else {
            console.log('Winlink Forms: saveTextAsFile not found, will retry...');
        }
        
        // Override SaveData function if it exists
        if (typeof window.SaveData === 'function') {
            console.log('Winlink Forms: Found SaveData, overriding...');
            window.SaveData = function() {
                console.log('Winlink Forms: SaveData called');
                // Call formDataToObject to populate parseme field
                if (typeof window.formDataToObject === 'function') {
                    window.formDataToObject(document.getElementById('myform'));
                }
                // Then call our overridden saveTextAsFile
                window.saveTextAsFile();
            };
        } else {
            console.log('Winlink Forms: SaveData not found');
        }

        // Intercept standard form submit and persist the Winlink JSON snapshot (same as older "Save Check-in Data" format).
        const formEl = document.querySelector('form');
        if (formEl && !formEl.__winlinkInterceptInstalled) {
            formEl.__winlinkInterceptInstalled = true;
            formEl.addEventListener('submit', function(e) {
                try {
                    const content = _winlinkGetJsonSnapshot(formEl);

                    if (!content) return;

                    e.preventDefault();

                    const defaultName = (window.location.pathname.split('/').pop() || 'checkin').replace(/\\.html?$/i, '');
                    const fileName = defaultName + '-' + new Date().toISOString().slice(0,19).replace(/:/g, '-') + '.txt';

                    fetch(basePath + '/save_text', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({
                            filename: fileName,
                            content: content,
                            form_name: window.location.pathname
                        })
                    })
                    .then(response => response.json())
                    .then(data => {
                        if (data && data.success) {
                            // 2026-10-24 (street fair): plain words for the person filling in the form.  A failed hand-off is
                            // retried every minute and shows on Waiting to Send, so it is not their problem and not a failure.
                            let msg = 'Your form is saved (' + data.filename + ').';
                            if (data.pat) {
                                msg += data.pat.success
                                    ? '\\n\\nIt is in the radio outbox (to ' + data.pat.to + '). A radio operator will send it.'
                                    : '\\n\\nIt is waiting to go into the radio outbox; the server keeps trying every minute and the radio '
                                      + 'operator can see it. You do not need to send it again.';
                            }
                            alert(msg);
                            window.location.href = basePath + '/';
                        } else {
                            alert('Error saving form: ' + (data && data.error ? data.error : 'unknown error'));
                        }
                    })
                    .catch(error => {
                        console.error('Error:', error);
                        alert('NOT SAVED: the server did not take this form, and nothing was sent. What you typed is still on this page. Please tell the radio operator.');
                    });
                } catch (err) {
                    console.error('Submit intercept error:', err);
                }
            }, false);
        }
    }
    
    // Try immediately
    overrideSaveFunctions();
    
    // Also try after a short delay in case scripts load later
    setTimeout(overrideSaveFunctions, 500);
    setTimeout(overrideSaveFunctions, 2000);
});
</script>
</body>'''
        
        # Insert our script before the closing body tag
        # 27 Dec 2026: with the page's safety code, or the server refuses the Save and Submit (csrf_guard.py)
        html_content = html_content.replace('</body>', csrf_guard.page_scripts() + inject_script)

        # 2026-10-23 (fair testing): a way back from a form.  The Winlink forms are served as they come,
        # so there was no link back except the browser's Back button.  A slim bar at the top; it asks first,
        # because leaving loses what was typed.
        html_content = _add_form_nav(html_content, url_for('index'), (request.script_root or '').rsplit('/forms', 1)[0] + '/')
        
        return Response(html_content, mimetype='text/html')
        
    except FileNotFoundError:
        flash('Form not found', 'error')
        return redirect(url_for('index'))
    except Exception as e:
        flash(f'Error reading form: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/save_text', methods=['POST'])
def save_text_file():
    """Save text file generated by Winlink form JavaScript"""
    try:
        data = request.get_json()
        
        if not data or 'content' not in data or 'filename' not in data:
            return jsonify({'success': False, 'error': 'Missing content or filename'}), 400
        
        content = csrf_guard.without_token(data['content'])
        filename = data['filename']
        form_name = data.get('form_name', 'unknown_form')

        content_stripped = (content or '').strip()
        if content_stripped.lower().startswith('<var'):
            return jsonify({'success': False, 'error': 'Form content was not generated (placeholder received). Please use the form Save/Submit again.'}), 400
        
        # Sanitize filename
        filename = secure_filename(filename)
        if not filename.endswith('.txt'):
            filename += '.txt'
        
        # Extract clean form name from path (remove .html extension and path separators)
        clean_form_name = os.path.splitext(os.path.basename(form_name))[0]
        
        # Create filename with form name first, then timestamp
        # 2026-10-24 (street fair): the station's local time, not the container's UTC (a form filed at
        # 08:13 was named 03:13pm).  Same time zone as the Shelter Feed (UPDATES_TIMEZONE).
        timestamp = updates_feed._now_local().strftime('%m-%d-%Y-%I:%M%p')
        # Convert 24-hour format to 12-hour with AM/PM and lowercase
        timestamp = timestamp.lower().replace('am', 'am').replace('pm', 'pm')
        
        # Format: FormName-MM-DD-YYYY-HH:MMampm.txt
        filename = f"{clean_form_name}-{timestamp}.txt"
        
        # Save file.  Never over another form saved in the same minute, and say
        # so plainly if it cannot be saved at all (2026-10-17).
        stem = filename[:-4]
        file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], filename)
        for attempt in range(2, 102):
            try:
                f = open(file_path, 'x', encoding='utf-8')
            except FileExistsError:
                filename = '%s-%d.txt' % (stem, attempt)
                file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], filename)
                continue
            except OSError as e:
                disk_guard.note_failure('agency', str(e), form=clean_form_name)
                return jsonify({'success': False, 'error': 'NOT SAVED: the server could not save this form '
                                '(%s). Nothing was sent. Please tell the radio operator.' % e}), 507
            try:
                with f:
                    f.write(content)
            except OSError as e:
                try:
                    os.remove(file_path)      # ours, half written
                except OSError:
                    pass
                disk_guard.note_failure('agency', str(e), form=clean_form_name)
                return jsonify({'success': False, 'error': 'NOT SAVED: the server could not save this form '
                                '(%s). Nothing was sent. Please tell the radio operator.' % e}), 507
            break

        # 2026-10-25 (usbcopy): a message number from the same counter as the public messages, so every
        # message this station handles is numbered, and the numbers check and the USB copy account for it.
        # The form's own content is not changed: the number is kept beside it (log, submission log, stick).
        agency_seq = None
        try:
            agency_seq = rri_batch._store().next_seq()
        except Exception:
            app.logger.exception('could not give served-agency form %s a message number', filename)

        pat_result = None
        # Not to Pat while the USB hand-off is on: the stick takes it (no double send).
        # 30 Oct 2026 : USB-stick-only Pi kit: never to Pat (kit_kind), the stick takes it.
        if kit_kind.pat_send_on_save(app.config) and not handoff_view.skip_pat():
            to_addr = app.config.get('PAT_DEFAULT_TO', 'FORMSSERVER')
            subject = _subject_from_saved_content(content)
            print(f"[PAT] === Starting pat integration ===")
            print(f"[PAT] to={to_addr}, subject={subject!r}")

            # Preferred: Create a *real* Winlink form message through pat's forms pipeline.
            pat_ok = False
            pat_resp = ''
            try:
                parsed = json.loads(content)
                # Convert JSON snapshot keys to HTML form submission keys.
                # pat lowercases keys on ingest, so we can send as-is.
                form_fields = {str(k): '' if v is None else str(v) for k, v in parsed.items()}

                # Inject default sender if not already provided by the form
                cfg_sender = pat_sender()
                if cfg_sender and not form_fields.get('MsgSender'):
                    form_fields['MsgSender'] = cfg_sender
                # 27 Dec 2026: the form's own To stays as the person typed it.  Only the envelope is addressed to
                # the radio operator's pickup address (to_addr, step 3); writing it here too lost the real one.
                if not (form_fields.get('MsgTo') or '').strip():
                    form_fields['MsgTo'] = to_addr
                print(f"[PAT] MsgSender={form_fields.get('MsgSender', '<missing>')}")
                print(f"[PAT] form_fields keys: {sorted(form_fields.keys())}")

                # Some templates (e.g. USGS DYFI) use <var parseme> in their
                # Msg body and expect the entire JSON blob as a single string.
                # The form's formDataToObject() explicitly skips the parseme
                # field when building the JSON, so it won't be in parsed.
                # We must add it so pat can substitute <var parseme>.
                if 'parseme' not in form_fields:
                    form_fields['parseme'] = content

                # Identify which Standard_Forms HTML form was used.
                form_rel = ''
                if isinstance(form_name, str) and form_name:
                    # form_name is a URL path like /form/General%20Forms/Winlink_Check_In_Initial.html
                    # We only need the relative file part.
                    form_rel = form_name.split('/form/', 1)[-1]
                    form_rel = urllib.parse.unquote(form_rel)
                print(f"[PAT] form_name={form_name!r} -> form_rel={form_rel!r}")

                template_rel = _find_template_for_form(app.config['STANDARD_FORMS_PATH'], form_rel)
                print(f"[PAT] template_rel={template_rel!r}")
                if template_rel:
                    fi = str(uuid.uuid4().int % 1000000000)
                    print(f"[PAT] Step 1: POST form data to pat (forminstance={fi})")
                    ok1, resp1 = _pat_post_form_submission(
                        template_rel_path=template_rel,
                        form_fields=form_fields,
                        forminstance=fi,
                    )
                    print(f"[PAT] Step 1 result: ok={ok1}, resp={(resp1[:200] if resp1 else '<empty>')!r}")
                    if ok1:
                        print(f"[PAT] Step 2: GET built message from pat")
                        ok2, built = _pat_get_built_form_message(forminstance=fi)
                        print(f"[PAT] Step 2 result: ok={ok2}, built_type={type(built).__name__}")
                        if ok2 and isinstance(built, dict):
                            print(f"[PAT] Built message keys: {list(built.keys())}")
                            msg_subject = built.get('msg_subject') or subject
                            msg_body = built.get('msg_body') or '<No message body>'
                            print(f"[PAT] msg_subject={msg_subject!r}")
                            print(f"[PAT] msg_body length={len(msg_body)}")
                            print(f"[PAT] Step 3: POST to pat outbox (with forminstance cookie for XML attachment)")
                            ok3, resp3 = _post_to_pat_outbox_from_form(
                                to_addr=to_addr,
                                forminstance=fi,
                                subject=msg_subject,
                                body=msg_body,
                            )
                            print(f"[PAT] Step 3 result: ok={ok3}, resp={(resp3[:200] if resp3 else '<empty>')!r}")
                            pat_ok = bool(ok3)
                            pat_resp = resp3
                            subject = msg_subject
                        else:
                            pat_ok = False
                            pat_resp = built if isinstance(built, str) else 'failed to fetch built message from pat'
                            print(f"[PAT] Step 2 FAILED: {pat_resp!r}")
                    else:
                        pat_ok = False
                        pat_resp = resp1
                        print(f"[PAT] Step 1 FAILED: {pat_resp!r}")
                else:
                    pat_ok = False
                    pat_resp = 'could not find Standard_Forms .txt template for this form'
                    print(f"[PAT] FAILED: {pat_resp}")
            except Exception as e:
                pat_ok = False
                pat_resp = str(e)
                print(f"[PAT] EXCEPTION: {pat_resp}")
            print(f"[PAT] === Final result: ok={pat_ok} ===")

            pat_result = {
                'success': bool(pat_ok),
                'response': pat_resp,
                'to': to_addr,
                'subject': subject,
            }

        if app.config.get('SAVE_SUBMISSION_LOG', True):
            submission_log = {
                'filename': filename,
                'form_name': form_name,
                'timestamp': datetime.now().isoformat(),
                'size': len(content),
                'seq': agency_seq,
                # Who filed it (served-agency sign-in, 2026-10-18).
                'sender': agency_login.sender(),
                # From which device and network (2026-10-19); kept here, never sent.
                'submitted_from': device_info.capture(request, os.path.join(manager_settings.data_folder(), 'captive')),
            }
 
            # One per saved file (two forms saved in the same minute used to share one).
            log_filename = f"submission_log_{os.path.splitext(filename)[0]}.json"
            log_path = os.path.join(app.config['SUBMISSION_RECORDS_FOLDER'], log_filename)
            try:
                with open(log_path, 'w', encoding='utf-8') as f:
                    json.dump(submission_log, f, indent=2)
            except OSError:
                # The form itself is saved; only the note of which form it came from is not.
                app.logger.exception('could not write the submission log for %s', filename)

        # Into the message log with who filed it (2026-10-18): Manager and ICS-309.
        try:
            _who = agency_login.sender()
            try:
                _dev = device_info.capture(request, os.path.join(manager_settings.data_folder(), 'captive'))
            except Exception:
                _dev = {}
            message_log.append('agency_saved', file=filename, form=clean_form_name, seq=agency_seq,
                               sender=agency_login.sender_text(_who), agency=_who.get('agency', ''),
                               from_device=_dev,
                               pat='posted' if (pat_result or {}).get('success') else
                               ('failed' if pat_result else ''))
        except Exception:
            app.logger.exception('could not log the served-agency form %s', filename)
        try:
            agency_queue.after_save(filename, pat_result)
        except Exception:
            app.logger.exception('could not note Pat\'s copy of %s; the next pass checks it', filename)
        try:
            usb_copy.capture_agency(filename)      # 2026-10-25: copied to the USB copy stick (the helper writes it)
        except Exception:
            app.logger.exception('could not put %s in the USB copy; the next pass does it', filename)

        return jsonify({
            'success': True,
            'seq': agency_seq,
            'filename': filename,
            'message': f'File saved as {filename}',
            'pat': pat_result,
        })
        
    except Exception as e:
        disk_guard.note_failure('agency', str(e))
        return jsonify({
            'success': False,
            'error': 'NOT SAVED: %s. Please tell the radio operator.' % e
        }), 500

@app.route('/submit', methods=['POST'])
def submit_form():
    """Handle form submission from Winlink forms"""
    print(f"Submit route called with method: {request.method}")
    print(f"Form data keys: {list(request.form.keys())}")
    print(f"Files: {list(request.files.keys())}")
    
    try:
        # Get all form data
        form_data = request.form.to_dict()
        
        # Get the form name from referer or template version
        form_name = 'unknown_form'
        if 'Templateversion' in form_data:
            form_name = form_data['Templateversion']
        elif request.referrer:
            # Extract form name from URL
            import urllib.parse
            parsed = urllib.parse.urlparse(request.referrer)
            if '/form/' in parsed.path:
                form_path = parsed.path.split('/form/')[-1]
                # Get just the filename without directory structure
                form_name = os.path.basename(form_path)
                # Remove .html extension and clean up the name
                form_name = os.path.splitext(form_name)[0]
        
        # Create submission record
        submission = {
            'form_name': form_name,
            'form_data': form_data,
            'timestamp': datetime.now().isoformat(),
            'files': {}
        }
        
        # Handle any uploaded files
        if request.files:
            for key, file in request.files.items():
                if file.filename:
                    filename = secure_filename(file.filename)
                    file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], filename)
                    file.save(file_path)
                    submission['files'][key] = filename
        
        # Save submission as JSON
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        safe_form_name = secure_filename(form_name.replace(' ', '_').replace('/', '_'))
        submission_filename = f"{timestamp}_{safe_form_name}.json"
        submission_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], submission_filename)
        
        with open(submission_path, 'w', encoding='utf-8') as f:
            json.dump(submission, f, indent=2, ensure_ascii=False)
        
        flash(f'Form submitted successfully! Saved as {submission_filename}', 'success')
        
        # Return a proper success page
        return render_template('submission_success.html', 
                             submission_id=submission_filename,
                             form_name=form_name)
        
    except Exception as e:
        flash(f'Error submitting form: {str(e)}', 'error')
        return render_template('submission_error.html', 
                             error_message=str(e)), 500

@app.route('/download/<filename>', methods=['GET', 'POST'])
@login_required
def download_file(filename):
    """Download a saved text file and move it to submissions.

    24 Nov 2026 (security read M5): this changes data (the file leaves the outbox), so it only happens on a POST
    from the page's own button.  A plain link (an old bookmark, or a link in an email) shows a page asking first."""
    # Waiting forms keep names like "ICS213_Initial-11-24-2026-03:17am.txt", so only folder tricks are refused.
    if not filename or filename in ('.', '..') or '/' in filename or '\\' in filename or '\x00' in filename:
        flash('Invalid filename', 'error')
        return redirect(url_for('list_files'))
    if request.method != 'POST':
        return render_template('download_confirm.html', filename=filename,
                               action=url_for('download_file', filename=filename),
                               what='this form (it is taken out of the Winlink outbox)')
    file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], filename)
    if not os.path.exists(file_path):
        flash('File not found', 'error')
        return redirect(url_for('list_files'))
    
    # Get user ID (for now, use session ID or a simple identifier)
    user_id = session.get('user_id', f"user_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
    
    # Read file content before moving
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Create submission record for downloaded file
    submission = {
        'form_name': os.path.splitext(filename)[0],  # Use filename as form name
        'form_data': {'content': content},
        'timestamp': datetime.now().isoformat(),
        'downloaded_by': user_id,
        'downloaded_login': session.get('username', ''),
        'original_filename': filename,
        'files': {}
    }
    
    # Save submission as JSON
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    submission_filename = f"{timestamp}_downloaded_{secure_filename(filename.replace('.txt', ''))}.json"
    submission_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], submission_filename)
    
    with open(submission_path, 'w', encoding='utf-8') as f:
        json.dump(submission, f, indent=2, ensure_ascii=False)
    
    # Delete original file after creating submission record
    os.remove(file_path)
    try:   # 2026-10-25 (usbcopy): logged, so the numbers check and the USB copy see it went out by hand
        message_log.append('agency_downloaded', file=filename, who=session.get('username', '') or 'an operator')
    except Exception:
        app.logger.exception('could not log the download of %s', filename)
    
    flash(f'File downloaded and moved to submissions as {submission_filename}', 'success')
    
    # Return file content for download
    return Response(
        content,
        mimetype='text/plain',
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.route('/download_saved/<filename>')
@login_required
def download_saved_file(filename):
    """Download a saved file (.json or .txt) without mutating server state."""
    safe_name = secure_filename(filename)
    if safe_name != filename:
        flash('Invalid filename', 'error')
        return redirect(url_for('list_files'))

    file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], safe_name)
    if not os.path.exists(file_path):
        flash('File not found', 'error')
        return redirect(url_for('list_files'))

    return send_from_directory(app.config['SUBMISSIONS_FOLDER'], safe_name, as_attachment=True)

@app.route('/download_all', methods=['GET', 'POST'])
@login_required
def download_all():
    """Download all .txt files as a zip file (24 Nov 2026: a POST from the page's button; a link asks first)"""
    if request.method != 'POST':
        return render_template('download_confirm.html', filename='',
                               action=url_for('download_all'),
                               what='every waiting form as one zip file (they are taken out of the Winlink outbox)')
    files = []
    for filename in os.listdir(app.config['SUBMISSIONS_FOLDER']):
        if filename.endswith('.txt'):
            files.append(filename)
    
    if not files:
        flash('No files to download', 'warning')
        return redirect(url_for('list_files'))
    
    # Create zip file in memory
    zip_buffer = io.BytesIO()
    user_id = session.get('user_id', f"user_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
    
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        for filename in files:
            file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], filename)
            if os.path.exists(file_path):
                # Add to zip
                zip_file.write(file_path, filename)

                # Preserve current behavior for .txt: create a JSON submission record and delete the .txt.
                if filename.endswith('.txt'):
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()

                    submission = {
                        'form_name': os.path.splitext(filename)[0],
                        'form_data': {'content': content},
                        'timestamp': datetime.now().isoformat(),
                        'downloaded_by': user_id,
                        'downloaded_login': session.get('username', ''),
                        'original_filename': filename,
                        'files': {}
                    }

                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    submission_filename = f"{timestamp}_downloaded_{secure_filename(filename.replace('.txt', ''))}.json"
                    submission_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], submission_filename)

                    with open(submission_path, 'w', encoding='utf-8') as f:
                        json.dump(submission, f, indent=2, ensure_ascii=False)

                    os.remove(file_path)
    
    zip_buffer.seek(0)
    
    flash(f'Downloaded {len(files)} files and moved to submissions', 'success')
    
    return send_file(
        zip_buffer,
        mimetype='application/zip',
        as_attachment=True,
        download_name='messages.zip',
        max_age=0,
    )

@app.route('/download_selected', methods=['POST'])
@login_required
def download_selected():
    """Download selected files as a zip file"""
    filenames = request.form.getlist('filenames')
    
    if not filenames:
        flash('No files selected', 'warning')
        return redirect(url_for('list_files'))
    
    # Filter to only .txt files that exist
    valid_files = []
    for filename in filenames:
        file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], filename)
        if filename.endswith('.txt') and os.path.exists(file_path):
            valid_files.append(filename)
    
    if not valid_files:
        flash('No valid files selected', 'warning')
        return redirect(url_for('list_files'))
    
    # Create zip file in memory
    zip_buffer = io.BytesIO()
    user_id = session.get('user_id', f"user_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
    
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        for filename in valid_files:
            file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], filename)

            # Add to zip
            zip_file.write(file_path, filename)

            # Preserve current behavior for .txt: create a JSON submission record and delete the .txt.
            if filename.endswith('.txt'):
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()

                submission = {
                    'form_name': os.path.splitext(filename)[0],
                    'form_data': {'content': content},
                    'timestamp': datetime.now().isoformat(),
                    'downloaded_by': user_id,
                    'downloaded_login': session.get('username', ''),
                    'original_filename': filename,
                    'files': {}
                }

                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                submission_filename = f"{timestamp}_downloaded_{secure_filename(filename.replace('.txt', ''))}.json"
                submission_path = os.path.join(app.config['SUBMISSION_RECORDS_FOLDER'], submission_filename)

                with open(submission_path, 'w', encoding='utf-8') as f:
                    json.dump(submission, f, indent=2, ensure_ascii=False)

                os.remove(file_path)
    
    zip_buffer.seek(0)
    
    flash(f'Downloaded {len(valid_files)} selected files and moved to submissions', 'success')
    
    return send_file(
        zip_buffer,
        mimetype='application/zip',
        as_attachment=True,
        download_name='selected_messages.zip',
        max_age=0,
    )

@app.route('/submissions')
@admin_required
def list_submissions():
    """List all submitted forms"""
    submissions = []
    for filename in os.listdir(app.config['SUBMISSION_RECORDS_FOLDER']):
        if filename.endswith('.json') and not filename.startswith('submission_log_'):
            file_path = os.path.join(app.config['SUBMISSION_RECORDS_FOLDER'], filename)
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            submissions.append({
                'filename': filename,
                'form_name': data.get('form_name', 'Unknown'),
                'timestamp': data.get('timestamp', 'Unknown')
            })
    
    submissions.sort(key=lambda x: x['timestamp'], reverse=True)
    return render_template('submissions.html', submissions=submissions)

@app.route('/submission/<filename>')
@admin_required
def view_submission(filename):
    """View a specific submission"""
    file_path = os.path.join(app.config['SUBMISSION_RECORDS_FOLDER'], filename)
    if not os.path.exists(file_path):
        flash('Submission not found', 'error')
        return redirect(url_for('list_submissions'))
    
    with open(file_path, 'r', encoding='utf-8') as f:
        submission_data = json.load(f)
    
    # Opened from the Manager's Waiting to Send tab, "Back" returns there;
    # otherwise it returns to the list of all submissions.
    if request.args.get('from') in ('waiting', 'public'):
        back = {'url': url_for('manager', tab='waiting'), 'label': 'Back to Waiting to Send'}
    else:
        back = {'url': url_for('list_submissions'), 'label': 'Back to All Submissions'}
    return render_template('view_submission.html',
                         filename=filename,
                         submission=submission_data,
                         back=back)

@app.route('/files')
@login_required
def list_files():
    """List all saved files (both .txt and .json)"""
    files = []
    for filename in os.listdir(app.config['SUBMISSIONS_FOLDER']):
        if not filename.endswith('.txt'):
            continue
        file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], filename)
        stat = os.stat(file_path)
        files.append({
            'filename': filename,
            'size': stat.st_size,
            'modified': datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),
            'type': 'text'
        })
    
    files.sort(key=lambda x: x['modified'], reverse=True)
    return render_template('files.html', files=files)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
