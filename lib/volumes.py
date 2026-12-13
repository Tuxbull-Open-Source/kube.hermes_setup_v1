"""One-time ownership of a fresh home mount. Never walks or chowns its contents."""

import argparse
import os
from pathlib import Path


def prepare(home, identity, uid, gid):
    if home.is_symlink() or not home.is_dir():
        raise ValueError("Unsafe volume root.")
    marker = home / ".hermes-setup-id"
    if marker.is_symlink():
        raise ValueError("Unsafe home identity marker.")
    if marker.exists():
        if not marker.is_file() or marker.read_bytes() != identity.encode():
            raise ValueError("This home belongs to a different installation.")
        return
    if any(p.name != "lost+found" for p in home.iterdir()):
        raise ValueError("Refusing to initialize a nonempty volume.")
    os.chown(home, uid, gid)
    os.chmod(home, 0o700)
    with marker.open("xb") as f:
        f.write(identity.encode())
    # The marker is not a credential. It carries the same ID as the Namespace.


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('identity')
    args = parser.parse_args()
    prepare(Path("/opt/data"), args.identity, 10000, 10000)
