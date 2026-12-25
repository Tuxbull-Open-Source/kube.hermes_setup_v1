"""Offline Skill Manager rehearsal. No instance config, gateway, plan store or apply handler."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))

import skill_compare
import skill_inspect
import skill_live
import skill_screen
import starter
from skill_catalog import digest


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    app = SimpleNamespace(require=require, InputError=ValueError)
    config = dict(context='synthetic', namespace='offline-demo', starter_role=starter.ADMINISTRATOR)
    view = skill_live.Inventory(app, ROOT, config, 'not-installed')
    installed = {name: entry.files.copy() for name, entry in view.entries.items()}
    installed.pop('tbo-installer-testing')
    edited = installed['tbo-workspace-git']
    edited['SKILL.md'] += b'\nFor preview handovers, use [this template](references/handover.md).\n'
    template = b'# Preview handover\n\n- Tested commit:\n- Checks run:\n- Remaining changes:\n'
    edited['references/handover.md'] = template
    installed['tbo-document-publishing']['SKILL.md'] = b'previous release\n'
    view.history = {n: digest(view.entries[n].files) for n in installed}
    view.history['tbo-document-publishing'] = digest(installed['tbo-document-publishing'])
    packages = {f'sample-{i:02}': ['Custom', 'Installed'] for i in range(32)}
    packages['locked-demo'] = ['Custom', 'Installed']
    packages['sample-00'] = ['Stock', 'Diverged']
    names = sorted(set(view.entries) | set(packages))
    view.consume(dict(staged=False, selected=[], disabled=[], packages=packages,
                      files={n: digest(installed[n]) if n in installed else None for n in view.entries},
                      lock_ids=dict.fromkeys(names, 'a' * 64), locks={n: n == 'locked-demo' for n in names},
                      metadata={n: dict(use_count=i, additional_bytes=len(template) if n == 'tbo-workspace-git' else 0)
                                for i, n in enumerate(names)}))
    view.target = ()

    def query(view, name, mode='summary', **options):
        if name not in view.entries:
            raise ValueError('No stock image in this fixture')
        reference, local = view.entries[name].files, installed.get(name, {})
        if mode == 'summary':
            return digest(local), None, None
        if mode == 'files':
            report = skill_compare.compare_files(reference, local)
            return report.reference, report.installed, [vars(row) for row in report.rows]
        if mode == 'diff':
            diff = skill_compare.build_diff(reference, local, source='TBO', path=options['path'])
            return diff.partial, [(line.text, line.style, line.old, line.new) for line in diff.lines]
        raise AssertionError(mode)

    def checkout(view, name):
        # Use the same frozen catalog snapshot for the details and diff screens.
        return {key: skill_compare.File(digest=value)
                for key, value in digest(view.entries[name].files).items()}

    with (patch.object(skill_inspect, '_query', query),
          patch.object(skill_inspect, '_checkout', checkout),
          patch.object(skill_inspect, '_revision', return_value='fixture'),
          patch.object(skill_live, 'inspect_stock', return_value={})):
        saved = skill_screen.show(view)
    print('OFFLINE: save requested; nothing persisted' if saved else 'OFFLINE: discard')


if __name__ == '__main__':
    main()
