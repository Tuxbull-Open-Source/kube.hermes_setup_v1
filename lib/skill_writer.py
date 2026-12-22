"""Linux gateway writer. The controller prepends the read-only runtime for exec."""
import hashlib
import ctypes
import fcntl
import json
import os
import re
import sys

if __name__ != '__main__':
    from skill_runtime import directory, inspect_bundle, read, scan, unresolved


def require(condition):
    if not condition:
        raise ValueError('Unsafe or changed skill batch')


def move(src, name, dst, target, exchange=False):
    # Never fall back to a remove-then-copy operation.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    require(rename(src, name.encode(), dst, target.encode(), 2 if exchange else 1) == 0)


def populate(fd, files):
    for path, content in files.items():
        head, sep, tail = path.partition('/')
        if sep:
            try:
                os.mkdir(head, 0o700, dir_fd=fd)
            except FileExistsError:
                pass
            with directory(fd, head) as sub:
                populate(sub, {tail: content})
        else:
            dest = os.open(head, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            with os.fdopen(dest, 'wb') as stream:
                stream.write(content.encode())
                stream.flush()
                os.fsync(dest)


def discard(fd, approved, prefix=''):
    # No recursive deletion of unknown files, even in a displaced directory.
    for item in os.listdir(fd):
        path = prefix + item
        if path in approved:
            require(hashlib.sha256(read(fd, item, 4194304)).hexdigest() == approved[path])
            os.unlink(item, dir_fd=fd)
        else:
            with directory(fd, item) as sub:
                discard(sub, approved, path + '/')
            os.rmdir(item, dir_fd=fd)


def execute(home, identity, payload):
    batch, catalog = payload['batch'], set(payload['catalog'])
    require(batch.keys() <= catalog)
    requested, expected = {}, {}
    for name, row in batch.items():
        require(re.fullmatch(r'tbo-[a-z0-9]+(?:-[a-z0-9]+)*', name))
        known = row['known']
        require('SKILL.md' in known and all(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', part)
                for path in known for part in path.split('/')))
        prior, files = row['before'], row['files']
        require(prior is None or isinstance(prior, dict) and prior.keys() <= set(known))
        require(prior is not None if files is None else 'SKILL.md' in files and set(files) <= set(known))
        requested[name], expected[name] = known, prior
    with directory(None, home) as root:
        fcntl.flock(root, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(read(root, '.hermes-setup-id', 64) == identity.encode())
        require(not unresolved(root))
        require(scan(home, identity, requested, catalog)['files'] == expected)
        try:
            os.mkdir('skills', 0o700, dir_fd=root)
        except FileExistsError:
            pass
        scratch = '.skill-stage-' + os.urandom(16).hex()
        os.mkdir(scratch, 0o700, dir_fd=root)
        with directory(root, 'skills') as store, directory(root, scratch) as stage:
            for name, row in batch.items():
                if row['files'] is not None:
                    os.mkdir(name, 0o700, dir_fd=stage)
                    with directory(stage, name) as folder:
                        populate(folder, row['files'])
                        require(inspect_bundle(folder, row['files']) == row['after'])
            require(scan(home, identity, requested, catalog)['files'] == expected)
            for name, row in batch.items():
                prior = expected[name]
                if prior is not None:
                    with directory(store, name) as current:
                        require(inspect_bundle(current, requested[name]) == prior)
                if row['files'] is None:
                    move(store, name, stage, name)
                else:
                    move(stage, name, store, name, exchange=prior is not None)
                if prior is not None:
                    with directory(stage, name) as displaced:
                        require(inspect_bundle(displaced, requested[name]) == prior)
                        discard(displaced, prior)
                    os.rmdir(name, dir_fd=stage)
        os.rmdir(scratch, dir_fd=root)


if __name__ == '__main__':
    drop_privileges()
    os.umask(0o077)
    execute('/opt/data', sys.argv[1], json.load(sys.stdin))
    print('OK')
