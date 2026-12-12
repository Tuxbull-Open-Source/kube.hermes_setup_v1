import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
from test_ms1 import CONFIG


class SkillsApproval(unittest.TestCase):
    def test_default_and_explicit_boolean_render(self):
        for value in (None, True, False):
            c = dict(CONFIG)
            if value is not None:
                c['skills_write_approval'] = value
            app.validate(c)
            policy = next(o for o in app.render(c) if o['kind'] == 'ConfigMap')
            self.assertIs(json.loads(policy['data']['config.yaml'])['skills']['write_approval'],
                          True if value is None else value)
        for value in ('false', 'true', 0, 1, None):
            with self.subTest(value=value), self.assertRaises(app.InputError):
                app.validate(dict(CONFIG, skills_write_approval=value))

    def test_legacy_missing_key_has_exact_verified_baseline(self):
        import reconcile
        old = dict(CONFIG)
        objects = app.render(old, legacy_skills_policy=True)
        policy = objects[1]
        desired = dict(old, skills_write_approval=True)
        def lookup(c, kind, name, fields, **kw):
            if fields == ['metadata.labels.' + app.OWNER, 'immutable']:
                return old['installation_id'] + '|true'
            if fields == ['data']:
                return json.dumps(policy['data'])
            if kind == 'namespace':
                return objects[0]['metadata']['annotations']['hermes-setup-config']
            return old['username']
        with patch.object(app, 'lookup', side_effect=lookup):
            restored, _, baseline = reconcile.baseline(app, desired, 'gateway-policy')
        self.assertNotIn('skills_write_approval', restored)
        self.assertEqual(baseline[1], policy)
        self.assertNotEqual(app.render(desired)[0]['metadata']['annotations'], objects[0]['metadata']['annotations'])

    def test_interactive_boolean_answer_overrides_env_and_rejects_strings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            source = root / 'input.json'
            source.write_text(json.dumps({k:v for k,v in CONFIG.items() if k != 'installation_id'}))
            args = SimpleNamespace(config=str(root / 'instance.json'), source=str(source), non_interactive=False)
            def answer(prompt):
                return 'yes' if prompt.lstrip().startswith(('Require approval', 'Save desired')) else ''
            with (patch('walkthrough.discover', return_value=[]),
                  patch.dict(os.environ, {'HERMES_SETUP_SKILLS_WRITE_APPROVAL':'false'}, clear=True),
                  patch('builtins.input', side_effect=answer), contextlib.redirect_stdout(io.StringIO())):
                app.configure(args)
            self.assertIs(app.load(args.config)['skills_write_approval'], True)
            before = Path(args.config).read_bytes()
            with (patch('walkthrough.discover', return_value=[]),
                  patch.dict(os.environ, {}, clear=True),
                  patch('builtins.input', side_effect=lambda p: 'false' if p.startswith('Require approval') else ''),
                  contextlib.redirect_stdout(io.StringIO()), self.assertRaises(app.InputError)):
                app.configure(args)
            self.assertEqual(Path(args.config).read_bytes(), before)

    def test_configure_precedence_strict_env_and_saved_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            config = root / 'instance.json'
            source = root / 'input.json'
            source.write_text(json.dumps({k:v for k,v in CONFIG.items() if k != 'installation_id'}))
            args = SimpleNamespace(config=str(config), source=str(source), non_interactive=True)
            with patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()):
                app.configure(args)
            self.assertIs(app.load(config)['skills_write_approval'], True)
            source.write_text('{"skills_write_approval":false}')
            with patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()):
                app.configure(args)
            self.assertIs(app.load(config)['skills_write_approval'], False)
            args.source = None
            before = config.stat()
            with patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()):
                app.configure(args)
            self.assertEqual(config.stat(), before)
            with patch.dict(os.environ, {'HERMES_SETUP_SKILLS_WRITE_APPROVAL':'true'}, clear=True), contextlib.redirect_stdout(io.StringIO()):
                app.configure(args)
            self.assertIs(app.load(config)['skills_write_approval'], True)
            for bad in ('yes', 'False', '0', ' false '):
                with patch.dict(os.environ, {'HERMES_SETUP_SKILLS_WRITE_APPROVAL':bad}, clear=True), self.assertRaises(app.InputError):
                    app.configure(args)
            source.write_text('{"skills_write_approval":"false"}')
            args.source = str(source)
            with patch.dict(os.environ, {}, clear=True), self.assertRaises(app.InputError):
                app.configure(args)


if __name__ == '__main__':
    unittest.main()
