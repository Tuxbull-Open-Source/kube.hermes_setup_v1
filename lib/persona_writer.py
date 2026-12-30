"""Standalone Linux writer. Caller validates snapshots and confirms an offline plan.

A durable marker binds the pre-import document (exported UTF-8 digest) to the
operation. Never resume or roll back automatically: an interrupted exchange can
leave any prefix installed. Keep the gateway stopped until reconciled.

Pass full skill paths in skills (content) and activation (explicit boolean
goals, including every changed preference). The standalone -I -S -B helper
checks the default file-backed home only. OK verifies offline settings, not
runtime usability: the caller must recapture selected status after restart.
Exit 0 prints OK or NOT_STARTED (verified preflight refusal, no persona
publication). Silent exit 1 is indeterminate; leave the gateway stopped.
"""
from contextlib import contextmanager, ExitStack, redirect_stdout, redirect_stderr
from datetime import datetime, timezone
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

MARKER = '.persona-import.json'
LIMIT = 4 << 20
COMPONENTS = {'SOUL.md': None, 'memories/USER.md': ('user_char_limit', 1375),
              'memories/MEMORY.md': ('memory_char_limit', 2200)}


class ValidationError(ValueError):
    pass


def require(ok):
    if not ok:
        raise ValidationError('Unsafe, unsupported or changed persona transaction')


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


@contextmanager
def folder(root, path, create=False):
    with ExitStack() as stack:
        for part in path.split('/') if path else ():
            require(part not in ('', '.', '..'))
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=root)
                    os.fsync(root)
                except FileExistsError:
                    pass
            root = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root)
            stack.callback(os.close, root)
        yield root


def read(root, path, limit=LIMIT):
    parent, _, name = path.rpartition('/')
    try:
        with folder(root, parent) as fd:
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= limit)
            raw = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(raw, 'rb') as stream:
                data = stream.read(limit + 1)
                require(os.path.samestat(info, os.fstat(raw)) and len(data) == info.st_size)
                return data
    except FileNotFoundError:
        return None


