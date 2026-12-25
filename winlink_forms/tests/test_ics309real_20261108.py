"""Message history > ICS-309 opens the real Winlink ICS 309 form, filled in (8 Nov 2026).

    python3 tests/test_ics309real_20261108.py          (from winlink_forms/)

Checks: the real form is used when the forms library has it; the server's own drawn page, with a line
saying why, when it does not; 30 rows a page with page N of M; the spreadsheet download unchanged.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import ics309  # noqa: E402

PERIOD = 'start=2026-11-08T00:00&end=2026-11-08T23:59&incident=Test+Fire&operator=Pat+Smith'

# 35 log lines in the period: two pages of the form (30 + 5).
with app.app_context():
    for i in range(35):
        message_log.append('filed', at='2026-11-08T10:%02d:00Z' % i, seq=100 + i, station='KJ6TTN',
                           from_name='Sender %d' % i, to_name='Family %d' % i, to_place='Boston MA')

client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})

print('\n--- the spreadsheet, before anything changes ---')
csv_before = client.get('/manager/ics309.csv?' + PERIOD)
csv_text = csv_before.get_data(as_text=True)
check('the spreadsheet downloads', csv_before.status_code == 200 and csv_before.mimetype == 'text/csv'
      and 'COMMUNICATIONS LOG (ICS 309)' in csv_text and 'Incident name,Test Fire' in csv_text
      and 'Date,Time (UTC),From,From msg #,To,To msg #,Message' in csv_text, csv_before.status_code)
check('one spreadsheet row for each of the 35 lines', csv_text.count('Received on the public form') == 35)

print('\n--- no forms library: the drawn page, with one line saying why ---')
saved_root = app.config['STANDARD_FORMS_PATH']
app.config['STANDARD_FORMS_PATH'] = os.path.join(WORK, 'no-such-folder')
page = client.get('/manager/ics309?' + PERIOD).get_data(as_text=True)
check('the drawn ICS-309 shows', 'COMMUNICATIONS LOG' in page and page.count('<td class="nowrap">') == 35)
check('one plain line says the forms library is not installed',
      'id="ics309NoForm"' in page and 'forms library is not installed' in page)
check('Show stays on this page', 'action="/manager/ics309"' in page)
resp = client.get('/manager/ics309/form?' + PERIOD)
check('the form address goes back to the drawn page', resp.status_code == 302
      and '/manager/ics309?' in resp.headers['Location'] and '/form' not in resp.headers['Location'], resp.status_code)
app.config['STANDARD_FORMS_PATH'] = saved_root

print('\n--- forms library without the ICS 309 form ---')
page = client.get('/manager/ics309?' + PERIOD).get_data(as_text=True)
check('the drawn page, saying the ICS 309 form is not in the library',
      'id="ics309NoForm"' in page and 'ICS 309 form is not in this station' in page and 'COMMUNICATIONS LOG' in page)

print('\n--- the ICS 309 form in the library: the real form is used ---')
D309 = os.path.join(FORMS, 'ICS USA Forms')
os.makedirs(D309, exist_ok=True)
if os.environ.get('REAL_309'):
    for n in ('Form-309_Initial.html', 'Form-309_Viewer.html', 'Form-309 Communications Log.txt'):
        shutil.copy(os.path.join(os.environ['REAL_309'], n), D309)
else:
    with open(os.path.join(D309, 'Form-309 Communications Log.txt'), 'w') as f:
        f.write('Form:Form-309_Initial.html,Form-309_Viewer.html\n')
    with open(os.path.join(D309, 'Form-309_Initial.html'), 'w') as f:
        f.write('<html><body><form>' + ''.join('<input id="Time%d"><input id="From%d"><input id="To%d"><input id="Sub%d">'
                                               % (n, n, n, n) for n in range(1, 31)) + '</form></body></html>')
    with open(os.path.join(D309, 'Form-309_Viewer.html'), 'w') as f:
        f.write('<html><head></head><body><h1>{var Title}</h1><p>PAGE {var Page}</p><p>Task name {var TaskName}</p>'
                '<p>Period {var OpPer}</p><p>Operator {var OpName} {var OperId}</p>'
                '<p>Prepared {var ActivityDateTime1}</p>' + ''.join('<tr><td>{var Time%d}</td><td>{var From%d}</td>'
                                                                   '<td>{var To%d}</td><td>{var Sub%d}</td></tr>'
                                                                   % (n, n, n, n) for n in range(1, 31)) + '</body></html>')

page = client.get('/manager/ics309?' + PERIOD).get_data(as_text=True)
check('the choices page stays, and Show opens the real form', 'action="/manager/ics309/form"' in page
      and 'id="ics309RealForm"' in page and 'id="ics309NoForm"' not in page)
check('our own drawn table is not shown', page.count('<td class="nowrap">') == 0 and 'Nothing was logged' not in page)
check('it says 35 entries on 2 pages, with a link to each', '<strong>35</strong> entries' in page
      and '<strong>2</strong> pages' in page and 'Page 1 of 2' in page and 'Page 2 of 2' in page and 'page=2' in page)
check('the spreadsheet link is still there', '/manager/ics309.csv?' in page)

one = client.get('/manager/ics309/form?' + PERIOD)
html1 = one.get_data(as_text=True)
check('page 1 is the Winlink form, filled in', one.status_code == 200 and 'Communications Log' in html1
      and 'PAGE 1 of 2' in html1 and 'Task name Test Fire' in html1 and 'Operator Pat Smith KJ6TTN' in html1
      and 'Period 11/08 0000-2359' in html1, one.status_code)
check('page 1 holds the first 30 lines: time, from, to, subject',
      '2026-11-08 10:00Z' in html1 and '2026-11-08 10:29Z' in html1 and '2026-11-08 10:30Z' not in html1
      and '<td>PUBLIC</td>' in html1 and '<td>KJ6TTN</td>' in html1
      and 'msg 100: Welfare message from Sender 0 for Family 0, Boston MA' in html1)
check('the banner has Back, Spreadsheet, Print and the page links', 'Back to the choices' in html1
      and '/manager/ics309.csv?' in html1 and 'Print this page' in html1 and 'Page 1 of 2' in html1)
check('view only: nothing can be sent from it', 'view only' in html1)
two = client.get('/manager/ics309/form?' + PERIOD + '&page=2').get_data(as_text=True)
check('page 2 of 2 holds the last 5 lines', 'PAGE 2 of 2' in two and '2026-11-08 10:30Z' in two
      and '2026-11-08 10:34Z' in two and '2026-11-08 10:29Z' not in two)
check('a page past the end shows the last page', 'PAGE 2 of 2' in
      client.get('/manager/ics309/form?' + PERIOD + '&page=9').get_data(as_text=True))
printed = client.get('/manager/ics309/form?' + PERIOD + '&page=2&print=1').get_data(as_text=True)
check('Print opens the page without the banner and starts printing', 'window.print()' in printed
      and 'Back to the choices' not in printed and 'PAGE 2 of 2' in printed)
empty = client.get('/manager/ics309/form?start=2099-01-01T00:00&end=2099-01-02T00:00').get_data(as_text=True)
check('a period with nothing in it is one empty form page', 'PAGE 1' in empty and '2026-11-08 10:' not in empty)

print('\n--- the spreadsheet is unchanged ---')
csv_after = client.get('/manager/ics309.csv?' + PERIOD).get_data(as_text=True)
strip = lambda t: [l for l in t.split('\r\n') if not l.startswith('Date and time prepared')]   # noqa: E731
check('same spreadsheet as before the form was added', strip(csv_after) == strip(csv_text))

print('\n--- the form boxes ---')
import stick_files  # noqa: E402
check('long subjects cut to the form box (90)',
      len(stick_files.form309_fields(ics309.form_rows([{'message': 'x' * 200}]), {}, 1, 1)['Sub1']) == 90)
check('a period over two days fits the 15-letter box',
      ics309.form_period('2026-11-07 18:00', '2026-11-08 06:00') == '11/07-11/08')
client.get('/logout')
check('the form page needs a login', client.get('/manager/ics309/form').status_code == 302)

print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
