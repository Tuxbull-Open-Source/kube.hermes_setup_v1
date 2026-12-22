"""Create-only SSH keys: real OpenSSH in disposable local fixtures only."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))


class SSH(unittest.TestCase):
    def test_namespace_validation_before_filesystem_changes(self):
        import ssh_bootstrap as ssh
        for namespace in ('', 'Test', '-test', 'test-', 'test.x', 'a' * 64,
                          'test comment', 'test\n', 'test;id', None):
            with self.subTest(namespace=namespace), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                with self.assertRaisesRegex(ValueError, 'namespace'):
                    ssh.bootstrap(home, namespace=namespace)
                self.assertEqual(list(home.iterdir()), [])
        for namespace in ('a', '0', 'a' * 63):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(ssh.bootstrap(Path(tmp), namespace=namespace, check=True), 'would-create')

    def test_namespace_cli_and_installer_propagation(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        import installer as app
        import ssh_bootstrap as ssh
        from test_ms1 import CONFIG
        for namespace in ('test', 'team-2'):
            c = dict(CONFIG, namespace=namespace, ssh_keygen='enabled')
            pod = next(o for o in app.render(c) if o['kind'] == 'Deployment')['spec']['template']['spec']
            self.assertTrue(pod['initContainers'][0]['command'][2].endswith('--namespace ' + namespace))
            with patch.object(app, 'kube', return_value='checked') as kube:
                app.feature_preflight(c)
            self.assertEqual(kube.call_args.args[-2:], ('--namespace', namespace))
            with (patch.object(sys, 'argv', ['ssh_bootstrap.py', '--check', '--namespace', namespace]),
                  patch.object(ssh.pwd, 'getpwnam', return_value=SimpleNamespace(pw_uid=10000, pw_dir='/opt/data')),
                  patch.object(ssh.os, 'getuid', return_value=10000),
                  patch.object(ssh, 'bootstrap', return_value='would-create') as bootstrap):
                ssh.main()
            bootstrap.assert_called_once_with(namespace=namespace, check=True)
        with (patch.object(sys, 'argv', ['ssh_bootstrap.py']),
              patch.object(ssh.pwd, 'getpwnam', side_effect=AssertionError('No account access')),
              self.assertRaises(SystemExit) as exc):
            ssh.main()
        self.assertEqual(exc.exception.code, 2)

    def test_namespace_comment_is_create_only(self):
        from unittest.mock import patch

        import ssh_bootstrap as ssh
        for namespace in ('test', 'team-2'):
            with self.subTest(namespace=namespace), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                self.assertEqual(ssh.bootstrap(home, namespace=namespace), 'created')
                pub = home / '.ssh/id_ed25519.pub'
                public = pub.read_text()
                self.assertEqual(public.split()[2], 'hermes-' + namespace)
                paths = (home / '.ssh/id_ed25519', pub)
                before = [p.stat() for p in paths]
                with (patch('builtins.open', side_effect=AssertionError('No key reads')),
                      patch('io.open', side_effect=AssertionError('No key reads')),
                      patch('os.open', side_effect=AssertionError('No key reads')),
                      patch.object(ssh.subprocess, 'run', side_effect=AssertionError('No keygen'))):
                    self.assertEqual(ssh.bootstrap(home, namespace='changed'), 'preserved')
                self.assertEqual(before, [p.stat() for p in paths])
                self.assertEqual(public, pub.read_text())

    def test_agent_home_alias_preserves_canonical_identity(self):
        import ssh_bootstrap as ssh
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertEqual(ssh.bootstrap(home, namespace='test'), 'created')
            alias = home / 'home/.ssh'
            self.assertTrue(alias.is_symlink())
            self.assertEqual(alias.readlink(), Path('../.ssh'))
            before = (home / '.ssh/id_ed25519').stat()
            self.assertEqual(ssh.bootstrap(home, namespace='test'), 'preserved')
            self.assertEqual(before, (alias / 'id_ed25519').stat())

    def test_existing_pair_never_opens_private_contents(self):
        from unittest.mock import patch

        import ssh_bootstrap as ssh
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = home / '.ssh'
            root.mkdir(mode=0o700)
            root.chmod(0o700)
            (root / 'id_ed25519').touch(mode=0o600)
            (root / 'id_ed25519.pub').touch(mode=0o644)
            with (patch('builtins.open', side_effect=AssertionError('No credential reads')),
                  patch('io.open', side_effect=AssertionError('No credential reads')),
                  patch('os.open', side_effect=AssertionError('No credential reads'))):
                self.assertEqual(ssh.bootstrap(home, namespace='test'), 'preserved')
            self.assertTrue((home / 'home/.ssh').is_symlink())

    def test_alias_conflicts_stop_before_generation(self):
        from unittest.mock import patch

        import ssh_bootstrap as ssh
        for collision in ('directory', 'external-link', 'parent-link', 'partial'):
            with self.subTest(collision=collision), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                agent = home / 'home'
                agent.mkdir(mode=0o700)
                if collision == 'directory':
                    (agent / '.ssh').mkdir()
                    (agent / '.ssh/custom').touch()
                elif collision == 'external-link':
                    (agent / '.ssh').symlink_to('/outside')
                elif collision == 'parent-link':
                    agent.rmdir()
                    agent.symlink_to('/outside')
                else:
                    (home / '.ssh').mkdir(mode=0o700)
                    (home / '.ssh/id_ed25519.pub').touch()
                with (patch.object(ssh.subprocess, 'run', side_effect=AssertionError('no generation')),
                      self.assertRaises(ValueError)):
                    ssh.bootstrap(home, namespace='test')
                self.assertFalse((home / '.ssh/id_ed25519').exists())

    def test_runtime_path_composition(self):
        import installer as app
        from test_ms1 import CONFIG
        for enabled in (False, True):
            c = dict(CONFIG, ansible_bootstrap='enabled' if enabled else 'disabled')
            pod = next(o for o in app.render(c) if o['kind'] == 'Deployment')['spec']['template']['spec']
            cmd = pod['containers'][0]['command'][2]
            self.assertIn('$PATH:/opt/data/home/bin:/opt/data/home/.local/bin', cmd)
            self.assertEqual('/opt/data/ansible/bin' in cmd, enabled)
            self.assertEqual('/opt/data/uv/bin' in cmd, enabled)
            self.assertNotIn('addon-venv/bin', cmd)
            self.assertNotIn('HOME=', cmd)
            self.assertNotIn('BASH_ENV', cmd)

    def previous_comment_policy(self):
        import hashlib
        import json

        import installer as app
        # Reconstruct the reviewed predecessor without keeping a second executable.
        source = (Path(app.__file__).with_name('ssh_bootstrap.py')).read_text()
        source = source.replace('import re\n', '').replace('*, namespace, check=False', '*, check=False')
        start = source.index('    require(isinstance(namespace, str)')
        end = source.index('    state = inspect(home)', start)
        source = source[:start] + source[end:]
        source = source.replace("'hermes-' + namespace", "'hermes-instance'")
        source = source.replace("    parser.add_argument('--namespace', required=True, help='configured Kubernetes namespace for new key comments')\n", '')
        source = source.replace('bootstrap(namespace=args.namespace, check=args.check)', 'bootstrap(check=args.check)')
        data = {'ssh_bootstrap.py': source}
        digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        self.assertEqual(digest, '6e46f3bdf5e83b93843f234a1bb093fe70da055f0d84b530e954dbea67f9a71c')
        return data, digest

    def test_previous_comment_policy_requires_exact_digest_and_command(self):
        import copy
        import json
        import shlex
        from unittest.mock import patch

        import installer as app
        from test_ms1 import CONFIG
        data, digest = self.previous_comment_policy()
        source = data['ssh_bootstrap.py']
        for ansible in ('enabled', 'disabled'):
            c = dict(CONFIG, ssh_keygen='enabled', ansible_bootstrap=ansible)
            desired = app.render(c)
            actual = copy.deepcopy(next(o for o in desired if o['kind'] == 'Deployment')['spec']['template']['spec'])
            for volume in actual['volumes']:
                if volume['name'] == 'ssh-bootstrap':
                    volume['configMap']['name'] = 'gateway-ssh-' + digest[:16]
            suffix = ' ' + shlex.join(['--namespace', c['namespace']])
            actual['initContainers'][0]['command'][2] = actual['initContainers'][0]['command'][2].removesuffix(suffix)
            with patch.object(app, 'lookup', return_value=json.dumps(data)):
                baseline = app.reviewed_feature_baseline(c, desired, actual)
            expected = next(o for o in baseline if o['kind'] == 'Deployment')['spec']['template']['spec']
            self.assertEqual(expected, actual)
            # Never adopt an arbitrary live command, even with a reviewed policy.
            actual['initContainers'][0]['command'][2] += '; untrusted-command'
            with patch.object(app, 'lookup', return_value=json.dumps(data)):
                baseline = app.reviewed_feature_baseline(c, app.render(c), actual)
            expected = next(o for o in baseline if o['kind'] == 'Deployment')['spec']['template']['spec']
            self.assertFalse(app.contains(actual, expected))
            with (patch.object(app, 'lookup', return_value=json.dumps({'ssh_bootstrap.py': source + '# drift'})),
                  self.assertRaisesRegex(app.InputError, 'previous.*policy')):
                app.reviewed_feature_baseline(c, app.render(c), actual)

    def test_reviewed_previous_ssh_policy_digest_is_required(self):
        from unittest.mock import patch

        import installer as app
        from test_ms1 import CONFIG
        c = dict(CONFIG, ssh_keygen='enabled')
        objects = app.render(c)
        pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
        old = 'gateway-ssh-a59c2d0b33dbf9f3'
        for volume in pod['volumes']:
            if volume['name'] == 'ssh-bootstrap':
                volume['configMap']['name'] = old
        with (patch.object(app, 'lookup', return_value='{}'),
              self.assertRaisesRegex(app.InputError, 'previous.*policy')):
            app.reviewed_feature_baseline(c, app.render(c), pod)

    def test_pyvim_requirements_and_shell_templates(self):
        import ansible_bootstrap as addon
        import installer as app
        from test_ms1 import CONFIG
        self.assertIn('pyvim', addon.requirement_pins())
        objects = app.render(dict(CONFIG, ansible_bootstrap='enabled'))
        import json
        policy = next(o for o in objects if o['kind'] == 'ConfigMap' and o['metadata']['name'].startswith('gateway-ansible-'))
        templates = json.loads(policy['data']['templates.json'])
        for name in ('.profile', '.bash_profile', '.bashrc'):
            text = templates['home/' + name]
            self.assertIn("alias ll='ls -l'", text)
            self.assertIn('alias vim=pyvim', text)
            self.assertIn('alias cda="cd /opt/data/workspace/ansible"', text)

    def test_config_render_and_disabled_no_artifacts(self):
        import installer as app
        from test_ms1 import CONFIG
        c = dict(CONFIG, ssh_keygen='enabled')
        self.assertEqual(app.validate(c)['ssh_keygen'], 'enabled')
        objects = app.render(c)
        pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
        self.assertIn('/opt/ssh-bootstrap/ssh_bootstrap.py', str(pod))
        self.assertNotIn('ansible-bootstrap', str(pod))
        self.assertNotIn('HOME', [v['name'] for v in pod['containers'][0]['env']])
        self.assertEqual(app.render(CONFIG)[0], objects[0])
        self.assertNotIn('ssh-bootstrap', str(app.render(dict(CONFIG, ssh_keygen='disabled'))))

    def test_normal_install_reconciles_ssh_without_enabling_ansible(self):
        import json
        from types import SimpleNamespace
        from unittest.mock import patch

        import installer as app
        from test_ms1 import CONFIG
        c = dict(CONFIG, ssh_keygen='enabled')
        before = next(o for o in app.render(CONFIG) if o['kind'] == 'Deployment')['spec']['template']['spec']
        objects = app.render(c)
        addon = next(o for o in objects if o['metadata']['name'].startswith('gateway-ssh-'))
        def verify(config, objects):
            if verify_mock.call_count == 1:
                self.assertNotEqual(config.get('ansible_bootstrap'), 'enabled')
                self.assertNotEqual(config.get('ssh_keygen'), 'enabled')
        def lookup(c, kind, name, fields, **kw):
            return 'uid|rv' if fields == ['metadata.uid', 'metadata.resourceVersion'] else '|' + json.dumps(addon['data'])
        with (patch.object(app, 'deployment_spec', return_value=before),
              patch.object(app, 'verify_release', side_effect=verify) as verify_mock,
              patch.object(app, 'object_exists', return_value=False),
              patch.object(app, 'lookup', side_effect=lookup),
              patch.object(app, 'kube', return_value='ok') as kube):
            app.reconcile_features(c, objects, SimpleNamespace(confirm=c['context'] + '/' + c['namespace']))
        self.assertEqual(sum(call.args[1] == 'patch' for call in kube.call_args_list), 1)
        self.assertEqual(sum(call.args[1] == 'create' for call in kube.call_args_list), 1)

    def test_feature_change_requires_approval_before_preflight_or_writes(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest.mock import patch

        import installer as app
        from test_ms1 import CONFIG
        c = dict(CONFIG, ssh_keygen='enabled')
        before = next(o for o in app.render(CONFIG) if o['kind'] == 'Deployment')['spec']['template']['spec']
        output = io.StringIO()
        with (patch.object(app, 'deployment_spec', return_value=before),
              patch.object(app, 'verify_release'),
              patch.object(app, 'lookup', return_value='uid|rv'),
              patch.object(app, 'kube') as kube,
              patch('sys.stdin.isatty', return_value=True),
              patch('builtins.input', side_effect=lambda prompt: self.assertIn('Supported optional-feature diff', output.getvalue()) or 'no'),
              contextlib.redirect_stdout(output),
              self.assertRaisesRegex(app.InputError, 'No changes approved')):
            app.reconcile_features(c, app.render(c), SimpleNamespace(confirm=None))
        kube.assert_not_called()

    def test_concurrent_deployment_change_blocks_policy_creation(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        import installer as app
        from test_ms1 import CONFIG
        c = dict(CONFIG, ssh_keygen='enabled')
        before = next(o for o in app.render(CONFIG) if o['kind'] == 'Deployment')['spec']['template']['spec']
        with (patch.object(app, 'deployment_spec', return_value=before),
              patch.object(app, 'verify_release'),
              patch.object(app, 'lookup', side_effect=['uid|before', 'uid|after']),
              patch.object(app, 'kube', return_value='fixture preflight') as kube,
              self.assertRaisesRegex(app.InputError, 'changed during review')):
            app.reconcile_features(c, app.render(c), SimpleNamespace(confirm=c['context'] + '/' + c['namespace']))
        self.assertEqual([call.args[1] for call in kube.call_args_list], ['exec'])

    def test_existing_custom_partial_collisions_and_preflight(self):
        from unittest.mock import patch

        import ssh_bootstrap as ssh
        for name in ('id_ed25519', 'id_ed25519.pub', 'custom-team-key', 'config',
                     'id_rsa', 'id_rsa.pub', '.hermes-keygen-pending'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                root = home / '.ssh'
                root.mkdir(mode=0o700)
                root.chmod(0o700)
                existing = root / name
                existing.write_text('fixture only')
                before = existing.stat()
                with patch.object(ssh.subprocess, 'run', side_effect=AssertionError('generation forbidden')):
                    if name in ('id_ed25519', 'id_ed25519.pub', '.hermes-keygen-pending'):
                        with self.assertRaises(ValueError):
                            ssh.bootstrap(home, namespace='test')
                    else:
                        self.assertEqual(ssh.bootstrap(home, namespace='test'), 'skipped-existing')
                self.assertEqual(existing.stat(), before)
                self.assertEqual(list(root.iterdir()), [existing])
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertEqual(ssh.bootstrap(home, namespace='test', check=True), 'would-create')
            self.assertEqual(list(home.iterdir()), [])
            (home / '.ssh').symlink_to(home / 'elsewhere')
            with self.assertRaisesRegex(ValueError, 'Symlinked'):
                ssh.bootstrap(home, namespace='test')

    def test_concurrent_custom_key_prevents_publication(self):
        from unittest.mock import patch

        import ssh_bootstrap as ssh
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            real_run = subprocess.run
            def concurrent(*args, **kwargs):
                result = real_run(*args, **kwargs)
                (home / '.ssh' / 'custom-concurrent').write_text('fixture')
                return result
            with (patch.object(ssh.subprocess, 'run', side_effect=concurrent),
                  self.assertRaisesRegex(ValueError, 'changed')):
                ssh.bootstrap(home, namespace='test')
            self.assertFalse((home / '.ssh/id_ed25519').exists())
            self.assertTrue((home / '.ssh/custom-concurrent').exists())

    def test_failure_retains_staging_and_never_retries(self):
        from unittest.mock import patch

        import ssh_bootstrap as ssh
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with (patch.object(ssh.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'fixture')),
                  self.assertRaisesRegex(ValueError, 'incomplete')):
                ssh.bootstrap(home, namespace='test')
            self.assertTrue((home / '.ssh' / ssh.PENDING).is_dir())
            with (patch.object(ssh.subprocess, 'run', side_effect=AssertionError('no retry')),
                  self.assertRaisesRegex(ValueError, 'Incomplete/concurrent')):
                ssh.bootstrap(home, namespace='test')

    def test_preserve_known_hosts_and_reject_unsafe_metadata(self):
        import ssh_bootstrap as ssh
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = home / '.ssh'
            root.mkdir(mode=0o700)
            root.chmod(0o700)
            known = root / 'known_hosts'
            known.write_text('fixture')
            before = known.stat()
            self.assertEqual(ssh.bootstrap(home, namespace='test'), 'created')
            self.assertEqual(known.stat(), before)
            self.assertEqual(known.read_text(), 'fixture')
            root.chmod(0o755)
            with self.assertRaisesRegex(ValueError, '0700'):
                ssh.bootstrap(home, namespace='test')
            self.assertEqual(root.stat().st_mode & 0o777, 0o755)
            root.chmod(0o700)
            (root / 'collision').symlink_to(known)
            with self.assertRaisesRegex(ValueError, 'collision'):
                ssh.bootstrap(home, namespace='test')

    def test_real_generation_and_repeat_preserves_fingerprint_and_metadata(self):
        self.assertIsNotNone(importlib.util.find_spec('ssh_bootstrap'), 'SSH bootstrap is not implemented')
        import ssh_bootstrap as ssh
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertEqual(ssh.bootstrap(home, namespace='test'), 'created')
            root = home / '.ssh'
            key = root / 'id_ed25519'
            pub = root / 'id_ed25519.pub'
            def snapshot():
                return [(p.stat().st_ino, p.stat().st_mtime_ns, p.stat().st_mode,
                         p.stat().st_size) for p in (key, pub)]
            before = snapshot()
            fingerprint = subprocess.check_output(['ssh-keygen', '-lf', str(pub)])
            self.assertEqual(ssh.bootstrap(home, namespace='test'), 'preserved')
            self.assertEqual(before, snapshot())
            self.assertEqual(fingerprint, subprocess.check_output(['ssh-keygen', '-lf', str(pub)]))
            self.assertEqual(root.stat().st_mode & 0o7777, 0o700)
            self.assertEqual(key.stat().st_mode & 0o7777, 0o600)
            self.assertEqual(pub.stat().st_mode & 0o7777, 0o644)
            # No private bytes or private-to-public derivation, even for fixtures.


if __name__ == '__main__':
    unittest.main()
