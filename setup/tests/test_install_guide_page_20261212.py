"""docs/install-guide.html is in step with docs/INSTALL-UBUNTU.md (12 Dec 2026).

Stations copy this page into "Install a new server" with no internet and no markdown package, so it is made at
release time and checked in.  If this fails:  python3 setup/make-install-kit.py --guide docs/install-guide.html

    python3 setup/tests/test_install_guide_page_20261212.py
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location('mk', os.path.join(ROOT, 'setup', 'make-install-kit.py'))
mk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mk)
try:
    import markdown  # noqa: F401
except ImportError:
    print('  FAIL the markdown package is needed to check the page (pip install markdown)')
    sys.exit(1)
have = open(os.path.join(ROOT, 'docs', 'install-guide.html'), encoding='utf-8').read()
ok = have == mk.guide_html()
print(('  ok   ' if ok else '  FAIL ') + 'docs/install-guide.html matches docs/INSTALL-UBUNTU.md and this version'
      + ('' if ok else '   run: python3 setup/make-install-kit.py --guide docs/install-guide.html'))
print('ALL PASSED' if ok else 'FAILED: 1')
sys.exit(0 if ok else 1)
