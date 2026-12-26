"""Local-first persona overview. Resolve a live target only for live actions."""
import fcntl
import hashlib
import json
import os
import shutil
import stat
import sys
from contextlib import nullcontext

import persona_layout as layout
from persona_panels import action_rows
import persona_snapshot as ps
from persona_cli import export, load_target, safe
from persona_layout import label
from setup_screen import session
from tui_layout import footer, paint, search


def read(row):
    return ps.read_snapshot(row['path'], expected=row['identity'])


def rehearsal(row):
    path = row['path']
    if not path.name.endswith('-pre-import.json'):
        return ''
    status = 'Unknown'
    try:
        with ps._directory(path.parent) as parent:
            fd = os.open(path.name + '.test', os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(fd)
                if (stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 512
                        and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600):
                    result = json.loads(stream.read(513), object_pairs_hook=ps._unique)
                    if (isinstance(result, dict) and result.get('result') in ('Passed', 'Failed', 'Not performed')
                            and result.get('sha256') == hashlib.sha256(ps.encode_snapshot(read(row))).hexdigest()):
                        status = result['result']
    except (OSError, ValueError, RecursionError):
        pass
    return 'Pre-import | Test: ' + status + '  '


def delete(row):
    prompt = label(row)
    if input('Permanently delete? Type ' + prompt + ' to confirm: ') != prompt:
        print('Cancelled.')
        return
    path = row['path']
    with ps._directory(path.parent) as parent:
        fcntl.flock(parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            os.stat(path.name + '.active', dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise ps.SnapshotError('Retained for recovery. Reconcile the pending import before deletion.')
        info = os.fstat(parent)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ps.SnapshotError('Deletion requires a private store')
        ps._read(parent, path.name, row['identity'])
        current = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if ps._identity(current) != row['identity']:
            raise ps.SnapshotError('Snapshot selection changed')
        os.unlink(path.name, dir_fd=parent)
        try:
            os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            print('Deleted:', prompt)
            return
        raise ps.SnapshotError('Could not verify removal')


def choose(title, items, pos, hint, *, main=None, explicit=None, menu=None):
    tty = sys.stdin.isatty() and sys.stdout.isatty() and os.getenv('TERM', 'dumb') not in ('', 'dumb')
    with (session() if tty else nullcontext()) as screen:
        while True:
            pos = min(max(pos, 0), max(0, len(items)-1))
            lines = items or ['No snapshots in this view.']
            if screen:
                c = screen.c
                h, w = screen.win.getmaxyx()
                if h < 6 or w < 24:
                    screen.draw([('Resize to 24 x 6 | ' + ('Q quit' if main else 'Esc back'), 0)], w)
                    key = screen.win.get_wch()
                    if key in ('q', 'Q') or (not main and key in ('b', 'B', '\x1b')):
                        return pos, key.lower()
                    continue
                if main:
                    page, room = main(pos, w, h)
                    paint(screen, page, w)
                elif menu and w >= 62 and h >= 13:
                    room = len(items)
                    page = [(' TBO PERSONA MANAGER / ACTIONS', 'title')]
                    page.extend(action_rows(menu[0], menu[1], pos, w, h - 1))
                    paint(screen, page, w)
                else:
                    action = (explicit or {}).get(pos)
                    shortcuts = hint if not action else f'Esc back | {action} | Up/Down'
                    count = f'{pos+1 if items else 0}/{len(items)}'
                    foot = footer(shortcuts, count, w-1, min(4, h-3))
                    room = h - 1 - len(foot)
                    start = min(max(0, pos-room//2), max(0, len(lines)-room))
                    page = [(('> ' if items and i == pos else '  ') + line, c.A_REVERSE if items and i == pos else 0)
                            for i, line in enumerate(lines[start:start+room], start)]
                    screen.draw([(title, c.A_BOLD)] + page + [('', 0)] * (room-len(page)) + [(x, 0) for x in foot], w)
                key = screen.win.get_wch()
                if main and key == '/':
                    result = search(screen)
                    if result == 'cancel':
                        continue
                    return pos, result
                if key in (c.KEY_PPAGE, c.KEY_NPAGE, c.KEY_HOME, c.KEY_END):
                    pos = {c.KEY_PPAGE: pos-room, c.KEY_NPAGE: pos+room, c.KEY_HOME: 0, c.KEY_END: len(items)-1}[key]
                    continue
                if key == c.KEY_RESIZE:
                    continue
                key = {c.KEY_UP: 'k', c.KEY_DOWN: 'j', c.KEY_ENTER: '', '\n': '', '\r': ''}.get(key, key)
                if not isinstance(key, str):
                    continue
            else:
                if main:
                    w = max(24, shutil.get_terminal_size((120, 24)).columns)
                    page, _ = main(pos, w, None)
                    paint(None, page, w)
                else:
                    print(title)
                    for i, line in enumerate(lines):
                        print('>' if i == pos else ' ', line)
                try:
                    key = input(hint + ' > ')
                    if main and key == '/':
                        key += input('Search: ')
                except EOFError:
                    return pos, 'q'
            key = key.lower()
            if key in ('j', 'k'):
                pos += 1 if key == 'j' else -1
            elif not key and pos in (explicit or {}):
                continue
            elif not main and key == ' ':
                continue
            else:
                return pos, key


def actions(row, many, live):
    opts = [('v', 'Inspect')]
    if live:
        opts.append(('d', 'Compare with current agent'))
    if many:
        opts.append(('o', 'Compare with another snapshot'))
    if live:
        opts.append(('i', 'Import preview'))
    dest = 'Global' if row['store'] == 'Setup' else 'Setup'
    opts += [('c', 'Copy to ' + dest), ('x', 'Delete'), ('b', 'Back')]
    explicit = {i: k.upper() + ' ' + text.lower() for i, (k, text) in enumerate(opts) if k in ('c', 'x')}
    pos, key = choose('Persona > Actions > ' + label(row), [f'[{k.upper()}] {text}' for k, text in opts],
                      0, 'Esc back | Enter selects | Up/Down', explicit=explicit, menu=(label(row), opts))
    return opts[pos][0] if not key else key if key in dict(opts) else 'b'


def act(app, root, path, row, rows, key):
    doc = read(row)
    if key == 'x':
        delete(row)
    elif key == 'c':
        dest = ps.write_snapshot(doc, root=root, global_store=row['store'] == 'Setup')
        app.require(ps.read_snapshot(dest) == doc, 'Copy readback mismatch.')
        print('Copied:', label(row), '->', safe(dest))
    elif key == 'v':
        from persona_browser import inspect_snapshot
        inspect_snapshot(doc, size=row['size'], nested=True)
    elif key == 'o':
        others = [r for r in rows if r['valid'] and r['path'] != row['path']]
        if others:
            pos, selected = choose('Compare ' + label(row) + ' to:', [label(r) for r in others],
                                   0, 'Esc back | Enter selects | Up/Down')
            if not selected:
                from persona_browser import compare_snapshots
                compare_snapshots(doc, read(others[pos]), nested=True)
    elif key in ('d', 'i'):
        config = load_target(app, path)
        if key == 'd':
            from persona_browser import compare_snapshots
            from persona_capture import capture
            compare_snapshots(doc, capture(app, root, config), live=True, nested=True)
        else:
            from persona_import import review
            review(app, root, path, config, doc)


def manage(app, root, path):
    mode = sort = 0
    selected = None
    query = ''
    while True:
        rows = ps.list_snapshots(root=root)
        if not any(r['path'] == selected for r in rows):
            selected = None
        scope, order = layout.FILTERS[mode], layout.ORDERS[sort]
        visible, start = layout.listing(rows, selected, scope, query, order)
        configured = path.is_file()
        statuses = {r['path']: rehearsal(r).strip() for r in visible if r['valid']}

        def render(pos, width, height):
            return layout.overview(rows, visible, pos, width, height, configured=configured,
                                   scope=scope, query=query, order=order, statuses=statuses)

        pos, key = choose('', visible, start, 'Persona Manager', main=render)
        selected = layout.remember(selected, visible, start, pos, key)
        try:
            if key == 'q':
                return 0
            if key == 'f':
                mode = (mode+1) % len(layout.FILTERS)
            elif key == 'o':
                sort = (sort+1) % len(layout.ORDERS)
            elif key.startswith('/'):
                query = key[1:].casefold()
            elif key == '\x1b' and (mode or query):
                mode, query = 0, ''
            elif key == 'e' and configured:
                choice = input('Export to [S]etup / [G]lobal / Enter cancels: ').lower()
                if choice in ('s', 'g'):
                    note = input('Optional non-secret note (Esc then Enter cancels): ')
                    if '\x1b' not in note:
                        export(app, root, path, global_store=choice == 'g', note=note or None)
            elif visible and key in ('', ' '):
                row = visible[pos]
                if not row['valid']:
                    print('Invalid snapshot. Verify format, size and checksums.')
                    continue
                key = 'v' if not key else actions(row, sum(r['valid'] for r in rows) > 1, configured)
                if key != 'b':
                    act(app, root, path, row, rows, key)
        except EOFError:
            return 0
        except FileExistsError:
            print('Destination exists. Nothing overwritten.')
        except (app.InputError, ps.SnapshotError) as error:
            print('Cannot complete action:', safe(error))
        except OSError:
            print('Snapshot operation failed. Verify the selected file and permissions.')
