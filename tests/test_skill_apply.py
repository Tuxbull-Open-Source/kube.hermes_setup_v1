"""Exercise the complete live workflow against disposable directories only."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

import test_skill_live
from test_skill_transport import unpack
from test_skill_live import ROOT, app
import maintenance
import skill_runtime
import skill_writer


class Apply(test_skill_live.LiveFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.path = self.home / 'instance.json'
        self.path.write_text(json.dumps(self.c))
        self.path.chmod(0o600)
        self.plan = self.home / 'instance.skill-plan.json'
        self.skill = self.home / 'skills/tbo-installer-testing'
        self.calls = 0
        self.uid = 'volume'
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for p in (patch('configure_guidance.observe', return_value=('Existing gateway', None)),
                  patch('skill_apply.require_no_restore_lock'),
                  patch.object(app, 'require_single_layout'),
                  patch('skill_live.identity', side_effect=lambda *_: (['ns', '', '', self.receipt], ['dep'], self.uid)),
                  patch.object(app, 'kube', side_effect=self.kube)):
            self.stack.enter_context(p)

    def kube(self, c, *args, data=None, **kw):
        self.assertEqual(args[0], 'exec')
        source, argv, data = unpack(self, args, data)
        self.assertEqual(argv[0], c['installation_id'])
        if len(argv) == 2:
            return json.dumps(skill_runtime.scan(self.home, c['installation_id'], json.loads(argv[1]),
                                                 image=self.home / 'image', disabled=set()))
        self.assertEqual(args[1], '-i')
        compile(source, '<writer>', 'exec')
        self.assertIn('    drop_privileges()', source)
        self.calls += 1
        skill_writer.execute(self.home, c['installation_id'], json.loads(data))
        return 'OK'

    def command(self, action='manage', keys='/installer-testing\n \ni\ns\ny\n'):
        out = io.StringIO()
        with patch('sys.stdin', io.StringIO(keys)), contextlib.redirect_stdout(out):
            maintenance.main(['skill', action, '--config', str(self.path)])
        return out.getvalue()

    def test_external_package_never_enters_saved_plan(self):
        other = self.home / 'skills' / 'category' / 'external'
        other.mkdir(parents=True)
        (other / 'SKILL.md').write_text('private-example')
        output = self.command(keys='/external\n \nx\nb\n/installer-testing\n \ni\ns\ny\n')
        self.assertIn('Read-only', output)
        self.assertNotIn('private-example', output)
        saved = json.loads(self.plan.read_text())
        self.assertEqual(saved['actions'], {'tbo-installer-testing': 'Install'})
        self.command('apply', 'y\n')
        self.assertEqual((other / 'SKILL.md').read_text(), 'private-example')

    def test_team_shell_delivery_is_complete_and_optional(self):
        name = 'tbo-tmux-team-shell'
        self.command(keys='/tmux-team-shell\n \ni\ns\ny\n')
        target = self.home / 'skills' / name
        self.command('apply', 'n\n')
        self.assertFalse(target.exists())
        self.assertEqual(self.calls, 0)
        self.command('apply', 'y\n')

        def tree(root):
            return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}

        files = tree(target)
        self.assertEqual(files, tree(ROOT / 'post-setup/skills/optional' / name))
        self.assertIn('scripts/team_shell.py', files)
        self.assertIn('references/helper.md', files)
        self.assertFalse((self.home / 'team-shell').exists())

    def test_roundtrip(self):
        self.command()
        self.assertFalse(self.skill.exists())
        self.assertEqual(self.plan.stat().st_mode & 0o777, 0o600)
        self.assertIn('Velero', self.command('apply', 'n\n'))
        self.assertEqual(self.calls, 0)
        self.command('apply', 'y\n')
        self.assertFalse(self.plan.exists())
        source = ROOT / 'post-setup/skills/optional/tbo-installer-testing'
        for f in source.rglob('*'):
            if f.is_file():
                self.assertEqual((self.skill / f.relative_to(source)).read_bytes(), f.read_bytes())
        (self.skill / 'SKILL.md').write_text('private edit')
        self.command(keys='/installer-testing\n \nu\ns\ny\n')
        self.assertNotIn('private edit', self.plan.read_text())
        self.command('apply', 'y\n')
        self.assertEqual((self.skill / 'SKILL.md').read_bytes(), (source / 'SKILL.md').read_bytes())
        self.command(keys='/installer-testing\n \nx\ns\ny\n')
        self.command('apply', 'y\n')
        self.assertFalse(self.skill.exists())
        self.assertTrue(self.directory.exists())

    def test_live_receipt_not_bound_by_first_install_size(self):
        import skill_live
        import skill_selection
        with patch('starter_copy.encode', return_value='x' * 120000):
            view = skill_live.load_view(app, ROOT, self.c)
            self.assertTrue(view.verified)
            with self.assertRaisesRegex(app.InputError, 'Selection too large'):
                skill_selection.record_for(app, ROOT, self.c, view)

    def test_directory_file_collision_blocks_automatic_and_individual_update(self):
        import skill_catalog
        self.command()
        self.command('apply', 'y\n')
        name = 'tbo-installer-testing'
        refs = self.skill / 'references'
        example = refs / 'worked-example.md'
        original = example.read_bytes()
        catalog = skill_catalog.catalog
        def revision(*args):
            entries = catalog(*args)
            files = entries[name].files
            for path in list(files):
                if path.startswith('references/'):
                    del files[path]
            files['references'] = b'index'
            return entries
        with patch.object(skill_catalog, 'catalog', revision):
            extra = refs / 'notes'
            extra.write_text('private')
            self.command(keys='/installer-testing\n \nu\nr\nb\ns\ny\n')
            self.assertFalse(self.plan.exists())
            self.assertEqual(extra.read_text(), 'private')
            extra.unlink()
            self.command(keys='u\ns\ny\n')
            self.assertFalse(self.plan.exists())
            self.assertEqual(example.read_bytes(), original)

    def test_target_or_files_changed(self):
        self.command()
        self.uid = 'replacement'
        with self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        self.uid = 'volume'
        self.skill.symlink_to(self.directory)
        with self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        self.assertEqual(self.calls, 0)

    def test_no_blind_retry(self):
        self.command()
        with patch('skill_apply.dispatch', side_effect=OSError):
            with self.assertRaises(app.InputError):
                self.command('apply', 'y\n')
        with self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        self.assertFalse(self.skill.exists())

    def test_extra_file_is_preserved(self):
        extra = self.directory / 'notes'
        extra.write_text('private')
        self.command(keys='/workspace-git\n \n \nb\ns\ny\n')
        self.assertFalse(self.plan.exists())
        self.assertEqual(extra.read_text(), 'private')

    def test_mid_confirmation_change(self):
        self.command()
        def change(prompt):
            self.skill.mkdir()
            return 'y'
        with patch('builtins.input', change), self.assertRaises(app.InputError):
            self.command('apply')
        self.assertEqual(self.calls, 0)

    def test_plan_reopens_and_clear_is_local(self):
        self.command()
        self.assertIn('1 pending', self.command(keys='q\n'))
        self.command(keys='r\ns\ny\n')
        self.assertFalse(self.plan.exists())
        self.assertEqual(self.calls, 0)

    def test_batch_drift_at_writer(self):
        self.command(keys='/installer-testing\n \ni\n/workspace-git\n \nx\ns\ny\n')
        real = skill_writer.execute
        def changed(*args):
            (self.directory / 'SKILL.md').write_text('concurrent')
            real(*args)
        with patch.object(skill_writer, 'execute', changed), self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        self.assertFalse(self.skill.exists())
        self.assertEqual((self.directory / 'SKILL.md').read_text(), 'concurrent')

    def test_update_only_verified_unchanged_files_after_catalog_change(self):
        import skill_catalog
        self.command()
        self.command('apply', 'y\n')
        (self.directory / 'SKILL.md').write_text('operator edit')
        catalog = skill_catalog.catalog
        def changed(*args):
            entries = catalog(*args)
            for name in (self.name, 'tbo-installer-testing', 'tbo-workspace-manager'):
                entries[name].files['SKILL.md'] += b'\nRevision B\n'
            return entries
        with patch.object(skill_catalog, 'catalog', changed):
            screen = self.command(keys='u\ns\ny\n')
            self.assertIn('Diverged', screen)
            self.assertEqual(json.loads(self.plan.read_text())['actions'],
                             {'tbo-installer-testing': 'Update', 'tbo-workspace-manager': 'Update'})
            self.command('apply', 'y\n')
        self.assertEqual((self.directory / 'SKILL.md').read_text(), 'operator edit')
        self.assertTrue((self.skill / 'SKILL.md').read_text().endswith('Revision B\n'))

    def test_abandoned_stage_blocks_apply_and_preserves_evidence(self):
        self.command()
        stage = self.home / ('.skill-stage-' + 'a' * 32)
        stage.mkdir()
        with self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        self.assertIn('Unresolved staging', self.command(keys='q\n'))
        self.assertNotIn('X Cycle', self.command(keys='q\n'))
        self.assertTrue(stage.is_dir())
        self.assertEqual(self.calls, 0)

    def test_lost_ack_requires_inspection_and_clear(self):
        self.command()
        real = skill_writer.execute
        def lost(*args):
            real(*args)
            raise TimeoutError
        with patch.object(skill_writer, 'execute', lost), self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        self.assertTrue(self.skill.is_dir())
        saved = self.plan.read_bytes()
        screen = self.command(keys='/installer-testing\n \nx\nb\ns\ny\n')
        self.assertIn('Previous apply unconfirmed', screen)
        self.assertEqual(self.plan.read_bytes(), saved)
        self.assertIn('Y Clear plan', self.command(keys='r\ns\ny\n'))
        self.assertFalse(self.plan.exists())
        self.assertEqual(self.calls, 1)
        history = json.loads((self.home / 'instance.skill-state.json').read_text())
        self.assertIn('SKILL.md', history['files']['tbo-installer-testing'])
        self.assertRegex(self.command(keys='/installer-testing\nq\n'), r'installer-testing +TBO +Original')

    def test_retired_file_and_unrelated_unreadable_bundle(self):
        import skill_catalog
        self.command()
        self.command('apply', 'y\n')
        original = skill_catalog.catalog
        name = 'tbo-installer-testing'
        retired = 'references/worked-example.md'
        def revision(*args):
            entries = original(*args)
            entries[name].files.pop(retired)
            return entries
        open_dir = skill_runtime.directory
        def restricted(parent, child):
            if child == self.name:
                raise PermissionError
            return open_dir(parent, child)
        with patch.object(skill_catalog, 'catalog', revision), patch.object(skill_runtime, 'directory', restricted):
            self.command(keys='u\ns\ny\n')
            self.assertFalse(self.plan.exists())
            self.command(keys='/installer-testing\n \nr\ns\ny\n')
            self.assertTrue(self.plan.exists())
            self.command('apply', 'y\n')
            self.assertFalse((self.skill / retired).exists())
            self.assertTrue(self.directory.exists())

    def test_bad_history_is_not_an_update(self):
        self.command()
        self.command('apply', 'y\n')
        path = self.home / 'instance.skill-state.json'
        data = json.loads(path.read_text())
        data['files']['tbo-installer-testing'] = 'bad'
        path.write_text(json.dumps(data))
        (self.skill / 'SKILL.md').write_text('changed')
        with self.assertRaises(app.InputError):
            self.command(keys='u\ns\ny\n')
        self.assertFalse(self.plan.exists())

    def test_conflict_does_not_block_unrelated_install(self):
        (self.directory / 'foreign').symlink_to(self.home)
        self.command()
        self.command('apply', 'y\n')
        self.assertTrue(self.skill.is_dir())
        self.assertTrue((self.directory / 'foreign').is_symlink())
