"""Shared first-install and live planning screens."""
import os
import shutil
import sys
import textwrap
from collections import Counter

from setup_screen import session
from skill_catalog import digest
import skill_layout


def preview(view):
    if not view.live:
        return [f'First install only. Ansible add-on: {view.addon}', *sorted(view.selection)]
    if getattr(view, 'uncertain', False):
        return ['Previous apply unconfirmed. Verify completion and actual files before clearing this local plan.']
    if not view.actions:
        return ['Save empty selection to clear the local live plan.']
    context = getattr(view, 'config', {}).get('context', 'Unknown')
    if getattr(view, 'lock_plan', False):
        return [f'Target: {context} / {view.namespace} / default profile',
                'Save local plan only. Run maintenance.sh skill apply separately.', *view.lock_preview()]
    rows = []
    totals = Counter()
    for name, action in sorted(view.actions.items()):
        rows += ['', f'{action}  {name}  ({view.sources[name]})']
        if not hasattr(view, 'effects'):
            rows.append('File effects unavailable.')
            continue
        effects = view.effects(name, action)
        counts = {label: len(paths) for label, paths in effects.items()}
        totals.update(counts)
        rows.append('  '.join(f'{label}:{n}' for label, n in counts.items()))
        for label, paths in effects.items():
            rows.extend(f'{label}: {path}' for path in paths)
    return [f'Target: {context} / {view.namespace} / default profile',
            'Reference: running image' if any(view.sources[n] == 'Stock' for n in view.actions)
            else 'Reference: installer checkout',
            'Save local plan only. Run maintenance.sh skill apply separately.',
            'Overwritten and deleted files lose local edits. No automatic backup.',
            'Total: ' + '  '.join(f'{label}:{n}' for label, n in totals.items()), *rows]


FILTERS = ('All', 'Installed', 'TBO', 'Stock', 'Hub', 'Custom', 'Modified', 'Available', 'Disabled', 'Conflict',
           'Locked', 'Unlocked')


def group(source):
    return source if source in ('TBO', 'Stock', 'Custom', 'Conflict') else 'Hub'


def summary(view):
    counts = Counter(group(view.sources[n]) for n in view.present)
    counts['Conflict'] = sum(view.states[n] == 'Conflict' for n in view.sources)
    available = sum(view.states[n] in ('Available', 'Removed') for n in view.entries)
    counts['Available'] = available
    keys = ['Stock', 'TBO', 'Hub', 'Custom', 'Available']
    if counts['Conflict']:
        keys.append('Conflict')
    counts.update(view.curator(n) for n in view.present)
    keys.extend(['Locked', 'Unlocked'])
    return ' '.join(f'{key}:{counts[key]}' for key in keys)


ORDERS = ('Name', 'Source', 'State', 'Most used', 'Least used', 'Last used', 'Last modified')


def listing(view, query, mode='All', order='Name'):
    rows = []
    keys = view.sources if view.live else view.entries
    for name in sorted(keys, key=lambda p: (p.split('/')[-1].casefold(), p)):
        entry = view.entries.get(name)
        if view.live:
            state = view.states[name]
            action = view.actions.get(name, '-')
            mark = '*' if name in view.actions else ' '
            source = view.sources[name]
            disabled = name in (view.disabled or ()) and name in view.present
            groups = {'All', group(source)}
            if state == 'Conflict':
                groups.add('Conflict')
            if name in view.present:
                groups.add('Installed')
                groups.add(view.curator(name))
            if state in ('Available', 'Removed'):
                groups.add('Available')
            if state in ('Modified', 'Diverged'):
                groups.add('Modified')
            if disabled:
                groups.add('Disabled')
            if mode not in groups:
                continue
            search = f'{name} {source} {state} {entry.source if entry else group(source)}'
            if disabled:
                search += ' disabled'
        else:
            included = name in view.profiles[view.role]['skills']
            selected = name in view.selection
            mark = 'x' if selected else ' '
            state = 'Included' if included else 'Available'
            action = ('Add' if selected else 'Skip') if selected != included else '-'
            if entry.source == 'Add-on':
                mark, state, action = '-', 'Separate', 'Configure'
            search = f'{name} {state} {entry.source}'
        if query.casefold() in search.casefold():
            rows.append((name, mark, state, action))
    if not view.live:
        rows.sort(key=lambda row: (row[0] in view.profiles[view.role]['skills'],
                                   view.entries[row[0]].source != 'Optional', row[0]))
    elif order == 'Source':
        rows.sort(key=lambda row: view.sources[row[0]].casefold())
    elif order == 'State':
        rows.sort(key=lambda row: (row[2] == 'Unknown', row[2].casefold()))
    elif order != 'Name':
        field = {'Most used': 'use_count', 'Least used': 'use_count',
                 'Last used': 'last_used_at', 'Last modified': 'modified_at'}[order]
        # Stable sorts retain name/path ties. ISO dates are normalized to UTC.
        known, missing = [], []
        for row in rows:
            (known if field in view.metadata.get(row[0], {}) else missing).append(row)
        known.sort(key=lambda row: view.metadata[row[0]][field], reverse=order != 'Least used')
        rows = known + missing
    return rows


