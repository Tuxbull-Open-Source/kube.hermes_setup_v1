"""Offline native launcher → selected bundle → customized cold payload. No cluster."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import maintenance_backup_payload as payload
import starter_copy
import starter_install
import volumes
from test_cli import BASE, ROOT
from test_ms1 import app

ARCH = 'universal-system-architect'
ADMIN = 'universal-system-administrator'


class NativeLifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # Interactive discovery may try kubectl. Never inherit a usable client,
        # SSH agent, setup overrides, kubeconfig or operator home.
        tools = self.root / 'bin'
        tools.mkdir()
        (tools / 'python3').symlink_to(sys.executable)
        (tools / 'dirname').symlink_to(shutil.which('dirname'))
        self.env = {'HOME': tmp.name, 'PATH': str(tools), 'TERM': 'dumb'}

    def configure(self, directory, source, *args, answers='', overrides=None):
        directory.mkdir()
        preseed = directory / 'input.json'
        preseed.write_text(json.dumps({**BASE, **source}))
        config = directory / 'private' / 'instance.json'
        result = subprocess.run([ROOT / 'configure.sh', '--config', config, '--from', preseed, *args],
                                input=answers, capture_output=True, text=True, timeout=15, check=False,
                                env={**self.env, **(overrides or {})})
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return json.loads(config.read_bytes()), result.stdout

    def test_native_first_run_to_sealed_home_and_cold_restore(self):
        for choice, role, default, unique in [('', 'none', 'disabled', None),
                                              ('architect', ARCH, 'enabled', 'tbo-architecture-decision'),
                                              ('administrator', ADMIN, 'enabled', 'tbo-linux-triage')]:
            with self.subTest(role=role):
                d = self.root / role
                c, transcript = self.configure(d, {}, answers=choice + '\n' * 14 + 'yes\n')
                self.assertEqual((c['starter_role'], c['ansible_bootstrap'], c['ssh_keygen']),
                                 (role, default, default))
                for label in ('Optional Ansible bootstrap', 'Optional SSH key generation inside Hermes Agent'):
                    self.assertIn(f'{label}: enabled/disabled [{default}]', transcript)
                objects = app.render(c)
                with contextlib.redirect_stdout(io.StringIO()):
                    transaction = starter_install.plan(app, c, objects, exists=False, gateway=False)
                if unique is None:
                    self.assertIsNone(transaction)
                    self.assertEqual(objects[0]['metadata']['annotations'][starter_install.ANNOTATION], 'complete:none')
                    continue
                helper = starter_install.helper(app, c, *transaction, 'fixture-claim')
                command = helper['spec']['containers'][0]['command']
                args = (*command[-4:-1], starter_copy.decode(command[-1]))
                home, stage, restored = (d / name for name in ('home', 'stage', 'restored'))
                for directory in (home, stage, restored):
                    directory.mkdir()
                starter_copy.deliver(home, *args)
                skill = Path('skills') / unique
                self.assertTrue((home / skill / 'SKILL.md').is_file())
                self.assertFalse((home / 'memories').exists())
                shutil.rmtree(home / skill)  # delete the whole skill, not only its manifest
                edits = {'SOUL.md': b'my identity\n', 'workspace/AGENTS.md': b'my rules\n',
                         'memories/USER.md': b'my preferences\n'}
                (home / 'memories').mkdir()
                for name, value in edits.items():
                    (home / name).write_bytes(value)
                receipt = Path('.hermes-starter-receipt/manifest.json')
                edits[str(receipt)] = (home / receipt).read_bytes()
                for directory in (home, restored):
                    if directory == restored:
                        evidence = payload.pack(home, stage, 16 * 1024 * 1024)
                        (home / 'SOUL.md').write_bytes(b'post-backup edit')
                        payload.restore(restored, stage, evidence)
                    # Even a repeated copy request for the original transaction
                    # must not repair deleted skills or rewrite local edits.
                    starter_copy.deliver(directory, *args)
                    volumes.prepare(directory, c['installation_id'], os.getuid(), os.getgid())
                    self.assertFalse((directory / skill).exists())
                    for name, value in edits.items():
                        self.assertEqual((directory / name).read_bytes(), value, name)

    def test_native_operator_override_and_saved_replay(self):
        d = self.root / 'override'
        # Accept the suggested SSH setting; explicitly turn Ansible off.
        fields = ['architect'] + [''] * 8 + ['disabled', '', '', '', '', 'yes']
        c, _ = self.configure(d, {}, answers='\n'.join(fields) + '\n')
        self.assertEqual((c['starter_role'], c['ansible_bootstrap'], c['ssh_keygen']),
                         (ARCH, 'disabled', 'enabled'))
        cfg = d / 'private' / 'instance.json'
        before = cfg.read_bytes()
        for extra, expected in [({}, True), ({'HERMES_SETUP_STARTER_ROLE': ADMIN}, False)]:
            result = subprocess.run([ROOT / 'configure.sh', '--config', cfg, '--non-interactive'],
                                    env={**self.env, **extra}, stdin=subprocess.DEVNULL,
                                    capture_output=True, text=True, timeout=15, check=False)
            self.assertEqual(result.returncode == 0, expected, result.stderr)
            self.assertEqual(cfg.read_bytes(), before)
            if not expected:
                self.assertIn('agent session', result.stderr)

    def test_native_unattended_role_never_grants_tools_or_changes_pod_policy(self):
        for role, source, overrides, ansible, ssh in [
                (ADMIN, {}, {}, 'disabled', 'disabled'),
                (ARCH, {'ssh_keygen': 'enabled', 'ansible_bootstrap': 'enabled'},
                 {'HERMES_SETUP_ANSIBLE_BOOTSTRAP': 'disabled'}, 'disabled', 'enabled'),
                ('none', {'ansible_bootstrap': 'enabled'}, {}, 'enabled', 'disabled')]:
            with self.subTest(role=role):
                c, output = self.configure(self.root / role, {'starter_role': role, **source},
                                           '--non-interactive', overrides=overrides)
                self.assertNotIn('Starter choice', output)
                self.assertEqual((c['starter_role'], c['ansible_bootstrap'], c['ssh_keygen']),
                                 (role, ansible, ssh))
                # Compare every rendered resource, including access and init
                # containers, while holding the identity and tool switches fixed.
                self.assertEqual(app.render(c), app.render(dict(c, starter_role='none')))
