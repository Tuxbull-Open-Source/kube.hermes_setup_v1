"""Presentation only: consume the planner's choices and existing inspection results."""
import textwrap
from collections import Counter

from tui_layout import cells, fit


HELP = {
    'v': 'View identity, activity, protection and integrity.',
    'd': 'Compare files and edits. Use a private terminal.',
    'i': 'Install the catalog package and its files.',
    'u': 'Overwrite edits, restore missing files; keep local-only files.',
    'r': 'Overwrite edits, restore missing files; delete local-only files.',
    'x': 'Delete the entire package, including edits and local-only files.',
    'c': 'Clear this pending choice only.',
    'b': 'Back without changing the plan.',
    'Lock': 'Curator metadata only. Does not freeze image updates or prevent filesystem edits.',
    'Unlock': 'Curator metadata only. Allows supported agent edits.',
}


def _chunks(line, width):
    """Split by terminal cells, never eliding paths or stripping their spaces."""
    start = used = 0
    for i, char in enumerate(line):
        size = cells(char)
        if used + size > width and i > start:
            yield line[start:i]
            start = i
            used = 0
        used += size
    yield line[start:]


def _wrap(lines, width):
    return [chunk for line in lines for part in (textwrap.wrap(line, width) or [''])
            for chunk in _chunks(part, width)]


