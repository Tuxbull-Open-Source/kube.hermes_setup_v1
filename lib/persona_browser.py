"""Read-only persona views. Snapshot data never leaves the process except for display."""
from collections import Counter
from contextlib import nullcontext
import json
import os
import sys

import persona_snapshot as ps
import skill_compare as sc
from setup_screen import session


def inspect_snapshot(doc, *, json_output=False, size=None):
    info = ps.summary(doc, size=size if size is not None else len(ps.encode_snapshot(doc)))
    if json_output:
        print(json.dumps(info, sort_keys=True))
    else:
        with _terminal() as screen:
            _inspect(screen, doc, info)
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
            query = ''
            while True:
                h, w = screen.win.getmaxyx()
                if w >= 8:
                    screen.win.move(h - 1, 0)
                    screen.win.clrtoeol()
                    screen.win.addstr('/' + query[-((w - 4) // 2):] + '_')
                raw = screen.win.get_wch()
                if raw in (c.KEY_ENTER, '\r', '\n'):
                    return '/' + query
                if raw == '\x1b':
                    return 'cancel'
                if raw in (c.KEY_BACKSPACE, '\b', '\x7f'):
                    query = query[:-1]
                elif isinstance(raw, str) and raw.isprintable() and len(query) < 128:
                    query += raw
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


def _menu(screen, title, entries, open_item=None, *, header=(), filters=(), orders=None,
          shortcuts=None, hint='Enter view private text'):
    """Keep the parent's viewport alive while browsing a selected child."""
    index = None
    mode = order = 0
    query = ''
    while True:
        h, w = _dimensions(screen)
        if h < 6 or w < 31:
            _show(screen, ['Resize to 32 x 6 or B/Q'], w)
            key = _key(screen)
            if key in ('q', 'b', '\x1b'):
                return key == 'q'
            continue
        active = filters[mode] if filters else 'All'
        rows = [item for item in entries if query in item[0].casefold() and
                (active == 'All' or active == item[2] or
                 (active == 'Differences' and item[2] != 'Identical'))]
        controls = []
        if filters:
            controls.append('F ' + active)
        if orders:
            name = list(orders)[order]
            rows.sort(key=lambda item: orders[name](item[1]))
            controls.append('O ' + name)
        controls.append('/' + (query or 'search'))
        # Navigate physical rows so even long paths can be read on narrow screens.
        body = []
        for label, payload in [*((x, None) for x in header), *((x, y) for x, y, _ in rows)]:
            starts = list(sc._chunks(label, w - 2))
            body.extend((label[a:b], payload) for a, b in zip(starts, starts[1:] + [len(label)]))
        if not body:
            body = [('No matches', None)]
        if index is None:
            index = next((i for i, (_, value) in enumerate(body) if value is not None), 0)
        index = max(0, min(index, len(body) - 1))
        room = h - 4
        start = min(max(0, index - room // 2), max(0, len(body) - room))
        lines = [title, ' | '.join(controls)]
        lines.extend(('> ' if i == index else '  ') + label
                     for i, (label, _) in enumerate(body[start:start + room], start))
        _show(screen, [*lines, hint, 'J/K arrows PgUp/Dn B back Q quit'], w)
        key = _key(screen)
        if key in ('q', 'b', '\x1b'):
            return key == 'q'
        if shortcuts and key in shortcuts:
            if shortcuts[key]():
                return True
        elif key == 'enter' and open_item and body[index][1] is not None:
            if open_item(body[index][1]):
                return True
        elif key.startswith('/'):
            query = sc.escape(key[1:]).casefold()
            index = None
        elif key == 'f' and filters:
            mode = (mode + 1) % len(filters)
            index = None
        elif key == 'o' and orders:
            order = (order + 1) % len(orders)
            index = None
        else:
            index += {'up': -1, 'k': -1, 'down': 1, 'j': 1, 'pgup': -room, 'pgdn': room,
                      'home': -len(body), 'end': len(body)}.get(key, 0)


def _viewer(screen, title, diff):
    view = sc.Viewer(diff)
    styles = sc._styles(screen) if screen else {}
    while True:
        h, w = _dimensions(screen)
        if h < 6 or w < 31:
            _show(screen, ['Resize to 32 x 6 or B/Q'], w)
            key = _key(screen)
            if key in ('q', 'b', '\x1b'):
                return key == 'q'
            continue
        status = ('PARTIAL | ' if diff.partial else '') + ('Wrap' if view.wrap else f'Column {view.offset+1}')
        rows = [[(sc._clip('Private | ' + title, w), 'warning')], *view.page(w, h - 3),
                [((status + ' | ' + view.message)[:w], 'note')],
                [('W wrap / search B back Q quit | arrows PgUp/Dn N/P hunks'[:w], '')]]
        sc._draw(screen, rows, styles)
        action = view.key(_key(screen))
        if action:
            return action == 'quit'


def _text(screen, item):
    lines = tuple(sc.Line(' ' + sc.escape(line), new=i)
                  for i, line in enumerate(item['text'].split('\n'), 1))
    return _viewer(screen, item['path'], sc.Diff(lines))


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
    return _menu(screen, skill['path'], entries, lambda f: _text(screen, f), header=header)


def _skills(screen, doc):
    entries = [(f"{s['path']}  {s['source']}  {ps.package_status(s)}", s, s['source']) for s in doc['skills']]
    return _menu(screen, 'Exported skills', entries, lambda s: _skill(screen, s),
                 filters=('All', 'Stock', 'TBO', 'Hub', 'Custom'), hint='Enter details and files',
                 orders={'Name': lambda s: s['path'].split('/')[-1], 'Source': lambda s: s['source'],
                         'Path': lambda s: s['path'], 'Size': lambda s: -sum(f['size'] for f in s['files'])})


def _inspect(screen, doc, info):
    files = [(_file_label(f), f, '') for f in doc['components']]
    files.extend((path + ' Missing', None, '') for path in info['missing_components'])
    caps = doc.get('capabilities') or {}
    deps = [(key + ': ' + json.dumps(caps[key], ensure_ascii=False) if caps.get(key) is not None
             else key + ': Unknown', None, '') for key in ('os', 'arch', 'toolsets', 'addons', 'mcp')]
    header = [f"{info['format']} schema {info['schema']} | {info['namespace']} | {info['size']} B",
              f"Exported {info['exported_at']} | Hermes {_value(info['hermes_version'])} | "
              f"Installer {_value(info['installer_version'])}",
              f"Components: {info['components']} | Missing: {', '.join(info['missing_components']) or 'none'}",
              f"Skills: {info['skills']} {info['sources']} | Scripts: {info['scripts']}",
              f"Omissions: {info['omissions']} | Limited: {info['limited']} | Blocked: {info['blocked']}",
              'Valid | SHA-256 OK does not establish trust. Use a private terminal.']
    _menu(screen, 'Persona | Read-only export evidence', [], header=header,
          hint='S skills M memory D dependencies', shortcuts={
              's': lambda: _skills(screen, doc),
              'm': lambda: _menu(screen, 'Personality, profile and memory', files, lambda f: _text(screen, f)),
              'd': lambda: _menu(screen, 'Source capabilities at export', deps,
                                 hint='Not requirements or destination readiness')})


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


def compare_snapshots(left, right, *, json_output=False, live=False):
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
            _menu(screen, direction, entries, lambda item: _diff(screen, item, direction),
                  filters=_FILTERS, hint=f'Differences: {differences} | Enter private file diff | F filter')
    return 0


def _diff(screen, selection, direction):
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
    return _viewer(screen, direction, sc.Diff(tuple(lines), any(x.style == 'warning' for x in lines)))
