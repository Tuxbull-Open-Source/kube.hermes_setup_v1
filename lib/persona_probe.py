"""Read-only default-home acquisition. Run only for explicit persona requests."""
from collections import Counter
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

import persona_snapshot as ps
import skill_runtime as rt

IMAGE_SKILLS = '/opt/hermes/skills'


def _original_stock(skill, baseline):
    # Native tracking hash alone is not proof: compare the full captured tree
    # against the same path in the qualified image, without reading extra files.
    if not re.fullmatch('[a-f0-9]{32}', baseline):
        return False
    try:
        with ExitStack() as stack:
            folder = stack.enter_context(rt.directory(None, IMAGE_SKILLS))
            for name in skill['path'].split('/'):
                folder = stack.enter_context(rt.directory(folder, name))
            expected = {item['path']: item for item in skill['files']}
            for parent, path, info in rt.package_files(folder):
                item = expected.pop(str(path), None)
                if (not item or item['size'] != info.st_size or
                        rt.read(parent, path.name, item['size']) != item['text'].encode()):
                    return False
            return not expected and rt.stock_digest(folder) == baseline
    except (OSError, ValueError):
        return False


def _excluded(name):
    return ps.exclusion_reason(name)


def _stat(parent, name):
    try:
        return os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None


class Reader:
    def __init__(self):
        self.entries = 0
        self.remaining = ps.MAX_BYTES
        self.skills = []
        self.claims = set()

    def names(self, folder):
        names = []
        with os.scandir(folder) as entries:
            for entry in entries:
                self.entries += 1
                if self.entries > 16384:
                    raise ValueError('Traversal limit')
                names.append(entry.name)
        return sorted(names)

    def data(self, folder, name, info):
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('Unsafe persona file')
        self.remaining -= info.st_size
        if self.remaining < 0:
            raise ValueError('Persona byte limit')
        data = rt.read(folder, name, min(info.st_size, ps.MAX_FILE_BYTES))
        if ps._identity(info) != ps._identity(os.stat(name, dir_fd=folder, follow_symlinks=False)):
            raise OSError('Changed during read')
        return data

    def components(self, root):
        result = []
        for path in ps.COMPONENTS:
            with ExitStack() as stack:
                folder = root
                parents = path.split('/')
                for name in parents[:-1]:
                    if not _stat(folder, name):
                        break
                    folder = stack.enter_context(rt.directory(folder, name))
                else:
                    name = parents[-1]
                    info = _stat(folder, name)
                    if info:
                        result.append(_record(path, self.data(folder, name, info), info))
        return result

    def walk(self, folder, prefix='', skill=None):
        if prefix.count('/') > 32:
            raise ValueError('Traversal depth')
        names = self.names(folder)
        if skill is None and prefix and ('SKILL.md' in names or prefix[:-1] in self.claims):
            if len(self.skills) >= 1024:
                raise ValueError('Package limit')
            skill = dict(path=prefix[:-1], files=[], omissions=[])
            self.skills.append(skill)
            if 'SKILL.md' not in names:
                # Registration alone cannot authorize exporting arbitrary sibling files.
                return
            marker = os.stat('SKILL.md', dir_fd=folder, follow_symlinks=False)
            if not stat.S_ISREG(marker.st_mode) or marker.st_nlink != 1:
                reason = 'symlink' if stat.S_ISLNK(marker.st_mode) else 'special'
                skill['omissions'].append(dict(path='SKILL.md', reason=reason))
                return
            prefix = ''
        for name in names:
            path = prefix + name
            reason = _excluded(name)
            if skill is None and (reason or name.startswith('.')):
                continue
            info = os.stat(name, dir_fd=folder, follow_symlinks=False)
            if not reason and stat.S_ISDIR(info.st_mode):
                with rt.directory(folder, name) as child:
                    self.walk(child, path + '/', skill)
                continue
            if skill is None:
                continue
            if not reason:
                if stat.S_ISLNK(info.st_mode):
                    reason = 'symlink'
                elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    reason = 'special'
                elif info.st_size > ps.MAX_FILE_BYTES:
                    reason = 'too_large'
                else:
                    data = self.data(folder, name, info)
                    try:
                        if data.startswith((b'%PDF-', b'PK\x03\x04', b'GIF87a', b'GIF89a', b'\x7fELF')):
                            raise ps.SnapshotError('Binary resource')
                        skill['files'].append(_record(path, data, info))
                    except ps.SnapshotError:
                        reason = 'binary'
            if reason:
                skill['omissions'].append(dict(path=path, reason=reason))

    def packages(self, store, catalog, disabled, qualified):
        manifest, hubs = rt.origins(store)
        self.claims = set(catalog) | manifest.keys() | {h.get('install_path') for h in hubs.values()}
        self.walk(store)
        usage = rt.usage(store)
        counts = Counter(s['path'].split('/')[-1] for s in self.skills)
        claimed = set(hubs) | {h.get('install_path') for h in hubs.values()} | {h.get('name') for h in hubs.values()}
        for skill in self.skills:
            path = skill['path']
            name = path.split('/')[-1]
            source = 'Custom'
            if name in hubs and hubs[name].get('install_path') == path:
                source = 'Hub'
                skill['origin'] = rt.SOURCES.get(hubs[name].get('source'), 'Hub')
            elif name in manifest:
                source = 'Stock'
            elif path in catalog:
                source = 'TBO'
            enabled = None if disabled is None else not ({path, name} & disabled)
            skill.update(source=source, enabled=enabled,
                         locked=rt.lock_state(usage, name) if counts[name] == 1 else None)
            if counts[name] == 1 and usage is not None:
                skill['stats'] = _statistics(usage.get(name))
            if (not qualified or counts[name] != 1 or name in claimed or path in claimed or
                    skill['omissions'] or ps.package_status(skill) != 'complete'):
                continue
            if source == 'Stock' and name not in catalog and _original_stock(skill, manifest[name]):
                skill['baseline_sha256'] = ps.package_digest(skill)
            elif (source == 'TBO' and isinstance(catalog, dict) and
                  catalog[path] == {item['path']: item['sha256'] for item in skill['files']}):
                skill['baseline_sha256'] = ps.package_digest(skill)


