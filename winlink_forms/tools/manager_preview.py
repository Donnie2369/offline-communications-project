"""Make the "KJ6TTN Manager Preview" page from the real Manager (2026-10-28).

Runs the forms program the way the tests do (temporary folders, a stand-in Pat, the real USB helper on fake
sticks), files a few made-up messages, plugs in a made-up stick, and saves the Manager page as ONE html file
with its styles, icons and scripts inside, plus a small script so buttons do nothing and tab links switch tabs.

    cd winlink_forms && python3 tools/manager_preview.py /path/to/preview.html "banner text"

Nothing here touches a real server: everything is in temporary folders.
"""
import base64
import json
import os
import re
import sys
import time

OUT = sys.argv[1] if len(sys.argv) > 1 else 'manager-preview.html'
BANNER = sys.argv[2] if len(sys.argv) > 2 else 'KJ6TTN Manager preview'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, 'tests')
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.argv = [os.path.join(TESTS, 'test_usbhandoff_20261017.py')]
__file__ = os.path.join(TESTS, 'test_usbhandoff_20261017.py')     # the set-up finds its neighbours from here
_src = open(os.path.join(TESTS, 'test_usbhandoff_20261017.py'), encoding='utf-8').read()
exec(compile(_src.split("print('\\n--- the card, and switching it on ---')")[0], 'set-up', 'exec'))

import eventlog_view      # noqa: E402
import manager_settings   # noqa: E402
import noaa_view          # noqa: E402
import tamper_view        # noqa: E402
import usb_copy           # noqa: E402

# No shared built-in operator (note 27): the tests' set-up makes one, the real installer doesn't.
import manager_users      # noqa: E402
_USERS = sys.modules['app'].USERS
for _u in [k for k, v in _USERS.items() if v.get('role') == 'operator']:
    _USERS.pop(_u, None)
    manager_users.BUILTIN.pop(_u, None)

PORTS = os.path.join(STICKS, '.ports')
os.makedirs(PORTS, exist_ok=True)


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(data, f)


def passes(n=3):
    for _ in range(n):
        process()
        with app.app_context():
            usb_copy.run_pass()
        helper.once()


# This site
app.config['RRI_ORIGIN_PLACE'] = ''
with app.app_context():
    manager_settings.save({'origin_place': 'Simi Valley CA', 'site_name': 'Rancho Simi Park Shelter',
                           'station_call': 'KJ6TTN', 'changed_by': 'opuser'})

# Made-up messages while sending by Pat
for name, city, text, sig in (('Maria Gonzalez', 'Ventura', 'Safe at the shelter with the kids. Phone dead.', 'Jose Gonzalez'),
                              ('Linda Park', 'Oxnard', 'We are fine. Staying at Rancho Simi Park.', 'David Park'),
                              ('Tom Reyes', 'Camarillo', 'Grandma is with us and well. Call the shelter.', 'Ana Reyes')):
    file_message(name=name, city=city, message_text=text, signature=sig)
client.post('/save_text', json={'content': json.dumps({'Templateversion': 'ICS 213 vers 43.8', 'To': 'Incident Commander',
                                                       'Subjectline': 'Need 40 cots'}),
                                'filename': 'x.txt', 'form_name': '/form/ICS%20USA%20Forms/ICS213_Initial.html'})

# One TEST W message among the real ones, to show the Precedence column (2026-10-29, note 24)
with app.app_context():
    manager_settings.save({'precedence': 'TEST W', 'changed_by': 'opuser'})
file_message(name='Kim Lee', city='Moorpark', message_text='TEST message. Safe at the shelter.', signature='TEST Sender')
with app.app_context():
    manager_settings.save({'precedence': 'W', 'changed_by': 'opuser'})

# A few Shelter Feed posts (2026-10-29, note 29: the latest shows, the rest fold)
import tempfile as _tf
app.config['UPDATES_PAGES_DIR'] = _tf.mkdtemp(prefix='preview-feed-')
for _t in ('Water station open by the front desk.', 'Showers open 6-9 PM in the gym building.',
           'Lunch is served in the main hall from 12:00 to 1:30.'):
    client.post('/manager/updates/post', data={'text': _t})
client.post('/manager/updates/info', data={'info': 'Meals: 7 AM, 12 noon, 5:30 PM in the main hall\nShowers: gym building, 6-9 AM and 6-9 PM'})

