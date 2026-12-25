"""Compare gateway metadata, never transfer skill contents or extend the write catalog."""
import json
import re
from pathlib import Path

import starter_copy
from skill_transport import gateway
from skill_runtime import activity, safe_path
from skill_catalog import Planning, classify, digest
from skill_selection import selected_files
from skill_stock import inspect_stock


class Inventory(Planning):
    def __init__(self, app, root, c, receipt):
        super().__init__(root, c.get('starter_role', 'none'))
        self.app, self.root, self.namespace = app, root, c['namespace']
        self.config = c
        self.receipt = receipt
        self.actions = {}
        self.states = {}
        self.details = {}

    def reset(self):
        self.actions = {}
        self.bulk_lock = False
        super().reset()

    def request(self):
        return {name: sorted(entry.files) for name, entry in self.entries.items()}

    def consume(self, report):
        self.stock = {}
        self.staged = report['staged']
        self.locks = report.get('locks', {})
        self.addition_modes = report.get('addition_modes', {})
        self.app.require(isinstance(self.addition_modes, dict) and all(
            isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value)
            for value in self.addition_modes.values()), 'Invalid local file modes.')
        self.lock_ids = report.get('lock_ids', {})
        self.explicit_locks = set(report.get('explicit_locks', []))
        self.app.require(isinstance(self.locks, dict) and isinstance(self.lock_ids, dict) and all(
            re.fullmatch('[a-f0-9]{64}', value) for value in self.lock_ids.values()), 'Invalid lock report.')
        self.excluded = set(report.get('excluded', []))
        self.identities = set(report.get('identities', []))
        self.local = files = report['files']
        self.app.require(files.keys() == self.entries.keys(), 'Incomplete skill report.')
        self.selection = set(report['selected'])
        match = re.fullmatch(r'complete:[0-9a-f]{32}:([a-z0-9-]+):([0-9a-f]{64})', self.receipt)
        verified = False
        if match and match[1] == self.role and self.selection <= self.entries.keys() - {'tbo-ansible'}:
            verified = starter_copy.bundle_digest(selected_files(self.app, self.root, self)) == match[2]
        self.verified = verified
        self.baselines = {}
        for name, entry in self.entries.items():
            current = files[name]
            wanted = digest(entry.files)
            if current == 'Conflict':
                self.states[name] = 'Conflict'
                self.details[name] = ['Cannot safely inspect the entire directory.']
                continue
            original = wanted if verified and name in self.selection else None
            original = getattr(self, 'history', {}).get(name, original)
            if original:
                self.baselines[name] = original
            self.app.require(current is None or isinstance(current, dict) and all(
                safe_path(path) and re.fullmatch('[a-f0-9]{64}', value) for path, value in current.items()),
                'Invalid file report.')
            self.states[name] = classify(wanted, current, original)
            info = ['Delivery baseline verified.' if original else 'Catalog comparison only; origin unverified.']
            if self.locks.get(name) is not False:
                info.append('Read-only: locked.' if self.locks.get(name) is True else 'Read-only: lock unknown.')
            if name in self.excluded:
                info.append('Read-only: excluded cache entries in target.')
            if current is not None and not original and name not in self.identities:
                info.append('Read-only: no verified package identity.')
            for path in sorted((current or {}).keys() - wanted.keys()):
                info.append('Local      ' + path + ' (Update keeps; Reset deletes)')
            for path, checksum in sorted(wanted.items()):
                status = 'Missing' if not current or path not in current else (
                    'Same' if current[path] == checksum else 'Different')
                info.append(f'{status:10} {path}')
            self.details[name] = info
        self.add_inventory(report['packages'], report['disabled'])
        for name in report.get('blocked', []):
            self.app.require(name in self.entries and self.states[name] == 'Conflict', 'Invalid conflict.')
            self.present.add(name)
            self.sources[name] = 'Conflict'
        self.installed = len(self.present)
        metadata = report.get('metadata', {})
        self.metadata = {}
        for path in self.present:
            row = metadata.get(path) if isinstance(metadata, dict) else None
            if not isinstance(row, dict):
                continue
            if self.states[path] == 'Conflict':
                row = {key: row.get(key) for key in ('file_count', 'size_bytes', 'modified_at')}
            self.metadata[path] = activity(row, package=True)

    def add_inventory(self, packages, disabled):
        # Stock never joins the checkout catalog or its batch writer.
        self.sources = dict.fromkeys(self.entries, 'TBO')
        self.present = {n for n, files in self.local.items() if isinstance(files, dict) and 'SKILL.md' in files}
        self.app.require(isinstance(packages, dict) and len(packages) <= 1024, 'Invalid inventory.')
        for path, pair in packages.items():
            self.app.require(path not in self.entries and 0 < len(path) <= 256 and path.isprintable()
                             and all(p and not p.startswith('.') for p in path.split('/'))
                             and isinstance(pair, list) and len(pair) == 2, 'Invalid package.')
            source, state = pair
            self.app.require(source in {'Stock', 'Custom', 'Hub', 'GitHub', 'Official', 'Skills.sh',
                                        'ClawHub', 'LobeHub', 'Browse.sh', 'URL', 'Well-known'}
                             and state in {'Original', 'Matches', 'Modified', 'Diverged', 'Update',
                                           'Unknown', 'Installed', 'Conflict'}, 'Invalid package metadata.')
            self.present.add(path)
            self.sources[path], self.states[path] = source, state
            self.details[path] = ['Read-only. Not part of the installer catalog.']
            if source == 'Stock':
                self.details[path] = ['Compared with the bundled manifest and running image, not online.',
                                      'Open Actions to check the native Stock adapter for this package.']
        self.app.require(disabled is None or isinstance(disabled, list) and set(disabled) <= self.sources.keys(),
                         'Invalid disabled list.')
        self.disabled = None if disabled is None else set(disabled)

    def stock_choices(self, name):
        # Only probe the selected package. Each apply inventory starts with a fresh cache.
        if (name in self.entries or name not in self.lock_ids or name not in self.present
                or self.states[name] not in ('Update', 'Modified', 'Diverged', 'Unknown')
                or self.actions.keys() - {name}):
            return ()
        if name not in self.stock:
            self.stock[name] = inspect_stock(self.app, self.config, name)
        info = self.stock[name]
        if info.get('verified') is not True or info.get('lock_id') != self.lock_ids[name]:
            return ()
        return ('Update', 'Reset')

    def curator(self, name):
        if name not in self.present:
            return '–'
        value = self.locks.get(name)
        return 'Locked' if value is True else 'Unlocked' if value is False else 'Unknown'

    def activation(self, name):
        if name not in self.present:
            return 'Not installed' if self.states[name] in ('Available', 'Removed') else 'Unknown'
        if self.disabled is None:
            return 'Unknown'
        return 'Disabled' if name in self.disabled else 'Not disabled'

    def metric(self, name, key, *, brief=False):
        value = self.metadata.get(name, {}).get(key)
        if value is None:
            return '–'
        if key.endswith('_at'):
            return value[:10] if brief else value[:19].replace('T', ' ') + ' UTC'
        return str(value) + (' bytes' if key == 'size_bytes' else '')

    def describe(self, name):
        info = [f'Source: {self.sources[name]}    State: {self.states[name]}',
                'Category: ' + (name.rpartition('/')[0] or '-'),
                'Gateway policy: ' + self.activation(name), 'Curator: ' + self.curator(name)]
        if name in self.entries:
            info += ['Catalog: ' + self.entries[name].source, self.entries[name].description]
        for label, key in [('Used', 'use_count'), ('Last used', 'last_used_at'),
                           ('Files', 'file_count'), ('Size', 'size_bytes'), ('Last modified', 'modified_at'),
                           ('Patch count', 'patch_count'), ('Last patched', 'last_patched_at'),
                           ('First seen', 'first_seen_at')]:
            info.append(label + ': ' + self.metric(name, key))
        info += ['Uses count recorded loads, not completed tasks.',
                 'First seen is not an install date. Patches are not a complete file history.']
        return info + self.details[name]


