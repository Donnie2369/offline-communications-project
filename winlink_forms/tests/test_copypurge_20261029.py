"""Clear out old records also clears the server's old message copies (2026-10-29, note 21: the copy is
always on, so old records must still go when the records policy says)."""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, 'test_public_intake.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the form, before anyone has chosen a mode ---')")[0],
             'test_public_intake.py (set-up)', 'exec'))
import purge     # noqa: E402
import usb_copy  # noqa: E402

fails2 = []


def check2(label, cond, detail=''):
    print(('  ok   ' if cond else '  FAIL ') + label + ('' if cond else '  %s' % (detail,)))
    if not cond:
        fails2.append(label)


with app.app_context():
    check2('the copy is always on, whatever an old settings file says', usb_copy.settings()['on'] and usb_copy.copy_on())
    os.makedirs(usb_copy.folder('items'), exist_ok=True)
    index = {}
    for item_id, filed, place in (('n000001', '2025-01-02T10:00:00Z', 'collected'),     # old, gone: cleared
                                  ('n000002', '2025-01-02T11:00:00Z', 'active'),        # old, still waiting: kept
                                  ('n000003', '2099-01-01T10:00:00Z', 'collected')):    # new: kept
        item = {'id': item_id, 'kind': 'public', 'seq': int(item_id[1:]), 'name': item_id, 'day': filed[:10],
                'filed': filed, 'form': 'x', 'digest': item_id, 'place': place, 'where': '', 'src_mtime': 0,
                'source': item_id, 'content': 'x'}
        usb_copy._write(usb_copy.folder('items', item_id + '.json'), item)
        index[item_id] = {k: item.get(k) for k in usb_copy.META}
    usb_copy.write_manifest(index)
    manager_settings.save({'purge_every': 6, 'purge_unit': 'months'})
    pv = purge.preview()
    check2('the preview counts the old copy that has left the server, not the waiting or new ones', pv['copy_items'] == 1, pv)
    res = purge.run(force=True)
    left = set(usb_copy._index())
    check2('clearing removes it from the server copy and its list', res['copy_items'] == 1 and left == {'n000002', 'n000003'}
           and not os.path.exists(usb_copy.folder('items', 'n000001.json')), (res, left))
    check2('the log line counts it', any('1 message copies' in (l.get('detail') or '') for l in message_log.read()))
print('\nFAILED: %d' % len(fails2) if fails2 else '\nall passed')
sys.exit(1 if fails2 else 0)
