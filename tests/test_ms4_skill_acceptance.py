"""Run the skill worksheets against local fixtures, never an agent or a provider."""
import doctest
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_cli import BASE, ROOT

sys.path.insert(0, str(ROOT / 'lib'))
import ansible_bootstrap
import installer
import starter
import starter_copy

DOC = ROOT / 'steering/MS4_SKILL_ACCEPTANCE.md'


class SkillExercises(unittest.TestCase):
    def worksheet(self, title):
        sections = re.split(r'^## (.+)$', DOC.read_text(), flags=re.MULTILINE)
        body = dict(zip(sections[1::2], sections[2::2]))[title]
        with tempfile.TemporaryDirectory() as tmp:
            test = doctest.DocTestParser().get_doctest(body, {'scratch': Path(tmp)}, title, str(DOC), 0)
            self.assertTrue(test.examples, 'worksheet must contain executable examples')
            doctest.DebugRunner(verbose=False).run(test)

    def test_decision(self):
        self.worksheet('Architecture decision')

    def test_triage(self):
        self.worksheet('Read-only Linux triage')

    def test_change(self):
        self.worksheet('Manual and fleet change control')

    def test_cloud(self):
        self.worksheet('Hetzner offline ledger')

    def render_addon(self, role, enabled):
        objects = installer.render(dict(BASE, installation_id='a'*32, starter_role=role,
                                        ansible_bootstrap='enabled' if enabled else 'disabled'))
        maps = [json.loads(o['data']['templates.json']) for o in objects
                if 'templates.json' in o.get('data', {})]
        self.assertEqual(len(maps), int(enabled))
        return maps[0] if maps else {}

    def test_ansible_single_owner(self):
        key = 'skills/tbo-ansible/SKILL.md'
        for role in (starter.ARCHITECT, starter.ADMINISTRATOR):
            plan = starter.resolve(ROOT, role)
            self.assertNotIn(key, plan)
            self.assertFalse(any(p.startswith('workspace/ansible/') for p in plan))
            for enabled in (False, True):
                with self.subTest(role=role, enabled=enabled), tempfile.TemporaryDirectory() as tmp:
                    home = Path(tmp)
                    starter_copy.deliver(home, 'a'*32, 'b'*32, role, plan)
                    addon = self.render_addon(role, enabled)
                    self.assertTrue(set(plan).isdisjoint(addon))
                    for p, content in addon.items():
                        ansible_bootstrap.create_file(home / p, content)
                    self.assertEqual((home / key).exists(), enabled)
                    work = home / 'workspace/ansible'
                    self.assertEqual(work.exists(), enabled)
                    if enabled:
                        self.assertEqual((home / key).read_bytes(), (ROOT / 'examples' / key).read_bytes())
                        inventory = work / 'inventory/hosts.ini'
                        inventory.write_text('# operator-owned\n')
                        self.assertFalse(ansible_bootstrap.create_file(inventory, addon['workspace/ansible/inventory/hosts.ini']))
                        self.assertEqual(inventory.read_text(), '# operator-owned\n')

    @unittest.skipUnless(shutil.which('ansible-playbook') and shutil.which('ansible-inventory'),
                         'localhost execution needs existing Ansible CLIs; no install')
    def test_seeded_localhost_play(self):
        for role in (starter.ARCHITECT, starter.ADMINISTRATOR):
            with self.subTest(role=role), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                work = root / 'workspace/ansible'
                for p, text in self.render_addon(role, True).items():
                    if p.startswith('workspace/ansible/'):
                        ansible_bootstrap.create_file(root / p, text)
                # Relocate the seed's absolute runtime paths to the disposable home.
                config = work / 'ansible.cfg'
                config.write_text(config.read_text().replace('/opt/data/', tmp + '/'))
                env = {'PATH': os.environ['PATH'], 'HOME': tmp, 'ANSIBLE_CONFIG': str(config),
                       'PYTHONDONTWRITEBYTECODE': '1', 'LC_ALL': 'C.UTF-8'}

                def run(cmd, work=work, env=env):
                    return subprocess.run(cmd, cwd=work, env=env, text=True, capture_output=True,
                                          check=True, timeout=60).stdout

                self.assertEqual(re.findall(r'\|--([^@\s]+)$', run(['ansible-inventory', '--graph']), re.MULTILINE), ['localhost'])
                play = ['ansible-playbook', '--connection', 'local', '--limit', 'localhost',
                        '-e', 'ansible_python_interpreter=' + sys.executable, 'playbooks/ping-local.yml']
                run(play + ['--syntax-check'])
                self.assertRegex(run(play), r'localhost\s+: ok=1\s+changed=0\s+unreachable=0\s+failed=0')