def identity(app, c):
    ns = app.lookup(c, 'namespace', c['namespace'], ['metadata.uid', 'metadata.labels.' + app.OWNER,
                    'status.phase', 'metadata.annotations.hermes-setup-starter']).split('|')
    dep = app.lookup(c, 'deployment', 'gateway', ['metadata.uid', 'metadata.labels.' + app.OWNER,
                     'metadata.generation', 'status.observedGeneration', 'status.readyReplicas',
                     'spec.replicas', 'spec.template.spec.containers[*].name',
                     'spec.template.spec.containers[0].image',
                     'spec.template.spec.volumes[?(@.name=="home")].persistentVolumeClaim.claimName']).split('|')
    app.require(len(ns) == 4 and ns[0] and ns[1:3] == [c['installation_id'], 'Active'] and
                len(dep) == 9 and dep[0] and dep[1] == ns[1] and dep[2] and dep[2] == dep[3] and
                dep[4:] == ['1', '1', 'gateway', c.get('image', app.IMAGE), 'home'],
                'Gateway not ready or target changed. No skill inventory available.')
    pvc = app.lookup(c, 'persistentvolumeclaim', 'home', ['metadata.uid', 'metadata.labels.' + app.OWNER,
                     'status.phase', 'metadata.deletionTimestamp']).split('|')
    app.require(len(pvc) == 4 and pvc[0] and pvc[1:] == [ns[1], 'Bound', ''] and not ns[3].startswith('pending:'),
                'Expected a bound home claim and no pending starter.')
    return ns, dep, pvc[0]


def load_view(app, root, c, prepare=None):
    before = identity(app, c)
    view = Inventory(app, root, c, before[0][3])
    view.target = before
    if prepare:
        prepare(view)
    probe = Path(__file__).with_name('skill_runtime.py').read_text()
    raw = gateway(app, c, probe, c['installation_id'], json.dumps(view.request()), timeout=20)
    app.require(before == identity(app, c), 'Gateway changed during inventory. Repeat the check.')
    app.require(len(raw) <= 2097152, 'Skill inventory response too large.')
    try:
        view.consume(json.loads(raw))
    except (TypeError, KeyError, AttributeError, ValueError):
        raise app.InputError('Cannot verify skill inventory. No changes made.') from None
    return view