def menu_rows(header, items, focus, h, w, screen):
    """Keep keyboard order identical to the supplied eligible action mapping."""
    pad = ' ' * min(7, max(0, (w - 70) // 2))
    left_width = 30 if w >= 84 else 16
    right_width = w - len(pad) - left_width - 4
    left = []
    section = None
    for i, (key, label) in enumerate(items.items()):
        group = {'v': 'Inspection', 'd': 'Inspection', 'l': 'Protection', 'b': ''}.get(key, 'Package')
        if key == 'c' and not items.keys() & set('iurx'):
            group = 'Protection'
        if group != section and group:
            left.append((group, 'title'))
        section = group
        action = {'v': 'Details', 'd': 'Files / Diff', 'c': 'Clear', 'b': 'Back'}.get(key, label.split()[0])
        if left_width >= 30:
            action += {'u': ' keep local-only', 'r': ' delete local-only'}.get(key, '')
        marker = '>' if i == focus else ' '
        tone = {'x': 'locked', 'r': 'review', 'u': 'review', 'i': 'ready'}.get(key, '')
        left.append((f'{marker} {key.upper()} {action}', 'cursor' if i == focus else tone))
        if i == focus:
            selected = action.split()[0].rstrip('*')
            explanation = HELP[selected if key == 'l' else key]

    context = list(header[1:])
    if not any(line.startswith('Baseline:') for line in context):
        context.append('Baseline: unknown')
    right = _wrap(context, right_width) + [selected + ':'] + _wrap([explanation], right_width)
    name = _wrap([header[0]], right_width)
    room = max(1, h - 1 - len(right))
    if len(name) > room:
        name = [fit(header[0][::-1], right_width)[::-1]]
    right = name + right
    rows = []
    for i in range(max(len(left), len(right))):
        label, style = left[i] if i < len(left) else ('', '')
        info = right[i] if i < len(right) else ''
        rows.append((f'{pad}{label:<{left_width}} | {info}', style))
    rows.append((pad + 'Up/Down or J/K   Enter Select   Esc/B/Q Back', 'muted'))
    return rows[:h]


COMPARISONS = ('Installed vs baseline', 'Reference vs baseline', 'Installed vs reference')
FILE_ROWS = tuple(f'{state:10} ' for state in ('Same', 'Missing', 'Different', 'Local'))


def details(view, name, info, width):
    """Regroup Inventory.describe and skill_inspect.describe without a new probe."""
    identity = [name]
    usage, protection, inventory, integrity = [], [], [], []
    comparisons = dict.fromkeys(COMPARISONS, 'Unknown')
    entry = view.entries.get(name)
    for line in info:
        field, _, value = line.partition(': ')
        if entry and line == entry.description:
            identity.append(line)
        elif line.startswith(FILE_ROWS):
            continue  # Per-file statuses and paths belong in Files.
        elif field in comparisons:
            comparisons[field] = value
        elif line.startswith(('Source:', 'Category:', 'Catalog:')):
            identity.append(line)
        elif line.startswith(('Used:', 'Last ', 'Patch count:', 'First seen', 'Uses count')):
            usage.append(line)
        elif line.startswith(('Gateway policy:', 'Curator:', 'Read-only', 'Cannot safely')):
            protection.append(line)
        elif line.startswith(('Files:', 'Size:')):
            inventory.append(line)
        else:
            integrity.append(line)
    if view.sources[name] in ('Stock', 'TBO') and view.states[name] != 'Conflict':
        inventory.append('Full file list in Files.')
        integrity.extend(f'{field}: {value}' for field, value in comparisons.items())
    rows = []
    for title, lines in [('Identity and description', identity), ('Usage and dates', usage),
                         ('Protection', protection), ('Inventory', inventory), ('Integrity', integrity)]:
        if lines:
            rows.extend([title, *lines, ''])
    return _wrap(rows[:-1], width)


SOURCES = ('Stock', 'TBO', 'Hub', 'Custom', 'Conflict')


def _source(view, name):
    source = view.sources[name]
    return source if source in SOURCES else 'Hub'


def bulk_groups(view):
    if not (view.live and getattr(view, 'bulk_lock', False) and view.lock_plan
            and not getattr(view, 'uncertain', False)):
        return []
    present = {_source(view, name) for name in view.present}
    return [source for source in SOURCES if source in present]


def _skip_reason(view, name, action):
    if view.states[name] == 'Conflict':
        return 'Conflict'
    current = view.curator(name)
    if current == 'Unknown':
        return 'lock status unknown'
    if current == action + 'ed':
        return 'already ' + current
    if name not in view.lock_ids:
        return 'lock identity unavailable'
    return 'not selected'


def _locks(view, collapsed):
    action = next(iter(view.actions.values()))
    groups = bulk_groups(view)
    lines = view.lock_preview()
    rows = [*lines[0].split(': ', 1), lines[1], 'No automatic rollback.']
    if action == 'Unlock' and (groups or len(view.actions) > 1):
        rows.append('Apply requires explicit confirmation: UNLOCK ALL')
    if not groups:
        return rows + lines[2:]
    skipped = view.present - view.actions.keys()
    reasons = {name: _skip_reason(view, name, action) for name in skipped}
    rows.append(f'Skipped: {len(skipped)}')
    rows.extend(f'  {reason}: {count}' for reason, count in sorted(Counter(reasons.values()).items()))
    for i, group in enumerate(groups, 1):
        names = sorted(n for n in view.present if _source(view, n) == group)
        affected = sum(n in view.actions for n in names)
        marker = '[+]' if group in collapsed else '[-]'
        rows += ['', f'{marker} {group}  {i}/{len(groups)}  Affected: {affected}  Skipped: {len(names)-affected}']
        if group not in collapsed:
            for name in names:
                info = f'{view.sources[name]}, {view.curator(name)}'
                if name in reasons:
                    rows.append(f'Excluded: {name} ({info}, {view.states[name]}; {reasons[name]})')
                else:
                    rows.append(f'{action}  {name}  ({info})')
    return rows


def _impact(view, name, action):
    effects = view.effects(name, action)
    if view.sources[name] == 'Stock':
        extras = set(view.stock[name]['local_only'])
    else:
        extras = set(effects['Preserved']) - view.entries[name].files.keys()
    return {'Delete': effects['Deleted'], 'Overwrite': effects['Overwritten'],
            'Add': effects['Added'],
            'Preserve local': [p for p in effects['Preserved'] if p in extras],
            'Unchanged': [p for p in effects['Preserved'] if p not in extras]}


def _counts(counts):
    return '  '.join(f'{label}:{count}' for label, count in counts.items())


def preview(view, width, collapsed=None):
    if not view.live:
        return _wrap([f'First install only. Ansible add-on: {view.addon}',
                      'Save local selection only. No live changes.', *sorted(view.selection)], width)
    context = getattr(view, 'config', {}).get('context', 'Unknown')
    rows = [f'Target: {context} / {view.namespace} / default profile']
    if getattr(view, 'uncertain', False):
        return _wrap(rows + ['Previous apply unconfirmed. Verify completion and actual files '
                             'before clearing this local plan.'], width)
    if not view.actions:
        return _wrap(rows + ['Save empty selection to clear the local live plan.'], width)
    rows += ['Operation: ' + _counts(Counter(view.actions.values())),
             f'Affected skills: {len(view.actions)}',
             'Save local plan only. No live changes on save.',
             'Run maintenance.sh skill apply separately.']
    if getattr(view, 'lock_plan', False):
        return _wrap(rows + _locks(view, collapsed or set()), width)
    rows += ['Reference: running image' if any(view.sources[n] == 'Stock' for n in view.actions)
             else 'Reference: installer checkout',
             'Overwritten and deleted files lose local edits.',
             'No automatic backup or rollback. Check Velero first.']
    totals = Counter()
    body = []
    for name, action in sorted(view.actions.items()):
        body.extend(_wrap(['', f'{action}  {name}  ({view.sources[name]})'], width))
        if not hasattr(view, 'effects'):
            body.append('File effects unavailable.')
            continue
        impact = _impact(view, name, action)
        counts = {label: len(paths) for label, paths in impact.items()}
        totals.update(counts)
        body.extend(_wrap([_counts(counts)], width))
        for label, paths in impact.items():
            if label != 'Unchanged':
                for path in paths:
                    line = f'{label}: {path}'
                    body.extend(_chunks(line, width))
    rows.append('Total: ' + _counts(totals) if totals else 'File effects unavailable.')
    return _wrap(rows, width) + body
