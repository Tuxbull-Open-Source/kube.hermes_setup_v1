"""Opt-in source contract, NOT image qualification. Run in an offline sandbox:

    /opt/hermes/.venv/bin/python -ISB tests/native_fixture.py /local/hermes-agent [1.0.8]

Use an empty private HOME=HERMES_HOME=TMPDIR. The runner supplies Python and
site-packages, not Hermes code. The local stamp models the image metadata for
this exact Git object; neither the actual image stamp nor dependencies are
verified by this test. Ordinary test discovery continues to test the runner.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.append(str(Path(__file__).resolve().parents[1] / 'lib'))
from skill_runtime import NATIVE_COMMITS  # noqa: E402

ROOT = Path('/opt/hermes')


def native_source(code):
    # Redirect source imports and their path checks together. Leave the image
    # interpreter, dependencies, digest literals and all build checks intact.
    return code.replace("'/opt/hermes'", repr(str(ROOT))).replace(
        "'/opt/hermes/tools'", repr(str(ROOT / 'tools')))


def export(repo, target, version):
    pin = NATIVE_COMMITS[version]
    env = dict(PATH='/usr/bin:/bin', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
               GIT_NO_REPLACE_OBJECTS='1', GIT_ALLOW_PROTOCOL='', GIT_NO_LAZY_FETCH='1')
    with tempfile.TemporaryFile(dir=target) as stream:
        subprocess.run(['git', '-C', repo, 'archive', '--format=tar', pin, '--', '*.py',
                        ':!tests', ':!skills', ':!optional-skills'], stdout=stream, env=env,
                       check=True, timeout=60)
        stream.seek(0)
        with tarfile.open(fileobj=stream) as archive:
            if archive.pax_headers.get('comment') != pin:
                raise ValueError('Unexpected source commit')
            for item in archive:
                if item.isfile() and item.name.endswith('.py'):
                    archive.extract(item, target, filter='data')
    (target / 'install-stamp.json').write_text(json.dumps(dict(
        source='local', commit=pin, baseVersion=version, displayVersion=version, distance=0, dirty=False,
        updateMechanism='external')))


def main(repo, version='1.0.8'):
    home = Path(os.environ['HOME']).resolve(strict=True)
    if (os.geteuid() != 10000 or home.stat().st_uid != os.geteuid() or home.stat().st_mode & 0o077
            or any(home.iterdir()) or any(os.environ.get(k) != str(home) for k in ('HERMES_HOME', 'TMPDIR'))
            or not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode)):
        raise SystemExit('Require isolated image Python -ISB and an empty private fixture home')
    os.umask(0o077)
    sys.path.extend([str(Path(__file__).resolve().parent),
                     '/opt/hermes/.venv/lib/python%d.%d/site-packages' % sys.version_info[:2]])
    print(f'Offline source contract {version} {NATIVE_COMMITS[version]}; synthetic local stamp, not an image test', flush=True)
    with tempfile.TemporaryDirectory(dir=home) as tmp, patch('native_fixture.ROOT', Path(tmp)):
        export(repo, Path(tmp), version)
        suite = unittest.defaultTestLoader.loadTestsFromNames([
            'test_persona_capture', 'test_persona_writer', 'test_skill_stock',
            'test_skill_stock_flow', 'test_skill_locks', 'test_skill_transport'])
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() and result.testsRun and not result.skipped else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
