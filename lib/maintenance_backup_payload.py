"""Standalone full-tree payload codec, executed in an isolated carrier Pod.

The source PVC is read-only. Only a separate, bounded disk emptyDir is written.
Kopia sees one ordinary tar file, not CACHEDIR.TAG/.kopiaignore inside that tar.
No extraction API is trusted with paths: validate the whole graph first, then
create entries ourselves without following symlinks. No populated destination.
Sparse files retain all logical bytes (allocation holes are not promised).
ctime/inode numbers are filesystem identities, not portable restore metadata.
Offline capture checks these identities and fails closed on source changes.
Only Unix sockets are excluded offline, with bounded private provenance in the
archive; their identities still participate in source-stability verification.
Online capture is explicitly dirty/best-effort: bounded private issue evidence
and the actual archive tree are verified, not a fictional point-in-time source.
It does not assert database or application consistency.
"""
import base64
import errno
import hashlib
import json
import os
import stat
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

MAX_ENTRIES = 1000000
PAYLOAD = 'full-home.tar'
FORMAT = 'single-home-tar-v1'
# Wire diagnostics contain only fixed codes, never exception strings or paths.
ERROR_MESSAGES = {
    'inventory_limit': f'Inventory limit exceeded (max {MAX_ENTRIES} entries including directories and sockets). Review home entry counts before retrying.',
    'nested_mount': 'Nested filesystem; check home mounts before capture.',
    'staging_capacity': 'Insufficient staging capacity. Check the emptyDir limit, node free bytes and inodes; online capture also needs spool space.',
    'permission': 'Access denied. Check helper permissions and volume policy.',
    'source_changed': 'Source changed during capture; check for concurrent writers.',
    'hardlinks': 'External or changing hardlink topology cannot be faithfully captured.',
    'io_error': 'Storage I/O error. Check PVC and node filesystem health.',
    'unsupported_file_type': 'Socket/device/unknown file type cannot be faithfully captured.',
    'operation_failed': 'Full payload operation failed; source preserved, do not resume an unverified restore.',
}


class PayloadError(ValueError):
    """Operator-safe diagnostics, without source names or data."""


def digest_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def entries(root):
    yield root
    def walk(directory):
        for child in sorted(directory.iterdir()):
            yield child
            if stat.S_ISDIR(child.lstat().st_mode):
                yield from walk(child)
    yield from walk(root)


def scan(root, *, capture=False, omit_sockets=False):
    """Hash the portable tree; optional socket evidence stays private to pack."""
    root = Path(root)
    records, links, logical = [], {}, 0
    link_counts = {}
    identities = []
    report = {'capture_mode': 'offline', 'consistency': 'cold-runtime-exclusions',
              'omitted_entries': 0, 'changed_entries': 0, 'issues': [], 'issues_truncated': False}
    device = root.lstat().st_dev
    for count, path in enumerate(entries(root)):
        s = path.lstat()
        name = path.relative_to(root).as_posix()
        if count >= MAX_ENTRIES:
            raise PayloadError(ERROR_MESSAGES['inventory_limit'])
        if s.st_dev != device:
            raise PayloadError(ERROR_MESSAGES['nested_mount'])
        mode = s.st_mode
        def identity(st):
            return (st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_nlink)
        if omit_sockets and stat.S_ISSOCK(mode):
            # Exclude only runtime sockets from the portable tree, not from
            # the strict source identity check (including replacement/removal).
            identities.append((name, identity(s)))
            report['omitted_entries'] += 1
            if len(report['issues']) < 100:
                report['issues'].append({'path': name[:128], 'path_truncated': len(name) > 128, 'code': 'unix_socket'})
            else:
                report['issues_truncated'] = True
            continue
        if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode) or stat.S_ISLNK(mode) or stat.S_ISFIFO(mode)):
            raise PayloadError('Socket/device/unknown file type cannot be faithfully captured.')
        attrs = {k: base64.b64encode(os.getxattr(path, k, follow_symlinks=False)).decode()
                 for k in sorted(os.listxattr(path, follow_symlinks=False))}
        if any(not k.startswith('user.') and k not in {'system.posix_acl_access', 'system.posix_acl_default', 'security.capability', 'security.selinux'} for k in attrs):
            raise PayloadError('Extended metadata requires unsupported restore privileges; no full capture possible.')
        if len(json.dumps(attrs)) > 1024*1024:
            raise PayloadError('Extended metadata exceeds inspection limit.')
        row = [name, mode, s.st_uid, s.st_gid, s.st_mtime_ns, attrs]
        if stat.S_ISREG(mode):
            key = s.st_dev, s.st_ino
            count, expected = link_counts.get(key, (0, s.st_nlink))
            link_counts[key] = (count+1, expected)
            if key in links:
                row += ['hardlink', links[key]]
            else:
                links[key] = name
                row += ['file', s.st_size, digest_file(path)]
                logical += s.st_size
        elif stat.S_ISLNK(mode):
            row += ['symlink', os.readlink(path)]
        after = path.lstat()
        if identity(s) != identity(after):
            raise PayloadError('Source changed during inspection; no full capture possible.')
        identities.append((name, identity(after)))
        records.append(row)
    if any(count != expected for count, expected in link_counts.values()):
        raise PayloadError('External or changing hardlink topology cannot be faithfully captured.')
    raw = json.dumps(records, ensure_ascii=True, separators=(',', ':')).encode()
    result = {'tree_sha256': hashlib.sha256(raw).hexdigest(), 'entries': len(records), 'logical_bytes': logical}
    if capture:
        result['identity_sha256'] = hashlib.sha256(json.dumps(identities).encode()).hexdigest()
    if omit_sockets:
        result['capture_report'] = report
    return result


