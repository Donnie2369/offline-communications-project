"""One progress line for every download (24 Nov 2026): progress_line.py, the template macro, the script, and the
cards that use it (Translator voices and listening model, captions model, library download, ZIM copies, Recovery
Kit, boot stick image, data backup).

    python3 tests/test_progress_line_20261124.py        (from winlink_forms/)
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
TMP = tempfile.mkdtemp()
os.environ['PROGRESS_SEEN_FOLDER'] = TMP

import progress_line as pl  # noqa: E402

fails = []


def check(what, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + what + ('' if ok else '   %r' % (detail,)))
    if not ok:
        fails.append(what)


print('--- the numbers ---')
p = pl.measure('t:a', 612_000_000, 1_500_000_000, speed=3_200_000, now=1000)
check('percent', p['percent'] == 40, p['percent'])
check('done and total in sizes', p['done_text'] == '612 MB' and p['total_text'] == '1.5 GB', (p['done_text'], p['total_text']))
check('speed per second', p['speed_text'] == '3.2 MB/s', p['speed_text'])
check('time left worked out from the speed', p['eta_text'] == 'about 5 minutes left', p['eta_text'])
check('one line of numbers', p['numbers'] == '612 MB of 1.5 GB · 3.2 MB/s · about 5 minutes left', p['numbers'])
check('just seen: not stalled', not p['stalled'] and p['idle'] == 0)

print('\n--- no speed from the helper: the Manager watches the count ---')
pl.measure('t:b', 0, 1000, now=0)
p = pl.measure('t:b', 500, 1000, now=100)
check('speed from what it saw', p['speed_text'] == '5 bytes/s', p['speed_text'])
check('time left from that', p['eta_text'] == 'about 2 minutes left', p['eta_text'])
check('last activity: the count moved now', p['idle'] == 0)
p = pl.measure('t:b', 500, 1000, now=100 + 299)
check('quiet for 4 min 59 s: not yet stalled', not p['stalled'] and p['idle_text'] == '4 minutes ago', p)
p = pl.measure('t:b', 500, 1000, now=100 + 420)
check('quiet for 7 minutes: stalled, in words', p['stalled'] and p['stall_text'] == 'No progress for 7 minutes', p['stall_text'])
check('... with no speed or time left, which would look alive', p['speed_text'] == '' and p['eta_text'] == '', p['numbers'])
p = pl.measure('t:b', 600, 1000, now=100 + 430)
check('moves again: not stalled', not p['stalled'] and p['idle'] == 0)
p = pl.measure('t:b', 1000, 1000, now=100 + 2000)
check('finished: never "stalled"', not p['stalled'])
p = pl.measure('t:b', 10, 1000, now=5000)
check('started again (count went down): watched from the start', p['idle'] == 0 and not p['stalled'])

print('\n--- a helper that knows when the last bytes came ---')
p = pl.measure('t:c', 10, 100, changed_at=1000, now=1000 + 3600)
check('its time wins', p['stalled'] and p['stall_text'] == 'No progress for 60 minutes', p['stall_text'])
import calendar  # noqa: E402
t0 = calendar.timegm((2026, 11, 24, 10, 0, 0))
p = pl.measure('t:c2', 10, 100, changed_at='2026-11-24T10:00:00Z', now=t0 + 30)
check('ISO times are read', abs(p['changed_at'] - t0) < 1 and p['idle'] == 30, p['changed_at'])

print('\n--- counted things, unknown totals, steps ---')
p = pl.measure('t:d', 4884, 28663, unit='steps', now=10)
check('steps with commas', p['numbers'].startswith('4,884 of 28,663 steps'), p['numbers'])
p = pl.measure('t:e', 1234, 0, now=10)
check('no total: a counter, no percent', not p['known_total'] and p['numbers'] == '1.2 KB so far', p['numbers'])
p = pl.measure('t:f', 0, 0, step='getting the list of voices', now=10)
check('a step in words, and no "0 bytes so far" before anything arrives', p['step'] == 'getting the list of voices'
      and p['numbers'] == '', p['numbers'])
check('the public form keeps the words, drops nothing needed', set(pl.public(p)) >= {'numbers', 'step', 'changed_at', 'stalled'})
check('a bad key is not remembered (no path tricks)', pl.measure('../x', 1, 2, now=1)['percent'] == 50
      and '../x' not in json.load(open(os.path.join(TMP, pl.FILE_NAME))))
data = json.load(open(os.path.join(TMP, pl.FILE_NAME)))
pl.measure('t:g', 1, 2, now=10 ** 7)
data = json.load(open(os.path.join(TMP, pl.FILE_NAME)))
check('downloads not seen for 2 days are forgotten', 't:a' not in data and 't:g' in data, sorted(data))

print('\n--- the macro and the script ---')
macro = open(os.path.join(HERE, '..', 'templates', '_progress_line.html'), encoding='utf-8').read()
js = open(os.path.join(HERE, '..', 'static', 'js', 'progress_line.js'), encoding='utf-8').read()
check('the macro carries the times the script needs', 'data-pl-changed' in macro and 'data-pl-stall' in macro)
check('the macro has the yellow note, hidden unless stalled', 'pl-stall' in macro and 'd-none' in macro)
check('the script ticks and has plUpdate', 'setInterval(tickAll' in js and 'window.plUpdate' in js)
base = open(os.path.join(HERE, '..', 'templates', 'base.html'), encoding='utf-8').read()
check('every page loads the script', "js/progress_line.js" in base)

print('\n--- the cards ---')
from flask import Flask, render_template  # noqa: E402
app = Flask(__name__, template_folder=os.path.join(HERE, '..', 'templates'))
app.config['MANAGER_DATA_FOLDER'] = TMP
app.jinja_env.filters['ktime'] = lambda v: v
with app.app_context(), app.test_request_context():
    p = pl.measure('speech:voices', 0, 0, step='getting the list of voices', now=None)
    svc = {'better_state': 'ready', 'voices_state': 'downloading', 'voice_rows': [], 'alive': True, 'voices_progress': p}
    app.add_url_rule('/a', 'media.better_model', lambda: '')
    app.add_url_rule('/b', 'media.voices', lambda: '')
    html = render_template('media/_speech.html', svc=svc)
check('Translator card: voices show the line, with the step in words', 'speechVoicesProgress' in html
      and 'getting the list of voices' in html and 'last activity' in html, html[:400])
check('Translator card refreshes itself while downloading', 'data-refresh="speech"' in html and 'data-refresh-every="10"' in html)
import card_refresh  # noqa: E402
check('... and the refresh is allowed for it', card_refresh.CARDS.get('speech') == ('media_view', 'render_speech_card'))
src = {n: open(os.path.join(HERE, '..', n), encoding='utf-8').read() for n in
       ('media_view.py', 'library_manager.py', 'recovery_view.py', 'bootstick_view.py', 'backup_view.py')}
check('captions, listening model and voices are measured', "for which in ('model', 'better', 'voices')" in src['media_view.py'])
check('library download and ZIM copies are measured', "'library:%s'" in src['library_manager.py'] and "'zim:%s'" in src['library_manager.py'])
check('Recovery Kit, boot stick image and data backup are measured', "'recovery:%s'" in src['recovery_view.py']
      and "'bootstick:image'" in src['bootstick_view.py'] and "'backup:data'" in src['backup_view.py'])
tpl = {n: open(os.path.join(HERE, '..', 'templates', n), encoding='utf-8').read() for n in
       ('media/_card.html', 'library/_panel.html', 'recovery/_panel.html', 'bootstick/_card.html', 'backup/_data_box.html')}
check('every one of those cards draws the shared line', all('progress_line(' in t for t in tpl.values()),
      [n for n, t in tpl.items() if 'progress_line(' not in t])
check('the library refresh uses plUpdate', 'window.plUpdate(line, p.pl)' in tpl['library/_panel.html'])
helper = open(os.path.join(HERE, '..', '..', 'media', 'media_service.py'), encoding='utf-8').read()
check('the media helper says when bytes last came and what it is doing', "voices_changed" in helper
      and "voices_step='getting the list of voices'" in helper and "which + '_changed'" in helper)
rk = open(os.path.join(HERE, '..', '..', 'recovery_kit', 'recovery_helper.py'), encoding='utf-8').read()
check('the Recovery Kit helper reports the file it is fetching', "self.status['fetching']" in rk and "self.status.pop('fetching'" in rk)
lh = open(os.path.join(HERE, '..', 'library_helper.py'), encoding='utf-8').read()
check('the library helper says when bytes last came', "'changed_at': int(time.time())" in lh)

print()
if fails:
    print('FAILED: %d' % len(fails))
    sys.exit(1)
print('ALL PASSED')
