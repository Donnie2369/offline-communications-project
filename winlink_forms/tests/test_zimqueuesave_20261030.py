"""Save the copy list and put it back (2026-10-30: "restart this whole thing after the presentation")."""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))
import zim_queue_save as q   # noqa: E402
import zim_maker             # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '  %s' % (detail,)))
    if not cond:
        fails.append(label)


st = tempfile.mkdtemp(prefix='zimq-')
J = [{'id': 'aaaaaa1', 'state': 'done', 'title': 'Cal OES', 'url': 'https://www.caloes.ca.gov/', 'folder': 'government',
      'kind': 'website', 'scope': 'prefix', 'depth': 3, 'pages': 2000},
     {'id': 'aaaaaa2', 'state': 'failed', 'title': 'Red Cross', 'url': 'https://www.redcross.org/get-help.html',
      'folder': 'government', 'kind': 'website', 'scope': 'prefix', 'depth': 3, 'pages': 2000},
     {'id': 'aaaaaa3', 'state': 'running', 'title': 'Hesperian', 'url': 'https://en.hesperian.org/', 'folder': 'medical',
      'kind': 'website', 'scope': 'host', 'depth': 4, 'pages': 5000, 'container': 'x', 'progress': {'done': 9}},
     {'id': 'aaaaaa4', 'state': 'queued', 'title': 'USA.gov', 'url': 'https://www.usa.gov/', 'folder': 'government',
      'kind': 'website', 'scope': 'prefix', 'depth': 3, 'pages': 2000},
     {'id': 'aaaaaa5', 'state': 'queued', 'title': 'Video: KM4ACK',
      'url': 'https://www.youtube.com/channel/UCSQhXfGo_68Ta8-2wStAWkw', 'folder': 'tech', 'kind': 'youtube',
      'since': 'all', 'small': True}]
json.dump({'jobs': J}, open(os.path.join(st, 'jobs.json'), 'w'))

print('\n--- save ---')
path, rows = q.save(st, stamp='test')
check('saves the 4 unfinished jobs, not the finished one', [r['title'] for r in rows] ==
      ['Red Cross', 'Hesperian', 'USA.gov', 'Video: KM4ACK'], rows)
check('keeps each job\'s settings', rows[1]['scope'] == 'host' and rows[1]['pages'] == 5000 and rows[3]['kind'] == 'youtube')
check('no running details carried', 'container' not in rows[1] and 'progress' not in rows[1])

print('\n--- restore while everything is still on the list ---')
check('nothing put back twice (only the failed one)', [j['title'] for j in q.restore(path, st)] == ['Red Cross'])
shutil.rmtree(os.path.join(st, 'requests'))

print('\n--- restore after the list was cleared ---')
json.dump({'jobs': J[:1]}, open(os.path.join(st, 'jobs.json'), 'w'))
check('dry run changes nothing', len(q.restore(path, st, dry=True)) == 4 and not os.path.isdir(os.path.join(st, 'requests')))
q.restore(path, st)
reqs = sorted(os.listdir(os.path.join(st, 'requests')))
check('4 requests written', len(reqs) == 4, reqs)
shelves = {f: {} for f in ('government', 'medical', 'tech')}
made = [json.load(open(os.path.join(st, 'requests', r))) for r in reqs]
check('in the same order', [m['title'] for m in made] == ['Red Cross', 'Hesperian', 'USA.gov', 'Video: KM4ACK'])
probs = [zim_maker.check_request(dict(m), shelves) for m in made]
check('the ZIM maker accepts every one', probs == [''] * 4, probs)

print('\n--- a plain copy of jobs.json works too ---')
shutil.rmtree(os.path.join(st, 'requests'))
raw = os.path.join(st, 'copy.json')
json.dump({'jobs': J}, open(raw, 'w'))
check('only the unfinished ones come back', len(q.restore(raw, st)) == 4)

print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
