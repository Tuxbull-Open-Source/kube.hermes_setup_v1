"""Synthetic skill inventory, no instance, cluster or private inputs."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_ms1 import CONFIG, app
import starter
import starter_copy
import skill_runtime
import skill_live

ROOT = Path(__file__).resolve().parents[1]


class LiveFixture:
    home: Path
    directory: Path
    name: str

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.role = starter.ADMINISTRATOR
        self.c = dict(CONFIG, starter_role=self.role)
        self.name = 'tbo-workspace-git'
        self.files = starter.resolve(ROOT, self.role)
        self.token = 'b' * 32
        starter_copy.deliver(self.home, CONFIG['installation_id'], self.token, self.role, self.files)
        self.directory = self.home / 'skills' / self.name
        self.receipt = 'complete:' + self.token + ':' + self.role + ':' + starter_copy.bundle_digest(self.files)


class Live(LiveFixture, unittest.TestCase):
    def compare(self, receipt=None):
        view = skill_live.Inventory(app, ROOT, self.c, receipt or self.receipt)
        report = skill_runtime.scan(self.home, self.c['installation_id'], view.request())
        self.assertNotIn('private-example', json.dumps(report))
        view.consume(report)
        return view

    def test_match_edit_missing_and_extra(self):
        self.assertEqual(self.compare().states[self.name], 'Original')
        self.assertEqual(self.compare('complete:none').states[self.name], 'Matches')
        # Local paths are preview metadata; only the bytes must stay private.
        (self.directory / 'local-note').write_text('private-example')
        self.assertIn('local-note', self.compare().local[self.name])
        self.assertEqual(self.compare().states[self.name], 'Modified')
        self.assertEqual(self.compare('complete:none').states[self.name], 'Unknown')
        (self.directory / 'references/safe-previews.md').unlink()
        self.assertEqual(self.compare().states[self.name], 'Incomplete')
        self.directory.rename(self.home / 'gone')
        self.assertEqual(self.compare().states[self.name], 'Removed')
        self.assertEqual(self.compare().states['tbo-installer-testing'], 'Available')

    def test_full_names_in_live_list_and_plan(self):
        import contextlib
        import io
        import skill_screen
        view = self.compare()
        output = io.StringIO()
        keys = '/tbo-installer-testing\n \ni\ns\nb\nq\n'
        with patch('sys.stdin', io.StringIO(keys)), contextlib.redirect_stdout(output):
            self.assertIsNone(skill_screen.show(view))
        listing, preview = output.getvalue().split(' PLAN PREVIEW', 1)
        self.assertIn(' [ ] tbo-linux-triage ', listing)
        self.assertIn('>[*] tbo-installer-testing ', listing)
        self.assertIn('Install  tbo-installer-testing', preview)
        self.assertEqual(view.actions, {'tbo-installer-testing': 'Install'})

    def test_updates_keep_individual_actions_and_skip_modified_skills(self):
        view = self.compare()
        changed = 'tbo-linux-change-safety'
        view.states[self.name] = 'Update'
        view.states[changed] = 'Modified'
        view.toggle('tbo-installer-testing')
        view.updates()
        self.assertEqual(view.actions, {'tbo-installer-testing': 'Install', self.name: 'Update'})
        for action in ('Update', 'Reset', 'Remove', None):
            view.choose(changed, action)
            self.assertEqual(view.actions.get(changed), action)

    def test_category_collision_and_plan_cancel(self):
        import io
        import contextlib
        import skill_screen
        (self.home / 'skills' / 'custom' / self.name).mkdir(parents=True)
        view = self.compare()
        self.assertEqual(view.states[self.name], 'Conflict')
        output = io.StringIO()
        with patch('sys.stdin', io.StringIO('/workspace-git\n \nx\nb\nq\n')), contextlib.redirect_stdout(output):
            self.assertIsNone(skill_screen.show(view))
        self.assertIn('LIVE / PLAN', output.getvalue())
        self.assertNotIn('PLAN PREVIEW', output.getvalue())
        self.assertFalse(view.actions)

    def test_unsafe_and_foreign(self):
        (self.directory / 'link').symlink_to(self.home)
        self.assertEqual(self.compare().states[self.name], 'Conflict')
        (self.home / '.hermes-setup-id').write_text('foreign')
        with self.assertRaises(ValueError):
            self.compare()

    def test_custom_bundle_matches_even_without_local_plan(self):
        from skill_selection import InitialSelection, bundle
        state = InitialSelection(ROOT, self.role)
        state.toggle('tbo-installer-testing')
        files = bundle(app, ROOT, state)
        self.home = self.home / 'custom'
        self.home.mkdir()
        starter_copy.deliver(self.home, CONFIG['installation_id'], self.token, self.role, files)
        view = self.compare('complete:' + self.token + ':' + self.role + ':' + starter_copy.bundle_digest(files))
        self.assertEqual(view.states['tbo-installer-testing'], 'Original')
        self.assertEqual(view.states['tbo-ansible'], 'Available')

    def test_unavailable_never_enters_selection(self):
        import maintenance
        path = self.home / 'instance.json'
        path.write_text(json.dumps(self.c))
        path.chmod(0o600)
        for state in ('Unknown', 'Gateway missing', 'Check ownership/phase'):
            with patch('configure_guidance.observe', return_value=(state, None)), patch('skill_selection.manage') as save:
                with self.assertRaises(app.InputError):
                    maintenance.main(['--config', str(path), 'skill', 'manage'])
                save.assert_not_called()
        with patch('configure_guidance.observe', return_value=('Namespace absent', None)), patch('skill_selection.manage') as save:
            maintenance.main(['--config', str(path), 'skill', 'manage'])
            save.assert_called_once()
