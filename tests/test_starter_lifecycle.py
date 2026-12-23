"""MS4 first-install ownership and runtime preservation (offline fixtures)."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_ms1 import CONFIG, app


class StarterLifecycle(unittest.TestCase):
    def test_delivery_is_sealed_before_gateway_and_never_repairs_files(self):
        import starter_copy as copy
        files = {'SOUL.md': 'architect', 'skills/tbo-demo/SKILL.md': 'demo'}
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            args = home, CONFIG['installation_id'], 'ab' * 16, 'architect', files
            copy.deliver(*args)
            self.assertEqual((home / 'SOUL.md').read_text(), 'architect')
            (home / 'SOUL.md').write_text('my identity')
            (home / 'skills/tbo-demo/SKILL.md').unlink()
            (home / 'memories').mkdir()
            (home / 'memories/USER.md').write_text('my preference')
            copy.deliver(*args)
            self.assertEqual((home / 'SOUL.md').read_text(), 'my identity')
            self.assertFalse((home / 'skills/tbo-demo/SKILL.md').exists())
            self.assertEqual((home / 'memories/USER.md').read_text(), 'my preference')

    def test_no_receipt_never_makes_populated_storage_fresh(self):
        import starter_copy as copy
        with tempfile.TemporaryDirectory() as tmp:
            h = Path(tmp)
            (h / '.hermes-setup-id').write_text(CONFIG['installation_id'])
            with self.assertRaisesRegex(ValueError, 'nonempty'):
                copy.deliver(h, CONFIG['installation_id'], 'ab'*16, 'architect', {'SOUL.md':'new'})
            self.assertFalse((h/'SOUL.md').exists())

    def test_interrupted_publication_resumes_exact_transaction_only(self):
        import os

        import starter_copy as copy
        files = {'SOUL.md': 'architect', 'skills/tbo-demo/SKILL.md': 'demo'}
        with tempfile.TemporaryDirectory() as tmp:
            h = Path(tmp)
            args = h, CONFIG['installation_id'], 'ab'*16, 'architect', files
            real = os.link
            def interrupted(src, dest):
                if dest.name == 'SKILL.md':
                    raise InterruptedError
                real(src, dest)
            with patch.object(os, 'link', side_effect=interrupted), self.assertRaises(InterruptedError):
                copy.deliver(*args)
            self.assertFalse((h/'skills/tbo-demo/SKILL.md').exists())
            (h/'SOUL.md').write_text('my edit')
            for changed in ((h, args[1], '00'*16, *args[3:]), (*args[:-1], {'SOUL.md':'different'})):
                with self.assertRaisesRegex(ValueError, 'nonempty'):
                    copy.deliver(*changed)
            copy.deliver(*args)
            self.assertEqual((h/'SOUL.md').read_text(), 'my edit')
            self.assertEqual((h/'skills/tbo-demo/SKILL.md').read_text(), 'demo')

    def test_cold_archive_preserves_customized_home_and_no_gateway_reseed(self):
        import maintenance_backup_payload as payload
        import starter_copy as copy
        import starter_install as seed
        import volumes
        with tempfile.TemporaryDirectory() as tmp:
            h, stage, restore = (Path(tmp)/name for name in ('home','stage','restore'))
            for d in (h, stage, restore):
                d.mkdir()
            copy.deliver(h, CONFIG['installation_id'], 'ab'*16, 'architect',
                         {'SOUL.md':'starter','skills/tbo-demo/SKILL.md':'demo'})
            (h/'SOUL.md').write_text('operator')
            (h/'skills/tbo-demo/SKILL.md').unlink()
            (h/'memories').mkdir()
            (h/'memories/MEMORY.md').write_text('remember')
            evidence = payload.pack(h, stage, 16*1024*1024)
            payload.restore(restore, stage, evidence)
            volumes.prepare(restore, CONFIG['installation_id'], 10000, 10000)
            with patch.object(seed, 'preflight', side_effect=AssertionError('unexpected starter catalog read')):
                self.assertIsNone(seed.plan(app, CONFIG, app.render(CONFIG), True, True))
                with patch.object(app, 'lookup', return_value=''):
                    self.assertIsNone(seed.plan(app, CONFIG, app.render(CONFIG), True, False))
            self.assertEqual((restore/'SOUL.md').read_text(), 'operator')
            self.assertFalse((restore/'skills/tbo-demo/SKILL.md').exists())
            self.assertEqual((restore/'memories/MEMORY.md').read_text(), 'remember')

    def test_invalid_fresh_selection_fails_install_before_write(self):
        import starter
        c = dict(CONFIG, starter_role=starter.ARCHITECT)
        with (contextlib.redirect_stdout(io.StringIO()), patch('reconcile.handle', return_value=False),
              patch.object(app,'require_single_layout'), patch.object(app,'namespace_state', return_value=False),
              patch.object(app,'select_install_image', return_value=c),
              patch.object(app,'lookup', side_effect=lambda c,k,n,*a,**kw:n), patch.object(app,'kube') as kube,
              patch.object(starter,'resolve', side_effect=starter.StarterError('both: source-A and source-B')),
              self.assertRaisesRegex(app.InputError, 'source-A and source-B')):
            app.install(c, SimpleNamespace(confirm='default/test',password_stdin=False), app.render(c))
        kube.assert_not_called()

    def test_create_resume_and_seal_before_deployment(self):
        import starter
        import starter_copy as copy
        import starter_install as seed
        c = dict(CONFIG, starter_role=starter.ARCHITECT)
        content = {'SOUL.md':'literal $$ and $(HOME)', 'workspace/AGENTS.md':'guide'}
        store = {}
        events = []
        with tempfile.TemporaryDirectory() as tmp:
            h = Path(tmp)
            def lookup(c, kind, name, fields, **kw):
                if kind in ('storageclass','ingressclass'):
                    return name
                obj = store[{'pvc':'PersistentVolumeClaim','namespace':'Namespace'}[kind]]
                def field(key):
                    value = obj
                    for part in key.split('.'):
                        value = value.get(part,'')
                    return value
                return '|'.join(field(key) for key in fields)
            def kube(c, verb, *args, data=None):
                if verb == 'get':
                    self.assertEqual(args[:2], ('pod',seed.POD))
                    return json.dumps(store['Pod']) if 'Pod' in store else ''
                if verb == 'create':
                    obj = json.loads(data)
                    k = obj['kind']
                    self.assertNotIn(k, store)
                    store[k] = obj
                    obj['metadata'].update(uid=k+'-uid',resourceVersion='1')
                    events.append('create '+k)
                    if k == 'Namespace':
                        obj['status'] = {'phase':'Active'}
                    if k == 'Pod':
                        cmd = obj['spec']['containers'][0]['command']
                        copy.deliver(h, *cmd[-4:-1], copy.decode(cmd[-1]))
                        obj['status'] = {'phase':'Succeeded'}
                        raise InterruptedError('lost create response')
                    if k == 'Deployment':
                        self.assertNotIn('Pod',store)
                        self.assertTrue(store['Namespace']['metadata']['annotations'][seed.ANNOTATION].startswith('complete:'))
                    return k
                if verb == 'delete':
                    self.assertEqual(json.loads(data)['preconditions'], {'uid':'Pod-uid','resourceVersion':'1'})
                    del store['Pod']
                    events.append('delete Pod')
                    return ''
                if verb == 'patch':
                    self.assertEqual(args[:2], ('namespace',c['namespace']))
                    ops = json.loads(args[args.index('-p')+1])
                    ann = store['Namespace']['metadata']['annotations']
                    self.assertEqual([o['value'] for o in ops[:3]], ['Namespace-uid','1',ann[seed.ANNOTATION]])
                    ann[ops[3]['path'].split('/')[-1]] = ops[3]['value']
                    return 'Namespace-uid|2'
                self.assertEqual(verb, 'rollout')
                return ''
            args = SimpleNamespace(confirm='default/test',password_stdin=False)
            with (contextlib.redirect_stdout(io.StringIO()), patch('reconcile.handle', return_value=False),
                  patch.object(app,'require_single_layout'), patch.object(app,'namespace_state',side_effect=lambda *a: 'Namespace' in store),
                  patch.object(app,'select_install_image',return_value=c), patch.object(app,'verify_release'),
                  patch.object(app,'object_exists',side_effect=lambda c,o:store.get(o['kind'],{}).get('metadata',{}).get('name') == o['metadata']['name']),
                  patch.object(app,'basic_secret',return_value=app.resource(c,'Secret','gateway-basic')),
                  patch.object(app,'lookup',side_effect=lookup), patch.object(app,'kube', side_effect=kube),
                  patch.object(starter,'resolve',return_value=content)):
                with self.assertRaises(InterruptedError):
                    app.install(c,args,app.render(c))
                self.assertNotIn('Deployment',store)
                self.assertEqual((h/'SOUL.md').read_text(),content['SOUL.md'])
                (h/'SOUL.md').write_text('kept')
                (h/'workspace/AGENTS.md').unlink()
                claim = store['PersistentVolumeClaim']['metadata']
                claim['uid'] = 'replacement'
                before = list(events)
                with self.assertRaisesRegex(app.InputError, 'removed or replaced'):
                    app.install(c,args,app.render(c))
                self.assertEqual(events, before)
                claim['uid'] = 'PersistentVolumeClaim-uid'
                app.install(c,args,app.render(c))
            self.assertEqual(events.count('create Pod'),1)
            self.assertLess(events.index('delete Pod'), events.index('create Deployment'))
            self.assertEqual((h/'SOUL.md').read_text(),'kept')
            self.assertFalse((h/'workspace/AGENTS.md').exists())

    def test_reviewed_ansible_archives_remain_restorable(self):
        import re

        # Freeze the previous public skill instead of deriving it from today's seed.
        skill = (Path(__file__).parent / 'fixtures' / 'ansible-skill-ms4.txt').read_text()
        earlier = re.sub(r'## Placement and closeout\n.*?(?=## Missing modules)', '', skill, flags=re.DOTALL)
        for content, suffix in [(earlier, '912e96263d2f76b8'), (skill, '3da59bcd471c9fcd')]:
            with self.subTest(revision=suffix):
                self.assert_reviewed_archive(content, suffix)

    def previous_ansible_objects(self, objects, content, suffix):
        import hashlib
        addon = next(o for o in objects if o['kind'] == 'ConfigMap' and 'templates.json' in o['data'])
        templates = json.loads(addon['data']['templates.json'])
        key = 'skills/tbo-ansible/SKILL.md'
        templates[key] = content
        addon['data']['templates.json'] = json.dumps(templates, sort_keys=True)
        name = 'gateway-ansible-' + hashlib.sha256(json.dumps(addon['data'], sort_keys=True).encode()).hexdigest()[:16]
        self.assertEqual(name, 'gateway-ansible-' + suffix)
        addon['metadata']['name'] = name
        pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
        next(v['configMap'] for v in pod['volumes'] if v['name']=='ansible-bootstrap')['name'] = name
        return addon, pod

    def assert_reviewed_archive(self, content, suffix):
        import maintenance_backup_restore as restore
        c = dict(CONFIG, ansible_bootstrap='enabled')
        objects = app.render(c)
        addon, _ = self.previous_ansible_objects(objects, content, suffix)
        inventory = {(('deployments.apps' if o['kind']=='Deployment' else o['kind'].lower()+'s'),o['metadata']['name']):o for o in objects}
        self.assertEqual(restore.verify_config_objects(app, c, inventory)[0], c)
        addon['data']['templates.json'] += ' '
        with self.assertRaises(ValueError):
            restore.verify_config_objects(app, c, inventory)

    def test_v061_ansible_policy(self):
        # Exact public v0.6.1 source (1da3a066), independent of today's seed.
        skill = (Path(__file__).parent / 'fixtures' / 'ansible-skill-v061.txt').read_text()
        suffix = 'ab57a8f08d142d58'
        self.assert_reviewed_archive(skill, suffix)
        self.assert_backup_reconciliation_and_upgrade_plan(skill, suffix)

    def test_pre_consolidation_ansible_policy(self):
        # Public source d18db5b, not the current seed.
        skill = (Path(__file__).parent / 'fixtures' / 'ansible-skill-d18db5b.txt').read_text()
        suffix = 'd03265fcfbfcd1ec'
        self.assert_reviewed_archive(skill, suffix)
        self.assert_backup_reconciliation_and_upgrade_plan(skill, suffix)

    def test_ms4_backup_reconciliation_and_upgrade_plan(self):
        skill = (Path(__file__).parent / 'fixtures' / 'ansible-skill-ms4.txt').read_text()
        self.assert_backup_reconciliation_and_upgrade_plan(skill, '3da59bcd471c9fcd')

    def assert_backup_reconciliation_and_upgrade_plan(self, skill, suffix):
        import maintenance_backup as backup
        import maintenance_core as maintenance
        import reconcile

        c = dict(CONFIG, ansible_bootstrap='enabled', ssh_keygen='disabled')
        deployed = app.revision_objects(c)
        addon, pod = self.previous_ansible_objects(deployed, skill, suffix)
        resources = {(o['kind'], o['metadata']['name']): o for o in deployed}

        def lookup(config, kind, name, fields):
            if kind == 'configmap':
                self.assertEqual(name, addon['metadata']['name'])
                return json.dumps(addon['data'])
            if kind == 'secret':
                return c['installation_id'] + '|true'
            self.assertEqual(kind, 'deployment')
            return 'uid|version' if 'metadata.uid' in fields else 'gateway-policy'

        def baseline(*args):
            return dict(c), 'gateway-basic', app.revision_objects(c)

        def kube(config, action, kind, name, *args):
            self.assertEqual(action, 'get')
            return json.dumps(resources[kind, name])

        selected = {'image': app.IMAGE, 'image_amd64_digest': 'sha256:' + 'a' * 64,
                    'image_arm64_digest': 'sha256:' + 'b' * 64}
        with (patch.object(app, 'lookup', side_effect=lookup), patch.object(app, 'kube', side_effect=kube),
              patch.object(app, 'deployment_spec', return_value=pod),
              patch.object(reconcile, 'baseline', side_effect=baseline),
              patch.object(app, 'verify_release') as verify,
              patch.object(app, 'approve', side_effect=app.InputError('approval boundary')),
              patch.object(maintenance, 'ownership', return_value={}),
              patch.object(reconcile, 'stamp', return_value='unchanged'),
              patch.object(maintenance, 'resolve', return_value=selected),
              tempfile.TemporaryDirectory() as td, contextlib.redirect_stdout(io.StringIO())):
            self.assertEqual(backup.capture_configuration(app, c), c)
            with self.assertRaisesRegex(app.InputError, 'approval boundary'):
                app.reconcile_features(c, app.revision_objects(c), SimpleNamespace(),
                                       render_fn=app.revision_objects)
            verify.assert_called_once_with(c, deployed)
            path = Path(td) / 'plan.json'
            args = SimpleNamespace(version=None, latest_stable=False, output=str(path),
                                   config=str(Path(td) / 'instance.json'))
            maintenance.plan(app, c, args)
            self.assertIn('bootstrap/source policy', maintenance.read_plan(app, path)['changes'])
            addon['data']['templates.json'] += ' '
            with self.assertRaisesRegex(app.InputError, 'Unrecognized previous feature policy'):
                backup.capture_configuration(app, c)

    def test_role_alone_cannot_trigger_maintenance_upgrade(self):
        import maintenance_core as maintenance
        import starter
        selected = {'image': app.IMAGE, 'image_amd64_digest': 'sha256:'+'1'*64, 'image_arm64_digest': 'sha256:'+'2'*64}
        old = dict(CONFIG, **selected)
        desired = dict(old, starter_role=starter.ADMINISTRATOR)
        snapshot = {'config': old, 'password': 'gateway-basic', 'objects': app.revision_objects(old)}
        output = io.StringIO()
        with (contextlib.redirect_stdout(output), patch.object(maintenance,'snapshot',return_value=snapshot),
              patch.object(maintenance,'resolve',return_value=selected), patch.object(maintenance,'write_plan') as writer,
              patch.object(starter,'resolve',side_effect=AssertionError('upgrade inspected starter'))):
            self.assertEqual(maintenance.plan(app, desired, SimpleNamespace(version=None,latest_stable=False)), 0)
        writer.assert_not_called()
        self.assertIn('Nothing to upgrade',output.getvalue())
        self.assertIn('initiate it from an agent session',output.getvalue())

    def test_role_does_not_change_controller_or_release_identity(self):
        c = dict(CONFIG, starter_role='universal-system-architect')
        self.assertEqual(app.render(c), app.render(CONFIG))
        self.assertEqual(app.revision_objects(c), app.revision_objects(CONFIG))
