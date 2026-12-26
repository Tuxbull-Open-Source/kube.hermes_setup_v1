"""The manager shells must use the same presentation and selection rules."""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import tui_layout as ui


class Chrome(unittest.TestCase):
    def test_scoped_cursor(self):
        rows = ui.action_columns([('> V Inspect', 'cursor')], ['Selected snapshot'], 120, 12, 'Esc Back')
        screen = SimpleNamespace(colors={}, c=SimpleNamespace(A_REVERSE=1, A_DIM=2, A_BOLD=4))
        screen.draw = lambda lines, width: setattr(screen, 'rows', lines)
        ui.paint(screen, rows, 120)
        line, (start, end, attr) = screen.rows[0]
        self.assertEqual(line[start:end].strip(), '> V Inspect')
        self.assertGreater(line.index('Selected snapshot'), end)
        self.assertEqual(attr, 1)

    def test_focus_visible_on_short_terminal(self):
        left = [('Inspection', 'title')] + [(f'  {i}', '') for i in range(10)] + [('> X Delete', 'cursor')]
        for width in (62, 84, 120):
            lines = ui.action_columns(left, ['Global'], width, 6, 'Esc Back')
            self.assertLessEqual(len(lines), 6)
            self.assertTrue(any('> X Delete' in l for l, _ in lines))
            self.assertIn('Esc Back', lines[-1][0])
    def test_explicit_and_safe_actions(self):
        from persona_panels import action_rows
        opts = [('v', 'Inspect'), ('o', 'Compare with another snapshot'), ('c', 'Copy to Global'),
                ('x', 'Delete'), ('b', 'Back')]
        for w, h in [(62, 13), (84, 20), (114, 21), (140, 40)]:
            for i, (key, _) in enumerate(opts):
                rows = action_rows('Setup/example.json', opts, i, w, h)
                self.assertLessEqual(len(rows), h)
                self.assertTrue(all(ui.cells(l) < w for l, _ in rows))
                cursor, = [l for l, style in rows if style == 'cursor']
                self.assertIn('> ' + key.upper() + ' ', cursor)
                self.assertIn('Setup/example.json', ' '.join(l for l, _ in rows))
                if key in ('c', 'x'):
                    self.assertNotIn('Enter Select', rows[-1][0])
                    self.assertIn(key.upper() + ' ', rows[-1][0])
