"""Exercise shell seeds without depending on installed host addons."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ShellPathTests(unittest.TestCase):
    def test_installed_paths_and_repeat_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dirs = ['opt/hermes/bin', 'opt/hermes/.venv/bin',
                    'opt/data/ansible/bin', 'opt/data/uv/bin']
            for directory in dirs:
                (root / directory).mkdir(parents=True)
            expected = [str(root / d) for d in dirs]
            for name in ('.profile', '.bash_profile', '.bashrc'):
                text = (ROOT / 'examples/bootstrap-shared/home' / name).read_text()
                text = text.replace('/opt/', str(root / 'opt') + '/')
                script = root / name
                script.write_text(text)
                env = dict(os.environ, PATH='/custom/bin:/usr/bin:/bin:' + expected[1])
                for shell in ('/bin/bash', '/bin/sh'):
                    result = subprocess.run([shell, '-c', ('. "$1"; first=$PATH; . "$1"; '
                                             '[ "$first" = "$PATH" ] || exit 1; printf "%s" "$PATH"'),
                                             'probe', str(script)], env=env, text=True, capture_output=True, check=True)
                    paths = result.stdout.split(':')
                    self.assertEqual(paths[:2], expected[:2])
                    self.assertEqual(paths[2:5], ['/custom/bin', '/usr/bin', '/bin'])
                    self.assertEqual(paths[5:], expected[2:])
                    self.assertEqual(len(paths), len(set(paths)))
                    self.assertNotIn(str(root / 'opt/data/addon-venv/bin'), paths)
            for directory in dirs:
                (root / directory).rmdir()
            result = subprocess.run(['/bin/sh', '-c', '. "$1"; printf "%s" "$PATH"',
                                     'probe', str(script)], env=dict(os.environ, PATH='/custom:/usr/bin:/bin'),
                                    text=True, capture_output=True, check=True)
            self.assertEqual(result.stdout, '/custom:/usr/bin:/bin')
