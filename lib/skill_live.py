"""Compare a verified gateway with the checkout; never write a plan or read skill text remotely."""
import json
import re
from pathlib import Path

import starter_copy
from skill_catalog import Planning, classify, digest
from skill_selection import selected_files


class Inventory(Planning):
    live = True

    def __init__(self, app, root, c, receipt):
        super().__init__(root, c.get('starter_role', 'none'))
        self.app, self.root, self.namespace = app, root, c['namespace']
        self.receipt = receipt
        self.actions = {}
        self.states = {}
        self.details = {}

    def toggle(self, name):
        if '+' not in (self.local[name] or {}):
            super().toggle(name)

    def reset(self):
        self.actions = {}
        super().reset()

    def request(self):
        return {name: sorted(entry.files.keys() | (getattr(self, 'history', {}).get(name) or {}).keys())
                for name, entry in self.entries.items()}

    def consume(self, report):
        self.staged = report['staged']
        self.local = files = report['files']
        self.app.require(files.keys() == self.entries.keys(), 'Incomplete skill report.')
        self.selection = set(report['selected'])
        match = re.fullmatch(r'complete:[0-9a-f]{32}:([a-z0-9-]+):([0-9a-f]{64})', self.receipt)
        verified = False
        if match and match[1] == self.role and self.selection <= self.entries.keys() - {'tbo-ansible'}:
            verified = starter_copy.bundle_digest(selected_files(self.app, self.root, self)) == match[2]
        self.verified = verified
        self.baselines = {}
        self.installed = 0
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
            self.app.require(current is None or isinstance(current, dict), 'Invalid file report.')
            self.states[name] = classify(wanted, current, original)
            self.installed += current is not None
            info = ['Delivery baseline verified.' if original else 'Catalog comparison only; origin unverified.']
            if original and current:
                for path in sorted((original.keys() - wanted.keys()) & current.keys()):
                    info.append('Retired    ' + path + ' (removed on replacement)')
            for path, checksum in sorted(wanted.items()):
                status = 'Missing' if not current or path not in current else (
                    'Same' if current[path] == checksum else 'Different')
                info.append(f'{status:10} {path}')
            if current and '+' in current:
                info.append('Extra entries protected. Resolve manually before planning.')
            self.details[name] = info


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
    raw = app.kube(c, 'exec', 'deployment/gateway', '-c', 'gateway', '--',
                   '/opt/hermes/.venv/bin/python', '-I', '-S', '-B', '-c', probe,
                   c['installation_id'], json.dumps(view.request()), timeout=20)
    app.require(before == identity(app, c), 'Gateway changed during inventory. Repeat the check.')
    try:
        view.consume(json.loads(raw))
    except (TypeError, KeyError, AttributeError, ValueError):
        raise app.InputError('Cannot verify skill inventory. No changes made.') from None
    return view
