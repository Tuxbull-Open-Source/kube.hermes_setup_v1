"""Exercise the shared launcher with a private PATH and no cluster tools."""
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ('configure.sh', 'install.sh', 'doctor.sh', 'maintenance.sh')


class Launcher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = Path(tmp.name)
        (self.bin / 'dirname').symlink_to(shutil.which('dirname'))
        self.log = self.bin / 'dispatch'

    def interpreter(self, name, minor):
        # Simulate the version only during the probe; run the real CLI otherwise.
        exe = self.bin / name
        exe.write_text(f'''#!/bin/sh
[ "$1 $2" = '-I -B' ] || exit 99
if [ "$3" = -c ]; then
    exec {shlex.quote(sys.executable)} -I -B -c "import sys; sys.version_info = (3, {minor}, 0); $4"
fi
printf '%s' "${{0##*/}}" >> "$HOME/dispatch"
exec {shlex.quote(sys.executable)} "$@"
''')
        exe.chmod(0o700)
        return str(exe)

    def launch(self, script, **env):
        self.log.unlink(missing_ok=True)
        return subprocess.run([ROOT / script, '--help'], cwd=self.bin,
                              env=dict(PATH=str(self.bin), HOME=str(self.bin), TMPDIR=str(self.bin), **env),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)

    def test_old_default_falls_back_before_dispatch(self):
        self.interpreter('python3', 9)
        self.interpreter('python3.12', 12)
        for script in SCRIPTS:
            with self.subTest(script=script):
                result = self.launch(script)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(script, result.stdout)
                self.assertEqual(self.log.read_text(), 'python3.12')

    def test_default_and_explicit_priority(self):
        self.interpreter('python3', 10)
        self.interpreter('python3.12', 12)
        override = self.interpreter('chosen python', 11)
        for env, expected in [({}, 'python3'), ({'HERMES_SETUP_PYTHON': override}, 'chosen python'),
                              ({'HERMES_SETUP_PYTHON': 'python3.12'}, 'python3.12')]:
            result = self.launch('maintenance.sh', **env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.log.read_text(), expected)

    def test_no_compatible_interpreter_or_invalid_override(self):
        self.interpreter('python3', 9)
        for override in (None, '', 'missing', 'python3', '/bin/true'):
            env = {}
            if override is not None:
                self.interpreter('python3.12', 12)
                env['HERMES_SETUP_PYTHON'] = override
            with self.subTest(override=override):
                result = self.launch('configure.sh', **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.log.exists())
                self.assertIn('Python 3.10+', result.stderr)
                self.assertIn('HERMES_SETUP_PYTHON', result.stderr)
                self.assertEqual(result.stdout, '')
