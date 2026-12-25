"""MS7 live controls on disposable inventory; never dispatch or save."""
import contextlib
import io
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from test_skill_live import LiveFixture, ROOT, app
import skill_live
import skill_runtime
import skill_screen


class Actions(LiveFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        (self.directory / 'SKILL.md').write_text('private edit')
        (self.directory / 'notes').write_text('private addition')
        self.view = view = skill_live.Inventory(app, ROOT, self.c, self.receipt)
        view.consume(skill_runtime.scan(self.home, self.c['installation_id'], view.request(),
                                        image=self.home / 'image', disabled=set()))

    def line(self, keys, saved=None):
        with patch('sys.stdin', io.StringIO(keys)), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertIs(skill_screen.show(self.view), saved)
        self.assertNotIn('private edit', out.getvalue())
        self.assertNotIn('private addition', out.getvalue())
        return out.getvalue()

    def test_explicit_choices_replace_and_clear_one_without_losing_context(self):
        self.view.actions['tbo-installer-testing'] = 'Install'
        output = self.line('/workspace-git\nf\no\n \nu\n \nr\n \nq\nq\n')
        self.assertEqual(self.view.actions, {'tbo-installer-testing': 'Install', self.name: 'Reset'})
        self.assertIn('Pending: Update', output)
        self.assertIn('Pending: Reset', output)
        self.assertIn('Install:1', output)
        self.assertIn('Reset:1', output)
        self.assertIn('Filter: Installed / workspace-git', output)
        self.assertIn('Order: Source', output)
        self.line('/workspace-git\n \nc\nq\n')
        self.assertEqual(self.view.actions, {'tbo-installer-testing': 'Install'})

    def test_explicit_file_routes_back_and_quit(self):
        calls = []
        def show(view, name, screen=None):
            calls.append((view, name, screen))
            return 'quit' if len(calls) == 3 else 'back'
        with patch.dict(sys.modules, skill_inspect=SimpleNamespace(show=show)):
            output = self.line('/workspace-git\nx\n \n \n\nf\nb\n \nd\nd\ns\ny\n')
        self.assertIn('Category:', output)
        self.assertIn('F Files', output)
        self.assertEqual(calls, [(self.view, self.name, None)] * 3)
        self.assertFalse(self.view.actions)

    def test_preview_identifies_losses_and_totals_before_save(self):
        output = self.line('/workspace-git\n \nu\ns\nb\n \nr\ns\ny\n', saved=True)
        _, update, reset = output.split(' PLAN PREVIEW')
        self.assertIn('Preserved: notes', update)
        self.assertIn('Deleted: notes', reset)
        for panel in (update, reset):
            self.assertIn('Overwritten: SKILL.md', panel)
            self.assertIn('Target:', panel)
            self.assertIn('Reference: installer checkout', panel)
            self.assertIn('Total', panel)
        self.assertEqual(self.view.actions, {self.name: 'Reset'})

    def test_top_aligned_keyboard_menu_and_return_to_same_row(self):
        keys = SimpleNamespace(KEY_UP=1, KEY_DOWN=2, KEY_NPAGE=3, KEY_PPAGE=4, KEY_ENTER=5,
                               KEY_BACKSPACE=6, KEY_RESIZE=7, A_BOLD=8, A_REVERSE=9, A_DIM=10)
        commands = iter([*'/workspace', 5, ' ', ' ', 2, 2, 5, 'q'])
        frames = []
        def draw(lines, width):
            self.assertLessEqual(len(lines), 21)
            frames.append([s[:width-1] for s, style in lines])
        win = SimpleNamespace(getmaxyx=lambda: (21, 84), get_wch=lambda: next(commands))
        skill_screen.interact(self.view, SimpleNamespace(c=keys, win=win, colors={}, draw=draw))
        self.assertEqual(self.view.actions, {self.name: 'Update'})
        menu = frames[-2]
        self.assertTrue(menu[0].strip().startswith('Inspection'))
        self.assertIn(self.name, menu[0])
        self.assertTrue(any(line.startswith('       ') and '> U Update' in line for line in menu))
        self.assertIn('Reference: installer checkout', '\n'.join(menu))
        self.assertIn('Modified:1', '\n'.join(menu))
        self.assertIn('Local-only:1', '\n'.join(menu))
        self.assertIn('keep local-only', '\n'.join(menu))
        self.assertIn('delete local-only', '\n'.join(menu))
        self.assertIn('Filter: All / workspace', '\n'.join(frames[-1]))

    def test_read_only_menu_blocks_hidden_keys_and_explains_why(self):
        for source, state, reason in [('Custom', 'Installed', 'catalog'), ('GitHub', 'Installed', 'catalog'),
                                      ('Stock', 'Update', 'adapter'), ('TBO', 'Conflict', 'Conflict')]:
            with self.subTest(source=source):
                self.view.sources[self.name], self.view.states[self.name] = source, state
                output = self.line('/workspace-git\n \ni\nu\nr\nx\nc\ns\ny\nb\nq\n')
                self.assertIn('Read-only:', output)
                self.assertIn(reason, output.split('Read-only:')[1].splitlines()[0])
                self.assertNotIn('X Remove', output)
                self.assertEqual('D Diff' in output, source == 'Stock')
                self.assertFalse(self.view.actions)

    def test_line_arrows_and_escape_keep_the_pending_action(self):
        output = self.line('/installer-testing\n \n\x1b[B\n\x1b[B\n\n \n\x1b\nq\n')
        self.assertIn('Pending: Install', output)
        self.assertEqual(self.view.actions, {'tbo-installer-testing': 'Install'})
