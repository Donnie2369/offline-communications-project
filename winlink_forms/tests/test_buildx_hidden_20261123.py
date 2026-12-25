"""The stopped Pi build tool is not shown as a red "not running" line (23 Nov 2026)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import netwatch_view as nv

fails = 0


def check(name, ok):
    global fails
    print(('ok    ' if ok else 'FAIL  ') + name)
    fails += 0 if ok else 1


cs = [{'name': 'buildx_buildkit_kj6ttn-arm640', 'state': 'exited'}, {'name': 'mystery', 'state': 'exited'}]
rows = nv.working(cs, [])
labels = [r['label'] for r in rows]
check('a stopped build tool is left off the list', not any('buildx' in l or 'build tool' in l for l in labels))
check('another stopped container is still shown red', any(r['label'] == 'mystery' and not r['ok'] for r in rows))
rows = nv.working([{'name': 'buildx_buildkit_kj6ttn-arm640', 'state': 'running'}], [])
check('a running build tool is named plainly and green', rows and rows[0]['ok'] and 'build tool' in rows[0]['label'])
print('ALL PASSED' if not fails else '%d FAILED' % fails)
sys.exit(1 if fails else 0)
