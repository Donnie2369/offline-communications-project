"""Communications Plan as the ICS-205 form (30 Oct 2026): read the old page, edit, draw, hide, put back.

    python3 tests/test_commsplan_20261030.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import comms_plan  # noqa: E402

PAGES = tempfile.mkdtemp(prefix='grav-pages-')
SEED = os.path.join(HERE, '..', '..', 'site', 'grav-user', 'pages', '05.current-aux-comm-communications-plan')
os.makedirs(os.path.join(PAGES, '05.current-aux-comm-communications-plan'))
PAGE = os.path.join(PAGES, '05.current-aux-comm-communications-plan', 'default.md')
shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'comms-plan-text.md'), PAGE)
comms_plan.PAGES = PAGES
ORIGINAL = open(PAGE, encoding='utf-8').read()
with app.app_context():
    shutil.rmtree(comms_plan._folder(), ignore_errors=True)
H = {'Origin': 'http://localhost'}
FIELDS = [k for k, _l, _n in comms_plan.ROW_FIELDS]


def login(role='operator'):
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = role
        s['username'] = 'tester'


def tab():
    return client.get('/manager?tab=updates').get_data(as_text=True)


def form_data(plan, title='Communications Plan ICS-205', shown=True):
    d = {k: plan.get(k, '') for k in comms_plan.HEAD_FIELDS}
    d['special'] = plan.get('special', '')
    d['title'] = title
    if shown:
        d['shown'] = 'on'
    for k in FIELDS:
        d[k + '[]'] = [r.get(k, '') for r in plan['rows']]
    return d


print('\n--- reading the old page ---')
cp = comms_plan.current()
check('found by name, address from the folder', cp['available'] and cp['url'] == '/current-aux-comm-communications-plan')
with app.app_context():
    plan = comms_plan.load_plan(cp)
check('first plan read from the page text', plan.get('from_text') and len(plan['rows']) == 26, len(plan['rows']))
check('header boxes', plan['incident'] == 'None (Normal Operations)' and plan['prepared'] == '12MAY25'
      and plan['op_from_date'] == '12MAY25' and plan['op_to_date'] == 'Current')
r = {x['name']: x for x in plan['rows']}
check('2m calling: frequency picked out', r['2m Call']['rx_freq'] == '146.52' and r['2m Call']['zone'] == 'UHF/220/VHF')
check('1.25M band name is not a frequency', r['1.25M Packet']['rx_freq'] == '223.54')
check('mesh phone addresses kept whole, not frequencies', 'VOIP Main Line Direct Dial 10.5.34.200' in r and not r['VOIP Main Line Direct Dial 10.5.34.200']['rx_freq'])
check('channel numbers', r['Channel 20']['ch'] == '20' and r['Ventura County ACS Area 1 Repeater CH#A01']['ch'] == 'A01')
check('call sign, GPS and the note go to Special instructions', 'N0CALL' in plan['special'] and 'GPS' in plan['special'] and 'JS8' in plan['special'])
with client.session_transaction() as s:
    s.clear()
check('not signed in: nothing changes', client.post('/manager/comms-plan', data=form_data(plan), headers=H).status_code in (302, 303)
      and open(PAGE).read() == ORIGINAL)

print('\n--- the card ---')
login()
h = tab()
check('card with the form boxes and rows', 'id="commsPlanCard"' in h and 'name="rx_freq[]"' in h and 'value="146.52"' in h)
check('says the rows were read from the old text', 'These rows were read from' in h)

print('\n--- save: the page becomes the ICS-205 form ---')
plan['rows'][0]['function'] = 'Tactical'
plan['rows'].append({k: '' for k in FIELDS})          # an empty row is left out
plan['prepared_name'] = 'the owner'
client.post('/manager/comms-plan', data=form_data(plan), headers=H)
now = open(PAGE, encoding='utf-8').read()
check('page is the form', comms_plan.MARK in now and 'INCIDENT RADIO COMMUNICATIONS PLAN (ICS 205)' in now
      and '4. Basic Radio Channel Use' in now and '5. Special Instructions' in now and '6. Prepared by' in now)
check('rows on the page', '<td>146.52</td>' in now and '<td>Tactical</td>' in now and now.count('<tr>') >= 26 + 6)
check('no blank line inside the form (the website keeps it whole)', '\n\n' not in now.split(comms_plan.MARK)[1].strip())
check('header kept: other lines, one published line, new title', "image_width: 1000" in now and now.count('\npublished:') == 1
      and 'title: "Communications Plan ICS-205"' in now)
with app.app_context():
    saved = json.load(open(comms_plan._plan_file()))
    vers = comms_plan.versions()
check('plan saved, empty row left out', len(saved['rows']) == 26 and saved['prepared_name'] == 'the owner')
check('the old page kept as the first version', len(vers) == 1 and vers[0]['kind'] == 'page')
with app.app_context():
    vdir = os.path.join(comms_plan._folder(), 'versions')
check('... exactly as it was', open(os.path.join(vdir, vers[0]['name'] + '.md')).read() == ORIGINAL)
h = tab()
check('card now reads the saved plan (no "read from the old text" note)', 'These rows were read from' not in h and 'value="Tactical"' in h)
client.post('/manager/comms-plan', data=form_data(saved), headers=H)
with app.app_context():
    check('saving the same again keeps no extra version', len(comms_plan.versions()) == 1)

print('\n--- hide, safety ---')
client.post('/manager/comms-plan', data=form_data(saved, shown=False), headers=H)
check('unticked: published: false', '\npublished: false' in open(PAGE).read())
check('badge says Hidden', '>Hidden<' in tab())
bad = dict(saved, rows=[dict(saved['rows'][0], name='<script>alert(1)</script>', remarks='{{ config }} {% x %}')])
client.post('/manager/comms-plan', data=form_data(bad), headers=H)
t = open(PAGE).read()
check('typed text is shown as text: no script, no Twig', '<script>alert' not in t and '&lt;script&gt;' in t and '{{ config' in t.replace('&#x27;', "'") and '<td>{{ config }}' in t)
before = open(PAGE).read()
client.post('/manager/comms-plan', data=form_data(dict(saved, rows=[])), headers=H)
check('a plan with no channels is refused', open(PAGE).read() == before)

print('\n--- put back ---')
with app.app_context():
    vers = comms_plan.versions()
form_vers = [v for v in vers if v['kind'] == 'form']
check('earlier form versions listed', len(form_vers) >= 2, vers)
client.post('/manager/comms-plan/restore', data={'version': form_vers[-1]['name']}, headers=H)
t = open(PAGE).read()
check('an earlier form plan is back', '<td>Tactical</td>' in t and '&lt;script' not in t)
client.post('/manager/comms-plan/restore', data={'version': [v for v in vers if v['kind'] == 'page'][0]['name']}, headers=H)
check('the old page can be put back too', open(PAGE).read() == ORIGINAL)
with app.app_context():
    check('... and the card reads it again from its text', comms_plan.load_plan().get('from_text'))
client.post('/manager/comms-plan/restore', data={'version': '../../etc/passwd'}, headers=H)
check('only kept versions can be put back', open(PAGE).read() == ORIGINAL)

print('\n--- no website (USB-only kit) ---')
comms_plan.PAGES = os.path.join(PAGES, 'none')
check('no card when there is no plan page', 'id="commsPlanCard"' not in tab())

print('\n--- what a new station gets (26 Dec 2026) ---')
seed = open(os.path.join(SEED, 'default.md'), encoding='utf-8').read()
check('no call sign, position or channels from any station', not any(x in seed for x in ('KJ6TTN', 'GPS', 'MHz', 'Radio A', 'VOIP')))
comms_plan.PAGES = PAGES
with app.app_context():
    shutil.rmtree(comms_plan._folder(), ignore_errors=True)
    shutil.copy(os.path.join(SEED, 'default.md'), PAGE)
    blank = comms_plan.load_plan()
check('its card starts empty', not blank['rows'] and not blank['special'] and not blank.get('from_text'), blank)

shutil.rmtree(PAGES, ignore_errors=True)
print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
