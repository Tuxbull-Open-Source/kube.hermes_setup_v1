"""Doctor's isolated runtime payload: metadata, loopback HTTP, version commands only.

Sent to image Python via -I -B -c; no installation, startup scripts or user imports.
No output from runtime programs or user files is returned to the operator.
"""
import http.client
import json
import os
import pwd
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HOME = Path('/opt/data')
ENV = {'HOME': '/opt/data/home', 'PATH': '/opt/hermes/.venv/bin:/usr/local/bin:/usr/bin:/bin',
       'PYTHONDONTWRITEBYTECODE': '1', 'ANSIBLE_CONFIG': '/dev/null',
       'ANSIBLE_NOCOLOR': '1', 'LC_ALL': 'C.UTF-8'}


def require(ok):
    if not ok:
        raise ValueError('Runtime verification failed')


def no_symlink_parents(path):
    require(all(not p.is_symlink() for p in path.parents))


def regular(path, uid):
    no_symlink_parents(path)
    s = path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid == uid and os.access(path, os.R_OK))
    return s


def ssh_metadata(home=HOME, uid=10000):
    root = home / '.ssh'
    no_symlink_parents(root)
    s = root.lstat()
    require(stat.S_ISDIR(s.st_mode) and s.st_uid == uid and stat.S_IMODE(s.st_mode) == 0o700)
    entries = {p.name: p.lstat() for p in root.iterdir()}
    require('.hermes-keygen-pending' not in entries)
    require(all(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 for s in entries.values()))
    private, public = 'id_ed25519' in entries, 'id_ed25519.pub' in entries
    require(private == public)
    agent = home / 'home'
    no_symlink_parents(agent / '.ssh')
    a = agent.lstat()
    require(stat.S_ISDIR(a.st_mode) and a.st_uid == uid and not a.st_mode & 0o022)
    alias = agent / '.ssh'
    require(alias.is_symlink() and alias.lstat().st_uid == uid and os.readlink(alias) == '../.ssh')
    if private:
        s = entries['id_ed25519']
        require(s.st_uid == uid and stat.S_IMODE(s.st_mode) == 0o600)
        public = entries['id_ed25519.pub']
        return 'OK' if public.st_uid == uid and stat.S_IMODE(public.st_mode) == 0o644 else 'WARN'
    # Bootstrap intentionally preserves unknown names/config without opening them.
    require(bool(set(entries) - {'known_hosts', 'known_hosts.old', 'authorized_keys'}))
    return 'WARN'


def profile_metadata(home=HOME, uid=10000):
    for name in ('.profile', '.bash_profile', '.bashrc'):
        regular(home / 'home' / name, uid)
    target = home / '.profile'
    no_symlink_parents(target)
    s = target.lstat()
    if stat.S_ISLNK(s.st_mode):
        return 'OK' if s.st_uid == uid and os.readlink(target) == str(home / 'home/.profile') else 'WARN'
    # Existing OS-home destinations are preserved, not repaired or followed.
    return 'WARN'


def workspace_metadata(home=HOME, uid=10000):
    work = home / 'workspace/ansible'
    no_symlink_parents(work)
    require(work.is_dir() and not work.is_symlink() and os.access(work, os.R_OK | os.X_OK))
    for name in ('ansible.cfg', 'README.md', 'AGENTS.md'):
        regular(work / name, uid)
    regular(home / 'skills/tbo-ansible/SKILL.md', uid)
    return 'OK'


def command(args, env=None, cwd='/'):
    result = subprocess.run(args, check=False, input='', text=True, capture_output=True, timeout=8, env=ENV if env is None else env, cwd=cwd)
    require(result.returncode == 0 and len(result.stdout) <= 131072)
    return result.stdout