class BoundedWriter:
    def __init__(self, stream, limit):
        self.stream, self.limit = stream, limit
    def write(self, data):
        if self.stream.tell()+len(data) > self.limit:
            raise PayloadError(ERROR_MESSAGES['staging_capacity'])
        return self.stream.write(data)
    def tell(self):
        return self.stream.tell()
    def flush(self):
        self.stream.flush()


def require_capacity(stage, limit, logical, count):
    # Allow for PAX headers, padding and the global report. BoundedWriter
    # still enforces the hard limit for unusually long names or xattrs.
    estimate = logical + count * 4096 + 512 * 1024
    disk = os.statvfs(stage)
    if estimate > limit or disk.f_bavail * disk.f_frsize < estimate + 64 * 1024**2:
        raise PayloadError(ERROR_MESSAGES['staging_capacity'])
    return estimate


def estimate_home(root, stage, limit):
    """Live metadata only; do not follow links or open file contents."""
    device = root.lstat().st_dev
    count, logical, links = 1, 0, set()

    def fail(error):
        if error.errno != errno.ENOENT:
            raise error

    for _, dirs, files, fd in os.fwalk(root, follow_symlinks=False, onerror=fail):
        for name in dirs + files:
            count += 1
            if count > MAX_ENTRIES:
                raise PayloadError(ERROR_MESSAGES['inventory_limit'])
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if info.st_dev != device:
                raise PayloadError(ERROR_MESSAGES['nested_mount'])
            if stat.S_ISREG(info.st_mode):
                if info.st_nlink > 1:
                    if info.st_ino in links:
                        continue
                    links.add(info.st_ino)
                logical += info.st_size
    return {'entries': count, 'estimated_bytes': require_capacity(stage, limit, logical, count)}


