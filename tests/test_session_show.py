"""Synthetic-only tests for explicit display of the current credential."""
import base64
import io
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch

from test_session_policy import app, CONFIG, NAME, OIDC, core
import maintenance


class Show(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.out = io.StringIO()
        self.out.isatty = lambda: True
        stack.enter_context(patch('sys.stdout', self.out))
        for stream in ('stdin', 'stderr'):
            stack.enter_context(patch('sys.' + stream + '.isatty', return_value=True))
        self.confirm = stack.enter_context(patch('builtins.input', return_value='yes'))
        self.token = 'fe' * 32
        self.encoded = base64.b64encode(self.token.encode()).decode()
        self.snapshot = stack.enter_context(patch.object(core, 'snapshot'))
        self.guard = stack.enter_context(patch.object(core, 'guard_revision'))
        self.lookup = stack.enter_context(patch.object(app, 'lookup', return_value='2|2|1|1|1|1'))
        self.kube = stack.enter_context(patch.object(app, 'kube', return_value='uid|7|' + self.encoded))
        self.args = SimpleNamespace(command='session-token', token_action='show')
        self.prepare(OIDC)

    def prepare(self, base):
        self.c = dict(base, session_token_auth=True)
        self.snapshot.return_value = dict(config=self.c, objects=app.revision_objects(self.c, session_token_secret=NAME),
                                          stamps={'secret/' + NAME: ['uid', '7']})

    def test_only_active_revision(self):
        for base in (CONFIG, OIDC):
            self.prepare(base)
            self.assertEqual(core.run(app, self.c, self.args), 0)
            self.assertEqual(self.kube.call_args.args[1:4], ('get', 'secret', NAME))
            self.assertNotIn(self.token, str(self.kube.call_args))
        self.assertEqual(self.out.getvalue().count(self.token), 2)
        self.assertNotIn(self.encoded, self.out.getvalue())

    def test_no_read_on_redirect_cancel_disabled_or_rollout(self):
        self.out.isatty = lambda: False
        with self.assertRaises(app.InputError):
            core.run(app, self.c, self.args)
        self.out.isatty = lambda: True
        self.confirm.return_value = 'no'
        with self.assertRaises(app.InputError):
            core.run(app, self.c, self.args)
        self.snapshot.assert_not_called()
        self.confirm.return_value = 'yes'
        self.lookup.return_value = '3|2|1|1|1|1'
        with self.assertRaises(app.InputError):
            core.run(app, self.c, self.args)
        self.snapshot.return_value = {'config': CONFIG}
        with self.assertRaises(app.InputError):
            core.run(app, self.c, self.args)
        self.kube.assert_not_called()

    def test_withhold_on_race_or_bad_response(self):
        for value in ('changed|7|' + self.encoded, 'uid|7|!!', 'uid|7|YQ==', 'uid|7|' + self.encoded):
            self.kube.return_value = value
            self.guard.side_effect = app.InputError('changed') if value == 'uid|7|' + self.encoded else None
            with self.assertRaises(app.InputError) as caught:
                core.run(app, self.c, self.args)
            for private in (self.token, self.encoded):
                self.assertNotIn(private, self.out.getvalue() + str(caught.exception))

    def test_no_local_lock(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'instance.json'
            path.write_text(json.dumps(self.c))
            path.chmod(0o600)
            with patch.object(app, 'require_single_layout'):
                self.assertEqual(maintenance.main(['--config', str(path), 'session-token', 'show']), 0)
            self.assertEqual(list(path.parent.iterdir()), [path])
