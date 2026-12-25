"""Local live plans, explicit confirmation and independent read-back."""
import base64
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
from skill_locks import dispatch_locks
from skill_selection import publish
from skill_screen import show
from skill_stock import apply_stock, inspect_stock
from skill_transport import gateway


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


def check_size(app, record):
    # Match publish's JSON formatting and read_record's size guard.
    app.require(len(json.dumps(record, indent=2, sort_keys=True)) < 262144,
                'Skill recovery record too large. Review a smaller plan.')


def store_record(app, path, data):
    check_size(app, data)
    publish(path, data)
    app.require(read_record(app, path) == data, 'Cannot verify skill record.')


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


def eligible(view, actions):
    first = next(iter(actions.values()))
    if first in ('Lock', 'Unlock'):
        return all(a == first and view.lock_choice(n) == a for n, a in actions.items())
    if len(actions) > 1 and actions.keys() - view.entries.keys():
        return False
    return all(a in view.choices(n) for n, a in actions.items())


def record(view, actions=None, bulk=None):
    actions = view.actions if actions is None else actions
    if actions and next(iter(actions.values())) in ('Lock', 'Unlock'):
        return dict(schema=2, target=fingerprint([view.binding, view.target]), actions=actions.copy(),
                    bulk=view.bulk_lock if bulk is None else bulk,
                    checks={n: fingerprint([a, view.sources[n], view.lock_ids[n], view.locks[n]])
                            for n, a in actions.items()})
    if len(actions) == 1:
        name, action = next(iter(actions.items()))
        if view.sources.get(name) == 'Stock':
            return dict(schema=2, target=fingerprint([view.binding, view.target]), actions=actions.copy(),
                        stock=fingerprint([name, action, view.states[name], view.lock_ids[name], view.stock[name]]))
    return dict(schema=2, target=fingerprint([view.binding, view.target]), actions=actions.copy(),
                checks={n: fingerprint([action, view.states[n], view.local[n], digest(view.entries[n].files),
                                        view.result(n, action), view.addition_modes.get(n)]) for n, action in actions.items()})


def restore(view, saved):
    actions = saved.get('actions')
    if (saved.get('schema') != 2 or not isinstance(actions, dict) or not actions
            or not eligible(view, actions) or type(saved.get('bulk', False)) is not bool
            or saved != record(view, actions, saved.get('bulk', False))):
        return False
    view.actions = actions.copy()
    view.bulk_lock = saved.get('bulk', False)
    return True


def manage_live(app, root, config, c):
    private(app, config, c)
    path = companion(config, 'plan')
    previous = read_record(app, path)
    if previous is not None and previous.get('schema') != 2:
        print('Obsolete plan. Review the current packages and recreate the plan.')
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
                if ('bulk' not in previous and 'stock' not in previous and
                        previous.get('target') == record(fresh)['target'] and valid_history(expected)):
                    for name, hashes in expected.items():
                        actual = fresh.local.get(name)
                        if name not in fresh.local or name in fresh.excluded:
                            continue
                        if previous.get('schema') == 2 and previous.get('results', {}).get(name) != fingerprint(actual):
                            continue
                        if actual == hashes or (previous.get('actions', {}).get(name) == 'Update'
                                                and previous.get('schema') == 2 and isinstance(actual, dict)
                                                and isinstance(hashes, dict) and hashes.items() <= actual.items()):
                            fresh.history[name] = hashes
                    store_record(app, companion(config, 'state'), dict(binding=fresh.binding, files=fresh.history))
            path.unlink(missing_ok=True)
            print('No pending live plan.')
            return
        app.require(eligible(view, view.actions),
                    'Ineligible skill action. Review the plan.')
        store_record(app, path, record(view))
    print('Local plan saved. Run maintenance.sh skill apply to confirm live changes.')


def dispatch(app, c, view):
    payload = {}
    for name, action in view.actions.items():
        files = view.entries[name].files
        payload[name] = dict(action=action, known=sorted(files), before=view.local[name],
                             addition_modes=view.addition_modes.get(name),
                             after=view.result(name, action), files=None if action == 'Remove' else
                             {k: base64.b64encode(v).decode('ascii') for k, v in files.items()})
    probe = Path(__file__).with_name('skill_runtime.py').read_text()
    code = probe + '\n' + Path(__file__).with_name('skill_writer.py').read_text()
    result = gateway(app, c, code, c['installation_id'],
                     data=json.dumps(dict(batch=payload, catalog=sorted(view.entries))), timeout=60)
    app.require(result.strip() == 'OK', 'No write acknowledgement.')


