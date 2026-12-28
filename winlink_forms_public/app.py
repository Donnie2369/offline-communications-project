from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, send_file, Response, jsonify, session
import os
import json
from werkzeug.utils import secure_filename
from datetime import datetime
import re
from werkzeug.middleware.proxy_fix import ProxyFix
import zipfile
import io
from functools import wraps
import tempfile
import urllib.request
import urllib.error
import urllib.parse
import uuid
from typing import Optional, Union, Tuple, List, Dict

app = Flask(__name__)
# 2026-10-19 (repository clean-up): no secrets in the code. Everything comes from the .env file
# (see .env.example); the app will not start without SECRET_KEY, and a role with no password cannot log in.
app.secret_key = os.getenv('SECRET_KEY', '')
# 2026-10-19: login cookie over https only.
app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', '1') != '0'
app.config['SESSION_COOKIE_HTTPONLY'] = True
if not app.secret_key:
    raise RuntimeError('SECRET_KEY is not set (put it in winlink_forms/.env)')

ADMIN_USERNAME = os.getenv('ADMIN_USERNAME', 'admin')
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', '')

OPERATOR_USERNAME = os.getenv('OPERATOR_USERNAME', 'operator')
OPERATOR_PASSWORD = os.getenv('OPERATOR_PASSWORD', '')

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

app.config['STANDARD_FORMS_PATH'] = STANDARD_FORMS_PATH
app.config['SUBMISSIONS_FOLDER'] = SUBMISSIONS_FOLDER
app.config['SUBMISSION_RECORDS_FOLDER'] = SUBMISSION_RECORDS_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['SAVE_SUBMISSION_LOG'] = SAVE_SUBMISSION_LOG
app.config['PAT_BASE_URL'] = PAT_BASE_URL
app.config['PAT_DEFAULT_TO'] = PAT_DEFAULT_TO
app.config['PAT_SEND_ON_SAVE'] = PAT_SEND_ON_SAVE
app.config['PAT_DEFAULT_SENDER'] = PAT_DEFAULT_SENDER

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

# Form visibility config
FORMS_CONFIG_PATH = os.getenv('FORMS_CONFIG_PATH', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'forms_config.json'))

