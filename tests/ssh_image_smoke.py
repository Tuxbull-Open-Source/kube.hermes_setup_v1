"""Run optional SSH bootstrap through v1.0.2's real wrapper in an isolated rootfs.
No cluster/remote connections; private contents never printed. Requires proot/rootfs.
"""
import argparse
import os
import subprocess
import tempfile
from pathlib import Path


def main(root, proot):
    assert os.getuid() == 10000, 'Run as actual UID 10000, not fake proot root'
    with tempfile.TemporaryDirectory(prefix='ssh-image-smoke-') as tmp:
        home = Path(tmp) / 'home'
        home.mkdir(mode=0o700)
        script = Path(__file__).resolve().parents[1] / 'lib/ssh_bootstrap.py'
        args = [str(proot), '-r', str(root), '-b', '/dev', '-b', '/proc',
                '-b', str(home) + ':/opt/data', '-b', str(script) + ':/fixture.py',
                '-w', '/opt/data', '/opt/hermes/docker/main-wrapper.sh',
                '/opt/hermes/.venv/bin/python', '-I', '-B', '/fixture.py', '--namespace', 'test']
        env = {'PATH': '/opt/hermes/bin:/opt/hermes/.venv/bin:/usr/bin:/bin',
               'HERMES_HOME': '/opt/data', 'PYTHONDONTWRITEBYTECODE': '1',
               'PROOT_TMP_DIR': tmp}
        def run(*extra):
            return subprocess.check_output([*args, *extra], env=env, text=True, stderr=subprocess.PIPE, timeout=30)
        assert 'would-create' in run('--check')
        assert list(home.iterdir()) == []
        assert 'created' in run()
        keys = [home / '.ssh/id_ed25519', home / '.ssh/id_ed25519.pub']
        def snapshot():
            return [(p.stat().st_ino, p.stat().st_mode, p.stat().st_mtime_ns,
                     p.stat().st_size) for p in keys]
        before = snapshot()
        assert keys[0].stat().st_uid == keys[1].stat().st_uid == 10000
        assert keys[0].stat().st_mode & 0o7777 == 0o600
        assert keys[1].stat().st_mode & 0o7777 == 0o644
        fingerprint = subprocess.check_output(['ssh-keygen', '-lf', str(keys[1])])
        assert 'preserved' in run()
        assert snapshot() == before
        assert fingerprint == subprocess.check_output(['ssh-keygen', '-lf', str(keys[1])])
        print('PASS: official wrapper HOME/passwd home /opt/data, actual UID 10000, image ssh-keygen, secure permissions, stable repeat metadata/public fingerprint; fixture removed on exit.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rootfs', type=Path)
    parser.add_argument('proot', type=Path)
    args = parser.parse_args()
    main(args.rootfs.resolve(), args.proot.resolve())
