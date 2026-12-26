"""Offline persona interchange. Validated text is still private, untrusted data.

Only summary() is for unattended display. Escape terminal controls in all
interactive views. No code, permissions or connection settings are activated.

v1: new_snapshot(namespace, components=[file_record('SOUL.md', b'...')],
    skills=[{'path': 'category/example', 'source': 'Custom', 'enabled': False,
             'files': [file_record('SKILL.md', b'...')], 'omissions': []}]).
Package paths include category and basename. File and omission paths are
package-relative. Omission objects have path and reason (see REASONS).
Source is Stock/TBO/Hub/Custom. Optional stats are inspection-only; optional
origin is a historical label, not a connection. UTC timestamps use whole
seconds. Unknown capabilities and activation are None. Acquisition must
exclude credential files, links and non-text resources before constructing
records. Missing markers and read errors block a package, not inspection.
"""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat

FORMAT = 'hermes-persona'
SCHEMA = 1
UTC = '%Y-%m-%dT%H:%M:%SZ'
COMPONENTS = ('SOUL.md', 'memories/USER.md', 'memories/MEMORY.md')
WARNING = ('Unencrypted JSON may contain private knowledge or credentials embedded in text. '
           'Review with persona inspect FILE in a private terminal before sharing.')


def new_snapshot(namespace, *, components=(), skills=(), exported_at=None, note=None,
                 capabilities=None):
    """Build a v1 document; absent capability evidence is unknown, not empty."""
    return {'format': FORMAT, 'schema': SCHEMA, 'namespace': namespace,
            'exported_at': exported_at or datetime.now(timezone.utc).strftime(UTC),
            'note': note, 'components': list(components), 'skills': list(skills),
            'capabilities': capabilities}


def file_record(path, data, mtime=None):
    """Construct an inline file from original bytes, without newline conversion."""
    try:
        text = data.decode('utf-8')
    except UnicodeError:
        raise SnapshotError('Invalid UTF-8 file') from None
    _check(len(data) <= MAX_FILE_BYTES and b'\0' not in data)
    return {'path': path, 'text': text, 'size': len(data),
            'sha256': hashlib.sha256(data).hexdigest(), 'mtime': mtime}


def encode_snapshot(doc):
    """Return formatted UTF-8 bytes."""
    data = (json.dumps(validate_snapshot(doc), ensure_ascii=False, indent=2) + '\n').encode()
    _check(len(data) <= MAX_BYTES, 'Snapshot too large')
    return data


def decode_snapshot(data):
    """Parse an offline document from bytes."""
    _check(len(data) <= MAX_BYTES, 'Snapshot too large')
    try:
        text = data.decode('utf-8')
        # Bound recursion and allocations before json.loads builds containers.
        depth = offset = delimiters = 0
        structural = re.compile(r'["{}\[\],]')
        while match := structural.search(text, offset):
            token = match[0]
            offset = match.end()
            if token == '"':
                _, offset = json.decoder.scanstring(text, offset)
            else:
                delimiters += 1
                depth += (token in '[{') - (token in ']}')
                _check(0 <= depth <= MAX_DEPTH and delimiters <= 400000, 'JSON complexity limit')
        doc = json.loads(text, object_pairs_hook=_unique)
    except SnapshotError:
        raise
    except (ValueError, RecursionError):
        raise SnapshotError('Invalid UTF-8 JSON') from None
    return validate_snapshot(doc)


def summary(doc, *, size=None):
    """Machine-readable overview; never return note or file bodies."""
    validate_snapshot(doc)
    caps = doc.get('capabilities') or {}
    present = {f['path'] for f in doc['components']}
    skills = doc['skills']
    statuses = Counter(map(package_status, skills))
    omitted = Counter(o['reason'] for s in skills for o in s['omissions'])
    return {'valid': True, 'format': FORMAT, 'schema': SCHEMA, 'exported_at': doc['exported_at'],
            'hermes_version': caps.get('hermes_version'), 'installer_version': caps.get('installer_version'),
            'omissions': dict(omitted), 'limited': statuses['limited'], 'blocked': statuses['blocked'],
            'read_errors': omitted['read_error'], 'size': size,
            'namespace': doc['namespace'], 'components': len(present), 'skills': len(skills),
            'missing_components': [p for p in COMPONENTS if p not in present],
            'sources': dict(Counter(s['source'] for s in skills)),
            'scripts': sum('scripts' in f['path'].split('/') or f['path'].endswith(('.py', '.sh', '.js'))
                           for s in skills for f in s['files'])}


