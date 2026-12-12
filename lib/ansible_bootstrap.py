"""Opt-in, create-only Ansible addon. Executed by the matching Hermes image.

Never activate the addon venv: only ansible entrypoints get a separate PATH directory.
Existing environments must match exactly; no repair, replacement or upgrade is done.
"""
import argparse
import hashlib
import json
import os
import platform
import re
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

UV = '0.13.14'
PYTHON = '3.13.18'
PACKAGES = {'ansible': '15.1.0', 'ansible-core': '2.22.1'}
REQUIREMENTS = Path(__file__).with_name('requirements.txt')
IMPORTS = {name: name for name in ('requests', 'urllib3', 'paramiko', 'netaddr',
    'jmespath', 'xmltodict', 'lxml', 'pytz', 'jsonschema', 'passlib', 'six', 'psutil', 'pyvim')}
IMPORTS.update({'python-dateutil': 'dateutil', 'dnspython': 'dns', 'pyOpenSSL': 'OpenSSL'})
HOME = Path('/opt/data')
WORK = HOME / 'workspace/ansible'
VENV = HOME / 'addon-venv'
UV_BIN = HOME / 'uv/bin/uv'
ENV = dict(os.environ, UV_PYTHON_INSTALL_DIR=str(HOME / 'uv/python'),
           UV_CACHE_DIR=str(HOME / 'uv/cache'), UV_LINK_MODE='copy',
           UV_NO_CONFIG='1', UV_PYTHON_PREFERENCE='only-managed', PYTHONDONTWRITEBYTECODE='1')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(args, **kw):
    return subprocess.run([str(x) for x in args], check=True, env=ENV,
                          text=True, **kw)


def safe(path):
    for p in (path, *path.parents):
        require(not p.is_symlink(), 'Refusing symlinked addon path: ' + str(p))


def requirement_pins(text=None):
    text = REQUIREMENTS.read_text() if text is None else text
    pins = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        match = re.fullmatch(r'([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9][A-Za-z0-9.+-]*)', line)
        require(match is not None, 'Requirements must contain exact distribution==version pins only.')
        name, version = match.groups()
        require(name not in pins, 'Duplicate requirement pin.')
        pins[name] = version
    require(all(pins.get(k) == v for k, v in PACKAGES.items()), 'Ansible/core pins must remain unchanged.')
    require(set(IMPORTS) <= pins.keys(), 'Required controller dependencies missing from policy.')
    return pins


def existing_environment(pins=None):
    """Read exact runtime/package metadata only, without modifying an environment."""
    pins = requirement_pins() if pins is None else pins
    safe(VENV)
    safe(UV_BIN)
    if UV_BIN.exists():
        result = run([UV_BIN, '--version'], capture_output=True).stdout.split()
        require(len(result) > 1 and result[1] == UV,
                'Existing uv differs from required ' + UV + '; stopping without replacement.')
    if VENV.exists():
        require((VENV / 'bin/python').is_file(), 'Existing addon venv is incomplete; stopping.')
        code = ('import sys,json,importlib.metadata as m\n'
                'versions={}\n'
                'for p in json.loads(sys.argv[1]):\n'
                ' try: versions[p]=m.version(p)\n'
                ' except m.PackageNotFoundError: versions[p]=None\n'
                'print(json.dumps([".".join(map(str,sys.version_info[:3])), versions]))')
        result = json.loads(run([VENV / 'bin/python', '-I', '-B', '-c', code,
                                json.dumps(list(pins))], capture_output=True).stdout)
        require(result[0] == PYTHON, 'Existing addon Python differs; stopping without repair.')
        mismatch = [name + ' expected ' + version + ', found ' + (result[1].get(name) or 'missing')
                    for name, version in pins.items() if result[1].get(name) != version]
        require(not mismatch, 'Existing addon dependencies mismatch: ' + '; '.join(mismatch) +
                '. No changes made. Obtain approval for a constrained dependency migration; rerun preflight afterward.')
        require(UV_BIN.is_file(), 'Existing addon venv has no pinned uv; stopping.')
        for name in ('ansible', 'ansible-playbook', 'ansible-inventory', 'ansible-galaxy'):
            require(os.access(VENV / 'bin' / name, os.X_OK), 'Incomplete addon executable: ' + name)
        # --no-cache ensures this preflight is read-only, even for an invalid cache location.
        run([UV_BIN, '--no-cache', 'pip', 'check', '--python', VENV / 'bin/python'])
        run([VENV / 'bin/python', '-I', '-B', '-c',
             'import importlib,json,sys; [importlib.import_module(m) for m in json.loads(sys.argv[1])] ',
             json.dumps(list(IMPORTS.values()))], capture_output=True)
        print('Matching addon environment preserved; no reinstall.', flush=True)
        return True
    return False


