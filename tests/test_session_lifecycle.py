"""Exercise the saved-plan and credential paths without contacting a cluster."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_session_policy import app, CONFIG, OIDC, NAME, core
import maintenance


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        folder = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.args = SimpleNamespace(config=folder/'config.json', version=None, latest_stable=False,
                                    plan=folder/'plan.json', output=folder/'plan.json')
        self.output = self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.image = dict(image=app.IMAGE, image_amd64_digest='sha256:'+'1'*64, image_arm64_digest='sha256:'+'2'*64)
        self.mock(core, 'resolve', return_value=self.image)

    def mock(self, module, key, **kwargs):
        return self.stack.enter_context(patch.object(module, key, **kwargs))

    def prepare(self, base, enabled):
        old = dict(base, skills_write_approval=True, **self.image)
        if enabled:
            old['session_token_auth'] = True
        objects = app.revision_objects(old, session_token_secret=NAME if enabled else None)
        stamps = {'deployment/gateway': ['uid', '1'], 'namespace/test': ['uid', '1']}
        self.snap = dict(config=old, password='gateway-basic', objects=objects, stamps=stamps)
        self.mock(core, 'snapshot', return_value=self.snap)
        return old.copy()

    def save(self, c):
        self.args.config.write_text(json.dumps(c))
        self.args.config.chmod(0o600)

    def test_enable_plan_is_nonsecret(self):
        c = dict(self.prepare(OIDC, False), session_token_auth=True)
        self.save(c)
        with patch.object(app, 'kube', side_effect=AssertionError('unexpected write')):
            core.plan(app, c, self.args)
        payload = core.read_plan(app, self.args.plan)
        self.assertEqual(payload['changes'], ['session_token_auth'])
        self.assertNotIn('SESSION_TOKEN', self.args.plan.read_text())
        self.assertNotIn('gateway-session-token-', self.args.plan.read_text())

    def test_same_token_survives_upgrade(self):
        c = self.prepare(CONFIG, True)
        self.save(c)
        self.image['image'] = app.IMAGE.replace('v1.0.2', 'v1.0.6')
        core.plan(app, c, self.args)
        plan = core.read_plan(app, self.args.plan)
        expected = app.revision_objects(plan['desired'], session_token_secret=NAME)
        self.assertEqual(plan['desired_objects_hash'], core.digest(expected))

    def test_token_commands(self):
        parser, _ = maintenance.parser()
        for action in ('show', 'rotate', 'disable'):
            self.assertEqual(parser.parse_args(['session-token', action]).token_action, action)

    def exercise(self, base, action, failure=False):
        c = self.prepare(base, action != 'enable')
        c['session_token_auth'] = True
        self.save(c)
        if action == 'enable':
            core.plan(app, c, self.args)
        desired = dict(c)
        if action == 'disable':
            desired.pop('session_token_auth')
        identifier = 'b' * 24
        name = 'gateway-session-token-' + identifier if action != 'disable' else None
        expected = app.revision_objects(desired, session_token_secret=name)
        pod = next(o for o in expected if o['kind'] == 'Deployment')['spec']['template']['spec']
        self.mock(core.uuid, 'uuid4', return_value=SimpleNamespace(hex=identifier))
        self.mock(core, 'confirm')
        self.mock(core.reconcile, 'discovery')
        self.mock(core.reconcile, 'stamp', return_value=['uid', '1'])
        patcher = self.mock(core.reconcile, 'patch_object', return_value=['uid', '2'])
        self.mock(app, 'feature_preflight')
        self.mock(app, 'object_exists', return_value=False)
        self.mock(app, 'lookup', side_effect=[c['installation_id']+'|true', '|' + json.dumps(expected[1]['data'])])
        self.mock(app, 'kube')
        self.mock(app, 'deployment_spec', return_value=pod)
        self.mock(app, 'probe_https')
        self.mock(app, 'verify_release')
        runtime = self.mock(core, 'session_token')
        runtime.verify.return_value = 'uid|1'
        if failure:
            runtime.verify_access.side_effect = app.InputError('verification failed')
        def apply():
            if action == 'enable':
                return core.upgrade(app, c, self.args)
            return core.apply_revision(app, c, self.args, token_action=action)
        if failure:
            with self.assertRaisesRegex(app.InputError, 'verification failed'):
                apply()
            runtime.disclose.assert_not_called()
            return
        self.assertEqual(apply(), 0)
        self.assertEqual(app.load(self.args.config), desired)
        operations = patcher.call_args_list[0].args[-1]
        self.assertEqual(next(op['value'] for op in operations if op['path'].endswith('/volumes')), pod['volumes'])
        if name:
            runtime.provision.assert_called_once_with(app, desired, name)
            runtime.verify_access.assert_called_once_with(app, desired, runtime.provision.return_value)
            runtime.disclose.assert_not_called()
            self.assertIn('session-token show', self.output.getvalue())
        else:
            runtime.provision.assert_not_called()
            runtime.disclose.assert_not_called()
        self.assertNotIn(NAME, str(operations))

    def test_enable_oidc(self):
        self.exercise(OIDC, 'enable')

    def test_disable_oidc(self):
        self.exercise(OIDC, 'disable')

    def test_rotate_native(self):
        self.exercise(CONFIG, 'rotate')

    def test_no_disclosure_after_failure(self):
        self.exercise(CONFIG, 'enable', failure=True)
