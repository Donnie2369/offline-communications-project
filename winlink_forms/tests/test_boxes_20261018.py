"""Manager update 2026-10-18 (15:52): System backups on one line (older ones in a drop-down); network device
settings as one folded line per box, newest 3 kept per box, Rename to merge, yellow when older than 30 days.

    python3 tests/test_boxes_20261018.py        (from winlink_forms/)
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import backup_view  # noqa: E402

with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'tester'
with app.app_context():
    BK = backup_view.folder()
DEV = os.path.join(BK, 'devices')


def put(kind, name, days_ago, minute=0, ext='.backup'):
    d = os.path.join(DEV, kind)
    os.makedirs(d, exist_ok=True)
    when = datetime.now(timezone.utc) - timedelta(days=days_ago, minutes=minute)
    n = '%s__%s%s' % (when.strftime('%Y%m%d-%H%M%S'), name, ext)
    open(os.path.join(d, n), 'w').write('x' * 100)
    return n


def card():
    html = client.get('/manager?tab=general').get_data(as_text=True)
    i = html.find('id="backupCard"')
    return html[i:i + 400000]


print('--- system backups on one line ---')
made = ['2026-10-18T05:08:00Z', '2026-10-17T16:40:00Z', '2026-10-16T18:07:00Z']
json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'state': 'idle',
           'backups': [{'name': 'system-backup-%s-%sZ.tar.gz' % (m[:10].replace('-', ''), m[11:16].replace(':', '')),
                        'bytes': 384500000, 'made': m, 'by': 'admin', 'warnings': [], 'missing': ['a', 'b']} for m in made]},
          open(os.path.join(BK, 'status.json'), 'w'))
c = card()
check('the newest backup on one line with its Download', 'id="sysBackupNewest"' in c and 'Newest:</strong> <span class="ktime" data-utc="2026-10-18T05:08:00Z">2026-10-18 05:08 UTC</span>' in c
      and 'system-backup-20261018-0508Z.tar.gz' in c[c.find('sysBackupNewest'):c.find('sysBackupNewest') + 2500])
older = c[c.find('id="sysBackupOlder"'):c.find('id="sysBackupOlder"') + 2000]
older = older[:older.find('</form>')]
check('the two older ones in a drop-down', 'Older (2)' in older and older.count('<option') == 2
      and '2026-10-17 16:40 UTC' in older and '2026-10-16 18:07 UTC' in older and '2 not on this server' in older, older)
check('no more five-row table', '<th>Made (UTC)</th>' not in c)
r = client.get('/manager/backup/download?name=system-backup-20261017-1640Z.tar.gz')
check('the drop-down Download goes to that file', r.status_code == 302
      and r.headers['Location'].endswith('/manager/backup/files/system-backup-20261017-1640Z.tar.gz'), r.headers.get('Location'))
check('a made-up name is refused', client.get('/manager/backup/download?name=../../etc/passwd').status_code == 404)

print('\n--- device settings: one line per box ---')
for i in range(5):
    put('aredn', 'south-mountain', i, i)
put('aredn', 'south-moutain', 1)
put('aredn', 'shack-node', 0)
put('edgeswitch', 'poe-switch-1', 45, ext='.cfg')
put('winlink', 'winlink-gateway', 0, ext='.zip')
c = card()
lst = c[c.find('id="deviceList"'):]
lst = lst[:lst.find('</details>\n', lst.find('</table>'))]
check('folded closed, with a summary line', '<details class="mb-3" id="deviceList">' in c and '5 boxes saved' in lst, lst[:400])
check('one line per box, not per file', lst.count('<tr class=') == 5, lst.count('<tr class='))
check('the box not saved for 45 days is yellow, and the summary says so',
      lst.count('table-warning') == 1 and '1 older than 30 days' in lst and '(45 days)' in lst)
sm = lst[lst.find('>south mountain'):]
check('older copies tucked away under the box (at most 2 shown)', '2 older' in sm[:3000], sm[:3000])
check('the Add form suggests names already used', 'list="devNames"' in c and '<option value="south moutain">' in c)

print('\n--- adding a file keeps 3 per box ---')
from io import BytesIO  # noqa: E402
r = client.post('/manager/backup/device', data={'kind': 'aredn', 'name': 'south mountain',
                                                'file': (BytesIO(b'y' * 500), 'node.backup')},
                content_type='multipart/form-data')
names = [n for n in os.listdir(os.path.join(DEV, 'aredn')) if '__south-mountain.' in n]
check('south mountain now has just the newest 3', len(names) == 3, sorted(names))

print('\n--- Rename merges a misspelt box ---')
r = client.post('/manager/backup/device/rename', data={'kind': 'aredn', 'old': 'south-moutain', 'new': 'South Mountain'})
files = os.listdir(os.path.join(DEV, 'aredn'))
check('the misspelt box is gone', not any('__south-moutain.' in n for n in files), files)
check('merged into south mountain, still 3 kept', len([n for n in files if '__south-mountain.' in n]) == 3, files)
c = card()
check('the list shows 4 boxes now', '4 boxes saved' in c)
r = client.post('/manager/backup/device/rename', data={'kind': 'aredn', 'old': 'nope', 'new': 'x'})
check('renaming a box that does not exist changes nothing', len(os.listdir(os.path.join(DEV, 'aredn'))) == len(files))
r = client.post('/manager/backup/device/rename', data={'kind': '../x', 'old': 'shack-node', 'new': 'y'})
check('a made-up device type is refused', any('__shack-node.' in n for n in os.listdir(os.path.join(DEV, 'aredn'))))
with client.session_transaction() as s:
    s['role'] = 'operator'
client.post('/manager/backup/device/rename', data={'kind': 'aredn', 'old': 'shack-node', 'new': 'zzz'})
check('an operator cannot rename', any('__shack-node.' in n for n in os.listdir(os.path.join(DEV, 'aredn'))))

print()
if fails:
    print('FAILED: %d' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('ALL PASSED (%d checks)' % sum(1 for _ in open(__file__) if "check('" in _))
