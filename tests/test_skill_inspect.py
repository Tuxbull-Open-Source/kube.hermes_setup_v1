"""Exercise the isolated gateway program under the fixture user's identity."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_ms1 import app, CONFIG
from test_skill_transport import unpack
from skill_transport import frame
import skill_runtime
from skill_catalog import Entry, digest


class Inspection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / 'profile'
        self.image = self.root / 'image'
        self.store = self.home / 'skills'
        self.store.mkdir(parents=True)
        (self.home / '.hermes-setup-id').write_text(CONFIG['installation_id'])
        self.name = 'tbo-test'
        self.reference = self.root / 'examples/skills' / self.name
        self.local = self.store / self.name
        for folder, body in [(self.reference, 'checkout'), (self.local, 'private-body')]:
            folder.mkdir(parents=True)
            (folder / 'SKILL.md').write_text(body)
        self.responses = []
        self.view = SimpleNamespace(app=app, config=CONFIG, root=self.root,
            target=([], [''] * 7 + [app.IMAGE], 'claim'),
            entries={self.name: Entry('Optional', '', {'SKILL.md': b'checkout'})},
            baselines={self.name: digest({'SKILL.md': b'baseline'})},
            states={self.name: 'Diverged'}, sources={self.name: 'TBO'})
        self.identity = patch('skill_live.identity', return_value=self.view.target)
        self.addCleanup(self.identity.stop)
        self.lookup = self.identity.start()
        kube = patch.object(app, 'kube', side_effect=self.execute)
        self.addCleanup(kube.stop)
        kube.start()

    def execute(self, config, *args, data, timeout):
        self.assertIn('-i', args)
        self.assertEqual(args[-4:-1], ('-S', '-B', '-c'))
        code, argv, body = unpack(self, args, data)
        code = code.replace('/opt/data', str(self.home)).replace('/opt/hermes/skills', str(self.image))
        if os.geteuid() != 10000:
            code = code.replace('runtime.drop_privileges()', 'pass')
        result = subprocess.run([sys.executable, *args[7:]], input=frame(code, argv, body),
                                capture_output=True, text=True, timeout=timeout, cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.responses.append(result.stdout)
        return result.stdout

    def show(self, keys, result='back'):
        import skill_inspect
        with patch('sys.stdin', io.StringIO(keys)), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(skill_inspect.show(self.view, self.name), result)
        return out.getvalue()

    def test_explicit_scope_and_metadata_only_overview(self):
        for stock in (False, True):
            if stock:
                self.stock()
            self.responses.clear()
            (self.local / 'SKILL.md').write_bytes(b'private-body\x1b[2J\n')
            os.utime(self.local / 'SKILL.md', (0, 0))
            os.utime(self.reference / 'SKILL.md', (1, 1))
            (self.local / 'refs').mkdir()
            (self.local / 'refs/extra').write_text('second-private')
            (self.local / 'z').write_bytes(b'\x00binary-private')
            (self.local / 'zz').write_bytes(b'large-private' + b'x' * 524288)
            output = self.show('b\n')
            self.assertIn('Reference 1  Installed 4  +2 −1 (partial)', output)
            self.assertIn('Installed: 1970-01-01 00:00:00 UTC', output)
            self.assertIn('Reference: 1970-01-01 00:00:01 UTC', output)
            self.assertNotIn('private', str(self.responses))
            self.assertNotIn('private-body', output)
            output = self.show('\nb\nb\n')
            self.assertIn(r'+private-body\x1b[2J', output)
            self.assertNotIn('\x1b', output)
            self.assertNotIn('second-private', str(self.responses))
            output = self.show('a\nq\n', 'quit')
            self.assertIn('second-private', output)
            self.assertIn('Binary', output)
            self.assertIn('Too large', output)
            self.assertNotIn('binary-private', str(self.responses))
            self.assertNotIn('large-private', str(self.responses))

    def test_require_live_binding_and_allowed_source_before_contact(self):
        import skill_inspect
        for source in ('GitHub', 'Hub', 'Custom'):
            self.view.sources[self.name] = source
            self.assertEqual(self.show('a\n'), '')
            self.assertEqual(skill_inspect.describe(self.view, self.name), [])
        self.view.sources[self.name] = 'TBO'
        del self.view.target
        self.assertIn('unavailable', self.show('b\n'))
        self.lookup.assert_not_called()

    def test_drift_symlink_and_new_hub_claim_block_disclosure(self):
        self.lookup.side_effect = [self.view.target, 'changed']
        self.assertIn('unavailable', self.show('b\n'))
        self.lookup.side_effect = None
        link = self.local / 'outside'
        link.symlink_to(self.home)
        self.assertIn('unavailable', self.show('b\n'))
        link.unlink()
        (self.store / '.hub').mkdir()
        (self.store / '.hub/lock.json').write_text(json.dumps({'installed': {
            'alias': {'install_path': self.name, 'source': 'github'}}}))
        self.assertIn('unavailable', self.show('b\n'))
        self.assertNotIn('private-body', str(self.responses))

    def test_new_unsafe_tbo_entry_cannot_bypass_inventory_policy(self):
        (self.local / '.private').write_text('sensitive')
        self.assertIn('unavailable', self.show('a\nb\nb\n'))
        self.assertNotIn('sensitive', str(self.responses))

    def test_malformed_metadata_cannot_render_controls_or_claim_equality(self):
        import skill_inspect
        with patch.object(app, 'kube', return_value=json.dumps(['invalid'] * 3)):
            self.assertIn('Installed vs reference: Unknown', skill_inspect.describe(self.view, self.name))
        row = dict(path='file', state='Local', size=1, reference_time='–', installed_time='–',
                   added=None, removed=None, reason='\x1b[2J')
        with patch.object(app, 'kube', return_value=json.dumps([0, 1, [row]])):
            self.assertIn('unavailable', self.show('b\n'))

    def stock(self):
        self.name = 'category/example'
        self.reference = self.image / self.name
        self.local = self.store / self.name
        for folder, body in [(self.reference, 'image'), (self.local, 'private-body')]:
            folder.mkdir(parents=True)
            (folder / 'SKILL.md').write_text(body)
        self.manifest = self.store / '.bundled_manifest'
        self.manifest.write_text('example:' + 'a' * 32)
        self.view.sources[self.name] = 'Stock'
        self.view.states[self.name] = 'Diverged'

    def test_stock_baseline_and_current_image_are_independent(self):
        import skill_inspect
        self.stock()
        lines = skill_inspect.describe(self.view, self.name)
        self.assertIn(app.IMAGE.split(':')[-2].split('@')[0], ' '.join(lines))
        self.assertEqual(sum(s.endswith(': Different') for s in lines), 3)
        with skill_runtime.directory(None, self.local) as folder:
            self.manifest.write_text('example:' + skill_runtime.stock_digest(folder))
        self.assertIn('Installed vs baseline: Identical', skill_inspect.describe(self.view, self.name))
        self.manifest.write_text('example:unknown')
        lines = skill_inspect.describe(self.view, self.name)
        self.assertIn('Installed vs baseline: Unknown', lines)
        self.assertIn('Installed vs reference: Different', lines)
        (self.reference / 'SKILL.md').unlink()
        self.assertIn('Installed vs reference: Unknown', skill_inspect.describe(self.view, self.name))
        self.reference.rename(self.root / 'removed')
        self.assertIn('Installed vs reference: Unknown', skill_inspect.describe(self.view, self.name))
        self.assertNotIn('private-body', str(self.responses))

    def test_checkout_revision_labels(self):
        import skill_inspect
        for tag, dirty, expected in [('v1.2.3', '', 'v1.2.3'), ('', '', 'abcdef123456'),
                                     ('v1.2.3', ' M example', 'local changes')]:
            with patch('skill_inspect._git', side_effect=['abcdef123456', dirty, tag]):
                lines = skill_inspect.describe(self.view, self.name)
            self.assertIn(expected, lines[0])
            if dirty:
                self.assertNotIn(tag, lines[0])

    def test_tbo_three_fingerprints_and_missing_evidence(self):
        import skill_inspect
        lines = skill_inspect.describe(self.view, self.name)
        self.assertEqual(sum(s.endswith(': Different') for s in lines), 3, lines)
        self.view.baselines.clear()
        (self.local / 'SKILL.md').write_text('checkout')
        lines = skill_inspect.describe(self.view, self.name)
        self.assertIn('Installed vs baseline: Unknown', lines)
        self.assertIn('Reference vs baseline: Unknown', lines)
        self.assertIn('Installed vs reference: Identical', lines)
        self.assertNotIn('private-body', str(self.responses))
