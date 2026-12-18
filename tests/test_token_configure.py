"""Offline session-token configuration; no credential or cluster access."""
import json
import sys
import unittest

from test_cli import BASE, ROOT
import test_configure

sys.path.insert(0, str(ROOT / 'lib'))
import installer


class TokenConfigure(unittest.TestCase):
    def setUp(self):
        self.cli = test_configure.Configure()
        self.addCleanup(self.cli.doCleanups)
        self.cli.setUp()

    def assert_warning(self, text):
        text = ' '.join(text.split())
        for phrase in ('single shared bearer string', 'bypasses SSO/MFA', 'trusted LAN',
                       'behind a VPN', 'never on the public Internet', 'after base install',
                       'maintenance.sh plan', 'maintenance.sh upgrade'):
            self.assertIn(phrase, text)

    def test_environment_and_interactive_precedence(self):
        cli = self.cli
        cli.run_configure('--from', cli.source, '--non-interactive').check_returncode()
        cli.source.write_text(json.dumps({'session_token_auth': False}))
        env = {'HERMES_SETUP_SESSION_TOKEN_AUTH': 'true'}
        result = cli.run_configure('--from', cli.source, '--non-interactive', env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_warning(result.stdout)
        self.assertIs(cli.saved()['session_token_auth'], True)
        result = cli.run_configure(data='\n' * 13 + 'no\nyes\n', env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_warning(result.stdout.split('Session token access:')[0])
        self.assertNotIn('session_token_auth', cli.saved())
        result = cli.run_configure(data='\n' * 13 + 'yes\nyes\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_warning(result.stdout.split('Session token access:')[0])
        self.assertTrue(cli.saved()['session_token_auth'])
        cli.run_configure('--non-interactive', env={'HERMES_SETUP_SESSION_TOKEN_AUTH': 'false'}).check_returncode()
        self.assertNotIn('session_token_auth', cli.saved())
        cli.source.write_text(json.dumps({'session_token_auth': True}))
        cli.run_configure('--from', cli.source, '--non-interactive').check_returncode()
        self.assertTrue(cli.saved()['session_token_auth'])

    def test_no_dedicated_switches_or_loose_env_values(self):
        cli = self.cli
        self.assertNotIn('session-token-auth', cli.run_configure('--help').stdout)
        for value in ('yes', '1', 'True'):
            result = cli.run_configure('--from', cli.source, '--non-interactive',
                                       env={'HERMES_SETUP_SESSION_TOKEN_AUTH': value})
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('HERMES_SETUP_SESSION_TOKEN_AUTH', result.stderr)
            self.assertFalse(cli.config.exists())

    def test_strict_optional_boolean(self):
        for value in (True, False):
            c = dict(BASE, session_token_auth=value)
            expected = dict(c) if value else BASE
            self.assertEqual(installer.validate(c, configured=False), expected)
            self.assertEqual(c, expected)
        for value in (None, 0, 1, 'true', 'false', [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'session_token_auth'):
                installer.validate(dict(BASE, session_token_auth=value), configured=False)
        for field in ('session_token', 'session_token_secret', 'session_token_secret_name'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                installer.validate(dict(BASE, **{field: 'invalid'}), configured=False)