def pack(root, stage, limit):
    root, stage = Path(root), Path(stage)
    if root.is_symlink() or stage.is_symlink() or root == stage or root in stage.parents or stage in root.parents:
        raise PayloadError('Source and staging must be disjoint real directories.')
    if list(stage.iterdir()):
        raise PayloadError('Staging is not empty; refusing overwrite.')
    before = scan(root, capture=True, omit_sockets=True)
    report = before['capture_report']
    require_capacity(stage, limit, before['logical_bytes'], before['entries'])
    path = stage/PAYLOAD
    try:
        with open(path, 'xb') as output:
            os.chmod(path, 0o600)
            with tarfile.open(fileobj=BoundedWriter(output, limit), mode='w|', format=tarfile.PAX_FORMAT,
                              dereference=False, pax_headers={'hermes.capture': json.dumps(report)}) as archive:
                for item in entries(root):
                    if stat.S_ISSOCK(item.lstat().st_mode):
                        continue
                    info = archive.gettarinfo(str(item), item.relative_to(root).as_posix())
                    s = item.lstat()
                    info.pax_headers['hermes.mtime_ns'] = str(s.st_mtime_ns)
                    info.pax_headers['hermes.atime_ns'] = str(s.st_atime_ns)
                    info.pax_headers['hermes.xattrs'] = json.dumps({k: base64.b64encode(os.getxattr(item, k, follow_symlinks=False)).decode() for k in os.listxattr(item, follow_symlinks=False)}, sort_keys=True)
                    if info.isfile():
                        with open(item, 'rb') as stream:
                            archive.addfile(info, stream)
                    else:
                        archive.addfile(info)
            output.flush()
            os.fsync(output.fileno())
        if scan(root, capture=True, omit_sockets=True) != before:
            raise PayloadError('Source changed during capture; retry during a quiet interval or use --offline.')
        before.pop('identity_sha256')
        before.pop('capture_report')
        before.update({k: report[k] for k in ('capture_mode', 'consistency', 'omitted_entries', 'changed_entries')})
        result = dict(before, format=FORMAT, archive_sha256=digest_file(path), archive_bytes=path.stat().st_size)
        validate_archive(path, result)
        return result
    except BaseException:
        # Only the exact output created by this invocation; never source data.
        if path.exists():
            path.unlink()
        raise


