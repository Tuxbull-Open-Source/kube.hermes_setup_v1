"""Local inventory fixtures, never use a real profile or registry."""
import contextlib
import hashlib
import io
import json
import unittest
from unittest.mock import patch

from test_skill_live import LiveFixture, ROOT, app
import skill_apply
import skill_live
import skill_runtime
import skill_screen


class Inventory(LiveFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.store = self.home / 'skills'
        self.image = self.home / 'image'
        self.image.mkdir()

    def package(self, path, text='test', image=False):
        folder = (self.image if image else self.store) / path
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'SKILL.md').write_text(text)
        return folder

    def view(self):
        result = skill_live.Inventory(app, ROOT, self.c, self.receipt)
        report = skill_runtime.scan(self.home, self.c['installation_id'], result.request(),
                                    image=self.image, disabled={'notes', 'local/mine'})
        self.assertNotIn('private-example', json.dumps(report))
        result.consume(report)
        return result

    def test_sources_categories_and_filters_are_read_only(self):
        self.package('ops/deep/notes', 'private-example')
        self.package('local/mine')
        self.package('web/repo')
        self.package('tbo-uncatalogued')
        self.package('.archive/hidden')
        (self.store / '.hub').mkdir()
        (self.store / '.hub/lock.json').write_text(json.dumps({'installed': {'repo': {
            'source': 'github', 'install_path': 'web/repo', 'identifier': 'private-example'}}}))
        view = self.view()
        self.assertEqual(view.sources['web/repo'], 'GitHub')
        self.assertEqual(view.sources['tbo-uncatalogued'], 'Custom')
        self.assertEqual(view.sources[self.name], 'TBO')
        self.assertEqual(view.installed, len(self.selection_names()) + 4)
        self.assertNotIn('.archive/hidden', view.sources)
        self.assertEqual([x[0] for x in skill_screen.listing(view, '', 'Hub')], ['web/repo'])
        self.assertEqual({x[0] for x in skill_screen.listing(view, 'disabled')}, {'local/mine', 'ops/deep/notes'})
        self.assertEqual([x[0] for x in skill_screen.listing(view, 'deep')], ['ops/deep/notes'])
        for name in ('web/repo', 'ops/deep/notes', 'local/mine'):
            view.toggle(name)
            self.assertNotIn(name, view.request())
            self.assertFalse(skill_apply.restore(view, {'actions': {name: 'Remove'}}))
        with patch('sys.stdin', io.StringIO('f\n/notes\n \nv\nb\nq\n')), contextlib.redirect_stdout(io.StringIO()) as out:
            skill_screen.show(view)
        self.assertIn('Read-only', out.getvalue())
        self.assertIn('Category: ops/deep', out.getvalue())
        self.assertFalse(view.actions)

    def selection_names(self):
        return {key.split('/')[1] for key in self.files if key.startswith('skills/')}

    def test_stock_baselines_and_unmanaged_update(self):
        manifest = []
        for name, local, offered, status in [
                ('base', 'old', 'old', 'Original'), ('change', 'local', 'old', 'Modified'),
                ('upgrade', 'old', 'new', 'Update'), ('both', 'local', 'new', 'Diverged'),
                ('same', 'new', 'new', 'Matches')]:
            self.package('tools/' + name, local)
            self.package('tools/' + name, offered, image=True)
            manifest.append(name + ':' + hashlib.md5(b'SKILL.mdold', usedforsecurity=False).hexdigest())
            (self.store / '.bundled_manifest').write_text('\n'.join(manifest))
            view = self.view()
            self.assertEqual(view.sources['tools/' + name], 'Stock')
            self.assertEqual(view.states['tools/' + name], status)
        view.updates()
        self.assertFalse(view.actions)
        self.assertEqual(len(skill_screen.listing(view, '', 'Modified')), 2)
        (self.store / 'tools/base/SKILL.md').unlink()
        (self.store / 'tools/base/SKILL.md').symlink_to(self.image / 'tools/base/SKILL.md')
        self.assertNotEqual(self.view().states.get('tools/base'), 'Original')

    def test_collisions_unsafe_sources_and_duplicates(self):
        self.package('a/deep/' + self.name)
        self.package('one/notes')
        self.package('two/notes')
        self.package('evil')
        (self.store / '.hub').mkdir()
        (self.store / '.hub/lock.json').write_text(json.dumps({'installed': {'evil': {
            'source': '\x1bprivate-example', 'install_path': 'evil'}}}))
        view = self.view()
        for name in (self.name, 'a/deep/' + self.name, 'one/notes', 'two/notes'):
            self.assertEqual(view.states[name], 'Conflict')
        self.assertEqual(view.sources['evil'], 'Hub')
        view.toggle(self.name)
        self.assertFalse(view.actions)

    def test_details_cannot_impersonate_confirmation(self):
        self.package('PLAN PREVIEW')
        view = self.view()
        keys = '/plan preview\nenter\ny\nq\n'
        with patch('sys.stdin', io.StringIO(keys)), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertIsNone(skill_screen.show(view))
        self.assertNotIn('Y Clear plan', out.getvalue())

    def test_stock_support_changes_and_ignored_cache(self):
        local = self.package('a/stock')
        shipped = self.package('a/stock', image=True)
        for folder in (local, shipped):
            (folder / 'references').mkdir()
            (folder / 'references/a').write_text('same')
        origin = hashlib.md5(b'SKILL.mdtestreferences/asame', usedforsecurity=False).hexdigest()
        (self.store / '.bundled_manifest').write_text('stock:' + origin)
        (local / '__pycache__').mkdir()
        (local / '__pycache__/example.pyc').write_bytes(b'cache')
        self.assertEqual(self.view().states['a/stock'], 'Original')
        (local / 'references/a').write_text('changed')
        self.assertEqual(self.view().states['a/stock'], 'Modified')

    def test_unsafe_inventory_and_invalid_lock_fail_closed(self):
        view = self.view()
        for path in ('../outside', '/absolute', self.name, 'unsafe\x1b'):
            with self.assertRaises(app.InputError):
                view.add_inventory({path: ['Custom', 'Installed']}, [])
        (self.store / '.hub').mkdir()
        (self.store / '.hub/lock.json').write_text('{')
        with self.assertRaises(ValueError):
            self.view()

    def writer_scan(self):
        request = skill_live.Inventory(app, ROOT, self.c, self.receipt).request()
        return skill_runtime.scan(self.home, self.c['installation_id'],
                                  {self.name: request[self.name]}, set(request))['files'][self.name]

    def assert_blocked(self):
        with self.subTest(scan='writer'):
            self.assertEqual(self.writer_scan(), 'Conflict')
        with self.subTest(scan='reader'):
            view = self.view()
            self.assertEqual(view.states[self.name], 'Conflict')
            view.toggle(self.name)
            self.assertFalse(view.actions)

    def test_hub_alias_claims_catalog_path(self):
        (self.store / '.hub').mkdir()
        lock = self.store / '.hub/lock.json'
        for path in (self.name, './' + self.name + '/'):
            lock.write_text(json.dumps({'installed': {'alias': {'install_path': path}}}))
            self.assert_blocked()
        for path in (None, [], '', '../' + self.name, '/' + self.name):
            lock.write_text(json.dumps({'installed': {'alias': {'install_path': path}}}))
            for scan in (self.view, self.writer_scan):
                with self.subTest(path=path, scan=scan), self.assertRaises(ValueError):
                    scan()

    def test_nested_catalog_below_valid_and_invalid_markers(self):
        outer = self.package('outer')
        (outer / 'references').mkdir()
        (outer / 'references' / self.name).write_text('support file')
        self.assertEqual(self.view().states[self.name], 'Original')
        self.package('outer/deep/' + self.name)
        self.assert_blocked()
        (outer / 'SKILL.md').unlink()
        (outer / 'SKILL.md').mkdir()
        self.assert_blocked()

    def test_nested_catalog_below_another_catalog_marker(self):
        other = next(iter(self.selection_names() - {self.name}))
        self.package(other + '/deep/' + self.name)
        self.assert_blocked()

    def test_conflict_summary_matches_filter_across_sources(self):
        self.directory.rename(self.home / 'gone')
        self.package('other/' + self.name)
        self.package('a/notes')
        self.package('b/notes')
        view = self.view()
        conflicts = skill_screen.listing(view, '', 'Conflict')
        self.assertEqual(len(conflicts), 4)
        self.assertIn(f'Conflict:{len(conflicts)}', skill_screen.summary(view).split())

    def test_hub_claim_on_catalog_skill_blocks_planning(self):
        (self.store / '.hub').mkdir()
        (self.store / '.hub/lock.json').write_text(json.dumps({'installed': {self.name: {
            'source': 'official', 'install_path': self.name}}}))
        view = self.view()
        self.assertEqual(view.states[self.name], 'Conflict')
        self.assertIn(self.name, view.present)
        view.toggle(self.name)
        self.assertFalse(view.actions)
