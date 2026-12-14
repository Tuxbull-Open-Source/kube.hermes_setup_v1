"""Offline starter composition and choose-once configuration."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_cli import BASE, ROOT

sys.path.insert(0, str(ROOT / 'lib'))
ARCH = 'universal-system-architect'
ADMIN = 'universal-system-administrator'
COMMON = {'tbo-workspace-manager', 'tbo-workspace-git', 'tbo-ansible-role-template',
          'tbo-hetzner-ansible-lab', 'tbo-markdown-pdf'}


class Selection(unittest.TestCase):
    def test_shipping_bundles(self):
        import starter
        self.assertEqual(starter.resolve(Path('/nonexistent'), 'none'), {})
        for role, extra in [(ARCH, {'tbo-architecture-decision'}),
                            (ADMIN, {'tbo-linux-triage', 'tbo-linux-change-safety'})]:
            plan = starter.resolve(ROOT, role)
            self.assertEqual({k for k in plan if not k.startswith('skills/')}, {'SOUL.md', 'workspace/AGENTS.md'})
            self.assertEqual({k.split('/')[1] for k in plan if k.startswith('skills/')}, COMMON | extra)
            self.assertIn('skills/tbo-markdown-pdf/scripts/render.py', plan)
            self.assertTrue(all(isinstance(value, str) for value in plan.values()))
        self.assertNotEqual(starter.resolve(ROOT, ARCH)['SOUL.md'], starter.resolve(ROOT, ADMIN)['SOUL.md'])

    def test_selected_only_and_unsafe_sources(self):
        import starter
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(ROOT / 'examples', root / 'examples')
            profile = root / 'examples/bootstrap-profiles' / ARCH
            selection = profile / 'skills.json'
            name = 'tbo-workspace-manager'
            selection.write_text(json.dumps([name]))
            shared = root / 'examples/bootstrap-shared/skills' / name
            other = profile / 'skills' / name
            shutil.copytree(shared, other)
            with self.assertRaises(ValueError) as err:
                starter.resolve(root, ARCH)
            for source in (str(shared), str(other), ARCH):
                self.assertIn(source, str(err.exception))
            shutil.rmtree(other)
            for invalid, reason in (([name, name], 'duplicate'), (['../outside'], 'invalid skill name'),
                                    (['tbo-ansible'], 'exclusively'), (['tbo-not-present'], 'missing from both')):
                selection.write_text(json.dumps(invalid))
                with self.assertRaisesRegex(ValueError, reason):
                    starter.resolve(root, ARCH)
            selection.write_text(json.dumps([name]))
            (shared / 'link').symlink_to('/dev/null')
            with self.assertRaisesRegex(ValueError, 'symlinks are not allowed'):
                starter.resolve(root, ARCH)

    def test_choose_once_no_tool_changes_or_existing_audit(self):
        from types import SimpleNamespace

        import installer
        import starter
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ', {}, clear=True):
            base = Path(d)
            source = base / 'answers.json'
            source.write_text(json.dumps({**BASE, 'ansible_bootstrap': 'disabled', 'ssh_keygen': 'enabled', 'starter_role': ADMIN}))
            dst = base / 'private/config.json'
            args = SimpleNamespace(config=dst, source=source, non_interactive=False)
            # Isolate the prompt/precedence contract; test_shipping_bundles checks the catalog.
            with (patch('walkthrough.discover', return_value=[]),
                  patch('builtins.input', side_effect=[''] * 8 + ['architect'] + [''] * 5 + ['yes']),
                  patch.object(starter, 'resolve', return_value={'SOUL.md': 'sample'}) as preflight):
                installer.configure(args)
            preflight.assert_called_once_with(ROOT, ARCH)
            saved = json.loads(dst.read_text())
            self.assertEqual((saved['starter_role'], saved['ansible_bootstrap'], saved['ssh_keygen']), (ARCH, 'disabled', 'enabled'))
            args.non_interactive = True
            with self.assertRaises(ValueError):
                installer.configure(args)
            args.source = None
            with patch.object(starter, 'resolve', side_effect=AssertionError('existing content audit')):
                installer.configure(args)
            self.assertEqual(saved, json.loads(dst.read_text()))
