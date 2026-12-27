"""Single-message delivery: one welfare radiogram to Pat, and on to Winlink.

This used to hold its own public form.  The public now has one form, in
``public_intake.py``, and the manager page decides whether a message filed
there goes out one at a time through here or joins the batch queue in
``rri_batch.py``.  What is left in this module is the delivery: turning a
filed message into a radiogram and posting it to Pat's outbox.

The old form's address still works.  It redirects to the one public form, so a
link to it from the website does not have to be edited.
"""

import json
import os
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Dict, Tuple
from urllib import error, parse, request

from flask import Blueprint, current_app, redirect, url_for

import rri_radiogram as rg
import rri_welfare_form as wf


# Single messages go out through the Winlink "RRI Welfare Radiogram" form (2026-10-20),
# found wherever the installed forms library keeps it; before, the general
# "Radiogram" template was used, with a made-up version.
RADIOGRAM_DISPLAY_FORM = wf.FORM_NAME
RADIOGRAM_XML_ATTACHMENT_NAME = 'RMS_Express_Form_RRI Welfare Radiogram.xml'


def _forms_root() -> str:
    return current_app.config.get('STANDARD_FORMS_PATH', '')


def template_rel() -> str:
    """The RRI Welfare Radiogram template's path in the forms library ('' if not installed)."""
    return wf.find(_forms_root(), wf.TEMPLATE_NAME) or ''

# Shown on the forms list under "Direct Forms".  One entry, because there is
# one public form now.
DIRECT_RRI_WELFARE_FORMS = [
    {
        'slug': 'welfare-radiogram',
        'name': 'Welfare message',
        'description': 'The public "Send a Message" form',
    },
]


direct_rri_welfare_bp = Blueprint('direct_rri_welfare', __name__)


def get_direct_rri_welfare_forms():
    return [dict(form) for form in DIRECT_RRI_WELFARE_FORMS]


def _unquote(value) -> str:
    """Strip whitespace and one layer of stray quotes.

    Compose passes quotes through literally in the list form of
    ``environment:`` -- ``- PAT_DEFAULT_SENDER="XXFFDD"`` arrives with the
    quotes on -- and a quote has no place in a callsign.
    """
    value = str(value or '').strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
        value = value[1:-1].strip()
    return value


def _sender() -> str:
    call = _unquote(current_app.config.get('PAT_DEFAULT_SENDER', ''))
    if not call:                       # 26 Dec 2026: none from setup: the call sign typed on the Manager, if any
        try:
            import rri_batch
            call = rri_batch.station_call() if rri_batch.has_call_sign() else ''
        except Exception:
            call = ''
    return call


def pat_sender() -> str:
    """The call sign Pat sends as, for the manager page to show."""
    return _sender()


def _to_addr() -> str:
    return _unquote(current_app.config.get('PAT_DEFAULT_TO', '')) or 'FORMSSERVER'


# --- talking to Pat --------------------------------------------------------

