"""Execute the pinned image's real CLI and skill write gate, without live state."""
import os
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
assert os.getuid() == 10000
with tempfile.TemporaryDirectory(dir=root / '.qa', prefix='skill-gate-') as tmp:
    env = {'PATH': '/opt/hermes/bin:/opt/hermes/.venv/bin:/usr/bin:/bin',
           'HOME': '/opt/data', 'HERMES_HOME': '/opt/data',
           'PYTHONDONTWRITEBYTECODE': '1', 'PROOT_TMP_DIR': tmp}
    result = subprocess.run([str(root / '.qa/proot-static'), '-r', str(root / '.qa/image'),
                    '-b', '/dev', '-b', '/proc', '-b', tmp + ':/opt/data',
                    '-b', str(root / 'tests/skills_approval_image_probe.py') + ':/probe.py',
                    '-w', '/opt/data', '/opt/hermes/docker/main-wrapper.sh',
                    '/opt/hermes/.venv/bin/python', '-I', '-B', '/probe.py'],
                   env=env, check=True, timeout=90, capture_output=True, text=True)
    print(result.stdout)
    assert 'Traceback' not in result.stderr, result.stderr
    for marker in ('native hermes config set', 'actual native skill_manage stages create', 'explicit false permits native create'):
        assert marker in result.stdout, (marker, result.stderr)
