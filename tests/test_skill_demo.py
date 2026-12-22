"""Offline UI contracts. No profile, configuration or Kubernetes required."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))


class SkillDemo(unittest.TestCase):
    def run_demo(self, *args, keys=''):
        return subprocess.run(['bash', 'maintenance.sh', '--config', '/missing/instance.json',
                               'skill', 'manage', *args], cwd=ROOT, input=keys, text=True,
                              env=dict(os.environ, TERM='dumb'), capture_output=True, timeout=10)

    def test_requires_demo_and_never_opens_instance(self):
        self.assertNotEqual(self.run_demo().returncode, 0)
        result = self.run_demo('--demo')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('DEMO', result.stdout)
        self.assertIn('installer-testing', result.stdout)

    def test_catalog_and_two_extras(self):
        import skill_catalog as catalog
        demo = catalog.Demo(ROOT)
        self.assertEqual(len(demo.entries), 21)
        self.assertEqual(len(demo.selection), 12)
        for name in ('tbo-installer-testing', 'tbo-git-publication-safety'):
            demo.toggle(name)
        self.assertEqual(len(demo.selection), 14)
        self.assertEqual(len(demo.entries['tbo-git-publication-safety'].files), 5)
        demo.reset()
        self.assertEqual(len(demo.selection), 12)
        demo.next_role()
        self.assertEqual(len(demo.selection), 11)
        demo.next_role()
        self.assertFalse(demo.selection)

    def test_only_clean_updates_and_separate_modes(self):
        import skill_catalog as catalog
        demo = catalog.Demo(ROOT)
        demo.switch()
        demo.toggle('tbo-installer-testing')
        demo.updates()
        self.assertEqual(demo.actions, {'tbo-installer-testing': 'Install', 'tbo-workspace-git': 'Update'})
        demo.toggle('tbo-linux-change-safety')
        self.assertEqual(demo.actions['tbo-linux-change-safety'], 'Replace')
        demo.toggle('tbo-linux-change-safety')
        self.assertEqual(demo.actions['tbo-linux-change-safety'], 'Remove')
        demo.toggle('tbo-linux-change-safety')
        self.assertNotIn('tbo-linux-change-safety', demo.actions)
        demo.switch()
        self.assertNotIn('tbo-installer-testing', demo.selection)
        demo.switch()
        self.assertEqual(demo.actions['tbo-installer-testing'], 'Install')

    def test_matching_whole_bundle_and_unknown_origin(self):
        from skill_catalog import compare, digest
        initial = {'SKILL.md': b'a', 'references/example.md': b'b'}
        local = dict(initial, extra=b'c')
        ref = digest(initial)
        self.assertEqual(compare(initial, initial, None), 'Matches')
        self.assertEqual(compare(initial, local, None), 'Unknown')
        self.assertEqual(compare(initial, local, ref), 'Modified')
        self.assertEqual(compare(local, initial, ref), 'Update')
        self.assertEqual(compare(dict(initial, extra=b'd'), local, ref), 'Diverged')
        self.assertEqual(compare(initial, {'SKILL.md': b'a'}, ref), 'Incomplete')
        self.assertEqual(compare(initial, None, ref), 'Removed')
        self.assertEqual(compare(initial, None, None), 'Available')

    def test_line_mode_review_is_only_a_preview(self):
        result = self.run_demo('--demo', keys='/installer-testing\nx\ns\nb\nm\nu\ns\nq\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('13 selected', result.stdout)
        self.assertIn('Update  tbo-workspace-git', result.stdout)
        self.assertIn('Nothing saved or applied', result.stdout)
