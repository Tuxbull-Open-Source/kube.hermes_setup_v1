"""Shared terminal chrome. Width is usable columns (excluding the final cell)."""
import unicodedata


def cells(text):
    return sum(0 if unicodedata.combining(ch) else 2 if unicodedata.east_asian_width(ch) in 'WF' else 1
               for ch in text)


def fit(text, width):
    text = ''.join(ch if ch.isprintable() else ' ' for ch in text)
    if cells(text) <= width:
        return text
    left = max(0, width - 1)
    for i, ch in enumerate(text):
        left -= cells(ch)
        if left < 0:
            return text[:i] + '…' if width else ''
    return text


def _wrap(block, width):
    lines = []
    for item in block.split(' | '):
        if lines and cells(lines[-1]) + 3 + cells(item) <= width:
            lines[-1] += ' | ' + item
        else:
            lines.append(fit(item, width))
    return lines


def footer(actions, status, width, limit=2):
    """Stack narrow blocks, otherwise align wrapped shortcuts and state."""
    if width < 79:
        if limit <= 1:
            return [fit(actions + ' | ' + status, width)]
        left = _wrap(actions, width)[:limit - 1]
        return left + _wrap(status, width)[:limit - len(left)]
    split = width // 2
    left = _wrap(actions, split - 2)
    right = _wrap(status, width - split)
    lines = []
    for i in range(min(limit, max(len(left), len(right)))):
        a = left[i] if i < len(left) else ''
        b = right[i] if i < len(right) else ''
        lines.append(a + ' ' * (width - cells(a) - cells(b)) + b if b else a)
    return lines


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


def action_widths(w):
    pad = ' ' * min(7, max(0, (w - 70) // 2))
    left_width = 30 if w >= 84 else 16
    right_width = w - len(pad) - left_width - 4
    return pad, left_width, right_width


def action_columns(left, right, w, h, shortcuts):
    """Top-aligned actions and read-only context; keep focus and navigation visible."""
    pad, left_width, right_width = action_widths(w)
    focus = next((i for i, (_, style) in enumerate(left) if style == 'cursor'), 0)
    first = max(0, focus - max(0, h - 2))
    left = left[first:]
    rows = []
    for i in range(min(h - 1, max(len(left), len(right)))):
        label, style = left[i] if i < len(left) else ('', '')
        info = right[i] if i < len(right) else ''
        label = fit(label, left_width)
        space = ' ' * (left_width - cells(label))
        rows.append((f'{pad}{label}{space} | {fit(info, right_width)}', style))
    rows.append((fit(pad + shortcuts, w - 1), 'muted'))
    return rows


def search(screen):
    """Edit a transient query without leaving curses or modifying the active search."""
    query = ''
    while True:
        h, w = screen.win.getmaxyx()
        if w >= 8:
            label = 'Enter search | Esc cancel | /' if w >= 40 else '/'
            tail = query[-max(1, (w-len(label)-2)//2):]
            screen.win.move(h-1, 0)
            screen.win.clrtoeol()
            screen.win.addnstr(h-1, 0, label + tail + '_', w-1, 0)
            screen.win.refresh()
        raw = screen.win.get_wch()
        if raw in (screen.c.KEY_ENTER, '\r', '\n'):
            return '/' + query
        if raw == '\x1b':
            return 'cancel'
        if raw in (screen.c.KEY_BACKSPACE, '\b', '\x7f'):
            query = query[:-1]
        elif isinstance(raw, str) and raw.isprintable() and len(query) < 128:
            query += raw
