"""Breaking release guards: synthetic API reads, never real cluster access."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
import maintenance
from test_ms1 import CONFIG


class SinglePVC(unittest.TestCase):
    def test_removed_command(self):
        parser, _ = maintenance.parser()
        with self.assertRaises(SystemExit):
            parser.parse_args(['migrate-storage'])

    def test_live_dual_refused_before_any_writes_even_without_saved_field(self):
        for evidence in ('claim', 'mount', 'volume', 'init-mount'):
            for command in ('install', 'doctor', 'restart', 'status', 'plan', 'upgrade', 'backup', 'restore', 'rotate-passwords', 'show-passwords'):
                with self.subTest(evidence=evidence, command=command), tempfile.TemporaryDirectory() as d:
                    path = Path(d) / 'instance.json'
                    path.write_text(json.dumps(CONFIG))
                    path.chmod(0o600)
                    before = path.read_bytes()
                    pod = {'containers': [{'volumeMounts': []}]}
                    if evidence == 'mount':
                        pod['containers'][0]['volumeMounts'] = [{'mountPath': '/opt/data/workspace'}]
                    if evidence == 'init-mount':
                        pod['initContainers'] = [{'volumeMounts': [{'mountPath': '/opt/data/workspace/nested'}]}]
                    if evidence == 'volume':
                        pod['volumes'] = [{'persistentVolumeClaim': {'claimName': 'workspace'}}]
                    calls = []
                    def kube(c, *args, calls=calls, evidence=evidence, pod=pod, **kw):
                        calls.append(args)
                        self.assertEqual(args[0], 'get', 'API write before rejection')
                        if args[1:3] == ('persistentvolumeclaim', 'workspace'):
                            return 'workspace' if evidence == 'claim' else ''
                        if args[1:3] == ('deployment', 'gateway'):
                            return json.dumps(pod)
                        self.fail('unexpected API read: ' + str(args))
                    with (patch.object(app, 'kube', side_effect=kube),
                          patch('sys.stdout', new=io.StringIO()),
                          self.assertRaisesRegex(app.InputError, 'Earlier deployments are unsupported')):
                        if command in ('install', 'doctor'):
                            with patch.object(sys, 'argv', ['installer.py', command, '--config', str(path)]):
                                app.main()
                        else:
                            extra = {'upgrade': ['unused-plan'], 'backup': ['list'], 'restore': ['backup', '--accept-data-loss']}.get(command, [])
                            maintenance.main(['--config', str(path), command, *extra])
                    self.assertTrue(calls)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertFalse((path.parent / 'install.lock').exists())

    def test_saved_dual_refused_offline(self):
        with (patch.object(app, 'kube') as kube,
              self.assertRaisesRegex(app.InputError, 'docs/bevore_v0.3.0_deployment.md')):
            app.validate(dict(CONFIG, workspace_size='10Gi'))
        kube.assert_not_called()
    def test_saved_legacy_cli_preserves_bytes_without_api_access(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'instance.json'
            path.write_text(json.dumps(dict(CONFIG, workspace_size='10Gi')))
            path.chmod(0o600)
            before = path.read_bytes()
            for command in ('install', 'doctor', 'status', 'restart', 'plan', 'upgrade', 'backup', 'restore', 'show-passwords', 'rotate-passwords'):
                with (self.subTest(command=command), patch.object(app, 'kube') as kube,
                      self.assertRaisesRegex(app.InputError, 'Earlier deployments are unsupported')):
                    if command in ('install', 'doctor'):
                        with patch.object(sys, 'argv', ['installer.py', command, '--config', str(path)]):
                            app.main()
                    else:
                        extra = {'upgrade': ['unused-plan'], 'backup': ['list'], 'restore': ['backup', '--accept-data-loss']}.get(command, [])
                        maintenance.main(['--config', str(path), command, *extra])
                kube.assert_not_called()
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(list(path.parent.iterdir()), [path])

    def test_single_layout_and_missing_namespace_allow_read_only_guard(self):
        for pod in ('', json.dumps({'containers': [{'volumeMounts': [{'mountPath': '/opt/data'}]}],
                                   'volumes': [{'persistentVolumeClaim': {'claimName': 'home'}}]})):
            with patch.object(app, 'kube', side_effect=['', pod]) as kube:
                app.require_single_layout(CONFIG)
            self.assertTrue(all(call.args[1] == 'get' for call in kube.call_args_list))

    def test_unavailable_layout_read_fails_closed(self):
        with (patch.object(app, 'kube', side_effect=app.InputError('API unavailable')),
              self.assertRaisesRegex(app.InputError, 'API unavailable')):
            app.require_single_layout(CONFIG)

    def test_release_dispatch_needs_neither_config_nor_cluster(self):
        with (patch.object(app, 'load', side_effect=AssertionError('config read')),
              patch.object(app, 'kube', side_effect=AssertionError('cluster access')),
              patch('maintenance_release.check_release', return_value=0) as check):
            self.assertEqual(maintenance.main(['--config', '/missing/config', 'check-release']), 0)
        check.assert_called_once()
