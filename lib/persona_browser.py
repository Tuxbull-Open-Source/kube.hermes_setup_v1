"""Read-only persona views. Snapshot data never leaves the process except for display."""
from collections import Counter
from contextlib import nullcontext
import json
import os
import sys

import persona_snapshot as ps
import skill_compare as sc
from setup_screen import session
from tui_layout import _wrap, cells, fit, footer, paint, search


def inspect_snapshot(doc, *, json_output=False, size=None, nested=False):
    info = ps.summary(doc, size=size if size is not None else len(ps.encode_snapshot(doc)))
    if json_output:
        print(json.dumps(info, sort_keys=True))
    else:
        with _terminal() as screen:
            _inspect(screen, doc, info, nested=nested)
    return 0


def _terminal():
    if sys.stdin.isatty() and sys.stdout.isatty() and os.getenv('TERM', 'dumb') not in ('', 'dumb'):
        return session()
    return nullcontext()


def _key(screen):
    if not screen:
        line = sys.stdin.readline()
        key = line.rstrip('\r\n') if line else 'q'
    else:
        c = screen.c
        keys = {c.KEY_UP: 'up', c.KEY_DOWN: 'down', c.KEY_LEFT: 'left', c.KEY_RIGHT: 'right',
                c.KEY_HOME: 'home', c.KEY_END: 'end', c.KEY_PPAGE: 'pgup', c.KEY_NPAGE: 'pgdn',
                c.KEY_ENTER: 'enter'}
        raw = screen.win.get_wch()
        key = keys.get(raw, raw if isinstance(raw, str) else 'resize')
        if key == '/':
            return search(screen)
    if key.startswith('/'):
        return key[:129]
    return 'enter' if key in ('', '\r', '\n') else key.lower()


def _dimensions(screen):
    h, w = screen.win.getmaxyx() if screen else (25, 100)
    return h, max(1, w - 1)


def _show(screen, lines, width):
    if screen:
        screen.draw([(sc._clip(line, width), 0) for line in lines], width + 1)
    else:
        print('\n'.join(lines))


