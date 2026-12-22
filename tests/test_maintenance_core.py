import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'lib'))
import installer as app
from test_ms1 import CONFIG


class Core(unittest.TestCase):
    def test_restart_requires_ownership_and_rechecks_after_confirmation(self):
        import maintenance_core as m
        c = dict(CONFIG)
        with patch.object(app, 'lookup', return_value='foreign|uid|1'), patch.object(app, 'kube') as kube:
            with self.assertRaises(app.InputError):
                m.restart(app,c)
            kube.assert_not_called()
        original = {'namespace/'+c['namespace']: ['u','1'], 'deployment/gateway':['d','2']}
        changed = dict(original, **{'deployment/gateway':['d','3']})
        with patch.object(m,'ownership',side_effect=[original,changed]), patch.object(m,'confirm'), patch.object(app,'kube') as kube:
            with self.assertRaises(app.InputError):
                m.restart(app,c)
            kube.assert_not_called()

    def test_restart_detects_concurrent_spec_change_during_rollout(self):
        import maintenance_core as m
        c=dict(CONFIG)
        owned={'namespace/'+c['namespace']:['n','1'],'deployment/gateway':['d','2']}
        def lookup(c,kind,name,fields,**kwargs):
            if fields==['metadata.generation']: return '5'
            if fields==['spec.template.metadata.annotations']: return '{}'
            if fields==['status.readyReplicas','status.updatedReplicas','spec.replicas']: return '1|1|1'
            raise AssertionError(fields)
        with patch.object(m,'ownership',return_value=owned),patch.object(m,'confirm'),patch.object(app,'lookup',side_effect=lookup),patch.object(app,'kube'),patch.object(m.reconcile,'patch_object',return_value=['d','3']),contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(app.InputError,'generation'):
            m.restart(app,c)

    def test_noop_legacy_default_does_not_create_spurious_upgrade(self):
        import maintenance_core as m
        c=dict(CONFIG)
        old=dict(c,skills_write_approval=True)
        snap={'config':old,'password':'gateway-basic','objects':app.render(c),'stamps':{}}
        selected={'image':app.IMAGE,'image_amd64_digest':'sha256:'+'a'*64,'image_arm64_digest':'sha256:'+'b'*64}
        with tempfile.TemporaryDirectory() as td,patch.object(m,'snapshot',return_value=snap),patch.object(m,'resolve',return_value=selected),contextlib.redirect_stdout(io.StringIO()) as out:
            path=Path(td)/'p.json'
            m.plan(app,c,SimpleNamespace(version=None,latest_stable=False,output=str(path),config=str(Path(td)/'instance.json')))
            self.assertFalse(path.exists())
            self.assertIn('Nothing to upgrade',out.getvalue())

    def test_status_distinguishes_observed_and_saved_without_false_legacy_drift(self):
        import maintenance_core as m
        c=dict(CONFIG)
        old=dict(c,skills_write_approval=True)
        c['oidc_registration'] = 'operator-acknowledgment'
        c['image_amd64_digest'] = 'sha256:' + 'a' * 64
        def lookup(c,kind,name,fields,**kwargs):
            if kind=='deployment': return '1|1|1|'+app.IMAGE
            return 'Bound|local-path|10Gi'
        with patch.object(m,'ownership'),patch.object(m,'snapshot',return_value={'config':old}),patch.object(app,'lookup',side_effect=lookup),patch.object(app,'kube',return_value='gateway-pod|docker-pullable://nousresearch/hermes-agent@sha256:'+'a'*64) as kube,contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.status(app,c),0)
            self.assertIn('Observed image',out.getvalue())
            self.assertIn('match saved settings',out.getvalue())
            self.assertIn('gateway-pod|docker-pullable://',out.getvalue())
            self.assertEqual(kube.call_args.args[1:3],('get','pods'))

    def test_plan_includes_changed_bootstrap_source_with_same_settings(self):
        import maintenance_core as m
        c = dict(CONFIG, ansible_bootstrap='enabled')
        objects = app.revision_objects(c)
        pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
        pod['containers'][0]['command'] = ['old-reviewed-launcher']
        snap = {'config': c, 'password': 'gateway-basic', 'objects': objects, 'stamps': {}}
        selected = {'image': app.IMAGE, 'image_amd64_digest': 'sha256:'+'a'*64,
                    'image_arm64_digest': 'sha256:'+'b'*64}
        with tempfile.TemporaryDirectory() as td, patch.object(m, 'snapshot', return_value=snap), patch.object(m, 'resolve', return_value=selected), contextlib.redirect_stdout(io.StringIO()):
            path = Path(td)/'plan.json'
            m.plan(app, c, SimpleNamespace(version=None, latest_stable=False, output=str(path), config=str(Path(td)/'instance.json')))
            self.assertTrue(path.exists(), 'Source policy/launcher changes must not be reported as a no-op')
            self.assertIn('bootstrap/source policy', m.read_plan(app, path)['changes'])

    def test_plan_protected_and_tampering_rejected(self):
        import maintenance_core as m
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'plan.json'
            payload = {'config':dict(CONFIG), 'image':'public', 'observed':{}}
            m.write_plan(app,path,payload)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(m.read_plan(app,path), payload)
            document = json.loads(path.read_text()); document['payload']['image']='changed'
            path.write_text(json.dumps(document))
            with self.assertRaises(app.InputError):
                m.read_plan(app,path)

    def test_plan_default_uses_release_baseline_not_saved_pin(self):
        import maintenance_core as m
        c = dict(CONFIG)
        snap = {'config':c, 'password':'gateway-basic', 'objects':app.render(c), 'stamps':{}}
        selected = {'image':app.IMAGE,'image_amd64_digest':'sha256:'+'a'*64,'image_arm64_digest':'sha256:'+'b'*64}
        with tempfile.TemporaryDirectory() as td, patch.object(m,'snapshot',return_value=snap), patch.object(m,'resolve',return_value=selected) as resolve, contextlib.redirect_stdout(io.StringIO()), patch.object(app,'kube') as kube:
            args = SimpleNamespace(version=None,latest_stable=False,output=str(Path(td)/'p.json'),config=str(Path(td)/'instance.json'))
            m.plan(app,c,args)
            resolve.assert_called_once_with(app,None,False)
            kube.assert_not_called()

    def test_plan_binds_renderer_and_upgrade_never_resolves_again(self):
        self.exercise_upgrade()

    def test_upgrade_persists_verified_selection_to_real_protected_file(self):
        self.exercise_upgrade(persist=True)

    def test_upgrade_reports_ambiguous_patch_request_before_response(self):
        self.exercise_upgrade('patch')

    def test_upgrade_stops_before_persistence_on_rollout_projection_drift(self):
        self.exercise_upgrade('projection')

    def test_upgrade_reports_save_failure_without_claiming_success(self):
        self.exercise_upgrade('save')

    def test_upgrade_applies_pending_optional_features(self):
        for field in ('ansible_bootstrap', 'ssh_keygen'):
            for running in ('enabled', 'disabled'):
                with self.subTest(field=field, running=running):
                    self.exercise_upgrade(persist=True, feature=(field, running))

    def test_upgrade_waits_for_https_convergence_before_persisting(self):
        self.exercise_upgrade(persist=True, transient_https=True)

    def exercise_upgrade(self, failure=None, persist=False, feature=None, transient_https=False):
        import maintenance_core as m
        c=dict(CONFIG)
        selected={'image':app.IMAGE.replace('v1.0.2','v1.0.3'),'image_amd64_digest':'sha256:'+'a'*64,'image_arm64_digest':'sha256:'+'b'*64}
        objects=app.render(c)
        stamps={o['kind'].lower()+'/'+o['metadata']['name']:['uid','1'] for o in objects}
        snap={'config':c,'password':'gateway-basic','objects':objects,'stamps':stamps}
        if feature:
            from test_maintenance_matrix import running_release
            field, running = feature
            old = dict(c, **selected, **{field: running})
            c = dict(old, **{field: 'disabled' if running == 'enabled' else 'enabled'})
            with running_release(old):
                snap = m.snapshot(app, c)
            # Keep synthetic revision stamps used by this mutation harness.
            snap['stamps'] = {key: ['uid', '1'] for key in snap['stamps']}
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'p.json'; cfg=Path(td)/'instance.json'
            Path(td).chmod(0o700)
            cfg.write_text(json.dumps(c)); cfg.chmod(0o600)
            args=SimpleNamespace(version='v1.0.3',latest_stable=False,output=str(path),config=str(cfg),plan=str(path))
            with patch.object(m,'snapshot',return_value=snap),patch.object(m,'resolve',return_value=selected),contextlib.redirect_stdout(io.StringIO()):
                m.plan(app,c,args)
            payload=m.read_plan(app,path)
            self.assertIn('desired_objects_hash',payload)
            desired_objects=app.revision_objects(payload['desired'],'gateway-basic')
            cms={o['metadata']['name']:o for o in desired_objects if o['kind']=='ConfigMap'}
            def lookup(c,kind,name,fields,**kwargs):
                if fields == ['binaryData', 'data']: return '|' + json.dumps(cms[name]['data'])
                return c['installation_id']+'|true'
            with contextlib.ExitStack() as stack:
                for obj,name,kwargs in [(m,'snapshot',{'return_value':snap}),(m,'confirm',{}),(m,'resolve',{'side_effect':AssertionError('fresh lookup')}),(app,'feature_preflight',{}),(app,'object_exists',{'return_value':False}),(app,'lookup',{'side_effect':lookup}),(app,'kube',{'return_value':''}),(m.reconcile,'stamp',{'return_value':['uid','1']}),(m.reconcile,'patch_object',{'return_value':['uid','2']}),(app,'deployment_spec',{'return_value':next(o for o in desired_objects if o['kind']=='Deployment')['spec']['template']['spec']}),(app,'probe_https',{}),(app,'verify_release',{}),(app,'save_image_selection',{'wraps': app.save_image_selection} if persist else {})]:
                    stack.enter_context(patch.object(obj,name,**kwargs))
                output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                if failure == 'projection':
                    import copy
                    pod = copy.deepcopy(app.deployment_spec.return_value)
                    next(v for v in pod['volumes'] if v['name'] == 'policy')['configMap']['optional'] = True
                    app.deployment_spec.return_value = pod
                    with self.assertRaisesRegex(app.InputError, 'Post-upgrade template'):
                        m.upgrade(app, c, args)
                    app.save_image_selection.assert_not_called()
                    app.probe_https.assert_not_called()
                    self.assertEqual([call.args[2] for call in m.reconcile.patch_object.call_args_list], ['deployment'])
                    self.assertEqual(json.loads(cfg.read_text()), c)
                    return
                if failure:
                    operation = m.reconcile.patch_object if failure == 'patch' else app.save_image_selection
                    operation.side_effect = OSError('synthetic response/persistence failure')
                    with self.assertRaises(OSError):
                        m.upgrade(app, c, args)
                    self.assertIn('Upgrade incomplete', output.getvalue())
                    self.assertIn('Deployment/gateway', output.getvalue())
                    self.assertNotIn('Planned upgrade verified', output.getvalue())
                    if failure == 'patch':
                        app.save_image_selection.assert_not_called()
                    else:
                        self.assertIn('Namespace fingerprint', output.getvalue())
                    self.assertEqual(json.loads(cfg.read_text()), c)
                    return
                clock = [0.0]
                def sleep(seconds):
                    clock[0] += seconds
                stack.enter_context(patch('time.monotonic', side_effect=lambda: clock[0]))
                stack.enter_context(patch('time.sleep', side_effect=sleep))
                if transient_https:
                    def probe(desired):
                        app.save_image_selection.assert_not_called()
                        self.assertFalse(any(call.args[2] == 'namespace'
                                             for call in m.reconcile.patch_object.call_args_list))
                        if app.probe_https.call_count == 1:
                            raise app.InputError('HTTPS status not 200')
                    app.probe_https.side_effect = probe
                self.assertEqual(m.upgrade(app,c,args),0)
                app.save_image_selection.assert_called_once_with(str(cfg),c,payload['desired'])
                self.assertEqual(app.probe_https.call_count, 2 if transient_https else 1)
                if transient_https:
                    self.assertGreater(clock[0], 0)
                    self.assertLessEqual(clock[0], 120)
                if feature:
                    operations = [op for call in m.reconcile.patch_object.call_args_list
                                  if call.args[2] == 'deployment' for op in call.args[5]]
                    volumes = next(op['value'] for op in operations if op['path'] == '/spec/template/spec/volumes')
                    volume = 'ansible-bootstrap' if field == 'ansible_bootstrap' else 'ssh-bootstrap'
                    self.assertEqual(any(v['name'] == volume for v in volumes), c[field] == 'enabled')
                if persist:
                    self.assertEqual(app.load(cfg), payload['desired'])
                    self.assertEqual(cfg.stat().st_mode & 0o777, 0o600)
                    self.assertEqual(set(Path(td).iterdir()), {cfg, path})

    def test_upgrade_checks_failed_health_without_saving_or_rollback(self):
        import maintenance_core as m
        c=dict(CONFIG)
        selected={'image':app.IMAGE.replace('v1.0.2','v1.0.3'),'image_amd64_digest':'sha256:'+'a'*64,'image_arm64_digest':'sha256:'+'b'*64}
        objects=app.render(c)
        stamps={o['kind'].lower()+'/'+o['metadata']['name']:['uid','1'] for o in objects}
        snap={'config':c,'password':'gateway-basic','objects':objects,'stamps':stamps}
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'p.json'; cfg=Path(td)/'instance.json'
            Path(td).chmod(0o700)
            cfg.write_text(json.dumps(c)); cfg.chmod(0o600)
            args=SimpleNamespace(version='v1.0.3',latest_stable=False,output=str(path),config=str(cfg),plan=str(path))
            with patch.object(m,'snapshot',return_value=snap),patch.object(m,'resolve',return_value=selected),contextlib.redirect_stdout(io.StringIO()): m.plan(app,c,args)
            desired_objects=app.revision_objects(m.read_plan(app,path)['desired'],'gateway-basic')
            cms={o['metadata']['name']:o for o in desired_objects if o['kind']=='ConfigMap'}
            def lookup(c,kind,name,fields,**kwargs):
                if fields == ['binaryData', 'data']: return '|' + json.dumps(cms[name]['data'])
                if fields==['status.readyReplicas','status.updatedReplicas','spec.replicas']: return '1|1|1'
                return c['installation_id']+'|true'
            with contextlib.ExitStack() as stack:
                for obj,name,kwargs in [(m,'snapshot',{'return_value':snap}),(m,'confirm',{}),(app,'feature_preflight',{}),(app,'object_exists',{'return_value':False}),(app,'lookup',{'side_effect':lookup}),(app,'kube',{'return_value':''}),(m.reconcile,'stamp',{'return_value':['uid','1']}),(m.reconcile,'patch_object',{'return_value':['uid','2']}),(app,'deployment_spec',{'return_value':next(o for o in desired_objects if o['kind']=='Deployment')['spec']['template']['spec']}),(app,'probe_https',{'side_effect':app.InputError('unhealthy')}),(app,'verify_release',{}),(app,'save_image_selection',{})]: stack.enter_context(patch.object(obj,name,**kwargs))
                output=stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                clock = [0.0]
                def sleep(seconds):
                    clock[0] += seconds
                stack.enter_context(patch('time.monotonic', side_effect=lambda: clock[0]))
                stack.enter_context(patch('time.sleep', side_effect=sleep))
                with self.assertRaisesRegex(app.InputError, 'unhealthy'):
                    m.upgrade(app,c,args)
                self.assertEqual(clock[0], 120)
                self.assertGreater(app.probe_https.call_count, 1)
                app.save_image_selection.assert_not_called()
                self.assertEqual(json.loads(cfg.read_text()), c)
                self.assertIn('Upgrade incomplete',output.getvalue())
                self.assertIn('no automatic image rollback or data restore', output.getvalue())
                self.assertFalse(any(call.args[2] == 'namespace' for call in m.reconcile.patch_object.call_args_list))
                self.assertEqual(sum(call.args[2] == 'deployment' for call in m.reconcile.patch_object.call_args_list), 1)
                self.assertFalse(any('undo' in call.args for call in app.kube.call_args_list))

    def test_revision_guard_rejects_replaced_gateway_even_if_ready(self):
        import maintenance_core as m
        self.assertTrue(hasattr(m,'guard_revision'), 'Post-rollout revision guard required')
        with patch.object(m.reconcile,'stamp',return_value=['replacement','2']), self.assertRaises(app.InputError):
            m.guard_revision(app,dict(CONFIG),{'deployment/gateway':['original','1']},allow_rollout=True)
        with patch.object(m.reconcile,'stamp',return_value=['original','2']):
            m.guard_revision(app,dict(CONFIG),{'deployment/gateway':['original','1']},allow_rollout=True)
            with self.assertRaises(app.InputError):
                m.guard_revision(app,dict(CONFIG),{'secret/gateway-basic':['original','1']},allow_rollout=True)

    def test_upgrade_refuses_unpersistable_config_before_cluster(self):
        import maintenance_core as m
        with tempfile.TemporaryDirectory() as td:
            directory=Path(td); directory.chmod(0o755)
            cfg=directory/'instance.json'; cfg.write_text(json.dumps(CONFIG)); cfg.chmod(0o600)
            plan=directory/'p.json'; m.write_plan(app,plan,{'schema':1,'config':dict(CONFIG)})
            with patch.object(m,'snapshot',side_effect=AssertionError('cluster touched')), self.assertRaises(app.InputError):
                m.upgrade(app,dict(CONFIG),SimpleNamespace(plan=str(plan),config=str(cfg)))

    def test_snapshot_rejects_race_during_baseline_verification(self):
        import maintenance_core as m
        c=dict(CONFIG); objects=app.render(c)
        initial={'namespace/'+c['namespace']:['uid','1'],'deployment/gateway':['uid','1']}
        with patch.object(m,'ownership',return_value=initial),patch.object(app,'lookup',return_value=c['installation_id']+'|true'),patch.object(m.reconcile,'baseline',return_value=(c,'gateway-basic',objects)),patch.object(app,'deployment_spec',return_value={}),patch.object(app,'reviewed_feature_baseline',return_value=objects),patch.object(app,'verify_release'),patch.object(m.reconcile,'stamp',return_value=['uid','2']), self.assertRaisesRegex(app.InputError,'changed'):
            m.snapshot(app,c)

    def test_upgrade_stale_configuration_stops_before_cluster(self):
        import maintenance_core as m
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'plan.json'
            m.write_plan(app,path,{'schema':1,'config':dict(CONFIG, public_url='https://other.example.com')})
            with patch.object(app,'kube') as kube, self.assertRaises(app.InputError):
                m.upgrade(app,dict(CONFIG),SimpleNamespace(plan=str(path)))
            kube.assert_not_called()