def apply_locks(app, root, config, c, path, saved, view):
    print('\n'.join(view.lock_preview()))
    bulk_unlock = 'Unlock' in view.actions.values() and (view.bulk_lock or len(view.actions) > 1)
    try:
        answer = input('Type UNLOCK ALL to apply: ' if bulk_unlock else 'Apply Curator changes? [y/N] ').strip()
    except EOFError:
        answer = ''
    if not (answer == 'UNLOCK ALL' if bulk_unlock else answer.lower() in ('y', 'yes')):
        print('Cancelled. Plan retained.')
        return
    with locked(app, config, c):
        app.require_single_layout(c)
        require_no_restore_lock(app, c)
        fresh = inventory(app, root, config, c)
        app.require(not fresh.staged and saved == read_record(app, path) and restore(fresh, saved),
                    'Changed during review. Replan.')
        store_record(app, path, dict(saved, dispatched=True))
        verified = set()
        try:
            result = dispatch_locks(app, c, fresh)
            after = load_view(app, root, c)
            if not after.staged and after.target == fresh.target:
                verified = {n for n, a in fresh.actions.items() if result[n] is True and n in after.explicit_locks
                            and after.lock_ids.get(n) == fresh.lock_ids[n] and after.locks.get(n) is (a == 'Lock')}
        except Exception:
            pass  # Lost acknowledgement or readback: preserve dispatched evidence.
        for n in sorted(fresh.actions):
            print(('Verified: ' if n in verified else 'Failed or unverified: ') + n)
        app.require(verified == fresh.actions.keys(), 'Curator apply incomplete or uncertain. Inspect before replanning.')
        path.unlink()


def apply(app, root, config, c):
    private(app, config, c)
    path = companion(config, 'plan')
    saved = read_record(app, path)
    app.require(saved and not saved.get('dispatched'), 'No reusable plan. Inspect with skill manage first.')
    app.require(saved.get('schema') == 2, 'Obsolete plan. Review and recreate it in skill manage.')
    view = inventory(app, root, config, c)
    app.require(not view.staged, 'Unresolved staging. Check the previous operation first.')
    app.require(restore(view, saved), 'Stale plan. Review target and files in skill manage.')
    print(f"LIVE: {c['context']} / {c['namespace']} / default profile")
    if view.lock_plan:
        return apply_locks(app, root, config, c, path, saved, view)
    for name, action in sorted(view.actions.items()):
        source = 'Stock / running image' if 'stock' in saved else 'TBO / current installer checkout'
        print(f'{action:10} {name} ({view.states[name]}) {source}')
        for label, paths in view.effects(name, action).items():
            print(f'  {label} ({len(paths)}):')
            for item in paths:
                print('    ' + item)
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
        if 'stock' in saved:
            name, action = next(iter(fresh.actions.items()))
            store_record(app, path, dict(saved, dispatched=True))
            try:
                result = apply_stock(app, c, name, action, fresh.stock[name])
                after = load_view(app, root, c)
                app.require(not after.staged and after.target == fresh.target and after.sources.get(name) == 'Stock'
                            and after.locks.get(name) is False and after.lock_ids.get(name) == result['lock_id']
                            and inspect_stock(app, c, name) == result, 'Stock verification failed.')
                path.unlink()
            except Exception:
                raise app.InputError('Stock apply uncertain. Inspect .skill-stage-* and native tracking. '
                                     'No automatic retry or rollback.') from None
            print('Stock files and tracking verified. Check discovery in a new session.')
            return
        expected = {name: None if action == 'Remove' else digest(fresh.entries[name].files)
                    for name, action in fresh.actions.items()}
        results = {name: fingerprint(fresh.result(name, action)) for name, action in fresh.actions.items()}
        # History records the checkout only; retained additions remain local changes.
        state = dict(binding=fresh.binding, files=fresh.history | fresh.baselines | expected)
        check_size(app, state)
        store_record(app, path, dict(saved, dispatched=True, expected=expected, results=results))
        try:
            dispatch(app, c, fresh)
            after = load_view(app, root, c)
            app.require(not after.staged and after.target == fresh.target, 'Target changed or staging incomplete.')
            for name, action in fresh.actions.items():
                app.require(after.local[name] == fresh.result(name, action) and name not in after.excluded
                            and after.entries[name].files == fresh.entries[name].files, 'Read-back differs.')
            store_record(app, companion(config, 'state'), state)
            path.unlink()
        except Exception:
            raise app.InputError('Apply incomplete or uncertain. Check skill manage and any .skill-stage-* '
                                 'directories before replanning. No automatic retry or rollback.') from None
    print('Skill files verified. Check discovery in a new session. No restart requested.')
