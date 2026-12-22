"""Private first-install selection. No cluster calls, profile access or live apply."""
import fcntl
import json
import os
import stat
import tempfile
from pathlib import Path

import starter
import starter_copy
from skill_catalog import InitialSelection


def location(config):
    if config.suffix == '.json':
        return config.with_suffix('.skills.json')
    return config.with_name(config.name + '.skills.json')


def read(app, config, c):
    path = location(config)
    app.require(not any(p.is_symlink() for p in (path, *path.parents)), 'Unsafe selection path.')
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    app.require(path.parent.stat().st_uid == os.getuid() and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
                and stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size < 65536,
                'Expected a private, owned skill selection file.')
    data = app.load(path)
    app.require(isinstance(data, dict) and set(data) == {'schema', 'installation_id', 'role', 'skills', 'digest'}
                and type(data['schema']) is int and data['schema'] == 1
                and data['installation_id'] == c['installation_id'] and data['role'] == c.get('starter_role', 'none')
                and isinstance(data['skills'], list) and all(isinstance(n, str) for n in data['skills'])
                and data['skills'] == sorted(set(data['skills'])) and isinstance(data['digest'], str),
                'Invalid or unrelated skill selection. Check the configuration and its companion file.')
    return data


def selected_files(app, root, state):
    files = {path: value for path, value in starter.resolve(root, state.role).items()
             if not path.startswith('skills/')}
    app.require(state.selection <= set(state.entries) - {'tbo-ansible'},
                'Unknown or add-on-owned skill. Review the selection against the intended catalog.')
    for name in sorted(state.selection):
        for path, data in state.entries[name].files.items():
            files[f'skills/{name}/{path}'] = data.decode('utf-8')
    starter_copy.validate_files(files)
    return files


def bundle(app, root, state):
    files = selected_files(app, root, state)
    app.require(len(starter_copy.encode(files)) < 120000, 'Selection too large for first-install delivery.')
    return files


def resolve(app, root, config, c):
    data = read(app, Path(config), c) if config else None
    if data is None:
        return starter.resolve(root, c.get('starter_role', 'none'))
    state = InitialSelection(root, data['role'])
    state.selection = set(data['skills'])
    files = bundle(app, root, state)
    app.require(starter_copy.bundle_digest(files) == data['digest'],
                'Selected files changed. Review and save again before a new install; resume only with original sources.')
    print('First-install skills:', ', '.join(data['skills']) or 'none', flush=True)
    return files


def record_for(app, root, c, state):
    return dict(schema=1, installation_id=c['installation_id'], role=state.role,
                skills=sorted(state.selection), digest=starter_copy.bundle_digest(bundle(app, root, state)))


def publish(path, record):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as tmp:
        stage = Path(tmp.name)
        try:
            json.dump(record, tmp, indent=2, sort_keys=True)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(stage, path)
        finally:
            stage.unlink(missing_ok=True)


def manage(app, root, config, c):
    from skill_screen import show
    parent = config.parent
    app.require(parent.stat().st_uid == config.stat().st_uid == os.getuid()
                and stat.S_IMODE(parent.stat().st_mode) == 0o700,
                'Use your own configuration in a private mode-700 directory.')
    path = location(config)
    previous = read(app, config, c)
    state = InitialSelection(root, c.get('starter_role', 'none'))
    state.namespace = c['namespace']
    state.addon = c.get('ansible_bootstrap', 'disabled')
    if previous is not None:
        state.selection = set(previous['skills'])
        state.changed = starter_copy.bundle_digest(bundle(app, root, state)) != previous['digest']
    if not show(state):
        print('Selection unchanged.')
        return
    files = bundle(app, root, state)
    current = InitialSelection(root, state.role)
    current.selection = state.selection
    app.require(bundle(app, root, current) == files, 'Catalog changed; reopen the manager.')
    record = dict(schema=1, installation_id=c['installation_id'], role=state.role,
                  skills=sorted(state.selection), digest=starter_copy.bundle_digest(files))
    fd = os.open(parent / 'install.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise app.InputError('Installation busy; no selection saved.') from None
        app.require(not config.is_symlink() and app.validate(app.load(config)) == c
                    and read(app, config, c) == previous, 'Configuration or selection changed; reopen the manager.')
        publish(path, record)
        app.require(read(app, config, c) == record, 'Could not verify the saved selection.')
    print(f'Saved {len(state.selection)} skills for first install: {path}')
    print('Existing gateways are not changed.')
