"""Credential-free authentication revision contract tests."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
from test_cli import BASE


class AuthRevision(unittest.TestCase):
    def test_revision_disables_inactive_auth_and_retains_signer(self):
        c = dict(BASE, installation_id='1'*32)
        docs = app.revision_objects(c, 'gateway-password-fixture')
        cm = next(o for o in docs if o['kind'] == 'ConfigMap')
        self.assertTrue(cm['metadata']['name'].startswith('gateway-policy-'))
        settings = json.loads(cm['data']['config.yaml'])
        self.assertIn('dashboard_auth/self_hosted', settings['plugins']['disabled'])
        pod = next(o for o in docs if o['kind'] == 'Deployment')['spec']['template']['spec']
        self.assertIn({'name': 'HERMES_DASHBOARD_BASIC_AUTH_PASSWORD', 'value': ''}, pod['containers'][0]['env'])
        refs = {e['name']: e['valueFrom']['secretKeyRef'] for e in pod['containers'][0]['env'] if 'valueFrom' in e}
        self.assertEqual(refs['HERMES_DASHBOARD_BASIC_AUTH_SECRET']['name'], 'gateway-basic')
        self.assertEqual(refs['HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH']['name'], 'gateway-password-fixture')
        c.pop('username'); c.update(mode='oidc', issuer='https://id.example.test', client_id='fixture')
        docs = app.revision_objects(c)
        cm = next(o for o in docs if o['kind'] == 'ConfigMap')
        self.assertIn('dashboard_auth/basic', json.loads(cm['data']['config.yaml'])['plugins']['disabled'])
        pod = next(o for o in docs if o['kind'] == 'Deployment')['spec']['template']['spec']
        self.assertFalse(any('BASIC_AUTH' in e['name'] for e in pod['containers'][0]['env']))

    def test_legacy_absent_proxy_field_is_preserved_in_baseline(self):
        from unittest.mock import patch

        import reconcile
        old = dict(BASE, installation_id='1'*32)
        old.pop('trusted_proxies')
        c = dict(old, trusted_proxies='192.0.2.20/32')
        objects = app.render(old)
        def lookup(c, kind, name, fields, **kw):
            if fields == ['metadata.labels.' + app.OWNER, 'immutable']:
                return old['installation_id'] + '|true'
            if fields == ['data']:
                return json.dumps(objects[1]['data'])
            if kind == 'namespace':
                return objects[0]['metadata']['annotations']['hermes-setup-config']
            return old['username']
        with patch.object(app, 'lookup', side_effect=lookup):
            restored, _, _ = reconcile.baseline(app, c, 'gateway-policy')
        self.assertEqual(restored, dict(old, skills_write_approval=True))

    def test_registration_required_before_network(self):
        from unittest.mock import patch

        import reconcile
        c = dict(BASE, mode='oidc', issuer='https://id.example.test', client_id='fixture')
        c.pop('username')
        with patch('reconcile.http.client.HTTPSConnection') as network:
            with self.assertRaisesRegex(app.InputError, 'Register'):
                reconcile.discovery(app, c)
            network.assert_not_called()

    def test_corrupted_revision_is_rejected(self):
        from unittest.mock import patch

        import reconcile
        c = dict(BASE, installation_id='1'*32)
        cm = app.revision_objects(c)[1]
        cm['data']['config.yaml'] += ' '
        with (
            patch.object(app, 'lookup', side_effect=[c['installation_id'] + '|true', json.dumps(cm['data'])]),
            self.assertRaisesRegex(app.InputError, 'digest drift'),
        ):
            reconcile.baseline(app, c, cm['metadata']['name'])

    def test_review_race_and_unsupported_change_never_write(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        import reconcile
        old = dict(BASE, installation_id='1'*32)
        before = app.render(old)
        pod = next(o for o in before if o['kind'] == 'Deployment')['spec']['template']['spec']
        def lookup(c, kind, name, fields, **kw):
            if kind == 'namespace':
                return '|'.join([old['namespace'], old['installation_id'], before[0]['metadata']['annotations']['hermes-setup-config'], 'Active'])
            if kind == 'deployment':
                return 'gateway-policy'
            if kind == 'secret':
                return old['installation_id'] + '|true|Opaque'
            raise AssertionError('unexpected query')
        for change, race in [({'trusted_proxies': '192.0.2.20/32'}, True),
                             ({'storage_size': '20Gi'}, False),
                             ({'image': app.IMAGE.replace('08cb', 'ffff')}, False)]:
            desired = dict(old, **change)
            calls = []
            def version(*args, calls=calls, race=race):
                calls.append(args)
                return ['uid', 'changed' if race and len(calls) > 4 else 'rv']
            with self.subTest(change=change), patch.object(app, 'lookup', side_effect=lookup), \
                 patch('reconcile.baseline', return_value=(old, 'gateway-basic', before)), \
                 patch('reconcile.stamp', side_effect=version), \
                 patch.object(app, 'verify_release'), patch.object(app, 'deployment_spec', return_value=pod), \
                 patch.object(app, 'object_exists', return_value=True), patch.object(app, 'kube') as kube:
                with self.assertRaises(app.InputError):
                    reconcile.handle(app, desired, SimpleNamespace(confirm='lab/hermes-lab', password_stdin=False), app.render(desired))
                kube.assert_not_called()

    def test_patch_has_uid_and_version_preconditions(self):
        from unittest.mock import patch

        import reconcile
        with patch.object(app, 'kube', return_value='same-uid|next-rv') as kube:
            self.assertEqual(reconcile.patch_object(app, BASE, 'deployment', 'gateway', ['same-uid', 'rv'], []), ['same-uid', 'next-rv'])
            operations = json.loads(kube.call_args.args[6])
            self.assertEqual([o['path'] for o in operations], ['/metadata/uid', '/metadata/resourceVersion'])
            self.assertEqual([o['op'] for o in operations], ['test', 'test'])

if __name__ == '__main__':
    unittest.main()
