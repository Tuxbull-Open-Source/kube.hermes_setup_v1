"""One-time ownership of fresh mount roots. Never walks, seeds or chowns their contents."""

import os
import sys
from pathlib import Path


def is_mount(path):
    # local-path claims can be bind mounts on the same device: ismount() misses them.
    return any(line.split()[4] == str(path) for line in Path('/proc/self/mountinfo').read_text().splitlines())


def prepare(home, workspace, identity, uid, gid):
    for directory in (p for p in (home, workspace) if p is not None):
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Unsafe volume root.")
    marker = home / ".hermes-setup-id"
    if marker.is_symlink():
        raise ValueError("Unsafe home identity marker.")
    if marker.exists():
        if not marker.is_file() or marker.read_bytes() != identity.encode():
            raise ValueError("This home belongs to a different installation.")
        return
    for directory in (p for p in (home, workspace) if p is not None):
        if any(p.name != "lost+found" and p != workspace for p in directory.iterdir()):
            raise ValueError("Refusing to initialize a nonempty volume.")
    for directory in (p for p in (home, workspace) if p is not None):
        os.chown(directory, uid, gid)
        os.chmod(directory, 0o700)
    with marker.open("xb") as f:
        f.write(identity.encode())
    # The marker is not a credential. It carries the same ID as the Namespace.


if __name__ == "__main__":
    workspace = Path(sys.argv[2]) if len(sys.argv) == 3 else None
    if workspace is not None and not is_mount(workspace):
        raise ValueError("Workspace must be a separate mount.")
    prepare(Path("/opt/data"), workspace, sys.argv[1], 10000, 10000)