def _statistics(record):
    if not isinstance(record, dict):
        return {}
    result = {}
    for event, past in (('use', 'used'), ('view', 'viewed'), ('patch', 'patched')):
        count, last = event + '_count', 'last_' + past
        # Share inventory's strict count and timestamp normalization for each pair.
        valid = rt.activity(dict(use_count=record.get(count), last_used_at=record.get(last + '_at')))
        if 'use_count' in valid:
            result[count] = valid['use_count']
        if 'last_used_at' in valid:
            result[last] = valid['last_used_at'][:19] + 'Z'
    return result


def _record(path, data, info):
    stamp = datetime.fromtimestamp(info.st_mtime_ns // 10**9, timezone.utc).strftime(ps.UTC)
    return ps.file_record(path, data, stamp)


def _settings(root):
    # Accept JSON and simple block maps / scalar lists only. Do not load plugins,
    # expand variables, resolve aliases, or infer fields from arbitrary YAML.
    try:
        text = rt.read(root, 'config.yaml', 524288).decode('utf-8-sig')
        if text.lstrip().startswith('{'):
            obj = json.loads(text, object_pairs_hook=ps._unique)
            return obj if isinstance(obj, dict) else {}
        result = {}
        parents = [(-1, result)]
        pending = None
        for line in text.split('\n'):
            stripped = line.lstrip(' ')
            if not stripped.strip() or stripped.startswith('#'):
                continue
            indent = len(line) - len(stripped)
            if indent > 64 or '\t' in line:
                return {}
            if stripped.startswith('- '):
                if not pending or indent < pending[0]:
                    return {}
                _, owner, key = pending
                if isinstance(owner[key], dict):
                    parents.pop()
                    owner[key] = []
                owner[key].append(stripped[2:].strip())
                continue
            pending = None
            while indent <= parents[-1][0]:
                parents.pop()
            mapping = parents[-1][1]
            key, colon, value = stripped.partition(':')
            if not colon or not re.fullmatch(r'[\w.-]+', key) or key in mapping:
                return {}
            value = value.strip()
            if not value:
                mapping[key] = {}
                parents.append((indent, mapping[key]))
                pending = indent, mapping, key
            elif key in ps.MEMORY_LIMITS and re.fullmatch(r'[1-9][0-9]{0,18}', value):
                mapping[key] = int(value)
            elif value.startswith(('"', '[', '{')):
                mapping[key] = json.loads(value, object_pairs_hook=ps._unique)
            elif value.startswith(('!', '&', '*', '|', '>', "'", '#')):
                return {}
            else:
                mapping[key] = {'true': True, 'false': False}.get(value.lower(), value)
        return result
    except (OSError, ValueError, RecursionError):
        return {}


def _identifier(name):
    return isinstance(name, str) and re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_-]{0,95}', name)


