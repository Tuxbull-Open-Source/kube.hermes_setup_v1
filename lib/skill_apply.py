"""Local live plans, explicit confirmation and independent read-back."""
import fcntl
import hashlib
import json
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path

from maintenance_backup import require_no_restore_lock
from skill_catalog import digest
from skill_live import load_view
from skill_selection import publish
from skill_screen import show


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def companion(config, suffix):
    base = config.stem if config.suffix == '.json' else config.name
    return config.with_name(base + '.skill-' + suffix + '.json')


def read_record(app, path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    app.require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size < 262144,
                'Unsafe skill plan or receipt.')
    data = app.load(path)
    app.require(isinstance(data, dict), 'Invalid skill record.')
    return data


def private(app, config, c):
    parent = config.parent.stat()
    app.require(parent.st_uid == config.stat().st_uid == os.getuid() and stat.S_IMODE(parent.st_mode) == 0o700
                and not any(p.is_symlink() for p in (config, *config.parents))
                and stat.S_IMODE(config.stat().st_mode) == 0o600 and app.validate(app.load(config)) == c,
                'Check configuration ownership, permissions and target.')


@contextmanager
def locked(app, config, c):
    private(app, config, c)
    fd = os.open(config.parent / 'install.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise app.InputError('Installation or maintenance busy.') from None
        private(app, config, c)
        yield


def valid_history(files):
    return isinstance(files, dict) and all(
        re.fullmatch(r'tbo-[a-z0-9]+(?:-[a-z0-9]+)*', name) and
        (row is None or isinstance(row, dict) and 'SKILL.md' in row and all(
            all(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', part) for part in path.split('/'))
            and isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) for path, value in row.items()))
        for name, row in files.items())


def inventory(app, root, config, c):
    state = read_record(app, companion(config, 'state')) or {}

    def prepare(view):
        view.binding = fingerprint([c['context'], c['namespace'], c['installation_id'], view.target[0][0], view.target[2]])
        view.history = state.get('files', {}) if state.get('binding') == view.binding else {}
        app.require(valid_history(view.history), 'Invalid skill history. Check the local receipt.')

    return load_view(app, root, c, prepare)


def record(view):
    return dict(schema=1, target=fingerprint([view.binding, view.target]), actions=view.actions.copy(),
                checks={n: fingerprint([view.states[n], view.local[n], digest(view.entries[n].files)])
                        for n in view.actions})


def restore(view, saved):
    actions = saved.get('actions')
    if not isinstance(actions, dict) or not actions or not actions.keys() <= view.entries.keys():
        return False
    for name, action in actions.items():
        view.toggle(name)
        if action == 'Remove':
            view.toggle(name)
    return saved == record(view)


def manage_live(app, root, config, c):
    private(app, config, c)
    path = companion(config, 'plan')
    previous = read_record(app, path)
    view = inventory(app, root, config, c)
    view.uncertain = bool(previous and previous.get('dispatched'))
    if previous is not None and not restore(view, previous):
        view.actions.clear()
        view.changed = True
    if not show(view):
        return
    if view.staged or (view.uncertain and view.actions):
        print('Plan preserved. Resolve staging and check the previous operation before clearing the plan.')
        return
    with locked(app, config, c):
        app.require(read_record(app, path) == previous, 'Plan changed. Reopen manager.')
        if not view.actions:
            if view.uncertain:
                fresh = inventory(app, root, config, c)
                app.require(not fresh.staged and fresh.target == view.target and fresh.local == view.local,
                            'Inventory changed. Inspect again before clearing.')
                expected = previous.get('expected', {})
                if previous.get('target') == record(fresh)['target'] and valid_history(expected):
                    for name, hashes in expected.items():
                        if name in fresh.local and fresh.local[name] == hashes:
                            fresh.history[name] = hashes
                    publish(companion(config, 'state'), dict(binding=fresh.binding, files=fresh.history))
            path.unlink(missing_ok=True)
            print('No pending live plan.')
            return
        saved = record(view)
        publish(path, saved)
        app.require(read_record(app, path) == saved, 'Cannot verify plan.')
    print('Local plan saved. Run maintenance.sh skill apply to confirm live changes.')


def dispatch(app, c, view):
    payload = {}
    for name, action in view.actions.items():
        files = view.entries[name].files
        payload[name] = dict(known=view.request()[name], before=view.local[name],
                             after=None if action == 'Remove' else digest(files),
                             files=None if action == 'Remove' else {k: v.decode() for k, v in files.items()})
    probe = Path(__file__).with_name('skill_runtime.py').read_text()
    code = probe + '\n' + Path(__file__).with_name('skill_writer.py').read_text()
    result = app.kube(c, 'exec', '-i', 'deployment/gateway', '-c', 'gateway', '--',
                      '/opt/hermes/.venv/bin/python', '-I', '-S', '-B', '-c', code,
                      c['installation_id'], data=json.dumps(dict(batch=payload, catalog=sorted(view.entries))), timeout=60)
    app.require(result.strip() == 'OK', 'No write acknowledgement.')


def apply(app, root, config, c):
    private(app, config, c)
    path = companion(config, 'plan')
    saved = read_record(app, path)
    app.require(saved and not saved.get('dispatched'), 'No reusable plan. Inspect with skill manage first.')
    view = inventory(app, root, config, c)
    app.require(not view.staged, 'Unresolved staging. Check the previous operation first.')
    app.require(restore(view, saved), 'Stale plan. Review target and files in skill manage.')
    print(f"LIVE: {c['context']} / {c['namespace']} / default profile")
    for name, action in sorted(view.actions.items()):
        print(f'{action:10} {name} ({view.states[name]})')
    if view.actions.get('tbo-ansible') == 'Remove':
        print('Enabled bootstrap can recreate tbo-ansible.')
    print('Whole directories change. Local edits may be lost. Check Velero first; no automatic backup.')
    try:
        consent = input('Apply live changes? [y/N] ').strip().lower()
    except EOFError:
        consent = ''
    if consent not in ('y', 'yes'):
        print('Cancelled. Plan retained.')
        return
    with locked(app, config, c):
        app.require_single_layout(c)
        require_no_restore_lock(app, c)
        fresh = inventory(app, root, config, c)
        app.require(not fresh.staged and saved == read_record(app, path) and restore(fresh, saved), 'Changed during review. Replan.')
        expected = {name: None if action == 'Remove' else digest(fresh.entries[name].files)
                    for name, action in fresh.actions.items()}
        publish(path, dict(saved, dispatched=True, expected=expected))
        try:
            dispatch(app, c, fresh)
            after = load_view(app, root, c)
            app.require(not after.staged and after.target == fresh.target, 'Target changed or staging incomplete.')
            fresh.history.update(fresh.baselines)
            for name, action in fresh.actions.items():
                wanted = None if action == 'Remove' else digest(fresh.entries[name].files)
                app.require(after.local[name] == wanted, 'Read-back differs.')
                fresh.history[name] = wanted
            publish(companion(config, 'state'), dict(binding=fresh.binding, files=fresh.history))
            path.unlink()
        except Exception:
            raise app.InputError('Apply incomplete or uncertain. Check skill manage and any .skill-stage-* '
                                 'directories before replanning. No automatic retry or rollback.') from None
    print('Skill files verified. Check discovery in a new session. No restart requested.')
