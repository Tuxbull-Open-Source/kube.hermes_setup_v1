"""Offline session-token safety and gateway probe contracts."""
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
import session_token as runtime
from test_ms1 import CONFIG

NAME = 'gateway-session-token-' + 'b' * 24
TOKEN = 'ab' * 32


class TokenRuntime(unittest.TestCase):
    def test_create_only_stdin_then_verify_projection(self):
        stamp = 'uid|123'
        with patch.object(app, 'kube', side_effect=[stamp, CONFIG['installation_id'] + '|true|Opaque|true|yes|' + stamp]) as kube, \
                patch('secrets.token_hex', return_value=TOKEN) as generate:
            self.assertEqual(runtime.provision(app, CONFIG, NAME), TOKEN)
        generate.assert_called_once_with(32)
        create, check = kube.call_args_list
        self.assertEqual(create.args[1:4], ('create', '-f', '-'))
        self.assertNotIn(TOKEN, str(create.args))
        expected = app.resource(CONFIG, 'Secret', NAME, immutable=True, type='Opaque', stringData={'SESSION_TOKEN': TOKEN})
        expected['metadata']['labels']['velero.io/exclude-from-backup'] = 'true'
        self.assertEqual(json.loads(create.kwargs['data']), expected)
        self.assertIn('velero.io/exclude-from-backup', check.args[-1])
        self.assertEqual(check.args[1:4], ('get', 'secret', NAME))
        self.assertIn('{{if index .data "SESSION_TOKEN"}}yes{{end}}', check.args[-1])
        self.assertNotIn(TOKEN, str(check))

    def test_refuse_wrong_revision_or_untrusted_secret(self):
        owner = CONFIG['installation_id']
        with patch.object(app, 'kube') as kube:
            with self.assertRaises(app.InputError):
                runtime.provision(app, CONFIG, NAME + '0')
            kube.assert_not_called()
            for result in ('', 'foreign|true|Opaque|true|yes', owner + '|false|Opaque|true|yes',
                           owner + '|true|Opaque|true|', owner + '|true|other|true|yes', owner + '|true|Opaque||yes'):
                kube.return_value = result + '|uid|123'
                with self.assertRaises(app.InputError):
                    runtime.verify(app, CONFIG, NAME)
            kube.side_effect = ['uid|123', owner + '|true|Opaque|true|yes|replacement|124']
            with self.assertRaises(app.InputError):
                runtime.provision(app, CONFIG, NAME)
            kube.side_effect = RuntimeError(TOKEN)
            with self.assertRaises(app.InputError) as caught:
                runtime.provision(app, CONFIG, NAME)
            self.assertNotIn(TOKEN, str(caught.exception))

    def test_confirm_target_and_disclose_only_on_private_terminal(self):
        output = io.StringIO()
        output.isatty = lambda: True
        with patch('sys.stdout', output), patch('sys.stdin.isatty', return_value=True), \
                patch('sys.stderr.isatty', return_value=True), patch('builtins.input', return_value='yes') as prompt:
            runtime.confirm_private(app, dict(CONFIG, ssh_target='user@host'))
            for text in ('user@host', CONFIG['context'], CONFIG['namespace'], CONFIG['public_url'],
                         'LAN/VPN', 'single string', 'bypasses SSO/MFA', 'never', 'Internet'):
                self.assertIn(text, output.getvalue())
            prompt.return_value = 'no'
            with self.assertRaises(app.InputError):
                runtime.confirm_private(app, CONFIG)
            runtime.disclose(app, TOKEN)
            output.isatty = lambda: False
            with self.assertRaises(app.InputError):
                runtime.disclose(app, TOKEN)
            with self.assertRaises(app.InputError):
                runtime.confirm_private(app, CONFIG)
            self.assertEqual(output.getvalue().count(TOKEN), 1)

    def test_support_requires_gateway_provider_and_file_resolver(self):
        with patch.object(app, 'kube', return_value='supported') as kube:
            runtime.check_support(app, CONFIG)
            args = kube.call_args.args
            self.assertEqual(args[1:7], ('exec', '-i', 'deployment/gateway', '-c', 'gateway', '--'))
            script = kube.call_args.kwargs['data']
            compile(script, '<support>', 'exec')
            for marker in ('SessionTokenProvider', 'file:', 'verify_session', 'HERMES_DASHBOARD_SESSION_TOKEN'):
                self.assertIn(marker, script)
            kube.return_value = ''
            with self.assertRaises(app.InputError):
                runtime.check_support(app, CONFIG)

    def test_gateway_probe_checks_both_credentials_without_redirects(self):
        identity = b'{"provider":"session-token","user_id":"deployment-token"}'
        with patch.object(app, 'kube', return_value='verified') as kube:
            runtime.verify_access(app, CONFIG, TOKEN)
            args = kube.call_args.args
            self.assertEqual(args[1:7], ('exec', '-i', 'deployment/gateway', '-c', 'gateway', '--'))
            self.assertNotIn(TOKEN, str(args))
            self.assertEqual(kube.call_args.kwargs['data'].strip(), TOKEN)
            self.assertEqual(args[-1], 'agent.example.test')
            script = args[args.index('-c', 7) + 1]
            for invalid, valid, body, expected in ((401, 200, identity, 'verified'), (200, 200, identity, ''),
                                                   (302, 200, identity, ''), (401, 302, identity, ''),
                                                   (401, 200, b'{"provider":"loopback"}', '')):
                with patch('http.client.HTTPConnection') as connect, patch('sys.stdin', io.StringIO(TOKEN)), \
                        patch('sys.argv', ['-c', args[-1]]), patch('sys.stdout', io.StringIO()) as output:
                    conn = connect.return_value
                    response = conn.getresponse.return_value
                    response.read.return_value = body
                    def request(method, path, *, headers):
                        self.assertEqual((method, path), ('GET', '/api/auth/me'))
                        self.assertEqual(headers['Host'], 'agent.example.test')
                        response.status = valid if headers['Authorization'] == 'Bearer ' + TOKEN else invalid
                    conn.request.side_effect = request
                    exec(script, {})
                    self.assertEqual(output.getvalue().strip(), expected)
                    for call in connect.call_args_list:
                        self.assertEqual(call.args, ('127.0.0.1', 9120))
                    if expected:
                        self.assertEqual(conn.request.call_count, 2)
            kube.return_value = TOKEN
            with self.assertRaises(app.InputError) as caught:
                runtime.verify_access(app, CONFIG, TOKEN)
            self.assertNotIn(TOKEN, str(caught.exception))
            kube.side_effect = RuntimeError(TOKEN)
            with self.assertRaises(app.InputError) as caught:
                runtime.verify_access(app, CONFIG, TOKEN)
            self.assertNotIn(TOKEN, str(caught.exception))
