"""Pinned controller dependencies and missing-module guide contract."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import ansible_bootstrap as addon
import installer as app
from test_ms1 import CONFIG

REQUESTED = ['requests', 'urllib3', 'paramiko', 'netaddr', 'jmespath', 'xmltodict',
             'lxml', 'python-dateutil', 'pytz', 'dnspython', 'jsonschema', 'passlib',
             'pyOpenSSL', 'six', 'psutil']


class Dependencies(unittest.TestCase):
    def test_requirements_are_the_actual_bootstrap_contract(self):
        self.assertTrue(hasattr(addon, 'requirement_pins'), 'Pinned file must drive bootstrap')
        pins = addon.requirement_pins()
        self.assertEqual(len(REQUESTED), len(set(REQUESTED)))
        self.assertTrue(set(REQUESTED) <= pins.keys())
        self.assertEqual(pins['ansible'], '15.1.0')
        self.assertEqual(pins['ansible-core'], '2.22.1')
        objects = app.render(dict(CONFIG, workspace_size='10Gi', ansible_bootstrap='enabled'))
        data = next(o['data'] for o in objects if o['metadata']['name'].startswith('gateway-ansible-'))
        self.assertEqual(data['requirements.txt'], addon.REQUIREMENTS.read_text())
        self.assertEqual(addon.IMPORTS['python-dateutil'], 'dateutil')
        self.assertEqual(addon.IMPORTS['dnspython'], 'dns')
        self.assertEqual(addon.IMPORTS['pyOpenSSL'], 'OpenSSL')

    def test_missing_module_guide_has_separate_approval_boundaries(self):
        root = Path(app.__file__).resolve().parents[1]
        text = (root / 'examples/bootstrap-shared/skills/tbo-ansible/SKILL.md').read_text()
        for phrase in ("couldn't resolve module/action", 'FQCN', 'ansible-doc -t module',
                       'ansible-galaxy collection list', 'requires_ansible', 'official',
                       'controller', 'managed target', 'delegate_to', 'ansible_python_interpreter',
                       'ModuleNotFoundError', 'python-dateutil', 'dnspython', 'pyOpenSSL',
                       '--dry-run', 'pip check', 'explicit approval', 'host-key checking',
                       '/opt/ansible-bootstrap/requirements.txt',
                       '/opt/data/workspace/ansible/requirements.txt',
                       'collections/requirements.yml', 'No automatic Galaxy'):
            self.assertIn(phrase, text)
        self.assertIn('never pass an error', text)
        self.assertIn('not** fixed by installing into this controller', text)
        self.assertNotIn('ansible-config dump', text)
        templates = json.loads(next(o['data']['templates.json'] for o in app.render(
            dict(CONFIG, workspace_size='10Gi', ansible_bootstrap='enabled'))
            if o['metadata']['name'].startswith('gateway-ansible-')))
        self.assertIn('workspace/ansible/requirements.txt', templates)
        self.assertIn('requests==2.34.2', templates['workspace/ansible/requirements.txt'])

    def test_missing_dependency_is_reported_without_install(self):
        pins = {'ansible': '15.1.0', 'ansible-core': '2.22.1', 'requests': '2.34.2'}
        from types import SimpleNamespace
        with (patch.object(Path, 'exists', return_value=True),
              patch.object(Path, 'is_file', return_value=True),
              patch.object(addon, 'safe'),
              patch.object(addon, 'run', side_effect=[
                  SimpleNamespace(stdout='uv ' + addon.UV),
                  SimpleNamespace(stdout=json.dumps([addon.PYTHON, {**pins, 'requests': None}]))]) as run,
              self.assertRaisesRegex(ValueError, 'requests.*missing')):
            addon.existing_environment(pins)
        self.assertEqual(run.call_count, 2)
        self.assertFalse(any('install' in call.args[0] for call in run.call_args_list))


if __name__ == '__main__':
    unittest.main()
