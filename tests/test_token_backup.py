"""Synthetic session-token backup boundaries; no cluster access."""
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

    def test_unprotected_token_stops_capture_before_downtime(self):
        api = TokenAPI()
        api.excluded = '<no value>'
        with self.assertRaisesRegex(ValueError, 'exclude-from-backup'):
            b.preflight(b.Client(api, api.c, 'velero'), api.c, True)
        self.assertEqual(api.writes, [])


class TokenRestoreTests(unittest.TestCase):
    def test_refuse_token_enabled_source_even_when_target_disabled(self):
        c, backup, objects, pvbs = fixtures.PlanTests().fixture()
        backup['metadata']['annotations'][b.PREFIX+'config'] = json.dumps(dict(c, session_token_auth=True))
        with self.assertRaisesRegex(ValueError, 'session-token.*disabled'):
            restore.validate_inventory(c, backup, objects, pvbs)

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
