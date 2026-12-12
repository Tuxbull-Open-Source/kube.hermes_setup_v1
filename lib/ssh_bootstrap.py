"""Optional instance outgoing SSH identity; metadata-only, create-only bootstrap.

The official v1.0.2 passwd home AND main-wrapper HOME are /opt/data.
Never consult HERMES_HOME, profile credentials, SSH config contents or operator keys.
"""
import argparse
import os
import pwd
import re
import stat
import subprocess
import sys
from pathlib import Path

PENDING = '.hermes-keygen-pending'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inspect(home):
    root = home / '.ssh'
    for path in (root, *root.parents):
        require(not path.is_symlink(), 'Symlinked SSH path; no changes made.')
    require(home.is_dir(), 'Runtime home missing.')
    if not root.exists():
        return 'empty'
    info = root.stat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o700,
            'Existing SSH directory must be runtime-owned mode 0700; no automatic repair.')
    entries = {p.name: p.lstat() for p in root.iterdir()}
    require(PENDING not in entries, 'Incomplete/concurrent SSH generation; inspect metadata manually, no retry or replacement.')
    require(all(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 for s in entries.values()),
            'SSH symlink, directory, hardlink or special-file collision; no changes made.')
    private, public = 'id_ed25519' in entries, 'id_ed25519.pub' in entries
    require(private == public, 'Partial SSH key pair; preserve it and resolve manually, no replacement.')
    if private:
        require(entries['id_ed25519'].st_uid == os.getuid()
                and stat.S_IMODE(entries['id_ed25519'].st_mode) == 0o600,
                'Existing private key ownership/permissions need operator review; not repaired.')
        return 'preserved'
    # Unknown filenames may be custom identities. Even config alone could reference
    # a key outside .ssh: do not read it, and conservatively skip generation.
    if set(entries) - {'known_hosts', 'known_hosts.old', 'authorized_keys'}:
        return 'skipped-existing'
    return 'empty'


def agent_alias(home, *, check=False):
    """Only home/.ssh -> ../.ssh is supported; never merge or move identities.

    Generation always uses the real passwd-home directory, never follows the alias.
    Validate both parents before any write, including preserved-key startup.
    """
    agent = home / 'home'
    alias = agent / '.ssh'
    for path in (agent, *agent.parents):
        require(not path.is_symlink(), 'Symlinked agent home; no changes made.')
    if agent.exists():
        info = agent.stat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
                and not (info.st_mode & 0o022), 'Unsafe agent home; no automatic repair.')
    if alias.is_symlink():
        require(os.readlink(alias) == '../.ssh' and alias.lstat().st_uid == os.getuid(),
                'Unsupported SSH alias; expected runtime-owned home/.ssh -> ../.ssh.')
    else:
        require(not alias.exists(), 'Conflicting agent .ssh directory/file; preserve both paths for operator review.')
    if check:
        return
    if not agent.exists():
        agent.mkdir(mode=0o700)
        agent.chmod(0o700)
    if not alias.is_symlink():
        alias.symlink_to('../.ssh')  # Exclusive creation; no replacement.


def bootstrap(home=Path('/opt/data'), *, namespace, check=False):
    require(isinstance(namespace, str) and
            re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', namespace),
            'Invalid namespace; expected a Kubernetes DNS label (1-63 lowercase characters).')
    state = inspect(home)
    agent_alias(home, check=True)
    if state != 'empty':
        if not check:
            agent_alias(home)
        return state
    if check:
        return 'would-create'
    os.umask(0o077)
    root = home / '.ssh'
    if not root.exists():
        root.mkdir(mode=0o700)
        root.chmod(0o700)  # Only this newly created directory; clear inherited setgid.
    require(inspect(home) == 'empty', 'SSH directory changed; no key generation.')
    root_identity = (root.stat().st_dev, root.stat().st_ino)
    before = {p.name: p.lstat() for p in root.iterdir()}
    staging = root / PENDING
    staging.mkdir(mode=0o700)  # Exclusive inter-bootstrap lock, retained on partial failure.
    staging.chmod(0o700)
    key = staging / 'id_ed25519'
    try:
        subprocess.run(['/usr/bin/ssh-keygen', '-q', '-t', 'ed25519', '-N', '',
                        '-C', 'hermes-' + namespace, '-f', str(key)], check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=30)
        require(not any(p.is_symlink() for p in (root, *root.parents))
                and (root.stat().st_dev, root.stat().st_ino) == root_identity
                and {p.name: p.lstat() for p in root.iterdir() if p.name != PENDING} == before,
                'SSH directory changed during generation; staging retained, no publication.')
        key.chmod(0o600)
        key.with_suffix('.pub').chmod(0o644)
        # Never overwrite: a collision leaves the lock/staging for operator review.
        os.link(key, root / key.name, follow_symlinks=False)
        os.link(key.with_suffix('.pub'), root / (key.name + '.pub'), follow_symlinks=False)
        key.unlink()
        key.with_suffix('.pub').unlink()
        staging.rmdir()
    except (OSError, subprocess.SubprocessError):
        raise ValueError('SSH generation incomplete; staging/pair preserved for manual review; no automatic retry.') from None
    require(inspect(home) == 'preserved', 'Generated SSH metadata verification failed.')
    agent_alias(home)
    return 'created'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='metadata-only preflight; no writes')
    parser.add_argument('--namespace', required=True, help='configured Kubernetes namespace for new key comments')
    args = parser.parse_args()
    account = pwd.getpwnam('hermes')
    require(account.pw_uid == 10000 and account.pw_dir == '/opt/data',
            'Unsupported runtime account/home; refusing SSH bootstrap.')
    if os.getuid() == 0:
        os.setgroups([])
        os.setgid(account.pw_gid)
        os.setuid(account.pw_uid)
    require(os.getuid() == 10000, 'SSH bootstrap must run as runtime UID 10000.')
    print('SSH identity: ' + bootstrap(namespace=args.namespace, check=args.check) + '; no private contents read or displayed.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit('SSH bootstrap stopped: ' + str(exc))