MAX_BYTES = 32 * 1024 * 1024
MAX_FILES = 8192
MAX_DEPTH = 12
MAX_FILE_BYTES = 4 * 1024 * 1024


class SnapshotError(ValueError):
    """Safe validation failure without a payload excerpt."""


def _check(condition, reason='Invalid snapshot fields'):
    if not condition:
        raise SnapshotError(reason)


def _unique(pairs):
    obj = dict(pairs)
    _check(len(obj) == len(pairs), 'Duplicate JSON key')
    return obj


def _fields(obj, required, optional=()):
    _check(isinstance(obj, dict) and set(required) <= obj.keys() <= set(required).union(optional))


def _stamp(value):
    _check(isinstance(value, str) and len(value) == 20)
    try:
        _check(datetime.strptime(value, UTC).strftime(UTC) == value)
    except ValueError:
        raise SnapshotError('Invalid UTC timestamp') from None


def _file(item):
    _fields(item, ('path', 'size', 'text', 'sha256'), ('mtime',))
    if item.get('mtime') is not None:
        _stamp(item['mtime'])
    text = item['text']
    _check(isinstance(text, str) and '\0' not in text and len(text) <= MAX_FILE_BYTES)
    try:
        data = text.encode()
    except UnicodeError:
        raise SnapshotError('Invalid UTF-8 text') from None
    _check(type(item['size']) is int and len(data) == item['size'] <= MAX_FILE_BYTES, 'Invalid file size')
    _check(hashlib.sha256(data).hexdigest() == item['sha256'], 'SHA-256 mismatch')


def validate_snapshot(doc):
    """Return the same document after structural and integrity checks or raise SnapshotError."""
    _fields(doc, ('format', 'schema', 'namespace', 'exported_at', 'components', 'skills'),
            ('note', 'capabilities'))
    _check(doc['format'] == FORMAT and type(doc['schema']) is int and doc['schema'] == SCHEMA,
           'Unsupported persona format or schema')
    _stamp(doc['exported_at'])
    ns = doc['namespace']
    _check(isinstance(ns, str) and re.fullmatch('[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', ns))
    _check(isinstance(doc['components'], list) and isinstance(doc['skills'], list))
    count = len(doc['components'])
    _check(count <= min(MAX_FILES, len(COMPONENTS)) and len(doc['skills']) <= 1024)
    if doc.get('note') is not None:
        _label(doc['note'], 1024)
    if doc.get('capabilities') is not None:
        _capabilities(doc['capabilities'])
    remaining = set(COMPONENTS)
    for item in doc['components']:
        _file(item)
        _check(item['path'] in COMPONENTS and item['path'] in remaining, 'Invalid component path')
        remaining.remove(item['path'])
    roots = []
    for skill in doc['skills']:
        _fields(skill, ('path', 'source', 'enabled', 'files', 'omissions'),
                ('stats', 'origin', 'locked', 'baseline_sha256'))
        _check(skill.get('locked') is None or type(skill['locked']) is bool)
        _path(skill['path'])
        _check(len(skill['path']) <= 256 and not exclusion_reason(skill['path']))
        roots.append(skill['path'])
        _check(skill['source'] in ('Stock', 'TBO', 'Custom', 'Hub'))
        _check(type(skill['enabled']) is bool or skill['enabled'] is None)
        if skill.get('origin') is not None:
            _label(skill['origin'])
        if skill.get('stats') is not None:
            _statistics(skill['stats'])
        _check(isinstance(skill['files'], list) and isinstance(skill['omissions'], list))
        count += len(skill['files']) + len(skill['omissions'])
        _check(count <= MAX_FILES, 'Too many files')
        paths = []
        for item in skill['files']:
            _file(item)
            path = item['path']
            _path(path)
            _check(not exclusion_reason(path) and not path.endswith('/SKILL.md'), 'Excluded skill path')
            paths.append(path)
        for item in skill['omissions']:
            _fields(item, ('path', 'reason'))
            _path(item['path'])
            _check(item['reason'] in REASONS)
            paths.append(item['path'])
        _distinct(paths)
        if 'baseline_sha256' in skill:
            _check(skill['source'] in ('Stock', 'TBO') and not skill['omissions'] and
                   package_status(skill) == 'complete' and skill['baseline_sha256'] == package_digest(skill),
                   'Invalid baseline comparison')
    _distinct(roots)
    return doc


