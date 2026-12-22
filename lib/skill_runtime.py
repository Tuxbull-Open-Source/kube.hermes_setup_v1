"""Standalone read-only gateway probe. Never import code from the skill store."""
import hashlib
import json
import os
import stat
import sys
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def directory(parent, name):
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def read(parent, name, limit):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, 'rb') as stream:
        s = os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > limit:
            raise ValueError('Unsafe file')
        data = stream.read(limit + 1)
        if len(data) != s.st_size or os.fstat(fd).st_mtime_ns != s.st_mtime_ns:
            raise ValueError('Unstable file')
        return data


def inspect_bundle(fd, known, prefix=''):
    found = {}
    with os.scandir(fd) as entries:
        for i, item in enumerate(entries):
            if i >= 512 or item.is_symlink():
                raise ValueError('Unexpected entry')
            path = prefix + item.name
            if path in known and item.is_file(follow_symlinks=False):
                found[path] = hashlib.sha256(read(fd, item.name, 4194304)).hexdigest()
            elif any(key.startswith(path + '/') for key in known):
                with directory(fd, item.name) as child:
                    found.update(inspect_bundle(child, known, path + '/'))
            elif path in known:
                raise ValueError('Expected regular file')
            else:
                # Record the presence of extra files without reading them or returning their names.
                found['+'] = True
    return found


def unresolved(root):
    with os.scandir(root) as items:
        return any(item.name.startswith('.skill-stage-') for item in items)


def scan(home, identity, requested, catalog=()):
    result = {}
    with directory(None, home) as root:
        if read(root, '.hermes-setup-id', 64) != identity.encode():
            raise ValueError('Wrong home')
        staged = unresolved(root)
        selected = []
        try:
            with directory(root, '.hermes-starter-receipt') as receipt:
                record = json.loads(read(receipt, 'manifest.json', 262144))
                if record.get('installation_id') == identity and record.get('schema') == 1:
                    selected = [n for n in requested if 'skills/' + n + '/SKILL.md' in record['paths']]
        except FileNotFoundError:
            pass
        try:
            os.stat('skills', dir_fd=root, follow_symlinks=False)
        except FileNotFoundError:
            return {'staged': staged, 'selected': selected, 'files': dict.fromkeys(requested)}
        with directory(root, 'skills') as store:
            # Detect category/name collisions without reading unrelated bundles.
            collisions = set()
            with os.scandir(store) as groups:
                for i, group in enumerate(groups):
                    if i >= 1024:
                        raise ValueError('Too many entries')
                    if group.name in requested or group.name in catalog or not group.is_dir(follow_symlinks=False):
                        continue
                    with directory(store, group.name) as category, os.scandir(category) as children:
                        for j, child in enumerate(children):
                            if j >= 1024:
                                raise ValueError('Too many entries')
                            if child.name in requested:
                                collisions.add(child.name)
            for name, known in requested.items():
                if name in collisions:
                    result[name] = 'Conflict'
                    continue
                try:
                    os.stat(name, dir_fd=store, follow_symlinks=False)
                except FileNotFoundError:
                    result[name] = None
                    continue
                try:
                    with directory(store, name) as folder:
                        result[name] = inspect_bundle(folder, known)
                except (OSError, ValueError):
                    result[name] = 'Conflict'
    return {'staged': staged, 'selected': selected, 'files': result}


def drop_privileges():
    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(10000)
        os.setuid(10000)
    if os.geteuid() != 10000:
        sys.exit(1)


if __name__ == '__main__' and len(sys.argv) == 3:
    drop_privileges()
    print(json.dumps(scan(Path('/opt/data'), sys.argv[1], json.loads(sys.argv[2]))))
