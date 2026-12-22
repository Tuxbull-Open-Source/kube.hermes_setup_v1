"""Offline non-backup matrix: real renderers/files, synthetic cluster/network."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
import maintenance_core as core
import maintenance_images as images
import maintenance_release as releases
from test_ms1 import CONFIG


@contextlib.contextmanager
def running_release(config, revision=False, drift=None):
    """Synthetic read-only transport; baseline and release checks stay real."""
    objects = app.revision_objects(config) if revision else app.render(config)
    indexed = {(o['kind'].lower(), o['metadata']['name']): o for o in objects}
    pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
    if drift:
        drift(pod)
    policy = next(v for v in pod['volumes'] if v['name'] == 'policy')['configMap']['name']

    def lookup(c, kind, name, fields, **kwargs):
        kind = kind.lower()
        obj = indexed.get((kind, name), {})
        special = {
            'metadata.labels.' + app.OWNER: config['installation_id'],
            'metadata.uid': kind + '/' + name,
            'metadata.resourceVersion': '1',
            'binaryData': obj.get('binaryData', ''),
            'immutable': 'true', 'type': 'Opaque',
            'status.readyReplicas': '1', 'status.updatedReplicas': '1', 'spec.replicas': '1',
            'status.phase': 'Active' if kind == 'namespace' else 'Bound',
            'spec.storageClassName': config['storage_class'],
            'spec.resources.requests.storage': config['storage_size'],
            'spec.accessModes[*]': 'ReadWriteOnce',
            'spec.template.spec.volumes[?(@.name=="policy")].configMap.name': policy,
            'spec.template.spec.volumes[*].name': ' '.join(v['name'] for v in pod['volumes']),
            'spec.template.spec.containers[0].env[?(@.name=="HERMES_DASHBOARD_BASIC_AUTH_USERNAME")].value': config['username'],
            'spec.template.spec.containers[0].image': config.get('image', app.IMAGE),
            'spec.template.spec.containers[*].image': config.get('image', app.IMAGE),
            'spec.template.spec.initContainers[*].image': config.get('image', app.IMAGE),
            'spec.template.spec.containers[0].workingDir': '/opt/data',
            'spec.template.spec.containers[0].args[*]': 'gateway run --no-supervise',
            'spec.externalIPs[*]': '', 'spec.publishNotReadyAddresses': 'false',
            'spec.type': 'ClusterIP', 'spec.ports[*].port': '9120',
            'spec.selector.' + app.OWNER: config['installation_id'],
        }
        values = []
        for field in fields:
            if field in special:
                value = special[field]
            else:
                value = obj
                for part in field.split('.'):
                    value = value[part]
            values.append(json.dumps(value) if isinstance(value, (dict, list)) else value)
        return '|'.join(values)

    with patch.object(app, 'lookup', side_effect=lookup), \
         patch.object(app, 'deployment_spec', return_value=pod), \
         patch.object(app, 'kube', return_value='') as kube:
        yield objects
        assert all(call.args[1] == 'get' for call in kube.call_args_list), 'Read-only inspection mutated cluster'


class Matrix(unittest.TestCase):
    def test_configmap_lookup_preserves_pipes_and_checks_binary_data(self):
        obj = {'metadata': {'name': 'gateway-policy'}, 'data': {'example': 'a|b||c'}}
        for prefix, ok in [('', True), ('{}', True), ('{"extra":"YQ=="}', False)]:
            with patch.object(app, 'kube', return_value=prefix + '|' + json.dumps(obj['data'])) as kube:
                self.assertEqual(app.live_configmap_matches(CONFIG, obj), ok)
                kube.assert_called_once_with(CONFIG, 'get', 'configmap', 'gateway-policy', '-o',
                                             'jsonpath={.binaryData}{"|"}{.data}')

    def test_upgrade_snapshot_and_reconcile_require_complete_configmaps(self):
        import reconcile

        c = dict(CONFIG, skills_write_approval=True, ansible_bootstrap='enabled', ssh_keygen='enabled')
        for revision in (False, True):
            with running_release(c, revision) as objects:
                pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
                maps = {o['metadata']['name']: o for o in objects if o['kind'] == 'ConfigMap'}
                for volume in pod['volumes']:
                    if 'configMap' not in volume:
                        continue
                    source = volume['configMap']
                    source.update(defaultMode=0o644, optional=False)
                    core.snapshot(app, c)
                    cases = [(maps[source['name']], {'binaryData': {'extra': 'YQ=='}}),
                             (source, {'items': []}), (source, {'optional': True}), (source, {'defaultMode': 0})]
                    for group, key in [('containers', 'subPath'), ('initContainers', 'subPathExpr')]:
                        mount = next(m for m in pod[group][0]['volumeMounts'] if m['name'] == volume['name'])
                        cases.append((mount, {key: 'one'}))
                    for target, change in cases:
                        with self.subTest(revision=revision, volume=volume['name'], field=next(iter(change))), \
                                patch.dict(target, change), patch.object(app, 'approve') as approve:
                            with self.assertRaisesRegex(app.InputError, 'configuration drift|template drift'):
                                core.snapshot(app, c)
                            with self.assertRaisesRegex(app.InputError, 'configuration drift|template drift'):
                                if revision:
                                    reconcile.handle(app, c, SimpleNamespace(), app.render(c))
                                else:
                                    app.reconcile_features(c, app.render(c), SimpleNamespace())
                            approve.assert_not_called()

    def test_pending_optional_features_use_running_baseline(self):
        for revision in (False, True):
            for field in ('ansible_bootstrap', 'ssh_keygen'):
                for running, saved in (('enabled', 'disabled'), ('disabled', 'enabled')):
                    old = dict(CONFIG, skills_write_approval=True, ansible_bootstrap='enabled',
                               ssh_keygen='enabled', image=app.IMAGE.replace('v1.0.2', 'v1.0.3'),
                               image_amd64_digest='sha256:' + 'a' * 64,
                               image_arm64_digest='sha256:' + 'b' * 64)
                    old[field] = running
                    desired = dict(old, **{field: saved})
                    with self.subTest(revision=revision, field=field, running=running), \
                         running_release(old, revision), tempfile.TemporaryDirectory() as td, \
                         contextlib.redirect_stdout(io.StringIO()) as output:
                        observed = core.snapshot(app, desired)
                        self.assertEqual(observed['config'][field], running)
                        self.assertEqual(core.status(app, desired), 0)
                        self.assertIn('Managed running -> saved ' + field, output.getvalue())
                        selected = {key: old[key] for key in ('image', 'image_amd64_digest', 'image_arm64_digest')}
                        path = Path(td) / 'plan.json'
                        with patch.object(core, 'resolve', return_value=selected):
                            core.plan(app, desired, SimpleNamespace(version='v1.0.3', latest_stable=False,
                                      output=str(path), config=str(Path(td) / 'instance.json')))
                        payload = core.read_plan(app, path)
                        self.assertIn(field, payload['changes'])
                        self.assertEqual(payload['desired'][field], saved)

    def test_pending_feature_does_not_authorize_unmanaged_template_drift(self):
        def command(pod):
            pod['containers'][0]['command'] = ['/bin/sh', '-c', 'unreviewed']

        def mount(pod):
            next(v for v in pod['volumes'] if v['name'] == 'ansible-bootstrap')['configMap']['name'] = 'foreign-policy'

        def init(pod):
            pod['initContainers'][0]['command'] = ['/bin/sh', '-c', 'unreviewed']

        for revision in (False, True):
            for drift in (command, mount, init):
                old = dict(CONFIG, ansible_bootstrap='enabled', ssh_keygen='enabled')
                desired = dict(old, ansible_bootstrap='disabled')
                with self.subTest(revision=revision, drift=drift.__name__), \
                     running_release(old, revision, drift), contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(core.status(app, desired), 1)
                    self.assertIn('cannot be classified safely', output.getvalue())
                    with patch.object(core, 'write_plan') as write, \
                         self.assertRaisesRegex(app.InputError, 'Deployment template drift'):
                        core.plan(app, desired, SimpleNamespace(version='v1.0.3', latest_stable=False))
                    write.assert_not_called()

    def test_downgrade_explains_running_target_reason_and_selectors(self):
        c = dict(CONFIG, image=app.IMAGE.replace('v1.0.2', 'v1.0.3'))
        observed = {'config': c}
        for requested, latest, reason in ((None, False, 'tested-baseline'),
                                          ('v1.0.2', False, 'explicit-version'),
                                          (None, True, 'latest-stable')):
            with self.subTest(reason=reason), patch.object(core, 'snapshot', return_value=observed), \
                 patch.object(core, 'resolve', return_value={'image': images.TESTED_IMAGE,
                     'image_amd64_digest': 'sha256:' + 'a' * 64,
                     'image_arm64_digest': 'sha256:' + 'b' * 64}), \
                 patch.object(core, 'write_plan') as write:
                with self.assertRaises(app.InputError) as error:
                    core.plan(app, c, SimpleNamespace(version=requested, latest_stable=latest))
                for text in (c['image'], images.TESTED_IMAGE, reason, '--latest-stable', '--version VERSION'):
                    self.assertIn(text, str(error.exception))
                write.assert_not_called()
        self.assertIn(':v1.0.2@', images.TESTED_IMAGE)

    def test_status_pending_unhealthy_and_unclassifiable(self):
        for state in ('pending', 'unhealthy', 'unclassifiable'):
            c = dict(CONFIG)
            old = dict(c, public_url='https://previous.example.test')
            snapshot = {'config': old}
            output = io.StringIO()
            with self.subTest(state=state), patch.object(core, 'ownership'), \
                 patch.object(core, 'snapshot', return_value=snapshot,
                              side_effect=app.InputError('drift') if state == 'unclassifiable' else None), \
                 patch.object(app, 'lookup', side_effect=[
                     ('0|0|1|' if state == 'unhealthy' else '1|1|1|') + app.IMAGE,
                     'Bound|local-path|10Gi']), patch.object(app, 'kube', return_value=''), \
                 contextlib.redirect_stdout(output):
                self.assertEqual(core.status(app, c), 0 if state == 'pending' else 1)
                self.assertNotIn('match saved settings', output.getvalue())
                self.assertIn('cannot be classified' if state == 'unclassifiable' else
                              'Managed running -> saved public_url', output.getvalue())

    def test_restart_cancel_and_no_tty_never_patch(self):
        for tty, answer in ((False, 'unused'), (True, 'wrong-target')):
            with self.subTest(tty=tty), patch.object(core, 'ownership'), \
                 patch('sys.stdin.isatty', return_value=tty), \
                 patch('sys.stdout.isatty', return_value=tty), \
                 patch('builtins.input', return_value=answer), \
                 patch.object(core.reconcile, 'patch_object') as mutate, \
                 patch.object(app, 'kube') as kube:
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(app.InputError), \
                     patch('sys.stdout.isatty', return_value=tty):
                    core.restart(app, CONFIG)
                mutate.assert_not_called()
                kube.assert_not_called()

    def test_restart_success_patch_failure_rollout_failure_and_readiness(self):
        owned = {'namespace/' + CONFIG['namespace']: ['n', '1'], 'deployment/gateway': ['d', '2']}
        for failure in (None, 'patch', 'rollout', 'readiness'):
            output = io.StringIO()
            with self.subTest(failure=failure), patch.object(core, 'ownership', return_value=owned), \
                 patch.object(core, 'confirm'), patch.object(app, 'lookup', side_effect=[
                     '5', '{"keep":"annotation"}', '6',
                     '0|1|1' if failure == 'readiness' else '1|1|1']), \
                 patch.object(core.reconcile, 'patch_object',
                              side_effect=app.InputError('patch conflict') if failure == 'patch' else None) as mutate, \
                 patch.object(app, 'kube', side_effect=app.InputError('rollout timeout')
                              if failure == 'rollout' else None) as kube, contextlib.redirect_stdout(output):
                if failure:
                    with self.assertRaises(app.InputError):
                        core.restart(app, CONFIG)
                    self.assertNotIn('verified ready', output.getvalue())
                else:
                    self.assertEqual(core.restart(app, CONFIG), 0)
                    self.assertIn('verified ready', output.getvalue())
                self.assertEqual(mutate.call_args.args[5][0]['value']['keep'], 'annotation')
                if failure == 'patch':
                    kube.assert_not_called()
                else:
                    kube.assert_called_once_with(CONFIG, 'rollout', 'status', 'deployment/gateway', '--timeout=300s')

    def test_plan_selectors_output_and_stale_revision(self):
        c = dict(CONFIG)
        objects = app.render(c)
        snap = {'config': c, 'objects': objects, 'password': 'gateway-basic', 'stamps': {'deployment/gateway': ['d', '1']}}
        selected = {'image': app.IMAGE.replace('v1.0.2', 'v1.0.3'),
                    'image_amd64_digest': 'sha256:' + 'a' * 64, 'image_arm64_digest': 'sha256:' + 'b' * 64}
        for requested, latest, reason in ((None, False, 'tested-baseline'),
                                          (None, True, 'latest-stable'), ('v1.0.3', False, 'explicit-version')):
            for explicit_output in (False, True):
                with self.subTest(reason=reason, output=explicit_output), tempfile.TemporaryDirectory() as td:
                    directory = Path(td)
                    directory.chmod(0o700)
                    cfg = directory / 'instance.json'
                    cfg.write_text(json.dumps(c))
                    cfg.chmod(0o600)
                    args = SimpleNamespace(version=requested, latest_stable=latest,
                                           output=str(directory / 'chosen.json') if explicit_output else None,
                                           config=str(cfg))
                    with patch.object(core, 'snapshot', return_value=snap), \
                         patch.object(core, 'resolve', return_value=selected) as resolve, \
                         contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(core.plan(app, c, args), 0)
                    resolve.assert_called_once_with(app, requested, latest)
                    plans = [p for p in directory.iterdir() if p != cfg]
                    self.assertEqual(len(plans), 1)
                    payload = core.read_plan(app, plans[0])
                    self.assertEqual(payload['selection'], reason)
                    self.assertEqual(plans[0].stat().st_mode & 0o777, 0o600)
                    if explicit_output:
                        self.assertEqual(plans[0].name, 'chosen.json')
                    else:
                        self.assertTrue(plans[0].name.startswith('upgrade-'))
                    args.plan = str(plans[0])
                    stale = dict(snap, stamps={'deployment/gateway': ['d', '2']})
                    with patch.object(core, 'snapshot', return_value=stale), \
                         patch.object(core, 'confirm') as confirm, patch.object(app, 'kube') as kube, \
                         self.assertRaisesRegex(app.InputError, 'revision is stale'):
                        core.upgrade(app, c, args)
                    confirm.assert_not_called()
                    kube.assert_not_called()

    def test_release_http_failure_on_later_page_and_pagination_limit(self):
        for failure in ('http', 'limit', 'network', 'oversize'):
            conn = Mock()
            conn.getresponse.return_value.status = 200
            page = json.dumps([{'tag_name': 'v0.3.0'}] * 100).encode()
            if failure == 'http':
                first, second = Mock(status=200), Mock(status=503)
                first.read.return_value = page
                second.read.return_value = b'{}'
                conn.getresponse.side_effect = [first, second]
            elif failure == 'network':
                conn.request.side_effect = OSError('synthetic unavailable')
            else:
                conn.getresponse.return_value.read.return_value = b'x' * (4 * 1024 * 1024 + 1) if failure == 'oversize' else page
            with self.subTest(failure=failure), patch.object(releases.http.client, 'HTTPSConnection', return_value=conn):
                with self.assertRaises((app.InputError, OSError)):
                    releases.releases(app)
                self.assertEqual(conn.close.call_count, 100 if failure == 'limit' else 2 if failure == 'http' else 1)

    def test_latest_image_delegates_to_stable_resolver(self):
        with patch.object(app, 'resolve_image', return_value={'image': 'synthetic-selected'}) as resolve, \
             patch.object(app, 'public_get') as get:
            self.assertEqual(images.resolve(app, latest=True), {'image': 'synthetic-selected'})
            resolve.assert_called_once_with()
            get.assert_not_called()
