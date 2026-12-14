"""Resolve one installer-owned starter into create-only Hermes home destinations."""
import json
import re
from pathlib import Path

ARCHITECT = 'universal-system-architect'
ADMINISTRATOR = 'universal-system-administrator'
ROLES = ('none', ARCHITECT, ADMINISTRATOR)


class StarterError(ValueError):
    """Report a selected catalog entry that cannot be safely installed."""


def resolve(root: Path, role: str) -> dict[str, str]:
    if role not in ROLES:
        raise StarterError('Unknown starter_role; choose ' + ', '.join(ROLES) + '.')
    if role == 'none':
        return {}
    profile = root / 'examples/bootstrap-profiles' / role
    shared = root / 'examples/bootstrap-shared'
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

    listing = profile / 'skills.json'
    try:
        names = json.loads(text(listing))
    except json.JSONDecodeError as exc:
        raise StarterError(f'{role}: invalid JSON at {listing}') from exc
    if not isinstance(names, list) or not names:
        raise StarterError(f'{role}: expected a nonempty skill list at {listing}')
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
        sources = [path for path in candidates if checked(path).exists()]
        if len(sources) != 1:
            reason = 'conflicting sources' if sources else 'missing from both sources'
            raise StarterError(f'{role}: {name} {reason}: {candidates[0]} and {candidates[1]}')
        source, = sources
        skill = text(source / 'SKILL.md')
        lines = skill.splitlines()
        if (not lines or lines[0] != '---' or '---' not in lines[1:]
                or [line for line in lines[1:lines.index('---', 1)] if line.startswith('name:')] != [f'name: {name}']):
            raise StarterError(f'{role}: SKILL.md must declare name: {name} at {source}')
        directories = [source]
        while directories:
            directory = directories.pop()
            try:
                entries = sorted(directory.iterdir())
            except OSError as exc:
                raise StarterError(f'{role}: cannot enumerate bundle directory: {directory}') from exc
            for path in entries:
                checked(path)
                if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._-]*', path.name) or path.name == '__pycache__':
                    raise StarterError(f'{role}: unexpected skill entry: {path}')
                if path.is_dir():
                    directories.append(path)
                else:
                    dest = Path('skills') / name / path.relative_to(source)
                    result[dest.as_posix()] = skill if path == source / 'SKILL.md' else text(path)
    result['SOUL.md'] = text(profile / 'SOUL.md')
    result['workspace/AGENTS.md'] = text(shared / 'workspace/AGENTS.md')
    return result
