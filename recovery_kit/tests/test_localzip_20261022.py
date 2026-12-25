#!/usr/bin/env python3
"""Recovery Kit: the Winlink forms library zipped from the server's own copy (local_zip, 2026-10-22).

    python3 recovery_kit/tests/test_localzip_20261022.py
"""
import importlib.util
import json
import os
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('rh', os.path.join(HERE, '..', 'recovery_helper.py'))
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)
fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   %s' % (detail,)))
    if not ok:
        fails.append(name)


man = json.load(open(os.path.join(HERE, '..', 'manifest.json')))
item = [i for i in man['items'] if i['id'] == 'winlink-forms'][0]
check('the manifest item zips the server\'s own copy', item['method'] == 'local_zip'
      and item['source'] == '/local/winlink-forms' and item['version_file'] == 'Standard_Forms_Version.dat')

src = tempfile.mkdtemp(prefix='stdforms-')
os.makedirs(os.path.join(src, 'ICS USA Forms'))
open(os.path.join(src, 'Standard_Forms_Version.dat'), 'w').write('1.0.229.0\n')
open(os.path.join(src, 'ICS USA Forms', 'ICS213_Initial.html'), 'w').write('<html>213</html>')
kit = tempfile.mkdtemp(prefix='kit-')
state = tempfile.mkdtemp(prefix='state-')
os.environ.update({'KIT_ROOT': kit, 'RECOVERY_STATE_DIR': state})
it = dict(item, source=src)


class Cfg:
    pass


h = rh.Helper.__new__(rh.Helper)
h.cfg = rh.Config({'KIT_ROOT': kit, 'RECOVERY_STATE_DIR': state}) if hasattr(rh, 'Config') else Cfg()
h.status = {'items': {}}
h._logs = []
h.log = lambda m: h._logs.append(m)
h.checkpoint = lambda item_id=None: None
st = {}
h.local_zip(it, st)
vdir = os.path.join(h.item_dir(it), '1.0.229.0')
z = os.path.join(vdir, 'Winlink-Standard-Templates.zip')
check('zip made in a folder named by the forms version', os.path.isfile(z), os.listdir(h.item_dir(it)) if os.path.isdir(h.item_dir(it)) else 'none')
names = zipfile.ZipFile(z).namelist()
check('the zip holds the library under "Standard Templates/"', 'Standard Templates/ICS USA Forms/ICS213_Initial.html' in names
      and 'Standard Templates/Standard_Forms_Version.dat' in names, names)
check('checksum file written', open(os.path.join(vdir, 'SHA256SUMS')).read().split()[1] == 'Winlink-Standard-Templates.zip')
check('status filled', st['version'] == '1.0.229.0' and st['files'][0]['size'] > 0 and 'made on this server' in st['files'][0]['check'])
mt = os.path.getmtime(z)
h.local_zip(it, st)
check('same version again: not remade', os.path.getmtime(z) == mt and st['note'] == 'up to date')
open(os.path.join(src, 'Standard_Forms_Version.dat'), 'w').write('1.0.230.0\n')
h.local_zip(it, st)
check('new forms version: new copy', os.path.isfile(os.path.join(h.item_dir(it), '1.0.230.0', 'Winlink-Standard-Templates.zip')))
empty = tempfile.mkdtemp()
try:
    h.local_zip(dict(it, source=empty), {})
    check('an empty or unmounted folder is a clear problem', False)
except rh.Problem as e:
    check('an empty or unmounted folder is a clear problem', 'not mounted' in str(e))

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED' % len(fails)))
sys.exit(1 if fails else 0)
