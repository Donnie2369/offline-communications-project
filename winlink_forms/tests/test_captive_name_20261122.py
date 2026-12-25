"""22 Nov 2026: the pop-up shows the project's name on top, the station's own name as its heading, lists only
what the station really has, and has one button that goes straight to the station's home page.

Run:  python3 tests/test_captive_name_20261122.py
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import captive_portal as cp  # noqa: E402

PHONE = '192.168.212.50'
APPLE = '/hotspot-detect.html'


class PopupNameCase(unittest.TestCase):

    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.manager = os.path.join(self.top, 'manager')
        self.folder = os.path.join(self.manager, 'captive')
        os.makedirs(self.folder)
        self._saved = dict(os.environ)
        for key in list(os.environ):
            if key.startswith('CAPTIVE_') or key in ('SITE_TITLE', 'KIT_KIND', 'AGENCY_FORMS', 'WELFARE_FORMS',
                                                     'CAPTIVE_WIFI_NAME', 'RRI_STATION_CALL'):
                del os.environ[key]
        os.environ['CAPTIVE_STATE_DIR'] = self.folder
        os.environ['CAPTIVE_NETWORKS'] = '192.168.212.0/22'
        cp.reset_for_tests()
        self.client = cp.app.test_client()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved)
        shutil.rmtree(self.top, ignore_errors=True)
        cp.reset_for_tests()

    def manager_settings(self, **values):
        with open(os.path.join(self.manager, 'settings.json'), 'w', encoding='utf-8') as f:
            json.dump(values, f)

    def page(self):
        r = self.client.get(APPLE, headers={'Host': 'captive.apple.com', 'X-Real-IP': PHONE})
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)

    # -- the project's name ----------------------------------------------------------------------------------

    def test_project_name_on_top_everywhere(self):
        body = self.page()
        self.assertIn('KJ6TTN&#39;s Offline Communication Project', body)
        os.environ['CAPTIVE_WIFI_NAME'] = 'KJ6TTN Pi Info (no internet)'
        body = self.page()
        self.assertIn('Offline Communication Project', body)
        self.assertIn('<h1>Shelter Information</h1><p class="sub">KJ6TTN Pi Info (no internet)</p>', body)

    def test_calls_wifi_still_says_so(self):
        cp.reset_for_tests()
        with open(os.path.join(self.folder, 'settings.json'), 'w') as f:
            json.dump({'calls_networks': '192.168.216.0/22'}, f)
        r = self.client.get(APPLE, headers={'Host': 'captive.apple.com', 'X-Real-IP': '192.168.216.9'})
        body = r.get_data(as_text=True)
        self.assertIn('Offline Communication Project', body)
        self.assertIn('Calls + Info Wi-Fi', body)

    # -- the station's name ----------------------------------------------------------------------------------

    def test_no_name_keeps_shelter_information(self):
        body = self.page()
        self.assertIn('<h1>Shelter Information</h1>', body)
        self.assertIn('<title>Shelter Information</title>', body)

    def test_name_from_setup(self):
        os.environ['SITE_TITLE'] = 'Simi Valley EOC'
        body = self.page()
        self.assertIn('<h1 class="place">Simi Valley EOC</h1><p class="sub">Shelter Information</p>', body)
        self.assertIn('<title>Simi Valley EOC - Shelter Information</title>', body)

    def test_manager_name_wins(self):
        os.environ['SITE_TITLE'] = 'Old name from setup'
        self.manager_settings(site_title='Simi Valley EOC')
        body = self.page()
        self.assertIn('Simi Valley EOC', body)
        self.assertNotIn('Old name from setup', body)

    def test_name_with_shelter_is_not_said_twice(self):
        os.environ['SITE_TITLE'] = 'Springfield Shelter Information'
        body = self.page()
        self.assertIn('<h1 class="place">Springfield Shelter Information</h1>', body)
        self.assertNotIn('<p class="sub">', body)

    def test_default_name_counts_as_none(self):
        os.environ['SITE_TITLE'] = 'Shelter information'
        self.assertIn('<h1>Shelter Information</h1>', self.page())

    def test_hand_set_heading_wins(self):
        os.environ['SITE_TITLE'] = 'Simi Valley EOC'
        os.environ['CAPTIVE_TITLE'] = 'Welcome to Hall B'
        body = self.page()
        self.assertIn('<h1>Welcome to Hall B</h1>', body)
        self.assertNotIn('Simi Valley EOC', body)

    def test_long_or_odd_names_are_cut_and_escaped(self):
        os.environ['SITE_TITLE'] = '<b>X</b>' + 'A' * 80
        body = self.page()
        self.assertNotIn('<b>', body)
        self.assertNotIn('A' * 41, body)
        self.manager_settings(site_title='Tom & Jerry "EOC"')
        self.assertIn('Tom &amp; Jerry &#34;EOC&#34;', self.page())

    # -- the Wi-Fi name under the station's name ---------------------------------------------------------

    def signs(self, *nets):
        with open(os.path.join(self.manager, 'wifi-signs.json'), 'w', encoding='utf-8') as f:
            json.dump({'saved': True, 'networks': [{'name': n, 'kind': k} for n, k in nets]}, f)

    def test_pi_own_wifi_name_under_the_station(self):
        os.environ['SITE_TITLE'] = 'Simi Valley EOC'
        os.environ['CAPTIVE_WIFI_NAME'] = 'KJ6TTN Pi Info (no internet)'
        body = self.page()
        self.assertIn('<h1 class="place">Simi Valley EOC</h1><p class="sub">KJ6TTN Pi Info (no internet)</p>', body)
        self.assertNotIn('<p class="sub">Shelter Information</p>', body)

    def test_access_point_name_from_the_signs_list(self):
        os.environ['SITE_TITLE'] = 'Simi Valley EOC'
        self.signs(('KJ6TTN Ops', 'ops'), ('KJ6TTN Info (no internet)', 'info'), ('KJ6TTN Calls + Info', 'calls'))
        self.assertIn('<p class="sub">KJ6TTN Info (no internet)</p>', self.page())
        with open(os.path.join(self.folder, 'settings.json'), 'w') as f:
            json.dump({'calls_networks': '192.168.216.0/22'}, f)
        r = self.client.get(APPLE, headers={'Host': 'captive.apple.com', 'X-Real-IP': '192.168.216.9'})
        body = r.get_data(as_text=True)
        self.assertIn('<p class="sub">KJ6TTN Calls + Info</p>', body)
        self.assertNotIn('KJ6TTN Ops', body)          # the operators' Wi-Fi name is never shown to the public

    def test_no_wifi_known_keeps_shelter_information(self):
        os.environ['SITE_TITLE'] = 'Simi Valley EOC'
        self.signs(('KJ6TTN Ops', 'ops'))
        self.assertIn('<p class="sub">Shelter Information</p>', self.page())

    def test_wifi_name_is_escaped(self):
        self.signs(('<b>Info</b>', 'info'))
        body = self.page()
        self.assertNotIn('<b>Info', body)
        self.assertIn('&lt;b&gt;Info', body)

    # -- what works here -------------------------------------------------------------------------------------

    def books(self, items):
        os.makedirs(os.path.join(self.manager, 'library'), exist_ok=True)
        with open(os.path.join(self.manager, 'library', 'installed.json'), 'w', encoding='utf-8') as f:
            json.dump({'items': items, 'total_bytes': 1000 if items else 0}, f)

    def test_full_station_lists_everything(self):
        self.books([{'name': 'wikipedia_en_all'}])
        body = self.page()
        for line in ('Send a short message to family', 'Get current news', 'offline library'):
            self.assertIn(line, body)
        self.assertLessEqual(body.count('<li>'), 3)

    def test_no_library_line_without_books(self):
        self.assertNotIn('offline library', self.page())           # never checked
        self.books([])
        self.assertNotIn('offline library', self.page())           # empty library
        self.assertIn('Get current news', self.page())

    def test_how_to_come_back_later(self):
        body = self.page()
        self.assertIn('Later, open your browser and type <strong>kj6ttn.com</strong>', body)

    def test_usb_only_kit_lists_only_messages(self):
        os.environ['KIT_KIND'] = 'usb'
        self.books([{'name': 'x'}])
        body = self.page()
        self.assertIn('Send a short message to family', body)
        self.assertNotIn('Get current news', body)
        self.assertNotIn('offline library', body)

    def test_agency_only_station_has_no_message_line(self):
        self.manager_settings(offers='agency')
        body = self.page()
        self.assertNotIn('Send a short message to family', body)
        self.assertIn('Get current news', body)

    def test_news_switched_off_is_not_offered(self):
        # 22 Nov 2026: a full station can switch its news off on the Features card
        self.manager_settings(news=False)
        body = self.page()
        self.assertNotIn('Get current news', body)
        self.assertIn('Send a short message to family', body)

    def test_agency_only_usb_kit_still_says_something(self):
        os.environ['KIT_KIND'] = 'usb'
        os.environ['WELFARE_FORMS'] = 'no'
        self.assertIn('Shelter information from the volunteer radio operators', self.page())

    # -- one button ------------------------------------------------------------------------------------------

    def test_one_button_goes_to_the_home_page(self):
        body = self.page()
        self.assertEqual(body.count('<button'), 1)
        self.assertIn('>Go to the shelter page<', body)
        r = self.client.post('/captive/release', headers={'Host': 'captive.apple.com', 'X-Real-IP': PHONE})
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers['Location'], 'http://kj6ttn.com/')
        self.assertIn('Success', self.client.get(APPLE, headers={'Host': 'captive.apple.com',
                                                                  'X-Real-IP': PHONE}).get_data(as_text=True))

    def test_button_goes_to_this_stations_address(self):
        # docker-compose sets https://kj6ttn.com/: the plain http address is kept on purpose (older phones)
        os.environ['CAPTIVE_SITE_URL'] = 'https://kj6ttn.com/'
        r = self.client.post('/captive/release', headers={'Host': 'captive.apple.com', 'X-Real-IP': PHONE})
        self.assertEqual(r.headers['Location'], 'http://kj6ttn.com/')
        os.environ['CAPTIVE_SITE_URL'] = 'http://shelter.example.org/'
        r = self.client.post('/captive/release', headers={'Host': 'captive.apple.com', 'X-Real-IP': '192.168.212.51'})
        self.assertEqual(r.headers['Location'], 'http://shelter.example.org/')


if __name__ == '__main__':
    unittest.main(verbosity=1)
