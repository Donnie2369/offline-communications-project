"""28 Nov 2026: YouTube @name addresses are looked up to their channel ID inside the copy's own container.

@MikeHaduckMasonry failed with "Invalid playlistId": youtube2zim only knows channel IDs, old user names and
playlists, and a handle is none of those.  The start-up step in the copy's container asks the YouTube API for the
channel ID and puts it after --id; if that fails it keeps the name (the old behaviour) and says so in the log.
"""
import os
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import zim_maker  # noqa: E402

CMD = ['youtube2zim', '--id', 'MikeHaduckMasonry', '--api-key', 'KEY123', '--name', 'local_x', '--title', 'Mike Haduck']


class Handle(unittest.TestCase):
    def setUp(self):
        self.bin = tempfile.mkdtemp()
        fake = os.path.join(self.bin, 'youtube2zim')
        with open(fake, 'w') as f:
            f.write('#!/bin/sh\nfor a; do printf "[%s] " "$a"; done; echo\n')
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        self.env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ['PATH'])

    def run_sh(self, **env):
        r = subprocess.run(['sh', '-c', zim_maker.YT_FORMAT_PATCH, 'sh'] + CMD, env=dict(self.env, **env),
                           capture_output=True, text=True, timeout=60)
        return r.stdout.strip()

    def test_which_addresses_are_handles(self):
        h = zim_maker.youtube_handle
        self.assertEqual(h('@MikeHaduckMasonry'), 'MikeHaduckMasonry')
        self.assertEqual(h('https://www.youtube.com/@ElectricianU/videos'), 'ElectricianU')
        self.assertEqual(h('Vsauce'), 'Vsauce')
        self.assertEqual(h('https://www.youtube.com/channel/UCGIMKh92vaL0_Yc0u4GYhHA'), '')
        self.assertEqual(h('https://www.youtube.com/playlist?list=PL3rEvTTL-Jm8cBdskZoQaDTlDT4t7F6kp'), '')
        self.assertEqual(h('https://www.youtube.com/user/Vsauce'), '')
        self.assertEqual(h('https://evil.example.com/@x'), '')

    def test_found_id_goes_after_id_and_nothing_else_changes(self):
        out = self.run_sh(Y2Z_HANDLE='MikeHaduckMasonry', Y2Z_RESOLVE="print('UCabcdefghijklmnopqrstuv')")
        self.assertEqual(out, '[--id] [UCabcdefghijklmnopqrstuv] [--api-key] [KEY123] [--name] [local_x] [--title] [Mike Haduck]')

    def test_failed_lookup_keeps_the_name(self):
        out = self.run_sh(Y2Z_HANDLE='MikeHaduckMasonry', Y2Z_RESOLVE="print('MikeHaduckMasonry')")
        self.assertIn('[--id] [MikeHaduckMasonry]', out)

    def test_no_handle_runs_unchanged(self):
        self.assertIn('[--id] [MikeHaduckMasonry] [--api-key] [KEY123]', self.run_sh())

    def test_real_lookup_never_prints_the_key(self):
        r = subprocess.run([sys.executable, '-c', zim_maker.YT_RESOLVE] + CMD,
                           env=dict(os.environ, Y2Z_HANDLE='MikeHaduckMasonry', https_proxy='http://127.0.0.1:9', HTTPS_PROXY='http://127.0.0.1:9'),
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), 'MikeHaduckMasonry')
        self.assertIn('CHANNEL LOOKUP FAILED', r.stderr)
        self.assertNotIn('KEY123', r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