def probe(name, c):
    if name == 'ssh':
        return ssh_metadata()
    if name == 'profiles':
        return profile_metadata()
    if name == 'workspace':
        return workspace_metadata()
    if name == 'health':
        for path, code in (('/api/status', 200), ('/api/auth/me', 401)):
            conn = http.client.HTTPConnection('127.0.0.1', 9120, timeout=3)
            try:
                from urllib.parse import urlsplit
                conn.request('GET', path, headers={'Host': urlsplit(c['public_url']).netloc, 'Accept': 'application/json'})
                result = conn.getresponse()
                require(result.status == code)
                if path == '/api/status':
                    body = result.read(65537)
                    require(len(body) <= 65536)
                    data = json.loads(body)
                    expected = ['basic' if c['mode'] == 'username-password' else 'self-hosted']
                    if c.get('session_token_auth'):
                        expected.append('session-token')
                    actual = data.get('auth_providers')
                    require(data.get('auth_required') is True and isinstance(actual, list)
                            and sorted(actual) == sorted(expected))
            finally:
                conn.close()
    elif name == 'commands':
        require(shutil.which('ssh', path=ENV['PATH']) == '/usr/bin/ssh')
        command(['/usr/bin/ssh', '-V'])  # No target, no SSH config or identity read.
        require(os.access('/opt/hermes/.venv/bin/python', os.X_OK))
        if c.get('ansible_bootstrap') == 'enabled':
            require(Path('/opt/hermes/.venv/bin/python').resolve() != Path('/opt/data/addon-venv/bin/python').resolve())
            for executable in ('ansible', 'ansible-playbook', 'ansible-inventory', 'ansible-galaxy', 'pyvim'):
                require(os.access('/opt/data/ansible/bin/' + executable, os.X_OK))
    elif name == 'packages':
        code = ('import sys,json,importlib.metadata as m\n'
                'versions={d.metadata["Name"].lower().replace("_","-"):d.version for d in m.distributions(path=[sys.argv[1]])}\n'
                'print(json.dumps([".".join(map(str,sys.version_info[:3])),versions]))')
        result = json.loads(command(['/opt/data/addon-venv/bin/python', '-I', '-S', '-B', '-c', code,
                                     '/opt/data/addon-venv/lib/python3.13/site-packages']))
        require(result[0] == c['python_version'])
        require(all(result[1].get(k.lower().replace('_', '-')) == v for k, v in c['pins'].items()))
        version = command(['/opt/data/uv/bin/uv', '--version']).split()
        require(len(version) > 1 and version[1] == c['uv_version'])
    elif name == 'ansible':
        # Execute real entrypoints, without monkeypatching Ansible or Python.
        # Only disposable diagnostic files are created; persistent HOME is not used.
        with tempfile.TemporaryDirectory(prefix='hermes-doctor-') as directory:
            config = Path(directory) / 'ansible.cfg'
            config.write_text('[defaults]\n')
            env = dict(ENV, HOME=directory, ANSIBLE_CONFIG=str(config),
                       ANSIBLE_LOCAL_TEMP=directory + '/local', TMPDIR=directory,
                       XDG_CACHE_HOME=directory + '/cache')
            for executable in ('ansible', 'ansible-playbook', 'ansible-inventory', 'ansible-galaxy'):
                text = command(['/opt/data/addon-venv/bin/' + executable, '--version'],
                               env=env, cwd=directory)
                require('[core 2.22.1]' in text)
    else:
        raise ValueError('Unknown probe')
    return 'OK'


def main():
    account = pwd.getpwnam('hermes')
    require(account.pw_uid == 10000 and account.pw_gid == 10000 and account.pw_dir == '/opt/data')
    if os.getuid() == 0:
        os.setgroups([])
        os.setgid(10000)
        os.setuid(10000)
    require(os.getuid() == 10000 and os.getgid() == 10000)
    os.environ.clear()
    os.environ.update(ENV)
    print(json.dumps({'status': probe(sys.argv[1], json.loads(sys.argv[2]))}))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, http.client.HTTPException):
        print('{"status":"FAIL"}')
        sys.exit(1)
