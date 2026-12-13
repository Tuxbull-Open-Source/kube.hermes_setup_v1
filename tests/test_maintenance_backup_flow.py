"""Stateful local API simulator: exercises backup flow, never a real client."""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import maintenance_backup as b


class API:
    InputError = ValueError

    def __init__(self):
        self.c = {'namespace': 'test', 'context': 'ctx', 'installation_id': 'id', 'storage_class': 'local-path', 'image': 'image@sha256:'+'a'*64, 'storage_size': '10Gi'}
        self.d = {'metadata': self.meta('gateway', 'd'), 'spec': {'replicas': 1}, 'status': {}}
        self.d['metadata']['generation'] = 1
        self.pods = [self.pod('gateway-pod', 'p', [{'uid': 'rs', 'controller': True}])]
        self.pods[0]['metadata']['labels']['pod-template-hash'] = 'hash'
        self.claims = [{'metadata': self.meta(n, n+'-uid'), 'status': {'phase': 'Bound'}} for n in ('home',)]
        self.backup = None
        self.writes = []

    def meta(self, name, uid):
        return {'name': name, 'uid': uid, 'namespace': 'test', 'resourceVersion': '1', 'labels': {b.OWNER: 'id'}}

    def pod(self, name, uid, refs):
        meta = self.meta(name, uid)
        meta['ownerReferences'] = refs
        return {'metadata': meta, 'spec': {'volumes': [{'name': n, 'persistentVolumeClaim': {'claimName': n}} for n in ('home',)]}, 'status': {'phase': 'Running'}}

    def kube(self, c, *args, data=None, timeout=None):
        if timeout is not None:
            assert (args[0], timeout) in {('exec', 600), ('wait', 330)}
        assert '-n' not in args and '--namespace' not in args
        op = args[0]
        if op == 'api-resources':
            return 'deployments.apps\npersistentvolumeclaims\nsecrets\npods\nreplicasets.apps'
        if op == 'get' and any(a.startswith('go-template=') for a in args):
            if args[1] in {'pods', 'replicasets.apps'}:
                selector = args[args.index('-l')+1]
                objects = self.pods if args[1] == 'pods' else [{'metadata': dict(self.meta('gateway-rs', 'rs'), labels={b.OWNER: 'id', 'pod-template-hash': 'hash'})}]
                return '\n'.join(p['metadata']['name']+'\t'+p['metadata']['uid']+'\t<no value>' for p in objects
                                 if '!pod-template-hash' not in selector or 'pod-template-hash' not in p['metadata']['labels'])
            return {'deployments.apps': 'gateway\td\t<no value>', 'persistentvolumeclaims': 'home\thome-uid\t<no value>', 'secrets': 'gateway-basic\ts\t<no value>'}[args[1]]
        if op == 'get':
            kind = args[1]
            name = args[2] if len(args) > 2 and not args[2].startswith('-') else None
            if kind == 'configmap' and name == 'hermes-clean-restore-lock':
                value = None
            elif kind == 'namespace':
                value = {'metadata': self.meta('test', 'ns')}
            elif kind == 'deployment':
                value = self.d if name == 'gateway' else {'spec': {'template': {'spec': {'containers': [{'name': 'velero', 'image': 'velero/velero:v1.19.0'}]}}}}
            elif kind == 'daemonset':
                value = {'status': {'desiredNumberScheduled': 1, 'numberReady': 1}}
            elif kind == 'storageclass':
                value = {'provisioner': 'rancher.io/local-path'}
            elif kind == 'persistentvolumeclaims':
                value = {'items': self.claims}
            elif kind == 'replicasets':
                value = {'items': [{'metadata': {'uid': 'rs', 'ownerReferences': [{'uid': 'd', 'controller': True}]}}]}
            elif kind in ('pods', 'pod', 'Pod'):
                value = next((p for p in self.pods if p['metadata']['name'] == name), None) if name else {'items': self.pods}
            elif kind in ('backups.velero.io', 'Backup'):
                value = self.backup if name else {'items': []}
            elif kind == 'podvolumebackups.velero.io':
                volumes = json.loads(self.backup['metadata']['annotations'][b.PREFIX+'volumes'])
                archive_bytes = json.loads(self.backup['metadata']['annotations'][b.PREFIX+'payload'])['archive_bytes']
                value = {'items': [{'metadata': {'labels': {'velero.io/backup-uid': 'b'}}, 'spec': {'pod': {'uid': v['pod_uid']}, 'volume': v['volume']}, 'status': {'phase': 'Completed', 'snapshotID': v['volume']+'-snapshot', 'progress': {'bytesDone': archive_bytes, 'totalBytes': archive_bytes}}} for v in volumes]}
            else:
                raise AssertionError(args)
            return '' if value is None else json.dumps(value)
        if op == 'exec':
            evidence = {'format': 'single-home-tar-v1', 'archive_sha256': 'a'*64, 'archive_bytes': 10240, 'tree_sha256': 'b'*64, 'entries': 2, 'logical_bytes': 1}
            if 'pack-online' in args:
                evidence.update(capture_mode='online', consistency='best-effort', omitted_entries=1, changed_entries=2)
            return json.dumps(evidence)
        self.writes.append((c['namespace'], args, data))
        if op == 'create':
            obj = json.loads(data)
            obj['metadata'].update(uid='b' if obj['kind'] == 'Backup' else 'helper', resourceVersion='1')
            if obj['kind'] == 'Backup':
                obj['status'] = {'phase': 'Completed', 'progress': {'itemsBackedUp': 8, 'totalItems': 8}, 'errors': 0, 'warnings': 0}
                self.backup = obj
            else:
                obj['status'] = {'phase': 'Running'}
                self.pods.append(obj)
            return json.dumps(obj)
        if op == 'patch':
            operations = json.loads(args[args.index('-p')+1])
            assert operations[0]['value'] == 'd'
            assert operations[1]['value'] == self.d['metadata']['resourceVersion']
            self.d['spec']['replicas'] = operations[-1]['value']
            self.d['metadata']['resourceVersion'] = str(int(self.d['metadata']['resourceVersion'])+1)
            self.d['metadata']['generation'] += 1
            if self.d['spec']['replicas'] == 0:
                self.pods = []
            return json.dumps(self.d)
        if op == 'delete':
            assert json.loads(data)['preconditions']['uid'] == 'helper'
            self.pods = [p for p in self.pods if p['metadata']['uid'] != 'helper']
            return '{}'
        if op in ('wait', 'rollout'):
            return ''
        raise AssertionError(args)