def _chrome(title, operation, controls, state, h, w):
    head = [(fit(title, w), 'title')]
    if h >= 10:
        head.insert(0, (fit(' TBO PERSONA MANAGER / ' + operation, w), 'title'))
    if w >= 95 and h >= 13:
        split = min(54, w // 2)
        actions = ['ACTIONS', *_wrap(' | '.join(controls), split - 3)]
        status = ['STATUS  ' + state[0], *state[1:]]
        # Keep the action and status columns aligned even with wide characters.
        foot = []
        for i in range(5):
            left = actions[i] if i < len(actions) else ''
            right = status[i] if i < len(status) else ''
            line = ' ' + left + ' ' * (split - cells(left) - 2) + '│ ' + right
            foot.append((fit(line, w), 'title' if not i else 'review' if i == 3 else ''))
    else:
        lines = footer(' | '.join(controls), ' | '.join(state), w, min(4, h-3))
        foot = [(line, 'muted' if i == 0 else '') for i, line in enumerate(lines)]
    return head, foot


def _menu(screen, title, entries, open_item=None, *, header=(), filters=(), orders=None,
          shortcuts=None, hint='Enter private text', status='', root=False, compact='', tone=None):
    """Keep the parent's viewport alive while browsing a selected child."""
    index = anchor = retain = None
    mode = order = 0
    query = ''
    while True:
        h, w = _dimensions(screen)
        if h < 6 or w < 31:
            _show(screen, ['Resize to 32 x 6 | Q quit' if root else 'Resize to 32 x 6 | Esc back Q'], w)
            key = _key(screen)
            if key == 'q' or (not root and key in ('b', '\x1b')):
                return key == 'q'
            continue
        active = filters[mode] if filters else 'All'
        rows = [item for item in entries if query in item[0].casefold() and
                (active == 'All' or active == item[2] or
                 (active == 'Differences' and item[2] != 'Identical'))]
        controls = []
        state = []
        if filters:
            controls.append('F Filter' if screen else 'F filter')
            state.append('Filter: ' + active)
        if orders:
            name = list(orders)[order]
            rows.sort(key=lambda item: orders[name](item[1]))
            if retain is not None:
                pos = next(i for i, item in enumerate(rows) if item[1] is retain)
                anchor = (len(header) + pos, 0)
                retain = None
            controls.append('O Sort' if screen else 'O sort')
            state.append('Order: ' + name)
        if entries or query:
            controls.append('/ Search' if screen else '/ search')
        if query:
            state.append('Search: ' + query)
        # Preserve the logical row and character offset when wrapping changes.
        body = []
        labels = [(x, None) for x in header] + [(x, y) for x, y, _ in rows]
        if not rows and (entries or not header):
            labels.append(('No matches', None))
        for number, (label, payload) in enumerate(labels):
            starts = list(sc._chunks(label, w - 2))
            for a, b in zip(starts, starts[1:] + [len(label)]):
                if anchor and number == anchor[0] and a <= anchor[1]:
                    index = len(body)
                body.append((label[a:b], payload, number, a))
        anchor = None
        if index is None:
            index = next((i for i, item in enumerate(body) if item[1] is not None), 0)
        index = max(0, min(index, len(body) - 1))
        _, selected, number, _ = body[index]
        if shortcuts or (open_item and selected is not None):
            controls.insert(0, hint)
        if not root or query or mode:
            controls.insert(0, 'Esc clear' if root else 'Esc back')
        controls.extend(['Q quit', 'J/K PgUp/Dn'])
        if entries:
            state.insert(0, f'{max(0, number-len(header)+1) if rows else 0}/{len(rows)} of {len(entries)}')
        else:
            state.insert(0, f'{index+1}/{len(body)}')
        if status:
            state.append(status)
        if screen:
            caption = compact if compact and cells(title) > w else title
            head, foot = _chrome(caption, 'COMPARE' if compact else 'INSPECT', controls, state, h, w)
        else:
            head = [(title, '')]
            foot = [(line, '') for line in footer(' | '.join(controls), ' | '.join(state), w, 4)]
        room = h - len(head) - len(foot)
        start = min(max(0, index - room // 2), max(0, len(body) - room))
        lines = head
        for i, (text, _, number, _) in enumerate(body[start:start + room], start):
            style = 'muted'
            if number >= len(header) and rows:
                style = tone(*rows[number - len(header)][1:]) if tone else ''
            lines.append(('> ' + text, 'cursor') if i == index else ('  ' + text, style))
        if screen:
            lines.extend([('', '')] * (h - len(lines) - len(foot)))
        paint(screen, lines + foot, w + 1)
        key = _key(screen)
        if key in ('\x1b', 'b') and root:
            if query or mode:
                query, mode, index = '', 0, None
            continue
        if key in ('q', 'b', '\x1b'):
            return key == 'q'
        if shortcuts and key in shortcuts:
            anchor = body[index][2:]
            if shortcuts[key]():
                return True
        elif key == 'enter' and open_item and body[index][1] is not None:
            anchor = body[index][2:]
            if open_item(selected):
                return True
        elif key.startswith('/') and (entries or query):
            query = sc.escape(key[1:]).casefold()
            index = None
        elif key == 'f' and filters:
            mode = (mode + 1) % len(filters)
            index = None
        elif key == 'o' and orders:
            order = (order + 1) % len(orders)
            index = None
            retain = selected if screen else None
        else:
            index += {'up': -1, 'k': -1, 'down': 1, 'j': 1, 'pgup': -room, 'pgdn': room,
                      'home': -len(body), 'end': len(body)}.get(key, 0)
            anchor = body[max(0, min(index, len(body)-1))][2:]


def _viewer(screen, title, diff, *, compact=''):
    view = sc.Viewer(diff)
    styles = sc._styles(screen) if screen else {}
    if screen:
        styles.update(screen.colors, title=screen.c.A_BOLD, muted=screen.c.A_DIM)
    hunks = bool(view.hunks)
    while True:
        h, w = _dimensions(screen)
        if h < 6 or w < 31:
            _show(screen, ['Resize to 32 x 6 | Esc back Q'], w)
            key = _key(screen)
            if key in ('q', 'b', '\x1b'):
                return key == 'q'
            continue
        status = ('PARTIAL | ' if diff.partial else '') + ('Wrap' if view.wrap else f'Column {view.offset+1}')
        actions = 'Esc back | Q quit | W wrap | / search | arrows PgUp/Dn'
        if hunks:
            actions += ' | N/P hunks'
        if view.message:
            status += ' | ' + view.message
        if view.query:
            status += ' | Search: ' + view.query
        private = 'Private | ' + title
        if screen:
            if compact and cells(private) > w:
                private = 'Private | ' + compact
            head, foot = _chrome(private, 'DIFF' if compact or hunks else 'TEXT', actions.split(' | '),
                                 status.split(' | '), h, w)
        else:
            head = [(fit(private, w), 'warning')]
            foot = [(line, 'note') for line in footer(actions, status, w, 3)]
        room = h - len(head) - len(foot)
        page = view.page(w, room)
        rows = [[line] for line in head] + page
        if screen:
            rows.extend([[]] * (room-len(page)))
            if w >= 95 and h >= 13:
                extent = f'Rows {view.index+1}-{view.index+len(page)}/{len(view.rows)}'
                foot[0] = (fit(foot[0][0] + '  ' + extent, w), 'title')
        rows.extend([line] for line in foot)
        sc._draw(screen, rows, styles)
        key = _key(screen)
        if key in ('enter', 'cancel'):
            continue
        action = view.key(key)
        if action:
            return action == 'quit'


def _text(screen, item, parent='Persona > Memory'):
    lines = tuple(sc.Line(' ' + sc.escape(line), new=i)
                  for i, line in enumerate(item['text'].split('\n'), 1))
    return _viewer(screen, parent + ' > ' + item['path'], sc.Diff(lines))


def _file_label(item):
    return f"{item['path']}  {item['size']} B  {item.get('mtime') or 'Unknown'}  SHA-256 OK"


def _value(value):
    return 'Unknown' if value is None else str(value)


def _skill(screen, skill):
    stats = skill.get('stats') or {}
    header = [f"{skill['source']} | {ps.package_status(skill)} | Enabled: {_value(skill['enabled'])}",
              f"Locked at export: {_value(skill.get('locked'))}",
              f"Usage Count: {_value(stats.get('use_count'))} | Last Used: {_value(stats.get('last_used'))}"]
    entries = [(_file_label(f), f, '') for f in skill['files']]
    entries.extend((f"Omitted: {o['path']} ({o['reason']})", None, '') for o in skill['omissions'])
    title = 'Persona > Skills > ' + skill['path']
    return _menu(screen, title, entries, lambda f: _text(screen, f, title), header=header)


def _skills(screen, doc):
    entries = [(f"{s['path']}  {s['source']}  {ps.package_status(s)}", s, s['source']) for s in doc['skills']]
    return _menu(screen, 'Persona > Exported skills', entries, lambda s: _skill(screen, s),
                 filters=('All', 'Stock', 'TBO', 'Hub', 'Custom'), hint='Enter details and files',
                 tone=lambda s, _: {'complete': 'ready', 'limited': 'review', 'blocked': 'locked'}[ps.package_status(s)],
                 orders={'Name': lambda s: (s['path'].split('/')[-1].casefold(), s['path']),
                         'Source': lambda s: s['source'],
                         'Path': lambda s: s['path'], 'Size': lambda s: -sum(f['size'] for f in s['files'])})


def _inspect(screen, doc, info, *, nested=False):
    files = [(_file_label(f), f, '') for f in doc['components']]
    files.extend((path + ' Missing', None, '') for path in info['missing_components'])
    caps = doc.get('capabilities') or {}
    deps = [(key + ': ' + json.dumps(caps[key], ensure_ascii=False) if caps.get(key) is not None
             else key + ': Unknown', None, '') for key in ('os', 'arch', 'toolsets', 'addons', 'mcp')]
    def counts(values):
        return '  '.join(f'{key}: {value}' for key, value in sorted(values.items())) or 'none'

    header = [f"{info['format']} schema {info['schema']} | {info['namespace']} | {info['size']} B",
              f"Exported {info['exported_at']} | Hermes {_value(info['hermes_version'])} | "
              f"Installer {_value(info['installer_version'])}",
              f"Components: {info['components']} | Missing: {', '.join(info['missing_components']) or 'none'}",
              f"Skills: {info['skills']} {counts(info['sources'])} | Scripts: {info['scripts']}",
              f"Omissions: {counts(info['omissions'])} | Limited: {info['limited']} | Blocked: {info['blocked']}",
              'Valid | SHA-256 OK does not establish trust. Use a private terminal.']
    _menu(screen, 'Persona | Read-only export evidence | ' + info['namespace'], [], header=header, root=not nested,
          hint='S skills M memory D dependencies', shortcuts={
              's': lambda: _skills(screen, doc),
              'm': lambda: _menu(screen, 'Persona > Personality, profile and memory', files, lambda f: _text(screen, f)),
              'd': lambda: _menu(screen, 'Persona > Source capabilities at export', deps,
                                 status='Not requirements or destination readiness')})


_FILTERS = ('Differences', 'All', 'Added', 'Modified', 'Removed', 'Conflict', 'Unknown', 'Excluded', 'Identical')


def _index(items):
    return {item['path']: item for item in items}


def _ancestors(path):
    return (path[:i] for i, char in enumerate(path) if char == '/')


def _collisions(paths):
    conflicts = set()
    for path in paths:
        for parent in _ancestors(path):
            if parent in paths:
                conflicts.update((path, parent))
    return conflicts


def _files(prefix, left, right, omissions=(), incomplete=False):
    old, new = _index(left), _index(right)
    omitted = {}
    for item in omissions:
        omitted.setdefault(item['path'], set()).add(item['reason'])
    conflicts = _collisions(old.keys() | new.keys())
    for path in sorted(old.keys() | new.keys() | omitted.keys()):
        name = prefix + path
        reasons = set().union(*(omitted.get(p, ()) for p in (path, *_ancestors(path))))
        if reasons:
            state = 'Unknown' if reasons & {'read_error', 'too_large'} else 'Excluded'
            yield (state + ' ' + name + ': ' + ', '.join(sorted(reasons)), None, state)
            continue
        a, b = old.get(path), new.get(path)
        if path in conflicts or (incomplete and not (a and b)):
            state = 'Conflict' if path in conflicts else 'Unknown'
            yield (state + ' ' + name, None, state)
            continue
        before = sc.File(a['text'].encode()) if a else None
        after = sc.File(b['text'].encode()) if b else None
        row, = sc.compare_files({name: before} if a else {}, {name: after} if b else {}).rows
        state = {'Local': 'Added', 'Missing': 'Removed'}.get(row.state, row.state)
        stats = row.reason or f'+{row.added} -{row.removed}'
        def detail(item):
            return f"{item['size']} B {item.get('mtime') or 'Unknown'}" if item else '-'
        label = f'{state} {name} {stats} | {detail(a)} -> {detail(b)}'
        yield (label, (row, before, after), state)


def _metadata(name, a, b, *, absent=False):
    if absent:
        state = 'Added' if a is None else 'Removed'
    elif a is None or b is None:
        state = 'Unknown'
    else:
        state = 'Identical' if a == b else 'Modified'
    return (f'{state} {name}: {_value(a)} -> {_value(b)}', None, state)


def _dependencies(left, right):
    for key in ('toolsets', 'addons'):
        a, b = left.get(key), right.get(key)
        yield _metadata(key, sorted(a) if a is not None else None, sorted(b) if b is not None else None)
    if left.get('mcp') is None or right.get('mcp') is None:
        yield ('Unknown MCP inventory', None, 'Unknown')
        return
    old, new = ({s['name']: s for s in caps['mcp']} for caps in (left, right))
    for name in sorted(old.keys() | new.keys()):
        a, b = old.get(name), new.get(name)
        if not a or not b:
            state = 'Added' if b else 'Removed'
            yield (f'{state} MCP {name}', None, state)
            continue
        for key in ('transport', 'enabled', 'tools'):
            x, y = a[key], b[key]
            if key == 'tools':
                x = sorted(x) if x is not None else None
                y = sorted(y) if y is not None else None
            yield _metadata(f'MCP {name} {key}', x, y)


def _comparison(left, right):
    yield from _files('', left['components'], right['components'])
    old, new = _index(left['skills']), _index(right['skills'])
    paths = old.keys() | new.keys()
    names = Counter(path.split('/')[-1] for path in paths)
    conflicts = _collisions(paths)
    for path in sorted(paths):
        a, b = old.get(path, {}), new.get(path, {})
        if (path in conflicts or names[path.split('/')[-1]] > 1 or
                (a and b and (a['source'] != b['source'] or a.get('origin') != b.get('origin')))):
            yield ('Conflict skill identity: ' + path, None, 'Conflict')
        incomplete = any(s and ps.package_status(s) == 'blocked' for s in (a, b))
        if incomplete:
            yield ('Unknown incomplete skill: ' + path, None, 'Unknown')
        yield from _files('skills/' + path + '/', a.get('files', []), b.get('files', []),
                          a.get('omissions', []) + b.get('omissions', []), incomplete)
        yield _metadata('Activation ' + path, a.get('enabled'), b.get('enabled'),
                        absent=not (a and b) and (a or b)['enabled'] is not None)
    yield from _dependencies(left.get('capabilities') or {}, right.get('capabilities') or {})


def _comparison_tone(_, state):
    if state in ('Conflict', 'Removed'):
        return 'locked'
    if state in ('Modified', 'Unknown', 'Excluded'):
        return 'review'
    return 'ready' if state == 'Added' else 'muted'


def compare_snapshots(left, right, *, json_output=False, live=False, nested=False):
    for doc in (left, right):
        ps.validate_snapshot(doc)
    entries = list(_comparison(left, right))
    counts = Counter(state for _, _, state in entries)
    target = 'Live agent' if live else 'Second snapshot'
    direction = f"First snapshot ({left['namespace']}) -> {target} ({right['namespace']})"
    differences = sum(counts[k] for k in ('Added', 'Modified', 'Removed', 'Conflict'))
    if json_output:
        print(json.dumps({'valid': True, 'direction': direction, 'counts': dict(counts),
                          'differences': differences}, sort_keys=True))
    else:
        with _terminal() as screen:
            compact = 'First -> Live agent' if live else 'First -> Second snapshot'
            _menu(screen, direction, entries, lambda item: _diff(screen, item, direction, compact),
                  filters=_FILTERS, hint='Enter private file diff', status=f'Differences: {differences}',
                  root=not nested, compact=compact, tone=_comparison_tone)
    return 0


def _diff(screen, selection, direction, compact=''):
    row, old, new = selection
    # Persona trees have no Stock/TBO reference. Reuse the bounded unified
    # line generator but not the live manager's provenance labels or policy.
    lines = []
    remaining = sc.MAX_OUTPUT
    notice = sc.Line('! Partial: remaining diff omitted (1 MiB output limit)', 'warning')
    if row.state == 'Identical':
        lines.append(sc.Line('Identical', 'note'))
    else:
        for line in sc._unified(row.path, old, new, row.state):
            if line.style == 'header':
                text = line.text.replace('--- Reference/', '--- First/', 1).replace('+++ Installed/', '+++ Second/', 1)
                line = sc.Line(text, 'header')
            cost = len(line.text.encode()) + 1
            if cost > remaining:
                while remaining < len(notice.text) + 1:
                    remaining += len(lines.pop().text.encode()) + 1
                lines.append(notice)
                break
            remaining -= cost
            lines.append(line)
    diff = sc.Diff(tuple(lines), any(x.style == 'warning' for x in lines))
    return _viewer(screen, direction, diff, compact=compact)
