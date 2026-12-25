"""Fields the server fills in Winlink forms: warn when a forms update makes one shorter (2026-10-29, note 13)."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import form_limits  # noqa: E402

fails = []


def check(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '  %s' % (detail,)))
    if not cond:
        fails.append(label)


def make(root, place=25, opnote=70, call=16, task=50, opname=35, operid=13, from1=13):
    os.makedirs(os.path.join(root, 'Radiogram & RRI Forms'), exist_ok=True)
    os.makedirs(os.path.join(root, 'ICS USA Forms'), exist_ok=True)
    with open(os.path.join(root, 'Radiogram & RRI Forms', 'RRI Welfare Radiogram.html'), 'w') as f:
        f.write('<input name="place" id="place" maxlength="%d"><input title="x" name="Opnote1" maxlength="%d">'
                '<input name="Callsign" maxlength="%d">' % (place, opnote, call))
    with open(os.path.join(root, 'ICS USA Forms', 'Form-309_Initial.html'), 'w') as f:
        f.write('<input maxlength="%d" name="TaskName"><input maxlength="%d" name="OpName">'
                '<input maxlength="%d" name="OperId"><input maxlength="%d" name="From1">' % (task, opname, operid, from1))


tmp = tempfile.mkdtemp(prefix='formlimits-')
old, new = os.path.join(tmp, 'old'), os.path.join(tmp, 'new')
make(old)
make(new)
lim = form_limits.limits(old)
check('reads every field the server fills', lim['RRI Welfare Radiogram.html:place'] == 25
      and lim['Form-309_Initial.html:OperId'] == 13 and lim['RRI Welfare Radiogram.html:Opnote1'] == 70, lim)
check('same forms: no warning', form_limits.compare(old, new) == [])
make(new, place=20, operid=10)
w = form_limits.compare(old, new)
check('a shorter place and Station ID are both reported, in plain words', len(w) == 2
      and 'place of origin' in w[0] and '20 characters (was 25)' in w[0] and 'Station ID' in w[1], w)
make(new, opnote=80)
check('a longer field is no problem', form_limits.compare(old, new) == [])
check('a missing form gives no false warning', form_limits.compare(old, os.path.join(tmp, 'none')) == [])
print('\nFAILED: %d' % len(fails) if fails else '\nall passed')
sys.exit(1 if fails else 0)
