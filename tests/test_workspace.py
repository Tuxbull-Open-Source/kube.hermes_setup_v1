"""Separate workspace and explicit legacy migration contracts."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
from test_ms1 import CONFIG


class Workspace(unittest.TestCase):
    def test_explicit_workspace_preserves_legacy_policy_and_cwd(self):
        old = app.render(CONFIG)
        new = app.render(app.validate(dict(CONFIG, workspace_size='10Gi')))
        self.assertEqual(next(o for o in old if o['kind'] == 'ConfigMap'),
                         next(o for o in new if o['kind'] == 'ConfigMap'))
        self.assertEqual([o['metadata']['name'] for o in new if o['kind'] == 'PersistentVolumeClaim'], ['home', 'workspace'])
        pod = next(o for o in new if o['kind'] == 'Deployment')['spec']['template']['spec']
        self.assertIn({'name': 'workspace', 'mountPath': '/opt/data/workspace'}, pod['containers'][0]['volumeMounts'])
        self.assertEqual(pod['containers'][0]['workingDir'], '/opt/data')
        self.assertIn({'name': 'TERMINAL_CWD', 'value': '/opt/data/workspace'}, pod['containers'][0]['env'])

    def test_bind_mount_detection_uses_mount_table(self):
        from unittest.mock import patch

        import volumes
        with patch.object(Path, 'read_text', return_value='100 99 8:1 /pvc/home /opt/data rw - ext4 /dev/sda rw\n101 100 8:1 /pvc/work /opt/data/workspace rw - ext4 /dev/sda rw\n'):
            self.assertTrue(volumes.is_mount(Path('/opt/data/workspace')))
            self.assertFalse(volumes.is_mount(Path('/opt/data/other')))

    def test_missing_workspace_never_reinitialized(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        c = dict(CONFIG, workspace_size='10Gi')
        with (
            patch.object(app, 'namespace_state', return_value=True),
            patch.object(app, 'object_exists', side_effect=lambda c, o: o['metadata']['name'] != 'workspace'),
            patch.object(app, 'lookup', side_effect=lambda c, k, n, *a, **kw: n),
            patch.object(app, 'kube') as kube,
            self.assertRaises(app.InputError),
        ):
            app.install(c, SimpleNamespace(confirm='default/test', password_stdin=False), app.render(c))
        kube.assert_not_called()

    def test_nested_initialization_and_repeat_preserve_data(self):
        import os
        import tempfile

        from volumes import prepare
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            workspace = home / 'workspace'
            workspace.mkdir()
            prepare(home, workspace, 'identity', os.getuid(), os.getgid())
            self.assertEqual(workspace.stat().st_mode & 0o777, 0o700)
            (workspace / '.hidden').write_text('kept')
            (home / 'config.yaml').write_text('kept')
            prepare(home, workspace, 'identity', os.getuid(), os.getgid())
            self.assertEqual((workspace / '.hidden').read_text(), 'kept')
            self.assertEqual((home / 'config.yaml').read_text(), 'kept')


if __name__ == '__main__':
    unittest.main()