def package_metadata():
    """Primary-index availability gate; never substitute versions."""
    for package, version in {'uv': UV, **PACKAGES}.items():
        with urllib.request.urlopen(f'https://pypi.org/pypi/{package}/{version}/json', timeout=30) as r:
            data = json.load(r)
        require(data['info']['version'] == version and bool(data['urls']),
                'Required package unavailable: ' + package + '==' + version)
        if package == 'ansible':
            require('ansible-core~=2.22.1' in data['info']['requires_dist'],
                    'Unexpected Ansible core dependency; refusing unverified resolution.')
        if package == 'uv':
            uv_data = data
    return uv_data


def create_file(path, content, mode=0o600):
    safe(path)
    if path.exists():
        require(path.is_file(), 'Expected regular file: ' + str(path))
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    # O_EXCL protects user files, including against a concurrent creator.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    except FileExistsError:
        return False
    with os.fdopen(fd, 'w') as f:
        f.write(content)
    return True


def install_environment():
    metadata = package_metadata()
    arch = {'x86_64': 'x86_64', 'aarch64': 'aarch64'}.get(platform.machine())
    require(platform.system() == 'Linux' and platform.libc_ver()[0] == 'glibc' and arch,
            'Only Linux glibc x86_64/aarch64 is supported; init and main must use the same image.')
    # Stage uv and resolve dependencies before persistent addon changes.
    with tempfile.TemporaryDirectory(prefix='ansible-preflight-') as tmp:
        tmp = Path(tmp)
        staged = UV_BIN
        if not UV_BIN.exists():
            candidates = [u for u in metadata['urls'] if
                          u['filename'].endswith('.whl') and
                          'manylinux_2_17_' + arch in u['filename']]
            require(len(candidates) == 1, 'Pinned uv wheel unavailable for this platform.')
            item = candidates[0]
            with urllib.request.urlopen(item['url'], timeout=60) as r:
                payload = r.read()
            require(hashlib.sha256(payload).hexdigest() == item['digests']['sha256'], 'uv digest mismatch.')
            wheel = tmp / 'uv.whl'
            wheel.write_bytes(payload)
            with zipfile.ZipFile(wheel) as z:
                members = [n for n in z.namelist() if n.endswith('/uv')]
                require(len(members) == 1, 'Unexpected uv wheel layout.')
                staged = tmp / 'uv'
                staged.write_bytes(z.read(members[0]))
            staged.chmod(0o700)
        require(run([staged, '--version'], capture_output=True).stdout.split()[1] == UV, 'uv version mismatch.')
        versions = run([staged, '--no-cache', 'python', 'list', '--all-versions', '--only-downloads',
                        '--output-format', 'json'], capture_output=True).stdout
        require(any(v.get('version') == PYTHON for v in json.loads(versions)),
                'Exact managed Python ' + PYTHON + ' unavailable on this platform.')
        run([staged, '--no-cache', 'pip', 'compile', '--python-version', PYTHON, '-'],
            input=REQUIREMENTS.read_text(), capture_output=True)
        if staged != UV_BIN:
            safe(UV_BIN)
            UV_BIN.parent.mkdir(parents=True, exist_ok=True)
            with UV_BIN.open('xb') as f:
                f.write(staged.read_bytes())
            UV_BIN.chmod(0o755)
    # Never use --clear, --upgrade, activation, or a global Python shim.
    run([UV_BIN, 'python', 'install', PYTHON, '--no-bin'])
    run([UV_BIN, 'venv', '--python', PYTHON, VENV])
    run([UV_BIN, 'pip', 'install', '--python', VENV / 'bin/python', '-r', REQUIREMENTS])
    existing_environment()


