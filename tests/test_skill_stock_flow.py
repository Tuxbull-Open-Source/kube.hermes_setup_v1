"""Confirmed manager plans using the real adapter in a disposable home."""
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import test_skill_stock as fixture
from test_skill_stock import PACKAGE, CONFIG, app
from test_skill_live import ROOT
from test_skill_transport import unpack
from skill_transport import frame
import skill_apply


@unittest.skipUnless(Path(fixture.PYTHON).is_file(), 'requires the Hermes qualification image')
class StockFlow(unittest.TestCase):
    def setUp(self):
        self.gateway = g = fixture.Stock()
        self.addCleanup(g.doCleanups)
        g.setUp()
        self.config = g.home / 'instance.json'
        self.config.write_text(json.dumps(CONFIG))
        self.config.chmod(0o600)
        self.c = app.validate(CONFIG.copy())
        self.plan = skill_apply.companion(self.config, 'plan')
        self.writes = []
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch('skill_live.identity', return_value=(['ns', '', '', ''], ['dep'], 'vol')))
        stack.enter_context(patch('skill_apply.require_no_restore_lock'))
        stack.enter_context(patch.object(app, 'require_single_layout'))
        stack.enter_context(patch.object(app, 'kube', side_effect=self.kube))

    def kube(self, c, *args, data=None, timeout):
        g = self.gateway
        code, argv, body = unpack(self, args, data)
        if len(argv) == 2:
            code = code.replace("'/opt/data'", repr(str(g.home))).replace(
                "'/opt/hermes/skills'", repr(str(g.image)))
            return g.run_python(args[-1], data=frame(code, argv, body))
        request = json.loads(body)
        self.assertEqual(request['path'], PACKAGE)
        if 'action' in request:
            self.writes.append(request['action'])
        return g.kube(c, *args, data=data, timeout=timeout)

    def command(self, keys, fn=skill_apply.manage_live):
        with patch('sys.stdin', io.StringIO(keys)), contextlib.redirect_stdout(io.StringIO()) as out:
            fn(app, ROOT, self.config, self.c)
        return out.getvalue()

    def test_confirm_update(self):
        preview = self.command('/example\n \nu\ns\ny\n')
        self.assertIn('Preserved: references/local', preview.split(' PLAN PREVIEW')[-1])
        self.assertIn('Reference: running image', preview.split(' PLAN PREVIEW')[-1])
        self.assertEqual(json.loads(self.plan.read_text())['actions'], {PACKAGE: 'Update'})
        self.assertIn('Pending: Update', self.command('/example\n \nq\nq\n'))
        self.assertIn('Velero', self.command('\n', skill_apply.apply))
        self.assertFalse(self.writes)
        self.assertIn('running image', self.command('y\n', skill_apply.apply))
        self.assertEqual(self.writes, ['Update'])
        self.assertFalse(self.plan.exists())
        self.assertEqual(self.gateway.inspect()['local_only'], ['references/local', 'references/old'])
        self.assertFalse(skill_apply.companion(self.config, 'state').exists())

    def test_identical_marker_replacement_at_dispatch_preserves_evidence(self):
        self.command('/example\n \nr\ns\ny\n')
        original = self.gateway.kube

        def replace(*args, **kwargs):
            _, _, body = unpack(self, args[1:], kwargs['data'])
            if 'action' in json.loads(body):
                marker = self.gateway.local / 'SKILL.md'
                copy = self.gateway.home / 'replacement'
                copy.write_bytes(marker.read_bytes())
                copy.replace(marker)
            return original(*args, **kwargs)

        with patch.object(self.gateway, 'kube', side_effect=replace):
            with self.assertRaisesRegex(app.InputError, 'uncertain'):
                self.command('y\n', skill_apply.apply)
        self.assertTrue(json.loads(self.plan.read_text())['dispatched'])
        with self.assertRaisesRegex(app.InputError, 'No reusable plan'):
            self.command('y\n', skill_apply.apply)
        self.assertTrue((self.gateway.local / 'references/local').exists())

    def test_bad_adapter_response_keeps_inspection_only(self):
        info = self.gateway.inspect()
        for bad in (dict(info, version='other'), dict(info, effects={}), dict(info, inventory=None)):
            with patch.object(self.gateway, 'kube', return_value=json.dumps(bad)):
                menu = self.command('/example\n \nu\nr\nb\nq\n')
                self.assertIn('Read-only: Stock adapter', menu)
                self.assertIn('D Diff', menu)
                self.assertNotIn('U Update ', menu)
        self.assertFalse(self.writes)

    def test_reset_only_explicitly_and_separately(self):
        output = self.command('/example\nu\n \ni\nx\n \nr\n/installer-testing\n \ni\nb\ns\ny\n')
        self.assertIn('Source: Stock   State: Diverged   Pending: –', output)
        self.assertIn('Deleted: references/old', output)
        saved = json.loads(self.plan.read_text())
        self.assertEqual(saved['actions'], {PACKAGE: 'Reset'})
        for changes in ({PACKAGE: 'Update'}, {PACKAGE: 'Remove'}, {PACKAGE: 'Install'},
                        {PACKAGE: 'Reset', 'tbo-installer-testing': 'Install'}):
            self.plan.write_text(json.dumps(dict(saved, actions=changes)))
            with self.assertRaisesRegex(app.InputError, 'Stale plan'):
                self.command('y\n', skill_apply.apply)
        self.plan.write_text(json.dumps(saved))
        self.command('yes\n', skill_apply.apply)
        self.assertEqual(self.writes, ['Reset'])
        self.assertEqual(self.gateway.inspect()['local_only'], [])

    def test_stale_content_version_or_lock_blocks_apply(self):
        self.command('/example\n \nu\ns\ny\n')
        g = self.gateway
        for path in (g.local / 'references/local', g.source / 'references/new'):
            original = path.read_bytes()
            path.write_bytes(b'changed')
            with self.assertRaisesRegex(app.InputError, 'Stale plan'):
                self.command('y\n', skill_apply.apply)
            path.write_bytes(original)
        g.inject = 'del native.write_reference_inventory'
        with self.assertRaisesRegex(app.InputError, 'Stale plan'):
            self.command('y\n', skill_apply.apply)
        g.inject = ''

        def lock(prompt):
            (g.store / '.usage.json').write_text('{"example":{"locked":true}}')
            return 'y'

        with patch('builtins.input', side_effect=lock), self.assertRaisesRegex(app.InputError, 'Changed during review'):
            self.command('', skill_apply.apply)
        menu = self.command('/example\n \nr\nb\nq\n')
        self.assertIn('Read-only: Stock adapter: locked', menu)
        self.assertNotIn('lock status unknown', menu)
        self.assertNotIn('dispatched', json.loads(self.plan.read_text()))
        self.assertFalse(self.writes)
