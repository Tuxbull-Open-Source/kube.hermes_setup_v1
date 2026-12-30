"""Single-package Stock adapter. Only fingerprints cross the gateway boundary."""
import hashlib
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import re
import stat
import sys


def _call(app, c, path, **request):
    from skill_transport import gateway
    runtime = Path(__file__).with_name('skill_runtime.py').read_text()
    payload = runtime + '\n' + Path(__file__).read_text()
    raw = gateway(app, c, payload, c['installation_id'], data=json.dumps(dict(path=path, **request)), timeout=60)
    app.require(len(raw) <= 2097152, 'Stock response too large.')
    result = json.loads(raw)
    app.require(isinstance(result, dict) and result.get('path') == path, 'Invalid Stock response.')
    if result.get('verified') is True:
        _validate_report(result)
    else:
        reason = result['reason']
        app.require(isinstance(reason, str) and reason.isprintable() and len(reason) <= 160,
                    'Invalid Stock refusal.')
    return result


def inspect_stock(app, c, relative_path):
    try:
        return _call(app, c, relative_path)
    except Exception:
        return dict(verified=False, path=relative_path, reason='Stock adapter unavailable.')


def apply_stock(app, c, relative_path, action, expected):
    app.require(action in ('Update', 'Reset') and isinstance(expected, dict) and
                expected.get('verified') is True and expected.get('path') == relative_path,
                'Expected one verified Stock package and Update or Reset.')
    try:
        result = _call(app, c, relative_path, action=action, expected=expected)
        app.require(result.get('verified') is True and result['version'] == expected['version'] and
                    result['reference'] == expected['reference'] and
                    result['installed'] == _result(expected, action) and result['baseline'] == expected['image_hash'],
                    'Stock read-back failed.')
        return result
    except Exception:
        raise app.InputError('Stock apply refused or uncertain. Inspect .skill-stage-* and tracking; '
                             'do not retry automatically.') from None


def _result(info, action):
    return (info['installed'] if action == 'Update' else {}) | info['reference']


def _validate_report(info):
    # Do not expose malformed paths or accept an incomplete preview as a plan.
    _check(info['version'] in NATIVE_COMMITS and re.fullmatch('[a-f0-9]{64}', info['lock_id']))
    _check(all(re.fullmatch('[a-f0-9]{32}', info[k]) for k in ('baseline', 'image_hash', 'local_hash')))
    for key in ('installed', 'reference'):
        files, modes = info[key], info[key + '_modes']
        _check('SKILL.md' in files and files.keys() == {p for p in modes if not p.endswith('/')})
        _check(all(safe_path(p.removesuffix('/')) and type(m) is int and 0 <= m <= 0o777
                   for p, m in modes.items()))
        _check(all(re.fullmatch('[a-f0-9]{64}', value) for value in files.values()))
    inventory = info['inventory']
    _check(inventory['hash'] == info['baseline'] and isinstance(inventory['paths'], list) and
           all(p.startswith('references/') and safe_path(p) for p in inventory['paths']))
    _check((info['local_only'], info['effects']) == _effects(info['installed'], info['reference']))


# Below this point the gateway runs with skill_runtime prepended, not the TBO writer.
if __name__ != '__main__':
    from skill_runtime import (NATIVE_COMMITS, qualified_build, directory, inspect_bundle, read,
                               stock_digest, lock_state,
                               lock_identity, native_locks, verified_usage, safe_path,
                               declared_name, unresolved, EXCLUDED)


class _Blocked(Exception):
    pass


def _check(ok, reason='Unsafe Stock package or tracking data.'):
    if not ok:
        raise _Blocked(reason)


@contextmanager
def _folder(root, path):
    with ExitStack() as stack:
        fd = stack.enter_context(directory(None, root))
        for part in Path(path).parts:
            fd = stack.enter_context(directory(fd, part))
        yield fd


