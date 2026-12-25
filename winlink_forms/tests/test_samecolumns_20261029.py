"""Note 26 (2026-10-29): the Served Agency and Public Health and Welfare lists on Waiting to Send always have
the same columns, "no matter any changes in the future".  Fails if they ever differ, or if either list stops being
drawn by the one shared layout (_msg_table.html)."""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))

fails4 = []


def check4(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '  %s' % (detail,)))
    if not cond:
        fails4.append(label)


def heads(html):
    return [re.sub(r'<[^>]+>|\s+', ' ', h).strip() for h in re.findall(r'<th\b[^>]*>(.*?)</th>', html, re.S)]


with app.test_request_context('/'):
    from flask import render_template
    pub = render_template('_msg_table.html', rows=[{'seq': 1, 'precedence': 'TEST W', 'from': 'Ana Reyes', 'to': 'Tom Reyes',
                                                    'place': 'Camarillo CA', 'forward_to': 'RRI-Region6', 'saved': '',
                                                    'file': '', 'wait': {'minutes': 20, 'waited': '20 min', 'level': 'yellow'}}],
                          rid='a', can_edit=True, kind='public', where_text='In the Winlink outbox')
    agy = render_template('_msg_table.html', rows=[{'seq': 2, 'precedence': '', 'form': 'ICS 213', 'subject': '',
                                                    'filename': 'x.txt', 'last': 'Smith', 'first': 'Jo', 'agency': 'Fire',
                                                    'agency_id': '7', 'to': 'EOC', 'modified': '', 'size': '1 KB',
                                                    'saved_iso': '', 'pat_state': 'in', 'pat_text': 'In the Winlink outbox',
                                                    'wait': {'minutes': 40, 'waited': '40 min', 'level': 'red'}}],
                          rid='b', can_edit=True, kind='agency', where_text='')
hp, ha = heads(pub), heads(agy)
check4('both lists have exactly the same columns, in the same order', hp == ha and len(hp) == 11, (hp, ha))
need = ['Form', 'Last name', 'Agency', 'ID #', 'Saved', 'Winlink outbox']
check4('every column the Served Agency list had is there (12:55)', all(any(n in h for h in hp) for n in need), hp)
check4('plus No., Precedence, For and Waiting', all(any(n in h for h in hp) for n in ('No.', 'Precedence', 'For', 'Waiting')), hp)
check4('each row has as many cells as there are columns', pub.count('<td') == 11 and agy.count('<td') == 11,
       (pub.count('<td'), agy.count('<td')))
check4('waiting colours are the same in both (yellow / red)', 'bg-warning text-dark">20 min' in pub and 'bg-danger">40 min' in agy)
src = open(os.path.join(os.path.dirname(HERE), 'templates', '_outgoing.html'), encoding='utf-8').read()
check4('Waiting to Send draws both cards with the shared layout', "kind = 'agency'" in src and src.count("include '_msg_table.html'") >= 5
       and '<th class="out-sort" data-type="text">Last name</th>' not in src)
print('\nFAILED: %d' % len(fails4) if fails4 else '\nall passed')
sys.exit(1 if fails4 else 0)
