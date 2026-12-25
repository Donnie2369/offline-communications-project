"""26 Nov 2026: every public Wi-Fi a kit or station hands out gets the welcome pop-up.

The Calls + Info Wi-Fi (192.168.216.0/22) was added to the kit network after the pop-up's Calls list was built
empty, and nothing checked that the two matched, so iPhones on it were told "not captive" (found on the go box
26 Nov 2026).  These checks fail if a public network is added without its pop-up, and check the Calls wording.
"""
import ipaddress
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'setup'))
sys.path.insert(0, os.path.join(ROOT, 'winlink_forms'))

import kit_network  # noqa: E402

PUBLIC = {'info': 'CAPTIVE_NETWORKS', 'calling': 'CAPTIVE_CALLS_NETWORKS'}   # which list each public network belongs in
NOT_PUBLIC = {'devices', 'ops'}   # access points and operators: never the pop-up


def compose_lists(path):
    text = open(os.path.join(ROOT, path)).read()
    out = {}
    for key in ('CAPTIVE_NETWORKS', 'CAPTIVE_CALLS_NETWORKS'):
        m = re.findall(r'^\s*-\s*%s=(.*)$' % key, text, re.M)
        out[key] = [ipaddress.ip_network(x.strip(), strict=False) for v in m for x in v.split(',') if x.strip()]
    return out


class EveryPublicNetworkGetsThePopup(unittest.TestCase):
    def test_kit_networks_are_all_accounted_for(self):
        names = {n[0] for n in kit_network.NETS}
        self.assertEqual(names - set(PUBLIC) - NOT_PUBLIC, set(),
                         'a new kit network: decide whether it gets the pop-up and add it to PUBLIC or NOT_PUBLIC here')

    def test_compose_files_list_each_public_network(self):
        for path in ('docker-compose.yml', 'docker-compose.captive.yml'):
            lists = compose_lists(path)
            for name, vlan, _if, cidr, *_ in kit_network.NETS:
                net = ipaddress.ip_interface(cidr).network
                if name in PUBLIC:
                    self.assertTrue(any(net.subnet_of(x) for x in lists[PUBLIC[name]]),
                                    '%s: %s (%s) missing from %s' % (path, name, net, PUBLIC[name]))
                else:
                    every = lists['CAPTIVE_NETWORKS'] + lists['CAPTIVE_CALLS_NETWORKS']
                    self.assertFalse(any(net.overlaps(x) for x in every),
                                     '%s: %s (%s) must never get the pop-up' % (path, name, net))

    def test_option_114_offered_on_both_public_networks(self):
        p = kit_network.plan(captive_api=True)
        conf = kit_network.dnsmasq_dhcp(p)
        for t in PUBLIC:
            self.assertIn('dhcp-option=tag:%s,114,' % t, conf)


class CallsWording(unittest.TestCase):
    def setUp(self):
        os.environ['CAPTIVE_NETWORKS'] = '192.168.212.0/22'
        os.environ['CAPTIVE_CALLS_NETWORKS'] = '192.168.216.0/22'
        os.environ['CAPTIVE_STATE_DIR'] = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'captive-nets-test-%d' % os.getpid())
        import captive_portal
        self.cp = captive_portal
        self.cp._released.clear()
        self.app = captive_portal.app.test_client()

    def get(self, path, addr):
        return self.app.get(path, environ_base={'REMOTE_ADDR': addr})

    def test_api_says_captive_on_calls_network(self):
        body = self.get('/captive/api', '192.168.219.163').get_json(force=True)
        self.assertTrue(body['captive'])

    def test_calls_page_has_wifi_calling_steps_and_911_note(self):
        html = self.get('/', '192.168.217.40').get_data(as_text=True)
        self.assertIn('Turn on Wi-Fi Calling', html)
        self.assertIn('Settings &rsaquo; Phone &rsaquo; Wi-Fi Calling', html)
        self.assertIn('Calling 911?', html)

    def test_info_page_has_neither(self):
        html = self.get('/', '192.168.213.40').get_data(as_text=True)
        self.assertNotIn('Turn on Wi-Fi Calling', html)
        self.assertNotIn('Calling 911?', html)

    def test_ops_network_never_sees_it(self):
        self.assertFalse(self.get('/captive/api', '192.168.210.60').get_json(force=True)['captive'])


if __name__ == '__main__':
    unittest.main()