REASONS = ('binary', 'cache', 'credentials', 'project', 'git', 'venv', 'symlink',
           'special', 'read_error', 'too_large')


def package_digest(skill):
    """Content-bound comparison hint for Keep only, never ownership or write authority."""
    files = sorted((item['path'], item['sha256']) for item in skill['files'])
    return hashlib.sha256(json.dumps([skill['source'], skill['path'], files], separators=(',', ':')).encode()).hexdigest()


def package_status(skill):
    """For a validated skill, classify capture only, not ownership or compatibility."""
    reasons = {o['reason'] for o in skill['omissions']} - {'cache'}
    if not any(f['path'] == 'SKILL.md' for f in skill['files']) or reasons & {'read_error', 'too_large'}:
        return 'blocked'
    return 'limited' if reasons else 'complete'


def _label(value, limit=256):
    _check(isinstance(value, str) and 0 < len(value) <= limit and value.isprintable())


def _path(path):
    _label(path, 1024)
    parts = path.split('/')
    _check('\\' not in path and ':' not in path and len(parts) <= 32 and
           all(p not in ('', '.', '..') and len(p.encode()) <= 255 for p in parts), 'Unsafe relative path')


def _distinct(paths):
    names = set(paths)
    _check(len(paths) == len(names), 'Duplicate path')
    for name in paths:
        _check(all(name[:i] not in names for i, c in enumerate(name) if c == '/'), 'Overlapping paths')


def exclusion_reason(path):
    """Path-based exclusions only. Acquisition must also check file type and bytes."""
    for part in path.lower().split('/'):
        if part in ('.git', '.hg', '.svn'):
            return 'git'
        if part in ('venv', '.venv', 'node_modules', 'site-packages'):
            return 'venv'
        if part in ('.cache', '__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache') or part.endswith('.pyc'):
            return 'cache'
        if part in ('project', 'projects', 'workspace', 'workspaces'):
            return 'project'
        if (part in ('.ssh', '.aws', '.kube', '.env', '.netrc', '.npmrc', '.git-credentials',
                     'auth.json', 'proxy_token', '.docker', '.gnupg', '.azure', '.pypirc', '.password-store')
                or re.fullmatch(r'\.?(?:credentials?|secrets?|tokens?|passwords?|api[_-]?keys?|service[_-]?account)'
                                r'(?:\..*)?', part, re.DOTALL)
                or part.startswith(('.env.', 'id_rsa', 'id_ed25519', 'id_ecdsa', 'kubeconfig', 'config.private.'))
                or part.endswith(('.pem', '.key', '.p12', '.pfx'))):
            return 'credentials'
    return None


def _statistics(stats):
    _fields(stats, (), ('use_count', 'view_count', 'patch_count', 'last_used', 'last_viewed', 'last_patched'))
    for key, value in stats.items():
        if value is not None:
            if key.endswith('_count'):
                _check(type(value) is int and 0 <= value < 2**63)
            else:
                _stamp(value)


def _names(names):
    if names is not None:
        _check(isinstance(names, list) and len(names) <= 1024)
        for name in names:
            _label(name)
            _check(re.fullmatch(r'[\w.+-]+', name))
        _check(len(set(names)) == len(names))


MEMORY_LIMITS = ('user_char_limit', 'memory_char_limit')


def _capabilities(caps):
    labels = ('hermes_version', 'installer_version', 'os', 'arch')
    _fields(caps, (), labels + ('toolsets', 'addons', 'mcp', 'handover_present') + MEMORY_LIMITS)
    if 'handover_present' in caps:
        _check(type(caps['handover_present']) is bool)
    for key in MEMORY_LIMITS:
        if key in caps:
            _check(type(caps[key]) is int and 0 < caps[key] < 2**63)
    for key in labels:
        if caps.get(key) is not None:
            _label(caps[key], 128)
    for key in ('toolsets', 'addons'):
        _names(caps.get(key))
    if caps.get('mcp') is not None:
        servers = caps['mcp']
        _check(isinstance(servers, list) and len(servers) <= 256)
        for server in servers:
            _fields(server, ('name', 'transport', 'enabled', 'tools'))
            _check(server['transport'] in (None, 'stdio', 'sse', 'http', 'streamable-http'))
            _check(server['enabled'] is None or type(server['enabled']) is bool)
            _names(server['tools'])
        _names([s['name'] for s in servers])