def paint(screen, lines, width):
    if not screen:
        print('\n'.join(line for line, style in lines))
        return
    styles = dict(screen.colors, title=screen.c.A_BOLD, cursor=screen.c.A_REVERSE,
                  muted=screen.c.A_DIM)
    rendered = []
    for line, style in lines:
        attr = styles.get(style, 0)
        if style == 'cursor' and line.lstrip().startswith('> ') and ' | ' in line:
            attr = (line.index('>'), line.index(' | '), attr)
        rendered.append((line, attr))
    screen.draw(rendered, width)


CHANGES = {
    'i': ('Install', 'Install the catalog package'),
    'u': ('Update', 'Overwrite edits, restore missing, keep local-only'),
    'r': ('Reset', 'Overwrite edits, restore missing, delete local-only'),
    'x': ('Remove', 'Delete the entire package'),
}


def comparable(view, name):
    return view.sources[name] in ('TBO', 'Stock') and view.states[name] != 'Conflict'


def differences(view, name):
    installed = view.local[name] or {}
    reference = digest(view.entries[name].files)
    common = installed.keys() & reference.keys()
    modified = {path for path in common if installed[path] != reference[path]}
    return modified, installed.keys() - reference.keys(), reference.keys() - installed.keys()


def read_only_reason(view, name):
    if view.staged or getattr(view, 'uncertain', False):
        return 'unresolved staging or unconfirmed apply'
    if view.states[name] == 'Conflict':
        return 'Conflict: unsafe path or ambiguous ownership'
    if view.sources[name] == 'Stock':
        if view.locks.get(name) is not False:
            return 'Stock adapter: locked' if view.locks.get(name) else 'Stock adapter: lock status unknown'
        if view.actions:
            return 'Stock adapter requires a separate single-package plan'
        if view.states[name] in ('Original', 'Matches'):
            return 'already matches the running image'
        if name in view.stock:
            return 'Stock adapter: ' + view.stock[name].get('reason', 'unverified')
        return 'native Stock adapter not qualified'
    if view.sources[name] != 'TBO':
        return 'not in the installer catalog'
    if name in getattr(view, 'excluded', ()):
        return 'excluded cache entries in target'
    if getattr(view, 'locks', {}).get(name) is not False:
        return 'package locked by Curator' if view.locks.get(name) else 'Curator lock status unavailable'
    if name == 'tbo-ansible' and view.config.get('ansible_bootstrap', 'disabled') != 'disabled':
        return 'enabled Ansible bootstrap protects this package'
    return 'no verified safe action for this state'


