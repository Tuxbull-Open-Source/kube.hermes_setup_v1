"""Offline fixtures only: never invoke kubectl or contact a cluster."""
import argparse
import importlib
import sys
import unittest
from pathlib import Path
from typing import ClassVar

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))


class ParserTests(unittest.TestCase):
    def test_explicit_mode_and_destructive_flag(self):
        b = importlib.import_module('maintenance_backup')
        p = argparse.ArgumentParser()
        b.configure_parser(p.add_subparsers(dest='command', required=True))
        self.assertTrue(p.parse_args(['backup', 'create', '--offline']).offline)
        self.assertEqual(p.parse_args(['backup', 'list']).backup_command, 'list')
        self.assertTrue(p.parse_args(['restore', 'one', '--accept-data-loss']).accept_data_loss)
        for argv in (['backup', 'create'], ['backup', 'create', '--offline', '--online'],
                     ['restore', 'one'], ['backup', 'delete', '*']):
            with self.subTest(argv=argv), self.assertRaises(SystemExit):
                p.parse_args(argv)


class EvidenceTests(unittest.TestCase):
    def test_online_provenance_requires_explicit_typed_fields(self):
        import maintenance_backup as b
        value = {'format': b.payload.FORMAT, 'archive_sha256': 'a'*64, 'tree_sha256': 'b'*64,
                 'archive_bytes': 10240, 'logical_bytes': 0, 'entries': 1,
                 'capture_mode': 'online', 'consistency': 'best-effort',
                 'omitted_entries': 0, 'changed_entries': 0}
        self.assertEqual(b.validate_payload_evidence(value, mode='online'), value)
        for change in ({'omitted_entries': True}, {'changed_entries': -1}, {'changed_entries': '0'},
                       {'consistency': 'verified'}, {'capture_mode': 'offline'}, {'archive_sha256': None}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                b.validate_payload_evidence(dict(value, **change), mode='online')
        for invalid in (None, [], 'private-content'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                b.validate_payload_evidence(invalid)
        with self.assertRaises(ValueError):
            b.validate_payload_evidence(value, mode='unknown')

    def test_requires_exact_completed_volume_evidence(self):
        import maintenance_backup as b
        expected = [{'pod_uid': 'pod-1', 'volume': 'home', 'claim': 'home', 'claim_uid': 'pvc-1'}]
        backup = {'metadata': {'uid': 'backup-1', 'annotations': {b.PREFIX + 'volumes': __import__('json').dumps(expected)}}, 'status': {'phase': 'Completed'}}
        pvb = {'metadata': {'labels': {'velero.io/backup-uid': 'backup-1'}},
               'spec': {'pod': {'uid': 'pod-1'}, 'volume': 'home'},
               'status': {'phase': 'Completed', 'snapshotID': 'snapshot', 'progress': {'bytesDone': 1024, 'totalBytes': 1024}}}
        self.assertEqual(b.volume_evidence(backup, [pvb]), (1, 1, 1024, []))
        self.assertEqual(b.volume_evidence(backup, [])[0], 0)
        for change in ({'phase': 'Failed'}, {'snapshotID': ''}, {'progress': {'bytesDone': 1, 'totalBytes': 2}}):
            bad = __import__('copy').deepcopy(pvb)
            bad['status'].update(change)
            self.assertTrue(b.volume_evidence(backup, [bad])[3])
        self.assertTrue(b.volume_evidence(backup, [pvb, pvb])[3])
        pvb['metadata']['labels']['velero.io/backup-uid'] = 'another'
        self.assertEqual(b.volume_evidence(backup, [pvb])[0], 0)
        self.assertEqual(b.volume_evidence({'metadata': {}}, []), (0, None, None, ['missing volume inventory']))


class TransportTests(unittest.TestCase):
    def test_namespace_replacement_and_wait_failure(self):
        import maintenance_backup as b
        calls = []
        class App:
            InputError = ValueError
            @staticmethod
            def kube(c, *args, data=None):
                calls.append((c, args, data))
                return '{"metadata":{"name":"one","uid":"u"},"status":{"phase":"Failed"}}'
        client = b.Client(App, {'namespace': 'test', 'context': 'ctx', 'installation_id': 'id'}, 'velero-system')
        self.assertEqual(client.get('backups.velero.io', 'one')['metadata']['uid'], 'u')
        self.assertEqual(calls[-1][0]['namespace'], 'velero-system')
        self.assertNotIn('-n', calls[-1][1])
        self.assertNotIn('--namespace', calls[-1][1])
        with self.assertRaisesRegex(ValueError, 'Failed'):
            client.wait('backups.velero.io', 'one')

    def test_wait_reports_volume_progress(self):
        import io
        import json
        from contextlib import redirect_stdout

        import maintenance_backup as b
        class App:
            InputError = ValueError
            @staticmethod
            def kube(c, *args, data=None):
                if args[1] == 'podvolumebackups.velero.io':
                    return json.dumps({'items': [{'spec': {'volume': 'home'}, 'status': {'phase': 'Completed', 'progress': {'bytesDone': 9, 'totalBytes': 9}}}]})
                return json.dumps({'status': {'phase': 'Completed'}})
        out = io.StringIO()
        with redirect_stdout(out):
            b.Client(App, {'namespace': 'test'}, 'velero').wait('backups.velero.io', 'backup')
        self.assertIn('home: Completed; 9.0 B/9.0 B', out.getvalue())

    def test_no_timeout_success(self):
        from unittest.mock import patch

        import maintenance_backup as b
        class App:
            InputError = ValueError
            @staticmethod
            def kube(c, *args, data=None):
                return '{"status":{"phase":"InProgress"}}'
        with patch.object(b.time, 'monotonic', side_effect=[0, 999999]), self.assertRaisesRegex(ValueError, 'still be running'):
            b.Client(App, {'namespace': 'test'}, 'velero').wait('backups.velero.io', 'one')


class WorkflowTests(unittest.TestCase):
    def test_backup_manifest_is_namespace_scoped_and_fsb(self):
        import maintenance_backup as b
        c = {'namespace': 'test', 'installation_id': 'id', 'context': 'ctx'}
        expected = [{'pod_uid': 'u', 'volume': 'home', 'claim': 'home', 'claim_uid': 'p'}]
        body = b.backup_manifest(c, 'velero-system', 'store', 'b-1', 'offline', expected, 2, [])
        self.assertEqual(body['metadata']['namespace'], 'velero-system')
        self.assertEqual(body['spec']['includedNamespaces'], ['test'])
        self.assertEqual(body['spec']['labelSelector']['matchLabels'], {b.OWNER: 'id'})
        self.assertFalse(body['spec']['includeClusterResources'])
        self.assertFalse(body['spec']['snapshotVolumes'])
        self.assertFalse(body['spec']['defaultVolumesToFsBackup'])
        self.assertEqual(body['metadata']['annotations'][b.PREFIX+'replicas'], '2')

    def test_neutral_cold_pod_has_no_bootstrap_or_credentials(self):
        import maintenance_backup as b
        c = {'namespace': 'test', 'installation_id': 'id', 'image': 'registry/image@sha256:'+'a'*64, 'storage_size': '10Gi'}
        pod = b.helper_pod(c, 'cold')
        spec = pod['spec']
        self.assertFalse(spec['automountServiceAccountToken'])
        self.assertNotIn('initContainers', spec)
        self.assertNotIn('env', spec['containers'][0])
        self.assertEqual({v['persistentVolumeClaim']['claimName'] for v in spec['volumes'] if 'persistentVolumeClaim' in v}, {'home'})
        self.assertTrue(spec['containers'][0]['volumeMounts'][0]['readOnly'])
        self.assertEqual(pod['metadata']['annotations']['backup.velero.io/backup-volumes'], 'payload')
        self.assertEqual(spec['volumes'][1]['emptyDir'], {'sizeLimit': '10Gi'})
        self.assertEqual(spec['containers'][0]['command'][0], '/opt/hermes/.venv/bin/python')


class SafetyTests(unittest.TestCase):
    def test_foreign_backup_and_missing_inventory_rejected(self):
        import maintenance_backup as b
        c = {'installation_id': 'id', 'namespace': 'test', 'context': 'ctx', 'storage_size': '10Gi'}
        class App:
            InputError = ValueError
        for obj in ({'metadata': {'labels': {b.OWNER: 'foreign'}}},
                    {'metadata': {'labels': {b.OWNER: 'id'}, 'annotations': {}}}):
            with self.assertRaises(ValueError):
                b.owned_backup(App, c, obj)

    def test_delete_uses_uid_preconditions_not_name_only(self):
        import json

        import maintenance_backup as b
        calls = []
        class App:
            InputError = ValueError
            @staticmethod
            def kube(c, *args, data=None):
                calls.append((args, data))
                return ''
        client = b.Client(App, {'namespace': 'test'}, 'test')
        obj = {'metadata': {'name': 'helper', 'namespace': 'test', 'uid': 'pod-u', 'resourceVersion': '7'}}
        b.delete_exact(client, 'pods', obj)
        args, data = calls[0]
        self.assertIn('--raw=/api/v1/namespaces/test/pods/helper', args)
        self.assertEqual(json.loads(data)['preconditions'], {'uid': 'pod-u', 'resourceVersion': '7'})

    def test_scale_has_uid_version_and_replica_compare(self):
        import json

        import maintenance_backup as b
        calls = []
        class App:
            InputError = ValueError
            @staticmethod
            def kube(c, *args, data=None):
                calls.append(args)
                return json.dumps({'metadata': {'uid': 'd', 'resourceVersion': '2'}, 'spec': {'replicas': 0}})
        d = {'metadata': {'uid': 'd', 'resourceVersion': '1'}, 'spec': {'replicas': 1}}
        b.scale(b.Client(App, {'namespace': 'test'}, 'test'), d, 0)
        patch = json.loads(calls[0][calls[0].index('-p')+1])
        self.assertEqual([x['path'] for x in patch[:3]], ['/metadata/uid', '/metadata/resourceVersion', '/spec/replicas'])


class ListDeleteTests(unittest.TestCase):
    def test_list_unknown_size_and_newest_first(self):
        import io
        from contextlib import redirect_stdout

        import maintenance_backup as b
        backups = [{'metadata': {'name': n, 'creationTimestamp': date, 'annotations': {b.PREFIX+'mode': 'online'}}, 'status': {'phase': 'Completed'}} for n, date in [('older', '2020-01-01'), ('newer', '2021-01-01')]]
        class Fake:
            def get(self, kind, name=None, selector=None):
                return {'items': backups if kind == 'backups.velero.io' else []}
        out = io.StringIO()
        with redirect_stdout(out):
            b.list_backups(Fake(), {'context': 'ctx', 'namespace': 'test', 'installation_id': 'id'})
        text = out.getvalue()
        self.assertLess(text.index('newer'), text.index('older'))
        self.assertIn('unknown', text)
        self.assertIn('UTC', text)

    def test_batch_preflight_force_and_partial_completion(self):
        import contextlib
        import io
        from types import SimpleNamespace
        from unittest.mock import patch

        import maintenance_backup as b
        c = {'context':'ctx', 'namespace':'test'}
        client = SimpleNamespace(app=SimpleNamespace(InputError=ValueError), get=lambda *a, **k: {'items':[]})
        def candidate(v, cfg, name):
            if name == 'foreign':
                raise ValueError('foreign owner')
            return {'metadata':{'uid':name, 'name':name}, 'status':{'phase':'Completed'}}
        with (patch.object(b, 'deletion_candidate', side_effect=candidate), patch.object(b,'confirm') as prompt,
              patch.object(b,'submit_deletion') as submit, contextlib.redirect_stdout(io.StringIO())):
            for names in (['first','foreign'], ['first','first']):
                with self.assertRaises(ValueError):
                    b.delete_many(client,c,names,force=True)
                submit.assert_not_called()
            self.assertEqual(b.delete_many(client,c,['first','second'],force=True), 0)
            prompt.assert_not_called()
            self.assertEqual([x.args[2] for x in submit.call_args_list], ['first','second'])
            submit.reset_mock()
            submit.side_effect = [0,ValueError('UID changed')]
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaisesRegex(ValueError, 'UID changed'):
                b.delete_many(client,c,['first','second','third'])
            self.assertEqual(prompt.call_args.args[-1], 'first second third')
            self.assertEqual(submit.call_count, 2)
            self.assertIn('Verified deleted: first',err.getvalue())
            self.assertIn('Not attempted: third',err.getvalue())

    def test_delete_submits_velero_request_and_checks_absence(self):
        from unittest.mock import patch

        import maintenance_backup as b
        c = {'context': 'ctx', 'namespace': 'test', 'installation_id': 'id'}
        backup = {'metadata': {'name': 'exact', 'uid': 'backup-u', 'labels': {b.OWNER: 'id'}, 'annotations': {b.PREFIX+'namespace': 'test', b.PREFIX+'context': 'ctx'}}, 'status': {'phase': 'Completed'}}
        class Fake:
            class app:
                InputError = ValueError
            c: ClassVar[dict] = {'namespace': 'velero-system'}
            created = None
            def get(self, kind, name=None, selector=None, optional=False):
                if kind == 'deletebackuprequests.velero.io':
                    return {'items': []} if name is None else {'status': {'phase': 'Processed', 'errors': []}}
                if kind == 'podvolumebackups.velero.io':
                    return {'items': []}
                return None if self.created else backup
            def create(self, body):
                self.created = body
                return body
        fake = Fake()
        with patch.object(b, 'confirm', return_value=None), patch.object(b, 'require_no_restore_lock'):
            b.delete_backup(fake, c, 'exact')
        self.assertEqual(fake.created['kind'], 'DeleteBackupRequest')
        self.assertEqual(fake.created['spec'], {'backupName': 'exact'})
        self.assertEqual(fake.created['metadata']['labels']['velero.io/backup-uid'], 'backup-u')


class PreflightTests(unittest.TestCase):
    def test_discovery_uses_available_unique_default(self):
        import json

        import maintenance_backup as b
        class App:
            InputError = ValueError
            @staticmethod
            def kube(c, *args, data=None):
                return json.dumps({'items': [{'metadata': {'namespace': 'backup-system', 'name': 'rustfs'}, 'spec': {'default': True}, 'status': {'phase': 'Available'}}]})
        client, store = b.discover(App, {'namespace': 'test'})
        self.assertEqual(client.c['namespace'], 'backup-system')
        self.assertEqual(store, 'rustfs')

    def test_home_claim_required_and_foreign_writer_rejected(self):
        import maintenance_backup as b
        c = {'installation_id': 'id', 'namespace': 'test', 'storage_size': '10Gi'}
        class App:
            InputError = ValueError
        pod = {'metadata': {'uid': 'pod-u', 'labels': {b.OWNER: 'id'}}, 'spec': {'volumes': [{'name': 'home', 'persistentVolumeClaim': {'claimName': 'home'}}]}, 'status': {'phase': 'Running'}}
        claims = [{'metadata': {'name': name, 'uid': name+'-u', 'labels': {b.OWNER: 'id'}}, 'status': {'phase': 'Bound'}} for name in ['home']]
        with self.assertRaisesRegex(ValueError, 'home'):
            b.required_volumes(App, c, [pod], [])
        self.assertEqual(len(b.required_volumes(App, c, [pod], claims)), 1)
        pod['metadata']['labels'][b.OWNER] = 'foreign'
        with self.assertRaisesRegex(ValueError, 'foreign'):
            b.required_volumes(App, c, [pod], claims)


class CreateTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch

        import maintenance_backup as b
        for mocked in (patch.object(b, 'capture_configuration', side_effect=lambda app, c: dict(c, image='image@sha256:'+'a'*64)),
                       patch.object(b, 'inventory', return_value=[])):
            mocked.start()
            self.addCleanup(mocked.stop)

    def test_online_create_requires_all_data_before_success(self):
        import json
        from unittest.mock import patch

        import maintenance_backup as b
        from test_maintenance_backup_flow import API

        api = API()
        original = api.kube
        def kube(c, *args, **kwargs):
            if args[:2] == ('get', 'podvolumebackups.velero.io'):
                return json.dumps({'items': []})
            return original(c, *args, **kwargs)
        api.kube = kube
        carrier = {'resource': 'pods', 'name': 'helper', 'uid': 'helper'}
        app_pod = {'resource': 'pods', 'name': 'gateway-pod', 'uid': 'p'}
        with patch.object(b, 'inventory', return_value=[carrier, app_pod]), patch.object(b, 'confirm'), self.assertRaisesRegex(ValueError, 'all payload bytes'):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False)
        self.assertIsNotNone(api.backup)
        self.assertEqual([p['metadata']['uid'] for p in api.pods], ['p'])
        self.assertFalse(any(args[0] == 'patch' for _, args, _ in api.writes))

    def test_timeout_keeps_offline_writers_stopped(self):
        from unittest.mock import patch

        import maintenance_backup as b
        c = {'installation_id': 'id', 'namespace': 'test', 'context': 'ctx', 'storage_size': '10Gi'}
        deployment = {'metadata': {'uid': 'd', 'resourceVersion': '1'}, 'spec': {'replicas': 1}}
        volumes = [{'pod_uid': 'pod-u', 'volume': 'home', 'claim': 'home', 'claim_uid': 'pvc-u'}]
        class Fake:
            class app:
                InputError = ValueError
            c: ClassVar[dict] = {'namespace': 'velero-system'}
            def create(self, body):
                body['metadata']['uid'] = 'backup-u'
                return body
            def wait(self, *args, **kwargs):
                raise ValueError('timeout')
        with patch.object(b, 'check_home'), patch.object(b, 'preflight', return_value=(deployment, volumes, [])), patch.object(b, 'confirm'), patch.object(b, 'cold_start', return_value=(deployment, {'metadata': {'name': 'helper'}}, volumes)), patch.object(b, 'cold_finish') as finish, patch.object(b, 'run_payload', return_value={'entries': 2}):
            with self.assertRaisesRegex(ValueError, 'timeout'):
                b.create_backup(Fake(), c, 'rustfs', True)
            finish.assert_not_called()


class RestoreGateTests(unittest.TestCase):
    def test_restore_refuses_before_mutation_without_validated_archive_plan(self):
        import maintenance_backup as b
        c = {'installation_id': 'id', 'namespace': 'test', 'context': 'ctx', 'storage_size': '10Gi'}
        class Fake:
            class app:
                InputError = ValueError
            def get(self, kind, name=None, selector=None, optional=False):
                if kind == 'backups.velero.io':
                    return {'metadata': {'uid': 'b', 'labels': {b.OWNER: 'id'}, 'annotations': {b.PREFIX+'namespace': 'test', b.PREFIX+'context': 'ctx'}}, 'status': {'phase': 'Completed'}}
                return {'items': []}
            def create(self, body):
                raise AssertionError('restore must not mutate')
        with self.assertRaisesRegex(ValueError, 'single-home full archive format'):
            b.restore_backup(Fake(), c, 'exact')

    def test_run_routes_list_without_config_file_reads(self):
        from unittest.mock import patch

        import maintenance_backup as b
        args = argparse.Namespace(command='backup', backup_command='list', config='/never/read/state')
        with patch.object(b, 'discover', return_value=(object(), 'store')), patch.object(b, 'list_backups') as listing:
            self.assertEqual(b.run(object(), {}, args), 0)
            listing.assert_called_once()


class RecoveryTests(unittest.TestCase):
    def test_status_only_changes_allow_resume_but_spec_drift_blocks(self):
        import copy
        from unittest.mock import patch

        import maintenance_backup as b
        stopped = {'metadata': {'uid': 'd', 'resourceVersion': '1', 'generation': 2}, 'spec': {'replicas': 0}}
        live = copy.deepcopy(stopped)
        live['metadata']['resourceVersion'] = '8'
        helper = {'metadata': {'name': 'helper', 'uid': 'h'}}
        class App:
            InputError = ValueError
        class Fake:
            def get(self, kind, name):
                return helper if kind == 'pod' else live
            def call(self, *args):
                return ''
        velero = argparse.Namespace(app=App)
        with patch.object(b, 'Client', return_value=Fake()), patch.object(b, 'delete_exact'), patch.object(b, 'scale') as scale:
            b.cold_finish(velero, {'namespace': 'test'}, stopped, helper, 1)
            self.assertEqual(scale.call_args.args[1]['metadata']['resourceVersion'], '8')
            live['spec']['replicas'] = 3
            with self.assertRaisesRegex(ValueError, 'changed'):
                b.cold_finish(velero, {'namespace': 'test'}, stopped, helper, 1)


if __name__ == '__main__':
    unittest.main()
