"""Checks for the welcome pop-up (captive_portal.py).

Run from the winlink_forms folder:

    python tests/test_captive.py

Nothing here touches the network or the real data folder.
"""
import os as _os_csrf  # noqa: E402
_os_csrf.environ.setdefault('KJ6TTN_CSRF_CHECK', '0')   # 24 Nov 2026: this older test posts bare forms (csrf_guard.py)

import json
import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import captive_portal as cp  # noqa: E402


PHONE = '192.168.214.237'       # on the shelter Wi-Fi
OTHER_PHONE = '192.168.215.158'  # also on it
STAFF = '192.168.20.237'        # staff Wi-Fi: never sees the pop-up
LAPTOP = '10.6.34.93'

APPLE = '/hotspot-detect.html'
ANDROID = '/generate_204'
WINDOWS = '/connecttest.txt'
FIREFOX = '/success.txt'


class CaptiveCase(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix='captive-test-')
        self._saved = dict(os.environ)
        for key in list(os.environ):
            if key.startswith('CAPTIVE_'):
                del os.environ[key]
        os.environ['CAPTIVE_STATE_DIR'] = self.folder
        os.environ['CAPTIVE_NETWORKS'] = '192.168.212.0/22'
        cp.reset_for_tests()
        self.client = cp.app.test_client()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved)
        shutil.rmtree(self.folder, ignore_errors=True)
        cp.reset_for_tests()

    def get(self, path, address=PHONE, host='captive.apple.com'):
        headers = {'Host': host}
        if address is not None:
            headers['X-Real-IP'] = address
        return self.client.get(path, headers=headers)

    def tap_button(self, address=PHONE, host='captive.apple.com'):
        return self.client.post('/captive/release', headers={'Host': host, 'X-Real-IP': address})

    def write_settings(self, **values):
        with open(os.path.join(self.folder, 'settings.json'), 'w', encoding='utf-8') as handle:
            json.dump(values, handle)

    # -- before the button ---------------------------------------------------

    def test_new_iphone_gets_welcome_page_not_success(self):
        reply = self.get(APPLE)
        body = reply.get_data(as_text=True)
        self.assertEqual(reply.status_code, 200)
        self.assertIn('Shelter Information', body)
        self.assertIn('action="/captive/release"', body)
        # An iPhone decides by looking for the word Success.
        self.assertNotIn('Success', body)
        self.assertIn('no-store', reply.headers.get('Cache-Control', ''))

    def test_new_android_gets_a_page_not_204(self):
        reply = self.get(ANDROID, host='connectivitycheck.gstatic.com')
        self.assertEqual(reply.status_code, 200)
        self.assertGreater(len(reply.get_data()), 200)

    def test_new_windows_and_firefox_do_not_get_their_answer(self):
        self.assertNotIn('Microsoft Connect Test',
                         self.get(WINDOWS, host='www.msftconnecttest.com').get_data(as_text=True))
        self.assertNotEqual(self.get(FIREFOX, host='detectportal.firefox.com').get_data(as_text=True), 'success\n')

    def test_new_phone_gets_welcome_page_for_any_address(self):
        for path in ('/', '/index.html', '/some/page?x=1', '/redirect'):
            reply = self.get(path, host='example.com')
            self.assertEqual(reply.status_code, 200, path)
            self.assertIn('Shelter Information', reply.get_data(as_text=True), path)

    def test_welcome_page_needs_nothing_from_outside(self):
        body = self.get(APPLE).get_data(as_text=True)
        self.assertNotIn('http://', body)
        self.assertNotIn('https://', body)
        self.assertNotIn('<script', body)
        self.assertNotIn('<link', body)

    # -- the button ----------------------------------------------------------

    def test_button_then_every_check_gets_its_answer(self):
        # 22 Nov 2026 (one button): the button releases the phone and goes straight to the station's home page
        tapped = self.tap_button()
        self.assertEqual(tapped.status_code, 303)
        self.assertEqual(tapped.headers['Location'], 'http://kj6ttn.com/')
        # a phone that comes back to the pop-up later still gets the "you are connected" page
        again = self.client.get('/captive/release', headers={'Host': 'captive.apple.com', 'X-Real-IP': PHONE})
        self.assertEqual(again.status_code, 200)
        self.assertIn('You are connected', again.get_data(as_text=True))
        self.assertIn('href="http://kj6ttn.com/"', again.get_data(as_text=True))

        apple = self.get(APPLE)
        self.assertEqual(apple.status_code, 200)
        self.assertEqual(apple.get_data(as_text=True),
                         '<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>')
        self.assertTrue(apple.headers['Content-Type'].startswith('text/html'))

        android = self.get(ANDROID, host='connectivitycheck.gstatic.com')
        self.assertEqual(android.status_code, 204)
        self.assertEqual(android.get_data(), b'')
        self.assertEqual(self.get('/gen_204', host='www.google.com').status_code, 204)

        self.assertEqual(self.get(WINDOWS, host='www.msftconnecttest.com').get_data(as_text=True),
                         'Microsoft Connect Test')
        self.assertEqual(self.get('/ncsi.txt', host='www.msftncsi.com').get_data(as_text=True), 'Microsoft NCSI')
        self.assertEqual(self.get(FIREFOX, host='detectportal.firefox.com').get_data(as_text=True), 'success\n')
        self.assertIn('captive-portal', self.get('/canonical.html', host='detectportal.firefox.com').get_data(as_text=True))
        self.assertEqual(self.get('/library/test/success.html', host='www.apple.com').status_code, 200)

    def test_button_works_as_a_plain_link_too(self):
        self.assertEqual(self.get('/captive/release').status_code, 200)
        self.assertIn('Success', self.get(APPLE).get_data(as_text=True))

    def test_button_releases_only_the_phone_that_tapped(self):
        self.tap_button(PHONE)
        self.assertIn('Success', self.get(APPLE, address=PHONE).get_data(as_text=True))
        self.assertNotIn('Success', self.get(APPLE, address=OTHER_PHONE).get_data(as_text=True))

    def test_released_phone_asking_for_anything_else_is_sent_to_the_site(self):
        self.tap_button()
        for path in ('/', '/index.html', '/redirect'):
            reply = self.get(path, host='192.168.10.83')
            self.assertEqual(reply.status_code, 302, path)
            self.assertEqual(reply.headers['Location'], 'http://kj6ttn.com/', path)

    def test_redirect_never_follows_the_address_asked_for(self):
        self.tap_button()
        reply = self.get('//evil.example/', host='evil.example')
        self.assertEqual(reply.headers.get('Location'), 'http://kj6ttn.com/')

    # -- other networks ------------------------------------------------------

    def test_staff_and_wired_devices_never_see_the_page(self):
        for address in (STAFF, LAPTOP, '192.168.10.83', '192.168.216.1', '192.168.211.254'):
            self.assertIn('Success', self.get(APPLE, address=address).get_data(as_text=True), address)
            self.assertEqual(self.get(ANDROID, address=address).status_code, 204, address)
            self.assertEqual(self.get('/', address=address).status_code, 302, address)

    def test_edges_of_the_shelter_range(self):
        for address in ('192.168.212.0', '192.168.212.16', '192.168.215.254', '192.168.215.255'):
            self.assertNotIn('Success', self.get(APPLE, address=address).get_data(as_text=True), address)

    def test_more_than_one_network_and_a_mistyped_one(self):
        os.environ['CAPTIVE_NETWORKS'] = '192.168.212.0/22, not-a-range, 10.99.0.0/24,'
        self.assertNotIn('Success', self.get(APPLE, address='10.99.0.7').get_data(as_text=True))
        self.assertNotIn('Success', self.get(APPLE, address=PHONE).get_data(as_text=True))
        self.assertIn('Success', self.get(APPLE, address=STAFF).get_data(as_text=True))

    def test_no_address_or_nonsense_is_let_through_not_trapped(self):
        self.assertEqual(self.client.get(ANDROID, headers={'X-Real-IP': 'garbage'}).status_code, 204)
        self.assertEqual(self.client.get(ANDROID, headers={'X-Real-IP': ''}).status_code, 204)

    # -- time ----------------------------------------------------------------

    def test_release_runs_out(self):
        os.environ['CAPTIVE_RELEASE_HOURS'] = '12'
        cp.release(PHONE, now=time.time() - 11 * 3600)
        self.assertIn('Success', self.get(APPLE).get_data(as_text=True))
        cp.release(PHONE, now=time.time() - 13 * 3600)
        self.assertNotIn('Success', self.get(APPLE).get_data(as_text=True))

    def test_bad_release_hours_fall_back(self):
        for value in ('abc', '0', '-3'):
            os.environ['CAPTIVE_RELEASE_HOURS'] = value
            self.assertEqual(cp.release_seconds(), 12 * 3600.0, value)

    def test_clock_set_back_does_not_release_for_ever(self):
        cp.release(PHONE, now=time.time() + 5 * 3600)
        self.assertNotIn('Success', self.get(APPLE).get_data(as_text=True))

    # -- restarts and the data folder ---------------------------------------

    def test_release_survives_a_restart(self):
        self.tap_button()
        self.assertTrue(os.path.exists(os.path.join(self.folder, 'released.json')))
        cp.reset_for_tests()          # what a restart does to memory
        self.assertIn('Success', self.get(APPLE).get_data(as_text=True))

    def test_broken_saved_list_is_ignored(self):
        with open(os.path.join(self.folder, 'released.json'), 'w') as handle:
            handle.write('{ not json')
        self.assertNotIn('Success', self.get(APPLE).get_data(as_text=True))
        self.tap_button()
        self.assertIn('Success', self.get(APPLE).get_data(as_text=True))

    def test_unwritable_data_folder_still_works(self):
        os.environ['CAPTIVE_STATE_DIR'] = os.path.join(self.folder, 'settings.json', 'nope')
        with open(os.path.join(self.folder, 'settings.json'), 'w') as handle:
            handle.write('{}')
        cp.reset_for_tests()
        self.assertEqual(self.tap_button().status_code, 303)
        self.assertIn('Success', self.get(APPLE).get_data(as_text=True))

    def test_old_entries_are_dropped_when_the_list_is_full(self):
        saved = cp.MAX_REMEMBERED
        cp.MAX_REMEMBERED = 3
        try:
            now = time.time()
            for index in range(5):
                cp.release('192.168.213.%d' % index, now=now - 100 + index)
            self.assertFalse(cp.is_released('192.168.213.0'))
            self.assertFalse(cp.is_released('192.168.213.1'))
            self.assertTrue(cp.is_released('192.168.213.4'))
        finally:
            cp.MAX_REMEMBERED = saved

    # -- settings ------------------------------------------------------------

    def test_pass_mode_shows_no_page(self):
        self.write_settings(mode='pass')
        self.assertIn('Success', self.get(APPLE).get_data(as_text=True))
        self.assertEqual(self.get(ANDROID).status_code, 204)

    def test_texts_can_be_changed_without_a_restart(self):
        self.assertIn('Shelter Information', self.get(APPLE).get_data(as_text=True))
        self.write_settings(title='Simi Valley Shelter', message='Welcome.', button='Go',
                            site_url='https://example.org/', site_name='example.org', site_label='Open it')
        body = self.get(APPLE).get_data(as_text=True)
        self.assertIn('Simi Valley Shelter', body)
        self.assertIn('>Go<', body)
        tapped = self.tap_button().get_data(as_text=True)
        self.assertIn('href="https://example.org/"', tapped)
        self.assertIn('example.org', tapped)
        self.assertEqual(self.get('/').headers['Location'], 'https://example.org/')

    def test_text_is_shown_as_text_not_as_code(self):
        self.write_settings(title='<script>alert(1)</script>', message='a & b')
        body = self.get(APPLE).get_data(as_text=True)
        self.assertNotIn('<script>alert', body)
        self.assertIn('&lt;script&gt;', body)

    def test_bad_settings_are_ignored(self):
        self.write_settings(mode='sideways', site_url='javascript:alert(1)', title='   ', button=7)
        body = self.get(APPLE).get_data(as_text=True)
        self.assertIn('Shelter Information', body)
        self.assertIn('>Go to the shelter page<', body)
        self.assertEqual(self.tap_button().headers['Location'], 'http://kj6ttn.com/')
        with open(os.path.join(self.folder, 'settings.json'), 'w') as handle:
            handle.write('nonsense')
        self.assertIn('Shelter Information', self.get(APPLE, address=OTHER_PHONE).get_data(as_text=True))

    def test_environment_can_set_the_site(self):
        os.environ['CAPTIVE_SITE_URL'] = 'http://shelter.local/'
        os.environ['CAPTIVE_SITE_NAME'] = 'shelter.local'
        self.assertIn('href="http://shelter.local/"', self.tap_button().get_data(as_text=True))

    # -- the operator's status page -----------------------------------------

    def test_status_page(self):
        before = self.get('/captive/status').get_json()
        self.assertEqual(before['your_address'], PHONE)
        self.assertTrue(before['on_welcome_network'])
        self.assertFalse(before['released'])
        self.assertTrue(before['would_see_welcome_page'])
        self.assertEqual(before['welcome_networks'], ['192.168.212.0/22'])
        self.tap_button()
        after = self.get('/captive/status').get_json()
        self.assertTrue(after['released'])
        self.assertFalse(after['would_see_welcome_page'])
        self.assertEqual(after['phones_remembered'], 1)
        staff = self.get('/captive/status', address=STAFF).get_json()
        self.assertFalse(staff['on_welcome_network'])
        self.assertFalse(staff['would_see_welcome_page'])


    # -- captive portal API (DHCP option 114) --------------------------------

    def test_api_says_captive_until_the_button_then_not(self):
        r = self.get('/captive/api', host='kj6ttn.com')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, 'application/captive+json')
        self.assertIn('no-store', r.headers['Cache-Control'])
        body = json.loads(r.get_data(as_text=True))
        self.assertTrue(body['captive'])
        self.assertEqual(body['user-portal-url'], 'https://kj6ttn.com/captive/welcome')
        self.assertTrue(body['venue-info-url'].startswith('http'))
        self.tap_button(host='kj6ttn.com')
        body = json.loads(self.get('/captive/api', host='kj6ttn.com').get_data(as_text=True))
        self.assertFalse(body['captive'])

    def test_api_never_captive_for_staff_or_when_switched_off(self):
        body = json.loads(self.get('/captive/api', address=STAFF, host='kj6ttn.com').get_data(as_text=True))
        self.assertFalse(body['captive'])
        self.write_settings(mode='pass')
        body = json.loads(self.get('/captive/api', host='kj6ttn.com').get_data(as_text=True))
        self.assertFalse(body['captive'])

    def test_api_portal_address_must_be_secure(self):
        self.write_settings(portal_url='http://192.168.10.83/captive/welcome')
        body = json.loads(self.get('/captive/api', host='kj6ttn.com').get_data(as_text=True))
        self.assertEqual(body['user-portal-url'], 'https://kj6ttn.com/captive/welcome')
        self.write_settings(portal_url='https://shelter.example/captive/welcome')
        body = json.loads(self.get('/captive/api', host='kj6ttn.com').get_data(as_text=True))
        self.assertEqual(body['user-portal-url'], 'https://shelter.example/captive/welcome')

    def test_sign_in_page_from_the_api(self):
        page = self.get('/captive/welcome', host='kj6ttn.com').get_data(as_text=True)
        self.assertIn('/captive/release', page)
        self.tap_button(host='kj6ttn.com')
        page = self.get('/captive/welcome', host='kj6ttn.com').get_data(as_text=True)
        self.assertNotIn('/captive/release', page)
        self.assertIn('You are connected', page)


if __name__ == '__main__':
    unittest.main(verbosity=1)
