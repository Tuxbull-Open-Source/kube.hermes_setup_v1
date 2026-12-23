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
            if 'estimate' in args:
                return json.dumps({'entries': 2, 'estimated_bytes': 524288})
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
    def test_inventory_identity_after_readiness_before_exec(self):
        for field in ('uid', b.OWNER, b.PREFIX+'inventory-helper'):
            with self.subTest(field=field):
                api = API()
                original = api.kube
                calls = []
                def kube(c, *args, **kwargs):
                    calls.append(args[0])
                    if args[0] == 'wait':
                        meta = api.pods[-1]['metadata']
                        if field == 'uid':
                            meta['uid'] = 'replacement'
                        else:
                            del meta['labels'][field]
                    return original(c, *args, **kwargs)
                api.kube = kube
                with self.assertRaisesRegex(ValueError, 'identity uncertain'):
                    b.check_home(b.Client(api, api.c, 'test'), api.c, 'check')
                self.assertNotIn('exec', calls)
                self.assertNotIn('delete', calls)

    def test_inventory_helper_lost_during_estimate(self):
        for change in ('disappeared', 'replaced'):
            for failed in (False, True):
                with self.subTest(change=change, failed=failed):
                    api = API()
                    original = api.kube
                    def kube(c, *args, **kwargs):
                        if args[0] == 'exec' and 'estimate' in args:
                            if change == 'disappeared':
                                api.pods.pop()
                            else:
                                api.pods[-1]['metadata']['uid'] = 'replacement'
                            if failed:
                                raise ValueError('estimate failed')
                        return original(c, *args, **kwargs)
                    api.kube = kube
                    error = 'disappeared' if change == 'disappeared' else 'identity uncertain'
                    with patch.object(b, 'confirm'), redirect_stdout(io.StringIO()), self.assertRaisesRegex(
                            ValueError, 'estimate failed' if failed else error):
                        b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', True)
                    self.assertFalse(any(args[0] in ('delete', 'patch') for _, args, _ in api.writes))
                    self.assertIsNone(api.backup)

    def test_inventory_denied_before_downtime(self):
        api = API()
        original = api.kube
        def kube(c, *args, **kwargs):
            if args[0] == 'exec' and 'estimate' in args:
                self.assertEqual(api.d['spec']['replicas'], 1)
                return json.dumps({'payload_error': 'inventory_limit'})
            return original(c, *args, **kwargs)
        api.kube = kube
        output = io.StringIO()
        with patch.object(b, 'confirm'), redirect_stdout(output), self.assertRaisesRegex(ValueError, 'Inventory limit'):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', True)
        self.assertIsNone(api.backup)
        self.assertFalse(any(args[0] == 'patch' for _, args, _ in api.writes))
        self.assertEqual([pod['metadata']['uid'] for pod in api.pods], ['p'])
        self.assertNotIn('velero backup logs', output.getvalue())

    def setUp(self):
        mocked = patch.object(b, 'capture_configuration', side_effect=lambda app, c: dict(c))
        mocked.start()
        self.addCleanup(mocked.stop)

    def test_note_in_backup_overview(self):
        import maintenance
        parser, _ = maintenance.parser()
        for mode, note in [('online','skill testing'), ('offline','pre-upgrade')]:
            args = parser.parse_args(['backup','create','--'+mode,'--confirm-namespace','test','--note',note])
            api = API()
            with patch.object(b,'discover',return_value=(b.Client(api,api.c,'velero'),'rustfs')), redirect_stdout(io.StringIO()):
                b.run(api,api.c,args)
            self.assertEqual(api.backup['metadata']['annotations'][b.PREFIX+'note'],note)
            from unittest.mock import Mock
            reader = Mock()
            reader.get.side_effect = [{'items':[api.backup]}, {'items':[]}]
            output = io.StringIO()
            with redirect_stdout(output):
                b.list_backups(reader,api.c)
            self.assertIn('NOTE',output.getvalue())
            self.assertIn(note,output.getvalue())
        for invalid in (' ', 'x'*81, 'two\nlines', '\x1b[31m'):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parser.parse_args(['backup','create','--online','--note',invalid])

    def test_optional_note_prompt(self):
        for tty, supplied, typed, expected in ((True,None,'skill testing','skill testing'),
                                               (True,None,'',None), (True,'pre-upgrade',None,'pre-upgrade'),
                                               (False,None,None,None)):
            api = API()
            with (patch.object(sys.stdin,'isatty',return_value=tty), redirect_stdout(io.StringIO()),
                  patch('builtins.input', side_effect=[] if typed is None else [typed]) as ask):
                b.create_backup(b.Client(api,api.c,'velero'),api.c,'rustfs',False,confirm_namespace='test',note=supplied)
            self.assertEqual(api.backup['metadata']['annotations'].get(b.PREFIX+'note'),expected)
            self.assertEqual(ask.call_count,int(typed is not None))

    def test_create_ttl_through_cli(self):
        import maintenance
        parser, _ = maintenance.parser()
        for mode in ('online', 'offline'):
            for opts, expected in (([], '720h0m0s'), (['--ttl', '365d'], '8760h0m0s')):
                args = parser.parse_args(['backup','create','--'+mode,'--confirm-namespace','test',*opts])
                api = API()
                output = io.StringIO()
                with patch.object(b,'discover',return_value=(b.Client(api,api.c,'velero'),'rustfs')), redirect_stdout(output):
                    self.assertEqual(b.run(api,api.c,args), 0)
                self.assertEqual(api.backup['spec']['ttl'], expected)
                self.assertIn('Retention: '+expected, output.getvalue().split('WARNING:')[0])
        for bad in ('0d','-1h','1.5d','1year','999999999d','1d2h'):
            with self.subTest(bad=bad), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parser.parse_args(['backup','create','--online','--ttl',bad])

    def test_explicit_namespace_confirmation(self):
        api = API()
        client = b.Client(api, api.c, 'velero')
        with patch.object(b, 'confirm', side_effect=AssertionError('unexpected prompt')), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, 'does not match'):
                b.create_backup(client, api.c, 'rustfs', False, confirm_namespace='wrong')
            self.assertFalse(api.writes)
            self.assertEqual(b.create_backup(client, api.c, 'rustfs', False, confirm_namespace='test'), 0)
        self.assertIsNotNone(api.backup)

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
                    self.assertEqual({r['uid'] for r in recorded}, {'d', 'home-uid', 's', 'helper', 'p'})
                    self.assertEqual(api.backup['metadata']['annotations'][b.PREFIX+'inventory-policy'],
                                     'online-additional-pods-v1')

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

    def test_create_output_is_grouped_without_raw_evidence(self):
        api = API()
        output = io.StringIO()
        with patch.object(sys.stdin, 'isatty', return_value=True), patch('builtins.input', return_value='test') as answer, redirect_stdout(output):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False)
        text = output.getvalue()
        headings = ['Online backup\n', '\n\nWARNING:', '\n\nCapture\n', '\n\nVelero backup\n', '\n\nResult\n', '\n\nCleanup\n']
        for heading in headings:
            self.assertIn(heading, text)
        positions = [text.index(h) for h in headings]
        self.assertEqual(positions, sorted(positions))
        for line in ('  Target: namespace test; home PVC and owned resources', '  Context: ctx',
                     '  Application: stays running', '  Staging: read-only source PVC; separate disk emptyDir (10Gi)',
                     '  Archive: creating', '  Captured entries: 2', '  Omitted entries: 1',
                     '  Detected changes: 2', '  Status: Completed', '  Resources: 8/8',
                     '  Volumes: 1/1', '  Processed: 10.0 KiB',
                     '  Consistency: best-effort; dirty/unverified', '  Recovery test: not performed',
                     '  Warnings: 0', '  Errors: 0', '  Helper: removed', '  Application: was not stopped'):
            self.assertIn(line, text)
        self.assertIn('  Expiry:', text)
        self.assertNotIn(' | ', text)
        self.assertNotIn('Any interrupted capture', text)
        self.assertNotIn('a'*64, text)
        self.assertNotIn('b'*64, text)
        self.assertEqual(answer.call_args.args[0], 'Type "test" to backup hermes agent in namespace "test" to continue: ')
        evidence = json.loads(api.backup['metadata']['annotations'][b.PREFIX+'payload'])
        self.assertEqual(evidence['archive_sha256'], 'a'*64)
        self.assertEqual(text.count(api.backup['metadata']['name']), 1)

    def test_create_counts_distinguish_missing_null_zero_and_errors(self):
        for value in ('missing', None, 0, 3):
            with self.subTest(value=value):
                api = API()
                original = api.kube
                def kube(c, *args, original=original, api=api, value=value, **kwargs):
                    raw = original(c, *args, **kwargs)
                    if args[0] == 'create' and json.loads(kwargs['data'])['kind'] == 'Backup':
                        for key in ('warnings', 'errors'):
                            if value == 'missing':
                                api.backup['status'].pop(key)
                            else:
                                api.backup['status'][key] = value
                        return json.dumps(api.backup)
                    return raw
                api.kube = kube
                output = io.StringIO()
                with patch.object(b, 'confirm'), redirect_stdout(output):
                    if value == 3:
                        with self.assertRaisesRegex(ValueError, 'incomplete resource/volume evidence'):
                            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False)
                    else:
                        self.assertEqual(b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', False), 0)
                expected = 'not reported by Velero' if value in ('missing', None) else str(value)
                for label in ('Warnings', 'Errors'):
                    self.assertIn(f'  {label}: {expected}\n', output.getvalue())
                self.assertEqual('Any interrupted capture is unverified.' in output.getvalue(), value == 3)
                self.assertEqual([p['metadata']['uid'] for p in api.pods], ['p'])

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

    def test_offline_socket_capture_reports_exclusion_and_restores_durable_file(self):
        import socket
        import subprocess
        import tempfile

        import maintenance_backup_payload as p
        api = API()
        original = api.kube
        with (tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as stage,
              tempfile.TemporaryDirectory() as dest, socket.socket(socket.AF_UNIX) as sock):
            sock.bind(str(Path(root)/'private-socket'))
            (Path(root)/'durable').write_text('keep me')
            def kube(c, *args, **kwargs):
                if args[0] != 'exec':
                    return original(c, *args, **kwargs)
                self.assertEqual(api.d['spec']['replicas'], 1 if 'estimate' in args else 0)
                command = list(args[args.index('--')+1:])
                command[0] = sys.executable
                command[-3:-1] = [root, stage]
                return subprocess.run(command, capture_output=True, text=True, check=True).stdout
            api.kube = kube
            output = io.StringIO()
            with patch.object(b, 'confirm'), redirect_stdout(output):
                self.assertEqual(b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', True), 0)
            evidence = json.loads(api.backup['metadata']['annotations'][b.PREFIX+'payload'])
            self.assertEqual(evidence['capture_mode'], 'offline')
            self.assertEqual(evidence['consistency'], 'cold-runtime-exclusions')
            self.assertEqual(evidence['omitted_entries'], 1)
            self.assertEqual(evidence['changed_entries'], 0)
            self.assertTrue(p.restore(dest, stage, evidence)['verified'])
            self.assertEqual((Path(dest)/'durable').read_text(), 'keep me')
            self.assertFalse((Path(dest)/'private-socket').exists())
            self.assertIn('Omitted Unix sockets: 1', output.getvalue())
            self.assertNotIn('private-socket', output.getvalue())
            self.assertEqual(api.d['spec']['replicas'], 1)
            self.assertEqual(api.pods, [])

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

    @patch.object(b, 'check_home', new=lambda *_: None)
    def test_offline_pack_failure_recovers_original_state_without_backup(self):
        for replicas in (0, 1):
            with self.subTest(replicas=replicas):
                api = API()
                api.d['spec']['replicas'] = replicas
                if not replicas:
                    api.pods = []
                original = api.kube
                def kube(c, *args, original=original, **kwargs):
                    if args[0] == 'get' and args[1] in {'restores.velero.io', 'podvolumebackups.velero.io', 'podvolumerestores.velero.io'}:
                        return json.dumps({'items': []})
                    return original(c, *args, **kwargs)
                api.kube = kube
                output = io.StringIO()
                with patch.object(b, 'confirm'), patch.object(b, 'run_payload', side_effect=ValueError('capture failed')), redirect_stdout(output), self.assertRaisesRegex(ValueError, 'capture failed'):
                    b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', True)
                self.assertEqual(api.d['spec']['replicas'], replicas)
                self.assertEqual(api.pods, [])
                self.assertIsNone(api.backup)
                self.assertIn('restored original replicas='+str(replicas), output.getvalue())
                self.assertIn('No recovery point created', output.getvalue())
                self.assertNotIn('requires attention', output.getvalue())
                if not replicas:
                    self.assertFalse(any(args[0] == 'rollout' for _, args, _ in api.writes))

    @patch.object(b, 'check_home', new=lambda *_: None)
    def test_offline_helper_replacement_during_ready_wait_is_not_adopted(self):
        api = API()
        original = api.kube
        def kube(c, *args, **kwargs):
            raw = original(c, *args, **kwargs)
            if args[0] == 'wait':
                api.pods[0]['metadata']['uid'] = 'replacement'
            return raw
        api.kube = kube
        with patch.object(b, 'confirm'), redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, 'identity changed'):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', True)
        self.assertIsNone(api.backup)
        self.assertEqual(api.d['spec']['replicas'], 0)
        self.assertEqual(api.pods[0]['metadata']['uid'], 'replacement')

    @patch.object(b, 'check_home', new=lambda *_: None)
    def test_offline_ready_failure_recovers_known_helper(self):
        api = API()
        original = api.kube
        def kube(c, *args, **kwargs):
            if args[0] == 'wait':
                raise ValueError('helper readiness failed')
            if args[0] == 'get' and args[1] in {'restores.velero.io', 'podvolumebackups.velero.io', 'podvolumerestores.velero.io'}:
                return json.dumps({'items': []})
            return original(c, *args, **kwargs)
        api.kube = kube
        output = io.StringIO()
        with patch.object(b, 'confirm'), redirect_stdout(output), self.assertRaisesRegex(ValueError, 'helper readiness failed'):
            b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', True)
        self.assertEqual(api.d['spec']['replicas'], 1)
        self.assertEqual(api.pods, [])
        self.assertIsNone(api.backup)
        self.assertIn('restored original replicas=1', output.getvalue())

    @patch.object(b, 'check_home', new=lambda *_: None)
    def test_offline_failure_recovery_refuses_ambiguity_active_operations_and_drift(self):
        faults = ('helper-lost-response', 'backup-lost-response', 'backup-active', 'restore-active',
                  'volume-active', 'volume-restore-active', 'volume-unclassified', 'operations-unreadable',
                  'helper-owner', 'helper-uid', 'deployment-owner', 'deployment-spec',
                  'namespace-owner', 'delete-failed')
        for fault in faults:
            with self.subTest(fault=fault):
                api = API()
                original = api.kube
                failed = False
                def kube(c, *args, original=original, api=api, fault=fault, **kwargs):
                    nonlocal failed
                    if (args[0] == 'create' and fault in {'helper-lost-response', 'backup-lost-response'}
                            and json.loads(kwargs['data'])['kind'] == ('Pod' if fault == 'helper-lost-response' else 'Backup')):
                        original(c, *args, **kwargs)
                        raise ValueError('injected primary failure')
                    if args[0] == 'exec' and fault not in {'helper-lost-response', 'backup-lost-response'}:
                        failed = True
                        if fault == 'helper-owner':
                            api.pods[0]['metadata']['labels'][b.OWNER] = 'foreign'
                        if fault == 'helper-uid':
                            api.pods[0]['metadata']['uid'] = 'replacement'
                        if fault == 'deployment-owner':
                            api.d['metadata']['labels'][b.OWNER] = 'foreign'
                        if fault == 'deployment-spec':
                            api.d['spec']['changed'] = True
                        raise ValueError('injected primary failure')
                    if args[0] == 'delete' and fault == 'delete-failed':
                        raise ValueError('private cleanup diagnostic')
                    if args[0] == 'get':
                        active_kind = {'backup-active': 'backups.velero.io', 'restore-active': 'restores.velero.io',
                                       'volume-active': 'podvolumebackups.velero.io', 'volume-restore-active': 'podvolumerestores.velero.io',
                                       'volume-unclassified': 'podvolumebackups.velero.io'}.get(fault)
                        if failed and args[1] == active_kind and fault == 'volume-unclassified':
                            return json.dumps({'items': [{'spec': {}, 'status': {'phase': 'InProgress'}}]})
                        if failed and args[1] == active_kind:
                            return json.dumps({'items': [{'spec': {'includedNamespaces': ['test'], 'pod': {'namespace': 'test'}}, 'status': {'phase': 'InProgress'}}]})
                        if failed and fault == 'operations-unreadable' and args[1] == 'restores.velero.io':
                            raise ValueError('unreadable')
                        if failed and fault == 'namespace-owner' and args[1] == 'namespace':
                            return json.dumps({'metadata': {'labels': {b.OWNER: 'foreign'}}})
                        if args[1] in {'restores.velero.io', 'podvolumerestores.velero.io'} or (args[1] == 'podvolumebackups.velero.io' and api.backup is None):
                            return json.dumps({'items': []})
                    return original(c, *args, **kwargs)
                api.kube = kube
                output = io.StringIO()
                with patch.object(b, 'confirm'), redirect_stdout(output), self.assertRaisesRegex(ValueError, 'injected primary failure'):
                    b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', True)
                self.assertEqual(api.d['spec']['replicas'], 0)
                self.assertEqual(len(api.pods), 1)
                self.assertIn('requires attention', output.getvalue())
                self.assertNotIn('restored original replicas', output.getvalue())
                self.assertNotIn('private cleanup diagnostic', output.getvalue())
                self.assertEqual(sum(args[0] == 'patch' for _, args, _ in api.writes), 1)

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
                self.assertIn('Any interrupted capture is unverified.', output.getvalue())
                if boundary.startswith('backup-'):
                    self.assertIn('Inspect Backup ', output.getvalue())
                    self.assertIn('kubectl --context ctx --namespace velero describe backups.velero.io '+
                                  api.backup['metadata']['name'], output.getvalue())
                    for action in ('logs', 'describe'):
                        self.assertIn('velero backup '+action+' '+api.backup['metadata']['name']+
                                      ' --kubecontext ctx --namespace velero', output.getvalue())
                else:
                    self.assertNotIn('velero backup logs', output.getvalue())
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