def _encode_multipart_formdata(fields, files):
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
        body.extend(f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"{crlf}'.encode('utf-8'))
        body.extend(f'Content-Type: {content_type or "application/octet-stream"}{crlf}{crlf}'.encode('utf-8'))
        body.extend(content)
        body.extend(crlf.encode('utf-8'))

    body.extend(f'--{boundary}--{crlf}'.encode('utf-8'))
    return bytes(body), f'multipart/form-data; boundary={boundary}'


def _pat_request(req, timeout):
    """Run one request against Pat. Returns (ok, response text)."""
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            txt = resp.read().decode('utf-8', errors='ignore')
            return 200 <= resp.status < 300, txt
    except error.HTTPError as e:
        try:
            return False, e.read().decode('utf-8', errors='ignore')
        except Exception:
            return False, str(e)
    except Exception as e:
        return False, str(e)


def _pat_post_form_submission(template_rel_path, form_fields, forminstance):
    # 26 Dec 2026: Pat 1.1.0 (6 Dec 2026) takes the form's key from the address (and, for the outbox, from a
    # form field); Pat 1.0.1 and older take it from the cookie.  Both are sent, so either Pat works.
    qs = parse.urlencode({'template': template_rel_path, 'forminstance': forminstance})
    url = f"{current_app.config['PAT_BASE_URL']}/api/form?{qs}"
    payload, content_type = _encode_multipart_formdata(form_fields, files=[])
    req = request.Request(
        url,
        data=payload,
        headers={
            'Content-Type': content_type,
            'User-Agent': 'offline-comms/winlink_forms',
            'Cookie': f'forminstance={forminstance}',
        },
        method='POST',
    )
    return _pat_request(req, timeout=30)


def _pat_get_built_form_message(forminstance):
    qs = parse.urlencode({'forminstance': forminstance})
    url = f"{current_app.config['PAT_BASE_URL']}/api/form?{qs}"
    req = request.Request(
        url,
        headers={
            'User-Agent': 'offline-comms/winlink_forms',
            'Cookie': f'forminstance={forminstance}',
        },
        method='GET',
    )
    ok, txt = _pat_request(req, timeout=20)
    if not ok:
        return False, txt
    try:
        return True, json.loads(txt)
    except ValueError:
        return False, txt


def _build_rms_express_xml(form_fields):
    root = ET.Element('RMS_Express_Form')
    params = ET.SubElement(root, 'form_parameters')
    ET.SubElement(params, 'xml_file_version').text = '1.0'
    ET.SubElement(params, 'rms_express_version').text = 'offline-comms/winlink_forms'
    ET.SubElement(params, 'submission_datetime').text = datetime.utcnow().strftime('%Y%m%d%H%M%S')
    ET.SubElement(params, 'senders_callsign').text = _sender().upper()
    ET.SubElement(params, 'grid_square').text = ''
    ET.SubElement(params, 'display_form').text = RADIOGRAM_DISPLAY_FORM
    ET.SubElement(params, 'reply_template').text = ''
    variables = ET.SubElement(root, 'variables')
    for name, value in form_fields.items():
        ET.SubElement(variables, name).text = (value or '').strip()
    ET.indent(root, space='    ')
    return ET.tostring(root, encoding='UTF-8', xml_declaration=True)


def _post_to_pat_outbox_from_form(to_addr, forminstance, subject, body, attachments=None):
    url = f"{current_app.config['PAT_BASE_URL']}/api/mailbox/out"
    fields = {
        'to': to_addr,
        'subject': subject or '<No subject>',
        'body': body or '<No message body>',
        'date': datetime.utcnow().replace(microsecond=0).isoformat() + 'Z',
        'forminstance': forminstance,
    }
    files = [
        ('files', filename, content, 'application/xml')
        for filename, content in (attachments or [])
    ]
    payload, content_type = _encode_multipart_formdata(fields, files=files)
    req = request.Request(
        url,
        data=payload,
        headers={
            'Content-Type': content_type,
            'User-Agent': 'offline-comms/winlink_forms',
            'Cookie': f'forminstance={forminstance}',
        },
        method='POST',
    )
    return _pat_request(req, timeout=30)


# --- building the radiogram ------------------------------------------------

def build_form_fields(record: Dict) -> Dict[str, str]:
    """Every box of the RRI Welfare Radiogram, filled as the form fills it at Submit.

    The public is not asked for precedence, station, place, number, date or time: those come
    from the Manager's Public tab and the moment the message was filed.  The version is the
    installed form's own; Pat's To is always FORMSERVER (the operator forwards from Winlink).
    """
    return wf.boxes(record, _to_addr(), _sender(), wf.template_version(_forms_root()))


def build_radiogram_text(record: Dict) -> str:
    """The radiogram text (MsgToSend) exactly as the form builds it."""
    return build_form_fields(record)['MsgToSend']


def send_record_to_pat(record: Dict) -> Tuple[bool, str, Dict[str, str]]:
    """Post one filed message to Pat's outbox.

    Returns (ok, detail, fields).  ``detail`` is Pat's own answer and is meant
    for the operator's record, not for the person who filed the message.
    """
    fields = build_form_fields(record)
    fi = str(uuid.uuid4().int % 1000000000)
    template = template_rel()
    if not template:
        return False, 'The RRI Welfare Radiogram form is not in the installed forms library.', fields

    ok1, resp1 = _pat_post_form_submission(template, fields, fi)
    if not ok1:
        return False, resp1, fields
    ok2, built = _pat_get_built_form_message(fi)
    if not ok2 or not isinstance(built, dict):
        detail = built if isinstance(built, str) else 'failed to fetch built message from pat'
        return False, detail, fields

    subject = built.get('msg_subject') or fields['Subjectline']
    body = built.get('msg_body') or '<No message body>'
    fields['Subjectline'] = subject
    # Plain text, as the form sends it: the radiogram plus the form's own footer lines
    # (sending station, template version) from its template.  Nothing is attached unless
    # PAT_ATTACH_RADIOGRAM_FORM=1 (kept off until a Winlink Express test shows Express adds one).
    attachments = ([(RADIOGRAM_XML_ATTACHMENT_NAME, _build_rms_express_xml(fields))]
                   if os.getenv("PAT_ATTACH_RADIOGRAM_FORM", "").strip() == "1" else [])
    ok3, resp3 = _post_to_pat_outbox_from_form(fields['Mailthisto'], fi, subject, body, attachments)
    return bool(ok3), resp3, fields


# --- the old address -------------------------------------------------------

@direct_rri_welfare_bp.route('/direct/rri-welfare/<slug>', methods=['GET', 'POST'])
def show_direct_rri_welfare_form(slug):
    """Send anyone using the old form's address to the one public form.

    307 so that a page left open in a browser from before the change still
    files its message when submitted: the field names are the same.
    """
    front_door = current_app.config.get('PUBLIC_FRONT_DOOR')
    if front_door:
        return redirect(url_for(front_door), code=307)
    return redirect(url_for('index'))
