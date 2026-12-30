"""MS7-30. Only synthetic homes, including when running native Hermes."""
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import native_fixture

import test_skill_apply
from test_skill_transport import unpack
from skill_transport import frame
from test_skill_live import ROOT, app
import skill_apply
import skill_runtime
import skill_screen


class BuildPins(unittest.TestCase):
    def test_exact_native_version_and_source(self):
        from types import SimpleNamespace
        for version, commit in [('1.0.8', 'a6a705983d77be85fa50121eb5f7768f4f6c321d'),
                                ('1.1.1', '4f19896848cf7d09d934ec99c12f1c2e6c7de6ec'),
                                ('1.1.2', 'd8778557d325ba4ad5c7da02ec9717c7e7b72e66')]:
            build = SimpleNamespace(display_version=version, commit=commit, dirty=False)
            self.assertTrue(skill_runtime.qualified_build(build))
            for field, value in [('dirty', True), ('commit', '0' * 40), ('display_version', 'unknown'),
                                 ('display_version', '1.0.8' if version == '1.1.1' else '1.1.1')]:
                bad = SimpleNamespace(**{**vars(build), field: value})
                self.assertFalse(skill_runtime.qualified_build(bad))

    def test_every_supported_build_has_complete_pins(self):
        # A build missing from one table would be offered but fail later.
        import persona_probe
        import persona_writer
        import skill_stock
        for table in (skill_runtime._USAGE_DIGESTS, skill_runtime._LOCK_DIGESTS, skill_stock._SYNC_DIGESTS,
                      persona_probe._NATIVE_HASHES, persona_writer._NATIVE_MODULES):
            self.assertEqual(table.keys(), skill_runtime.NATIVE_COMMITS.keys())
        for build, modules in persona_writer._NATIVE_MODULES.items():
            self.assertEqual(modules.keys(), persona_writer._NATIVE_MODULES['1.0.8'].keys())
            self.assertLessEqual(persona_probe._NATIVE_HASHES[build].items(), modules.items())


