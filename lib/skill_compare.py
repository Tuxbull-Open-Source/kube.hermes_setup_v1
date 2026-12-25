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


def show_diff(diff, screen=None):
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
            rows = [[('Resize to 32 x 6 or B/Q'[:width], 'warning')]]
        else:
            status = ('! PARTIAL | ' if diff.partial else '') + 'Private | Reference -> Installed'
            status += ' | ' + ('Wrap' if view.wrap else f'Column {view.offset + 1}')
            rows = [[(status[:width], 'warning')], *view.page(width, h - 3)]
            rows.append([('Arrows PgUp/Dn Home/End N/P hunks W wrap / search B back Q quit'[:width], '')])
            hint = view.message or ('B back Q quit' if screen else 'J/K, left/right, pgup/pgdn, /text, B back Q quit')
            if search is not None:
                hint = '/' + search[-((width - 2) // 2):] + '_'
            rows.append([(hint[:width], 'note')])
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


def _stats(row):
    changes = row.reason or f'+{row.added} −{row.removed}'
    size = '–' if row.size is None else f'{row.size} B'
    return f'{row.state}  {size}  {changes}'


def show_files(report, request, screen=None):
    """Display metadata only. request(path or None) must return a fresh Diff."""
    styles = _styles(screen) if screen else {}
    if screen:
        c = screen.c
        keys = {c.KEY_UP: 'k', c.KEY_DOWN: 'j', c.KEY_PPAGE: 'pgup', c.KEY_NPAGE: 'pgdn',
                c.KEY_HOME: 'home', c.KEY_END: 'end', c.KEY_ENTER: 'enter',
                c.KEY_LEFT: 'left', c.KEY_RIGHT: 'right'}
    show_all = False
    pos = part = 0
    counts = '  '.join(f'{name} {n}' for name, n in sorted(report.counts.items()))
    totals = f'Reference {report.reference}  Installed {report.installed}  +{report.added} −{report.removed}'
    if report.partial:
        totals += ' (partial)'
    while True:
        h, w = screen.win.getmaxyx() if screen else (25, 84)
        width = max(1, w - 1)
        files = report.visible(show_all)
        pos = max(0, min(len(files) - 1, pos))
        selected = files[pos] if files else None
        small = h < 13 or w < 62
        room = max(1, h - 11)
        if small:
            entries = [('Resize to 62 x 13 or B/Q', 'warning')]
        else:
            mode = 'All files' if show_all else 'Differences only'
            entries = [(f'{mode}  |  Reference -> Installed', 'hit'),
                       (totals, 'warning' if report.partial else ''), (counts[:width], '')]
            if len(counts) > width:
                entries.append((counts[width:], ''))
            first = max(0, min(pos - room // 2, len(files) - room))
            for i, row in enumerate(files[first:first + room], first):
                label = ('> ' if i == pos else '  ') + _stats(row) + '  ' + escape(row.path)
                entries.append((label, 'hit' if i == pos else ''))
            if selected:
                path = escape(selected.path)
                starts = list(_chunks(path, width - 14))
                part = max(0, min(part, len(starts) - 1))
                n = h - len(entries) - 5
                for i in range(part, min(len(starts), part + n)):
                    chunk = _clip(path[starts[i]:], width - 14)
                    entries.append((f'{i+1}/{len(starts)} {chunk}', ''))
                entries.extend([(f'Installed: {selected.installed_time}', ''),
                                (f'Reference: {selected.reference_time}', ''),
                                (f'Update: {selected.update}   Reset: {selected.reset}', 'note')])
            else:
                entries.append(('No differences' if report.rows else 'No files', 'note'))
            entries.extend([('J/K move  Left/Right path  F filter  B back  Q quit', ''),
                            ('Enter file / A all diffs: private terminal only', 'warning')])
        _draw(screen, [[(_clip(s, width), style)] for s, style in entries], styles)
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
        elif key == 'a' or (selected and key in ('', 'enter', '\n', '\r')):
            if show_diff(request(None if key == 'a' else selected.path), screen) == 'quit':
                return 'quit'
            continue
        elif key == 'home':
            pos = 0
        elif key == 'end':
            pos = len(files) - 1
        else:
            pos += {'j': 1, 'down': 1, 'k': -1, 'up': -1, 'pgup': -room, 'pgdn': room}.get(key, 0)
        part = 0