def profile_link():
    """Expose the seeded agent profile to OS-home login shells, without reading it."""
    require(os.getuid() == 10000 and os.getgid() == 10000, 'Expected UID/GID 10000.')
    destination = HOME / '.profile'
    safe(HOME)
    # lexists semantics: preserve every existing entry, including dangling links.
    if destination.exists() or destination.is_symlink():
        return False
    source = HOME / 'home/.profile'
    safe(source)
    if not source.exists():
        return False
    for parent in (HOME, source.parent):
        info = parent.stat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 10000
                and not info.st_mode & 0o022, 'Unsafe profile parent; no changes made.')
    info = source.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 10000,
            'Profile source must be a regular runtime-owned file; no changes made.')
    try:
        destination.symlink_to(source)  # Absolute canonical path; exclusive creation.
    except FileExistsError:
        return False  # Preserve an entry created concurrently; never replace it.
    return True


def bootstrap(templates):
    require(os.getuid() == 10000 and os.getgid() == 10000, 'Bootstrap must run as UID/GID 10000.')
    # Validate the entire seed before creating anything. Never seed named profiles.
    for relative in templates:
        p = Path(relative)
        require(not p.is_absolute() and '..' not in p.parts and
                (relative.startswith('workspace/ansible/') or relative in
                 ('skills/tbo-ansible/SKILL.md', 'home/.profile', 'home/.bash_profile', 'home/.bashrc')),
                'Invalid template path.')
        safe(HOME / relative)
    matched = existing_environment()
    user_bins = [HOME / name for name in ('home', 'home/bin', 'home/.local', 'home/.local/bin')]
    for path in user_bins:
        safe(path)
        if path.exists():
            info = path.stat()
            require(path.is_dir() and info.st_uid == 10000 and not info.st_mode & 0o022,
                    'Unsafe user bin parent; no automatic repair: ' + str(path))
    for name in ('ansible', 'ansible/tmp', 'ansible/cp'):
        path = HOME / name
        safe(path)
        if path.exists():
            s = path.stat()
            require(path.is_dir() and s.st_uid == 10000 and s.st_gid == 10000
                    and stat.S_IMODE(s.st_mode) == 0o700,
                    'Existing Ansible directory must be owned 10000:10000 mode 0700: ' + str(path))
    # Inspect before any creation; a mismatched venv never reaches this point.
    if not matched:
        install_environment()
    for name in ('ansible', 'ansible/tmp', 'ansible/cp'):
        path = HOME / name
        if not path.exists():
            path.mkdir(mode=0o700)
            os.chown(path, 10000, 10000)
            path.chmod(0o700)
    for path in user_bins:
        if not path.exists():
            path.mkdir(mode=0o700)
            path.chmod(0o700)
    created = 0
    for relative, content in templates.items():
        created += create_file(HOME / relative, content)
    created += profile_link()  # Source templates must be seeded before linking.
    # Wrapper-only PATH: do not shadow Hermes python/pip with the addon venv.
    for name in ('ansible', 'ansible-playbook', 'ansible-inventory', 'ansible-galaxy',
                 'ansible-config', 'ansible-doc', 'ansible-vault', 'ansible-console', 'ansible-pull', 'pyvim'):
        created += create_file(HOME / 'ansible/bin' / name,
                               '#!/bin/sh\nexec /opt/data/addon-venv/bin/' + name + ' "$@"\n', 0o700)
    print(f'Ansible bootstrap complete: {created} files created; existing files untouched.', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--identity')
    parser.add_argument('--requirements-text', help='non-secret exact pins for metadata-only preflight')
    parser.add_argument('--templates', default='/opt/ansible-bootstrap/templates.json')
    args = parser.parse_args()
    if args.identity:
        run(['/opt/hermes/.venv/bin/python', '-I', '-B', '/opt/webapp-policy/volumes.py',
             args.identity, '/opt/data/workspace'])
    if os.getuid() == 0:
        os.setgroups([])
        os.setgid(10000)
        os.setuid(10000)
    require(os.getuid() == 10000 and os.getgid() == 10000, 'Expected UID/GID 10000.')
    os.umask(0o077)
    if args.check:
        require(existing_environment(requirement_pins(args.requirements_text)),
                'No existing addon venv; fresh bootstrap is required.')
    else:
        require(args.requirements_text is None, 'Requirements override is only allowed for read-only preflight.')
        bootstrap(json.loads(Path(args.templates).read_text()))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit('Ansible bootstrap stopped (no automatic repair): ' + str(exc))
