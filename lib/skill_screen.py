"""Shared first-install and live planning screens."""
import os
import sys
import textwrap

from setup_screen import session


def preview(view):
    if not view.live:
        return [f'First install only. Ansible add-on: {view.addon}', *sorted(view.selection)]
    rows = [f'{action}  {name}' for name, action in sorted(view.actions.items())]
    if getattr(view, 'uncertain', False):
        return ['Previous apply unconfirmed. Verify completion and actual files before clearing this local plan.']
    if not rows:
        return ['Save empty selection to clear the local live plan.']
    if view.actions.get('tbo-ansible') == 'Remove':
        rows.append('Enabled bootstrap can recreate tbo-ansible.')
    return ['Save local plan only. Run maintenance.sh skill apply separately.',
            'Replace or remove can discard local edits. No automatic backup.', '', *rows]


def listing(view, query):
    rows = []
    for name, entry in view.entries.items():
        if view.live:
            state = view.states[name]
            action = view.actions.get(name, '-')
            mark = '*' if name in view.actions else ' '
        else:
            included = name in view.profiles[view.role]['skills']
            selected = name in view.selection
            mark = 'x' if selected else ' '
            state = 'Included' if included else 'Available'
            action = ('Add' if selected else 'Skip') if selected != included else '-'
            if entry.source == 'Add-on':
                mark, state, action = '-', 'Separate', 'Configure'
        if query.lower() in f'{name} {state} {entry.source}'.lower():
            rows.append((name, mark, state, action))
    if not view.live:
        rows.sort(key=lambda row: (row[0] in view.profiles[view.role]['skills'],
                                   view.entries[row[0]].source != 'Optional', row[0]))
    return rows


def paint(screen, lines, width):
    if not screen:
        print('\n'.join(line for line, style in lines))
        return
    styles = dict(screen.colors, title=screen.c.A_BOLD, cursor=screen.c.A_REVERSE,
                  muted=screen.c.A_DIM)
    screen.draw([(line, styles.get(style, 0)) for line, style in lines], width)


