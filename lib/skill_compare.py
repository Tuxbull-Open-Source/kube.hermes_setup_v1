"""Read-only, in-memory comparisons of complete, bounded package inventories.

Callers handle traversal, provenance and read safety. Map relative paths to
bytes or File; omit only known absent paths. Times are Unix seconds. Never
put a Diff in inventory responses: it contains unmasked, private content.
"""
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
import difflib
import os
import re
import sys
import unicodedata


@dataclass(frozen=True)
class File:
    data: bytes | None = field(default=None, repr=False)
    mtime: float | None = None
    size: int | None = None
    digest: str | None = None
    conflict: bool = False

    def __post_init__(self):
        if self.data is not None:
            object.__setattr__(self, 'size', len(self.data))


def utc(value):
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(value, timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    except (OverflowError, OSError, ValueError):
        pass
    return '–'


@dataclass(frozen=True)
class Row:
    path: str
    state: str
    size: int | None
    reference_time: str
    installed_time: str
    added: int | None
    removed: int | None
    reason: str = ''

    @property
    def update(self):
        return {'Identical': 'Keep', 'Modified': 'Restore', 'Missing': 'Install',
                'Local': 'Keep'}.get(self.state, 'Block')

    @property
    def reset(self):
        return 'Delete' if self.state == 'Local' else self.update


class Report:
    def __init__(self, rows, reference, installed):
        self.rows = tuple(rows)
        self.reference, self.installed = reference, installed
        self.counts = Counter(row.state for row in self.rows)
        self.added = sum(row.added or 0 for row in self.rows)
        self.removed = sum(row.removed or 0 for row in self.rows)
        self.partial = any(row.state != 'Identical' and row.added is None for row in self.rows)

    def visible(self, show_all=False):
        return tuple(row for row in self.rows if show_all or row.state != 'Identical')


def _lines(data):
    # Only LF separates lines. Keep CR and final newline differences significant.
    parts = data.decode('utf-8').split('\n')
    return [s + '\n' for s in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def _entry(tree, path):
    if path not in tree:
        return None
    value = tree[path]
    return value if isinstance(value, File) else File(value)


MAX_INPUT = 512 * 1024
MAX_OUTPUT = 1024 * 1024
MAX_WORK = 8_000_000


class _WorkLimit(Exception):
    pass


class _Matcher(difflib.SequenceMatcher):
    # Bound candidate scans even for adversarial repeated or reordered lines.
    def __init__(self, a, b):
        super().__init__(None, a, b)
        self.remaining = MAX_WORK

    def find_longest_match(self, alo=0, ahi=None, blo=0, bhi=None):
        for i in range(alo, len(self.a) if ahi is None else ahi):
            self.remaining -= 1 + len(self.b2j.get(self.a[i], ()))
            if self.remaining < 0:
                raise _WorkLimit
        return super().find_longest_match(alo, ahi, blo, bhi)

CACHE = {'__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache'}


def _paths(tree):
    return {p for p in tree if not CACHE.intersection(p.split('/')[:-1])
            and not (p.endswith(('.pyc', '.pyo')) and p[:-1] in tree)}


def _pairs(reference, installed):
    left, right = _paths(reference), _paths(installed)
    paths = left | right
    conflicts = set()
    for path in paths:
        parts = path.split('/')
        if set(parts) & {'', '.', '..'} or '\0' in path:
            conflicts.add(path)
        for i in range(1, len(parts)):
            parent = '/'.join(parts[:i])
            if parent in paths:
                conflicts.update((path, parent))
    for path in sorted(paths):
        old = _entry(reference, path) if path in left else None
        new = _entry(installed, path) if path in right else None
        if path in conflicts or any(f and f.conflict for f in (old, new)):
            state = 'Conflict'
        elif any(f and f.size is None and not f.digest for f in (old, new)):
            state = 'Unknown'
        elif old is None:
            state = 'Local'
        elif new is None:
            state = 'Missing'
        elif old.data is not None and new.data is not None:
            state = 'Identical' if old.data == new.data else 'Modified'
        elif old.digest and new.digest:
            state = 'Identical' if old.digest == new.digest else 'Modified'
        else:
            state = 'Unknown'
        yield path, old, new, state


def _text(old, new, state):
    if state in ('Conflict', 'Unknown'):
        return [], [], state
    for item in (old, new):
        if item and (item.size or 0) > MAX_INPUT:
            return [], [], 'Too large'
        if item and item.data is None:
            return [], [], 'Unavailable'
        if item and b'\0' in item.data:
            return [], [], 'Binary'
    try:
        return _lines(old.data if old else b''), _lines(new.data if new else b''), ''
    except UnicodeDecodeError:
        return [], [], 'Binary'


def _compare(path, old, new, state):
    a, b, reason = _text(old, new, state)
    added = removed = None
    if not reason:
        try:
            common = sum(block.size for block in _Matcher(a, b).get_matching_blocks())
            added, removed = len(b) - common, len(a) - common
        except _WorkLimit:
            reason = 'Too large (work limit)'
    return Row(path, state, new.size if new else None, utc(old and old.mtime),
               utc(new and new.mtime), added, removed, reason)


def compare_files(reference, installed):
    rows = (_compare(*pair) for pair in _pairs(reference, installed))
    return Report(rows, len(_paths(reference)), len(_paths(installed)))


@dataclass(frozen=True, slots=True)
class Line:
    text: str = field(repr=False)
    style: str = ''
    old: int | None = None
    new: int | None = None


@dataclass(frozen=True)
class Diff:
    lines: tuple[Line, ...] = field(repr=False)
    partial: bool = False


def escape(text):
    if text.isprintable() and '\\' not in text:
        return text
    return ''.join(ch if ch.isprintable() and ch != '\\' else ch.encode('unicode_escape').decode()
                   for ch in text)


def _span(start, stop):
    count = stop - start
    return str(start + 1) if count == 1 else f'{start + bool(count)},{count}'


def _body(marker, text, i, j):
    style = {'+': 'add', '-': 'remove', ' ': ''}[marker]
    yield Line(marker + escape(text.removesuffix('\n')), style, i, j)
    if not text.endswith('\n'):
        yield Line('\\ No newline at end of file', 'note')


def _unified(path, old, new, state):
    name = escape(path)
    a, b, reason = _text(old, new, state)
    if reason:
        if reason == 'Too large':
            reason += ' (512 KiB per input)'
        yield Line(f'! {name}: {reason}; diff omitted', 'warning')
        return
    yield Line('--- ' + ('Reference/' + name if old else '/dev/null'), 'header')
    yield Line('+++ ' + ('Installed/' + name if new else '/dev/null'), 'header')
    if not a and not b:
        yield Line(state + ' empty file', 'note')
    matcher = _Matcher(a, b)
    try:
        matcher.get_opcodes()  # compute once, before emitting any hunks
    except _WorkLimit:
        yield Line(f'! {name}: Too large (work limit); diff omitted', 'warning')
        return
    for group in matcher.get_grouped_opcodes(3):
        first, last = group[0], group[-1]
        yield Line(f'@@ -{_span(first[1], last[2])} +{_span(first[3], last[4])} @@', 'hunk')
        for tag, i, end, j, stop in group:
            if tag == 'equal':
                for k in range(i, end):
                    yield from _body(' ', a[k], k + 1, j + k - i + 1)
            else:
                for k in range(i, end):
                    yield from _body('-', a[k], k + 1, None)
                for k in range(j, stop):
                    yield from _body('+', b[k], None, k + 1)


def build_diff(reference, installed, *, source, path=None):
    """Explicit request only. None selects all differences, regardless of filter."""
    if source not in ('TBO', 'Stock'):
        raise ValueError('Diff requires Stock or TBO')
    lines = []
    remaining = MAX_OUTPUT
    for pair in _pairs(reference, installed):
        if path is not None and pair[0] != path:
            continue
        if pair[-1] == 'Identical':
            if path is not None:
                return Diff((Line('Identical', 'note'),))
            continue
        for line in _unified(*pair):
            # Count escaped UTF-8 unified output, including each LF, not UI chrome.
            cost = len(line.text.encode()) + 1
            if cost > remaining:
                warning = Line('! Partial: remaining diff omitted (1 MiB output limit)', 'warning')
                while remaining < len(warning.text) + 1:
                    remaining += len(lines.pop().text.encode()) + 1
                return Diff((*lines, warning), True)
            remaining -= cost
            lines.append(line)
    if not lines:
        if path is not None:
            return Diff((Line('! Selected path unavailable; diff omitted', 'warning'),), True)
        return Diff((Line('No differences', 'note'),))
    return Diff(tuple(lines), any(line.style == 'warning' for line in lines))



def _chunks(text, width, start=0):
    """Yield character offsets, accounting for double-width terminal cells."""
    if text.isascii():
        yield from range(start, max(start + 1, len(text)), width)
        return
    yield start
    cells = 0
    for pos in range(start, len(text)):
        char = text[pos]
        n = 0 if unicodedata.combining(char) else 1 + (unicodedata.east_asian_width(char) in 'WF')
        if cells + n > width:
            yield pos
            cells = 0
        cells += n


def _parts(line):
    if line.old or line.new:
        return line.text[:1], line.text[1:]
    return ' ', line.text


class Viewer:
    """Transient viewport. Call page(columns, body_rows) before sending keys."""
    def __init__(self, diff):
        self.diff = diff
        self.hunks = [i for i, line in enumerate(diff.lines) if line.style == 'hunk']
        self.wrap = True
        self.query = ''
        self.message = ''
        self.index = self.offset = 0
        self.rows = []
        self.layout = None
        self.longest = max(len(_parts(x)[1]) for x in diff.lines)

    def _layout(self, width):
        anchor = self.rows[self.index] if self.rows else (0, 0)
        if self.layout and not self.layout[1]:
            anchor = anchor[0], self.offset
        self.rows = [(i, start) for i, line in enumerate(self.diff.lines)
                     for start in (_chunks(_parts(line)[1], width) if self.wrap else (0,))]
        self.layout = width, self.wrap
        self._goto(*anchor)

    def _goto(self, index, col=0):
        self.index = bisect_right(self.rows, (index, col)) - 1
        self.offset = 0 if self.wrap else col

    def page(self, columns, height):
        self.width, self.height = max(2, columns - 15), max(1, height)
        if self.layout != (self.width, self.wrap):
            self._layout(self.width)
        result = []
        for i, start in self.rows[self.index:self.index + self.height]:
            line = self.diff.lines[i]
            marker, text = _parts(line)
            start += self.offset
            spans = _chunks(text, self.width, start)
            next(spans)
            piece = text[start:next(spans, len(text))]
            numbers = f'{line.old or "":>6} {line.new or "":>6} '
            row = [(numbers, 'dim'), (marker, line.style)]
            end = start + len(piece)
            if self.query:
                # Include enough surrounding text to find hits crossing either edge.
                pattern = re.compile(re.escape(self.query), re.I)
                margin = len(self.query) - 1
                for hit in pattern.finditer(text, max(0, start - margin), end + margin):
                    left, right = max(start, hit.start()), min(end, hit.end())
                    row.extend(((text[start:left], line.style), (text[left:right], 'hit')))
                    start = right
            row.append((text[start:end], line.style))
            result.append(row)
        return result

    def key(self, key):
        self.message = ''
        if key.startswith('/'):
            self.query = escape(key[1:129])
            if self.query:
                pattern = re.compile(re.escape(self.query), re.I)
                for i, line in enumerate(self.diff.lines):
                    match = pattern.search(_parts(line)[1])
                    if match:
                        self._goto(i, match.start())
                        break
                else:
                    self.message = 'No match'
            return
        key = key.lower()
        if key in ('b', '\x1b'):
            return 'back'
        if key == 'q':
            return 'quit'
        if key == 'w':
            self.wrap = not self.wrap
            self._layout(self.width)
        elif key in ('left', 'right') and not self.wrap:
            step = max(1, self.width // 3) * (1 if key == 'right' else -1)
            self.offset = max(0, min(self.longest - self.width // 2, self.offset + step))
        elif key in ('n', 'p'):
            i = self.rows[self.index][0]
            step = 1 if key == 'n' else -1
            for j in range(i + step, len(self.diff.lines) if step > 0 else -1, step):
                if self.diff.lines[j].style == 'hunk':
                    self._goto(j)
                    break
        elif key == 'home':
            self._goto(0)
        elif key == 'end':
            self.index = max(0, len(self.rows) - self.height)
        else:
            delta = {'j': 1, 'down': 1, 'k': -1, 'up': -1,
                     'pgdn': self.height, 'pgup': -self.height}.get(key, 0)
            self.index = min(len(self.rows) - 1, max(0, self.index + delta))



def _styles(screen):
    c = screen.c
    styles = {'hit': c.A_REVERSE, 'dim': c.A_DIM, 'warning': c.A_BOLD, 'note': c.A_DIM}
    if screen.colors and 'NO_COLOR' not in os.environ:
        try:
            # setup_screen.palette reserves pairs 1 through 3.
            colors = (c.COLOR_GREEN, c.COLOR_RED, c.COLOR_CYAN, c.COLOR_YELLOW)
            for i, color in enumerate(colors, 4):
                c.init_pair(i, color, -1)
            styles.update(zip(('add', 'remove', 'hunk', 'header'), map(c.color_pair, range(4, 8))))
        except (c.error, ValueError):
            pass
    return styles


def _draw(screen, rows, styles):
    if not screen:
        print('\n'.join(''.join(text for text, _ in row) for row in rows))
        return
    win = screen.win
    win.erase()
    try:
        for y, row in enumerate(rows):
            win.move(y, 0)
            for text, style in row:
                if text:
                    win.addstr(text, styles.get(style, 0))
        win.refresh()
    except screen.c.error:
        if win.getmaxyx()[0] >= len(rows):
            raise


def _diff_page(view, search, title, h, width):
    privacy = 'Private' + (' ! PARTIAL' if view.diff.partial else '')
    direction = 'Reference -> Installed' if width >= len(privacy) + 25 else 'Ref -> Inst'
    header = [[(privacy + ' | ' + direction, 'warning')]]
    if h > 6:
        header.insert(0, [(_clip(title, width), 'warning')])
    if search is not None:
        prompt = '/' + search[-min(21, (width - 2) // 2):] + '_'
        actions = [prompt, 'Enter Search  Esc Cancel']
    else:
        scroll = 'J/K PgUp/Dn Home/End' if view.wrap else 'J/K PgUp/Dn Home/End Left/Right'
        hunks = 'N/P hunks  ' if view.hunks else ''
        actions = [scroll, hunks + 'W Wrap  / Search  Esc Back  Q Quit']
        if width < len(actions[1]):
            actions = ['J/K PgUp/Dn W Wrap / Search', ('N/P  ' if hunks else '') + 'Esc Back  Q Quit']
    height = h - len(header) - (4 if width < 79 else 2)
    body = view.page(width, height)
    hunk = bisect_right(view.hunks, view.rows[view.index][0])
    if not hunk and view.hunks and view.hunks[0] <= view.rows[view.index + len(body) - 1][0]:
        hunk = 1  # First hunk visible below the file headers.
    mode = 'Wrap on' if view.wrap else f'Column {view.offset + 1}'
    position = f'Hunk {hunk}/{len(view.hunks)}  {mode}' if view.hunks else mode
    if len(position) > 31:
        position = position.replace('Column ', 'Col ')
    extent = f'Rows {view.index+1}-{view.index+len(body)}/{len(view.rows)}'
    if view.message:
        extent = f'Rows {view.index+1}/{len(view.rows)}  {view.message}'
    footer = _footer(width, actions, [position, extent])
    available = h - len(header) - len(footer)
    return header + body[:available] + [[]] * (available - len(body)) + footer


def show_diff(diff, screen=None, *, title='Skills > Files > Diff'):
    """Use an existing setup_screen.Screen or line mode. Return 'back' or 'quit'."""
    view = Viewer(diff)
    styles = _styles(screen) if screen else {}
    if screen:
        c = screen.c
        keys = {c.KEY_UP: 'up', c.KEY_DOWN: 'down', c.KEY_LEFT: 'left', c.KEY_RIGHT: 'right',
                c.KEY_HOME: 'home', c.KEY_END: 'end', c.KEY_PPAGE: 'pgup', c.KEY_NPAGE: 'pgdn',
                c.KEY_BACKSPACE: 'backspace', c.KEY_ENTER: 'enter'}
    search = None
    while True:
        h, w = screen.win.getmaxyx() if screen else (25, 84)
        width = max(0, w - 1)
        small = h < 6 or w < 32
        if small:
            rows = [[('Resize to 32 x 6 | Esc Back Q'[:width], 'warning')]]
        else:
            rows = _diff_page(view, search, title, h, width)
        _draw(screen, rows, styles)
        if screen:
            raw = screen.win.get_wch()
            key = keys.get(raw, raw)
            if not isinstance(key, str):
                continue
        else:
            raw = sys.stdin.readline()
            if not raw:
                return 'back'
            key = raw.rstrip('\r\n')
        if small and key.lower() not in ('b', 'q', '\x1b'):
            continue
        if search is not None:
            if key in ('enter', '\n', '\r'):
                view.key('/' + search)
                search = None
            elif key == '\x1b':
                search = None
            elif key in ('backspace', '\b', '\x7f'):
                search = search[:-1]
            elif len(key) == 1 and key.isprintable() and len(search) < 128:
                search += key
            continue
        if screen and key == '/':
            search = ''
            continue
        action = view.key(key)
        if action:
            return action



def _clip(text, width):
    chunks = _chunks(text, width)
    next(chunks)
    return text[:next(chunks, len(text))]


def _footer(width, actions, status):
    """Keep commands and state in distinct columns, or stack on narrow screens."""
    def cells(text):
        return sum(1 + (unicodedata.east_asian_width(c) in 'WF')
                   for c in text if not unicodedata.combining(c))

    left = max(map(cells, actions))
    if width < 79 or left + 3 + max(map(len, status)) > width:
        return [[(text, '')] for text in actions] + [[(text, 'warning')] for text in status]
    return [[(action + ' ' * (left - cells(action)), ''), (' | ', 'dim'), (state, 'warning')]
            for action, state in zip(actions, status)]


def _effects(row):
    # The comparison model calls adding a missing reference file Install.
    return ('Add', 'Add') if row.state == 'Missing' else (row.update, row.reset)


def _changes(row):
    return row.reason or f'+{row.added} −{row.removed}'


def _file_line(row, wide, line_width):
    if row:
        state = row.state
        size = '–' if row.size is None else f'{row.size} B'
        changes = _changes(row)
        update, reset = _effects(row)
        path = escape(row.path)
    else:
        state, size, changes, update, reset, path = 'State', 'Size', 'Lines', 'Update', 'Reset', 'Path'
    effects = f'{update:<9}{reset:<9}' if wide else ''
    return f'{state:<10}{size:<10}{changes:<{line_width}} {effects}{path}'


def _file_page(report, files, pos, part, show_all, title, h, width):
    selected = files[pos] if files else None
    wide = width >= 79
    totals = f'Reference {report.reference}  Installed {report.installed}  +{report.added} −{report.removed}'
    if report.partial:
        totals += ' (partial)'
    if len(totals) > width:
        totals = totals.replace('  ', ' ').replace(' (partial)', ' PARTIAL').replace('Reference', 'Ref')
    counts = '  '.join(f'{name} {n}' for name, n in sorted(report.counts.items()))
    entries = [(title + '  |  Reference -> Installed', 'warning'),
               (totals, 'warning' if report.partial else '')]
    while counts:
        cut = counts.rfind('  ', 0, width + 1) if len(counts) > width else len(counts)
        entries.append((counts[:cut], ''))
        counts = counts[cut:].lstrip()
    details = []
    move = 'J/K move PgUp/Dn Home/End' if len(files) > 1 else ''
    if selected:
        line_width = max(8, max(len(_changes(row)) for row in files))
        entries.append(('  ' + _file_line(None, wide, line_width), 'dim'))
        path = escape(selected.path)
        starts = list(_chunks(path, width - 18))
        part = max(0, min(part, len(starts) - 1))
        label = _file_line(selected, wide, line_width)
        if len(starts) == 1 and _clip(label, width - 2) != label:
            details.append(('Path: ' + path, ''))
        if len(starts) > 1:
            move += '  Left/Right path'
            details.append((f'Path {part+1}/{len(starts)}: ' + _clip(path[starts[part]:], width - 18), ''))
        times = [f'Reference: {selected.reference_time}', f'Installed: {selected.installed_time}']
        details.extend((s, '') for s in (['   '.join(times)] if wide else times))
        update, reset = _effects(selected)
        details.append((f'Update: {update}   Reset: {reset}', 'warning'))
    else:
        details.append(('No differences' if report.rows else 'No files', 'note'))
    mode = 'All files' if show_all else 'Differences only'
    actions = []
    if selected:
        actions.append('Enter file')
    if report.visible():
        actions.append('A all diffs')
    if report.counts['Identical']:
        actions.append('F filter')
    actions.extend(('Esc Back', 'Q Quit'))
    footer = _footer(width, [move.strip(), '  '.join(actions)],
                     [f'{mode}  {pos+1 if selected else 0}/{len(files)}', 'private terminal only'])
    room = h - len(entries) - len(details) - len(footer)
    if room < 1:  # Two lines of counts and a segmented path at minimum height.
        entries.pop()  # Drop only the compact table heading.
        room = 1
    first = max(0, min(pos - room // 2, len(files) - room))
    for i, row in enumerate(files[first:first + room], first):
        marker = '> ' if i == pos else '  '
        entries.append((marker + _file_line(row, wide, line_width), 'hit' if i == pos else ''))
    # Use spare rows for the rest of a segmented path in line mode too.
    if selected and len(starts) > 1:
        spare = h - len(entries) - len(details) - len(footer)
        for i in range(part + 1, min(len(starts), part + 1 + spare)):
            details.insert(i - part, (f'Path {i+1}/{len(starts)}: ' + _clip(path[starts[i]:], width - 18), ''))
    entries += details
    rows = [[(_clip(s, width), style)] for s, style in entries]
    return rows + [[]] * (h - len(rows) - len(footer)) + footer, room, part


def show_files(report, request, screen=None, *, skill=''):
    """Display metadata only. request(path or None) must return a fresh Diff."""
    styles = _styles(screen) if screen else {}
    if screen:
        c = screen.c
        keys = {c.KEY_UP: 'k', c.KEY_DOWN: 'j', c.KEY_PPAGE: 'pgup', c.KEY_NPAGE: 'pgdn',
                c.KEY_HOME: 'home', c.KEY_END: 'end', c.KEY_ENTER: 'enter',
                c.KEY_LEFT: 'left', c.KEY_RIGHT: 'right'}
    show_all = False
    pos = part = 0
    while True:
        h, w = screen.win.getmaxyx() if screen else (25, 84)
        width = max(1, w - 1)
        files = report.visible(show_all)
        pos = max(0, min(len(files) - 1, pos))
        selected = files[pos] if files else None
        small = h < 13 or w < 62
        if small:
            rows = [[('Resize to 62 x 13 | Esc Back Q Quit'[:width], 'warning')]]
        else:
            package = _clip(escape(skill), width - 46) + ' > ' if skill else ''
            title = 'Skills > ' + package + 'Files'
            rows, room, part = _file_page(report, files, pos, part, show_all, title, h, width)
        _draw(screen, rows, styles)
        if screen:
            raw = screen.win.get_wch()
            key = keys.get(raw, raw)
            if not isinstance(key, str):
                continue
        else:
            raw = sys.stdin.readline()
            if not raw:
                return 'back'
            key = raw.rstrip('\r\n')
        key = key.lower()
        if key in ('b', '\x1b'):
            return 'back'
        if key == 'q':
            return 'quit'
        if small:
            continue
        if key == 'f':
            show_all = not show_all
            choices = report.visible(show_all)
            pos = choices.index(selected) if selected in choices else 0
        elif key in ('left', 'right'):
            part += 1 if key == 'right' else -1
            continue
        elif (key == 'a' and report.visible()) or (selected and key in ('', 'enter', '\n', '\r')):
            path = None if key == 'a' else selected.path
            label = 'All differences' if path is None else escape(path)
            if show_diff(request(path), screen, title=title + ' > ' + label) == 'quit':
                return 'quit'
            continue
        elif key == 'home':
            pos = 0
        elif key == 'end':
            pos = len(files) - 1
        else:
            pos += {'j': 1, 'down': 1, 'k': -1, 'up': -1, 'pgup': -room, 'pgdn': room}.get(key, 0)
        part = 0
