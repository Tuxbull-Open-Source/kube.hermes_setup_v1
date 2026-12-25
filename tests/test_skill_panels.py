"""Offline rendering checks; no gateway, inspection or apply calls."""
import unittest

from test_skill_live import LiveFixture, ROOT, app
import skill_live
import skill_panels
import skill_runtime
import skill_screen
from tui_layout import cells


class Panels(LiveFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        (self.directory / 'SKILL.md').write_text('private edit')
        (self.directory / 'notes').write_text('private addition')
        self.view = view = skill_live.Inventory(app, ROOT, self.c, self.receipt)
        view.consume(skill_runtime.scan(self.home, self.c['installation_id'], view.request(),
                                        image=self.home / 'image', disabled=set()))

    def test_menu_follows_eligible_order_and_shows_focused_loss(self):
        header, items = skill_screen.action_menu(self.view, self.name, False)
        header.append('Baseline: verified')
        for width, height in [(62, 13), (84, 21), (120, 25)]:
            for i, key in enumerate(items):
                rows = skill_panels.menu_rows(header, items, i, height, width, True)
                self.assertLessEqual(len(rows), height)
                self.assertTrue(all(len(line) < width for line, _ in rows))
                self.assertEqual([line.split('> ')[1][0] for line, style in rows if style == 'cursor'],
                                 [key.upper()])
                text = '\n'.join(line for line, _ in rows)
                for label in ('Inspection', 'Package', 'Protection', 'Baseline: verified', 'Modified:1'):
                    self.assertIn(label, text)
                if key in ('r', 'u'):
                    self.assertIn('delete local-only' if key == 'r' else 'keep local-only', text)
        header, items = skill_screen.action_menu(self.view, self.name, True)
        text = '\n'.join(line for line, _ in skill_panels.menu_rows(header, items, 0, 13, 62, True))
        self.assertIn('Read-only:', text)
        self.assertNotIn('R Reset', text)

    def test_details_group_observed_data_and_omit_file_list(self):
        view = self.view
        view.metadata[self.name] = {'use_count': 0}
        view.details[self.name].append('Read-only: lock unknown.')
        info = view.describe(self.name) + ['Reference: Installer checkout: Unknown',
                                           'Installed vs baseline: Different',
                                           'Reference vs baseline: Identical',
                                           'Installed vs reference: Different']
        rows = skill_panels.details(view, self.name, info, 58)
        self.assertTrue(all(len(line) <= 58 for line in rows))
        text = ' '.join(rows)
        for field in ('Identity', 'Usage', 'Protection', 'Inventory', 'Integrity', 'Used: 0',
                      'Last used: –', 'Read-only: lock unknown.', 'First seen is not an install date.',
                      'Delivery baseline verified.', *info[-4:]):
            self.assertIn(field, text)
        for path in ('notes', 'SKILL.md', 'safe-previews.md'):
            self.assertNotIn(path, text)
        missing = skill_panels.details(view, self.name, view.describe(self.name), 58)
        self.assertIn('Installed vs reference: Unknown', missing)

    def test_preview_orders_losses_first_and_cannot_hide_destructive_paths(self):
        view = self.view
        view.local[self.name].pop('references/safe-previews.md')
        view.actions = {self.name: 'Reset'}
        self.assertEqual(skill_panels.bulk_groups(view), [])
        rows = skill_panels.preview(view, 58, {'TBO'})
        self.assertTrue(all(len(line) <= 58 for line in rows))
        text = '\n'.join(rows)
        offsets = [text.index(label) for label in ('Delete: notes', 'Overwrite: SKILL.md',
                                                  'Add: references/safe-previews.md')]
        self.assertEqual(offsets, sorted(offsets))
        for field in ('Target:', 'Reset', 'Affected skills: 1', 'Delete:1', 'No automatic backup',
                      'rollback', 'Save local plan only', 'maintenance.sh skill apply', self.name):
            self.assertLess(text.index(field), offsets[0])
        self.assertNotIn('private', text)
        view.actions[self.name] = 'Update'
        self.assertIn('Preserve local: notes', skill_panels.preview(view, 58))
        view.uncertain = True
        self.assertIn('Previous apply unconfirmed', ' '.join(skill_panels.preview(view, 58)))

    def test_stock_preserved_is_not_all_local(self):
        view = self.view
        view.sources['stock'] = 'Stock'
        view.actions = {'stock': 'Update'}
        view.stock['stock'] = {'local_only': ['extra'], 'effects': {'Update': {
            'Deleted': [], 'Overwritten': [], 'Added': [], 'Preserved': ['extra', 'same']}}}
        text = '\n'.join(skill_panels.preview(view, 80))
        for field in ('Reference: running image', 'Preserve local: extra', 'Unchanged:1'):
            self.assertIn(field, text)
        self.assertNotIn('Preserve local: same', text)

    def test_bulk_scope_group_counts_exclusions_and_confirmation(self):
        view = self.view
        view.sources = {'one': 'TBO', 'two': 'Stock', 'three': 'GitHub', 'four': 'Custom', 'five': 'TBO'}
        view.present = set(view.sources)
        view.states = dict.fromkeys(view.present, 'Installed')
        view.states['four'] = 'Conflict'
        view.lock_ids = dict.fromkeys(view.present, 'fixture')
        view.locks = dict.fromkeys(view.present, True)
        view.locks['five'] = False
        view.lock_all('Unlock')
        self.assertEqual(skill_panels.bulk_groups(view), ['Stock', 'TBO', 'Hub', 'Custom'])
        text = '\n'.join(skill_panels.preview(view, 74, {'Stock'}))
        for field in ('all installed (all filters)', 'Affected skills: 3', 'Skipped: 2',
                      'Curator metadata only', 'No package edits', 'UNLOCK ALL', 'Conflict',
                      'already Unlocked', '[+] Stock', '[-] TBO', '2/4', 'three', 'GitHub'):
            self.assertIn(field, text)
        self.assertNotIn('two', text)
        self.assertIn('two', '\n'.join(skill_panels.preview(view, 74)))
        view.bulk_lock = False
        self.assertEqual(skill_panels.bulk_groups(view), [])
        text = '\n'.join(skill_panels.preview(view, 74, {'Stock'}))
        self.assertIn('two', text)
        self.assertIn('UNLOCK ALL', text)
        self.assertNotIn('five', text)

    def test_wide_destructive_path_survives_terminal_wrapping(self):
        path = '資料' * 26 + '  backup'
        self.view.local[self.name][path] = 'fixture'
        self.view.actions[self.name] = 'Reset'
        rows = skill_panels.preview(self.view, 58)
        self.assertTrue(all(cells(line) <= 58 for line in rows))
        self.assertIn('Delete: ' + path, ''.join(rows))

    def test_short_read_only_menu_keeps_lock_limit_and_controls(self):
        header = ['demo', 'Source: Stock   State: Modified   Pending: –', 'Reference: running image',
                  'Curator: Unlocked', 'Modified:–   Local-only:–   Missing:–',
                  'Read-only: Stock adapter: locked or lock status unknown']
        items = {'v': 'View details', 'd': 'Diff', 'l': 'Lock (Curator metadata only)', 'b': 'Back'}
        rows = skill_panels.menu_rows(header, items, 2, 13, 62, True)
        text = '\n'.join(line for line, _ in rows)
        self.assertIn('filesystem edits', text)
        self.assertIn('Enter Select', text)
