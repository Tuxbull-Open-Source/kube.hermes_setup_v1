"""Synthetic recovery credentials: no real cluster, login or retained password."""
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from test_ms1 import CONFIG, app
from test_session_policy import OIDC
from test_maintenance_credentials import Terminal
import maintenance_backup_restore as restore
import maintenance_credentials as credentials


class Recovery(unittest.TestCase):
    def test_native_selection_excludes_only_managed_auth(self):
        keys = [('secrets', name) for name in ('gateway-basic', 'gateway-password-' + 'b'*24, 'integration')]
        objects = dict.fromkeys(keys)
        plan = dict(archival_pods=[], reset_native=True)
        self.assertEqual(list(restore.restore_objects(objects, plan)), keys[-1:])
        self.assertEqual(list(restore.restore_objects(objects, dict(plan, reset_native=False))), keys)

    def test_terminal_and_origin_required_before_deletion(self):
        with patch.object(sys, 'stdin', Terminal()), patch.object(sys, 'stderr', Terminal()):
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(ValueError):
                    credentials.restore_preflight(CONFIG, CONFIG)
            with redirect_stdout(Terminal()):
                credentials.restore_preflight(CONFIG, CONFIG)
                with self.assertRaises(ValueError):
                    credentials.restore_preflight(CONFIG, dict(CONFIG, public_url='https://other.example.test'))

    def test_new_credentials_never_reuse_signer_or_password(self):
        secrets = []
        def kube(c, verb, *args, **kw):
            if verb == 'create':
                secrets.append(json.loads(kw['data'])['stringData'])
                return 'uid|rv'
            return c['installation_id']+'|true|Opaque|yes|uid|rv'
        with patch.object(app, 'kube', side_effect=kube), redirect_stdout(io.StringIO()) as out:
            first, stamp = credentials.create_recovery_secret(app, CONFIG)
            second, _ = credentials.create_recovery_secret(app, CONFIG)
        self.assertEqual(stamp, 'uid|rv')
        self.assertFalse(first == second or first in repr(secrets) or second in repr(secrets))
        for field in ('PASSWORD_HASH', 'SECRET'):
            self.assertFalse(secrets[0][field] == secrets[1][field])
        self.assertFalse(out.getvalue())

    def test_redact_cluster_failure_and_refuse_changed_identity(self):
        for result in (ValueError('sentinel'), 'wrong|rv'):
            with patch.object(app, 'kube', side_effect=['uid|rv', result]):
                with self.assertRaises(ValueError) as error:
                    credentials.create_recovery_secret(app, CONFIG)
                self.assertNotIn('sentinel', str(error.exception))

    def test_native_legacy_and_rotated_password_policies(self):
        for original in (app.render(CONFIG), app.revision_objects(CONFIG, 'gateway-password-' + 'd'*24)):
            objects = {}
            for obj in original[1:]:
                resource = next(k for k, v in restore.RESOURCES.items() if v[1] == obj['kind'])
                objects[resource, obj['metadata']['name']] = obj
            plan = dict(config=dict(CONFIG, skills_write_approval=True))
            restore.prepare_configuration(app, plan, objects)
            self.assertTrue(plan['reset_native'])
            self.assertNotIn('gateway-password-', json.dumps(plan['expected']))
            self.assertEqual(json.loads(plan['expected'][1]['data']['release.json'])['password_secret'], 'gateway-basic')

    def test_oidc_no_reset(self):
        plan = dict(config=OIDC)
        with patch.object(restore, 'verify_config_objects', return_value=(OIDC, [])):
            restore.prepare_configuration(app, plan, {('deployments.apps', 'gateway'): app.render(OIDC)[3]})
        self.assertFalse(plan['reset_native'])