def stores(root=None, home=None):
    """Return Setup and Global paths only, without creating either directory."""
    setup = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    user = Path(home) if home is not None else Path.home()
    return {'Setup': setup.absolute() / 'personas',
            'Global': user.absolute() / '.local/share/hermes-personas'}


@contextmanager
def _directory(path, create=False):
    # Hold every lookup relative to an open parent; never resolve input symlinks.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:]:
            try:
                child = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, 0o700, dir_fd=fd)
                child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _read(parent, name, expected):
    before = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise OSError('Expected a regular, unlinked snapshot file')
    identity = _identity(before)
    _check(expected is None or expected == identity, 'Snapshot selection changed')
    _check(before.st_size <= MAX_BYTES, 'Snapshot too large')
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
    with os.fdopen(fd, 'rb') as stream:
        _check(_identity(os.fstat(fd)) == identity, 'Snapshot changed')
        data = stream.read(before.st_size + 1)
        _check(len(data) == before.st_size and _identity(os.fstat(fd)) == identity, 'Snapshot changed')
    return decode_snapshot(data)


def read_snapshot(path, *, expected=None):
    """Validate a local file; pass the inventory identity to reject stale selections."""
    path = Path(path).absolute()
    with _directory(path.parent) as parent:
        return _read(parent, path.name, expected)


def write_snapshot(doc, *, root=None, home=None, global_store=False, output=None, pre_import=False):
    """Publish one private snapshot, never replacing an existing entry. Show WARNING first.

    Return the absolute Path. An explicit output requires an existing parent.
    Storage errors raise OSError; invalid snapshots/options raise SnapshotError.
    """
    _check(output is None or not global_store, 'Choose global store or explicit output')
    _check(not pre_import or (output is None and not global_store), 'Pre-import snapshots require Setup storage')
    data = encode_snapshot(doc)
    if output is None:
        folder = stores(root, home)['Global' if global_store else 'Setup']
        stamp = doc['exported_at'].replace('-', '').replace(':', '')
        suffix = '-' + secrets.token_hex(12) + '-pre-import' if pre_import else ''
        path = folder / f"persona-{doc['namespace']}-{stamp}{suffix}.json"
    else:
        path = Path(output).absolute()
    return _publish(path, data, store=output is None)


def _publish(path, data, *, store):
    with _directory(path.parent, create=store) as parent:
        if store:
            info = os.fstat(parent)
            _check(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
                   'Expected a private owner-only store (0700)')
        # Same-directory staging and link(2) give atomic publication without clobbering.
        temp = '.persona-' + secrets.token_hex(16)
        fd = os.open(temp, os.O_WRONLY | os.O_NOFOLLOW | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, 'wb') as stream:
                os.fchmod(fd, 0o600)
                stream.write(data)
                stream.flush()
                os.fsync(fd)
            os.link(temp, path.name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=parent)
        os.fsync(parent)
    return path


def list_snapshots(root=None, home=None):
    """List direct JSON files, Setup then Global. No writes or alternate paths.

    Rows carry path (Path) and identity for read_snapshot, plus private note
    and display metadata. Invalid files have valid=False, not inferred details.
    """
    rows = []
    for store, folder in stores(root, home).items():
        try:
            with _directory(folder) as parent, os.scandir(parent) as entries:
                for entry in entries:
                    if not entry.name.endswith('.json'):
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        continue
                    row = {'store': store, 'path': folder / entry.name, 'identity': _identity(info),
                           'size': info.st_size, 'valid': False, 'namespace': None,
                           'exported_at': None, 'skills': None, 'note': None}
                    try:
                        doc = _read(parent, entry.name, row['identity'])
                    except (SnapshotError, OSError):
                        pass
                    else:
                        row.update(valid=True, namespace=doc['namespace'], exported_at=doc['exported_at'],
                                   skills=len(doc['skills']), note=doc.get('note'))
                    rows.append(row)
        except (FileNotFoundError, NotADirectoryError):
            continue
    return sorted(rows, key=lambda row: (row['store'] != 'Setup', row['path'].name))
