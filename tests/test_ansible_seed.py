"""Create-only instance skill/workspace seed and narrow revision transition."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import ansible_bootstrap as addon
import installer as app
from test_ms1 import CONFIG


class Seed(unittest.TestCase):
    def objects(self, enabled=True):
        return app.render(dict(CONFIG, workspace_size='10Gi',
                               ansible_bootstrap='enabled' if enabled else 'disabled'))

    def templates(self):
        return json.loads(next(o['data']['templates.json'] for o in self.objects()
                               if o['metadata']['name'].startswith('gateway-ansible-')))

    def test_disabled_has_no_seed_or_bootstrap(self):
        objects = self.objects(False)
        self.assertFalse(any(o['metadata']['name'].startswith('gateway-ansible-') for o in objects))
        self.assertNotIn('tbo-ansible', json.dumps(objects))
        self.assertNotIn('workspace/ansible/AGENTS.md', json.dumps(objects))
        pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
        self.assertNotIn('/opt/data/ansible/bin', str(pod['containers'][0]['command']))
        self.assertNotIn('ansible_bootstrap.py', json.dumps(pod))

    def test_enabled_seed_valid_paths_and_skill(self):
        templates = self.templates()
        self.assertIn('workspace/ansible/README.md', templates)
        agents = Path(app.__file__).resolve().parents[1] / 'examples/bootstrap-shared/workspace/ansible/AGENTS.md'
        self.assertEqual(templates['workspace/ansible/AGENTS.md'], agents.read_text())
        skill = templates['skills/tbo-ansible/SKILL.md']
        header, body = skill[4:].split('\n---\n', 1)
        self.assertTrue(skill.startswith('---\n'))
        self.assertIn('name: tbo-ansible', header)
        description = next(l.split(': ', 1)[1].strip('"') for l in header.splitlines()
                           if l.startswith('description:'))
        self.assertLessEqual(len(description), 60)
        self.assertTrue(body.strip())
        self.assertNotIn('profiles/', '\n'.join(templates))
        for path in templates:
            self.assertTrue(path.startswith('workspace/ansible/') or path in ('skills/tbo-ansible/SKILL.md', 'home/.profile', 'home/.bash_profile', 'home/.bashrc'))
            self.assertNotIn('..', Path(path).parts)
        for target in ['inventory/hosts.ini', 'playbooks/ping-local.yml',
                       'roles/requirements.yml', 'collections/requirements.yml']:
            self.assertIn('workspace/ansible/' + target, templates)

    def test_create_preserve_custom_files_and_repeat_no_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with (patch.object(addon, 'HOME', home),
                  patch.object(addon, 'existing_environment', return_value=True)):
                addon.bootstrap(self.templates())
                agents = home / 'workspace/ansible/AGENTS.md'
                self.assertEqual(agents.read_text(), self.templates()['workspace/ansible/AGENTS.md'])
                self.assertEqual(agents.stat().st_mode & 0o777, 0o600)
                custom = ['workspace/ansible/AGENTS.md', 'skills/tbo-ansible/SKILL.md', 'workspace/ansible/README.md',
                          'workspace/ansible/ansible.cfg', 'workspace/ansible/inventory/hosts.ini',
                          'home/.bash_profile', 'home/.profile', 'home/.bashrc']
                for name in custom:
                    (home / name).write_text('operator-owned\n')
                def snapshot():
                    return {str(p.relative_to(home)): (p.stat().st_ino, p.stat().st_mtime_ns,
                            p.stat().st_mode, p.read_bytes() if p.is_file() else None)
                            for p in home.rglob('*')}
                before = snapshot()
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    addon.bootstrap(self.templates())
                self.assertIn('0 files created', output.getvalue())
                self.assertEqual(snapshot(), before)
                # Rendering disabled cannot remove persistent user content.
                self.objects(False)
                self.assertEqual(snapshot(), before)

    def test_unsafe_seed_stops_before_environment_or_writes(self):
        for path in ['profiles/other/skills/tbo-ansible/SKILL.md', '/etc/test',
                     'workspace/ansible/../../auth.json']:
            with tempfile.TemporaryDirectory() as tmp:
                with (patch.object(addon, 'HOME', Path(tmp)),
                      patch.object(addon, 'existing_environment') as check,
                      self.assertRaisesRegex(ValueError, 'Invalid template')):
                    addon.bootstrap({path: 'no'})
                check.assert_not_called()
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_reviewed_pre_dependency_revision_reconciles(self):
        self.test_reviewed_pre_agents_revision_reconciles(with_agents=True)

    def test_reviewed_pre_agents_revision_reconciles(self, with_agents=False):
        import copy
        import hashlib
        c = dict(CONFIG, workspace_size='10Gi', ansible_bootstrap='enabled')
        objects = self.objects()
        policy = next(o for o in objects if o['metadata']['name'].startswith('gateway-ansible-'))
        previous_data = json.loads((Path(__file__).parent / 'fixtures/ansible-policy-v1.json').read_text())
        templates = json.loads(previous_data['templates.json'])
        if not with_agents:
            del templates['workspace/ansible/AGENTS.md']
        previous_data['templates.json'] = json.dumps(templates, sort_keys=True)
        digest = hashlib.sha256(json.dumps(previous_data, sort_keys=True).encode()).hexdigest()
        self.assertEqual(digest, 'eeedd504835abd5bd237ebcb22ea7ef6a2a02f9d05684052c5905462c9941224'
                         if with_agents else '190e41d846b8d1a0527581944a33001d3c935ef3cd0a8823549db17b858c04cc')
        old_name = 'gateway-ansible-' + digest[:16]
        actual = copy.deepcopy(next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec'])
        for volume in actual['volumes']:
            if volume['name'] == 'ansible-bootstrap':
                volume['configMap']['name'] = old_name
        def lookup(c, kind, name, fields, **kw):
            if fields == ['metadata.uid', 'metadata.resourceVersion']:
                return 'uid|rv'
            return json.dumps(previous_data if name == old_name else policy['data'])
        def verify(config, expected):
            expected_pod = next(o for o in expected if o['kind'] == 'Deployment')['spec']['template']['spec']
            if verify_mock.call_count == 1:
                self.assertEqual(expected_pod, actual)
        with (patch.object(app, 'deployment_spec', return_value=actual),
              patch.object(app, 'lookup', side_effect=lookup),
              patch.object(app, 'verify_release', side_effect=verify) as verify_mock,
              patch.object(app, 'object_exists', return_value=False),
              patch.object(app, 'kube', return_value='ok') as kube):
            app.reconcile_features(c, objects, type('Args', (), {'confirm': c['context'] + '/' + c['namespace']})())
        self.assertEqual(verify_mock.call_count, 2)
        self.assertEqual(sum(call.args[1] == 'patch' for call in kube.call_args_list), 1)

    def test_unknown_legacy_content_rejected_before_writes(self):
        for name in ['gateway-ansible-925d41c6f39af8cc', 'gateway-ansible-190e41d846b8d1a0',
                     'gateway-ansible-eeedd504835abd5b']:
            with self.subTest(policy=name):
                c = dict(CONFIG, workspace_size='10Gi', ansible_bootstrap='enabled')
                objects = self.objects()
                actual = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
                actual['volumes'][-1]['configMap']['name'] = name
                with (patch.object(app, 'deployment_spec', return_value=actual),
                      patch.object(app, 'lookup', return_value='{}'),
                      patch.object(app, 'kube') as kube,
                      self.assertRaisesRegex(app.InputError, 'Unrecognized previous')):
                    app.reconcile_features(c, self.objects(), type('Args', (), {'confirm': c['context'] + '/' + c['namespace']})())
                kube.assert_not_called()


if __name__ == '__main__':
    unittest.main()
