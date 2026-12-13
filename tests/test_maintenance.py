"""Maintenance entrypoint tests: no cluster, registry or private state access."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class CLI(unittest.TestCase):
    def setUp(self):
        import sys
        from unittest.mock import patch
        sys.path.insert(0, str(ROOT / 'lib'))
        import installer
        guard = patch.object(installer, 'require_single_layout')
        guard.start()
        self.addCleanup(guard.stop)

    def test_help_without_configuration(self):
        for command in ([], ['status'], ['restart'], ['plan'], ['upgrade'], ['check-release']):
            p = subprocess.run(['sh', str(ROOT/'maintenance.sh'), *command, '--help'], check=False, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn('maintenance.sh', p.stdout)
        self.assertNotIn('render', p.stdout)

    def test_read_only_commands_do_not_create_lock(self):
        import json
        import sys
        import tempfile
        from unittest.mock import patch

        sys.path.insert(0, str(ROOT/'lib'))
        import maintenance as m
        import maintenance_core
        from test_ms1 import CONFIG

        with tempfile.TemporaryDirectory() as td:
            config = Path(td)/'instance.json'
            config.write_text(json.dumps(CONFIG))
            config.chmod(0o600)
            with patch.object(maintenance_core, 'run', return_value=0):
                self.assertEqual(m.main(['--config', str(config), 'status']), 0)
            for command in (['show-passwords'], ['backup', 'list']):
                parser, extensions = m.parser()
                with patch.object(m, 'parser', return_value=(parser, extensions)), patch.object(extensions[command[0]], 'run', return_value=0):
                    self.assertEqual(m.main(['--config', str(config), *command]), 0)
            self.assertEqual(list(Path(td).iterdir()), [config])

    def test_mutations_refuse_restore_recovery_lock_before_dispatch(self):
        import json
        import sys
        import tempfile
        from unittest.mock import patch

        sys.path.insert(0, str(ROOT/'lib'))
        import maintenance as m
        import maintenance_core
        import maintenance_credentials
        from test_ms1 import CONFIG

        commands = (['restart'], ['upgrade', 'unused-plan.json'], ['rotate-passwords'])
        with tempfile.TemporaryDirectory() as td:
            config = Path(td)/'instance.json'
            config.write_text(json.dumps(CONFIG))
            config.chmod(0o600)
            for command in commands:
                with self.subTest(command=command), patch.object(
                    m.app, 'kube', return_value='configmap/hermes-clean-restore-lock\n'
                ) as kube, patch.object(maintenance_core, 'run') as core, patch.object(
                    maintenance_credentials, 'run'
                ) as credentials:
                    with self.assertRaisesRegex(m.app.InputError, 'recovery lock'):
                        m.main(['--config', str(config), *command])
                    core.assert_not_called()
                    credentials.assert_not_called()
                    kube.assert_called_once_with(
                        m.app.validate(CONFIG), 'get', 'configmap', 'hermes-clean-restore-lock',
                        '--ignore-not-found', '-o', 'name')

    def test_restore_lock_lookup_fails_closed_and_absence_allows_mutations(self):
        import json
        import sys
        import tempfile
        from unittest.mock import patch

        sys.path.insert(0, str(ROOT/'lib'))
        import maintenance as m
        import maintenance_core
        import maintenance_credentials
        from test_ms1 import CONFIG

        with tempfile.TemporaryDirectory() as td:
            config = Path(td)/'instance.json'
            config.write_text(json.dumps(CONFIG))
            config.chmod(0o600)
            for command in (['restart'], ['upgrade', 'unused-plan.json'], ['rotate-passwords']):
                module = maintenance_credentials if command[0] == 'rotate-passwords' else maintenance_core
                with self.subTest(command=command), patch.object(module, 'run', return_value=0) as run:
                    with patch.object(m.app, 'kube', side_effect=m.app.InputError('lookup failed')), self.assertRaisesRegex(
                        m.app.InputError, 'lookup failed'
                    ):
                        m.main(['--config', str(config), *command])
                    run.assert_not_called()
                    with patch.object(m.app, 'kube', return_value=''):
                        self.assertEqual(m.main(['--config', str(config), *command]), 0)
                    run.assert_called_once()

    def test_recovery_lock_does_not_block_read_only_dispatch(self):
        import json
        import sys
        import tempfile
        from unittest.mock import patch

        sys.path.insert(0, str(ROOT/'lib'))
        import maintenance as m
        import maintenance_backup
        import maintenance_core
        import maintenance_credentials
        from test_ms1 import CONFIG

        commands = ((['status'], maintenance_core), (['plan'], maintenance_core),
                    (['show-passwords'], maintenance_credentials), (['backup', 'list'], maintenance_backup))
        with tempfile.TemporaryDirectory() as td:
            config = Path(td)/'instance.json'
            config.write_text(json.dumps(CONFIG))
            config.chmod(0o600)
            for command, module in commands:
                with self.subTest(command=command), patch.object(module, 'run', return_value=0) as run, patch.object(
                    m.app, 'kube', return_value='configmap/hermes-clean-restore-lock\n'
                ) as kube:
                    self.assertEqual(m.main(['--config', str(config), *command]), 0)
                    run.assert_called_once()
                    kube.assert_not_called()

    def test_config_changed_while_acquiring_lock_never_dispatches(self):
        import json
        import sys
        import tempfile
        from unittest.mock import patch

        sys.path.insert(0, str(ROOT/'lib'))
        import maintenance as m
        import maintenance_core
        from test_ms1 import CONFIG

        with tempfile.TemporaryDirectory() as td:
            config = Path(td)/'instance.json'
            config.write_text(json.dumps(CONFIG))
            config.chmod(0o600)
            def acquire(*args):
                config.write_text(json.dumps(dict(CONFIG, public_url='https://changed.example.com')))
            with patch.object(m.fcntl, 'flock', side_effect=acquire), patch.object(maintenance_core, 'run') as run:
                with self.assertRaisesRegex(m.app.InputError, 'changed'):
                    m.main(['--config', str(config), 'plan'])
                run.assert_not_called()

    def test_extensions_share_installer_lock(self):
        import fcntl
        import json
        import sys
        import tempfile
        from unittest.mock import Mock, patch
        sys.path.insert(0,str(ROOT/'lib'))
        import argparse

        import installer as app
        import maintenance as m
        from test_ms1 import CONFIG
        with tempfile.TemporaryDirectory() as td:
            config=Path(td)/'instance.json'; config.write_text(json.dumps(CONFIG)); config.chmod(0o600)
            p=argparse.ArgumentParser(); p.add_argument('--config',default=str(config)); p.set_defaults(command='extension')
            extension=Mock()
            with open(Path(td)/'install.lock','w') as lock,patch.object(m,'parser',return_value=(p,{'extension':extension})):
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaises(app.InputError): m.main([])
            extension.run.assert_not_called()

    def test_malformed_plan_fails_without_traceback_or_cluster(self):
        import json
        import sys
        import tempfile

        from test_ms1 import CONFIG
        # Keep the new cluster-lock preflight offline while exercising CLI errors.
        offline_cli = (
            'import runpy, sys; '
            f'sys.path.insert(0, {str(ROOT / "lib")!r}); '
            'import installer; installer.kube = lambda *a, **kw: ""; '
            f'runpy.run_path({str(ROOT / "lib/maintenance.py")!r}, run_name="__main__")'
        )
        with tempfile.TemporaryDirectory() as td:
            path=Path(td); config=path/'instance.json'; plan=path/'plan.json'
            config.write_text(json.dumps(CONFIG)); config.chmod(0o600)
            plan.write_text('{"payload": [], "sha256": "bad"}'); plan.chmod(0o600)
            p=subprocess.run([sys.executable,'-c',offline_cli,'--config',str(config),'upgrade',str(plan)],check=False, capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0)
            self.assertNotIn('Traceback',p.stderr)
            import hashlib
            plan.write_text(json.dumps({'payload':[],'sha256':hashlib.sha256(b'[]').hexdigest()}))
            p=subprocess.run([sys.executable,'-c',offline_cli,'--config',str(config),'upgrade',str(plan)],check=False, capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0)
            self.assertNotIn('Traceback',p.stderr)

    def test_rejects_render_and_conflicting_selection(self):
        for args in (['render'], ['plan', '--latest-stable', '--version', 'v1.0.2']):
            p = subprocess.run(['sh', str(ROOT/'maintenance.sh'), *args], check=False, capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)

if __name__ == '__main__':
    unittest.main()
