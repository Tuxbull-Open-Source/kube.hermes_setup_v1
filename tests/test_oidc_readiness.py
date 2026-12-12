"""Credential-free OIDC start-login readiness checks, not provider login acceptance."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
from test_ms1 import CONFIG


class OIDCReadiness(unittest.TestCase):
    def config(self):
        c = dict(CONFIG, mode='oidc', issuer='https://id.example.test', client_id='hermes')
        c.pop('username')
        return c

    def check(self, changes=None, status=302):
        c = self.config()
        params = {'client_id': 'hermes', 'redirect_uri': c['public_url'] + '/auth/callback',
                  'response_type': 'code', 'scope': 'openid profile email', 'state': 'synthetic-state',
                  'code_challenge': 'a' * 43, 'code_challenge_method': 'S256'}
        params.update(changes or {})
        location = 'https://id.example.test/authorize?' + urlencode(params)
        class Response:
            def __init__(self, path):
                self.path = path
                self.status = 200 if path == '/api/status' else 401 if path == '/api/auth/me' else status
            def read(self, size):
                return json.dumps({'auth_required': True, 'auth_providers': ['self-hosted']}).encode()
            def getheader(self, name):
                if name.lower() == 'location':
                    return location
                return None
        class Connection:
            def __init__(self, *args, **kwargs):
                pass
            def request(self, method, path, **kwargs):
                self.path = path
            def getresponse(self):
                return Response(self.path)
            def close(self):
                pass
        with patch.object(app.http.client, 'HTTPSConnection', Connection):
            app.probe_https(c)

    def test_correct_public_s256_redirect(self):
        self.check()

    def test_broken_provider_fails_even_when_status_is_ready(self):
        for status in (200, 400, 500, 503):
            with self.subTest(status=status), self.assertRaises(app.InputError):
                self.check(status=status)

    def test_wrong_client_callback_scopes_and_pkce_fail_closed(self):
        for changes in ({'client_id': 'other'}, {'redirect_uri': 'https://other.example.test/auth/callback'},
                        {'scope': 'openid'}, {'response_type': 'token'}, {'state': ''},
                        {'code_challenge': ''}, {'code_challenge_method': 'plain'}):
            with self.subTest(changes=changes), self.assertRaises(app.InputError):
                self.check(changes)
