"""Offline installer guidance: no operator settings or cluster required."""
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from test_ms1 import CONFIG, app
import test_walkthrough
import configure_guidance as guide
from setup_screen import Screen
from test_setup_cursor import Window


class Guidance(unittest.TestCase):
    def test_existing_and_inconclusive_results(self):
        uid = CONFIG['installation_id']
        owned = 'test|' + uid + '|Active'
        live = 'gateway|' + uid + '|' + app.IMAGE
        for replies, expected in (([owned, live], 'Existing gateway'), ([owned, ''], 'Gateway missing'),
                                  (['test||Active'], 'Check ownership/phase'), (['test|' + uid + '|Terminating'], 'Check ownership/phase'),
                                  ([owned, 'gateway|other|' + app.IMAGE], 'Check gateway/image'),
                                  ([ValueError('denied')], 'Unknown'), ([owned, OSError()], 'Unknown')):
            with self.subTest(expected=expected), patch('walkthrough.bounded_read', side_effect=replies) as read:
                result = guide.observe(app, CONFIG, CONFIG)
                self.assertEqual(result[0], expected)
                advice = guide.advice(CONFIG, CONFIG, result, 'my file.json')
                self.assertNotIn('./install.sh', advice)
                self.assertIn("--config 'my file.json'", advice)
                if expected == 'Existing gateway':
                    self.assertIn('plan --version v1.0.2', advice)
                else:
                    self.assertNotIn('upgrade PLAN', advice)
                for call in read.call_args_list:
                    self.assertIn('--ignore-not-found', call.args[0])
                    self.assertIn('get', call.args[0])
                    self.assertNotIn('secret', str(call).lower())

    def test_classification(self):
        for key in app.OPERATOR_FIELDS:
            if key != 'session_token_auth':
                self.assertEqual(guide.category(key, 'Namespace absent', False), 'ready')
        self.assertEqual(guide.category('namespace', 'Namespace absent', True), 'locked')
        self.assertEqual(guide.category('storage_size', 'Existing gateway', True), 'locked')
        self.assertEqual(guide.category('ssh_keygen', 'Existing gateway', True), 'review')
        self.assertEqual(guide.category('skills_write_approval', 'Unknown', True), '?')

    def test_menu_colors_and_text_fallback(self):
        class Menu(Window):
            getch = Window.get_wch

        for disabled in (True, False):
            window = Menu([258, 10])
            curses = SimpleNamespace(A_BOLD=1, A_REVERSE=2, KEY_UP=259, KEY_DOWN=258, KEY_ENTER=343,
                                     has_colors=lambda: True, start_color=lambda: None, use_default_colors=lambda: None,
                                     COLORS=256, COLOR_RED=1, COLOR_GREEN=2, COLOR_YELLOW=3,
                                     init_pair=lambda *args: None, color_pair=lambda index: index * 16)
            with patch.dict(os.environ, {'NO_COLOR': '1'} if disabled else {}, clear=True):
                screen = Screen(window, curses)
                screen.target_state = 'Existing gateway'
                screen.saved_identity = True
                details = {'Options': [('namespace', '*Namespace'), ('ssh_keygen', 'SSH keys'),
                                       ('skills_write_approval', 'Skill approval')]}
                with patch.object(screen, 'draw', wraps=screen.draw) as draw:
                    self.assertEqual(screen.choose('Setup menu', [('Options', '', 'Options')], 'Options', details),
                                     ('Options', 'namespace'))
                rows = draw.call_args.args[0]
                styles = [next(style for line, style in rows if '[' + tag + ']' in line)
                          for tag in ('locked', 'review', 'ready')]
                self.assertTrue(styles[0] & curses.A_REVERSE)
                self.assertEqual(len(set(style // 16 for style in styles)), 1 if disabled else 3)

    def test_deleted_namespace_is_not_an_upgrade(self):
        cli = test_walkthrough.Walkthrough()
        self.addCleanup(cli.doCleanups)
        cli.setUp()
        cli.fake_tools()
        cli.config.parent.mkdir(mode=0o700)
        cli.config.write_text(json.dumps(dict(CONFIG, skills_write_approval=True, session_token_auth=True)))
        cli.config.chmod(0o600)
        before = cli.config.read_bytes()
        result = cli.run_walk('\n' * 14 + 'yes\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Namespace absent', result.stdout)
        self.assertIn('HERMES_SETUP_SESSION_TOKEN_AUTH=false', result.stdout)
        self.assertIn('./install.sh --config', result.stdout)
        self.assertIn('new storage', result.stdout)
        self.assertEqual(cli.config.read_bytes(), before)
        queries = [json.loads(row) for row in cli.log.read_text().splitlines()]
        self.assertEqual(sum('namespace' in row for row in queries), 1)