# A stick for the radio operator, on a Raspberry Pi 4 picture
put(os.path.join(PORTS, 'machine.json'), {'kind': 'pi4', 'model': 'Raspberry Pi 4 Model B', 'name': 'kj6ttn-pi', 'light': 'ACT'})
os.makedirs(os.path.join(STICKS, 'AAAA-1111'), exist_ok=True)
put(os.path.join(PORTS, 'AAAA-1111.json'), {'uuid': 'AAAA-1111', 'key': '0000:01:00.0|usb3|2', 'devpath': '2', 'hub': None})
helper.once()
client.post('/manager/handoff/approve', data={'uuid': 'AAAA-1111', 'role': 'carry'})
helper.once()
client.post('/manager/usb/port', data={'key': '0000:01:00.0|usb3|2', 'spot': 'g1-top'})
# The Server Message Backup USB, staying in the server (2026-10-29, note 22)
os.makedirs(os.path.join(STICKS, 'CCCC-3333'), exist_ok=True)
put(os.path.join(PORTS, 'CCCC-3333.json'), {'uuid': 'CCCC-3333', 'key': '0000:01:00.0|usb2|3', 'devpath': '3', 'hub': None})
helper.once()
client.post('/manager/handoff/approve', data={'uuid': 'CCCC-3333', 'role': 'keep'})
helper.once()
client.post('/manager/usb/port', data={'key': '0000:01:00.0|usb2|3', 'spot': 'g0-bottom'})
client.post('/manager/handoff/settings', data={'enabled': 'on', 'ok_waiting': '1'})
file_message(name='Sam Brown', city='Simi Valley', message_text='At the shelter. All OK.', signature='Pat Brown')
passes(4)
with app.app_context():
    import usb_sticks
    trips = usb_sticks.trips()
if trips:
    client.post('/manager/usb/trip/%s/sent' % trips[0]['id'], data={'call': 'W6ABC', 'name': 'Al Brown'})
# A second stick just found (shows the Approve button and the safety copy choice)
os.makedirs(os.path.join(STICKS, 'BBBB-2222'), exist_ok=True)
helper.once()

