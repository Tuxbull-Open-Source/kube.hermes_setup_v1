"""Online pre-import safeguards. No Apply, backup creation or gateway changes."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

import maintenance_backup as backup
import persona_snapshot as ps
import persona_writer as writer
from persona_cli import safe


def _utc(value):
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return stamp.astimezone(timezone.utc) if stamp.tzinfo else None
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def velero_summary(app, c, *, now=None):
    """Advisory only. Use the same ownership, archive and volume evidence as restore."""
    now = now or datetime.now(timezone.utc)
    errors = (app.InputError, OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError)
    try:
        client, storage = backup.discover(app, c)
        points = client.get('backups.velero.io', selector=backup.OWNER + '=' + c['installation_id'])['items']
        if not isinstance(points, list):
            raise ValueError()
    except errors:
        return 'Velero unavailable or inaccessible; recovery evidence and age unknown.'
    best = None
    unknown = False
    for point in points:
        try:
            try:
                backup.owned_backup(app, c, point)
            except app.InputError:
                continue
            meta, status = point['metadata'], point['status']
            labels = meta['annotations']
            if (status['phase'] != 'Completed' or status.get('errors', 0) != 0 or meta.get('deletionTimestamp')
                    or labels.get(backup.PREFIX + 'format') != backup.payload.FORMAT
                    or point['spec']['storageLocation'] != storage):
                continue
            expiry = _utc(status.get('expiration'))
            if not expiry or not meta.get('uid'):
                unknown = True
                continue
            if expiry <= now:
                continue
            stamp = _utc(status.get('startTimestamp') or meta.get('creationTimestamp'))
            if stamp and stamp > now:
                stamp = None
            if best and best[0] and stamp and stamp <= best[0]:
                continue
            volumes = client.get('podvolumebackups.velero.io', selector='velero.io/backup-name=' + meta['name'])['items']
            good, expected, _, failures = backup.volume_evidence(point, volumes)
            if failures or not expected or good != expected:
                unknown = True
                continue
            if not stamp:
                unknown = True
                if best:
                    continue
            mode = labels.get(backup.PREFIX + 'mode')
            consistency = {'online': 'online; WARNING: consistency unverified, writers may be active',
                           'offline': 'offline; writers stopped'}.get(mode, 'mode and consistency unknown')
            best = stamp, f"{safe(meta['name'])}: Completed, {consistency}, expires {expiry.strftime(ps.UTC)}"
        except errors:
            unknown = True
    if not best:
        return 'Velero: evidence or expiry unknown; age unknown.' if unknown else 'Velero: no suitable destination point.'
    stamp, description = best
    age = 'age unknown' if not stamp else f'age {now - stamp}'
    if stamp and now - stamp > timedelta(hours=24):
        age += ' — WARNING: older than 24 hours'
    if unknown and stamp:
        age += '; other evidence incomplete or age unknown'
    return f'Velero {description}, {age}. Restore test: unknown. Completion does not prove recovery.'


def _ask(prompt):
    try:
        return input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return 'cancel'


def _bind(path, before):
    with ps._directory(path.parent) as parent:
        info = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise ps.SnapshotError('Expected a private owner-only snapshot (0600)')
        identity = ps._identity(info)

    def reopen():
        saved = ps.read_snapshot(path, expected=identity)
        if saved != before:
            raise ps.SnapshotError('Pre-import readback mismatch')
        return saved

    return reopen


def _reconstruct(tree, doc):
    expected = writer.records(doc['components'])
    for skill in doc['skills']:
        files = writer.records(skill['files'])
        writer.require('SKILL.md' in files)
        expected.update({f"skills/{skill['path']}/{name}": data for name, data in files.items()})
    with ps._directory(tree) as root:
        for path, data in expected.items():
            parent, _, name = path.rpartition('/')
            with writer.folder(root, parent, create=True) as folder:
                writer.create(folder, name, data)
        actual = {str(p.relative_to(tree)) for p in tree.rglob('*') if not p.is_dir() or p.is_symlink()}
        writer.require(actual == expected.keys())
        for path, data in expected.items():
            writer.require(writer.read(root, path) == data)


def _test(reopen):
    answer = _ask('Test reconstruction in isolation (not gateway startup)? [Y/n] or Q to cancel: ')
    if answer not in ('', 'y', 'yes'):
        return 'Not performed', answer in ('n', 'no')
    while True:
        saved = reopen()  # A bad export never offers Continue.
        with tempfile.TemporaryDirectory(prefix='persona-test-') as tree:
            try:
                _reconstruct(Path(tree), saved)
            except (OSError, ValueError):
                pass
            except KeyboardInterrupt:
                return 'Failed', False
            else:
                return 'Passed', True
        reopen()
        print('WARNING: isolated reconstruction failed. Recovery is unverified.')
        choice = _ask('[R]etry, Enter to cancel, or type CONTINUE to proceed to review: ')
        if choice not in ('r', 'retry'):
            return 'Failed', choice == 'continue'


def protect(app, root, c, before, incoming):
    """Call after Prepare only. Return retained Path or None on cancel. Caller still confirms Apply."""
    try:
        ps.validate_snapshot(incoming)
        status = ps.summary(before)
        if before['namespace'] != c['namespace'] or status['blocked']:
            raise ps.SnapshotError('Wrong destination or incomplete capture; check SKILL.md, sizes and read errors')
        print(ps.WARNING, flush=True)
        path = ps.write_snapshot(before, root=root, pre_import=True)
        reopen = _bind(path, before)
        saved = reopen()
        print('Retained Setup pre-import snapshot:', safe(path))
        print('Online capture, not an atomic backup. Recovery cannot remove new packages or restore exclusions.')
        for skill in saved['skills']:
            for item in skill['omissions']:
                print(f"Omitted: {skill['path']}/{item['path']} ({item['reason']})")
        result, proceed = _test(reopen)
        reopen()
        record = dict(result=result, sha256=hashlib.sha256(ps.encode_snapshot(saved)).hexdigest())
        ps._publish(path.with_suffix('.json.test'), json.dumps(record).encode(), store=True)
        print('Isolated reconstruction:', result)
        if not proceed:
            return None
        print('Consider an offline Velero backup before overwriting data. No automatic backup.')
        print(velero_summary(app, c))
        reopen()
        return path
    except ps.SnapshotError as error:
        raise app.InputError(f'Pre-import validation failed: {error}. Review the capture and retry.') from None
    except OSError as error:
        raise app.InputError(f'Pre-import storage failure (errno {error.errno}). Check Setup permissions, '
                             'free space and readback, then retry.') from None
