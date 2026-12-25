"""Standalone read-only gateway probe. Never import code from the skill store."""
from collections import Counter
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


def stock_digest(fd):
    # Match Hermes dir_hash's path order and cache policy. This is a comparison
    # hint, never a trust decision or permission to write a package.
    digest = hashlib.md5(usedforsecurity=False)
    count = total = 0

    def visit(folder, prefix):
        nonlocal count, total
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
                if name not in CACHE:
                    with directory(folder, name) as child:
                        visit(child, path)
            elif not stat.S_ISREG(info.st_mode) or name == '.env':
                raise ValueError('Unsafe file')
            elif path.suffix not in ('.pyc', '.pyo') or path.with_suffix('.py').name not in names:
                total += info.st_size
                if total > 16777216:
                    raise ValueError('Large package')
                digest.update(str(path).encode())
                digest.update(read(folder, name, 4194304))
    visit(fd, Path())
    return digest.hexdigest()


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


def discover(store, requested, catalog, image):
    manifest, hubs = origins(store)
    collisions = set(requested).intersection(manifest.keys() | hubs.keys())
    for hub in hubs.values():
        claim = hub.get('install_path')
        if not isinstance(claim, str) or not claim.isprintable():
            raise ValueError('Invalid Hub install path')
        target = Path(claim)
        if target.is_absolute() or not target.parts or '..' in target.parts:
            raise ValueError('Invalid Hub install path')
        if str(target) in requested:
            collisions.add(str(target))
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
        if counts[name] > 1 or name in requested:
            row[1] = 'Conflict'
    return collisions, packages


def disabled_names():
    # Use the image's native config and managed-policy reader, never profile code.
    try:
        sys.path.extend(['/opt/hermes', '/opt/hermes/.venv/lib/python%d.%d/site-packages' % sys.version_info[:2]])
        from agent.skill_utils import get_disabled_skill_names
        return get_disabled_skill_names()
    except Exception:
        return None  # Status is advisory; do not report an unverified enablement.


def scan(home, identity, requested, catalog=(), *, image=None, disabled=None):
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
                    'packages': {}, 'disabled': None}
        with directory(root, 'skills') as store:
            collisions, packages = discover(store, requested, catalog, image)
            blocked = []
            for name, known in requested.items():
                if name in collisions:
                    result[name] = 'Conflict'
                    try:
                        with directory(store, name) as folder:
                            marker = os.stat('SKILL.md', dir_fd=folder, follow_symlinks=False)
                            if stat.S_ISREG(marker.st_mode):
                                blocked.append(name)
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
                        result[name] = inspect_bundle(folder, known)
                except (OSError, ValueError):
                    result[name] = 'Conflict'
    names = packages.keys() | requested.keys()
    flags = None if disabled is None else sorted(p for p in names if p in disabled or p.split('/')[-1] in disabled)
    return {'staged': staged, 'selected': selected, 'files': result, 'packages': packages,
            'blocked': blocked, 'disabled': flags}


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
