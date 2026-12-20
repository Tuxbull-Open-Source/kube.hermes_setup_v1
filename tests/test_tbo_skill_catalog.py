"""Offline contracts for the six shared starter procedures; no provisioning."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / 'examples/skills'
NAMES = ('workspace-manager', 'workspace-git', 'architecture-decision',
         'linux-change-safety', 'ansible-role-template', 'hetzner-ansible-lab')


class Catalog(unittest.TestCase):
    def test_sources_and_relative_links(self):
        for suffix in NAMES:
            name = 'tbo-' + suffix
            with self.subTest(name=name):
                root = SKILLS / name
                self.assertTrue((root / 'SKILL.md').is_file(), name)
                data = (root / 'SKILL.md').read_text()
                first, meta, body = data.split('---\n', 2)
                self.assertEqual(first, '')
                self.assertIn(f'name: {name}\n', meta)
                self.assertRegex(meta, r'(?m)^description: .{1,60}$')
                self.assertIn('## Verification', body)
                for link in re.findall(r'\]\(([^):]+)\)', body):
                    self.assertTrue((root / link).exists(), link)

    def test_workspace_handoff_example(self):
        # Rehearse the documented human procedure; not an automated cleaner.
        with tempfile.TemporaryDirectory() as tmp:
            topic = Path(tmp) / 'report-review'
            topic.mkdir()
            unknown, deliverable, scratch = (topic / n for n in ('notes.tmp', 'report.md', 'render.tmp'))
            unknown.write_bytes(b'pre-existing notes')
            deliverable.write_bytes(b'final report')
            scratch.write_bytes(b'disposable render')
            scratch.unlink()
            self.assertEqual({p.name: p.read_bytes() for p in topic.iterdir()},
                             {'notes.tmp': b'pre-existing notes', 'report.md': b'final report'})

    @unittest.skipUnless(shutil.which('git'), 'Git not available')
    def test_pinned_preview_and_guarded_fast_forward(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, preview = Path(tmp) / 'shared', Path(tmp) / 'preview'
            repo.mkdir()
            env = {'PATH': os.environ['PATH'], 'HOME': tmp, 'GIT_CONFIG_NOSYSTEM': '1',
                   'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_ALLOW_PROTOCOL': 'file'}

            def git(*args, cwd=repo):
                return subprocess.check_output(
                    ['git', '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid', *args],
                    cwd=cwd, env=env, text=True, stderr=subprocess.STDOUT).strip()

            git('init', '-q', '-b', 'shared')
            (repo / '.gitignore').write_text('state.local\n')
            (repo / 'notes').write_text('original')
            git('add', '.gitignore', 'notes')
            git('commit', '-qm', 'base')
            tested = git('rev-parse', 'HEAD')
            git('worktree', 'add', '--detach', str(preview), tested)
            git('switch', '-c', 'review')
            (repo / 'source').write_text('updated')
            git('add', 'source')
            git('commit', '-qm', 'review advanced')
            new = git('rev-parse', 'review')
            self.assertNotEqual(tested, new)
            self.assertEqual(git('rev-parse', 'HEAD', cwd=preview), tested)

            git('switch', 'shared')
            (repo / 'notes').write_text('local edit')
            (repo / 'state.local').write_text('local state')
            merge = ('merge', '--ff-only', '--no-autostash', '--no-overwrite-ignore')
            git(*merge, new)
            self.assertEqual(git('rev-parse', 'HEAD'), new)
            git('switch', 'review')
            git('add', '-f', 'state.local')
            git('commit', '-qm', 'incoming path collision')
            git('switch', 'shared')
            (repo / 'state.local').write_text('private fixture')
            with self.assertRaises(subprocess.CalledProcessError):
                git(*merge, git('rev-parse', 'review'))
            self.assertEqual(git('rev-parse', 'HEAD'), new)
            self.assertEqual((repo / 'notes').read_text(), 'local edit')
            self.assertEqual((repo / 'state.local').read_text(), 'private fixture')

    @unittest.skipUnless(shutil.which('git'), 'Git not available')
    def test_worktree_inspection_example(self):
        source = SKILLS.parents[1]
        if not (source / '.git').exists():
            self.skipTest('source archive has no history for a local fixture')
        with tempfile.TemporaryDirectory() as tmp:
            repo, review = Path(tmp) / 'git/example.repo', Path(tmp) / 'review'
            repo.mkdir(parents=True)

            def git(*args, cwd=repo):
                return subprocess.check_output(['git', *args], cwd=cwd, text=True,
                                               stderr=subprocess.STDOUT)

            git('init', '-q')
            # Reuse an existing commit, without creating or publishing one.
            git('-c', 'protocol.file.allow=always', 'fetch', '--depth=1', str(source), 'HEAD')
            git('branch', 'review-local', 'FETCH_HEAD')
            git('worktree', 'add', '-q', str(review), 'review-local')
            (review / 'unknown.fixture').write_bytes(b'unknown origin')
            self.assertIn(str(review), git('worktree', 'list', '--porcelain'))
            self.assertIn('?? unknown.fixture', git('status', '--short', '--branch', cwd=review))
            self.assertIn(git('rev-parse', '--short', 'review-local').strip(),
                          git('log', '--branches', '--not', '--remotes', '--oneline'))
            # There is no review service in this fixture: open/merged is unknown.
            self.assertTrue((review / 'unknown.fixture').is_file())

    def test_role_guidance_uses_canonical_template_without_bundled_code(self):
        source = SKILLS / 'tbo-ansible-role-template'
        self.assertFalse((source / 'templates').exists())
        files = {p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file()}
        self.assertEqual(files, {'SKILL.md', 'references/NOTICE.md'})
        content = (source / 'SKILL.md').read_text()
        for required in ('https://github.com/Tuxbull-Open-Source/ansible.template',
                         '<workspace>/ansible/roles/<RoleName>',
                         'tasks/main.yml', 'tasks/include-file.yml',
                         'requirements matrix', 'final repository', 'idempotency',
                         'Remove demo content before implementing a new role',
                         'defaults/main.yml', 'vars/main.yml', 'handlers/main.yml'):
            self.assertIn(required, content)
        self.assertNotIn('templates/example_role', content)


if __name__ == '__main__':
    unittest.main()
