"""Exercise the local contribution check without using private input."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check_skill_contributions as checker


class SkillContributions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'skills'
        self.skill = self.root / 'tbo-demo'
        self.skill.mkdir(parents=True)
        self.header = '---\nname: tbo-demo\ndescription: Check a sample.\n---\n'
        (self.skill / 'SKILL.md').write_text(self.header)

    def run_check(self):
        return subprocess.run([sys.executable, '-I', '-B', checker.__file__, str(self.root)],
                              capture_output=True, text=True, timeout=10)

    def test_public_catalog(self):
        self.assertEqual(checker.check(checker.CATALOG), [])

    def test_report_categories_not_input(self):
        token = 'ghp_' + 'Z' * 36
        samples = [('scripts/test.py', token), ('references/demo.md', 'password: sample-only'),
                   ('templates/demo.ini', 'https://name:sample-only@example.org'),
                   ('example.txt', '-----BEGIN ' + 'OPENSSH PRIVATE KEY-----')]
        for path, text in samples:
            target = self.skill / path
            target.parent.mkdir(exist_ok=True)
            target.write_text('first\n' + text)
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        for path, text in samples:
            self.assertIn(path + ':2:', result.stdout)
            self.assertNotIn(text, result.stdout + result.stderr)
        self.assertNotIn('sample-only', result.stdout + result.stderr)
        self.assertNotIn(str(self.root), result.stdout)
        self.assertEqual(result.stderr, '')

    def test_portability_and_documentation_examples(self):
        file = self.skill / 'example.txt'
        file.write_text('192.0.2.1 2001:db8::1 demo.example.org /home/<user>/file token=${VALUE}')
        self.assertEqual(checker.check(self.root), [])
        for value in ('10.1.2.3', 'fd00::1', 'node.internal', '/home/demo/file', '/opt/data/private'):
            with self.subTest(value=value):
                file.write_text(value)
                self.assertTrue(checker.check(self.root))

    def test_installer_paths_are_not_a_blanket_exception(self):
        ansible = self.root / 'tbo-ansible'
        ansible.mkdir()
        skill = ansible / 'SKILL.md'
        skill.write_text(self.header.replace('tbo-demo', 'tbo-ansible') + '/opt/data/ansible/bin')
        self.assertEqual(checker.check(self.root), [])
        skill.write_text(skill.read_text() + '/private')
        self.assertTrue(checker.check(self.root))

    def test_links_metadata_and_inert_scripts(self):
        target = self.skill / 'example.py'
        target.write_text('raise RuntimeError("not an import")')
        skill = self.skill / 'SKILL.md'
        skill.write_text(self.header + '[example](example.py#section)')
        self.assertEqual(checker.check(self.root), [])
        for contents in (self.header + '[x](missing.md)', self.header + '[x](%2e%2e/outside)',
                         self.header.replace('tbo-demo', 'tbo-other'),
                         self.header.replace('description:', 'name: tbo-demo\ndescription:'),
                         self.header.replace('Check a sample.', '')):
            skill.write_text(contents)
            self.assertTrue(checker.check(self.root))

    def test_never_follow_links_or_skip_unreadable_content(self):
        outside = self.root.parent / 'outside'
        outside.write_text('not part of the catalog')
        link = self.skill / 'link'
        link.symlink_to(outside)
        (self.skill / 'SKILL.md').write_text(self.header + '[x](link)')
        self.assertEqual(self.run_check().returncode, 1)
        link.unlink()
        link.write_bytes(b'\xff')
        self.assertEqual(self.run_check().returncode, 1)
        self.assertTrue(checker.check(self.root / 'missing'))
