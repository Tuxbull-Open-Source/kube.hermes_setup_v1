"""Official stable-major selection: no Docker config or stored registry credentials."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import installer as app


class ImageSelection(unittest.TestCase):
    def test_numeric_stable_major_only(self):
        tags = ['latest', 'stable', 'v2.0.0', 'v1.9.9', 'v1.10.0',
                'v1.11.0-rc1', 'rc.1-v1.20.0', 'v1.10.0-desktop', 'v1.01.0']
        self.assertEqual(app.latest_stable_tag(tags), 'v1.10.0')
        with self.assertRaises(app.InputError):
            app.latest_stable_tag(['latest', 'v2.0.0', 'v1.0.0-rc1'])

    def test_resolved_reference_is_used_by_both_containers(self):
        from test_ms1 import CONFIG
        c = dict(CONFIG, image='docker.io/nousresearch/hermes-agent:v1.10.0@sha256:' + 'b' * 64,
                 image_amd64_digest='sha256:' + 'c' * 64, image_arm64_digest='sha256:' + 'd' * 64)
        app.validate(c)
        pod = next(o for o in app.render(c) if o['kind'] == 'Deployment')['spec']['template']['spec']
        self.assertEqual(pod['containers'][0]['image'], c['image'])
        self.assertEqual(pod['initContainers'][0]['image'], c['image'])
        for bad in ('docker.io/other/image:v1.0.0@sha256:' + 'b' * 64,
                    'docker.io/nousresearch/hermes-agent:latest',
                    'docker.io/nousresearch/hermes-agent:v2.0.0@sha256:' + 'b' * 64):
            with self.assertRaises(app.InputError):
                app.validate(dict(c, image=bad))

    def test_registry_resolution_pins_index_and_both_architectures(self):
        import hashlib
        import json
        raw = json.dumps({'manifests': [
            {'platform': {'os': 'linux', 'architecture': arch}, 'digest': 'sha256:' + digit * 64}
            for arch, digit in [('amd64', 'c'), ('arm64', 'd')]]}).encode()
        index = 'sha256:' + hashlib.sha256(raw).hexdigest()
        responses = [
            (json.dumps({'token': 'synthetic-public-pull-token'}).encode(), {}),
            (json.dumps({'tags': ['v1.0.1']}).encode(), {'link': '</v2/nousresearch/hermes-agent/tags/list?n=1000&last=v1.0.1>; rel="next"'}),
            (json.dumps({'tags': ['v1.0.2', 'v2.0.0', 'v1.0.3-desktop']}).encode(), {}),
            (raw, {'docker-content-digest': index}),
        ]
        with patch.object(app, 'public_get', side_effect=responses) as fetch:
            result = app.resolve_image()
        self.assertEqual(fetch.call_count, 4)
        self.assertEqual(result['image'], 'docker.io/nousresearch/hermes-agent:v1.0.2@' + index)
        self.assertEqual(result['image_arm64_digest'], 'sha256:' + 'd' * 64)
        responses[-1] = (raw, {'docker-content-digest': 'sha256:' + '0' * 64})
        with patch.object(app, 'public_get', side_effect=responses), self.assertRaises(app.InputError):
            app.resolve_image()
        responses[1] = (json.dumps({'tags': []}).encode(), {'link': '<https://other.example.test/steal>; rel="next"'})
        with patch.object(app, 'public_get', side_effect=responses), self.assertRaises(app.InputError):
            app.resolve_image()

    def test_existing_releases_never_resolve_or_upgrade(self):
        from test_ms1 import CONFIG
        with patch.object(app, 'resolve_image', side_effect=AssertionError('registry contacted')):
            self.assertEqual(app.select_install_image(CONFIG, True), CONFIG)
            pinned = dict(CONFIG, image=app.IMAGE)
            self.assertEqual(app.select_install_image(pinned, False), pinned)

    def test_fresh_selection_and_private_atomic_save(self):
        import json
        import tempfile

        from test_ms1 import CONFIG
        selected = {'image': app.IMAGE, 'image_amd64_digest': 'sha256:' + 'c' * 64,
                    'image_arm64_digest': 'sha256:' + 'd' * 64}
        with patch.object(app, 'resolve_image', return_value=selected):
            c = app.select_install_image(CONFIG, False)
        self.assertEqual(c, dict(CONFIG, **selected))
        self.assertNotIn('image', CONFIG)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o700)
            path = root / 'instance.json'
            path.write_text(json.dumps(CONFIG))
            path.chmod(0o600)
            app.save_image_selection(path, CONFIG, c)
            self.assertEqual(json.loads(path.read_text()), c)
            self.assertEqual(path.stat().st_mode & 0o7777, 0o600)
            before = path.read_bytes()
            with self.assertRaises(app.InputError):
                app.save_image_selection(path, CONFIG, c)
            self.assertEqual(path.read_bytes(), before)

    def test_unresolved_offline_render_warns_without_registry_access(self):
        import json
        import subprocess
        import tempfile

        from test_ms1 import CONFIG
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'instance.json'
            path.write_text(json.dumps(CONFIG))
            path.chmod(0o600)
            result = subprocess.run([root / 'install.sh', '--config', path, '--render'],
                                    text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('reference only', result.stderr)
            self.assertEqual(json.loads(result.stdout)['kind'], 'List')

    def test_legacy_config_keeps_original_pin(self):
        from test_ms1 import CONFIG
        pod = next(o for o in app.render(CONFIG) if o['kind'] == 'Deployment')['spec']['template']['spec']
        self.assertEqual(pod['containers'][0]['image'], app.IMAGE)
