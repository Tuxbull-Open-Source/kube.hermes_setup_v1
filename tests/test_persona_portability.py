"""Offline portability contracts across the snapshot, review and writer boundaries."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from test_persona_import import installer, package, pi, ps, view
import persona_browser as browser
import persona_cli as cli
import persona_writer as writer


class Portability(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        (self.home / '.hermes-setup-id').write_bytes(b'id')
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def test_import_preview_reports_missing_source_components(self):
        source = ps.new_snapshot('source', components=[ps.file_record('SOUL.md', b'private-body')])
        target = ps.new_snapshot('target')
        inventory = view()
        with patch.object(pi.journal, 'pending', return_value=None), \
             patch.object(pi, 'inventory', return_value=inventory), \
             patch.object(pi, 'identity', return_value=inventory.target), \
             patch.object(pi, 'capture', return_value=target), \
             patch.object(pi, 'protect') as protect, patch.object(pi, 'apply') as apply, \
             patch('sys.stdin', io.StringIO('m\nq\n')):
            pi.review(installer, self.home, None, dict(context='offline', namespace='target'), source)
        protect.assert_not_called()
        apply.assert_not_called()
        preview = self.output.getvalue()
        self.assertIn('Activity counters reset', preview)
        self.assertNotIn('private-body', preview)
        for path in ('memories/USER.md', 'memories/MEMORY.md'):
            self.assertIn(path, preview)

    def test_import_rejects_dedicated_files_before_target_lookup(self):
        path = self.home / 'input.json'
        args = SimpleNamespace(persona_command='import', file=path)
        for name in ('auth.json', 'proxy_token', 'refs/api_key.txt', 'credentials', '../escape', '.env'):
            with self.subTest(name=name):
                item = package()
                item['files'].append(ps.file_record(name, b'synthetic-only'))
                path.write_text(json.dumps(ps.new_snapshot('source', skills=[item])))
                with patch.object(cli, 'load_target', side_effect=AssertionError('target lookup')), \
                     self.assertRaises(installer.InputError):
                    cli.run_persona(installer, self.home, None, args)
        self.assertNotIn('synthetic-only', self.output.getvalue())

    def test_partial_handover_distinguishes_disabled_enabled_and_unknown_mcp(self):
        target = ps.new_snapshot('target')
        item = package('demo')
        item['omissions'].append(dict(path='guide.pdf', reason='binary'))
        source = ps.new_snapshot('source', skills=[item, package('skipme')],
                                 components=[ps.file_record('SOUL.md', b'private-body')])
        reports = []
        for enabled in (False, True, None):
            server = dict(name='example', transport='stdio', enabled=enabled, tools=['lookup'])
            source['capabilities'] = dict(mcp=[server])
            ps.validate_snapshot(source)
            rows = pi.proposals(source, target, view(), clone=False)
            with patch('sys.stdin', io.StringIO('3\ns\nh\np\n')):
                request = pi._select(rows, source, target)
            self.assertEqual(request['skills'], ['demo'])
            report = request['handover']
            for label in ('Import: demo', 'Skip: skipme', 'demo/guide.pdf', 'example', 'lookup'):
                self.assertIn(label, report)
            self.assertNotIn('private-body', report)
            reports.append(report)
        self.assertEqual(len(set(reports)), 3, 'Handover loses recorded MCP activation state')

    def test_whole_file_choices_in_both_modes(self):
        paths = ('memories/USER.md', 'memories/MEMORY.md')
        new = 'ä\r\nno final newline'.encode()
        source = ps.new_snapshot('source', components=[ps.file_record(p, new) for p in paths])
        target = ps.new_snapshot('target', components=[ps.file_record(p, b'old') for p in paths],
                                 capabilities=dict(user_char_limit=1375, memory_char_limit=2200))
        for clone in (False, True):
            for selected in (0, 1):
                with self.subTest(clone=clone, selected=selected):
                    home = self.home / f'{clone}-{selected}'
                    (home / 'memories').mkdir(parents=True)
                    (home / '.hermes-setup-id').write_bytes(b'id')
                    for path in paths:
                        (home / path).write_bytes(b'old')
                    rows = pi.proposals(source, target, view(), clone=clone)
                    self.assertEqual(rows[0].action, 'Skip' if clone else 'Review')
                    answers = '1\ny\n2\nk\np\n' if selected == 0 else '1\nk\n2\ny\np\n'
                    with patch('sys.stdin', io.StringIO(answers)):
                        request = pi._select(rows, source, target)
                    self.assertEqual(request['components'], [paths[selected]])
                    self.assertIsNone(request['handover'])
                    writer.apply(home, 'id', request)
                    self.assertEqual((home / paths[selected]).read_bytes(), new)
                    self.assertEqual((home / paths[1 - selected]).read_bytes(), b'old')
                    self.assertFalse((home / 'PERSONA_HANDOVER.md').exists())

    def test_diff_distinguishes_unknown_and_empty_mcp_inventory(self):
        server = dict(name='example', transport='stdio', enabled=False, tools=None)
        known = ps.new_snapshot('known', capabilities=dict(mcp=[server], toolsets=[], addons=[]))
        for inventory, state in ((None, 'Unknown'), ([], 'Removed')):
            other = ps.new_snapshot('other', capabilities=dict(mcp=inventory, toolsets=[], addons=[]))
            with self.subTest(state=state), redirect_stdout(io.StringIO()) as out:
                browser.compare_snapshots(known, other, json_output=True)
                report = json.loads(out.getvalue())
                self.assertEqual(report['counts'][state], 1)
                self.assertEqual(report['differences'], int(state == 'Removed'))
                self.assertNotIn('example', out.getvalue())

    def test_activity_reset_for_new_and_replaced_only(self):
        stamp = '2025-01-02T03:04:05Z'
        counts = ('use_count', 'view_count', 'patch_count')
        events = ('last_used', 'last_viewed', 'last_patched')
        stats = {**dict.fromkeys(counts, 8), **dict.fromkeys(events, stamp)}
        local = {**dict.fromkeys(counts, 3), **{key + '_at': stamp for key in events}}
        source = ps.new_snapshot('source', skills=[dict(package(name), stats=stats)
                                 for name in ('new', 'replace', 'keep', 'skip')])
        source = ps.decode_snapshot(ps.encode_snapshot(source))
        for clone in (False, True):
            with self.subTest(clone=clone):
                home = self.home / str(clone)
                store = home / 'skills'
                old = [package(name, 'original') for name in ('replace', 'keep', 'skip', 'unrelated')]
                for item in old:
                    folder = store / item['path']
                    folder.mkdir(parents=True)
                    (folder / 'SKILL.md').write_text(item['files'][0]['text'])
                (home / '.hermes-setup-id').write_bytes(b'id')
                ledger = store / '.usage.json'
                ledger.write_text(json.dumps({item['path']: local for item in old}))
                target = ps.new_snapshot('target', skills=old)
                rows = pi.proposals(source, target, view(*old), clone=clone)
                for row, decision in zip(rows[1:], ('Replace', 'Keep', 'Skip'), strict=True):
                    row.action = decision
                request = pi.request_for(source, target, rows, handover=False)
                self.assertEqual(request['skills'], ['new', 'replace'])
                # This in-process test exercises the ledger, not the isolated native loader.
                with patch.object(writer, 'disabled_names', return_value=set()), \
                        patch.object(writer, 'qualify_modules', return_value=writer._NATIVE_MODULES['1.1.1']):
                    writer.apply(home, 'id', request)
                result = json.loads(ledger.read_bytes())
                for name in ('keep', 'skip', 'unrelated'):
                    self.assertEqual(result[name], local)
                for name in ('new', 'replace'):
                    for key in counts:
                        self.assertEqual(result[name][key], 0)
                    for key in events:
                        self.assertIsNone(result[name].get(key + '_at'))

    def test_export_warns_before_capture_without_logging_body(self):
        raw = 'synthetic-token-ä\r\nno final newline'.encode()
        source = ps.new_snapshot('source', components=[ps.file_record('SOUL.md', raw)])
        output = self.home / 'export.json'

        def acquire(*args, **kwargs):
            self.assertIn('Unencrypted', self.output.getvalue())
            self.assertIn('persona inspect FILE', self.output.getvalue())
            self.assertFalse(output.exists())
            return source

        with patch.object(cli, 'load_target', return_value={}), patch('persona_capture.capture', acquire):
            self.assertEqual(cli.export(installer, self.home, None, output=output), 0)
        self.assertNotIn('synthetic-token', self.output.getvalue())
        self.assertEqual(ps.read_snapshot(output)['components'][0]['text'].encode(), raw)
