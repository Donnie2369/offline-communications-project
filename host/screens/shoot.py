"""Website screenshots for the owner (27 Oct 2026). Reads pages only; changes nothing.
Reads the Manager user name and password from standard input (two lines), never from the command line."""
import os
import re
import sys

from playwright.sync_api import sync_playwright

user = sys.stdin.readline().strip()
pw = sys.stdin.readline().rstrip('\n')
B = os.environ.get('SHOTS_BASE', 'https://kj6ttn.com')
OUT = os.environ.get('SHOTS_OUT', '/out')
args = [] if os.environ.get('SHOTS_BASE') else ['--host-resolver-rules=MAP kj6ttn.com 127.0.0.1']
done = []

with sync_playwright() as p:
    b = p.chromium.launch(args=args)
    pg = b.new_context(viewport={'width': 1280, 'height': 900}).new_page()

    def shot(name, url, full=True):
        try:
            pg.goto(url, wait_until='networkidle', timeout=60000)
        except Exception as e:                       # noqa: BLE001 - a slow page is still photographed
            print('  (slow page: %s)' % str(e)[:80])
        pg.wait_for_timeout(1500)
        pg.screenshot(path=os.path.join(OUT, name + '.png'), full_page=full)
        done.append(name)
        print('  saved %-36s %s' % (name + '.png', pg.url))

    def link(pattern):
        for h in pg.eval_on_selector_all('a[href]', 'els => els.map(e => e.href)'):
            if re.search(pattern, h):
                return h
        return None

    print('Public pages:')
    shot('1-home', B + '/')
    shot('2-send-a-message-now', B + '/public-access-send-a-message')
    shot('3-send-a-message-form', link(r'/forms/send') or B + '/forms/send')
    shot('4-served-agency-message', B + '/served-agency-ics-message')
    a = link(r'/forms(-public)?/(?!manager|login|send|static)')
    if a:
        shot('5-served-agency-forms-top', a, full=False)
    else:
        print('  no link to the served agency forms found on that page; skipped')

    print('Manager (signing in):')
    pg.goto(B + '/forms/login', wait_until='networkidle')
    pg.fill('#username', user)
    pg.fill('#password', pw)
    pg.click('button[type=submit]')
    pg.wait_for_load_state('networkidle')
    if '/login' in pg.url:
        print('  SIGN-IN FAILED (check the user name and password); Manager pictures skipped')
    else:
        shot('6-manager-public-messages', B + '/forms/manager?tab=public')
        shot('7-manager-served-agency-messages', B + '/forms/manager?tab=agency')
    b.close()
print('Done: %d pictures.' % len(done))
