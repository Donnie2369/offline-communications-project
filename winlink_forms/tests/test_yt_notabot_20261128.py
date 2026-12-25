"""28 Nov 2026: YouTube "Sign in to confirm you're not a bot".

The QTH's internet address was refused by YouTube after several channels in two days, and the waiting YouTube
copies kept starting every 6 hours, which made it worse.  Now:
  * one video at a time, with a pause between videos, and the copy's downloader (yt-dlp) brought up to date;
  * a running copy that keeps getting "not a bot" is stopped at once, and YouTube copies rest for 24 hours;
  * a copy that ends with "not a bot" anywhere in its log says so plainly, and rests YouTube copies too;
  * cookies from a spare signed-in account can be saved (set-youtube-cookies) and are handed to each copy.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import zim_maker  # noqa: E402

BOT = "ERROR: [youtube] abc: Sign in to confirm you’re not a bot. Use --cookies-from-browser\n"


class FakeDocker:
    def __init__(self):
        self.created, self.stopped, self.removed, self.log_text = [], [], [], ''
        self.running = {}

    def available(self):
        return True

    def image_present(self, image):
        return True

    def images(self):
        return []

    def create(self, name, config):
        cid = 'c%d' % len(self.created)
        self.created.append((name, config))
        self.running[cid] = True
        return cid

    def start(self, cid):
        pass

    def stop(self, cid):
        self.stopped.append(cid)
        self.running[cid] = False

    def remove(self, cid):
        self.removed.append(cid)

    def logs(self, cid, tail=40):
        if tail == 'all':
            return self.log_text
        return '\n'.join(self.log_text.splitlines()[-int(tail):]) + '\n'

    def inspect(self, cid):
        return {'State': {'Running': self.running.get(cid, False), 'ExitCode': 1, 'Paused': False}}

    def cpu_seconds(self, cid):
        return None


class NotABot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        lib = os.path.join(self.tmp, 'library')
        os.makedirs(os.path.join(lib, 'government'))
        shelves = os.path.join(self.tmp, 'shelves.json')
        json.dump([{'folder': 'government', 'name': 'Government'}], open(shelves, 'w'))
        self.env = {'ZIM_STATE_DIR': os.path.join(self.tmp, 'state'), 'ZIM_LIBRARY': lib,
                    'ZIM_WORK': os.path.join(lib, '.zim-maker'), 'ZIM_WORK_HOST': '/srv/lib/.zim-maker',
                    'ZIM_SECRETS': os.path.join(self.tmp, 'secrets'), 'LIBRARY_SHELVES_FILE': shelves,
                    'ZIM_MIN_FREE_GB': '0', 'ZIM_HEALTH_SECONDS': '0'}
        os.makedirs(self.env['ZIM_SECRETS'])
        open(os.path.join(self.env['ZIM_SECRETS'], 'youtube_api_key'), 'w').write('AIzaSyTESTKEY0123456789abcdefghij\n')
        self.docker = FakeDocker()
        self.m = zim_maker.Maker(zim_maker.Config(self.env), docker=self.docker)
        self.m.free_bytes = lambda: 10 ** 13

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start_copy(self, jid='yt1', url='https://www.youtube.com/channel/UCGIMKh92vaL0_Yc0u4GYhHA'):
        job = {'id': jid, 'kind': 'youtube', 'url': url, 'title': 'Roger Wakefield', 'folder': 'government',
               'since': 'all', 'small': True, 'by': 'admin', 'state': 'queued'}
        self.m.jobs.append(job)
        self.m._start(job)
        return job

    def test_gentle_by_default(self):
        self.start_copy()
        cmd, env = self.docker.created[-1][1]['Cmd'], self.docker.created[-1][1]['Env']
        self.assertEqual(cmd[cmd.index('--concurrency') + 1], '1')
        self.assertIn('Y2Z_SLEEP=5:20', env)
        self.assertIn('Y2Z_UPDATE=1', env)
        self.assertTrue(any(e.startswith('Y2Z_PATCH=') for e in env))
        self.assertFalse(any(e.startswith('Y2Z_COOKIES=') for e in env), 'no cookies unless saved')

    def test_running_copy_stopped_on_repeated_not_a_bot(self):
        job = self.start_copy()
        self.docker.log_text = BOT * 2
        self.m.check_health(job)
        self.assertEqual(job['state'], 'running', 'two refusals: keep going')
        self.docker.log_text = BOT * 3
        self.m.check_health(job)
        self.assertEqual(job['state'], 'failed')
        self.assertIn('not a bot', job['error'])
        self.assertIn(job['container'], self.docker.stopped)
        self.assertTrue(self.m.youtube_paused())
        self.assertGreater(float(self.m.yt_pause['until']), time.time() + 23 * 3600)

    def test_stopped_copy_keeps_the_start_of_its_log(self):
        # 1 Dec 2026: on the QTH the card showed only the refused videos, not whether the downloader was updated
        job = self.start_copy()
        self.docker.log_text = ('DOWNLOADER UPDATED: yt-dlp 2026.11.23\nFORMAT CHANGED: x (a pause)\n'
                                + 'filler line\n' * 400 + BOT * 3)
        self.m.check_health(job)
        self.assertEqual(job['state'], 'failed')
        self.assertIn('DOWNLOADER UPDATED', job['log_tail'])
        self.assertIn('[...]', job['log_tail'])
        self.assertIn('not a bot', job['log_tail'].split('[...]', 1)[1])
        self.assertLessEqual(len(job['log_tail']), 4000)

    def test_finished_copy_with_not_a_bot_says_so(self):
        job = self.start_copy()
        self.docker.running[job['container']] = False
        self.docker.log_text = BOT + 'CRITICAL:More than half of videos failed. exiting\nOSError: Too much videos failed to download\n'
        self.m._watch_one(job)
        self.assertEqual(job['state'], 'failed')
        self.assertIn('refusing this server', job['error'])
        self.assertTrue(self.m.youtube_paused())

    def test_other_failures_unchanged(self):
        job = self.start_copy()
        self.docker.running[job['container']] = False
        self.docker.log_text = 'OSError: Too much videos failed to download\n'
        self.m._watch_one(job)
        self.assertNotIn('refusing this server', job['error'])
        self.assertFalse(self.m.yt_pause, 'one ordinary failure does not pause')

    def test_cookies_saved_and_handed_to_the_copy_only(self):
        good = ('# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t1800000000\tLOGIN_INFO\tabc\n'
                '.google.com\tTRUE\t/\tTRUE\t1800000000\tSID\tdef\n')
        with mock.patch.dict(os.environ, self.env), mock.patch.object(sys, 'argv', ['zim_maker.py', 'set-youtube-cookies']), \
                mock.patch.object(sys, 'stdin', io.StringIO(good)):
            zim_maker.set_youtube_cookies()
        path = os.path.join(self.env['ZIM_SECRETS'], 'youtube_cookies.txt')
        self.assertEqual(oct(os.stat(path).st_mode & 0o777), '0o600')
        job = self.start_copy()
        env = self.docker.created[-1][1]['Env']
        self.assertIn('Y2Z_COOKIES=/output/.yt-cookies.txt', env)
        copied = os.path.join(self.env['ZIM_WORK'], job['id'], '.yt-cookies.txt')
        self.assertTrue(os.path.exists(copied))
        self.assertNotIn('LOGIN_INFO', json.dumps(self.docker.created[-1][1]), 'the cookies themselves never go in the settings')
        self.m._fail(job, 'x', '')
        self.assertFalse(os.path.exists(copied), 'the copy of the cookies goes with the copy\'s folder')

    def test_bad_cookies_file_refused_and_clear_works(self):
        with mock.patch.dict(os.environ, self.env), mock.patch.object(sys, 'argv', ['zim_maker.py', 'set-youtube-cookies']), \
                mock.patch.object(sys, 'stdin', io.StringIO('hello\n')), self.assertRaises(SystemExit):
            zim_maker.set_youtube_cookies()
        path = os.path.join(self.env['ZIM_SECRETS'], 'youtube_cookies.txt')
        open(path, 'w').write('x')
        with mock.patch.dict(os.environ, self.env), mock.patch.object(sys, 'argv', ['zim_maker.py', 'set-youtube-cookies', 'clear']):
            zim_maker.set_youtube_cookies()
        self.assertFalse(os.path.exists(path))


class OneADay(NotABot):
    """28 Nov 2026: at most one YouTube copy starts per ZIM_YT_SPACING_HOURS (24); websites are not limited."""
    def queue(self, jid, retry=False):
        job = {'id': jid, 'kind': 'youtube', 'url': 'https://www.youtube.com/channel/UCGIMKh92vaL0_Yc0u4GYhHA',
               'title': 'Ch ' + jid, 'folder': 'government', 'since': 'all', 'small': True, 'by': 'admin',
               'state': 'queued'}
        if retry:
            job['now'] = True
        self.m.jobs.append(job)
        return job

    def test_second_channel_waits_a_day(self):
        now = [1_000_000.0]
        self.m.clock = lambda: now[0]
        a, b = self.queue('aa1'), self.queue('bb2')
        self.m.start_next()
        self.assertEqual(a['state'], 'running')
        self.docker.running[a['container']] = False
        a['state'] = 'failed'
        now[0] += 3600
        self.m.start_next()
        self.assertEqual(b['state'], 'queued')
        self.assertTrue(b.get('waiting_until'))
        st = json.load(open(os.path.join(self.env['ZIM_STATE_DIR'], 'jobs.json')))
        self.assertEqual(st['yt_last_start'], 1_000_000.0, 'remembered even if the list is cleared')
        self.m.write_status()
        self.assertTrue(json.load(open(os.path.join(self.env['ZIM_STATE_DIR'], 'status.json')))['yt_next_start'])
        now[0] += 23 * 3600 + 1
        self.m.start_next()
        self.assertEqual(b['state'], 'running')
        self.assertNotIn('waiting_until', b)

    def test_retry_starts_now(self):
        now = [2_000_000.0]
        self.m.clock = lambda: now[0]
        a = self.queue('aa1')
        self.m.start_next()
        self.docker.running[a['container']] = False
        a['state'] = 'failed'
        r = self.queue('rr1', retry=True)
        self.m.start_next()
        self.assertEqual(r['state'], 'running')

    def test_limit_survives_a_restart(self):
        now = [3_000_000.0]
        self.m.clock = lambda: now[0]
        a = self.queue('aa1')
        self.m.start_next()
        a['state'] = 'done'
        self.m.save()
        m2 = zim_maker.Maker(zim_maker.Config(self.env), docker=self.docker, clock=lambda: now[0] + 60)
        m2.free_bytes = lambda: 10 ** 13
        b = {'id': 'bb2', 'kind': 'youtube', 'url': '@ReadyGov', 'title': 'b', 'folder': 'government', 'since': 'all',
             'small': True, 'by': 'admin', 'state': 'queued'}
        m2.jobs.append(b)
        m2.start_next()
        self.assertEqual(b['state'], 'queued')

    def test_zero_turns_it_off(self):
        self.m.cfg.yt_spacing_hours = 0
        a, b = self.queue('aa1'), self.queue('bb2')
        self.m.start_next()
        a['state'] = 'done'
        self.m.start_next()
        self.assertEqual(b['state'], 'running')


class StartUpScript(unittest.TestCase):
    """The shell part, with stand-in pip and youtube2zim."""
    def run_sh(self, pip_ok):
        b = tempfile.mkdtemp()
        for name, body in (('youtube2zim', 'for a; do printf "[%s] " "$a"; done; echo'),
                           ('pip', 'exit %d' % (0 if pip_ok else 1))):
            p = os.path.join(b, name)
            open(p, 'w').write('#!/bin/sh\n' + body + '\n')
            os.chmod(p, 0o755)
        env = dict(os.environ, PATH=b + os.pathsep + os.environ['PATH'], Y2Z_UPDATE='1', Y2Z_PATCH='')
        r = subprocess.run(['sh', '-c', zim_maker.YT_FORMAT_PATCH, 'sh', 'youtube2zim', '--id', 'UCx'],
                           env=env, capture_output=True, text=True, timeout=60)
        shutil.rmtree(b, ignore_errors=True)
        return r.stdout

    def test_update_failure_does_not_stop_the_copy(self):
        out = self.run_sh(False)
        self.assertIn('DOWNLOADER UPDATE FAILED', out)
        self.assertIn('[--id] [UCx]', out)

    def test_update_success_said(self):
        self.assertIn('DOWNLOADER UPDATED', self.run_sh(True))


if __name__ == '__main__':
    unittest.main()
