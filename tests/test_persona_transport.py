"""Synthetic API and temporary homes only: no kubectl, HTTPS or gateway."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_ms1 import CONFIG, app
import persona_snapshot as snapshots


class Transport(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.path = self.root / 'instance.json'
        self.c = app.validate(CONFIG.copy())
        self.path.write_text(json.dumps(self.c))
        self.path.chmod(0o600)
        owner = self.c['installation_id']
        self.target = (['ns', owner, 'Active', ''],
                       ['dep', owner, '5', '5', '1', '1', 'gateway', app.IMAGE, 'home'], 'claim')
        before = snapshots.new_snapshot('test', exported_at='2026-01-01T00:00:00Z')
        incoming = snapshots.new_snapshot('source', components=[snapshots.file_record('SOUL.md', b'PRIVATE')])
        self.request = dict(before=before, incoming=incoming, components=['SOUL.md'], skills=[], activation={}, handover=None)
        self.capture = stack.enter_context(patch('persona_capture.capture', return_value=snapshots.new_snapshot('test')))
        self.events = []
        self.answer = 'OK'
        self.lock = ''
        self.helper = None
        self.extra = []
        self.on_wait = lambda: None
        self.on_exec = lambda: None

        def meta(name, uid):
            return dict(name=name, namespace='test', uid=uid, resourceVersion='12', labels={app.OWNER: owner})

        self.ns = dict(metadata=meta('test', 'ns'), status=dict(phase='Active'))
        self.claim = dict(metadata=meta('home', 'claim'), status=dict(phase='Bound'))
        spec = dict(volumes=[dict(name='home', persistentVolumeClaim=dict(claimName='home'))],
                    containers=[dict(name='gateway', image=app.IMAGE,
                                     volumeMounts=[dict(name='home', mountPath='/opt/data')])])
        self.policy = next(o for o in app.render(self.c) if o['kind'] == 'ConfigMap')
        spec['volumes'].append(dict(name='policy', configMap=dict(name=self.policy['metadata']['name'], defaultMode=420)))
        spec['containers'][0]['volumeMounts'].append(dict(name='policy', mountPath='/opt/webapp-policy', readOnly=True))
        spec['containers'][0]['env'] = [dict(name='HERMES_MANAGED_DIR', value='/opt/webapp-policy')]
        self.dep = dict(metadata=dict(meta('gateway', 'dep'), generation=5),
                        spec=dict(replicas=1, template=dict(spec=spec)))
        self.gateway = dict(metadata=meta('gateway-rs-abc', 'gw'), spec=spec, status=dict(phase='Running'))
        self.rs = dict(metadata=meta('gateway-rs', 'rs'))
        for child, parent, kind in ((self.gateway, self.rs, 'ReplicaSet'), (self.rs, self.dep, 'Deployment')):
            child['metadata']['ownerReferences'] = [dict(kind=kind, controller=True,
                name=parent['metadata']['name'], uid=parent['metadata']['uid'])]
        stack.enter_context(patch.object(app, 'kube', side_effect=self.kube))
        self.health = stack.enter_context(patch.object(app, 'probe_https', side_effect=lambda c: self.events.append('HTTPS')))
        self.identity = stack.enter_context(patch('skill_live.identity', return_value=self.target))
        self.deployed = stack.enter_context(patch('maintenance_backup.capture_configuration', return_value=self.c))
        self.output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def kube(self, c, *args, data=None, timeout=None):
        op, kind = args[:2]
        if op == 'get':
            if kind == 'configmap':
                if args[2] == self.policy['metadata']['name']:
                    return json.dumps(self.policy)
                return self.lock
            pods = ([self.gateway] if self.dep['spec']['replicas'] else []) + self.extra
            if self.helper:
                pods.append(self.helper)
            if kind == 'pods' and args[2] != '-o':
                return json.dumps(self.helper) if self.helper else ''
            return json.dumps({'deployment': self.dep, 'namespace': self.ns, 'replicaset': self.rs,
                               'persistentvolumeclaim': self.claim, 'persistentvolumeclaims': dict(items=[self.claim]),
                               'pods': dict(items=pods), 'pod': self.helper, 'Pod': self.helper}[kind])
        if op == 'patch':
            changes = json.loads(args[args.index('-p') + 1])
            replicas = changes[-1]['value']
            self.events.append(replicas)
            self.dep['spec']['replicas'] = replicas
            self.dep['metadata']['generation'] += 1
            return json.dumps(self.dep)
        self.events.append(op)
        if op == 'create':
            self.helper = json.loads(data)
            self.helper['metadata'].update(uid='carrier', resourceVersion='1')
            self.helper['status'] = dict(phase='Running')
            return json.dumps(self.helper)
        if op == 'wait':
            self.on_wait()
        elif op == 'exec':
            self.wire = data
            # Keep the roundtrip fixture's payload interface independent of framing.
            self.sent = args, data.rsplit('\n', 1)[-1], self.helper
            self.on_exec()
            return self.answer
        elif op == 'delete':
            self.assertEqual(json.loads(data)['preconditions']['uid'], 'carrier')
            self.helper = None
        elif op != 'rollout':
            self.fail(args)
        return ''

    def run_apply(self):
        import persona_transport
        # Journal persistence is exercised independently by the combined roundtrip.
        with contextlib.ExitStack() as stack:
            if 'operation_id' not in self.request:
                stack.enter_context(patch('persona_journal.operation', return_value=contextlib.nullcontext()))
            persona_transport.apply(app, self.root, self.path, self.c, self.request, target=self.target)

    def test_missing_recovery_binding_never_scales(self):
        import persona_transport
        with self.assertRaises(app.InputError):
            persona_transport.apply(app, self.root, self.path, self.c, self.request, target=self.target)
        self.assertEqual(self.events, [])

    def test_offline_verified_write_then_rollout_and_https(self):
        self.run_apply()
        self.assertEqual(self.events, [0, 'create', 'wait', 'exec', 'delete', 1, 'rollout', 'HTTPS'])
        args, data, helper = self.sent
        self.assertEqual(json.loads(data), self.request)
        self.assertLess(len(' '.join(args)), 1024)
        self.assertEqual(args[:-2], ('exec', '-i', 'pod/' + helper['metadata']['name'], '-c', 'hold', '--',
                                    '/opt/hermes/.venv/bin/python', '-I', '-S', '-B', '-c'))
        self.assertEqual(args[-1], self.c['installation_id'])
        self.assertEqual(self.wire, Path(app.__file__).with_name('persona_writer.py').read_text() + '\n' + data)
        spec = helper['spec']
        self.assertEqual(spec['securityContext']['runAsUser'], 10000)
        self.assertFalse(spec['automountServiceAccountToken'])
        self.assertEqual(spec['containers'][0]['volumeMounts'], self.gateway['spec']['containers'][0]['volumeMounts'])
        self.assertEqual(spec['volumes'], self.gateway['spec']['volumes'])
        self.assertIn(dict(name='HERMES_MANAGED_DIR', value='/opt/webapp-policy'), spec['containers'][0]['env'])
        self.assertNotIn('PRIVATE', self.output.getvalue())

    def test_isolated_bootstrap_executes_only_pinned_source(self):
        home = self.root / 'fake-pvc'
        home.mkdir()
        (home / '.hermes-setup-id').write_text(self.c['installation_id'])
        source = Path(app.__file__).with_name('persona_writer.py').read_text()
        source = source.replace("'/opt/data'", repr(str(home))).replace('os.geteuid() == 10000', 'True')
        (self.root / 'persona_writer.py').write_text(source)
        with patch('persona_transport.__file__', str(self.root / 'persona_transport.py')):
            self.run_apply()
        args = self.sent[0]
        self.assertLess(len(' '.join(args)), 1024)
        def execute(wire):
            return subprocess.run([sys.executable, *args[-6:]], input=wire, text=True, env={}, cwd=home,
                                  capture_output=True, timeout=10)
        self.assertNotEqual(execute(self.wire.replace('import ', 'import\t', 1)).returncode, 0)
        self.assertFalse((home / 'SOUL.md').exists())
        self.assertEqual(execute(self.wire).stdout.strip(), 'OK')
        self.assertEqual((home / 'SOUL.md').read_bytes(), b'PRIVATE')

    def activation_plan(self, actual):
        def skill(enabled):
            return dict(path='category/demo', source='Custom', enabled=enabled, omissions=[],
                        files=[snapshots.file_record('SKILL.md', b'demo')])
        before = snapshots.new_snapshot('test', skills=[skill(True)])
        self.request.update(before=before, incoming=snapshots.new_snapshot('source', skills=[skill(False)]),
                            activation={'category/demo': False}, components=[])
        self.capture.side_effect = [before, snapshots.new_snapshot('test', skills=[skill(actual)])]

    def test_activation_mismatch_after_https_fails_inside_journal(self):
        self.activation_plan(True)
        self.request['operation_id'] = 'a' * 32
        @contextlib.contextmanager
        def operation(*args):
            self.events.append('begin')
            try:
                yield
            except Exception:
                self.events.append('incomplete')
                raise
        with patch.dict('sys.modules', persona_journal=type('Journal', (), {'operation': operation})):
            self.assert_aborted(['begin', 0, 'create', 'wait', 'exec', 'delete', 1, 'rollout', 'HTTPS', 'incomplete'])
        self.assertEqual(self.capture.call_count, 2)

    def test_activation_matches_after_start(self):
        self.activation_plan(False)
        self.run_apply()
        self.assertEqual(self.capture.call_count, 2)

    def test_replaced_skill_without_activation_delta_requires_readback(self):
        self.activation_plan(False)
        skill = self.request['incoming']['skills'][0]
        skill.update(enabled=True, files=[snapshots.file_record('SKILL.md', b'replacement')])
        self.request.update(skills=[skill['path']], activation={})
        self.assert_aborted([0, 'create', 'wait', 'exec', 'delete', 1, 'rollout', 'HTTPS'])
        self.assertEqual(self.capture.call_count, 2)

    def test_missing_new_skill_fails_even_if_explicit_activation_matches(self):
        self.activation_plan(False)
        skill = dict(self.request['incoming']['skills'][0], path='category/new', enabled=True)
        self.request['incoming']['skills'].append(skill)
        self.request['skills'] = [skill['path']]
        self.assert_aborted([0, 'create', 'wait', 'exec', 'delete', 1, 'rollout', 'HTTPS'])

    def test_verified_auth_revision_projects_only_policy(self):
        self.activation_plan(False)
        self.policy = next(o for o in app.revision_objects(self.c) if o['kind'] == 'ConfigMap')
        self.gateway['spec']['volumes'][1]['configMap']['name'] = self.policy['metadata']['name']
        self.run_apply()
        self.assertEqual(self.sent[2]['spec']['volumes'][1]['configMap']['items'],
                         [{'key': 'config.yaml', 'path': 'config.yaml'}])

    def test_altered_revision_refused_before_stop(self):
        self.activation_plan(False)
        self.policy = next(o for o in app.revision_objects(self.c) if o['kind'] == 'ConfigMap')
        self.policy['data']['.env'] += 'UNEXPECTED=true\n'
        self.gateway['spec']['volumes'][1]['configMap']['name'] = self.policy['metadata']['name']
        self.assert_aborted([])

    def test_unexpected_managed_settings_block_activation_before_stop(self):
        self.activation_plan(False)
        self.policy['data']['config.yaml'] = '{"skills":{"write_approval":true,"disabled":["demo"]}}'
        self.assert_aborted([])

    def test_wrong_managed_mount_blocks_activation_before_stop(self):
        self.activation_plan(False)
        self.gateway['spec']['containers'][0]['volumeMounts'][1]['subPath'] = 'other'
        self.assert_aborted([])

    def test_helper_managed_dir_cannot_be_overridden(self):
        self.on_wait = lambda: self.helper['spec']['containers'][0].update(env=[dict(name='HERMES_MANAGED_DIR', value='/tmp')])
        self.assert_aborted([0, 'create', 'wait', 'delete'])

    def test_refuse_before_downtime(self):
        import skill_apply
        def refused():
            with self.assertRaises(app.InputError):
                self.run_apply()
            self.assertFalse(self.events)
        with skill_apply.locked(app, self.path, self.c):
            refused()
        self.lock = 'configmap/hermes-clean-restore-lock'
        refused()
        self.lock = ''
        self.identity.return_value = None
        refused()
        self.identity.return_value = self.target
        self.extra.append(self.gateway)
        refused()
        self.extra.clear()
        self.rs['metadata']['ownerReferences'][0]['uid'] = 'another'
        refused()
        self.rs['metadata']['ownerReferences'][0]['uid'] = 'dep'
        self.dep['metadata']['generation'] += 1
        refused()
        self.dep['metadata']['generation'] -= 1
        self.deployed.return_value = {}
        refused()
        self.deployed.return_value = self.c
        self.capture.return_value['skills'] = ['changed']
        refused()
        self.capture.return_value['skills'] = []
        self.path.write_text(json.dumps(dict(self.c, namespace='elsewhere')))
        refused()

    def assert_aborted(self, events):
        with self.assertRaises(app.InputError) as err:
            self.run_apply()
        self.assertEqual(self.events, events)
        self.assertNotIn('PRIVATE', str(err.exception) + self.output.getvalue())

    def test_replaced_helper_never_deleted(self):
        self.on_wait = lambda: self.helper['metadata'].update(uid='other')
        self.assert_aborted([0, 'create', 'wait'])

    def test_injected_mount_rejected(self):
        self.on_wait = lambda: self.helper['spec']['containers'][0]['volumeMounts'][0].update(subPath='other')
        self.assert_aborted([0, 'create', 'wait', 'delete'])

    def test_rebound_claim(self):
        self.on_wait = lambda: self.claim['metadata'].update(uid='other')
        self.assert_aborted([0, 'create', 'wait', 'delete'])

    def test_foreign_pod_during_downtime(self):
        self.on_wait = lambda: self.extra.append(self.gateway)
        self.assert_aborted([0, 'create', 'wait', 'delete'])

    def test_new_restore_lock(self):
        self.on_wait = lambda: setattr(self, 'lock', 'held')
        self.assert_aborted([0, 'create', 'wait', 'delete'])

    def test_plan_changed_before_exec(self):
        self.on_wait = lambda: self.request.update(components=[])
        self.assert_aborted([0, 'create', 'wait', 'delete', 1, 'rollout', 'HTTPS'])

    def test_timeout_before_dispatch_safe_recovery(self):
        def timeout():
            raise TimeoutError('PRIVATE')
        self.on_wait = timeout
        self.assert_aborted([0, 'create', 'wait', 'delete', 1, 'rollout', 'HTTPS'])

    def test_scale_response_lost_after_stop(self):
        import maintenance_backup as backup
        scale = backup.scale
        def lose_reply(client, deployment, replicas):
            result = scale(client, deployment, replicas)
            if not replicas:
                raise TimeoutError('PRIVATE')
            return result
        with patch.object(backup, 'scale', lose_reply):
            self.assert_aborted([0, 1, 'rollout', 'HTTPS'])

    def test_create_rejected_without_consumer(self):
        with patch('maintenance_backup.Client.create', side_effect=TimeoutError('PRIVATE')):
            self.assert_aborted([0, 1, 'rollout', 'HTTPS'])

    def test_drain_timeout_revalidates_sole_gateway_controller(self):
        with patch('persona_transport._consumers', return_value=[self.gateway]), \
                patch('persona_transport.time.monotonic', side_effect=[0, 301]):
            self.assert_aborted([0, 1, 'rollout', 'HTTPS'])

    def test_drain_timeout_with_unknown_consumer_stays_offline(self):
        other = dict(self.gateway, metadata=dict(self.gateway['metadata'], ownerReferences=[]))
        with patch('persona_transport._consumers', side_effect=[[self.gateway], [other], [other]]), \
                patch('persona_transport.time.monotonic', side_effect=[0, 301]):
            self.assert_aborted([0])

    def test_drain_timeout_rechecks_for_consumers(self):
        with patch('persona_transport._consumers', side_effect=[[self.gateway], [self.gateway], []]), \
                patch('persona_transport.time.monotonic', side_effect=[0, 301]):
            self.assert_aborted([0, 1, 'rollout', 'HTTPS'])

    def test_explicit_rejection_resumes_but_fails_import(self):
        self.answer = 'NOT_STARTED'
        self.assert_aborted([0, 'create', 'wait', 'exec', 'delete', 1, 'rollout', 'HTTPS'])

    def test_lost_create_reply_never_deletes_unidentified_helper(self):
        import maintenance_backup as backup
        create = backup.Client.create
        def lose_reply(client, body):
            create(client, body)
            raise TimeoutError('PRIVATE')
        with patch.object(backup.Client, 'create', lose_reply):
            self.assert_aborted([0, 'create'])

    def test_timeout_during_write_stays_offline(self):
        def timeout():
            raise TimeoutError('NOT_STARTED')
        self.on_exec = timeout
        self.assert_aborted([0, 'create', 'wait', 'exec', 'delete'])

    def test_uncertain_write_stays_offline(self):
        self.answer = 'OK PRIVATE'
        self.assert_aborted([0, 'create', 'wait', 'exec', 'delete'])

    def test_interruption_after_dispatch_stays_offline(self):
        def interrupt():
            raise KeyboardInterrupt
        self.on_exec = interrupt
        self.assert_aborted([0, 'create', 'wait', 'exec', 'delete'])

    def test_generation_changed_after_write(self):
        self.on_exec = lambda: self.dep['metadata'].update(generation=8)
        self.assert_aborted([0, 'create', 'wait', 'exec', 'delete'])

    def test_failed_cleanup_blocks_restart(self):
        with patch('maintenance_backup.delete_exact', side_effect=ValueError('PRIVATE')):
            self.assert_aborted([0, 'create', 'wait', 'exec'])

    def test_config_changed_during_online_capture(self):
        def change(*args):
            self.path.write_text(json.dumps(dict(self.c, namespace='elsewhere')))
            return self.capture.return_value
        self.capture.side_effect = change
        self.assert_aborted([])

    def test_competing_consumer_during_capture(self):
        def change(*args):
            self.extra.append(self.gateway)
            return self.capture.return_value
        self.capture.side_effect = change
        with patch('maintenance_backup.time.monotonic', side_effect=[0, 301]):
            self.assert_aborted([])

    def test_corrupted_incoming(self):
        self.request['incoming']['components'][0]['text'] += '!'
        self.assert_aborted([])

    def test_interrupted_skill_plan_blocks_downtime(self):
        plan = self.root / 'instance.skill-plan.json'
        plan.write_text('{"dispatched": true}')
        plan.chmod(0o600)
        self.assert_aborted([])

    def test_untrusted_helper_user(self):
        self.on_wait = lambda: self.helper['spec']['containers'][0]['securityContext'].update(runAsUser=0)
        self.assert_aborted([0, 'create', 'wait', 'delete'])

    def test_no_retry_after_failed_consumer_check(self):
        self.health.side_effect = app.InputError('PRIVATE')
        with patch('maintenance_backup_restore.time.sleep'):
            self.assert_aborted([0, 'create', 'wait', 'exec', 'delete', 1, 'rollout'])
        self.assertIn('Gateway ready', self.output.getvalue())
        self.assertNotIn('HTTPS health verified', self.output.getvalue())
