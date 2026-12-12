"""Opt-in Ansible integration; never alter the base runtime or policy."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
from test_ms1 import CONFIG


class Ansible(unittest.TestCase):
    def test_profile_link_metadata_only_create_and_preserve(self):
        import tempfile
        from unittest.mock import patch

        import ansible_bootstrap as addon
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / 'home').mkdir(mode=0o700)
            source, dest = home / 'home/.profile', home / '.profile'
            with patch.object(addon, 'HOME', home):
                self.assertFalse(addon.profile_link())
                self.assertFalse(dest.is_symlink())
                source.touch(mode=0o600)
                before = source.stat()
                with (patch('builtins.open', side_effect=AssertionError('No profile reads')),
                      patch('io.open', side_effect=AssertionError('No profile reads')),
                      patch('os.open', side_effect=AssertionError('No profile reads'))):
                    self.assertTrue(addon.profile_link())
                    link_before = dest.lstat()
                    self.assertFalse(addon.profile_link())
                self.assertEqual(dest.readlink(), source)
                self.assertEqual(dest.lstat(), link_before)
                self.assertEqual(source.stat(), before)
                dest.unlink()
                for kind in ('file', 'directory', 'dangling-link'):
                    if kind == 'file':
                        dest.touch()
                    elif kind == 'directory':
                        dest.mkdir()
                    else:
                        dest.symlink_to(home / 'missing')
                    before = dest.lstat()
                    self.assertFalse(addon.profile_link())
                    self.assertEqual(dest.lstat(), before)
                    dest.rmdir() if kind == 'directory' else dest.unlink()
                source.unlink()
                source.symlink_to('/outside/profile')
                with self.assertRaisesRegex(ValueError, 'symlinked'):
                    addon.profile_link()
                self.assertFalse(dest.is_symlink())

    def test_profile_link_runs_after_shell_seed(self):
        import tempfile
        from unittest.mock import patch

        import ansible_bootstrap as addon
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with (patch.object(addon, 'HOME', home),
                  patch.object(addon, 'existing_environment', return_value=True)):
                addon.bootstrap({'home/.profile': '# fixture only\n'})
                dest = home / '.profile'
                self.assertTrue(dest.is_symlink())
                self.assertEqual(dest.readlink(), home / 'home/.profile')
                before = [(home / 'home/.profile').stat(), dest.lstat()]
                addon.bootstrap({'home/.profile': '# must not replace\n'})
                self.assertEqual(before, [(home / 'home/.profile').stat(), dest.lstat()])

    def test_configure_explicit_feature_only_change(self):
        import json
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            Path(d).chmod(0o700)
            config = Path(d) / 'instance.json'
            original = dict(CONFIG, workspace_size='10Gi')
            config.write_text(json.dumps(original))
            config.chmod(0o600)
            cmd = [sys.executable, '-B', str(Path(app.__file__)), 'configure',
                   '--config', str(config), '--non-interactive']
            import os
            env = dict(os.environ, HERMES_SETUP_ANSIBLE_BOOTSTRAP='enabled')
            result = subprocess.run(cmd, check=False, capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(config.read_text()), dict(original, ansible_bootstrap='enabled', skills_write_approval=True))
            before = config.stat().st_mtime_ns
            self.assertEqual(subprocess.run(cmd, check=False, capture_output=True, env=env).returncode, 0)
            self.assertEqual(config.stat().st_mtime_ns, before)

    def test_install_automatically_reconciles_supported_change(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        c = dict(CONFIG, workspace_size='10Gi', ansible_bootstrap='enabled')
        with (patch('reconcile.handle', return_value=False),
              patch.object(app, 'namespace_state', return_value=True),
              patch.object(app, 'lookup', side_effect=lambda c,k,n,*a,**kw: n),
              patch.object(app, 'object_exists', side_effect=lambda c,o: not o['metadata']['name'].startswith('gateway-ansible-')),
              patch.object(app, 'kube') as kube,
              patch.object(app, 'reconcile_features') as reconcile):
            args = SimpleNamespace(confirm='default/test', password_stdin=False)
            app.install(c, args, app.render(c))
        reconcile.assert_called_once_with(c, app.render(c), args)
        kube.assert_not_called()

    def test_existing_incomplete_venv_stops_without_writes(self):
        import tempfile
        from unittest.mock import patch

        import ansible_bootstrap as addon
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            venv = home / 'addon-venv'
            venv.mkdir()
            sentinel = venv / 'user-owned'
            sentinel.write_text('keep')
            with (patch.object(addon, 'HOME', home), patch.object(addon, 'VENV', venv),
                  patch.object(addon, 'UV_BIN', home / 'uv/bin/uv'),
                  patch.object(addon, 'install_environment') as install,
                  self.assertRaisesRegex(ValueError, 'incomplete')):
                addon.bootstrap({'workspace/ansible/ansible.cfg': 'new'})
            install.assert_not_called()
            self.assertEqual(list(home.iterdir()), [venv])
            self.assertEqual(sentinel.read_text(), 'keep')

    def test_create_only_rejects_symlink_and_keeps_user_file(self):
        import tempfile

        import ansible_bootstrap as addon
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'user-file'
            self.assertTrue(addon.create_file(path, 'original'))
            before = path.stat().st_mtime_ns
            self.assertFalse(addon.create_file(path, 'replacement'))
            self.assertEqual(path.read_text(), 'original')
            self.assertEqual(path.stat().st_mtime_ns, before)
            link = Path(d) / 'link'
            link.symlink_to(path)
            with self.assertRaisesRegex(ValueError, 'symlinked'):
                addon.create_file(link, 'replacement')

    def test_reconcile_patch_is_feature_scoped_and_concurrency_guarded(self):
        import json
        from unittest.mock import patch
        base = dict(CONFIG, workspace_size='10Gi')
        c = dict(base, ansible_bootstrap='enabled')
        before = next(o for o in app.render(base) if o['kind'] == 'Deployment')['spec']['template']['spec']
        objects = app.render(c)
        addon = next(o for o in objects if o['metadata']['name'].startswith('gateway-ansible-'))
        def lookup(c,k,n,fields,*a,**kw):
            return 'uid|rv' if fields == ['metadata.uid', 'metadata.resourceVersion'] else json.dumps(addon['data'])
        with (patch.object(app, 'deployment_spec', return_value=before),
              patch.object(app, 'verify_release') as verify,
              patch.object(app, 'lookup', side_effect=lookup),
              patch.object(app, 'object_exists', return_value=False),
              patch.object(app, 'kube', return_value='ok') as kube):
            app.reconcile_features(c, objects, type('Args', (), {'confirm': c['context'] + '/' + c['namespace']})())
        patches = [call.args for call in kube.call_args_list if call.args[1] == 'patch']
        self.assertEqual(len(patches), 1)
        operations = json.loads(patches[0][-1])
        self.assertEqual([o['path'] for o in operations[:2]], ['/metadata/uid', '/metadata/resourceVersion'])
        for op in operations[2:]:
            self.assertNotIn('/env', op['path'])
            self.assertNotIn('/args', op['path'])
            self.assertTrue(op['path'].startswith('/spec/template/spec/'))
        self.assertEqual(verify.call_count, 2)

    def test_opt_in_preserves_base_policy_and_namespace_identity(self):
        base = dict(CONFIG, workspace_size='10Gi')
        enabled = app.validate(dict(base, ansible_bootstrap='enabled'))
        old, new = app.render(base), app.render(enabled)
        self.assertEqual(old[0], new[0])
        self.assertEqual(old[1], new[1])
        pod = next(o for o in new if o['kind'] == 'Deployment')['spec']['template']['spec']
        init = pod['initContainers'][0]
        self.assertIn('/opt/ansible-bootstrap/ansible_bootstrap.py', init['command'])
        self.assertEqual(init['image'], pod['containers'][0]['image'])
        self.assertEqual(init['volumeMounts'], pod['containers'][0]['volumeMounts'])
        self.assertNotIn('/opt/data/addon-venv/bin', str(pod['containers'][0]['env']))
        self.assertEqual(len([o for o in new if o['kind'] == 'ConfigMap']), 2)


if __name__ == '__main__':
    unittest.main()
