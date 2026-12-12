"""Exercise metadata probes on disposable files, not operator homes."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import doctor
import doctor_runtime as runtime
import installer as app
from test_ms1 import CONFIG


class Metadata(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        (self.home / 'home').mkdir()

    def test_custom_ssh_identity_is_preserved_without_reading(self):
        root = self.home / '.ssh'
        root.mkdir(mode=0o700)
        root.chmod(0o700)
        (root / 'custom_key').touch(mode=0o600)
        (self.home / 'home/.ssh').symlink_to('../.ssh')
        with patch.object(Path, 'read_text', side_effect=AssertionError('contents read')):
            self.assertEqual(runtime.ssh_metadata(self.home, os.getuid()), 'WARN')
        self.assertEqual(sorted(p.name for p in root.iterdir()), ['custom_key'])

    def test_default_pair_partial_permissions_and_alias(self):
        root = self.home / '.ssh'
        root.mkdir(mode=0o700)
        root.chmod(0o700)
        (root / 'id_ed25519').touch(mode=0o600)
        (self.home / 'home/.ssh').symlink_to('../.ssh')
        with self.assertRaises(ValueError): runtime.ssh_metadata(self.home, os.getuid())
        (root / 'id_ed25519.pub').touch(mode=0o644)
        (root / 'id_ed25519.pub').chmod(0o644)
        self.assertEqual(runtime.ssh_metadata(self.home, os.getuid()), 'OK')
        (root / 'id_ed25519').chmod(0o644)
        with self.assertRaises(ValueError): runtime.ssh_metadata(self.home, os.getuid())

    def test_custom_profiles_not_sourced_or_compared_and_custom_link_warns(self):
        for name in ('.profile', '.bash_profile', '.bashrc'):
            (self.home / 'home' / name).write_text('exit 99 # custom content\n')
        (self.home / '.profile').symlink_to('/nonexistent-custom-destination')
        with patch.object(Path, 'read_text', side_effect=AssertionError('profile read')):
            self.assertEqual(runtime.profile_metadata(self.home, os.getuid()), 'WARN')

    def test_workspace_guidance_custom_bytes_accepted(self):
        work = self.home / 'workspace/ansible'
        work.mkdir(parents=True)
        for name in ('ansible.cfg', 'README.md', 'AGENTS.md'):
            (work / name).write_text('custom')
        skill = self.home / 'skills/tbo-ansible'
        skill.mkdir(parents=True)
        (skill / 'SKILL.md').write_text('custom')
        with patch.object(Path, 'read_text', side_effect=AssertionError('content read')):
            self.assertEqual(runtime.workspace_metadata(self.home, os.getuid()), 'OK')

    def test_package_and_ansible_probes_bounded_clean_environment(self):
        c = dict(CONFIG, pins={'ansible': '15.1.0'}, python_version='3.13.18', uv_version='0.13.14')
        import subprocess
        calls = []
        def execute(args, **kw):
            calls.append((args, kw))
            if '--version' in args:
                text = 'uv 0.13.14' if args[0].endswith('/uv') else 'ansible [core 2.22.1]'
            else: text = json.dumps(['3.13.18', {'ansible': '15.1.0'}])
            return subprocess.CompletedProcess(args, 0, text, '')
        with patch.object(runtime.subprocess, 'run', side_effect=execute):
            self.assertEqual(runtime.probe('packages', c), 'OK')
            self.assertEqual(runtime.probe('ansible', c), 'OK')
        self.assertTrue(calls)
        for args, kw in calls:
            self.assertLessEqual(kw['timeout'], 8)
            self.assertEqual(kw['input'], '')
            self.assertNotIn('BASH_ENV', kw['env'])
            self.assertNotIn('shell', kw)
            if '--version' in args and not args[0].endswith('/uv'):
                self.assertEqual(len(args), 2)
                self.assertTrue(args[0].startswith('/opt/data/addon-venv/bin/ansible'))
                self.assertTrue(kw['env']['ANSIBLE_CONFIG'].endswith('/ansible.cfg'))
                self.assertEqual(kw['env']['HOME'], kw['cwd'])
                self.assertFalse(Path(kw['cwd']).exists(), 'temporary probe directory not cleaned')
            elif not args[0].endswith('/uv'):
                self.assertEqual(args[0], '/opt/data/addon-venv/bin/python')
                self.assertIn('-S', args)

    def test_exec_transport_no_shell_no_stdin_and_validates_result(self):
        with patch.object(app, 'kube', return_value='{"status":"OK"}') as kube:
            self.assertEqual(doctor.runtime_probe(app, CONFIG, 'health'), {'status': 'OK'})
        args = kube.call_args.args
        self.assertEqual(args[1:7], ('exec', 'deployment/gateway', '-c', 'gateway', '--', '/opt/hermes/.venv/bin/python'))
        self.assertIn('-I', args)
        self.assertIn('-B', args)
        self.assertIn('-S', args)  # Do not execute site startup hooks in the probe interpreter.
        self.assertNotIn('/bin/sh', args)
        with (patch.object(app, 'kube', return_value='{"status":"FAIL","message":"SECRET"}'),
              self.assertRaises(ValueError)):
            doctor.runtime_probe(app, CONFIG, 'health')