def _names(value):
    if (isinstance(value, list) and len(value) <= 1024 and all(map(_identifier, value))
            and len(set(value)) == len(value)):
        return sorted(value)
    return None


def _servers(mapping):
    if not isinstance(mapping, dict) or len(mapping) > 256 or not all(map(_identifier, mapping)):
        return None
    servers = []
    for name, cfg in sorted(mapping.items()):
        if not isinstance(cfg, dict):
            return None
        transport = cfg.get('transport')
        if not transport and ('command' in cfg) != ('url' in cfg):
            transport = 'stdio' if 'command' in cfg else 'http'
        if transport not in ('stdio', 'sse', 'http', 'streamable-http'):
            transport = None
        enabled = cfg.get('enabled')
        servers.append(dict(name=name, transport=transport, enabled=enabled if type(enabled) is bool else None,
                            tools=_names(cfg.get('tools'))))
    return servers


def _capabilities(root, settings):
    system = os.uname()
    addons = None
    try:
        with rt.directory(root, 'ansible') as folder, rt.directory(folder, 'bin') as binaries:
            info = os.stat('ansible', dir_fd=binaries, follow_symlinks=False)
            if stat.S_ISREG(info.st_mode) and info.st_mode & 0o111:
                addons = ['ansible']
    except OSError:
        pass
    # Never substitute a constant for missing evidence.
    memory = settings.get('memory')
    limits = {key: memory[key] for key in ps.MEMORY_LIMITS if isinstance(memory, dict)
              and type(memory.get(key)) is int and 0 < memory[key] < 2**63}
    return dict(**limits, os=system.sysname, arch=system.machine, addons=addons, toolsets=_names(settings.get('toolsets')),
                mcp=_servers(settings.get('mcp_servers')), hermes_version=None, installer_version=None)


def _read_only(event, args):
    # Defense in depth for the isolated probe, not a sandbox.
    if (event.startswith(('socket.', 'subprocess.')) or event in
            ('os.system', 'os.exec', 'os.posix_spawn', 'os.mkdir', 'os.rmdir', 'os.remove',
             'os.chmod', 'os.chown', 'os.rename', 'os.link', 'os.symlink', 'os.truncate') or
            event == 'open' and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)):
        raise PermissionError('Read-only probe')


_NATIVE_HASHES = {
    '1.0.8': {
        'agent/skill_utils.py': '069e9b7031181ddd160b3beec70f032299b08173ef0a6bbf1c9ac94ede6b7320',
        'hermes_cli/config.py': '66571b0ebbc77c5e4deaa81219f5cd03897b3a431f4d2aab136abd2f6036f6e2',
        'hermes_cli/env_loader.py': '945811b95b923fca5a7710b3fac9250fdb5b5fea1c59e65ed63a9cce44857298',
        'hermes_cli/profiles_run_elsewhere.py': 'bec7a11b648daa70ea2a58361586807ab554585627b1585060577869f1592244',
        'hermes_cli/managed_scope.py': 'b4aa0e8d38f71cf6a02500f991d017e4b9a0afe3e95b64e834b96c6bcedceaee',
        'hermes_cli/config_defaults.py': 'a7d9f26a56fc7ac770f0e8ae7ea0f7597907f8d2bd4df88f2492e24d7a92381f',
    },
    '1.1.1': {
        'agent/skill_utils.py': 'eba1dc5ffce18af748f68a68bec2b7f04ba704af6e6312b59cbf98ec307bfb6b',
        'hermes_cli/config.py': 'f078ef880c99db5cbce12baed191a7e683a16940000d92204fc510213a859088',
        'hermes_cli/env_loader.py': '59904c516cea8d486d723c5633a73e36350463455d0da11fc8728e9b4abd43ea',
        'hermes_cli/profiles_run_elsewhere.py': 'a8302e79b636adf8aacacc12cd4184babb5e1c90b1a08201d12e88ce603ba3fb',
        'hermes_cli/managed_scope.py': 'b4aa0e8d38f71cf6a02500f991d017e4b9a0afe3e95b64e834b96c6bcedceaee',
        'hermes_cli/config_defaults.py': '47a25727e7e6c47f6b6ac8fedd5e58890ad16bb09e481b756fd50773d0e62df5',
    },
    '1.1.2': {
        'agent/skill_utils.py': 'b13a21c16a730f8d6dcd6515a94bb5621f88139419c2f5ccd019f84b7c13fef9',
        'hermes_cli/config.py': '60bf742b9b53b7861a2d2215744e5a630ce5bd80271ca8b0e92a3ea8290d7472',
        'hermes_cli/env_loader.py': '071f2f583dafa783390ceda6eff0c6c36533f2cd7a452847ed8963009151221a',
        'hermes_cli/profiles_run_elsewhere.py': 'a8302e79b636adf8aacacc12cd4184babb5e1c90b1a08201d12e88ce603ba3fb',
        'hermes_cli/managed_scope.py': 'b4aa0e8d38f71cf6a02500f991d017e4b9a0afe3e95b64e834b96c6bcedceaee',
        'hermes_cli/config_defaults.py': '31b1d40f627ec914702a3f623ab2df3cc5697fc0b655c26c21cbcc04caef4c6c',
    },
}


