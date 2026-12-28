"""26 Dec 2026: no built-in call sign, Pat needs one, and Pat's own reason is shown.   python3 tests/test_callsign_and_pat_20261226.py"""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(os.path.dirname(HERE)); sys.path.insert(0, os.getcwd())
T = tempfile.mkdtemp()
os.environ.update(KJ6TTN_CSRF_CHECK='0', SUBMISSIONS_FOLDER=T, RRI_DATA_ROOT=T + '/rri', RRI_TICK_SECONDS='0',
                  PAT_DEFAULT_SENDER='', RRI_STATION_CALL='', RRI_ORIGIN_PLACE='SPRINGFIELD IL', SECRET_KEY='t', HUB_REPORTS='off')
fails = []
def check(n, ok, extra=''):
    print(('  ok   ' if ok else '  FAIL ') + n, '' if ok else extra)
    if not ok: fails.append(n)
compose = open('../docker-compose.yml', encoding='utf-8').read()
check('the shipped settings name no station\'s call sign', 'PAT_DEFAULT_SENDER="' not in compose.replace('# - PAT_DEFAULT_SENDER="Emergency_Center"', '')
      and compose.count('PAT_DEFAULT_SENDER=${STATION_CALL:-}') == 2)
from app import app
import handoff_view, manager_settings, message_log, rri_batch
from direct_rri_welfare import pat_sender
app.config['TESTING'] = True
c = app.test_client()
with c.session_transaction() as s: s.update(logged_in=True, role='admin', username='tester')
with app.app_context():
    check('no call sign: NOCALL, never another station\'s', rri_batch.station_call() == rri_batch.NO_CALL and pat_sender() == '', (rri_batch.station_call(), pat_sender()))
    c.post('/manager/handoff/settings', data={'enabled': 'on'})
    check('USB stick needs no call sign', handoff_view.settings()['enabled'] is True)
    r = c.post('/manager/handoff/settings', data={'enabled': 'off'}, follow_redirects=True).get_data(as_text=True)
    check('Pat without a call sign is not saved, and says why', handoff_view.settings()['enabled'] is True and 'needs a call sign' in r)
    manager_settings.save({'station_call': 'W1AW', 'changed_by': 'tester'})
    check('the call typed on the Manager is used', rri_batch.station_call() == 'W1AW' and pat_sender() == 'W1AW', pat_sender())
    c.post('/manager/handoff/settings', data={'enabled': 'off'})
    check('with a call sign Pat is saved', handoff_view.settings()['enabled'] is False)
    check('no red note then', 'sendByNoCall' not in c.get('/manager').get_data(as_text=True))
    manager_settings.save({'station_call': '', 'changed_by': 'tester'})
    check('Pat in use with the call taken out: a red note', 'sendByNoCall' in c.get('/manager').get_data(as_text=True))
    check('Pat\'s reason is in the message log', 'missing forminstance key' in message_log.describe({'event': 'pat_failed', 'seq': 7, 'detail': 'missing forminstance key\n'}))
import station_look
keys = lambda host: [i['key'] for i in c.get('/look/menu.json', headers={'Host': host}).get_json()['menu']]
check('mesh visitors are not offered forms or sign-in', not set(keys('n0call-library.local.mesh')) & {'send', 'agency', 'staff'}, keys('n0call-library.local.mesh'))
check('everyone else is', {'send', 'staff'} <= set(keys('n0call.local')), keys('n0call.local'))
print('\nALL PASSED' if not fails else '\nFAILED: %d' % len(fails)); sys.exit(1 if fails else 0)
