"""Configure contract; stubbed discovery never uses active targets or saved state."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_cli import BASE, ROOT

sys.path.insert(0, str(ROOT / 'lib'))


class Configure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / 'private' / 'instance.json'
        self.source = self.root / 'answers.json'
        self.source.write_text(json.dumps(BASE))
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('HERMES_SETUP_')}
        tools = self.root / 'bin'
        tools.mkdir()
        for name in ('kubectl', 'ssh'):
            stub = tools / name
            stub.write_text('#!' + sys.executable + '\nimport sys\nsys.exit(1)\n')
            stub.chmod(0o700)
        self.env['PATH'] = str(tools) + os.pathsep + os.environ.get('PATH', '')

    def run_configure(self, *args, env=None, data=None):
        return subprocess.run([ROOT / 'configure.sh', '--config', self.config, *args],
                              check=False, env={**self.env, **(env or {})}, input=data or '',
                              text=True, capture_output=True)

    def saved(self):
        return json.loads(self.config.read_text())

    def test_fresh_single_pvc_and_unknown_fields_refused(self):
        self.source.write_text(json.dumps(dict(BASE, ansible_bootstrap='enabled')))
        p = self.run_configure('--non-interactive', '--from', self.source)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn('workspace_size', self.saved())
        p = self.run_configure(data='\n' * 14 + 'yes\n')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn('Workspace capacity', p.stdout)
        self.assertIn('Persistent data capacity', p.stdout)
        before = self.config.read_bytes()
        self.source.write_text(json.dumps({'workspace_size': '5Gi'}))
        p = self.run_configure('--non-interactive', '--from', self.source)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('Unexpected input fields', p.stderr)
        self.assertEqual(self.config.read_bytes(), before)
        legacy = dict(self.saved(), workspace_size='5Gi')
        self.config.write_text(json.dumps(legacy))
        before = self.config.read_bytes()
        for args in (('--non-interactive',), ()):
            p = self.run_configure(*args)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn('unexpected configuration fields', p.stderr)
            self.assertEqual(self.config.read_bytes(), before)

    def test_walkthrough_sections_and_concise_options(self):
        p = self.run_configure('--from', self.source, data='\n' * 14 + 'yes\n')
        self.assertEqual(p.returncode, 0, p.stderr)
        sections = ['Context', 'Kubernetes', 'Application', 'Options', 'Authentication / SSO', 'Summary']
        positions = []
        for title in sections:
            heading = '\n' + title + '\n' + '-' * len(title) + '\n'
            self.assertIn(heading, p.stdout)
            positions.append(p.stdout.index(heading))
        self.assertEqual(positions, sorted(positions))
        self.assertIn('\n\nOptional Ansible bootstrap: enabled/disabled [disabled]:', p.stdout)
        self.assertIn('\nOptional SSH key generation inside Hermes Agent: enabled/disabled [disabled]:', p.stdout)
        self.assertLess(p.stdout.index('Ingress class for Webapp routing'), p.stdout.index('Webapp URL (required'))
        self.assertLess(p.stdout.index('Trusted proxy IPs/CIDRs'), p.stdout.index('Optional Ansible'))

    def test_noninteractive_sources_and_partial_precedence(self):
        p = self.run_configure('--non-interactive', '--from', self.source,
                               env={'HERMES_SETUP_USERNAME': 'env-owner'})
        self.assertEqual(p.returncode, 0, p.stderr)
        original = self.saved()
        self.assertEqual(original['username'], 'env-owner')
        self.assertEqual(self.config.stat().st_mode & 0o7777, 0o600)
        self.assertEqual(self.config.parent.stat().st_mode & 0o7777, 0o700)
        self.source.write_text(json.dumps({'username': 'file-owner', 'storage_size': '20Gi'}))
        p = self.run_configure('--non-interactive', '--from', self.source,
                               env={'HERMES_SETUP_USERNAME': 'env-again', 'HERMES_SETUP_PUBLIC_URL': ''})
        self.assertEqual(p.returncode, 0, p.stderr)
        saved = self.saved()
        self.assertEqual(saved['username'], 'env-again')
        self.assertEqual(saved['storage_size'], '20Gi')
        self.assertEqual(saved['public_url'], BASE['public_url'])
        self.assertEqual(saved['installation_id'], original['installation_id'])
        self.assertNotIn('Save desired configuration?', p.stdout)
        self.assertIn('Saved configuration', p.stdout)

    def test_failed_discovery_never_invents_proxy_example(self):
        answers = {k: v for k, v in BASE.items() if k != 'trusted_proxies'}
        self.source.write_text(json.dumps(answers))
        p = self.run_configure('--from', self.source, data='\n' * 14 + 'yes\n')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('Discovery unavailable', p.stdout)
        self.assertIn('Docs: README.md#trusted-proxy-network', p.stdout)
        self.assertNotIn('10.42.0.0/24', p.stdout)
        self.assertNotIn('trusted_proxies', self.saved())

    def test_proxy_defaults_never_expand_unattended_or_saved_trust(self):
        answers = {k: v for k, v in BASE.items() if k != 'trusted_proxies'}
        self.source.write_text(json.dumps(answers))
        self.assertEqual(self.run_configure('--non-interactive', '--from', self.source).returncode, 0)
        self.assertNotIn('trusted_proxies', self.saved())
        before = self.config.read_bytes()
        p = self.run_configure(data='\n' * 14 + 'yes\n')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.config.read_bytes(), before)
        original = self.saved()
        for overrides, expected in [({}, '192.0.2.10/32'),
                ({'HERMES_SETUP_TRUSTED_PROXIES': '10.42.0.0/24'}, '10.42.0.0/24'),
                ({'HERMES_SETUP_TRUSTED_PROXIES': ''}, '192.0.2.10/32')]:
            self.source.write_text(json.dumps({'trusted_proxies': '192.0.2.10/32'}))
            p = self.run_configure('--from', self.source, env=overrides, data='\n' * 14 + 'yes\n')
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(self.saved(), dict(original, trusted_proxies=expected))
        p = self.run_configure(data='\n' * 14 + 'yes\n')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.saved()['trusted_proxies'], '192.0.2.10/32')
        p = self.run_configure(env={'HERMES_SETUP_TRUSTED_PROXIES': '10.42.0.0/24'},
                               data='\n' * 7 + '192.0.2.77/32\n' + '\n' * 6 + 'yes\n')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.saved(), dict(original, trusted_proxies='192.0.2.77/32'))

    def test_ssh_json_env_precedence_and_render_propagation(self):
        self.source.write_text(json.dumps({**BASE, 'ssh_keygen': 'disabled'}))
        p = self.run_configure('--non-interactive', '--from', self.source,
                               env={'HERMES_SETUP_SSH_KEYGEN': 'enabled'})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.saved()['ssh_keygen'], 'enabled')
        p = subprocess.run([ROOT / 'install.sh', '--config', self.config, '--render'],
                           capture_output=True, text=True, check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('ssh-bootstrap', p.stdout)
        before = self.config.read_bytes()
        p = self.run_configure('--non-interactive', env={'HERMES_SETUP_SSH_KEYGEN': 'yes'})
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.config.read_bytes(), before)
        p = self.run_configure('--non-interactive', '--from', self.source)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.saved()['ssh_keygen'], 'disabled')

    def test_missing_fresh_inputs_fail_actionably_without_file(self):
        p = self.run_configure('--non-interactive')
        self.assertNotEqual(p.returncode, 0)
        for field in ('context', 'namespace', 'public_url', 'mode'):
            self.assertIn(field, p.stderr)
        self.assertFalse(self.config.parent.exists())

    def test_interactive_never_echoes_credentials_in_invalid_url(self):
        self.source.write_text(json.dumps({**BASE, 'public_url': 'https://owner:***@example.test'}))
        p = self.run_configure('--from', self.source, data='\n' * 12 + 'yes\n')
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn('DO-NOT-PRINT', p.stdout + p.stderr)
        self.assertFalse(self.config.exists())

    def test_invalid_empty_env_and_input_identity_never_replace(self):
        self.assertEqual(self.run_configure('--non-interactive', '--from', self.source).returncode, 0)
        before = self.config.read_bytes()
        for env in ({'HERMES_SETUP_ANSIBLE_BOOTSTRAP': 'wrong'},
                    {'HERMES_SETUP_NAMESPACE': 'other-lab'},
                    {'HERMES_SETUP_CONTEXT': 'other'},
                    {'HERMES_SETUP_USERNAME': '   '},
                    {'HERMES_SETUP_TRUSTED_PROXIES': '0.0.0.0/0'}):
            with self.subTest(env=env):
                self.assertNotEqual(self.run_configure('--non-interactive', env=env).returncode, 0)
                self.assertEqual(self.config.read_bytes(), before)
        self.source.write_text(json.dumps({'installation_id': 'f' * 32}))
        self.assertNotEqual(self.run_configure('--non-interactive', '--from', self.source).returncode, 0)
        self.assertEqual(self.config.read_bytes(), before)
        self.source.write_text(json.dumps({'password': 'DO-NOT-PRINT'}))
        p = self.run_configure('--non-interactive', '--from', self.source)
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn('DO-NOT-PRINT', p.stdout + p.stderr)
        self.assertEqual(self.config.read_bytes(), before)

    def test_saved_legacy_settings_add_approval_default_once(self):
        from test_ms1 import CONFIG
        self.config.parent.mkdir(mode=0o700)
        self.config.parent.chmod(0o700)
        self.config.write_text(json.dumps(CONFIG))
        self.config.chmod(0o600)
        p = self.run_configure('--non-interactive')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.saved(), dict(CONFIG, skills_write_approval=True))
        before = self.config.read_bytes()
        self.assertEqual(self.run_configure('--non-interactive').returncode, 0)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertNotIn('workspace_size', self.saved())

    def test_partial_source_is_interactive_and_answers_override_env(self):
        self.assertEqual(self.run_configure('--non-interactive', '--from', self.source).returncode, 0)
        self.source.write_text(json.dumps({'username': 'file-owner'}))
        p = self.run_configure('--from', self.source,
                               env={'HERMES_SETUP_USERNAME': 'env-owner'},
                               data='\n' * 12 + 'answer-owner\n\nyes\n')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('env-owner', p.stdout)
        self.assertIn('Save desired configuration?', p.stdout)
        self.assertEqual(self.saved()['username'], 'answer-owner')

    def test_cancellation_and_eof_never_create_config(self):
        for data in ('\n' * 12 + 'no\n', '\n'):
            p = self.run_configure('--from', self.source, data=data)
            self.assertNotEqual(p.returncode, 0)
            self.assertFalse(self.config.parent.exists())

    def test_env_only_oidc_and_ssh_transport_and_unknown_env_ignored(self):
        settings = {k: v for k, v in BASE.items() if k != 'username'}
        settings.update(mode='oidc', issuer='https://id.example.test', client_id='hermes',
                        ssh_target='bob@host.example', ssh_identity='/home/bob/key')
        env = {'HERMES_SETUP_' + k.upper(): v for k, v in settings.items()}
        env.update(HERMES_SETUP_UNKNOWN='DO-NOT-PRINT', HERMES_SETUP_PASSWORD='DO-NOT-PRINT',
                   HERMES_SETUP_INSTALLATION_ID='f' * 32)
        p = self.run_configure('--non-interactive', env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn('DO-NOT-PRINT', p.stdout + p.stderr + self.config.read_text())
        self.assertNotEqual(self.saved()['installation_id'], 'f' * 32)
        self.assertEqual(self.saved()['ssh_target'], settings['ssh_target'])
        self.assertEqual(self.saved()['mode'], 'oidc')

    def test_install_and_doctor_consume_saved_only(self):
        import sys
        from unittest.mock import patch

        import installer as app
        self.assertEqual(self.run_configure('--non-interactive', '--from', self.source).returncode, 0)
        original = self.saved()
        for action in ('install', 'doctor'):
            args = ['installer.py', action, '--config', str(self.config)]
            if action == 'install':
                args += ['--confirm', 'lab/hermes-lab']
            with (patch.object(sys, 'argv', args),
                  patch.dict(os.environ, {'HERMES_SETUP_NAMESPACE': 'evil',
                                          'HERMES_SETUP_MODE': 'wrong'}),
                  patch.object(app, 'install') as install,
                  patch.object(app, 'require_single_layout'),
                  patch.object(app, 'kube', side_effect=AssertionError('unexpected cluster access')),
                  patch('doctor.run', return_value=0) as diagnose):
                if action == 'doctor':
                    with self.assertRaises(SystemExit) as result:
                        app.main()
                    self.assertEqual(result.exception.code, 0)
                else:
                    app.main()
                consumed = install.call_args.args[0] if action == 'install' else diagnose.call_args.args[1]
                self.assertEqual(consumed, original)

    def test_configure_never_calls_kubernetes(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        import installer as app
        with patch.object(app, 'kube', side_effect=AssertionError('cluster access')):
            app.configure(SimpleNamespace(config=str(self.config), source=str(self.source), non_interactive=True))
        self.assertTrue(self.config.is_file())

    def test_invalid_input_and_symlinks_leave_saved_bytes_unchanged(self):
        self.assertEqual(self.run_configure('--non-interactive', '--from', self.source).returncode, 0)
        before = self.config.read_bytes()
        for content in ('{"username":""}', '{"username":"a","username":"b"}',
                        '{"unknown":"DO-NOT-PRINT"}', '{"storage_size":10}'):
            self.source.write_text(content)
            p = self.run_configure('--non-interactive', '--from', self.source)
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn('DO-NOT-PRINT', p.stdout + p.stderr)
            self.assertEqual(self.config.read_bytes(), before)
        original = self.config
        self.config = self.root / 'link'
        self.config.symlink_to(original)
        self.assertNotEqual(self.run_configure('--non-interactive').returncode, 0)
        self.assertEqual(original.read_bytes(), before)

    def test_cli_help_and_wrong_command_flags_are_offline(self):
        for name in ('configure.sh', 'install.sh', 'doctor.sh'):
            p = subprocess.run([ROOT / name, '--help'], capture_output=True, text=True, check=False)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn('usage: ' + name, p.stdout)
            if name != 'configure.sh':
                p = subprocess.run([ROOT / name, '--non-interactive'],
                                   capture_output=True, text=True, check=False)
                self.assertEqual(p.returncode, 2)
        self.assertFalse(self.config.exists())

    def test_removed_flags_rejected(self):
        for flag, value in (('--ansible-bootstrap', 'enabled'), ('--ssh-target', 'bob@host'),
                            ('--ssh-identity', '/key')):
            p = self.run_configure(flag, value)
            self.assertEqual(p.returncode, 2)
            self.assertFalse(self.config.exists())

    def test_legacy_identity_is_not_an_operator_choice(self):
        self.source.write_text(json.dumps({**BASE, 'installation_id': 'f' * 32}))
        p = self.run_configure('--non-interactive', '--from', self.source)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotEqual(self.saved()['installation_id'], 'f' * 32)

    def test_interactive_first_rerun_edit_and_cancel_on_real_pty(self):
        import pty
        import select
        import time

        def walk(answers, env=None):
            master, slave = pty.openpty()
            process = subprocess.Popen([ROOT / 'configure.sh', '--config', self.config],
                                       stdin=slave, stdout=slave, stderr=slave,
                                       env={**self.env, **(env or {})})
            os.close(slave)
            output = b''
            consumed = 0
            try:
                for answer in answers:
                    deadline = time.monotonic() + 10
                    while b': ' not in output[consumed:]:
                        self.assertLess(time.monotonic(), deadline, output.decode())
                        if select.select([master], [], [], 0.1)[0]:
                            output += os.read(master, 65536)
                    consumed = len(output)
                    os.write(master, (answer + '\n').encode())
                process.wait(timeout=10)
                while select.select([master], [], [], 0.1)[0]:
                    try:
                        output += os.read(master, 65536)
                    except OSError:
                        break
                return process.returncode, output.decode()
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                os.close(master)

        answers = ['2', 'local', 'lab', 'hermes-lab', 'local-path', 'traefik', BASE['public_url'],
                   '', '192.0.2.10/32', '', 'enabled', 'no', 'username-password', 'owner', 'yes']
        rc, output = walk(answers)
        self.assertEqual(rc, 0, output)
        self.assertIn('Save desired configuration?', output)
        self.assertEqual(self.saved()['ssh_keygen'], 'enabled')
        self.assertIs(self.saved()['skills_write_approval'], False)
        self.assertEqual(self.saved()['trusted_proxies'], '192.0.2.10/32')
        original = self.saved()
        before = self.config.read_bytes()
        rc, output = walk([''] * 14 + ['no'])
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertIn('owner', output)
        rc, output = walk([''] * 12 + ['interactive-owner', '', 'yes'],
                          {'HERMES_SETUP_USERNAME': 'env-owner'})
        self.assertEqual(rc, 0, output)
        self.assertIn('env-owner', output)
        self.assertEqual(self.saved()['username'], 'interactive-owner')
        self.assertEqual(self.saved()['installation_id'], original['installation_id'])
        rc, output = walk([''] * 11 + ['oidc', 'https://id.example.test', 'hermes', '', 'yes', 'yes'])
        self.assertEqual(rc, 0, output)
        self.assertTrue(self.saved()['session_token_auth'])
        self.assertIn('never on the public Internet', output)
        self.assertNotIn('username (required)', output)
        self.assertEqual(self.saved()['mode'], 'oidc')
        self.assertNotIn('username', self.saved())
        self.assertEqual(self.saved()['installation_id'], original['installation_id'])
