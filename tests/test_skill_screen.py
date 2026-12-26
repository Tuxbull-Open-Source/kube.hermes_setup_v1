"""Exercise the real first-install screen and CLI without a gateway."""
import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))

import skill_screen
import starter
from skill_catalog import InitialSelection, classify, digest


class SkillScreen(unittest.TestCase):
    def setUp(self):
        self.view = InitialSelection(ROOT, starter.ADMINISTRATOR)
        self.view.namespace = 'test'
        self.view.addon = 'disabled'

    def test_removed_option_is_not_advertised_or_dispatched(self):
        def cli(flag):
            return subprocess.run(['bash', 'maintenance.sh', '--config', '/missing/instance.json',
                                   'skill', 'manage', flag], cwd=ROOT, input='', text=True,
                                  capture_output=True, timeout=10)
        help_result = cli('--help')
        self.assertEqual(help_result.returncode, 0)
        self.assertIn('--initial', help_result.stdout)
        self.assertNotIn('--demo', help_result.stdout)
        self.assertEqual(cli('--demo').returncode, 2)

    def test_full_names_and_first_install_controls(self):
        out = io.StringIO()
        selected = self.view.selection.copy()
        with patch('sys.stdin', io.StringIO('/tbo-installer-testing\nx\ns\nb\nr\nq\n')), contextlib.redirect_stdout(out):
            self.assertIsNone(skill_screen.show(self.view))
        self.assertEqual(self.view.selection, selected)
        first, preview = out.getvalue().split(' PLAN PREVIEW', 1)
        self.assertIn(' [x] tbo-linux-triage ', first)
        self.assertIn('>[x] tbo-installer-testing ', first)
        self.assertIn('First install only. Ansible add-on: disabled', preview)
        self.assertIn('tbo-installer-testing', preview)

    def test_narrow_terminal_keeps_the_entire_name_and_action(self):
        name = max(self.view.entries, key=len)
        self.view.entries = {name: self.view.entries[name]}
        win = SimpleNamespace(getmaxyx=lambda: (13, 62), get_wch=lambda: 'q')
        keys = SimpleNamespace(KEY_UP=1, KEY_DOWN=2, KEY_NPAGE=3, KEY_PPAGE=4,
                               KEY_ENTER=5, KEY_BACKSPACE=6, KEY_RESIZE=7, A_BOLD=8, A_REVERSE=9, A_DIM=10)
        rows = []
        def draw(lines, width):
            rows.extend(text[:width-1] for text, style in lines if style == keys.A_REVERSE)
            self.assertLessEqual(len(lines), 13)
        skill_screen.interact(self.view, SimpleNamespace(c=keys, win=win, colors={}, draw=draw))
        self.assertIn(name, ' '.join(rows))
        self.assertIn(self.view.entries[name].source.replace('Administrator', 'Admin'), ' '.join(rows))

    def test_catalog_and_selection_defaults(self):
        self.assertEqual(len(self.view.entries), 21)
        self.assertEqual(self.view.entries['tbo-tmux-team-shell'].source, 'Optional')
        self.assertNotIn('tbo-tmux-team-shell', self.view.selection)
        self.assertEqual(len(self.view.selection), 11)
        for name in ('tbo-installer-testing', 'tbo-git-publication-safety'):
            self.view.toggle(name)
        self.assertEqual(len(self.view.selection), 13)
        self.assertEqual(len(self.view.entries['tbo-git-publication-safety'].files), 5)
        self.view.reset()
        self.assertEqual(len(self.view.selection), 11)
        self.assertEqual(len(InitialSelection(ROOT, starter.ARCHITECT).selection), 10)
        self.assertFalse(InitialSelection(ROOT, 'none').selection)

    def test_matching_whole_bundle_and_unknown_origin(self):
        initial = digest({'SKILL.md': b'a', 'references/example.md': b'b'})
        local = dict(initial, extra='c')
        self.assertEqual(classify(initial, initial, None), 'Matches')
        self.assertEqual(classify(initial, local, None), 'Unknown')
        self.assertEqual(classify(initial, local, initial), 'Modified')
        self.assertEqual(classify(local, initial, initial), 'Update')
        self.assertEqual(classify(dict(initial, extra='d'), local, initial), 'Diverged')
        self.assertEqual(classify(initial, digest({'SKILL.md': b'a'}), initial), 'Incomplete')
        self.assertEqual(classify(initial, None, initial), 'Removed')
        self.assertEqual(classify(initial, None, None), 'Available')
