"""Private controller-side evidence, not a backup or permission to resume writes."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat

import persona_snapshot as ps
import skill_apply


def location(config):
    return config.with_name(config.stem + '.persona-operation.json')


def _read(path, limit):
    with ps._directory(path.parent) as parent:
        fd = os.open(path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > limit):
                raise ps.SnapshotError('Unsafe persona operation record')
            value = stream.read(limit + 1)
            if len(value) != info.st_size or ps._identity(info) != ps._identity(os.fstat(fd)):
                raise ps.SnapshotError('Persona record changed')
            result = json.loads(value, object_pairs_hook=ps._unique)
            if not isinstance(result, dict):
                raise ps.SnapshotError('Invalid persona record')
            return result


def _digest(doc):
    return hashlib.sha256(ps.encode_snapshot(doc)).hexdigest()


def bind(app, dest, before):
    dest = Path(dest).absolute()
    info = dest.lstat()
    key = ps._identity(info)
    app.require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600 and
                ps.read_snapshot(dest, expected=key) == before, 'Retained snapshot changed. Stop and review.')
    result = _read(dest.with_suffix('.json.test'), 512)
    app.require(result.get('sha256') == _digest(before) and result.get('result') in ('Passed', 'Failed', 'Not performed'),
                'Reconstruction record does not match the pre-import snapshot.')
    return dict(snapshot_path=str(dest), snapshot_identity=list(key), snapshot_sha256=result['sha256'], test=result['result'])


def _changes(request):
    def selected(doc):
        files = {f['path']: f['sha256'] for f in doc['components'] if f['path'] in request['components']}
        for skill in doc['skills']:
            if skill['path'] in request['skills']:
                for item in skill['files']:
                    files['skills/' + skill['path'] + '/' + item['path']] = item['sha256']
        return files
    old, new = selected(request['before']), selected(request['incoming'])
    return {path: {'old': old.get(path), 'new': value} for path, value in new.items() if old.get(path) != value}


def prepare(app, request, dest):
    request['operation_id'] = secrets.token_hex(16)
    request['recovery'] = bind(app, dest, request['before'])


@contextmanager
def operation(app, path, c, target, request):
    """Called under the installer lock. Keep evidence on any ambiguous outcome."""
    proof = request['recovery']
    app.require(bind(app, proof['snapshot_path'], request['before']) == proof, 'Recovery evidence changed.')
    journal = dict(proof, operation_id=request['operation_id'], installation_id=c['installation_id'],
                   namespace=c['namespace'], context=c['context'], target=list(target), replicas=1,
                   phase='apply-pending-verification', changes=_changes(request),
                   activation=bool(request['activation']), metadata=bool(request['skills'] or request.get('handover')))
    storage = location(path.absolute())
    data = json.dumps(journal, sort_keys=True).encode()
    app.require(len(data) <= ps.MAX_BYTES, 'Recovery evidence exceeds size limit.')
    # Protect the recovery file even if another manager uses a different config.
    pin = Path(proof['snapshot_path']).with_suffix('.json.active')
    with ps._directory(pin.parent) as parent:
        fcntl.flock(parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
        app.require(bind(app, proof['snapshot_path'], request['before']) == proof, 'Recovery snapshot changed.')
        ps._publish(pin, json.dumps({'operation_id': request['operation_id']}).encode(), store=True)
        ps._publish(storage, data, store=True)
    app.require(_read(storage, ps.MAX_BYTES) == journal, 'Could not verify local operation journal.')
    yield
    app.require(_read(storage, ps.MAX_BYTES) == journal, 'Operation journal changed; manual review required.')
    with ps._directory(storage.parent) as parent:
        os.unlink(storage.name, dir_fd=parent)
        os.fsync(parent)
    with ps._directory(pin.parent) as parent:
        fcntl.flock(parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
        app.require(_read(pin, 512) == {'operation_id': request['operation_id']}, 'Recovery binding changed.')
        os.unlink(pin.name, dir_fd=parent)
        os.fsync(parent)


def pending(app, path):
    try:
        return _read(location(path.absolute()), ps.MAX_BYTES)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):
        raise app.InputError('Unreadable persona operation journal. Inspect protected state before proceeding.') from None


def reconcile(app, root, path, c, doc, journal):
    """Never enter the ordinary capture/import path with an unresolved operation."""
    with skill_apply.locked(app, path, c):
        app.require(journal == pending(app, path) and journal.get('installation_id') == c['installation_id']
                    and journal.get('namespace') == c['namespace'] and journal.get('context') == c['context'],
                    'Unresolved persona operation belongs to a different target or has changed.')
        dest = Path(journal['snapshot_path'])
        app.require(dest.parent == ps.stores(root)['Setup'] and dest.name.endswith('-pre-import.json'),
                    'Unexpected recovery snapshot location.')
        app.require(_digest(doc) == journal['snapshot_sha256'],
                    'Interrupted import. Inspect the gateway and select the retained setup snapshot: ' + dest.name)
        app.require(all(journal.get(k) == v for k, v in bind(app, dest, doc).items()),
                    'Recovery evidence no longer matches the original snapshot.')
        print('Interrupted import; no automatic retry. Isolated reconstruction:', journal['test'])
        from persona_recover import recover
        return recover(app, root, path, c, doc, journal)