def _tree(root, path):
    with _folder(root, path) as folder:
        files = inspect_bundle(folder, ())
        _check(declared_name(read(folder, 'SKILL.md', 4194304), Path(path).name))
        digest = stock_digest(folder)
        modes = {}

        def walk(fd, prefix):
            for entry in os.listdir(fd):
                key = prefix + entry
                mode = os.stat(entry, dir_fd=fd, follow_symlinks=False).st_mode
                _check(safe_path(key) and len(modes) < 2048 and not mode & 0o7000)
                if stat.S_ISDIR(mode):
                    modes[key + '/'] = mode & 0o777
                    with directory(fd, entry) as child:
                        walk(child, key + '/')
                else:
                    _check(stat.S_ISREG(mode) and key in files)
                    modes[key] = mode & 0o777
        walk(folder, '')
    return files, digest, modes


def _unique(pairs):
    result = dict(pairs)
    _check(len(result) == len(pairs), 'Ambiguous tracking records.')
    return result


def _tracking(native, store, name):
    with directory(None, store) as fd:
        lines = read(fd, '.bundled_manifest', 262144).decode('utf-8-sig').splitlines()
        refs = json.loads(read(fd, '.bundled_references.json', 2097152).decode('utf-8-sig'),
                          object_pairs_hook=_unique)
    _check(all(re.fullmatch(r'[\w.-]+:[a-f0-9]{32}', line) for line in lines))
    manifest = _unique([line.split(':') for line in lines])
    _check(name in manifest and name in refs and manifest == native._read_manifest() and
           refs == native.read_reference_inventory(native._manifest_file()))
    for key, row in refs.items():
        paths = row['paths']
        _check(set(row) == {'hash', 'paths'} and row['hash'] == manifest[key] and
               paths == sorted(set(paths)) and all(p.startswith('references/') and safe_path(p)
                                                  and '..' not in Path(p).parts for p in paths))
    return manifest, refs


def _ownership(native, store, image, target):
    name = target.name
    reason = 'Ambiguous, shadowed or locked Stock package.'
    with directory(None, store) as fd:
        records = verified_usage(fd, native_locks(store.parent))
        _check(lock_state(records, name) is False, reason)
        try:
            with directory(fd, '.hub') as hub:
                hubs = json.loads(read(hub, 'lock.json', 2097152), object_pairs_hook=_unique)['installed']
        except FileNotFoundError:
            hubs = {}
        for key, entry in hubs.items():
            claim = Path(entry['install_path'])
            _check(not claim.is_absolute() and '..' not in claim.parts and claim.parts and
                   name not in (key, claim.name, entry.get('name')) and claim != target and
                   claim not in target.parents and target not in claim.parents, reason)
    _check(name not in native._build_external_skill_index(), reason)
    _check(native._compute_relative_dest(image / target, image) == store / target, reason)
    # Native discovery uses rglob, which silently skips unreadable directories.
    # Check every active marker independently, including aliases and ancestors.
    count = 0

    def visit(fd, path):
        nonlocal count
        with os.scandir(fd) as entries:
            for item in entries:
                count += 1
                _check(count <= 32768 and len(path.parts) <= 14)
                if item.name.startswith('.') or item.name in EXCLUDED:
                    continue
                _check(not item.is_symlink(), reason)
                if item.is_dir(follow_symlinks=False):
                    with directory(fd, item.name) as child:
                        visit(child, path / item.name)
                elif item.name == 'SKILL.md':
                    read(fd, item.name, 4194304)
                    alias = native.read_skill_name(Path(f'/proc/self/fd/{fd}/SKILL.md'), '')
                    _check((path == target and alias == name) or
                           (path != target and path not in target.parents and target not in path.parents
                            and name not in (path.name, alias)), reason)

    for root in (store, image):
        with directory(None, root) as fd:
            visit(fd, Path())
    _check([src for key, src in native._discover_bundled_skills(image) if key == name] ==
           [image / target], reason)


