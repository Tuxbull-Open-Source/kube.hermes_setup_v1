"""Read the checkout only. The demo has no installed-profile or persistence API."""
import hashlib
import re
from dataclasses import dataclass

import starter


def digest(files):
    return {path: hashlib.sha256(data).hexdigest() for path, data in files.items()}


def compare(catalog, local, original):
    return classify(digest(catalog), None if local is None else digest(local), original)


def classify(wanted, current, original):
    if current is None:
        return 'Available' if original is None else 'Removed'
    if current == wanted:
        return 'Original' if current == original else 'Matches'
    if 'SKILL.md' not in current:
        return 'Incomplete'
    if original is None:
        return 'Unknown'
    if original.keys() - current.keys():
        return 'Incomplete'
    if current == original:
        return 'Update'  # A different catalog, not proof it is newer.
    return 'Modified' if wanted == original else 'Diverged'


@dataclass
class Entry:
    source: str
    description: str
    files: dict


def catalog(root, profiles):
    result = {}
    for folder in ('examples/skills', 'post-setup/skills/optional'):
        base = root / folder
        if any(p.is_symlink() for p in (base, *base.parents)):
            raise ValueError('Unsafe catalog path')
        for path in sorted(base.iterdir()):
            name = path.name
            if not name.startswith('tbo-'):
                continue
            if name in result or not re.fullmatch(r'tbo-[a-z0-9]+(?:-[a-z0-9]+)*', name):
                raise ValueError('Duplicate or invalid skill name')
            files = {}
            pending = [path]
            while pending:
                item = pending.pop()
                if item.is_symlink() or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*', item.name):
                    raise ValueError('Unsafe catalog entry')
                if item.is_dir():
                    pending.extend(item.iterdir())
                elif item.is_file():
                    files[item.relative_to(path).as_posix()] = item.read_bytes()
                else:
                    raise ValueError('Unexpected file type')
            header = files.get('SKILL.md', b'').decode().split('---', 2)
            if len(header) != 3 or header[0] or 'name: ' + name not in header[1].splitlines():
                raise ValueError('Invalid skill metadata')
            desc = next((line[12:].strip().strip('"') for line in header[1].splitlines()
                         if line.startswith('description:')), '')
            if not desc or not desc.isprintable():
                raise ValueError('Missing or invalid description')
            roles = [p['alias'].title() for p in profiles.values() if name in p['skills']]
            source = 'Both' if len(roles) > 1 else next(iter(roles), 'Optional')
            if name == 'tbo-ansible':
                source = 'Add-on'
            result[name] = Entry(source, desc, files)
    return result


class InitialSelection:
    live = False
    simulated = False
    changed = False

    def __init__(self, root, role):
        self.profiles = starter.catalog(root)
        if role not in self.profiles:
            raise ValueError('Unknown starter')
        self.entries = catalog(root, self.profiles)
        self.role = role
        self.reset()

    def reset(self):
        self.selection = set(self.profiles[self.role]['skills'])

    def toggle(self, name):
        if name != 'tbo-ansible':
            self.selection.symmetric_difference_update([name])


class Planning(InitialSelection):
    def toggle(self, name):
        if not self.live:
            return super().toggle(name)
        state = self.states[name]
        if state == 'Conflict':
            return
        first = {'Available': 'Install', 'Removed': 'Install', 'Incomplete': 'Repair',
                 'Original': 'Reinstall', 'Update': 'Update'}.get(state, 'Replace')
        if name not in self.actions:
            self.actions[name] = first
        elif self.actions[name] == first and self.local[name] is not None:
            self.actions[name] = 'Remove'
        else:
            del self.actions[name]

    def updates(self):
        if self.live:
            for name, state in self.states.items():
                if state == 'Update':
                    self.actions.setdefault(name, 'Update')


class Demo(Planning):
    simulated = True
    roles = (starter.ADMINISTRATOR, starter.ARCHITECT, 'none')

    def __init__(self, root):
        super().__init__(root, self.roles[0])
        self.actions = {}
        self.local, self.states = {}, {}
        for name, entry in self.entries.items():
            installed = name in self.selection or name == 'tbo-ansible'
            local = entry.files.copy() if installed else None
            original = digest(entry.files) if installed else None
            if name in ('tbo-workspace-git', 'tbo-linux-change-safety'):
                local['SKILL.md'] += b'\nPrevious catalog example.\n'
                original = digest(local)
            if name in ('tbo-jourfix', 'tbo-linux-change-safety'):
                local['SKILL.md'] += b'\nLocal example edit.\n'
            if name == 'tbo-document-publishing':
                local.pop('scripts/prepare.py')
            if name == 'tbo-hetzner-ansible-lab':
                local = None
            if name == 'tbo-linux-package-verification':
                original = None
                local['SKILL.md'] += b'\nUnknown origin.\n'
            self.local[name] = local
            self.states[name] = compare(entry.files, local, original)

    def switch(self):
        self.live = not self.live

    def next_role(self):
        if not self.live:
            self.role = self.roles[(self.roles.index(self.role) + 1) % len(self.roles)]
            self.reset()

    def reset(self):
        if self.live:
            self.actions.clear()
        else:
            super().reset()