def pack_online(root, stage, limit):
    """Capture a dirty tree, pinning directory/file descriptors, never links.

    Report names stay private in staging and the archive global PAX header.
    Public evidence contains counts only. Counts describe observed issues, not
    proof of absence of concurrent writes or application consistency.
    """
    root, stage = Path(root), Path(stage)
    if (root.is_symlink() or stage.is_symlink() or root.resolve() == stage.resolve()
            or root.resolve() in stage.resolve().parents or stage.resolve() in root.resolve().parents):
        raise PayloadError('Source and staging must be disjoint real directories.')
    if list(stage.iterdir()):
        raise PayloadError('Staging is not empty; refusing overwrite.')
    report = {'capture_mode': 'online', 'consistency': 'best-effort', 'omitted_entries': 0,
              'changed_entries': 0, 'issues': [], 'issues_truncated': False}

    def issue(name, code, omitted=True):
        report['omitted_entries' if omitted else 'changed_entries'] += 1
        if len(report['issues']) < 100:
            report['issues'].append({'path': name[:128], 'path_truncated': len(name) > 128, 'code': code})
        else:
            report['issues_truncated'] = True

    def attrs(path):
        result = {k: base64.b64encode(os.getxattr(path, k, follow_symlinks=False)).decode()
                  for k in sorted(os.listxattr(path, follow_symlinks=False))}
        if (len(json.dumps(result)) > 1024*1024 or any(not k.startswith('user.') and k not in
                {'system.posix_acl_access', 'system.posix_acl_default', 'security.capability', 'security.selinux'} for k in result)):
            raise PayloadError('Extended metadata cannot be faithfully captured.')
        return result

    class SourceChanged(Exception):
        pass

    def source_call(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except OSError as error:
            if error.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
                raise SourceChanged from None
            raise

    def identity(s):
        return (s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_nlink)

    path, report_path = stage/PAYLOAD, stage/'capture-report.json'
    count = 0
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    device = os.fstat(root_fd).st_dev
    try:
        with open(path, 'xb') as output:
            os.chmod(path, 0o600)
            with tarfile.open(fileobj=BoundedWriter(output, limit-262144), mode='w|', format=tarfile.PAX_FORMAT,
                              pax_headers={'hermes.capture': json.dumps(report).ljust(262144)}) as archive:
                def visit(parent_fd, leaf, name):
                    try:
                        capture(parent_fd, leaf, name)
                    except SourceChanged:
                        if name == '.':
                            raise PayloadError('Source root changed during capture.') from None
                        issue(name, 'source_disappeared_or_replaced')

                def capture(parent_fd, leaf, name):
                    nonlocal count
                    count += 1
                    if count > MAX_ENTRIES:
                        raise PayloadError(ERROR_MESSAGES['inventory_limit'])
                    s = source_call(os.stat, leaf, dir_fd=parent_fd, follow_symlinks=False)
                    if s.st_dev != device:
                        raise PayloadError(ERROR_MESSAGES['nested_mount'])
                    if not (stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode)
                            or stat.S_ISLNK(s.st_mode) or stat.S_ISFIFO(s.st_mode)):
                        issue(name, 'unsupported_file_type')
                        return
                    info = tarfile.TarInfo(name)
                    info.mode, info.uid, info.gid = stat.S_IMODE(s.st_mode), s.st_uid, s.st_gid
                    info.mtime = s.st_mtime
                    anchored = f'/proc/self/fd/{parent_fd}/{leaf}'
                    info.pax_headers = {'hermes.mtime_ns': str(s.st_mtime_ns),
                                        'hermes.atime_ns': str(s.st_atime_ns),
                                        'hermes.xattrs': json.dumps(source_call(attrs, anchored), sort_keys=True)}
                    if stat.S_ISDIR(s.st_mode):
                        fd = source_call(os.open, leaf, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
                        try:
                            info.type = tarfile.DIRTYPE
                            archive.addfile(info)
                            for child in sorted(os.listdir(fd)):
                                visit(fd, child, child if name == '.' else name+'/'+child)
                            if identity(s) != identity(os.fstat(fd)):
                                issue(name, 'directory_changed', omitted=False)
                        finally:
                            os.close(fd)
                    elif stat.S_ISREG(s.st_mode):
                        fd = source_call(os.open, leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
                        with os.fdopen(fd, 'rb') as stream:
                            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                                raise PayloadError('Source type changed during capture.')
                            initial = os.fstat(stream.fileno())
                            # Read at most the initial length: a growing writer cannot
                            # keep capture running forever. EOF from shrink is real
                            # captured content, never zero padding or invented bytes.
                            with tempfile.TemporaryFile(dir=stage) as spool:
                                remaining = initial.st_size
                                while remaining:
                                    chunk = os.read(stream.fileno(), min(1024*1024, remaining))
                                    if not chunk:
                                        break
                                    if archive.offset + 2*(spool.tell() + len(chunk)) + 262144 + 16384 > limit:
                                        raise PayloadError(ERROR_MESSAGES['staging_capacity'])
                                    spool.write(chunk)
                                    remaining -= len(chunk)
                                info.size = spool.tell()
                                spool.seek(0)
                                archive.addfile(info, spool)
                                if identity(s) != identity(os.fstat(stream.fileno())) or info.size != initial.st_size:
                                    issue(name, 'source_changed', omitted=False)
                                elif initial.st_nlink > 1:
                                    # Independent bytes avoid claiming an impossible
                                    # coherent hardlink topology across live writes.
                                    issue(name, 'hardlink_materialized', omitted=False)
                    elif stat.S_ISLNK(s.st_mode):
                        info.type = tarfile.SYMTYPE
                        info.linkname = source_call(os.readlink, leaf, dir_fd=parent_fd)
                        archive.addfile(info)
                    else:
                        info.type = tarfile.FIFOTYPE
                        archive.addfile(info)

                visit(root_fd, '.', '.')
            # Replace the fixed-width global header after observed issues are known.
            # It is metadata, not an extra file in the restored application tree.
            header = tarfile.TarInfo.create_pax_global_header(
                {'hermes.capture': json.dumps(report).ljust(262144)})
            output.seek(0)
            output.write(header)
            output.flush()
            os.fsync(output.fileno())
        evidence = {'format': FORMAT, 'archive_sha256': digest_file(path), 'archive_bytes': path.stat().st_size}
        actual = inspect_archive(path, evidence)[1]
        evidence.update(actual)
        validate_archive(path, evidence)
        with open(report_path, 'x') as output:
            os.chmod(report_path, 0o600)
            json.dump(report, output, sort_keys=True)
            output.flush()
            os.fsync(output.fileno())
        return evidence
    except BaseException:
        for created in (path, report_path):
            if created.exists():
                created.unlink()
        raise
    finally:
        os.close(root_fd)


def validate_archive(path, evidence):
    seen, actual = inspect_archive(path, evidence)
    for key in ('tree_sha256', 'logical_bytes', 'entries'):
        if actual[key] != evidence[key]:
            raise PayloadError('Archive tree differs from inspected source; no destination writes.')
    for key in ('capture_mode', 'consistency', 'omitted_entries', 'changed_entries'):
        if actual.get(key) != evidence.get(key):
            raise PayloadError('Payload capture provenance mismatch.')
    return seen


def inspect_archive(path, evidence):
    if (evidence.get('format') != FORMAT or path.is_symlink() or not path.is_file()
            or path.stat().st_size != evidence['archive_bytes'] or digest_file(path) != evidence['archive_sha256']):
        raise PayloadError('Full payload is missing/truncated/corrupted; no destination writes.')
    seen = {}
    logical = 0
    records = []
    with tarfile.open(path, 'r:') as archive:
        for member in archive:
            name = member.name
            p = PurePosixPath(name)
            if len(seen) >= MAX_ENTRIES:
                raise PayloadError(ERROR_MESSAGES['inventory_limit'])
            if (name in seen or p.is_absolute() or '..' in p.parts
                    or str(p) != name or '\\' in name or member.sparse is not None
                    or not (member.isdir() or member.isfile() or member.issym() or member.islnk() or member.isfifo())):
                raise PayloadError('Unsafe payload member; no destination writes.')
            if name == '.':
                if seen or not member.isdir():
                    raise PayloadError('Invalid payload root.')
            elif any(str(parent) not in seen or not seen[str(parent)].isdir() for parent in p.parents):
                raise PayloadError('Payload parent is absent or not a directory.')
            if member.islnk() and (member.linkname not in seen or not seen[member.linkname].isfile()):
                raise PayloadError('Unsafe hardlink target.')
            for key in ('hermes.mtime_ns', 'hermes.atime_ns'):
                int(member.pax_headers[key])
            attrs = json.loads(member.pax_headers['hermes.xattrs'])
            for key, value in attrs.items():
                if not isinstance(key, str):
                    raise PayloadError('Invalid extended metadata.')
                base64.b64decode(value, validate=True)
            kind = (stat.S_IFDIR if member.isdir() else stat.S_IFLNK if member.issym()
                    else stat.S_IFIFO if member.isfifo() else stat.S_IFREG)
            row = [name, kind | member.mode, member.uid, member.gid,
                   int(member.pax_headers['hermes.mtime_ns']), dict(sorted(attrs.items()))]
            if member.isfile():
                logical += member.size
                h = hashlib.sha256()
                with archive.extractfile(member) as stream:
                    for chunk in iter(lambda: stream.read(1024*1024), b''):
                        h.update(chunk)
                row += ['file', member.size, h.hexdigest()]
            elif member.islnk():
                row += ['hardlink', member.linkname]
            elif member.issym():
                row += ['symlink', member.linkname]
            records.append(row)
            seen[name] = member
    if '.' not in seen:
        raise PayloadError('Invalid payload root.')
    raw = json.dumps(records, ensure_ascii=True, separators=(',', ':')).encode()
    result = {'tree_sha256': hashlib.sha256(raw).hexdigest(), 'logical_bytes': logical, 'entries': len(seen)}
    if 'hermes.capture' in archive.pax_headers:
        report = json.loads(archive.pax_headers['hermes.capture'])
        result.update({k: report[k] for k in ('capture_mode', 'consistency', 'omitted_entries', 'changed_entries')})
    return seen, result


def restore(root, stage, evidence):
    root, stage = Path(root), Path(stage)
    path = stage/PAYLOAD
    members = validate_archive(path, evidence)
    if root.is_symlink() or list(root.iterdir()):
        raise PayloadError('Full restore requires an empty real destination; no overlay.')
    free = os.statvfs(root).f_bavail * os.statvfs(root).f_frsize
    if free < evidence['logical_bytes'] + evidence['entries']*4096:
        raise PayloadError('Insufficient fresh PVC capacity; no extraction started.')
    with tarfile.open(path, 'r:') as archive:
        for member in archive:
            dest = root/member.name
            if member.name == '.':
                continue
            if member.isdir():
                dest.mkdir(mode=0o700)
            elif member.isfile():
                with archive.extractfile(member) as source, open(dest, 'xb') as output:
                    output.writelines(iter(lambda: source.read(1024*1024), b''))
            elif member.issym():
                dest.symlink_to(member.linkname)
            elif member.islnk():
                os.link(root/member.linkname, dest, follow_symlinks=False)
            elif member.isfifo():
                os.mkfifo(dest, 0o600)
    # Children first; directory modes/mtime restored only after writing children.
    for member in reversed(list(members.values())):
        dest = root/member.name
        os.chown(dest, member.uid, member.gid, follow_symlinks=False)
        if not member.issym():
            os.chmod(dest, member.mode, follow_symlinks=False)
        attrs = json.loads(member.pax_headers['hermes.xattrs'])
        for key in os.listxattr(dest, follow_symlinks=False):
            if key not in attrs:
                os.removexattr(dest, key, follow_symlinks=False)
        for key, value in attrs.items():
            data = base64.b64decode(value)
            # Inherited SELinux labels may already match; avoid needless relabel.
            if key not in os.listxattr(dest, follow_symlinks=False) or os.getxattr(dest, key, follow_symlinks=False) != data:
                os.setxattr(dest, key, data, follow_symlinks=False)
        os.utime(dest, ns=(int(member.pax_headers['hermes.atime_ns']), int(member.pax_headers['hermes.mtime_ns'])), follow_symlinks=False)
    actual = scan(root)
    if any(actual[k] != evidence[k] for k in actual):
        raise PayloadError('Full contents/metadata comparison failed; application must stay stopped.')
    # Restore atimes after the independent verification read.
    for member in reversed(list(members.values())):
        dest = root/member.name
        os.utime(dest, ns=(int(member.pax_headers['hermes.atime_ns']), int(member.pax_headers['hermes.mtime_ns'])), follow_symlinks=False)
        if member.isfile() or member.isdir():
            fd = os.open(dest, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    return dict(actual, verified=True)


def main():
    args = sys.argv[1:]
    structured = args[:1] == ['--structured-result']
    if structured:
        args = args[1:]
    try:
        action, root, stage, value = args
        if action == 'estimate':
            result = estimate_home(Path(root), Path(stage), int(value))
        elif action in ('pack', 'pack-online'):
            result = (pack_online if action == 'pack-online' else pack)(Path(root), Path(stage), int(value))
        elif action == 'restore':
            result = restore(Path(root), Path(stage), json.loads(value))
        else:
            raise PayloadError(ERROR_MESSAGES['operation_failed'])
    except BaseException as error:  # noqa: BLE001 -- redact all path/content-bearing failures
        code = 'operation_failed'
        if isinstance(error, PayloadError):
            code = next((key for key, message in ERROR_MESSAGES.items() if str(error) == message), code)
            if str(error) in {'Source changed during inspection; no full capture possible.',
                              'Source changed during capture; retry during a quiet interval or use --offline.'}:
                code = 'source_changed'
        elif isinstance(error, OSError):
            code = {errno.ENOSPC: 'staging_capacity', errno.EDQUOT: 'staging_capacity',
                    errno.EACCES: 'permission', errno.EPERM: 'permission', errno.EIO: 'io_error'}.get(error.errno, code)
        if structured:
            # Successful transport is not successful capture: caller MUST reject.
            print(json.dumps({'payload_error': code}, sort_keys=True))
            return
        print(ERROR_MESSAGES[code], file=sys.stderr)
        sys.exit(1)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
