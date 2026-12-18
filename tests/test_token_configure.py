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

    def test_flag_and_help_warn_without_changing_legacy_prompts(self):
        cli = self.cli
        result = cli.run_configure('--from', cli.source, '--session-token-auth', '--non-interactive')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_warning(result.stdout)
        self.assertIs(cli.saved()['session_token_auth'], True)
        self.assert_warning(cli.run_configure('--help').stdout)
        result = cli.run_configure(data='\n' * 13 + 'yes\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_warning(result.stdout.split('Save desired configuration?')[0])
        result = cli.run_configure('--no-session-token-auth', '--non-interactive')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('session_token_auth', cli.saved())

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
