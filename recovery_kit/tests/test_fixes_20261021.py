#!/usr/bin/env python3
"""Recovery Kit fixes, 21 Oct 2026 evening (the QTH's 14 problems).

    python3 recovery_kit/tests/test_fixes_20261021.py
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('rh', os.path.join(HERE, '..', 'recovery_helper.py'))
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)
fails = []


def check(name, ok, detail=''):
    print(('  ok   ' if ok else '  FAIL ') + name + ('' if ok else '   %s' % detail))
    if not ok:
        fails.append(name)


class FakeWeb:
    def __init__(self, pages):
        self.pages = pages

    def text(self, url, limit=0):
        if url not in self.pages:
            raise rh.Problem('404 %s' % url)
        return self.pages[url]

    def size(self, url):
        return None


A, B, C = 'a' * 64, 'b' * 64, 'c' * 64
print('--- PuTTY: three putty.exe in one checksum file ---')
by_name, by_path = rh.parse_sums_all('%s  w32/putty.exe\n%s  w64/putty.exe\n%s  wa64/putty.exe\n'
                                     '%s  w64/putty-64bit-0.83-installer.msi\n' % (A, B, C, A))
check('a name listed with different hashes is not trusted by name', 'putty.exe' not in by_name, by_name)
check('it is still found by its folder', by_path['w64/putty.exe'] == ('sha256', B))
web = FakeWeb({'https://the.earth.li/~sgtatham/putty/latest/w64/':
               '<a href="putty.exe">putty.exe</a> <a href="puttytel.exe">x</a> '
               '<a href="putty-64bit-0.83-installer.msi">m</a>',
               'https://the.earth.li/~sgtatham/putty/latest/sha256sums':
               '%s  w32/putty.exe\n%s  w64/putty.exe\n%s  wa64/putty.exe\n%s  w64/putty-64bit-0.83-installer.msi\n'
               % (A, B, C, A)})
f = rh.Finder(web, rh.Config({}))
ver, files = f.index({'url': 'https://the.earth.li/~sgtatham/putty/latest/w64/',
                      'files': ['^putty-64bit-[\\d.]+-installer\\.msi$', '^putty\\.exe$'],
                      'newest_file': 'putty-64bit-([\\d.]+)-', 'sums': '../sha256sums'})
exe = [x for x in files if x['name'] == 'putty.exe'][0]
check('the 64-bit putty.exe gets the 64-bit hash (was the wrong one)', exe['hash'] == B, exe)
check('puttytel.exe is not taken', not any(x['name'] == 'puttytel.exe' for x in files))
check('version from the installer name', ver == '0.83', ver)

print('--- Wireshark Mac: spaces in file names are %20 in the links ---')
web = FakeWeb({'https://www.wireshark.org/download/osx/':
               '<a href="Wireshark%204.6.9.dmg">a</a><a href="Wireshark%204.7.1.dmg">b</a>'
               '<a href="Wireshark%205.0.0rc1.dmg">c</a><a href="Wireshark%204.6.8.dmg">d</a>'
               '<a href="Wireshark%20Latest%20Arm%2064.dmg">e</a>',
               'https://www.wireshark.org/download/SIGNATURES-4.6.9.txt':
               'SHA256(Wireshark 4.6.9.dmg)=%s\n' % B})
f = rh.Finder(web, rh.Config({}))
ver, files = f.index({'url': 'https://www.wireshark.org/download/osx/',
                      'files': ['^Wireshark \\d+\\.\\d*[02468]\\.\\d+\\.dmg$'],
                      'newest_file': 'Wireshark (\\d+\\.\\d+\\.\\d+)\\.dmg',
                      'sums': 'https://www.wireshark.org/download/SIGNATURES-{ver}.txt'})
check('newest stable found (not 4.7 development, not rc)', ver == '4.6.9' and len(files) == 1, (ver, files))
check('saved with its real name, checksum attached', files[0]['name'] == 'Wireshark 4.6.9.dmg'
      and files[0].get('hash') == B, files)

print('--- AREDN PDF: an address ending in / ---')
f = rh.Finder(FakeWeb({}), rh.Config({}))
ver, files = f.fixed({'urls': ['https://arednmesh.readthedocs.io/_/downloads/en/latest/pdf/'],
                      'save_as': ['AREDN-documentation.pdf']})
check('saved under the save_as name', files[0]['name'] == 'AREDN-documentation.pdf', files)
ver, files = f.fixed({'urls': ['https://example.org/download/']})
check('no save_as: a safe default name, never empty', files[0]['name'] == 'download', files)

print('--- Alinco: pages that differ only by ?post_id= ---')
page = '<a href="/download-article/?post_id=8809">DJ-G7</a> <a href="/download-article/?post_id=8264">DR-735</a>'
plain = rh.links('https://alinco.com/download-archive/', page)
kept = rh.links('https://alinco.com/download-archive/', page, keep_query=True)
check('normally the query is dropped (both become one page)', len(set(plain)) == 1, plain)
check('keep_query keeps them apart', kept == ['https://alinco.com/download-article/?post_id=8809',
                                             'https://alinco.com/download-article/?post_id=8264'], kept)

print('\n%s' % ('ALL PASSED' if not fails else '%d FAILED' % len(fails)))
sys.exit(1 if fails else 0)