# A served-agency form still waiting, so both Waiting to Send lists show their (same) columns (note 26)
with client.session_transaction() as _ss:
    _ss['agency_user'] = {'first': 'Jo', 'last': 'Smith', 'agency': 'Fire', 'id': '7',
                          'at': __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
client.post('/save_text', json={'content': json.dumps({'Templateversion': 'ICS 213 vers 43.8', 'To': 'Simi EOC',
                                                       'Subjectline': 'Need 20 blankets'}),
                                'filename': 'y.txt', 'form_name': '/form/ICS%20USA%20Forms/ICS213_Initial.html'})

# The cards that refresh themselves, each in a state that shows its wait line
with app.app_context():
    tf = tamper_view.folder()
    put(os.path.join(tf, 'status.json'), {'updated': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'count': 3,
                                          'watched': 812, 'containers': 14, 'changed': ['winlink_forms/usb_sticks.py',
                                          'winlink_forms/templates/manager.html'], 'added': ['winlink_forms/card_refresh.py'],
                                          'removed': []})
    put(os.path.join(tf, 'accept.json'), {'why': 'usbsticks2-20261028'})
    ef = eventlog_view.folder()
    put(os.path.join(ef, 'status.json'), {'updated_epoch': time.time(), 'updated': time.strftime('%Y-%m-%dT%H:%M:%S'),
                                          'recording': True, 'started': time.strftime('%Y-%m-%d 08:00'),
                                          'until': time.strftime('%Y-%m-%d 17:00'), 'by': 'opuser',
                                          'last': {'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'devices': 23, 'requests': 412,
                                                   'temp_c': 48, 'internet_up': True}})
    put(os.path.join(ef, 'request.json'), {'action': 'note', 'text': 'generator on'})
    put(os.path.join(noaa_view.folder(), 'status.json'), {'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                                                         'state': 'playing', 'listeners': 2, 'source': 'internet',
                                                         'since': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                                                         'mb_sent': 3.4, 'station': 'KWO37', 'active_url': 'x', 'checks': {}})
    try:
        s = noaa_view.settings()
        s.update(enabled=True, source='internet')
        noaa_view._write('settings.json', s) if hasattr(noaa_view, '_write') else None
    except Exception:
        pass

with app.app_context():                       # the host has named the sticks (no host here): the usual steady state
    lab = os.path.join(manager_settings.data_folder(), 'usb', 'label.json')
    if os.path.exists(lab):
        os.remove(lab)
with client.session_transaction() as s:
    s['logged_in'] = True
    s['role'] = 'admin'
    s['username'] = 'opuser'
    s.pop('_flashes', None)
page = client.get('/manager?tab=general').get_data(as_text=True)

# Inline the styles, icons and scripts
static = os.path.join(ROOT, 'static')
css = open(os.path.join(static, 'css', 'bootstrap.min.css'), encoding='utf-8').read()
icons = open(os.path.join(static, 'css', 'bootstrap-icons.css'), encoding='utf-8').read()
woff2 = base64.b64encode(open(os.path.join(static, 'fonts', 'bootstrap-icons.woff2'), 'rb').read()).decode()
icons = re.sub(r'src:\s*url\("\.\./fonts/bootstrap-icons\.woff2[^)]*\)\s*format\("woff2"\),\s*url\([^)]*\)\s*format\("woff"\);',
               'src: url("data:font/woff2;base64,%s") format("woff2");' % woff2, icons)
js = open(os.path.join(static, 'js', 'bootstrap.bundle.min.js'), encoding='utf-8').read()
page = re.sub(r'<link href="[^"]*bootstrap\.min\.css"[^>]*>', lambda m: '<style>%s</style>' % css, page)
page = re.sub(r'<link href="[^"]*bootstrap-icons\.css"[^>]*>', lambda m: '<style>%s</style>' % icons, page)
page = re.sub(r'<script src="[^"]*bootstrap\.bundle\.min\.js"></script>', lambda m: '<script>%s</script>' % js.replace('</script', '<\\/script'), page)
page = re.sub(r'<title>[^<]*</title>', '<title>KJ6TTN Manager Preview</title>', page, count=1)

SHIM = r'''<script>
(function(){
  try{history.replaceState=function(){};history.pushState=function(){};}catch(e){}
  window.fetch=function(){return Promise.resolve(new Response(null,{status:204}));};
  function note(t){var d=document.getElementById('kjPrevNote');d.textContent=t;d.style.display='block';clearTimeout(window.__kjT);window.__kjT=setTimeout(function(){d.style.display='none';},3500);}
  document.addEventListener('submit',function(e){e.preventDefault();e.stopPropagation();note('Preview only: buttons do nothing here. Leave a comment on this page for any change.');},true);
  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a[href]'); if(!a) return;
    if(a.getAttribute('data-bs-toggle')) return;
    var href=a.getAttribute('href')||''; if(href.charAt(0)==='#') return;
    if(/^https:\/\//.test(href)) return;      // the ? opens the published User Guide page
    e.preventDefault();
    var m=href.match(/[?&]tab=([a-z]+)/);
    if(m){var t=document.querySelector('#managerTabs a[href*="tab='+m[1]+'"]'); if(t){bootstrap.Tab.getOrCreateInstance(t).show(); window.scrollTo(0,0); return;}}
    note('Preview only: that link opens another page on the real server.');
  },true);
})();
</script>'''
# The "?" beside each card (and User guide in the account menu) open the server's own guide; here, the published
# User Guide page (env GUIDE_URL), at the same part.
GUIDE_URL = os.environ.get('GUIDE_URL', '/manager/guide/')   # set GUIDE_URL to the published User Guide page
page = re.sub(r'"(?:/forms)?/manager/guide/"', lambda m: json.dumps(GUIDE_URL), page)
page = page.replace('</title>', '</title>' + SHIM, 1)
bar = ('<div style="background:#1d5c66;color:#fff;padding:8px 14px;font:14px system-ui,sans-serif;position:sticky;top:0;'
       'z-index:2000">%s &mdash; made-up messages; nothing here is sent or saved. Leave notes as comments on this page.</div>'
       '<div id="kjPrevNote" style="display:none;position:fixed;bottom:16px;left:16px;right:16px;z-index:3000;'
       'background:#2f383e;color:#fff;padding:10px 14px;border-radius:6px;font:14px system-ui,sans-serif"></div>' % BANNER)
page = re.sub(r'(<body[^>]*>)', lambda m: m.group(1) + bar, page, count=1)
with open(OUT, 'w', encoding='utf-8') as f:
    f.write(page)
print('wrote', OUT, len(page), 'bytes; fails in set-up:', fails)
