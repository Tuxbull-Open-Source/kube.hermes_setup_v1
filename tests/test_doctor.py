"""Offline doctor contracts; synthetic probes only, never operator state."""
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
from unittest.mock import patch

import doctor
import installer as app
from test_ms1 import CONFIG


class ClusterChecks(unittest.TestCase):
    def test_api_failure_does_not_hide_public_checks_or_summary(self):
        out = io.StringIO()
        with patch.object(app, 'kube', side_effect=TimeoutError), patch.object(doctor, 'https_checks', create=True) as https, patch.object(doctor, 'runtime_checks', create=True):
            code = doctor.run(app, CONFIG.copy(), out)
        self.assertEqual(code, 1)
        https.assert_called_once()
        text = out.getvalue()
        self.assertIn(f'Local Python {sys.version.split()[0]} ({sys.executable!a})', text)
        headings = ['Target', 'Deployment and storage', 'Routing and authentication', 'Optional tooling', 'Policy and summary']
        self.assertEqual(sorted(headings, key=text.index), headings)
        self.assertIn('SKIP', text)
        self.assertIn('FAIL API connectivity', text)
        self.assertNotIn('Healthy', text)

    def test_cluster_success_legacy_and_disabled_features(self):
        c = CONFIG.copy()
        objects = app.render(c)
        pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
        def lookup(c, kind, name, fields, optional=False):
            if fields == ['metadata.name', 'metadata.labels.' + app.OWNER, 'status.phase']:
                return c['namespace'] + '|' + c['installation_id'] + '|Active'
            if kind.lower() == 'deployment' and 'status.observedGeneration' in fields:
                return '1|1|1|1|1|1'
            if kind.lower() == 'secret': return c['installation_id'] + '|true|Opaque'
            obj = next(o for o in objects if o['kind'].lower() == kind.lower() and o['metadata']['name'] == name)
            if kind == 'namespace':
                return '|'.join([c['namespace'], c['installation_id'], objects[0]['metadata']['annotations']['hermes-setup-config'], 'Active'])
            if fields == ['spec']: return __import__('json').dumps(obj['spec'])
            if kind == 'ConfigMap':
                if fields == ['data']: return __import__('json').dumps(obj['data'])
                return c['installation_id'] + '|true'
            if kind == 'PersistentVolumeClaim': return c['installation_id'] + '|Bound|local-path|10Gi|ReadWriteOnce'
            if fields == ['metadata.labels.' + app.OWNER]: return c['installation_id']
            raise AssertionError((kind, name, fields))
        out = io.StringIO()
        with patch.object(app, 'kube', return_value='ok'), patch.object(app, 'lookup', side_effect=lookup), \
             patch.object(app, 'deployment_spec', return_value=pod), \
             patch('reconcile.selected_objects', return_value=objects), \
             patch.object(doctor, 'https_checks', create=True), patch.object(doctor, 'runtime_probe', return_value={'status': 'OK'}), \
             patch.object(doctor, 'runtime_checks', create=True) as runtime:
            self.assertEqual(doctor.run(app, c, out), 0)
        self.assertIn('PVC/home', out.getvalue())
        self.assertNotIn('PVC/workspace', out.getvalue())
        runtime.assert_called_once()
        self.assertEqual(c, CONFIG)

    def test_namespace_fingerprint_failure_and_addon_policy_checks(self):
        c = dict(CONFIG, skills_write_approval=False, ansible_bootstrap='enabled')
        out = io.StringIO()
        objects = app.render(c)
        seen = []
        def lookup(c, kind, name, fields, optional=False):
            seen.append((kind, name, fields))
            if kind == 'namespace': return c['namespace'] + '|' + c['installation_id'] + '|Active'
            if kind == 'ConfigMap':
                obj = next(o for o in objects if o['kind'] == kind and o['metadata']['name'] == name)
                if fields == ['metadata.labels.' + app.OWNER, 'immutable']: return c['installation_id'] + '|true'
                if fields == ['binaryData']: return ''
                return __import__('json').dumps(obj['data'])
            raise ValueError('other checks deliberately fail')
        with patch.object(app, 'kube', return_value='ok'), patch.object(app, 'lookup', side_effect=lookup), \
             patch.object(app, 'namespace_state', return_value=False), patch('reconcile.selected_objects', return_value=objects), \
             patch.object(doctor, 'https_checks'), patch.object(doctor, 'runtime_checks'):
            self.assertEqual(doctor.run(app, c, out), 1)
        self.assertIn('FAIL Namespace saved-configuration fingerprint', out.getvalue())
        self.assertIn('OK Skill-write approval equals saved false', out.getvalue())
        self.assertTrue(any(kind == 'ConfigMap' and name.startswith('gateway-ansible-') for kind, name, _ in seen))

    def test_internal_health_is_in_routing_section(self):
        out = io.StringIO()
        with patch.object(app, 'kube', side_effect=TimeoutError), patch.object(doctor, 'https_checks'):
            doctor.run(app, CONFIG.copy(), out)
        text = out.getvalue()
        self.assertLess(text.index('Internal application health'), text.index('Optional tooling'))

    def test_remote_transport_failure_is_distinct_and_bounded(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            identity = Path(directory) / 'identity'
            identity.touch(mode=0o600)
            c = dict(CONFIG, ssh_target='operator@admin.example.test', ssh_identity=str(identity))
            out = io.StringIO()
            with patch.object(doctor.subprocess, 'run', return_value=subprocess.CompletedProcess([], 255, 'SECRET', 'SECRET')) as ssh, \
                 patch.object(app, 'kube') as kube, patch.object(doctor, 'https_checks') as https:
                self.assertEqual(doctor.run(app, c, out), 1)
            kube.assert_not_called()
            https.assert_called_once()
            self.assertEqual(ssh.call_args.kwargs['input'], '')
            self.assertEqual(ssh.call_args.kwargs['timeout'], 15)
            self.assertEqual(ssh.call_args.args[0][-1], 'true')
            self.assertIn('FAIL SSH transport', out.getvalue())
            self.assertIn('SKIP API connectivity', out.getvalue())
            self.assertNotIn('SECRET', out.getvalue())

    def test_configure_fields_have_explicit_coverage(self):
        self.assertEqual(set(doctor.FIELD_COVERAGE), set(app.OPERATOR_FIELDS) | {
            'installation_id', 'image', 'image_amd64_digest', 'image_arm64_digest'})


class HTTPSChecks(unittest.TestCase):
    def test_native_401_is_success_and_oidc_is_skipped(self):
        r = doctor.Report(io.StringIO())
        with patch.object(doctor, 'https_request', create=True, side_effect=[
            (200, b'{"auth_required":true,"auth_providers":["basic"]}', None), (401, b'', None)]) as request:
            doctor.https_checks(app, CONFIG, r)
        self.assertEqual(r.finish(), 0)
        self.assertEqual(request.call_count, 2)
        self.assertIn('401 is expected', r.stream.getvalue())

    def test_oidc_endpoint_is_checked_against_discovery_without_redirect_following(self):
        from urllib.parse import urlencode
        c = dict(CONFIG, mode='oidc', issuer='https://id.example.test', client_id='client')
        del c['username']
        params = {'client_id': 'client', 'redirect_uri': c['public_url'] + '/auth/callback', 'response_type': 'code',
                      'code_challenge_method': 'S256', 'code_challenge': 'a' * 43, 'state': 'PRIVATE_STATE', 'scope': 'openid profile email'}
        for endpoint, expected in [('https://id.example.test/authorize', 0), ('https://evil.example.test/authorize', 1)]:
            r = doctor.Report(io.StringIO())
            with patch.object(doctor, 'https_request', create=True, side_effect=[
                (200, b'{"auth_required":true,"auth_providers":["self-hosted"]}', None), (401, b'', None),
                (200, b'{"issuer":"https://id.example.test","authorization_endpoint":"https://id.example.test/authorize"}', None),
                (302, b'', endpoint + '?' + urlencode(params))]):
                doctor.https_checks(app, c, r)
            self.assertEqual(r.finish(), expected)
            self.assertNotIn('PRIVATE_STATE', r.stream.getvalue())
            self.assertIn('browser login', r.stream.getvalue())

    def test_malformed_status_is_a_failure_not_a_traceback(self):
        r = doctor.Report(io.StringIO())
        with patch.object(doctor, 'https_request', side_effect=[(200, b'[]', None), (401, b'', None)]):
            doctor.https_checks(app, CONFIG, r)
        self.assertEqual(r.counts['FAIL'], 1)
        self.assertEqual(r.counts['OK'], 1)

    def test_status_timeout_continues_anonymous_probe(self):
        r = doctor.Report(io.StringIO())
        with patch.object(doctor, 'https_request', create=True, side_effect=[TimeoutError, (200, b'', None)]) as request:
            doctor.https_checks(app, CONFIG, r)
        self.assertEqual(r.counts['FAIL'], 2)
        self.assertEqual(request.call_count, 2)


class RuntimeSelection(unittest.TestCase):
    def test_disabled_addons_never_probed_and_effective_shell_skipped(self):
        r = doctor.Report(io.StringIO())
        with patch.object(doctor, 'runtime_probe', create=True, return_value={'status': 'OK'}) as probe:
            doctor.runtime_checks(app, CONFIG, r, True)
        names = [call.args[2] for call in probe.call_args_list]
        self.assertEqual(names, ['commands'])
        self.assertIn('Effective agent PATH/aliases', r.stream.getvalue())
        self.assertIn('disabled', r.stream.getvalue())

    def test_enabled_probes_continue_after_failure_without_raw_output(self):
        c = dict(CONFIG, ansible_bootstrap='enabled', ssh_keygen='enabled')
        r = doctor.Report(io.StringIO())
        with patch.object(doctor, 'runtime_probe', create=True, side_effect=[TimeoutError] + [{'status': 'OK'}] * 6) as probe:
            doctor.runtime_checks(app, c, r, True)
        self.assertEqual([x.args[2] for x in probe.call_args_list],
                         ['commands', 'packages', 'ansible', 'workspace', 'profiles', 'ssh'])
        self.assertEqual(r.counts['FAIL'], 1)

    def test_unverified_workload_never_executes(self):
        r = doctor.Report(io.StringIO())
        with patch.object(doctor, 'runtime_probe', create=True) as probe:
            doctor.runtime_checks(app, dict(CONFIG, ssh_keygen='enabled'), r, False)
        probe.assert_not_called()
        self.assertEqual(r.finish(), 1)


class EntryPoint(unittest.TestCase):
    def test_help_describes_read_only_report(self):
        import contextlib
        out = io.StringIO()
        with patch.object(sys, 'argv', ['installer.py', 'doctor', '--help']), contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as result:
            app.main()
        self.assertEqual(result.exception.code, 0)
        self.assertIn('read-only', out.getvalue())
        self.assertIn('nonzero', out.getvalue())

    def test_doctor_routes_saved_settings_to_report_and_propagates_exit(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'instance.json'
            config.write_text(json.dumps(CONFIG))
            config.chmod(0o600)
            with patch.object(sys, 'argv', ['installer.py', 'doctor', '--config', str(config)]), \
                 patch.object(doctor, 'run', return_value=1) as run, \
                 patch.object(app, 'require_single_layout'), \
                 patch.object(app, 'verify_release', side_effect=AssertionError('old doctor called')), \
                 patch.dict(__import__('os').environ, {'HERMES_SETUP_NAMESPACE': 'ignored'}), \
                 self.assertRaises(SystemExit) as result:
                app.main()
            self.assertEqual(result.exception.code, 1)
            self.assertEqual(run.call_args.args[1], CONFIG)


class Reporting(unittest.TestCase):
    def test_failures_continue_counts_and_required_skip(self):
        out = io.StringIO()
        report = doctor.Report(out)
        report.check('broken', lambda: (_ for _ in ()).throw(ValueError('SECRET')), 'inspect safely')
        report.check('next', lambda: True)
        report.skip('dependent', 'broken prerequisite', required=True)
        report.info('manual follow-up')
        self.assertEqual(report.finish(), 1)
        text = out.getvalue()
        self.assertIn('OK=1 WARN=0 FAIL=1 SKIP=1', text)
        self.assertNotIn('SECRET', text)
        self.assertNotIn('\x1b', text)
        self.assertNotIn('Healthy', text)

    def test_warning_is_not_counted_as_a_pass(self):
        r = doctor.Report(io.StringIO())
        r.check('preserved custom', lambda: {'status': 'WARN'})
        self.assertEqual(r.counts['WARN'], 1)
        self.assertEqual(r.counts['OK'], 0)
        self.assertEqual(r.finish(), 0)

    def test_required_skip_alone_is_incomplete(self):
        report = doctor.Report(io.StringIO())
        report.skip('required', 'not verified', required=True)
        self.assertEqual(report.finish(), 1)

    def test_colour_only_tty(self):
        class TTY(io.StringIO):
            def isatty(self): return True
        out = TTY()
        report = doctor.Report(out)
        report.check('ok', lambda: True)
        self.assertEqual(report.finish(), 0)
        self.assertIn('\x1b[', out.getvalue())
