"""28 Nov 2026: the Translator card's voices button says what it does.

With no voices yet it reads "Download them"; once voices are here it reads "Check for missing or updated voices",
because download_voices() skips files already present at the right size (it never downloads them again).
"""
import os
import unittest

from jinja2 import Environment, FileSystemLoader

HERE = os.path.dirname(os.path.abspath(__file__))
env = Environment(loader=FileSystemLoader(os.path.join(HERE, '..', 'templates')))
env.globals['url_for'] = lambda *a, **k: '/x'
BASE = dict(better_state='ready', alive=True, better_progress={}, voices_progress={})


def render(**svc):
    return env.get_template('media/_speech.html').render(svc=dict(BASE, **svc))


class VoicesButton(unittest.TestCase):
    def test_no_voices_says_download(self):
        html = render(voices_state='', voice_rows=[])
        self.assertIn('Download them (about 130 MB', html)
        self.assertNotIn('Check for missing', html)

    def test_voices_here_says_check(self):
        html = render(voices_state='ready', voice_rows=[{'lang': 'English', 'female': {'name': 'kristin'}, 'male': {'name': 'norman'}}])
        self.assertIn('Check for missing or updated voices', html)
        self.assertNotIn('Download again', html)
        self.assertNotIn('Download them', html)

    def test_no_button_while_downloading(self):
        html = render(voices_state='downloading', voice_rows=[])
        self.assertNotIn('Check for missing', html)
        self.assertNotIn('Download them', html)


if __name__ == '__main__':
    unittest.main()
