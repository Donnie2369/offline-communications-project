"""The USB helper and the Manager write the same stick files (7 Nov 2026, review D3).

Each program is built from its own folder, so each keeps its own copy of stick_files.py.  The two copies
had drifted (only the Manager's filled in the ICS-309 operator name and station ID).  This test fails
if they differ again: change winlink_forms/stick_files.py, then copy it over usb_handoff/stick_files.py.

    python3 usb_handoff/tests/test_same_stick_files_20261107.py
"""
import os
import sys

TOP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
a = open(os.path.join(TOP, 'winlink_forms', 'stick_files.py'), 'rb').read()
b = open(os.path.join(TOP, 'usb_handoff', 'stick_files.py'), 'rb').read()
if a == b:
    print('  ok   usb_handoff/stick_files.py is the same as winlink_forms/stick_files.py')
    print('== 1 ok, 0 FAIL')
else:
    print('  FAIL usb_handoff/stick_files.py differs from winlink_forms/stick_files.py:'
          ' copy the Manager\'s one over it')
    print('== 0 ok, 1 FAIL')
    sys.exit(1)
