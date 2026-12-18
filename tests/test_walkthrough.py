"""Interactive discovery uses only synthetic executables, never real targets."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_cli import ROOT

sys.path.insert(0, str(ROOT / 'lib'))


class Walkthrough(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / 'private' / 'instance.json'
        self.log = self.root / 'calls.jsonl'
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('HERMES_SETUP_')}
        self.env.update(PATH=str(self.bin), HOME=str(self.root), TEST_LOG=str(self.log))
        # Launch entrypoint with Python directly so PATH can exclude all real tools.
        self.command = [sys.executable, '-I', str(ROOT / 'lib/installer.py'), 'configure',
                        '--config', str(self.config)]

    def run_walk(self, data='', extra=()):
        return subprocess.run(self.command + list(extra), check=False, env=self.env, input=data,
                              capture_output=True, text=True, timeout=15)

    def fake_tools(self, contexts='lab\n', storage='local-path\ttrue\t<none>\n',
                   ingress='traefik\ttrue\n', nodes='10.42.0.0/24\n'):
        outputs = {'contexts': contexts, 'storageclass': storage, 'ingressclass': ingress, 'nodes': nodes}
        script = ('#!' + sys.executable + '\nimport json, os, sys\n'
                  'assert sys.stdin.read() == "", "discovery must receive EOF, not walkthrough answers"\n'
                  'with open(os.environ["TEST_LOG"], "a") as f: f.write(json.dumps(sys.argv) + "\\n")\n'
                  'args = " ".join(sys.argv[1:])\n'
                  'outputs = ' + repr(outputs) + '\n'
                  'key = next((k for k in outputs if k in args), "")\n'
                  'sys.stdout.write(outputs.get(key, ""))\n')
        for name in ('kubectl', 'ssh'):
            path = self.bin / name
            path.write_text(script)
            path.chmod(0o700)

    def test_discovered_values_are_confirmed_and_reads_are_projected_and_explicit(self):
        self.fake_tools()
        p = self.run_walk('\n\n\nhermes-lab\n\n\nhttps://hermes.example.com\n' + '\n' * 5 +
                          'username-password\nowner\nyes\n')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        saved = json.loads(self.config.read_text())
        for key, value in {'context': 'lab', 'storage_class': 'local-path',
                           'ingress_class': 'traefik', 'trusted_proxies': '10.42.0.0/24'}.items():
            self.assertEqual(saved[key], value)
        self.assertIn('cluster/user connection', p.stdout)
        self.assertIn('Webapp URL (required, e.g. https://hermes.example.com)', p.stdout)
        for hint in ('kubectl config get-contexts', 'kubectl get storageclass',
                     'kubectl get ingressclass', 'README.md#trusted-proxy-network'):
            self.assertIn(hint, p.stdout)
        self.assertNotIn('["', p.stdout)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(len(calls), 5)
        self.assertIn('get-contexts', calls[0])
        self.assertEqual(calls[-1][1:5], ['--context', 'lab', '--namespace', 'hermes-lab'])
        self.assertIn('--ignore-not-found', calls[-1])
        for call in calls[1:-1]:
            self.assertEqual(call[1:4], ['--context', 'lab', '--request-timeout=5s'])
            self.assertIn('get', call)
            self.assertFalse(any(arg in ('-o=json', '-o=yaml', 'secrets', 'configmaps') for arg in call))

    def test_oidc_readable_registration_acknowledge_and_defer(self):
        from test_cli import BASE
        source = self.root / 'answers.json'
        source.write_text(json.dumps({k: v for k, v in dict(BASE, mode='oidc',
                          issuer='https://sso.example.com/realm/team', client_id='hermes-test').items()
                                     if k != 'username'}))
        for answer in ('', 'yes'):
            with self.subTest(answer=answer):
                prompts = 14 if self.config.exists() else 15  # only fresh instances choose a starter
                token = '\n' if self.config.exists() else ''
                p = self.run_walk('\n' * prompts + answer + '\n' + token + 'yes\n', ('--from', str(source)))
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertIn('SSO provider URL (required, e.g. https://sso.example.com)', p.stdout)
                self.assertIn('SSO application ID (required, e.g. hermes-test)', p.stdout)
                for line in ('Issuer: https://sso.example.com/realm/team', 'Client ID: hermes-test',
                             'Redirect URI: ' + BASE['public_url'] + '/auth/callback',
                             'Client type: Public (no client secret)', 'PKCE: S256',
                             'does not register or modify', 'Enter defers'):
                    self.assertIn(line, p.stdout)
                saved = json.loads(self.config.read_text())
                self.assertEqual('oidc_registration' in saved, answer == 'yes')
                self.assertNotIn('SSH private key file', p.stdout)
                if answer == 'yes':
                    self.assertEqual(saved['oidc_registration'], saved['issuer'] + '|' +
                                     saved['client_id'] + '|' + saved['public_url'] + '/auth/callback')

    def test_ambiguous_context_requires_selection_before_cluster_reads(self):
        self.fake_tools(contexts='one\ntwo\n')
        p = self.run_walk('\n\n\n')
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('Kubernetes context (required):', p.stdout)
        calls = self.log.read_text().splitlines()
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.config.exists())

    def test_multiple_classes_and_networks_never_get_arbitrary_defaults(self):
        self.fake_tools(storage='fast\tfalse\t<none>\nslow\tfalse\t<none>\n',
                        ingress='one\ttrue\ntwo\ttrue\n', nodes='10.1.0.0/24\n10.2.0.0/24\n')
        p = self.run_walk('\n\n\nhermes-lab\nfast\none\nhttps://hermes.example.com\n' + '\n' * 5 +
                          'username-password\nowner\nyes\n')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for prompt in ('Storage class for persistent data:', 'Ingress class for Webapp routing:'):
            self.assertIn(prompt, p.stdout)
        self.assertNotIn('trusted_proxies', json.loads(self.config.read_text()))

    def test_unique_default_and_explicit_precedence(self):
        from test_cli import BASE
        self.fake_tools(contexts='other\n', storage='fast\ttrue\t<none>\nslow\tfalse\t<none>\n',
                        ingress='one\tfalse\ntwo\ttrue\n')
        source = self.root / 'answers.json'
        source.write_text(json.dumps({k: v for k, v in BASE.items() if k not in ('storage_class', 'ingress_class')}))
        self.env['HERMES_SETUP_INGRESS_CLASS'] = 'explicit'
        p = self.run_walk('\n' * 14 + 'yes\n', ('--from', str(source)))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        saved = json.loads(self.config.read_text())
        self.assertEqual(saved['context'], 'lab')
        self.assertEqual(saved['storage_class'], 'fast')
        self.assertEqual(saved['ingress_class'], 'explicit')
        self.assertIn('two (cluster default)', p.stdout)
        self.assertEqual(len(self.log.read_text().splitlines()), 4)  # namespace check, no nodes read

    def test_noninteractive_is_offline_even_with_tools_and_remote_inputs(self):
        from test_cli import BASE
        self.fake_tools()
        source = self.root / 'answers.json'
        source.write_text(json.dumps(dict(BASE, ssh_target='admin@host.example.com', ssh_identity='/not/inspected')))
        p = self.run_walk(extra=('--non-interactive', '--from', str(source)))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(self.log.exists())

    def test_legacy_absence_stays_byte_identical_despite_available_suggestions(self):
        from test_ms1 import CONFIG
        self.fake_tools()
        self.config.parent.mkdir(mode=0o700)
        self.config.parent.chmod(0o700)
        legacy = {k: v for k, v in dict(CONFIG, skills_write_approval=True).items()
                  if k not in ('trusted_proxies', 'ansible_bootstrap', 'ssh_keygen')}
        self.config.write_text(json.dumps(legacy))
        self.config.chmod(0o600)
        before = self.config.read_bytes()
        p = self.run_walk('\n' * 14 + 'yes\n')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(len(self.log.read_text().splitlines()), 4)

    def test_remote_key_selection_metadata_only_and_explicit_path_preferred(self):
        import contextlib
        import io
        from unittest.mock import patch

        import walkthrough
        keys = self.root / '.ssh'
        keys.mkdir()
        standard = keys / 'id_ed25519'
        configured = self.root / 'operator key'
        for key in (standard, configured):
            key.touch(mode=0o600)
        for existing, expected in ((str(configured), str(configured)), ('/missing', str(standard))):
            c = {'ssh_target': 'admin@host.example.com', 'ssh_identity': existing}
            output = io.StringIO()
            with (patch.object(Path, 'home', return_value=self.root),
                  patch.object(Path, 'open', side_effect=AssertionError('key contents read')),
                  patch('builtins.input', side_effect=['', '']) as prompt,
                  contextlib.redirect_stdout(output)):
                walkthrough.transport(c)
            self.assertEqual(c['ssh_identity'], expected)
            self.assertIn('admin@host.example.com', prompt.call_args.args[0])
            self.assertIn('[' + expected + ']', prompt.call_args.args[0])
            self.assertIn('Hint: ls -la ~/.ssh/', output.getvalue())

    def test_remote_without_key_requires_absolute_existing_path(self):
        p = self.run_walk('\nadmin@host.example.com\nrelative\n\n')
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('SSH private key file for admin@host.example.com (absolute path):', p.stdout)
        self.assertIn('Use an existing readable absolute', p.stdout)
        self.assertNotIn('/home/admin', p.stdout)
        self.assertFalse(self.log.exists())

    def test_bounded_discovery_handles_failure_timeout_overflow_and_hostile_output(self):
        import contextlib
        import io
        from unittest.mock import patch

        import walkthrough
        cases = ('import sys; print("DO-NOT-ECHO", file=sys.stderr); sys.exit(1)',
                 'import time; time.sleep(2)',
                 'print("x" * 70000)',
                 'print("\\x1b[31mDO-NOT-ECHO")')
        for code in cases:
            stub = self.bin / 'kubectl'
            stub.write_text('#!' + sys.executable + '\n' + code + '\n')
            stub.chmod(0o700)
            output = io.StringIO()
            with (patch.dict(os.environ, self.env, clear=True),
                  patch.object(walkthrough, 'DISCOVERY_SECONDS', 0.1),
                  contextlib.redirect_stdout(output)):
                self.assertEqual(walkthrough.discover({}, 'context'), [])
            self.assertIn('Discovery unavailable', output.getvalue())
            self.assertNotIn('DO-NOT-ECHO', output.getvalue())

    def test_timeout_cleans_up_descendants_after_leader_exit(self):
        import contextlib
        import io
        import time
        from unittest.mock import patch

        import walkthrough
        marker = self.root / 'orphan-wrote'
        stub = self.bin / 'kubectl'
        stub.write_text('#!' + sys.executable + '\nimport os, time\n'
                        'if os.fork(): os._exit(0)\n'
                        'time.sleep(0.5)\n'
                        'open(' + repr(str(marker)) + ', "w").close()\n')
        stub.chmod(0o700)
        with (patch.dict(os.environ, self.env, clear=True),
              patch.object(walkthrough, 'DISCOVERY_SECONDS', 0.1),
              contextlib.redirect_stdout(io.StringIO())):
            self.assertEqual(walkthrough.discover({}, 'context'), [])
        time.sleep(0.6)
        self.assertFalse(marker.exists(), 'timed-out discovery left a running descendant')

    def test_real_pty_remote_discovery_confirmation_and_cancel(self):
        import pty
        import select
        import time
        self.fake_tools()
        keys = self.root / '.ssh'
        keys.mkdir()
        key = keys / 'id_ed25519'
        key.touch(mode=0o600)
        master, slave = pty.openpty()
        process = subprocess.Popen(self.command, env=self.env, stdin=slave, stdout=slave, stderr=slave)
        os.close(slave)
        output = b''
        position = 0
        steps = [('Starter choice [stock]: ', '2'),
                 ('Where should kubectl run (local/user@host) ? [local]: ', 'bad target'),
                 ('Where should kubectl run (local/user@host) ? [local]: ', 'admin@host.example.com'),
                 ('SSH private key file for admin@host.example.com (absolute path) [' + str(key) + ']: ', ''),
                 ('Kubernetes context (required) [lab]: ', ''),
                 ('Dedicated namespace (required): ', 'hermes-lab'),
                 ('Storage class for persistent data [local-path]: ', ''),
                 ('Ingress class for Webapp routing [traefik]: ', ''),
                 ('Webapp URL (required, e.g. https://hermes.example.com): ', 'https://hermes.example.com'),
                 ('Persistent data capacity including workspace (Mi/Gi) [10Gi]: ', ''),
                 ('Trusted proxy IPs/CIDRs, comma separated (absent means loopback only) [10.42.0.0/24]: ', ''),
                 ('Optional Ansible bootstrap: enabled/disabled [enabled]: ', ''),
                 ('Optional SSH key generation inside Hermes Agent: enabled/disabled [enabled]: ', ''),
                 ('Require approval for skill_manage writes: yes/no (default true) [yes]: ', ''),
                 ('Authentication: username-password or oidc (required): ', 'oidc'),
                 ('SSO provider URL (required, e.g. https://sso.example.com): ', 'https://sso.example.com/realm/team'),
                 ('SSO application ID (required, e.g. hermes-test): ', 'hermes-test'),
                 ('Type yes to acknowledge this registration (Enter defers): ', ''),
                 ('Save desired configuration? Type yes: ', 'no')]
        try:
            for prompt, answer in steps:
                deadline = time.monotonic() + 5
                while prompt.encode() not in output[position:]:
                    self.assertLess(time.monotonic(), deadline, output.decode())
                    if select.select([master], [], [], 0.05)[0]:
                        output += os.read(master, 65536)
                position = len(output)
                os.write(master, (answer + '\n').encode())
            process.wait(timeout=5)
            self.assertNotEqual(process.returncode, 0)
            self.assertFalse(self.config.exists())
            calls = [json.loads(line) for line in self.log.read_text().splitlines()]
            self.assertIn('Suggested tools for Systems Architect', output.decode())
            self.assertEqual(len(calls), 4)
            for call in calls:
                self.assertEqual(Path(call[0]).name, 'ssh')
                self.assertIn('BatchMode=yes', call)
                self.assertIn('StrictHostKeyChecking=yes', call)
                self.assertIn(str(key), call)
                self.assertEqual(call[-2], 'admin@host.example.com')
            for call in calls[1:]:
                self.assertIn('kubectl --context lab --request-timeout=5s get ', call[-1])
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            os.close(master)

    def test_help_describes_interactive_discovery_and_offline_automation(self):
        p = self.run_walk(extra=('--help',))
        self.assertEqual(p.returncode, 0)
        self.assertIn('read-only discovery', p.stdout)
        self.assertIn('Noninteractive configuration is offline', p.stdout)
        self.assertNotIn('10.42.0.0/24', p.stdout)
        self.assertFalse(self.log.exists())

    def test_transport_first_and_invalid_target_retries_before_key_or_discovery(self):
        p = self.run_walk('\nnot-a-target\nlocal\n')
        self.assertIn('Where should kubectl run (local/user@host) ? [local]:', p.stdout)
        self.assertIn('Invalid SSH target', p.stdout)
        self.assertLess(p.stdout.index('Where should kubectl'), p.stdout.index('Kubernetes context'))
        self.assertNotIn('SSH private key file', p.stdout)
        self.assertFalse(self.config.exists())
        self.assertFalse(self.log.exists())


if __name__ == '__main__':
    unittest.main()