class Locks(unittest.TestCase):
    def setUp(self):
        self.cli = test_skill_apply.Apply()
        self.addCleanup(self.cli.doCleanups)
        self.cli.setUp()
        self.command = self.cli.command
        self.home, self.c, self.path, self.name = self.cli.home, self.cli.c, self.cli.path, self.cli.name
        self.store = self.home / 'skills'
        self.usage = self.store / '.usage.json'
        self.usage.write_text(json.dumps({'stock': {'locked': True}, 'repo': {'pinned': True, 'use_count': 11}}))
        for path in ('ops/stock', 'web/repo', 'mine', 'a/shared', 'b/shared'):
            folder = self.store / path
            folder.mkdir(parents=True)
            (folder / 'SKILL.md').write_text('private fixture')
        (self.store / '.bundled_manifest').write_text('stock:unknown')
        (self.store / '.hub').mkdir()
        (self.store / '.hub/lock.json').write_text(json.dumps({'installed': {
            'repo': {'install_path': 'web/repo', 'source': 'github'}}}))

    def view(self):
        return skill_apply.inventory(app, ROOT, self.path, self.c)

    def test_inventory(self):
        view = self.view()
        self.assertEqual([x[0] for x in skill_screen.listing(view, '', 'Locked')], ['ops/stock'])
        unlocked = {x[0] for x in skill_screen.listing(view, '', 'Unlocked')}
        self.assertEqual(unlocked, view.present - {'a/shared', 'b/shared', 'ops/stock'})
        self.assertIn('Locked:1', skill_screen.summary(view))
        self.assertIn('Unlocked:' + str(len(unlocked)), skill_screen.summary(view))
        self.assertIn('Curator: Locked', view.describe('ops/stock'))
        self.assertIn('Curator: Unknown', view.describe('a/shared'))
        self.assertNotIn('private fixture', self.command(keys='q\n'))

    def test_unsupported(self):
        report = skill_runtime.scan(self.home, self.c['installation_id'], self.view().request(),
                                    image=self.home / 'image', native=None)
        self.assertIsNone(report['locks'][self.name])
        self.assertIsNone(report['locks']['ops/stock'])
        self.assertFalse(report['lock_ids'])

    def test_details_only_on_request(self):
        with patch('skill_inspect.describe', return_value=['Reference: fixture']) as describe:
            self.command(keys='/workspace-git\nq\n')
            describe.assert_not_called()
            self.assertIn('Reference: fixture', self.command(keys='/workspace-git\n\nq\n'))
            describe.assert_called_once()

    def test_separate_plan_and_drift(self):
        output = self.command(keys='/repo\n \nl\n/workspace-git\n \nx\nb\ns\ny\n')
        self.assertIn('Lock  web/repo', output)
        saved = json.loads(self.cli.plan.read_text())
        self.assertEqual(saved['actions'], {'web/repo': 'Lock'})
        self.assertIn('Cancelled', self.command('apply', '\n'))
        saved['actions'][self.name] = 'Remove'
        self.assertFalse(skill_apply.restore(self.view(), saved))
        (self.store / 'web/repo/SKILL.md').write_text('replacement')
        with self.assertRaisesRegex(app.InputError, 'Stale'):
            self.command('apply', 'y\n')
        self.assertEqual(self.cli.calls, 0)

    def test_late_lock_blocks_content(self):
        self.command(keys='/workspace-git\n \nx\ns\ny\n')
        def lock(prompt):
            self.usage.write_text(json.dumps({self.name: {'locked': True}}))
            return 'yes'
        with patch('builtins.input', lock), self.assertRaises(app.InputError):
            self.command('apply')
        self.assertEqual(self.cli.calls, 0)
        view = self.view()
        view.states[self.name] = 'Update'
        view.updates()
        self.assertFalse(view.actions)
        self.assertFalse(view.choices(self.name))

    def test_partial_and_missing_unlock_record_are_not_success(self):
        self.command(keys='/ops/stock\n \nl\ns\ny\n')
        def lose_record(*args):
            self.usage.write_text('{}')
            return {'ops/stock': True}
        with patch.object(skill_apply, 'dispatch_locks', lose_record), self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        self.assertTrue(json.loads(self.cli.plan.read_text())['dispatched'])
        with self.assertRaisesRegex(app.InputError, 'No reusable plan'):
            self.command('apply', 'y\n')

    def test_partial_acknowledgements(self):
        self.command(keys='/mine\n \nl\n/web/repo\n \nl\ns\ny\n')
        def partial(*args):
            records = json.loads(self.usage.read_text())
            records['mine'] = {'locked': True}
            self.usage.write_text(json.dumps(records))
            return {'mine': True, 'web/repo': False}
        with patch.object(skill_apply, 'dispatch_locks', partial), patch('builtins.print') as report, \
                self.assertRaises(app.InputError):
            self.command('apply', 'y\n')
        report.assert_any_call('Verified: mine')
        report.assert_any_call('Failed or unverified: web/repo')
        self.assertTrue(json.loads(self.cli.plan.read_text())['dispatched'])

    def test_disabled_and_unsafe_native_lockfile(self):
        view = self.view()
        view.consume(skill_runtime.scan(self.home, self.c['installation_id'], view.request(),
                                        image=self.home / 'image', disabled={'repo'}))
        self.assertEqual(view.activation('web/repo'), 'Disabled')
        self.assertEqual(view.lock_choice('web/repo'), 'Lock')
        (self.store / '.usage.json.lock').symlink_to(self.usage)
        self.assertIsNone(self.view().lock_choice('web/repo'))

    def test_gateway_refuses_mixed_dispatch_even_before_transport(self):
        view = self.view()
        view.actions = {'ops/stock': 'Unlock', self.name: 'Remove'}
        with self.assertRaises(app.InputError):
            skill_apply.dispatch_locks(app, self.c, view)
        self.assertEqual(self.cli.calls, 0)

    def test_lock_state_drift_during_confirmation(self):
        self.command(keys='/ops/stock\n \nl\ns\ny\n')
        def unlock(prompt):
            self.usage.write_text(json.dumps({'stock': {'locked': False}}))
            return 'yes'
        with patch('builtins.input', unlock), self.assertRaisesRegex(app.InputError, 'Changed during review'):
            self.command('apply')
        self.assertFalse(json.loads(self.cli.plan.read_text()).get('dispatched'))
        self.assertEqual(self.cli.calls, 0)

    def test_ambiguous_hub_identity(self):
        (self.store / '.hub/lock.json').write_text(json.dumps({'installed': {
            'repo': {'install_path': 'web/repo', 'name': 'mine', 'source': 'github'}}}))
        view = self.view()
        self.assertIsNone(view.lock_choice('mine'))
        self.assertIsNone(view.lock_choice('web/repo'))

    def gateway(self, config, *args, data=None, **kwargs):
        # Execute the shipped -I -S program in a child with no inherited profile.
        code, argv, body = unpack(self, args, data)
        code = code.replace("'/opt/data'", repr(str(self.home))).replace(
            "'/opt/hermes/skills'", repr(str(self.home / 'image'))).replace('    drop_privileges()', '    pass')
        return self.child(args[-1], data=frame(code, argv, body))

    def child(self, code, *args, data=None):
        code = native_fixture.native_source(code)
        return subprocess.run(['/opt/hermes/.venv/bin/python', '-I', '-S', '-B', '-c', code, *args],
                              input=data, capture_output=True, text=True, timeout=15, check=True,
                              cwd=self.home, env={'HOME': str(self.home), 'HERMES_HOME': str(self.home)}).stdout

    @unittest.skipUnless(Path('/opt/hermes/.venv/bin/python').is_file(), 'requires Hermes image')
    def test_native_individual_and_version_gate(self):
        before = self.usage.read_bytes()
        for table in (skill_runtime._USAGE_DIGESTS, skill_runtime._LOCK_DIGESTS):
            def unsupported(config, *args, **kwargs):
                for digest in table.values():
                    kwargs['data'] = kwargs['data'].replace(digest, '0' * 64)
                return self.gateway(config, *args, **kwargs)
            with self.subTest(table=table), patch.object(app, 'kube', side_effect=unsupported):
                view = self.view()
                self.assertEqual(view.curator(self.name), 'Unknown')
                self.assertFalse(view.choices(self.name))
                self.assertFalse(view.lock_choice('ops/stock'))
                self.assertEqual(self.usage.read_bytes(), before)
        with patch.object(app, 'kube', side_effect=self.gateway):
            self.command(keys='/ops/stock\n \nl\ns\ny\n')
            self.assertIn('Verified: ops/stock', self.command('apply', 'y\n'))
            self.assertIs(json.loads(self.usage.read_text())['stock']['locked'], False)
            self.command(keys='/ops/stock\n \nl\ns\ny\n')
            self.assertIn('Verified: ops/stock', self.command('apply', 'y\n'))
            self.assertEqual(json.loads(self.usage.read_text()), json.loads(before))

    @unittest.skipUnless(Path('/opt/hermes/.venv/bin/python').is_file(), 'requires Hermes image')
    def test_native_bulk(self):
        before = self.usage.read_bytes()
        with patch.object(app, 'kube', side_effect=self.gateway):
            out = self.command(keys='/mine\nl\ns\ny\n')
            self.assertIn('Lock  web/repo', out)
            self.assertIn('Excluded: a/shared', out)
            self.assertEqual(self.usage.read_bytes(), before)
            self.command('apply', 'yes\n')
            record = json.loads(self.usage.read_text())
            self.assertEqual(record['repo'], {'locked': True, 'pinned': True, 'use_count': 11})
            self.assertTrue(record[self.name]['locked'])
            self.assertNotIn('shared', record)
            self.child((ROOT / 'lib/skill_runtime.py').read_text() + '''
native = native_locks(os.environ['HOME'])
from tools import skill_lock
assert native.is_locked('repo')
assert skill_lock.path_refusal([str(Path.cwd() / 'skills/web/repo/SKILL.md')])
''')
            (self.store / 'new').mkdir()
            (self.store / 'new/SKILL.md').write_text('new')
            self.command(keys='/new\na\ns\ny\n')
            self.assertIn('Cancelled', self.command('apply', 'y\n'))
            self.command('apply', 'UNLOCK ALL\n')
            final = json.loads(self.usage.read_text())
            self.assertNotIn('new', final)
            self.assertEqual(final['repo'], {'locked': False, 'pinned': True, 'use_count': 11})
            self.assertFalse(final['stock']['locked'])
