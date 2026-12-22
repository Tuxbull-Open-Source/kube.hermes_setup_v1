"""Synthetic session-token backup boundaries; no cluster access."""
import copy
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import maintenance_backup as b
import maintenance_backup_restore as restore
import test_maintenance_backup_restore as fixtures
from test_maintenance_backup_flow import API
from test_ms1 import CONFIG, app
from test_session_policy import OIDC

TOKEN = 'gateway-session-token-' + 'a'*24


class TokenAPI(API):
    excluded = 'true'

    def kube(self, c, *args, **kwargs):
        rows = super().kube(c, *args, **kwargs)
        if args[:2] == ('get', 'secrets'):
            assert args[-1].startswith('go-template=') and '.data' not in args[-1]
            return rows + f'\n{TOKEN}\ttoken-uid\t{self.excluded}'
        return rows


class TokenBackupTests(unittest.TestCase):
    def test_backup_omits_active_and_retired_token_secrets(self):
        for offline in (True, False):
            for enabled in (True, False):
                with self.subTest(offline=offline, enabled=enabled):
                    api = TokenAPI()
                    saved = dict(api.c, session_token_auth=enabled)
                    output = io.StringIO()
                    with patch.object(b, 'capture_configuration', return_value=saved), redirect_stdout(output):
                        b.create_backup(b.Client(api, api.c, 'velero'), api.c, 'rustfs', offline,
                                        confirm_namespace='test', note='test')
                    ann = api.backup['metadata']['annotations']
                    self.assertNotIn(TOKEN, json.dumps(ann))
                    self.assertIn('gateway-basic', ann[b.PREFIX+'inventory'])
                    self.assertEqual(json.loads(ann[b.PREFIX+'config']), saved)
                    if enabled:
                        self.assertIn('restore', output.getvalue())
                        self.assertIn('session-token', output.getvalue())
                        self.assertNotIn('blocked', output.getvalue())

    def test_unprotected_token_stops_capture_before_downtime(self):
        api = TokenAPI()
        api.excluded = '<no value>'
        with self.assertRaisesRegex(ValueError, 'exclude-from-backup'):
            b.preflight(b.Client(api, api.c, 'velero'), api.c, True)
        self.assertEqual(api.writes, [])


class TokenRestoreTests(unittest.TestCase):
    def test_refuse_token_enabled_annotation_without_mount(self):
        c, backup, objects, pvbs = fixtures.PlanTests().fixture()
        backup['metadata']['annotations'][b.PREFIX+'config'] = json.dumps(dict(c, session_token_auth=True))
        with self.assertRaisesRegex(ValueError, 'session-token.*disabled'):
            restore.validate_inventory(c, backup, objects, pvbs)

    def rendered(self, base, **flags):
        c = dict(base, session_token_auth=True, skills_write_approval=False, **flags)
        password = 'gateway-password-' + 'b'*24 if c['mode'] == 'username-password' else 'gateway-basic'
        objects = {}
        for obj in app.revision_objects(c, password, session_token_secret=TOKEN):
            if obj['kind'] == 'Namespace':
                continue
            resource = next(k for k, v in restore.RESOURCES.items() if v[1] == obj['kind'])
            objects[resource, obj['metadata']['name']] = obj
        return c, objects, password

    def test_token_off_rendering_for_both_logins(self):
        for base in (CONFIG, OIDC):
            c, objects, password = self.rendered(base, ansible_bootstrap='enabled', ssh_keygen='enabled')
            original = copy.deepcopy(objects)
            saved, expected = restore.verify_config_objects(app, dict(c), objects)
            self.assertEqual(original, objects)
            self.assertNotIn('session_token_auth', saved)
            self.assertFalse(saved['skills_write_approval'])
            self.assertEqual(expected, app.revision_objects(saved, 'gateway-basic'))
            self.assertIsNone(app.token_reference(expected))
            self.assertNotIn(TOKEN, json.dumps(expected))
            self.assertNotIn('HERMES_DASHBOARD_SESSION_TOKEN', json.dumps(expected))
            self.assertFalse(json.loads(expected[1]['data']['config.yaml'])['dashboard']['session_token_auth']['enabled'])

    def test_verify_source_before_conversion_and_reject_policy_collision(self):
        for case in ('policy', 'mount', 'collision', 'password', 'secret'):
            with self.subTest(case=case):
                c, objects, password = self.rendered(CONFIG)
                policy = next(obj for (k, n), obj in objects.items() if k == 'configmaps')
                if case == 'policy':
                    policy['data']['config.yaml'] += ' '
                elif case == 'mount':
                    objects['deployments.apps', 'gateway']['spec']['template']['spec']['volumes'][-1]['secret']['secretName'] = TOKEN[:-1] + 'c'
                elif case == 'collision':
                    off = app.revision_objects(dict(c, session_token_auth=False), 'gateway-basic')[1]
                    off['binaryData'] = {'extra': 'YQ=='}
                    objects['configmaps', off['metadata']['name']] = off
                elif case == 'password':
                    policy['data']['release.json'] = json.dumps(dict(json.loads(policy['data']['release.json']), password_secret=TOKEN))
                else:
                    objects['secrets', TOKEN] = {'kind': 'Secret'}
                with self.assertRaises((ValueError, app.InputError)):
                    restore.verify_config_objects(app, c, objects)

    def test_existing_off_policy_and_later_feature_change(self):
        import reconcile
        from unittest.mock import Mock
        c, objects, password = self.rendered(CONFIG)
        running = dict(c, ssh_keygen='enabled')
        policy = next(obj for (k, n), obj in objects.items() if k == 'configmaps')
        for obj in reconcile.feature_objects(app, running, password, policy):
            if obj['kind'] == 'ConfigMap':
                objects['configmaps', obj['metadata']['name']] = obj
            elif obj['kind'] == 'Deployment':
                objects['deployments.apps', 'gateway'] = obj
        off = app.revision_objects(dict(running, session_token_auth=False), 'gateway-basic')[1]
        objects['configmaps', off['metadata']['name']] = off
        plan = dict(config=running)
        restore.prepare_configuration(app, plan, objects)
        target = Mock()
        target.get.return_value = off
        dep = restore.recovery_deployment(app, target, objects, plan)
        target.create.assert_not_called()
        self.assertIn('ssh-bootstrap', json.dumps(dep))
        self.assertNotIn(TOKEN, json.dumps(dep))
        self.assertEqual(plan['config']['ssh_keygen'], 'enabled')

    def test_refuse_archived_secret_even_if_config_says_disabled(self):
        c, backup, objects, pvbs = fixtures.PlanTests().fixture()
        objects['secrets', TOKEN] = {'metadata': {'uid': 'retired'}}
        ann = backup['metadata']['annotations']
        rows = json.loads(ann[b.PREFIX+'inventory'])
        rows.append({'resource': 'secrets', 'name': TOKEN, 'uid': 'retired'})
        ann[b.PREFIX+'inventory'] = json.dumps(rows)
        with self.assertRaisesRegex(ValueError, 'session-token'):
            restore.validate_inventory(c, backup, objects, pvbs)

    def test_refuse_active_token_volume_even_if_config_says_disabled(self):
        c, backup, objects, pvbs = fixtures.PlanTests().fixture()
        objects['deployments.apps', 'gateway']['spec']['template'] = {'spec': {'volumes': [
            {'name': 'session-token', 'secret': {'secretName': TOKEN}}]}}
        with self.assertRaisesRegex(ValueError, 'session-token'):
            restore.validate_inventory(c, backup, objects, pvbs)
