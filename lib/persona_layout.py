"""Local inventory presentation. Never resolve a target or read snapshot contents."""
from persona_cli import safe
from tui_layout import cells, fit


ORDERS = ('Newest', 'Namespace', 'Store', 'Size', 'Skills')
FILTERS = ('All', 'Setup', 'Global')


def label(row):
    return row['store'] + '/' + safe(row['path'].name)


def listing(rows, selected, scope='All', query='', order='Newest'):
    query = query.casefold()
    shown = [r for r in rows if (scope == 'All' or r['store'] == scope) and
             query in (label(r) + ' ' + str(r['namespace']) + ' ' + str(r['note'])).casefold()]
    # Stable ties retain the store and filename order of list_snapshots.
    keys = {'Newest': lambda r: r['exported_at'] or '', 'Namespace': lambda r: (r['namespace'] or '').casefold(),
            'Store': lambda r: r['store'], 'Size': lambda r: r['size'], 'Skills': lambda r: r['skills'] or 0}
    shown.sort(key=keys[order], reverse=order in ('Newest', 'Size', 'Skills'))
    shown.sort(key=lambda r: not r['valid'])
    return shown, next((i for i, r in enumerate(shown) if r['path'] == selected), 0)


def remember(selected, shown, start, pos, key):
    """A filter's temporary first match need not replace a hidden selection."""
    if shown and (selected is None or start != pos or key in ('', ' ')):
        return shown[pos]['path']
    return selected


def _pad(text, width):
    text = fit(text, width)
    return text + ' ' * (width - cells(text))


def _size(n):
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB', 'PiB', 'EiB'):
        if n < 1024:
            return f'{n} B' if unit == 'B' else f'{n:.1f} {unit}'
        n /= 1024


def _header(rows, count, configured, w, height):
    target = 'Configured' if configured else 'Offline'
    setup = sum(r['store'] == 'Setup' for r in rows)
    invalid = sum(not r['valid'] for r in rows)
    totals = f'{len(rows)} snapshots | {count} shown'
    stores = f'Setup: {setup}  Global: {len(rows)-setup}'
    if w < 104 or height < 20:
        lines = [(' TBO PERSONA MANAGER', 'title'), (' ' + target + ' | ' + totals, 'title'),
                 (f' {stores}  Invalid: {invalid}', 'locked' if invalid else 'muted')]
        return lines[:2] if height < 10 else lines
    a = min(40, w // 3)
    b = min(52, (w-a-2)//2)

    def row(left, middle, right):
        return f' {left:<{a-1}}| {middle:<{b-2}}| {right}'

    return [(row('TBO PERSONA MANAGER', 'TARGET', 'INVENTORY'), 'title'),
            (row('LOCAL / SNAPSHOTS', target, totals), 'review' if configured else 'title'),
            (row(f'Invalid: {invalid}', 'Not queried', stores), 'locked' if invalid else 'muted')]


def _table(row, w):
    if row is None:
        values = ('STORE', 'NAMESPACE', 'EXPORTED UTC', 'SKILLS', 'SIZE', 'NOTE')
    elif row['valid']:
        values = (row['store'], safe(row['namespace']), row['exported_at'][:19].replace('T', ' '),
                  str(row['skills']), _size(row['size']), safe(row['note'] or ''))
    else:
        values = (row['store'], 'Invalid', '-', '-', _size(row['size']), safe(row['path'].name))
    if w < 33:
        return _pad(values[0], 8) + values[1]
    if w < 57:
        values = (*values[:2], 'DATE UTC' if row is None else values[2][:10])
        widths = (8, w-20)
    elif w < 70:
        values = (*values[:2], values[2][:16], *values[3:5])
        widths = (8, w-46, 18, 8)
    else:
        widths = (8, min(32, w // 4, w-59), 21, 8, 12)
    return ''.join(_pad(text, width-2) + '  ' for text, width in zip(values, widths)) + values[-1]


def overview(rows, shown, pos, width, height, *, configured=False, scope='All', query='',
             order='Newest', statuses=None):
    """Return styled lines and keyboard page size. Line mode has no height limit."""
    w = width - 1
    h = height or 24
    head = _header(rows, len(shown), configured, w, h)
    head.append(('  ' + _table(None, w), 'muted'))
    selected = shown[pos] if shown else None
    position = f'{pos+1 if selected else 0}/{len(shown)}'
    status = 'No snapshots in this view.'
    if selected:
        status = (statuses or {}).get(selected['path']) or ('Valid' if selected['valid'] else 'Invalid')
    actions = ['ACTIONS', '↑↓ Move  / Search  F Filter  O Sort',
               'Enter Inspect  Space Actions' if selected and selected['valid'] else '',
               ('E Export   ' if configured else '') + 'Esc Clear  Q Quit']
    states = ['STATUS  ' + position, 'Filter: ' + scope + ('  Search: ' + safe(query) if query else ''),
              'Order: ' + order, status]
    split = min(54, w // 2)
    foot = [(' Selected: ' + label(selected) if selected else '', 'title')]
    tone = 'locked' if status == 'Invalid' else 'ready' if status == 'Valid' else 'review'
    if h < 10:
        summary = f' {position}  {states[1]}  {states[2]}'
        if len(summary) > w:
            summary = f' {position}  {scope}  {order}'
        keys = ' ↑↓ / F O Enter Spc Q' if actions[2] else ' ↑↓ / F O Esc Q'
        foot = [(summary, 'muted'), (keys, '')]
        if h >= 7 and selected:
            foot.insert(0, (' ' + label(selected), 'title'))
    elif w < 95:
        foot += [(f' {position}  {states[1]}', 'muted'), (f' {states[2]}  {status}', tone),
                 (' ' + actions[2] + ('  E Export' if configured else ''), ''),
                 (' ' + actions[1] + '  Esc Clear  Q Quit', 'muted')]
        if w < 55:
            foot[-1] = (' ↑↓ / Search F Filter O Sort Q Quit' if w >= 35 else ' ↑↓ / F O Esc Q Quit', 'muted')
            if w < 39:
                foot[-2] = (' Enter View  Space Menu' if actions[2] else '', '')
    else:
        for action, state, style in zip(actions, states, ('title', '', '', tone)):
            foot.append((f' {action:<{split-2}}│ {state}', style))
    room = max(1, len(shown) if height is None else height - len(head) - len(foot))
    start = max(0, min(pos - room//2, len(shown) - room))
    body = []
    for i, row in enumerate(shown[start:start+room], start):
        style = 'cursor' if i == pos else 'locked' if not row['valid'] else ''
        body.append((('> ' if i == pos else '  ') + _table(row, w), style))
    if not body:
        body.append((' No snapshots in this view.', 'muted'))
    lines = head + body + [('', '')] * (room-len(body)) + foot
    return [(fit(text, w), style) for text, style in lines], room
