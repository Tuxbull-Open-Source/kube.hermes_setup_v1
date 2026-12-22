"""Shared first-install, demo and live planning screens."""
import difflib
import os
import sys
import textwrap

from skill_catalog import Demo
from setup_screen import session


def differences(demo, name):
    installed = demo.local[name] or {}
    catalog = demo.entries[name].files
    for path in sorted(installed.keys() | catalog.keys()):
        local = installed.get(path, b'').decode().splitlines()
        wanted = catalog.get(path, b'').decode().splitlines()
        yield from difflib.unified_diff(local, wanted, 'demo/' + path, 'catalog/' + path, lineterm='')


def preview(demo):
    if not demo.live:
        addon = 'separate' if demo.simulated else demo.addon
        return [f'First install only. Ansible add-on: {addon}', *sorted(demo.selection)]
    rows = [f'{action}  {name}' for name, action in sorted(demo.actions.items())]
    if getattr(demo, 'uncertain', False):
        return ['Previous apply unconfirmed. Verify completion and actual files before clearing this local plan.']
    if not rows:
        return ['No changes selected.' if demo.simulated else 'Save empty selection to clear the local live plan.']
    if demo.actions.get('tbo-ansible') == 'Remove':
        rows.append('Enabled bootstrap can recreate tbo-ansible.')
    return ['DEMO only. Before a real apply, verify your Velero backup.' if demo.simulated else
            'Save local plan only. Run maintenance.sh skill apply separately.',
            'Replace or remove can discard local edits. No automatic backup.', '', *rows]


def listing(demo, query):
    rows = []
    for name, entry in demo.entries.items():
        if demo.live:
            state = demo.states[name]
            action = demo.actions.get(name, '-')
            mark = '*' if name in demo.actions else ' '
        else:
            included = name in demo.profiles[demo.role]['skills']
            selected = name in demo.selection
            mark = 'x' if selected else ' '
            state = 'Included' if included else 'Available'
            action = ('Add' if selected else 'Skip') if selected != included else '-'
            if entry.source == 'Add-on':
                mark, state, action = '-', 'Separate', 'Configure'
        if query.lower() in f'{name} {state} {entry.source}'.lower():
            rows.append((name, mark, state, action))
    if not demo.live:
        rows.sort(key=lambda row: (row[0] in demo.profiles[demo.role]['skills'],
                                   demo.entries[row[0]].source != 'Optional', row[0]))
    return rows


def paint(screen, lines, width):
    if not screen:
        print('\n'.join(line for line, style in lines))
        return
    styles = dict(screen.colors, title=screen.c.A_BOLD, cursor=screen.c.A_REVERSE,
                  muted=screen.c.A_DIM)
    screen.draw([(line, styles.get(style, 0)) for line, style in lines], width)