def create(fd, name, data):
    raw = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    with os.fdopen(raw, 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(raw)
    os.fsync(fd)
    require(read(fd, name) == data)


def records(items):
    result = {}
    for item in items:
        data = item['text'].encode()
        require(len(data) == item['size'] <= LIMIT and hashlib.sha256(data).hexdigest() == item['sha256'])
        require(item['path'] not in result)
        result[item['path']] = data
    return result


def components(root, request):
    old, new = (records(request[key]['components']) for key in ('before', 'incoming'))
    plan = {}
    for path in request['components']:
        require(path in COMPONENTS and path in new and path not in plan)
        if COMPONENTS[path]:
            key, default = COMPONENTS[path]
            config = read(root, 'config.yaml', 524288)
            if config:
                import yaml
                default = yaml.safe_load(config).get('memory', {}).get(key, default)
            reviewed = (request['before'].get('capabilities') or {}).get(key, default)
            require(type(default) is int and reviewed == default and len(new[path].decode()) <= default)
        plan[path] = old.get(path), new[path]
    if request.get('handover') is not None:
        data = request['handover'].encode()
        require(len(data) <= LIMIT)
        plan['PERSONA_HANDOVER.md'] = None, data
    return plan


def publish(stage, slot, dest, name, old, new):
    # NOREPLACE for new files, EXCHANGE for reviewed replacements. Verify the
    # displaced bytes before removing them; never unlink an unexpected file.
    require(read(dest, name) == old and read(stage, slot) == new)
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    require(rename(stage, slot.encode(), dest, name.encode(), 1 if old is None else 2) == 0)
    os.fsync(dest)
    os.fsync(stage)
    require(read(dest, name) == new and read(stage, slot) == old)
    if old is not None:
        os.unlink(slot, dir_fd=stage)


def commit(root, installation_id, request, changes, check):
    scratch = '.skill-stage-persona-' + os.urandom(16).hex()
    # Match persona_snapshot.encode_snapshot exactly, including order and final LF.
    before = (json.dumps(request['before'], ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    previous = {p: None if old is None else hashlib.sha256(old).hexdigest() for p, (old, _) in changes.items()}
    intended = {p: hashlib.sha256(new).hexdigest() for p, (_, new) in changes.items()}
    recovery = dict(installation_id=installation_id, stage=scratch, operation_id=request.get('operation_id'),
                    before_sha256=hashlib.sha256(before).hexdigest(), paths=list(changes),
                    previous_sha256=previous, intended_sha256=intended)
    if 'config.yaml' in changes:
        recovery.update(config_before_sha256=previous['config.yaml'], config_after_sha256=intended['config.yaml'])
    marker = json.dumps(recovery).encode()
    os.mkdir(scratch, 0o700, dir_fd=root)
    publishing = False
    with folder(root, scratch) as stage:
        try:
            for i, (_, new) in enumerate(changes.values()):
                create(stage, str(i), new)
            check()
            create(root, MARKER, marker)
            publishing = True
            for i, (path, (old, new)) in enumerate(changes.items()):
                parent, _, name = path.rpartition('/')
                with folder(root, parent, True) as dest:
                    publish(stage, str(i), dest, name, old, new)
            check(finished=True)
        finally:
            for i, (_, new) in enumerate(changes.values()):
                staged = read(stage, str(i))
                if staged is not None and (not publishing or staged == new):
                    os.unlink(str(i), dir_fd=stage)
            os.rmdir(scratch, dir_fd=root)
    require(read(root, MARKER) == marker)
    os.unlink(MARKER, dir_fd=root)
    os.fsync(root)


def offline(event, args):
    # Defense in depth for the pinned Python implementation; not a sandbox.
    if event.startswith(('socket.', 'subprocess.')) or event in ('os.system', 'os.exec', 'os.posix_spawn'):
        raise PermissionError('Offline helper')


def managed_policy(scope):
    # Only the installer's read-only ConfigMap can supply managed settings.
    # Kubernetes projects config.yaml through ..data; resolve beneath the
    # mount and reopen each real component without following further links.
    directory = scope.get_managed_dir()
    expected = Path('/opt/webapp-policy')
    override = os.environ.get('HERMES_MANAGED_DIR')
    if directory is None:
        require(override != str(expected))
        return {}
    require(directory == expected and override == str(expected) and directory.resolve() == directory)
    with folder_fd(directory) as fd:
        require(os.fstatvfs(fd).f_flag & os.ST_RDONLY and '.env' not in os.listdir(fd))
        path = (directory / 'config.yaml').resolve(strict=True)
        require(path.is_relative_to(directory))
        data = read(fd, str(path.relative_to(directory)), 524288)
        require(data is not None)
    settings = raw_settings(data)
    require(settings.keys() <= {'webapp', 'dashboard', 'terminal', 'plugins', 'skills'})
    require(all(isinstance(value, dict) for value in settings.values()))
    section = settings.get('skills', {})
    require(set(section) == {'write_approval'} and type(section['write_approval']) is bool)
    return settings


# Verify one coherent implementation, never a per-file union. The image is
# trusted separately; these pins qualify the native read/write contract.
_COMMON_MODULES = {
    'hermes_cli/managed_scope.py': 'b4aa0e8d38f71cf6a02500f991d017e4b9a0afe3e95b64e834b96c6bcedceaee',
    'hermes_constants.py': 'f3ba08baaca60aa0ad28afb6248ea91a3b6ccb8420b054ffa8e41f17093faa67',
    'hermes_cli/config_backend.py': '572300e6f5da4aaf85b6ba99e9a76168b44f2806a799e1d219e247775442e45d',
    'hermes_cli/observability/shared_metrics_disabled.py': '6d8660f00d7b829414d0c20d8f8ec4edf56d4cc6ce50417638150ea5b645d795',
    'hermes_cli/config_backend_selection.py': '85dfee076e898c9266ebc92656d2dc51f8fdd49d95f51bb20148a9805a49bb80',
}
_NATIVE_MODULES = {
    '1.0.8': {  # NousResearch/hermes-agent a6a705983d77be85fa50121eb5f7768f4f6c321d
        **_COMMON_MODULES,
        'agent/skill_utils.py': '069e9b7031181ddd160b3beec70f032299b08173ef0a6bbf1c9ac94ede6b7320',
        'hermes_cli/config.py': '66571b0ebbc77c5e4deaa81219f5cd03897b3a431f4d2aab136abd2f6036f6e2',
        'hermes_cli/env_loader.py': '945811b95b923fca5a7710b3fac9250fdb5b5fea1c59e65ed63a9cce44857298',
        'hermes_cli/skills_config.py': '1ae57ae896fc5d276919b870a37d436e4b593ff1a19c059f7c07931a7af8c072',
        'hermes_cli/profiles_run_elsewhere.py': 'bec7a11b648daa70ea2a58361586807ab554585627b1585060577869f1592244',
        'hermes_cli/config_defaults.py': 'a7d9f26a56fc7ac770f0e8ae7ea0f7597907f8d2bd4df88f2492e24d7a92381f',
        'hermes_cli/config_worker_save.py': 'bc5f5b7c0b7b675da8d66e1c30b048c8ad58e55c3e620e6884d0b0e079273d64',
        'hermes_cli/config_effective.py': 'ff084d3bd9ec3f409559808ab0acf48f4bdbfa2248988cf2035c61556bdb06f0',
    },
    '1.1.1': {  # NousResearch/hermes-agent 4f19896848cf7d09d934ec99c12f1c2e6c7de6ec
        **_COMMON_MODULES,
        'agent/skill_utils.py': 'eba1dc5ffce18af748f68a68bec2b7f04ba704af6e6312b59cbf98ec307bfb6b',
        'hermes_cli/config.py': 'f078ef880c99db5cbce12baed191a7e683a16940000d92204fc510213a859088',
        'hermes_cli/env_loader.py': '59904c516cea8d486d723c5633a73e36350463455d0da11fc8728e9b4abd43ea',
        'hermes_cli/skills_config.py': '5c9f3607200a3f5bf049b7237b5fd7745705ea91e39d44c398e184d7bf651be9',
        'hermes_cli/profiles_run_elsewhere.py': 'a8302e79b636adf8aacacc12cd4184babb5e1c90b1a08201d12e88ce603ba3fb',
        'hermes_cli/config_defaults.py': '47a25727e7e6c47f6b6ac8fedd5e58890ad16bb09e481b756fd50773d0e62df5',
        'hermes_cli/config_worker_save.py': '1b3c0f24010dec866b4750e481d26b5d5867f6269d8cfed8218c136964d2e050',
        'hermes_cli/config_effective.py': 'ff084d3bd9ec3f409559808ab0acf48f4bdbfa2248988cf2035c61556bdb06f0',
    },
    '1.1.2': {  # NousResearch/hermes-agent d8778557d325ba4ad5c7da02ec9717c7e7b72e66
        **_COMMON_MODULES,
        'agent/skill_utils.py': 'b13a21c16a730f8d6dcd6515a94bb5621f88139419c2f5ccd019f84b7c13fef9',
        'hermes_cli/config.py': '60bf742b9b53b7861a2d2215744e5a630ce5bd80271ca8b0e92a3ea8290d7472',
        'hermes_cli/env_loader.py': '071f2f583dafa783390ceda6eff0c6c36533f2cd7a452847ed8963009151221a',
        'hermes_cli/skills_config.py': '5c9f3607200a3f5bf049b7237b5fd7745705ea91e39d44c398e184d7bf651be9',
        'hermes_cli/profiles_run_elsewhere.py': 'a8302e79b636adf8aacacc12cd4184babb5e1c90b1a08201d12e88ce603ba3fb',
        'hermes_cli/config_defaults.py': '31b1d40f627ec914702a3f623ab2df3cc5697fc0b655c26c21cbcc04caef4c6c',
        'hermes_cli/config_worker_save.py': '1b3c0f24010dec866b4750e481d26b5d5867f6269d8cfed8218c136964d2e050',
        'hermes_cli/config_effective.py': 'b3fa3695361034e18f6fd7658f9c876cfa68a9df70847907904d0f85e2864c23',
    },
}


def qualify_modules():
    require(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode)
    try:
        observed = {path: hashlib.sha256((Path('/opt/hermes') / path).read_bytes()).hexdigest()
                    for path in _NATIVE_MODULES['1.0.8']}
    except FileNotFoundError as exc:
        raise ValidationError('Missing native Hermes module') from exc
    require(observed in _NATIVE_MODULES.values())
    return observed


def qualify(root, home):
    require(home.resolve() == home and os.path.samestat(home.stat(), os.fstat(root)))
    require(not any(os.environ.get(key) for key in ('HERMES_PLATFORM', 'HERMES_SESSION_PLATFORM',
                                                     'PYTEST_CURRENT_TEST')))
    require((read(root, 'active_profile', 256) or b'').strip() in (b'', b'default'))
    require(read(root, '.managed', 256) is None)
    # Backend bootstrap reads these files even on a nominally raw read. Reject
    # links and non-file backends before importing config or opening a socket.
    for name in ('.env', '.op.env'):
        read(root, name, 524288)
    from hermes_cli.env_loader import _bootstrap_env
    from hermes_cli.profiles_run_elsewhere import run_elsewhere_for_home
    from hermes_constants import get_hermes_home, profile_layout_name
    require(get_hermes_home() == home and profile_layout_name(home) is None)
    require(run_elsewhere_for_home(home) is None)
    # Same read-only deployment resolution as selected_config_backend_name,
    # without publishing credentials or booting the selected backend.
    from hermes_cli import managed_scope
    managed = managed_policy(managed_scope)
    env = _bootstrap_env(home)
    require(env.get('HERMES_MANAGED_DIR') == os.environ.get('HERMES_MANAGED_DIR'))
    require(env.get('HERMES_CONFIG_BACKEND', 'file') == 'file')
    require(env.get('HERMES_PROFILE', '') in ('', 'default') and env.get('HERMES_HOME') == str(home))
    require(not any(env.get(k) for k in ('HERMES_MANAGED', 'HERMES_PLATFORM', 'HERMES_SESSION_PLATFORM')))
    from hermes_cli import config
    require(config.get_config_path() == home / 'config.yaml' and not config.is_managed())
    require(json.dumps(managed_scope.load_managed_config(strict=True), sort_keys=True, allow_nan=False) ==
            json.dumps(managed, sort_keys=True, allow_nan=False))


def raw_settings(raw):
    import yaml

    class Strict(yaml.SafeLoader):
        def compose_node(self, parent, index):
            require(not self.check_event(yaml.AliasEvent))
            return super().compose_node(parent, index)

        def construct_mapping(self, node, deep=False):
            mapping = super().construct_mapping(node, deep)
            require(len(mapping) == len(node.value) and all(isinstance(k, str) for k in mapping))
            return mapping

    obj = yaml.load(raw, Loader=Strict) if raw is not None else {}
    require(isinstance(obj, dict) and isinstance(obj.get('skills', {}), dict))
    return obj


def name_set(values):
    require(isinstance(values, list) and all(isinstance(v, str) and v and v == v.strip() for v in values))
    require(len(set(values)) == len(values))
    return set(values)


def disabled_names():
    require(__name__ == '__main__')
    from agent.skill_utils import get_disabled_skill_names
    from hermes_cli.config import read_user_config_raw
    from hermes_cli.skills_config import get_disabled_skills
    result = get_disabled_skill_names()
    require(result == get_disabled_skills(read_user_config_raw()))
    return result


def native_candidate(home, policy, disabled):
    # save_disabled_skills calls save_config, which initializes a home, takes
    # locks and can make backups. Never run the setter on the mounted profile.
    require(__name__ == '__main__')
    from hermes_constants import set_hermes_home_override, reset_hermes_home_override
    from hermes_cli.config import get_config_path, read_user_config_raw
    from hermes_cli.skills_config import save_disabled_skills
    with tempfile.TemporaryDirectory(dir=home, prefix='.skill-stage-native-') as scratch:
        with folder_fd(scratch) as stage:
            if policy is not None:
                create(stage, 'config.yaml', policy)
            token = set_hermes_home_override(scratch)
            try:
                require(get_config_path() == Path(scratch) / 'config.yaml')
                save_disabled_skills(read_user_config_raw(), disabled)
                result = read(stage, 'config.yaml', 524288)
                require(result and disabled_names() == disabled)
                return result
            finally:
                reset_hermes_home_override(token)


@contextmanager
def folder_fd(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        yield fd
    finally:
        os.close(fd)


def preferences(root, home, policy, targets, old, new, activation, plan):
    settings = raw_settings(policy)
    if __name__ == '__main__':
        qualify(root, home)
        from hermes_cli.config_defaults import DEFAULT_CONFIG
        version = settings.get('_config_version', 0)
        require(type(version) is int and 0 <= version <= DEFAULT_CONFIG['_config_version'])
    section = settings.get('skills', {})
    # The offline inventory cannot exclude aliases in other discovery tiers.
    require(not any(section.get(k) for k in ('external_dirs', 'create_dir', 'trusted_project_dirs')))
    before = disabled_names()
    require(isinstance(before, (set, frozenset)) and name_set(section.get('disabled', [])) == before)
    platforms = section.get('platform_disabled', {})
    require(isinstance(platforms, dict))
    restricted = set().union(*(name_set(v) for v in platforms.values()))
    after = set(before)
    for path in targets:
        name = safe(path)
        enabled = new[path]['enabled']
        require(type(enabled) is bool and activation.get(path, enabled) is enabled)
        require(enabled or name != 'hermes-agent')
        require(not enabled or restricted.isdisjoint({name, path}))
        current = before.isdisjoint({name, path})
        require(path not in old or old[path]['enabled'] is current)
        if current != enabled or (not enabled and name not in before):
            require(path in activation)
            if enabled:
                after.difference_update({name, path})
            else:
                after.add(name)
    if after != before:
        candidate = native_candidate(home, policy, after)
        # A native save can migrate unrelated keys or strip defaults. Compare
        # typed raw documents (not expanded values or Python True == 1).
        settings.setdefault('skills', {})['disabled'] = sorted(after)
        require(json.dumps(raw_settings(candidate), sort_keys=True, allow_nan=False) ==
                json.dumps(settings, sort_keys=True, allow_nan=False))
        plan['config.yaml'] = policy, candidate
    return before, after


def safe(path):
    require(path.isprintable() and '\\' not in path and ':' not in path)
    parts = path.split('/')
    require(len(parts) <= 32 and all(p and not p.startswith('.') for p in parts))
    return parts[-1]


def inventory(fd, prefix='', omissions=None):
    # Stop at package roots during identity discovery; in package mode walk
    # all files except explicitly omitted subtrees. Never follow links.
    require(prefix.count('/') <= 32)
    names = os.listdir(fd)
    if omissions is None and 'SKILL.md' in names:
        yield prefix[:-1]
        return
    for name in names:
        path = prefix + name
        if omissions is None and name.startswith('.'):
            continue
        if omissions is not None and path in omissions:
            yield path
            continue
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            with folder(fd, name) as sub:
                yield from inventory(sub, path + '/', omissions)
        elif omissions is not None:
            yield path


def package_files(package):
    files = records(package['files'])
    require('SKILL.md' in files)
    for path in files:
        safe(path)
        require(not path.endswith('/SKILL.md'))
    omitted = {item['path'] for item in package['omissions']}
    require(all(item['reason'] not in ('read_error', 'too_large') for item in package['omissions']))
    return files, omitted


def check_stats(record, stats):
    # Compare only the portable evidence; preserve local management fields.
    for event, past in (('use', 'used'), ('view', 'viewed'), ('patch', 'patched')):
        count, last = event + '_count', 'last_' + past
        require(record.get(count) == stats.get(count))
        stamp = record.get(last + '_at')
        if stamp is not None:
            instant = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
            require(instant.tzinfo is not None)
            stamp = instant.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        require(stamp == stats.get(last))


def check_identities(store, installed, targets, names, plan):
    # Hermes indexes a 4000-character preview and resolves full documents.
    # Do not let a basename preference affect another package's declared name.
    from agent.skill_utils import parse_frontmatter
    require(all(len(n) <= 64 and n.strip() == n for n in names))
    for path in installed | targets:
        relative = path + '/SKILL.md'
        bodies = (plan['skills/' + relative] if path in targets else (read(store, relative),))
        for body in set(bodies) - {None}:
            text = body.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
            base = path.split('/')[-1]
            for content in (text[:4000], text):
                meta, _ = parse_frontmatter(content)
                declared = meta.get('name', base)
                require(isinstance(declared, str))
                if path in targets:
                    require(declared == base)
                else:
                    require(declared[:64] not in names and declared not in targets)


def skills(root, stack, request, plan, home, policy):
    selected = set(request['skills'])
    activation = request['activation']
    targets = selected | activation.keys()
    require(len(selected) == len(request['skills']))
    names = {safe(path) for path in targets}
    require(len(names) == len(targets))
    old, new = ({s['path']: s for s in request[key]['skills']} for key in ('before', 'incoming'))
    require(targets <= new.keys() and targets - selected <= old.keys())
    initial, desired = preferences(root, home, policy, targets, old, new, activation, plan)
    store = stack.enter_context(folder(root, 'skills', True))
    # Activation alone does not write history. Honor any existing flock but
    # do not leave a new sidecar in an otherwise untouched package store.
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        lock = os.open('.usage.json.lock', flags | (os.O_CREAT if selected else 0), 0o600, dir_fd=store)
    except FileNotFoundError:
        require(not selected)
        info = None
    else:
        stack.callback(os.close, lock)
        info = os.fstat(lock)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    raw = read(store, '.usage.json', 2097152)
    ledger = {} if raw is None else json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique)
    require(isinstance(ledger, dict))
    manifest = read(store, '.bundled_manifest', 262144)
    registry = read(store, '.hub/lock.json', 2097152)
    stock = {line.partition(':')[0].strip() for line in (manifest or b'').decode('utf-8-sig').splitlines()}
    hubs = {} if registry is None else json.loads(registry, object_pairs_hook=unique)['installed']
    require(isinstance(hubs, dict) and not names.intersection(hubs))
    for hub in hubs.values():
        registered = hub['install_path']
        require(safe(registered) not in names and not any(
            registered.startswith(t + '/') or t.startswith(registered + '/') for t in targets))
    reset = False
    expected = {}
    resulting = {}
    for path in sorted(targets):
        name = safe(path)
        record = ledger.get(name, {})
        require(isinstance(record, dict) and record.get('locked', False) is False)
        prior = old.get(path)
        require(not prior or (prior['source'] == new[path]['source'] != 'Hub'
                              and prior.get('locked', False) is False))
        require((name in stock) == bool(prior and prior['source'] == 'Stock'))
        require(new[path]['source'] != 'Stock' or name in stock)
        before, omitted = package_files(prior) if prior else ({}, set())
        after, _ = package_files(new[path])
        # Activation alone must not add or replace any file. Local extras stay in the plan.
        require(path in selected or after.items() <= before.items())
        expected[path] = before.keys() | omitted
        resulting[path] = expected[path] | after.keys()
        require(not any(f == o or f.startswith(o + '/') or o.startswith(f + '/')
                        for f in after for o in omitted))
        changed = False
        for relative in sorted(before.keys() | after.keys()):
            dest = 'skills/' + path + '/' + relative
            pair = before.get(relative), after.get(relative, before.get(relative))
            changed |= pair[0] != pair[1]
            plan[dest] = pair
        if changed:
            require(path in selected)
            if prior and prior.get('stats') is not None:
                check_stats(record, prior['stats'])
            record.update(use_count=0, view_count=0, patch_count=0, last_used_at=None,
                          last_viewed_at=None, last_patched_at=None)
            ledger[name] = record
            reset = True
    if reset:
        data = (json.dumps(ledger, ensure_ascii=False, allow_nan=False) + '\n').encode()
        require(len(data) <= 2097152)
        plan['skills/.usage.json'] = raw, data

    def check(finished):
        with folder(root, 'skills') as actual:
            require(os.path.samestat(os.fstat(store), os.fstat(actual)))
        require(read(store, '.usage.json') == (data if finished and reset else raw))
        require(read(store, '.bundled_manifest') == manifest and read(store, '.hub/lock.json') == registry)
        if info is None:
            require('.usage.json.lock' not in os.listdir(store))
        else:
            require(os.path.samestat(info, os.stat('.usage.json.lock', dir_fd=store, follow_symlinks=False)))
        if __name__ == '__main__':
            qualify(root, home)
        disabled = disabled_names()
        require(disabled == (desired if finished else initial))
        installed = set(inventory(store))
        if __name__ == '__main__':
            check_identities(store, installed, targets, names, plan)
        for path in targets:
            name = safe(path)
            require(new[path]['enabled'] == desired.isdisjoint({name, path}))
            require((path in installed) == (finished or path in old))
            require(not any(p != path and (p.split('/')[-1] == name or path.startswith(p + '/'))
                            for p in installed))
            if finished or path in old:
                with folder(store, path) as current:
                    omitted = {o['path'] for o in old[path]['omissions']} if path in old else set()
                    files = resulting[path] if finished else expected[path]
                    require(set(inventory(current, omissions=omitted)) == files)
            else:
                parent, _, leaf = path.rpartition('/')
                try:
                    with folder(store, parent) as current:
                        os.stat(leaf, dir_fd=current, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                require(False)
    return check


def prepare(root, stack, home, installation_id, request):
    native = request['skills'] or request['activation']
    modules = qualify_modules() if native else None
    operation = request.get('operation_id')
    require(operation is None or (isinstance(operation, str) and re.fullmatch('[a-f0-9]{32}', operation)))
    for key in ('before', 'incoming'):
        require(request[key]['format'] == 'hermes-persona' and request[key]['schema'] == 1)
    policy = read(root, 'config.yaml', 524288)
    plan = components(root, request)
    verify = skills(root, stack, request, plan, home, policy) if native else None

    def check(finished=False):
        if modules is not None:
            require(qualify_modules() == modules)
        require(read(root, '.hermes-setup-id', 64) == installation_id.encode())
        if 'config.yaml' not in plan:
            require(read(root, 'config.yaml', 524288) == policy)
        for path, (old, new) in plan.items():
            require(read(root, path) == (new if finished else old))
        if verify:
            verify(finished)

    check()
    changes = {path: pair for path, pair in plan.items() if pair[0] != pair[1]}
    if changes:
        space = os.fstatvfs(root)
        needed = sum(len(new) + space.f_frsize for _, new in changes.values())
        require(space.f_bavail * space.f_frsize >= needed + 1048576)
    return changes, check


def apply(home, installation_id, request):
    home = Path(home)
    with ExitStack() as stack:
        root = stack.enter_context(folder_fd(home))
        fcntl.flock(root, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def clean_identity():
            require(home.resolve() == home and os.path.samestat(home.stat(), os.fstat(root)))
            require(installation_id and read(root, '.hermes-setup-id', 64) == installation_id.encode())
            require(not any(n == MARKER or n.startswith('.skill-stage-') for n in os.listdir(root)))

        clean_identity()
        try:
            changes, check = prepare(root, stack, home, installation_id, request)
        except ValidationError:
            if __name__ != '__main__':
                raise
            # Only explicit validation failures under the original lock qualify.
            # Never infer a clean abort from marker absence after commit starts.
            clean_identity()
            return 'NOT_STARTED'
        if changes:
            commit(root, installation_id, request, changes, check)
        return 'OK'


if __name__ == '__main__':
    try:
        with redirect_stdout(None), redirect_stderr(None):
            require(os.geteuid() == 10000 and len(sys.argv) == 2)
            sys.addaudithook(offline)
            os.umask(0o077)
            require(os.environ.setdefault('HERMES_HOME', '/opt/data') == '/opt/data')
            require(os.environ.get('HERMES_PROFILE', '') in ('', 'default'))
            sys.path.extend(['/opt/hermes', '/opt/hermes/.venv/lib/python%d.%d/site-packages' % sys.version_info[:2]])
            data = sys.stdin.buffer.read((384 << 20) + 1)
            require(len(data) <= 384 << 20)
            result = apply('/opt/data', sys.argv[1], json.loads(data, object_pairs_hook=unique))
    except Exception:
        sys.exit(1)
    print(result)
