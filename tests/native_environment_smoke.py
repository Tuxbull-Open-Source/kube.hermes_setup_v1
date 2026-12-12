"""Fresh addon + SSH + actual vendor terminal_tool, disposable home, no live auth."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lib'), str(ROOT / 'tests')]
import ansible_bootstrap as addon
import installer
import ssh_bootstrap
from test_ms1 import CONFIG

assert os.getuid() == os.getgid() == 10000
with tempfile.TemporaryDirectory(prefix='native-smoke-', dir=ROOT / '.qa') as tmp:
    home = Path(tmp) / 'data'
    home.mkdir(mode=0o700)
    addon.HOME = home
    addon.WORK = home / 'workspace/ansible'
    addon.VENV = home / 'addon-venv'
    addon.UV_BIN = home / 'uv/bin/uv'
    addon.ENV.update(HOME=str(home), UV_PYTHON_INSTALL_DIR=str(home / 'uv/python'),
                     UV_CACHE_DIR=str(home / 'uv/cache'))
    objects = installer.render(dict(CONFIG, ansible_bootstrap='enabled', ssh_keygen='enabled'))
    templates = json.loads(next(o['data']['templates.json'] for o in objects
                               if o['metadata']['name'].startswith('gateway-ansible-')))
    addon.bootstrap(templates)
    print('pyvim help:', addon.run([addon.VENV / 'bin/pyvim', '--help'], capture_output=True).stdout)
    assert ssh_bootstrap.bootstrap(home, namespace='test') == 'created'
    def metadata():
        return {str(p.relative_to(home)): (p.lstat().st_ino, p.lstat().st_mode, p.lstat().st_mtime_ns, p.lstat().st_size)
                for p in home.rglob('*')}
    before = metadata()
    fingerprint = subprocess.check_output(['ssh-keygen', '-lf', str(home / '.ssh/id_ed25519.pub')])
    addon.bootstrap(templates)
    assert ssh_bootstrap.bootstrap(home, namespace='test') == 'preserved'
    assert metadata() == before
    assert fingerprint == subprocess.check_output(['ssh-keygen', '-lf', str(home / '.ssh/id_ed25519.pub')])
    probe = ROOT / 'tests/native_terminal_probe.py'
    args = [str(ROOT / '.qa/proot-static'), '-r', str(ROOT / '.qa/image'), '-b', '/dev', '-b', '/proc',
            '-b', str(home) + ':/opt/data', '-b', tmp, '-b', str(probe) + ':/probe.py', '-w', '/opt/data',
            '/opt/hermes/docker/main-wrapper.sh', '/opt/hermes/.venv/bin/python', '-I', '-B', '/probe.py']
    env = {'PATH': '/opt/data/ansible/bin:/opt/data/uv/bin:/opt/hermes/bin:/opt/hermes/.venv/bin:/usr/local/bin:/usr/bin:/bin:/opt/data/home/bin:/opt/data/home/.local/bin',
           'HOME': '/opt/data', 'HERMES_HOME': '/opt/data', 'TERMINAL_ENV': 'local',
           'TERMINAL_CWD': '/opt/data/workspace', 'PYTHONDONTWRITEBYTECODE': '1', 'PROOT_TMP_DIR': tmp}
    result = subprocess.run(args, env=env, text=True, capture_output=True, timeout=180, check=False)
    print(result.stdout)
    print(result.stderr)
    assert result.returncode == 0
    for expected in ('/opt/data/home', '/opt/data/ansible/bin/ansible', '/opt/data/uv/bin/uv',
                     '/opt/hermes/.venv/bin/python', '/opt/data/ansible/bin/pyvim',
                     ':/opt/data/home/bin:', ':/opt/data/home/.local/bin',
                     'alias vim=', 'alias cda=', 'alias ll=', 'userknownhostsfile /opt/data/.ssh/known_hosts'):
        assert expected in result.stdout, expected
    print('PASS: fresh 3.13 addon install, pyvim help, repeat metadata, public fingerprint, actual native terminal PATH/HOME/aliases/OpenSSH; fixture removed.')
