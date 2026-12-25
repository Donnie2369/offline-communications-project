"""NOAA Weather Radio for anywhere in the US (2026-10-18, the owner 15:52): every NOAA transmitter and the counties
it covers ships with the code; the card picks State, county, station; "Check for station list updates" (online)
only replaces the list with a complete download.

Run: python3 tests/test_noaastations_20261018.py
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_noaa_20261017.py'), encoding='utf-8').read()
exec(compile(_src.split("print('--- operator ---')")[0], 'test_noaa_20261017.py (set-up)', 'exec'))

print('--- the list that ships with the code ---')
with appmod.app.app_context():
    sl = noaa_view.station_list()
n = sum(len(v['stations']) for v in sl['states'].values())
check('every state and territory, about a thousand stations', len(sl['states']) >= 55 and n >= 1000, (len(sl['states']), n))
check('Ventura County: KWO37, KIH34 and WWF62 cover it',
      sorted(x[0] for x in sl['states']['CA']['counties']['Ventura']) == ['KIH34', 'KWO37', 'WWF62'])
check('the shipped copy says so and when', sl['updated'] is False and sl['as_of'] == '2018-08-10')

print('\n--- the card ---')
client.post('/login', data={'username': 'admin', 'password': 'admin-test-pw'})
html = client.get('/manager?tab=general').get_data(as_text=True)
card = html[html.find('id="noaaCard"'):]
check('State, County and Station drop-downs, California and Ventura chosen',
      'id="noaaState"' in card and '<option value="CA" selected>California</option>' in card
      and '<option value="Ventura" selected>Ventura</option>' in card and 'id="noaaStation"' in card)
check('the stations covering the county come first',
      card.find('Covers Ventura County') < card.find('Other stations in the state')
      and card.find('value="KWO37"') < card.find('Other stations in the state') < card.find('value="KAD94"'))
check('a frequency-only choice for an unlisted station', '162.475 MHz (station not listed)' in card)
# Only the NOAA card itself: 'card' runs on to the end of the page, and a later card's example text names a shelter.
_next = card.find('data-fold=', card.find('data-fold=') + 1)
noaa_only = card[:_next] if _next > 0 else card
check('the Simi Valley wording is gone from the streams note', 'Simi Valley' not in noaa_only and 'Volunteer streams' in noaa_only)
check('the update button and where the list came from', 'Check for station list updates' in card and 'as of 2018-08-10' in card)

print('\n--- the drop-down data for another state ---')
r = client.get('/manager/noaa/stations.json?state=TX')
d = r.get_json()
check('Texas: counties, which stations cover each, and the stations', r.status_code == 200 and 'Harris' in d['counties']
      and d['cover']['Harris'] and all(s['freq'].startswith('162.') for s in d['stations']), str(d)[:300])
check('an unknown state is refused', client.get('/manager/noaa/stations.json?state=ZZ').status_code == 404)

print('\n--- saving a station from another state ---')
tx = d['stations'][0]
client.post('/manager/noaa/save', data={'enabled': '1', 'source': 'radio', 'state': 'TX', 'county': 'Harris',
                                        'station': tx['call'], 'freq': '162.550', 'gain': 'auto', 'ppm': '0'})
s = saved()
check('the station\'s own frequency is used, with its call sign and name', s['radio']['freq'] == tx['freq']
      and s['radio']['callsign'] == tx['call'] and tx['call'] in s['radio']['label']
      and s['location'] == {'state': 'TX', 'county': 'Harris'}, s['radio'])
client.post('/manager/noaa/save', data={'source': 'radio', 'state': 'TX', 'county': 'Harris', 'station': 'NOPE1',
                                        'freq': '162.425', 'gain': 'auto', 'ppm': '0'})
s = saved()
check('a call sign that is not in the state falls back to the frequency only', s['radio']['freq'] == '162.425'
      and s['radio']['callsign'] == '', s['radio'])
client.post('/manager/noaa/save', data={'source': 'radio', 'state': 'XX', 'station': '', 'freq': '170.000', 'gain': 'auto', 'ppm': '0'})
s = saved()
check('a made-up state or frequency is ignored', s['location']['state'] == 'TX' and s['radio']['freq'] == '162.425')

print('\n--- checking NOAA for updates (pretend NOAA) ---')
def page(rows, cols):
    return '<table><tr>%s</tr>%s</table>' % (''.join('<th>%s</th>' % c for c in cols),
                                              ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % x for x in r) for r in rows))


def fake_good(url):
    code = url.rsplit('=', 1)[1]
    st = sl['states'][code]
    if 'stations.php' in url:
        rows = [[r[2], r[3], r[0], r[1], r[4], r[5]] for r in st['stations']]
        if code == 'CA':
            rows.append(['Simi Valley', 'Test Peak', 'WXZ999', '162.475', '100', 'Oxnard, CA'])
            rows = [r for r in rows if r[2] != 'KAD94']
        return page(rows, ['Site', 'Transmitter', 'Call', 'Freq', 'Power', 'WFO'])
    rows = [[c, x[1], 'tx', x[0], next((r[1] for r in st['stations'] if r[0] == x[0]), '162.550'), x[2]]
            for c, xs in st['counties'].items() for x in xs]
    return page(rows, ['County', 'SAME', 'Transmitter', 'Call', 'Freq', 'Remarks'])


with appmod.app.app_context():
    res = noaa_view.run_update(fetch=lambda u: '<html>Page moved</html>')
    check('a page that cannot be read changes nothing', res['ok'] is False and 'not changed' in res['text']
          and not os.path.exists(os.path.join(NOAA, 'stations.json')), res)

    def offline(u):
        raise OSError('Network is unreachable')
    res = noaa_view.run_update(fetch=offline)
    check('no internet: says so, changes nothing', res['ok'] is False and 'Could not reach NOAA' in res['text'])
    res = noaa_view.run_update(fetch=fake_good)
    check('a complete download is saved and the changes listed', res['ok'] is True
          and any('WXZ999' in x for x in res['changes']['added']) and any('KAD94' in x for x in res['changes']['removed']),
          res.get('text'))
    sl2 = noaa_view.station_list()
    check('the new list is used from now on', sl2['updated'] is True
          and any(r[0] == 'WXZ999' for r in sl2['states']['CA']['stations']))
    json.dump({'states': {'CA': {'name': 'x', 'stations': [['A1', '162.400', 'x', 'x', '1', 'x']], 'counties': {}}}},
              open(os.path.join(NOAA, 'stations.json'), 'w'))
    check('a damaged saved list is ignored (the shipped one is used)', noaa_view.station_list()['updated'] is False)

r = client.post('/manager/noaa/update-stations', follow_redirects=True)
check('the button starts a check in the background', 'Checking NOAA' in r.get_data(as_text=True))
for _ in range(100):
    st = json.load(open(os.path.join(NOAA, 'stations-update.json')))
    if st.get('state') == 'done':
        break
    time.sleep(0.2)
check('and records the result (this test machine has no internet: not changed)', st.get('state') == 'done'
      and st.get('ok') is False and 'not changed' in st.get('text', ''), st)
card = client.get('/manager?tab=general').get_data(as_text=True)
check('the result shows on the card', 'The station list was not changed' in card)
client.get('/logout')
client.post('/login', data={'username': 'operator', 'password': 'operator-test-pw'})
r = client.post('/manager/noaa/update-stations')
check('an operator cannot start it', r.status_code == 302 and 'Checking NOAA' not in client.get('/manager?tab=general').get_data(as_text=True))

print('\nALL PASSED' if not FAILS else '\n%d FAILED' % len(FAILS))
sys.exit(1 if FAILS else 0)
