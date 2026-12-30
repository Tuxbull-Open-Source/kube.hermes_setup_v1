"""Standalone read-only gateway probe. Never import code from the skill store."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import stat
import sys
from contextlib import ExitStack, contextmanager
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


def safe_path(path):
    parts = path.split('/')
    return (len(path) <= 512 and len(parts) <= 13 and path.isprintable()
            and all(part and not part.startswith('.') and part not in CACHE for part in parts)
            and (len(parts) == 1 or parts[-1] != 'SKILL.md'))


class MarkerConflict(ValueError):
    pass


def declared_name(data, name):
    # Accept only the catalog's simple, unambiguous frontmatter convention.
    lines = data.splitlines()
    if not lines or lines[0] != b'---' or b'---' not in lines[1:]:
        return False
    header = lines[1:lines.index(b'---', 1)]
    names = [line for line in header if re.match(rb'''["']?name["']?\s*:''', line)]
    return names == [b'name: ' + name.encode()]


def check_marker(data, name):
    if declared_name(data, name):
        return True
    # A baseline can repair missing metadata, never override an explicit
    # declaration. Flow mappings are outside our simple header grammar.
    marker = data.removeprefix(b'\xef\xbb\xbf').lstrip()
    if marker.startswith(b'---'):
        for line in marker.splitlines()[1:]:
            if line.strip() == b'---':
                break
            if line.lstrip().startswith(b'{') or re.match(rb"\s*['\"]?name['\"]?\s*:", line):
                raise MarkerConflict('Conflicting skill identity')
    return False


def valid_layout(files):
    parents = {str(parent) for key in files for parent in Path(key).parents if parent.parts}
    return len(parents) + len(files) <= 2048 and not parents.intersection(files)


def valid_reference(files, name):
    return (valid_layout(files)
            and all(safe_path(path) and len(data) <= 4194304 for path, data in files.items())
            and sum(map(len, files.values())) <= 16777216
            and declared_name(files.get('SKILL.md', b''), name))


def safe_mode(mode):
    # Never carry special bits or grant other writers access to preserved code.
    return bool(mode & 0o400) and not mode & 0o7022


def inspect_bundle(fd, known, excluded=None, identities=None, name=None, *, additions=None, modes=None):
    # Inventory all comparable paths. Never send local bytes to the controller.
    found = {}
    skipped = []
    total = 0
    parents = {str(parent) for key in known for parent in Path(key).parents}
    for folder, path, info in package_files(fd, skipped, set(known)):
        total += info.st_size
        if total > 16777216 or not safe_path(str(path)) or str(path) in parents:
            raise ValueError('Unsafe package')
        data = read(folder, path.name, 4194304)
        mode = stat.S_IMODE(info.st_mode)
        if modes is not None and modes.get(str(path)) != mode:
            raise ValueError('Changed file mode')
        if additions is not None and str(path) not in known:
            additions[str(path)] = (len(data), mode)
        if name is not None and str(path) == 'SKILL.md' and check_marker(data, name):
            if identities is not None:
                identities.append(name)
        found[str(path)] = hashlib.sha256(data).hexdigest()
    if skipped:
        if excluded is None:
            raise ValueError('Excluded files in write target')
        excluded.append(True)
    return found


def unresolved(root):
    with os.scandir(root) as items:
        return any(item.name.startswith('.skill-stage-') or item.name == '.persona-import.json' for item in items)


# Profile inventory only. All traversal is relative to held directory descriptors.
CACHE = {'__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache'}
EXCLUDED = CACHE | {'node_modules', 'venv', 'site-packages'}
SOURCES = {'github': 'GitHub', 'official': 'Official', 'skills.sh': 'Skills.sh',
           'clawhub': 'ClawHub', 'lobehub': 'LobeHub', 'browse-sh': 'Browse.sh',
           'url': 'URL', 'well-known': 'Well-known', 'hermes-index': 'Hub'}


def origins(store):
    manifest, hubs = {}, {}
    try:
        for line in read(store, '.bundled_manifest', 262144).decode('utf-8-sig').splitlines():
            name, _, value = line.strip().partition(':')
            if name:
                manifest[name.strip()] = value.strip()
    except FileNotFoundError:
        pass
    try:
        with directory(store, '.hub') as folder:
            hubs = json.loads(read(folder, 'lock.json', 2097152))['installed']
            if not isinstance(hubs, dict) or not all(isinstance(v, dict) for v in hubs.values()):
                raise ValueError('Invalid registry')
    except FileNotFoundError:
        pass
    return manifest, hubs


def package_files(fd, skipped=None, reference=()):
    # Match Hermes dir_hash's path order and cache policy. This is a comparison
    # hint, never a trust decision or permission to write a package.
    count = 0

    def visit(folder, prefix):
        nonlocal count
        if len(prefix.parts) > 12:
            raise ValueError('Deep package')
        with os.scandir(folder) as entries:
            names = []
            for item in entries:
                count += 1
                if count > 2048 or item.is_symlink():
                    raise ValueError('Unsafe package')
                names.append(item.name)
        for name in sorted(names):
            path = prefix / name
            info = os.stat(name, dir_fd=folder, follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                if str(path) in reference:
                    raise ValueError('File/directory collision')
                if name not in CACHE:
                    with directory(folder, name) as child:
                        yield from visit(child, path)
                elif skipped is not None:
                    skipped.append(True)
            elif not stat.S_ISREG(info.st_mode):
                raise ValueError('Unsafe file')
            elif path.suffix not in ('.pyc', '.pyo') or path.with_suffix('.py').name not in names:
                yield folder, path, info
            elif skipped is not None:
                skipped.append(True)
    yield from visit(fd, Path())


def stock_digest(fd):
    digest = hashlib.md5(usedforsecurity=False)
    total = 0
    for folder, path, info in package_files(fd):
        total += info.st_size
        if total > 16777216 or path.name == '.env':
            raise ValueError('Unsafe package')
        digest.update(str(path).encode())
        digest.update(read(folder, path.name, 4194304))
    return digest.hexdigest()


def package_stats(fd):
    count = size = 0
    latest = None
    try:
        for _, _, info in package_files(fd):
            count += 1
            size += info.st_size
            if latest is None or latest < info.st_mtime_ns:
                latest = info.st_mtime_ns
        if latest is not None:
            seconds, nanos = divmod(latest, 1_000_000_000)
            instant = datetime.fromtimestamp(seconds, timezone.utc).replace(microsecond=nanos // 1000)
            return dict(file_count=count, size_bytes=size, modified_at=instant.isoformat())
    except (OSError, ValueError, OverflowError):
        pass  # A partial total is not an inventory.
    return {}


def stock_state(folder, image, path, baseline):
    try:
        with ExitStack() as stack:
            source = stack.enter_context(directory(None, image))
            for part in path.split('/'):
                source = stack.enter_context(directory(source, part))
            offered = stock_digest(source)
        local = stock_digest(folder)
        if local == offered:
            return 'Original' if local == baseline else 'Matches'
        if not re.fullmatch('[a-f0-9]{32}', baseline):
            return 'Unknown'
        if local == baseline:
            return 'Update'
        return 'Modified' if offered == baseline else 'Diverged'
    except (OSError, ValueError):
        return 'Unknown'


def discover(store, requested, catalog, image, metadata=None):
    manifest, hubs = origins(store)
    collisions = set(requested).intersection(manifest.keys() | hubs.keys())
    aliases = set()
    for key, hub in hubs.items():
        claim = hub.get('install_path')
        if not isinstance(claim, str) or not claim.isprintable():
            raise ValueError('Invalid Hub install path')
        target = Path(claim)
        if target.is_absolute() or not target.parts or '..' in target.parts:
            raise ValueError('Invalid Hub install path')
        if target.parts[0] in requested:
            collisions.add(target.parts[0])
        declared = hub.get('name', key)
        if not isinstance(declared, str):
            raise ValueError('Invalid Hub identity')
        if declared != key or target.name != key:
            aliases.update((key, target.name, declared))
    collisions.update(aliases.intersection(requested))
    packages = {}
    visited = 0

    def walk(folder, prefix):
        nonlocal visited
        with os.scandir(folder) as entries:
            for item in entries:
                visited += 1
                if visited > 8192 or prefix.count('/') > 12:
                    raise ValueError('Inventory limit')
                name = item.name
                if prefix and name in requested and not item.is_file(follow_symlinks=False):
                    collisions.add(name)
                if name.startswith('.') or name in EXCLUDED or not item.is_dir(follow_symlinks=False):
                    continue
                path = prefix + name
                catalog_root = not prefix and (name in requested or name in catalog)
                with ExitStack() as stack:
                    try:
                        child = stack.enter_context(directory(folder, name))
                    except PermissionError:
                        if not catalog_root:
                            raise
                        # Isolate unreadable catalog bundles from unrelated actions.
                        if name in requested:
                            collisions.add(name)
                        continue
                    # A marker identifies a package, not a traversal boundary.
                    walk(child, path + '/')
                    if image is None or catalog_root:
                        continue
                    try:
                        marker = os.stat('SKILL.md', dir_fd=child, follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    if metadata is not None and stat.S_ISREG(marker.st_mode):
                        metadata[path] = package_stats(child)
                    if len(packages) >= 1024 or len(path) > 256 or not path.isprintable():
                        raise ValueError('Invalid inventory path')
                    source, state = 'Custom', 'Installed'
                    if name in hubs:
                        hub = hubs[name]
                        source = SOURCES.get(hub.get('source'), 'Hub')
                        if hub.get('install_path') != path or name in manifest:
                            state = 'Conflict'
                    elif name in manifest:
                        source = 'Stock'
                        state = stock_state(child, image, path, manifest[name])
                    if not stat.S_ISREG(marker.st_mode) or marker.st_nlink != 1:
                        state = 'Conflict'
                    packages[path] = [source, state]
    walk(store, '')
    counts = Counter(p.split('/')[-1] for p in packages)
    for path, row in packages.items():
        name = path.split('/')[-1]
        if counts[name] > 1 or name in requested or name in aliases:
            row[1] = 'Conflict'
    return collisions, packages


def activity(record, *, package=False):
    result = {}
    if not isinstance(record, dict):
        return result
    for key in ('use_count', 'patch_count'):
        value = record.get(key)
        if type(value) is int and 0 <= value < 2**63:
            result[key] = value
    dates = ['last_used_at', 'last_patched_at', 'first_seen_at']
    if package:
        dates.append('modified_at')
        for key in ('file_count', 'size_bytes', 'additional_bytes'):
            value = record.get(key)
            if type(value) is int and 0 <= value < 2**80:
                result[key] = value
    for key in dates:
        value = record.get(key)
        if not isinstance(value, str) or not re.fullmatch(
                r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])', value):
            continue
        try:
            instant = datetime.fromisoformat(value.replace('Z', '+00:00'))
            result[key] = instant.astimezone(timezone.utc).isoformat(timespec='microseconds')
        except (OverflowError, ValueError):
            pass
    return result


def usage(store):
    def unambiguous(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('Ambiguous usage record')
        return result

    try:
        data = json.loads(read(store, '.usage.json', 2097152).decode('utf-8-sig'), object_pairs_hook=unambiguous)
        return data if isinstance(data, dict) else None
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        return None


def lock_state(records, name):
    record = records.get(name, {}) if records is not None else None
    value = record.get('locked', False) if isinstance(record, dict) else None
    return value if type(value) is bool else None


# This module is also sent as standalone source to an isolated gateway.
NATIVE_COMMITS = {
    '1.0.8': 'a6a705983d77be85fa50121eb5f7768f4f6c321d',
    '1.1.1': '4f19896848cf7d09d934ec99c12f1c2e6c7de6ec',
    '1.1.2': 'd8778557d325ba4ad5c7da02ec9717c7e7b72e66',
}
_USAGE_DIGESTS = {
    '1.0.8': 'a67d75cf06cd12db9090e715df7b23927e84c6b221db5c8f5ee3069181a5a684',
    '1.1.1': 'b38f7c3f07d2f6e2a577cc545f5601cf61475bb0ed34286c1db1bfd840ec16fe',
    '1.1.2': '6de7382fe949ed9afb9755ea29505f1b83b2414404568a752f89f45cdd42e3f2',
}
_LOCK_DIGESTS = {
    '1.0.8': '65e6f9fdd75791bdf9396f0d053808bd15b08f2da2ce6608e2ab196c6d05392e',
    '1.1.1': '65e6f9fdd75791bdf9396f0d053808bd15b08f2da2ce6608e2ab196c6d05392e',
    '1.1.2': '19fd9486fd86d1ed667e7bd012730fff74570013de19fe5b541314ee0b5f752a',
}


def qualified_build(build):
    return (build.dirty is False and build.display_version in NATIVE_COMMITS
            and build.commit == NATIVE_COMMITS[build.display_version])


def native_locks(home):
    # Qualified Linux implementation: strict reader, reentrant sidecar flock,
    # directory-name keys and atomic set_locked. Never load from profile paths.
    try:
        sys.path.extend(['/opt/hermes', '/opt/hermes/.venv/lib/python%d.%d/site-packages' % sys.version_info[:2]])
        from hermes_cli.version_info import get_version_info
        build = get_version_info()
        if not qualified_build(build):
            return None
        from tools import skill_usage, skill_lock
        for module, checksum in (
                (skill_usage, _USAGE_DIGESTS[build.display_version]),
                (skill_lock, _LOCK_DIGESTS[build.display_version])):
            path = Path(module.__file__)
            if path.parent != Path('/opt/hermes/tools') or hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
                return None
        if (skill_usage._usage_file() == Path(home) / 'skills/.usage.json' and skill_usage.fcntl
                and all(callable(getattr(skill_usage, key, None)) for key in
                        ('set_locked', 'is_locked', 'locked_skill_names', '_usage_file_lock', '_load_usage_strict'))):
            return skill_usage
    except Exception:
        pass
    return None


def verified_usage(store, native):
    records = usage(store)
    if records is None or native is None or any(lock_state(records, key) is None for key in records):
        return None
    try:
        info = os.stat('.usage.json.lock', dir_fd=store, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return None
    except FileNotFoundError:
        pass
    except OSError:
        return None
    if native is True:  # Offline fixture with only a bounded sidecar.
        return records
    try:
        if native._load_usage_strict() == records and set(native.locked_skill_names(strict=True)) == {
                key for key in records if lock_state(records, key)}:
            return records
    except Exception:
        pass
    return None


def lock_identity(store, path, source, registration):
    # No extra content transfer or reads. Bind both directory and marker,
    # including replacement in place, and the exact native ownership record.
    with ExitStack() as stack:
        folder = store
        for part in path.split('/'):
            folder = stack.enter_context(directory(folder, part))
        marker = os.stat('SKILL.md', dir_fd=folder, follow_symlinks=False)
        if not stat.S_ISREG(marker.st_mode) or marker.st_nlink != 1:
            raise ValueError('Unsafe marker')
        info = os.fstat(folder)
        fields = [path, source, registration, info.st_ino, marker.st_ino, marker.st_ctime_ns, marker.st_size]
        return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def disabled_names():
    # Use the image's native config and managed-policy reader, never profile code.
    try:
        sys.path.extend(['/opt/hermes', '/opt/hermes/.venv/lib/python%d.%d/site-packages' % sys.version_info[:2]])
        from agent.skill_utils import get_disabled_skill_names
        return get_disabled_skill_names()
    except Exception:
        return None  # Status is advisory; do not report an unverified enablement.


def scan(home, identity, requested, catalog=(), *, image=None, disabled=None, native=True):
    # The standalone gateway program (inventory and writer) must qualify Hermes.
    # Imported offline fixture scans can evaluate the isolated sidecar directly.
    if native is True and __name__ == '__main__':
        native = native_locks(home)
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
            return {'staged': staged, 'selected': selected, 'files': dict.fromkeys(requested),
                    'packages': {}, 'disabled': None, 'locks': dict.fromkeys(requested, False if native else None),
                    'lock_ids': {}}
        with directory(root, 'skills') as store:
            metadata = {}
            collisions, packages = discover(store, requested, catalog, image, metadata)
            blocked = []
            excluded = []
            identities = []
            addition_modes = {}
            for name, known in requested.items():
                if name in collisions:
                    result[name] = 'Conflict'
                    try:
                        with directory(store, name) as folder:
                            marker = os.stat('SKILL.md', dir_fd=folder, follow_symlinks=False)
                            if stat.S_ISREG(marker.st_mode):
                                blocked.append(name)
                                if image is not None:
                                    metadata[name] = package_stats(folder)
                    except OSError:
                        pass
                    continue
                try:
                    os.stat(name, dir_fd=store, follow_symlinks=False)
                except FileNotFoundError:
                    result[name] = None
                    continue
                try:
                    with directory(store, name) as folder:
                        skipped = []
                        additions = {}
                        result[name] = inspect_bundle(folder, set(known), skipped, identities, name,
                                                      additions=additions)
                        if skipped:
                            excluded.append(name)
                        if image is not None and 'SKILL.md' in result[name]:
                            metadata[name] = package_stats(folder)
                        if additions and all(safe_mode(mode) for _, mode in additions.values()):
                            metadata.setdefault(name, {})['additional_bytes'] = sum(s for s, _ in additions.values())
                            addition_modes[name] = hashlib.sha256(json.dumps(
                                sorted((path, mode) for path, (_, mode) in additions.items())).encode()).hexdigest()
                except MarkerConflict:
                    blocked.append(name)
                    result[name] = 'Conflict'
                except (OSError, ValueError):
                    result[name] = 'Conflict'
            records = usage(store)
            verified = verified_usage(store, native)
            locks = {name: lock_state(verified, name) if result[name] != 'Conflict' else None for name in requested}
            lock_ids = {}
            explicit_locks = []
            if image is not None:
                manifest, hubs = origins(store)
                installed = {p for p, pair in packages.items() if pair[1] != 'Conflict'}
                installed.update(n for n, files in result.items() if isinstance(files, dict) and 'SKILL.md' in files)
                for path in installed:
                    key = path.split('/')[-1]
                    metadata.setdefault(path, {}).update(activity((records or {}).get(key)))
                    locks[path] = lock_state(verified, key)
                    if locks[path] is not None:
                        if 'locked' in verified.get(key, {}):
                            explicit_locks.append(path)
                        try:
                            lock_ids[path] = lock_identity(store, path, packages.get(path, ['TBO'])[0],
                                                           [manifest.get(key), hubs.get(key)])
                        except (OSError, ValueError):
                            locks[path] = None
    names = packages.keys() | requested.keys()
    flags = None if disabled is None else sorted(p for p in names if p in disabled or p.split('/')[-1] in disabled)
    return {'staged': staged, 'selected': selected, 'files': result, 'packages': packages,
            'blocked': blocked, 'disabled': flags, 'metadata': metadata, 'locks': locks, 'addition_modes': addition_modes,
            'excluded': excluded, 'identities': identities, 'lock_ids': lock_ids, 'explicit_locks': explicit_locks}


def drop_privileges():
    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(10000)
        os.setuid(10000)
    if os.geteuid() != 10000:
        sys.exit(1)


if __name__ == '__main__' and len(sys.argv) == 3:
    drop_privileges()
    print(json.dumps(scan(Path('/opt/data'), sys.argv[1], json.loads(sys.argv[2]),
                          image='/opt/hermes/skills', disabled=disabled_names())))