def _snapshot(native, store, image, path, build_version):
    name = Path(path).name
    _ownership(native, store, image, Path(path))
    installed, local_hash, local_modes = _tree(store, path)
    reference, image_hash, image_modes = _tree(image, path)
    _check(native.dir_hash(image / path, excluded=set()) == image_hash)
    manifest, refs = _tracking(native, store, name)
    with directory(None, store) as fd:
        token = lock_identity(fd, path, 'Stock', [manifest[name], None])
    _check(not any(k + '/' in image_modes for k in installed) and
           not any(k + '/' in local_modes for k in reference), 'File/directory collision.')
    extras, effects = _effects(installed, reference)
    return dict(verified=True, path=path, lock_id=token, version=build_version,
                installed=installed, reference=reference,
                local_only=extras, effects=effects, baseline=manifest[name], image_hash=image_hash,
                local_hash=local_hash, inventory=refs[name], installed_modes=local_modes,
                reference_modes=image_modes), manifest, refs


def _effects(installed, reference):
    extras = sorted(installed.keys() - reference.keys())
    shared = installed.keys() & reference.keys()
    effects = {}
    for action in ('Update', 'Reset'):
        effects[action] = {'Added': sorted(reference.keys() - installed.keys()),
                           'Overwritten': sorted(k for k in shared if installed[k] != reference[k]),
                           'Deleted': extras if action == 'Reset' else [],
                           'Preserved': sorted([k for k in shared if installed[k] == reference[k]] +
                                               (extras if action == 'Update' else []))}
    return extras, effects