def interact(view, screen):
    planning = view.live
    inspecting = planning and (view.staged or getattr(view, 'uncertain', False))
    pos = 0
    query = ''
    panel = None
    offset = 0
    searching = False
    if screen:
        c = screen.c
        keys = {c.KEY_UP: 'k', c.KEY_DOWN: 'j', c.KEY_NPAGE: 'pgdn', c.KEY_PPAGE: 'pgup',
                c.KEY_ENTER: 'enter', c.KEY_BACKSPACE: 'backspace'}
    while True:
        h, w = screen.win.getmaxyx() if screen else (max(100, 2 * len(view.entries) + 10), 84)
        if w < 62 or h < 13:
            paint(screen, [('Resize to 62 x 13 or Q to quit', 'review')], w)
            if screen.win.get_wch() in ('q', 'Q'):
                return
            continue
        rows = listing(view, query)
        pos = max(0, min(pos, len(rows) - 1))
        name = rows[pos][0] if rows else None
        label = view.profiles[view.role]['alias'].title()
        mode = 'LIVE / PLAN' if planning else 'NEW INSTALL'
        count = (f'{view.installed} present, {len(view.actions)} pending' if planning else
                 f'{len(view.selection)} selected')
        source = 'default profile' if planning else 'offline'
        lines = [(f' TBO SKILL MANAGER   /   {mode}   /   {view.namespace}', 'title'),
                 (f' {label}   |   {len(view.entries)} skills   |   {count}   |   {source}', 'ready'),
                 ('-' * (w - 1), 'muted')]
        if panel:
            title, content = panel
            body = [line for item in content for line in (textwrap.wrap(item, w-4) or [''])]
            room = h - 6
            offset = max(0, min(offset, len(body) - room))
            lines.append((' ' + title, 'title'))
            for line in body[offset:offset+room]:
                style = 'locked' if line.startswith('-') else 'ready' if line.startswith('+') else ''
                lines.append(('  ' + line, style))
            confirm = title == 'PLAN PREVIEW'
            hint = ' Y Save selection    B Back    Q Discard' if confirm else ' Up/Down Scroll    B Back    Q Quit'
            if confirm and planning and not view.actions:
                hint = ' Y Clear plan    B Back    Q Quit'
            lines += [('', ''), (hint, 'review' if confirm else 'muted')]
        else:
            size = w - 40
            compact = any(len(n) > size for n, *_ in rows)
            header = '     SKILL / SOURCE / STATE / ACTION' if compact else (
                f'     {"SKILL":<{size}} {"SOURCE":<10} {"STATE":<11} ACTION')
            lines.append((header, 'muted'))
            height = 2 if compact else 1
            room = (h - 10) // height
            start = max(0, min(pos - room // 2, len(rows) - room))
            for i, (n, mark, state, action) in enumerate(rows[start:start+room], start):
                source = view.entries[n].source.replace('Administrator', 'Admin')
                details = f'{source:<10} {state:<11} {action}'
                line = f' [{mark}] {n}' if compact else f' [{mark}] {n:<{size}} {details}'
                style = 'locked' if state == 'Conflict' or action in ('Remove', 'Replace') else 'review' if state in (
                    'Diverged', 'Incomplete', 'Modified', 'Unknown', 'Update') else 'ready' if mark != ' ' or state == 'Original' else ''
                lines.append((line, 'cursor' if screen and i == pos else style))
                if not screen and i == pos:
                    lines[-1] = ('>' + line[1:], '')
                if compact:
                    lines.append(('     ' + details, 'cursor' if screen and i == pos else style))
            if screen:
                lines += [('', '')] * (h - 10 - height * min(room, len(rows)))
            lines.append(('-' * (w - 1), 'muted'))
            lines.append((' ' + (view.entries[name].description if name else 'No match. Clear the filter.'), 'title'))
            status = 'First install only'
            if planning:
                status = 'Starter verified' if view.verified else 'Origin unverified'
            if view.changed:
                status = 'Stale or attempted plan: check results first' if planning else 'Catalog changed: review before saving'
            if planning and getattr(view, 'uncertain', False):
                status = 'Previous apply unconfirmed: inspect; R/S/Y clear'
            if planning and view.staged:
                status = 'Unresolved staging: inspect only'
            lines.append((f' {pos+1 if rows else 0}/{len(rows)}   Filter: {query or "all"}   |   {status}', 'review'))
            if inspecting:
                lines.append((' D Compare' if view.staged else ' D Compare   R then S Review clearing plan', ''))
            elif planning:
                lines.append((' D Compare   U All updates   R Clear   S Save plan', ''))
            else:
                lines.append((' R Starter defaults    S Review and save    Q Discard', ''))
            lines.append((' Up/Down or J/K   Enter Info' if inspecting else ' Up/Down or J/K   Space/X Cycle   Enter Info   S Review', ''))
            lines.append((' Search: ' + query + '_' if searching else ' / Filter by name, source or state   Esc Clear   Q Quit', 'review'))
        if not screen and not inspecting:
            lines.append((' Line mode: J/K move, X cycle, /text filter, / clear, B back, Q quit', ''))
        paint(screen, lines, w)
        if screen:
            raw = screen.win.get_wch()
            if raw == c.KEY_RESIZE:
                continue
            key = keys.get(raw, raw)
        else:
            raw = sys.stdin.readline()
            if not raw:
                return
            key = raw.rstrip('\n')
            if key.startswith('/') and not panel:
                query, pos = ''.join(ch for ch in key[1:40] if ch.isascii() and ch.isprintable()), 0
                continue
        if not isinstance(key, str):
            continue
        key = key.lower()
        if key in ('', '\n', '\r'):
            key = 'enter'
        if searching:
            if key in ('enter', '\x1b'):
                searching = False
                if key == '\x1b':
                    query = ''
            elif key in ('backspace', '\x7f', '\b'):
                query = query[:-1]
            elif len(key) == 1 and key.isascii() and key.isprintable() and len(query) < w-46:
                query += key
            continue
        if key == 'q':
            return
        if key in ('j', 'k', 'pgdn', 'pgup'):
            step = {'j': 1, 'k': -1, 'pgdn': room, 'pgup': -room}[key]
            if panel:
                offset += step
            else:
                pos += step
        elif panel:
            if panel[0] == 'PLAN PREVIEW' and key == 'y':
                return True
            if key in ('b', 'enter', '\x1b'):
                panel = None
                offset = 0
        elif planning and key in ('enter', 'd'):
            if name:
                panel = (name, [view.entries[name].description, view.states[name], *view.details[name]])
        elif planning and view.staged and key == 'r':
            continue
        elif key == 'r':
            view.reset()
            if planning:
                view.clearing = True
            query, pos = '', 0
        elif key == '/':
            searching, query, pos = True, '', 0
        elif key == '\x1b':
            query, pos = '', 0
        elif planning and (view.staged or getattr(view, 'uncertain', False)) and key in ('x', ' ', 'u', 's'):
            if not view.staged and key == 's' and getattr(view, 'clearing', False):
                panel = ('PLAN PREVIEW', preview(view))
            else:
                panel = ('INSPECT ONLY', [status])
        elif key == 's':
            panel = ('PLAN PREVIEW', preview(view))
        elif key == 'u' and view.live:
            view.updates()
        elif name and key in ('x', ' '):
            if planning and (view.states[name] == 'Conflict' or '+' in (view.local[name] or {})):
                panel = (name, view.details[name])
            else:
                view.toggle(name)
        elif name and key == 'enter':
            entry = view.entries[name]
            panel = (name, [entry.description, 'Catalog files:', *sorted(entry.files)])


def show(state):
    if sys.stdin.isatty() and sys.stdout.isatty() and os.getenv('TERM', 'dumb') not in ('', 'dumb'):
        with session() as screen:
            return interact(state, screen)
    return interact(state, None)
