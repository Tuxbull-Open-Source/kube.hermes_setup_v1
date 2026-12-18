"""Offline compatibility and opt-in contracts for the managed Webapp policy."""
import json
import unittest
from test_ms1 import CONFIG, app
import maintenance_core as core
import reconcile
from unittest.mock import patch

NAME = 'gateway-session-token-' + 'a' * 24
OIDC = dict(CONFIG, mode='oidc', issuer='https://id.example.test', client_id='hermes')
del OIDC['username']


class Policy(unittest.TestCase):
    def test_legacy_manifests(self):
        # Golden hashes from main 3fba0d3 (including the literal probe script).
        for c in (CONFIG, dict(CONFIG, session_token_auth=False)):
            self.assertEqual(core.digest(app.render(c)), 'ed2c0f9c790972533734b9c9b78da6b59ec36c3431b9931299190b077c7ad9df')
            self.assertEqual(core.digest(app.revision_objects(c)), '42aeaa323decaa62fa6305f2ae92a51e588ed7ce5714d6f17e3069b63bb9cca2')

    def test_feature_objects_preserve_original_policy_without_release(self):
        policy = app.render(CONFIG)[1]
        self.assertNotIn('release.json', policy['data'])
        for c in (CONFIG, dict(CONFIG, session_token_auth=False)):
            objects = reconcile.feature_objects(app, c, 'gateway-basic', policy)
            self.assertEqual(objects[1], policy)
            pod = next(x for x in objects if x['kind'] == 'Deployment')['spec']['template']['spec']
            volume = next(v for v in pod['volumes'] if v['name'] == 'policy')
            self.assertEqual(volume['configMap']['name'], 'gateway-policy')

    def test_opt_in(self):
        for base in (CONFIG, OIDC):
            c = dict(base, session_token_auth=True)
            with self.assertRaises(app.InputError):
                app.revision_objects(c)
            objects = app.revision_objects(c, session_token_secret=NAME)
            policy = json.loads(objects[1]['data']['config.yaml'])
            self.assertTrue(policy['dashboard']['session_token_auth']['enabled'])
            disabled = policy['plugins']['disabled']
            self.assertNotIn('dashboard_auth/session_token', disabled)
            self.assertIn('dashboard_auth/' + ('basic' if base == OIDC else 'self_hosted'), disabled)
            pod = next(x for x in objects if x['kind'] == 'Deployment')['spec']['template']['spec']
            self.assertNotIn('session-token', str(pod['initContainers'][0]['volumeMounts']))
            self.assertEqual(app.token_reference(objects), NAME)
            gateway = pod['containers'][0]
            self.assertIn({'name': 'HERMES_DASHBOARD_SESSION_TOKEN', 'value': 'file:/run/secrets/hermes/session-token'}, gateway['env'])
            self.assertTrue(next(m for m in gateway['volumeMounts'] if m['name'] == 'session-token')['readOnly'])
            self.assertTrue(app.providers_match(c, ['session-token', app.provider(c)]))
            for invalid in ([app.provider(c)], ['session-token'] * 2, ['session-token', app.provider(c), 'other'], None):
                self.assertFalse(app.providers_match(c, invalid))
            with patch.object(app, 'lookup', side_effect=[c['installation_id'] + '|true', json.dumps(objects[1]['data']), 'home policy session-token']):
                old, _, previous = reconcile.baseline(app, c, objects[1]['metadata']['name'])
            self.assertEqual(previous, objects)
            self.assertTrue(old['session_token_auth'])
