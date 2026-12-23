"""Create-only instance skill/workspace seed and narrow revision transition."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import ansible_bootstrap as addon
import installer as app
from test_ms1 import CONFIG


class Seed(unittest.TestCase):
    def objects(self, enabled=True):
        return app.render(dict(CONFIG,
                               ansible_bootstrap='enabled' if enabled else 'disabled'))

    def templates(self):
        return json.loads(next(o['data']['templates.json'] for o in self.objects()
                               if o['metadata']['name'].startswith('gateway-ansible-')))

    def test_disabled_has_no_seed_or_bootstrap(self):
        objects = self.objects(False)
        self.assertFalse(any(o['metadata']['name'].startswith('gateway-ansible-') for o in objects))
        self.assertNotIn('tbo-ansible', json.dumps(objects))
        self.assertNotIn('workspace/ansible/AGENTS.md', json.dumps(objects))
        pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
        self.assertNotIn('/opt/data/ansible/bin', str(pod['containers'][0]['command']))
        self.assertNotIn('ansible_bootstrap.py', json.dumps(pod))

    def test_enabled_seed_valid_paths_and_skill(self):
        templates = self.templates()
        self.assertIn('workspace/ansible/README.md', templates)
        agents = Path(app.__file__).resolve().parents[1] / 'examples/workspace/ansible/AGENTS.md'
        self.assertEqual(templates['workspace/ansible/AGENTS.md'], agents.read_text())
        skill = templates['skills/tbo-ansible/SKILL.md']
        header, body = skill[4:].split('\n---\n', 1)
        self.assertTrue(skill.startswith('---\n'))
        self.assertIn('name: tbo-ansible', header)
        description = next(l.split(': ', 1)[1].strip('"') for l in header.splitlines()
                           if l.startswith('description:'))
        self.assertLessEqual(len(description), 60)
        self.assertTrue(body.strip())
        self.assertIn('Test reversible policy changes', body)
        self.assertIn('outer deadline', body)
        self.assertNotIn('profiles/', '\n'.join(templates))
        for path in templates:
            self.assertTrue(path.startswith('workspace/ansible/') or path in ('skills/tbo-ansible/SKILL.md', 'home/.profile', 'home/.bash_profile', 'home/.bashrc'))
            self.assertNotIn('..', Path(path).parts)
        for target in ['inventory/hosts.ini', 'playbooks/ping-local.yml',
                       'roles/requirements.yml', 'collections/requirements.yml']:
            self.assertIn('workspace/ansible/' + target, templates)

    def test_create_preserve_custom_files_and_repeat_no_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with (patch.object(addon, 'HOME', home),
                  patch.object(addon, 'existing_environment', return_value=True)):
                addon.bootstrap(self.templates())
                agents = home / 'workspace/ansible/AGENTS.md'
                self.assertEqual(agents.read_text(), self.templates()['workspace/ansible/AGENTS.md'])
                self.assertEqual(agents.stat().st_mode & 0o777, 0o600)
                custom = ['workspace/ansible/AGENTS.md', 'skills/tbo-ansible/SKILL.md', 'workspace/ansible/README.md',
                          'workspace/ansible/ansible.cfg', 'workspace/ansible/inventory/hosts.ini',
                          'home/.bash_profile', 'home/.profile', 'home/.bashrc']
                for name in custom:
                    (home / name).write_text('operator-owned\n')
                def snapshot():
                    return {str(p.relative_to(home)): (p.stat().st_ino, p.stat().st_mtime_ns,
                            p.stat().st_mode, p.read_bytes() if p.is_file() else None)
                            for p in home.rglob('*')}
                before = snapshot()
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    addon.bootstrap(self.templates())
                self.assertIn('0 files created', output.getvalue())
                self.assertEqual(snapshot(), before)
                # Rendering disabled cannot remove persistent user content.
                self.objects(False)
                self.assertEqual(snapshot(), before)

    def test_unsafe_seed_stops_before_environment_or_writes(self):
        for path in ['profiles/other/skills/tbo-ansible/SKILL.md', '/etc/test',
                     'workspace/ansible/../../auth.json']:
            with tempfile.TemporaryDirectory() as tmp:
                with (patch.object(addon, 'HOME', Path(tmp)),
                      patch.object(addon, 'existing_environment') as check,
                      self.assertRaisesRegex(ValueError, 'Invalid template')):
                    addon.bootstrap({path: 'no'})
                check.assert_not_called()
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_unrecognized_addon_policy_is_not_adopted(self):
        import copy
        c = dict(CONFIG, ansible_bootstrap='enabled')
        expected = self.objects()
        actual = copy.deepcopy(next(o for o in expected if o['kind'] == 'Deployment')['spec']['template']['spec'])
        for volume in actual['volumes']:
            if volume['name'] == 'ansible-bootstrap':
                volume['configMap']['name'] = 'gateway-ansible-' + '0' * 16
        with patch.object(app, 'lookup') as lookup:
            baseline = app.reviewed_feature_baseline(c, copy.deepcopy(expected), actual)
        self.assertEqual(baseline, expected)
        lookup.assert_not_called()


if __name__ == '__main__':
    unittest.main()