def _load_forms_config() -> dict:
    """Load forms visibility config from JSON file."""
    try:
        with open(FORMS_CONFIG_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _save_forms_config(config: dict) -> None:
    """Save forms visibility config to JSON file."""
    with open(FORMS_CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, sort_keys=True)

# Ensure submissions directory exists
os.makedirs(app.config['SUBMISSIONS_FOLDER'], exist_ok=True)
os.makedirs(app.config['SUBMISSION_RECORDS_FOLDER'], exist_ok=True)
# 2026-12-22 (security): keep records owner-only and the submission folders not world-writable (as in the
# main forms app); self-heals on upgrade. See records_perms.py.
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

@app.route('/')
def index():
    """List all available supported forms"""
    forms = find_supported_forms()
    # Filter to only enabled forms (if config exists)
    config = _load_forms_config()
    enabled_forms = config.get('enabled_forms')
    if enabled_forms is not None:
        forms = [f for f in forms if f['path'] in enabled_forms]
    q = (request.args.get('q') or '').strip()
    if q:
        q_cf = q.casefold()
        forms = [
            f for f in forms
            if q_cf in (f.get('display_name') or '').casefold()
            or q_cf in (f.get('name') or '').casefold()
            or q_cf in (f.get('path') or '').casefold()
        ]
    return render_template('index.html', forms=forms, q=q)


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
        return redirect(url_for('manage_forms'))

    all_forms = find_supported_forms()
    config = _load_forms_config()
    enabled_forms = config.get('enabled_forms')  # None means "show all"
    return render_template('manage_forms.html', forms=all_forms, enabled_forms=enabled_forms)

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
            return redirect(url_for('index'))

        if current not in {'missing', 'unknown'} and newest_version not in {'unknown'} and not _is_newer_version(current, newest_version):
            flash(f'Standard Forms already up to date (ver {current})', 'success')
            return redirect(url_for('index'))

        zip_bytes = _download_zip(archive_url)

        import shutil

        with tempfile.TemporaryDirectory(prefix='standard_forms_') as tmpdir:
            _extract_zip_bytes(zip_bytes, tmpdir)
            os.makedirs(app.config['STANDARD_FORMS_PATH'], exist_ok=True)

            for name in os.listdir(tmpdir):
                src = os.path.join(tmpdir, name)
                dst = os.path.join(app.config['STANDARD_FORMS_PATH'], name)

                if os.path.isdir(src):
                    if os.path.exists(dst):
                        shutil.rmtree(dst)
                    shutil.move(src, dst)
                else:
                    if os.path.exists(dst):
                        os.remove(dst)
                    # shutil.move handles cross-device moves (falls back to copy+delete)
                    shutil.move(src, dst)

        updated_to = _read_standard_forms_version(app.config['STANDARD_FORMS_PATH'])
        flash(f'Standard Forms updated to ver {updated_to}', 'success')
        return redirect(url_for('index'))
    except urllib.error.URLError as e:
        flash(f'Failed to download Standard Forms: {str(e)}', 'error')
        return redirect(url_for('index'))
    except Exception as e:
        flash(f'Error updating Standard Forms: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Handle user login"""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        role = None
        if ADMIN_PASSWORD and username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            role = 'admin'
        elif OPERATOR_PASSWORD and username == OPERATOR_USERNAME and password == OPERATOR_PASSWORD:
            role = 'operator'

        if role:
            session['logged_in'] = True
            session['username'] = username
            session['role'] = role
            flash('Login successful!', 'success')
            
            # Redirect to next page if specified, otherwise to index
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password', 'error')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    """Handle user logout"""
    session.clear()
    flash('You have been logged out', 'info')
    return redirect(url_for('index'))

@app.route('/form/<path:form_path>')
def show_form(form_path):
    """Serve an HTML form with action replaced to point to our server"""
    if _is_viewer_form_path(form_path):
        flash('Viewer forms are not supported by this server. Please use the Initial form.', 'error')
        return redirect(url_for('index'))

    full_path = os.path.join(app.config['STANDARD_FORMS_PATH'], form_path)
    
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

        # Replace {MsgSender} placeholder with configured default sender
        # and remove readonly from MsgSender inputs so the operator can edit.
        default_sender = app.config.get('PAT_DEFAULT_SENDER', '')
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
                        let msg = 'Form saved as: ' + data.filename;
                        if (data.pat) {
                            msg += data.pat.success
                                ? '\\n\\nPat: Message posted to outbox (to=' + data.pat.to + ', subj=' + data.pat.subject + ')'
                                : '\\n\\nPat FAILED: ' + (data.pat.response || 'unknown error');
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
                    alert('Error saving form to server');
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

                    const defaultName = (window.location.pathname.split('/').pop() || 'checkin').replace(/\.html?$/i, '');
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
                            let msg = 'Form saved as: ' + data.filename;
                            if (data.pat) {
                                msg += data.pat.success
                                    ? '\\n\\nPat: Message posted to outbox (to=' + data.pat.to + ', subj=' + data.pat.subject + ')'
                                    : '\\n\\nPat FAILED: ' + (data.pat.response || 'unknown error');
                            }
                            alert(msg);
                            window.location.href = basePath + '/';
                        } else {
                            alert('Error saving form: ' + (data && data.error ? data.error : 'unknown error'));
                        }
                    })
                    .catch(error => {
                        console.error('Error:', error);
                        alert('Error saving check-in to server');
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
        html_content = html_content.replace('</body>', inject_script)
        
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
        
        content = data['content']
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
        timestamp = datetime.now().strftime('%m-%d-%Y-%I:%M%p')
        # Convert 24-hour format to 12-hour with AM/PM and lowercase
        timestamp = timestamp.lower().replace('am', 'am').replace('pm', 'pm')
        
        # Format: FormName-MM-DD-YYYY-HH:MMampm.txt
        filename = f"{clean_form_name}-{timestamp}.txt"
        
        # Save file
        file_path = os.path.join(app.config['SUBMISSIONS_FOLDER'], filename)
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)

        pat_result = None
        if app.config.get('PAT_SEND_ON_SAVE', False):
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
                cfg_sender = app.config.get('PAT_DEFAULT_SENDER', '')
                if cfg_sender and not form_fields.get('MsgSender'):
                    form_fields['MsgSender'] = cfg_sender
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
                'size': len(content)
            }
 
            log_filename = f"submission_log_{timestamp}.json"
            log_path = os.path.join(app.config['SUBMISSION_RECORDS_FOLDER'], log_filename)
            with open(log_path, 'w', encoding='utf-8') as f:
                json.dump(submission_log, f, indent=2)

        return jsonify({
            'success': True,
            'filename': filename,
            'message': f'File saved as {filename}',
            'pat': pat_result,
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/debug', methods=['GET', 'POST', 'PUT', 'DELETE'])
def debug():
    """Debug route to see what methods are being called"""
    return f"Method: {request.method}<br>Form: {dict(request.form)}<br>Args: {dict(request.args)}"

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

@app.route('/download/<filename>')
@login_required
def download_file(filename):
    """Download a saved text file and move it to submissions"""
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

@app.route('/download_all')
@login_required
def download_all():
    """Download all .txt files as a zip file"""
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
    
    return render_template('view_submission.html', 
                         filename=filename, 
                         submission=submission_data)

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
