"""22 Nov 2026: every visitor page opens at its top (an iPhone's pop-up window kept the welcome page's scroll position,
so the home page opened scrolled past its introduction).

    python3 tests/test_page_top_20261122.py        (from winlink_forms/)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(os.path.dirname(HERE), 'templates')
fails = []


def check(name, ok):
    print(('  ok   ' if ok else '  FAIL ') + name)
    if not ok:
        fails.append(name)


frame = open(os.path.join(TPL, '_station_frame.html'), encoding='utf-8').read()
close = frame.split('macro frame_close')[1]
check('the shared visitor frame scrolls to the top', 'window.scrollTo(0, 0)' in close)
check('... but not when the address points to a spot (#...)', 'window.location.hash' in close)
check('... nor on a reload or Back', "'reload'" in close and "'back_forward'" in close)
check('a cursor the visitor did not place is taken back (iPhone pop-up window)', '.blur()' in close and 'activeElement' in close)
check('... but never once the visitor taps, clicks or types', all(k in close for k in ('touchstart', 'mousedown', 'keydown')) and 'touched' in close)
check('... and only for the first few seconds', 'setTimeout(function () { touched = true; }, 3000)' in close)
check('... and leaves the browser\'s own Back memory alone', 'scrollRestoration' not in close)
check('plain old JavaScript only (old phones): no arrow functions, let or const',
      '=>' not in close.split('<script>')[1] and ' let ' not in close and 'const ' not in close)
for base in ('public/base.html', 'site/base.html'):
    src = open(os.path.join(TPL, base), encoding='utf-8').read()
    check('%s uses the shared frame (so it opens at the top too)' % base, 'frame_close()' in src)

print('\nFAILED: %d' % len(fails) if fails else '\nALL PASSED')
sys.exit(1 if fails else 0)
