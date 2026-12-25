"""Synthetic package comparisons; no filesystem or gateway fixtures."""
import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))


class Terminal:
    import curses as c
    colors = {}

    def __init__(self, keys, height=20, width=120):
        self.win = self
        self.keys = iter(keys)
        self.size = height, width
        self.frames = []

    def getmaxyx(self): return self.size
    def erase(self): self.rows = [''] * self.size[0]
    def move(self, y, x): self.y = y
    def addstr(self, text, attr): self.rows[self.y] += text

    def refresh(self):
        import unicodedata as ud
        for row in self.rows:
            cells = sum(1 + (ud.east_asian_width(ch) in 'WF') for ch in row if not ud.combining(ch))
            if cells >= self.size[1]:
                raise AssertionError(row)
        self.frames.append('\n'.join(self.rows))

    def get_wch(self):
        key = next(self.keys)
        if isinstance(key, tuple):
            self.size = key
            return self.c.KEY_RESIZE
        return key


class Comparison(unittest.TestCase):
    def test_file_effects_and_resize(self):
        import skill_compare as sc
        left = {'SKILL.md': b'old\n', 'missing': b'gone', 'same': b'x'}
        right = {'SKILL.md': b'edit\n', 'references/local-test.md': b'z' * 127, 'same': b'x'}
        sizes = [(13, w) for w in (62, 79, 80, 119, 120, 159, 160)]
        screen = Terminal(['f', 'j', 'j', *sizes, '\x1b'], width=180)
        self.assertEqual(sc.show_files(sc.compare_files(left, right), self.fail, screen), 'back')
        wide = screen.frames[1]
        for path, state, update, reset in [('SKILL.md', 'Modified', 'Restore', 'Restore'),
                                           ('missing', 'Missing', 'Add', 'Add'),
                                           ('local-test.md', 'Local', 'Keep', 'Delete'),
                                           ('same', 'Identical', 'Keep', 'Keep')]:
            line = next(s for s in wide.splitlines() if path in s)
            self.assertRegex(line, rf'{state}.*{update}\s+{reset}')
        for frame in screen.frames[3:]:
            for label in ('Update: Keep', 'Reset: Delete', '127 B', 'Esc Back', 'private terminal only',
                          'Reference -> Installed', '3/4', 'local-test.md'):
                self.assertIn(label, frame)
            self.assertNotIn('1/1', frame)
        self.assertIn(' | ', next(s for s in wide.splitlines() if 'Esc Back' in s))
        medium = screen.frames[6]
        self.assertIn('local-test.md', next(line for line in medium.splitlines() if line.startswith('> ')))

    def test_diff_navigation_and_return(self):
        import skill_compare as sc
        files = {'a': b'a\n', 'b': b'changed\n', 'c': b'\x00private'}
        calls = []
        def request(path):
            calls.append(path)
            return sc.build_diff({}, files, source='TBO', path=path)
        screen = Terminal(['j', '\n', '\n', '/', 'x', '\x1b', '\x1b', 'a', 'n', 'n',
                           (13, 62), 'p', 'w', 'b', '\x1b'])
        result = sc.show_files(sc.compare_files({}, files), request, screen)
        self.assertEqual((result, calls), ('back', ['b', None]))
        frames = screen.frames
        self.assertIn('Skills > Files > b', frames[2])
        self.assertEqual(frames[2], frames[3])
        self.assertIn('Esc Cancel', frames[5])
        self.assertEqual(frames[2], frames[6])
        self.assertEqual(frames[1], frames[7])
        for frame in frames[8:-1]:
            for hint in ('Esc Back', 'Q Quit', 'N/P', '/ Search', 'W Wrap'):
                self.assertEqual(frame.count(hint), 1, frame)
            for label in ('Private', 'PARTIAL', 'Rows', 'Hunk'):
                self.assertIn(label, frame)
            self.assertNotIn('private', frame)
        self.assertIn('Hunk 1/2', frames[8])
        self.assertRegex(frames[8], r'Rows 1-\d+/\d+')
        self.assertIn('Hunk 2/2', frames[11])
        self.assertIn('Hunk 1/2', frames[12])
        self.assertIn('Column 1', frames[13])
        self.assertIn('Left/Right', frames[13])
        self.assertIn('2/3', frames[-1])

    def test_dense_compact_files_and_path_return(self):
        import skill_compare as sc
        name = 'a' + '中' * 90 + '\x1b'
        left = {'same': b'', 'gone': b'', 'edit': b'old', 'unknown': None, 'bad': sc.File(conflict=True)}
        right = {'same': b'', 'edit': b'new', name: b'content'}
        screen = Terminal([Terminal.c.KEY_RIGHT, '\n', '\x1b', '\x1b'], 13, 62)
        def request(path):
            return sc.build_diff(left, right, source='Stock', path=path)
        sc.show_files(sc.compare_files(left, right), request, screen, skill='demo')
        self.assertIn('Path 2/', screen.frames[1])
        self.assertEqual(screen.frames[1], screen.frames[-1])
        self.assertIn('Reset: Delete', screen.frames[-1])
        self.assertIn('Skills > demo > Files > a', screen.frames[2])
        self.assertNotIn('\x1b', ''.join(screen.frames))

    def test_wide_search_prompt_resize(self):
        import skill_compare as sc
        screen = Terminal(['/', *('界' * 50), (6, 32), '\x1b', 'q'], 14, 80)
        sc.show_diff(sc.build_diff({}, {'x': b'body'}, source='Stock'), screen)
        self.assertIn('Esc Cancel', screen.frames[-2])
        self.assertIn('Esc Back', screen.frames[-1])

    def test_empty_file_view_has_no_diff_shortcuts_or_requests(self):
        import skill_compare as sc
        screen = Terminal(['\n', 'a', 'b', 'q'], 13, 62)
        sc.show_files(sc.compare_files({}, {}), self.fail, screen)
        self.assertIn('No files', screen.frames[0])
        self.assertNotIn('Enter', screen.frames[0])
        self.assertNotIn('A all', screen.frames[0])

    def test_search_highlights_across_wrap(self):
        import skill_compare as sc
        diff = sc.build_diff({}, {'x': b'x' * 18 + b'needle\n'}, source='Stock')
        view = sc.Viewer(diff)
        view.page(35, 4)
        view.key('/needle')
        hits = [s for row in view.page(35, 4) for s, style in row if style == 'hit']
        self.assertEqual(''.join(hits), 'needle')
    def test_file_overview_lazy_scope_and_filter(self):
        import skill_compare as sc
        name = 'nested/' + 'a' * 90 + '/tail\x1b'
        left = {'a': b'same', name: sc.File(b'old', 0)}
        right = {'a': b'same', name: sc.File(b'PRIVATE', 86400)}
        report = sc.compare_files(left, right)
        calls = []
        out = io.StringIO()
        def request(path):
            calls.append(path)
            if len(calls) == 1:
                self.assertNotIn('PRIVATE', out.getvalue())
            return sc.build_diff(left, right, source='TBO', path=path)
        with patch.object(sys, 'stdin', io.StringIO('f\nf\n\nb\na\nq\n')), redirect_stdout(out):
            self.assertEqual(sc.show_files(report, request), 'quit')
        self.assertEqual(calls, [name, None])
        text = out.getvalue()
        self.assertIn('Differences only', text)
        self.assertIn('All files', text)
        self.assertIn('Reference: 1970-01-01 00:00:00 UTC', text)
        self.assertIn('Installed: 1970-01-02 00:00:00 UTC', text)
        self.assertIn(r'/tail\x1b', text)
        self.assertNotIn('\x1b', text)
        self.assertIn('PRIVATE', text)
    def test_expensive_diffs_are_explicitly_partial(self):
        import skill_compare as sc
        left, right = {'x': b'a\nb\nc\n'}, {'x': b'a\nx\nc\n'}
        with patch.object(sc, 'MAX_WORK', 2, create=True):
            report = sc.compare_files(left, right)
            diff = sc.build_diff(left, right, source='TBO')
        self.assertTrue(report.partial and diff.partial)
        self.assertEqual(report.rows[0].state, 'Modified')
        self.assertIn('work limit', diff.lines[-1].text)
    def test_missing_evidence_and_cache_policy_per_side(self):
        import skill_compare as sc
        old = {'x.py': b'pass', 'x.pyc': b'cache', 'a': sc.File(), 'b': sc.File(size=600000, digest='a'*64)}
        new = {'x.pyc': b'orphan', 'b': sc.File(size=600000, digest='b'*64)}
        rows = {r.path: r for r in sc.compare_files(old, new).rows}
        self.assertEqual(rows['x.pyc'].state, 'Local')
        self.assertEqual(rows['a'].state, 'Unknown')
        self.assertEqual((rows['b'].state, rows['b'].reason), ('Modified', 'Too large'))
        view = sc.build_diff(old, new, source='Stock')
        self.assertNotIn('cache', ''.join(line.text for line in view.lines))
    def test_interactive_terminal_and_line_modes(self):
        import skill_compare as sc
        import curses
        from types import SimpleNamespace
        diff = sc.build_diff({'x': b'old\n'}, {'x': b'mock\x1b[31m\n'}, source='TBO')
        out = io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO('/mock\nw\nq\n')), redirect_stdout(out):
            self.assertEqual(sc.show_diff(diff), 'quit')
        self.assertIn(r'+mock\x1b[31m', out.getvalue())
        self.assertNotIn('\x1b', out.getvalue())
        class Window:
            def getmaxyx(self): return 14, 62
            def erase(self): pass
            def refresh(self): pass
            def addstr(self, text, attr): seen.append((text, attr))
            def move(self, y, x): pass
            def get_wch(self): return next(keys)
        screen = SimpleNamespace(win=Window(), c=curses, colors={'ready': 1})
        for mono in (False, True):
            keys = iter([curses.KEY_RESIZE, '/', 'm', 'o', 'c', 'k', '\n', 'b'])
            seen = []
            with patch.dict(os.environ, {'NO_COLOR': ''} if mono else {}, clear=True), \
                    patch.object(curses, 'init_pair'), patch.object(curses, 'color_pair', lambda n: n):
                self.assertEqual(sc.show_diff(diff, screen), 'back')
            self.assertIn(('mock', curses.A_REVERSE), seen)
            self.assertTrue(any(attr == curses.A_DIM for _, attr in seen))
            styles = {attr for _, attr in seen if 4 <= attr <= 7}
            self.assertEqual(styles, set() if mono else {4, 5, 6, 7})
    def test_unicode_no_hidden_suffix(self):
        import skill_compare as sc
        text = 'e\u0301' * 18 + '中文' * 8 + 'tail'
        view = sc.Viewer(sc.build_diff({}, {'x': text.encode()}, source='Stock'))
        def body():
            return ''.join(''.join(s for s, style in row[2:]) for row in view.page(35, 40)
                           if row[1][0] == '+')
        self.assertEqual(body(), text)
        view.key('w')
        for _ in range(20):
            view.key('right')
        self.assertIn('tail', body())
    def test_long_lines_resize_search_hunks_and_exit(self):
        import skill_compare as sc
        diff = sc.build_diff({}, {'a': b'a' * 110 + b'tail\n', 'b': b'next\n'}, source='Stock')
        view = sc.Viewer(diff)
        def page(width=42):
            return [''.join(text for text, style in row) for row in view.page(width, 3)]
        self.assertIn('---', page()[0])
        view.key('n')
        first = page()[0]
        self.assertIn('@@', first)
        self.assertIn('1 +', page()[2])
        view.key('N')
        self.assertIn('next', ''.join(page()))
        view.key('P')
        self.assertEqual(page()[0], first)
        view.key('w')
        self.assertNotIn('tail', ''.join(page()))
        for _ in range(20):
            view.key('right')
        self.assertIn('tail', ''.join(page()))
        view.key('home')
        view.key('/tail')
        self.assertIn('tail', ''.join(page()))
        view.key('w')
        self.assertIn('tail', ''.join(page(35)))
        view.key('end')
        self.assertIn('next', ''.join(page()))
        view.key('pgup')
        self.assertNotIn('next', ''.join(page()))
        view.key('pgdn')
        self.assertIn('next', ''.join(page()))
        self.assertEqual(view.key('B'), 'back')
        self.assertEqual(view.key('\x1b'), 'back')
        self.assertEqual(view.key('Q'), 'quit')
    def test_exact_aggregate_budget_and_omissions(self):
        import skill_compare as sc
        def diff(files):
            return sc.build_diff({}, files, source='TBO')

        def size(view):
            return sum(len(x.text.encode()) + 1 for x in view.lines)

        files = {'a': b'a' * (512 * 1024 - 1) + b'\n', 'b': b'\n'}
        base = diff(files)
        self.assertFalse(base.partial)
        files['b'] = b'b' * (1024 * 1024 - size(base)) + b'\n'
        self.assertEqual(size(diff(files)), 1024 * 1024)
        files['b'] = b'+' + files['b']
        limited = diff(files)
        self.assertTrue(limited.partial)
        self.assertLessEqual(size(limited), 1024 * 1024)
        self.assertIn('1 MiB', limited.lines[-1].text)
        skipped = diff({'a': files['a'] + b'x', 'b': b'\0private', 'c': sc.File(conflict=True)})
        self.assertTrue(skipped.partial)
        text = '\n'.join(x.text for x in skipped.lines)
        for reason in ('512 KiB', 'Binary', 'Conflict'):
            self.assertIn(reason, text)
        self.assertNotIn('private', text)
        self.assertTrue(sc.build_diff({}, {}, source='TBO', path='gone').partial)
    def test_explicit_safe_unified_diff(self):
        import skill_compare as sc
        path = 'sub/\x1b[31mfile'
        ref = {path: b'0\n1\n2\n3\nold\n5\n6\n7\n8\n', 'other': b'not selected'}
        local = {path: ref[path].replace(b'old', 'mock-token\x1b]a\x07\u202e\x9b'.encode())}
        diff = sc.build_diff(ref, local, source='Stock', path=path)
        lines = [line.text for line in diff.lines]
        self.assertEqual(lines[:3], [r'--- Reference/sub/\x1b[31mfile',
                                     r'+++ Installed/sub/\x1b[31mfile', '@@ -2,7 +2,7 @@'])
        self.assertEqual(lines[3:7], [' 1', ' 2', ' 3', '-old'])
        self.assertEqual(lines[7], r'+mock-token\x1b]a\x07\u202e\x9b')
        self.assertEqual((diff.lines[6].old, diff.lines[7].new), (5, 5))
        self.assertNotIn('not selected', ''.join(lines))
        self.assertFalse(diff.partial)
        for source in ('GitHub', 'Custom', 'Hub'):
            with self.assertRaises(ValueError):
                sc.build_diff(ref, local, source=source)
    def test_partial_and_blocked(self):
        import skill_compare as sc
        data = b'x' * (512 * 1024)
        ref = {'nested': b'a', 'empty': b'', 'bad': None, 'link': sc.File(conflict=True)}
        local = {'nested/x': b'b', 'bin': b'\0x', 'bad': b'ok', 'limit': data,
                 'huge': data + b'x', 'invalid': b'\xff', '../unsafe': b'private',
                 '__pycache__/x': b'cache', 's.py': b'pass', 's.pyc': b'generated'}
        report = sc.compare_files(ref, local)
        rows = {x.path: x for x in report.rows}
        self.assertTrue(report.partial)
        self.assertNotIn('private', repr(report.rows))
        self.assertEqual((report.installed, report.added), (8, 2))
        for path in ('nested', 'nested/x', '../unsafe', 'link'):
            self.assertEqual((rows[path].state, rows[path].reset), ('Conflict', 'Block'))
        self.assertEqual(rows['bad'].state, 'Unknown')
        self.assertEqual(rows['empty'].removed, 0)
        self.assertEqual(rows['huge'].reason, 'Too large')
        self.assertEqual(rows['huge'].state, 'Local')
        for name in ('invalid', 'bin'):
            self.assertEqual((rows[name].reason, rows[name].added), ('Binary', None))
    def test_direction_and_totals(self):
        import skill_compare as sc
        ref = {'a': b'a\nb\n', 'b': b'gone', 'sub/c': sc.File(b'ok', 86399)}
        local = {'a': b'a\nc\nd\n', 'd': b'new', 'sub/c': sc.File(b'ok', 86400)}
        report = sc.compare_files(ref, local)
        self.assertEqual((report.reference, report.installed), (3, 3))
        self.assertEqual((report.added, report.removed, report.partial), (3, 2, False))
        self.assertEqual([x.state for x in report.visible()], ['Modified', 'Missing', 'Local'])
        self.assertEqual(report.counts['Identical'], 1)
        a, b, d, same = report.visible(True)
        self.assertEqual((a.added, a.removed, a.size), (2, 1, 6))
        self.assertEqual((d.update, d.reset, b.update), ('Keep', 'Delete', 'Install'))
        self.assertEqual((a.reset, same.update), ('Restore', 'Keep'))
        self.assertEqual((b.size, b.installed_time), (None, '–'))
        self.assertEqual(same.reference_time, '1970-01-01 23:59:59 UTC')
        self.assertEqual(same.installed_time, '1970-01-02 00:00:00 UTC')
