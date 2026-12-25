"""Presentation only: fixed regions for the interactive skill inventory."""
from collections import Counter


def clip(text, width):
    return text if len(text) <= width else text[:width-1] + '…'


def selection_status(view, name, notice):
    if notice:
        return notice
    if not name:
        return 'No matches. Esc clears the filter.'
    if name not in view.entries:
        return f'{view.sources[name]} / {view.states[name]} / {view.curator(name)}'
    if name not in view.present:
        return 'Not installed'
    return 'Baseline verified' if name in view.baselines else 'Origin unverified'


def risk(line):
    value = line.lstrip().lower()
    if value.startswith(('-', 'delete', 'remove', 'warning')):
        return 'locked'
    if value.startswith(('overwrite', 'overwritten', 'reset')):
        return 'review'
    if value.startswith(('+', 'added', 'keep', 'preserve')):
        return 'ready'
    return ''


def update_report(view, before):
    """Explain the planner's result, without running a second eligibility pass."""
    staged = view.actions.keys() - before
    skipped = view.entries.keys() - staged
    rows = ['TBO catalog, all filters. Snapshot at last U; not a saved plan.',
            f'Staged: {len(staged)}   Skipped: {len(skipped)}']
    rows.extend(f'Update: {name}' for name in sorted(staged))
    for name in sorted(skipped):
        reason = view.states[name]
        if name in before:
            reason = 'already pending'
        elif reason == 'Update':
            if view.locks.get(name) is not False:
                reason = 'locked or unverified lock state'
            elif view.local[name] != view.baselines.get(name):
                reason = 'baseline mismatch'
            elif view.local[name].keys() - view.entries[name].files.keys():
                reason = 'additional local files'
            else:
                reason = 'not eligible in this plan'
        rows.append(f'Skipped: {name} ({reason})')
    return rows


def header(view, width, height, label, count, summary, operation, revision):
    w = width - 1
    context = view.config.get('context', 'Unknown') if view.live else 'offline'
    profile = 'default profile' if view.live else 'initial selection'
    mode = ('LIVE / ' if view.live else 'INITIAL / ') + operation
    tone = 'review' if view.live else 'title'
    if width < 105 or height < 20:
        if view.live and len(summary) >= w:
            summary = summary.split(' Locked:')[0]
        return [(' TBO SKILL MANAGER / ' + mode, tone),
                (clip(f' {view.namespace} | {count}', w), 'title'),
                (clip(' ' + (summary if view.live else label + ' | offline'), w), 'muted')]
    total = len(view.sources if view.live else view.entries)
    a = min(40, w // 3)
    b = min(52, (w-a-2)//2)

    def row(left, middle, right):
        return f' {clip(left, a-2):<{a-1}}| {clip(middle, b-3):<{b-2}}| {right}'

    lines = [(row('TBO SKILL MANAGER ' + revision, 'TARGET', 'INVENTORY'), 'title'),
             (row(mode, 'Context: ' + context, f'{total} skills | {count}'), tone),
             (row('Starter: ' + label, 'Namespace: ' + view.namespace, profile), '')]
    if view.live:
        states = Counter(view.states.values())
        extra = f"Modified:{states['Modified'] + states['Diverged']} Updates:{states['Update']}"
        lines.append((' ' + summary + ' ' + extra, 'locked' if states['Conflict'] else 'muted'))
    return lines


def footer(view, width, name, position, scope, order, status, description, inspecting,
           searching, query, report, files):
    w = width - 1
    if searching:
        return [(' Search: ' + query + '_', 'title'), (' Enter Accept   Esc Cancel', 'muted')]
    if not view.live:
        return [(' ' + description, 'title'), (f' {position}   {status}', 'review'),
                (' Space/X Cycle   Enter Info   R Defaults   / Search', ''),
                (' S Review   Esc Clear   Q Discard', 'muted')]
    left = ['ACTIONS' + ('    ? Last update report' if report else ''), '↑↓ Move  / Search  F Filter  O Sort']
    if name:
        left.append('Enter Details  Space Actions' + ('  D Files' if files else ''))
    if not inspecting:
        left.extend(['U Updates  R Clear  S Review', 'L Lock all  A Unlock all'])
    elif not view.staged:
        left.append('R then S Review clearing plan')
    right = ['STATUS  ' + position + '   ! Disabled', 'Filter: ' + scope, 'Order: ' + order, status, name or '–']
    if width < 96:
        # Compact footer: stack state above commands. Leave a full row for long sort names.
        keys = 'Enter Details  Space Actions' + ('  D Files' if files else '') if name else ''
        commands = left[-2] + '  ' + left[-1] if not inspecting else (
            'Inspect only' if view.staged else 'R then S Review clearing plan')
        if report:
            keys += '  ? Report'
        return [(clip(f' {position}  Filter: {scope}', w), 'muted'),
                (clip(f' Order: {order}  {status}', w), 'review'),
                (' ' + keys, ''), (' ' + commands, ''),
                (' ↑↓ Move  / Search  F Filter  O Sort  Esc Clear  Q Quit', 'muted')]
    split = min(54, w // 2)
    left += [''] * (5-len(left))
    left[-1] += '   Esc Clear  Q Quit'
    result = []
    for i, (action, state) in enumerate(zip(left, right)):
        text = f' {action:<{split-2}}│ {clip(state, w-split-1)}'
        result.append((text, 'title' if i == 0 else 'review' if i == 3 else ''))
    return result
