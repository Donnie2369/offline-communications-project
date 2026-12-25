"""System health card after a restart (12 Nov 2026, the Pi after its update):

- during netwatch's start-up wait, lines that aren't answering yet are grey "starting up", not red;
- the "Wi-Fi monitor: no controller address set" line is hidden on a station with no access point controller.

    python tests/test_startup_card_20261112.py        (from winlink_forms/)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + (f'  {detail}' if detail != '' and not cond else ''))
    if not cond:
        fails.append(label)


import netwatch_view   # noqa: E402

print('\n--- the health list while starting ---')
containers = [{'name': 'winlink-forms', 'state': 'running'}, {'name': 'winlink-forms-public', 'state': 'running'},
              {'name': 'odd-one', 'state': 'exited'}]
pages = [{'path': '/', 'ok': True}, {'path': '/forms/login', 'ok': False}, {'path': '/forms/send', 'ok': False}]
rows = {r['label']: r for r in netwatch_view.working(containers, pages, starting=True)}
m = rows['Served-agency forms and Manager']
check('a page not answering yet while starting is grey "starting up", not red',
      m['ok'] is False and m['starting'] is True and m['detail'] == 'starting up', m)
check('a working line is not marked starting', rows['Website and Current Events']['starting'] is False)
check('an unnamed stopped container while starting says starting up',
      rows['odd-one']['starting'] is True and rows['odd-one']['detail'] == 'starting up', rows['odd-one'])
rows = {r['label']: r for r in netwatch_view.working(containers, pages)}
m = rows['Served-agency forms and Manager']
check('after the start-up wait the same line is red with the page named',
      m['starting'] is False and 'page not answering: /forms/login' in m['detail'], m)
check('after the start-up wait the stopped container says not running', rows['odd-one']['detail'] == 'not running')

print('\n--- the Wi-Fi monitor line ---')
check('no controller address = never set up',
      netwatch_view.wifi_never_set({'ok': False, 'error': 'no controller address set (NETWATCH_UNIFI_URL)'}))
check('no view-only account = never set up',
      netwatch_view.wifi_never_set({'ok': False, 'error': 'no view-only account set yet'}))
check('a real failure is still shown', not netwatch_view.wifi_never_set({'ok': False, 'error': 'login refused (401)'}))
check('a working monitor is shown', not netwatch_view.wifi_never_set({'ok': True, 'clients': 3}))

print('\n--- the card template ---')
try:
    from jinja2 import Environment, FileSystemLoader
    src = open(os.path.join(os.path.dirname(HERE), 'templates', 'netwatch', '_card.html'), encoding='utf-8').read()
    check('working lines use a grey hourglass when starting', "'bi-hourglass-split text-secondary' if f.starting" in src)
    check('the Wi-Fi monitor sentence sits inside "if not nw.wifi_never_set"',
          '{% if not nw.wifi_never_set %}Wi-Fi monitor:' in src)
    Environment(loader=FileSystemLoader(os.path.join(os.path.dirname(HERE), 'templates'))).parse(src)
    check('the card template still parses', True)
except ImportError:
    print('  (jinja2 not installed; template checks skipped)')

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED: %s' % (len(fails), fails)))
sys.exit(1 if fails else 0)
