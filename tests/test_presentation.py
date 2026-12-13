"""Output layout tests with cluster operations isolated from real systems."""
import contextlib
import io
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from test_ms1 import CONFIG, app


class Presentation(unittest.TestCase):
    def test_create_plan_and_phases_are_separated(self):
        c = dict(CONFIG, mode='oidc', issuer='https://sso.example.com', client_id='hermes')
        c.pop('username', None)
        objects = app.render(c)
        output = io.StringIO()

        def answer(prompt):
            print(prompt + 'default/test')
            return 'default/test'

        with (contextlib.redirect_stdout(output),
              patch('reconcile.handle', return_value=False),
              patch('reconcile.discovery'),
              patch.object(app, 'namespace_state', return_value=False),
              patch.object(app, 'select_install_image', return_value=c),
              patch.object(app, 'lookup', side_effect=lambda c, k, n, *a, **kw: n),
              patch.object(app, 'kube', return_value='{"items": []}') as kube,
              patch.object(app, 'verify_release'),
              patch.object(sys.stdin, 'isatty', return_value=True),
              patch('builtins.input', side_effect=answer)):
            app.install(c, SimpleNamespace(confirm=None, password_stdin=False), objects)
        self.assertEqual(kube.call_args_list[0].args[1:3], ('get', 'persistentvolumeclaims'))
        text = output.getvalue()
        plan = '\nCreate plan:\n' + '\n'.join(
            '  ' + obj['kind'] + '/' + obj['metadata']['name'] for obj in objects)
        self.assertIn(plan + '\n\nApply displayed plan:', text)
        self.assertIn('to confirm: default/test\n\nCreate: Namespace/test\nCreate:', text)
        self.assertIn('\n\nReadiness: waiting', text)
        self.assertIn('\n\nGateway and home PVC verified.', text)
