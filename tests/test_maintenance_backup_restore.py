"""Synthetic archives only; no cluster or private configuration access."""
import copy
import io
import json
import sys
import tarfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import maintenance_backup_restore as r


def archive(entries):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:gz') as tar:
        for name, value in entries:
            info = tarfile.TarInfo(name)
            if isinstance(value, dict):
                value = json.dumps(value).encode()
            info.size = len(value)
            tar.addfile(info, io.BytesIO(value))
    return out.getvalue()


class ConfigurationTests(unittest.TestCase):
    def test_online_restore_notice_never_promises_source_fidelity(self):
        evidence = {'capture_mode': 'online', 'consistency': 'best-effort',
                    'omitted_entries': 0, 'changed_entries': 0}
        notice = r.capture_notice(evidence)
        self.assertIn('dirty/unverified', notice)
        self.assertIn('omitted entries=0', notice)
        self.assertIn('changed entries=0', notice)
        self.assertIn('not establish full source fidelity', notice)
        self.assertEqual(r.capture_notice({}), '')

    def test_https_convergence_retry_is_bounded(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        app = SimpleNamespace(probe_https=Mock(side_effect=[ValueError('not ready'), None]))
        with patch.object(r.time, 'sleep') as sleep:
            r.wait_https(app, {})
        self.assertEqual(app.probe_https.call_count, 2)
        sleep.assert_called_once_with(2)
        app.probe_https.side_effect = ValueError('failed')
        app.probe_https.reset_mock()
        with patch.object(r.time, 'sleep'), self.assertRaises(ValueError):
            r.wait_https(app, {})
        self.assertEqual(app.probe_https.call_count, 6)

    def test_only_exact_missing_archived_pv_warning_is_accepted(self):
        obj = {('persistentvolumeclaims', 'home'): {'spec': {'volumeName': 'pv-original'}}}
        restored = {'metadata': {'name': 'restore'}, 'status': {'warnings': 1}}
        result = {'errors': {}, 'warnings': {'cluster': [
            'stat /tmp/generated/resources/persistentvolumes/cluster/pv-original.json: no such file or directory']}}
        with patch.object(r, 'download_archive', return_value=json.dumps(result).encode()):
            r.verify_restore_warnings(None, {}, restored, obj)
        result['warnings']['cluster'].append('unexpected')
        with patch.object(r, 'download_archive', return_value=json.dumps(result).encode()), self.assertRaises(ValueError):
            r.verify_restore_warnings(None, {}, restored, obj)

    def test_restore_clears_obsolete_pv_binding_before_dynamic_provisioning(self):
        modifier = r.restore_modifiers({'namespace': 'test', 'installation_id': 'id'}, 'velero', 'modifier')
        rules = json.loads(modifier['data']['modifiers.json'])['resourceModifierRules']
        pvc = next(rule for rule in rules if rule['conditions']['groupResource'] == 'persistentvolumeclaims')
        update = json.loads(pvc['mergePatches'][0]['patchData'])
        self.assertIsNone(update['spec']['volumeName'])
        self.assertIsNone(update['metadata']['annotations']['pv.kubernetes.io/bind-completed'])
        self.assertIsNone(update['metadata']['annotations']['volume.kubernetes.io/selected-node'])

    def test_pvc_contract_ignores_only_server_status_updates(self):
        claim = {'metadata': {'uid': 'u', 'resourceVersion': '1', 'labels': {'owned': 'yes'}},
                 'spec': {'volumeName': 'pv'}, 'status': {'phase': 'Bound'}}
        updated = copy.deepcopy(claim)
        updated['metadata']['resourceVersion'] = '2'
        updated['metadata']['managedFields'] = [{'subresource': 'status'}]
        updated['status']['conditions'] = [{'type': 'Unused'}]
        self.assertEqual(r.claim_contract(claim), r.claim_contract(updated))
        updated['spec']['volumeName'] = 'other'
        self.assertNotEqual(r.claim_contract(claim), r.claim_contract(updated))

    def test_inventory_excludes_virtual_metrics_not_persistent_objects(self):
        class Target:
            def call(self, *args):
                if args[0] == 'api-resources':
                    return 'pods\npods.metrics.k8s.io\n'
                if args[1] == 'pods.metrics.k8s.io':
                    raise AssertionError('Virtual metrics must not enter restore inventory')
                return '[{"name":"gateway","uid":"u","resourceVersion":"1"}]'
        self.assertEqual(set(r.metadata_inventory(Target())), {('pods', 'gateway')})

    def test_managed_configmap_files_at_capture_and_restore(self):
        import installer as app
        import maintenance_backup as backup
        import reconcile
        from test_ms1 import CONFIG

        c = app.validate(dict(CONFIG, ansible_bootstrap='enabled', ssh_keygen='enabled'))
        for render in (app.render, app.revision_objects):
            expected = render(c)
            live = {(o['kind'], o['metadata']['name']): copy.deepcopy(o) for o in expected}
            pod = live['Deployment', 'gateway']['spec']['template']['spec']
            volumes = [v for v in pod['volumes'] if 'configMap' in v]
            self.assertEqual({v['name'] for v in volumes}, {'policy', 'ansible-bootstrap', 'ssh-bootstrap'})
            for volume in volumes:
                volume['configMap'].update(defaultMode=0o644, optional=False)
            archive = {(resource, name): obj for (kind, name), obj in live.items()
                       for resource, (_, resource_kind) in r.RESOURCES.items() if kind == resource_kind}

            def kube(config, action, kind, name, *args):
                self.assertEqual(action, 'get')
                return json.dumps(live[kind, name])

            with (patch.object(app, 'lookup', return_value='gateway-policy'),
                  patch.object(app, 'deployment_spec', return_value=pod),
                  patch.object(app, 'kube', side_effect=kube),
                  patch.object(reconcile, 'baseline', return_value=(dict(c), 'gateway-basic', expected))):
                self.assertEqual(backup.capture_configuration(app, c), c)
                self.assertEqual(r.verify_config_objects(app, c, archive)[0], c)
                # The ConfigMap can be intact while the init container sees only the templates.
                ansible = next(v['configMap'] for v in volumes if v['name'] == 'ansible-bootstrap')
                data = live['ConfigMap', ansible['name']]['data']
                self.assertIn('ansible_bootstrap.py', data)
                self.assertIn('templates.json', data)
                with patch.dict(ansible, items=[{'key': 'templates.json', 'path': 'templates.json'}]):
                    with self.assertRaisesRegex(app.InputError, 'configuration drift'):
                        backup.capture_configuration(app, c)
                    with self.assertRaisesRegex(ValueError, 'recorded configuration'):
                        r.verify_config_objects(app, c, archive)

                for volume in volumes:
                    source = volume['configMap']
                    config = live['ConfigMap', source['name']]
                    mount = next(m for m in pod['containers'][0]['volumeMounts'] if m['name'] == volume['name'])
                    init_mount = next(m for m in pod['initContainers'][0]['volumeMounts'] if m['name'] == volume['name'])
                    for target, change in [(config, {'binaryData': {'extra': 'YQ=='}}),
                                           (config['data'], {'unexpected': 'extra'}),
                                           (source, {'items': [{'key': 'one', 'path': 'one'}]}),
                                           (source, {'optional': True}), (source, {'defaultMode': 0}),
                                           (mount, {'subPath': 'one'}), (init_mount, {'subPathExpr': 'one'})]:
                        with self.subTest(renderer=render.__name__, volume=volume['name'], field=next(iter(change))), \
                                patch.dict(target, change):
                            with self.assertRaises(app.InputError):
                                backup.capture_configuration(app, c)
                            with self.assertRaises(ValueError):
                                r.verify_config_objects(app, c, archive)

    def test_capture_normalizes_only_omitted_literal_env_values(self):
        from types import SimpleNamespace

        import installer
        import maintenance_backup as b
        import reconcile
        desired = {'kind': 'Deployment', 'metadata': {'name': 'gateway'}, 'spec': {
            'replicas': 1, 'template': {'spec': {'containers': [{'env': [{'name': 'EMPTY', 'value': ''}]}]}}}}
        live = copy.deepcopy(desired)
        live['spec']['template']['spec']['containers'][0]['env'][0].pop('value')
        app = SimpleNamespace(lookup=lambda *args: 'policy', deployment_spec=lambda *args: {},
                              reviewed_feature_baseline=lambda old, objs, actual: objs,
                              kube=lambda *args: json.dumps(live), contains=installer.contains, InputError=ValueError)
        with patch.object(reconcile, 'baseline', return_value=({'namespace': 'test'}, 'secret', [desired])):
            self.assertEqual(b.capture_configuration(app, {'namespace': 'test'}), {'namespace': 'test'})
            live['spec']['template']['spec']['containers'][0]['env'][0]['valueFrom'] = {'secretKeyRef': {'name': 'secret', 'key': 'key'}}
            with self.assertRaises(ValueError):
                b.capture_configuration(app, {'namespace': 'test'})

    def test_real_renderer_roundtrip_legacy_and_revisioned_both_auth_modes(self):
        import installer as app
        from test_ms1 import CONFIG
        for revision in (False, True):
            for oidc in (False, True):
                c = dict(CONFIG)
                if oidc:
                    c.pop('username')
                    c.update(mode='oidc', issuer='https://id.example.test', client_id='hermes')
                c = app.validate(c)
                rendered = app.revision_objects(c, 'gateway-basic') if revision else app.render(c)
                objects = {}
                for obj in rendered:
                    resource = 'namespaces' if obj['kind'] == 'Namespace' else next(k for k, v in r.RESOURCES.items() if v[1] == obj['kind'])
                    objects[(resource, obj['metadata']['name'])] = copy.deepcopy(obj)
                for container in objects[('deployments.apps', 'gateway')]['spec']['template']['spec']['containers']:
                    for entry in container.get('env', []):
                        if entry.get('value') == '':
                            entry.pop('value')
                with self.subTest(revision=revision, oidc=oidc):
                    saved, _ = r.verify_config_objects(app, c, objects)
                    self.assertEqual(saved, c)
                    objects[('deployments.apps', 'gateway')]['spec']['template']['spec']['containers'][0]['image'] = 'wrong'
                    with self.assertRaises(ValueError):
                        r.verify_config_objects(app, c, objects)
    def test_capture_accepts_intentionally_stopped_gateway_without_readiness_claim(self):
        from types import SimpleNamespace

        import maintenance_backup as b
        import reconcile
        desired = {'kind': 'Deployment', 'metadata': {'name': 'gateway'}, 'spec': {'replicas': 1, 'template': {'spec': {'containers': []}}}}
        live = copy.deepcopy(desired)
        live['spec']['replicas'] = 0
        app = SimpleNamespace(lookup=lambda *args: 'gateway-policy', deployment_spec=lambda *args: {'containers': []},
                              reviewed_feature_baseline=lambda old, objs, actual: objs,
                              kube=lambda *args: json.dumps(live), contains=lambda actual, expected: actual['spec']['template'] == expected['spec']['template'],
                              InputError=ValueError)
        with patch.object(reconcile, 'baseline', return_value=({'namespace': 'test'}, 'secret', [desired])):
            self.assertEqual(b.capture_configuration(app, {'namespace': 'test'}), {'namespace': 'test'})


class DownloadTests(unittest.TestCase):
    def test_https_origin_is_pinned_and_signed_url_not_logged(self):
        class Fake:
            c: ClassVar[dict] = {'namespace': 'velero'}
            url = 'https://storage.example/backup?signature=do-not-log'
            def create(self, body):
                self.assertion = body['spec']['target']
                return {'metadata': {'uid': 'request'}}
            def get(self, kind, name):
                if kind == 'backupstoragelocations.velero.io':
                    return {'spec': {'config': {'publicUrl': 'https://storage.example'}}, 'status': {'phase': 'Available'}}
                return {'metadata': {'uid': 'request'}, 'status': {'phase': 'Processed', 'downloadURL': self.url}}
        fake = Fake()
        backup = {'metadata': {'name': 'backup'}, 'spec': {'storageLocation': 'rustfs'}}
        for url in ('http://storage.example/b', 'https://other.example/b', 'file:///secret'):
            fake.url = url
            with self.subTest(url=url), patch.object(r.urllib.request, 'build_opener') as opener, self.assertRaises(ValueError):
                r.download_archive(fake, backup)
            opener.assert_not_called()
        fake.url = 'https://storage.example/backup?signature=do-not-log'
        with patch.object(r.urllib.request, 'build_opener') as opener:
            opener.return_value.open.return_value = io.BytesIO(b'archive')
            self.assertEqual(r.download_archive(fake, backup), b'archive')
        self.assertEqual(fake.assertion, {'kind': 'BackupContents', 'name': 'backup'})


class StorageTests(unittest.TestCase):
    def test_pv_reclaim_and_claim_uid_are_verified(self):
        c = {'namespace': 'test', 'storage_class': 'local-path'}
        claim = {'metadata': {'uid': 'claim', 'name': 'home'}, 'spec': {'volumeName': 'pv', 'storageClassName': 'local-path'}, 'status': {'phase': 'Bound'}}
        pv = {'metadata': {'uid': 'pv-uid'}, 'spec': {'persistentVolumeReclaimPolicy': 'Delete', 'storageClassName': 'local-path',
              'claimRef': {'uid': 'claim', 'name': 'home', 'namespace': 'test'}}}
        r.validate_claim_binding(c, claim, pv)
        for field, value in (('persistentVolumeReclaimPolicy', 'Retain'), ('claimRef', {'uid': 'foreign'})):
            bad = copy.deepcopy(pv)
            bad['spec'][field] = value
            with self.assertRaises(ValueError):
                r.validate_claim_binding(c, claim, bad)


class ExecutionTests(unittest.TestCase):
    def run_fixture(self, fail=None, original_replicas=1, online=False, token=False, native=False):
        import maintenance_backup as b
        c, backup, objects, pvbs = PlanTests().fixture()
        if online:
            from test_maintenance_backup_online import online_fixture
            c, backup, objects, pvbs = online_fixture(recorded=True)
        backup['metadata'].update(name='backup', labels={r.OWNER: 'id'})
        backup['metadata']['annotations'].update({'hermes-setup.io/namespace': 'test', 'hermes-setup.io/context': 'ctx'})
        backup['spec'] = {'includedNamespaces': ['test']}
        backup['status'] = {'phase': 'Completed'}
        backup['metadata']['annotations']['hermes-setup.io/replicas'] = str(original_replicas)
        if token or native:
            from test_ms1 import CONFIG, app as renderer
            from test_session_policy import OIDC
            c = dict(CONFIG if native else OIDC, context='ctx', skills_write_approval=True)
            if token:
                c['session_token_auth'] = True
            if native:
                objects['secrets', 'gateway-basic'] = renderer.resource(c, 'Secret', 'gateway-basic')
                objects['secrets', 'gateway-basic']['metadata']['uid'] = 'old-basic'
            backup['metadata']['labels'][r.OWNER] = c['installation_id']
            for obj in renderer.revision_objects(c, session_token_secret=('gateway-session-token-' + 'a'*24 if token else None)):
                if obj['kind'] == 'Namespace':
                    continue
                key = next(k for k, v in r.RESOURCES.items() if v[1] == obj['kind']), obj['metadata']['name']
                obj['metadata']['uid'] = objects[key]['metadata']['uid'] if key in objects else 'old-' + key[0]
                objects[key] = obj
            if online:
                gateway = objects['pods', 'gateway-865b6c549c-g2lnk']
                template = objects['deployments.apps', 'gateway']['spec']['template']
                gateway['spec'] = copy.deepcopy(template['spec'])
                gateway['metadata']['labels'].update(template['metadata']['labels'])
            for obj in objects.values():
                obj['metadata']['labels'][r.OWNER] = c['installation_id']
            ann = backup['metadata']['annotations']
            ann[b.PREFIX+'config'] = json.dumps(c)
            ann[b.PREFIX+'inventory'] = json.dumps([dict(resource=k, name=n, uid=v['metadata']['uid'])
                                                     for (k, n), v in objects.items()])
        plan = r.validate_inventory(c, backup, objects, pvbs)
        if token or native:
            r.prepare_configuration(renderer, plan, objects)
        else:
            plan['expected'] = [{'kind': 'Namespace', 'metadata': {'annotations': {'hermes-setup-config': 'fingerprint'}}}]
        namespace = {'metadata': {'name': 'test', 'uid': 'ns', 'resourceVersion': '1', 'labels': {r.OWNER: c['installation_id']}}}
        live = copy.deepcopy(objects)
        for resource, kind in (('services', 'Service'), ('endpoints', 'Endpoints')):
            live[(resource, 'gateway')] = {'kind': kind, 'metadata': {
                'name': 'gateway', 'uid': resource+'-uid', 'labels': {r.OWNER: c['installation_id']}}}
        live.pop(('pods', 'capture'))
        live[('deployments.apps', 'gateway')]['spec']['replicas'] = 1
        for obj in live.values():
            obj['metadata']['resourceVersion'] = '1'
        before = {k: copy.deepcopy(o['metadata']) for k, o in live.items()}
        calls = []
        class App:
            InputError = ValueError
            if token or native:
                contains = staticmethod(renderer.contains)
            saved: ClassVar[dict] = dict(c)
            def load(self, path):
                return self.saved
            def save_image_selection(self, path, previous, saved):
                calls.append('save')
                if fail == 'save':
                    raise ValueError('injected save')
                self.saved = saved
            def probe_https(self, saved):
                calls.append('health')
                if fail == 'health':
                    raise ValueError('injected health')
            def verify_release(self, saved, expected):
                calls.append('verify')
                if fail == 'verify':
                    raise ValueError('injected verify')
        app = App()
        class Target:
            def __init__(self):
                self.c = c
                self.app = app
            def create(self, body):
                calls.append('create-'+body['kind'])
                if fail == 'create-'+body['kind']:
                    raise ValueError('injected create')
                obj = copy.deepcopy(body)
                if fail == 'policy-drift' and body['kind'] == 'ConfigMap' and 'release.json' in body['data']:
                    obj['data']['config.yaml'] += ' '
                if fail == 'template-drift' and body['kind'] == 'Deployment':
                    obj['spec']['template']['spec']['containers'][0]['envFrom'] = [{'secretRef': {'name': 'unexpected'}}]
                if (token or native) and body['kind'] == 'Deployment':
                    assert body['spec']['replicas'] == 0
                    assert 'session-token' not in json.dumps(body)
                    assert ('configmaps', plan['expected'][1]['metadata']['name']) in live
                obj['metadata'].update(uid='new-'+body['metadata']['name'], resourceVersion='1')
                kind = 'configmaps' if body['kind'] == 'ConfigMap' else 'deployments.apps'
                live[(kind, body['metadata']['name'])] = obj
                return copy.deepcopy(obj)
            def get(self, kind, name=None, **kw):
                if kind == 'namespace':
                    return namespace
                if kind in {'pods', 'persistentvolumeclaims'} and name is None:
                    return {'items': [copy.deepcopy(o) for k, o in live.items() if k[0] == kind]}
                kind = {'deployment': 'deployments.apps', 'pod': 'pods', 'configmap': 'configmaps'}.get(kind, kind)
                return copy.deepcopy(live.get((kind, name)))
            def call(self, *args, **kw):
                calls.append(args[0])
                return ''
        target = Target()
        class Velero:
            c: ClassVar[dict] = {'namespace': 'velero'}
            def __init__(self):
                self.app = app
                self.restored = None
                self.policy = None
            def get(self, kind, name=None, **kw):
                if kind == 'backups.velero.io':
                    return copy.deepcopy(backup) if name else {'items': [backup]}
                if kind == 'podvolumebackups.velero.io':
                    return {'items': pvbs}
                if kind == 'podvolumerestores.velero.io':
                    data = [{'metadata': {'labels': {'velero.io/restore-uid': 'restore-uid'}},
                             'spec': {'pod': {'name': 'capture', 'uid': 'fresh-capture', 'namespace': 'test'}, 'volume': 'payload', 'snapshotID': 'snapshot'},
                             'status': {'phase': 'Completed'}}]
                    if fail == 'volume':
                        data[0]['status']['phase'] = 'Failed'
                    return {'items': data}
                return {'items': []}
            def create(self, body):
                calls.append('velero-'+body['kind'])
                if fail == 'velero-'+body['kind']:
                    raise ValueError('injected velero create')
                if body['kind'] == 'ConfigMap' and 'policy.json' in body['data']:
                    self.policy = json.loads(body['data']['policy.json'])
                if body['kind'] == 'Restore':
                    if native:
                        assert 'secrets' not in body['spec']['includedResources']
                    if online:
                        assert body['spec'].get('resourcePolicy'), 'Online Restore must select only validated resource names'
                    self.restored = copy.deepcopy(body)
                    self.restored['metadata']['uid'] = 'restore-uid'
                    for key, original in objects.items():
                        if key[0] == 'deployments.apps':
                            continue
                        if self.policy and fail != 'ignore-policy':
                            rules = self.policy['namespacedFilterPolicies'][0]['resourceFilters']
                            if not any(key[0] in rule['kinds'] and key[1] in rule['names'] for rule in rules):
                                continue
                        obj = copy.deepcopy(original)
                        obj['metadata'].update(uid='fresh-'+key[1], resourceVersion='1')
                        obj['metadata']['labels']['velero.io/restore-name'] = body['metadata']['name']
                        if key[0] == 'pods':
                            gate = body['spec']['hooks']['resources'][0]['postHooks'][0]['init']['initContainers'][0]
                            obj['spec']['initContainers'] = [{'name': 'restore-wait'}, gate]
                            obj['status'] = {'initContainerStatuses': [{'name': r.GATE, 'state': {'running': {}}}]}
                        else:
                            obj['status'] = {'phase': 'Bound'}
                        live[key] = obj
                    return self.restored
                return body
            def wait(self, *args):
                if fail == 'wait':
                    raise ValueError('injected wait')
                return dict(self.restored, status={'phase': 'Completed', 'errors': 0, 'warnings': 0, 'progress': {'itemsRestored': 2, 'totalItems': 2}})
        def inventory(target):
            return {k: copy.deepcopy(o['metadata']) for k, o in live.items()}
        def metadata(target, kind, name):
            obj = live.get((kind, name))
            return copy.deepcopy(obj['metadata']) if obj else None
        def remove(target, kind, meta):
            if kind == 'endpoints':
                self.assertNotIn(('services', 'gateway'), live,
                                 'Service would recreate endpoints during deletion')
            calls.append('delete-'+kind)
            if fail == 'delete-'+kind:
                raise ValueError('injected delete')
            self.assertEqual(live[(kind, meta['name'])]['metadata']['uid'], meta['uid'])
            del live[(kind, meta['name'])]
        def scale(target, previous, replicas):
            if native and replicas:
                assert 'new-login' in calls and 'save' in calls
            if token or native:
                assert not app.saved.get('session_token_auth')
                assert 'session-token' not in json.dumps(previous)
            calls.append('scale-'+str(replicas))
            live[('deployments.apps', 'gateway')]['spec']['replicas'] = replicas
            if fail == 'scale' and replicas:
                raise ValueError('response lost after accepted scale')
            return copy.deepcopy(live[('deployments.apps', 'gateway')])
        def verify_payload(*args):
            calls.append('payload-verify')
            if fail == 'payload':
                raise ValueError('injected payload corruption')
            return {'verified': True}
        error = None
        def provision(*args):
            self.assertNotIn(('secrets', 'gateway-basic'), live)
            calls.append('new-login')
            return 'synthetic-only', 'uid|rv'
        def authenticate(*args):
            calls.append('authenticate')
            if fail == 'login':
                raise ValueError('synthetic-only')
        output = io.StringIO()
        with patch.object(r.credentials, 'restore_preflight'), \
             patch.object(r.credentials, 'create_recovery_secret', side_effect=provision), \
             patch.object(r.credentials, 'verify_recovery_secret'), \
             patch.object(r.credentials, 'verify_authentication', side_effect=authenticate), \
             patch.object(b, 'run_payload', side_effect=verify_payload), patch.object(b, 'capture_configuration', side_effect=lambda app, c: dict(c)), \
             patch.object(b, 'Client', return_value=target), patch.object(b, 'scale', side_effect=scale), \
             patch.object(r, 'metadata_inventory', side_effect=inventory), patch.object(r, 'get_metadata', side_effect=metadata), \
             patch.object(r, 'remove_exact', side_effect=remove), patch.object(r, 'config_path_ready'), redirect_stdout(output):
            try:
                self.assertEqual(r.execute_clean(Velero(), c, backup, plan, objects, before, namespace, 'synthetic'), 0)
            except ValueError as exc:
                error = exc
        self.assertEqual(output.getvalue().count('synthetic-only'), int(native and error is None))
        self.assertNotIn('synthetic-only', str(error))
        return calls, live, error

    def test_native_credentials_issued_once_after_restore(self):
        for token in (False, True):
            for replicas in (0, 1):
                with self.subTest(token=token, replicas=replicas):
                    calls, live, error = self.run_fixture(native=True, token=token, original_replicas=replicas)
                    self.assertIsNone(error)
                    self.assertEqual(calls.count('authenticate'), replicas)
                    self.assertLess(calls.index('new-login'), calls.index('create-Deployment'))
                    self.assertNotIn('synthetic-only', repr(live))

    def test_native_login_failure_stops_and_withholds(self):
        calls, live, error = self.run_fixture(native=True, fail='login')
        self.assertIsNotNone(error)
        self.assertIn(('configmaps', 'hermes-clean-restore-lock'), live)
        self.assertEqual(calls[-1], 'scale-0')

    def test_online_restore_filters_app_pod_before_payload_execution(self):
        calls, live, error = self.run_fixture(online=True)
        self.assertIsNone(error)
        self.assertIn('payload-verify', calls)
        self.assertNotIn(('pods', 'gateway-865b6c549c-g2lnk'), live)
        calls, live, error = self.run_fixture(online=True, fail='ignore-policy')
        self.assertIsNotNone(error)
        self.assertNotIn('payload-verify', calls)
        self.assertNotIn('scale-1', calls)
        self.assertIn(('configmaps', 'hermes-clean-restore-lock'), live)

    def test_no_token_on_first_start_or_stopped_restore(self):
        for replicas, online in ((0, False), (1, False), (1, True)):
            calls, live, error = self.run_fixture(original_replicas=replicas, online=online, token=True)
            self.assertIsNone(error)
            self.assertLess(calls.index('save'), calls.index('scale-'+str(replicas)))
            self.assertNotIn('session-token', json.dumps(live['deployments.apps', 'gateway']))

    def test_token_recovery_drift_prevents_start(self):
        for fault in ('policy-drift', 'template-drift', 'save'):
            with self.subTest(fault=fault):
                calls, live, error = self.run_fixture(fail=fault, token=True)
                self.assertIsNotNone(error)
                self.assertNotIn('scale-1', calls)
                self.assertIn(('configmaps', 'hermes-clean-restore-lock'), live)

    def test_original_zero_is_preserved_without_readiness_or_health_claim(self):
        calls, live, error = self.run_fixture(original_replicas=0)
        self.assertIsNone(error)
        self.assertNotIn('health', calls)
        self.assertNotIn('verify', calls)
        self.assertEqual(live[('deployments.apps', 'gateway')]['spec']['replicas'], 0)

    def test_complete_ordered_replacement(self):
        calls, live, error = self.run_fixture()
        self.assertIsNone(error)
        self.assertLess(calls.index('delete-persistentvolumeclaims'), calls.index('velero-Restore'))
        self.assertLess(calls.index('delete-pods'), calls.index('create-Deployment'))
        self.assertLess(calls.index('payload-verify'), calls.index('delete-pods'))
        self.assertLess(calls.index('save'), calls.index('scale-1'))
        self.assertNotIn(('configmaps', 'hermes-clean-restore-lock'), live)
        self.assertEqual(live[('deployments.apps', 'gateway')]['spec']['replicas'], 1)

    def test_failures_never_automatically_resume_incomplete_data(self):
        for fault in ('delete-deployments.apps', 'delete-persistentvolumeclaims', 'velero-ConfigMap',
                      'velero-Restore', 'wait', 'volume', 'payload', 'delete-pods', 'create-Deployment', 'save', 'health', 'verify', 'scale'):
            with self.subTest(fault=fault):
                _calls, live, error = self.run_fixture(fault)
                self.assertIsNotNone(error)
                self.assertIn(('configmaps', 'hermes-clean-restore-lock'), live)
                if fault != 'delete-deployments.apps':
                    self.assertEqual(live.get(('deployments.apps', 'gateway'), {}).get('spec', {}).get('replicas', 0), 0)


class RestoreEvidenceTests(unittest.TestCase):
    def test_resources_must_be_new_owned_and_created_by_this_restore(self):
        expected = {('secrets', 'login'): {'metadata': {'uid': 'old-secret'}}}
        meta = {'uid': 'new-secret', 'labels': {r.OWNER: 'id', 'velero.io/restore-name': 'operation'}}
        r.verify_restored_resources(expected, {('secrets', 'login'): meta}, 'operation', 'id', {})
        for change in ({'uid': 'old-secret'}, {'labels': {r.OWNER: 'id'}}, {'labels': {r.OWNER: 'other', 'velero.io/restore-name': 'operation'}}):
            with self.assertRaises(ValueError):
                r.verify_restored_resources(expected, {('secrets', 'login'): dict(meta, **change)}, 'operation', 'id', {})

    def test_exact_restore_uid_pod_uid_volume_snapshot_and_claim(self):
        plan = {'snapshots': {('capture', 'payload'): 'snap'}}
        pods = {'capture': {'metadata': {'uid': 'new-pod'}}}
        pvr = {'metadata': {'labels': {'velero.io/restore-uid': 'restore-uid'}},
               'spec': {'pod': {'name': 'capture', 'uid': 'new-pod', 'namespace': 'test'},
                        'volume': 'payload', 'snapshotID': 'snap'}, 'status': {'phase': 'Completed'}}
        r.verify_restored_volumes(plan, 'restore-uid', pods, [pvr], 'test')
        for field in ('uid', 'namespace'):
            bad = json.loads(json.dumps(pvr))
            bad['spec']['pod'][field] = 'foreign'
            with self.assertRaises(ValueError):
                r.verify_restored_volumes(plan, 'restore-uid', pods, [bad], 'test')
        with self.assertRaises(ValueError):
            r.verify_restored_volumes(plan, 'restore-uid', pods, [pvr, pvr], 'test')


class BoundaryTests(unittest.TestCase):
    def test_extra_claim_is_never_in_deletion_boundary(self):
        owned = {'name': 'gateway', 'uid': 'd', 'labels': {r.OWNER: 'id'}}
        for extra in ({('persistentvolumeclaims', 'extra-data'): dict(owned, name='extra-data', uid='extra-uid')},):
            metadata = {('deployments.apps', 'gateway'): owned, **extra}
            with self.assertRaisesRegex(ValueError, 'single-home'):
                r.check_boundary(metadata, 'id')

    def test_namespace_inventory_blocks_foreign_and_unknown_workloads(self):
        owned = {'name': 'gateway', 'uid': 'd', 'resourceVersion': '1',
                 'namespace': 'test', 'labels': {'hermes-setup-id': 'id'}}
        self.assertEqual(r.check_boundary({('deployments.apps', 'gateway'): owned}, 'id'), {('deployments.apps', 'gateway'): owned})
        for extra in ({('jobs.batch', 'writer'): dict(owned, name='writer')},
                      {('configmaps', 'foreign'): dict(owned, name='foreign', labels={})}):
            with self.assertRaises(ValueError):
                r.check_boundary({('deployments.apps', 'gateway'): owned, **extra}, 'id')

    def test_conflicting_owner_label_cannot_be_adopted_via_owner_reference(self):
        deployment = {'name': 'gateway', 'uid': 'd', 'labels': {r.OWNER: 'id'}}
        pod = {'name': 'foreign', 'uid': 'p', 'labels': {r.OWNER: 'other'},
               'ownerReferences': [{'uid': 'd', 'controller': True}]}
        with self.assertRaises(ValueError):
            r.check_boundary({('deployments.apps', 'gateway'): deployment, ('pods', 'foreign'): pod}, 'id')

    def test_delete_path_whitelist_and_uid_version_preconditions(self):
        body, path = r.deletion_request('deployments.apps', {'name': 'gateway',
            'namespace': 'test', 'uid': 'uid', 'resourceVersion': '7'}, 'test')
        self.assertEqual(path, '/apis/apps/v1/namespaces/test/deployments/gateway')
        self.assertEqual(body['preconditions'], {'uid': 'uid', 'resourceVersion': '7'})
        for resource in ('namespaces', 'persistentvolumes', 'jobs.batch'):
            with self.assertRaises(ValueError):
                r.deletion_request(resource, {}, 'test')


class PlanTests(unittest.TestCase):
    def fixture(self):
        c = {'namespace': 'test', 'context': 'ctx', 'installation_id': 'id',
             'image': 'image', 'storage_class': 'local-path', 'storage_size': '10Gi'}
        def obj(kind, name, uid, spec):
            return {'kind': kind, 'apiVersion': 'v1', 'metadata': {
                'name': name, 'namespace': 'test', 'uid': uid,
                'labels': {'hermes-setup-id': 'id'}}, 'spec': spec}
        claim = obj('PersistentVolumeClaim', 'home', 'claim', {'storageClassName': 'local-path'})
        pod = obj('Pod', 'capture', 'pod', {'volumes': [{'name': 'home', 'persistentVolumeClaim': {'claimName': 'home'}}, {'name': 'payload', 'emptyDir': {'sizeLimit': '10Gi'}}],
                                          'containers': [{'name': 'hold'}]})
        dep = obj('Deployment', 'gateway', 'deployment', {'replicas': 0})
        objects = {('pods', 'capture'): pod, ('persistentvolumeclaims', 'home'): claim,
                   ('deployments.apps', 'gateway'): dep}
        volumes = [{'pod_uid': 'pod', 'pod': 'capture', 'volume': 'payload', 'claim': 'home', 'claim_uid': 'claim'}]
        backup = {'metadata': {'uid': 'backup', 'annotations': {
            'hermes-setup.io/config': json.dumps(c), 'hermes-setup.io/format': 'single-home-tar-v1',
            'hermes-setup.io/payload': json.dumps({'format': 'single-home-tar-v1', 'archive_sha256': 'a'*64, 'archive_bytes': 10240, 'tree_sha256': 'b'*64, 'entries': 2, 'logical_bytes': 1}),
            'hermes-setup.io/replicas': '1', 'hermes-setup.io/volumes': json.dumps(volumes),
            'hermes-setup.io/inventory': json.dumps([{'resource': k[0], 'name': k[1], 'uid': v['metadata']['uid']} for k, v in objects.items()])}}}
        pvb = {'metadata': {'labels': {'velero.io/backup-uid': 'backup'}},
               'spec': {'pod': {'name': 'capture', 'namespace': 'test', 'uid': 'pod'}, 'volume': 'payload'},
               'status': {'phase': 'Completed', 'snapshotID': 'snapshot', 'progress': {'bytesDone': 10240, 'totalBytes': 10240}}}
        return c, backup, objects, [pvb]

    def test_cold_socket_provenance_matches_mode_and_restore_notice(self):
        c, backup, objects, pvbs = self.fixture()
        ann = backup['metadata']['annotations']
        value = json.loads(ann['hermes-setup.io/payload'])
        value.update(capture_mode='offline', consistency='cold-runtime-exclusions', omitted_entries=2, changed_entries=0)
        ann['hermes-setup.io/mode'] = 'offline'
        ann['hermes-setup.io/payload'] = json.dumps(value)
        self.assertEqual(r.validate_inventory(c, backup, objects, pvbs)['payload'], value)
        notice = r.capture_notice(value)
        self.assertIn('Unix sockets', notice)
        self.assertIn('2', notice)
        self.assertNotIn('dirty', notice)
        for change in ({'capture_mode': 'online'}, {'consistency': 'best-effort'}, {'changed_entries': 1},
                       {'changed_entries': False}, {'omitted_entries': True}, {'omitted_entries': -1}):
            ann['hermes-setup.io/payload'] = json.dumps(dict(value, **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                r.validate_inventory(c, backup, objects, pvbs)
        for field in ('capture_mode', 'consistency', 'omitted_entries', 'changed_entries'):
            bad = dict(value)
            bad.pop(field)
            ann['hermes-setup.io/payload'] = json.dumps(bad)
            with self.subTest(field=field), self.assertRaises(ValueError):
                r.validate_inventory(c, backup, objects, pvbs)
        ann['hermes-setup.io/payload'] = json.dumps(value)
        ann['hermes-setup.io/mode'] = 'online'
        with self.assertRaises(ValueError):
            r.validate_inventory(c, backup, objects, pvbs)

    def test_online_provenance_matches_mode_and_keeps_integrity_checks(self):
        c, backup, objects, pvbs = self.fixture()
        ann = backup['metadata']['annotations']
        value = json.loads(ann['hermes-setup.io/payload'])
        value.update(capture_mode='online', consistency='best-effort', omitted_entries=2, changed_entries=3)
        ann['hermes-setup.io/payload'] = json.dumps(value)
        ann['hermes-setup.io/mode'] = 'offline'
        with self.assertRaisesRegex(ValueError, 'provenance'):
            r.validate_inventory(c, backup, objects, pvbs)
        ann['hermes-setup.io/mode'] = 'online'
        self.assertEqual(r.validate_inventory(c, backup, objects, pvbs)['payload'], value)
        for field in ('capture_mode', 'consistency', 'omitted_entries', 'changed_entries'):
            bad = dict(value)
            bad.pop(field)
            ann['hermes-setup.io/payload'] = json.dumps(bad)
            with self.subTest(field=field), self.assertRaises(ValueError):
                r.validate_inventory(c, backup, objects, pvbs)
        ann['hermes-setup.io/payload'] = json.dumps(value)
        pvbs[0]['status']['progress']['bytesDone'] = 1
        with self.assertRaisesRegex(ValueError, 'payload bytes'):
            r.validate_inventory(c, backup, objects, pvbs)

    def test_incomplete_or_impossible_payload_evidence_refused(self):
        for change in ({'archive_bytes': 20*1024**3}, {'logical_bytes': 20*1024**3}):
            c, backup, objects, pvbs = self.fixture()
            pvbs[0]['status']['progress'] = {'bytesDone': 20*1024**3, 'totalBytes': 20*1024**3}
            value = json.loads(backup['metadata']['annotations']['hermes-setup.io/payload'])
            value.update(change)
            backup['metadata']['annotations']['hermes-setup.io/payload'] = json.dumps(value)
            with self.assertRaises(ValueError):
                r.validate_inventory(c, backup, objects, pvbs)

    def test_completed_but_skipped_payload_is_not_recoverable(self):
        c, backup, objects, pvbs = self.fixture()
        pvbs[0]['status']['progress'] = {'bytesDone': 0, 'totalBytes': 0}
        with self.assertRaisesRegex(ValueError, 'payload bytes'):
            r.validate_inventory(c, backup, objects, pvbs)

    def test_unknown_archive_formats_are_refused(self):
        for form in ('fsb-v1', 'fsb-v2', 'unknown'):
            c, backup, objects, pvbs = self.fixture()
            backup['metadata']['annotations']['hermes-setup.io/format'] = form
            with self.assertRaises(ValueError):
                r.validate_inventory(c, backup, objects, pvbs)

    def test_inventory_and_snapshot_identity_are_exact(self):
        c, backup, objects, pvbs = self.fixture()
        plan = r.validate_inventory(c, backup, objects, pvbs)
        self.assertEqual(plan['replicas'], 1)
        self.assertEqual(plan['snapshots'], {('capture', 'payload'): 'snapshot'})
        objects.pop(('persistentvolumeclaims', 'home'))
        with self.assertRaises(ValueError):
            r.validate_inventory(c, backup, objects, pvbs)

    def test_override_hooks_sidecars_and_wrong_claims_block(self):
        for mutation in ('hook', 'sidecar', 'pvc'):
            c, backup, objects, pvbs = self.fixture()
            pod = objects[('pods', 'capture')]
            if mutation == 'hook':
                pod['metadata']['annotations'] = {'init.hook.restore.velero.io/container-image': 'evil'}
            elif mutation == 'sidecar':
                pod['spec']['initContainers'] = [{'name': 'writer', 'restartPolicy': 'Always'}]
            else:
                pvbs[0]['metadata']['labels']['velero.io/pvc-uid'] = 'another'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                r.validate_inventory(c, backup, objects, pvbs)


class StagingTests(unittest.TestCase):
    def test_data_restore_is_gated_without_controllers_or_overlay(self):
        c = {'namespace': 'test', 'installation_id': 'id', 'image': 'image@sha256:'+'a'*64}
        body = r.data_restore(c, 'velero', 'restore-one', 'backup-one', 'modifiers')
        spec = body['spec']
        self.assertNotIn('deployments.apps', spec['includedResources'])
        self.assertNotIn('replicasets.apps', spec['includedResources'])
        self.assertFalse(spec['includeClusterResources'])
        self.assertEqual(spec['existingResourcePolicy'], 'none')
        gate = spec['hooks']['resources'][0]['postHooks'][0]['init']['initContainers'][0]
        self.assertEqual(gate['volumeMounts'], [{'name': 'home', 'mountPath': '/backup/home'}, {'name': 'payload', 'mountPath': '/backup/payload', 'readOnly': True}])
        self.assertNotIn('env', gate)
        self.assertIn('while True:', gate['command'][-1])
        self.assertNotIn('restartPolicy', gate)  # Not a sidecar init container.


class ArchiveTests(unittest.TestCase):
    def test_links_truncated_streams_and_expansion_limits_are_rejected(self):
        c = {'namespace': 'test', 'installation_id': 'id'}
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE):
            out = io.BytesIO()
            with tarfile.open(fileobj=out, mode='w:gz') as tar:
                info = tarfile.TarInfo('resources/pods/namespaces/test/link.json')
                info.type = kind
                info.linkname = '/private'
                tar.addfile(info)
            with self.assertRaises(ValueError):
                r.read_archive(out.getvalue(), c)
        with self.assertRaises(ValueError):
            r.read_archive(b'not a gzip archive', c)
        with patch.object(r, 'MAX_ARCHIVE', 2048), self.assertRaises(ValueError):
            r.read_archive(archive([('metadata/version', b'0'*4096)]), c)

    def test_namespace_and_owner_checked_without_extraction(self):
        c = {'namespace': 'test', 'installation_id': 'id'}
        obj = {'apiVersion': 'v1', 'kind': 'PersistentVolumeClaim',
               'metadata': {'name': 'home', 'namespace': 'test', 'uid': 'u',
                            'labels': {'hermes-setup-id': 'id'}}, 'spec': {}}
        path = 'resources/persistentvolumeclaims/namespaces/test/home.json'
        self.assertEqual(r.read_archive(archive([(path, obj)]), c)[('persistentvolumeclaims', 'home')], obj)
        for wrong in ('other', None):
            obj['metadata']['labels']['hermes-setup-id'] = wrong
            with self.assertRaises(ValueError):
                r.read_archive(archive([(path, obj)]), c)

    def test_traversal_duplicates_malformed_and_oversize_refused(self):
        c = {'namespace': 'test', 'installation_id': 'id'}
        for entries in ([('../escape', b'{}')], [('/absolute', b'{}')],
                        [('metadata/version', b'1'), ('metadata/version', b'1')],
                        [('resources/pods/namespaces/test/x.json', b'not-json')]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                r.read_archive(archive(entries), c)


if __name__ == '__main__':
    unittest.main()
