"""Pure Persona Manager inventory and terminal layout contracts."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import persona_layout as layout
from tui_layout import cells


def inventory():
    first = dict(store='Setup', path=Path('setup/a.json'), valid=True, namespace='界lab',
                 exported_at='2026-03-04T05:06:07Z', skills=12, size=1536, note='training')
    return [first, dict(first, store='Global', path=Path('global/a.json'), namespace='alpha',
                        exported_at='2026-04-04T05:06:07Z', note='Other'),
            dict(first, valid=False, path=Path('setup/b.json'), namespace=None, skills=None,
                 exported_at=None, note=None)]


class PersonaLayout(unittest.TestCase):
    def test_newest_first_and_selection_by_path(self):
        rows = inventory()
        selected = rows[0]['path']
        self.assertEqual(layout.listing(rows, selected), ([rows[1], rows[0], rows[2]], 1))
        for order in layout.ORDERS:
            shown, pos = layout.listing(rows, selected, order=order)
            self.assertIs(shown[pos], rows[0])
        self.assertEqual(layout.listing(rows, selected, scope='Global'), ([rows[1]], 0))
        self.assertEqual(layout.listing(rows, selected, query='TRAIN'), ([rows[0]], 0))
        self.assertEqual(layout.listing(rows, selected, query='absent'), ([], 0))

    def test_wide_inventory_and_line_fallback(self):
        rows = inventory()
        for height in (24, None):
            lines, room = layout.overview(rows, rows, 0, 120, height)
            text = '\n'.join(line for line, _ in lines)
            for token in ('TBO PERSONA MANAGER', 'TARGET', 'INVENTORY', 'Offline', '3 snapshots',
                          'Setup: 2', 'Global: 1', 'Invalid: 1', 'Selected: Setup/a.json',
                          'ACTIONS', 'STATUS', 'O Sort', 'Order: Newest', 'Filter: All'):
                self.assertIn(token, text)
            self.assertNotIn('E Export', text)
            header = next(line for line, _ in lines if 'EXPORTED UTC' in line)
            row = next(line for line, style in lines if style == 'cursor')
            for title, value in [('STORE', 'Setup'), ('NAMESPACE', '界lab'), ('EXPORTED UTC', '2026-03-04 05:06:07'),
                                 ('SKILLS', '12'), ('SIZE', '1.5 KiB'), ('NOTE', 'training')]:
                self.assertEqual(header.index(title), cells(row[:row.index(value)]))
            self.assertTrue(any(style == 'locked' and 'Invalid' in line for line, style in lines))
            self.assertGreaterEqual(room, len(rows))

    def test_compact_configured_paging_and_empty_results(self):
        rows = inventory() * 8
        for width, height in ((24, 6), (40, 12), (60, 16), (80, 12), (96, 19), (105, 20)):
            lines, room = layout.overview(rows, rows, 19, width, height, configured=True,
                                          scope='Global', query='lab')
            self.assertEqual(len(lines), height)
            self.assertTrue(all(cells(line) < width for line, _ in lines))
            self.assertGreaterEqual(room, 1)
            self.assertIn('> Global  alpha', next(line for line, style in lines if style == 'cursor'))
            text = '\n'.join(line for line, _ in lines)
            self.assertIn('Configured', text)
            self.assertNotIn('LIVE', text)
            self.assertIn('20/24', text)
            if width >= 80:
                for token in ('Selected: Global/a.json', 'Search: lab', 'Filter: Global',
                              'Order: Newest', 'E Export', 'Space Actions', 'O Sort', 'Other'):
                    self.assertIn(token, text)
        lines, _ = layout.overview(rows, [], 0, 80, 12)
        text = '\n'.join(line for line, _ in lines)
        self.assertIn('No snapshots in this view.', text)
        self.assertIn('0/0', text)
        self.assertNotIn('Space Actions', text)

    def test_hidden_selection_survives_filter_cycle_until_user_moves(self):
        rows = inventory()
        selected = rows[0]['path']
        global_rows, pos = layout.listing(rows, selected, scope='Global')
        selected = layout.remember(selected, global_rows, pos, pos, 'f')
        shown, pos = layout.listing(rows, selected)
        self.assertIs(shown[pos], rows[0])
        self.assertEqual(layout.remember(selected, shown, pos, 0, 'o'), rows[1]['path'])
        self.assertEqual(layout.remember(selected, global_rows, 0, 0, ' '), rows[1]['path'])
        self.assertEqual(layout.remember(selected, [], 0, 0, 'f'), selected)

    def test_medium_columns_drop_note_before_cutting_units(self):
        rows = inventory()
        rows[0].update(size=10 * 1024**2, note='private\x1b[2J')
        lines, _ = layout.overview(rows, rows, 0, 60, 12)
        text = '\n'.join(line for line, _ in lines)
        for token in ('EXPORTED UTC', 'SKILLS', 'SIZE', '2026-03-04 05:06', '10.0 MiB'):
            self.assertIn(token, text)
        self.assertNotIn('private', text)
        lines, _ = layout.overview(rows, rows, 0, 120, None,
                                   statuses={rows[0]['path']: 'Pre-import | Test: Passed'})
        text = '\n'.join(line for line, _ in lines)
        self.assertNotIn('\x1b', text)
        self.assertIn('Pre-import | Test: Passed', text)