def action_menu(view, name, inspecting):
    source, state = view.sources[name], view.states[name]
    pending = view.actions.get(name)
    lines = [name, f'Source: {source}   State: {state}   Pending: {pending or "–"}']
    reference = {'TBO': 'installer checkout', 'Stock': 'running image'}.get(source, '–')
    lines.append('Reference: ' + reference)
    lines.append('Curator: ' + view.curator(name))
    items = {'v': 'View details'}
    eligible = view.choices(name) if not inspecting and comparable(view, name) else ()
    if comparable(view, name):
        items['d'] = 'Diff / file overview (use a private terminal)'
        counts = ('–', '–', '–')
        if source == 'TBO' and name in view.entries:
            modified, local, missing = differences(view, name)
            counts = len(modified), len(local), len(missing)
        elif source == 'Stock' and eligible:
            effects = view.effects(name, 'Reset')
            counts = tuple(len(effects[k]) for k in ('Overwritten', 'Deleted', 'Added'))
        lines.append('Modified:{}   Local-only:{}   Missing:{}'.format(*counts))
    if eligible:
        for key, (action, effect) in CHANGES.items():
            if action in eligible:
                mark = '*' if action == pending else ' '
                items[key] = f'{action}{mark} {effect}'
        if pending and eligible:
            items['c'] = 'Clear this pending choice'
    if not items.keys() & CHANGES.keys():
        lines.append('Read-only: ' + read_only_reason(view, name))
    lock = view.lock_choice(name)
    if not inspecting and lock and not pending and all(a == lock for a in view.actions.values()):
        items['l'] = lock + ' (Curator metadata only)'
    if not inspecting and pending in ('Lock', 'Unlock'):
        items['c'] = 'Clear this pending choice'
    items['b'] = 'Back without changing the plan'
    return lines, items


def menu_rows(header, items, focus, h, w, screen):
    if screen:
        import skill_panels
        return skill_panels.menu_rows(header, items, focus, h, w, screen)
    width = min(64, w - 1)
    lines = [(part, 'title') for line in header for part in textwrap.wrap(line, width)]
    for i, (shortcut, label) in enumerate(items.items()):
        marker = '>' if focus == i else ' '
        lines.append((f'{marker} {shortcut.upper()} {label}', 'cursor' if focus == i else ''))
    lines.append(('Up/Down or J/K   Enter Select   Esc/B/Q Back', 'muted'))
    return lines


