"""Offline keyboard and viewport contracts for setup and persona screens."""
from contextlib import nullcontext
import curses
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from test_setup_cursor import Window
from setup_screen import Screen


class Terminal(Window):
    getch = Window.get_wch
    size = (12, 80)

    def clrtoeol(self):
        self.rows[self.cursor[0]] = ''

    def getmaxyx(self):
        return self.size


class Navigation(unittest.TestCase):
    def screen(self, keys, size=(12, 80)):
        win = Terminal(keys)
        win.size = size
        with patch.dict('os.environ', {'NO_COLOR': '1'}):
            return Screen(win, curses)

    def test_setup_root_keeps_edits_and_selection_until_explicit_quit(self):
        for width in (62, 79, 80, 119, 120, 159, 160):
            screen = self.screen([curses.KEY_DOWN, 27, 10], (12, width))
            choices = [('Context', '', 'Context')]
            details = {'Context': [('context', '*Context: example')]}
            self.assertEqual(screen.choose('Setup menu', choices, 'Context', details), ('Context', 'context'))
            rows = screen.win.frames[-1][0]
            self.assertIn('2/2', ' '.join(rows[i] for i in range(8, 12)))
            self.assertIn('Q quit', ' '.join(rows.values()))
            self.assertIn('example', rows[0])
            screen.win.keys = iter([ord('q')])
            self.assertEqual(screen.choose('Setup menu', choices, 'Context', details), 'Cancel')

    def test_review_selection_requires_explicit_save(self):
        screen = self.screen([curses.KEY_DOWN, 10, 27])
        self.assertFalse(screen.decision('Review configuration', 'Return to editing', 'Save configuration'))
        self.assertIn('S save', ' '.join(screen.win.frames[-1][0].values()))
        screen.win.keys = iter([ord('2'), ord('s')])
        self.assertTrue(screen.decision('Review configuration', 'Return to editing', 'Save configuration'))

    def test_return_to_cancelled_field(self):
        screen = self.screen([curses.KEY_DOWN, 10, '\x1b', 10])
        args = ('Setup menu', [('Context', '', 'Context')], 'Context', {'Context': [('context', '*Context: lab')]})
        selected = screen.choose(*args)
        self.assertEqual(screen.input('Context'), ':back')
        self.assertEqual(screen.choose(*args), selected)

    def test_browser_resize_keeps_payload_and_empty_state_is_not_selectable(self):
        import persona_browser as browser
        screen = self.screen([curses.KEY_END, curses.KEY_UP, curses.KEY_RESIZE, '\n', '\x1b'], (8, 62))
        with patch.object(screen.win, 'getmaxyx', side_effect=[(8, 62)] * 3 + [(12, 160)] * 2):
            visited = []
            browser._menu(screen, 'Files', [('x' * 170, 1, ''), ('target', 2, ''), ('other', 3, '')], visited.append)
        self.assertEqual(visited, [2])
        screen = self.screen(['f', '\n', '\x1b'], (8, 62))
        browser._menu(screen, 'Files', [('one', 1, '')], visited.append, filters=('All', 'Custom'))
        rows = screen.win.frames[-1][0]
        self.assertIn('No matches', ' '.join(rows.values()))
        self.assertNotIn('Enter', ' '.join(rows.values()))
        self.assertIn('Filter: Custom', rows[7])
        self.assertIn('Esc back', rows[6])
        self.assertEqual(visited, [2])

    def test_persona_copy_requires_explicit_shortcut(self):
        import persona_manager as manager
        screen = self.screen(['j', '\n', '\x1b'])
        with patch.object(sys.stdin, 'isatty', return_value=True), patch.object(sys.stdout, 'isatty', return_value=True), \
                patch.dict('os.environ', {'TERM': 'xterm'}), patch.object(manager, 'session', return_value=nullcontext(screen)):
            self.assertEqual(manager.actions({'store': 'Setup', 'path': Path('example')}, False, False), 'b')
        rows = screen.win.frames[-1][0]
        self.assertIn('C copy', ' '.join(rows.values()))
        self.assertIn('2/4', ' '.join(rows.values()))

    def test_private_viewer_enter_stays_and_escape_returns(self):
        import persona_browser as browser
        screen = self.screen(['\n', '\x1b'], (8, 62))
        screen.win.addstr = lambda text, style: screen.win.addnstr(*screen.win.cursor, text, len(text), style)
        self.assertFalse(browser._text(screen, {'text': 'one', 'path': 'SOUL.md'}))
        self.assertEqual(len(screen.win.frames), 2)
        rows = screen.win.frames[-1][0]
        self.assertIn('Private', rows[0])
        self.assertIn('Esc back', ' '.join(rows.values()))
        self.assertIn('Wrap', rows[7])

    def test_manager_escape_cancels_search_then_clears_filter(self):
        import persona_manager as manager
        screen = self.screen(['f', '/', 'x', '\x1b', '\x1b', '\x1b', 'q'], (9, 62))
        with patch.object(sys.stdin, 'isatty', return_value=True), patch.object(sys.stdout, 'isatty', return_value=True), \
                patch.dict('os.environ', {'TERM': 'xterm'}), patch.object(manager, 'session', return_value=nullcontext(screen)), \
                patch.object(manager.ps, 'list_snapshots', return_value=[]), patch.object(manager, 'act') as dispatch, \
                patch('builtins.input', side_effect=AssertionError('unexpected line prompt')):
            self.assertEqual(manager.manage(None, None, Path('absent')), 0)
        dispatch.assert_not_called()
        frames = [' '.join(rows.values()) for rows, _ in screen.win.frames]
        self.assertIn('Filter: Setup', frames[-3])
        self.assertIn('Filter: All', frames[-1])
        self.assertNotIn('Enter Inspect', frames[-1])

    def test_root_browser_needs_explicit_quit(self):
        import persona_browser as browser
        screen = self.screen(['f', '\x1b', '\x1b', 'q'], (9, 80))
        self.assertTrue(browser._menu(screen, 'Compare', [('file', 1, '')], filters=('All', 'Custom'), root=True))
        frames = [' '.join(rows.values()) for rows, _ in screen.win.frames]
        self.assertIn('Esc clear', frames[1])
        self.assertIn('Filter: All', frames[-1])
        self.assertNotIn('Esc back', frames[-1])

    def test_nested_menu_rewrap_on_return(self):
        import persona_browser as browser
        screen = self.screen([curses.KEY_DOWN, '\n', '\n', '\x1b'], (9, 160))
        opened = []

        def resize(value):
            opened.append(value)
            screen.win.size = (9, 62)

        browser._menu(screen, 'Files', [('x' * 150, 1, ''), ('two', 2, '')], resize)
        self.assertEqual(opened, [2, 2])

    def test_line_picker_escape_cancels_without_accepting_next_line(self):
        import choice_menu
        with patch.object(sys.stdin, 'isatty', return_value=False), patch('builtins.print'), \
                patch('builtins.input', side_effect=['\x1b', '']):
            with self.assertRaisesRegex(ValueError, 'cancelled'):
                choice_menu.choose('Starter', [('sample', 's', 'Sample')], 'sample')

    def test_export_note_escape_never_dispatches(self):
        import persona_manager as manager
        with patch.object(manager, 'choose', side_effect=[(0, 'e'), (0, 'q')]), \
                patch.object(manager.ps, 'list_snapshots', return_value=[]), \
                patch('builtins.input', side_effect=['s', '\x1b']), patch.object(manager, 'export') as dispatch:
            self.assertEqual(manager.manage(None, None, Path('absent')), 0)
        dispatch.assert_not_called()