def _replace(native, home, store, image, request, identity, build_version):
    import ctypes
    import fcntl
    import shutil
    action, path = request['action'], request['path']
    name = Path(path).name
    _check(action in ('Update', 'Reset') and shutil.rmtree.avoids_symlink_attacks)
    with directory(None, home) as root, directory(root, 'skills') as fd, ExitStack() as stack:
        fcntl.flock(root, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _check(not unresolved(root) and read(root, '.hermes-setup-id', 64) == identity.encode())
        lock = os.open('.usage.json.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                       0o600, dir_fd=fd)
        stack.callback(os.close, lock)
        _check(stat.S_ISREG(os.fstat(lock).st_mode) and os.fstat(lock).st_nlink == 1)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        before, manifest, refs = _snapshot(native, store, image, path, build_version)
        _check(before == request['expected'], 'Stale Stock plan.')
        wanted = _result(before, action)
        modes = (before['installed_modes'] if action == 'Update' else {}) | before['reference_modes']
        shipped = sorted(str(p) for p in native.reference_paths(image / path))
        _check(shipped == sorted(p for p in before['reference'] if p.startswith('references/')))
        _check(len(modes) <= 2048)
        stage = '.skill-stage-' + os.urandom(16).hex()
        os.mkdir(stage, 0o700, dir_fd=root)
        staged = stack.enter_context(directory(root, stage))
        parent = stack.enter_context(_folder(store, Path(path).parent))
        os.mkdir(name, 0o700, dir_fd=staged)
        prepared = home / stage / name
        for key in sorted(modes):
            if key.endswith('/'):
                (prepared / key).mkdir(mode=0o700)
                continue
            source = image if key in before['reference'] else store
            with _folder(source, Path(path) / Path(key).parent) as src:
                body = read(src, Path(key).name, 4194304)
            _check(hashlib.sha256(body).hexdigest() == wanted[key])
            with (prepared / key).open('xb') as stream:
                stream.write(body)
                os.fchmod(stream.fileno(), modes[key])
                stream.flush()
                os.fsync(stream.fileno())
        for key in sorted(modes, reverse=True):
            if key.endswith('/'):
                (prepared / key).chmod(modes[key])
        _check(_tree(home / stage, name)[::2] == (wanted, modes))
        _check(_snapshot(native, store, image, path, build_version) == (before, manifest, refs))
        # RENAME_EXCHANGE keeps the displaced package as evidence until both
        # native writers (which may swallow errors) have passed read-back.
        exchange = ctypes.CDLL(None).renameat2
        _check(exchange(staged, name.encode(), parent, name.encode(), 2) == 0)
        old = before['installed'], before['installed_modes']
        _check(_tree(home / stage, name)[::2] == old and _tree(store, path)[::2] == (wanted, modes))
        _check(_tracking(native, store, name) == (manifest, refs))
        baseline = before['image_hash']
        updated = refs | {name: {'hash': baseline, 'paths': shipped}}
        native.write_reference_inventory(native._manifest_file(), updated)
        _check(native.read_reference_inventory(native._manifest_file()) == updated and
               native._read_manifest() == manifest)
        native._write_manifest(manifest | {name: baseline})
        after, recorded, inventory = _snapshot(native, store, image, path, build_version)
        _check(recorded == manifest | {name: baseline} and inventory == updated and
               after['installed'] == wanted and after['installed_modes'] == modes and
               after['reference'] == before['reference'] and after['reference_modes'] == before['reference_modes'])
        _check(_tree(home / stage, name)[::2] == old)
        shutil.rmtree(name, dir_fd=staged)
        os.rmdir(stage, dir_fd=root)
        return after


_SYNC_DIGESTS = {
    '1.0.8': 'c98316c7b04af31eca79ad30c694e304d4314343408c57581da9a5339aa753ee',
    '1.1.1': 'c98316c7b04af31eca79ad30c694e304d4314343408c57581da9a5339aa753ee',
    '1.1.2': '43278ddc9932dce5bf2a8332d7bc1b16c01ae68b032aeaeb4d8cb35a2418fece',
}


def _gateway(home, image, identity, request):
    import inspect
    path = request['path']
    _check(safe_path(path) and not Path(path).is_absolute() and str(Path(path)) == path and
           not any(p in EXCLUDED or p.startswith('tbo-') for p in Path(path).parts))
    _check(os.environ.get('HERMES_HOME') == str(home))
    with directory(None, home) as root:
        _check(read(root, '.hermes-setup-id', 64) == identity.encode())
        _check(not unresolved(root), 'Unresolved staging; inspect before retrying.')
    sys.path.extend(['/opt/hermes', '/opt/hermes/.venv/lib/python%d.%d/site-packages' % sys.version_info[:2]])
    from tools import skills_sync as native
    from hermes_cli.version_info import get_version_info
    version = get_version_info()
    _check(qualified_build(version) and
           hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest() == _SYNC_DIGESTS[version.display_version],
           'Unsupported Hermes build.')
    # Read interfaces are exercised by the snapshot; check the two mutators
    # without invoking them during inspection.
    inspect.signature(native._write_manifest).bind({})
    inspect.signature(native.write_reference_inventory).bind(native._manifest_file(), {})
    _check(callable(native.reference_paths), 'Unsupported Hermes interfaces.')
    store = home / 'skills'
    _check(native._skills_dir() == store and native._get_bundled_dir() == image and
           native._manifest_file() == store / '.bundled_manifest')
    if 'action' in request:
        return _replace(native, home, store, image, request, identity, version.display_version)
    return _snapshot(native, store, image, request['path'], version.display_version)[0]


if __name__ == '__main__':
    from contextlib import redirect_stdout, redirect_stderr
    drop_privileges()
    request = json.load(sys.stdin)
    try:
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            report = _gateway(Path('/opt/data'), Path('/opt/hermes/skills'), sys.argv[1], request)
    except _Blocked as exc:
        report = dict(verified=False, path=request['path'], reason=str(exc))
    except Exception:
        report = dict(verified=False, path=request['path'], reason='Stock compatibility or ownership unverified.')
    print(json.dumps(report))
