#!/usr/bin/env python3
"""pat_check.py - does Pat take a form from this server? (26 Dec 2026)

Pat 1.1.0 changed how a form is handed to it, and every message was refused until this server followed.  This hands
Pat a made-up form the same way a real message goes and reads back what Pat built.  It stops there: nothing is
put in the outbox and nothing can be sent.

In the forms program's container (the health check does this):  python3 pat_check.py
Prints one line.  Exit code 0: Pat took it.  1: it did not (the line says why).
"""
import os
import sys
import uuid

FIELDS = {'Subjectline': 'PAT CHECK', 'Mailthisto': 'NOBODY', 'MsgToSend': 'PAT CHECK NOT A MESSAGE'}


def hand_over(app, template, fields=None):
    """(True, '') when Pat takes the form and gives the built message back, else (False, why)."""
    import direct_rri_welfare as pat
    key = str(uuid.uuid4().int % 1000000000)
    with app.app_context():
        ok, answer = pat._pat_post_form_submission(template, dict(fields or FIELDS), key)
        if not ok:
            return False, 'Pat refused the form: %s' % (str(answer).strip()[:200] or 'no reason given')
        ok, built = pat._pat_get_built_form_message(key)
        if not ok or not isinstance(built, dict):
            return False, 'Pat took the form but did not give the message back: %s' % str(built).strip()[:200]
        if 'PAT CHECK' not in str(built.get('msg_body', '')) + str(built.get('msg_subject', '')):
            return False, 'Pat gave back a message without the text it was handed'
    return True, ''


def main():
    from flask import Flask
    import rri_welfare_form as wf
    app = Flask('pat_check')
    app.config['PAT_BASE_URL'] = os.getenv('PAT_BASE_URL', 'http://pat:8080').rstrip('/')
    template = wf.find(os.getenv('STANDARD_FORMS_PATH', '/app/Standard_Forms'), wf.TEMPLATE_NAME)
    if not template:
        print('the RRI Welfare Radiogram form is not in the installed forms library')
        return 1
    ok, why = hand_over(app, template)
    print('Pat takes forms from this server' if ok else why)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
