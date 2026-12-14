"""Offline contracts for the six shared starter procedures; no provisioning."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / 'examples/bootstrap-shared/skills'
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
    def test_worktree_inspection_example(self):
        source = SKILLS.parents[2]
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

    @unittest.skipUnless(shutil.which('ansible-playbook'), 'optional existing controller needed')
    def test_fact_selection_and_second_converge(self):
        source = SKILLS / 'tbo-ansible-role-template/templates/example_role'
        self.assertTrue(source.is_dir())
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shutil.copytree(source, work / 'roles/example_role')
            env = {k: v for k, v in os.environ.items() if not k.startswith('ANSIBLE_')}
            (work / 'ansible.cfg').write_text('[defaults]\n')
            env.update(HOME=tmp, ANSIBLE_CONFIG=str(work / 'ansible.cfg'), ANSIBLE_NOCOLOR='1',
                       ANSIBLE_LOCAL_TEMP=str(work / 'control'))
            for distro, version, family, expected in (
                ('Ubuntu', '24.04', 'Debian', 'debian'),
                ('Rocky', '9.4', 'RedHat', 'rocky-9'),
                ('AlmaLinux', '9.4', 'RedHat', 'rhel'),
                ('Other', '1.0', 'Other', 'generic'),
            ):
                with self.subTest(distro=distro):
                    facts = {'distribution': distro, 'distribution_version': version,
                                 'distribution_major_version': version.split('.')[0], 'os_family': family}
                    play = [{'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
                                 'become': False, 'roles': ['example_role'],
                                 'vars': {'ansible_facts': facts, 'example_output': str(work / distro),
                                           'ansible_remote_tmp': str(work / 'target-temp')}}]
                    (work / 'play.json').write_text(json.dumps(play))
                    cmd = ['ansible-playbook', '-i', 'localhost,', '--limit', 'localhost', 'play.json']
                    for extra in (['--syntax-check'], [], []):
                        p = subprocess.run(cmd + extra, check=False, cwd=work, env=env, text=True,
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
                        self.assertEqual(p.returncode, 0, p.stdout)
                    self.assertRegex(p.stdout, r'changed=0\s+unreachable=0\s+failed=0')
                    self.assertEqual((work / distro).read_text().strip(), expected)


if __name__ == '__main__':
    unittest.main()