def _native_config(home, build):
    # Isolated image interpreter only; never add a profile or the working directory.
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        return None
    if build not in _NATIVE_HASHES or build not in rt.NATIVE_COMMITS:
        return None
    base = Path('/opt/hermes')
    for path, digest in _NATIVE_HASHES[build].items():
        if hashlib.sha256((base / path).read_bytes()).hexdigest() != digest:
            return None
    sys.path.extend([str(base), '/opt/hermes/.venv/lib/python%d.%d/site-packages' % sys.version_info[:2]])
    from hermes_cli.version_info import get_version_info
    version = get_version_info()
    if version.display_version != build or version.dirty is not False or version.commit != rt.NATIVE_COMMITS[build]:
        return None
    from hermes_cli.env_loader import _bootstrap_env
    from hermes_cli.profiles_run_elsewhere import run_elsewhere_for_home
    from hermes_constants import get_hermes_home, profile_layout_name
    if get_hermes_home() != home or profile_layout_name(home) or run_elsewhere_for_home(home) is not None:
        return None
    env = _bootstrap_env(home)
    if (env.get('HERMES_CONFIG_BACKEND', 'file') != 'file' or env.get('HERMES_HOME') != str(home) or
            env.get('HERMES_PROFILE', '') not in ('', 'default') or
            any(env.get(k) for k in ('HERMES_PLATFORM', 'HERMES_SESSION_PLATFORM', 'HERMES_MANAGED'))):
        return None
    from hermes_cli import config
    if config.user_config_ignored() or config._worker_config_snapshot() is not None:
        return None
    return config


def _validate_layer(layer):
    if not isinstance(layer, dict) or not isinstance(layer.get('memory', {}), dict):
        raise ValueError('Invalid settings')
    skills = layer.get('skills', {})
    if not isinstance(skills, dict) or not isinstance(skills.get('platform_disabled', {}), dict):
        raise ValueError('Invalid skill policy')
    for names in [skills.get('disabled', []), *skills.get('platform_disabled', {}).values()]:
        if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names):
            raise ValueError('Invalid disabled names')