class FlowTests(unittest.TestCase):
    def setUp(self):
        mocked = patch.object(b, 'capture_configuration', side_effect=lambda app, c: dict(c))
        mocked.start()
        self.addCleanup(mocked.stop)

    def test_actual_online_and_offline_flows(self):
        for offline in (True, False):
            with self.subTest(offline=offline):
                api = API()
                with patch.object(b, 'confirm'), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    result = b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', offline)
                self.assertEqual(result, 0)
                self.assertEqual(api.d['spec']['replicas'], 1)
                self.assertEqual(sum(args[0] == 'patch' for _, args, _ in api.writes), 2 if offline else 0)
                self.assertEqual(api.backup['metadata']['annotations'][b.PREFIX+'format'], 'single-home-tar-v1')
                self.assertEqual(json.loads(api.backup['metadata']['annotations'][b.PREFIX+'volumes'])[0]['volume'], 'payload')
                self.assertEqual(api.backup['spec']['includedNamespaces'], ['test'])
                self.assertEqual(api.backup['metadata']['namespace'], 'velero')
                self.assertTrue(all(namespace in {'test', 'velero'} for namespace, _, _ in api.writes))
                if not offline:
                    self.assertEqual([p['metadata']['uid'] for p in api.pods], ['p'])
                    self.assertEqual(api.backup['spec']['labelSelector']['matchExpressions'],
                                     [{'key': 'pod-template-hash', 'operator': 'DoesNotExist'}])
                    recorded = json.loads(api.backup['metadata']['annotations'][b.PREFIX+'inventory'])
                    self.assertEqual({r['uid'] for r in recorded}, {'d', 'home-uid', 's', 'helper'})

    def test_online_capture_persists_dirty_provenance_and_warning(self):
        api = API()
        output = io.StringIO()
        with patch.object(b, 'confirm', side_effect=lambda app, text, expected, **kw: print(text)) as confirm, redirect_stdout(output):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False)
        evidence = json.loads(api.backup['metadata']['annotations'][b.PREFIX+'payload'])
        self.assertEqual(evidence['capture_mode'], 'online')
        self.assertEqual(evidence['consistency'], 'best-effort')
        self.assertEqual((evidence['omitted_entries'], evidence['changed_entries']), (1, 2))
        self.assertIn('dirty/unverified', ' | '.join(b.backup_row(api.backup, [])))
        self.assertIn('\n\nWARNING:', output.getvalue())
        self.assertIn('best-effort', confirm.call_args.args[1])
        self.assertNotIn('Full archive captured:', output.getvalue())
        self.assertEqual(api.d['spec']['replicas'], 1)

    def test_unowned_extra_claim_fails_before_writes(self):
        api = API()
        claim = {'metadata': api.meta('extra-data', 'extra-uid'), 'status': {'phase': 'Bound'}}
        claim['metadata']['labels'] = {}
        api.claims.append(claim)
        with self.assertRaisesRegex(ValueError, 'PVC'):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', True)
        self.assertEqual(api.writes, [])

    def test_real_socket_is_recorded_without_interrupting_online_capture(self):
        import socket
        import subprocess
        import tempfile

        api = API()
        original = api.kube
        with (tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage,
              socket.socket(socket.AF_UNIX) as sock):
            sock.bind(str(Path(root)/'private-socket'))
            def kube(c, *args, **kwargs):
                if args[0] != 'exec':
                    return original(c, *args, **kwargs)
                command = list(args[args.index('--')+1:])
                command[0] = sys.executable
                command[-3:-1] = [root, stage]
                result = subprocess.run(command, capture_output=True, text=True, check=False)
                if result.returncode:
                    raise ValueError('kubectl exec failed (stderr suppressed)')
                return result.stdout
            api.kube = kube
            output = io.StringIO()
            with patch.object(b, 'confirm'), redirect_stdout(output):
                self.assertEqual(b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False), 0)
            evidence = json.loads(api.backup['metadata']['annotations'][b.PREFIX+'payload'])
            self.assertEqual(evidence['omitted_entries'], 1)
            self.assertEqual(evidence['capture_mode'], 'online')
            self.assertEqual([p['metadata']['uid'] for p in api.pods], ['p'])
            self.assertFalse(any(args[0] in {'patch', 'rollout'} for _, args, _ in api.writes))
            self.assertNotIn('private-socket', output.getvalue())

    def test_payload_responses_are_bounded_and_sanitized(self):
        api = API()
        target = b.Client(api, api.c, 'test')
        pod = api.pods[0]
        oversized = api.kube(api.c, 'exec')+' '*4096
        responses = ['private-content', oversized, 'null', '[]',
                     '{"payload_error": ["private-content"]}',
                     '{"payload_error": "private-content"}',
                     '{"payload_error": "unsupported_file_type", "verified": true}']
        for raw in responses:
            with self.subTest(raw=raw[:60]), patch.object(target, 'get', return_value=pod), patch.object(target, 'call', return_value=raw):
                with self.assertRaises(ValueError) as caught:
                    b.run_payload(target, pod, 'hold', 'pack', 1024)
                self.assertNotIn('private-content', str(caught.exception))
                self.assertLess(len(str(caught.exception)), 256)

    def test_payload_transport_errors_propagate_unchanged(self):
        api = API()
        target = b.Client(api, api.c, 'test')
        pod = api.pods[0]
        for error in (ValueError('transport failed'), TimeoutError('transport timed out'), KeyboardInterrupt()):
            with patch.object(target, 'get', return_value=pod), patch.object(target, 'call', side_effect=error):
                with self.assertRaises(type(error)) as caught:
                    b.run_payload(target, pod, 'hold', 'pack-online', 1024)
                self.assertIs(caught.exception, error)

    def test_online_pack_failure_cleans_helper_without_interrupting_app(self):
        api = API()
        with patch.object(b, 'confirm'), patch.object(b, 'run_payload', side_effect=ValueError('Source changed')), self.assertRaisesRegex(ValueError, 'Source changed'):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False)
        self.assertEqual([p['metadata']['uid'] for p in api.pods], ['p'])
        self.assertFalse(any(args[0] == 'patch' for _, args, _ in api.writes))
        self.assertIsNone(api.backup)

    def test_online_real_payload_roundtrip_while_app_remains_running(self):
        import tempfile

        import maintenance_backup_payload as p
        api = API()
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage, tempfile.TemporaryDirectory() as dest:
            (Path(root)/'CACHEDIR.TAG').write_bytes(b'Signature: 8a477f597d28d172789f06886806bc55')
            (Path(root)/'cache').write_bytes(b'complete tagged content')
            baseline = p.scan(root)
            def pack(*args):
                self.assertEqual(api.d['spec']['replicas'], 1)
                self.assertIn('p', [pod['metadata']['uid'] for pod in api.pods])
                import subprocess
                result = subprocess.run([sys.executable, p.__file__, '--structured-result', 'pack-online',
                                         root, stage, str(1024*1024)], capture_output=True, text=True, check=True)
                return b.validate_payload_evidence(json.loads(result.stdout), mode='online')
            with patch.object(b, 'confirm'), patch.object(b, 'run_payload', side_effect=pack), redirect_stdout(io.StringIO()):
                self.assertEqual(b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False), 0)
            evidence = json.loads(api.backup['metadata']['annotations'][b.PREFIX+'payload'])
            self.assertTrue(p.restore(dest, stage, evidence)['verified'])
            self.assertEqual(p.scan(dest), baseline)
            self.assertEqual(p.scan(root), baseline)
            self.assertEqual([pod['metadata']['uid'] for pod in api.pods], ['p'])
            self.assertFalse(any(args[0] in {'patch', 'rollout'} for _, args, _ in api.writes))

    def test_online_ready_wait_has_matching_transport_budget(self):
        api = API()
        original = api.kube
        def kube(c, *args, **kwargs):
            if args[0] == 'wait':
                self.assertEqual(kwargs.get('timeout'), 330)
                return ''
            return original(c, *args, **kwargs)
        api.kube = kube
        with patch.object(b, 'confirm'), redirect_stdout(io.StringIO()):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False)

    def test_online_exception_cleanup_at_each_transport_boundary(self):
        for boundary in ('create', 'wait', 'exec', 'backup-create', 'backup-wait'):
            with self.subTest(boundary=boundary):
                api = API()
                original = api.kube
                def kube(c, *args, boundary=boundary, original=original, api=api, **kwargs):
                    if boundary == 'create' and args[0] == 'create' and json.loads(kwargs['data'])['kind'] == 'Pod':
                        original(c, *args, **kwargs)  # API accepted; response lost
                        raise ValueError('injected failure')
                    if boundary in {'wait', 'exec'} and args[0] == boundary:
                        raise ValueError('injected failure')
                    if boundary == 'backup-create' and args[0] == 'create' and json.loads(kwargs['data'])['kind'] == 'Backup':
                        original(c, *args, **kwargs)
                        raise ValueError('injected failure')
                    if boundary == 'backup-wait' and args[:2] == ('get', 'backups.velero.io') and api.backup:
                        raise KeyboardInterrupt('injected failure')
                    return original(c, *args, **kwargs)
                api.kube = kube
                output = io.StringIO()
                with patch.object(b, 'confirm'), redirect_stdout(output), self.assertRaises((ValueError, KeyboardInterrupt)):
                    b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False)
                if boundary.startswith('backup-'):
                    self.assertIn('Inspect Backup ', output.getvalue())
                else:
                    self.assertIn('No recovery point created', output.getvalue())
                    self.assertNotIn('Inspect Backup ', output.getvalue())
                    self.assertNotIn('capture may continue', output.getvalue())
                self.assertEqual([p['metadata']['uid'] for p in api.pods], ['p'])
                self.assertEqual(api.d['spec']['replicas'], 1)
                self.assertFalse(any(args[0] in {'patch', 'rollout'} for _, args, _ in api.writes))

    def test_online_selector_cannot_silently_exclude_configuration(self):
        api = API()
        original = api.kube
        def kube(c, *args, **kwargs):
            if args[:2] == ('get', 'secrets') and '!pod-template-hash' in args[args.index('-l')+1]:
                return ''
            return original(c, *args, **kwargs)
        api.kube = kube
        with self.assertRaisesRegex(ValueError, 'omit owned configuration'):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False)
        self.assertEqual(api.writes, [])

    def test_online_unhashed_workload_is_rejected(self):
        api = API()
        api.pods[0]['metadata']['labels'].pop('pod-template-hash')
        with patch.object(b, 'confirm'), redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, 'neutral carrier'):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False)
        self.assertIsNone(api.backup)
        self.assertEqual([p['metadata']['uid'] for p in api.pods], ['p'])

    def test_foreign_namespace_stops_before_writes(self):
        api = API()
        api.c['installation_id'] = 'another'
        with self.assertRaisesRegex(ValueError, 'ownership'):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', True)
        self.assertEqual(api.writes, [])


if __name__ == '__main__':
    unittest.main()
