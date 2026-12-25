"""Curator metadata only. The gateway prepends skill_runtime, never skill_writer."""
import fcntl
import json
import os
import stat
import sys
from pathlib import Path

if __name__ != '__main__':
    from skill_transport import gateway
    from skill_runtime import directory, lock_identity, native_locks, origins, read, scan, verified_usage


def require_lock(condition):
    if not condition:
        raise ValueError('Unsafe or changed Curator target')


def change(native, store, name, desired, before):
    # Native set_locked adds a default record only for a previously unseen name.
    # Require the explicit bit even for unlock; a missing record is NOT success.
    ok = native.set_locked(name, desired)
    after = verified_usage(store, native)
    require_lock(after is not None)
    if not ok and after == before:
        return False, before
    row = after.get(name, {})
    require_lock(row.get('locked') is desired and native.is_locked(name) is desired)
    if name in before:
        require_lock(row == before[name] | {'locked': desired})
    require_lock(after == before | {name: row})
    return ok is True, after


def execute_locks(home, identity, payload, image):
    native = native_locks(home)
    require_lock(native is not None and set(payload) == {'targets', 'desired', 'catalog'})
    targets, desired = payload['targets'], payload['desired']
    require_lock(type(desired) is bool and isinstance(targets, dict) and targets)
    result = dict.fromkeys(targets, False)
    with directory(None, home) as root, directory(root, 'skills') as store:
        fcntl.flock(root, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require_lock(read(root, '.hermes-setup-id', 64) == identity.encode())
        fd = os.open('.usage.json.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o600, dir_fd=store)
        try:
            info = os.fstat(fd)
            require_lock(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
        finally:
            os.close(fd)
        # Reentrant in the qualified Linux implementation. Hold through readback.
        with native._usage_file_lock():
            report = scan(home, identity, payload['catalog'], image=image, native=native)
            require_lock(not report['staged'] and all(
                path in report['lock_ids'] and report['lock_ids'][path] == token
                and report['locks'][path] is not desired for path, token in targets.items()))
            records = verified_usage(store, native)
            require_lock(records is not None)
            for path, token in sorted(targets.items()):
                try:
                    name = path.split('/')[-1]
                    manifest, hubs = origins(store)
                    source = report['packages'].get(path, ['TBO'])[0]
                    require_lock(lock_identity(store, path, source, [manifest.get(name), hubs.get(name)]) == token)
                    require_lock(native.is_locked(name) is (not desired) and verified_usage(store, native) == records)
                    result[path], records = change(native, store, name, desired, records)
                except Exception:
                    break  # Uncertain write: never retry or continue on an unverified ledger.
    return result


def dispatch_locks(app, c, view):
    app.require(view.lock_plan and len(set(view.actions.values())) == 1 and all(
        view.lock_choice(n) == a for n, a in view.actions.items()), 'Invalid Curator-only plan.')
    desired = next(iter(view.actions.values())) == 'Lock'
    targets = {n: view.lock_ids[n] for n in view.actions}
    payload = dict(targets=targets, desired=desired, catalog=view.request())
    code = Path(__file__).with_name('skill_runtime.py').read_text() + '\n' + Path(__file__).read_text()
    raw = gateway(app, c, code, c['installation_id'], data=json.dumps(payload), timeout=60)
    app.require(len(raw) <= 2097152, 'Invalid Curator response.')
    result = json.loads(raw)
    app.require(isinstance(result, dict) and result.keys() == targets.keys(), 'Incomplete Curator response.')
    return result


if __name__ == '__main__':
    drop_privileges()
    os.umask(0o077)
    print(json.dumps(execute_locks('/opt/data', sys.argv[1], json.load(sys.stdin), '/opt/hermes/skills')))