def interact(view, screen):
    planning = view.live
    inspecting = planning and (view.staged or getattr(view, 'uncertain', False))
    filter_index = 0
    order_index = 0
    pos = 0
    query = ''
    panel = None
    menu = None
    offset = 0
    searching = False
    notice = ''
    update_report = []
    previous_search = ('', 0)
    saved_plan = planning and (bool(view.actions) or view.changed or inspecting)
    groups, collapsed, current_group = [], set(), 0
    revision = ''
    if screen:
        import skill_panels
        if planning and hasattr(view, 'root'):
            from skill_inspect import _revision
            revision = _revision(view.root)
        c = screen.c
        keys = {c.KEY_UP: 'k', c.KEY_DOWN: 'j', c.KEY_NPAGE: 'pgdn', c.KEY_PPAGE: 'pgup',
                c.KEY_ENTER: 'enter', c.KEY_BACKSPACE: 'backspace'}
    while True:
        if screen:
            h, w = screen.win.getmaxyx()
        else:
            h = max(100, 2 * len(view.sources if planning else view.entries) + 12)
            w = max(62, min(110, shutil.get_terminal_size((110, 24)).columns)) if planning else 84
        if w < 62 or h < 13:
            paint(screen, [('Resize to 62 x 13 or Q to quit', 'review')], w)
            if screen.win.get_wch() in ('q', 'Q'):
                return
            continue
        mode_filter = FILTERS[filter_index]
        order = ORDERS[order_index]
        rows = listing(view, query, mode_filter, order)
        pos = max(0, min(pos, len(rows) - 1))
        name = rows[pos][0] if rows else None
        label = view.profiles[view.role]['alias'].title()
        mode = 'LIVE / PLAN' if planning else 'NEW INSTALL'
        count = (f'{view.installed} present, {len(view.actions)} pending' if planning else
                 f'{len(view.selection)} selected')
        source = 'default profile' if planning else 'offline'
        total = len(view.sources if planning else view.entries)
        if screen:
            operation = 'INSPECT' if inspecting else 'PREVIEW' if panel and panel[0] == 'PLAN PREVIEW' else 'PLAN'
            lines = skill_layout.header(view, w, h, label, count, summary(view) if planning else '', operation, revision)
        else:
            lines = [(f' TBO SKILL MANAGER   /   {mode}   /   {view.namespace}', 'title'),
                     (f' {label}   |   {total} skills   |   {count}   |   {source}', 'ready'),
                     (' ' + summary(view) if planning else '-' * (w - 1), 'muted')]
        if menu:
            header, items = menu
            if not screen or h < 24:
                lines = []
            lines += menu_rows(header, items, focus, h-len(lines), w, screen)
        elif panel:
            title, content = panel
            confirm = title == 'PLAN PREVIEW'
            # Already wrapped by terminal cells. Preserve spaces in paths.
            if screen and planning and confirm and view.actions:
                body = skill_panels.preview(view, w-4, collapsed)
            elif screen and planning and title.startswith('Skill: '):
                body = skill_panels.details(view, name, content, w-4)
            else:
                body = [line for item in content for line in (textwrap.wrap(item, w-4) or [''])]
            room = h - len(lines) - 3
            offset = max(0, min(offset, len(body) - room))
            lines.append(((' Skills > ' if screen else ' ') + title, 'title'))
            for line in body[offset:offset+room]:
                style = skill_layout.risk(line)
                lines.append(('  ' + line, style))
            hint = ' Y Save selection    B Back    Q Discard' if confirm else ' Up/Down Scroll    B Back    Q Quit'
            if planning and title.startswith('Skill: ') and comparable(view, name):
                hint += '    F Files'
            if confirm and planning and not view.actions:
                hint = ' Y Clear plan    B Back    Q Quit'
            progress = ''
            if screen:
                lines += [('', '')] * (h - len(lines) - 2)
                progress = f'{offset+1 if body else 0}-{min(offset+room, len(body))}/{len(body)}'
                if groups:
                    progress = f' ← → Group: {groups[current_group]}   Enter Toggle   {progress}'
                hint = hint.replace('B Back', 'Esc Back')
            lines += [(progress, 'muted'), (hint, 'review' if confirm else 'muted')]
        else:
            size = w - (49 if planning else 40)
            show_usage = planning and w >= 84
            if show_usage:
                digits = max([6] + [len(view.metric(n, 'use_count')) for n, *_ in rows])
                size -= digits + 13
            if screen:
                size = min(size, max([30] + [len(n.split('/')[-1]) for n, *_ in rows]))
            compact = any(len(n.split('/')[-1]) > size for n, *_ in rows)
            if compact:
                header = '     SKILL / SOURCE / STATE / ACTION'
                if planning:
                    header += ' / CURATOR'
                if show_usage:
                    header += ' / USED / LAST USED'
            else:
                header = f'     {"SKILL":<{size}} {"SOURCE":<10} {"STATE":<11} ACTION'
                if planning:
                    header += '    CURATOR '
                if show_usage:
                    header += f'    {"USED":>{digits}} LAST USED'
            lines.append((header, 'muted'))
            height = 2 if compact else 1
            space = h - len(lines) - 6
            room = space // height
            start = max(0, min(pos - room // 2, len(rows) - room))
            for i, (n, mark, state, action) in enumerate(rows[start:start+room], start):
                source = view.sources[n] if planning else view.entries[n].source.replace('Administrator', 'Admin')
                label = n.split('/')[-1]
                prefix = f' [{mark}] ' if (n in view.entries or mark == '*') and state != 'Conflict' else '     '
                if planning and n in (view.disabled or ()) and n in view.present:
                    prefix = prefix[:-1] + '!'
                details = f'{source:<10} {state:<11} {action}'
                if planning:
                    details = f'{details:<32} {view.curator(n):<8}'
                if show_usage:
                    used = view.metric(n, 'use_count')
                    last = view.metric(n, 'last_used_at', brief=True)
                    details = f'{details:<32} {used:>{digits}} {last}'
                line = prefix + label if compact else f'{prefix}{label:<{size}} {details}'
                style = 'locked' if state == 'Conflict' or action in ('Remove', 'Reset') else 'review' if state in (
                    'Diverged', 'Incomplete', 'Modified', 'Unknown', 'Update') else 'ready' if mark != ' ' or state == 'Original' else ''
                lines.append((line, 'cursor' if screen and i == pos else style))
                if not screen and i == pos:
                    lines[-1] = ('>' + line[1:], '')
                if compact:
                    lines.append(('     ' + details, 'cursor' if screen and i == pos else style))
            if screen:
                lines += [('', '')] * (space - height * min(room, len(rows)))
            totals = Counter(view.actions.values()) if planning else {}
            lines.append((' '.join(f'{a}:{n}' for a, n in sorted(totals.items())) or '-' * (w - 1), 'muted'))
            description = 'No match. Clear the filter.'
            if name in view.entries:
                description = view.entries[name].description
            elif name and view.sources[name] == 'Stock':
                description = 'Stock / running image: ' + name
            elif name:
                description = 'Read-only: ' + name
            if not screen:
                lines.append((' ' + description, 'title'))
            status = 'First install only'
            if planning:
                status = 'Starter verified' if view.verified else 'Origin unverified'
                if screen:
                    status = skill_layout.selection_status(view, name, notice)
            if view.changed:
                status = 'Stale or attempted plan: check results first' if planning else 'Catalog changed: review before saving'
            if planning and getattr(view, 'uncertain', False):
                status = 'Previous apply unconfirmed: inspect; R/S/Y clear'
            if planning and view.staged:
                status = 'Unresolved staging: inspect only'
            scope = mode_filter + (' / ' + query if query else '')
            if planning and mode_filter == 'Disabled' and view.disabled is None:
                scope = 'Disabled: unknown'
            if screen:
                position = f'{pos+1 if rows else 0}/{len(rows)}'
                foot = skill_layout.footer(view, w, name, position, scope, order, status, description,
                                           inspecting, searching, query, bool(update_report),
                                           planning and name and comparable(view, name))
                lines += [('', '')] * (5-len(foot)) + foot
            else:
                lines.append((f' {pos+1 if rows else 0}/{len(rows)}   Filter: {scope}   |   {status}', 'review'))
                if inspecting:
                    lines.append((' D Files' if view.staged else ' D Files   R then S Review clearing plan', ''))
                elif planning:
                    lines.append((' D Files  U Updates  R Clear  S Save  L Lock all  A Unlock all', ''))
                else:
                    lines.append((' R Starter defaults    S Review and save    Q Discard', ''))
                lines.append((' Up/Down or J/K   Space Actions   Enter Details' if planning else ' Up/Down or J/K   Space/X Cycle   Enter Info   S Review', ''))
                hint = (f' F Filter / Search O Order: {order} ! Disabled Q Quit' if planning else
                        ' / Filter by name, source or state   Esc Clear   Q Quit')
                lines.append((' Search: ' + query + '_' if searching else hint, 'review'))
        if not screen and not planning:
            lines.append((' Line mode: J/K move, X cycle, /text filter, / clear, B back, Q quit', ''))
        paint(screen, lines, w)
        if screen:
            raw = screen.win.get_wch()
            if raw == c.KEY_RESIZE:
                continue
            key = keys.get(raw, raw)
            if groups and raw in (getattr(c, 'KEY_LEFT', -1), getattr(c, 'KEY_RIGHT', -2)):
                key = 'group-prev' if raw == c.KEY_LEFT else 'group-next'
        else:
            raw = sys.stdin.readline()
            if not raw:
                return
            key = raw.rstrip('\r\n')
            if menu:
                key = {'\x1b[A': 'k', '\x1b[B': 'j'}.get(key, key)
            if key.startswith('/') and not panel and not menu:
                query, pos = ''.join(ch for ch in key[1:40] if ch.isascii() and ch.isprintable()), 0
                continue
        if not isinstance(key, str):
            continue
        key = key.lower()
        notice = ''
        if key in ('', '\n', '\r'):
            key = 'enter'
        if searching:
            if key in ('enter', '\x1b'):
                searching = False
                if key == '\x1b':
                    query, pos = previous_search
            elif key in ('backspace', '\x7f', '\b'):
                query = query[:-1]
            elif len(key) == 1 and key.isascii() and key.isprintable() and len(query) < w-46:
                query += key
            continue
        if menu:
            if key in ('j', 'k'):
                focus = (focus + (1 if key == 'j' else -1)) % len(items)
                continue
            if key == 'enter':
                key = tuple(items)[focus]
            if key not in items and key not in ('q', '\x1b'):
                continue
            menu = None
            if key == 'v':
                key = 'enter'
            elif key == 'l':
                view.choose(name, view.lock_choice(name))
                continue
            elif key in CHANGES or key == 'c':
                view.choose(name, None if key == 'c' else CHANGES[key][0])
                continue
            elif key != 'd':
                continue
        if planning and name and comparable(view, name) and (
                (not panel and key == 'd') or (panel and panel[0].startswith('Skill: ') and key == 'f')):
            import skill_inspect
            if skill_inspect.show(view, name, screen) == 'quit':
                return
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
            if groups and key in ('group-prev', 'group-next', 'enter'):
                if key == 'enter':
                    collapsed.symmetric_difference_update([groups[current_group]])
                else:
                    current_group = (current_group + (1 if key == 'group-next' else -1)) % len(groups)
                offset = 0
            elif key in ('b', '\x1b') or (not screen and key == 'enter'):
                panel = None
                groups = []
                collapsed.clear()
                current_group = 0
                offset = 0
        elif planning and key == 'o':
            order_index = (order_index + 1) % len(ORDERS)
            if name:
                ordered = listing(view, query, mode_filter, ORDERS[order_index])
                pos = next(i for i, row in enumerate(ordered) if row[0] == name)
        elif planning and key == 'f':
            filter_index = (filter_index + 1) % len(FILTERS)
            pos = 0
        elif planning and name and key == ' ':
            menu = action_menu(view, name, inspecting)
            if name in getattr(view, 'baselines', {}):
                menu[0].append('Baseline: verified')
            focus = 0
        elif planning and name and key == 'enter':
            info = view.describe(name)
            if comparable(view, name) and isinstance(getattr(view, 'target', None), tuple):
                import skill_inspect
                info += skill_inspect.describe(view, name)
            panel = ('Skill: ' + name.split('/')[-1], info)
        elif planning and not inspecting and key in ('l', 'a'):
            if view.actions:
                panel = ('SEPARATE PLAN', ['Clear pending actions before staging bulk lock changes.'])
            else:
                view.lock_all('Lock' if key == 'l' else 'Unlock')
                if not view.actions:
                    panel = ('NO ELIGIBLE TARGETS', [f'Excluded: {n} ({view.curator(n)})' for n in sorted(view.present)])
        elif planning and view.staged and key == 'r':
            continue
        elif key == 'r':
            view.reset()
            if planning:
                view.clearing = True
            query, pos = '', 0
        elif key == '/':
            previous_search = query, pos
            searching, query, pos = True, '', 0
        elif key == '\x1b':
            query, pos, filter_index = '', 0, 0
        elif inspecting and key in ('u', 's'):
            if not view.staged and key == 's' and getattr(view, 'clearing', False):
                panel = ('PLAN PREVIEW', preview(view))
            else:
                panel = ('INSPECT ONLY', [status])
        elif key == 's':
            if screen and planning and not view.actions and not saved_plan:
                panel = ('NO CHANGES', ['Nothing to save. No pending changes.'])
            else:
                panel = ('PLAN PREVIEW', preview(view))
                if screen and planning and view.lock_plan and view.bulk_lock:
                    groups = skill_panels.bulk_groups(view)
        elif key == '?' and update_report:
            panel = ('LAST BULK UPDATE', update_report)
        elif key == 'u' and view.live:
            before = set(view.actions)
            view.updates()
            added = len(view.actions) - len(before)
            notice = f'{added} updates staged' if added else 'No eligible updates added'
            if screen:
                update_report = skill_layout.update_report(view, before)
        elif not planning and name and key in ('x', ' '):
            view.toggle(name)
        elif name and key == 'enter':
            entry = view.entries[name]
            panel = (name, [entry.description, 'Catalog files:', *sorted(entry.files)])


def show(state):
    if sys.stdin.isatty() and sys.stdout.isatty() and os.getenv('TERM', 'dumb') not in ('', 'dumb'):
        with session() as screen:
            return interact(state, screen)
    return interact(state, None)
