"""Single-home workspace and bootstrap contracts."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
from test_ms1 import CONFIG


class Workspace(unittest.TestCase):
    def test_single_pvc_ansible_initializes_only_home_before_addon(self):
        import shlex
        c = app.validate(dict(CONFIG, ansible_bootstrap='enabled'))
        objects = app.render(c)
        self.assertEqual([o['metadata']['name'] for o in objects
                          if o['kind'] == 'PersistentVolumeClaim'], ['home'])
        pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
        for container in pod['containers'] + pod['initContainers']:
            self.assertFalse(any(m['mountPath'] == '/opt/data/workspace'
                                 for m in container['volumeMounts']))
        command = pod['initContainers'][0]['command']
        self.assertEqual(command[:2], ['/bin/sh', '-ec'])
        prepare, addon = command[2].split('; exec ')
        self.assertEqual(shlex.split(prepare)[-2:], ['/opt/webapp-policy/volumes.py', c['installation_id']])
        self.assertEqual(shlex.split(addon)[-1], '/opt/ansible-bootstrap/ansible_bootstrap.py')

    def test_image_smoke_uses_no_nested_workspace_bind(self):
        import ast
        source = (Path(__file__).parent / 'image_smoke.py').read_text()
        constants = [node.value for node in ast.walk(ast.parse(source))
                     if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        self.assertIn(':/opt/data', constants)
        self.assertNotIn(':/opt/data/workspace', constants)

    def test_single_home_bootstrap_keeps_workspace_on_repeat(self):
        import os
        import tempfile
        from unittest.mock import patch

        import ansible_bootstrap as addon
        from volumes import prepare
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            prepare(home, 'identity', os.getuid(), os.getgid())
            with (patch.object(addon, 'HOME', home),
                  patch.object(addon, 'existing_environment', return_value=True)):
                addon.bootstrap({'workspace/ansible/.hidden': 'preserve'})
                workspace = home / 'workspace'
                self.assertTrue(workspace.is_dir())
                self.assertFalse(workspace.is_symlink())
                before = (workspace / 'ansible/.hidden').stat()
                prepare(home, 'identity', os.getuid(), os.getgid())
                addon.bootstrap({'workspace/ansible/.hidden': 'do not overwrite'})
                self.assertEqual((workspace / 'ansible/.hidden').read_text(), 'preserve')
                self.assertEqual((workspace / 'ansible/.hidden').stat(), before)



if __name__ == '__main__':
    unittest.main()