def interact(demo, screen):
    planning = demo.live and not demo.simulated
    inspecting = planning and (demo.staged or getattr(demo, 'uncertain', False))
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
        h, w = screen.win.getmaxyx() if screen else (100, 84)
        if w < 62 or h < 13:
            paint(screen, [('Resize to 62 x 13 or Q to quit', 'review')], w)
            if screen.win.get_wch() in ('q', 'Q'):
                return
            continue
        rows = listing(demo, query)
        pos = max(0, min(pos, len(rows) - 1))
        name = rows[pos][0] if rows else None
        role = demo.roles[0] if demo.live and demo.simulated else demo.role
        label = demo.profiles[role]['alias'].title()
        mode = 'MAINTENANCE' if demo.live else 'NEW INSTALL'
        count = f'{len(demo.actions)} pending' if demo.live else f'{len(demo.selection)} selected'
        target = 'DEMO ONLY' if demo.simulated else demo.namespace
        if planning:
            mode = 'LIVE / PLAN'
            count = f'{demo.installed} present, {len(demo.actions)} pending'
        source = 'default profile' if planning else 'offline'
        lines = [(f' TBO SKILL MANAGER   /   {mode}   /   {target}', 'title'),
                 (f' {label}   |   {len(demo.entries)} skills   |   {count}   |   {source}', 'ready'),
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
            confirm = not demo.simulated and title == 'PLAN PREVIEW'
            hint = ' Y Save selection    B Back    Q Discard' if confirm else ' Up/Down Scroll    B Back    Q Quit'
            if confirm and planning and not demo.actions:
                hint = ' Y Clear plan    B Back    Q Quit'
            lines += [('', ''), (hint, 'review' if confirm else 'muted')]
        else:
            size = w - 40
            last = ' ACTION'
            lines.append((f'     {"SKILL":<{size}} {"SOURCE":<10} {"STATE":<11}{last}', 'muted'))
            room = h - 10
            start = max(0, min(pos - room // 2, len(rows) - room))
            for i, (n, mark, state, action) in enumerate(rows[start:start+room], start):
                line = f' [{mark}] {n[4:]:<{size}.{size}} {demo.entries[n].source.replace("Administrator", "Admin"):<10} {state:<11}' + ' ' + action
                style = 'locked' if state == 'Conflict' or action in ('Remove', 'Replace') else 'review' if state in (
                    'Diverged', 'Incomplete', 'Modified', 'Unknown', 'Update') else 'ready' if mark != ' ' or state == 'Original' else ''
                lines.append((line, 'cursor' if screen and i == pos else style))
                if not screen and i == pos:
                    lines[-1] = ('>' + line[1:], '')
            if screen:
                lines += [('', '')] * (room - min(room, len(rows)))
            lines.append(('-' * (w - 1), 'muted'))
            lines.append((' ' + (demo.entries[name].description if name else 'No match. Clear the filter.'), 'title'))
            status = 'Nothing saved or applied' if demo.simulated else 'First install only'
            if planning:
                status = 'Starter verified' if demo.verified else 'Origin unverified'
            if demo.changed:
                status = 'Stale or attempted plan: check results first' if planning else 'Catalog changed: review before saving'
            if planning and getattr(demo, 'uncertain', False):
                status = 'Previous apply unconfirmed: inspect; R/S/Y clear'
            if planning and demo.staged:
                status = 'Unresolved staging: inspect only'
            lines.append((f' {pos+1 if rows else 0}/{len(rows)}   Filter: {query or "all"}   |   {status}', 'review'))
            if inspecting:
                lines.append((' D Compare' if demo.staged else ' D Compare   R then S Review clearing plan', ''))
            elif planning:
                lines.append((' D Compare   U All updates   R Clear   S Save plan', ''))
            elif demo.simulated:
                lines.append((' M Switch mode   ' + ('U All updates   D Diff   R Clear actions' if demo.live else 'P Next starter (resets)   R Defaults'), ''))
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
            if not demo.simulated and panel[0] == 'PLAN PREVIEW' and key == 'y':
                return True
            if key in ('b', 'enter', '\x1b'):
                panel = None
                offset = 0
        elif planning and key in ('enter', 'd'):
            if name:
                panel = (name, [demo.entries[name].description, demo.states[name], *demo.details[name]])
        elif planning and demo.staged and key == 'r':
            continue
        elif key == 'r' or (demo.simulated and key in ('m', 'p')):
            if key == 'r':
                demo.reset()
                if planning:
                    demo.clearing = True
            elif key == 'm':
                demo.switch()
            else:
                demo.next_role()
            query, pos = '', 0
        elif key == '/':
            searching, query, pos = True, '', 0
        elif key == '\x1b':
            query, pos = '', 0
        elif planning and (demo.staged or getattr(demo, 'uncertain', False)) and key in ('x', ' ', 'u', 's'):
            if not demo.staged and key == 's' and getattr(demo, 'clearing', False):
                panel = ('PLAN PREVIEW', preview(demo))
            else:
                panel = ('INSPECT ONLY', [status])
        elif key == 's':
            panel = ('PLAN PREVIEW', preview(demo))
        elif key == 'u' and demo.live:
            demo.updates()
        elif name and key in ('x', ' '):
            if planning and (demo.states[name] == 'Conflict' or '+' in (demo.local[name] or {})):
                panel = (name, demo.details[name])
            else:
                demo.toggle(name)
        elif name and key == 'enter':
            entry = demo.entries[name]
            panel = (name, [entry.description, 'Catalog files:', *sorted(entry.files)])
        elif name and key == 'd' and demo.live:
            panel = (name + ' / simulated vs catalog', list(differences(demo, name)) or ['Identical'])


def demo(root):
    return show(Demo(root))


def show(state):
    if sys.stdin.isatty() and sys.stdout.isatty() and os.getenv('TERM', 'dumb') not in ('', 'dumb'):
        with session() as screen:
            return interact(state, screen)
    return interact(state, None)
