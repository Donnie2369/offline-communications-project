"""Pictures for the user guide's "batch test on a USB stick" steps (9 Nov 2026).

Runs the real Manager the way the tests do (temporary folders, the real USB helper on a pretend stick), set up as a
Raspberry Pi 5 USB-stick-only kit with made-up TEST W messages, opens each tab in a real browser and saves one
picture per step: the tab and only the card the step is about, with red boxes and numbered labels on what to press
or fill in.  Nothing here touches a real server.

    cd winlink_forms && python3 tools/batch_test_pictures.py ../docs/images/guide/batch-test

Needs Playwright (Chromium), like docs/tools/make-section-pdf.py.
"""
import base64
import json
import os
import re
import sys
import tempfile

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else 'batch-test-pictures')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')
os.makedirs(OUT, exist_ok=True)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ.setdefault('MESSAGE_RESERVE_GB', '0')
os.environ.setdefault('HANDOFF_NAMING_WAIT', '0')
os.environ.setdefault('MESSAGE_RESERVE_PCT', '0')
os.environ['MESSAGE_GUARD_SHM'] = tempfile.mkdtemp(prefix='guard-shm-')
os.environ.pop('KIT_KIND', None)
os.environ.pop('BATCHING_TEST', None)
sys.argv = [os.path.join(TESTS, 'test_usbhandoff_20261017.py')]
__file__ = os.path.join(TESTS, 'test_usbhandoff_20261017.py')
_src = open(os.path.join(TESTS, 'test_usbhandoff_20261017.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the card, and switching it on ---')")[0], 'set-up', 'exec'))
import manager_settings   # noqa: E402
import manager_users      # noqa: E402
import batch_unlock       # noqa: E402
import app as appmod      # noqa: E402

_USERS = sys.modules['app'].USERS
for _u in [k for k, v in _USERS.items() if v.get('role') == 'operator']:
    _USERS.pop(_u, None)
    manager_users.BUILTIN.pop(_u, None)

os.environ['KIT_KIND'] = 'usb'          # the Raspberry Pi USB-stick-only kit
os.environ.pop('BATCHING_TEST', None)  # the tests' set-up turns Batch on; a real station starts locked
PORTS = os.path.join(STICKS, '.ports')
os.makedirs(PORTS, exist_ok=True)


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(data, f)


def login():
    with client.session_transaction() as s:
        s['logged_in'] = True
        s['role'] = 'admin'
        s['username'] = 'admin'
        s.pop('_flashes', None)
        s['signin_shared'] = 'no'


static = os.path.join(ROOT, 'static')
CSS = open(os.path.join(static, 'css', 'bootstrap.min.css'), encoding='utf-8').read()
ICONS = open(os.path.join(static, 'css', 'bootstrap-icons.css'), encoding='utf-8').read()
_w = base64.b64encode(open(os.path.join(static, 'fonts', 'bootstrap-icons.woff2'), 'rb').read()).decode()
ICONS = re.sub(r'src:\s*url\("\.\./fonts/bootstrap-icons\.woff2[^)]*\)\s*format\("woff2"\),\s*url\([^)]*\)\s*format\("woff"\);',
               'src: url("data:font/woff2;base64,%s") format("woff2");' % _w, ICONS)
JS = open(os.path.join(static, 'js', 'bootstrap.bundle.min.js'), encoding='utf-8').read()


def page_html(tab):
    login()
    page = client.get('/manager?tab=%s' % tab).get_data(as_text=True)
    page = re.sub(r'<link href="[^"]*bootstrap\.min\.css"[^>]*>', lambda m: '<style>%s</style>' % CSS, page)
    page = re.sub(r'<link href="[^"]*bootstrap-icons\.css"[^>]*>', lambda m: '<style>%s</style>' % ICONS, page)
    page = re.sub(r'<script src="[^"]*bootstrap\.bundle\.min\.js"></script>',
                  lambda m: '<script>%s</script>' % JS.replace('</script', '<\\/script'), page)
    page = re.sub(r'<script src="[^"]*"></script>', '', page)          # other local scripts: not needed for a picture
    page = re.sub(r'<link[^>]*rel="stylesheet"[^>]*>', '', page)
    return page


# What the browser does for each picture: keep the tab bar and one card, mark what to press.
MARK_JS = r'''
(args) => {
  const RED = '#d0021b';
  document.querySelectorAll('.alert-dismissible, .flash, #kjBanner').forEach(e => e.remove());
  // the page heading ("Manager", "Signed in as") is not part of any step: left out so nothing is cut in half
  document.querySelectorAll('h1,h2,h3,h4').forEach(h => { if (h.textContent.trim().startsWith('Manager')) {
      const row = h.closest('.d-flex') || h; row.style.display = 'none'; } });
  [...document.querySelectorAll('div,span,p')].filter(e => e.children.length < 3 && e.textContent.trim().startsWith('Signed in as'))
      .forEach(e => e.style.display = 'none');
  [...document.querySelectorAll('body *')].filter(e => e.childElementCount <= 3 && e.textContent.trim() === 'Manager')
      .forEach(e => e.style.visibility = 'hidden');
  { const t = document.querySelector('#managerTabs'); let up = t;
    while (up && up !== document.body) { let prev = up.previousElementSibling;
      while (prev) { if (prev.tagName !== 'SCRIPT' && prev.tagName !== 'STYLE') prev.style.display = 'none'; prev = prev.previousElementSibling; }
      up = up.parentElement; } }
  const findCard = (t) => [...document.querySelectorAll('.card')].find(c => {
      const h = c.querySelector(':scope > .card-header'); return h && h.textContent.includes(t); });
  const pane = document.querySelector('.tab-pane.active') || document.body;
  const keep = args.cards.map(findCard).filter(Boolean);
  if (args.hideOthers) {
    pane.querySelectorAll(':scope .card').forEach(c => {
      if (!keep.some(k => k === c || k.contains(c) || c.contains(k))) c.style.display = 'none'; });
    pane.querySelectorAll(':scope > hr, :scope > p, :scope > div:not(.card)').forEach(e => {
      if (!keep.some(k => e.contains(k))) e.style.display = 'none'; });
  }
  (args.hide || []).forEach(s => document.querySelectorAll(s).forEach(e => e.style.display = 'none'));
  (args.open || []).forEach(s => document.querySelectorAll(s).forEach(e => e.setAttribute('open', '')));
  (args.values || []).forEach(([s, v]) => { const e = document.querySelector(s); if (e) e.value = v; });
  (args.check || []).forEach(s => { const e = document.querySelector(s); if (e) e.checked = true; });
  window.scrollTo(0, 0);
  const layer = document.createElement('div');
  layer.style.cssText = 'position:absolute;left:0;top:0;width:0;height:0;z-index:99999;pointer-events:none';
  document.body.appendChild(layer);
  const lookup = (m) => {
    if (m.text) {
      const all = [...document.querySelectorAll(m.within || 'a,button,summary,label,strong,span,input,select,h1,h2,h3,h4,h5,li,td,th,div')];
      return all.filter(e => e.offsetParent && e.textContent.trim().startsWith(m.text))
                .sort((a, b) => a.textContent.length - b.textContent.length)[0];
    }
    if (m.card) return findCard(m.card);
    return document.querySelector(m.sel);
  };
  const boxes = [];
  args.marks.forEach((m, i) => {
    const el = lookup(m);
    if (!el) { boxes.push(null); return; }
    const r = el.getBoundingClientRect(); const pad = m.pad == null ? 4 : m.pad;
    const x = r.left + scrollX - pad, y = r.top + scrollY - pad, w = r.width + 2 * pad, h = r.height + 2 * pad;
    const b = document.createElement('div');
    b.style.cssText = `position:absolute;left:${x}px;top:${y}px;width:${w}px;height:${h}px;border:3px solid ${RED};border-radius:6px`;
    layer.appendChild(b);
    const n = document.createElement('div');
    n.textContent = m.n || String(i + 1);
    n.style.cssText = `position:absolute;left:${x - 14}px;top:${y - 14}px;width:28px;height:28px;border-radius:50%;background:${RED};color:#fff;font:bold 16px/28px Arial,sans-serif;text-align:center;box-shadow:0 0 0 2px #fff`;
    layer.appendChild(n);
    if (m.label && args.labels) {
      const t = document.createElement('div');
      t.textContent = m.label;
      const side = m.side || 'right';
      let lx = x + w + 10, ly = y + h / 2 - 15;
      if (side === 'below') { lx = x; ly = y + h + 8; }
      if (side === 'above') { lx = x; ly = y - 42; }
      if (side === 'left') { lx = -1; ly = y + h / 2 - 15; }
      if (side === 'under-right') { lx = x + w - 10; ly = y + h + 6; }
      t.style.cssText = `position:absolute;left:${lx}px;top:${ly}px;width:max-content;max-width:430px;background:${RED};color:#fff;font:bold 14px/1.3 Arial,sans-serif;padding:5px 9px;border-radius:5px;box-shadow:0 1px 4px rgba(0,0,0,.35)`;
      layer.appendChild(t);
      if (lx === -1) t.style.left = Math.max(4, x - t.offsetWidth - 12) + 'px';
      boxes.push(t);
    }
    boxes.push(b);
  });
  // the picture: from the top of the tab bar to the bottom of the last thing kept or marked
  const parts = [...keep, ...(args.clipAlso || []).map(s => document.querySelector(s)).filter(Boolean),
                 ...boxes.filter(Boolean)];
  const tabs = document.querySelector('#managerTabs') || document.querySelector('.nav-tabs');
  if (args.withTabs && tabs) parts.push(tabs);
  let top = 1e9, bottom = 0, left = 1e9, right = 0;
  parts.forEach(e => { const r = e.getBoundingClientRect();
    top = Math.min(top, r.top + scrollY); bottom = Math.max(bottom, r.bottom + scrollY);
    left = Math.min(left, r.left + scrollX); right = Math.max(right, r.right + scrollX); });
  return {x: Math.max(0, left - 22), y: Math.max(0, top - 22), width: Math.min(document.documentElement.scrollWidth, right + 22) - Math.max(0, left - 22),
          height: bottom - top + 44, missing: args.marks.filter((m, i) => !lookup(m)).map(m => m.text || m.sel || m.card)};
}
'''

SHOTS = []


def shot(name, tab, cards, marks, **kw):
    SHOTS.append((name, page_html(tab), dict(cards=cards, marks=marks, labels=kw.pop('labels', False), hideOthers=kw.pop('hideOthers', True),
                                              withTabs=kw.pop('withTabs', True), **kw)))


# ----- the station, step by step ------------------------------------------------------------------------------
app.config['RRI_ORIGIN_PLACE'] = ''
with app.app_context():
    manager_settings.save({'origin_place': '', 'site_name': '', 'station_call': '', 'changed_by': 'admin'})

# No forms yet, a check that found 1.1.22.0
empty_forms = tempfile.mkdtemp(prefix='noforms-')
real_forms = app.config['STANDARD_FORMS_PATH']
app.config['STANDARD_FORMS_PATH'] = empty_forms
with app.app_context():
    check_path = appmod._forms_check_path()
put(check_path, {'latest': '1.1.22.0', 'checked_at': '2026-11-10T04:29:00Z', 'latest_checked_at': '2026-11-10T04:29:00Z'})

shot('15a-general-this-site', 'general', ['This site'], [
    {'sel': '#managerTabs a[href*="tab=general"]', 'label': 'General tab', 'side': 'below'},
    {'sel': '#originPlace', 'label': 'Location: city and state (needed)', 'side': 'above'},
    {'sel': '#siteName', 'label': 'Site name (optional)', 'side': 'above'},
    {'text': 'Save', 'within': '#stationCard button', 'label': 'Save', 'side': 'right'},
], values=[['#originPlace', 'SIMI VALLEY CA'], ['#siteName', 'RANCHO SIMI PARK SHELTER']])

shot('15b-general-forms-install', 'general', ['Winlink standard forms'], [
    {'sel': '#managerTabs a[href*="tab=general"]', 'label': 'General tab', 'side': 'below'},
    {'text': 'Check now', 'within': 'button', 'label': 'With internet: Check now', 'side': 'right'},
    {'text': 'Install 1.1.22.0', 'within': 'button', 'label': 'Then Install (about a minute)', 'side': 'below'},
])

app.config['STANDARD_FORMS_PATH'] = real_forms
os.remove(check_path)
app.config['RRI_ORIGIN_PLACE'] = ''
with app.app_context():
    manager_settings.save({'origin_place': 'SIMI VALLEY CA', 'site_name': 'RANCHO SIMI PARK SHELTER', 'changed_by': 'admin',
                           'precedence': 'TEST W', 'public_mode': 'single'})

shot('16-public-precedence', 'public', ['Public Health'], [
    {'sel': '#managerTabs a[href*="tab=public"]', 'label': 'Public Messages tab', 'side': 'below'},
    {'sel': '#precedence', 'label': 'TEST W, test welfare', 'side': 'right'},
    {'text': 'Save', 'within': '#tab-public form button[type=submit]', 'label': 'Save', 'side': 'right'},
], hideOthers=True, clipAlso=['#precedenceHelp'])

# Batch locked, then unlocked
shot('19-public-batch-locked', 'public', ['Public Health'], [
    {'sel': '#batchChoice', 'label': 'Batch: locked until unlocked for this station', 'side': 'above', 'pad': 2},
    {'sel': '#batchUnlock', 'label': 'I have an unlock code: type it, then Unlock', 'side': 'right'},
], clipAlso=['#batchChoice'], open=['#batchUnlock'])

with app.app_context():
    batch_unlock._write({'unlocked': True, 'at': '2026-11-09T20:00:00Z', 'by': 'admin'})
shot('22-public-batch-on', 'public', ['Public Health'], [
    {'sel': '#modeBatch', 'label': 'Choose Batch', 'side': 'left', 'pad': 6},
    {'sel': '#batchSize', 'label': 'Batch size: 10 for a test', 'side': 'under-right'},
    {'text': 'Save', 'within': '#tab-public form button[type=submit]', 'label': 'Save', 'side': 'right'},
], clipAlso=['#batchChoice'], check=['#modeBatch'])
with app.app_context():
    manager_settings.save({'public_mode': 'batch', 'batch_max': 10, 'changed_by': 'admin'})

# A stick just plugged in, on a Raspberry Pi 5
put(os.path.join(PORTS, 'machine.json'), {'kind': 'pi5', 'model': 'Raspberry Pi 5 Model B', 'name': 'simi-eoc-pi', 'light': 'ACT'})
os.makedirs(os.path.join(STICKS, 'AAAA-1111'), exist_ok=True)
put(os.path.join(PORTS, 'AAAA-1111.json'), {'uuid': 'AAAA-1111', 'key': '0000:01:00.0|usb3|2', 'devpath': '2', 'hub': None})
helper.once()
shot('27-usb-new-stick', 'general', ['USB sticks'], [
    {'sel': '#managerTabs a[href*="tab=general"]', 'label': 'General tab', 'side': 'below'},
    {'text': 'Stick found', 'within': 'span', 'label': 'The stick you plugged in', 'side': 'above'},
    {'text': 'Message Transfer USB: goes to the radio operator', 'within': 'button',
     'label': 'Message Transfer USB (not the Backup one)', 'side': 'below'},
])
client.post('/manager/handoff/approve', data={'uuid': 'AAAA-1111', 'role': 'carry'})
helper.once()
with app.app_context():
    lab = os.path.join(manager_settings.data_folder(), 'usb', 'label.json')
    if os.path.exists(lab):
        os.remove(lab)
shot('28-usb-which-port', 'general', ['USB sticks'], [
    {'sel': '.usbask', 'label': '', 'pad': 6},
])
client.post('/manager/usb/port', data={'key': '0000:01:00.0|usb3|2', 'spot': 'g1-top'})

# 25 TEST W messages: two batch files of 10 on the stick, 5 waiting
for i in range(25):
    file_message(name='Test Person %d' % (i + 1), message_text='TEST ONLY X NOT FOR INJECTING INTO NTS TRAFFIC X ALL WELL')
for _ in range(3):
    process()
    helper.once()
process()
shot('30-waiting-build', 'waiting', ['Messages from Public Health'], [
    {'sel': '#managerTabs a[href*="tab=waiting"]', 'label': 'Waiting to Send tab', 'side': 'below'},
    {'text': 'Queued for batch', 'within': 'strong,span,div', 'label': 'Fewer than the batch size wait here', 'side': 'above'},
    {'text': 'Build now', 'within': 'button,a', 'label': 'Build now: sends them as a smaller batch file', 'side': 'left'},
], hide=['#tab-waiting table tbody tr:nth-child(n+4)'])
client.post('/rri/console/build-all')
for _ in range(2):
    process()
    helper.once()
shot('31-usb-ok-to-pull', 'general', ['USB sticks'], [
    {'text': 'OK to pull', 'within': 'span', 'label': 'Wait for OK to pull (never while "writing: don\'t pull")', 'side': 'below'},
    {'text': 'Safely remove', 'within': 'button', 'label': 'Then Safely remove, then pull it', 'side': 'left'},
])
with app.app_context():
    import usb_sticks
    trips = usb_sticks.trips()
helper.end_trips(set())
shot('34-sent-trips', 'sent', ['Trips by USB stick'], [
    {'sel': '#managerTabs a[href*="tab=sent"]', 'label': 'Sent Messages tab', 'side': 'below'},
    {'text': 'Hand-off slip', 'within': 'a', 'label': 'Print and sign', 'side': 'below'},
    {'text': 'Mark sent', 'within': 'button,summary,a', 'label': 'When it went out: Mark sent (call sign, time)', 'side': 'left'},
])

# ----- take the pictures -------------------------------------------------------------------------------------
from playwright.sync_api import sync_playwright  # noqa: E402

with sync_playwright() as p:
    browser = p.chromium.launch()
    pg = browser.new_page(viewport={'width': 1150, 'height': 900}, device_scale_factor=1.5)
    for name, html, args in SHOTS:
        f = os.path.join(tempfile.mkdtemp(prefix='shot-'), 'page.html')
        with open(f, 'w', encoding='utf-8') as fh:
            fh.write(html)
        pg.goto('file://' + f)
        pg.wait_for_timeout(300)
        clip = pg.evaluate(MARK_JS, args)
        missing = clip.pop('missing')
        if missing:
            print('  note: %s: not found: %s' % (name, missing))
        clip['height'] = max(60, clip['height'])
        pg.screenshot(path=os.path.join(OUT, name + '.png'), clip=clip, full_page=True)
        print('  wrote %s.png' % name)
    browser.close()
