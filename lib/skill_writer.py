"""Linux gateway writer. The controller prepends the read-only runtime for exec."""
import base64
import hashlib
import ctypes
import fcntl
import json
import os
import re
import stat
import sys
from contextlib import contextmanager

if __name__ != '__main__':
    from skill_runtime import (directory, inspect_bundle, lock_state, package_files, read, safe_path,
                               safe_mode, scan, unresolved, usage, valid_layout, valid_reference)


def require(condition):
    if not condition:
        raise ValueError('Unsafe or changed skill batch')


def move(src, name, dst, target, exchange=False):
    # Never fall back to a remove-then-copy operation.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    require(rename(src, name.encode(), dst, target.encode(), 2 if exchange else 1) == 0)


def populate(fd, files, mode=0o600):
    for path, content in files.items():
        head, sep, tail = path.partition('/')
        if sep:
            try:
                os.mkdir(head, 0o700, dir_fd=fd)
            except FileExistsError:
                pass
            with directory(fd, head) as sub:
                populate(sub, {tail: content}, mode)
        else:
            dest = os.open(head, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            with os.fdopen(dest, 'wb') as stream:
                stream.write(content)
                stream.flush()
                os.fchmod(dest, mode)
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


def unique_record(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


@contextmanager
def writable_store(root, batch):
    # Serialize with Hermes skill_usage._usage_file_lock through the final rename.
    with directory(root, 'skills') as store:
        fd = os.open('.usage.json.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o600, dir_fd=store)
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            records = usage(store)
            for name in batch:
                require(lock_state(records, name) is False)
            yield store
        finally:
            os.close(fd)


def check_update(root, name, reference, after):
    require(valid_layout(after))
    size = sum(map(len, reference.values()))
    modes = {}
    with directory(root, 'skills') as store, directory(store, name) as current:
        for _, path, info in package_files(current):
            modes[str(path)] = stat.S_IMODE(info.st_mode)
            if str(path) not in reference:
                size += info.st_size
                require(size <= 16777216 and safe_mode(modes[str(path)]))
    return modes


def execute(home, identity, payload):
    batch, catalog = payload['batch'], set(payload['catalog'])
    require(batch.keys() <= catalog)
    requested, expected, references = {}, {}, {}
    for name, row in batch.items():
        require(re.fullmatch(r'tbo-[a-z0-9]+(?:-[a-z0-9]+)*', name))
        known = row['known']
        require('SKILL.md' in known and all(safe_path(path) for path in known))
        prior, files = row['before'], row['files']
        require(prior is None or isinstance(prior, dict) and all(safe_path(path) for path in prior))
        if files is None:
            require(row.get('action', 'Remove') == 'Remove' and prior is not None and row['after'] is None)
        else:
            require(row['action'] in (('Install',) if prior is None else ('Update', 'Reset')))
            require(set(files) == set(known))
            reference = {p: base64.b64decode(value, validate=True) for p, value in files.items()}
            require(valid_reference(reference, name))
            references[name] = reference
            hashes = {p: hashlib.sha256(value).hexdigest() for p, value in reference.items()}
            require(row['after'] == (prior | hashes if row['action'] == 'Update' else hashes))
        requested[name], expected[name] = known, prior
    with directory(None, home) as root:
        fcntl.flock(root, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(read(root, '.hermes-setup-id', 64) == identity.encode())
        require(not unresolved(root))

        def verify():
            report = scan(home, identity, requested, catalog)
            require(report['files'] == expected and not report.get('excluded'))
            require(all('addition_modes' not in row or row['addition_modes'] == report.get('addition_modes', {}).get(name)
                        for name, row in batch.items()))
            require(all(report['locks'][name] is False for name in batch))

        verify()
        before_modes, after_modes = {}, {}
        for name, row in batch.items():
            if row.get('action') == 'Update':
                before_modes[name] = check_update(root, name, references[name], row['after'])
                after_modes[name] = before_modes[name] | dict.fromkeys(references[name], 0o600)
        try:
            os.mkdir('skills', 0o700, dir_fd=root)
        except FileExistsError:
            pass
        scratch = '.skill-stage-' + os.urandom(16).hex()
        with writable_store(root, batch) as store, new_stage(root, scratch) as stage:
            for name, row in batch.items():
                if row['files'] is not None:
                    os.mkdir(name, 0o700, dir_fd=stage)
                    with directory(stage, name) as folder:
                        populate(folder, references[name])
                        if row['action'] == 'Update':
                            with directory(store, name) as current:
                                for parent, path, _ in package_files(current):
                                    if str(path) not in references[name]:
                                        populate(folder, {str(path): read(parent, path.name, 4194304)},
                                                 after_modes[name][str(path)])
                        require(inspect_bundle(folder, row['after'], modes=after_modes.get(name)) == row['after'])
            verify()
            for name, row in batch.items():
                prior = expected[name]
                if prior is not None:
                    with directory(store, name) as current:
                        require(inspect_bundle(current, requested[name], modes=before_modes.get(name)) == prior)
                if row['files'] is None:
                    move(store, name, stage, name)
                else:
                    with directory(stage, name) as prepared:
                        require(inspect_bundle(prepared, row['after'], modes=after_modes.get(name)) == row['after'])
                    move(stage, name, store, name, exchange=prior is not None)
                    with directory(store, name) as installed:
                        require(inspect_bundle(installed, row['after'], modes=after_modes.get(name)) == row['after'])
                if prior is not None:
                    with directory(stage, name) as displaced:
                        require(inspect_bundle(displaced, requested[name], modes=before_modes.get(name)) == prior)
                        discard(displaced, prior)
                    os.rmdir(name, dir_fd=stage)
        os.rmdir(scratch, dir_fd=root)


@contextmanager
def new_stage(root, scratch):
    os.mkdir(scratch, 0o700, dir_fd=root)
    with directory(root, scratch) as stage:
        yield stage


if __name__ == '__main__':
    drop_privileges()
    os.umask(0o077)
    execute('/opt/data', sys.argv[1], json.load(sys.stdin, object_pairs_hook=unique_record))
    print('OK')
