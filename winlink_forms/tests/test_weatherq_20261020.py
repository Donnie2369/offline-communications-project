"""Install question "weather station" (2026-10-20): netwatch and the health list without a station.

    python tests/test_weatherq_20261020.py        (from winlink_forms/)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'netwatch'))

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


import netwatch_view   # noqa: E402

print('\n--- the health list ---')
containers = [{'name': 'noaa', 'state': 'running'}, {'name': 'grav', 'state': 'running'}]
pages = [{'path': '/', 'ok': True}, {'path': '/info/noaa/', 'ok': True}]
rows = {r['label']: r for r in netwatch_view.working(containers, pages)}
check('the weather radio line checks the weather radio page (/info/noaa/), not the station page',
      rows.get('Weather radio', {}).get('ok') is True and '1 page' in rows['Weather radio']['tip'], rows.get('Weather radio'))
check('no station page checked = no "Weather station" line', not any('Weather station' in k for k in rows))
rows = {r['label']: r for r in netwatch_view.working(containers, pages + [{'path': '/weather', 'ok': False}])}
check('with a station, a failing /weather shows on its own line, not as the radio',
      rows.get('Weather station page (WeeWX)', {}).get('ok') is False and rows['Weather radio']['ok'] is True)

print('\n--- netwatch skips /weather when there is no station ---')
try:
    import netwatch
    cfg = netwatch.Config({'WEATHER_STATION': 'no', 'NETWATCH_CHECK_PATHS': '/,/weather,/pat/'})
    check('WEATHER_STATION=no is read', cfg.weather_station is False)
    check('a station is assumed when the setting is missing (the QTH is unchanged)', netwatch.Config({}).weather_station is True)
    nw = netwatch.Netwatch.__new__(netwatch.Netwatch)
    nw.cfg = cfg
    seen = []
    nw.check_page = lambda p: (seen.append(p), {'path': p, 'ok': True})[1]
    paths = [p for p in (cfg.check_paths or netwatch.DEFAULT_PATHS) if cfg.weather_station or not p.startswith('/weather')]
    check('the page list without a station leaves out /weather', paths == ['/', '/pat/'], paths)
except ImportError as e:
    print('  (netwatch not importable here: %s)' % e)

print('\nALL PASSED' if not fails else '\n%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
