"""Read the checkout catalog and classify installed skill bundles."""
import hashlib
import re
from dataclasses import dataclass

import starter
from skill_runtime import valid_layout, valid_reference


def digest(files):
    return {path: hashlib.sha256(data).hexdigest() for path, data in files.items()}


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
    live = True
    bulk_lock = False

    @property
    def lock_plan(self):
        return any(a in ('Lock', 'Unlock') for a in self.actions.values())

    def lock_choice(self, name):
        if (self.staged or getattr(self, 'uncertain', False) or name not in self.present
                or name not in self.lock_ids or self.states[name] == 'Conflict'):
            return None
        return {'Locked': 'Unlock', 'Unlocked': 'Lock'}.get(self.curator(name))

    def lock_all(self, action):
        if not self.actions and action in ('Lock', 'Unlock'):
            self.actions = {n: action for n in self.present if self.lock_choice(n) == action}
            self.bulk_lock = bool(self.actions)

    def lock_preview(self):
        action = next(iter(self.actions.values()))
        scope = ' all installed (all filters)' if self.bulk_lock else ' selected'
        lines = [action + scope + ': Curator metadata only. No package edits.',
                 'Unlock allows supported agent edits.' if action == 'Unlock' else
                 'Lock does not freeze image updates or prevent filesystem edits.']
        for path in sorted(self.actions):
            lines.append(f'{action}  {path}  ({self.sources[path]}, {self.curator(path)})')
        if self.bulk_lock:
            for path in sorted(self.present - self.actions.keys()):
                lines.append(f'Excluded: {path} ({self.states[path]}, {self.curator(path)})')
        return lines

    def choices(self, name):
        if (self.lock_plan or self.staged or getattr(self, 'uncertain', False)
                or self.locks.get(name) is not False or name in self.excluded):
            return ()
        if self.sources.get(name) == 'Stock':
            return self.stock_choices(name)
        if (name not in self.entries or self.sources.get(name) != 'TBO' or self.actions.keys() - self.entries.keys()
                or not valid_reference(self.entries[name].files, name)):
            return ()
        state = self.states[name]
        if state in ('Available', 'Removed'):
            return ('Install',)
        if name not in self.baselines and name not in self.identities:
            return ()
        if state in ('Original', 'Matches'):
            actions = ()
        elif state in ('Modified', 'Diverged', 'Update', 'Incomplete', 'Unknown'):
            files = self.entries[name].files
            extras = self.local[name].keys() - files.keys()
            size = self.metadata.get(name, {}).get('additional_bytes') if extras else 0
            fits = (size is not None and size + sum(map(len, files.values())) <= 16777216
                    and valid_layout(files.keys() | extras))
            actions = ('Update', 'Reset') if fits else ('Reset',)
        else:
            return ()
        if name == 'tbo-ansible' and self.config.get('ansible_bootstrap', 'disabled') != 'disabled':
            return actions
        return actions + ('Remove',)

    def choose(self, name, action):
        if action is None:
            self.actions.pop(name, None)
            if not self.actions:
                self.bulk_lock = False
        elif action == self.lock_choice(name) and all(a == action for a in self.actions.values()):
            self.actions[name] = action
        elif action in self.choices(name):
            self.actions[name] = action

    def toggle(self, name):
        # Compatibility for older list callers: never choose a local loss strategy implicitly.
        if name not in self.entries:
            return
        options = self.choices(name)
        if not options or (self.local[name] or {}).keys() - self.entries[name].files.keys():
            return
        self.choose(name, None if name in self.actions else options[0])

    def result(self, name, action):
        if action == 'Remove':
            return None
        reference = digest(self.entries[name].files)
        return self.local[name] | reference if action == 'Update' else reference

    def effects(self, name, action):
        if self.sources[name] == 'Stock':
            return self.stock[name]['effects'][action]
        before, after = self.local[name] or {}, self.result(name, action) or {}
        shared = before.keys() & after.keys()
        return {'Added': sorted(after.keys() - before.keys()),
                'Overwritten': sorted(p for p in shared if before[p] != after[p]),
                'Deleted': sorted(before.keys() - after.keys()),
                'Preserved': sorted(p for p in shared if before[p] == after[p])}

    def updates(self):
        for name in self.entries:
            if (self.states[name] == 'Update' and self.local[name] == self.baselines.get(name)
                    and 'Update' in self.choices(name)
                    and self.local[name].keys() <= self.entries[name].files.keys()):
                self.actions.setdefault(name, 'Update')
