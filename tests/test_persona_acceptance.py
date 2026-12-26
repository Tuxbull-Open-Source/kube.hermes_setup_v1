"""MS7-26..28: offline operator contracts with disposable persona data."""
import argparse
import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_persona_import import installer, package, pi, ps, snapshot, view
import persona_capture as capture
import persona_cli as cli
import persona_journal as journal
import persona_manager as manager
import persona_protection as protection
import persona_recover as recover
import persona_writer as writer


class Acceptance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / 'instance.json'
        self.config = dict(namespace='demo', context='fixture', installation_id='synthetic')
        self.enterContext(patch.dict(os.environ, {'HOME': str(self.root / 'user')}, clear=True))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_capture_trusts_only_clean_exact_installer_tag_not_gateway_claim(self):
        config = dict(self.config, image='example.invalid/image:v1.2.3')
        doc = ps.new_snapshot('demo', capabilities=dict(installer_version='9.9.9'))
        for tag, dirty, expected in [('v0.8.0', '', '0.8.0'), ('', '', None), ('v0.8.0', ' M lib/x.py', None),
                                     ('v1.2-fake', '', None), ('v0.8.0\nv0.8.1', '', None)]:
            with self.subTest(tag=tag, dirty=dirty), patch('skill_inspect._git', side_effect=[
                    str(self.root), 'a' * 40, dirty, tag]), \
                    patch.object(capture.skill_catalog, 'InitialSelection') as selection, \
                    patch.object(capture.skill_live, 'identity', return_value='same'), \
                    patch.object(capture, 'gateway', return_value=ps.encode_snapshot(doc).decode()):
                selection.return_value.entries = {}
                saved = capture.capture(installer, self.root, config)
                self.assertEqual(saved['capabilities']['installer_version'], expected)
                self.assertEqual(saved['capabilities']['hermes_version'], '1.2.3')

    def test_activation_preview_tracks_choices_and_blocked_status_in_both_modes(self):
        previous = [package('on', enabled=False), package('off'), package('blocked', enabled=False)]
        incoming = snapshot(package('on'), package('off', enabled=False), package('blocked', enabled=None),
                            package('new', enabled=False))
        before = snapshot(*previous)
        for clone in (False, True):
            with self.subTest(clone=clone), patch('sys.stdin', io.StringIO('1\nk\np\n')), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                rows = pi.proposals(incoming, before, view(*previous), clone=clone)
                request = pi._select(rows, incoming, before)
                preview = out.getvalue()
                self.assertIn('current: disabled | requested: enabled | expected: enabled', preview)
                self.assertIn('current: disabled | requested: enabled | expected: disabled', preview)
                self.assertIn('current: enabled | requested: disabled | expected: disabled', preview)
                self.assertIn('current: disabled | requested: unknown | expected: disabled', preview)
                self.assertIn('current: absent | requested: disabled | expected: disabled', preview)
                self.assertEqual(request['activation'], {'off': False, 'new': False})
                self.assertEqual(request['skills'], ['new'])

    def test_import_reports_version_direction_without_blocking_selection(self):
        source = snapshot(soul='example')
        source['capabilities'] = dict(installer_version='0.8.0', hermes_version='1.0.10')
        inventory = view()
        for version, direction in [('1.0.9', 'older'), ('1.0.11', 'newer'), ('release-x', 'unknown')]:
            with self.subTest(version=version), patch.object(pi, 'inventory', return_value=inventory), \
                    patch.object(pi, 'identity', return_value=inventory.target), \
                    patch.object(pi, 'capture', return_value=ps.new_snapshot('demo', capabilities=dict(
                        installer_version='0.7.0', hermes_version=version))), \
                    patch.object(pi, 'protect') as protect, patch.object(pi, 'apply') as apply, \
                    patch('sys.stdin', io.StringIO('c\nq\n')), contextlib.redirect_stdout(io.StringIO()) as out:
                pi.review(installer, self.root, self.path, self.config, source)
                protect.assert_not_called()
                apply.assert_not_called()
                preview = out.getvalue().lower()
                self.assertIn('soul.md', preview)
                self.assertIn(direction, preview)
                if direction == 'older':
                    self.assertIn('warning', preview)
                if direction == 'unknown':
                    self.assertNotRegex(preview, 'older|newer')
                for value in ('0.8.0', '0.7.0', '1.0.10', version):
                    self.assertIn(value, preview)

    def test_destination_only_files_do_not_require_replacement(self):
        for clone in (False, True):
            for enabled in (False, True):
                previous = package(enabled=not enabled)
                previous['files'].append(ps.file_record('notes.md', b'local only'))
                before, incoming = snapshot(previous), snapshot(package(enabled=enabled))
                with self.subTest(clone=clone, enabled=enabled):
                    rows = pi.proposals(incoming, before, view(previous), clone=clone)
                    self.assertEqual(rows[0].action, 'Activate' if enabled else 'Deactivate')
                    with patch('sys.stdin', io.StringIO('p\n')):
                        request = pi._select(rows, incoming, before)
                    self.assertEqual(request['skills'], [])
                    self.assertEqual(request['activation'], {'demo': enabled})

    def test_custom_replacement_requires_diff_not_just_yes(self):
        previous = package(text='local')
        before, incoming = snapshot(previous), snapshot(package(text='incoming'))
        rows = pi.proposals(incoming, before, view(previous), clone=False)
        self.assertEqual(rows[0].action, 'Review')
        with patch('sys.stdin', io.StringIO('1\ny\np\nq\n')):
            self.assertIsNone(pi._select(rows, incoming, before))
        self.assertNotIn('incoming', self.output.getvalue())

    def test_private_package_diff_then_individual_approval(self):
        for origin in ('Custom', 'Stock', 'TBO'):
            previous = package(text='local-body', source=origin)
            inventory = view(previous)
            inventory.sources = {'demo': origin}
            if origin == 'TBO':
                inventory.entries['demo'] = True
            item = package(text='replacement-body', source=origin)
            previous['files'].append(ps.file_record('retained.md', b'destination-only'))
            item['files'].append(ps.file_record('notes.md', b'added-file'))
            before, incoming = snapshot(previous), snapshot(item)
            for keys, expected in [('1\nd\nq\np\nq\n', False), ('1\nd\nb\ny\np\n', True)]:
                with self.subTest(origin=origin, keys=keys), patch('sys.stdin', io.StringIO(keys)), \
                        contextlib.redirect_stdout(io.StringIO()) as out:
                    rows = pi.proposals(incoming, before, inventory, clone=True)
                    request = pi._select(rows, incoming, before)
                    self.assertIn('-local-body', out.getvalue())
                    self.assertIn('+replacement-body', out.getvalue())
                    self.assertIn('+added-file', out.getvalue())
                    self.assertNotIn('destination-only', out.getvalue())
                    if expected:
                        self.assertEqual(request['skills'], ['demo'])
                    else:
                        self.assertIsNone(request)

    def test_partial_diff_cannot_authorize_replacement(self):
        previous = package(text='local')
        before, incoming = snapshot(previous), snapshot(package(text='a' * (512 * 1024 + 1)))
        rows = pi.proposals(incoming, before, view(previous), clone=False)
        with patch('sys.stdin', io.StringIO('1\nd\nb\ny\np\nq\n')):
            self.assertIsNone(pi._select(rows, incoming, before))
        self.assertIn('diff omitted', self.output.getvalue())

    def test_clone_profile_opt_in_and_migration_default_reach_disk(self):
        user = 'memories/USER.md'
        source = ps.new_snapshot('source', components=[ps.file_record(user, b'profile'),
                                                       ps.file_record('SOUL.md', b'persona')])
        before = ps.new_snapshot('demo', capabilities={'user_char_limit': 1375})
        for name, clone, keys, selected in [('clone', True, 'p', False), ('opt-in', True, '1\ny\np', True),
                                             ('migration', False, 'p', True)]:
            with self.subTest(name=name), patch('sys.stdin', io.StringIO(keys + '\n')):
                home = self.root / name
                home.mkdir()
                (home / '.hermes-setup-id').write_text('synthetic')
                chat = home / 'state.db'
                chat.write_bytes(b'chat sentinel')
                rows = pi.proposals(source, before, view(), clone=clone)
                request = pi._select(rows, source, before)
                self.assertEqual(writer.apply(home, 'synthetic', request), 'OK')
                self.assertEqual((home / 'SOUL.md').read_bytes(), b'persona')
                if selected:
                    self.assertEqual((home / user).read_bytes(), b'profile')
                else:
                    self.assertFalse((home / user).exists())
                self.assertEqual(chat.read_bytes(), b'chat sentinel')

    def test_partial_publish_repaired_from_retained_setup_snapshot(self):
        home = self.root / 'offline'
        home.mkdir()
        (home / '.hermes-setup-id').write_text('synthetic')
        soul = home / 'SOUL.md'
        soul.write_bytes(b'previous')
        before, incoming = snapshot(soul='previous'), snapshot(soul='new')
        with patch('sys.stdin', io.StringIO('\n')), patch.object(protection, 'velero_summary', return_value='unknown'):
            saved = protection.protect(installer, self.root, self.config, before, incoming)
        request = dict(before=before, incoming=incoming, components=['SOUL.md'], skills=[],
                       activation={}, handover='not reached')
        journal.prepare(installer, request, saved)
        publish = writer.publish

        def interrupt(*args):
            publish(*args)
            raise InterruptedError('first file published')

        with self.assertRaisesRegex(InterruptedError, 'first file published'), \
                journal.operation(installer, self.path, self.config, view().target, request), \
                patch.object(writer, 'publish', interrupt):
            writer.apply(home, 'synthetic', request)
        self.assertEqual(soul.read_bytes(), b'new')
        self.assertFalse((home / 'PERSONA_HANDOVER.md').exists())
        record = journal.pending(installer, self.path)
        self.assertEqual(record['test'], 'Passed')
        marker = (home / writer.MARKER).read_bytes()
        doc = ps.read_snapshot(saved, expected=tuple(record['snapshot_identity']))
        self.assertEqual(doc, before)
        with self.assertRaises(writer.ValidationError):
            recover._restore(home, 'synthetic', record, incoming)
        self.assertEqual(soul.read_bytes(), b'new')
        result = recover._restore(home, 'synthetic', record, doc)
        self.assertEqual(result, {'restored': ['SOUL.md'], 'retained': []})
        self.assertEqual(soul.read_bytes(), b'previous')
        self.assertEqual((home / writer.MARKER).read_bytes(), marker)
        self.assertEqual(journal.pending(installer, self.path), record)
        self.assertEqual([r['path'] for r in ps.list_snapshots(self.root)], [saved])

    def test_export_from_elsewhere_and_same_name_manager_selection(self):
        setup, other = self.root / 'one', self.root / 'two'
        setup.mkdir()
        other.mkdir()
        parser = argparse.ArgumentParser()
        cli.configure_parser(parser.add_subparsers())
        command = ['persona', 'export']
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            parser.parse_args(command + ['--global', '--output', 'both.json'])
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(ps.list_snapshots(setup), [])
        self.assertEqual(list(setup.iterdir()), [])
        self.assertFalse(Path.home().exists())
        name = 'persona-demo-20260304T050607Z.json'
        local = setup / 'personas' / name
        shared = Path.home() / '.local/share/hermes-personas' / name
        explicit = self.root / 'explicit.json'
        docs = {}

        def capture(app, root, config, *, note):
            docs[note] = ps.new_snapshot('demo', exported_at='2026-03-04T05:06:07Z', note=note,
                                         components=[ps.file_record('SOUL.md', note.encode())])
            return docs[note]

        with contextlib.chdir(self.root), patch.object(cli, 'load_target', return_value=self.config), \
                patch('persona_capture.capture', capture):
            expected = set()
            for note, options, dest in [('local', [], local), ('shared', ['--global'], shared),
                                        ('external', ['--output', explicit.name], explicit)]:
                args = parser.parse_args(command + options + ['--note', note])
                self.assertEqual(cli.run_persona(installer, setup, self.path, args), 0)
                expected.add(dest)
                self.assertEqual({p for p in self.root.rglob('*') if p.is_file()}, expected)
                self.assertEqual(ps.read_snapshot(dest), docs[note])
                self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
        for folder in (local.parent, shared.parent):
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        ps.write_snapshot(snapshot(soul='other'), root=other)
        nested = local.parent / 'nested'
        nested.mkdir()
        ps.write_snapshot(snapshot(soul='nested'), output=nested / name)
        (local.parent / 'link.json').symlink_to(explicit)
        self.assertEqual([r['note'] for r in ps.list_snapshots(other)], [None, 'shared'])
        rows = ps.list_snapshots(setup)
        self.assertEqual([manager.label(r) for r in rows], ['Setup/' + name, 'Global/' + name])
        for row, note, opposite in zip(rows, ['local', 'shared'], ['shared', 'local'], strict=True):
            with patch('persona_browser.inspect_snapshot') as inspect, \
                    patch.object(manager, 'choose', return_value=(0, '')), \
                    patch('persona_browser.compare_snapshots') as compare, \
                    patch.object(manager, 'load_target', return_value=self.config), patch.object(pi, 'review') as review:
                for action in ('v', 'o', 'i'):
                    manager.act(installer, setup, self.path, row, rows, action)
                self.assertEqual(inspect.call_args.args[0], docs[note])
                self.assertEqual(compare.call_args.args, (docs[note], docs[opposite]))
                self.assertEqual(review.call_args.args[-1], docs[note])
        self.assertEqual(ps.list_snapshots(setup), rows)
