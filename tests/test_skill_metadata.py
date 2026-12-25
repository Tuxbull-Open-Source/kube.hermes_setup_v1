"""MS7-11: disposable profile, local checkout, no gateway."""
import contextlib
import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from test_skill_live import LiveFixture, ROOT, app
import skill_apply
import skill_live
import skill_runtime
import skill_screen


class Metadata(LiveFixture, unittest.TestCase):
    def test_narrow_usage_is_details_only_even_in_line_mode(self):
        self.usage.write_text(json.dumps({self.name: {'use_count': 1234}}))
        view = self.view()
        keys = SimpleNamespace(KEY_UP=1, KEY_DOWN=2, KEY_NPAGE=3, KEY_PPAGE=4, KEY_ENTER=5,
                               KEY_BACKSPACE=6, KEY_RESIZE=7, A_BOLD=8, A_REVERSE=9, A_DIM=10)
        frames = []
        commands = iter('ooooooq')
        win = SimpleNamespace(getmaxyx=lambda: (13, 62), get_wch=lambda: next(commands))
        def draw(lines, width):
            frames.append('\n'.join(text[:width-1] for text, _ in lines))
        skill_screen.interact(view, SimpleNamespace(c=keys, win=win, colors={}, draw=draw))
        self.assertIn('Order: Last modified', frames[-1])
        self.assertIn('Q Quit', frames[-1])
        self.assertNotIn('LAST USED', frames[-1])
        with patch.dict(os.environ, COLUMNS='62'), patch('sys.stdin', io.StringIO('/' + self.name + '\n\nq\n')), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            skill_screen.show(view)
        self.assertNotIn('LAST USED', out.getvalue())
        self.assertIn('Used: 1234', out.getvalue())

    def test_line_mode_orders_keep_search_filter_and_saved_plan(self):
        self.usage.write_text(json.dumps({self.name: {'use_count': 2, 'last_used_at': '2025-01-01T22:01:02Z'}}))
        view = self.view()
        view.target = view.binding = 'fixture'
        view.choose(self.name, 'Remove')
        config = self.home / 'instance.json'
        config.write_text(json.dumps(self.c))
        config.chmod(0o600)
        plan = skill_apply.companion(config, 'plan')
        plan.write_text(json.dumps(skill_apply.record(view)))
        plan.chmod(0o600)
        view.actions.clear()  # Reopen through the manager's saved-plan path.
        before = plan.read_bytes(), self.usage.read_bytes()
        keys = 'f\n/' + self.name + '\n' + 'O\n' * 7 + '\nb\nq\n'
        with patch.dict(os.environ, COLUMNS='110'), patch('sys.stdin', io.StringIO(keys)), \
                patch.object(skill_apply, 'inventory', return_value=view), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertIsNone(skill_apply.manage_live(app, ROOT, config, self.c))
        frames = out.getvalue().split(' TBO SKILL MANAGER')[3:11]
        self.assertEqual(len(frames), 8)
        for frame, order in zip(frames, (*skill_screen.ORDERS, 'Name')):
            self.assertIn('Order: ' + order, frame)
            self.assertIn('Filter: Installed / ' + self.name, frame)
            self.assertIn('LAST USED', frame)
            self.assertIn('2025-01-01', frame)
            self.assertNotIn('22:01:02', frame)
            self.assertIn('Remove', frame)
        self.assertIn('Last used: 2025-01-01 22:01:02 UTC', out.getvalue())
        self.assertEqual(before, (plan.read_bytes(), self.usage.read_bytes()))
        self.assertEqual(skill_apply.record(view), json.loads(before[0]))
        self.usage.write_text(json.dumps({self.name: {'use_count': 10}}))
        os.utime(self.directory / 'SKILL.md', (0, 0))
        fresh = self.view()
        fresh.target = fresh.binding = 'fixture'
        self.assertTrue(skill_apply.restore(fresh, json.loads(before[0])))

    def test_numeric_and_chronological_orders_with_name_and_path_ties(self):
        for path, stamp in [('a', 5), ('b', 3), ('c', 3.5), ('d', 2), ('z/shared', 1), ('y/shared', 1)]:
            os.utime(self.package('sort/' + path) / 'SKILL.md', (stamp, stamp))
        self.usage.write_text(json.dumps({
            'a': {'use_count': 0, 'last_used_at': '2025-01-02T00:01:02+02:00'},
            'b': {'use_count': 10, 'last_used_at': '2025-01-01T23:59:59Z'},
            'c': {'use_count': 2}, 'd': {'use_count': 2}}))
        (self.store / '.bundled_manifest').write_text('b:unknown')
        view = self.view()
        for order, expected in [('Name', 'abcdYZ'), ('Source', 'acdYZb'), ('State', 'YZacdb'),
                                ('Most used', 'bcdaYZ'), ('Least used', 'acdbYZ'),
                                ('Last used', 'bacdYZ'), ('Last modified', 'acbdYZ')]:
            rows = skill_screen.listing(view, 'sort/', 'Installed', order)
            self.assertEqual([row[0] for row in rows], ['sort/' + (char.lower() + '/shared'
                              if char.isupper() else char) for char in expected], order)

    def test_installed_regular_file_totals_and_latest_mtime_exclude_cache(self):
        folder = self.package('cat/notes')
        os.utime(folder / 'SKILL.md', (0, 0))
        (folder / 'refs').mkdir()
        ref = folder / 'refs/one'
        ref.write_bytes(b'123')
        os.utime(ref, (1, 1))
        for size in (7, 9):
            info = self.view().describe('cat/notes')
            self.assertIn('Files: 2', info)
            self.assertIn(f'Size: {size} bytes', info)
            self.assertIn(f'Last modified: 1970-01-01 00:00:0{1 if size == 7 else 2} UTC', info)
            if size == 7:
                (folder / '__pycache__').mkdir()
                (folder / '__pycache__/ignored').write_bytes(b'ignored')
                ref.write_bytes(b'12345')
                os.utime(ref, (2, 2))
        (folder / 'unsafe').symlink_to(self.home)
        self.assertIn('Files: –', self.view().describe('cat/notes'))
        self.assertIn('Files: 3', self.view().describe(self.name))

    def test_bad_optional_sidecar_never_masks_inventory_or_invents_a_count(self):
        target = self.home / 'outside'
        target.write_text(json.dumps({self.name: {'use_count': 99}}))
        self.usage.symlink_to(target)
        self.assertIn('Used: –', self.view().describe(self.name))
        self.usage.unlink()
        for data in ('{', '[]', '[' * 2000, target.read_text() + ' ' * 2097152,
                     '{"tbo-workspace-git":{"use_count":3,"use_count":4}}'):
            self.usage.write_text(data)
            view = self.view()
            self.assertEqual(view.states[self.name], 'Original')
            self.assertIn('Used: –', view.describe(self.name))

    def setUp(self):
        super().setUp()
        self.store = self.home / 'skills'
        self.usage = self.store / '.usage.json'
        self.image = self.home / 'image'
        self.image.mkdir()

    def package(self, path):
        folder = self.store / path
        folder.mkdir(parents=True)
        (folder / 'SKILL.md').write_bytes(b'test')
        return folder

    def view(self):
        view = skill_live.Inventory(app, ROOT, self.c, self.receipt)
        report = skill_runtime.scan(self.home, self.c['installation_id'], view.request(), image=self.image)
        self.assertNotIn('private-example', json.dumps(report))
        view.consume(json.loads(json.dumps(report)))
        return view

    def test_native_usage_only_for_unique_installed_packages(self):
        for path in ('cat/stock', 'custom', 'web/repo', 'a/shared', 'b/shared'):
            self.package(path)
        (self.store / '.bundled_manifest').write_text('stock:unknown')
        (self.store / '.hub').mkdir()
        (self.store / '.hub/lock.json').write_text(json.dumps({'installed': {
            'repo': {'install_path': 'web/repo', 'source': 'github'}}}))
        self.usage.write_text(json.dumps({
            self.name: {'use_count': 0, 'last_used_at': '2025-01-02T00:01:02+02:00',
                        'patch_count': 4, 'last_patched_at': '2024-12-01T12:34:56.333Z',
                        'first_seen_at': '2024-01-01T00:00:00Z', 'view_count': 'private-example'},
            'repo': {'use_count': 10}, 'stock': {'use_count': 2}, 'shared': {'use_count': 7},
            'custom': {'use_count': True, 'patch_count': -1, 'last_used_at': 'private-example'},
            'tbo-installer-testing': {'use_count': 99}}))
        view = self.view()
        details = '\n'.join(view.describe(self.name))
        for item in ('Used: 0', 'Last used: 2025-01-01 22:01:02 UTC', 'Patch count: 4',
                     'Last patched: 2024-12-01 12:34:56 UTC', 'First seen: 2024-01-01 00:00:00 UTC'):
            self.assertIn(item, details)
        for path, count in [('cat/stock', '2'), ('web/repo', '10'), ('custom', '–'),
                            ('a/shared', '–'), ('b/shared', '–'), ('tbo-installer-testing', '–')]:
            self.assertIn('Used: ' + count, view.describe(path))
            self.assertIn('Patch count: –', view.describe(path))
            self.assertIn('Last used: –', view.describe(path))