def _effective(root, home, build):
    # Native readers can recover malformed files from backups or defaults. Require
    # a bounded unambiguous user mapping and strict reads of both layers first.
    try:
        info = _stat(root, 'config.yaml')
        raw = rt.read(root, 'config.yaml', 524288) if info else b''
        for name in ('.env', '.op.env'):
            env = _stat(root, name)
            if env and (not stat.S_ISREG(env.st_mode) or env.st_nlink != 1 or env.st_size > 524288):
                return {}, None
        if (_stat(root, 'active_profile') and rt.read(root, 'active_profile', 256).strip() not in (b'', b'default') or
                _stat(root, '.managed') or not os.path.samestat(os.stat(home), os.fstat(root))):
            return {}, None
        config = _native_config(Path(home), build)
        path = Path(home) / 'config.yaml'
        if config is None or config.get_config_path() != path:
            return {}, None
        import yaml

        class Strict(yaml.SafeLoader):
            def compose_node(self, parent, index):
                if self.check_event(yaml.AliasEvent):
                    raise ValueError('Unsupported alias')
                return super().compose_node(parent, index)

            def construct_mapping(self, node, deep=False):
                result = super().construct_mapping(node, deep=deep)
                if len(result) != len(node.value) or not all(isinstance(k, str) for k in result):
                    raise ValueError('Duplicate setting')
                return result

        user = yaml.load(raw, Loader=Strict) if raw.strip() else {}
        _validate_layer(user)
        managed = config.managed_scope.load_managed_config(strict=True)
        _validate_layer(managed)
        settings = config._load_config_impl(config_path=path, backup=False, fail_closed=True, want_deepcopy=True)
        _validate_layer(settings)
        # Never project a name supplied by environment interpolation. Native
        # expansion affects values, not keys; server and tool names are labels.
        for layer in (user, managed):
            if 'toolsets' in layer and _names(layer['toolsets']) is None:
                settings['toolsets'] = None
            for name, server in layer.get('mcp_servers', {}).items():
                if 'tools' in server and _names(server['tools']) is None:
                    settings['mcp_servers'][name]['tools'] = None
        disabled = _policy(root)
        # A failed raw read can appear as an empty native list. Require the
        # global effective preference to agree, excluding the native essential skill.
        expected = {name.strip() for name in settings.get('skills', {}).get('disabled', [])}
        if disabled != expected - {'hermes-agent'}:
            disabled = None
        after = _stat(root, 'config.yaml')
        if (ps._identity(info) if info else None) != (ps._identity(after) if after else None):
            return {}, None
        return settings, disabled
    except Exception:
        return {}, None


def _pass(home, identity, namespace, catalog, disabled, stamp, gateway):
    reader = Reader()
    with rt.directory(None, home) as root:
        if rt.read(root, '.hermes-setup-id', 64) != identity.encode():
            raise ValueError('Wrong home')
        if rt.unresolved(root):
            raise ValueError('Unresolved skill or persona operation')
        components = reader.components(root)
        if gateway is None:  # Offline fixture; no native imports or defaults.
            settings = _settings(root)
        elif gateway in _NATIVE_HASHES:
            settings, disabled = _effective(root, home, gateway)
        else:
            settings, disabled = {}, None
        caps = _capabilities(root, settings)
        caps['handover_present'] = _stat(root, 'PERSONA_HANDOVER.md') is not None
        if _stat(root, 'skills'):
            with rt.directory(root, 'skills') as store:
                reader.packages(store, catalog, disabled, bool(gateway and settings))
        if rt.unresolved(root):
            raise ValueError('Concurrent operation')
    return ps.new_snapshot(namespace, components=components, skills=reader.skills, exported_at=stamp,
                           capabilities=caps)


def acquire(home, identity, namespace, catalog, *, disabled=None, gateway=None):
    """Require two successive matching reads. This is not an atomic snapshot."""
    previous = None
    stamp = datetime.now(timezone.utc).strftime(ps.UTC)
    for _ in range(3):
        try:
            doc = _pass(home, identity, namespace, catalog, disabled, stamp, gateway)
            digest = hashlib.sha256(ps.encode_snapshot(doc)).digest()
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            previous = None
            continue
        if digest == previous:
            return doc
        previous = digest
        del doc
    raise ValueError('Incomplete persona: unsafe, unreadable, oversized or unstable. Check source and retry.')


def _policy(root):
    info = _stat(root, 'config.yaml')
    if info and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 524288):
        return None
    names = rt.disabled_names()
    if not isinstance(names, (list, tuple, set, frozenset)) or len(names) > 8192:
        return None
    return set(names) if all(isinstance(n, str) for n in names) else None


if __name__ == '__main__':
    # Never forward native diagnostics, config excerpts, or traceback details.
    import contextlib
    rt.drop_privileges()
    try:
        sys.addaudithook(_read_only)
        with contextlib.redirect_stdout(None), contextlib.redirect_stderr(None):
            home = '/opt/data'
            if os.environ.get('HERMES_HOME', home) != home or os.environ.get('HERMES_PROFILE', '') not in ('', 'default'):
                raise ValueError('Unexpected profile')
            os.environ['HERMES_HOME'] = home
            os.environ.pop('HERMES_PROFILE', None)
            identity, namespace, catalog, build = sys.argv[1:]
            doc = acquire(home, identity, namespace, json.loads(catalog), gateway=build)
            response = ps.encode_snapshot(doc)
    except Exception:
        sys.exit(1)
    sys.stdout.buffer.write(response)
