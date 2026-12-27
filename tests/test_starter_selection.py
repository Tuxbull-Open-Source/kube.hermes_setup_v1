"""Offline starter composition and choose-once configuration."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_cli import BASE, ROOT

sys.path.insert(0, str(ROOT / 'lib'))
ARCH = 'universal-system-architect'
ADMIN = 'universal-system-administrator'
COMMON = {'tbo-workspace-manager', 'tbo-workspace-git', 'tbo-ansible-role-template',
          'tbo-hetzner-ansible-lab', 'tbo-document-publishing', 'tbo-jourfix',
          'tbo-linux-package-verification', 'tbo-security-standards-verification'}


class Selection(unittest.TestCase):
    def test_publishing_replaces_legacy_exporter(self):
        self.assertFalse((ROOT / 'examples/skills/tbo-markdown-pdf/SKILL.md').exists())
        for path in ('SKILL.md', 'scripts/prepare.py', 'references/illustrated-revisions.md'):
            self.assert_skill_delivery('tbo-document-publishing', relative=path)

    def test_portable_skills_keep_outcomes_not_local_implementations(self):
        import starter
        for role in (ARCH, ADMIN):
            plan = starter.resolve(ROOT, role)
            self.assertIn('product-specific', plan['skills/tbo-jourfix/references/routing.md'])
            self.assertIn('one owner', plan['skills/tbo-jourfix/references/routing.md'])
            self.assertIn('drifted', plan['skills/tbo-ansible-role-template/SKILL.md'])
            self.assertIn('overlay', plan['skills/tbo-workspace-git/references/safe-previews.md'])
            for path, text in plan.items():
                if path.startswith('skills/'):
                    self.assertNotRegex(path + text, r'(?i)\b(backuppc|authelia|opnsense|wazuh|graylog|ascender|postfix|dovecot|virtnbdbackup|unbound)\b')
        admin = starter.resolve(ROOT, ADMIN)
        self.assertIn('absolute', admin['skills/tbo-linux-triage/references/sso-sessions.md'])
        self.assertIn('consumer', admin['skills/tbo-linux-change-safety/references/resolver-overrides.md'])
        self.assertIn('one variable at a time', admin['skills/tbo-linux-triage/references/latency-and-storage.md'])

    def test_shipping_bundles(self):
        import starter
        self.assertEqual(starter.resolve(ROOT, 'none'), {})
        for role, extra in [(ARCH, {'tbo-architecture-decision', 'tbo-cross-component-configuration'}),
                            (ADMIN, {'tbo-linux-triage', 'tbo-linux-change-safety',
                                     'tbo-backup-recovery-verification'})]:
            plan = starter.resolve(ROOT, role)
            self.assertEqual({k for k in plan if not k.startswith('skills/')}, {'SOUL.md', 'workspace/AGENTS.md'})
            self.assertEqual({k.split('/')[1] for k in plan if k.startswith('skills/')}, COMMON | extra)
            self.assertIn('skills/tbo-document-publishing/scripts/prepare.py', plan)
            self.assertTrue(all(isinstance(value, str) for value in plan.values()))
        self.assertNotEqual(starter.resolve(ROOT, ARCH)['SOUL.md'], starter.resolve(ROOT, ADMIN)['SOUL.md'])

    def test_specialists_share_reporting_guidance(self):
        import starter
        heading = '## Communication and Reporting Style'
        guidance = []
        for role in (ARCH, ADMIN):
            soul = starter.resolve(ROOT, role)['SOUL.md']
            self.assertEqual(soul.count(heading), 1, role)
            report = soul.split(heading)[1].split('\n## ')[0]
            self.assertIn('Lead with the purpose and result.', report)
            self.assertIn('original request or existing implementation', ' '.join(report.split()))
            self.assertIn('Do not mistake formatting for clarity.', ' '.join(report.split()))
            normalized = ' '.join(report.split())
            self.assertIn('a concise cause, its impact and a concrete recommendation', normalized)
            self.assertIn('identify the next diagnostic step', normalized)
            self.assertIn('Distinguish proposed solutions from verified fixes.', normalized)
            self.assertIn('verified links', report)
            self.assertIn('upstream', report)
            guidance.append(report)
        self.assertEqual(*guidance)

    def test_readme_skill_groups_match_delivery(self):
        import starter
        readme = (ROOT / 'README.md').read_text()
        groups = {}
        current = None
        for line in readme.splitlines():
            if line.startswith('#'):
                current = line if line.startswith('#### ') else None
            elif current and line.startswith('- [`tbo-'):
                name = line.split('`')[1]
                self.assertTrue(line.startswith(f'- [`{name}`](examples/skills/{name}/SKILL.md) — '))
                self.assertTrue((ROOT / 'examples' / 'skills' / name / 'SKILL.md').is_file())
                groups.setdefault(current, []).append(name)

        def selected(role):
            return {key.split('/')[1] for key in starter.resolve(ROOT, role)
                    if key.startswith('skills/') and key.endswith('/SKILL.md')}

        arch, admin = selected(ARCH), selected(ADMIN)
        for heading, expected in [('Both specialist starters', arch & admin),
                                  ('Architect only', arch - admin),
                                  ('Administrator only', admin - arch),
                                  ('Ansible option', {'tbo-ansible'})]:
            self.assertCountEqual(groups.get('#### ' + heading, []), expected, heading)

    def test_role_template_seeds_only_guidance_and_preserves_operator_changes(self):
        import starter
        prefix = 'skills/tbo-ansible-role-template/'
        for role in (ARCH, ADMIN):
            paths = {p[len(prefix):] for p in starter.resolve(ROOT, role) if p.startswith(prefix)}
            self.assertEqual(paths, {'SKILL.md', 'references/NOTICE.md'})
        self.assert_skill_delivery('tbo-ansible-role-template')

    def test_jourfix_evidence_and_dependency_gates(self):
        import starter
        for role in (ARCH, ADMIN):
            plan = starter.resolve(ROOT, role)
            root = 'skills/tbo-jourfix/'
            policy = plan[root + 'SKILL.md']
            evidence = plan[root + 'references/evidence.md']
            self.assertIn('independent requests', policy)
            self.assertIn('transitive dependents', policy)
            self.assertIn('agent.log', evidence)
            self.assertIn('one-to-one', evidence)
            self.assertIn('not proof', evidence)
            self.assertIn('exact current target', policy)
            self.assertIn('Chat agreement', policy)
            self.assertIn('Do not retry', policy)
            routing = plan[root + 'references/routing.md']
            self.assertIn('shared problem class', routing)
            self.assertIn('a near miss', routing)
            self.assertIn('Reuse an equivalent pending proposal', routing)

    def test_triage_covers_unexpected_behavior_without_losing_host_guidance(self):
        import starter
        policy = starter.resolve(ROOT, ADMIN)['skills/tbo-linux-triage/SKILL.md']
        self.assertIn('description: Use when diagnosing abnormal Linux host or service behavior.', policy)
        self.assertEqual(policy.count('](references/sso-sessions.md)'), 1)
        self.assertIn('](references/host-outage-restart.md)', policy)

    def test_jourfix_replaces_reviewers_and_preserves_local_changes(self):
        import starter
        name = 'tbo-jourfix'
        self.assertIn(f'[`{name}`](examples/skills/{name}/SKILL.md)', (ROOT / 'README.md').read_text())
        prefix = f'skills/{name}/'
        expected = {'SKILL.md', 'references/evidence.md', 'references/skills.md',
                    'references/memory.md', 'references/routing.md'}
        for role in (ARCH, ADMIN, 'none'):
            files = starter.resolve(ROOT, role)
            self.assertEqual({key[len(prefix):] for key in files if key.startswith(prefix)},
                             set() if role == 'none' else expected, role)
        for previous in ('tbo-skill-reviewer', 'tbo-memory-reviewer'):
            self.assertFalse((ROOT / 'examples' / 'skills' / previous).exists())
        for path in sorted(expected):
            self.assert_skill_delivery(name, relative=path)

    def test_package_verification_delivery_preserves_operator_edits_and_deletion(self):
        self.assert_skill_delivery('tbo-linux-package-verification')

    def test_security_standards_delivery_preserves_operator_edits_and_deletion(self):
        self.assert_skill_delivery('tbo-security-standards-verification')

    def test_cross_component_delivery_is_architect_only_and_preserved(self):
        import starter
        key = 'skills/tbo-cross-component-configuration/SKILL.md'
        for role in (ADMIN, 'none'):
            self.assertFalse(key in starter.resolve(ROOT, role), role)
        self.assert_skill_delivery('tbo-cross-component-configuration', roles=(ARCH,))

    def test_backup_recovery_delivery_is_administrator_only_and_preserved(self):
        import starter
        key = 'skills/tbo-backup-recovery-verification/SKILL.md'
        for role in (ARCH, 'none'):
            self.assertFalse(key in starter.resolve(ROOT, role), role)
        self.assert_skill_delivery('tbo-backup-recovery-verification', roles=(ADMIN,))

    def test_git_preview_guide_is_linked_and_preserved(self):
        import starter
        name = 'tbo-workspace-git'
        relative = 'references/safe-previews.md'
        key = f'skills/{name}/{relative}'
        self.assertNotIn(key, starter.resolve(ROOT, 'none'))
        self.assertIn(f']({relative})', (ROOT / 'examples' / 'skills' / name / 'SKILL.md').read_text())
        self.assertIn(f'](../examples/{key})', (ROOT / 'docs/MANUAL_SKILLS.md').read_text())
        self.assert_skill_delivery(name, relative=relative)

    def test_storage_evidence_is_routed_to_existing_skills(self):
        import starter
        for role in (ARCH, ADMIN):
            plan = starter.resolve(ROOT, role)
            packages = plan['skills/tbo-linux-package-verification/SKILL.md']
            self.assertIn('dnf.rpm.log', packages)
        plan = starter.resolve(ROOT, ADMIN)
        triage = 'skills/tbo-linux-triage/references/'
        self.assertIn('](latency-and-storage.md)', plan[triage + 'host-outage-restart.md'])
        self.assertIn('zero completions', plan[triage + 'latency-and-storage.md'])
        recovery = plan['skills/tbo-backup-recovery-verification/references/recovery-coverage.md']
        self.assertIn('shared objects', recovery)
        self.assertIn('historical restore', recovery)
        self.assertIn('## VM storage migration', plan['skills/tbo-linux-change-safety/SKILL.md'])

    def test_linux_guides_are_linked_admin_only_and_preserved(self):
        import starter
        guides = {
            'tbo-linux-triage': ['host-outage-restart', 'sso-sessions',
                                 'ssh-authentication', 'mail-delivery', 'latency-and-storage'],
            'tbo-backup-recovery-verification': ['recovery-coverage'],
            'tbo-linux-change-safety': ['oidc-client-preflight', 'log-forwarder-rollout',
                                        'desktop-session-hooks', 'resolver-overrides'],
        }
        readme = (ROOT / 'README.md').read_text()
        manual = (ROOT / 'docs/MANUAL_SKILLS.md').read_text()
        for name, topics in guides.items():
            self.assertIn(f'[`{name}`](examples/skills/{name}/SKILL.md)', readme)
            skill = (ROOT / 'examples' / 'skills' / name / 'SKILL.md').read_text()
            for topic in topics:
                with self.subTest(topic=topic):
                    relative = f'references/{topic}.md'
                    key = f'skills/{name}/{relative}'
                    self.assertIn(f']({relative})', skill)
                    self.assertIn(f'](../examples/{key})', manual)
                    for role in (ARCH, 'none'):
                        self.assertNotIn(key, starter.resolve(ROOT, role))
                    self.assert_skill_delivery(name, roles=(ADMIN,), relative=relative)

    def assert_skill_delivery(self, name, roles=(ARCH, ADMIN), relative='SKILL.md'):
        import starter
        import starter_copy
        key = f'skills/{name}/{relative}'
        for role in roles:
            with self.subTest(role=role), tempfile.TemporaryDirectory() as tmp:
                files = starter.resolve(ROOT, role)
                self.assertTrue(key in files, f"Missing selected skill: {key}")
                source = (ROOT / 'examples' / key).read_bytes()
                home = Path(tmp)
                args = home, 'a' * 32, 'b' * 32, role, files
                starter_copy.deliver(*args)
                target = home / key
                self.assertEqual(target.read_bytes(), source)
                target.write_text('operator revision')
                starter_copy.deliver(*args)
                self.assertEqual(target.read_text(), 'operator revision')
                target.unlink()
                starter_copy.deliver(*args)
                self.assertFalse(target.exists())

    def test_optional_skills_are_checked_linked_and_not_seeded(self):
        import check_skill_contributions as checker
        import starter
        catalog = ROOT / 'post-setup/skills/optional'
        self.assertEqual(checker.check(catalog), [])
        names = {path.name for path in catalog.iterdir()}
        self.assertIn('tbo-ansible-galaxy-publishing', names)
        guides = {
            'tbo-ansible-galaxy-publishing': ('publisher-identity-and-import-exceptions',),
            'tbo-installer-testing': ('scenario-matrix', 'worked-example', 'recovery-example'),
            'tbo-tmux-team-shell': ('session-wizard', 'session-setup', 'controls', 'manual', 'examples', 'helper'),
            'tbo-git-publication-safety': ('publication-checks', 'reconciliation', 'practice-cases',
                                           'asset-verification'),
            'tbo-security-report-verification': ('coverage-and-counts', 'claims-and-delivery',
                                                 'worked-examples'),
            'tbo-documentation-workflow': ('sources-and-versions', 'procedures-and-media',
                                           'reader-review', 'worked-examples'),
            'tbo-skill-upstream-reviewer': ('comparison', 'privacy', 'review-and-approval',
                                            'worked-examples'),
        }
        for name, topics in guides.items():
            self.assertIn(name, names)
            guide = catalog / name
            for topic in topics:
                relative = f'references/{topic}.md'
                self.assertIn(f']({relative})', (guide / 'SKILL.md').read_text())
                self.assertIn(f'](optional/{name}/{relative})', (catalog.parent / 'README.md').read_text())
                self.assertTrue((guide / relative).is_file())
        for name in names:
            path = f'optional/{name}/SKILL.md'
            self.assertIn(f'[`{name}`](post-setup/skills/{path})', (ROOT / 'README.md').read_text())
            self.assertIn(f'[`{name}`]({path})', (catalog.parent / 'README.md').read_text())
            for role in ('none', ARCH, ADMIN):
                self.assertFalse(any(key.startswith(f'skills/{name}/')
                                     for key in starter.resolve(ROOT, role)))

    def test_catalog_workspace_and_feature_ownership(self):
        import installer
        import starter
        import starter_copy
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(ROOT / 'examples', root / 'examples')
            base = root / 'examples'
            path = base / 'profiles/bootstrap-profiles.json'
            catalog = json.loads(path.read_text())
            entry = catalog['profiles'][ARCH]
            entry['suggested_defaults'] = {'ansible_bootstrap': 'disabled'}
            (base / 'workspace/decisions').mkdir()
            (base / 'workspace/decisions/README.md').write_text('Decision notes')
            entry['workspace'] = ['decisions/README.md']
            path.write_text(json.dumps(catalog))
            self.assertEqual(starter.catalog(root)[ARCH]['suggested_defaults'], {'ansible_bootstrap': 'disabled'})
            files = starter.resolve(root, ARCH)
            starter_copy.validate_files(files)
            self.assertEqual(files['workspace/decisions/README.md'], 'Decision notes')
            self.assertNotIn('workspace/AGENTS.md', files)
            for invalid in ('ansible/README.md', '../outside', '/absolute', 'decisions//README.md'):
                entry['workspace'] = [invalid]
                path.write_text(json.dumps(catalog))
                with self.assertRaises(ValueError):
                    starter.resolve(root, ARCH)
                with self.assertRaises(ValueError):
                    starter_copy.validate_files({'workspace/' + invalid: 'bad'})
            for role in (ARCH, 'none'):
                for switch in ('enabled', 'disabled'):
                    objects = installer.render({**BASE, 'installation_id': 'a' * 32, 'starter_role': role,
                                                'ansible_bootstrap': switch})
                    addons = [x for x in objects if x['kind'] == 'ConfigMap' and 'templates.json' in x.get('data', {})]
                    self.assertEqual(len(addons), int(switch == 'enabled'))
                    if addons:
                        templates = json.loads(addons[0]['data']['templates.json'])
                        self.assertIn('workspace/ansible/README.md', templates)
                        self.assertEqual({key for key in templates if key.startswith('skills/')},
                                         {'skills/tbo-ansible/SKILL.md'})

    def test_menu_revisit_back_and_saved_summary(self):
        import contextlib
        import io
        from types import SimpleNamespace

        import installer
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ', {'TERM':'xterm'}, clear=True):
            base = Path(d)
            source = base / 'answers.json'
            source.write_text(json.dumps({k:v for k,v in BASE.items() if k not in ('ansible_bootstrap','ssh_keygen')}))
            dst = base / 'private/config.json'
            selected = iter(['Starter', ARCH, 'Options', 'Options', 'Review and save', 'Review and save'])
            out = io.StringIO()
            with (patch('setup_screen.session', return_value=contextlib.nullcontext(None)),
                  contextlib.redirect_stdout(out), patch.object(out, 'isatty', return_value=True),
                  patch.object(sys.stdin, 'isatty', return_value=True), patch('walkthrough.discover', return_value=[]),
                  patch('choice_menu.choose', side_effect=lambda *a: next(selected)),
                  patch('builtins.input', side_effect=['disabled', ':back', '', 'disabled', '', '', 'yes'])):
                installer.configure(SimpleNamespace(config=dst, source=source, non_interactive=False))
            saved = json.loads(dst.read_text())
            self.assertEqual((saved['starter_role'], saved['ansible_bootstrap'], saved['ssh_keygen']),
                             (ARCH, 'enabled', 'disabled'))
            fields = json.JSONDecoder().raw_decode(out.getvalue().split('Saved configuration\n')[-1].split('fields):\n')[1])[0]
            self.assertEqual(fields, {k:v for k,v in saved.items() if k in installer.OPERATOR_FIELDS})

    def test_overview_redaction_and_incomplete_save_refusal(self):
        import contextlib
        import io
        from types import SimpleNamespace

        import installer
        from setup_screen import overview
        rows = overview({'public_url':'https://user:DO-NOT-PRINT@example.invalid', 'mode':'oidc'},
                        {'none':'Stock Hermes'}, installer.FIELDS + installer.EXTRA['oidc'])
        self.assertNotIn('DO-NOT-PRINT', str(rows))
        self.assertIn(('issuer', '*Issuer: <missing>'), rows['Authentication / SSO'])
        self.assertIn(('ssh_target', 'Execution: local'), rows['Context'])
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ', {'TERM':'xterm'}, clear=True):
            dst = Path(d) / 'private/config.json'
            out = io.StringIO()
            with (patch('setup_screen.session', return_value=contextlib.nullcontext(None)),
                  contextlib.redirect_stdout(out), patch.object(out,'isatty', return_value=True),
                  patch.object(sys.stdin,'isatty', return_value=True),
                  patch('choice_menu.choose', side_effect=['Review and save','Cancel']),
                  patch('builtins.input', return_value=''), self.assertRaisesRegex(ValueError, 'cancelled')):
                installer.configure(SimpleNamespace(config=dst, source=None, non_interactive=False))
            self.assertIn('Cannot save: Missing required configuration:', out.getvalue())
            self.assertFalse(dst.exists())

    def test_selected_only_and_unsafe_sources(self):
        import starter
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(ROOT / 'examples', root / 'examples')
            profile = root / 'examples/profiles' / ARCH
            selection = profile.parent / 'bootstrap-profiles.json'
            catalog = json.loads(selection.read_text())

            def set_names(names):
                catalog['profiles'][ARCH]['skills'] = names
                selection.write_text(json.dumps(catalog))
            name = 'tbo-workspace-manager'
            set_names([name])
            shared = root / 'examples/skills' / name
            other = profile / 'skills' / name
            shutil.copytree(shared, other)
            with self.assertRaises(ValueError) as err:
                starter.resolve(root, ARCH)
            for source in (str(shared), str(other), ARCH):
                self.assertIn(source, str(err.exception))
            shutil.rmtree(other)
            for invalid, reason in (([name, name], 'duplicate'), (['../outside'], 'invalid skill name'),
                                    (['tbo-ansible'], 'exclusively'), (['tbo-not-present'], 'missing')):
                set_names(invalid)
                with self.assertRaisesRegex(ValueError, reason):
                    starter.resolve(root, ARCH)
            set_names([name])
            (shared / 'link').symlink_to('/dev/null')
            with self.assertRaisesRegex(ValueError, 'symlinks are not allowed'):
                starter.resolve(root, ARCH)

    def test_choose_once_no_tool_changes_or_existing_audit(self):
        from types import SimpleNamespace

        import installer
        import starter
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ', {}, clear=True):
            base = Path(d)
            source = base / 'answers.json'
            source.write_text(json.dumps({**BASE, 'ansible_bootstrap': 'disabled', 'ssh_keygen': 'enabled', 'starter_role': ADMIN}))
            dst = base / 'private/config.json'
            args = SimpleNamespace(config=dst, source=source, non_interactive=False)
            # Isolate the prompt/precedence contract; test_shipping_bundles checks the catalog.
            with (patch('walkthrough.discover', return_value=[]),
                  patch('builtins.input', side_effect=['architect'] + [''] * 13 + ['yes']),
                  patch.object(starter, 'resolve', return_value={'SOUL.md': 'sample'}) as preflight):
                installer.configure(args)
            preflight.assert_called_once_with(ROOT, ARCH)
            saved = json.loads(dst.read_text())
            self.assertEqual((saved['starter_role'], saved['ansible_bootstrap'], saved['ssh_keygen']), (ARCH, 'disabled', 'enabled'))
            args.non_interactive = True
            with self.assertRaises(ValueError):
                installer.configure(args)
            args.source = None
            with patch.object(starter, 'resolve', side_effect=AssertionError('existing content audit')):
                installer.configure(args)
            self.assertEqual(saved, json.loads(dst.read_text()))
