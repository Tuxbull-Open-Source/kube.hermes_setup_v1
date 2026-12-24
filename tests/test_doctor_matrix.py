"""Synthetic cluster matrix, exercising the real revision selector and report."""
import copy
import io
import itertools
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import doctor
import installer as app
from test_ms1 import CONFIG


class Matrix(unittest.TestCase):
    def diagnose(self, c, *, revision=False, drift=None, previous=False):
        docs = app.revision_objects(c) if revision else app.render(c)
        pod = copy.deepcopy(next(o for o in docs if o['kind'] == 'Deployment')['spec']['template']['spec'])
        if previous:
            addon = next(o for o in docs if o['metadata']['name'].startswith('gateway-ansible-'))
            templates = json.loads(addon['data']['templates.json'])
            fixture = Path(__file__).parent / 'fixtures' / 'ansible-skill-v061.txt'
            templates['skills/tbo-ansible/SKILL.md'] = fixture.read_text()
            addon['data']['templates.json'] = json.dumps(templates, sort_keys=True)
            ref = next(v['configMap'] for v in pod['volumes'] if v['name'] == 'ansible-bootstrap')
            addon['metadata']['name'] = ref['name'] = 'gateway-ansible-ab57a8f08d142d58'
            if drift == 'unknown':
                addon['metadata']['name'] = ref['name'] = 'gateway-ansible-1111111111111111'
            if drift == 'projection':
                ref['items'] = [{'key': 'templates.json', 'path': 'other'}]
            if drift == 'subpath':
                mounts = pod['containers'][0]['volumeMounts']
                next(m for m in mounts if m['name'] == 'ansible-bootstrap')['subPath'] = 'other'
            if drift == 'content':
                addon['data']['templates.json'] += 'PRIVATE-UNTRUSTED'
        calls = []
        def lookup(config, kind, name, fields, optional=False):
            calls.append((kind, name, fields))
            if kind.lower() == 'secret':
                self.assertEqual(fields, ['metadata.labels.' + app.OWNER, 'immutable', 'type'])
                return c['installation_id'] + '|true|Opaque'
            obj = next(o for o in docs if o['kind'].lower() == kind.lower() and o['metadata']['name'] == name)
            if name.startswith('gateway-ansible-'):
                if fields == ['binaryData']:
                    return json.dumps({'extra': 'PRIVATE-UNTRUSTED'}) if drift == 'binary' else ''
                if fields == ['metadata.labels.' + app.OWNER, 'immutable']:
                    if drift == 'owner': return 'other|true'
                    if drift == 'mutable': return c['installation_id'] + '|false'
            if fields == ['data']: return json.dumps(obj['data'])
            if fields == ['spec']: return json.dumps(obj['spec'])
            if 'status.observedGeneration' in fields: return '2|2|1|1|1|1'
            if fields == ['spec.template.spec.volumes[?(@.name=="policy")].configMap.name']:
                return next(v['configMap']['name'] for v in pod['volumes'] if v['name'] == 'policy')
            if fields == ['spec.template.spec.volumes[*].name']: return ' '.join(v['name'] for v in pod['volumes'])
            if fields == ['spec.template.spec.containers[0].env[?(@.name=="HERMES_DASHBOARD_BASIC_AUTH_USERNAME")].value']:
                return c['username']
            values = []
            for field in fields:
                if field == 'status.phase': value = 'Active' if kind.lower() == 'namespace' else 'Bound'
                elif field == 'spec.accessModes[*]': value = 'ReadWriteOnce'
                elif field == 'metadata.labels.' + app.OWNER: value = c['installation_id']
                elif field == 'metadata.annotations.hermes-setup-config': value = docs[0]['metadata']['annotations']['hermes-setup-config']
                else:
                    value = obj
                    for part in field.split('.'): value = value[part]
                    if type(value) is bool: value = str(value).lower()
                values.append(value)
            return '|'.join(values)
        if drift == 'image': pod['containers'][0]['image'] = 'wrong'
        if drift == 'mount': pod['containers'][0]['volumeMounts'][0]['mountPath'] = '/wrong'
        if drift == 'policy': docs[1]['data']['config.yaml'] += 'corruption'
        if drift == 'addon': docs[-1]['data']['ansible_bootstrap.py'] += '# drift'
        out = io.StringIO()
        with patch.object(app, 'lookup', side_effect=lookup), patch.object(app, 'deployment_spec', return_value=pod), \
             patch.object(app, 'kube', return_value='version') as kube, \
             patch.object(doctor, 'https_checks'), patch.object(doctor, 'runtime_probe', return_value={'status': 'OK'}) as runtime:
            code = doctor.run(app, c, out)
        self.assertTrue(all(call.args[1] == 'get' for call in kube.call_args_list))
        return code, out.getvalue(), calls, runtime.call_args_list

    def test_auth_optional_and_revision_matrix(self):
        for mode, ansible, ssh, approval, revision in itertools.product(
                ('username-password', 'oidc'), (False, True), (False, True), (False, True), (False, True)):
            c = dict(CONFIG, skills_write_approval=approval,
                     ansible_bootstrap='enabled' if ansible else 'disabled', ssh_keygen='enabled' if ssh else 'disabled')
            if mode == 'oidc':
                c.pop('username')
                c.update(mode=mode, issuer='https://id.example.test', client_id='test')
            with self.subTest(mode=mode, ansible=ansible, ssh=ssh, approval=approval, revision=revision):
                code, text, calls, probes = self.diagnose(c, revision=revision)
                self.assertEqual(code, 0, text)
                self.assertEqual(any(k.lower() == 'secret' for k, _, _ in calls), mode == 'username-password')
                names = [call.args[2] for call in probes]
                self.assertEqual('packages' in names, ansible)
                self.assertEqual('ssh' in names, ssh)
                self.assertNotIn('PVC/workspace', text)
                self.assertIn('saved ' + str(approval).lower(), text)
                counts = {name: sum(line.startswith('  ' + name + ' ') for line in text.splitlines()) for name in ('OK', 'WARN', 'FAIL', 'SKIP')}
                self.assertIn(' '.join(f'{name}={count}' for name, count in counts.items()), text)

    def test_verified_previous_ansible_policy_warns_and_runs_checks(self):
        c = dict(CONFIG, ansible_bootstrap='enabled', ssh_keygen='enabled')
        for revision in (False, True):
            with self.subTest(revision=revision):
                code, text, _, probes = self.diagnose(c, revision=revision, previous=True)
                self.assertEqual(code, 0, text)
                self.assertIn('WARN Ansible bootstrap', text)
                self.assertIn('Active: gateway-ansible-ab57a8f08d142d58', text)
                self.assertIn('Available: gateway-ansible-fe44155b35f18f83', text)
                self.assertIn('OK Deployment managed fields and expected mounts', text)
                self.assertTrue({'health', 'packages', 'ssh'} <= {p.args[2] for p in probes})
        self.assertNotIn('WARN Ansible bootstrap', self.diagnose(c)[1])

    def test_untrusted_previous_ansible_policy_blocks_probes(self):
        c = dict(CONFIG, ansible_bootstrap='enabled')
        for drift in ('content', 'owner', 'mutable', 'binary', 'unknown', 'mount', 'projection', 'subpath', 'image'):
            with self.subTest(drift=drift):
                code, text, _, probes = self.diagnose(c, revision=True, previous=True, drift=drift)
                self.assertEqual(code, 1, text)
                self.assertFalse(probes, text)
                self.assertNotIn('WARN Ansible bootstrap', text)
                self.assertNotIn('PRIVATE-UNTRUSTED', text)

    def test_addon_policy_drift_blocks_runtime_probes(self):
        c = dict(CONFIG, ansible_bootstrap='enabled')
        code, text, _, probes = self.diagnose(c, drift='addon')
        self.assertEqual(code, 1, text)
        self.assertFalse(probes, text)

    def test_image_mount_policy_drift_and_legacy_absence(self):
        self.assertEqual(self.diagnose(CONFIG)[0], 0)
        for drift in ('image', 'mount', 'policy'):
            code, text, _, probes = self.diagnose(CONFIG, drift=drift)
            self.assertEqual(code, 1, text)
            self.assertFalse(probes, text)
            self.assertIn('Service/gateway', text)
            self.assertIn('Policy and summary', text)
