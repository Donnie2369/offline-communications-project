"""Single public messages as the RRI Welfare Radiogram form submits them; RRI regions from the form (2026-10-20).

    SESSION_COOKIE_SECURE=0 python3 tests/test_welfare_20261020.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault('SESSION_COOKIE_SECURE', '0')
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

import rri_regions          # noqa: E402
import rri_welfare_form as wf  # noqa: E402
import forms_versions as fv  # noqa: E402

print('\n--- the single message is the RRI Welfare Radiogram ---')
set_mode('single')
before = len(pat.outbox)
file_message(name='Ann Brown', city='Reno', state='NV', zip='89501', phone='(775) 555-0123', address='12 Elm St.',
             email='ann.brown@example.com', message_text='We are safe. Love you.', signature='Sam Brown')
check('one message reached Pat', len(pat.outbox) == before + 1)
raw = pat.outbox[-1]
body = re.search(r'name="body"\r\n\r\n(.*?)\r\n--', raw, re.S).group(1)
subject = re.findall(r'name="subject"\r\n\r\n(.*?)\r\n', raw)
check("subject is the form's: QTC 1 <prec> <CITY> <ST> FROM <SIGNATURE>",
      len(subject) == 1 and re.match(r'^QTC 1 (TEST )?[WPR] RENO NV FROM SAM BROWN$', subject[0]) is not None, subject)
check('Pat is given the RRI Welfare Radiogram template', any('RRI Welfare Radiogram.txt' in p for p in pat.form_paths), pat.form_paths[-1:])
fields = pat.form_fields[-1]
check("the version is the installed form's own, not made up", fields.get('Templateversion') == 'RRI Welfare Radiogram v. 2.7',
      fields.get('Templateversion'))
check('every box the form fills is filled (number, precedence, station, check, place, date, time)',
      all(fields.get(k) for k in ('SeqNum', 'Priority', 'Callsign', 'check', 'place', 'Date', 'Time1', 'To1', 'City', 'State',
                                  'ZIP', 'MessageTXT', 'Sig', 'Mailthisto', 'Subjectline', 'MsgToSend')), fields)
check('Pat To is FORMSERVER and Cc is empty (the form only adds RRI-ARCHIVE for RRI-Region addresses)',
      fields.get('Mailthisto') == 'FORMSERVER' and fields.get('ArchiveThis') == '')
lines = body.strip().splitlines()
# 17 Nov 2026: the form (1.1.22.0, fix()) sets the text out five groups to a line; we match it exactly
check('the text is set out five groups to a line, as the form does', 'WE ARE SAFE X LOVE' in lines and 'YOU' in lines, lines)
check('address lines as the form lays them out', lines[1:6] == ['ANN BROWN', '12 ELM ST', 'RENO NV 89501', '775 555 0123',
                                                              'ANN DOT BROWN ATSIGN EXAMPLE DOT COM'], lines[1:6])
check('then BT, text, BT, signature, AR', lines[6:12] == ['BT', 'WE ARE SAFE X LOVE', 'YOU', 'BT', 'SAM BROWN', 'AR'], lines[6:12])

n = len(pat.outbox)
resp = file_message(name='Lee Park', phone='', address='1 Main St', email='')
body = re.search(r'name="body"\r\n\r\n(.*?)\r\n--', pat.outbox[-1], re.S).group(1)
check('no phone: the line is left out, no "NO PHONE"', len(pat.outbox) == n + 1 and 'NO PHONE' not in body
      and '1 MAIN ST' in body, (resp.status_code, body))

print('\n--- the form\'s check rule ---')
check('ARL texts carry "ARL" in the check', wf.check_like_form('ARL FIFTY ONE X LOVE') == 'ARL 5')
check('a short phone is dropped, a leading 1 removed', wf.phone_like_form('555 0101') == ''
      and wf.phone_like_form('1 818 555 0101') == '818 555 0101')
check('Quebec is written PQ, as the forms do', wf._state({'route': {'state': 'QC'}}) == 'PQ')

print('\n--- regions come from the installed form ---')
with app.app_context():
    tab = rri_regions.current()
check('the region table is read from the form, with its version', tab['source'] == 'RRI Welfare Radiogram v. 2.7'
      and len(tab['rows']) == 14, (tab['source'], len(tab['rows'])))
with app.app_context():
    import rri_routing
    check('the router follows it (NV -> Region 6, QC -> Region 11)', rri_routing.region_of('NV') == 'RRI-Region6'
          and rri_routing.region_of('QC') == 'RRI-Region11')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
page = client.get('/manager?tab=public').get_data(as_text=True)
check('the Public tab shows the region table', 'RRI regions and liaison addresses' in page and 'RRI-Region6' in page
      and 'CA, NV' in page and 'RRI Welfare Radiogram v. 2.7' in page)
page = client.get('/manager?tab=waiting').get_data(as_text=True)
check('Waiting to Send says where to forward a single message', 'Forward to <strong>RRI-Region6</strong>, Cc RRI-ARCHIVE' in page)

print('\n--- a forms update that moves a state is reported ---')
old = tempfile.mkdtemp(); new = tempfile.mkdtemp()
for root, table_text in ((old, 'CA, NV'), (new, 'CA, NV, AZ')):
    os.makedirs(os.path.join(root, 'R'))
    with open(os.path.join(root, 'R', 'RRI Welfare Radiogram.html'), 'w') as f:
        f.write('<div id="pop3"><input name="radiobutton" value="RRI-Region6;"> Region 6 &nbsp; %s <br />Close this window</div>'
                % table_text)
check('the change is described in plain words', rri_regions.compare(old, new) == ['RRI-Region6 now covers AZ'],
      rri_regions.compare(old, new))
shutil.rmtree(old); shutil.rmtree(new)

print('\n--- the precedence list follows the installed form (public messages only) ---')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
page = client.get('/manager?tab=public').get_data(as_text=True)
sel = page.split('id="precedence"', 1)[1].split('</select>', 1)[0]
opts = re.findall(r'<option value="([^"]+)"', sel)
check("the drop-down offers exactly the form's choices, in our order", opts == ['TEST W', 'TEST P', 'W', 'P', 'EMERGENCY', 'R'], opts)
check('our descriptions are kept', 'Drills and exercises. Same as Welfare' in page and 'Life and death' in page)
check('it says the setting is for public messages only', 'served-agency forms keep the choices on their own forms' in page)
resp = client.post('/manager', data={'section': 'public', 'public_mode': 'single', 'precedence': 'C'}, follow_redirects=True)
with app.app_context():
    check('a choice the form does not offer (C) is refused', manager_settings.load()['precedence'] != 'C')
page_html = os.path.join(FORMS, 'Radiogram & RRI Forms', 'RRI Welfare Radiogram.html')
original = open(page_html).read()
with open(page_html, 'w') as f:      # a newer form that adds TEST R and drops TEST P
    f.write(original.replace('<option value="TEST P">TEST P</option>', '<option value="TEST R">TEST R</option>'))
with app.app_context():
    manager_settings.save({'precedence': 'W'})
page = client.get('/manager?tab=public').get_data(as_text=True)
sel = page.split('id="precedence"', 1)[1].split('</select>', 1)[0]
opts = re.findall(r'<option value="([^"]+)"', sel)
check('a choice the form adds appears, one it drops goes', 'TEST R' in opts and 'TEST P' not in opts, opts)
check('a new choice is marked as having no description yet', 'New in the installed Winlink forms' in page)
with app.app_context():                    # saved earlier as TEST P, before the forms update dropped it
    import json as _json
    _p = manager_settings._path()
    _d = _json.load(open(_p)); _d['precedence'] = 'TEST P'
    _json.dump(_d, open(_p, 'w'))
page = client.get('/manager?tab=public').get_data(as_text=True)
check('if the setting is one the form dropped, the Public tab says so plainly',
      'no longer offers' in page and 'no longer offered by the form' in page)
with open(page_html, 'w') as f:
    f.write(original)

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
