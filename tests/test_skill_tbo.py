"""MS7-18: disposable gateway and local plans, no live systems."""
import json
import unittest
from unittest.mock import patch

import test_skill_apply
from test_skill_live import ROOT, app
import skill_apply
import skill_catalog
import skill_writer


class Strategies(unittest.TestCase):
    def setUp(self):
        fixture = test_skill_apply.Apply()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.home, self.path, self.c = fixture.home, fixture.path, fixture.c
        self.name, self.directory = fixture.name, fixture.directory
        self.skill, self.plan, self.command = fixture.skill, fixture.plan, fixture.command

    def view(self):
        return skill_apply.inventory(app, ROOT, self.path, self.c)

    def save(self, action):
        def select(view):
            view.choose(self.name, action)
            self.assertEqual(view.actions, {self.name: action})
            return True
        with patch.object(skill_apply, 'show', select):
            self.command()
        saved = json.loads(self.plan.read_text())
        reopened = self.view()
        self.assertTrue(skill_apply.restore(reopened, saved))
        self.assertEqual(reopened.actions, {self.name: action})
        return saved

    def test_retained_mode_change_invalidates_plan(self):
        extra = self.directory / 'local.sh'
        extra.write_text('exit 0')
        extra.chmod(0o600)
        saved = self.save('Update')
        extra.chmod(0o700)
        self.assertFalse(skill_apply.restore(self.view(), saved))

    def test_update_retains_binary_addition_reset_deletes(self):
        missing = self.directory / 'references/safe-previews.md'
        marker = self.directory / 'SKILL.md'
        extra = self.directory / 'notes' / 'local.bin'
        extra.parent.mkdir()
        extra.write_bytes(b'\xffprivate-example\0')
        original = marker.read_bytes(), missing.read_bytes()
        for action in ('Update', 'Reset'):
            marker.write_bytes(b'edited')
            missing.unlink()
            self.assertIn('notes/local.bin', self.view().local[self.name])
            saved = self.save(action)
            self.assertNotIn('private-example', str(saved))
            output = self.command('apply', 'y\n')
            for path in ('SKILL.md', 'references/safe-previews.md', 'notes/local.bin'):
                self.assertIn(path, output)
            self.assertEqual((marker.read_bytes(), missing.read_bytes()), original)
            if action == 'Update':
                self.assertEqual(extra.read_bytes(), b'\xffprivate-example\0')
                self.assertEqual(self.view().states[self.name], 'Modified')
            else:
                self.assertFalse(extra.exists())
                self.assertEqual(self.view().states[self.name], 'Original')

    def test_explicit_choices_and_lock_fail_closed(self):
        sidecar = self.home / 'skills/.usage.json'
        for value in ('{', '[]', '{"%s":{"locked":null}}' % self.name,
                      '{"%s":{"locked":true,"locked":false}}' % self.name,
                      json.dumps({self.name: {'locked': True}})):
            sidecar.write_text(value)
            view = self.view()
            self.assertFalse(view.choices(self.name))
            view.choose(self.name, 'Remove')
            self.assertFalse(view.actions)
        sidecar.unlink()
        view = self.view()
        self.assertEqual(view.config, self.c)
        self.assertEqual(tuple(view.choices(self.name)), ('Remove',))
        view.choose(self.name, 'Remove')
        view.choose(self.name, None)
        self.assertFalse(view.actions)
        self.assertEqual(tuple(view.choices(self.skill.name)), ('Install',))

    def test_retired_file_requires_choice_even_without_history(self):
        path = 'references/safe-previews.md'
        source = self.directory / path
        content = source.read_bytes()
        catalog = skill_catalog.catalog
        before = self.view()
        state = skill_apply.companion(self.path, 'state')
        state.write_text(json.dumps(dict(binding=before.binding, files=before.baselines)))
        state.chmod(0o600)

        def revision(*args):
            entries = catalog(*args)
            entries[self.name].files.pop(path)
            return entries

        with patch.object(skill_catalog, 'catalog', revision):
            for expected in ('Update', 'Diverged', 'Unknown'):
                view = self.view()
                self.assertEqual(view.states[self.name], expected)
                view.updates()
                self.assertFalse(view.actions)
                self.assertIn('Reset', view.choices(self.name))
                self.assertIn(path, view.effects(self.name, 'Update')['Preserved'])
                self.assertIn(path, view.effects(self.name, 'Reset')['Deleted'])
                if expected == 'Update':
                    source.write_bytes(content + b'edit')
                elif expected == 'Diverged':
                    state.unlink()
            self.save('Update')
            self.command('apply', 'yes\n')
            self.assertEqual(source.read_bytes(), content + b'edit')
            self.save('Reset')
            self.command('apply', 'yes\n')
            self.assertFalse(source.exists())

    def test_receipt_does_not_override_foreign_marker(self):
        marker = self.directory / 'SKILL.md'
        original = self.view()
        self.assertIn(self.name, original.baselines)
        for header in ('name: other', 'name: ' + self.name + '\n"name": other', '{"name": "other"}'):
            marker.write_text('---\n' + header + '\n---\n')
            view = self.view()
            self.assertEqual(view.states[self.name], 'Conflict')
            self.assertIn(self.name, view.present)
            self.assertFalse(view.choices(self.name))
            self.assertIsNone(view.lock_choice(self.name))

    def test_unverified_foreign_or_missing_marker_cannot_be_claimed(self):
        self.skill.mkdir()
        marker = self.skill / 'SKILL.md'
        for data in (None, b'---\nname: another\n---\n', b'---\nname: tbo-installer-testing\nname: other\n---'):
            if data:
                marker.write_bytes(data)
            self.assertFalse(self.view().choices(self.skill.name))

    def test_unsafe_local_executable_cannot_be_preserved(self):
        extra = self.directory / 'extra'
        extra.touch()
        extra.chmod(0o4755)
        self.assertNotIn('Update', self.view().choices(self.name))

    def test_update_choice_requires_combined_layout_and_size_to_fit(self):
        (self.directory / 'extra').write_bytes(bytes(4194304))
        view = self.view()
        files = view.entries[self.name].files
        for additions in ({str(i): bytes(4194304) for i in range(3)},
                          {str(i): b'' for i in range(2048 - len(files) - 1)}):
            files.update(additions)
            self.assertTrue(skill_catalog.valid_reference(files, self.name))
            self.assertNotIn('Update', view.choices(self.name))
            self.assertIn('Reset', view.choices(self.name))
            for path in additions:
                del files[path]

    def test_reference_directory_collision_blocks_both_strategies(self):
        refs = self.directory / 'references'
        refs.rename(self.home / 'away')
        refs.write_text('local')
        view = self.view()
        self.assertEqual(view.states[self.name], 'Conflict')
        self.assertFalse(view.choices(self.name))

    def test_stale_content_lock_choice_and_legacy_plan(self):
        extra = self.directory / 'notes'
        extra.write_text('one')
        saved = self.save('Update')
        self.assertFalse(skill_apply.restore(self.view(), dict(saved, actions={self.name: 'Reset'})))
        extra.write_text('two')
        with self.assertRaisesRegex(app.InputError, 'Stale'):
            self.command('apply', 'y\n')
        extra.write_text('one')
        (self.home / 'skills/.usage.json').write_text('{')
        with self.assertRaisesRegex(app.InputError, 'Stale'):
            self.command('apply', 'y\n')
        self.plan.write_text(json.dumps(dict(saved, schema=1)))
        with self.assertRaisesRegex(app.InputError, 'recreate'):
            self.command('apply', 'y\n')
        self.assertEqual(extra.read_text(), 'one')

    def test_change_in_staged_content_blocks_exchange(self):
        extra = self.directory / 'notes'
        extra.write_text('reviewed')
        self.save('Update')
        scan = skill_writer.scan

        def tamper(*args):
            for stage in self.home.glob('.skill-stage-*'):
                (stage / self.name / 'notes').write_text('not reviewed')
            return scan(*args)

        with patch.object(skill_writer, 'scan', tamper), self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        self.assertEqual(extra.read_text(), 'reviewed')
        self.assertTrue(json.loads(self.plan.read_text())['dispatched'])

    def test_unsafe_reference_or_changed_content_never_dispatches(self):
        extra = self.directory / 'notes'
        extra.write_text('one')
        self.save('Reset')
        catalog = skill_catalog.catalog

        def revision(*args):
            entries = catalog(*args)
            entries[self.name].files['new'] = b'changed'
            return entries

        with patch.object(skill_catalog, 'catalog', revision), self.assertRaisesRegex(app.InputError, 'Stale'):
            self.command('apply', 'y\n')
        self.assertEqual(extra.read_text(), 'one')
        for path, content in [('nested/SKILL.md', b'marker'), ('long', b'x' * 4194305)]:
            view = self.view()
            view.entries[self.name].files[path] = content
            self.assertFalse(view.choices(self.name))

    def test_uncertain_update_needs_exact_result_to_credit_delivery(self):
        extra = self.directory / 'notes'
        extra.write_text('addition')
        self.save('Update')
        execute = skill_writer.execute

        def lose_ack(*args):
            execute(*args)
            raise TimeoutError

        with patch.object(skill_writer, 'execute', lose_ack), self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        extra.unlink()  # Reference alone is not the reviewed Update result.
        self.command(keys='r\ns\ny\n')
        state = skill_apply.companion(self.path, 'state')
        self.assertNotIn(self.name, json.loads(state.read_text())['files'])

    def test_oversize_recovery_record_blocks_dispatch_before_plan_replacement(self):
        (self.directory / 'notes').write_text('addition')
        catalog = skill_catalog.catalog

        def revision(*args):
            entries = catalog(*args)
            entries[self.name].files.update({str(i) + 'x' * 220: b'tiny' for i in range(900)})
            return entries

        with patch.object(skill_catalog, 'catalog', revision):
            self.save('Reset')
            saved = self.plan.read_bytes()
            with patch.object(skill_apply, 'dispatch') as dispatch, self.assertRaises(app.InputError):
                self.command('apply', 'y\n')
            dispatch.assert_not_called()
            self.assertEqual(self.plan.read_bytes(), saved)
