"""Local-first persona overview. Resolve a live target only for live actions."""
import fcntl
import hashlib
import json
import os
import stat
import sys
from contextlib import nullcontext

import persona_snapshot as ps
from persona_cli import export, load_target, safe
from setup_screen import session
from tui_layout import footer, search


def label(row):
    return row['store'] + '/' + safe(row['path'].name)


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


def choose(title, items, pos, hint, main=False, *, status='', explicit=None):
    tty = sys.stdin.isatty() and sys.stdout.isatty() and os.getenv('TERM', 'dumb') not in ('', 'dumb')
    with (session() if tty else nullcontext()) as screen:
        while True:
            pos = min(max(pos, 0), max(0, len(items)-1))
            lines = items or ['No snapshots in this view.']
            if screen:
                c = screen.c
                h, w = screen.win.getmaxyx()
                if h < 6 or w < 24:
                    raise ps.SnapshotError('Enlarge the terminal or use TERM=dumb')
                action = (explicit or {}).get(pos)
                shortcuts = hint if not action else f'Esc back | {action} | Up/Down'
                count = f'{pos+1 if items else 0}/{len(items)}'
                foot = footer(shortcuts, count + (' | ' + status if status else ''), w-1, min(4, h-3))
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
                print(title + (' | ' + status if status else ''))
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
                      0, 'Esc back | Enter selects | Up/Down', explicit=explicit)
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
    pos = mode = 0
    query = ''
    filters = ('All', 'Setup', 'Global')
    while True:
        rows = ps.list_snapshots(root=root)
        visible = [r for r in rows if (not mode or r['store'] == filters[mode]) and
                   query in (label(r) + ' ' + str(r['namespace']) + ' ' + str(r['note'])).casefold()]
        live = path.is_file()
        title = f'Persona Manager | {len(rows)} snapshots'
        status = 'Filter: ' + filters[mode] + (' | Search: ' + safe(query) if query else '')
        if not live:
            title += ' | Offline'
        lines = [rehearsal(r) + safe('{store}  {namespace}  {exported_at}  {skills} skills  {size} B  '.format(**r)) +
                 safe(r['note'] or '') + '  ' + safe(r['path'].name) if r['valid'] else 'Invalid: ' + label(r)
                 for r in visible]
        hint = 'Esc clear | ' if mode or query else ''
        if lines:
            hint += 'Enter Inspect | Space Actions | Up/Down | '
        hint += '/ Search | F Filter | ' + ('E Export | ' if live else '') + 'Q Quit'
        pos, key = choose(title, lines, pos, hint, True, status=status)
        try:
            if key == 'q':
                return 0
            if key == 'f':
                mode, pos = (mode+1) % len(filters), 0
            elif key.startswith('/'):
                query, pos = key[1:].casefold(), 0
            elif key == '\x1b' and (mode or query):
                mode, query, pos = 0, '', 0
            elif key == 'e':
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
                key = 'v' if not key else actions(row, sum(r['valid'] for r in rows) > 1, live)
                if key != 'b':
                    act(app, root, path, row, rows, key)
                    refreshed = ps.list_snapshots(root=root)
                    if row['path'] in [r['path'] for r in refreshed] and key == 'c' and not mode and not query:
                        pos = next(i for i, r in enumerate(refreshed) if r['path'] == row['path'])
        except EOFError:
            return 0
        except FileExistsError:
            print('Destination exists. Nothing overwritten.')
        except (app.InputError, ps.SnapshotError) as error:
            print('Cannot complete action:', safe(error))
        except OSError:
            print('Snapshot operation failed. Verify the selected file and permissions.')
