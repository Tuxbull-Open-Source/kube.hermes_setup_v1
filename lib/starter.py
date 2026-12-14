"""Resolve one installer-owned starter into create-only Hermes home destinations."""
import json
import re
from pathlib import Path

ARCHITECT = 'universal-system-architect'
ADMINISTRATOR = 'universal-system-administrator'
ROLE_ID = r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*'


class StarterError(ValueError):
    """Report a selected catalog entry that cannot be safely installed."""


def catalog(root: Path):
    p = root / 'examples/profiles/bootstrap-profiles.json'
    def unique(pairs):
        data = {}
        for k, v in pairs:
            if k in data:
                raise StarterError(f'Duplicate catalog key: {k}')
            data[k] = v
        return data
    try:
        if any(part.is_symlink() for part in (p, p.parent, p.parent.parent)):
            raise StarterError('Refusing symlinked starter catalog.')
        raw = json.loads(p.read_text(encoding='utf-8'), object_pairs_hook=unique)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise StarterError(f'Cannot load starter catalog: {p}') from exc
    if not isinstance(raw, dict) or set(raw) != {'profiles'} or not isinstance(raw['profiles'], dict):
        raise StarterError('Expected a profiles map in the starter catalog.')
    entries = raw['profiles']
    if 'none' not in entries:
        raise StarterError('Missing stock profile: none.')
    aliases = set()
    for key, entry in entries.items():
        if (not re.fullmatch(ROLE_ID, key) or not isinstance(entry, dict) or
                set(entry) != {'label', 'alias', 'skills', 'workspace', 'suggested_defaults'}):
            raise StarterError(f'Invalid catalog entry: {key}')
        alias, label, switches = entry['alias'], entry['label'], entry['suggested_defaults']
        if (not isinstance(alias, str) or not re.fullmatch(ROLE_ID, alias) or alias in aliases or
                (alias != key and alias in entries) or not isinstance(label, str) or
                not label.strip() or not label.isprintable() or
                not all(isinstance(entry[k], list) for k in ('skills', 'workspace')) or
                not isinstance(switches, dict) or set(switches) - {'ansible_bootstrap', 'ssh_keygen'} or
                any(v not in ('enabled', 'disabled') for v in switches.values())):
            raise StarterError(f'Invalid alias, label, selection or switch in profile: {key}')
        aliases.add(alias)
    if any(entries['none'][k] for k in ('skills', 'workspace', 'suggested_defaults')):
        raise StarterError('Stock may not seed files or suggest tools.')
    return entries


def resolve(root: Path, role: str) -> dict[str, str]:
    entries = catalog(root)
    if role not in entries:
        raise StarterError('Unknown starter_role; choose ' + ', '.join(entries) + '.')
    if role == 'none':
        return {}
    shared = root / 'examples'
    profile = shared / 'profiles' / role
    result = {}

    def checked(path):
        current = root
        for part in path.relative_to(root).parts:
            current /= part
            if current.is_symlink():
                raise StarterError(f'{role}: symlinks are not allowed: {current}')
        return path

    def text(path):
        if not checked(path).is_file():
            raise StarterError(f'{role}: missing or not a regular file: {path}')
        try:
            content = path.read_bytes().decode('utf-8')
        except (OSError, UnicodeError) as exc:
            raise StarterError(f'{role}: cannot read UTF-8 text: {path}') from exc
        if '\x00' in content:
            raise StarterError(f'{role}: binary content: {path}')
        return content

    listing = f'{shared}/profiles/bootstrap-profiles.json:{role}.skills'
    names = entries[role]['skills']
    seen = {}
    for index, name in enumerate(names):
        if not isinstance(name, str) or not re.fullmatch(r'tbo-[a-z0-9]+(?:-[a-z0-9]+)*', name):
            raise StarterError(f'{role}: invalid skill name at {listing}[{index}]')
        if name == 'tbo-ansible':
            raise StarterError(f'{role}: tbo-ansible is owned exclusively by the Ansible option.')
        if name in seen:
            raise StarterError(f'{role}: duplicate {name} in {listing}[{seen[name]}] and {listing}[{index}]')
        seen[name] = index
        candidates = [shared / 'skills' / name, profile / 'skills' / name]
        source, local = candidates
        if checked(local).exists():
            raise StarterError(f'{role}: skills belong in {source}, not {local}')
        if not checked(source).is_dir():
            raise StarterError(f'{role}: missing skill {name}: {source}')
        skill = text(source / 'SKILL.md')
        lines = skill.splitlines()
        if (not lines or lines[0] != '---' or '---' not in lines[1:]
                or [line for line in lines[1:lines.index('---', 1)] if line.startswith('name:')] != [f'name: {name}']):
            raise StarterError(f'{role}: SKILL.md must declare name: {name} at {source}')
        directories = [source]
        while directories:
            directory = directories.pop()
            try:
                children = sorted(directory.iterdir())
            except OSError as exc:
                raise StarterError(f'{role}: cannot enumerate bundle directory: {directory}') from exc
            for path in children:
                checked(path)
                if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._-]*', path.name) or path.name == '__pycache__':
                    raise StarterError(f'{role}: unexpected skill entry: {path}')
                if path.is_dir():
                    directories.append(path)
                else:
                    dest = Path('skills') / name / path.relative_to(source)
                    result[dest.as_posix()] = skill if path == source / 'SKILL.md' else text(path)
    result['SOUL.md'] = text(profile / 'SOUL.md')
    for name in entries[role]['workspace']:
        if (not isinstance(name, str) or not all(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._-]*', part)
                for part in name.split('/')) or name.split('/')[0] == 'ansible'):
            raise StarterError(f'{role}: invalid or feature-owned workspace path: {name}')
        dest = 'workspace/' + name
        if dest in result:
            raise StarterError(f'{role}: duplicate workspace destination: {dest}')
        result[dest] = text(shared / dest)
    return result
