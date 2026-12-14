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
    def test_multiple_claims_refused_before_any_writes_without_saved_field(self):
        for names in (('home', 'arbitrary-data'), ('other', 'unlabelled', 'third')):
            for command in ('install', 'doctor', 'restart', 'status', 'plan', 'upgrade', 'backup', 'restore', 'rotate-passwords', 'show-passwords'):
                with self.subTest(names=names, command=command), tempfile.TemporaryDirectory() as d:
                    path = Path(d) / 'instance.json'
                    path.write_text(json.dumps(CONFIG))
                    path.chmod(0o600)
                    before = path.read_bytes()
                    calls = []
                    def kube(c, *args, calls=calls, names=names, **kw):
                        calls.append(args)
                        self.assertEqual(args, ('get', 'persistentvolumeclaims', '-n', c['namespace'], '-o', 'json'))
                        return json.dumps({'items': [{'metadata': {'name': name}} for name in names]})
                    with (patch.object(app, 'kube', side_effect=kube),
                          patch('sys.stdout', new=io.StringIO()),
                          self.assertRaisesRegex(app.InputError, 'archive/bevore_v0.3.0_deployment.md')):
                        if command in ('install', 'doctor'):
                            with patch.object(sys, 'argv', ['installer.py', command, '--config', str(path)]):
                                app.main()
                        else:
                            extra = {'upgrade': ['unused-plan'], 'backup': ['list'], 'restore': ['backup', '--accept-data-loss']}.get(command, [])
                            maintenance.main(['--config', str(path), command, *extra])
                    self.assertTrue(calls)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertFalse((path.parent / 'install.lock').exists())

    def test_empty_namespace_and_single_home_allow_read_only_guard(self):
        for names in ((), ('home',)):
            with patch.object(app, 'kube', return_value=json.dumps({'items': [{'metadata': {'name': n}} for n in names]})) as kube:
                app.require_single_layout(CONFIG)
            kube.assert_called_once_with(CONFIG, 'get', 'persistentvolumeclaims', '-n', CONFIG['namespace'], '-o', 'json')

    def test_malformed_claim_inventory_fails_closed(self):
        for value in ({}, {'items': None}, {'items': {}}, [], None):
            with (self.subTest(value=value), patch.object(app, 'kube', return_value=json.dumps(value)),
                  self.assertRaisesRegex(app.InputError, 'Cannot verify namespace PVC count')):
                app.require_single_layout(CONFIG)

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
