"""Synthetic offline browser sessions; no agent or installation required."""
from contextlib import nullcontext, redirect_stdout
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
import persona_snapshot as ps

STAMP = '2025-01-02T03:04:05Z'


def fixture():
    return ps.new_snapshot('sample', note='private-note', exported_at=STAMP,
                           capabilities={'hermes_version': 'v1', 'toolsets': ['shell']},
                           components=[ps.file_record('SOUL.md', b'private-soul')],
                           skills=[{'path': 'cat/demo', 'source': 'Custom', 'enabled': False,
                                    'stats': {'use_count': 0, 'last_used': STAMP},
                                    'files': [ps.file_record('SKILL.md', b'private-body\x1b[2J', STAMP)],
                                    'omissions': [{'path': 'help.pdf', 'reason': 'binary'}]}])


class Browser(unittest.TestCase):
    def display(self, *docs, keys='', **options):
        import persona_browser as browser
        fn = browser.inspect_snapshot if len(docs) == 1 else browser.compare_snapshots
        before = json.dumps(docs)
        with patch('sys.stdin', io.StringIO(keys)), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(fn(*docs, **options), 0)
        self.assertEqual(json.dumps(docs), before)
        return out.getvalue()

    def frames(self, *docs, keys, size=(24, 100), **options):
        import curses
        from unittest.mock import Mock
        import persona_browser as browser
        screen = Mock(c=curses, colors={'review': 101, 'ready': 102, 'locked': 103})
        screen.win.getmaxyx.return_value = size
        screen.win.get_wch.side_effect = keys
        with patch.object(browser, '_terminal', return_value=nullcontext(screen)):
            self.display(*docs, nested=True, **options)
        return [call.args[0] for call in screen.draw.call_args_list]

    def test_inspection_chrome_and_return(self):
        import curses
        summary, skills, ordered, detail, returned = self.frames(fixture(), keys='so\nbq')
        self.assertEqual(ordered, returned)
        for frame in (summary, skills, ordered, detail):
            self.assertEqual(len(frame), 24)
            self.assertIn('TBO PERSONA MANAGER', frame[0][0])
            self.assertEqual(frame[0][1], curses.A_BOLD)
            text = '\n'.join(line for line, _ in frame)
            self.assertNotIn('private-', text)
            self.assertRegex(text, 'ACTIONS.*│.*STATUS')
            self.assertIn('Esc', text)
        self.assertIn(('> cat/demo  Custom  limited', curses.A_REVERSE), skills)
        self.assertIn('Order: Source', str(ordered))
        self.assertIn('Usage Count: 0', str(detail))

    def test_summary(self):
        doc = fixture()
        text = self.display(doc, json_output=True, size=1200)
        self.assertEqual(json.loads(text), ps.summary(doc, size=1200))
        self.assertNotIn('private-', text)
        doc['components'][0]['text'] = 'bad'
        with self.assertRaises(ps.SnapshotError):
            self.display(doc, json_output=True)

    def test_skill_order_keeps_package_and_shows_capture_state(self):
        doc = fixture()
        doc['skills'].append(dict(doc['skills'][0], path='cat/another', source='Stock', omissions=[]))
        summary, names, source = self.frames(doc, keys='soq')
        self.assertIn('> cat/another', str(names))
        self.assertIn(('  cat/demo  Custom  limited', 101), names)
        self.assertIn('> cat/another', str(source))
        self.assertIn('Order: Source', str(source))
        self.assertIn('O Sort', str(source))

    def test_selection_only(self):
        keys = 'd\nb\ns\no\nf\nf\nf\nf\n/demo\n\n'
        text = self.display(fixture(), keys=keys)
        for item in ('hermes-persona', 'v1', 'shell', 'cat/demo', 'Usage Count: 0',
                     'Last Used: ' + STAMP, 'SHA-256 OK', 'help.pdf', 'limited'):
            self.assertIn(item, text)
        self.assertNotIn('private-', text)
        text = self.display(fixture(), keys=keys+'\nw\n/body\nb\nb\nb\nm\n\nq\n')
        self.assertIn(r'private-body\x1b[2J', text)
        self.assertNotIn('\x1b', text)
        self.assertIn('private-soul', text)
        self.assertIn('Column', text)

    def test_comparison_direction_styles_and_filters(self):
        left, right = fixture(), fixture()
        right['components'] = [ps.file_record('SOUL.md', b'changed')]
        right['skills'][0]['enabled'] = True
        changes, all_rows = self.frames(left, right, keys='fq')
        self.assertIn('COMPARE', changes[0][0])
        self.assertIn('First snapshot (sample) -> Second snapshot (sample)', changes[1][0])
        self.assertIn(('  Modified Activation cat/demo: False -> True', 101), changes)
        self.assertIn('Filter: Differences', str(changes))
        self.assertIn('Differences: 2', str(changes))
        self.assertIn('Identical skills/cat/demo/SKILL.md', str(all_rows))
        self.assertNotIn('private-', str(all_rows))

    def test_comparison_summary(self):
        left, right = fixture(), fixture()
        right['skills'][0]['stats'] = {'use_count': 99}
        right['skills'][0]['files'][0]['mtime'] = None
        def summary(a, b):
            text = self.display(a, b, json_output=True)
            self.assertNotRegex(text, 'private-|use_count|last_used|Usage Count|Last Used')
            return json.loads(text)
        self.assertEqual(summary(left, right)['differences'], 0)
        skill = right['skills'][0]
        skill['enabled'] = True
        skill['omissions'].clear()
        skill['files'].append(ps.file_record('new', b'private-add\n'))
        skill['files'].append(ps.file_record('help.pdf', b'not binary'))
        right['components'] = [ps.file_record('SOUL.md', b'changed')]
        right['capabilities']['toolsets'] = None
        for a, b, state in ((left, right, 'Added'), (right, left, 'Removed')):
            info = summary(a, b)
            self.assertEqual(info['counts'][state], 1)
            self.assertEqual(info['counts']['Excluded'], 1)
            self.assertGreaterEqual(info['counts']['Unknown'], 1)
            self.assertEqual(info['counts']['Modified'], 2)
            self.assertEqual(info['differences'], 3)
        skill['source'] = 'Stock'
        self.assertGreaterEqual(summary(left, right)['counts']['Conflict'], 1)
        right['schema'] = 999
        with self.assertRaises(ps.SnapshotError):
            summary(left, right)

    def test_private_diff_chrome_and_navigation(self):
        left, right = fixture(), fixture()
        right['components'] = [ps.file_record('SOUL.md', b'changed')]
        with patch('persona_browser.sc._draw') as draw, patch.dict('os.environ', NO_COLOR='1'):
            before, after = self.frames(left, right, keys='\nwbq')
        self.assertEqual(before, after)
        self.assertEqual(draw.call_count, 2)
        for call in draw.call_args_list:
            rows = call.args[1]
            self.assertEqual(len(rows), 24)
            text = '\n'.join(''.join(s for s, _ in row) for row in rows)
            self.assertIn('Private | First snapshot (sample) -> Second snapshot (sample)', text)
            self.assertIn('-private-soul', text)
            self.assertRegex(text, 'ACTIONS.*│.*STATUS')
            self.assertIn('Rows 1-', text)
        self.assertIn('Column 1', text)

    def test_compact_live_comparison_keeps_direction(self):
        left, right = fixture(), fixture()
        right['components'] = [ps.file_record('SOUL.md', b'changed')]
        with patch('persona_browser.sc._draw') as draw, patch.dict('os.environ', NO_COLOR='1'):
            menu, = self.frames(left, right, keys='\nq', size=(6, 32), live=True)
        self.assertIn('First -> Live agent', menu[0][0])
        viewer = draw.call_args.args[1]
        self.assertEqual(len(viewer), 6)
        self.assertIn('Private | First -> Live agent', viewer[0][0][0])

    def test_explicit_diff(self):
        a, b = fixture(), fixture()
        b['skills'][0]['files'][0] = ps.file_record('SKILL.md', b'new\nmore\n')
        text = self.display(a, b)
        self.assertIn('First snapshot', text)
        self.assertIn('Modified skills/cat/demo/SKILL.md +2 -1', text)
        self.assertNotRegex(text, 'private-|Usage Count|Identical SOUL')
        text = self.display(a, b, keys='f\n/skill.md\n\nq\n')
        self.assertIn('Identical SOUL.md', text)
        self.assertIn(r'-private-body\x1b[2J', text)
        self.assertIn('+new', text)
        self.assertNotIn('\x1b', text)
        b['skills'][0]['files'][0] = ps.file_record('SKILL.md', b'z' * 524289)
        text = self.display(a, b, keys='\nq\n')
        self.assertIn('Too large', text)
        self.assertNotIn('private-body', text)

    def test_partial_evidence_and_dependency_changes(self):
        a, b = fixture(), fixture()
        for doc in (a, b):
            doc['capabilities']['mcp'] = [{'name': 'demo', 'tools': ['one', 'two'],
                                           'transport': 'stdio', 'enabled': False}]
        b['capabilities']['mcp'][0].update(tools=['two', 'one'], enabled=True)
        b['skills'][0]['files'].clear()
        b['skills'][0]['omissions'].append({'path': 'SKILL.md', 'reason': 'read_error'})
        text = self.display(a, b)
        self.assertIn('Modified MCP demo enabled', text)
        self.assertNotIn('Modified MCP demo tools', text)
        self.assertNotIn('Removed', text)
        self.assertIn('read_error', text)
        self.assertIn('Differences: 1', text)
        self.assertIn('blocked', self.display(b, keys='s\nq\n'))

    def test_partial_output_is_announced(self):
        a, b = fixture(), fixture()
        b['components'] = [ps.file_record('SOUL.md', b'\x1b' * 300000)]
        text = self.display(a, b, keys='\nq\n')
        self.assertIn('PARTIAL', text)
        self.assertIn('1 MiB output limit', text)
