"""Synthetic-only credential maintenance contracts; never contact a cluster."""
import argparse
import base64
import copy
import hashlib
import importlib
import io
import json
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app
from test_cli import BASE


class Terminal(io.StringIO):
    def isatty(self):
        return True


class Credentials(unittest.TestCase):
    def module(self):
        try:
            return importlib.import_module('maintenance_credentials')
        except ModuleNotFoundError:
            self.fail('credential maintenance module is not implemented')

    def parser(self):
        p = argparse.ArgumentParser()
        self.module().configure_parser(p.add_subparsers(dest='command', required=True))
        return p

    def test_oidc_summary_never_reads_cluster_or_prompts(self):
        mod = self.module()
        self.assertTrue(callable(getattr(mod, 'run', None)), 'run is not implemented')
        c = dict(BASE, mode='oidc', issuer='https://sso.example.test', client_id='hermes')
        c.pop('username', None)
        with patch.object(app, 'kube') as kube, patch('builtins.input') as prompt, patch('sys.stdout', io.StringIO()) as out:
            mod.run(app, c, self.parser().parse_args(['show-passwords']))
            for text in (c['issuer'], 'hermes', c['public_url'] + '/auth/callback', 'S256',
                         'openid profile email', 'Authorization Code', 'code', 'MFA', 'no secret'):
                self.assertIn(text, out.getvalue())
            with self.assertRaisesRegex(app.InputError, 'provider'):
                mod.run(app, c, self.parser().parse_args(['rotate-passwords']))
            kube.assert_not_called()
            prompt.assert_not_called()

    def test_native_terminal_gate_and_cancel_before_reads(self):
        mod = self.module()
        for command in ('show-passwords', 'rotate-passwords'):
            for redirected in ('stdin', 'stdout', 'stderr'):
                with self.subTest(command=command, redirected=redirected), \
                     patch('sys.stdin.isatty', return_value=redirected != 'stdin'), \
                     patch('sys.stdout.isatty', return_value=redirected != 'stdout'), \
                     patch('sys.stderr.isatty', return_value=redirected != 'stderr'), \
                     patch.object(app, 'kube') as kube:
                    with self.assertRaisesRegex(app.InputError, 'terminal'):
                        mod.run(app, BASE, self.parser().parse_args([command]))
                    kube.assert_not_called()
            with patch('sys.stdin.isatty', return_value=True), patch('sys.stderr.isatty', return_value=True), \
                 patch('sys.stdout', Terminal()), patch('builtins.input', return_value='no'), patch.object(app, 'kube') as kube:
                with self.assertRaisesRegex(app.InputError, 'Cancelled'):
                    mod.run(app, BASE, self.parser().parse_args([command]))
                kube.assert_not_called()

    def test_native_show_reports_hash_only_after_verifying_active_revision(self):
        mod = self.module()
        c = dict(BASE, installation_id='1' * 32)
        import reconcile
        with patch('sys.stdin.isatty', return_value=True), patch('sys.stderr.isatty', return_value=True), \
             patch('sys.stdout', Terminal()) as out, patch('builtins.input', return_value='yes'), \
             patch.object(reconcile, 'selected_objects', return_value=app.render(c)) as selected, \
             patch.object(app, 'verify_release') as verify, patch.object(app, 'kube') as kube:
            self.assertEqual(mod.run(app, c, self.parser().parse_args(['show-passwords'])), 0)
            self.assertIn('non-recoverable hash', out.getvalue())
            self.assertIn('rotate-passwords', out.getvalue())
            selected.assert_called_once()
            verify.assert_called_once()
            kube.assert_not_called()

    @contextmanager
    def rotation_fixture(self):
        import reconcile
        mod = self.module()
        c = dict(BASE, installation_id='1' * 32)
        objects = app.revision_objects(c)
        store = {(o['kind'].lower(), o['metadata']['name']): copy.deepcopy(o) for o in objects}
        store['secret', 'gateway-basic'] = app.resource(c, 'Secret', 'gateway-basic', immutable=True,
            type='Opaque', data={'PASSWORD_HASH': 'synthetic-hash', 'SECRET': 'synthetic-signing-key', 'unrelated': 'keep'})
        for (kind, name), obj in store.items():
            obj['metadata'].update(uid=kind + '-' + name, resourceVersion='1')
        writes = []

        def lookup(cfg, kind, name, fields, **kwargs):
            obj = store[kind.lower(), name]
            values = []
            for field in fields:
                if field == 'metadata.labels.' + app.OWNER:
                    value = obj['metadata']['labels'][app.OWNER]
                else:
                    value = obj
                    for part in field.split('.'):
                        value = value[part]
                values.append(json.dumps(value) if isinstance(value, (dict, bool)) else value)
            return '|'.join(values)

        def kube(cfg, *args, data=None):
            writes.append((args, data))
            if args[0] == 'create':
                obj = json.loads(data)
                key = (obj['kind'].lower(), obj['metadata']['name'])
                self.assertNotIn(key, store)
                obj['metadata'].update(uid=key[0] + '-' + key[1], resourceVersion='1')
                store[key] = obj
                return obj['metadata']['uid'] + '|' + obj['metadata']['resourceVersion']
            if args[0] == 'patch':
                obj = store[args[1].lower(), args[2]]
                for op in json.loads(args[args.index('-p') + 1]):
                    parts = op['path'].strip('/').split('/')
                    target = obj
                    for part in parts[:-1]:
                        target = target[int(part)] if isinstance(target, list) else target[part]
                    key = int(parts[-1]) if isinstance(target, list) else parts[-1]
                    if op['op'] == 'test':
                        app.require(target[key] == op['value'], 'conflict')
                    else:
                        target[key] = op['value']
                obj['metadata']['resourceVersion'] = str(int(obj['metadata']['resourceVersion']) + 1)
                return obj['metadata']['uid'] + '|' + obj['metadata']['resourceVersion']
            self.assertEqual(args[:2], ('rollout', 'status'))
            return ''

        with patch('sys.stdin.isatty', return_value=True), patch('sys.stderr.isatty', return_value=True), \
             patch('sys.stdout', Terminal()) as out, patch('builtins.input', return_value='yes'), \
             patch.object(reconcile, 'selected_objects', return_value=objects), \
             patch.object(app, 'verify_release'), patch.object(app, 'lookup', side_effect=lookup), \
             patch.object(app, 'kube', side_effect=kube), \
             patch.object(app, 'deployment_spec', side_effect=lambda *a: copy.deepcopy(store['deployment', 'gateway']['spec']['template']['spec'])), \
             patch.object(mod, 'verify_authentication', create=True) as auth:
            yield mod, c, store, writes, out, auth

    def test_rotate_env_replaces_hash_preserves_signer_and_verifies(self):
        password = 'Synthetic-password-42!'
        with self.rotation_fixture() as (mod, c, store, writes, out, auth), \
             patch.dict('os.environ', {'HERMES_SETUP_NEW_PASSWORD': password}):
            original = copy.deepcopy(store['secret', 'gateway-basic'])
            self.assertEqual(mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--from-env'])), 0)
            self.assertEqual(store['secret', 'gateway-basic'], original)
            created = [obj for (kind, name), obj in store.items() if kind == 'secret' and name != 'gateway-basic']
            self.assertEqual(len(created), 1)
            self.assertEqual(set(created[0]['stringData']), {'PASSWORD_HASH'})
            algorithm, n, r, p, salt, digest = created[0]['stringData']['PASSWORD_HASH'].split('$')
            self.assertEqual(algorithm, 'scrypt')
            actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
            self.assertEqual(base64.b64encode(actual).decode(), digest)
            self.assertTrue(created[0]['immutable'])
            auth.assert_called_once_with(app, c, password)
            self.assertNotIn(password, out.getvalue())
            self.assertNotIn(password, repr(writes))
            self.assertIn('session', out.getvalue())
            self.assertIn('verified', out.getvalue())
            patch_args = next(args for args, _ in writes if args[0] == 'patch')
            ops = json.loads(patch_args[patch_args.index('-p') + 1])
            self.assertEqual([o['path'] for o in ops[:2]], ['/metadata/uid', '/metadata/resourceVersion'])
            self.assertFalse(any(args[0] == 'delete' for args, _ in writes))

    def test_password_modes_validate_hide_and_generate_once(self):
        for mode, values, valid in (('--prompt', ['Synthetic-password-42!'] * 2, True),
                                    ('--prompt', ['Synthetic-password-42!', 'different'], False),
                                    ('--from-env', [''], False), ('--from-env', ['short'], False),
                                    ('--from-env', ['x' * 1025], False), ('--from-env', ['a' * 12 + '\n'], False),
                                    ('--generate', ['Synthetic-generated-42!'], True)):
            with self.subTest(mode=mode, valid=valid), self.rotation_fixture() as (mod, c, _store, writes, out, auth), \
                 patch('getpass.getpass', side_effect=values) as hidden, \
                 patch('secrets.token_urlsafe', return_value=values[0]) as generate, \
                 patch.dict('os.environ', {'HERMES_SETUP_NEW_PASSWORD': values[0]}):
                args = self.parser().parse_args(['rotate-passwords', mode])
                if valid:
                    mod.run(app, c, args)
                    auth.assert_called_once_with(app, c, values[0])
                    if mode == '--generate':
                        generate.assert_called_once_with(32)
                        self.assertEqual(out.getvalue().count(values[0]), 1)
                    else:
                        self.assertEqual(hidden.call_count, 2)
                        self.assertNotIn(values[0], out.getvalue())
                else:
                    with self.assertRaises(app.InputError):
                        mod.run(app, c, args)
                    self.assertFalse(writes)
                    auth.assert_not_called()

    def test_authentication_verifies_rejection_login_and_cookie_without_redirects(self):
        mod = self.module()
        self.assertTrue(callable(getattr(mod, 'verify_authentication', None)), 'authentication verification missing')
        from unittest.mock import MagicMock
        for statuses in ((401, 200, 200), (200, 200, 200), (401, 302, 200), (401, 200, 401)):
            with self.subTest(statuses=statuses), patch('http.client.HTTPSConnection') as connection:
                responses = []
                for status in statuses:
                    r = MagicMock(status=status)
                    r.read.return_value = b'{}'
                    r.getheaders.return_value = [('Set-Cookie', 'hermes_session=synthetic-cookie; HttpOnly; Secure')]
                    responses.append(r)
                connection.return_value.getresponse.side_effect = responses
                if statuses == (401, 200, 200):
                    mod.verify_authentication(app, BASE, 'Synthetic-password-42!')
                    requests = connection.return_value.request.call_args_list
                    self.assertEqual([x.args[1] for x in requests], ['/api/auth/me', '/auth/password-login', '/api/auth/me'])
                    payload = json.loads(requests[1].kwargs['body'])
                    self.assertEqual(payload, {'provider': 'basic', 'username': BASE['username'], 'password': 'Synthetic-password-42!'})
                    self.assertEqual(requests[2].kwargs['headers']['Cookie'], 'hermes_session=synthetic-cookie')
                else:
                    with self.assertRaises(app.InputError) as error:
                        mod.verify_authentication(app, BASE, 'Synthetic-password-42!')
                    self.assertNotIn('Synthetic-password-42!', str(error.exception))
                connection.return_value.close.assert_called_once()

    def test_authentication_rejects_oversized_responses_before_next_request(self):
        from unittest.mock import MagicMock

        mod = self.module()
        for oversized_at in range(3):
            with self.subTest(stage=oversized_at), patch('http.client.HTTPSConnection') as connection:
                responses = []
                for index, status in enumerate((401, 200, 200)):
                    response = MagicMock(status=status)
                    response.read.return_value = b'x' * 131073 if index == oversized_at else b'{}'
                    response.getheaders.return_value = [('Set-Cookie', 'hermes_session=synthetic-cookie; Secure')]
                    responses.append(response)
                connection.return_value.getresponse.side_effect = responses
                with self.assertRaises(app.InputError):
                    mod.verify_authentication(app, BASE, 'Synthetic-password-42!')
                self.assertEqual(connection.return_value.request.call_count, oversized_at + 1)
                connection.return_value.close.assert_called_once()

    def test_rotation_failure_and_interrupt_never_reveal_generated_value(self):
        for failure in (RuntimeError('sensitive raw response'), KeyboardInterrupt()):
            with self.subTest(failure=type(failure).__name__), self.rotation_fixture() as (mod, c, store, writes, out, auth), \
                 patch('secrets.token_urlsafe', return_value='Synthetic-generated-42!'):
                auth.side_effect = failure
                with self.assertRaisesRegex(app.InputError, 'recovery') as error:
                    mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--generate']))
                self.assertNotIn('Synthetic-generated-42!', out.getvalue() + str(error.exception))
                self.assertNotIn('sensitive raw response', str(error.exception))
                self.assertIn('retained', str(error.exception))
                self.assertIn('gateway-policy-', str(error.exception))
                self.assertIn(('secret', 'gateway-basic'), store)
                self.assertFalse(any(args[0] == 'delete' for args, _ in writes))

    def test_hidden_prompt_interrupt_and_echo_warning_fail_without_writes(self):
        import getpass
        for failure in (EOFError(), KeyboardInterrupt(), getpass.GetPassWarning('echo would occur')):
            with self.subTest(failure=type(failure).__name__), self.rotation_fixture() as (mod, c, _store, writes, _out, _auth), \
                 patch('getpass.getpass', side_effect=failure):
                with self.assertRaisesRegex(app.InputError, 'private|Cancelled'):
                    mod.run(app, c, self.parser().parse_args(['rotate-passwords']))
                self.assertFalse(writes)

    def test_preflight_rejects_unsupported_image_or_noncredential_template_change(self):
        for change in ('image', 'template'):
            with self.subTest(change=change), self.rotation_fixture() as (mod, c, _store, writes, _out, _auth), \
                 patch.dict('os.environ', {'HERMES_SETUP_NEW_PASSWORD': 'Synthetic-password-42!'}):
                if change == 'image':
                    c['image'] = 'ghcr.io/nousresearch/hermes-agent@sha256:' + 'f' * 64
                else:
                    real = app.revision_objects
                    def altered(*a, real=real, **kw):
                        docs = real(*a, **kw)
                        next(o for o in docs if o['kind'] == 'Deployment')['spec']['template']['spec']['containers'][0]['command'] = ['unexpected']
                        return docs
                    self.enterContext(patch.object(app, 'revision_objects', side_effect=altered))
                with self.assertRaises(app.InputError):
                    mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--from-env']))
                self.assertFalse(writes)

    def test_protected_race_after_create_blocks_deployment_mutation(self):
        with self.rotation_fixture() as (mod, c, store, writes, _out, auth), \
             patch.dict('os.environ', {'HERMES_SETUP_NEW_PASSWORD': 'Synthetic-password-42!'}):
            original = app.kube.side_effect
            def race(cfg, *args, **kw):
                result = original(cfg, *args, **kw)
                if args[0] == 'create':
                    store['secret', 'gateway-basic']['metadata']['resourceVersion'] = 'changed'
                return result
            app.kube.side_effect = race
            with self.assertRaises(app.InputError):
                mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--from-env']))
            self.assertFalse(any(args[0] == 'patch' for args, _ in writes))
            auth.assert_not_called()

    def test_change_during_authentication_blocks_success_and_generated_disclosure(self):
        with self.rotation_fixture() as (mod, c, store, _writes, out, auth), \
             patch('secrets.token_urlsafe', return_value='Synthetic-generated-42!'):
            def race(*args):
                store['secret', 'gateway-basic']['metadata']['uid'] = 'other-owner-uid'
            auth.side_effect = race
            with self.assertRaises(app.InputError):
                mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--generate']))
            self.assertNotIn('Synthetic-generated-42!', out.getvalue())

    def test_password_revision_replaced_during_policy_create_blocks_patch(self):
        with self.rotation_fixture() as (mod, c, store, writes, _out, auth), \
             patch.dict('os.environ', {'HERMES_SETUP_NEW_PASSWORD': 'Synthetic-password-42!'}):
            original = app.kube.side_effect

            def race(cfg, *args, **kw):
                result = original(cfg, *args, **kw)
                if args[0] == 'create' and json.loads(kw['data'])['kind'] == 'ConfigMap':
                    for (kind, name), obj in store.items():
                        if kind == 'secret' and name != 'gateway-basic':
                            obj['metadata']['uid'] = 'replacement'
                return result

            app.kube.side_effect = race
            with self.assertRaises(app.InputError):
                mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--from-env']))
            self.assertFalse(any(args[0] == 'patch' for args, _ in writes))
            auth.assert_not_called()

    def test_created_revision_replacement_is_not_adopted(self):
        with self.rotation_fixture() as (mod, c, store, writes, _out, _auth), \
             patch.dict('os.environ', {'HERMES_SETUP_NEW_PASSWORD': 'Synthetic-password-42!'}):
            original = app.kube.side_effect
            def race(cfg, *args, **kw):
                result = original(cfg, *args, **kw)
                if args[0] == 'create':
                    obj = json.loads(kw['data'])
                    store[obj['kind'].lower(), obj['metadata']['name']]['metadata']['uid'] = 'replacement'
                return result
            app.kube.side_effect = race
            with self.assertRaises(app.InputError):
                mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--from-env']))
            self.assertFalse(any(args[0] == 'patch' for args, _ in writes))

    def test_env_password_not_inherited_by_cluster_subprocesses(self):
        import os
        with self.rotation_fixture() as (mod, c, _store, _writes, _out, auth), \
             patch.dict('os.environ', {'HERMES_SETUP_NEW_PASSWORD': 'Synthetic-password-42!'}):
            def check(*args):
                self.assertFalse('HERMES_SETUP_NEW_PASSWORD' in os.environ, 'Password ENV leaked to child environment')
            app.verify_release.side_effect = check
            mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--from-env']))
            auth.assert_called_once_with(app, c, 'Synthetic-password-42!')

    def test_repeat_rotation_retains_old_revisions_and_signer(self):
        import reconcile
        with self.rotation_fixture() as (mod, c, store, _writes, _out, auth):
            original = copy.deepcopy(store['secret', 'gateway-basic'])
            def selected(_app, cfg, _objects):
                env = store['deployment', 'gateway']['spec']['template']['spec']['containers'][0]['env']
                name = next(e['valueFrom']['secretKeyRef']['name'] for e in env if e['name'] == 'HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH')
                return app.revision_objects(cfg, name)
            with patch.object(reconcile, 'selected_objects', side_effect=selected):
                for password in ('Synthetic-first-password!', 'Synthetic-second-password!'):
                    with patch.dict('os.environ', {'HERMES_SETUP_NEW_PASSWORD': password}):
                        mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--from-env']))
            self.assertEqual(len([key for key in store if key[0] == 'secret']), 3)
            self.assertEqual(store['secret', 'gateway-basic'], original)
            self.assertEqual(auth.call_count, 2)

    def test_ownership_drift_blocks_all_writes(self):
        with self.rotation_fixture() as (mod, c, _store, writes, _out, auth):
            app.verify_release.side_effect = app.InputError('Namespace ownership mismatch')
            with self.assertRaisesRegex(app.InputError, 'ownership'):
                mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--generate']))
            self.assertFalse(writes)
            auth.assert_not_called()

    def test_rollout_timeout_and_patch_conflict_have_safe_recovery(self):
        for stage in ('rollout', 'patch'):
            with self.subTest(stage=stage), self.rotation_fixture() as (mod, c, store, _writes, out, auth), \
                 patch('secrets.token_urlsafe', return_value='Synthetic-generated-42!'):
                original = app.kube.side_effect
                def fail(cfg, *args, stage=stage, original=original, **kw):
                    if args[0] == stage:
                        raise TimeoutError('sensitive raw fixture')
                    return original(cfg, *args, **kw)
                app.kube.side_effect = fail
                with self.assertRaisesRegex(app.InputError, 'recovery') as error:
                    mod.run(app, c, self.parser().parse_args(['rotate-passwords', '--generate']))
                self.assertNotIn('sensitive raw fixture', str(error.exception))
                self.assertNotIn('Synthetic-generated-42!', out.getvalue())
                self.assertIn(('secret', 'gateway-basic'), store)
                auth.assert_not_called()

    def test_all_rotation_methods_reject_oidc_and_cancel_before_reads(self):
        mod = self.module()
        for mode in ('--prompt', '--generate', '--from-env'):
            with self.subTest(mode=mode), patch.object(app, 'kube') as kube, \
                 patch('builtins.input', return_value='no') as prompt, \
                 patch('sys.stdin.isatty', return_value=True), patch('sys.stderr.isatty', return_value=True), \
                 patch('sys.stdout', Terminal()), patch.object(mod, 'rotate') as rotate:
                args = self.parser().parse_args(['rotate-passwords', mode])
                with self.assertRaisesRegex(app.InputError, 'provider'):
                    mod.run(app, dict(BASE, mode='oidc'), args)
                prompt.assert_not_called()
                with self.assertRaisesRegex(app.InputError, 'Cancelled'):
                    mod.run(app, BASE, args)
                kube.assert_not_called()
                rotate.assert_not_called()

    def test_all_rotation_methods_fail_safely_after_rollout_authentication(self):
        password = 'Synthetic-password-matrix-42!'
        for mode in ('--prompt', '--generate', '--from-env'):
            with self.subTest(mode=mode), self.rotation_fixture() as (mod, c, store, writes, out, auth), \
                 patch('getpass.getpass', return_value=password), \
                 patch('secrets.token_urlsafe', return_value=password), \
                 patch.dict('os.environ', {'HERMES_SETUP_NEW_PASSWORD': password}):
                auth.side_effect = RuntimeError(password)
                with self.assertRaisesRegex(app.InputError, 'recovery') as error:
                    mod.run(app, c, self.parser().parse_args(['rotate-passwords', mode]))
                self.assertNotIn(password, out.getvalue() + str(error.exception))
                self.assertNotIn('Password rotation verified', out.getvalue())
                self.assertIn(('secret', 'gateway-basic'), store)
                self.assertFalse(any(args[0] == 'delete' for args, _ in writes))

    def test_parser_modes_and_malformed_arguments(self):
        p = self.parser()
        self.assertEqual(p.parse_args(['show-passwords']).command, 'show-passwords')
        self.assertFalse(p.parse_args(['rotate-passwords']).generate)
        for argv in (['rotate-passwords', '--prompt', '--generate'],
                     ['rotate-passwords', '--from-env', '--generate'],
                     ['rotate-passwords', 'secret'], ['show-passwords', '--generate']):
            with self.subTest(argv=argv), patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit):
                p.parse_args(argv)


if __name__ == '__main__':
    unittest.main()
